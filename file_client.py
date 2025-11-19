import paho.mqtt.client as mqtt
from traceback import print_exc
import argparse
import time
import atexit
import os
import shutil

DEBUG = True

# MQTT client class
class MQTTClient:
    def __init__(self, host, username, password):
        self.broker_address = host
        self.broker_port = 1883
        self.username = username
        self.password = password
        self.client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
        # Set username and password if provided
        if self.username and self.password:
            self.client.username_pw_set(self.username, self.password)        
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.is_connected = False
        self.files_transferred = -1
        self.files_to_transfer = []
        self.wait_restart = False
        self.pong_received = False
        self.validate_received_file = False

    def connect(self):
        print(f"Connecting to broker {self.broker_address}:{self.broker_port}...")
        self.client.connect(self.broker_address, self.broker_port)
        self.client.loop_start()
        time.sleep(1)  # Give it time to connect

    def on_connect(self, client, userdata, flags, reason_code, properties=None):
        if reason_code == 0:
            if not self.is_connected:
                if DEBUG: print("Connected to broker")
            self.is_connected = True
        else:
            print(f"Failed to connect, reason: {reason_code}")

    def on_message(self, client, userdata, message):
        if DEBUG: print('Message received at topic: ' + message.topic)
        if DEBUG: print(message.payload)
        if message.payload.startswith(b'\x06\x70'):
            self.pong_received = True
            try:
                remote_msg = message.payload[2:].decode('UTF-8')
            except:
                remote_msg = ''
            if len(remote_msg) > 0:
                print(remote_msg)
            if remote_msg == 'board restarting...':
                self.wait_restart = True
        elif message.payload.startswith(b'\x06\x68'):
            file_list = message.payload[2:].decode('UTF-8')
            if DEBUG: print(file_list)
            for file in file_list.split(','):
                if '.' in file.strip():
                    self.files_to_transfer.append(file.strip())
                else:
                    os.makedirs(file.strip(), exist_ok=True)
            self.files_transferred = len(self.files_to_transfer)
            for item in self.files_to_transfer:
                print('Requesting file ' + item)
                self.publish(topic='d' + self.password, message=b'\x06\x01' + item.encode('utf-8'))
        elif message.payload.startswith(b'\x06\x66'):
            content = message.payload[2:].split(b',', 2)
            file_name = content[0].decode('utf-8')
            size = content[1].decode('utf-8')
            size_int = 0
            if 'bytes' in size:
                size_int = int(size.replace(' bytes', '').strip(), 10)
            try:
                final_content = content[2].encode('utf-8')
            except:
                final_content = content[2]

            if self.validate_received_file:
                with open(file_name.replace('/flash/', ''), 'rb') as f:
                    local_content = f.read()
                if local_content == final_content:
                    print('File {} transferred successfully!'.format(file_name))
            else:
                with open(file_name, 'wb') as f:
                    f.write(final_content)
                if size_int > 0:
                    if os.stat(file_name).st_size == size_int:
                        print('File {} saved successfully'.format(file_name))
                    else:
                        print('File {} size mismatch! expected: {} actual: {}'.format(file_name, size_int, os.stat(file_name).st_size))
                else:
                    print('File {} saved'.format(file_name))
            
            self.files_transferred -= 1

    def subscribe(self, topic):
        if self.is_connected:
            self.client.subscribe(topic)
            if DEBUG: print(f"Subscribed to topic {topic}")
        else:
            print("Client is not connected. Please connect first.")

    def publish(self, topic, message):
        if self.is_connected:
            self.client.publish(topic, message)
        else:
            print("Client is not connected. Please connect first.")

    def disconnect(self):
        if self.is_connected:
            self.client.loop_stop()
            self.client.disconnect()
            self.is_connected = False
            print("Disconnected from broker")
        else:
            print("Client is not connected.")

    def wait_pong(self):
        if self.is_connected:
            self.pong_received = False
            while not self.pong_received:
                self.publish(topic='d' + self.password, message=b'\x06\x03')
                time.sleep(1)
            
def exec_cmd(client, cmd):
    print(cmd)
    client.publish(topic='d' + client.password, message=b'\x0e\x05\xff' + cmd.encode('utf-8'))

def connect_subscribe(host, user, device_id):

    mqtt_client = MQTTClient(host, user, device_id)
    mqtt_client.connect()
    mqtt_client.subscribe('sg/d/' + device_id + '/e')
    mqtt_client.subscribe('u' + device_id + '/fcota')
    atexit.register(mqtt_client.disconnect)
    return mqtt_client
        
def process_arguments():
    cmd_parser = argparse.ArgumentParser(description='Send commands to the Pycom device through MQTT using Pybytes protocols')
    cmd_parser.add_argument('-u', '--user', default=None, help='the username to connect via mqtt')
    cmd_parser.add_argument('-d', '--device', default=None, help='the device_id to connect via mqtt')
    cmd_parser.add_argument('--host', default='mosquitto', help='the host to connect to via mqtt')

    subparsers = cmd_parser.add_subparsers(dest='command')
    cmd_parser_sync = subparsers.add_parser('sync', help='Get file hirachy from remote device')
    cmd_parser_sync.add_argument('-e', '--erase', action='store_true', help='Erase all files on local storage')
    cmd_parser_push = subparsers.add_parser('push', help='Push file to remote device')
    cmd_parser_push.add_argument('-f', '--file', help='File name to push to the device')

    return cmd_parser.parse_args()

if __name__ == "__main__":
    os.makedirs('hosts/', exist_ok=True)
    os.chdir('hosts/')
    args = process_arguments()
    if args.user is None or args.device is None:
        raise ValueError("Please provide a username and device_id")
    if DEBUG: print(args)
    if args.command == 'sync':
        if args.erase:
            shutil.rmtree(args.user, ignore_errors=True)
        os.makedirs(args.user, exist_ok=True)
        os.chdir(args.user)
        mqtt_client = connect_subscribe(args.host, args.user, args.device)
        mqtt_client.wait_pong()
        mqtt_client.publish(topic='sg/u/' + args.user + '/e', message=b'\x06\x00')
        while mqtt_client.files_transferred != 0:
            time.sleep(1)
    elif args.command == 'push':
        os.chdir(args.user)
        with open(args.file, 'rb') as f:
            content = f.read()
            mqtt_client = connect_subscribe(args.host, args.user, args.device)
            mqtt_client.validate_received_file = True
            mqtt_client.publish(topic='d' + args.device, message=b'\x06\x02' + b'/flash/' + args.file.encode('utf-8') + b',' + content)
            while not mqtt_client.wait_restart:
                time.sleep(1)
            time.sleep(5)
            mqtt_client.wait_pong()
    else:
        print('Unknown command!')
import paho.mqtt.client as mqtt
from traceback import print_exc
import argparse
import time
import atexit
import binascii

# MQTT client class
class MQTTClient:
    def __init__(self, host, username, password):
        self.broker_address = host
        self.broker_port = 1883
        self.client_id = "pymakr_console"
        self.username = username
        self.password = password
        self.client = mqtt.Client(client_id=self.client_id, callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
        # Set username and password if provided
        if self.username and self.password:
            self.client.username_pw_set(self.username, self.password)        
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.is_connected = False

    def connect(self):
        print(f"Connecting to broker {self.broker_address}:{self.broker_port}...")
        self.client.connect(self.broker_address, self.broker_port)
        self.client.loop_start()
        time.sleep(1)  # Give it time to connect

    def on_connect(self, client, userdata, flags, rc, properties=None):
        if rc == 0:
            print("Connected to broker")
            self.is_connected = True
        else:
            print(f"Failed to connect, return code {rc}")

    def on_message(self, client, userdata, message):
        if message.payload.startswith(b'\x0e\x05\xff'):
            print(message.payload[3:].decode('UTF-8'))

    def subscribe(self, topic):
        if self.is_connected:
            self.client.subscribe(topic)
            print(f"Subscribed to topic {topic}")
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
            
def exec_cmd(client, cmd):
    print(cmd)
    client.publish(topic='d' + client.password, message=b'\x0e\x05\xff' + cmd.encode('utf-8'))

def console_interface(host, user, device_id):

    mqtt_client = MQTTClient(host, user, device_id)
    mqtt_client.connect()
    mqtt_client.subscribe('u' + device_id)
    
    atexit.register(mqtt_client.disconnect)
        
    while True:
        try:
            command = input(">>> ").strip().lower()
            print(command)
            if len(command) > 0:
                exec_cmd(mqtt_client, command)
                time.sleep(1)
            
        except EOFError:
            print('CTRL-D')
            mqtt_client.disconnect()
            break
        
        except Exception:
            print('Exception')
            print_exc()

def process_arguments():
    cmd_parser = argparse.ArgumentParser(description='Send commands to the Pycom device through MQTT using Pybytes protocols')
    cmd_parser.add_argument('-u', '--user', default=None, help='the username to connect via mqtt')
    cmd_parser.add_argument('-d', '--device', default=None, help='the device_id to connect via mqtt')
    cmd_parser.add_argument('--host', default='mosquitto', help='the host to connect to via mqtt')
    return cmd_parser.parse_args()



if __name__ == "__main__":
    args = process_arguments()
    if args.user is None or args.device is None:
        raise ValueError("Please provide a username and device_id")
    print(args)
    console_interface(args.host, args.user, args.device)


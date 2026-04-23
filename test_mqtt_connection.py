r"""
Phase 1 - MQTT Connectivity Test
SmartCity Prototype

This script tests that:
1. Python can connect to the Mosquitto broker
2. Messages can be published and received
3. Everything is ready for Phase 2

Run BEFORE this script:
    "C:\Program Files\mosquitto\mosquitto.exe" -c mosquitto.conf -v
"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

import paho.mqtt.client as mqtt
import time
import threading

BROKER = "localhost"
PORT   = 1883
TEST_TOPIC = "smartcity/test"

received_messages = []

# --- Subscriber callback ---
def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print(f"[SUBSCRIBER] Connected to broker at {BROKER}:{PORT}")
        client.subscribe(TEST_TOPIC)
        print(f"[SUBSCRIBER] Subscribed to topic: {TEST_TOPIC}")
    else:
        print(f"[SUBSCRIBER] Connection failed — reason code: {reason_code}")

def on_message(client, userdata, msg):
    payload = msg.payload.decode()
    received_messages.append(payload)
    print(f"[SUBSCRIBER] Received on '{msg.topic}': {payload}")

def run_subscriber():
    sub_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="test-subscriber")
    sub_client.on_connect = on_connect
    sub_client.on_message = on_message
    sub_client.connect(BROKER, PORT)
    sub_client.loop_start()
    return sub_client

def run_publisher():
    pub_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="test-publisher")
    pub_client.connect(BROKER, PORT)
    pub_client.loop_start()

    print("\n[PUBLISHER] Waiting 1s for subscriber to connect...")
    time.sleep(1)

    test_messages = [
        '{"sensor_id": "sensor-001", "co2_ppm": 412, "zone": "Library"}',
        '{"sensor_id": "sensor-002", "co2_ppm": 850, "zone": "Cafeteria"}',
        '{"sensor_id": "sensor-003", "co2_ppm": 1450, "zone": "Gym"}',   # <- spike!
    ]

    for i, msg in enumerate(test_messages, 1):
        result = pub_client.publish(TEST_TOPIC, msg)
        result.wait_for_publish()
        print(f"[PUBLISHER] Sent message {i}: {msg}")
        time.sleep(0.5)

    pub_client.loop_stop()
    pub_client.disconnect()

# --- Main ---
if __name__ == "__main__":
    print("=" * 55)
    print("  SmartCity Prototype — Phase 1 MQTT Connectivity Test")
    print("=" * 55)
    print(f"  Broker : {BROKER}:{PORT}")
    print(f"  Topic  : {TEST_TOPIC}")
    print("=" * 55 + "\n")

    try:
        # Start subscriber
        sub_client = run_subscriber()
        time.sleep(0.5)

        # Run publisher
        run_publisher()

        # Wait for messages to arrive
        time.sleep(1)
        sub_client.loop_stop()
        sub_client.disconnect()

        # Result
        print("\n" + "=" * 55)
        if len(received_messages) == 3:
            print("  ✅ PHASE 1 PASSED — MQTT is working correctly!")
            print(f"  ✅ {len(received_messages)}/3 messages received.")
        else:
            print(f"  ❌ PHASE 1 FAILED — Only {len(received_messages)}/3 messages received.")
            print("  Check that Mosquitto broker is running.")
        print("=" * 55)

    except ConnectionRefusedError:
        print("\n❌ CONNECTION REFUSED!")
        print("   Mosquitto broker is not running.")
        print("   Start it with:")
        print('   "C:\\Program Files\\mosquitto\\mosquitto.exe" -c mosquitto.conf -v')

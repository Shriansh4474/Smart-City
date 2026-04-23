# simulator/stress_test_300.py
# One-shot burst test: fires 300 messages as fast as possible
# to verify the system can handle a sudden load spike.

import paho.mqtt.client as mqtt
import time
import json
import random
from datetime import datetime

BROKER = "localhost"
PORT = 1883

# Zone names matching the main simulator's 30-zone layout
ZONE_NAMES = [
    "Library Floor 1", "Library Floor 2", "Library Floor 3",
    "Lecture Hall A", "Lecture Hall B", "Lecture Hall C", "Lecture Hall D",
    "Engineering Lab 1", "Engineering Lab 2",
    "Computer Lab 1", "Computer Lab 2",
    "Research Lab North", "Research Lab South",
    "Cafeteria A", "Cafeteria B",
    "Student Lounge East", "Student Lounge West",
    "Admin Block", "Faculty Office Wing",
    "Sports Hall", "Gymnasium", "Swimming Pool Area",
    "Parking Level 1", "Parking Level 2",
    "Campus Entrance North", "Campus Entrance South",
    "Dormitory Block A", "Dormitory Block B",
    "Health Center", "Auditorium",
]

def start_stress_test():
    # 1. Single efficient connection to the broker
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="stress-tester")
    client.connect(BROKER, PORT)
    client.loop_start()

    print("=" * 60)
    print("  SmartCity 300-Node Stress Test")
    print("=" * 60)
    print("Sending 300 sensor readings simultaneously...")

    # 2. Fire 300 messages instantly
    start_time = time.time()
    spike_ids = {42, 100, 200}  # Multiple spike sensors to test alerts

    for i in range(1, 301):
        sensor_id = f"sensor-{i:03d}"
        zone_index = (i - 1) // 10  # 10 sensors per zone
        zone = ZONE_NAMES[zone_index % len(ZONE_NAMES)]

        # Spike sensors trigger CRITICAL alerts
        co2_val = 1600 if i in spike_ids else random.randint(300, 600)

        payload = {
            "sensor_id": sensor_id,
            "zone": zone,
            "co2_ppm": co2_val,
            "temperature_c": round(random.uniform(20.0, 25.0), 1),
            "humidity_pct": round(random.uniform(40.0, 60.0), 1),
            "timestamp": datetime.now().isoformat()
        }

        topic = f"smartcity/raw/air-quality/{sensor_id}"
        client.publish(topic, json.dumps(payload), qos=1)

    end_time = time.time()
    elapsed = (end_time - start_time) * 1000

    print(f"  Published 300 messages in {elapsed:.2f}ms")
    print(f"  Spike sensors: {spike_ids} (should trigger CRITICAL alerts)")
    print(f"  Zones used: {len(ZONE_NAMES)}")
    print("=" * 60)

    # Wait for QoS 1 delivery, then disconnect
    time.sleep(2)
    client.disconnect()
    print("Done.")

if __name__ == "__main__":
    start_stress_test()
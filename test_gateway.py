# test_gateway.py — Phase 3 Verification
# Tests the complete Adapter Pattern flow:
# Mini-Simulator → MQTT Broker → MQTTAdapter.normalise() → SensorEvent
# → IoTGateway.publish_event() → smartcity/sensor-events
# → Downstream subscriber receives canonical SensorEvent JSON

import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import json, time, threading
import paho.mqtt.client as mqtt

# Add gateway dir to path
sys.path.insert(0, "gateway")
from adapter import MQTTAdapter, SensorEvent
from iot_gateway import IoTGateway

BROKER           = "localhost"
PORT             = 1883
RAW_TOPIC        = "smartcity/raw/air-quality/+"
NORMALISED_TOPIC = "smartcity/sensor-events"

received_normalised = []

# ── Downstream subscriber (simulates Analytics/Dashboard/Storage) ──────────────
def on_downstream_connect(client, userdata, flags, rc, props):
    client.subscribe(NORMALISED_TOPIC, qos=1)
    print(f"[DOWNSTREAM] Subscribed to: {NORMALISED_TOPIC}")

def on_downstream_message(client, userdata, msg):
    event = json.loads(msg.payload.decode())
    received_normalised.append(event)
    alert = " <<< ALERT" if event["co2_ppm"] >= 1000 else ""
    print(f"[DOWNSTREAM] Received SensorEvent: node={event['node_id']} "
          f"zone={event['zone']} CO2={event['co2_ppm']}ppm "
          f"protocol={event['protocol']}{alert}")

def start_downstream_subscriber():
    sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="test-downstream")
    sub.on_connect = on_downstream_connect
    sub.on_message = on_downstream_message
    sub.connect(BROKER, PORT)
    sub.loop_start()
    return sub

# ── Mini simulator: publishes 3 raw messages (2 normal + 1 spike) ──────────────
def run_mini_simulator():
    time.sleep(2)  # wait for gateway and subscriber to be ready

    pub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="test-mini-simulator")
    pub.connect(BROKER, PORT)
    pub.loop_start()
    time.sleep(0.5)

    test_readings = [
        {"sensor_id": "sensor-001", "zone": "Main Library",   "co2_ppm": 435,  "temperature_c": 22.1, "humidity_pct": 55.3, "timestamp": "2026-04-19T18:30:00"},
        {"sensor_id": "sensor-005", "zone": "Computer Lab",   "co2_ppm": 790,  "temperature_c": 21.0, "humidity_pct": 50.0, "timestamp": "2026-04-19T18:30:05"},
        {"sensor_id": "sensor-003", "zone": "Lecture Hall A", "co2_ppm": 1450, "temperature_c": 23.5, "humidity_pct": 58.0, "timestamp": "2026-04-19T18:30:10"},  # SPIKE
    ]

    for reading in test_readings:
        topic   = f"smartcity/raw/air-quality/{reading['sensor_id']}"
        payload = json.dumps(reading)
        pub.publish(topic, payload, qos=1)
        print(f"[SIMULATOR]  Published raw: {reading['sensor_id']} CO2={reading['co2_ppm']}ppm")
        time.sleep(0.8)

    pub.loop_stop()
    pub.disconnect()

# ── Main ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 65)
    print("  SmartCity — Phase 3 Gateway + Adapter Pattern Test")
    print("=" * 65)

    # 1. Start downstream subscriber
    downstream = start_downstream_subscriber()
    time.sleep(0.5)

    # 2. Start IoT Gateway with MQTTAdapter
    gateway = IoTGateway(BROKER, PORT)
    mqtt_adapter = MQTTAdapter(BROKER, PORT, "smartcity/raw/air-quality/+")
    gateway.register_adapter(mqtt_adapter)
    time.sleep(0.5)
    gateway.start_all()

    # 3. Run mini simulator in background thread
    sim_thread = threading.Thread(target=run_mini_simulator, daemon=True)
    sim_thread.start()

    # 4. Wait for all messages
    time.sleep(6)

    # 5. Cleanup
    gateway.stop_all()
    downstream.loop_stop()
    downstream.disconnect()

    # 6. Results
    print("\n" + "=" * 65)
    if len(received_normalised) == 3:
        print("  PHASE 3 PASSED - Adapter Pattern working end-to-end!")
        print(f"  3/3 raw messages normalised to SensorEvent and forwarded.")
        spike = [e for e in received_normalised if e["co2_ppm"] >= 1000]
        print(f"  {len(spike)}/1 spike correctly detected (CO2 >= 1000ppm).")
        print(f"\n  Canonical SensorEvent fields delivered to downstream:")
        for field in ["node_id","node_type","protocol","zone","co2_ppm","received_at"]:
            print(f"    - {field}: {received_normalised[0].get(field,'N/A')}")
    else:
        print(f"  FAILED — only {len(received_normalised)}/3 events received.")
    print("=" * 65)

# Phase 2 - IoT Air Quality Sensor Simulator — SmartCity Prototype
# Simulates 300 air quality sensors (across 30 campus zones, 10 sensors per zone)
# publishing MQTT readings every 5s.
# Spikes CO2 above 1000ppm on ~3 random sensors every ~30s to trigger the alert pipeline.
# Prerequisite: Mosquitto broker must be running.

import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

import paho.mqtt.client as mqtt
import json, time, random, threading
from datetime import datetime

# ─── Configuration ─────────────────────────────────────────────────────────────
BROKER           = "localhost"
PORT             = 1883
PUBLISH_INTERVAL = 5       # seconds between normal readings
SPIKE_INTERVAL   = 30      # seconds between CO2 spike injections
CO2_SPIKE_MIN    = 1200    # ppm — above 1000 threshold triggers alert
CO2_SPIKE_MAX    = 1800    # ppm
SPIKE_COUNT      = 3       # number of sensors to spike simultaneously

# ─── Zone Definitions (30 campus zones) ────────────────────────────────────────
# Each zone has a base CO2, temperature, and humidity that characterise the area.
# 10 sensors are placed in each zone, with small per-sensor jitter on baselines.

ZONE_PROFILES = [
    # (zone_name, base_co2, base_temp, base_humidity)
    # Academic Buildings
    ("Library Floor 1",        420, 22.0, 55),
    ("Library Floor 2",        430, 22.5, 54),
    ("Library Floor 3",        410, 21.5, 56),
    ("Lecture Hall A",         580, 23.0, 58),
    ("Lecture Hall B",         510, 23.5, 57),
    ("Lecture Hall C",         550, 24.0, 59),
    ("Lecture Hall D",         530, 23.2, 56),
    # Engineering & Labs
    ("Engineering Lab 1",      700, 21.0, 50),
    ("Engineering Lab 2",      720, 21.5, 48),
    ("Computer Lab 1",         750, 21.0, 50),
    ("Computer Lab 2",         730, 20.5, 49),
    ("Research Lab North",     430, 20.5, 48),
    ("Research Lab South",     450, 20.0, 47),
    # Common Areas
    ("Cafeteria A",            650, 25.5, 65),
    ("Cafeteria B",            670, 26.0, 66),
    ("Student Lounge East",    600, 24.0, 62),
    ("Student Lounge West",    590, 24.5, 63),
    ("Admin Block",            400, 22.5, 52),
    ("Faculty Office Wing",    380, 22.0, 51),
    # Sports & Outdoor
    ("Sports Hall",            480, 27.0, 70),
    ("Gymnasium",              500, 28.0, 72),
    ("Swimming Pool Area",     460, 29.0, 75),
    # Campus Infrastructure
    ("Parking Level 1",        520, 26.0, 60),
    ("Parking Level 2",        540, 25.5, 58),
    ("Campus Entrance North",  390, 28.0, 68),
    ("Campus Entrance South",  380, 27.5, 67),
    # Residence & Services
    ("Dormitory Block A",      440, 23.0, 55),
    ("Dormitory Block B",      450, 23.5, 56),
    ("Health Center",          350, 22.0, 50),
    ("Auditorium",             560, 24.0, 60),
]

SENSORS_PER_ZONE = 10  # 30 zones × 10 sensors = 300 sensors

# ─── Procedural Sensor Generation ──────────────────────────────────────────────
def generate_sensor_definitions():
    """Generate 300 sensor definitions across 30 zones with per-sensor jitter."""
    sensors = []
    sensor_num = 1
    for zone_name, base_co2, base_temp, base_humidity in ZONE_PROFILES:
        for i in range(SENSORS_PER_ZONE):
            sensors.append({
                "sensor_id": f"sensor-{sensor_num:03d}",
                "zone":       zone_name,
                # Per-sensor jitter: ±5% CO2, ±0.5°C temp, ±3% humidity
                "base_co2":      int(base_co2 * random.uniform(0.95, 1.05)),
                "base_temp":     round(base_temp + random.uniform(-0.5, 0.5), 1),
                "base_humidity": round(base_humidity + random.uniform(-3.0, 3.0), 1),
            })
            sensor_num += 1
    return sensors

SENSORS = generate_sensor_definitions()

# ─── State tracking ────────────────────────────────────────────────────────────
spike_sensor_ids = set()   # which sensors are currently spiking
spike_lock       = threading.Lock()


# ─── MQTT Client Setup ─────────────────────────────────────────────────────────
def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print(f"[SIMULATOR] Connected to Mosquitto broker at {BROKER}:{PORT}")
    else:
        print(f"[SIMULATOR] Connection failed — code: {reason_code}")

def create_mqtt_client():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="air-quality-simulator")
    client.on_connect = on_connect
    client.connect(BROKER, PORT)
    client.loop_start()
    return client


# ─── Reading Generation ────────────────────────────────────────────────────────
def generate_reading(sensor: dict) -> dict:
    """Generate a realistic sensor reading with small random variation."""
    with spike_lock:
        is_spike = (sensor["sensor_id"] in spike_sensor_ids)

    if is_spike:
        co2 = random.randint(CO2_SPIKE_MIN, CO2_SPIKE_MAX)
    else:
        # Normal variation: ±10% around base value
        co2 = int(sensor["base_co2"] * random.uniform(0.90, 1.10))

    return {
        "sensor_id":     sensor["sensor_id"],
        "zone":          sensor["zone"],
        "co2_ppm":       co2,
        "temperature_c": round(sensor["base_temp"]     + random.uniform(-1.5, 1.5), 1),
        "humidity_pct":  round(sensor["base_humidity"] + random.uniform(-5.0, 5.0), 1),
        "timestamp":     datetime.now().isoformat(timespec="seconds"),
    }


# ─── Spike Injector Thread ─────────────────────────────────────────────────────
def spike_injector():
    """Every SPIKE_INTERVAL seconds, pick SPIKE_COUNT random sensors to spike CO2."""
    global spike_sensor_ids
    while True:
        time.sleep(SPIKE_INTERVAL)
        chosen = random.sample(SENSORS, min(SPIKE_COUNT, len(SENSORS)))
        with spike_lock:
            spike_sensor_ids = {s["sensor_id"] for s in chosen}
        spike_info = ", ".join(f"{s['sensor_id']} ({s['zone']})" for s in chosen)
        print(f"\n[SIMULATOR] *** SPIKE INJECTED *** {len(chosen)} sensors spiking: {spike_info}")
        time.sleep(PUBLISH_INTERVAL + 1)   # spike lasts one publish cycle
        with spike_lock:
            spike_sensor_ids = set()
        print(f"[SIMULATOR]     Spikes cleared — all sensors back to normal.\n")


# ─── Main Publish Loop ─────────────────────────────────────────────────────────
def publish_loop(client):
    """Continuously publish readings for all 300 sensors."""
    cycle = 0
    while True:
        cycle += 1
        cycle_start = time.time()
        spike_count = 0
        alert_count = 0

        for sensor in SENSORS:
            reading   = generate_reading(sensor)
            topic     = f"smartcity/raw/air-quality/{sensor['sensor_id']}"
            payload   = json.dumps(reading)
            result    = client.publish(topic, payload, qos=1)
            # Don't wait for each publish individually at 300 nodes
            # Let paho-mqtt handle QoS 1 ACKs asynchronously

            if reading["co2_ppm"] >= CO2_SPIKE_MIN:
                spike_count += 1
            if reading["co2_ppm"] >= 1000:
                alert_count += 1

        elapsed = time.time() - cycle_start

        # Summary log line (instead of 300 individual lines)
        print(f"[SIMULATOR] Cycle {cycle:>4} @ {datetime.now().strftime('%H:%M:%S')} | "
              f"300 readings published in {elapsed:.2f}s | "
              f"Spiking: {spike_count} | Above threshold: {alert_count}")

        # Sleep remaining time in the interval
        sleep_time = max(0, PUBLISH_INTERVAL - elapsed)
        time.sleep(sleep_time)


# ─── Entry Point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 70)
    print("  SmartCity Prototype — Air Quality Sensor Simulator (300 Nodes)")
    print("=" * 70)
    print(f"  Sensors  : {len(SENSORS)} across {len(ZONE_PROFILES)} zones")
    print(f"  Interval : every {PUBLISH_INTERVAL}s")
    print(f"  Spikes   : {SPIKE_COUNT} sensors every ~{SPIKE_INTERVAL}s "
          f"(CO2 {CO2_SPIKE_MIN}–{CO2_SPIKE_MAX} ppm)")
    print(f"  Broker   : {BROKER}:{PORT}")
    print(f"  Topics   : smartcity/raw/air-quality/<sensor_id>")
    print("=" * 70)
    print("  Press Ctrl+C to stop.\n")

    try:
        client = create_mqtt_client()
        time.sleep(1)  # wait for connection

        # Start spike injector in background thread
        spike_thread = threading.Thread(target=spike_injector, daemon=True)
        spike_thread.start()

        # Start publishing
        publish_loop(client)

    except ConnectionRefusedError:
        print("\n[ERROR] Cannot connect to broker.")
        print("  Start Mosquitto first:")
        print('  "C:\\Program Files\\mosquitto\\mosquitto.exe" -c mosquitto.conf -v')
    except KeyboardInterrupt:
        print("\n[SIMULATOR] Stopped by user.")

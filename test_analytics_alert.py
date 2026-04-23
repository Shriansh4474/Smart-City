# test_analytics_alert.py — Phase 4 Verification
# Tests the Analytics and Alert pipeline:
# Test Publisher → SensorEvent (CO2=1600) → smartcity/sensor-events
# → AnalyticsService evaluates rules → AlertEvent → smartcity/alerts
# → AlertService uses Strategy Pattern → prints SMS/Email/Push

import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import json, time, threading
import paho.mqtt.client as mqtt

# Add directories to path
sys.path.insert(0, ".")
from gateway.adapter import SensorEvent
from analytics.analytics_service import AnalyticsService
from alert.alert_service import AlertService

BROKER = "localhost"
PORT = 1883
SENSOR_TOPIC = "smartcity/sensor-events"

def run_test_publisher():
    time.sleep(2)  # Wait for services to start
    
    pub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="test-phase4-pub")
    pub.connect(BROKER, PORT)
    pub.loop_start()
    
    print("\n[TEST] 1. Publishing NORMAL reading (CO2=450)")
    normal_event = SensorEvent(
        node_id="sensor-001", node_type="air-quality", protocol="MQTT",
        zone="Library", co2_ppm=450, temperature_c=22.0, humidity_pct=55.0,
        timestamp="2026-04-19T18:45:00", received_at="2026-04-19T18:45:01"
    )
    pub.publish(SENSOR_TOPIC, normal_event.to_json(), qos=1)
    time.sleep(2)
    
    print("\n[TEST] 2. Publishing WARNING reading (CO2=1100)")
    warning_event = SensorEvent(
        node_id="sensor-002", node_type="air-quality", protocol="MQTT",
        zone="Cafeteria", co2_ppm=1100, temperature_c=25.0, humidity_pct=60.0,
        timestamp="2026-04-19T18:45:05", received_at="2026-04-19T18:45:06"
    )
    pub.publish(SENSOR_TOPIC, warning_event.to_json(), qos=1)
    time.sleep(2)
    
    print("\n[TEST] 3. Publishing CRITICAL reading (CO2=1600)")
    critical_event = SensorEvent(
        node_id="sensor-003", node_type="air-quality", protocol="MQTT",
        zone="Lecture Hall A", co2_ppm=1600, temperature_c=24.0, humidity_pct=58.0,
        timestamp="2026-04-19T18:45:10", received_at="2026-04-19T18:45:11"
    )
    pub.publish(SENSOR_TOPIC, critical_event.to_json(), qos=1)
    time.sleep(2)

    pub.loop_stop()
    pub.disconnect()

if __name__ == "__main__":
    print("=" * 65)
    print("  SmartCity — Phase 4 Analytics & Alert Pipeline Test")
    print("=" * 65)
    
    analytics = AnalyticsService(BROKER, PORT)
    alert_svc = AlertService(BROKER, PORT)
    
    analytics.start()
    alert_svc.start()
    
    # Run test publisher in background
    sim_thread = threading.Thread(target=run_test_publisher, daemon=True)
    sim_thread.start()
    
    # Wait for test to complete
    time.sleep(10)
    
    analytics.stop()
    alert_svc.stop()
    
    stats = analytics.get_stats()
    print("\n" + "=" * 65)
    if stats["processed"] == 3 and stats["alerts"] == 2:
        print("  PHASE 4 PASSED - Analytics & Strategy Pattern working!")
        print(f"  Processed {stats['processed']}/3 events.")
        print(f"  Generated {stats['alerts']}/2 expected alerts (Warning + Critical).")
    else:
        print(f"  FAILED — Processed {stats['processed']}, Alerts {stats['alerts']}")
    print("=" * 65)

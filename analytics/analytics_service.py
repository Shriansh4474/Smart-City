# analytics/analytics_service.py
# Analytics & ML Service — SmartCity Prototype
#
# This service subscribes to the canonical sensor events topic.
# It evaluates business rules (e.g., CO2 > 1000ppm).
# When an anomaly is detected, it generates an AlertEvent and publishes it
# to the 'smartcity/alerts' topic for the Alert Service to consume.
#
# Data Flow:
#   MQTT 'smartcity/sensor-events' → Analytics Service
#   → Rule Evaluation → publish 'smartcity/alerts' (AlertEvent)

import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import os
import json
import time
from datetime import datetime
import paho.mqtt.client as mqtt

# Add the parent directory to the path so we can import from gateway and alert
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gateway.adapter import SensorEvent
from alert.strategies import AlertEvent

# ─── Configuration ─────────────────────────────────────────────────────────────
BROKER             = "localhost"
PORT               = 1883
INPUT_TOPIC        = "smartcity/sensor-events"
OUTPUT_ALERT_TOPIC = "smartcity/alerts"

CO2_WARNING_LIMIT  = 1000
CO2_CRITICAL_LIMIT = 1500

class AnalyticsService:
    def __init__(self, broker: str, port: int):
        self._broker = broker
        self._port = port
        self._events_processed = 0
        self._alerts_generated = 0
        
        self._client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id="analytics-service"
        )
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def start(self):
        self._client.connect(self._broker, self._port)
        self._client.loop_start()
        print(f"[ANALYTICS] Connected and listening on {INPUT_TOPIC}")

    def stop(self):
        self._client.loop_stop()
        self._client.disconnect()
        print("[ANALYTICS] Stopped.")

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            client.subscribe(INPUT_TOPIC, qos=1)
        else:
            print(f"[ANALYTICS] Connection failed: {reason_code}")

    def _on_message(self, client, userdata, msg):
        try:
            payload = msg.payload.decode("utf-8")
            data = json.loads(payload)
            event = SensorEvent(**data)
            self._events_processed += 1
            
            self._evaluate_rules(event)
        except Exception as e:
            print(f"[ANALYTICS] Error processing message: {e}")

    def _evaluate_rules(self, event: SensorEvent):
        if event.node_type != "air-quality":
            return
            
        co2 = event.co2_ppm
        alert = None
        
        if co2 >= CO2_CRITICAL_LIMIT:
            alert = AlertEvent(
                node_id=event.node_id,
                zone=event.zone,
                parameter="co2_ppm",
                measured_value=co2,
                threshold=CO2_CRITICAL_LIMIT,
                severity="CRITICAL",
                timestamp=datetime.now().isoformat(timespec="seconds"),
                message="Evacuate zone immediately. Ensure ventilation is active."
            )
        elif co2 >= CO2_WARNING_LIMIT:
            alert = AlertEvent(
                node_id=event.node_id,
                zone=event.zone,
                parameter="co2_ppm",
                measured_value=co2,
                threshold=CO2_WARNING_LIMIT,
                severity="WARNING",
                timestamp=datetime.now().isoformat(timespec="seconds"),
                message="Open windows or activate HVAC system."
            )
            
        if alert:
            self._alerts_generated += 1
            print(f"[ANALYTICS] Anomaly detected: {alert.zone} CO2={alert.measured_value}ppm -> {alert.severity}")
            self._publish_alert(alert)

    def _publish_alert(self, alert: AlertEvent):
        payload = alert.to_json()
        self._client.publish(OUTPUT_ALERT_TOPIC, payload, qos=1)

    def get_stats(self):
        return {
            "processed": self._events_processed,
            "alerts": self._alerts_generated
        }

if __name__ == "__main__":
    print("=" * 65)
    print("  SmartCity Prototype — Analytics Service")
    print("=" * 65)
    print(f"  Input  : {INPUT_TOPIC}")
    print(f"  Output : {OUTPUT_ALERT_TOPIC}")
    print("=" * 65)
    
    svc = AnalyticsService(BROKER, PORT)
    svc.start()
    
    try:
        while True:
            time.sleep(10)
    except KeyboardInterrupt:
        svc.stop()

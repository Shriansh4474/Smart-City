# alert/alert_service.py
# Alert & Notification Service — SmartCity Prototype
#
# This service subscribes to the 'smartcity/alerts' topic.
# When an AlertEvent is received, it uses the Strategy Pattern to dispatch
# the alert to the appropriate channels (SMS, Email, Push) based on
# hardcoded routing rules (simulating role-based routing).

import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import os
import time
import paho.mqtt.client as mqtt

# Add the parent directory to the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alert.strategies import AlertEvent, SMSStrategy, EmailStrategy, PushNotificationStrategy

# ─── Configuration ─────────────────────────────────────────────────────────────
BROKER      = "localhost"
PORT        = 1883
INPUT_TOPIC = "smartcity/alerts"

class AlertService:
    def __init__(self, broker: str, port: int):
        self._broker = broker
        self._port = port
        self._alerts_processed = 0
        
        # Instantiate strategies
        self._sms_strategy = SMSStrategy()
        self._email_strategy = EmailStrategy()
        self._push_strategy = PushNotificationStrategy()
        
        self._client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id="alert-service"
        )
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def start(self):
        self._client.connect(self._broker, self._port)
        self._client.loop_start()
        print(f"[ALERT-SVC] Connected and listening on {INPUT_TOPIC}")

    def stop(self):
        self._client.loop_stop()
        self._client.disconnect()
        print("[ALERT-SVC] Stopped.")

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            client.subscribe(INPUT_TOPIC, qos=1)
        else:
            print(f"[ALERT-SVC] Connection failed: {reason_code}")

    def _on_message(self, client, userdata, msg):
        try:
            event = AlertEvent.from_json(msg.payload)
            self._alerts_processed += 1
            
            print(f"\n[ALERT-SVC] === Processing Alert ID: {event.alert_id} ===")
            self._dispatch_alert(event)
            print("[ALERT-SVC] ========================================\n")
        except Exception as e:
            print(f"[ALERT-SVC] Error processing alert: {e}")

    def _dispatch_alert(self, alert: AlertEvent):
        """
        Strategy Pattern usage.
        Simulates resolving the required strategies based on severity and role.
        """
        if alert.severity == "CRITICAL":
            # Critical alerts go to everyone on all channels
            self._sms_strategy.send(alert, "Emergency_Responders")
            self._push_strategy.send(alert, "Campus_Users")
            self._email_strategy.send(alert, "City_Admin")
        else:
            # Warning alerts go to local maintenance and admin via email/push
            self._push_strategy.send(alert, "Maintenance")
            self._email_strategy.send(alert, "City_Admin")

if __name__ == "__main__":
    print("=" * 65)
    print("  SmartCity Prototype — Alert Service (Strategy Pattern)")
    print("=" * 65)
    print(f"  Input  : {INPUT_TOPIC}")
    print("=" * 65)
    
    svc = AlertService(BROKER, PORT)
    svc.start()
    
    try:
        while True:
            time.sleep(10)
    except KeyboardInterrupt:
        svc.stop()

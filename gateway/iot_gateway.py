# gateway/iot_gateway.py
# IoT Gateway Service — SmartCity Prototype
#
# The IoTGateway:
#   1. Registers one or more IoTProtocolAdapter instances (Adapter Pattern)
#   2. Calls connect() + listen() on each adapter
#   3. Receives normalised SensorEvent objects via callback (on_event_callback)
#   4. Re-publishes every SensorEvent as JSON to a canonical internal topic
#      (smartcity/sensor-events) so ALL downstream services receive the same format
#
# The Gateway never knows which protocol delivered the data.
# It only works through the IoTProtocolAdapter interface.
#
# Data Flow:
#   Simulator → MQTT Broker → MQTTAdapter.normalise() → SensorEvent
#   → IoTGateway.publish_event() → MQTT Broker → smartcity/sensor-events
#   → [Analytics, Dashboard API, Storage Writer subscribe to sensor-events]

import sys, io
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import time
import paho.mqtt.client as mqtt
from datetime import datetime

# Add parent dir to path so we can import from gateway/
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from adapter import IoTProtocolAdapter, MQTTAdapter, SensorEvent

# ─── Configuration ─────────────────────────────────────────────────────────────
BROKER               = "localhost"
PORT                 = 1883
RAW_TOPIC_PATTERN    = "smartcity/raw/air-quality/+"   # subscribe to all 10 sensors
NORMALISED_TOPIC     = "smartcity/sensor-events"        # publish canonical events here
CO2_ALERT_THRESHOLD  = 1000                             # ppm


# ─── IoT Gateway ───────────────────────────────────────────────────────────────
class IoTGateway:
    """
    Central gateway that:
    - Manages a registry of IoTProtocolAdapters (one per protocol)
    - Starts all adapters
    - Receives normalised SensorEvents from adapters via callback
    - Publishes normalised events to the internal event bus topic
    """

    def __init__(self, broker: str, port: int):
        self._adapters        = []          # list of registered IoTProtocolAdapter
        self._event_count     = 0
        self._alert_count     = 0

        # Internal publisher client — publishes normalised events downstream
        self._publisher = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id="iot-gateway-publisher"
        )
        self._publisher.on_connect = lambda c, u, f, rc, p: \
            print(f"[GATEWAY] Publisher connected to {broker}:{port}")
        self._publisher.connect(broker, port)
        self._publisher.loop_start()

    def register_adapter(self, adapter: IoTProtocolAdapter) -> None:
        """Register a new protocol adapter with the gateway."""
        self._adapters.append(adapter)
        print(f"[GATEWAY] Registered adapter: {adapter.protocol_name()}")

    def start_all(self) -> None:
        """Connect and start listening on all registered adapters."""
        print(f"[GATEWAY] Starting {len(self._adapters)} adapter(s)...")
        for adapter in self._adapters:
            adapter.connect()
            adapter.listen(on_event_callback=self._on_sensor_event)
        print(f"[GATEWAY] All adapters running. Listening for sensor data...\n")

    def stop_all(self) -> None:
        """Disconnect all adapters cleanly."""
        for adapter in self._adapters:
            adapter.disconnect()
        self._publisher.loop_stop()
        self._publisher.disconnect()
        print("[GATEWAY] All adapters stopped.")

    def _on_sensor_event(self, event: SensorEvent) -> None:
        """
        Callback invoked by an adapter whenever a normalised SensorEvent arrives.
        This is the core of the Adapter Pattern — the gateway only sees SensorEvent,
        never the raw protocol-specific payload.
        """
        self._event_count += 1
        is_alert = event.is_alert(CO2_ALERT_THRESHOLD)

        if is_alert:
            self._alert_count += 1

        # Log the event
        alert_tag = " <<< CO2 ALERT" if is_alert else ""
        print(f"[GATEWAY] #{self._event_count:>4} | {event.node_id} | "
              f"{event.zone:<20} | CO2={event.co2_ppm:>4}ppm | "
              f"T={event.temperature_c}C | "
              f"via {event.protocol}{alert_tag}")

        # Publish normalised event to internal event bus
        self.publish_event(event)

    def publish_event(self, event: SensorEvent) -> None:
        """Publish a canonical SensorEvent JSON to the internal event bus topic."""
        payload = event.to_json()
        result  = self._publisher.publish(NORMALISED_TOPIC, payload, qos=1)
        result.wait_for_publish()

    def stats(self) -> dict:
        return {
            "total_events": self._event_count,
            "total_alerts": self._alert_count,
        }


# ─── Entry Point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 65)
    print("  SmartCity Prototype — IoT Gateway Service (Adapter Pattern)")
    print("=" * 65)
    print(f"  Input  : {RAW_TOPIC_PATTERN}  (raw sensor topics)")
    print(f"  Output : {NORMALISED_TOPIC}  (canonical SensorEvent)")
    print(f"  Alert  : CO2 >= {CO2_ALERT_THRESHOLD} ppm")
    print("=" * 65)
    print("  Press Ctrl+C to stop.\n")

    gateway = IoTGateway(BROKER, PORT)

    # ── Register Adapters ──────────────────────────────────────────────────────
    # In production: also register CoAPAdapter, HTTPAdapter, LoRaWANAdapter here.
    # The gateway code below does NOT change — only new adapters are added.
    mqtt_adapter = MQTTAdapter(
        broker=BROKER,
        port=PORT,
        raw_topic_pattern=RAW_TOPIC_PATTERN
    )
    gateway.register_adapter(mqtt_adapter)

    # ── Start all adapters ────────────────────────────────────────────────────
    time.sleep(0.5)
    gateway.start_all()

    try:
        while True:
            time.sleep(30)
            s = gateway.stats()
            print(f"\n[GATEWAY] -- Stats -- Events: {s['total_events']} | "
                  f"Alerts triggered: {s['total_alerts']}\n")
    except KeyboardInterrupt:
        print("\n[GATEWAY] Shutting down...")
        gateway.stop_all()
        s = gateway.stats()
        print(f"[GATEWAY] Final stats — Events: {s['total_events']} | "
              f"Alerts: {s['total_alerts']}")

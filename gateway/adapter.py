# gateway/adapter.py
# IoT Protocol Adapter — Adapter Design Pattern
# SmartCity Prototype
#
# Defines the abstract IoTProtocolAdapter interface and the concrete MQTTAdapter.
# The IoTGateway only interacts with the abstract interface — it never knows which
# protocol is actually in use underneath. New protocols (CoAP, HTTP, LoRaWAN) would
# simply add a new concrete class implementing IoTProtocolAdapter.
#
# Canonical output schema (SensorEvent) is shared by all adapters, so all
# downstream services (Analytics, Dashboard, Storage) receive the same structure
# regardless of which IoT protocol the original node used.

import sys, io
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, asdict
from datetime import datetime


# ─── Canonical SensorEvent Schema ─────────────────────────────────────────────
# This is the unified internal format that ALL adapters must produce.
# Downstream services only ever see this — never the raw protocol payload.

@dataclass
class SensorEvent:
    node_id:       str    # e.g. "sensor-005"
    node_type:     str    # e.g. "air-quality"
    protocol:      str    # e.g. "MQTT", "CoAP", "HTTP", "LoRaWAN"
    zone:          str    # e.g. "Computer Lab"
    co2_ppm:       int    # CO2 concentration in parts per million
    temperature_c: float  # Temperature in Celsius
    humidity_pct:  float  # Relative humidity percentage
    timestamp:     str    # Original sensor timestamp (ISO 8601)
    received_at:   str    # When the Gateway received and normalised the event

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    def is_alert(self, threshold: int = 1000) -> bool:
        """Returns True if CO2 exceeds the safety threshold."""
        return self.co2_ppm >= threshold


# ─── Abstract Adapter Interface (Target Interface) ────────────────────────────
# All concrete protocol adapters MUST implement this interface.
# The IoTGateway depends only on this abstraction — never on concrete adapters.

class IoTProtocolAdapter(ABC):

    @abstractmethod
    def connect(self) -> None:
        """Establish connection to the protocol broker / endpoint."""
        pass

    @abstractmethod
    def listen(self, on_event_callback) -> None:
        """Start listening for incoming messages.
        Calls on_event_callback(SensorEvent) for each received message."""
        pass

    @abstractmethod
    def normalise(self, raw_data: bytes) -> SensorEvent:
        """Convert protocol-specific raw bytes into a canonical SensorEvent."""
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """Cleanly disconnect from the protocol broker / endpoint."""
        pass

    @abstractmethod
    def protocol_name(self) -> str:
        """Human-readable protocol identifier (e.g. 'MQTT', 'CoAP')."""
        pass


# ─── Concrete Adapter: MQTT ───────────────────────────────────────────────────
# Wraps paho-mqtt. Subscribes to raw sensor topics from the simulator.
# Normalises raw JSON payloads into SensorEvent objects.

import paho.mqtt.client as mqtt

class MQTTAdapter(IoTProtocolAdapter):

    def __init__(self, broker: str, port: int, raw_topic_pattern: str):
        """
        Args:
            broker:            MQTT broker host (e.g. 'localhost')
            port:              MQTT broker port (e.g. 1883)
            raw_topic_pattern: Wildcard topic to subscribe to.
                               e.g. 'smartcity/raw/air-quality/+'
        """
        self._broker            = broker
        self._port              = port
        self._raw_topic_pattern = raw_topic_pattern
        self._on_event_callback = None
        self._client            = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id="iot-gateway-mqtt-adapter"
        )
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    # ── IoTProtocolAdapter interface ──────────────────────────────────────────

    def protocol_name(self) -> str:
        return "MQTT"

    def connect(self) -> None:
        self._client.connect(self._broker, self._port)
        print(f"[MQTT-ADAPTER] Connected to {self._broker}:{self._port}")

    def listen(self, on_event_callback) -> None:
        self._on_event_callback = on_event_callback
        self._client.loop_start()
        print(f"[MQTT-ADAPTER] Listening on topic pattern: {self._raw_topic_pattern}")

    def normalise(self, raw_data: bytes) -> SensorEvent:
        """Parse raw MQTT JSON payload → canonical SensorEvent."""
        raw = json.loads(raw_data.decode("utf-8"))
        return SensorEvent(
            node_id       = raw["sensor_id"],
            node_type     = "air-quality",
            protocol      = "MQTT",
            zone          = raw["zone"],
            co2_ppm       = int(raw["co2_ppm"]),
            temperature_c = float(raw["temperature_c"]),
            humidity_pct  = float(raw["humidity_pct"]),
            timestamp     = raw["timestamp"],
            received_at   = datetime.now().isoformat(timespec="seconds"),
        )

    def disconnect(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()
        print("[MQTT-ADAPTER] Disconnected.")

    # ── Internal paho-mqtt callbacks ──────────────────────────────────────────

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            client.subscribe(self._raw_topic_pattern, qos=1)
            print(f"[MQTT-ADAPTER] Subscribed to: {self._raw_topic_pattern}")
        else:
            print(f"[MQTT-ADAPTER] Connection failed — code: {reason_code}")

    def _on_message(self, client, userdata, msg):
        try:
            event = self.normalise(msg.payload)
            if self._on_event_callback:
                self._on_event_callback(event)
        except (KeyError, json.JSONDecodeError) as e:
            print(f"[MQTT-ADAPTER] Failed to normalise message: {e} | raw: {msg.payload}")


# ─── Stub adapters (not implemented in prototype — shows extensibility) ────────
# In production, each of these would be a full implementation.

class CoAPAdapter(IoTProtocolAdapter):
    def protocol_name(self) -> str: return "CoAP"
    def connect(self)              : raise NotImplementedError("CoAP adapter not implemented in prototype")
    def listen(self, cb)           : raise NotImplementedError
    def normalise(self, raw)       : raise NotImplementedError
    def disconnect(self)           : raise NotImplementedError

class HTTPAdapter(IoTProtocolAdapter):
    def protocol_name(self) -> str: return "HTTP"
    def connect(self)              : raise NotImplementedError("HTTP adapter not implemented in prototype")
    def listen(self, cb)           : raise NotImplementedError
    def normalise(self, raw)       : raise NotImplementedError
    def disconnect(self)           : raise NotImplementedError

class LoRaWANAdapter(IoTProtocolAdapter):
    def protocol_name(self) -> str: return "LoRaWAN"
    def connect(self)              : raise NotImplementedError("LoRaWAN adapter not implemented in prototype")
    def listen(self, cb)           : raise NotImplementedError
    def normalise(self, raw)       : raise NotImplementedError
    def disconnect(self)           : raise NotImplementedError

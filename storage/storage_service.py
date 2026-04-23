# storage/storage_service.py
# Storage Service — SmartCity Prototype
#
# Subscribes to the canonical 'smartcity/sensor-events' topic and
# writes all received events to a local SQLite database for historical queries.
# This simulates the real architecture's InfluxDB time-series storage.
#
# Optimised for 300-node throughput:
#   - Persistent SQLite connection with WAL mode
#   - Batch inserts (flush every 50 messages or every 1 second)
#   - Periodic summary logging (not per-message)

import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import os
import json
import sqlite3
import time
import threading
import paho.mqtt.client as mqtt

# Add the parent directory to the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gateway.adapter import SensorEvent

# ─── Configuration ─────────────────────────────────────────────────────────────
BROKER      = "localhost"
PORT        = 1883
INPUT_TOPIC = "smartcity/sensor-events"
DB_PATH     = os.path.join(os.path.dirname(__file__), "smartcity_history.db")

BATCH_SIZE       = 50   # flush after this many buffered records
FLUSH_INTERVAL   = 1.0  # flush at least every N seconds
LOG_EVERY        = 100   # print a summary line every N records saved

class StorageService:
    def __init__(self, broker: str, port: int, db_path: str):
        self._broker = broker
        self._port = port
        self._db_path = db_path
        self._records_saved = 0

        # Persistent connection + WAL mode for concurrent read/write
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._init_db()

        # Batch buffer
        self._buffer = []
        self._buffer_lock = threading.Lock()

        # Periodic flush thread
        self._flush_thread = threading.Thread(target=self._periodic_flush, daemon=True)
        self._flush_thread.start()

        self._client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id="storage-service"
        )
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def _init_db(self):
        cursor = self._conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS sensor_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                node_id TEXT,
                node_type TEXT,
                protocol TEXT,
                zone TEXT,
                co2_ppm INTEGER,
                temperature_c REAL,
                humidity_pct REAL,
                timestamp TEXT,
                received_at TEXT
            )
        ''')
        # Index for common queries (zone-based lookups, time ordering)
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_zone_received
            ON sensor_data(zone, received_at)
        ''')
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_received_at
            ON sensor_data(received_at)
        ''')
        self._conn.commit()
        print(f"[STORAGE-SVC] Database initialized at {self._db_path} (WAL mode)")

    def start(self):
        self._client.connect(self._broker, self._port)
        self._client.loop_start()
        print(f"[STORAGE-SVC] Connected and listening on {INPUT_TOPIC}")

    def stop(self):
        # Flush remaining buffer
        self._flush_buffer()
        self._client.loop_stop()
        self._client.disconnect()
        self._conn.close()
        print(f"[STORAGE-SVC] Stopped. Total records saved: {self._records_saved}")

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            client.subscribe(INPUT_TOPIC, qos=1)
        else:
            print(f"[STORAGE-SVC] Connection failed: {reason_code}")

    def _on_message(self, client, userdata, msg):
        try:
            payload = msg.payload.decode("utf-8")
            data = json.loads(payload)
            event = SensorEvent(**data)

            with self._buffer_lock:
                self._buffer.append(event)
                if len(self._buffer) >= BATCH_SIZE:
                    self._flush_buffer()

        except Exception as e:
            print(f"[STORAGE-SVC] Error processing message: {e}")

    def _periodic_flush(self):
        """Background thread that flushes the buffer every FLUSH_INTERVAL seconds."""
        while True:
            time.sleep(FLUSH_INTERVAL)
            with self._buffer_lock:
                if self._buffer:
                    self._flush_buffer()

    def _flush_buffer(self):
        """Write all buffered events to SQLite in a single transaction."""
        if not self._buffer:
            return

        batch = self._buffer[:]
        self._buffer.clear()

        try:
            cursor = self._conn.cursor()
            cursor.executemany('''
                INSERT INTO sensor_data
                (node_id, node_type, protocol, zone, co2_ppm, temperature_c, humidity_pct, timestamp, received_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', [
                (e.node_id, e.node_type, e.protocol, e.zone,
                 e.co2_ppm, e.temperature_c, e.humidity_pct,
                 e.timestamp, e.received_at)
                for e in batch
            ])
            self._conn.commit()
            self._records_saved += len(batch)

            # Periodic summary logging
            if self._records_saved % LOG_EVERY < len(batch):
                print(f"[STORAGE-SVC] Batch saved: {len(batch)} records | "
                      f"Total: {self._records_saved}")
        except Exception as e:
            print(f"[STORAGE-SVC] Batch write error: {e}")

if __name__ == "__main__":
    print("=" * 65)
    print("  SmartCity Prototype — Storage Service (SQLite, Batch Mode)")
    print("=" * 65)
    print(f"  Batch size : {BATCH_SIZE} records")
    print(f"  Flush every: {FLUSH_INTERVAL}s")
    print("=" * 65)

    svc = StorageService(BROKER, PORT, DB_PATH)
    svc.start()

    try:
        while True:
            time.sleep(10)
    except KeyboardInterrupt:
        svc.stop()

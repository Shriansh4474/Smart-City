# dashboard_api/dashboard_api.py
# Dashboard API Service — SmartCity Prototype
#
# FastAPI application that provides:
# 1. Static file serving for the frontend (HTML/CSS/JS)
# 2. REST API endpoints for fetching historical data from SQLite
# 3. WebSocket endpoint for streaming real-time sensor events to the browser
#
# The service itself runs an MQTT client in the background to subscribe
# to 'smartcity/sensor-events' and 'smartcity/alerts' and forwards those
# events to connected WebSocket clients.
#
# Optimised for 300-node operation:
#   - Zone-aggregated history endpoint for chart data
#   - Stats summary endpoint
#   - Zone-filtered history queries

import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import os
import json
import sqlite3
import asyncio
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
import paho.mqtt.client as mqtt

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ─── Configuration ─────────────────────────────────────────────────────────────
BROKER       = "localhost"
PORT         = 1883
SENSOR_TOPIC = "smartcity/sensor-events"
ALERT_TOPIC  = "smartcity/alerts"
DB_PATH      = os.path.join(os.path.dirname(os.path.dirname(__file__)), "storage", "smartcity_history.db")

app = FastAPI(title="SmartCity Dashboard API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Connection Manager for WebSockets ───────────────────────────────────────
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        print(f"[API] New WebSocket connection. Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
        print(f"[API] WebSocket disconnected. Total: {len(self.active_connections)}")

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception as e:
                print(f"[API] Error sending to WS client: {e}")

manager = ConnectionManager()


# ─── MQTT Background Client (Batched for 300-node scale) ──────────────────────
import threading

mqtt_client = None
sensor_buffer = []
sensor_buffer_lock = threading.Lock()
BATCH_INTERVAL = 3.0
_event_loop = None  # store reference to the main asyncio event loop

def on_mqtt_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        client.subscribe([(SENSOR_TOPIC, 1), (ALERT_TOPIC, 1)])
        print(f"[API] Connected to MQTT broker and subscribed to topics")
    else:
        print(f"[API] MQTT connection failed: {reason_code}")

def on_mqtt_message(client, userdata, msg):
    """Called from the MQTT thread for every incoming message."""
    try:
        payload = msg.payload.decode("utf-8")
        topic = msg.topic
        data = json.loads(payload)

        if topic == ALERT_TOPIC:
            # Alerts are forwarded immediately
            ws_msg = json.dumps({"type": "alert", "data": data})
            if _event_loop:
                asyncio.run_coroutine_threadsafe(manager.broadcast(ws_msg), _event_loop)
        else:
            # Sensor events are buffered
            with sensor_buffer_lock:
                sensor_buffer.append(data)
    except Exception as e:
        print(f"[API] Error in on_mqtt_message: {e}")

async def _do_flush():
    """Flush the sensor buffer and broadcast to WebSocket clients."""
    try:
        with sensor_buffer_lock:
            if not sensor_buffer:
                return
            batch = sensor_buffer[:]
            sensor_buffer.clear()

        if manager.active_connections and batch:
            ws_msg = json.dumps({"type": "sensor_batch", "data": batch})
            await manager.broadcast(ws_msg)
            print(f"[API] Broadcast batch: {len(batch)} events to {len(manager.active_connections)} client(s)")
    except Exception as e:
        print(f"[API] Flush error: {e}")

def _schedule_flush(loop):
    """Schedule the next flush cycle."""
    async def flush_and_reschedule():
        await _do_flush()
        # Schedule next flush
        loop.call_later(BATCH_INTERVAL, lambda: asyncio.ensure_future(flush_and_reschedule()))

    loop.call_later(BATCH_INTERVAL, lambda: asyncio.ensure_future(flush_and_reschedule()))

@app.on_event("startup")
async def startup_event():
    global mqtt_client, _event_loop

    _event_loop = asyncio.get_running_loop()

    mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="dashboard-api")
    mqtt_client.on_connect = on_mqtt_connect
    mqtt_client.on_message = on_mqtt_message

    try:
        mqtt_client.connect(BROKER, PORT)
        mqtt_client.loop_start()
        print(f"[API] MQTT client started")
    except Exception as e:
        print(f"[API] Failed to start MQTT client: {e}")

    # Start periodic flush
    _schedule_flush(_event_loop)
    print(f"[API] Batch flush scheduled every {BATCH_INTERVAL}s")

@app.on_event("shutdown")
async def shutdown_event():
    if mqtt_client:
        mqtt_client.loop_stop()
        mqtt_client.disconnect()


# ─── REST Endpoints ────────────────────────────────────────────────────────────

def get_db_connection():
    # If DB doesn't exist yet, we'll get an error, but that's fine for the prototype
    # It just means the storage service hasn't written anything yet
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn
    except Exception as e:
        print(f"[API] DB connection error: {e}")
        return None

@app.get("/api/history")
async def get_history(limit: int = 100, zone: Optional[str] = None):
    """Fetch the latest historical sensor readings from SQLite.
    Optionally filter by zone name."""
    conn = get_db_connection()
    if not conn:
        return {"error": "Database not available"}

    try:
        cursor = conn.cursor()
        if zone:
            cursor.execute(
                "SELECT * FROM sensor_data WHERE zone = ? ORDER BY id DESC LIMIT ?",
                (zone, limit)
            )
        else:
            cursor.execute(
                "SELECT * FROM sensor_data ORDER BY id DESC LIMIT ?",
                (limit,)
            )
        rows = cursor.fetchall()

        # Convert to dicts and reverse so they are chronological for charts
        result = [dict(row) for row in rows]
        result.reverse()
        return result
    except Exception as e:
        return {"error": str(e)}
    finally:
        conn.close()


@app.get("/api/history/zones")
async def get_zone_history(limit: int = 30):
    """Return zone-aggregated averages over the most recent readings.
    Groups by zone and time bucket, returns avg CO2, temp, humidity per zone.
    Used by the frontend chart to plot 30 zone lines instead of 300 sensor lines."""
    conn = get_db_connection()
    if not conn:
        return {"error": "Database not available"}

    try:
        cursor = conn.cursor()
        # Get the latest N distinct received_at timestamps (each cycle produces one timestamp)
        # Then aggregate by zone for each timestamp
        cursor.execute('''
            SELECT zone,
                   received_at,
                   ROUND(AVG(co2_ppm), 0) as avg_co2,
                   ROUND(AVG(temperature_c), 1) as avg_temp,
                   ROUND(AVG(humidity_pct), 1) as avg_humidity,
                   COUNT(*) as sensor_count,
                   MAX(co2_ppm) as max_co2
            FROM sensor_data
            WHERE id IN (
                SELECT id FROM sensor_data
                ORDER BY id DESC
                LIMIT ?
            )
            GROUP BY zone, SUBSTR(received_at, 1, 19)
            ORDER BY received_at ASC, zone ASC
        ''', (limit * 300,))  # limit × 300 sensors to cover 'limit' cycles

        rows = cursor.fetchall()
        result = [dict(row) for row in rows]
        return result
    except Exception as e:
        return {"error": str(e)}
    finally:
        conn.close()


@app.get("/api/stats")
async def get_stats():
    """Return summary statistics: total sensors seen, zone count, avg CO2, etc."""
    conn = get_db_connection()
    if not conn:
        return {"error": "Database not available"}

    try:
        cursor = conn.cursor()

        # Overall stats from the most recent cycle of readings
        cursor.execute('''
            SELECT COUNT(DISTINCT node_id) as total_sensors,
                   COUNT(DISTINCT zone) as total_zones,
                   ROUND(AVG(co2_ppm), 0) as avg_co2,
                   MAX(co2_ppm) as max_co2,
                   ROUND(AVG(temperature_c), 1) as avg_temp,
                   COUNT(*) as total_records
            FROM sensor_data
        ''')
        row = cursor.fetchone()
        stats = dict(row) if row else {}

        # Count recent alerts (CO2 >= 1000 in last 100 readings)
        cursor.execute('''
            SELECT COUNT(*) as alert_readings
            FROM (SELECT co2_ppm FROM sensor_data ORDER BY id DESC LIMIT 300)
            WHERE co2_ppm >= 1000
        ''')
        alert_row = cursor.fetchone()
        stats["recent_alerts"] = dict(alert_row)["alert_readings"] if alert_row else 0

        return stats
    except Exception as e:
        return {"error": str(e)}
    finally:
        conn.close()


# ─── WebSocket Endpoint ────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # We just need to keep the connection open to send data from MQTT
            # But we can also receive messages if needed (e.g. ping/pong)
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)


# ─── Static File Serving ───────────────────────────────────────────────────────

frontend_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")

@app.get("/")
async def get_index():
    return FileResponse(os.path.join(frontend_dir, "index.html"))

# Mount static files (CSS, JS)
app.mount("/static", StaticFiles(directory=frontend_dir), name="static")

# Run via: uvicorn dashboard_api.dashboard_api:app --reload

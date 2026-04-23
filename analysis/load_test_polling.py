# analysis/load_test_polling.py
# HTTP Polling Architecture — Load Test
# SmartCity Prototype
#
# Simulates what the architecture would look like WITHOUT event-driven messaging:
# a client polling an HTTP endpoint at fixed intervals to get sensor data.
#
# Measures:
#   1. Response time per request (ms)
#   2. Effective throughput (requests that return NEW data vs. stale data)
#   3. Total bandwidth wasted on stale reads
#
# This data is compared to the MQTT results to justify the ADR for Event-Driven
# Architecture in the Task 4 Analysis Report.

import sys, os
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import json
import time
import threading
import statistics
import random
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.request import urlopen
from urllib.error import URLError

POLLING_SERVER_PORT = 19876   # Use an unusual port to avoid conflicts
SERVER_HOST         = "127.0.0.1"

# ─── Simulated HTTP Sensor Server ─────────────────────────────────────────────
# This simulates a simple REST endpoint that returns the latest sensor reading.
# The data only changes every 5 seconds (matching the simulator's publish interval).

_server_sensor_data = {
    "sensor_id": "sensor-001",
    "zone": "Main Library",
    "co2_ppm": 420,
    "temperature_c": 22.0,
    "humidity_pct": 55.0,
    "timestamp": "2026-04-20T10:00:00"
}
_last_data_change_time = time.time()
_SENSOR_UPDATE_INTERVAL = 5.0   # sensor data updates every 5 seconds (like the simulator)


class SensorPollingHandler(BaseHTTPRequestHandler):
    """Simulates a simple REST API endpoint that returns latest sensor data."""
    
    def do_GET(self):
        global _server_sensor_data, _last_data_change_time
        
        # Simulate sensor data updating every 5 seconds
        if time.time() - _last_data_change_time >= _SENSOR_UPDATE_INTERVAL:
            _server_sensor_data["co2_ppm"] = random.randint(380, 850)
            _server_sensor_data["temperature_c"] = round(random.uniform(20, 27), 1)
            _server_sensor_data["timestamp"] = f"2026-04-20T10:{int(time.time()) % 60:02d}:00"
            _last_data_change_time = time.time()
        
        response = json.dumps(_server_sensor_data).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(response))
        self.end_headers()
        self.wfile.write(response)

    def log_message(self, format, *args):
        pass  # suppress default HTTP server logging


def start_polling_server():
    """Start the HTTP polling server in a background thread."""
    server = HTTPServer((SERVER_HOST, POLLING_SERVER_PORT), SensorPollingHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


# ─── Polling Client ────────────────────────────────────────────────────────────

def run_polling_test(poll_interval_s: float, total_duration_s: float, label: str) -> dict:
    """
    Run a polling client that polls the sensor HTTP endpoint at `poll_interval_s`
    intervals for `total_duration_s` seconds.

    Returns:
        dict with response time stats and stale data percentage
    """
    print(f"\n[HTTP-TEST] Running: {label} "
          f"(poll every {poll_interval_s}s for {total_duration_s}s)")

    url = f"http://{SERVER_HOST}:{POLLING_SERVER_PORT}/sensor"
    response_times_ms = []
    stale_reads = 0
    total_reads = 0
    last_co2 = None
    errors = 0

    end_time = time.time() + total_duration_s

    while time.time() < end_time:
        request_start = time.perf_counter()
        try:
            with urlopen(url, timeout=5) as resp:
                data = json.loads(resp.read().decode())
                request_end = time.perf_counter()
                
                latency_ms = (request_end - request_start) * 1000
                response_times_ms.append(latency_ms)
                total_reads += 1
                
                # Check if data changed since last poll
                if last_co2 is not None and data["co2_ppm"] == last_co2:
                    stale_reads += 1  # data hasn't changed → this poll is "wasted"
                last_co2 = data["co2_ppm"]

        except (URLError, Exception) as e:
            errors += 1
            
        time.sleep(poll_interval_s)

    # ── Metrics ───────────────────────────────────────────────────────────────
    stale_pct     = round((stale_reads / total_reads * 100), 1) if total_reads > 0 else 0
    throughput    = total_reads / total_duration_s
    avg_latency   = round(statistics.mean(response_times_ms), 2)   if response_times_ms else 0
    median_latency = round(statistics.median(response_times_ms), 2) if response_times_ms else 0
    p95_latency   = round(sorted(response_times_ms)[int(len(response_times_ms) * 0.95)], 2) \
                    if response_times_ms else 0
    max_latency   = round(max(response_times_ms), 2) if response_times_ms else 0

    # "Effective" response time = time a consumer waits for NEW data
    # In the worst case this equals the full poll interval (if event just missed the last poll)
    effective_latency_ms = poll_interval_s * 1000 / 2  # avg wait = half poll interval

    result = {
        "label":                   label,
        "poll_interval_s":         poll_interval_s,
        "total_duration_s":        total_duration_s,
        "total_reads":             total_reads,
        "stale_reads":             stale_reads,
        "stale_pct":               stale_pct,
        "errors":                  errors,
        "avg_response_time_ms":    avg_latency,
        "median_response_time_ms": median_latency,
        "p95_response_time_ms":    p95_latency,
        "max_response_time_ms":    max_latency,
        "effective_event_latency_ms": effective_latency_ms,  # avg time to detect a change
        "throughput_req_per_s":    round(throughput, 1),
    }

    print(f"  Total Reads      : {result['total_reads']}")
    print(f"  Stale Reads      : {result['stale_reads']} ({result['stale_pct']}%)")
    print(f"  Avg HTTP Latency : {result['avg_response_time_ms']} ms")
    print(f"  P95 HTTP Latency : {result['p95_response_time_ms']} ms")
    print(f"  Eff. Event Lag   : ~{result['effective_event_latency_ms']:.0f} ms "
          f"(avg wait for new data)")
    print(f"  Throughput       : {result['throughput_req_per_s']} req/s")

    return result


def run_all_polling_tests() -> list:
    print("=" * 60)
    print("  HTTP Polling Architecture — Load Tests")
    print("=" * 60)
    
    print("\n  Starting HTTP sensor server...")
    server = start_polling_server()
    time.sleep(0.5)
    print(f"  HTTP server running on port {POLLING_SERVER_PORT}")

    # Test at different polling intervals
    test_configs = [
        (0.5,  15, "Fast Poll  (0.5s interval)"),
        (1.0,  20, "Normal Poll (1s interval)"),
        (2.0,  20, "Slow Poll   (2s interval)"),
        (5.0,  25, "Very Slow Poll (5s interval)"),
    ]

    results = []
    for interval, duration, label in test_configs:
        r = run_polling_test(interval, duration, label)
        results.append(r)
        time.sleep(0.5)

    server.shutdown()
    return results


if __name__ == "__main__":
    results = run_all_polling_tests()
    print("\n[HTTP-TEST] All tests complete.")

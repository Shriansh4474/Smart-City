# analysis/load_test_mqtt.py
# MQTT Event-Driven Architecture — Load Test
# SmartCity Prototype
#
# Measures:
#   1. End-to-end latency  (time from publish to subscriber receipt)
#   2. Throughput          (messages successfully received per second)
#
# Test levels: 10, 50, 100, 500 messages
# Output: list of (latency_ms, throughput_msgs_per_sec) tuples

import sys, os
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json
import time
import threading
import statistics
import paho.mqtt.client as mqtt

BROKER    = "localhost"
PORT      = 1883
TEST_TOPIC = "smartcity/load-test"


def run_mqtt_load_test(message_count: int, label: str = "") -> dict:
    """
    Publish `message_count` messages and measure latency/throughput.
    
    Returns:
        dict with keys: count, avg_latency_ms, min_latency_ms, max_latency_ms,
                        throughput_msg_per_sec, success_rate_pct
    """
    print(f"\n[MQTT-TEST] Running: {label} ({message_count} messages)")

    latencies_ms = []
    receive_times = {}
    publish_times = {}
    receive_event = threading.Event()

    # ── Subscriber ────────────────────────────────────────────────────────────
    def on_connect_sub(client, userdata, flags, rc, props):
        client.subscribe(TEST_TOPIC, qos=1)

    def on_message(client, userdata, msg):
        recv_time = time.perf_counter()
        try:
            data = json.loads(msg.payload.decode())
            seq = data["seq"]
            receive_times[seq] = recv_time
            if len(receive_times) >= message_count:
                receive_event.set()
        except Exception:
            pass

    sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="lt-subscriber")
    sub.on_connect = on_connect_sub
    sub.on_message = on_message
    sub.connect(BROKER, PORT)
    sub.loop_start()
    time.sleep(0.5)  # wait for subscription

    # ── Publisher ─────────────────────────────────────────────────────────────
    pub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="lt-publisher")
    pub.connect(BROKER, PORT)
    pub.loop_start()

    test_start = time.perf_counter()

    for seq in range(message_count):
        publish_time = time.perf_counter()
        payload = json.dumps({
            "seq": seq,
            "sensor_id": f"sensor-{(seq % 10) + 1:03d}",
            "co2_ppm": 420 + (seq % 300),
            "publish_ts": publish_time
        })
        pub.publish(TEST_TOPIC, payload, qos=1)
        publish_times[seq] = publish_time

    # Wait for all messages to arrive (max 15 seconds)
    receive_event.wait(timeout=15)
    test_end = time.perf_counter()

    # ── Cleanup ───────────────────────────────────────────────────────────────
    sub.loop_stop()
    sub.disconnect()
    pub.loop_stop()
    pub.disconnect()

    # ── Compute metrics ───────────────────────────────────────────────────────
    received_count = len(receive_times)
    
    for seq, recv_t in receive_times.items():
        if seq in publish_times:
            latency = (recv_t - publish_times[seq]) * 1000  # ms
            latencies_ms.append(latency)

    total_time = test_end - test_start
    throughput  = received_count / total_time if total_time > 0 else 0

    result = {
        "label":               label,
        "count":               message_count,
        "received":            received_count,
        "success_rate_pct":    round((received_count / message_count) * 100, 1),
        "total_time_s":        round(total_time, 3),
        "avg_latency_ms":      round(statistics.mean(latencies_ms), 2) if latencies_ms else 0,
        "median_latency_ms":   round(statistics.median(latencies_ms), 2) if latencies_ms else 0,
        "min_latency_ms":      round(min(latencies_ms), 2) if latencies_ms else 0,
        "max_latency_ms":      round(max(latencies_ms), 2) if latencies_ms else 0,
        "p95_latency_ms":      round(sorted(latencies_ms)[int(len(latencies_ms) * 0.95)], 2) if latencies_ms else 0,
        "throughput_msg_per_s": round(throughput, 1),
    }

    print(f"  Received    : {result['received']}/{result['count']} "
          f"({result['success_rate_pct']}%)")
    print(f"  Avg Latency : {result['avg_latency_ms']} ms")
    print(f"  P95 Latency : {result['p95_latency_ms']} ms")
    print(f"  Throughput  : {result['throughput_msg_per_s']} msg/s")

    return result


def run_all_mqtt_tests() -> list:
    print("=" * 60)
    print("  MQTT Event-Driven Architecture — Load Tests")
    print("=" * 60)

    test_configs = [
        (10,  "Light Load"),
        (50,  "Medium Load"),
        (100, "High Load"),
        (500, "Stress Load"),
    ]

    results = []
    for count, label in test_configs:
        r = run_mqtt_load_test(count, label)
        results.append(r)
        time.sleep(1)  # brief pause between runs

    return results


if __name__ == "__main__":
    results = run_all_mqtt_tests()
    print("\n[MQTT-TEST] All tests complete.")

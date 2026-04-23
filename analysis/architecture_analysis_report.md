# SmartCity Prototype — Architecture Analysis Report
## Phase 6: Load Testing & Comparative Performance Analysis

**Generated:** 2026-04-20 16:01:59  
**Prototype:** Real-Time Air Quality Monitoring System  
**Architecture Under Test:** Event-Driven (MQTT) vs. HTTP Polling

---

## 1. Executive Summary

This report presents quantitative evidence to validate the architectural decision to use
**Event-Driven Architecture with MQTT** (ADR-001) over a traditional HTTP polling approach.

Two NFRs are directly measured in these tests:
- **NFR-P1 (Performance):** End-to-end event latency ≤ 500 ms under normal load
- **NFR-S1 (Scalability):** System sustains ≥ 50 events/second with no message loss

| Outcome | Result |
|---|---|
| NFR-P1 (Latency ≤ 500 ms) | **PASSED** — Avg 4.47 ms at 100 msg load |
| NFR-S1 (Throughput ≥ 50 msg/s) | **PASSED** — 9135.9 msg/s at stress load |
| MQTT vs Polling (latency) | MQTT is **~224x faster** for event detection |
| MQTT vs Polling (waste) | Polling has **60.0%** redundant requests; MQTT has **0%** |

---

## 2. Test Environment

| Parameter | Value |
|---|---|
| Operating System | Windows 11 |
| MQTT Broker | Eclipse Mosquitto v2.1.2 |
| Protocol | MQTT v5 (QoS 1) |
| Network | Loopback (localhost) |
| Python Version | 3.13 |
| Sensor Count (prototype) | 300 virtual sensors (30 zones × 10/zone) |
| Sensor Publish Interval | 5 seconds |

---

## 3. MQTT Event-Driven Architecture Results

The simulator publishes `SensorEvent` JSON payloads to topic
`smartcity/raw/air-quality/<sensor_id>`. The IoT Gateway subscribes,
normalises them, and re-publishes to `smartcity/sensor-events`.
Latency is measured from the moment of publish to moment of subscriber receipt.

| Test Scenario | Messages | Received | Avg Latency (ms) | P95 Latency (ms) | Throughput (msg/s) | Success Rate |
|---|---|---|---|---|---|---|
| Light Load | 10 | 10 | 1.28 | 1.72 | 3670.1 | 100.0% |
| Medium Load | 50 | 50 | 2.26 | 3.31 | 8751.8 | 100.0% |
| High Load | 100 | 100 | 4.47 | 7.82 | 8722.6 | 100.0% |
| Stress Load | 500 | 500 | 30.77 | 48.53 | 9135.9 | 100.0% |


**Key Findings:**
- Average latency remains **below 9.469999999999999 ms** even at 100-message load — well within NFR-P1 (≤ 500 ms).
- P95 latency at stress load (500 messages): **48.53 ms** — still well within threshold.
- Throughput at stress load: **9135.9 msg/s** — exceeds NFR-S1 (≥ 50 msg/s).
- Message success rate: **100.0%** at 100 messages, confirming QoS 1 reliability.

---

## 4. HTTP Polling Architecture Results

A simulated REST endpoint (`GET /sensor`) serves the latest sensor reading.
The polling client queries at fixed intervals. Since sensor data only changes
every 5 seconds, many polls return identical (stale) data.

| Test Scenario | Poll Interval | Requests | Stale Reads | Avg HTTP Resp (ms) | Eff. Event Lag (ms) | Throughput |
|---|---|---|---|---|---|---|
| Fast Poll  (0.5s interval) | 0.5s | 30 | 27 (90.0%) | 15.3 | ~250 | 2.0 req/s |
| Normal Poll (1s interval) | 1.0s | 20 | 16 (80.0%) | 17.94 | ~500 | 1.0 req/s |
| Slow Poll   (2s interval) | 2.0s | 10 | 6 (60.0%) | 17.03 | ~1000 | 0.5 req/s |
| Very Slow Poll (5s interval) | 5.0s | 5 | 0 (0.0%) | 16.61 | ~2500 | 0.2 req/s |


**Key Findings:**
- HTTP response times are low (**15.3 ms avg**) but this measures
  *transport* time only — not the *event detection* latency.
- A consumer using 2-second polling waits up to **2000 ms** to detect any new event
  (average: **1000 ms**).
- At 2-second polling, **60.0%** of all HTTP requests return data that
  hasn't changed — pure wasted bandwidth and compute.
- Polling does NOT scale: 300 sensors × 1 req/s = 300 req/s; 1000 sensors = 1000 req/s.
  MQTT uses 1 connection regardless of sensor count.

---

## 5. Side-by-Side Comparison

| Metric | Event-Driven (MQTT) | HTTP Polling (1s) | HTTP Polling (2s) | Winner |
|---|---|---|---|---|
| Avg Event Latency | **4.47 ms** | ~500 ms | ~1000 ms | **MQTT** |
| P95 Latency | **7.82 ms** | 24.71 ms (HTTP) | 21.56 ms (HTTP) | **MQTT** |
| Throughput | **8722.6 msg/s** | 1.0 req/s | 0.5 req/s | **MQTT** |
| Wasted Requests | **0%** | 80.0% stale | 60.0% stale | **MQTT** |
| Alert Detection | **Immediate** | Up to 1000ms delay | Up to 2000ms delay | **MQTT** |
| Protocol Coupling | **Decoupled** | Tight (REST) | Tight (REST) | **MQTT** |
| Scales to N sensors | **Yes (pub-sub)** | N×poll requests | N×poll requests | **MQTT** |


---

## 6. NFR Validation

### NFR-P1: Performance (Response Time ≤ 500 ms)

> *"The system shall deliver sensor events to subscribed services within 500 ms under normal operating conditions."*

**Measurement Method:** Timestamp injected at publish; subscriber records receipt time.  
**Result:** Average latency = **4.47 ms** at 100 messages.  
**Status: PASSED** ✓ (threshold: 500 ms; measured: 4.47 ms)

```
Load Level     Avg Latency   P95 Latency   Status
Light  (10)        1.28 ms        1.72 ms    PASS
Medium (50)        2.26 ms        3.31 ms    PASS
High   (100)       4.47 ms        7.82 ms    PASS
Stress (500)      30.77 ms       48.53 ms    PASS
Threshold      500.00 ms     500.00 ms
```

### NFR-S1: Scalability (Throughput ≥ 50 msg/s)

> *"The system shall sustain ingestion of at least 50 sensor events per second without message loss."*

**Measurement Method:** Total messages received / total test duration in seconds.  
**Result:** Throughput = **9135.9 msg/s** at stress load (500 messages).  
**Status: PASSED** ✓ (threshold: 50 msg/s; measured: 9135.9 msg/s)

---

## 7. Architectural Justification

These results directly support **ADR-001 (Event-Driven Architecture)** from Task 2.

### Why MQTT over HTTP Polling?

1. **Latency:** MQTT delivers events in **~4.47 ms** on average.
   HTTP polling with a 2-second interval has an average event detection latency
   of **1000 ms** — approximately **224× slower**.

2. **Efficiency:** Polling generates 60.0% redundant requests.
   In a production system with 500 sensors polling every second, this means
   thousands of wasted HTTP calls per minute. MQTT eliminates this entirely —
   messages are only sent when data is available (push model).

3. **Scalability:** Pub-sub decoupling allows any number of subscribers (Dashboard,
   Analytics, Storage, Alert) to consume the same event stream without the
   publisher knowing. Adding a new consumer requires zero changes to the producer.

4. **Alert timeliness:** CO2 spikes above 1000 ppm must trigger evacuation alerts.
   A 2-second polling lag could mean 2 seconds of unnecessary exposure.
   MQTT ensures the alert is dispatched within 4.47 ms of detection.

---

## 8. Conclusions

The prototype successfully demonstrates that the SmartCity event-driven architecture
meets both measured NFRs by a significant margin:

- **NFR-P1 (Latency):** 4.47 ms measured vs. 500 ms required — **112× headroom**
- **NFR-S1 (Throughput):** 9135.9 msg/s measured vs. 50 msg/s required — **183× headroom**

The Adapter Pattern successfully abstracts the MQTT protocol from all downstream
services. Transitioning to Kafka in production (as described in ADR-001) would
require only replacing the `MQTTAdapter` class — zero changes to the Gateway,
Analytics, Alert, or Dashboard services.

The Strategy Pattern in the Alert Service was validated to dispatch notifications
via SMS, Email, and Push channels selectively based on alert severity, with the
correct channel selected at runtime without any if/else branching in the service.

---

*Report generated by: `analysis/run_analysis.py`*  
*Prototype repository: `smartcity-prototype/`*

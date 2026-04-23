# 🏙️ SmartCity IoT — Real-Time Air Quality Monitoring Prototype

A fully functional **300-node IoT monitoring system** demonstrating event-driven microservices architecture for smart city air quality surveillance. Built as part of a Software Engineering course project (Tasks 1–4).

---

## 📋 Overview

This prototype implements a **Real-Time Air Quality Monitoring + Alert System** that simulates 300 IoT sensors across 30 campus zones, processes readings through an event-driven pipeline, and displays live data on a web dashboard.

### Architecture Decisions Demonstrated

| Architecture Concept | Implementation |
|---|---|
| **Event-Driven Architecture** (ADR-001) | MQTT pub-sub messaging between all services |
| **Adapter Pattern** (Task 3) | `MQTTAdapter` normalises raw sensor data → canonical `SensorEvent` |
| **Strategy Pattern** (Task 3) | `SMSStrategy` / `EmailStrategy` / `PushStrategy` for alert dispatch |
| **Microservices** (ADR-003) | 6 independent Python services communicating via MQTT |
| **WebSocket Push** | Dashboard API streams real-time data to the browser |
| **Time-Series Storage** | SQLite with WAL mode, batched inserts, indexed queries |

---

## 🏗️ System Architecture

```
[300 IoT Sensors]  ──MQTT──▶  [Mosquitto Broker]
(30 zones × 10/zone)              │
                                   ├──▶ [IoT Gateway]  ──MQTT──▶  [Broker Fan-out]
                                   │     (Adapter Pattern)              │
                                   │                          ┌────────┼────────┐
                                   │                          ▼        ▼        ▼
                                   │                    [Analytics] [Storage] [Dashboard API]
                                   │                       │                    │
                                   │                       ▼                    ▼ WebSocket
                                   │                  [Alert Service]       [Browser UI]
                                   │                  (Strategy Pattern)    (Chart.js)
```

### Data Flow

1. **Simulator** → publishes 300 sensor readings every 5s to `smartcity/raw/air-quality/<sensor_id>`
2. **IoT Gateway** → subscribes, normalises via `MQTTAdapter`, re-publishes to `smartcity/sensor-events`
3. **Broker Fan-out** → three services consume simultaneously:
   - **Analytics Service** → detects CO₂ > 1000 ppm → publishes `AlertEvent` to `smartcity/alerts`
   - **Storage Service** → batch-writes to SQLite (50 records/batch, WAL mode)
   - **Dashboard API** → buffers events, pushes via WebSocket every 3s
4. **Alert Service** → consumes alerts, dispatches via Strategy Pattern (SMS/Email/Push)
5. **Frontend** → Chart.js with 30 zone-averaged lines, zone-aggregated status grid

---

## 🛠️ Tech Stack

| Component | Technology |
|---|---|
| Sensor Simulator | Python + `paho-mqtt` |
| Message Broker | Eclipse Mosquitto (MQTT v5, QoS 1) |
| IoT Gateway | Python + Adapter Pattern |
| Analytics + Alert | Python + Strategy Pattern |
| Dashboard Backend | Python FastAPI + WebSocket |
| Database | SQLite (WAL mode, batched inserts) |
| Frontend | HTML + CSS + Chart.js |
| Load Testing | Python `threading` + `statistics` |

---

## 📁 Project Structure

```
smartcity-prototype/
├── simulator/
│   ├── air_quality_simulator.py    # 300 sensors across 30 zones
│   └── stress_test_300.py          # Stress test script
├── gateway/
│   ├── adapter.py                  # IoTProtocolAdapter + MQTTAdapter + SensorEvent
│   └── iot_gateway.py              # Normalises & re-publishes events
├── analytics/
│   └── analytics_service.py        # CO₂ threshold detection → alert events
├── alert/
│   ├── strategies.py               # NotificationStrategy, SMS, Email, Push
│   └── alert_service.py            # Consumes alerts, dispatches via Strategy
├── storage/
│   └── storage_service.py          # SQLite writer (batch mode, WAL)
├── dashboard_api/
│   └── dashboard_api.py            # FastAPI — REST + WebSocket + MQTT bridge
├── frontend/
│   ├── index.html                  # Dashboard UI
│   ├── style.css                   # Dark theme styling
│   └── dashboard.js                # Chart.js + WebSocket (zone-aggregated)
├── analysis/
│   ├── run_analysis.py             # Full analysis pipeline runner
│   ├── load_test_mqtt.py           # MQTT latency & throughput tests
│   ├── load_test_polling.py        # HTTP polling comparison tests
│   ├── architecture_analysis_report.md  # Generated analysis report
│   └── raw_results.json            # Raw test data
├── mosquitto.conf                  # Broker configuration
├── requirements.txt                # Python dependencies
├── start_all.bat                   # One-click launcher (Windows)
├── start_all.ps1                   # PowerShell launcher
├── test_gateway.py                 # Unit tests — Gateway + Adapter
├── test_analytics_alert.py         # Unit tests — Analytics + Alert
└── test_mqtt_connection.py         # Integration test — MQTT connectivity
```

---

## 🚀 Setup & Run

### Prerequisites

- **Python 3.9+** ([python.org](https://www.python.org/downloads/))
- **Eclipse Mosquitto** MQTT broker ([mosquitto.org](https://mosquitto.org/download/))

### Installation

```bash
# Clone the repository
git clone https://github.com/Shriansh4474/Smart-City.git
cd Smart-City

# Install Python dependencies
pip install -r requirements.txt
```

### Running the System

#### Option 1: One-Click Launch (Windows)

**If using Command Prompt (`cmd`):**
```bash
# From the project root directory
start_all.bat
```

**If using PowerShell:**
```powershell
# From the project root directory (note the .\ prefix)
.\start_all.ps1
# or
.\start_all.bat
```

This starts all 7 services automatically and opens the dashboard.

#### Option 2: Manual Launch (Any OS)

Open **7 separate terminals**, all from the project root:

```bash
# Terminal 1: MQTT Broker
mosquitto -c mosquitto.conf -v

# Terminal 2: IoT Gateway
python gateway/iot_gateway.py

# Terminal 3: Analytics Service
python analytics/analytics_service.py

# Terminal 4: Alert Service
python alert/alert_service.py

# Terminal 5: Storage Service
python storage/storage_service.py

# Terminal 6: Dashboard API
python -m uvicorn dashboard_api.dashboard_api:app --host 0.0.0.0 --port 8000

# Terminal 7: Sensor Simulator (start LAST)
python simulator/air_quality_simulator.py
```

### Accessing the Dashboard

Open your browser and navigate to:

```
http://localhost:8000
```

You'll see:
- 📊 **Real-time CO₂ chart** — 30 zone-averaged lines with 1000 ppm warning threshold
- 🗂️ **Zone status grid** — 30 cards showing avg/max CO₂, temperature, humidity
- 🚨 **Alert panel** — live alerts when CO₂ spikes above threshold
- 📈 **Stats bar** — total nodes, zones, average CO₂, active alerts

---

## 📊 Architecture Analysis Results

The analysis compares **Event-Driven (MQTT)** vs **HTTP Polling** to validate our architectural decision.

### NFR Validation

| NFR | Requirement | Measured | Status |
|---|---|---|---|
| **NFR-P1** (Latency) | ≤ 500 ms | **4.47 ms** avg | ✅ PASSED (112× headroom) |
| **NFR-S1** (Throughput) | ≥ 50 msg/s | **9,135.9 msg/s** | ✅ PASSED (183× headroom) |

### MQTT vs HTTP Polling

| Metric | Event-Driven (MQTT) | HTTP Polling (2s) | Winner |
|---|---|---|---|
| Avg Event Latency | **4.47 ms** | ~1000 ms | **MQTT (224× faster)** |
| Throughput | **8,722.6 msg/s** | 0.5 req/s | **MQTT** |
| Wasted Requests | **0%** | 60% stale | **MQTT** |
| Alert Detection | **Immediate** | Up to 2000 ms delay | **MQTT** |
| Scales to N sensors | **Yes (pub-sub)** | N × poll requests | **MQTT** |

> Full report: [`analysis/architecture_analysis_report.md`](analysis/architecture_analysis_report.md)

### Running the Analysis

```bash
# Ensure Mosquitto is running, then:
python analysis/run_analysis.py
```

This runs all load tests and generates the report automatically.

---

## 🧪 Running Tests

```bash
# Unit tests — Gateway & Adapter Pattern
python test_gateway.py

# Unit tests — Analytics & Alert (Strategy Pattern)
python test_analytics_alert.py

# Integration test — MQTT broker connectivity
python test_mqtt_connection.py
```

---

## 📝 Related Documents

This prototype is part of a larger Software Engineering project:

- **Task 1** — Requirements & Subsystem Decomposition
- **Task 2** — Architecture Framework & ADRs
- **Task 3** — Architectural Tactics & Design Patterns
- **Task 4** — Prototype Implementation (this repository)

---

## 👥 Authors

Software Engineering Project — Group Submission

---

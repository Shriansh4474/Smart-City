// frontend/dashboard.js
// SmartCity Prototype — Frontend Logic (300 Nodes / 30 Zones)
//
// Key optimisations for 300-node scale:
//   - Zone-based grouping: 1 card per zone (not per sensor)
//   - Throttled rendering: re-render grid at most every 2s
//   - Chart plots zone averages (30 lines) not individual sensors (300)
//   - Stats bar shows aggregate KPIs

// ─── State ───────────────────────────────────────────────────────────────────
const sensorsByZone = new Map(); // zone -> Map(sensor_id -> data)
const activeAlerts = new Map(); // zone -> alertEvent
let co2Chart;
let renderScheduled = false;
let chartCycleCount = 0;
const RENDER_THROTTLE_MS = 1000;

// ─── DOM Elements ────────────────────────────────────────────────────────────
const connectionDot   = document.getElementById('connection-dot');
const connectionText  = document.getElementById('connection-text');
const sensorGrid      = document.getElementById('sensor-grid');
const alertsContainer = document.getElementById('alerts-container');
const alertCount      = document.getElementById('alert-count');
const zoneCountBadge  = document.getElementById('zone-count-badge');

// Stats bar elements
const statNodes  = document.getElementById('stat-nodes');
const statZones  = document.getElementById('stat-zones');
const statAvgCo2 = document.getElementById('stat-avg-co2');
const statAlerts = document.getElementById('stat-alerts');

// ─── Color Palette (30 distinct colors for zones) ────────────────────────────
const ZONE_COLORS = [
    '#3b82f6','#10b981','#f59e0b','#ef4444','#8b5cf6',
    '#ec4899','#06b6d4','#f97316','#84cc16','#14b8a6',
    '#6366f1','#d946ef','#0ea5e9','#22c55e','#eab308',
    '#f43f5e','#a855f7','#0891b2','#65a30d','#e11d48',
    '#7c3aed','#059669','#ca8a04','#dc2626','#9333ea',
    '#db2777','#0284c7','#16a34a','#d97706','#be123c'
];
const zoneColorMap = new Map();
let colorIndex = 0;

function getZoneColor(zone) {
    if (!zoneColorMap.has(zone)) {
        zoneColorMap.set(zone, ZONE_COLORS[colorIndex % ZONE_COLORS.length]);
        colorIndex++;
    }
    return zoneColorMap.get(zone);
}

// ─── Chart Setup ─────────────────────────────────────────────────────────────
function initChart() {
    const ctx = document.getElementById('co2Chart').getContext('2d');
    co2Chart = new Chart(ctx, {
        type: 'line',
        data: { labels: [], datasets: [] },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 0 },
            interaction: { mode: 'index', intersect: false },
            scales: {
                x: {
                    type: 'category',
                    title: { display: true, text: 'Time', color: '#94a3b8' },
                    ticks: { color: '#94a3b8', maxTicksLimit: 10 }
                },
                y: {
                    title: { display: true, text: 'CO\u2082 (ppm)', color: '#94a3b8' },
                    ticks: { color: '#94a3b8' },
                    grid: { color: '#334155' },
                    min: 300,
                    suggestedMax: 1800
                }
            },
            plugins: {
                legend: {
                    display: true,
                    labels: { color: '#f8fafc', boxWidth: 10, font: { size: 9 } },
                    position: 'bottom'
                },
                annotation: {
                    annotations: {
                        line1: {
                            type: 'line', yMin: 1000, yMax: 1000,
                            borderColor: '#ef4444', borderWidth: 2, borderDash: [5, 5],
                            label: { content: 'Warning Threshold', enabled: true, position: 'end' }
                        }
                    }
                }
            }
        }
    });
}

// Buffer zone MAX CO₂ per time tick, then update chart periodically
// We track MAX (not average) so that spikes above 1000ppm are visible on the chart.
// With 10 sensors per zone, averaging would dilute a single spike (e.g. 1500ppm)
// down to ~555ppm — hiding it below the threshold line.
const chartBuffer = new Map(); // zone -> { max, sum, count } for current tick

function bufferChartData(event) {
    const zone = event.zone;
    if (!chartBuffer.has(zone)) {
        chartBuffer.set(zone, { max: 0, sum: 0, count: 0 });
    }
    const buf = chartBuffer.get(zone);
    buf.sum += event.co2_ppm;
    buf.count += 1;
    if (event.co2_ppm > buf.max) buf.max = event.co2_ppm;
}

function flushChartBuffer() {
    if (chartBuffer.size === 0) return;

    const MAX_POINTS = 20;
    chartCycleCount++;

    // Use time string as label — append cycle counter to guarantee uniqueness
    const now = new Date();
    const timeLabel = now.toLocaleTimeString([], {
        hour: '2-digit', minute: '2-digit', second: '2-digit'
    });

    // Always add a new label (cycle counter guarantees uniqueness internally)
    co2Chart.data.labels.push(timeLabel);
    if (co2Chart.data.labels.length > MAX_POINTS) {
        co2Chart.data.labels.shift();
    }

    // For zones NOT in the current buffer, push null to keep alignment
    co2Chart.data.datasets.forEach(dataset => {
        if (!chartBuffer.has(dataset.label)) {
            dataset.data.push(null);
            if (dataset.data.length > MAX_POINTS) {
                dataset.data.shift();
            }
        }
    });

    chartBuffer.forEach((buf, zone) => {
        const maxCo2 = buf.max;
        let dataset = co2Chart.data.datasets.find(ds => ds.label === zone);

        if (!dataset) {
            dataset = {
                label: zone,
                data: [],
                borderColor: getZoneColor(zone),
                backgroundColor: 'transparent',
                borderWidth: 1.5,
                pointRadius: 2,
                tension: 0.3
            };
            // Pad with nulls for any previous cycles this zone missed
            for (let i = 1; i < co2Chart.data.labels.length; i++) {
                dataset.data.push(null);
            }
            co2Chart.data.datasets.push(dataset);
        }

        dataset.data.push(maxCo2);
        if (dataset.data.length > MAX_POINTS) {
            dataset.data.shift();
        }
    });

    chartBuffer.clear();
    co2Chart.update();
}

// ─── Stats Bar ───────────────────────────────────────────────────────────────
function updateStatsBar() {
    let totalNodes = 0;
    let totalCo2 = 0;
    let co2Count = 0;
    let alertNodes = 0;
    let alertsChanged = false;

    sensorsByZone.forEach((sensors, zone) => {
        let maxCo2 = 0;
        sensors.forEach(sensor => {
            totalNodes++;
            totalCo2 += sensor.co2_ppm;
            co2Count++;
            if (sensor.co2_ppm > maxCo2) maxCo2 = sensor.co2_ppm;
            if (sensor.co2_ppm >= 1000) alertNodes++;
        });

        // Clear resolved alerts (wait 6s to account for batching delays)
        if (maxCo2 < 1000) {
            const existingAlert = activeAlerts.get(zone);
            if (existingAlert && (Date.now() - existingAlert.localReceivedAt > 6000)) {
                activeAlerts.delete(zone);
                alertsChanged = true;
            }
        }
    });

    if (alertsChanged) {
        renderAlerts();
    }

    statNodes.textContent = totalNodes;
    statZones.textContent = sensorsByZone.size;
    statAvgCo2.textContent = co2Count > 0 ? Math.round(totalCo2 / co2Count) : '--';
    statAlerts.textContent = alertNodes;
}

// ─── Zone Grid ───────────────────────────────────────────────────────────────
function scheduleRender() {
    if (renderScheduled) return;
    renderScheduled = true;
    setTimeout(() => {
        renderZoneGrid();
        updateStatsBar();
        renderScheduled = false;
    }, RENDER_THROTTLE_MS);
}

function renderZoneGrid() {
    sensorGrid.innerHTML = '';
    zoneCountBadge.textContent = `${sensorsByZone.size} zones`;

    // 1. Compute aggregates for all zones
    const zoneDataList = [];
    sensorsByZone.forEach((sensors, zone) => {
        const sensorArr = Array.from(sensors.values());
        const count = sensorArr.length;

        let sumCo2 = 0, sumTemp = 0, sumHum = 0, maxCo2 = 0;
        let latestTime = '';
        sensorArr.forEach(s => {
            sumCo2 += s.co2_ppm;
            sumTemp += s.temperature_c;
            sumHum  += s.humidity_pct;
            if (s.co2_ppm > maxCo2) maxCo2 = s.co2_ppm;
            if (s.received_at > latestTime) latestTime = s.received_at;
        });

        const avgCo2  = Math.round(sumCo2 / count);
        const avgTemp = (sumTemp / count).toFixed(1);
        const avgHum  = (sumHum / count).toFixed(1);
        
        let alertScore = 0;
        if (maxCo2 >= 1500) alertScore = 2; // Critical
        else if (maxCo2 >= 1000) alertScore = 1; // Warning

        zoneDataList.push({
            zone, count, avgCo2, maxCo2, avgTemp, avgHum, latestTime, alertScore
        });
    });

    // 2. Sort: Active alerts first (Critical > Warning > Normal), then alphabetically
    zoneDataList.sort((a, b) => {
        if (a.alertScore !== b.alertScore) {
            return b.alertScore - a.alertScore; // Descending alert score
        }
        return a.zone.localeCompare(b.zone); // Alphabetical tie-breaker
    });

    // 3. Render
    zoneDataList.forEach(data => {
        const { zone, count, avgCo2, maxCo2, avgTemp, avgHum, latestTime, alertScore } = data;
        const isCritical = alertScore === 2;
        const isWarning  = alertScore === 1;
        const isAlert    = isCritical || isWarning;
        const timeStr = latestTime ? new Date(latestTime).toLocaleTimeString() : '--';

        // Status badge
        let statusBadge = '<span class="zone-status status-normal">NORMAL</span>';
        if (isCritical) {
            statusBadge = '<span class="zone-status status-critical">⚠ CRITICAL</span>';
        } else if (isWarning) {
            statusBadge = '<span class="zone-status status-warning">⚠ WARNING</span>';
        }

        const card = document.createElement('div');
        card.className = `sensor-card ${isCritical ? 'alert-critical' : ''} ${isWarning ? 'alert-warning' : ''}`;
        card.innerHTML = `
            <div class="sensor-zone">${zone} <span class="zone-sensor-count">${count} sensors</span></div>
            <div class="sensor-id">Zone Avg | MQTT ${statusBadge}</div>
            <div class="metric">
                <span>Avg CO\u2082</span>
                <span class="metric-val ${isAlert ? 'high-co2' : ''}">${avgCo2} ppm</span>
            </div>
            <div class="metric">
                <span>Max CO\u2082</span>
                <span class="metric-val ${maxCo2 >= 1000 ? 'high-co2' : ''}">${maxCo2} ppm</span>
            </div>
            <div class="metric">
                <span>Avg Temp</span>
                <span>${avgTemp} \u00b0C</span>
            </div>
            <div class="metric">
                <span>Avg Humidity</span>
                <span>${avgHum}%</span>
            </div>
            <div class="last-updated">Updated: ${timeStr}</div>
        `;
        sensorGrid.appendChild(card);
    });
}

// ─── Process Incoming Sensor Event ───────────────────────────────────────────
function processSensorEvent(event) {
    const zone = event.zone;
    const nodeId = event.node_id || event.sensor_id || 'unknown';
    // Ensure received_at exists for timestamp display
    if (!event.received_at) {
        event.received_at = event.timestamp || new Date().toISOString();
    }
    event.node_id = nodeId;

    if (!sensorsByZone.has(zone)) {
        sensorsByZone.set(zone, new Map());
    }
    sensorsByZone.get(zone).set(nodeId, event);
    bufferChartData(event);
    scheduleRender();
}

// ─── Alerts ──────────────────────────────────────────────────────────────────
function updateAlerts(alertEvent) {
    alertEvent.localReceivedAt = Date.now();
    activeAlerts.set(alertEvent.zone, alertEvent);
    renderAlerts();
    updateStatsBar();
}

function renderAlerts() {
    const alertsList = Array.from(activeAlerts.values()).sort((a, b) => b.localReceivedAt - a.localReceivedAt);
    
    alertCount.textContent = alertsList.length;
    alertsContainer.innerHTML = '';
    
    if (alertsList.length === 0) {
        alertsContainer.innerHTML = '<div class="no-alerts">No active alerts. Air quality is good across all 30 zones.</div>';
        return;
    }

    alertsList.forEach(alert => {
        const item = document.createElement('div');
        const isCritical = alert.severity === 'CRITICAL';
        item.className = `alert-item ${isCritical ? 'critical' : 'warning'}`;
        const timeStr = new Date(alert.timestamp).toLocaleTimeString();
        item.innerHTML = `
            <div class="alert-header">
                <strong>${alert.severity}</strong>
                <span>${timeStr}</span>
            </div>
            <div class="alert-body">
                ${alert.zone} \u2014 CO\u2082 at ${alert.measured_value}ppm. ${alert.message}
            </div>
        `;
        alertsContainer.appendChild(item);
    });
}

// ─── WebSocket Connection ────────────────────────────────────────────────────
function connectWebSocket() {
    const wsUrl = `ws://${window.location.host}/ws`;
    console.log(`Connecting to ${wsUrl}...`);
    const ws = new WebSocket(wsUrl);

    ws.onopen = () => {
        console.log("WebSocket connected");
        connectionDot.className = "dot connected";
        connectionText.textContent = "Live \u2014 300 Nodes";
    };

    ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === 'sensor_batch') {
            // Batch of sensor events from the server
            msg.data.forEach(sensorData => {
                processSensorEvent(sensorData);
            });
        } else if (msg.type === 'sensor') {
            // Single sensor event (backward compat)
            processSensorEvent(msg.data);
        } else if (msg.type === 'alert') {
            updateAlerts(msg.data);
        }
    };

    ws.onclose = () => {
        console.log("WebSocket disconnected. Reconnecting in 3s...");
        connectionDot.className = "dot disconnected";
        connectionText.textContent = "Disconnected";
        setTimeout(connectWebSocket, 3000);
    };

    ws.onerror = (err) => { console.error("WebSocket error:", err); };
}

// ─── Initialization ──────────────────────────────────────────────────────────
async function fetchHistory() {
    try {
        const res = await fetch('/api/history?limit=300');
        if (!res.ok) return;
        const history = await res.json();
        if (history.error) { console.warn("History API error:", history.error); return; }

        history.forEach(row => {
            const event = {
                node_id: row.node_id,
                zone: row.zone,
                protocol: row.protocol,
                co2_ppm: row.co2_ppm,
                temperature_c: row.temperature_c,
                humidity_pct: row.humidity_pct,
                received_at: row.received_at
            };
            if (!sensorsByZone.has(event.zone)) {
                sensorsByZone.set(event.zone, new Map());
            }
            sensorsByZone.get(event.zone).set(event.node_id, event);
            bufferChartData(event);
        });

        renderZoneGrid();
        updateStatsBar();
        flushChartBuffer();
    } catch (e) {
        console.error("Failed to fetch history:", e);
    }
}

window.addEventListener('DOMContentLoaded', () => {
    initChart();
    fetchHistory().then(() => { connectWebSocket(); });

    // Independent chart flush timer — fires every 5 seconds
    // This ensures the chart accumulates data points over time
    setInterval(() => {
        flushChartBuffer();
    }, 5000);
});

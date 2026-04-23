@echo off
REM SmartCity Prototype — Full System Launcher (300 Nodes)
echo ==========================================================
echo   Starting SmartCity Prototype Services (300 Nodes)
echo ==========================================================

REM 1. Start Mosquitto Broker (if not already running)
tasklist /FI "IMAGENAME eq mosquitto.exe" 2>NUL | find /I "mosquitto.exe" >NUL
if %ERRORLEVEL% NEQ 0 (
    echo Starting Mosquitto broker...
    start /MIN "" "C:\Program Files\mosquitto\mosquitto.exe" -c mosquitto.conf
    timeout /t 2 /nobreak >NUL
) else (
    echo Mosquitto is already running.
)

REM 2. Start Storage Service
echo Starting Storage Service (batch mode)...
start /MIN "" python storage\storage_service.py

REM 3. Start Analytics Service
echo Starting Analytics Service...
start /MIN "" python analytics\analytics_service.py

REM 4. Start Alert Service
echo Starting Alert Service...
start /MIN "" python alert\alert_service.py

REM 5. Start IoT Gateway
echo Starting IoT Gateway...
start /MIN "" python gateway\iot_gateway.py

REM 6. Start Dashboard API (FastAPI)
echo Starting Dashboard API (uvicorn)...
start /MIN "" python -m uvicorn dashboard_api.dashboard_api:app --host 0.0.0.0 --port 8000

timeout /t 3 /nobreak >NUL

REM 7. Start Simulator (300 Nodes)
echo Starting 300-Node Sensor Simulator...
start "" python simulator\air_quality_simulator.py

echo ==========================================================
echo   All services started! (300 sensors, 30 zones)
echo   Dashboard is live at: http://localhost:8000
echo ==========================================================
echo Press any key to stop all Python services...
pause >NUL

REM Cleanup
echo Stopping all Python processes...
taskkill /F /IM python.exe >NUL 2>&1
echo Done.

@echo off
REM SmartCity Prototype — 300-Node Stress Test Launcher
echo ==========================================================
echo   Starting SmartCity 300-Node Stress Test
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

REM 2. Start Backend Services
echo Starting Storage, Analytics, Alert, and Gateway services...
start /MIN "" python storage\storage_service.py
start /MIN "" python analytics\analytics_service.py
start /MIN "" python alert\alert_service.py
start /MIN "" python gateway\iot_gateway.py

REM 3. Start Dashboard API
echo Starting Dashboard API...
start /MIN "" python -m uvicorn dashboard_api.dashboard_api:app --host 0.0.0.0 --port 8000

REM 4. Wait for services to boot up
echo Waiting 5 seconds for backend microservices to fully connect...
timeout /t 5 /nobreak >NUL

REM 5. Fire the Stress Test
echo FIRING 300-NODE BURST STRESS TEST...
start "" python simulator\stress_test_300.py

echo ==========================================================
echo   Stress Test Fired! (300 messages, 30 zones)
echo   Check your Dashboard at: http://localhost:8000
echo ==========================================================
echo Press any key to stop all Python services...
pause >NUL

REM Cleanup
echo Stopping all Python processes...
taskkill /F /IM python.exe >NUL 2>&1
echo Done.

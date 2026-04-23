# start_all.ps1
# SmartCity Prototype — Full System Launcher (300 Nodes)

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  Starting SmartCity Prototype Services (300 Nodes)" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Start Mosquitto Broker (if not already running)
$mosquittoProcess = Get-Process mosquitto -ErrorAction SilentlyContinue
if (-not $mosquittoProcess) {
    Write-Host "Starting Mosquitto broker..." -ForegroundColor Yellow
    Start-Process -FilePath "C:\Program Files\mosquitto\mosquitto.exe" -ArgumentList "-c", "mosquitto.conf" -WindowStyle Minimized
    Start-Sleep -Seconds 2
} else {
    Write-Host "Mosquitto is already running." -ForegroundColor Green
}

# 2. Start Storage Service
Write-Host "Starting Storage Service (batch mode)..." -ForegroundColor Yellow
Start-Process -FilePath "python" -ArgumentList "storage\storage_service.py" -WindowStyle Minimized

# 3. Start Analytics Service
Write-Host "Starting Analytics Service..." -ForegroundColor Yellow
Start-Process -FilePath "python" -ArgumentList "analytics\analytics_service.py" -WindowStyle Minimized

# 4. Start Alert Service
Write-Host "Starting Alert Service..." -ForegroundColor Yellow
Start-Process -FilePath "python" -ArgumentList "alert\alert_service.py" -WindowStyle Minimized

# 5. Start IoT Gateway
Write-Host "Starting IoT Gateway..." -ForegroundColor Yellow
Start-Process -FilePath "python" -ArgumentList "gateway\iot_gateway.py" -WindowStyle Minimized

# 6. Start Dashboard API (FastAPI)
Write-Host "Starting Dashboard API (uvicorn)..." -ForegroundColor Yellow
Start-Process -FilePath "python" -ArgumentList "-m", "uvicorn", "dashboard_api.dashboard_api:app", "--host", "0.0.0.0", "--port", "8000" -WindowStyle Minimized

Start-Sleep -Seconds 3

# 7. Start Simulator (300 Nodes)
Write-Host "Starting 300-Node Sensor Simulator..." -ForegroundColor Yellow
Start-Process -FilePath "python" -ArgumentList "simulator\air_quality_simulator.py" -WindowStyle Normal

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  All services started! (300 sensors, 30 zones)" -ForegroundColor Green
Write-Host "  Dashboard is live at: http://localhost:8000" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Press any key to stop all Python services..." -ForegroundColor Magenta
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")

# Cleanup on exit
Write-Host "Stopping all Python processes..." -ForegroundColor Red
Stop-Process -Name "python" -Force -ErrorAction SilentlyContinue
Write-Host "Done."

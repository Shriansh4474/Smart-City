# start_stress_test.ps1
# SmartCity Prototype — 300-Node Stress Test Launcher

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  Starting SmartCity 300-Node Stress Test" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Start Mosquitto Broker (if not already running)
$mosquittoProcess = Get-Process mosquitto -ErrorAction SilentlyContinue
if (-not $mosquittoProcess) {
    Write-Host "Starting Mosquitto broker..." -ForegroundColor Yellow
    # Note: Adjust this path if your Mosquitto is in the (x86) folder!
    Start-Process -FilePath "C:\Program Files\mosquitto\mosquitto.exe" -ArgumentList "-c", "mosquitto.conf" -WindowStyle Minimized
    Start-Sleep -Seconds 2
} else {
    Write-Host "Mosquitto is already running." -ForegroundColor Green
}

# 2. Start Backend Services (Hidden in background)
Write-Host "Starting Storage, Analytics, Alert, and Gateway services..." -ForegroundColor Yellow
Start-Process -FilePath "python" -ArgumentList "storage\storage_service.py" -WindowStyle Minimized
Start-Process -FilePath "python" -ArgumentList "analytics\analytics_service.py" -WindowStyle Minimized
Start-Process -FilePath "python" -ArgumentList "alert\alert_service.py" -WindowStyle Minimized
Start-Process -FilePath "python" -ArgumentList "gateway\iot_gateway.py" -WindowStyle Minimized

# 3. Start Dashboard API
Write-Host "Starting Dashboard API..." -ForegroundColor Yellow
Start-Process -FilePath "python" -ArgumentList "-m", "uvicorn", "dashboard_api.dashboard_api:app", "--host", "0.0.0.0", "--port", "8000" -WindowStyle Minimized

# 4. Wait for services to boot up
Write-Host "Waiting 5 seconds for backend microservices to fully connect..." -ForegroundColor Magenta
Start-Sleep -Seconds 5

# 5. Fire the Stress Test (Visible Window)
Write-Host "FIRING 300-NODE BURST STRESS TEST..." -ForegroundColor Red
Start-Process -FilePath "python" -ArgumentList "simulator\stress_test_300.py" -WindowStyle Normal

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  Stress Test Fired! (300 messages, 30 zones)" -ForegroundColor Green
Write-Host "  Check your Dashboard at: http://localhost:8000" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Press any key to stop all Python services..." -ForegroundColor Magenta
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")

# Cleanup on exit
Write-Host "Stopping all Python processes..." -ForegroundColor Red
Stop-Process -Name "python" -Force -ErrorAction SilentlyContinue
Write-Host "Done."
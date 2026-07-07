$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Distributed File Storage Cluster" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Step 1: Start Master Server
Write-Host "[1/4] Starting Master Server on port 5000..." -ForegroundColor Yellow
$master = Start-Process -NoNewWindow -PassThru -FilePath "python" -ArgumentList "master_server.py" -WorkingDirectory $root
Start-Sleep -Seconds 1

# Step 2: Start Storage Nodes
Write-Host "[2/4] Starting Storage Node 1 on port 5001..." -ForegroundColor Yellow
$node1 = Start-Process -NoNewWindow -PassThru -FilePath "python" -ArgumentList "storage_node.py", "5001" -WorkingDirectory $root
Start-Sleep -Milliseconds 800

Write-Host "[3/4] Starting Storage Node 2 on port 5002..." -ForegroundColor Yellow
$node2 = Start-Process -NoNewWindow -PassThru -FilePath "python" -ArgumentList "storage_node.py", "5002" -WorkingDirectory $root
Start-Sleep -Milliseconds 800

Write-Host "[4/4] Starting Storage Node 3 on port 5003..." -ForegroundColor Yellow
$node3 = Start-Process -NoNewWindow -PassThru -FilePath "python" -ArgumentList "storage_node.py", "5003" -WorkingDirectory $root
Start-Sleep -Seconds 1

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "  Cluster is running!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host "  Master:     http://127.0.0.1:5000" -ForegroundColor Green
Write-Host "  Node 1:     http://127.0.0.1:5001" -ForegroundColor Green
Write-Host "  Node 2:     http://127.0.0.1:5002" -ForegroundColor Green
Write-Host "  Node 3:     http://127.0.0.1:5003" -ForegroundColor Green
Write-Host "  Streamlit:  http://localhost:8501" -ForegroundColor Cyan
Write-Host ""
Write-Host "Launching Streamlit UI..." -ForegroundColor Yellow
Write-Host ""
Write-Host "Press Ctrl+C in the Streamlit terminal to stop." -ForegroundColor Gray

Start-Process -NoNewWindow -Wait -FilePath "streamlit" -ArgumentList "run", "app.py" -WorkingDirectory $root

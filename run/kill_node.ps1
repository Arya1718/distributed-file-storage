param(
    [Parameter(Mandatory)]
    [ValidateSet(5001, 5002, 5003)]
    [int]$Port
)

Write-Host "Simulating failure of storage node on port $Port..." -ForegroundColor Red
$connections = netstat -ano | Select-String ":$Port\s"
$pids = @()
foreach ($line in $connections) {
    if ($line -match '\s+(\d+)\s*$') {
        $pids += [int]$Matches[1]
    }
}
$pids = $pids | Select-Object -Unique
if ($pids.Count -eq 0) {
    Write-Host "No process found listening on port $Port. Is it running?" -ForegroundColor Yellow
    exit
}
foreach ($pid in $pids) {
    try {
        Stop-Process -Id $pid -Force
        Write-Host "Killed PID $pid (listening on port $Port)" -ForegroundColor Red
    } catch {
        Write-Host "Failed to kill PID $pid: $_" -ForegroundColor Yellow
    }
}
Write-Host "Node on port $Port has been terminated." -ForegroundColor Red
Write-Host "The master will detect the failure and re-replicate files." -ForegroundColor Yellow

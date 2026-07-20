# run_all_tests.ps1 — DocFlow AI Performance Test Suite
# Usage: .\performance_tests\run_all_tests.ps1

$ErrorActionPreference = "Continue"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=" * 60
Write-Host "DocFlow AI Performance Test Suite"
Write-Host "=" * 60

# Check Docker
Write-Host "`n[1/6] Checking Docker..."
docker ps 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Docker is not running" -ForegroundColor Red
    exit 1
}

# Check services
Write-Host "[2/6] Checking services..."
docker-compose ps 2>$null | Out-Null

# Seed data
Write-Host "[3/6] Seeding data..."
Push-Location (Split-Path -Parent $dir)
python -m scripts.seed_data
Pop-Location

# API Benchmark
Write-Host "`n[4/6] Running API benchmark..."
Push-Location $dir
python api_benchmark.py

# Load tests
Write-Host "`n[5/6] Running load tests..."
foreach ($users in @(10, 50, 100)) {
    Write-Host "`n  --- $users users, 60 sec ---"
    python load_test.py --users $users --duration 60
}

# Resource monitor
Write-Host "`n[6/6] Running resource monitor (120 sec)..."
python resource_monitor.py --duration 120

# Generate report
Write-Host "`nGenerating report..."
python generate_report.py

Pop-Location

Write-Host "`n" + ("=" * 60)
Write-Host "DONE! Report: $dir\PERFORMANCE_REPORT.md" -ForegroundColor Green
Write-Host ("=" * 60)

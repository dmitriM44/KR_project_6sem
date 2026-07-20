#!/usr/bin/env pwsh
# Generate coverage report for DocFlow AI Go agent (PowerShell)
$ErrorActionPreference = "Continue"
$goDir = Split-Path -Parent $PSScriptRoot

Write-Host "[1/4] Running go test with coverage..." -ForegroundColor Cyan
Set-Location $goDir
go test -v -coverprofile "coverage.out" -covermode atomic .
if ($LASTEXITCODE -ne 0) { Write-Warning "go test exited with code $LASTEXITCODE" }

Write-Host "[2/4] Parsing coverage profile..." -ForegroundColor Cyan
$totalStmts = 0
$totalCovered = 0
$fileStats = @{}

$lines = Get-Content coverage.out
foreach ($line in $lines) {
    if ($line -match "^([^:]+):(\d+)\.(\d+),(\d+)\.(\d+)\s+(\d+)\s+(\d+)$") {
        $file = $Matches[1]
        $numStmts = [int]$Matches[6]
        $count = [int]$Matches[7]
        if (-not $fileStats.ContainsKey($file)) {
            $fileStats[$file] = @{ stmts = 0; covered = 0 }
        }
        $fileStats[$file].stmts += $numStmts
        if ($count -gt 0) { $fileStats[$file].covered += $numStmts }
        $totalStmts += $numStmts
        if ($count -gt 0) { $totalCovered += $numStmts }
    }
}

if ($totalStmts -gt 0) {
    $overallPct = [math]::Round($totalCovered / $totalStmts * 100, 1)
} else {
    $overallPct = 0
}

Write-Host "[3/4] Generating HTML report..." -ForegroundColor Cyan
go tool cover -html "coverage.out" -o "coverage.html"

Write-Host "[4/4] Generating coverage_report.md..." -ForegroundColor Cyan

$md = @()
$md += "# Go Agent Coverage Report"
$md += ""
$md += "**Overall coverage: ${overallPct}%** (${totalCovered}/${totalStmts} statements)"
$md += ""
$md += "## Coverage by File"
$md += ""
$md += "| File | Statements | Covered | Coverage (%) |"
$md += "|------|-----------|---------|-------------|"

foreach ($file in ($fileStats.Keys | Sort-Object)) {
    $s = $fileStats[$file]
    $pct = if ($s.stmts -gt 0) { [math]::Round($s.covered / $s.stmts * 100, 1) } else { 0 }
    $md += "| ``$($file -replace '\\','/')`` | $($s.stmts) | $($s.covered) | ${pct}% |"
}

$md += ""
$md += "## Notes"
$md += ""
$md += "- Coverage measured with ``go test -coverprofile -covermode=atomic``"
$md += "- ``coverage.out`` blocks are line-range based, not function-based"
$md += "- Functions not exercised by tests show 0% (db.go, main.go require DB/NATS connections)"

$md += ""
$md += "## Report Files"
$md += ""
$md += "| File | Format | Purpose |"
$md += "|------|--------|---------|"
$md += "| ``coverage.out`` | Go profile | Raw data |"
$md += "| ``coverage.html`` | HTML | Visual review |"
$md += "| ``coverage_report.md`` | Markdown | Course report |"

$md -join "`n" | Set-Content -Path "coverage_report.md" -Encoding UTF8

Write-Host ""
Write-Host "Done!" -ForegroundColor Green
Write-Host "  - coverage_report.md"
Write-Host "  - coverage.html"
Write-Host "  - coverage.out"
Write-Host ""
Write-Host "Overall coverage: ${overallPct}% (${totalCovered}/${totalStmts} statements)" -ForegroundColor Cyan

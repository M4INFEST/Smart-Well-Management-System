# =============================================================
#  Smart Well Management System - Start Script (Windows)
# =============================================================

$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "========================================================" -ForegroundColor Cyan
Write-Host "     Smart Well Management & Crop Suitability System  " -ForegroundColor Cyan
Write-Host "     Version 2.0 - Production Ready                   " -ForegroundColor Cyan
Write-Host "========================================================" -ForegroundColor Cyan
Write-Host ""

# Check Python
$python = "python"
try {
    & $python --version | Out-Null
} catch {
    $python = "python3"
    try {
        & $python --version | Out-Null
    } catch {
        Write-Host "ERROR: python or python3 not found. Install Python 3.8+ first." -ForegroundColor Red
        exit 1
    }
}

$version = & $python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
Write-Host "OK Python $version found" -ForegroundColor Green

# Install dependencies
Write-Host ""
Write-Host "Installing Python dependencies..."
& $python -m pip install -r backend/requirements.txt --quiet

Write-Host "OK All dependencies available" -ForegroundColor Green

# Start server
$PORT = if ($env:PORT) { $env:PORT } else { 5000 }

Write-Host ""
Write-Host "Starting Flask server on port $PORT..." -ForegroundColor Cyan
Write-Host ""
Write-Host "  Dashboard:     http://localhost:$PORT/"
Write-Host "  API Health:    http://localhost:$PORT/api/health"
Write-Host ""
Write-Host "  Press Ctrl+C to stop"
Write-Host ""

cd backend
& $python app.py

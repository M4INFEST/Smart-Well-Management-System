#!/bin/bash
# ═══════════════════════════════════════════════════════════
#  Smart Well Management System — Start Script
# ═══════════════════════════════════════════════════════════
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR/backend"
PORT="${PORT:-5000}"

echo ""
echo "╔══════════════════════════════════════════════════════╗"
echo "║     Smart Well Management & Crop Suitability System  ║"
echo "║     Version 2.0 — Production Ready                   ║"
echo "╚══════════════════════════════════════════════════════╝"
echo ""

# ── Check Python ────────────────────────────────────────────
if ! command -v python3 &>/dev/null; then
  echo "ERROR: python3 not found. Install Python 3.8+ first."
  exit 1
fi
PYTHON_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "✓ Python $PYTHON_VERSION found"

# ── Install dependencies ────────────────────────────────────
echo ""
echo "Installing Python dependencies..."
pip3 install flask flask-cors numpy scipy scikit-learn pandas reportlab \
  --quiet --break-system-packages 2>/dev/null || \
pip3 install flask flask-cors numpy scipy scikit-learn pandas reportlab \
  --quiet 2>/dev/null || true

# Verify critical packages
python3 -c "import flask, numpy, scipy, sklearn, pandas, reportlab" 2>/dev/null && \
  echo "✓ All dependencies available" || \
  echo "⚠ Some packages may be missing — continuing anyway (core packages likely pre-installed)"

# ── Start server ────────────────────────────────────────────
echo ""
echo "Starting Flask server on port $PORT..."
echo ""
echo "  Dashboard:     http://localhost:$PORT/"
echo "  API Health:    http://localhost:$PORT/api/health"
echo "  All 16 pages available at http://localhost:$PORT"
echo ""
echo "  Press Ctrl+C to stop"
echo ""

cd "$BACKEND_DIR"
python3 app.py

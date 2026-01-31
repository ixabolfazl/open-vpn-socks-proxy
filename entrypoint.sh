#!/bin/bash
set -e

echo "=================================="
echo "OpenVPN SOCKS5 Proxy"
echo "=================================="
echo ""

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Starting Microsocks on port 1080..."
microsocks -i 0.0.0.0 -p 1080 &
MICROSOCKS_PID=$!

sleep 2

if ! kill -0 $MICROSOCKS_PID 2>/dev/null; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] ERROR: Failed to start Microsocks"
    exit 1
fi

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Microsocks started successfully (PID: $MICROSOCKS_PID)"
echo ""

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Starting OpenVPN connection..."
echo ""


exec python3 /app/connect_openvpn.py

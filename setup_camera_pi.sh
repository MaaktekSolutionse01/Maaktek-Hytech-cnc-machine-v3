#!/bin/bash
# =======================================================
# HyTech Camera Pi - Setup Script
# Installs: Python3, OpenCV, MQTT client
# Deploys: stacklight_to_apache.py, config.json
# Run with: sudo ./setup_camera_pi.sh
# =======================================================

set -e

echo "========================================"
echo "  HyTech Camera Pi Setup"
echo "========================================"

# -------------------------------------------
# STEP 1: System Packages (Camera Only)
# -------------------------------------------
echo ""
echo "[1/4] Installing camera packages..."
apt-get update
apt-get install -y python3 python3-pip python3-opencv python3-numpy python3-requests python3-paho-mqtt

# -------------------------------------------
# STEP 2: Create Working Directory
# -------------------------------------------
echo ""
echo "[2/4] Creating /usr/sbin/ecoedge/..."
mkdir -p /usr/sbin/ecoedge

# -------------------------------------------
# STEP 3: Copy Files
# -------------------------------------------
echo ""
echo "[3/4] Copying camera files..."
cp stacklight_to_apache.py /usr/sbin/ecoedge/
cp config.json /usr/sbin/ecoedge/
cp calibrate_camera.py /usr/sbin/ecoedge/

chmod +x /usr/sbin/ecoedge/*.py

# -------------------------------------------
# STEP 4: Create Systemd Service
# -------------------------------------------
echo ""
echo "[4/4] Creating hytech-camera.service..."

cat > /etc/systemd/system/hytech-camera.service <<'EOF'
[Unit]
Description=HyTech Camera Stack Light Monitor
After=network.target

[Service]
Type=simple
WorkingDirectory=/usr/sbin/ecoedge
ExecStart=/usr/bin/python3 /usr/sbin/ecoedge/stacklight_to_apache.py
Restart=always
RestartSec=5
User=root

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable hytech-camera

# -------------------------------------------
# DONE
# -------------------------------------------
echo ""
echo "========================================"
echo "  Camera Pi Setup Complete!"
echo "========================================"
echo ""
echo "Start camera service:"
echo "  sudo systemctl start hytech-camera"
echo ""
echo "Check status:"
echo "  sudo systemctl status hytech-camera"
echo ""
echo "Check MQTT messages:"
echo "  mosquitto_sub -h localhost -t 'hytech/machine/+/status'"
echo ""

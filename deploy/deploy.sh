#!/bin/bash
# =============================================================================
# CloudVault — EC2 Deployment Script (Ubuntu 22.04 LTS)
# Run this on a fresh EC2 instance as the ubuntu user:
#   chmod +x deploy.sh && ./deploy.sh
# =============================================================================

set -euo pipefail

APP_DIR="/home/ubuntu/cloud-storage-flask"
SERVICE_NAME="cloudvault"

echo "===================================================="
echo "  CloudVault EC2 Deployment — Python + Flask"
echo "===================================================="

# ── 1. System packages ──────────────────────────────────────────────────────
echo "[1/8] Installing system packages..."
sudo apt-get update -y
sudo apt-get install -y python3 python3-pip python3-venv nginx git

# ── 2. App directory ────────────────────────────────────────────────────────
echo "[2/8] Setting up app directory..."
# If you are deploying from git, uncomment and set your repo URL:
# git clone https://github.com/YOUR_USERNAME/cloud-storage-flask.git "$APP_DIR"
# cd "$APP_DIR"
cd "$APP_DIR"

# ── 3. Python virtual environment ───────────────────────────────────────────
echo "[3/8] Creating Python virtual environment..."
python3 -m venv venv
source venv/bin/activate

# ── 4. Install Python dependencies ─────────────────────────────────────────
echo "[4/8] Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

# ── 5. Environment variables ─────────────────────────────────────────────────
echo "[5/8] Checking .env file..."
if [ ! -f "$APP_DIR/.env" ]; then
    echo "  ⚠️  No .env file found. Copying .env.example..."
    cp "$APP_DIR/.env.example" "$APP_DIR/.env"
    echo "  ‼️  IMPORTANT: Edit $APP_DIR/.env with your real credentials before continuing!"
    echo "      nano $APP_DIR/.env"
    echo "  Then re-run this script or manually start the service."
    exit 1
fi

# ── 6. Log directory ─────────────────────────────────────────────────────────
echo "[6/8] Creating log directory..."
sudo mkdir -p /var/log/cloudvault
sudo chown ubuntu:www-data /var/log/cloudvault

# ── 7. Systemd service ───────────────────────────────────────────────────────
echo "[7/8] Installing systemd service..."
sudo cp "$APP_DIR/deploy/cloudvault.service" /etc/systemd/system/cloudvault.service
sudo systemctl daemon-reload
sudo systemctl enable cloudvault
sudo systemctl restart cloudvault

# ── 8. Nginx ─────────────────────────────────────────────────────────────────
echo "[8/8] Configuring Nginx..."
sudo cp "$APP_DIR/deploy/nginx.conf" /etc/nginx/sites-available/cloudvault
sudo ln -sf /etc/nginx/sites-available/cloudvault /etc/nginx/sites-enabled/cloudvault
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl enable nginx
sudo systemctl restart nginx

# ── Done ──────────────────────────────────────────────────────────────────────
echo ""
echo "===================================================="
echo "  ✅ Deployment complete!"
echo ""
echo "  App status : sudo systemctl status cloudvault"
echo "  App logs   : sudo journalctl -u cloudvault -f"
echo "  Nginx logs : sudo tail -f /var/log/nginx/error.log"
echo ""
echo "  Open your browser: http://$(curl -s http://169.254.169.254/latest/meta-data/public-ipv4 2>/dev/null || echo '<EC2_PUBLIC_IP>')"
echo "===================================================="

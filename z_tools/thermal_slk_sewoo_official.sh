#!/usr/bin/env bash
set -euo pipefail

QUEUE_NAME="thermal_slk"
DRIVER_TAR="sewoocupsinstall_203dpi_amd64.tar.gz"

WORK="/tmp/sewoo_install"

DEVICE_URI="$1"

echo "[INFO] Installing dependencies..."
apt-get update
apt-get install -y cups cups-client cups-filters smbclient tar

echo "[INFO] Extracting driver..."
rm -rf "$WORK"
mkdir -p "$WORK"
tar -xzf "$DRIVER_TAR" -C "$WORK"

echo "[INFO] Running vendor installer..."
cd "$WORK"/sewoocupsinstall_203dpi_amd64
sh setup.sh

echo "[INFO] Creating CUPS queue..."
lpadmin \
-p "$QUEUE_NAME" \
-E \
-v "$DEVICE_URI" \
-P /usr/share/cups/model/SEWOO/SEWOOLKT.ppd.gz

cupsenable "$QUEUE_NAME"
cupsaccept "$QUEUE_NAME"

echo "[INFO] Queue created:"
lpstat -p "$QUEUE_NAME"
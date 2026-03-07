#!/usr/bin/env bash
set -euo pipefail

# Install and configure SEWOO official Linux driver
# using local archive "SEWOO Lite-Elite_220322.zip"
# and configure CUPS queue for SMB thermal printer.

QUEUE_NAME="thermal_slk_sewoo"
DRIVER_ARCHIVE="SEWOO Lite-Elite_220322.zip"

BUILD_DIR="/tmp/sewoo_driver_build"
EXTRACT_DIR="$BUILD_DIR/extracted"

HOST=""
SHARE=""
SMB_USER=""
SMB_PASS=""
DEVICE_URI=""

usage() {
cat <<EOF
Usage:
  sudo ./thermal_sewoo_driver.sh [options]

Options:
  --device-uri URI          smb://user:pass@host/share
  --host HOST               Printer host/IP
  --share SHARE             SMB share name
  --user USER               SMB username
  --pass PASS               SMB password
  --queue-name NAME         CUPS queue name (default: thermal_slk_sewoo)
EOF
}

log() {
  printf "[INFO] %s\n" "$*"
}

err() {
  printf "[ERROR] %s\n" "$*" >&2
}

require_root() {
  if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
    err "Run as root (use sudo)."
    exit 1
  fi
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --device-uri)
        DEVICE_URI="${2:-}"; shift 2 ;;
      --host)
        HOST="${2:-}"; shift 2 ;;
      --share)
        SHARE="${2:-}"; shift 2 ;;
      --user)
        SMB_USER="${2:-}"; shift 2 ;;
      --pass)
        SMB_PASS="${2:-}"; shift 2 ;;
      --queue-name)
        QUEUE_NAME="${2:-}"; shift 2 ;;
      -h|--help)
        usage; exit 0 ;;
      *)
        err "Unknown argument $1"
        usage
        exit 1 ;;
    esac
  done
}

build_uri_if_needed() {
  if [[ -n "$DEVICE_URI" ]]; then
    return
  fi

  if [[ -z "$HOST" || -z "$SHARE" ]]; then
    err "Provide either --device-uri OR --host and --share"
    exit 1
  fi

  if [[ -n "$SMB_USER" ]]; then
    DEVICE_URI="smb://${SMB_USER}:${SMB_PASS}@${HOST}/${SHARE}"
  else
    DEVICE_URI="smb://${HOST}/${SHARE}"
  fi
}

install_packages() {

  log "Installing required packages..."

  apt-get update

  apt-get install -y \
    cups \
    cups-client \
    cups-filters \
    smbclient \
    unzip \
    file
}

extract_driver() {

  if [[ ! -f "$DRIVER_ARCHIVE" ]]; then
    err "Driver archive not found: $DRIVER_ARCHIVE"
    exit 1
  fi

  log "Extracting driver..."

  rm -rf "$BUILD_DIR"
  mkdir -p "$EXTRACT_DIR"

  unzip -q "$DRIVER_ARCHIVE" -d "$EXTRACT_DIR"
}

install_driver_package() {

  log "Searching for .deb driver package..."

  DEB_FILE=$(find "$EXTRACT_DIR" -type f -name "*.deb" | head -n1 || true)

  if [[ -n "$DEB_FILE" ]]; then
      log "Installing driver package: $DEB_FILE"
      apt-get install -y "$DEB_FILE"
  else
      log "No .deb found in archive (driver may only contain PPD)"
  fi
}

locate_ppd() {

  log "Searching for SEWOO PPD file..."

  PPD_FILE=$(find "$EXTRACT_DIR" -type f -name "*.ppd" | head -n1 || true)

  if [[ -z "$PPD_FILE" ]]; then
      err "No PPD file found inside archive"
      exit 1
  fi

  log "Using PPD: $PPD_FILE"
}

configure_cups() {

  log "Starting CUPS service..."
  systemctl enable --now cups

  log "Creating/updating printer queue..."

  lpadmin \
    -p "$QUEUE_NAME" \
    -E \
    -v "$DEVICE_URI" \
    -P "$PPD_FILE"

  cupsenable "$QUEUE_NAME"
  cupsaccept "$QUEUE_NAME"
}

show_status() {

  log "Printer status:"
  lpstat -p "$QUEUE_NAME" || true

  echo "---"

  log "Available printer options:"
  lpoptions -p "$QUEUE_NAME" -l | head -40 || true
}

main() {

  require_root
  parse_args "$@"
  build_uri_if_needed

  install_packages
  extract_driver
  install_driver_package
  locate_ppd
  configure_cups
  show_status

  log "Installation complete."
}

main "$@"
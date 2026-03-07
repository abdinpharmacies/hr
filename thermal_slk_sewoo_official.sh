#!/usr/bin/env bash
set -euo pipefail

# Configure a NON-RAW CUPS queue for SEWOO SLK-TL320 on Ubuntu 24.04
# using the OFFICIAL SEWOO driver archive placed beside this script.
#
# Expected file beside this script:
#   SEWOO Lite-Elite_220322.zip
#
# This script:
#   1) installs required packages
#   2) extracts the official SEWOO archive
#   3) selects Intel_based_CPU/203-DPI/64bits/Ubuntu_Linux
#   4) runs the vendor installer: sudo sh setup.sh
#   5) locates the installed SEWOO PPD
#   6) creates/updates a NON-RAW CUPS queue
#
# It does NOT print a test page.

QUEUE_NAME="thermal_slk_sewoo"
DRIVER_ARCHIVE="SEWOO Lite-Elite_220322.zip"

WORK_ROOT="/tmp/sewoo_official_build"
EXTRACT_DIR="${WORK_ROOT}/extract"

HOST=""
SHARE=""
SMB_USER=""
SMB_PASS=""
DEVICE_URI=""

usage() {
  cat <<'EOF'
Usage:
  sudo ./thermal_sewoo_driver.sh [options]

Options:
  --device-uri URI          Full printer URI, e.g. smb://user:pass@host/share
  --host HOST               SMB host/IP
  --share SHARE             SMB printer share name
  --user USER               SMB username
  --pass PASS               SMB password
  --queue-name NAME         CUPS queue name (default: thermal_slk_sewoo)
  --help                    Show this help

Examples:
  sudo ./thermal_sewoo_driver.sh \
    --host 192.168.1.151 --share SLK-TL320 --user printuser --pass 'secret'

  sudo ./thermal_sewoo_driver.sh \
    --device-uri 'smb://printuser:secret@192.168.1.151/SLK-TL320'
EOF
}

log() {
  printf '[INFO] %s\n' "$*"
}

err() {
  printf '[ERROR] %s\n' "$*" >&2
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
      --help|-h)
        usage; exit 0 ;;
      *)
        err "Unknown argument: $1"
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
    err "Provide either --device-uri or both --host and --share."
    exit 1
  fi

  if [[ -n "$SMB_USER" ]]; then
    if [[ -n "$SMB_PASS" ]]; then
      DEVICE_URI="smb://${SMB_USER}:${SMB_PASS}@${HOST}/${SHARE}"
    else
      DEVICE_URI="smb://${SMB_USER}@${HOST}/${SHARE}"
    fi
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
    findutils \
    file
}

extract_driver() {
  local script_dir archive_path

  script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  archive_path="${script_dir}/${DRIVER_ARCHIVE}"

  if [[ ! -f "$archive_path" ]]; then
    err "Driver archive not found beside script: $archive_path"
    exit 1
  fi

  log "Extracting official driver archive..."
  rm -rf "$WORK_ROOT"
  mkdir -p "$EXTRACT_DIR"
  unzip -q "$archive_path" -d "$EXTRACT_DIR"
}

run_vendor_installer() {
  local setup_path
  local candidate1
  local candidate2

  candidate1="$(find "$EXTRACT_DIR" -type f -path '*/Intel_based_CPU/203-DPI/64bits/Ubuntu_Linux/setup.sh' | head -n1 || true)"
  candidate2="$(find "$EXTRACT_DIR" -type f -path '*/203-DPI/64bits/Ubuntu_Linux/setup.sh' | head -n1 || true)"

  if [[ -n "$candidate1" ]]; then
    setup_path="$candidate1"
  elif [[ -n "$candidate2" ]]; then
    setup_path="$candidate2"
  else
    err "Could not find official 203-DPI Ubuntu 64-bit setup.sh in the extracted archive."
    exit 1
  fi

  log "Running vendor installer: $setup_path"
  (
    cd "$(dirname "$setup_path")"
    sh ./setup.sh
  )
}

locate_installed_ppd() {
  local ppd

  log "Locating installed SEWOO PPD..."
  ppd="$(find /usr/share/cups/model -type f \( -iname '*sewoo*.ppd' -o -iname '*sewoo*.ppd.gz' -o -iname '*lkt*.ppd' -o -iname '*lkt*.ppd.gz' \) | head -n1 || true)"

  if [[ -z "$ppd" ]]; then
    err "Could not find installed SEWOO PPD under /usr/share/cups/model"
    exit 1
  fi

  PPD_FILE="$ppd"
  log "Using PPD: $PPD_FILE"
}

configure_cups_queue() {
  log "Ensuring CUPS is running..."
  systemctl enable --now cups

  log "Creating/updating NON-RAW queue '${QUEUE_NAME}'..."
  lpadmin -p "${QUEUE_NAME}" -E -v "${DEVICE_URI}" -P "${PPD_FILE}"

  cupsenable "${QUEUE_NAME}"
  cupsaccept "${QUEUE_NAME}"
}

show_result() {
  log "Queue configured. Current status:"
  lpstat -p "${QUEUE_NAME}" || true
  echo "---"
  lpoptions -p "${QUEUE_NAME}" -l | sed -n '1,60p' || true
}

main() {
  require_root
  parse_args "$@"
  build_uri_if_needed
  install_packages
  extract_driver
  run_vendor_installer
  locate_installed_ppd
  configure_cups_queue
  show_result
  log "Done."
}

main "$@"
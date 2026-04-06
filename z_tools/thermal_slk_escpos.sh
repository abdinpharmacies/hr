#!/usr/bin/env bash
set -euo pipefail

# Configure non-raw ESC/POS queue "thermal_slk_escpos" on Ubuntu 24.04.
# This script is safe to store/run later; it does not run automatically.
#
# Examples:
#   sudo ./thermal_slk_escpos.sh \
#     --host 192.168.1.151 --share SLK-TL320 --user printuser --pass 'secret'
#
#   sudo ./thermal_slk_escpos.sh --device-uri 'smb://user:pass@192.168.1.151/SLK-TL320'

QUEUE_NAME="thermal_slk_escpos"
PPD_PATH="/usr/share/cups/model/zjiang/zj80.ppd"
DRIVER_REPO="https://github.com/klirichek/zj-58.git"
BUILD_ROOT="/tmp/zj58_build"

HOST=""
SHARE=""
SMB_USER=""
SMB_PASS=""
DEVICE_URI=""

usage() {
  cat <<'EOF'
Usage:
  thermal_slk_escpos.sh [options]

Options:
  --device-uri URI           Full SMB URI (preferred if already known)
  --host HOST                SMB host/IP (used if --device-uri is not provided)
  --share SHARE              SMB printer share name
  --user USER                SMB username
  --pass PASS                SMB password
  --queue-name NAME          CUPS queue name (default: thermal_slk_escpos)
  --help                     Show help

Notes:
  - Creates/updates a NON-RAW CUPS queue using zj-58 ESC/POS driver.
  - Does not delete other queues.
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

validate_platform() {
  if [[ -r /etc/os-release ]]; then
    # shellcheck disable=SC1091
    source /etc/os-release
    if [[ "${ID:-}" != "ubuntu" || "${VERSION_ID:-}" != "24.04" ]]; then
      log "Detected ${PRETTY_NAME:-unknown}. Script is written for Ubuntu 24.04 but may still work."
    fi
  fi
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
  log "Installing CUPS and build dependencies..."
  apt-get update
  apt-get install -y \
    cups \
    cups-client \
    cups-filters \
    smbclient \
    git \
    cmake \
    build-essential \
    libcups2-dev \
    libcupsimage2-dev \
    libpng-dev
}

install_zj58_driver() {
  local repo_dir="${BUILD_ROOT}/zj-58"
  local build_dir="${repo_dir}/build"

  log "Building/installing zj-58 ESC/POS driver..."
  rm -rf "${BUILD_ROOT}"
  mkdir -p "${BUILD_ROOT}"
  git clone --depth 1 "${DRIVER_REPO}" "${repo_dir}"
  cmake -S "${repo_dir}" -B "${build_dir}"
  cmake --build "${build_dir}" -j"$(nproc)"
  cmake --install "${build_dir}"

  if [[ ! -f "${PPD_PATH}" ]]; then
    err "Expected PPD not found: ${PPD_PATH}"
    exit 1
  fi
}

configure_cups_queue() {
  log "Ensuring CUPS is running..."
  systemctl enable --now cups

  log "Creating/updating non-raw queue '${QUEUE_NAME}'..."
  lpadmin -p "${QUEUE_NAME}" -E -v "${DEVICE_URI}" -P "${PPD_PATH}"

  # Typical thermal defaults (adjust as needed for your paper/printer)
  lpadmin -p "${QUEUE_NAME}" -o PageSize=X70MMY210MM -o Resolution=203x203dpi
  lpadmin -p "${QUEUE_NAME}" -o OptionCutter=True -o FeedWhere=AfterJob -o FeedDist=2feed9mm

  cupsenable "${QUEUE_NAME}"
  cupsaccept "${QUEUE_NAME}"
}

show_result() {
  log "Queue configured. Current status:"
  lpstat -p "${QUEUE_NAME}" || true
  echo "---"
  lpoptions -p "${QUEUE_NAME}" -l | sed -n '1,40p' || true
}

main() {
  require_root
  parse_args "$@"
  validate_platform
  build_uri_if_needed
  install_packages
  install_zj58_driver
  configure_cups_queue
  show_result
  log "Done."
}

main "$@"

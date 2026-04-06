#!/usr/bin/env bash
set -euo pipefail

REPO="wkhtmltopdf/packaging"
API_URL="https://api.github.com/repos/${REPO}/releases/latest"

ARCH="$(dpkg --print-architecture)"
case "$ARCH" in
  amd64) ASSET_RE='wkhtmltox_.*\.jammy_amd64\.deb$' ;;
  arm64) ASSET_RE='wkhtmltox_.*\.jammy_arm64\.deb$' ;;
  *) echo "Unsupported arch: $ARCH"; exit 2 ;;
esac

sudo apt-get update
sudo apt-get install -y --no-install-recommends ca-certificates curl jq \
  fontconfig libfreetype6 libx11-6 libxext6 libxrender1 xfonts-75dpi xfonts-base \
  libjpeg-turbo8

JSON="$(curl -fsSL "$API_URL")"
URL="$(echo "$JSON" | jq -r --arg re "$ASSET_RE" '.assets[] | select(.name|test($re)) | .browser_download_url' | head -n1)"
NAME="$(echo "$JSON" | jq -r --arg re "$ASSET_RE" '.assets[] | select(.name|test($re)) | .name' | head -n1)"

if [[ -z "${URL}" || "${URL}" == "null" ]]; then
  echo "Could not find jammy .deb in latest release assets. Check ${REPO} releases."
  exit 3
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
deb="$tmp/$NAME"

curl -fL --retry 3 -o "$deb" "$URL"
sudo apt-get install -y "$deb"   # uses apt to resolve deps

wkhtmltopdf --version
wkhtmltoimage --version

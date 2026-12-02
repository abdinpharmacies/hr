#!/bin/bash
set -euo pipefail

echo "=== Odoo Nginx + Local CA HTTPS Setup (Merged Script) ==="

# ====== ASK CONFIG PATH ONLY ======
read -rp "Enter nginx config path (example /etc/nginx/conf.d/odoo19.conf): " NGINX_CONF

if [[ -z "${NGINX_CONF:-}" || ! -f "$NGINX_CONF" ]]; then
  echo "❌ Invalid config path."
  exit 1
fi

# ====== DETECT SERVER_NAME ======
SERVER_NAME=$(awk '
  $1=="server_name" {
    gsub(";","",$2);
    print $2;
    exit
  }
' "$NGINX_CONF")

if [[ -z "${SERVER_NAME:-}" ]]; then
  read -rp "Could not detect server_name. Enter server IP/domain: " SERVER_NAME
fi

echo "✔ Detected server_name: $SERVER_NAME"

# ====== DETECT UPSTREAM PORTS (odoo19 + odoo19_longpolling) ======
ODOO_PORT=$(awk '
  $1=="upstream" && $2=="odoo19" {inblock=1}
  inblock && $1=="server" {
    gsub(";","",$2);
    split($2,a,":");
    print a[2];
    exit
  }
  inblock && $0~/}/ {inblock=0}
' "$NGINX_CONF")

LONGPOLL_PORT=$(awk '
  $1=="upstream" && $2=="odoo19_longpolling" {inblock=1}
  inblock && $1=="server" {
    gsub(";","",$2);
    split($2,a,":");
    print a[2];
    exit
  }
  inblock && $0~/}/ {inblock=0}
' "$NGINX_CONF")

if [[ -z "${ODOO_PORT:-}" ]]; then
  read -rp "Could not detect Odoo upstream port. Enter it: " ODOO_PORT
fi

if [[ -z "${LONGPOLL_PORT:-}" ]]; then
  read -rp "Could not detect longpolling port. Enter it: " LONGPOLL_PORT
fi

echo "✔ Odoo port: $ODOO_PORT"
echo "✔ Longpolling port: $LONGPOLL_PORT"

# ====== CERTS DIR + FILES (same structure) ======
CERT_DIR="/etc/nginx/certs"

LOCALCA_KEY="$CERT_DIR/localCA.key"
LOCALCA_PEM="$CERT_DIR/localCA.pem"
LOCALCA_SRL="$CERT_DIR/localCA.srl"

SERVER_KEY="$CERT_DIR/odoo-local.key"
SERVER_CSR="$CERT_DIR/odoo-local.csr"
SERVER_CRT="$CERT_DIR/odoo-local.crt"
OPENSSL_CNF="$CERT_DIR/odoo-local-openssl.cnf"

mkdir -p "$CERT_DIR"

# ====== Ask for IP + optional DNS name for SAN ======
read -rp "Enter server IP for SAN (example 192.168.1.176): " SERVER_IP
read -rp "Enter DNS name for SAN (optional, press Enter to skip): " SERVER_DNS

# ====== Create or reuse Local CA ======
if [[ -f "$LOCALCA_KEY" && -f "$LOCALCA_PEM" ]]; then
  echo "ℹ Found existing Local CA:"
  echo "   - $LOCALCA_KEY"
  echo "   - $LOCALCA_PEM"
  read -rp "Reuse existing CA? (y/n): " REUSE_CA
  REUSE_CA=${REUSE_CA:-y}
else
  REUSE_CA="n"
fi

if [[ "$REUSE_CA" =~ ^[Yy]$ ]]; then
  echo "✔ Reusing existing Local CA."
else
  echo "🔐 Generating Local Root CA (localCA.key + localCA.pem)..."
  rm -f "$LOCALCA_KEY" "$LOCALCA_PEM" "$LOCALCA_SRL" 2>/dev/null || true

  openssl genrsa -out "$LOCALCA_KEY" 4096 >/dev/null 2>&1

  openssl req -x509 -new -nodes \
    -key "$LOCALCA_KEY" \
    -sha256 -days 3650 \
    -out "$LOCALCA_PEM" \
    -subj "/C=US/ST=Local/L=Local/O=Abdin/O=Odoo/OU=IT/CN=Abdin-LocalRootCA" >/dev/null 2>&1

  chmod 600 "$LOCALCA_KEY"
  echo "✔ Local CA generated."
fi

# ====== Generate server key + openssl config with SAN ======
echo "🔐 Generating server key + CSR + signed cert (odoo-local.*)..."

openssl genrsa -out "$SERVER_KEY" 2048 >/dev/null 2>&1
chmod 600 "$SERVER_KEY"

cat > "$OPENSSL_CNF" <<EOF
[ req ]
default_bits       = 2048
prompt             = no
default_md         = sha256
req_extensions     = req_ext
distinguished_name = dn

[ dn ]
C=US
ST=Local
L=Local
O=Odoo
OU=IT
CN=$SERVER_IP

[ req_ext ]
subjectAltName = @alt_names
extendedKeyUsage = serverAuth

[ alt_names ]
IP.1 = $SERVER_IP
EOF

if [[ -n "${SERVER_DNS:-}" ]]; then
  cat >> "$OPENSSL_CNF" <<EOF
DNS.1 = $SERVER_DNS
EOF
fi

# CSR
openssl req -new \
  -key "$SERVER_KEY" \
  -out "$SERVER_CSR" \
  -config "$OPENSSL_CNF" >/dev/null 2>&1

# Signed cert (creates localCA.srl if not present)
openssl x509 -req \
  -in "$SERVER_CSR" \
  -CA "$LOCALCA_PEM" \
  -CAkey "$LOCALCA_KEY" \
  -CAcreateserial \
  -out "$SERVER_CRT" \
  -days 825 \
  -sha256 \
  -extensions req_ext \
  -extfile "$OPENSSL_CNF" >/dev/null 2>&1

echo "✔ Certs created in $CERT_DIR"
echo "   - $(ls -1 "$CERT_DIR" | tr '\n' ' ' )"
echo

# ====== BACKUP OLD CONFIG ======
BACKUP="${NGINX_CONF}.bak.$(date +%F_%H%M%S)"
cp "$NGINX_CONF" "$BACKUP"
echo "📦 Backup saved: $BACKUP"

# ====== WRITE UPDATED CONFIG (uses CA-signed cert) ======
cat > "$NGINX_CONF" <<EOF
# Odoo server
upstream odoo19 {
    server 127.0.0.1:${ODOO_PORT};
}

upstream odoo19_longpolling {
    server 127.0.0.1:${LONGPOLL_PORT};
}

# HTTP -> HTTPS redirect
server {
    listen 80;
    server_name ${SERVER_NAME};
    return 301 https://\$host\$request_uri;
}

# HTTPS server
server {
    listen 443 ssl http2;
    server_name ${SERVER_NAME};

    ssl_certificate     ${SERVER_CRT};
    ssl_certificate_key ${SERVER_KEY};

    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;

    proxy_read_timeout 720s;
    proxy_connect_timeout 720s;
    proxy_send_timeout 720s;
    client_max_body_size 20M;

    proxy_set_header X-Forwarded-Host \$server_name;
    proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto https;
    proxy_set_header X-Real-IP \$remote_addr;

    access_log /var/log/nginx/odoo.access.log;
    error_log /var/log/nginx/odoo.error.log;

    location / {
        proxy_redirect off;
        proxy_pass http://odoo19;
    }

    location /longpolling {
        proxy_pass http://odoo19_longpolling;
    }

    location /websocket {
        proxy_pass http://odoo19_longpolling;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection Upgrade;
    }
}
EOF

# ====== TEST & RELOAD ======
echo "🧪 Testing nginx configuration..."
nginx -t

echo "🔄 Reloading nginx..."
systemctl reload nginx

echo
echo "✅ HTTPS enabled for https://${SERVER_NAME}"
echo
echo "=== Windows Trust Instructions ==="
echo "1) Copy this file to Windows:"
echo "   ${LOCALCA_PEM}"
echo "2) Install it in: Certificates (Local Computer) -> Trusted Root Certification Authorities"
echo "3) Close & reopen browser (and Clear SSL state if needed)."
echo
echo "=== Verification (SAN) ==="
echo "Run on server:"
echo "  openssl x509 -in ${SERVER_CRT} -noout -text | grep -A2 'Subject Alternative Name'"
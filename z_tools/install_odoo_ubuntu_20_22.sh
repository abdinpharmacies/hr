#!/bin/bash

# Exit immediately if a command exits with a non-zero status
set -e

# Check if the script is run by the root user
if [[ $(id -u) -ne 0 ]]; then
    echo "Must be root to run script"
    echo "USE:"
    echo "sudo su"
    echo "./install_odoo$Ver_ubuntu......."
    exit 1
fi

echo 'Enter Odoo Version (15, 16, 17):'
read -r Ver

echo "Enter Odoo Postgres&System User (e.g. odoo$Ver): "
read -r ODOOUSER

echo 'Enter Port  (e.g. 4050): '
read -r PORT

PLONG=$(( PORT + 3 ))

echo "##### Update package list then upgrade... #####"
apt update && apt upgrade -y;

echo "##### Installing Node.js 24.x from NodeSource #####"
apt install -y ca-certificates curl
curl -fsSL https://deb.nodesource.com/setup_24.x | bash -
apt install -y nodejs

echo "##### Installing System Dependencies #####"
apt install python3-pip python3-dev python3-venv python3-wheel build-essential libssl-dev libffi-dev libxml2-dev libxslt1-dev zlib1g-dev libldap2-dev libsasl2-dev libjpeg-dev libpq-dev git -y

echo "##### Installing rtlcss support"
npm install -g rtlcss

echo "##### Installing Postgresql #####"
apt install postgresql -y;  

systemctl enable postgresql

systemctl start postgresql

echo "##### Installing wkhtmltopdf #####"
apt install wkhtmltopdf -y;  

echo "##### Create postgres user #####"
su - postgres -c "
psql -c \"
DO \\\$\\\$
BEGIN
   IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$ODOOUSER') THEN
      CREATE ROLE $ODOOUSER CREATEDB LOGIN;
   END IF;
END
\\\$\\\$;
\"
"


echo "##### Create system user #####"
if ! id -u "$ODOOUSER" > /dev/null 2>&1; then
  useradd -m -d /opt/"$ODOOUSER" -U -r -s /bin/bash "$ODOOUSER"
fi

echo "##### Downloading odoo $Ver source code #####"
if [ ! -d /opt/"$ODOOUSER"/server ]; then
	git clone https://www.github.com/odoo/odoo --depth 1 --branch "$Ver".0 /opt/"$ODOOUSER"/server
fi


python3 -m venv /opt/"$ODOOUSER"/venv"$Ver"
/opt/"$ODOOUSER"/venv"$Ver"/bin/pip3 install --upgrade pip setuptools wheel
/opt/"$ODOOUSER"/venv"$Ver"/bin/pip3 install -r /opt/"$ODOOUSER"/server/requirements.txt


echo "##### make dir for custom addons #####"
if [ ! -d "/opt/$ODOOUSER/custom-addons" ]; then
	mkdir /opt/"$ODOOUSER"/custom-addons
fi


echo "##### create config file at etc/$ODOOUSER.conf #####"
bash -c "cat >/opt/$ODOOUSER/$ODOOUSER.conf <<EOL
[options]
db_host = False
db_port = False
db_user = $ODOOUSER
db_password = False
logfile = /opt/$ODOOUSER/odoo.log
addons_path = /opt/$ODOOUSER/server/addons,/opt/$ODOOUSER/custom-addons
xmlrpc_port = $PORT
http_port = $PORT
longpolling_port = $PLONG
gevent_port = $PLONG

xmlrpc_interface = 127.0.0.1
netrpc_interface = 127.0.0.1
http_interface = 127.0.0.1

limit_memory_hard = 1677721600
limit_memory_soft = 871088640
limit_request = 8192
limit_time_cpu = 1800
limit_time_real = 3600

max_cron_threads = 1
workers = 3
proxy_mode = True

;dbfilter =
;list_db = False

EOL"

echo "##### create log file #####"
touch /opt/"$ODOOUSER"/odoo.log

chown -R "$ODOOUSER":"$ODOOUSER" /opt/"$ODOOUSER"

echo "##### create service file at etc/systemd/system/$ODOOUSER.service #####"
bash -c "cat >/etc/systemd/system/$ODOOUSER.service <<EOL
[Unit]
Description=Odoo-server-v$Ver
Requires=postgresql.service
After=network.target postgresql.service

[Service]
Type=simple
SyslogIdentifier=$ODOOUSER
PermissionsStartOnly=true
User=$ODOOUSER
Group=$ODOOUSER
ExecStart=/opt/$ODOOUSER/venv$Ver/bin/python3 /opt/$ODOOUSER/server/odoo-bin -c /opt/$ODOOUSER/$ODOOUSER.conf --logfile /opt/$ODOOUSER/odoo.log
StandardOutput=journal+console

[Install]
WantedBy=multi-user.target
EOL"

sudo systemctl daemon-reload

sudo systemctl enable  "$ODOOUSER"

sudo systemctl start  "$ODOOUSER"

sudo systemctl restart  "$ODOOUSER"


echo '##### Odoo is Installed and Running Successfully at port $PORT  #####'
echo 'Press Enter to install nginx (Ctrl+C to quit)'
read -r

echo 'Enter server_name: '
read -r SERVER_NAME

echo 'Installing nginx ......'

apt install nginx nginx-extras certbot python3-certbot-nginx -y;

bash -c "cat >/etc/nginx/conf.d/${ODOOUSER}.conf <<'EOL'
# Odoo server
upstream $ODOOUSER {
    server 127.0.0.1:$PORT;
}

upstream ${ODOOUSER}_longpolling {
    server 127.0.0.1:$PLONG;
}

server {
    listen 80;  # will be - listen 443 - after running certbot
    server_name $SERVER_NAME; # www.$SERVER_NAME; # also if domain is not subdomain

    proxy_read_timeout 720s;
    proxy_connect_timeout 720s;
    proxy_send_timeout 720s;
    client_max_body_size 20M;

    # Add Headers for Odoo proxy mode
    proxy_set_header X-Forwarded-Host \$server_name;
    proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto https;
    proxy_set_header X-Real-IP \$remote_addr;


    # Log files
    access_log /var/log/nginx/odoo.access.log;
    error_log /var/log/nginx/odoo.error.log;

    # This if condition if domain is not subdomain
    #if (\$host = www.$SERVER_NAME) {
    #    return 301 https://$SERVER_NAME\$request_uri;
    #}

    # Redirect requests to Odoo backend server
    location / {
        proxy_redirect off;
        proxy_pass http://${ODOOUSER};
    }

    location /longpolling {
        proxy_pass http://${ODOOUSER}_longpolling;
    }

        location /websocket {
        proxy_pass http://${ODOOUSER}_longpolling;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "Upgrade";
    }


}

# # Uncomment After Running certbot
# server {
#    listen 80;
#    server_name $SERVER_NAME; # www.$SERVER_NAME; # also if domain is not subdomain

#    # Redirect all HTTP requests to HTTPS
#    return 301 https://\$host\$request_uri;
# }
EOL"

systemctl enable nginx;

systemctl start nginx;

echo 'configuring certbot for nginx'
certbot  --nginx

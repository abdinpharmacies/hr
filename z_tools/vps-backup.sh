#!/usr/bin/env bash
set -Eeuo pipefail
IFS=$'\n\t'

readonly TOOL_VERSION="1.0"
SCRIPT_PATH=${BASH_SOURCE[0]:-$0}
SCRIPT_DIR="$(CDPATH='' cd -- "$(dirname -- "$SCRIPT_PATH")" && pwd -P)"
DEFAULT_CONFIG="$SCRIPT_DIR/vps-backup.conf"
BACKUP_ROOT="$SCRIPT_DIR/backups"

MODE=""
CONFIG_FILE="$DEFAULT_CONFIG"
KEEP_STAGING=0
SKIP_SPACE_CHECK=0
STAGING=""
PARTIAL_ARCHIVE=""

declare -a EXTRA_PATHS=() EXCLUDE_PATHS=() INCLUDE_SERVICES=() EXCLUDE_SERVICES=()
declare -a ACTIVE_SERVICES=() MANAGED_SERVICES=() BACKUP_PATHS=()
declare -A PATH_REASON=() SEEN_PATH=() SERVICE_EXCLUDED=() PACKAGE_SET=() USER_SET=() GROUP_SET=()

usage() {
  cat <<'EOF'
Dynamic VPS backup

Discovers active application services, their users and paths, then creates a
root-only compressed backup beside this script. Running without arguments is
safe and only shows this help.

Usage:
  sudo ./vps-backup.sh --dry-run [options]
  sudo ./vps-backup.sh --run [options]

Options:
  --run                 Create and verify a backup archive.
  --dry-run             Show discovered services, paths and database actions.
  --config FILE         Use an override file (default: vps-backup.conf).
  --keep-staging        Keep the uncompressed folder after verification.
  --skip-space-check    Skip the pre-backup free-space safety check.
  -h, --help            Show this help.

Output:
  SCRIPT_DIR/backups/HOST_UTC-TIMESTAMP.tar.gz
  SCRIPT_DIR/backups/HOST_UTC-TIMESTAMP.tar.gz.sha256

Examples:
  sudo ./vps-backup.sh --dry-run
  sudo ./vps-backup.sh --run
  sudo ./vps-backup.sh --run --config /root/vps-backup.conf

The archive contains secrets (database data, TLS/VPN keys and environment
files). It is created as root:root with mode 0600 and is not encrypted.
EOF
}

log()  { printf '[INFO] %s\n' "$*"; }
warn() {
  printf '[WARN] %s\n' "$*" >&2
  if [[ -n "$STAGING" && -d "$STAGING/meta" ]]; then printf '%s\n' "$*" >> "$STAGING/meta/warnings.log"; fi
}
die()  { printf '[ERROR] %s\n' "$*" >&2; exit 1; }

cleanup() {
  local rc=$?
  if [[ -n "$PARTIAL_ARCHIVE" && -f "$PARTIAL_ARCHIVE" ]]; then
    case "$PARTIAL_ARCHIVE" in "$BACKUP_ROOT"/*.partial) rm -f -- "$PARTIAL_ARCHIVE";; esac
  fi
  if (( rc != 0 )) && [[ -n "$STAGING" && -d "$STAGING" ]]; then
    case "$STAGING" in "$BACKUP_ROOT"/*) rm -rf --one-file-system -- "$STAGING";; esac
  fi
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP

for arg in "$@"; do
  case "$arg" in -h|--help) usage; exit 0;; esac
done
(( $# > 0 )) || { usage; exit 0; }

while (( $# )); do
  case "$1" in
    --run) [[ -z "$MODE" ]] || die "Choose only one of --run or --dry-run"; MODE=run; shift;;
    --dry-run) [[ -z "$MODE" ]] || die "Choose only one of --run or --dry-run"; MODE=dry-run; shift;;
    --config) (( $# >= 2 )) || die "--config needs a file"; CONFIG_FILE=$2; shift 2;;
    --keep-staging) KEEP_STAGING=1; shift;;
    --skip-space-check) SKIP_SPACE_CHECK=1; shift;;
    *) die "Unknown argument: $1 (use --help)";;
  esac
done
[[ -n "$MODE" ]] || die "Choose --run or --dry-run"
(( EUID == 0 )) || die "Run this script as root (sudo)."
command -v systemctl >/dev/null || die "systemd/systemctl is required."
command -v tar >/dev/null || die "GNU tar is required."
command -v gzip >/dev/null || die "gzip is required."

trim() {
  local s=$1
  s="${s#"${s%%[![:space:]]*}"}"
  s="${s%"${s##*[![:space:]]}"}"
  printf '%s' "$s"
}

load_config() {
  [[ -e "$CONFIG_FILE" ]] || { [[ "$CONFIG_FILE" == "$DEFAULT_CONFIG" ]] && return 0; die "Config not found: $CONFIG_FILE"; }
  local raw key value line_no=0
  while IFS= read -r raw || [[ -n "$raw" ]]; do
    ((line_no+=1))
    raw=$(trim "$raw")
    [[ -z "$raw" || ${raw:0:1} == "#" ]] && continue
    [[ "$raw" == *=* ]] || die "$CONFIG_FILE:$line_no: expected KEY=VALUE"
    key=$(trim "${raw%%=*}"); value=$(trim "${raw#*=}")
    [[ -n "$value" ]] || die "$CONFIG_FILE:$line_no: empty value"
    case "$key" in
      EXTRA_PATH) [[ "$value" == /* ]] || die "$CONFIG_FILE:$line_no: path must be absolute"; EXTRA_PATHS+=("$value");;
      EXCLUDE_PATH) [[ "$value" == /* ]] || die "$CONFIG_FILE:$line_no: path must be absolute"; EXCLUDE_PATHS+=("$value");;
      INCLUDE_SERVICE) INCLUDE_SERVICES+=("$value");;
      EXCLUDE_SERVICE) EXCLUDE_SERVICES+=("$value"); SERVICE_EXCLUDED["$value"]=1;;
      *) die "$CONFIG_FILE:$line_no: unsupported key '$key'";;
    esac
  done < "$CONFIG_FILE"
}

safe_name() { printf '%s' "$1" | tr -cs 'A-Za-z0-9._-' '_'; }

is_excluded_path() {
  local p=$1 x
  for x in "${EXCLUDE_PATHS[@]}"; do [[ "$p" == "$x" || "$p" == "$x"/* ]] && return 0; done
  return 1
}

add_path() {
  local p=${1:-} reason=${2:-discovered} trust=${3:-guarded}
  [[ -n "$p" && "$p" == /* ]] || return 0
  [[ "$p" != *$'\n'* && "$p" != *$'\r'* && "$p" != *$'\t'* ]] || { warn "Rejected path containing control characters ($reason)"; return 0; }
  p=$(readlink -m -- "$p")
  [[ -e "$p" || -L "$p" ]] || { warn "Missing discovered path: $p ($reason)"; return 0; }
  is_excluded_path "$p" && { warn "Excluded by config: $p"; return 0; }
  case "$p" in /|/bin|/boot|/dev|/lib|/lib64|/proc|/run|/sbin|/sys|/usr|/var) warn "Rejected unsafe broad path: $p ($reason)"; return 0;; esac
  if [[ "$trust" == guarded ]]; then
    case "$p" in /opt/*|/srv/*|/home/*|/var/www/*|/usr/local/*) :;; *) warn "Skipped inferred path outside application roots: $p ($reason)"; return 0;; esac
  fi
  if [[ -z ${SEEN_PATH["$p"]+x} ]]; then
    SEEN_PATH["$p"]=1; PATH_REASON["$p"]=$reason; BACKUP_PATHS+=("$p")
  fi
}

add_user() {
  local row gid primary
  if [[ -n ${1:-} ]]; then
    USER_SET["$1"]=1
    row=$(getent passwd "$1" || true)
    if [[ -n "$row" ]]; then
      gid=$(cut -d: -f4 <<< "$row"); primary=$(getent group "$gid" | cut -d: -f1 || true)
      [[ -n "$primary" ]] && GROUP_SET["$primary"]=1
    fi
  fi
}
add_group() { if [[ -n ${1:-} ]]; then GROUP_SET["$1"]=1; fi; }
add_managed_service() { local s=$1; for x in "${MANAGED_SERVICES[@]:-}"; do [[ "$x" == "$s" ]] && return; done; MANAGED_SERVICES+=("$s"); }

record_package_for_file() {
  local f=${1:-} pkg
  [[ -e "$f" ]] || return 0
  pkg=$(dpkg-query -S "$f" 2>/dev/null | head -1 | cut -d: -f1 || true)
  [[ -n "$pkg" ]] && PACKAGE_SET["$pkg"]=1
  return 0
}

cmdline_for_service() {
  local service=$1 pid
  pid=$(systemctl show "$service" -p MainPID --value 2>/dev/null || true)
  if [[ "$pid" =~ ^[1-9][0-9]*$ && -r "/proc/$pid/cmdline" ]]; then tr '\0' ' ' < "/proc/$pid/cmdline"; else systemctl show "$service" -p ExecStart --value 2>/dev/null || true; fi
}

arg_after() {
  local cmd=$1 wanted=$2 token next=0
  local IFS=' '
  read -r -a _tokens <<< "$cmd"
  for token in "${_tokens[@]}"; do
    (( next )) && { printf '%s' "$token"; return 0; }
    [[ "$token" == "$wanted" ]] && next=1
    [[ "$token" == "$wanted="* ]] && { printf '%s' "${token#*=}"; return 0; }
  done
  return 1
}

discover_nginx() {
  add_path /etc/nginx "nginx configuration" trusted
  [[ -d /etc/letsencrypt ]] && add_path /etc/letsencrypt "TLS certificates" trusted
  [[ -d /var/lib/letsencrypt ]] && add_path /var/lib/letsencrypt "Let's Encrypt state" trusted
  local kind p
  while IFS=$'\t' read -r kind p; do
    p=$(trim "$p"); p=${p%;}; [[ "$p" == /* && "$p" != *'$'* ]] || continue
    if [[ "$kind" == root ]]; then add_path "$p" "nginx document root" guarded; else add_path "$p" "nginx referenced TLS file" trusted; fi
  done < <(nginx -T 2>/dev/null | sed -n -E 's/^[[:space:]]*(root|ssl_certificate|ssl_certificate_key)[[:space:]]+([^;]+);.*/\1\t\2/p' | sort -u || true)
}

discover_odoo() {
  local service=$1 cmd=$2 user=$3 config="" data="" addons="" home="" token root=""
  local IFS=' '
  config=$(arg_after "$cmd" -c || arg_after "$cmd" --config || true)
  [[ -n "$config" ]] && add_path "$config" "$service configuration" trusted
  for token in $cmd; do
    case "$token" in /opt/*/odoo-bin|/opt/*/venv*/bin/python*) root=${token#/opt/}; root=/opt/${root%%/*}; add_path "$root" "$service application tree" guarded; break;; esac
  done
  if [[ -n "$config" && -r "$config" ]]; then
    data=$(sed -n -E 's/^[[:space:]]*data_dir[[:space:]]*=[[:space:]]*(.*)[[:space:]]*$/\1/p' "$config" | tail -1)
    addons=$(sed -n -E 's/^[[:space:]]*addons_path[[:space:]]*=[[:space:]]*(.*)[[:space:]]*$/\1/p' "$config" | tail -1)
    [[ -n "$data" ]] && add_path "$data" "$service data_dir/filestore" trusted
    IFS=',' read -r -a _addons <<< "$addons"; for token in "${_addons[@]:-}"; do token=$(trim "$token"); [[ -n "$token" ]] && add_path "$token" "$service addons" trusted; done
  fi
  if [[ -n "$user" ]]; then
    home=$(getent passwd "$user" | cut -d: -f6 || true)
    [[ -n "$home" && -d "$home/.local/share/Odoo" ]] && add_path "$home/.local/share/Odoo" "$service default filestore" trusted
  fi
}

discover_generic_custom() {
  local service=$1 cmd=$2 work=$3 cwd=$4 envfile token exe project
  local IFS=' '
  [[ -n "$work" ]] && add_path "$work" "$service WorkingDirectory" guarded
  [[ -n "$cwd" && "$cwd" != / ]] && add_path "$cwd" "$service process cwd" guarded
  while IFS= read -r envfile; do [[ -n "$envfile" ]] && add_path "$envfile" "$service EnvironmentFile" trusted; done < <(systemctl show "$service" -p EnvironmentFiles --value 2>/dev/null | grep -oE 'path=[^ ;}]+' | cut -d= -f2 || true)
  exe=$(systemctl show "$service" -p ExecStart --value 2>/dev/null | sed -n -E 's/^\{ path=([^ ;]+).*/\1/p')
  if [[ "$exe" == /opt/* || "$exe" == /srv/* || "$exe" == /home/* || "$exe" == /usr/local/* ]]; then
    project=$(dirname "$exe")
    [[ "$project" == */bin ]] && project=$(dirname "$project")
    case "$project" in */.venv*|*/venv*) project=$(dirname "$project");; esac
    add_path "$project" "$service executable tree" guarded
  fi
  for token in $cmd; do
    case "$token" in /*.conf|/*.ini|/*.yaml|/*.yml|/*.json|/*.env) [[ -e "$token" ]] && add_path "$token" "$service command configuration" trusted;; esac
  done
}

discover_services() {
  mapfile -t ACTIVE_SERVICES < <(systemctl list-units --type=service --state=running --no-legend --plain | awk '{print $1}' | sort -u)
  local service fragment drops user group work pid cwd cmd exe managed handler
  for service in "${INCLUDE_SERVICES[@]}"; do
    if systemctl cat "$service" >/dev/null 2>&1; then ACTIVE_SERVICES+=("$service"); else warn "Configured service not found: $service"; fi
  done
  mapfile -t ACTIVE_SERVICES < <(printf '%s\n' "${ACTIVE_SERVICES[@]}" | sort -u)
  for service in "${ACTIVE_SERVICES[@]}"; do
    [[ -n ${SERVICE_EXCLUDED["$service"]+x} ]] && continue
    fragment=$(systemctl show "$service" -p FragmentPath --value 2>/dev/null || true)
    drops=$(systemctl show "$service" -p DropInPaths --value 2>/dev/null || true)
    user=$(systemctl show "$service" -p User --value 2>/dev/null || true); [[ -z "$user" ]] && user=root
    group=$(systemctl show "$service" -p Group --value 2>/dev/null || true)
    work=$(systemctl show "$service" -p WorkingDirectory --value 2>/dev/null || true); [[ "$work" == "!"* ]] && work=${work#!}
    pid=$(systemctl show "$service" -p MainPID --value 2>/dev/null || true)
    cwd=""; [[ "$pid" =~ ^[1-9][0-9]*$ ]] && cwd=$(readlink -f "/proc/$pid/cwd" 2>/dev/null || true)
    cmd=$(cmdline_for_service "$service")
    exe=$(systemctl show "$service" -p ExecStart --value 2>/dev/null | sed -n -E 's/^\{ path=([^ ;]+).*/\1/p')
    managed=0; handler=record-only
    case "$service" in
      nginx.service|apache2.service|httpd.service|clp-nginx.service) managed=1; handler=web; discover_nginx; [[ "$service" == clp-nginx.service ]] && add_path /home/clp/services/nginx "CloudPanel nginx" trusted;;
      postgresql*.service) managed=1; handler=postgresql; add_path /etc/postgresql "PostgreSQL configuration" trusted; local pgver; pgver=${service#postgresql@}; pgver=${pgver%%-*}; record_package_for_file "/usr/lib/postgresql/$pgver/bin/postgres";;
      mysql.service|mariadb.service) managed=1; handler=mysql; add_path /etc/mysql "MySQL configuration" trusted;;
      odoo*.service) managed=1; handler=odoo; discover_odoo "$service" "$cmd" "$user";;
      php*-fpm.service|clp-php-fpm.service) managed=1; handler=php; [[ -d /etc/php ]] && add_path /etc/php "PHP configuration" trusted; [[ "$service" == clp-* ]] && add_path /home/clp/services/php-fpm "CloudPanel PHP" trusted;;
      redis*.service) managed=1; handler=redis; add_path /etc/redis "Redis configuration" trusted;;
      memcached.service) managed=1; handler=memcached; add_path /etc/memcached.conf "Memcached configuration" trusted;;
      varnish.service) managed=1; handler=varnish; add_path /etc/varnish "Varnish configuration" trusted;;
      openvpn*.service) managed=1; handler=openvpn; add_path /etc/openvpn "OpenVPN configuration and keys" trusted;;
      zerotier-one.service) managed=1; handler=zerotier; add_path /var/lib/zerotier-one "ZeroTier identity and networks" trusted;;
      ztncui.service) managed=1; handler=ztncui; discover_generic_custom "$service" "$cmd" "$work" "$cwd";;
      rclone*.service)
        managed=1; handler=rclone
        local rhome rconfig
        rhome=$(getent passwd "$user" | cut -d: -f6 || true)
        rconfig=$(arg_after "$cmd" --config || true)
        if [[ -z "$rconfig" ]] && command -v rclone >/dev/null; then rconfig=$(runuser -u "$user" -- rclone config file 2>/dev/null | tail -1 || true); fi
        [[ -z "$rconfig" && -n "$rhome" ]] && rconfig="$rhome/.config/rclone/rclone.conf"
        [[ -f "$rconfig" ]] && add_path "$rconfig" "rclone configuration" trusted || warn "Could not locate rclone configuration for $service"
        ;;
      fail2ban.service) managed=1; handler=fail2ban; add_path /etc/fail2ban "fail2ban configuration" trusted;;
      cron.service|crond.service) managed=1; handler=cron; add_path /etc/crontab "system crontab" trusted; for p in /etc/cron.d /etc/cron.daily /etc/cron.hourly /etc/cron.weekly /etc/cron.monthly /var/spool/cron/crontabs; do [[ -e "$p" ]] && add_path "$p" "scheduled jobs" trusted; done;;
      *.service) if [[ "$fragment" == /etc/systemd/system/* ]]; then managed=1; handler=custom; discover_generic_custom "$service" "$cmd" "$work" "$cwd"; fi;;
    esac
    if (( managed )); then
      add_managed_service "$service"; add_user "$user"; [[ -n "$group" ]] && add_group "$group"
      [[ -n "$fragment" ]] && add_path "$fragment" "$service unit" trusted
      local IFS=' '; read -r -a _drop_paths <<< "$drops"; for p in "${_drop_paths[@]}"; do add_path "$p" "$service drop-in" trusted; done
      record_package_for_file "$exe"
      record_package_for_file "$fragment"
    fi
    if [[ "$MODE" == run ]]; then printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$service" "$managed" "$handler" "$user" "$group" "$work" "$fragment" "$(systemctl is-enabled "$service" 2>/dev/null || true)" >> "$STAGING/meta/services.tsv"; fi
  done
  [[ -d /etc/ufw ]] && add_path /etc/ufw "firewall configuration" trusted
  for p in "${EXTRA_PATHS[@]}"; do add_path "$p" "configured extra path" trusted; done
  return 0
}

collapse_nested_paths() {
  local p parent nested
  local -a compact=()
  for p in "${BACKUP_PATHS[@]}"; do
    nested=0
    for parent in "${BACKUP_PATHS[@]}"; do
      if [[ "$p" != "$parent" && "$p" == "$parent"/* ]]; then nested=1; break; fi
    done
    (( nested )) || compact+=("$p")
  done
  BACKUP_PATHS=("${compact[@]}")
}

prepare_staging() {
  local host stamp id
  host=$(safe_name "$(hostname -f 2>/dev/null || hostname)"); stamp=$(date -u +%Y%m%dT%H%M%SZ); id="${host}_${stamp}"
  install -d -m 0700 -o root -g root "$BACKUP_ROOT"
  STAGING="$BACKUP_ROOT/$id"; [[ ! -e "$STAGING" ]] || die "Staging already exists: $STAGING"
  install -d -m 0700 "$STAGING/meta" "$STAGING/rootfs" "$STAGING/databases/postgresql" "$STAGING/databases/mysql" "$STAGING/databases/redis" "$STAGING/dependencies"
  : > "$STAGING/meta/services.tsv"; : > "$STAGING/meta/warnings.log"
}

write_metadata() {
  local os_id=unknown os_ver=unknown pretty=unknown
  if [[ -r /etc/os-release ]]; then os_id=$(sed -n 's/^ID=//p' /etc/os-release | tr -d '"'); os_ver=$(sed -n 's/^VERSION_ID=//p' /etc/os-release | tr -d '"'); pretty=$(sed -n 's/^PRETTY_NAME=//p' /etc/os-release | tr -d '"'); fi
  {
    printf 'format_version\t1\n'; printf 'tool_version\t%s\n' "$TOOL_VERSION"; printf 'hostname\t%s\n' "$(hostname -f 2>/dev/null || hostname)"
    printf 'created_utc\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"; printf 'os_id\t%s\n' "$os_id"; printf 'os_version\t%s\n' "$os_ver"
    printf 'os_pretty\t%s\n' "$pretty"; printf 'kernel\t%s\n' "$(uname -r)"; printf 'consistency\tonline-non-atomic\n'
  } > "$STAGING/meta/metadata.tsv"
  printf 'path\treason\n' > "$STAGING/meta/paths.tsv"
  local p; for p in "${BACKUP_PATHS[@]}"; do printf '%s\t%s\n' "$p" "${PATH_REASON[$p]}" >> "$STAGING/meta/paths.tsv"; done
  printf 'name\tuid\tgid\thome\tshell\n' > "$STAGING/meta/users.tsv"
  local u row; for u in "${!USER_SET[@]}"; do row=$(getent passwd "$u" || true); [[ -n "$row" ]] && awk -F: -v OFS='\t' '{print $1,$3,$4,$6,$7}' <<< "$row" >> "$STAGING/meta/users.tsv"; done
  printf 'name\tgid\n' > "$STAGING/meta/groups.tsv"
  local g; for g in "${!GROUP_SET[@]}"; do row=$(getent group "$g" || true); [[ -n "$row" ]] && awk -F: -v OFS='\t' '{print $1,$3}' <<< "$row" >> "$STAGING/meta/groups.tsv"; done
  printf 'service\thandler\tcluster\tdatabase\tfile\n' > "$STAGING/meta/databases.tsv"
  systemctl list-units --type=service --state=running --no-legend --plain > "$STAGING/meta/active-services.txt"
}

capture_packages() {
  local b p version
  for b in nginx apache2 psql pg_dump pg_restore mysql mysqldump mariadb-dump redis-cli php python3 node rclone openvpn zerotier-cli; do
    p=$(command -v "$b" 2>/dev/null || true); [[ -n "$p" ]] && record_package_for_file "$p"
  done
  : > "$STAGING/meta/packages-required.txt"
  for p in "${!PACKAGE_SET[@]}"; do version=$(dpkg-query -W -f='${Version}' "$p" 2>/dev/null || true); [[ -n "$version" ]] && printf '%s\t%s\n' "$p" "$version"; done | sort > "$STAGING/meta/packages-required.txt"
  { printf 'sudo apt-get update\nsudo apt-get install'; cut -f1 "$STAGING/meta/packages-required.txt" | xargs -r printf ' %q'; printf '\n'; } > "$STAGING/meta/suggested-install-command.txt"
  local service cmd token venv out
  for service in "${MANAGED_SERVICES[@]}"; do
    cmd=$(cmdline_for_service "$service")
    local IFS=' '
    for token in $cmd; do
      case "$token" in */bin/python|*/bin/python3) venv=$(dirname "$(dirname "$token")"); if [[ -x "$venv/bin/pip" ]]; then out="$STAGING/dependencies/$(safe_name "$service")-pip-freeze.txt"; "$venv/bin/pip" freeze > "$out" 2>>"$STAGING/meta/warnings.log" || warn "pip freeze failed for $service"; fi; break;; esac
    done
  done
}

estimate_and_check_space() {
  (( SKIP_SPACE_CHECK )) && return 0
  local total=0 size avail needed p
  log "Estimating discovered path size..."
  for p in "${BACKUP_PATHS[@]}"; do size=$(du -sx --block-size=1 "$p" 2>/dev/null | awk '{print $1}' || printf 0); total=$((total + size)); done
  avail=$(df -PB1 "$BACKUP_ROOT" | awk 'NR==2 {print $4}')
  needed=$(( total + total / 5 + 536870912 ))
  log "Estimated input: $(numfmt --to=iec-i --suffix=B "$total" 2>/dev/null || printf '%s bytes' "$total")"
  (( avail >= needed )) || die "Not enough free space. Need roughly $(numfmt --to=iec-i --suffix=B "$needed"), available $(numfmt --to=iec-i --suffix=B "$avail"). Use --skip-space-check only if you verified space yourself."
}

copy_paths() {
  local list="$STAGING/meta/include-paths.nul" p rel
  local -a configured_excludes=()
  : > "$list"
  for p in "${BACKUP_PATHS[@]}"; do rel=${p#/}; printf '%s\0' "$rel" >> "$list"; done
  for p in "${EXCLUDE_PATHS[@]}"; do rel=${p#/}; configured_excludes+=("--exclude=$rel" "--exclude=$rel/*"); done
  (( ${#BACKUP_PATHS[@]} )) || return 0
  tar -C / --null -T "$list" --ignore-failed-read \
    "${configured_excludes[@]}" \
    --exclude='*/.venv' --exclude='*/venv' --exclude='*/venv[0-9]*' --exclude='*/node_modules' \
    --exclude='*/__pycache__' --exclude='*/.cache' --exclude='*.pyc' --exclude='*.pyo' \
    --exclude='*.log' --exclude='*/logs/*' --exclude='*/tmp/*' -cpf - \
    2>>"$STAGING/meta/warnings.log" | tar -C "$STAGING/rootfs" -xpf -
}

dump_postgresql() {
  command -v pg_lsclusters >/dev/null || return 0
  command -v pg_dump >/dev/null || { warn "PostgreSQL is active but pg_dump is unavailable"; return 1; }
  local ver cluster port status owner datadir logfile cluster_id db idx file safe
  while IFS=' ' read -r ver cluster port status owner datadir logfile; do
    [[ "$status" == online ]] || continue
    cluster_id="$ver/$cluster"; safe=$(safe_name "$ver-$cluster")
    log "Dumping PostgreSQL cluster $cluster_id"
    runuser -u postgres -- pg_dumpall --cluster "$cluster_id" --globals-only > "$STAGING/databases/postgresql/${safe}-globals.sql"
    idx=0
    while IFS= read -r db; do
      [[ -n "$db" ]] || continue; ((idx+=1)); file="${safe}-$(printf '%03d' "$idx")-$(safe_name "$db").dump"
      runuser -u postgres -- pg_dump --cluster "$cluster_id" --format=custom --create --dbname="$db" > "$STAGING/databases/postgresql/$file"
      pg_restore --list "$STAGING/databases/postgresql/$file" >/dev/null
      printf 'postgresql\tpostgresql\t%s\t%s\t%s\n' "$cluster_id" "$db" "databases/postgresql/$file" >> "$STAGING/meta/databases.tsv"
    done < <(runuser -u postgres -- psql --cluster "$cluster_id" -Atqc "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate ORDER BY datname")
  done < <(pg_lsclusters --no-header 2>/dev/null)
}

dump_mysql() {
  systemctl is-active --quiet mysql.service 2>/dev/null || systemctl is-active --quiet mariadb.service 2>/dev/null || return 0
  local dumper; dumper=$(command -v mysqldump || command -v mariadb-dump || true)
  [[ -n "$dumper" ]] || { warn "MySQL/MariaDB is active but no dump utility is available"; return 1; }
  log "Dumping all MySQL/MariaDB databases"
  "$dumper" --all-databases --add-drop-database --single-transaction --quick --routines --events --triggers > "$STAGING/databases/mysql/all-databases.sql"
  [[ -s "$STAGING/databases/mysql/all-databases.sql" ]] || die "MySQL dump is empty"
  printf 'mysql\tmysql\tdefault\tall\tdatabases/mysql/all-databases.sql\n' >> "$STAGING/meta/databases.tsv"
}

dump_redis() {
  systemctl is-active --quiet redis-server.service 2>/dev/null || return 0
  command -v redis-cli >/dev/null || { warn "Redis is active but redis-cli is unavailable"; return 0; }
  log "Attempting online Redis RDB export"
  if redis-cli --rdb "$STAGING/databases/redis/dump.rdb" >/dev/null 2>>"$STAGING/meta/warnings.log"; then
    printf 'redis\tredis\tdefault\tdefault\tdatabases/redis/dump.rdb\n' >> "$STAGING/meta/databases.tsv"
  else
    rm -f -- "$STAGING/databases/redis/dump.rdb"
    warn "Redis live export failed (authentication may be required); configuration was still captured"
  fi
}

show_discovery() {
  printf '\nDetected active services: %s\n' "${#ACTIVE_SERVICES[@]}"
  printf 'Managed application/dependency services:\n'; printf '  - %s\n' "${MANAGED_SERVICES[@]:-none}"
  printf '\nBackup paths:\n'; local p; for p in "${BACKUP_PATHS[@]}"; do printf '  - %s  [%s]\n' "$p" "${PATH_REASON[$p]}"; done
  printf '\nDatabase actions:\n'
  command -v pg_lsclusters >/dev/null && pg_lsclusters --no-header 2>/dev/null | awk '$4=="online" {printf "  - PostgreSQL logical dump: %s/%s on port %s\n",$1,$2,$3}' || true
  (systemctl is-active --quiet mysql.service 2>/dev/null || systemctl is-active --quiet mariadb.service 2>/dev/null) && printf '  - MySQL/MariaDB logical dump: all databases\n' || true
  systemctl is-active --quiet redis-server.service 2>/dev/null && printf '  - Redis online RDB export (best effort)\n' || true
  printf '\nDefault exclusions: virtualenvs, node_modules, caches, bytecode, logs, temporary files.\n'
}

load_config
umask 077
if [[ "$MODE" == run ]]; then prepare_staging; fi
log "Discovering active services on $(hostname -f 2>/dev/null || hostname)..."
discover_services
collapse_nested_paths
show_discovery
if [[ "$MODE" == dry-run ]]; then
  printf '\nDry run complete. No backup files were created.\nRun this to create it:\n  sudo %q --run --config %q\n' "$0" "$CONFIG_FILE"
  STAGING=""
  exit 0
fi

write_metadata
capture_packages
estimate_and_check_space
log "Copying discovered files into staging..."
copy_paths
dump_postgresql
dump_mysql
dump_redis

  (cd "$STAGING" && find meta databases dependencies -type f ! -path 'meta/content.sha256' -print0 | sort -z | xargs -0 sha256sum) > "$STAGING/meta/content.sha256"
archive="$BACKUP_ROOT/$(basename "$STAGING").tar.gz"
PARTIAL_ARCHIVE="$archive.partial"
log "Compressing staging folder..."
tar -C "$BACKUP_ROOT" -czf "$PARTIAL_ARCHIVE" "$(basename "$STAGING")"
gzip -t "$PARTIAL_ARCHIVE"
tar -tzf "$PARTIAL_ARCHIVE" >/dev/null
mv -- "$PARTIAL_ARCHIVE" "$archive"; PARTIAL_ARCHIVE=""
(cd "$BACKUP_ROOT" && sha256sum "$(basename "$archive")") > "$archive.sha256"
chmod 0600 "$archive" "$archive.sha256"; chown root:root "$archive" "$archive.sha256"

if (( ! KEEP_STAGING )); then
  case "$STAGING" in "$BACKUP_ROOT"/*) rm -rf --one-file-system -- "$STAGING";; *) die "Internal safety check refused staging cleanup";; esac
fi
STAGING=""
printf '\nBackup completed successfully.\nArchive:  %s\nChecksum: %s\nRestore validation example:\n  sudo %q %q\n' "$archive" "$archive.sha256" "$SCRIPT_DIR/vps-restore.sh" "$archive"

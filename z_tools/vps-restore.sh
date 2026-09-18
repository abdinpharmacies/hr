#!/usr/bin/env bash
set -Eeuo pipefail
IFS=$'\n\t'

SCRIPT_PATH=${BASH_SOURCE[0]:-$0}
SCRIPT_DIR="$(CDPATH='' cd -- "$(dirname -- "$SCRIPT_PATH")" && pwd -P)"
BACKUP_ROOT="$SCRIPT_DIR/backups"
ARCHIVE=""
APPLY=0
OVERWRITE=0
TEMP_DIR=""
BUNDLE=""
ROLLBACK_ARCHIVE=""
declare -a MANAGED_SERVICES=() FILE_CONFLICTS=() DB_CONFLICTS=() MISSING_PACKAGES=()

usage() {
  cat <<'EOF'
Dynamic VPS restore

Validates or restores an archive created by vps-backup.sh. With no --apply
flag, this script performs validation only and changes nothing.

Usage:
  sudo ./vps-restore.sh BACKUP.tar.gz
  sudo ./vps-restore.sh BACKUP.tar.gz --apply
  sudo ./vps-restore.sh BACKUP.tar.gz --apply --overwrite

Options:
  --apply       Restore users, files, databases and service state.
  --overwrite   Allow existing paths/databases to be replaced. A verified
                rollback archive is created first.
  -h, --help    Show this help.

Recommended workflow:
  1. Copy this script, the .tar.gz, and its .sha256 file to the new VPS.
  2. sudo ./vps-restore.sh BACKUP.tar.gz
  3. Install the exact packages printed by validation.
  4. Run validation again.
  5. sudo ./vps-restore.sh BACKUP.tar.gz --apply --overwrite

Restore requires a compatible Ubuntu version and does not install packages.
EOF
}

log()  { printf '[INFO] %s\n' "$*"; }
warn() { printf '[WARN] %s\n' "$*" >&2; }
die()  { printf '[ERROR] %s\n' "$*" >&2; exit 1; }

cleanup() {
  local rc=$?
  if [[ -n "$TEMP_DIR" && -d "$TEMP_DIR" ]]; then
    case "$TEMP_DIR" in /tmp/vps-restore.*|/var/tmp/vps-restore.*) rm -rf --one-file-system -- "$TEMP_DIR";; esac
  fi
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP

(( $# > 0 )) || { usage; exit 0; }
while (( $# )); do
  case "$1" in
    -h|--help) usage; exit 0;;
    --apply) APPLY=1; shift;;
    --overwrite) OVERWRITE=1; shift;;
    --*) die "Unknown option: $1 (use --help)";;
    *) [[ -z "$ARCHIVE" ]] || die "Only one archive may be supplied"; ARCHIVE=$1; shift;;
  esac
done
[[ -n "$ARCHIVE" ]] || die "Supply a backup archive (use --help)."
[[ -f "$ARCHIVE" ]] || die "Archive not found: $ARCHIVE"
ARCHIVE=$(readlink -f -- "$ARCHIVE")
(( EUID == 0 )) || die "Run this script as root (sudo)."
(( OVERWRITE == 0 || APPLY == 1 )) || die "--overwrite requires --apply"
for cmd in tar gzip sha256sum systemctl awk sed; do command -v "$cmd" >/dev/null || die "Required command is missing: $cmd"; done
umask 077

verify_outer_checksum() {
  local checksum_file="$ARCHIVE.sha256" expected actual
  [[ -f "$checksum_file" ]] || die "Checksum file is missing: $checksum_file"
  expected=$(awk 'NR==1 {print $1}' "$checksum_file")
  [[ "$expected" =~ ^[0-9a-fA-F]{64}$ ]] || die "Invalid checksum file"
  actual=$(sha256sum "$ARCHIVE" | awk '{print $1}')
  [[ "$actual" == "$expected" ]] || die "Archive SHA-256 mismatch"
  gzip -t "$ARCHIVE" || die "gzip verification failed"
  log "Archive checksum and gzip stream are valid."
}

validate_archive_paths() {
  local entry first=""
  while IFS= read -r entry; do
    [[ -n "$entry" ]] || continue
    [[ "$entry" != /* ]] || die "Unsafe absolute archive member: $entry"
    [[ "/$entry/" != *"/../"* ]] || die "Unsafe parent traversal in archive: $entry"
    [[ "$entry" != *$'\t'* && "$entry" != *$'\r'* ]] || die "Unsafe control character in archive member"
    [[ -n "$first" ]] || first=${entry%%/*}
    [[ "${entry%%/*}" == "$first" ]] || die "Archive contains more than one top-level directory"
  done < <(tar -tzf "$ARCHIVE")
  [[ -n "$first" ]] || die "Archive is empty"
  printf '%s' "$first"
}

meta_value() { awk -F '\t' -v key="$1" '$1==key {sub($1 FS,""); print; exit}' "$BUNDLE/meta/metadata.tsv"; }

verify_inner_content() {
  [[ -f "$BUNDLE/meta/content.sha256" ]] || die "Archive content checksum manifest is missing"
  (cd "$BUNDLE" && sha256sum -c meta/content.sha256 >/dev/null) || die "One or more internal files failed checksum validation"
  log "Internal metadata and database dump checksums are valid."
}

validate_os() {
  local source_id source_ver target_id=unknown target_ver=unknown
  source_id=$(meta_value os_id); source_ver=$(meta_value os_version)
  [[ -r /etc/os-release ]] && target_id=$(sed -n 's/^ID=//p' /etc/os-release | tr -d '"')
  [[ -r /etc/os-release ]] && target_ver=$(sed -n 's/^VERSION_ID=//p' /etc/os-release | tr -d '"')
  [[ "$source_id" == "$target_id" && "$source_ver" == "$target_ver" ]] || die "OS mismatch: backup is $source_id $source_ver, target is $target_id $target_ver"
  log "OS compatibility check passed: $target_id $target_ver"
}

check_packages() {
  local pkg version installed
  while IFS=$'\t' read -r pkg version; do
    [[ -n "$pkg" ]] || continue
    installed=$(dpkg-query -W -f='${Version}' "$pkg" 2>/dev/null || true)
    [[ -n "$installed" ]] || MISSING_PACKAGES+=("$pkg")
  done < "$BUNDLE/meta/packages-required.txt"
  if (( ${#MISSING_PACKAGES[@]} )); then
    printf '\nMissing required packages:\n'; printf '  - %s\n' "${MISSING_PACKAGES[@]}"
    printf '\nInstall them explicitly, then validate again:\n  sudo apt-get update\n  sudo apt-get install'; printf ' %q' "${MISSING_PACKAGES[@]}"; printf '\n'
  else log "All captured required packages are installed."; fi
}

load_services() {
  local service managed handler rest
  while IFS=$'\t' read -r service managed handler rest; do
    [[ "$managed" == 1 ]] && MANAGED_SERVICES+=("$service")
  done < "$BUNDLE/meta/services.tsv"
}

check_identity_collisions() {
  local name uid gid home shell existing id_owner existing_id
  [[ -f "$BUNDLE/meta/groups.tsv" ]] && while IFS=$'\t' read -r name gid; do
    [[ "$name" == name || -z "$name" ]] && continue
    existing=$(getent group "$name" || true)
    if [[ -z "$existing" ]]; then
      id_owner=$(getent group "$gid" | cut -d: -f1 || true)
      [[ -z "$id_owner" ]] || die "GID $gid required by group $name is already used by $id_owner"
    else
      existing_id=$(cut -d: -f3 <<< "$existing")
      [[ "$existing_id" == "$gid" ]] || die "Group $name exists with GID $existing_id, but backup requires GID $gid"
    fi
  done < "$BUNDLE/meta/groups.tsv"
  while IFS=$'\t' read -r name uid gid home shell; do
    [[ "$name" == name || -z "$name" ]] && continue
    existing=$(getent passwd "$name" || true)
    if [[ -z "$existing" ]]; then
      id_owner=$(getent passwd "$uid" | cut -d: -f1 || true)
      [[ -z "$id_owner" ]] || die "UID $uid required by user $name is already used by $id_owner"
    else
      existing_id=$(cut -d: -f3 <<< "$existing")
      [[ "$existing_id" == "$uid" ]] || die "User $name exists with UID $existing_id, but backup requires UID $uid"
    fi
  done < "$BUNDLE/meta/users.tsv"
}

check_conflicts() {
  local p reason cluster db file handler
  while IFS=$'\t' read -r p reason; do
    [[ "$p" == path || -z "$p" ]] && continue
    [[ -e "$p" || -L "$p" ]] && FILE_CONFLICTS+=("$p")
  done < "$BUNDLE/meta/paths.tsv"
  while IFS=$'\t' read -r handler _ cluster db file; do
    [[ "$handler" == service || -z "$handler" ]] && continue
    case "$handler" in
      postgresql)
        if command -v psql >/dev/null && runuser -u postgres -- psql --cluster "$cluster" -Atqc "select 1 from pg_database where datname = :'dbname'" --set="dbname=$db" 2>/dev/null | grep -qx 1; then DB_CONFLICTS+=("PostgreSQL $cluster/$db"); fi;;
      mysql) command -v mysql >/dev/null && mysql -NBe 'SELECT 1' >/dev/null 2>&1 && DB_CONFLICTS+=("MySQL/MariaDB databases");;
      redis) [[ -e /var/lib/redis/dump.rdb ]] && DB_CONFLICTS+=("Redis persistence");;
    esac
  done < "$BUNDLE/meta/databases.tsv"
}

show_summary() {
  printf '\nBackup source: %s\n' "$(meta_value hostname)"
  printf 'Created UTC:   %s\n' "$(meta_value created_utc)"
  printf 'Consistency:   %s\n' "$(meta_value consistency)"
  printf 'Managed services (%s):\n' "${#MANAGED_SERVICES[@]}"; printf '  - %s\n' "${MANAGED_SERVICES[@]:-none}"
  printf 'Existing path conflicts: %s\n' "${#FILE_CONFLICTS[@]}"
  (( ${#FILE_CONFLICTS[@]} )) && printf '  - %s\n' "${FILE_CONFLICTS[@]}"
  printf 'Existing database conflicts: %s\n' "${#DB_CONFLICTS[@]}"
  (( ${#DB_CONFLICTS[@]} )) && printf '  - %s\n' "${DB_CONFLICTS[@]}"
  [[ -s "$BUNDLE/meta/warnings.log" ]] && { printf '\nWarnings recorded during backup:\n'; sed 's/^/  /' "$BUNDLE/meta/warnings.log"; }
  return 0
}

create_identities() {
  local name uid gid home shell
  if [[ -f "$BUNDLE/meta/groups.tsv" ]]; then
    while IFS=$'\t' read -r name gid; do
      [[ "$name" == name || -z "$name" ]] && continue
      getent group "$name" >/dev/null || groupadd --gid "$gid" "$name"
    done < "$BUNDLE/meta/groups.tsv"
  fi
  while IFS=$'\t' read -r name uid gid home shell; do
    [[ "$name" == name || -z "$name" ]] && continue
    if ! getent passwd "$name" >/dev/null; then
      getent group "$gid" >/dev/null || groupadd --gid "$gid" "$name"
      useradd --uid "$uid" --gid "$gid" --home-dir "$home" --shell "$shell" --no-create-home "$name"
    fi
  done < "$BUNDLE/meta/users.tsv"
}

dump_rollback_databases() {
  local dest=$1 ver cluster port status owner datadir logfile db idx=0 safe dumper
  install -d -m 0700 "$dest/postgresql" "$dest/mysql"
  if command -v pg_lsclusters >/dev/null; then
    while IFS=' ' read -r ver cluster port status owner datadir logfile; do
      [[ "$status" == online ]] || continue; safe="$(printf '%s-%s' "$ver" "$cluster" | tr -cs 'A-Za-z0-9._-' '_')"
      runuser -u postgres -- pg_dumpall --cluster "$ver/$cluster" --globals-only > "$dest/postgresql/${safe}-globals.sql"
      while IFS= read -r db; do ((idx+=1)); runuser -u postgres -- pg_dump --cluster "$ver/$cluster" -Fc --create --dbname="$db" > "$dest/postgresql/${safe}-${idx}.dump"; done < <(runuser -u postgres -- psql --cluster "$ver/$cluster" -Atqc "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate")
    done < <(pg_lsclusters --no-header 2>/dev/null)
  fi
  dumper=$(command -v mysqldump || command -v mariadb-dump || true)
  [[ -z "$dumper" ]] || "$dumper" --all-databases --add-drop-database --single-transaction --quick --routines --events --triggers > "$dest/mysql/all-databases.sql"
}

create_rollback() {
  local stamp host rollback_dir paths_file p reason rel
  install -d -m 0700 "$BACKUP_ROOT"
  stamp=$(date -u +%Y%m%dT%H%M%SZ); host=$(hostname -s | tr -cs 'A-Za-z0-9._-' '_')
  rollback_dir=$(mktemp -d "$BACKUP_ROOT/.rollback.XXXXXX")
  paths_file="$rollback_dir/paths.nul"; : > "$paths_file"
  while IFS=$'\t' read -r p reason; do [[ "$p" == path || ! -e "$p" ]] && continue; rel=${p#/}; printf '%s\0' "$rel" >> "$paths_file"; done < "$BUNDLE/meta/paths.tsv"
  if [[ -s "$paths_file" ]]; then tar -C / --null -T "$paths_file" -czpf "$rollback_dir/existing-files.tar.gz"; fi
  dump_rollback_databases "$rollback_dir/databases"
  ROLLBACK_ARCHIVE="$BACKUP_ROOT/pre-restore_${host}_${stamp}.tar.gz"
  tar -C "$rollback_dir" -czf "$ROLLBACK_ARCHIVE.partial" .
  gzip -t "$ROLLBACK_ARCHIVE.partial"; mv "$ROLLBACK_ARCHIVE.partial" "$ROLLBACK_ARCHIVE"
  (cd "$BACKUP_ROOT" && sha256sum "$(basename "$ROLLBACK_ARCHIVE")") > "$ROLLBACK_ARCHIVE.sha256"
  chmod 0600 "$ROLLBACK_ARCHIVE" "$ROLLBACK_ARCHIVE.sha256"
  rm -rf --one-file-system -- "$rollback_dir"
  log "Rollback archive created: $ROLLBACK_ARCHIVE"
}

stop_managed_services() {
  local s
  for s in "${MANAGED_SERVICES[@]}"; do
    case "$s" in postgresql*.service|mysql.service|mariadb.service) continue;; esac
    systemctl is-active --quiet "$s" 2>/dev/null && { log "Stopping $s"; systemctl stop "$s"; }
  done
  return 0
}

restore_files() {
  log "Restoring filesystem paths and ownership..."
  tar -C "$BUNDLE/rootfs" -cpf - . | tar -C / -xpf - --overwrite
  systemctl daemon-reload
}

restore_postgresql() {
  local handler ignored cluster db file globals seen=""
  while IFS=$'\t' read -r handler ignored cluster db file; do
    [[ "$handler" == postgresql ]] || continue
    if [[ "$seen" != *"|$cluster|"* ]]; then
      systemctl restart "postgresql@${cluster%/*}-${cluster#*/}.service" 2>/dev/null || systemctl restart postgresql.service 2>/dev/null || true
      globals="$BUNDLE/databases/postgresql/$(printf '%s' "$cluster" | tr '/' '-')-globals.sql"
      if [[ -f "$globals" ]]; then runuser -u postgres -- psql --cluster "$cluster" --dbname=postgres --set ON_ERROR_STOP=0 < "$globals" >/dev/null 2>&1 || true; fi
      seen+="|$cluster|"
    fi
    log "Restoring PostgreSQL $cluster/$db"
    runuser -u postgres -- pg_restore --cluster "$cluster" --clean --if-exists --create --dbname=template1 < "$BUNDLE/$file"
  done < "$BUNDLE/meta/databases.tsv"
}

restore_mysql() {
  [[ -s "$BUNDLE/databases/mysql/all-databases.sql" ]] || return 0
  systemctl restart mysql.service 2>/dev/null || systemctl restart mariadb.service 2>/dev/null || true
  log "Restoring all MySQL/MariaDB databases"
  mysql < "$BUNDLE/databases/mysql/all-databases.sql"
}

restore_redis() {
  [[ -s "$BUNDLE/databases/redis/dump.rdb" ]] || return 0
  local dir filename
  dir=$(redis-cli --raw CONFIG GET dir 2>/dev/null | tail -1 || true); filename=$(redis-cli --raw CONFIG GET dbfilename 2>/dev/null | tail -1 || true)
  if [[ -z "$dir" || -z "$filename" ]]; then warn "Redis dump exists but its destination could not be queried; restore it manually from $BUNDLE/databases/redis/dump.rdb"; return 0; fi
  systemctl stop redis-server.service
  install -o redis -g redis -m 0600 "$BUNDLE/databases/redis/dump.rdb" "$dir/$filename"
  systemctl start redis-server.service
}

validate_and_start_services() {
  local service managed handler user group work fragment enabled rest
  command -v nginx >/dev/null && nginx -t
  while IFS=$'\t' read -r service managed handler user group work fragment enabled rest; do
    [[ "$managed" == 1 ]] || continue
    systemctl cat "$service" >/dev/null 2>&1 || { warn "Restored unit is unavailable: $service"; continue; }
    case "$enabled" in enabled|enabled-runtime|indirect) systemctl enable "$service" >/dev/null 2>&1 || true;; esac
    log "Starting $service"
    systemctl restart "$service" || warn "Service failed to start: $service"
  done < "$BUNDLE/meta/services.tsv"
}

verify_outer_checksum
top=$(validate_archive_paths)
TEMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/vps-restore.XXXXXX")
tar -C "$TEMP_DIR" -xzf "$ARCHIVE"
BUNDLE="$TEMP_DIR/$top"
[[ -f "$BUNDLE/meta/metadata.tsv" && -f "$BUNDLE/meta/services.tsv" && -d "$BUNDLE/rootfs" ]] || die "Not a supported VPS backup archive"
[[ "$(meta_value format_version)" == 1 ]] || die "Unsupported backup format version"
verify_inner_content
validate_os
check_packages
load_services
check_identity_collisions
check_conflicts
show_summary

if (( ! APPLY )); then
  printf '\nValidation completed; no changes were made.\n'
  (( ${#MISSING_PACKAGES[@]} )) && printf 'Install the missing packages shown above before restoring.\n'
  if (( ${#FILE_CONFLICTS[@]} + ${#DB_CONFLICTS[@]} )); then printf 'Conflicts exist; after review, restore with:\n  sudo %q %q --apply --overwrite\n' "$0" "$ARCHIVE"; else printf 'To restore, run:\n  sudo %q %q --apply\n' "$0" "$ARCHIVE"; fi
  exit 0
fi
(( ${#MISSING_PACKAGES[@]} == 0 )) || die "Install the missing packages listed above, then run restore again."
if (( ${#FILE_CONFLICTS[@]} + ${#DB_CONFLICTS[@]} )) && (( ! OVERWRITE )); then die "Existing paths or databases would be changed. Re-run with --apply --overwrite after reviewing the validation output."; fi
if (( OVERWRITE )); then create_rollback; fi

create_identities
stop_managed_services
restore_files
restore_postgresql
restore_mysql
restore_redis
validate_and_start_services

printf '\nRestore completed. Review any warnings and service status with:\n  systemctl --failed\n'
if [[ -n "$ROLLBACK_ARCHIVE" ]]; then printf 'Rollback archive: %s\n' "$ROLLBACK_ARCHIVE"; fi

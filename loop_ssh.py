#!/usr/bin/env python3
import argparse
import subprocess
import sys
from datetime import datetime

REPO_PATH = "/opt/odoo19/custom-addons"
SERVICE_NAME = "odoo19.service"


def log(message: str):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{now}] {message}")


def build_remote_command():
    return f"""
set -Eeuo pipefail

echo "=============================="
echo "Host: $(hostname)"
echo "User: $(whoami)"
echo "=============================="

git -C {REPO_PATH} pull

echo "Restarting service..."
systemctl stop {SERVICE_NAME}

# sudo -u odoo19 /opt/odoo19/venv19/bin/python /opt/odoo19/server/odoo-bin -d abdin_replica19 -i ab_contract,ab_sales_models_replication --addons-path=/opt/odoo19/server/addons,/opt/odoo19/custom-addons --stop-after-init
sudo -u odoo19 /opt/odoo19/venv19/bin/python /opt/odoo19/server/odoo-bin -d abdin_replica19 -u ab_promo_program,ab_sales --addons-path=/opt/odoo19/server/addons,/opt/odoo19/custom-addons --stop-after-init

systemctl start {SERVICE_NAME}

echo "Service status:"
systemctl is-active {SERVICE_NAME}
"""


def run_host(host, command):
    cmd = ["ssh", host, "bash", "-lc", command]

    log(f"Connecting to {host}")
    try:
        result = subprocess.run(
            cmd,
            text=True,
            capture_output=True,
            timeout=600
        )
    except Exception as e:
        log(f"CONNECTION ERROR {host}: {e}")
        print(f"\n----- {host} STDOUT -----")
        print("(empty)")
        print(f"----- {host} STDERR -----")
        print(str(e))
        return 255

    print(f"\n----- {host} STDOUT -----")
    print(result.stdout or "(empty)")

    if result.stderr:
        print(f"----- {host} STDERR -----")
        print(result.stderr)

    return result.returncode


def main():
    parser = argparse.ArgumentParser(
        description="Git pull + restart Odoo on SSH servers"
    )
    parser.add_argument(
        "hosts",
        nargs="+",
        help="SSH aliases like: abdin-26 abdin-94"
    )
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help="Continue even if a remote command fails"
    )

    args = parser.parse_args()

    results = []

    for host in args.hosts:
        rc = run_host(host, build_remote_command())
        ok = rc == 0
        results.append((host, ok, rc))

        # Always continue on SSH connection failure (ssh usually returns 255)
        if not ok and rc == 255:
            log(f"Connection failed on {host}, continuing to next host...")
            continue

        # For non-connection failures, stop unless --continue-on-error is set
        if not ok and not args.continue_on_error:
            log(f"Stopping due to failure on {host}")
            break

    print("\n====== SUMMARY ======")
    for host, ok, rc in results:
        if ok:
            status = "OK"
        elif rc == 255:
            status = "CONNECTION FAILED"
        else:
            status = "FAILED"
        print(f"{host}: {status}")
    print("=====================")

    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()

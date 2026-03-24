#!/usr/bin/env python3
import argparse
import subprocess
import sys
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime

REPO_PATH = "/opt/odoo19/custom-addons"
SERVICE_NAME = "odoo19.service"


def log(message: str):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{now}] {message}", flush=True)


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


def run_host(host, command, timeout=600):
    cmd = ["ssh", host, "bash", "-lc", command]

    log(f"Connecting to {host}")
    try:
        result = subprocess.run(
            cmd,
            text=True,
            capture_output=True,
            timeout=timeout
        )
    except Exception as e:
        log(f"CONNECTION ERROR {host}: {e}")
        print(f"\n----- {host} STDOUT -----")
        print("(empty)")
        print(f"----- {host} STDERR -----")
        print(str(e))
        return host, 255

    print(f"\n----- {host} STDOUT -----")
    print(result.stdout or "(empty)")

    if result.stderr:
        print(f"----- {host} STDERR -----")
        print(result.stderr)

    return host, result.returncode


def summarize_status(rc):
    if rc == 0:
        return "OK"
    if rc == 255:
        return "CONNECTION FAILED"
    return "FAILED"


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
    parser.add_argument(
        "--concurrency",
        type=int,
        default=20,
        help="Maximum number of concurrent SSH connections (default: 20)"
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=600,
        help="Per-host timeout in seconds (default: 600)"
    )

    args = parser.parse_args()

    if args.concurrency < 1:
        parser.error("--concurrency must be >= 1")

    command = build_remote_command()
    results = {}
    stop_submitting = False
    hosts_iter = iter(args.hosts)

    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        future_to_host = {}

        for _ in range(min(args.concurrency, len(args.hosts))):
            host = next(hosts_iter, None)
            if host is None:
                break
            future = executor.submit(run_host, host, command, args.timeout)
            future_to_host[future] = host

        while future_to_host:
            done, _ = wait(future_to_host, return_when=FIRST_COMPLETED)

            for future in done:
                host = future_to_host.pop(future)

                try:
                    returned_host, rc = future.result()
                    results[returned_host] = rc
                except Exception as e:
                    log(f"UNEXPECTED ERROR {host}: {e}")
                    results[host] = 255
                    rc = 255

                if rc == 255:
                    log(f"Connection failed on {host}, continuing to next host...")
                elif rc != 0 and not args.continue_on_error:
                    log(f"Stopping new submissions due to failure on {host}")
                    stop_submitting = True

            while not stop_submitting and len(future_to_host) < args.concurrency:
                host = next(hosts_iter, None)
                if host is None:
                    break
                future = executor.submit(run_host, host, command, args.timeout)
                future_to_host[future] = host

            if stop_submitting:
                for pending_future in future_to_host:
                    pending_host = future_to_host[pending_future]
                    log(f"Waiting for already-started host to finish: {pending_host}")

                for future in list(future_to_host):
                    pending_host = future_to_host[future]
                    try:
                        returned_host, rc = future.result()
                        results[returned_host] = rc
                    except Exception as e:
                        log(f"UNEXPECTED ERROR {pending_host}: {e}")
                        results[pending_host] = 255
                break

    print("\n====== SUMMARY ======")
    all_ok = True
    for host in args.hosts:
        if host not in results:
            print(f"{host}: SKIPPED")
            all_ok = False
            continue

        rc = results[host]
        status = summarize_status(rc)
        print(f"{host}: {status}")

        if rc != 0:
            all_ok = False
    print("=====================")

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()

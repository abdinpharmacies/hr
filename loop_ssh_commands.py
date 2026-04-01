#!/usr/bin/env python3
import argparse
import csv
import subprocess
import sys
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path
from string import Template
import commands as commands_config


def log(message: str):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{now}] {message}", flush=True)


def build_remote_command(user_command: str):
    summary_helpers = """
summarize() {
    printf '__SUMMARY__:%s\\n' "$*"
}

summarize_kv() {
    local key="$1"
    if [ "$#" -lt 2 ]; then
        summarize "$key"
        return 0
    fi
    shift
    printf '__SUMMARY__:%s=%s\\n' "$key" "$*"
}
"""
    return f"{summary_helpers}\n{user_command}"


def extract_summary_notes(stdout: str, max_length: int = 200, max_notes: int = 10):
    lines = [line.strip() for line in (stdout or "").splitlines() if line.strip()]
    if not lines:
        return []

    # Prefer explicit summary marker if present.
    marker = "__SUMMARY__:"
    notes = []
    for line in lines:
        if line.startswith(marker):
            note = line[len(marker):].strip()
            if note:
                notes.append(note[:max_length])

    if notes:
        return notes[:max_notes]

    return [lines[-1][:max_length]]


def load_commands_template():
    if not hasattr(commands_config, "commands"):
        raise ValueError("commands.py must define `commands`")
    commands_template = commands_config.commands

    if not isinstance(commands_template, str) or not commands_template.strip():
        raise ValueError("`commands` must be a non-empty string")
    return commands_template


def load_jobs_from_csv(csv_path: str, commands_template: str):
    csv_file = Path(csv_path)
    if not csv_file.is_file():
        raise ValueError(f"CSV file not found: {csv_file}")

    with csv_file.open(mode="r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        raw_headers = reader.fieldnames or []
        headers = [str(h).strip() for h in raw_headers if h is not None]
        if not headers:
            raise ValueError("CSV must contain headers")
        if "server" not in headers:
            raise ValueError("CSV must include required `server` header")

        jobs = []
        for line_no, row in enumerate(reader, start=2):
            normalized = {
                str(key).strip(): ("" if value is None else str(value).strip())
                for key, value in row.items()
                if key is not None
            }
            if not any(normalized.values()):
                continue

            host = normalized.get("server", "")
            if not host:
                raise ValueError(f"CSV line {line_no} missing required `server` value")

            substitutions = {k: v for k, v in normalized.items() if k != "server"}
            command = Template(commands_template).safe_substitute(substitutions).strip()
            if not command:
                raise ValueError(f"CSV line {line_no} produced empty command")

            jobs.append({
                "item": len(jobs) + 1,
                "host": host,
                "command": command,
            })

    if not jobs:
        raise ValueError("CSV does not contain any server rows")

    return jobs


def run_host(alias, command, timeout=600, connect_timeout=5):
    cmd = [
        "ssh",
        "-o", f"ConnectTimeout={connect_timeout}",
        "-o", "ConnectionAttempts=1",
        "-o", "StrictHostKeyChecking=accept-new",
        "-o", "BatchMode=yes",
        alias,
        "bash", "-s",
    ]

    log(f"Connecting to {alias}")

    try:
        result = subprocess.run(
            cmd,
            input=command,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        log(f"TIMEOUT {alias}: command exceeded {timeout}s")
        print(f"\n----- {alias} STDOUT -----")
        print("(empty)")
        print(f"----- {alias} STDERR -----")
        print(f"Command timed out after {timeout} seconds")
        return alias, 124, []
    except Exception as e:
        log(f"CONNECTION ERROR {alias}: {e}")
        print(f"\n----- {alias} STDOUT -----")
        print("(empty)")
        print(f"----- {alias} STDERR -----")
        print(str(e))
        return alias, 255, []

    print(f"\n----- {alias} STDOUT -----")
    print(result.stdout or "(empty)")

    if result.stderr:
        print(f"----- {alias} STDERR -----")
        print(result.stderr)

    summary_notes = extract_summary_notes(result.stdout)
    return alias, result.returncode, summary_notes


def summarize_status(rc):
    if rc == 0:
        return "OK"
    if rc == 255:
        return "CONNECTION FAILED"
    if rc == 124:
        return "TIMEOUT"
    return "FAILED"


def main():
    parser = argparse.ArgumentParser(
        description="Run SSH commands using servers from CSV and command template from commands.py"
    )
    parser.add_argument(
        "--servers-csv",
        default="servers.csv",
        help="Path to CSV file with server rows (must include `server` header, default: servers.csv)"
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
        help="Per-host total execution timeout in seconds (default: 600)"
    )
    parser.add_argument(
        "--connect-timeout",
        type=int,
        default=5,
        help="SSH connection timeout in seconds (default: 5)"
    )

    args = parser.parse_args()

    if args.concurrency < 1:
        parser.error("--concurrency must be >= 1")

    if args.timeout < 1:
        parser.error("--timeout must be >= 1")

    if args.connect_timeout < 1:
        parser.error("--connect-timeout must be >= 1")

    try:
        commands_template = load_commands_template()
        jobs = load_jobs_from_csv(args.servers_csv, commands_template)
    except ValueError as e:
        parser.error(str(e))
    except Exception as e:
        parser.error(f"Failed to load configuration: {e}")

    results = {}
    stop_submitting = False
    jobs_iter = iter(enumerate(jobs))

    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        future_to_index = {}

        for _ in range(min(args.concurrency, len(jobs))):
            item = next(jobs_iter, None)
            if item is None:
                break
            index, job = item
            host = job["host"]
            command = build_remote_command(job["command"])
            future = executor.submit(
                run_host, host, command, args.timeout, args.connect_timeout
            )
            future_to_index[future] = index

        while future_to_index:
            done, _ = wait(future_to_index, return_when=FIRST_COMPLETED)

            for future in done:
                index = future_to_index.pop(future)
                job = jobs[index]
                host = job["host"]

                try:
                    returned_host, rc, summary_notes = future.result()
                    results[index] = {
                        "host": returned_host,
                        "rc": rc,
                        "summary_notes": summary_notes,
                    }
                except Exception as e:
                    log(f"UNEXPECTED ERROR {host}: {e}")
                    results[index] = {
                        "host": host,
                        "rc": 255,
                        "summary_notes": [],
                    }
                    rc = 255

                # Always continue on connection failures/timeouts
                if rc in (124, 255):
                    log(f"Skipping {host} due to connection/timeout issue")
                    continue

                # Stop scheduling new hosts on remote command failure unless continue-on-error
                if rc != 0 and not args.continue_on_error:
                    log(f"Stopping new submissions due to failure on {host}")
                    stop_submitting = True

            while not stop_submitting and len(future_to_index) < args.concurrency:
                item = next(jobs_iter, None)
                if item is None:
                    break
                index, job = item
                host = job["host"]
                command = build_remote_command(job["command"])
                future = executor.submit(
                    run_host, host, command, args.timeout, args.connect_timeout
                )
                future_to_index[future] = index

            if stop_submitting:
                for pending_future in future_to_index:
                    pending_index = future_to_index[pending_future]
                    pending_host = jobs[pending_index]["host"]
                    log(f"Waiting for already-started host to finish: {pending_host}")

                for future in list(future_to_index):
                    pending_index = future_to_index[future]
                    pending_host = jobs[pending_index]["host"]
                    try:
                        returned_host, rc, summary_notes = future.result()
                        results[pending_index] = {
                            "host": returned_host,
                            "rc": rc,
                            "summary_notes": summary_notes,
                        }
                    except Exception as e:
                        log(f"UNEXPECTED ERROR {pending_host}: {e}")
                        results[pending_index] = {
                            "host": pending_host,
                            "rc": 255,
                            "summary_notes": [],
                        }
                break

    print("\n====== SUMMARY ======")
    all_ok = True
    for index, job in enumerate(jobs):
        host = job["host"]

        if index not in results:
            print(f"{host}: SKIPPED")
            all_ok = False
            continue

        rc = results[index]["rc"]
        status = summarize_status(rc)
        summary_notes = results[index].get("summary_notes", [])
        if rc == 0 and summary_notes:
            print(f"{host}: {status} : {' | '.join(summary_notes)}")
        else:
            print(f"{host}: {status}")

        if rc != 0:
            all_ok = False
    print("=====================")

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()

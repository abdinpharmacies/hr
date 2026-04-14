#!/usr/bin/env python3
import argparse
import csv
import os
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


def extract_summary_data(
    stdout: str,
    max_length: int = 200,
    max_notes: int = 10,
    max_values_per_key: int = 10,
):
    lines = [line.strip() for line in (stdout or "").splitlines() if line.strip()]
    if not lines:
        return [], {}

    # Prefer explicit summary marker if present.
    marker = "__SUMMARY__:"
    notes = []
    summary_kv = {}
    for line in lines:
        if line.startswith(marker):
            summary_payload = line[len(marker):].strip()
            if not summary_payload:
                continue

            if "=" in summary_payload:
                key, value = summary_payload.split("=", 1)
                key = key.strip()
                value = value.strip()
                if key:
                    values = summary_kv.setdefault(key, [])
                    if len(values) < max_values_per_key:
                        values.append(value[:max_length])
                    continue

            notes.append(summary_payload[:max_length])

    if notes or summary_kv:
        return notes[:max_notes], summary_kv

    return [lines[-1][:max_length]], {}


def format_summary_text(summary_notes, summary_kv):
    parts = []
    parts.extend(summary_notes or [])
    for key, values in (summary_kv or {}).items():
        parts.append(f"{key}={' | '.join(values)}")
    return " | ".join(parts)


def load_commands_template():
    if not hasattr(commands_config, "commands"):
        raise ValueError("commands.py must define `commands`")
    commands_template = commands_config.commands

    if not isinstance(commands_template, str) or not commands_template.strip():
        raise ValueError("`commands` must be a non-empty string")
    return commands_template


def is_marked_for_ssh(value: str):
    marker = ("" if value is None else str(value)).strip().lower()
    return marker in {"1", "true", "yes", "y", "on", "run", "x", "ssh"}


def load_jobs_from_csv(csv_path: str, commands_template: str, run_ssh_column: str):
    csv_file = Path(csv_path)
    if not csv_file.is_file():
        raise ValueError(f"CSV file not found: {csv_file}")

    jobs = []
    rows = []
    headers = []
    with csv_file.open(mode="r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        seen = set()
        for raw_header in reader.fieldnames or []:
            header = ("" if raw_header is None else str(raw_header).strip())
            if not header or header in seen:
                continue
            seen.add(header)
            headers.append(header)

        if not headers:
            raise ValueError("CSV must contain headers")
        if "server" not in headers:
            raise ValueError("CSV must include required `server` header")
        if run_ssh_column not in headers:
            raise ValueError(f"CSV must include required `{run_ssh_column}` header")

        for line_no, row in enumerate(reader, start=2):
            normalized = {
                str(key).strip(): ("" if value is None else str(value).strip())
                for key, value in row.items()
                if key is not None and str(key).strip()
            }
            if not any(normalized.values()):
                continue

            rows.append(normalized)

            host = normalized.get("server", "")
            if not host:
                raise ValueError(f"CSV line {line_no} missing required `server` value")

            substitutions = {k: v for k, v in normalized.items() if k != "server"}
            command = Template(commands_template).safe_substitute(substitutions).strip()
            if not command:
                raise ValueError(f"CSV line {line_no} produced empty command")

            selected_for_ssh = is_marked_for_ssh(normalized.get(run_ssh_column, ""))
            jobs.append({
                "item": len(jobs) + 1,
                "host": host,
                "command": command,
                "row": normalized,
                "selected_for_ssh": selected_for_ssh,
            })

    if not jobs:
        raise ValueError("CSV does not contain any server rows")

    return jobs, rows, headers


def write_rows(csv_path: str, rows, headers, extra_headers):
    output_headers = [h for h in headers if h]
    for header in extra_headers:
        if header and header not in output_headers:
            output_headers.append(header)

    # Keep UTF-8 BOM so Excel/Windows tools decode non-ASCII text correctly.
    with Path(csv_path).open(mode="w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=output_headers)
        writer.writeheader()
        for row in rows:
            output_row = {key: row.get(key, "") for key in output_headers}
            writer.writerow(output_row)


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
        return alias, 124, [], {}
    except Exception as e:
        log(f"CONNECTION ERROR {alias}: {e}")
        print(f"\n----- {alias} STDOUT -----")
        print("(empty)")
        print(f"----- {alias} STDERR -----")
        print(str(e))
        return alias, 255, [], {}

    print(f"\n----- {alias} STDOUT -----")
    print(result.stdout or "(empty)")

    if result.stderr:
        print(f"----- {alias} STDERR -----")
        print(result.stderr)

    summary_notes, summary_kv = extract_summary_data(result.stdout)
    return alias, result.returncode, summary_notes, summary_kv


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
    parser.add_argument(
        "--status-column",
        default="status",
        help="CSV column used to write execution status (default: status)",
    )
    parser.add_argument(
        "--returncode-column",
        default="return_code",
        help="CSV column used to write process return code (default: return_code)",
    )
    parser.add_argument(
        "--summary-column",
        default="summary",
        help="CSV column used to write compact summary text (default: summary)",
    )
    parser.add_argument(
        "--summary-kv-prefix",
        default="summary_",
        help="Prefix for dynamic CSV columns generated from summarize_kv() keys (default: summary_)",
    )
    parser.add_argument(
        "--run-ssh-column",
        default="run_ssh",
        help="CSV column used to select rows for SSH (truthy: 1/true/yes/on/x, default: run_ssh)",
    )
    parser.add_argument(
        "--output-csv",
        help="Path to output CSV file (default: servers_result.csv)",
    )

    args = parser.parse_args()

    if args.concurrency < 1:
        parser.error("--concurrency must be >= 1")

    if args.timeout < 1:
        parser.error("--timeout must be >= 1")

    if args.connect_timeout < 1:
        parser.error("--connect-timeout must be >= 1")

    args.status_column = args.status_column.strip()
    args.returncode_column = args.returncode_column.strip()
    args.summary_column = args.summary_column.strip()
    args.run_ssh_column = args.run_ssh_column.strip()
    if not args.status_column:
        parser.error("--status-column must not be empty")
    if not args.returncode_column:
        parser.error("--returncode-column must not be empty")
    if not args.summary_column:
        parser.error("--summary-column must not be empty")
    if not args.run_ssh_column:
        parser.error("--run-ssh-column must not be empty")

    if args.output_csv is None:
        # Create default output filename based on input filename
        input_path = Path(args.servers_csv)
        args.output_csv = str(input_path.with_name(f"{input_path.stem}_result{input_path.suffix}"))

    try:
        commands_template = load_commands_template()
        jobs, rows, headers = load_jobs_from_csv(
            args.servers_csv, commands_template, args.run_ssh_column
        )
    except ValueError as e:
        parser.error(str(e))
    except Exception as e:
        parser.error(f"Failed to load configuration: {e}")

    results = {}
    stop_submitting = False
    selected_indexes = [
        index for index, job in enumerate(jobs) if job.get("selected_for_ssh")
    ]
    jobs_iter = iter(selected_indexes)

    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        future_to_index = {}

        for _ in range(min(args.concurrency, len(selected_indexes))):
            index = next(jobs_iter, None)
            if index is None:
                break
            job = jobs[index]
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
                    returned_host, rc, summary_notes, summary_kv = future.result()
                    results[index] = {
                        "host": returned_host,
                        "rc": rc,
                        "summary_notes": summary_notes,
                        "summary_kv": summary_kv,
                    }
                except Exception as e:
                    log(f"UNEXPECTED ERROR {host}: {e}")
                    results[index] = {
                        "host": host,
                        "rc": 255,
                        "summary_notes": [],
                        "summary_kv": {},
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
                index = next(jobs_iter, None)
                if index is None:
                    break
                job = jobs[index]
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
                        returned_host, rc, summary_notes, summary_kv = future.result()
                        results[pending_index] = {
                            "host": returned_host,
                            "rc": rc,
                            "summary_notes": summary_notes,
                            "summary_kv": summary_kv,
                        }
                    except Exception as e:
                        log(f"UNEXPECTED ERROR {pending_host}: {e}")
                        results[pending_index] = {
                            "host": pending_host,
                            "rc": 255,
                            "summary_notes": [],
                            "summary_kv": {},
                        }
                break

    extra_headers = [args.status_column, args.returncode_column, args.summary_column]
    for index, job in enumerate(jobs):
        row = job["row"]
        if not job.get("selected_for_ssh"):
            row[args.status_column] = "NOT_SELECTED"
            row[args.returncode_column] = ""
            row[args.summary_column] = (
                f"Set {args.run_ssh_column}=1/yes/true/on/x to run SSH"
            )
            continue

        result = results.get(index)

        if not result:
            row[args.status_column] = "SKIPPED"
            row[args.returncode_column] = ""
            row[args.summary_column] = ""
            continue

        rc = result["rc"]
        row[args.status_column] = summarize_status(rc)
        row[args.returncode_column] = str(rc)
        row[args.summary_column] = format_summary_text(
            result.get("summary_notes", []), result.get("summary_kv", {})
        )

        for key, values in result.get("summary_kv", {}).items():
            csv_column = f"{args.summary_kv_prefix}{key}" if args.summary_kv_prefix else key
            if not csv_column:
                continue
            row[csv_column] = " | ".join(values)
            if csv_column not in extra_headers:
                extra_headers.append(csv_column)

    write_rows(args.output_csv, rows, headers, extra_headers)

    # Open the result file
    try:
        if sys.platform == "win32":
            os.startfile(args.output_csv)
        elif sys.platform == "darwin":  # macOS
            subprocess.run(["open", args.output_csv], check=False)
        else:  # Linux and other Unix-like
            subprocess.run(["xdg-open", args.output_csv], check=False)
        log(f"Opened result file: {args.output_csv}")
    except Exception as e:
        log(f"Could not open result file automatically: {e}")
        print(f"Result file saved to: {args.output_csv}")

    print("\n====== SUMMARY ======")
    all_ok = True
    selected_count = 0
    ok_count = 0
    failed_count = 0
    skipped_count = 0
    not_selected_count = 0
    for index, job in enumerate(jobs):
        host = job["host"]

        if not job.get("selected_for_ssh"):
            print(f"{host}: NOT_SELECTED")
            not_selected_count += 1
            continue

        selected_count += 1
        if index not in results:
            print(f"{host}: SKIPPED")
            all_ok = False
            skipped_count += 1
            continue

        rc = results[index]["rc"]
        status = summarize_status(rc)
        summary_notes = results[index].get("summary_notes", [])
        summary_kv = results[index].get("summary_kv", {})
        summary_text = format_summary_text(summary_notes, summary_kv)
        if summary_text:
            print(f"{host}: {status} : {summary_text}")
        else:
            print(f"{host}: {status}")

        if rc == 0:
            ok_count += 1
        else:
            failed_count += 1
            all_ok = False
    print("---------------------")
    print(
        f"TOTAL: {len(jobs)} | SELECTED: {selected_count} | OK: {ok_count} | FAILED: {failed_count} | SKIPPED: {skipped_count} | NOT_SELECTED: {not_selected_count}"
    )
    print(f"RESULT CSV SAVED: {args.output_csv}")
    print("=====================")

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()

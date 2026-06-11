#!/usr/bin/env python3
import argparse
import csv
import os
import socket
import subprocess
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path


def parse_jobs(csv_path: str, default_timeout: float):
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

        # Migrate legacy `result` header to `status` while keeping other headers unchanged.
        if "result" in headers:
            if "status" not in headers:
                headers = ["status" if h == "result" else h for h in headers]
            else:
                headers = [h for h in headers if h != "result"]

        if not headers:
            raise ValueError("CSV must contain headers")
        if "server" not in headers:
            raise ValueError("CSV must include `server` header")
        if "port" not in headers:
            raise ValueError("CSV must include `port` header")

        for row_no, row in enumerate(reader, start=2):
            normalized = {
                str(k).strip(): ("" if v is None else str(v).strip())
                for k, v in row.items()
                if k is not None and str(k).strip()
            }

            # Support old CSVs that still have `result`.
            if "status" not in normalized and "result" in normalized:
                normalized["status"] = normalized["result"]
            normalized.pop("result", None)

            if not any(normalized.values()):
                continue

            rows.append(normalized)

            server = normalized.get("server", "")
            if not server:
                raise ValueError(f"CSV line {row_no} missing `server` value")

            port_raw = normalized.get("port", "")
            if not port_raw:
                raise ValueError(f"CSV line {row_no} missing `port` value")

            try:
                port = int(port_raw)
            except ValueError as exc:
                raise ValueError(f"CSV line {row_no} invalid `port`: {port_raw}") from exc
            if port < 1 or port > 65535:
                raise ValueError(f"CSV line {row_no} `port` out of range: {port}")

            timeout_raw = normalized.get("timeout", "")
            timeout = default_timeout
            if timeout_raw:
                try:
                    timeout = float(timeout_raw)
                except ValueError as exc:
                    raise ValueError(
                        f"CSV line {row_no} invalid `timeout`: {timeout_raw}"
                    ) from exc
            if timeout <= 0:
                raise ValueError(f"CSV line {row_no} `timeout` must be > 0")

            jobs.append(
                {
                    "item": len(jobs) + 1,
                    "server": server,
                    "port": port,
                    "timeout": timeout,
                    "row": normalized,
                }
            )

    if not jobs:
        raise ValueError("No rows to process in CSV")

    return jobs, rows, headers


def default_output_csv_path(csv_path: str):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    input_path = Path(csv_path)
    suffix = input_path.suffix or ".csv"
    return str(input_path.with_name(f"{input_path.stem}_{timestamp}{suffix}"))


def write_rows(csv_path: str, rows, headers, extra_headers):
    output_headers = [h for h in headers if h]
    for header in extra_headers:
        if header and header not in output_headers:
            output_headers.append(header)

    # Keep UTF-8 BOM so Excel/Windows tools keep Arabic text decoding correctly.
    with Path(csv_path).open(mode="w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=output_headers)
        writer.writeheader()
        for row in rows:
            output_row = {key: row.get(key, "") for key in output_headers}
            writer.writerow(output_row)


def check_port(server: str, port: int, timeout: float):
    start = time.perf_counter()
    try:
        with socket.create_connection((server, port), timeout=timeout):
            latency_ms = (time.perf_counter() - start) * 1000.0
            return server, port, True, f"{latency_ms:.1f} ms"
    except Exception as exc:
        return server, port, False, str(exc)


def main():
    parser = argparse.ArgumentParser(
        description="Check whether TCP ports are open for records from a CSV file"
    )
    parser.add_argument(
        "--csv",
        default="servers.csv",
        help="Input CSV path (default: servers.csv)",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=100,
        help="Maximum number of concurrent checks (default: 100)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=2.0,
        help="Default timeout in seconds (default: 2.0)",
    )
    parser.add_argument(
        "--status-column",
        default="status",
        help="Column name used to write OPEN/CLOSED/SKIPPED (default: status)",
    )
    parser.add_argument(
        "--summary-column",
        default="summary",
        help="Column name used to write latency/error detail (default: summary)",
    )
    parser.add_argument(
        "--output-csv",
        help="Path to output CSV file (default: timestamped copy beside input CSV)",
    )
    args = parser.parse_args()

    if args.concurrency < 1:
        parser.error("--concurrency must be >= 1")
    if args.timeout <= 0:
        parser.error("--timeout must be > 0")

    args.status_column = args.status_column.strip()
    args.summary_column = args.summary_column.strip()
    if not args.status_column:
        parser.error("--status-column must not be empty")
    if not args.summary_column:
        parser.error("--summary-column must not be empty")

    if args.output_csv is None:
        args.output_csv = default_output_csv_path(args.csv)

    input_csv_path = Path(args.csv).resolve()
    output_csv_path = Path(args.output_csv).resolve()
    if input_csv_path == output_csv_path:
        parser.error(
            "--output-csv must be different from --csv to keep the input unchanged"
        )

    try:
        jobs, rows, headers = parse_jobs(args.csv, args.timeout)
    except Exception as exc:
        parser.error(str(exc))

    statuses = {}
    jobs_iter = iter(enumerate(jobs))
    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        future_to_index = {}

        for _ in range(min(args.concurrency, len(jobs))):
            item = next(jobs_iter, None)
            if item is None:
                break
            index, job = item
            future = executor.submit(
                check_port, job["server"], job["port"], job["timeout"]
            )
            future_to_index[future] = index

        while future_to_index:
            done, _ = wait(future_to_index, return_when=FIRST_COMPLETED)
            for future in done:
                index = future_to_index.pop(future)
                try:
                    server, port, is_open, detail = future.result()
                except Exception as exc:
                    server = jobs[index]["server"]
                    port = jobs[index]["port"]
                    is_open = False
                    detail = f"Unexpected error: {exc}"
                statuses[index] = {
                    "server": server,
                    "port": port,
                    "is_open": is_open,
                    "detail": detail,
                }

            while len(future_to_index) < args.concurrency:
                item = next(jobs_iter, None)
                if item is None:
                    break
                index, job = item
                future = executor.submit(
                    check_port, job["server"], job["port"], job["timeout"]
                )
                future_to_index[future] = index

    for index, job in enumerate(jobs):
        row = job["row"]
        status_info = statuses.get(index)
        if not status_info:
            row[args.status_column] = "SKIPPED"
            row[args.summary_column] = ""
            continue
        row[args.status_column] = "OPEN" if status_info["is_open"] else "CLOSED"
        row[args.summary_column] = status_info["detail"]

    write_rows(
        args.output_csv,
        rows,
        headers,
        [args.status_column, args.summary_column],
    )

    try:
        if sys.platform == "win32":
            os.startfile(args.output_csv)
        elif sys.platform == "darwin":
            subprocess.run(["open", args.output_csv], check=False)
        else:
            subprocess.run(["xdg-open", args.output_csv], check=False)
    except Exception as exc:
        print(f"Could not open CSV file automatically: {exc}")

    print("====== PORT CHECK SUMMARY ======")
    all_open = True
    open_count = 0
    closed_count = 0

    for index, job in enumerate(jobs):
        server = job["server"]
        port = job["port"]
        status_info = statuses.get(index)
        if not status_info:
            print(f"{server}:{port} SKIPPED")
            all_open = False
            closed_count += 1
            continue

        if status_info["is_open"]:
            open_count += 1
            print(f"{server}:{port} OPEN ({status_info['detail']})")
        else:
            closed_count += 1
            all_open = False
            print(f"{server}:{port} CLOSED ({status_info['detail']})")

    print("--------------------------------")
    print(f"TOTAL: {len(jobs)} | OPEN: {open_count} | CLOSED: {closed_count}")
    print(f"CSV FILE UPDATED: {args.output_csv}")
    print("================================")
    sys.exit(0 if all_open else 1)


if __name__ == "__main__":
    main()

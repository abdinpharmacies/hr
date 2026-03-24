#!/usr/bin/env python3
import argparse
import subprocess
import sys
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime
from string import Template
import commands as commands_config


def log(message: str):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{now}] {message}", flush=True)


def build_remote_command(user_command: str):
    return user_command


def load_jobs_from_commands_py():
    if not hasattr(commands_config, "servers"):
        raise ValueError("commands.py must define `servers`")
    if not hasattr(commands_config, "commands"):
        raise ValueError("commands.py must define `commands`")

    servers = commands_config.servers
    commands_template = commands_config.commands

    if not isinstance(servers, list) or not servers:
        raise ValueError("`servers` must be a non-empty list")
    if not isinstance(commands_template, str) or not commands_template.strip():
        raise ValueError("`commands` must be a non-empty string")

    jobs = []
    for item_no, server_data in enumerate(servers, start=1):
        if not isinstance(server_data, dict):
            raise ValueError(f"servers[{item_no}] must be a dictionary")

        host = str(server_data.get("server", "")).strip()
        if not host:
            raise ValueError(f"servers[{item_no}] missing required key `server`")

        substitutions = {k: str(v) for k, v in server_data.items()}
        command = Template(commands_template).safe_substitute(substitutions).strip()
        if not command:
            raise ValueError(f"servers[{item_no}] produced empty command")

        jobs.append({
            "item": item_no,
            "host": host,
            "command": command,
        })

    return jobs


def run_host(alias, command, timeout=600, connect_timeout=5):
    cmd = [
        "ssh",
        "-o", f"ConnectTimeout={connect_timeout}",
        "-o", "ConnectionAttempts=1",
        "-o", "StrictHostKeyChecking=accept-new",
        "-o", "BatchMode=yes",
        alias,
        "bash", "-lc", command,
    ]

    log(f"Connecting to {alias}")

    try:
        result = subprocess.run(
            cmd,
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
        return alias, 124
    except Exception as e:
        log(f"CONNECTION ERROR {alias}: {e}")
        print(f"\n----- {alias} STDOUT -----")
        print("(empty)")
        print(f"----- {alias} STDERR -----")
        print(str(e))
        return alias, 255

    print(f"\n----- {alias} STDOUT -----")
    print(result.stdout or "(empty)")

    if result.stderr:
        print(f"----- {alias} STDERR -----")
        print(result.stderr)

    return alias, result.returncode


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
        description="Run SSH commands using servers/commands imported from commands.py"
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
        jobs = load_jobs_from_commands_py()
    except ValueError as e:
        parser.error(str(e))
    except Exception as e:
        parser.error(f"Failed to load 'commands.py': {e}")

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
                    returned_host, rc = future.result()
                    results[index] = {
                        "host": returned_host,
                        "rc": rc,
                    }
                except Exception as e:
                    log(f"UNEXPECTED ERROR {host}: {e}")
                    results[index] = {
                        "host": host,
                        "rc": 255,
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
                        returned_host, rc = future.result()
                        results[pending_index] = {
                            "host": returned_host,
                            "rc": rc,
                        }
                    except Exception as e:
                        log(f"UNEXPECTED ERROR {pending_host}: {e}")
                        results[pending_index] = {
                            "host": pending_host,
                            "rc": 255,
                        }
                break

    print("\n====== SUMMARY ======")
    all_ok = True
    for index, job in enumerate(jobs):
        host = job["host"]
        item_no = job["item"]

        if index not in results:
            print(f"{host} (item {item_no}): SKIPPED")
            all_ok = False
            continue

        rc = results[index]["rc"]
        status = summarize_status(rc)
        print(f"{host} (item {item_no}): {status}")

        if rc != 0:
            all_ok = False
    print("=====================")

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()

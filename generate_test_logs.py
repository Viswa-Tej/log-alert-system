#!/usr/bin/env python3
"""
Test log generator — simulates a real application writing logs.
Run this in a second terminal while log_monitor.py is running.

Scenarios built in:
  1. Normal traffic  (INFO lines, occasional WARN)
  2. Error spike     (burst of ERRORs — should trigger alert)
  3. Critical event  (single CRITICAL — should trigger alert)
  4. Recovery        (back to INFO only)
"""

import time
import random
import argparse
from datetime import datetime

LOG_TEMPLATES = {
    "INFO": [
        "INFO  [app.server]     GET /api/users 200 OK (12ms)",
        "INFO  [app.server]     GET /api/health 200 OK (2ms)",
        "INFO  [app.database]   Query executed in 8ms — rows: 24",
        "INFO  [app.cache]      Cache hit for key user:session:abc123",
        "INFO  [app.server]     POST /api/orders 201 Created (45ms)",
        "INFO  [app.auth]       User login successful — user_id: 9821",
        "INFO  [app.worker]     Background job completed — task: email_send",
    ],
    "WARN": [
        "WARN  [app.database]   Slow query detected: 850ms (threshold: 500ms)",
        "WARN  [app.cache]      Cache miss ratio above 40% — consider warming",
        "WARN  [app.server]     Rate limit approaching for IP 192.168.1.45",
        "WARN  [app.auth]       Failed login attempt — user_id: 1234 (attempt 2/5)",
        "WARNING [app.memory]   Heap usage at 78% — monitor closely",
    ],
    "ERROR": [
        "ERROR [app.database]   Connection pool exhausted — all 20 connections busy",
        "ERROR [app.server]     GET /api/products 500 Internal Server Error (timeout)",
        "ERROR [app.auth]       JWT validation failed — token expired for user 5521",
        "ERROR [app.worker]     Task failed after 3 retries — task: payment_process",
        "ERROR [app.server]     POST /api/orders 503 Service Unavailable",
        "ERROR [app.database]   Query failed: deadlock detected on table orders",
        "ERROR [app.cache]      Redis connection refused — host: redis:6379",
    ],
    "CRITICAL": [
        "CRITICAL [app.database]  PRIMARY DATABASE UNREACHABLE — failover initiated",
        "CRITICAL [app.server]    Memory usage 95% — OOM kill imminent",
        "CRITICAL [app.security]  Brute force attack detected — IP 10.0.0.99 blocked",
    ]
}


def write_log_line(log_file: str, level: str) -> None:
    ts   = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    line = random.choice(LOG_TEMPLATES[level])
    entry = f"[{ts}] {line}\n"
    with open(log_file, "a") as f:
        f.write(entry)
    print(f"  >> {entry.strip()}")


def run_scenario(log_file: str, scenario: str) -> None:
    print(f"\n{'─'*60}")
    print(f"  SCENARIO: {scenario}")
    print(f"{'─'*60}")

    if scenario == "normal":
        # 20 INFO lines with occasional WARN — no alert expected
        for _ in range(20):
            level = random.choices(
                ["INFO", "WARN"], weights=[90, 10]
            )[0]
            write_log_line(log_file, level)
            time.sleep(0.3)

    elif scenario == "error_spike":
        # 8 ERRORs in quick succession — SHOULD trigger alert
        print("  [!] Injecting error spike — monitor should alert!")
        for _ in range(8):
            write_log_line(log_file, "ERROR")
            time.sleep(0.5)

    elif scenario == "critical":
        # Single CRITICAL line — SHOULD trigger alert (threshold 1 for CRITICAL)
        print("  [!] Injecting CRITICAL event — monitor should alert!")
        write_log_line(log_file, "CRITICAL")
        time.sleep(1)

    elif scenario == "recovery":
        # Back to normal after a spike
        print("  [+] System recovering — back to INFO traffic")
        for _ in range(10):
            write_log_line(log_file, "INFO")
            time.sleep(0.4)

    elif scenario == "full_demo":
        # Full demo: normal -> spike -> critical -> recovery
        run_scenario(log_file, "normal")
        time.sleep(2)
        run_scenario(log_file, "error_spike")
        time.sleep(5)
        run_scenario(log_file, "critical")
        time.sleep(3)
        run_scenario(log_file, "recovery")


def main():
    parser = argparse.ArgumentParser(description="Generate test log entries")
    parser.add_argument("--log",      default="app.log",
                        help="Log file to write to")
    parser.add_argument("--scenario", default="full_demo",
                        choices=["normal","error_spike","critical","recovery","full_demo"],
                        help="Which scenario to run")
    args = parser.parse_args()

    print(f"Writing test logs to: {args.log}")
    print(f"Scenario: {args.scenario}")
    run_scenario(args.log, args.scenario)
    print(f"\nDone. Check {args.log} for written lines.")


if __name__ == "__main__":
    main()

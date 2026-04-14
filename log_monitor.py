#!/usr/bin/env python3
"""
Log Parser and Alerter
Week 1 - Day 2 | SRE Daily Project
Author: Viswa Teja Payam

What this does:
  - Tails any log file in real time
  - Counts ERROR lines per minute
  - Sends a Slack webhook alert when threshold is exceeded
  - Writes a local alert history file
  - Supports multiple log levels: ERROR, WARN, CRITICAL
"""

import re
import time
import json
import argparse
import urllib.request
import urllib.error
from datetime import datetime
from collections import deque
from pathlib import Path


# ── Configuration ─────────────────────────────────────────────────────────────

DEFAULT_CONFIG = {
    "log_file":        "app.log",
    "slack_webhook":   "",           # paste your Slack webhook URL here
    "check_interval":  10,           # seconds between each check
    "window_minutes":  1,            # rolling window to count errors in
    "error_threshold": 5,            # how many ERRORs in window before alert
    "alert_cooldown":  60,           # seconds before re-alerting same issue
    "alert_log":       "alerts.log", # local file to record all alerts
    "patterns": {
        "ERROR":    r"\bERROR\b",
        "CRITICAL": r"\bCRITICAL\b",
        "WARN":     r"\bWARN(ING)?\b",
    }
}


# ── Slack Notifier ────────────────────────────────────────────────────────────

def send_slack_alert(webhook_url: str, message: dict) -> bool:
    """
    Send a formatted alert to Slack via webhook.

    Slack webhooks accept a JSON payload with a 'text' field.
    We format it with blocks for better readability.
    Returns True if sent successfully, False otherwise.
    """
    if not webhook_url:
        print("[SLACK] No webhook URL configured — printing alert to console instead")
        print(json.dumps(message, indent=2))
        return True

    payload = {
        "text": f":rotating_light: *Log Alert: {message['level']} threshold exceeded*",
        "blocks": [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f":rotating_light: Log Alert — {message['level']} Threshold Exceeded"
                }
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*File:*\n`{message['log_file']}`"},
                    {"type": "mrkdwn", "text": f"*Level:*\n`{message['level']}`"},
                    {"type": "mrkdwn", "text": f"*Count:*\n`{message['count']} in last {message['window_minutes']} min`"},
                    {"type": "mrkdwn", "text": f"*Threshold:*\n`{message['threshold']}`"},
                    {"type": "mrkdwn", "text": f"*Time:*\n`{message['timestamp']}`"},
                    {"type": "mrkdwn", "text": f"*Host:*\n`{message['hostname']}`"},
                ]
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Last matching line:*\n```{message['last_line']}```"
                }
            },
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": "Sent by log-alert-system | Viswa Teja Payam | SRE Daily Project"
                    }
                ]
            }
        ]
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                print(f"[SLACK] Alert sent successfully at {message['timestamp']}")
                return True
    except urllib.error.HTTPError as e:
        print(f"[SLACK] HTTP error {e.code}: {e.reason}")
    except urllib.error.URLError as e:
        print(f"[SLACK] Connection error: {e.reason}")
    except Exception as e:
        print(f"[SLACK] Unexpected error: {e}")

    return False


# ── Alert Logger ──────────────────────────────────────────────────────────────

def log_alert(alert_log_path: str, message: dict) -> None:
    """
    Append alert to local alert history file.
    Each line is a JSON object — easy to parse later for dashboards.
    """
    with open(alert_log_path, "a") as f:
        f.write(json.dumps(message) + "\n")
    print(f"[ALERT LOG] Written to {alert_log_path}")


# ── Log Line Classifier ───────────────────────────────────────────────────────

def classify_line(line: str, patterns: dict) -> str | None:
    """
    Check if a log line matches any of our alert patterns.
    Returns the level name (ERROR, CRITICAL, WARN) or None.
    Checks CRITICAL first because some lines contain both CRITICAL and ERROR.
    """
    priority_order = ["CRITICAL", "ERROR", "WARN"]
    for level in priority_order:
        if level in patterns:
            if re.search(patterns[level], line, re.IGNORECASE):
                return level
    return None


# ── Core Monitor ─────────────────────────────────────────────────────────────

class LogMonitor:
    """
    Tails a log file and tracks error counts in a rolling time window.

    How it works:
      1. Opens the log file and seeks to the end (we only care about new lines)
      2. Every check_interval seconds, reads any new lines written since last check
      3. Classifies each new line (ERROR / WARN / CRITICAL)
      4. Maintains a deque of (timestamp, level, line) tuples
      5. Evicts entries older than window_minutes from the deque
      6. If count in window exceeds threshold: sends alert (with cooldown)
    """

    def __init__(self, config: dict):
        self.config        = config
        self.log_file      = Path(config["log_file"])
        self.alert_counts  = {}          # level -> count of alerts sent
        self.last_alert    = {}          # level -> timestamp of last alert
        self.event_window  = deque()     # (timestamp, level, line) tuples
        self.lines_read    = 0
        self.alerts_sent   = 0

        # Resolve hostname once
        import socket
        self.hostname = socket.gethostname()

    def _evict_old_events(self, now: float) -> None:
        """Remove events older than window_minutes from the deque."""
        cutoff = now - (self.config["window_minutes"] * 60)
        while self.event_window and self.event_window[0][0] < cutoff:
            self.event_window.popleft()

    def _count_in_window(self, level: str) -> int:
        """Count events of a specific level currently in the window."""
        return sum(1 for _, lvl, _ in self.event_window if lvl == level)

    def _should_alert(self, level: str) -> bool:
        """
        Check if we should alert for this level.
        Respects the cooldown period to avoid alert storms.
        """
        now = time.time()
        last = self.last_alert.get(level, 0)
        return (now - last) >= self.config["alert_cooldown"]

    def _fire_alert(self, level: str, count: int, last_line: str) -> None:
        """Build and send an alert message."""
        now_str   = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        message   = {
            "timestamp":      now_str,
            "hostname":       self.hostname,
            "log_file":       str(self.log_file),
            "level":          level,
            "count":          count,
            "threshold":      self.config["error_threshold"],
            "window_minutes": self.config["window_minutes"],
            "last_line":      last_line.strip()[:300],  # truncate long lines
        }

        print(f"\n{'='*60}")
        print(f"ALERT TRIGGERED: {level} — {count} occurrences in "
              f"{self.config['window_minutes']} minute(s)")
        print(f"Last matching line: {last_line.strip()[:120]}")
        print(f"{'='*60}\n")

        send_slack_alert(self.config["slack_webhook"], message)
        log_alert(self.config["alert_log"], message)

        self.last_alert[level] = time.time()
        self.alerts_sent += 1

    def run(self) -> None:
        """
        Main monitoring loop.
        Opens the file, seeks to end, then polls for new lines.
        """
        if not self.log_file.exists():
            print(f"[WARN] Log file '{self.log_file}' not found — will wait for it...")
            while not self.log_file.exists():
                time.sleep(2)
            print(f"[INFO] Log file found: {self.log_file}")

        print(f"\n{'='*60}")
        print(f"  Log Monitor Started")
        print(f"  File:       {self.log_file}")
        print(f"  Threshold:  {self.config['error_threshold']} ERRORs per "
              f"{self.config['window_minutes']} min")
        print(f"  Interval:   check every {self.config['check_interval']}s")
        print(f"  Cooldown:   {self.config['alert_cooldown']}s between alerts")
        print(f"  Alert log:  {self.config['alert_log']}")
        print(f"{'='*60}\n")

        with open(self.log_file, "r") as f:
            # Seek to end of file — we only process NEW lines
            f.seek(0, 2)
            print("[INFO] Tailing log file... (waiting for new lines)")

            while True:
                lines = f.readlines()

                if lines:
                    now = time.time()
                    last_matched_line = {}

                    for line in lines:
                        self.lines_read += 1
                        level = classify_line(line, self.config["patterns"])

                        if level:
                            self.event_window.append((now, level, line))
                            last_matched_line[level] = line
                            print(f"[{level}] {line.strip()[:100]}")

                    # Evict old events and check thresholds
                    self._evict_old_events(now)

                    for level in self.config["patterns"]:
                        count = self._count_in_window(level)
                        if (count >= self.config["error_threshold"]
                                and self._should_alert(level)):
                            last_line = last_matched_line.get(
                                level, f"(no recent {level} line in batch)"
                            )
                            self._fire_alert(level, count, last_line)

                # Print a heartbeat every ~60 seconds
                if int(time.time()) % 60 == 0:
                    print(f"[HEARTBEAT] {datetime.now().strftime('%H:%M:%S')} — "
                          f"lines read: {self.lines_read}, "
                          f"alerts sent: {self.alerts_sent}, "
                          f"events in window: {len(self.event_window)}")

                time.sleep(self.config["check_interval"])


# ── CLI Entry Point ───────────────────────────────────────────────────────────

def parse_args():
    parser = argparse.ArgumentParser(
        description="Real-time log parser and Slack alerter",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Monitor app.log with default settings
  python log_monitor.py

  # Monitor a custom log file
  python log_monitor.py --log /var/log/nginx/error.log

  # Custom threshold: alert after 3 errors in 2 minutes
  python log_monitor.py --threshold 3 --window 2

  # With Slack webhook
  python log_monitor.py --slack https://hooks.slack.com/services/XXX/YYY/ZZZ

  # Aggressive monitoring: check every 5 seconds
  python log_monitor.py --interval 5 --threshold 2
        """
    )
    parser.add_argument("--log",       default=DEFAULT_CONFIG["log_file"],
                        help="Path to log file to monitor")
    parser.add_argument("--slack",     default=DEFAULT_CONFIG["slack_webhook"],
                        help="Slack webhook URL")
    parser.add_argument("--threshold", type=int,
                        default=DEFAULT_CONFIG["error_threshold"],
                        help="Number of errors before alerting")
    parser.add_argument("--window",    type=int,
                        default=DEFAULT_CONFIG["window_minutes"],
                        help="Rolling window in minutes")
    parser.add_argument("--interval",  type=int,
                        default=DEFAULT_CONFIG["check_interval"],
                        help="Check interval in seconds")
    parser.add_argument("--cooldown",  type=int,
                        default=DEFAULT_CONFIG["alert_cooldown"],
                        help="Seconds between repeat alerts for same level")
    parser.add_argument("--alert-log", default=DEFAULT_CONFIG["alert_log"],
                        help="File to write alert history to")
    return parser.parse_args()


def main():
    args   = parse_args()
    config = DEFAULT_CONFIG.copy()
    config.update({
        "log_file":        args.log,
        "slack_webhook":   args.slack,
        "error_threshold": args.threshold,
        "window_minutes":  args.window,
        "check_interval":  args.interval,
        "alert_cooldown":  args.cooldown,
        "alert_log":       args.alert_log,
    })

    monitor = LogMonitor(config)
    try:
        monitor.run()
    except KeyboardInterrupt:
        print(f"\n[INFO] Monitor stopped.")
        print(f"[INFO] Total lines read: {monitor.lines_read}")
        print(f"[INFO] Total alerts sent: {monitor.alerts_sent}")


if __name__ == "__main__":
    main()

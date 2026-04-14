# Log Parser & Alerter

> **Week 1 — Day 2 | SRE Daily Project**
> Real-time log monitoring with threshold-based Slack alerting

![CI](https://github.com/YOUR_USERNAME/log-alert-system/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)
![Role](https://img.shields.io/badge/role-SRE-purple)

---

## What this does

Tails any log file in real time. Counts `ERROR`, `WARN`, and `CRITICAL` lines in a rolling time window. Sends a formatted Slack alert when the count exceeds your threshold. Writes every alert to a local alert history file (JSON lines format).

```
app.log  →  log_monitor.py  →  counts errors in 1-min window
                            →  if count > threshold → Slack webhook
                            →  always writes to alerts.log
```

## Architecture

```
┌─────────────────┐     tail      ┌──────────────────┐
│   Any log file  │ ──────────── ▶│   log_monitor.py │
│  (app.log,      │               │                  │
│   nginx.log,    │               │  Rolling window  │
│   syslog...)    │               │  deque(events)   │
└─────────────────┘               │                  │
                                  │  if count > N    │
                                  │  AND cooldown ok │
                                  └──────┬───────────┘
                                         │
                              ┌──────────┴──────────┐
                              ▼                     ▼
                      ┌──────────────┐    ┌──────────────┐
                      │ Slack webhook│    │  alerts.log  │
                      │  (formatted) │    │ (JSON lines) │
                      └──────────────┘    └──────────────┘
```

## Tech Stack

| Tool | Purpose |
|------|---------|
| Python 3.10+ | Core monitor — zero external dependencies |
| `collections.deque` | O(1) rolling window for event tracking |
| `urllib` (stdlib) | Slack webhook — no requests library needed |
| `re` (stdlib) | Regex pattern matching for log levels |
| pytest | Unit tests — 9 test cases |
| GitHub Actions | CI across Python 3.10, 3.11, 3.12 |

## Quick Start

```bash
# Clone
git clone https://github.com/YOUR_USERNAME/log-alert-system
cd log-alert-system

# No pip install needed — zero external runtime dependencies

# Terminal 1: start the monitor
python log_monitor.py --log app.log --threshold 5 --window 1

# Terminal 2: generate test logs (triggers alert after error spike)
python generate_test_logs.py --log app.log --scenario full_demo
```

## CLI Options

```
python log_monitor.py [OPTIONS]

  --log       PATH   Log file to monitor         (default: app.log)
  --slack     URL    Slack webhook URL            (default: none)
  --threshold INT    Errors before alerting       (default: 5)
  --window    INT    Rolling window in minutes    (default: 1)
  --interval  INT    Check interval in seconds    (default: 10)
  --cooldown  INT    Seconds between re-alerts    (default: 60)
  --alert-log PATH   Alert history output file    (default: alerts.log)
```

## Slack Setup (optional but recommended)

1. Go to `api.slack.com/apps` → Create New App → From Scratch
2. Add feature: **Incoming Webhooks** → Activate
3. Click **Add New Webhook to Workspace** → pick a channel
4. Copy the webhook URL (starts with `https://hooks.slack.com/services/...`)
5. Pass it to the monitor:

```bash
python log_monitor.py --slack https://hooks.slack.com/services/XXX/YYY/ZZZ
```

Alert format in Slack:
```
🚨 Log Alert — ERROR Threshold Exceeded
File:      app.log          Level:     ERROR
Count:     8 in last 1 min  Threshold: 5
Time:      2024-04-15 14:32  Host:      viswa-laptop
Last line: ERROR [app.database] Connection pool exhausted
```

## Running Tests

```bash
pip install pytest pytest-cov
python -m pytest test_log_monitor.py -v

# With coverage
python -m pytest test_log_monitor.py -v --cov=log_monitor --cov-report=term-missing
```

Output:
```
test_log_monitor.py::TestClassifyLine::test_detects_error         PASSED
test_log_monitor.py::TestClassifyLine::test_detects_critical      PASSED
test_log_monitor.py::TestClassifyLine::test_critical_has_priority PASSED
... (9 tests total, all passing)
```

## Test Scenarios

```bash
# Normal traffic — no alert expected
python generate_test_logs.py --scenario normal

# Error spike — SHOULD trigger alert
python generate_test_logs.py --scenario error_spike

# Critical event — SHOULD trigger alert immediately
python generate_test_logs.py --scenario critical

# Full demo: normal → spike → critical → recovery
python generate_test_logs.py --scenario full_demo
```

## Alert History Format

Every alert is appended to `alerts.log` as a JSON line:

```json
{"timestamp": "2024-04-15 14:32:01", "hostname": "viswa-laptop",
 "log_file": "app.log", "level": "ERROR", "count": 8,
 "threshold": 5, "window_minutes": 1,
 "last_line": "ERROR [app.database] Connection pool exhausted"}
```

JSON lines format means you can `cat alerts.log | jq .` to query your alert history, or import it into any analytics tool.

## Key Design Decisions

**Why a deque for the rolling window?**
`collections.deque` gives O(1) appends and popleft operations. A list would be O(n) for evicting old events. At high log volume this matters.

**Why cooldown between alerts?**
Without a cooldown, a log flood (100 errors/minute) would send 100 Slack messages and make the channel useless. Cooldown ensures you get one alert, fix the problem, not 100 notifications.

**Why zero external dependencies at runtime?**
`urllib` and `re` are Python stdlib. Anyone can run this with a bare Python install — no pip install, no virtual environments, no version conflicts. Simplicity is a reliability feature.

**Why JSON lines for alert history?**
One JSON object per line. The file is append-only — no file locking needed. Can be tailed in real time. Easy to parse with `jq`, import into Elasticsearch, or feed into a dashboard.

## What I Learned

- How SRE on-call tools actually work — the rolling window pattern used here is the same pattern Prometheus uses for `rate()` and `for` durations in alert rules
- Python `deque` is the right data structure for sliding window problems — evicting from the left is O(1) vs O(n) for lists
- Alert cooldowns prevent alert storms — the same concept used in Alertmanager's `repeat_interval`
- Zero-dependency design makes scripts more reliable in production environments

## File Structure

```
log-alert-system/
├── log_monitor.py          # Main monitor (zero runtime dependencies)
├── generate_test_logs.py   # Test log generator for demo/testing
├── test_log_monitor.py     # 9 pytest unit tests
├── requirements.txt        # Test/dev dependencies only
├── .gitignore
└── .github/
    └── workflows/
        └── ci.yml          # Tests on Python 3.10, 3.11, 3.12
```

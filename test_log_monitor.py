#!/usr/bin/env python3
"""
Unit tests for log_monitor.py
Run with: python -m pytest test_log_monitor.py -v
"""

import time
import pytest
import tempfile
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from log_monitor import classify_line, LogMonitor, DEFAULT_CONFIG


# ── classify_line tests ───────────────────────────────────────────────────────

class TestClassifyLine:

    def test_detects_error(self):
        line = "2024-01-01 ERROR [app] database connection failed"
        assert classify_line(line, DEFAULT_CONFIG["patterns"]) == "ERROR"

    def test_detects_critical(self):
        line = "2024-01-01 CRITICAL [app] system out of memory"
        assert classify_line(line, DEFAULT_CONFIG["patterns"]) == "CRITICAL"

    def test_critical_has_priority_over_error(self):
        # A line with both CRITICAL and ERROR should return CRITICAL
        line = "2024-01-01 CRITICAL ERROR [app] fatal database error"
        assert classify_line(line, DEFAULT_CONFIG["patterns"]) == "CRITICAL"

    def test_detects_warn(self):
        line = "2024-01-01 WARN [app] slow query detected"
        assert classify_line(line, DEFAULT_CONFIG["patterns"]) == "WARN"

    def test_detects_warning(self):
        line = "2024-01-01 WARNING [app] memory at 80%"
        assert classify_line(line, DEFAULT_CONFIG["patterns"]) == "WARN"

    def test_ignores_info(self):
        line = "2024-01-01 INFO [app] request completed in 12ms"
        assert classify_line(line, DEFAULT_CONFIG["patterns"]) is None

    def test_case_insensitive(self):
        line = "2024-01-01 error [app] something failed"
        assert classify_line(line, DEFAULT_CONFIG["patterns"]) == "ERROR"

    def test_empty_line(self):
        assert classify_line("", DEFAULT_CONFIG["patterns"]) is None

    def test_error_in_message_body_detected(self):
        # ERROR anywhere in the line should match
        line = "2024-01-01 INFO [app] caught an ERROR in handler"
        assert classify_line(line, DEFAULT_CONFIG["patterns"]) == "ERROR"


# ── LogMonitor tests ──────────────────────────────────────────────────────────

class TestLogMonitorWindow:

    def setup_method(self):
        """Create a fresh monitor with a test config before each test."""
        self.config = DEFAULT_CONFIG.copy()
        self.config["log_file"]        = "test.log"
        self.config["error_threshold"] = 3
        self.config["window_minutes"]  = 1
        self.config["slack_webhook"]   = ""
        self.config["alert_cooldown"]  = 999  # prevent actual alerts in tests
        self.monitor = LogMonitor(self.config)

    def test_count_zero_when_empty(self):
        assert self.monitor._count_in_window("ERROR") == 0

    def test_count_increases_with_events(self):
        now = time.time()
        self.monitor.event_window.append((now, "ERROR", "error line 1"))
        self.monitor.event_window.append((now, "ERROR", "error line 2"))
        assert self.monitor._count_in_window("ERROR") == 2

    def test_evict_removes_old_events(self):
        old_time = time.time() - 120  # 2 minutes ago
        self.monitor.event_window.append((old_time, "ERROR", "old error"))
        self.monitor.event_window.append((time.time(), "ERROR", "recent error"))
        self.monitor._evict_old_events(time.time())
        assert self.monitor._count_in_window("ERROR") == 1

    def test_count_ignores_different_levels(self):
        now = time.time()
        self.monitor.event_window.append((now, "ERROR", "error"))
        self.monitor.event_window.append((now, "WARN",  "warn"))
        self.monitor.event_window.append((now, "ERROR", "error2"))
        assert self.monitor._count_in_window("ERROR") == 2
        assert self.monitor._count_in_window("WARN")  == 1

    def test_should_alert_true_initially(self):
        # No alert has been sent yet → should alert
        assert self.monitor._should_alert("ERROR") is True

    def test_should_alert_false_during_cooldown(self):
        # Simulate alert was just sent
        self.monitor.last_alert["ERROR"] = time.time()
        assert self.monitor._should_alert("ERROR") is False

    def test_should_alert_true_after_cooldown(self):
        # Simulate alert sent 1000 seconds ago (past cooldown of 999)
        self.monitor.last_alert["ERROR"] = time.time() - 1000
        assert self.monitor._should_alert("ERROR") is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

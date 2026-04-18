"""monitor.py – Polls api.anthropic.com/v1/models and parses rate-limit headers.

/v1/models is the cheapest call: it consumes zero tokens and always returns
the anthropic-ratelimit-* headers for the authenticated key.
"""
import threading
import time
import csv
import os
import logging
from datetime import datetime, timezone
from typing import Callable, Optional

import requests

log = logging.getLogger("clw.monitor")

MODELS_URL   = "https://api.anthropic.com/v1/models"
HISTORY_PATH = os.path.join(os.path.dirname(__file__), "usage.csv")


class RateLimitState:
    """Snapshot of the current rate-limit window."""

    def __init__(self):
        self.tokens_limit:         Optional[int]   = None
        self.tokens_remaining:     Optional[int]   = None
        self.tokens_reset:         Optional[str]   = None
        self.requests_limit:       Optional[int]   = None
        self.requests_remaining:   Optional[int]   = None
        self.requests_reset:       Optional[str]   = None
        self.status:               str             = "unknown"
        self.pct_used:             Optional[float] = None
        self.last_updated:         Optional[float] = None   # epoch seconds
        self.rate_limited_at:      Optional[float] = None
        self.retry_after:          Optional[int]   = None
        self.error:                Optional[str]   = None

    @property
    def reset_in_seconds(self) -> Optional[float]:
        if not self.tokens_reset:
            return None
        try:
            reset_dt = datetime.fromisoformat(self.tokens_reset.replace("Z", "+00:00"))
            diff = (reset_dt - datetime.now(timezone.utc)).total_seconds()
            return max(0.0, diff)
        except Exception:
            return None

    def summary_line(self) -> str:
        if self.status == "rate_limited":
            ra = f", retry in {self.retry_after}s" if self.retry_after else ""
            return f"RATE LIMITED{ra}"
        if self.pct_used is not None:
            ri = self.reset_in_seconds
            reset_str = f", reset in {ri:.0f}s" if ri is not None else ""
            return f"{self.status.upper()}  {self.pct_used:.1f}% used{reset_str}"
        return "UNKNOWN – no data yet"


def _parse_headers(headers: dict) -> dict:
    """Extract every anthropic-ratelimit-* field from a response headers dict."""
    h: dict = {}
    for k, v in headers.items():
        k = k.lower()
        if k == "anthropic-ratelimit-tokens-limit":            h["tokens_limit"]       = int(v)
        if k == "anthropic-ratelimit-tokens-remaining":        h["tokens_remaining"]   = int(v)
        if k == "anthropic-ratelimit-tokens-reset":            h["tokens_reset"]       = v
        if k == "anthropic-ratelimit-input-tokens-limit":      h["tokens_limit"]       = int(v)
        if k == "anthropic-ratelimit-input-tokens-remaining":  h["tokens_remaining"]   = int(v)
        if k == "anthropic-ratelimit-requests-limit":          h["requests_limit"]     = int(v)
        if k == "anthropic-ratelimit-requests-remaining":      h["requests_remaining"] = int(v)
        if k == "anthropic-ratelimit-requests-reset":          h["requests_reset"]     = v
        if k == "retry-after":                                 h["retry_after"]        = int(v)
    return h


class Monitor(threading.Thread):
    """Background thread that polls the Anthropic API and calls back on state changes."""

    def __init__(self, cfg: dict, on_state_change: Callable[[RateLimitState, RateLimitState], None]):
        super().__init__(daemon=True, name="clw-monitor")
        self._cfg       = cfg
        self._on_change = on_state_change
        self._state     = RateLimitState()
        self._stop_evt  = threading.Event()
        self._lock      = threading.Lock()

    @property
    def state(self) -> RateLimitState:
        with self._lock:
            return self._state

    def stop(self):
        self._stop_evt.set()

    def run(self):
        log.info("Monitor started. Poll interval: %ds", self._cfg["poll_interval"])
        while not self._stop_evt.is_set():
            self._poll()
            self._stop_evt.wait(timeout=self._cfg["poll_interval"])

    def _poll(self):
        key = self._cfg.get("api_key", "").strip()
        if not key:
            log.debug("No API key – skipping poll")
            return

        try:
            resp = requests.get(
                MODELS_URL,
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                timeout=10
            )
        except requests.RequestException as e:
            log.warning("Poll request failed: %s", e)
            with self._lock:
                self._state.error = str(e)
            return

        h = _parse_headers(dict(resp.headers))
        prev = self._state
        next_state = self._build_state(resp.status_code, h, prev)

        with self._lock:
            self._state = next_state

        if self._cfg.get("log_history"):
            self._append_csv(next_state)

        if prev.status != next_state.status:
            log.info("Status changed: %s → %s", prev.status, next_state.status)
            self._on_change(prev, next_state)

    def _build_state(self, http_status: int, h: dict, prev: RateLimitState) -> RateLimitState:
        s = RateLimitState()
        s.last_updated = time.time()
        s.error        = None

        if http_status == 429:
            s.status        = "rate_limited"
            s.rate_limited_at = time.time()
            s.retry_after   = h.get("retry_after")
            # Carry forward last-known limits so the UI can still show them
            s.tokens_limit     = prev.tokens_limit
            s.tokens_remaining = 0
            return s

        s.tokens_limit       = h.get("tokens_limit",       prev.tokens_limit)
        s.tokens_remaining   = h.get("tokens_remaining",   prev.tokens_remaining)
        s.tokens_reset       = h.get("tokens_reset",       prev.tokens_reset)
        s.requests_limit     = h.get("requests_limit",     prev.requests_limit)
        s.requests_remaining = h.get("requests_remaining", prev.requests_remaining)
        s.requests_reset     = h.get("requests_reset",     prev.requests_reset)

        if s.tokens_limit and s.tokens_remaining is not None:
            s.pct_used = ((s.tokens_limit - s.tokens_remaining) / s.tokens_limit) * 100

        cfg = self._cfg
        if s.pct_used is None:
            s.status = "unknown"
        elif s.pct_used >= cfg["heavy_threshold"]:
            s.status = "heavy"
        elif s.pct_used >= cfg["safe_threshold"]:
            s.status = "caution"
        else:
            s.status = "safe"

        return s

    def _append_csv(self, s: RateLimitState):
        write_header = not os.path.exists(HISTORY_PATH)
        try:
            with open(HISTORY_PATH, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if write_header:
                    w.writerow(["timestamp", "status", "pct_used",
                                "tokens_remaining", "tokens_limit", "requests_remaining"])
                w.writerow([
                    datetime.utcnow().isoformat(),
                    s.status,
                    f"{s.pct_used:.2f}" if s.pct_used is not None else "",
                    s.tokens_remaining   or "",
                    s.tokens_limit       or "",
                    s.requests_remaining or ""
                ])
        except Exception as e:
            log.warning("CSV write failed: %s", e)

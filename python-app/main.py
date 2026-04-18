"""
main.py – Claude Load Watcher (Python / system-tray edition)

Best for Claude Code CLI users where a browser extension can't intercept traffic.

Usage:
    python main.py

Requirements:  pip install requests pystray pillow plyer
Or simply run:  setup.bat
"""
import logging
import sys
import threading

import config
import monitor as mon
import notifier
import tray as traymod

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger("clw.main")


def on_state_change(prev: mon.RateLimitState, curr: mon.RateLimitState):
    """Called by the monitor thread whenever status flips."""
    log.info("Status: %s → %s  (%s)", prev.status, curr.status, curr.summary_line())

    # Update the tray icon (thread-safe via pystray's own queue)
    if app:
        app.update_status(curr.status, curr)

    cfg = config.load()   # re-read in case user changed settings

    if curr.status == "safe" and prev.status != "safe":
        notifier.notify_safe(curr, cfg)

    if curr.status == "rate_limited" and prev.status != "rate_limited":
        notifier.notify_rate_limited(curr, cfg)


def on_cfg_save(new_cfg: dict):
    """Called when the user saves settings from the tray settings window."""
    config.save(new_cfg)
    monitor_thread._cfg = new_cfg
    log.info("Settings saved. New poll interval: %ds", new_cfg["poll_interval"])


# ── Entry point ───────────────────────────────────────────────────────────────

cfg = config.load()

# If no API key yet, prompt on stdout so the user knows what to do
if not cfg.get("api_key"):
    print(
        "\n╔══════════════════════════════════════════════════════╗\n"
        "║         Claude Load Watcher – first run              ║\n"
        "╠══════════════════════════════════════════════════════╣\n"
        "║ No API key found.                                    ║\n"
        "║ Open the tray icon → Settings to add your key.      ║\n"
        "║ Without a key the app can't poll proactively.       ║\n"
        "╚══════════════════════════════════════════════════════╝\n"
    )

monitor_thread = mon.Monitor(cfg, on_state_change)
monitor_thread.start()
log.info("Monitor thread started")

app: traymod.TrayApp | None = None
app = traymod.TrayApp(cfg, monitor_thread, on_cfg_save=on_cfg_save)

log.info("Starting system tray icon (blocking)…")
try:
    app.run()   # blocks until user clicks Quit
except KeyboardInterrupt:
    pass
finally:
    monitor_thread.stop()
    log.info("Bye!")
    sys.exit(0)

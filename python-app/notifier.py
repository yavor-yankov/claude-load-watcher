"""notifier.py – Desktop notifications + optional beep.

Uses plyer for cross-platform notifications.
Falls back to a simple print() if plyer is unavailable.
"""
import logging
import os
import threading

log = logging.getLogger("clw.notifier")

APP_NAME = "Claude Load Watcher"
ICON_PATH = os.path.join(os.path.dirname(__file__), "icon.ico")


def _has_icon() -> bool:
    return os.path.exists(ICON_PATH)


def notify(title: str, message: str, timeout: int = 8):
    """Send a desktop notification (non-blocking)."""
    def _send():
        try:
            from plyer import notification
            kwargs = dict(
                app_name=APP_NAME,
                title=title,
                message=message,
                timeout=timeout
            )
            if _has_icon():
                kwargs["app_icon"] = ICON_PATH
            notification.notify(**kwargs)
        except Exception as e:
            log.warning("Notification failed (%s) – falling back to console", e)
            print(f"\n[{APP_NAME}] {title}: {message}")

    threading.Thread(target=_send, daemon=True).start()


def beep():
    """Play a short system beep (Windows) or terminal bell."""
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_ICONASTERISK)
    except ImportError:
        # Non-Windows: print terminal bell character
        print("\a", end="", flush=True)
    except Exception as e:
        log.debug("Beep failed: %s", e)


def notify_safe(state, cfg: dict):
    """Send the 'safe to code' notification."""
    if not cfg.get("notify_on_safe", True):
        return
    pct = f" ({state.pct_used:.0f}% used)" if state.pct_used is not None else ""
    ri  = state.reset_in_seconds
    reset_str = f"  Reset in {ri:.0f}s." if ri else ""
    notify(
        title   = "✅ Safe to Code!",
        message = f"Token pressure is low{pct}.{reset_str} Good time to start coding!"
    )
    if cfg.get("sound_enabled", True):
        beep()


def notify_rate_limited(state, cfg: dict):
    """Send the 'rate limited' notification."""
    if cfg.get("silent_heavy", False):
        return
    ra = f" Retry in {state.retry_after}s." if state.retry_after else ""
    notify(
        title   = "⛔ Claude Rate Limited",
        message = f"You've hit the rate limit.{ra} Take a break."
    )

"""tray.py – System-tray icon using pystray + Pillow.

The icon is a coloured circle drawn in memory; no image files needed.
"""
import logging
import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Optional

log = logging.getLogger("clw.tray")

# Colours matching the Chrome extension
STATUS_COLOURS = {
    "unknown":      "#6b7280",
    "safe":         "#22c55e",
    "caution":      "#f59e0b",
    "heavy":        "#ef4444",
    "rate_limited": "#dc2626",
}

STATUS_LABELS = {
    "unknown":      "? Unknown – waiting for data",
    "safe":         "✅ Safe to Code",
    "caution":      "⚠ Approaching Limit",
    "heavy":        "🔴 Heavy Usage",
    "rate_limited": "⛔ Rate Limited",
}


def _make_icon_image(colour: str, size: int = 64):
    """Draw a coloured circle using Pillow and return a PIL Image."""
    try:
        from PIL import Image, ImageDraw
        img  = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        pad  = 4
        draw.ellipse([pad, pad, size - pad, size - pad], fill=colour)
        # Highlight
        h = size // 5
        draw.ellipse([h, h // 2, size - h, size // 2 + h],
                     fill=(255, 255, 255, 55))
        return img
    except ImportError:
        return None


class TrayApp:
    """Wraps pystray.Icon and owns the settings Tk window."""

    def __init__(self, cfg: dict, monitor, on_cfg_save=None):
        self._cfg         = cfg
        self._monitor     = monitor
        self._on_cfg_save = on_cfg_save
        self._icon        = None
        self._settings_win: Optional[tk.Tk] = None

    # ── Build & run ──────────────────────────────────────────────────────────

    def run(self):
        """Blocking call – starts the tray icon. Returns when the user quits."""
        try:
            import pystray
        except ImportError:
            log.error("pystray not installed. Run: pip install pystray pillow")
            sys.exit(1)

        img = _make_icon_image(STATUS_COLOURS["unknown"]) or self._fallback_image()

        menu = pystray.Menu(
            pystray.MenuItem("Claude Load Watcher", None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Status: loading…", None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("⚙ Settings",    lambda: self._open_settings()),
            pystray.MenuItem("📊 Open log",   lambda: self._open_log()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit",          lambda: self._quit()),
        )

        self._icon = pystray.Icon("claude-load-watcher", img, "Claude Load Watcher", menu)

        # Patch the status menu item once we have a live state
        self._update_icon("unknown", None)
        self._icon.run()

    def update_status(self, status: str, state=None):
        """Called from the monitor thread when status changes."""
        self._update_icon(status, state)

    # ── Internals ────────────────────────────────────────────────────────────

    def _update_icon(self, status: str, state):
        if not self._icon:
            return
        colour = STATUS_COLOURS.get(status, STATUS_COLOURS["unknown"])
        img    = _make_icon_image(colour)
        if img:
            self._icon.icon = img

        # Build tooltip / title
        label = STATUS_LABELS.get(status, status)
        extra = ""
        if state and state.pct_used is not None:
            extra = f"  {state.pct_used:.1f}% used"
        ri = state.reset_in_seconds if state else None
        if ri:
            extra += f"  reset in {ri:.0f}s"
        self._icon.title = f"Claude Load Watcher – {label}{extra}"

    def _quit(self):
        if self._icon:
            self._icon.stop()
        self._monitor.stop()

    def _open_log(self):
        log_path = os.path.join(os.path.dirname(__file__), "usage.csv")
        if os.path.exists(log_path):
            os.startfile(log_path)
        else:
            log.info("No usage log yet.")

    # ── Settings window (Tkinter) ─────────────────────────────────────────────

    def _open_settings(self):
        if self._settings_win and self._settings_win.winfo_exists():
            self._settings_win.lift()
            return

        win = tk.Tk()
        win.title("Claude Load Watcher – Settings")
        win.resizable(False, False)
        win.geometry("440x520")
        self._settings_win = win

        pad = {"padx": 12, "pady": 6}

        # ── API Key ──────────────────────────────────────────────────────────
        tk.Label(win, text="API Key (optional – enables proactive polling)",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", **pad)

        key_frame = tk.Frame(win)
        key_frame.pack(fill="x", padx=12)
        var_key = tk.StringVar(value=self._cfg.get("api_key", ""))
        entry_key = tk.Entry(key_frame, textvariable=var_key, show="*", width=38)
        entry_key.pack(side="left", expand=True, fill="x")

        def toggle_show():
            entry_key.config(show="" if entry_key.cget("show") else "*")
        tk.Button(key_frame, text="Show", command=toggle_show, width=6).pack(side="left", padx=4)

        # ── Poll interval ────────────────────────────────────────────────────
        tk.Label(win, text="Poll interval (seconds)",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", **pad)
        var_poll = tk.IntVar(value=self._cfg.get("poll_interval", 60))
        frm_poll = tk.Frame(win); frm_poll.pack(fill="x", padx=12)
        sc_poll = tk.Scale(frm_poll, from_=30, to=300, resolution=30,
                           orient="horizontal", variable=var_poll, length=300)
        sc_poll.pack(side="left")
        tk.Label(frm_poll, text="s").pack(side="left")

        # ── Safe threshold ───────────────────────────────────────────────────
        tk.Label(win, text="Notify 'safe' when usage below (%) ← default 40",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", **pad)
        var_safe = tk.IntVar(value=self._cfg.get("safe_threshold", 40))
        tk.Scale(win, from_=10, to=60, resolution=5, orient="horizontal",
                 variable=var_safe, length=300).pack(anchor="w", padx=12)

        # ── Heavy threshold ──────────────────────────────────────────────────
        tk.Label(win, text="Flag 'heavy' when usage above (%) ← default 75",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", **pad)
        var_heavy = tk.IntVar(value=self._cfg.get("heavy_threshold", 75))
        tk.Scale(win, from_=50, to=95, resolution=5, orient="horizontal",
                 variable=var_heavy, length=300).pack(anchor="w", padx=12)

        # ── Toggles ──────────────────────────────────────────────────────────
        var_sound   = tk.BooleanVar(value=self._cfg.get("sound_enabled",  True))
        var_notify  = tk.BooleanVar(value=self._cfg.get("notify_on_safe", True))
        var_silent  = tk.BooleanVar(value=self._cfg.get("silent_heavy",   False))
        var_log     = tk.BooleanVar(value=self._cfg.get("log_history",    True))

        for label, var in [
            ("Play sound on 'safe' notification",        var_sound),
            ("Show notification when safe to code",      var_notify),
            ("Silent mode during heavy usage",           var_silent),
            ("Write usage history to usage.csv",         var_log),
        ]:
            tk.Checkbutton(win, text=label, variable=var).pack(anchor="w", padx=14, pady=2)

        # ── Save ─────────────────────────────────────────────────────────────
        def save():
            self._cfg.update({
                "api_key":        var_key.get().strip(),
                "poll_interval":  var_poll.get(),
                "safe_threshold": var_safe.get(),
                "heavy_threshold":var_heavy.get(),
                "sound_enabled":  var_sound.get(),
                "notify_on_safe": var_notify.get(),
                "silent_heavy":   var_silent.get(),
                "log_history":    var_log.get(),
            })
            if self._on_cfg_save:
                self._on_cfg_save(self._cfg)
            messagebox.showinfo("Saved", "Settings saved successfully.", parent=win)
            win.destroy()

        tk.Button(win, text="💾 Save Settings", command=save,
                  bg="#7c3aed", fg="white", font=("Segoe UI", 10, "bold"),
                  relief="flat", padx=16, pady=6).pack(pady=16)

        win.mainloop()

    @staticmethod
    def _fallback_image():
        """Return a minimal 64×64 image if Pillow is unavailable."""
        try:
            from PIL import Image
            return Image.new("RGB", (64, 64), "#7c3aed")
        except Exception:
            return None

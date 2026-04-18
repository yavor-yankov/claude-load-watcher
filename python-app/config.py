"""config.py – Load/save settings from config.json next to this script."""
import json
import os

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")

DEFAULTS = {
    "api_key":         "",
    "poll_interval":   60,     # seconds between polls
    "safe_threshold":  40,     # % used  → safe below this
    "heavy_threshold": 75,     # % used  → heavy above this
    "sound_enabled":   True,
    "notify_on_safe":  True,
    "silent_heavy":    False,
    "log_history":     True    # write usage.csv next to the script
}


def load() -> dict:
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            # Merge with defaults so new keys appear automatically
            merged = {**DEFAULTS, **saved}
            return merged
        except Exception:
            pass
    return dict(DEFAULTS)


def save(cfg: dict) -> None:
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

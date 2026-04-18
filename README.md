# Claude Load Watcher

Monitors Claude API rate-limit headers and sends you a desktop notification
when token pressure is low — so you know it's a good time to start a coding session.

---

## What it actually measures

Anthropic's API returns these response headers on every call:

```
anthropic-ratelimit-tokens-limit:      100000
anthropic-ratelimit-tokens-remaining:  72000
anthropic-ratelimit-tokens-reset:      2025-01-01T12:01:00Z
anthropic-ratelimit-requests-limit:    50
anthropic-ratelimit-requests-remaining:44
```

The tool reads these to calculate **% of quota used** and **time until reset**,
then lights up green when usage is comfortably below your configured threshold.

> **Important caveat:** These are *per-minute* API tier limits, not the "5-hour
> heavy usage window" that Claude Code Pro subscribers see. That window is tracked
> server-side by Anthropic and is not exposed as a public header. This tool instead
> detects *real-time rate-limit pressure* — if you're consistently near your
> per-minute limit, that's the signal you want anyway. It also catches HTTP 429
> responses (actual rate-limit hits) immediately.

---

## Option A — Chrome/Edge Extension (recommended for claude.ai users)

### Install

1. **Generate icons** (one-time, requires Python):
   ```bash
   cd chrome-extension
   python generate_icons.py
   ```
   This creates `icons/icon16.png`, `icon48.png`, `icon128.png`.
   Pillow gives nicer icons; without it the script writes minimal valid PNGs.

2. Open Chrome/Edge and go to `chrome://extensions`
3. Enable **Developer mode** (top-right toggle)
4. Click **Load unpacked** → select the `chrome-extension/` folder
5. The Claude Load Watcher icon appears in your toolbar

### Usage

- **Passive mode** (zero config): the extension silently reads rate-limit headers
  from every `api.anthropic.com` or `claude.ai/api` request your browser makes.
  No API key needed — it learns from your own traffic.

- **Active polling** (add API key in Settings): the extension calls `/v1/models`
  (costs zero tokens) every N seconds and always has fresh data.

- Click the extension icon to see the popup with traffic-light status + stats.
- Right-click the icon → **Options** to configure thresholds, sounds, and API key.
- Click **Export CSV** in the popup to download your usage history.

### Badge colours

| Badge | Meaning |
|-------|---------|
| `OK` green | Safe — token usage below your safe threshold |
| `!!` amber | Caution — usage climbing, not critical yet |
| `HI` red   | Heavy — near the rate limit |
| `429` red  | Rate limited — you hit the limit |
| `?` grey   | Unknown — no data seen yet |

### Permissions explained

| Permission | Why |
|-----------|-----|
| `webRequest` | Read response headers from api.anthropic.com / claude.ai |
| `notifications` | Send desktop alerts |
| `storage` | Persist state and settings locally |
| `alarms` | Wake the service worker for periodic polls |

No data is sent anywhere. Everything stays in your browser's local storage.

---

## Option B — Python System-Tray App (recommended for Claude Code CLI users)

The browser extension can't see requests made by `claude` in your terminal.
The Python app polls the API directly from your machine.

### Install (Windows)

```bat
cd python-app
setup.bat
```

This installs `requests`, `pystray`, `Pillow`, and `plyer`, then creates `config.json`.

### Manual install (any OS)

```bash
cd python-app
pip install -r requirements.txt
python main.py
```

### First run

A system-tray icon appears (coloured circle). Click it to see the menu:

- **Settings** — opens a Tkinter window to enter your API key and adjust thresholds
- **Open log** — opens `usage.csv` in your default CSV viewer
- **Quit** — stops the app

Without an API key the app starts but can't poll. Open Settings and paste your
key from [console.anthropic.com/settings/api-keys](https://console.anthropic.com/settings/api-keys).

### Run at Windows startup (optional)

1. Press `Win+R`, type `shell:startup`, press Enter
2. Create a shortcut to `pythonw.exe` with argument `C:\path\to\python-app\main.py`

---

## Configuration reference

Both tools share the same logical settings:

| Setting | Default | Description |
|---------|---------|-------------|
| `api_key` | — | Anthropic API key for proactive polling |
| `poll_interval` | 60s | How often to query the API (active mode) |
| `safe_threshold` | 40% | Notify "safe" when usage is below this |
| `heavy_threshold` | 75% | Flag "heavy" when usage is above this |
| `notify_on_safe` | true | Send notification on transition to safe state |
| `sound_enabled` | true | Play beep with notification |
| `silent_heavy` | false | Suppress popups during heavy usage |

The Chrome extension stores settings in `chrome.storage.local`.
The Python app stores them in `python-app/config.json`.

---

## File structure

```
claude-load-watcher/
├── chrome-extension/
│   ├── manifest.json          Chrome MV3 manifest
│   ├── background.js          Service worker: intercepts headers, manages state
│   ├── popup.html / .js / .css  Extension popup UI (dark mode support)
│   ├── options.html / .js / .css  Settings page
│   ├── content.js             Watches claude.ai DOM for error messages
│   ├── generate_icons.py      Run once to create icons/
│   └── icons/                 Generated by generate_icons.py
└── python-app/
    ├── main.py                Entry point
    ├── monitor.py             Background polling thread
    ├── notifier.py            Desktop notifications + sound
    ├── tray.py                pystray icon + Tkinter settings window
    ├── config.py              Load/save config.json
    ├── requirements.txt
    ├── setup.bat              Windows one-click setup
    └── usage.csv              Auto-generated usage history log
```

---

## Troubleshooting

**Extension shows `?` and never updates**
→ You need to make at least one API call through your browser (or add an API key
  in Settings for proactive polling). The extension only sees browser traffic.

**Python app shows "No API key" on startup**
→ Open the tray icon → Settings → paste your key → Save.

**Notifications don't appear on Windows**
→ Check Windows Settings → Notifications → make sure Chrome (or Python) notifications are allowed.

**Icons look wrong / extension refuses to load**
→ Run `python generate_icons.py` inside `chrome-extension/` first, then reload the extension.

**Rate limits seem off**
→ The headers reflect your *API tier's per-minute* limits. If you're on a different
  tier or using claude.ai (the consumer product), headers may be absent. In that
  case the tool falls back to detecting HTTP 429 responses and DOM error messages.

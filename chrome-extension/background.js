// Claude Load Watcher – Service Worker (background.js)
// Monitors api.anthropic.com + claude.ai for rate-limit headers.
// Persists all state in chrome.storage.local (service workers are ephemeral).

const DEFAULT_SETTINGS = {
  apiKey:        '',
  pollInterval:  60,   // seconds between proactive API-key polls
  safeThreshold: 40,   // % *used* below which we call it "safe"
  heavyThreshold: 75,  // % *used* above which we call it "heavy"
  soundEnabled:  true,
  notifyOnSafe:  true,
  silentWhenHeavy: false
};

const BADGE = {
  unknown:      { color: '#6b7280', text: '?' },
  safe:         { color: '#22c55e', text: 'OK' },
  caution:      { color: '#f59e0b', text: '!!' },
  heavy:        { color: '#ef4444', text: 'HI' },
  rate_limited: { color: '#dc2626', text: '429' }
};

// ─── Initialization ────────────────────────────────────────────────────────────

chrome.runtime.onInstalled.addListener(async () => {
  const { settings } = await chrome.storage.local.get('settings');
  if (!settings) await chrome.storage.local.set({ settings: DEFAULT_SETTINGS });

  await chrome.storage.local.set({ state: freshState() });
  setBadge('unknown');
  await setupPollingAlarm();
});

chrome.runtime.onStartup.addListener(async () => {
  await setupPollingAlarm();
  const { state } = await chrome.storage.local.get('state');
  setBadge((state && state.status) || 'unknown');
});

function freshState() {
  return {
    status:           'unknown',
    tokensLimit:      null,
    tokensRemaining:  null,
    tokensReset:      null,
    requestsLimit:    null,
    requestsRemaining:null,
    requestsReset:    null,
    lastUpdated:      null,
    rateLimitedAt:    null,
    retryAfter:       null,
    usageHistory:     []   // [{ ts, pctUsed, status }]
  };
}

// ─── Network Monitoring ────────────────────────────────────────────────────────

// Intercept every response from Anthropic's API and claude.ai's internal API.
// The webRequest API can read response headers that CORS would normally hide from
// page scripts — this is one of the main advantages of a browser extension here.
chrome.webRequest.onHeadersReceived.addListener(
  async (details) => {
    if (details.statusCode === 429) {
      await onRateLimited(details.responseHeaders, details.url);
      return;
    }
    const h = extractHeaders(details.responseHeaders);
    if (h.tokensLimit !== null || h.requestsLimit !== null) {
      await applyHeaders(h);
    }
  },
  {
    urls: [
      '*://api.anthropic.com/*',
      '*://claude.ai/api/*'
    ],
    types: ['xmlhttprequest', 'fetch']
  },
  ['responseHeaders']
);

/** Pull every anthropic-ratelimit-* field out of a header array. */
function extractHeaders(rawHeaders) {
  const h = {
    tokensLimit:         null,
    tokensRemaining:     null,
    tokensReset:         null,
    inputTokensLimit:    null,
    inputTokensRemaining:null,
    outputTokensLimit:   null,
    outputTokensRemaining:null,
    requestsLimit:       null,
    requestsRemaining:   null,
    requestsReset:       null,
    retryAfter:          null
  };
  for (const { name, value } of (rawHeaders || [])) {
    const n = name.toLowerCase();
    if (n === 'anthropic-ratelimit-tokens-limit')            h.tokensLimit = +value;
    if (n === 'anthropic-ratelimit-tokens-remaining')        h.tokensRemaining = +value;
    if (n === 'anthropic-ratelimit-tokens-reset')            h.tokensReset = value;
    if (n === 'anthropic-ratelimit-input-tokens-limit')      h.inputTokensLimit = +value;
    if (n === 'anthropic-ratelimit-input-tokens-remaining')  h.inputTokensRemaining = +value;
    if (n === 'anthropic-ratelimit-output-tokens-limit')     h.outputTokensLimit = +value;
    if (n === 'anthropic-ratelimit-output-tokens-remaining') h.outputTokensRemaining = +value;
    if (n === 'anthropic-ratelimit-requests-limit')          h.requestsLimit = +value;
    if (n === 'anthropic-ratelimit-requests-remaining')      h.requestsRemaining = +value;
    if (n === 'anthropic-ratelimit-requests-reset')          h.requestsReset = value;
    if (n === 'retry-after')                                 h.retryAfter = +value;
  }
  return h;
}

// ─── State Updates ─────────────────────────────────────────────────────────────

async function applyHeaders(h) {
  const { state: prev = freshState(), settings = DEFAULT_SETTINGS } =
    await chrome.storage.local.get(['state', 'settings']);

  // Prefer input-token limit when the API returns it (newer API versions).
  const limit     = h.inputTokensLimit     ?? h.tokensLimit     ?? prev.tokensLimit;
  const remaining = h.inputTokensRemaining ?? h.tokensRemaining ?? prev.tokensRemaining;
  const reset     = h.tokensReset          ?? prev.tokensReset;

  const pctUsed = (limit && remaining !== null)
    ? ((limit - remaining) / limit) * 100
    : null;

  const status = calcStatus(pctUsed, settings);
  const ts     = Date.now();

  // Keep a rolling 100-point history for the popup chart
  const history = [...(prev.usageHistory || []), { ts, pctUsed: pctUsed ?? 0, status }];
  if (history.length > 100) history.splice(0, history.length - 100);

  const next = {
    ...prev,
    status,
    tokensLimit:       limit,
    tokensRemaining:   remaining,
    tokensReset:       reset,
    requestsLimit:     h.requestsLimit     ?? prev.requestsLimit,
    requestsRemaining: h.requestsRemaining ?? prev.requestsRemaining,
    requestsReset:     h.requestsReset     ?? prev.requestsReset,
    lastUpdated:       ts,
    usageHistory:      history
  };

  await chrome.storage.local.set({ state: next });
  setBadge(status, pctUsed);
  await maybeNotify(prev.status, status);
}

async function onRateLimited(rawHeaders, url) {
  const { state: prev = freshState() } = await chrome.storage.local.get('state');
  const h = extractHeaders(rawHeaders);
  const wasAlreadyLimited = prev.status === 'rate_limited';

  const next = {
    ...prev,
    status:        'rate_limited',
    rateLimitedAt: Date.now(),
    retryAfter:    h.retryAfter,
    lastUpdated:   Date.now()
  };
  await chrome.storage.local.set({ state: next });
  setBadge('rate_limited');

  if (!wasAlreadyLimited) {
    chrome.notifications.create('clw-rate-limited', {
      type: 'basic', iconUrl: 'icons/icon48.png',
      title:   '⛔ Claude Rate Limited',
      message: h.retryAfter
        ? `You're rate-limited. Retry in ${h.retryAfter}s.`
        : 'You\'ve hit a rate limit. Take a short break.',
      priority: 2
    });
    if (h.retryAfter) {
      // Wake up again when the window should have reset
      chrome.alarms.create('clw-retry-check', {
        delayInMinutes: Math.ceil(h.retryAfter / 60) + 0.5
      });
    }
  }
}

function calcStatus(pctUsed, settings) {
  if (pctUsed === null) return 'unknown';
  if (pctUsed >= settings.heavyThreshold) return 'heavy';
  if (pctUsed >= settings.safeThreshold)  return 'caution';
  return 'safe';
}

// ─── Badge ─────────────────────────────────────────────────────────────────────

function setBadge(status) {
  const b = BADGE[status] || BADGE.unknown;
  chrome.action.setBadgeBackgroundColor({ color: b.color });
  chrome.action.setBadgeText({ text: b.text });

  // Dynamically draw a coloured dot as the action icon (no static PNGs needed).
  drawIcon(b.color).then(imageData => {
    if (imageData) chrome.action.setIcon({ imageData: { 19: imageData } }).catch(() => {});
  });
}

async function drawIcon(color) {
  try {
    const size = 19;
    const canvas = new OffscreenCanvas(size, size);
    const ctx = canvas.getContext('2d');
    const r = size / 2;

    // Drop shadow
    ctx.shadowColor = 'rgba(0,0,0,0.4)';
    ctx.shadowBlur  = 3;

    // Filled circle
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(r, r, r - 1.5, 0, Math.PI * 2);
    ctx.fill();

    // Inner highlight
    ctx.shadowBlur  = 0;
    ctx.fillStyle   = 'rgba(255,255,255,0.25)';
    ctx.beginPath();
    ctx.arc(r - 1, r - 2, r * 0.35, 0, Math.PI * 2);
    ctx.fill();

    return ctx.getImageData(0, 0, size, size);
  } catch {
    return null;
  }
}

// ─── Notifications ─────────────────────────────────────────────────────────────

async function maybeNotify(prevStatus, newStatus) {
  const { settings = DEFAULT_SETTINGS } = await chrome.storage.local.get('settings');

  // Only fire when crossing INTO the "safe" zone from something worse.
  if (newStatus === 'safe' && prevStatus !== 'safe' && prevStatus !== null && settings.notifyOnSafe) {
    chrome.notifications.create('clw-safe', {
      type: 'basic', iconUrl: 'icons/icon48.png',
      title:   '✅ Safe to Code – Claude Load Watcher',
      message: 'Token pressure is low. It\'s a good time to start a coding session!',
      priority: 1
    });
  }
}

// ─── Proactive Polling (when API key is configured) ────────────────────────────

// Call /v1/models — it's free (no tokens consumed) and always returns rate-limit headers.
async function pollWithApiKey() {
  const { settings = DEFAULT_SETTINGS } = await chrome.storage.local.get('settings');
  if (!settings.apiKey) return;

  try {
    const res = await fetch('https://api.anthropic.com/v1/models', {
      method: 'GET',
      headers: {
        'x-api-key':           settings.apiKey,
        'anthropic-version':   '2023-06-01'
      }
    });

    // Build a header array compatible with extractHeaders()
    const rawHeaders = [];
    res.headers.forEach((value, name) => rawHeaders.push({ name, value }));
    const h = extractHeaders(rawHeaders);

    if (res.status === 429) {
      await onRateLimited(rawHeaders, 'https://api.anthropic.com/v1/models');
    } else if (h.tokensLimit !== null || h.requestsLimit !== null) {
      await applyHeaders(h);
    }
  } catch (err) {
    console.warn('[CLW] Poll error:', err.message);
  }
}

async function setupPollingAlarm() {
  const { settings = DEFAULT_SETTINGS } = await chrome.storage.local.get('settings');
  await chrome.alarms.clear('clw-poll');
  if (settings.apiKey) {
    const mins = Math.max(settings.pollInterval / 60, 0.5); // Chrome minimum is 0.5 min
    chrome.alarms.create('clw-poll', { periodInMinutes: mins });
  }
}

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name === 'clw-poll' || alarm.name === 'clw-retry-check') {
    await pollWithApiKey();
  }
});

// ─── Messages from popup / content script ─────────────────────────────────────

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (msg.type === 'GET_STATE') {
    chrome.storage.local.get(['state', 'settings']).then(reply);
    return true; // async reply
  }
  if (msg.type === 'DOM_RATE_LIMIT') {
    // Content script found a rate-limit UI message on claude.ai
    onRateLimited([], 'https://claude.ai/');
  }
  if (msg.type === 'SETTINGS_UPDATED') {
    setupPollingAlarm();
  }
  if (msg.type === 'RESET_STATE') {
    chrome.storage.local.set({ state: freshState() });
    setBadge('unknown');
  }
});

// Rebuild alarm if settings change (e.g. user enabled/disabled API key)
chrome.storage.onChanged.addListener((changes) => {
  if (changes.settings) setupPollingAlarm();
});

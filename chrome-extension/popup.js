// Claude Load Watcher – Popup

const STATUS_LABELS = {
  unknown:      '— Unknown',
  safe:         '✅ Safe to Code',
  caution:      '⚠️ Approaching Limit',
  heavy:        '🔴 Heavy Usage',
  rate_limited: '⛔ Rate Limited'
};

const STATUS_SUBS = {
  unknown:      'Waiting for Claude API traffic…',
  safe:         'Token pressure is low.',
  caution:      'Getting close to the rate limit.',
  heavy:        'Near the rate limit – code carefully.',
  rate_limited: 'You\'ve been rate-limited. Take a break.'
};

const ACTIVE_LIGHTS = {
  unknown:      'lightYellow',
  safe:         'lightGreen',
  caution:      'lightYellow',
  heavy:        'lightRed',
  rate_limited: 'lightRed'
};

let tickInterval = null;

async function render() {
  const { state = {}, settings = {} } =
    await chrome.runtime.sendMessage({ type: 'GET_STATE' });

  const status = state.status || 'unknown';

  // Traffic lights
  ['lightRed', 'lightYellow', 'lightGreen'].forEach(id => {
    document.getElementById(id).classList.remove('on');
  });
  document.getElementById(ACTIVE_LIGHTS[status])?.classList.add('on');

  // Labels
  document.getElementById('statusLabel').textContent = STATUS_LABELS[status] || status;
  document.getElementById('statusSub').textContent   = STATUS_SUBS[status]   || '';

  const hasData = state.tokensLimit !== null || state.requestsLimit !== null;
  document.getElementById('statsSection').style.display = hasData ? 'block' : 'none';
  document.getElementById('noDataHint').style.display   = hasData ? 'none'  : 'block';

  if (hasData) {
    const pct = state.tokensLimit
      ? Math.round(((state.tokensLimit - state.tokensRemaining) / state.tokensLimit) * 100)
      : null;

    // Usage bar
    const bar = document.getElementById('usageBar');
    const pctVal = pct ?? 0;
    bar.style.width = pctVal + '%';
    bar.className = 'bar-inner ' + (
      pctVal >= (settings.heavyThreshold ?? 75) ? 'bar-heavy' :
      pctVal >= (settings.safeThreshold  ?? 40) ? 'bar-caution' : 'bar-safe'
    );

    document.getElementById('pctLabel').textContent     = pct !== null ? `${pct}% used` : '—% used';
    document.getElementById('remainLabel').textContent  = state.tokensRemaining !== null
      ? `${fmtNum(state.tokensRemaining)} tokens left`
      : '— tokens left';

    document.getElementById('tokensRemaining').textContent  = fmtNum(state.tokensRemaining);
    document.getElementById('requestsRemaining').textContent = fmtNum(state.requestsRemaining);
    document.getElementById('resetIn').textContent  = formatReset(state.tokensReset);
    document.getElementById('updatedAgo').textContent = formatAgo(state.lastUpdated);
  }
}

function fmtNum(n) {
  if (n === null || n === undefined) return '—';
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + 'M';
  if (n >= 1_000)     return (n / 1_000).toFixed(1) + 'K';
  return String(n);
}

function formatReset(isoStr) {
  if (!isoStr) return '—';
  const diff = new Date(isoStr) - Date.now();
  if (diff <= 0) return 'now';
  const s = Math.floor(diff / 1000);
  const m = Math.floor(s / 60);
  const h = Math.floor(m / 60);
  if (h > 0) return `${h}h ${m % 60}m`;
  if (m > 0) return `${m}m ${s % 60}s`;
  return `${s}s`;
}

function formatAgo(ts) {
  if (!ts) return '—';
  const diff = Math.floor((Date.now() - ts) / 1000);
  if (diff < 5)   return 'just now';
  if (diff < 60)  return `${diff}s ago`;
  if (diff < 3600) return `${Math.floor(diff/60)}m ago`;
  return `${Math.floor(diff/3600)}h ago`;
}

// ── Event Listeners ──────────────────────────────────────────────────────────

document.getElementById('btnSettings').addEventListener('click', () => {
  chrome.runtime.openOptionsPage();
});

document.getElementById('btnReset').addEventListener('click', async () => {
  if (confirm('Reset all collected data?')) {
    await chrome.runtime.sendMessage({ type: 'RESET_STATE' });
    await render();
  }
});

document.getElementById('btnExport').addEventListener('click', async () => {
  const { state = {} } = await chrome.runtime.sendMessage({ type: 'GET_STATE' });
  const rows = (state.usageHistory || []).map(h =>
    `${new Date(h.ts).toISOString()},${h.pctUsed.toFixed(2)},${h.status}`
  );
  const csv = 'timestamp,pct_used,status\n' + rows.join('\n');
  const blob = new Blob([csv], { type: 'text/csv' });
  const url  = URL.createObjectURL(blob);
  const a    = document.createElement('a');
  a.href = url; a.download = 'claude-load-watcher.csv';
  a.click();
  URL.revokeObjectURL(url);
});

// ── Live countdown tick ──────────────────────────────────────────────────────

function startTick() {
  clearInterval(tickInterval);
  render();
  tickInterval = setInterval(render, 1000); // refresh every second for the countdown
}

startTick();

// Claude Load Watcher – Options page

const DEFAULT_SETTINGS = {
  apiKey:          '',
  pollInterval:    60,
  safeThreshold:   40,
  heavyThreshold:  75,
  soundEnabled:    true,
  notifyOnSafe:    true,
  silentWhenHeavy: false
};

// ── Load settings into form ──────────────────────────────────────────────────

async function loadSettings() {
  const { settings = DEFAULT_SETTINGS } = await chrome.storage.local.get('settings');

  document.getElementById('apiKey').value          = settings.apiKey || '';
  document.getElementById('pollInterval').value    = settings.pollInterval;
  document.getElementById('safeThreshold').value   = settings.safeThreshold;
  document.getElementById('heavyThreshold').value  = settings.heavyThreshold;
  document.getElementById('soundEnabled').checked  = settings.soundEnabled;
  document.getElementById('notifyOnSafe').checked  = settings.notifyOnSafe;
  document.getElementById('silentWhenHeavy').checked = settings.silentWhenHeavy;

  updateRangeLabels(settings);
}

function updateRangeLabels(s) {
  document.getElementById('pollIntervalVal').textContent  = (s.pollInterval  || document.getElementById('pollInterval').value)  + 's';
  document.getElementById('safeThresholdVal').textContent = (s.safeThreshold || document.getElementById('safeThreshold').value) + '%';
  document.getElementById('heavyThresholdVal').textContent= (s.heavyThreshold|| document.getElementById('heavyThreshold').value)+ '%';
}

// Live label updates
['pollInterval', 'safeThreshold', 'heavyThreshold'].forEach(id => {
  document.getElementById(id).addEventListener('input', () => {
    updateRangeLabels({
      pollInterval:   document.getElementById('pollInterval').value,
      safeThreshold:  document.getElementById('safeThreshold').value,
      heavyThreshold: document.getElementById('heavyThreshold').value
    });
  });
});

// ── Save ─────────────────────────────────────────────────────────────────────

document.getElementById('btnSave').addEventListener('click', async () => {
  const settings = {
    apiKey:          document.getElementById('apiKey').value.trim(),
    pollInterval:    +document.getElementById('pollInterval').value,
    safeThreshold:   +document.getElementById('safeThreshold').value,
    heavyThreshold:  +document.getElementById('heavyThreshold').value,
    soundEnabled:    document.getElementById('soundEnabled').checked,
    notifyOnSafe:    document.getElementById('notifyOnSafe').checked,
    silentWhenHeavy: document.getElementById('silentWhenHeavy').checked
  };

  await chrome.storage.local.set({ settings });
  chrome.runtime.sendMessage({ type: 'SETTINGS_UPDATED' });

  const status = document.getElementById('saveStatus');
  status.textContent = '✓ Saved';
  status.className   = 'save-status ok';
  setTimeout(() => { status.textContent = ''; }, 2500);
});

// ── API Key helpers ──────────────────────────────────────────────────────────

document.getElementById('btnToggleKey').addEventListener('click', () => {
  const input = document.getElementById('apiKey');
  const show  = input.type === 'password';
  input.type  = show ? 'text' : 'password';
  document.getElementById('btnToggleKey').textContent = show ? 'Hide' : 'Show';
});

document.getElementById('btnTestKey').addEventListener('click', async () => {
  const key    = document.getElementById('apiKey').value.trim();
  const status = document.getElementById('keyStatus');

  if (!key) {
    status.textContent = '⚠ No API key entered.';
    status.className   = 'key-status warn';
    return;
  }

  status.textContent = '⟳ Testing…';
  status.className   = 'key-status';

  try {
    const res = await fetch('https://api.anthropic.com/v1/models', {
      headers: { 'x-api-key': key, 'anthropic-version': '2023-06-01' }
    });
    if (res.ok) {
      // Read any rate-limit headers present
      const rl = res.headers.get('anthropic-ratelimit-tokens-limit');
      status.textContent = rl
        ? `✓ Valid key! Token limit: ${(+rl).toLocaleString()}`
        : '✓ Valid key!';
      status.className = 'key-status ok';
    } else if (res.status === 401) {
      status.textContent = '✗ Invalid API key.';
      status.className   = 'key-status error';
    } else {
      status.textContent = `✗ Unexpected status ${res.status}.`;
      status.className   = 'key-status error';
    }
  } catch (e) {
    status.textContent = '✗ Network error: ' + e.message;
    status.className   = 'key-status error';
  }
});

// ── Init ─────────────────────────────────────────────────────────────────────

loadSettings();

// Claude Load Watcher – Content Script (runs on claude.ai pages)
// Watches the DOM for rate-limit / usage-limit messages and notifies the SW.

(function () {
  // Text patterns that indicate Claude.ai is showing a usage limit error
  const LIMIT_PATTERNS = [
    /usage limit/i,
    /rate.?limit/i,
    /too many requests/i,
    /slow down/i,
    /temporarily unavailable/i,
    /exceeded.*quota/i
  ];

  function checkElement(el) {
    const text = el.textContent || '';
    if (LIMIT_PATTERNS.some(re => re.test(text))) {
      chrome.runtime.sendMessage({ type: 'DOM_RATE_LIMIT', text: text.slice(0, 200) });
    }
  }

  // Watch for new nodes added to the DOM (error toasts, banners, etc.)
  const observer = new MutationObserver(mutations => {
    for (const m of mutations) {
      for (const node of m.addedNodes) {
        if (node.nodeType === Node.ELEMENT_NODE) checkElement(node);
      }
    }
  });

  observer.observe(document.body, { childList: true, subtree: true });

  // Also do a one-time check in case the page already shows an error
  checkElement(document.body);
})();

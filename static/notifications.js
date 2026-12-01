(() => {
  const link = document.querySelector('.notification-link[data-unread-url]');
  if (!link) return;
  const badge = link.querySelector('.notification-badge');
  const baseLabel = link.getAttribute('title') || 'Messages';
  const unreadLabel = link.dataset.unreadLabel || 'unread messages';
  let loading = false;

  const refresh = async () => {
    if (loading || document.hidden) return;
    loading = true;
    try {
      const response = await fetch(link.dataset.unreadUrl, {credentials: 'same-origin', cache: 'no-store'});
      if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) return;
      const data = await response.json();
      const count = Number(data.unread);
      if (!Number.isInteger(count) || count < 0) return;
      badge.hidden = count === 0;
      badge.textContent = count > 99 ? '99+' : String(count);
      link.setAttribute('aria-label', count ? `${count} ${unreadLabel}` : baseLabel);
      link.setAttribute('title', count ? `${count} ${unreadLabel}` : baseLabel);
    } catch (_) {
      // Retry on the next poll if the network is temporarily unavailable.
    } finally {
      loading = false;
    }
  };

  refresh();
  setInterval(refresh, 10000);
  window.addEventListener('focus', refresh);
  window.addEventListener('messages-read', refresh);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
})();

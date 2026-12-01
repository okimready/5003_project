(() => {
  const log = document.getElementById('chat-messages');
  if (!log) return;
  let lastId = Number(log.dataset.lastId || 0);
  const selfId = Number(log.dataset.selfId);
  let loading = false;

  const append = (message) => {
    const empty = document.getElementById('chat-empty');
    if (empty) empty.remove();
    const row = document.createElement('div');
    row.className = `chat-message ${message.sender_id === selfId ? 'mine' : 'theirs'}`;
    row.dataset.id = String(message.id);
    const author = document.createElement('span');
    author.className = 'message-author';
    author.textContent = `${message.sender} · ${message.time}`;
    const body = document.createElement('p');
    body.textContent = message.body;
    row.append(author, body);
    log.appendChild(row);
    lastId = Math.max(lastId, message.id);
    log.scrollTop = log.scrollHeight;
  };

  const poll = async () => {
    if (loading || document.hidden) return;
    loading = true;
    try {
      const response = await fetch(`${log.dataset.pollUrl}?after=${lastId}`, {credentials: 'same-origin'});
      if (!response.ok) return;
      const messages = await response.json();
      messages.forEach(append);
      if (messages.some((message) => message.sender_id !== selfId)) {
        window.dispatchEvent(new Event('messages-read'));
      }
    } catch (_) {
      // The next poll retries after a temporary network failure.
    } finally {
      loading = false;
    }
  };
  log.scrollTop = log.scrollHeight;
  setInterval(poll, 5000);
})();

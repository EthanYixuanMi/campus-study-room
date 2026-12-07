const form = document.querySelector('#assistant-form');
const input = document.querySelector('#assistant-message');
const log = document.querySelector('#assistant-log');
const send = form.querySelector('button');
const history = [];

function addMessage(text, role) {
  const row = document.createElement('div');
  row.className = 'assistant-message ' + role;
  row.textContent = text;
  log.append(row);
  log.scrollTop = log.scrollHeight;
  return row;
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message || send.disabled) return;
  send.disabled = true;
  input.readOnly = true;
  form.setAttribute('aria-busy', 'true');
  const userRow = addMessage(message, 'user');
  const pending = {role: 'user', content: message};
  const body = new URLSearchParams(new FormData(form));
  body.set('history', JSON.stringify([...history.slice(-10), pending]));
  try {
    const response = await fetch(form.action, {method: 'POST', body});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || form.dataset.error);
    const reply = addMessage(result.reply, 'assistant');
    for (const room of result.rooms || []) {
      const link = document.createElement('a');
      link.className = 'button secondary small';
      link.textContent = room.label + ' · ' + room.capacity;
      link.href = room.url;
      reply.append(link);
    }
    log.scrollTop = log.scrollHeight;
    history.push(pending, {role: 'assistant', content: result.reply});
    input.value = '';
  } catch (error) {
    userRow.remove();
    addMessage(error instanceof SyntaxError ? form.dataset.error : error.message, 'assistant');
  } finally {
    send.disabled = false;
    input.readOnly = false;
    form.removeAttribute('aria-busy');
    input.focus();
  }
});

(() => {
  const panel = document.querySelector('.floor-image[data-room-url]');
  if (!panel) return;
  const overlay = document.getElementById('floor-room-overlay');
  const links = document.getElementById('floor-room-links');
  const message = document.getElementById('floor-room-message');
  fetch(panel.dataset.roomUrl, {headers: {'Accept': 'application/json'}})
    .then(response => { if (!response.ok) throw new Error('Room list unavailable'); return response.json(); })
    .then(data => {
      if (!data.rooms.length) { message.textContent = panel.dataset.empty; return; }
      for (const room of data.rooms) {
        const a = document.createElement('a');
        a.href = room.url;
        a.textContent = room.name;
        links.appendChild(a);
      }
      overlay.hidden = false;
    })
    .catch(() => { message.textContent = panel.dataset.failed; });
})();

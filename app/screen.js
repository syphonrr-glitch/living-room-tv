'use strict';

// This view receives navigation commands from the native host. Only controls
// registered here can activate a service. Titles are displayed as plain text.
const get = id => document.getElementById(id);
function send(action) {
  const webkitHost = window.webkit?.messageHandlers?.livingRoom;
  if (webkitHost) webkitHost.postMessage(action);
  else window.roomBridge?.send(action);
}

const launcher = (() => {
  const destinations = new Map();
  const recent = get('recent');
  const clock = document.querySelector('time');
  const clockFormat = new Intl.DateTimeFormat([], {hour:'2-digit',minute:'2-digit'});
  let recentTitles = null;
  const register = (button, action) => {
    const activate = () => send(action);
    destinations.set(button, activate);
    button.onclick = activate;
  };
  const apps = ['youtube','netflix','disney','prime','apple','plex'];
  register(get('capture'), 'capture');
  register(get('your-media'), 'media');
  for (const id of [...apps,'yt-history','yt-feed','nf-list']) register(get('service-'+id),id);
  destinations.set(get('custom'), () => Room.open());

  function tile(service, title, action) {
    const button = document.createElement('button');
    const category = document.createElement('small');
    button.className = 'shelf';
    category.textContent = service;
    button.append(category, document.createTextNode(title));
    register(button, action);
    recent.appendChild(button);
  }

  function status(state) {
    Room.render(state.room);
    get('pad').textContent = state.pad ? 'Controller connected' : 'Keyboard';
    get('help').textContent = state.pad
        ? 'D-pad or stick to move   ·   ✕ to select   ·   Circle to go back'
        : 'Arrow keys to move   ·   Enter to select   ·   Esc to go back   ·   Alt+H for Home';
    const rows = state.recent.slice(0,6);
    const signature = JSON.stringify(rows);
    if (signature === recentTitles) return;
    const hadFocus = recent.contains(document.activeElement);
    for (const b of recent.children) destinations.delete(b);
    recent.replaceChildren();
    rows.forEach((row,i) => tile(row.service,row.title,'recent-'+i));
    tile('YouTube','Recommended for you','youtube');
    tile('Netflix','Continue watching','netflix');
    recentTitles = signature;
    if (hadFocus) get('capture').focus();
  }

  function navigate(key) {
    const active = document.activeElement;
    if (key === 'select') return destinations.get(active)?.();
    if (key === 'home' || key === 'back') return get('capture').focus();
    const lines = [
      [get('custom')], [get('capture')],
      [get('your-media'), ...apps.map(id => get('service-'+id))],
      Array.from(recent.children),
      ['yt-history','yt-feed','nf-list'].map(id => get('service-'+id))
    ].filter(row => row.length && row[0].getClientRects().length);
    const y = lines.findIndex(row => row.includes(active));
    if (y < 0) return get('capture').focus();
    const x = lines[y].indexOf(active);
    if (key === 'left' || key === 'right') {
      lines[y][x + (key === 'left' ? -1 : 1)]?.focus();
    } else if (key === 'up' || key === 'down') {
      const dest = lines[y + (key === 'up' ? -1 : 1)];
      if (dest) dest[Math.min(x,dest.length-1)].focus();
    }
  }

  function refreshTime() { clock.textContent = clockFormat.format(new Date()); }
  refreshTime();
  window.setInterval(refreshTime,15000);
  get('capture').focus();
  return {status,navigate};
})();

function render(state) { launcher.status(state); }
function control(key) {
  if (!get('drawer').hidden) return Room.control(key);
  if (get('media').hidden) return launcher.navigate(key);
  if (key === 'home') return YourMedia.exit();
  YourMedia.control(key);
}

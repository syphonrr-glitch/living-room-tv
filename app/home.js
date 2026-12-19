const get = id => document.getElementById(id);
const send = action => {
  if (window.webkit?.messageHandlers?.livingRoom) window.webkit.messageHandlers.livingRoom.postMessage(action);
  else if(window.roomBridge) window.roomBridge.send(action);
};
const items = () => [...document.querySelectorAll('button')].filter(el=>el.offsetWidth && !el.closest('#drawer'));
function move(direction) {
  const active = document.activeElement;
  if (!active.matches('button')) { get('capture').focus(); return; }
  const horizontal = ['left','right'].includes(direction);
  const sign = ['right','down'].includes(direction) ? 1 : -1;
  const center = el => { const r = el.getBoundingClientRect(); return [r.x+r.width/2,r.y+r.height/2]; };
  const [x,y] = center(active);
  const candidates = items().filter(el => el !== active).map(el => {
    const [a,b] = center(el);
    const along = sign*(horizontal?a-x:b-y), across = Math.abs(horizontal?b-y:a-x);
    return {el,along,across};
  }).filter(v => v.along > 2 && (!horizontal || v.across < active.offsetHeight/2));
  candidates.sort((a,b) => (a.along+2*a.across)-(b.along+2*b.across));
  if (candidates[0]) candidates[0].el.focus();
}
function control(key) {
  if (!get('drawer').hidden) return Room.control(key);
  if(key==='up' && document.activeElement===get('capture'))return get('custom').focus();
  if(key==='down' && document.activeElement===get('custom'))return get('capture').focus();
  if (!get('media').hidden) {
    if(key!=='home') return YourMedia.control(key);
    YourMedia.exit();
  }
  if(key==='select') {
    if (!document.activeElement.matches('button')) get('capture').focus();
    document.activeElement.click();
  }
  else if(key==='home' || key==='back') { get('capture').focus(); window.scrollTo(0,0); }
  else move(key);
}
document.addEventListener('click',e=>{const button=e.target.closest('button');if(button && button.dataset.action)send(button.dataset.action)});
document.addEventListener('keydown',e=>{
  if(e.key==='Tab' && !get('drawer').hidden){e.preventDefault(); Room.control(e.shiftKey?'up':'down');return;}
  const goHome = e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey && e.key.toLowerCase()==='h';
  const key = goHome ? 'home' : {ArrowLeft:'left', ArrowRight:'right', ArrowUp:'up', ArrowDown:'down',
    Enter:'select', Escape:'back',Backspace:'back', ' ':'play'}[e.key] || (e.code==='NumpadEnter' && 'select');
  if (key) {
    e.preventDefault();
    if (key!=='select' || !e.repeat) control(key);
  }
});
let previous = '';
function render(state) {
  if(state.room && window.Room) Room.render(state.room);
  get('pad').textContent=state.pad?'DualSense connected':'Keyboard';
  get('help').textContent=state.pad?'Left stick or D-pad  ·  Move       ✕  ·  Select       L3  ·  Keyboard in apps       PS  ·  Home':'Arrows to move   ·   Enter to select   ·   Alt+K for keyboard in apps   ·   Alt+H for Home';
  const content=JSON.stringify(state.recent);
  if(previous===content) return;
  previous=content;
  const last=document.activeElement.dataset.action;
  const entries=state.recent.slice(0,6).map((v,i)=>[v.service,v.title,'recent-'+i]);
  entries.push(['YouTube','Recommended for you','youtube'],['Netflix','Continue watching','netflix']);
  const rail=get('recent');rail.replaceChildren();
  for(const [service,title,action] of entries){
    const button=document.createElement('button');button.className='shelf';button.dataset.action=action;
    const tag=document.createElement('small');tag.textContent=service;button.append(tag,document.createTextNode(title));rail.append(button);
  }
  if(last && last.startsWith('recent-')) (items().find(el=>el.dataset.action===last)||get('capture')).focus();
}
function tick(){document.querySelector('time').textContent=new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});}
tick();setInterval(tick,10000);get('capture').focus();

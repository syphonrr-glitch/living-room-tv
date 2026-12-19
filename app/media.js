// The trusted local UI only passes catalogue IDs to the native player.
const YourMedia = (() => {
  const root = get('media');
  let shows=[], state={history:{}}, screen='', selected, series, toast, info, lastFocus;
  const byKey = key => shows.find(s=>s.key===key);
  const rowOf = id => shows.flatMap(s=>s.episodes).find(r=>r.id===id);
  const progress = r => state.history[r.id] || {};
  const playing = r => progress(r).position > 0 && !progress(r).done;
  const code = r => r.season ? 'S'+r.season+' E'+r.ep : 'Extra '+r.ep;
  const duration = r => {
    const mins = Math.round(r.seconds/60);
    return mins ? (mins>=60?Math.floor(mins/60)+'h ':'') + (mins%60?mins%60+'m':'') : '';
  };
  function node(tag, klass, txt) {
    const el = document.createElement(tag);
    if(klass) el.className=klass;
    if(txt!=null) el.textContent=txt;
    return el;
  }
  function picture(src, klass) {
    const el=node('img',klass);
    el.alt='';
    if(src) el.src=src;
    else el.hidden=true;
    el.onerror=()=>el.hidden=true;
    return el;
  }
  function button(label, klass, click) {
    const el=node('button',klass,label);
    el.type='button';
    el.onclick=click;
    el.onfocus=()=>{
      const rail=el.closest('.ym-scroll');
      if(!rail) return;
      const start=el.offsetLeft-rail.scrollLeft, end=start+el.offsetWidth;
      const pad=parseFloat(getComputedStyle(rail).paddingLeft);
      if(start<pad-1) rail.scrollLeft+=start-pad;
      if(end>rail.clientWidth-pad+1) rail.scrollLeft+=end-rail.clientWidth+pad;
    };
    return el;
  }
  function focus(el) { if(el) el.focus({preventScroll:true}); }
  function recent(s) {
    const last=s.episodes.filter(r=>progress(r).at).sort((a,b)=>progress(b).at-progress(a).at)[0];
    if(!last) return null;
    if(!progress(last).done) return last;
    let r=rowOf(last.next);
    while(r && progress(r).done) r=rowOf(r.next);
    return r;
  }
  function latest() {
    const order=s=>Math.max(...s.episodes.map(r=>progress(r).at||0));
    return [...shows].sort((a,b)=>order(b)-order(a)).map(recent).find(Boolean);
  }
  function play(r,restart=false) {
    if(r) send('ym:'+(restart?'restart:':'play:')+r.id);
  }
  function notice(message) {
    if(!message)return;
    if(toast)toast.remove();
    const box=node('div','ym-toast',message);
    root.append(box);
    toast=box;
    setTimeout(()=>box.remove(),5500);
  }
  function header() {
    const top=node('div','ym-row ym-head');
    const brand=node('div','ym-brand','Your Media');
    brand.prepend(node('i','ym-mark'));
    top.append(brand,button('Home','ym-nav '+(screen==='home'?'current':''),()=>home()));
    for(const s of shows.slice(0,2)) top.append(button(s.name,'ym-nav '+(screen===s.key?'current':''),()=>details(s)));
    const auto=button('Autoplay','ym-auto',()=>send('ym:auto'));
    auto.setAttribute('aria-pressed',state.autoplay);
    auto.append(node('i'));
    top.append(auto,button('↩  Living Room','ym-exit',()=>send('ym:exit')));
    root.append(top);
  }
  function renderHero(r) {
    const s=byKey(r.show), detail=screen!=='home';
    selected=r;
    const content=root.querySelector('.ym-copy');
    const img=root.querySelector('.ym-art');
    if(!s.image)img.hidden=true;
    else if(img.getAttribute('src')!==s.image || img.hidden) {
      img.hidden=false;
      img.src=s.image;
    }
    const name=node('div','ym-title '+s.key,s.name);
    const chips=node('div','ym-meta');
    chips.append(node('b',null,r.score?'★ '+Number(r.score).toFixed(1):r.certificate),
                 node('span',null,r.year),node('span',null,duration(r)),node('span',null,s.genres.slice(0,2).join('  ·  ')));
    const title=node('div','ym-line',r.title);
    title.prepend(node('strong',null,code(r)));
    const text=node('div','ym-text',r.summary || s.summary);
    const controls=node('div','ym-row ym-actions');
    const start=button(playing(r)?'Resume':'Play','ym-play',()=>play(r));
    start.prepend(node('i'));
    controls.append(start);
    if(detail) {
      if(playing(r)) controls.append(button('Start over','ym-soft',()=>play(r,true)));
      controls.append(button('ⓘ   Details','ym-soft',()=>showInfo(r)));
    } else controls.append(button('Episodes','ym-soft',()=>details(s,r)));
    if(playing(r))controls.append(node('span','ym-left',Math.max(1,Math.ceil((r.seconds-progress(r).position)/60))+' min left'));
    content.replaceChildren(name,chips,title,text,controls);
  }
  function layout(r) {
    root.replaceChildren();
    info=null;
    root.className=screen==='home'?'ym-home':'ym-detail';
    header();
    const hero=node('div','ym-hero');
    hero.append(picture(byKey(r.show).image,'ym-art'),node('div','ym-copy'));
    root.append(hero);
    renderHero(r);
  }
  function showInfo(r) {
    lastFocus=document.activeElement;
    info=node('div','ym-overlay');
    const panel=node('div','ym-panel');
    const close=button('Back','ym-soft',hideInfo);
    panel.append(node('div','ym-meta',byKey(r.show).name+'   ·   '+code(r)+'   ·   '+duration(r)),
                 node('h2',null,r.title),node('p',null,r.summary),close);
    info.append(panel);
    root.append(info);
    focus(close);
  }
  function hideInfo() {
    if(info) {info.remove();info=null;focus(lastFocus);}
  }
  function mark(card,r) {
    const p=progress(r);
    if(p.done)card.append(node('span','ym-seen','✓'));
    else if(playing(r)) {
      const bar=node('progress');
      bar.max=r.seconds||1;
      bar.value=p.position;
      card.append(bar);
    }
  }
  function home(highlight) {
    screen='home';
    const r=highlight||latest()||(byKey('st')||shows[0]).episodes[0];
    layout(r);
    const shelf=node('div','ym-shelf');
    const rail=node('div','ym-row ym-shows');
    shelf.append(node('h2',null,latest()?'Continue watching & your series':'Your series'),rail);
    for(const s of shows){
      const next=recent(s), first=next||s.episodes[0];
      const card=button(null,'ym-show',()=>details(s,first));
      const counts=new Set(s.episodes.filter(x=>x.season).map(x=>x.season)).size;
      const extra=s.episodes.filter(x=>!x.season).length;
      const count=counts+(counts===1?' season':' seasons')+'   ·   '+(s.episodes.length-extra)+(s.key==='videos'?' videos':' episodes')+(extra?'   ·   '+extra+' extras':'');
      const copy=node('div','ym-card-copy');
      copy.append(node('b',null,s.name),node('div',null,next?(playing(next)?'Resume  ':'Up next  ')+code(next)+'   ·   '+next.title:count));
      card.append(picture(next?.image||s.image),copy);
      card.onfocus=()=>{card.scrollIntoView({block:'nearest',inline:'nearest'});renderHero(first);};
      card.onmouseenter=()=>{if(!document.activeElement.matches('.ym-actions button'))focus(card);};
      if(next)mark(card,next);
      rail.append(card);
    }
    root.append(shelf);
    footer('Select a series to browse seasons');
    focus(root.querySelector('.ym-play'));
  }
  function footer(hint) {
    const foot=node('div','ym-foot');
    foot.append(node('span',null,hint),node('span',null,'Episode guide & ratings   ·   TVmaze.com   ·   CC BY-SA'));
    root.append(foot);
  }
  function strip(rail) {
    const wrap=node('div','ym-strip');
    const left=node('span','ym-arrow before','‹'),right=node('span','ym-arrow after','›');
    const update=()=>{
      left.hidden=rail.scrollLeft<=2;
      right.hidden=rail.scrollLeft+rail.clientWidth>=rail.scrollWidth-2;
    };
    function step(sign) {
      const buttons=[...rail.children];
      if(!buttons.length)return;
      const gap=buttons[1]?.offsetLeft-buttons[0].offsetLeft||buttons[0].offsetWidth;
      const page=Math.round(rail.clientWidth/gap);
      const start=Math.round(rail.scrollLeft/gap);
      const target=sign>0?Math.min(buttons.length-1,start+2*page-1):Math.max(0,start-page);
      focus(buttons[target]);
    }
    left.onclick=()=>step(-1);right.onclick=()=>step(1);
    rail.onscroll=update;
    rail.onwheel=e=>{e.preventDefault();rail.scrollLeft+=e.deltaY||e.deltaX;};
    rail.refresh=update;
    wrap.append(left,rail,right);
    requestAnimationFrame(update);
    return wrap;
  }
  function episodes(season, preferred) {
    const rail=root.querySelector('.ym-episodes');
    rail.replaceChildren();
    rail.scrollLeft=0;
    const rows=series.episodes.filter(r=>r.season===season);
    root.querySelectorAll('.ym-season').forEach(el=>el.classList.toggle('current',+el.dataset.season===season));
    root.querySelector('.ym-total').textContent=rows.length+(season?' episodes':' extras');
    for(const r of rows) {
      const card=button(null,'ym-ep',()=>play(r));
      card.dataset.id=r.id;
      const thumb=node('div','ym-thumb');
      thumb.append(picture(r.image||series.image),node('span','ym-time',duration(r)));
      mark(thumb,r);
      card.append(thumb,node('div','ym-caption',r.ep+'. '+r.title));
      const update=()=>{if(selected!==r)renderHero(r);};
      card.addEventListener('focus',update);
      card.onmouseenter=()=>{if(!document.activeElement.matches('.ym-actions button'))focus(card);};
      card.title=r.title;
      rail.append(card);
    }
    rail.refresh();
    renderHero(preferred||rows[0]);
  }
  function details(s,r=recent(s)||s.episodes[0]) {
    series=s;
    screen=s.key;
    layout(r);
    const wrap=node('div','ym-library');
    const line=node('div','ym-season-line'), seasons=node('div','ym-row ym-scroll ym-seasons');
    line.append(strip(seasons),node('div','ym-total'));
    for(const n of new Set(s.episodes.map(x=>x.season))) {
      const choose=button(n?'Season '+n:'Extras','ym-season',()=>{
        if(selected.season!==n)episodes(n);
        focus(root.querySelector('.ym-ep[data-id="'+selected.id+'"]'));
      });
      choose.dataset.season=n;
      choose.addEventListener('focus',()=>{if(selected.season!==n)episodes(n);});
      seasons.append(choose);
    }
    wrap.append(line,strip(node('div','ym-row ym-scroll ym-episodes')));
    root.append(wrap);
    footer('← →  Browse     ·     ↑  Seasons     ·     Enter / ✕  Play     ·     Back  Home');
    episodes(r.season,r);
    focus(seasons.querySelector('.current'));
    focus(root.querySelector('.ym-ep[data-id="'+r.id+'"]'));
  }
  function control(key) {
    if(key==='back'){
      if(info)hideInfo();
      else if(screen==='home'||screen==='empty'||screen==='loading')send('ym:exit');
      else home(selected);
      return;
    }
    if(info) {if(key==='select')hideInfo(); return;}
    if(key==='play') {play(selected);return;}
    const active=document.activeElement;
    if(key==='select') {if(root.contains(active))active.click();return;}
    const row=active.closest('.ym-row');
    if(!row)return;
    if(key==='left'||key==='right'){
      const btn=[...row.querySelectorAll('button')];
      focus(btn[btn.indexOf(active)+(key==='right'?1:-1)]);
    } else if(key==='up'||key==='down'){
      const rows=[...root.querySelectorAll('.ym-row')];
      const next=rows[rows.indexOf(row)+(key==='down'?1:-1)];
      if(!next)return;
      focus(next.querySelector('.current')||next.querySelector('[data-id="'+selected?.id+'"]')||next.querySelector('button'));
    }
  }
  function loading(){
    document.body.classList.add('in-media');
    root.hidden=false;
    screen='loading';
    selected=null;
    root.replaceChildren(node('div','ym-empty','Opening Your Media…'));
  }
  function open(data,prefs){
    if(root.hidden)return;
    shows=data;state=prefs;
    if(shows.length) return home();
    screen='empty';
    root.replaceChildren();
    header();
    const box=node('div','ym-empty ym-row','No videos here yet. Choose a media folder in Customise.');
    const retry=button('Try again','ym-play',()=>send('media'));
    box.append(retry,button('Choose media folder','ym-soft',()=>send('room:library')));
    root.append(box);
    focus(retry);
  }
  function saved(prefs){
    state=prefs;
    root.querySelector('.ym-auto')?.setAttribute('aria-pressed',state.autoplay);
    notice('Autoplay '+(state.autoplay?'on':'off'));
  }
  function returned(id,prefs,message){
    state=prefs;
    const r=rowOf(id);
    if(!r)return;
    details(byKey(r.show),progress(r).done && r.next ? rowOf(r.next):r);
    notice(message);
  }
  function exit(){
    root.hidden=true;
    root.replaceChildren();
    selected=info=null;
    document.body.classList.remove('in-media');
    get('your-media').focus();
  }
  return {loading,open,saved,returned,exit,control};
})();

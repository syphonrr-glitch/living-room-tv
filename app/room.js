window.Room=(()=>{
 const drawer=get('drawer');
 let prefs={};
 const modal=get('room-modal'),list=get('choice-list'),value=get('sheet-value');
 let typing=null,previous=null,fromMedia=false,browserMode=null;
 function browser([service,options,mode,globalChoice]){
   typing=null;
   const welcome=mode==='welcome',launch=mode==='launch';
   const title=welcome?'Choose your browser':globalChoice?'Default browser':service+' browser';
   const help=globalChoice?'Change this later in Customise → App browsers.':'Choose a browser to remember for '+service+'.';
   begin(title,'files',help);
   browserMode=mode;
   drawer.classList.toggle('browser-launch',mode!=='settings');
   get('dismiss').hidden=welcome && options.some(row=>row[2]);
   get('dismiss').textContent=welcome?'Continue offline':'Cancel';
   value.textContent=globalChoice?'Streaming apps will open in a new window using this browser.':
      launch?'Open '+service+' in a new window':'Change which browser opens '+service;
   for(const [id,name,available,selected] of options){
     const button=choice('',()=>send('room:use-browser:'+id));
     button.dataset.engine=id;
     button.disabled=!available;
     const label=document.createElement('strong'),state=document.createElement('span');
     label.textContent=name;
     state.textContent=!available?'Not installed':selected?'Selected':launch?'Open':'Choose';
     button.append(label,state);
     if(selected && available)button.className='current-browser';
   }
   if(!globalChoice && !launch)choice('Use default browser',()=>send('room:use-browser:ask'));
   if(!options.some(row=>row[2]))get('sheet-hint').textContent='Install one of these browsers, then try again.';
   list.scrollTop=0;
   (list.querySelector('.current-browser')||list.querySelector('button:enabled')||get('dismiss')).focus();
 }
 function browserDone(){
   const launched=browserMode!=='settings';
   drawer.classList.remove('browser-launch');
   get('dismiss').hidden=false;get('dismiss').textContent='Cancel';
   browserMode=null;modal.hidden=true;
   if(launched)drawer.hidden=true;
   previous?.focus();
 }
 function close(){
   if(browserMode==='welcome' && get('dismiss').hidden)return;
   if(browserMode){send('room:cancel-browser');browserDone();}
   modal.hidden=true;typing=null;drawer.hidden=true;
   if(fromMedia){fromMedia=false;previous?.focus();}
   else get('custom').focus();
 }
 function dismiss(){
   if(browserMode==='welcome' && get('dismiss').hidden)return;
   if(browserMode){send('room:cancel-browser');browserDone();return;}
   if(fromMedia)return close();
   typing=null;modal.hidden=true;previous?.focus();
 }
 get('dismiss').onclick=dismiss;
 function begin(title,mode,hint){
   if(modal.hidden)previous=document.activeElement;
   fromMedia=!get('media').hidden;
   drawer.hidden=false;modal.hidden=false;
   list.className=mode;list.replaceChildren();
   get('sheet-title').textContent=title;
   get('sheet-hint').textContent=hint;
 }
 function choice(text,fn,container=list){
   const b=document.createElement('button');
   b.textContent=text;b.onclick=fn;
   container.append(b);return b;
 }
 function picker([title,path,entries]){
   typing=null;
   begin(title,'files','Use ↑ ↓ to move   ·   OK to choose   ·   Back to cancel');
   value.textContent=path;
   entries.forEach(([label,detail],i)=>{
     const b=choice('',()=>send('room:pick:'+i));
     const name=document.createElement('strong'),tag=document.createElement('span');
     name.textContent=label;tag.textContent=detail;b.append(name,tag);
   });
   list.scrollTop=0;
   (list.querySelector('button')||get('dismiss')).focus();
 }
 function saved(key){
   const reload=fromMedia && key==='library';
   dismiss();
   if(reload)send('media');
 }
 function typeText(text){
   typing.text=Array.from(text).slice(0,typing.limit).join('');
   value.textContent=typing.text||' ';
   get('sheet-hint').textContent='OK to type   ·   Back to cancel      '+Array.from(typing.text).length+' / '+typing.limit;
 }
 function erase(){typeText(Array.from(typing.text).slice(0,-1).join(''));}
 function keyboard(title,initial,limit,submit){
   begin(title,'keys','');
   typing={text:initial,limit,submit,upper:false,symbols:false};
   typeText(initial);
   drawKeys(1,0);
 }
 function drawKeys(y,x){
   list.replaceChildren();
   const rows=typing.symbols?['1234567890','@#$%&*_+=-',':;!?/()[]~','.,<>^{}|\'"']:['1234567890','qwertyuiop','asdfghjkl\'','zxcvbnm,.-'];
   for(const row of rows){
     const strip=document.createElement('div');list.append(strip);
     for(const c of row){
       const ch=typing.upper?c.toUpperCase():c;
       choice(ch,()=>typeText(typing.text+ch),strip);
     }
   }
   const tools=document.createElement('div');list.append(tools);
   choice(typing.upper?'Lower':'Shift',()=>{typing.upper=!typing.upper;drawKeys(4,0)},tools);
   choice(typing.symbols?'ABC':'#+=',()=>{typing.symbols=!typing.symbols;drawKeys(4,1)},tools);
   choice('Space',()=>typeText(typing.text+' '),tools);
   choice('Delete',erase,tools);
   choice('Clear',()=>typeText(''),tools);
   choice('Save',()=>typing.submit(typing.text),tools).className='save';
   list.children[y].children[x].focus();
 }
 drawer.addEventListener('keydown',e=>{
   if(modal.hidden){
     if(e.key==='Tab'){e.preventDefault();control(e.shiftKey?'up':'down');}
     return;
   }
   if(e.key==='Tab'){e.preventDefault();e.stopImmediatePropagation();modalMove(e.shiftKey?'left':'right');return;}
   if(!typing||e.ctrlKey||e.altKey||e.metaKey)return;
   if(e.key==='Backspace')erase();
   else if(e.key==='Delete')typeText('');
   else if(e.key.length===1)typeText(typing.text+e.key);
   else return;
   e.preventDefault();e.stopImmediatePropagation();
 },true);
 function modalMove(key){
   if(key==='home')return close();
   if(key==='back')return dismiss();
   const now=document.activeElement;
   if(key==='select')return modal.contains(now)&&now.click();
   if(!['up','down','left','right'].includes(key))return;
   const sign=['down','right'].includes(key)?1:-1;
   let next;
   if(!typing){
     const options=[get('dismiss'),...list.querySelectorAll('button:enabled')].filter(b=>!b.hidden);
     next=options[options.indexOf(now)+sign];
   }else if(now===get('dismiss'))next=list.querySelector('button');
   else if(list.contains(now)){
     const row=now.parentElement, col=[...row.children].indexOf(now);
     if(['left','right'].includes(key))next=row.children[(col+sign+row.children.length)%row.children.length];
     else{
       const target=list.children[[...list.children].indexOf(row)+sign];
       if(target)next=target.children[Math.floor((col+.5)*target.children.length/row.children.length)];
       else if(sign<0)next=get('dismiss');
     }
   }else next=get('dismiss');
   if(next){next.focus({preventScroll:true});next.scrollIntoView({block:'nearest'});}
 }
 function open(){drawer.hidden=false;get('close-room').focus();drawer.querySelector('aside').scrollTop=0;}
 get('custom').onclick=open;
 get('close-room').onclick=close;
 drawer.onclick=e=>{
   if(modal.contains(e.target)){if(e.target===modal)dismiss();return;}
   if(e.target===drawer)return close();
   const b=e.target.closest('button');
   if(!b)return;
   if(b.dataset.room)b.focus({preventScroll:true});
   const {room,theme,accent,toggle}=b.dataset;
   if(room==='rename')keyboard('Edit room name',prefs.name,30,text=>send('room:name:'+text));
   else if(room)send('room:'+room);
   else if(theme)send('room:theme:'+theme);
   else if(accent)send('room:accent:'+accent);
   else if(toggle)send('room:toggle:'+toggle);
 };
 function render(options){
   prefs=options;
   document.body.dataset.accent=prefs.accent;
   document.querySelector('.hero').className='hero '+prefs.theme;
   document.body.classList.toggle('short',!!prefs.compact);
   document.querySelector('time').hidden=!prefs.clock;
   document.querySelector('.divider').hidden=!prefs.clock;
   get('recent').closest('section').hidden=!prefs.shelf;
   get('room-name').textContent=get('name-value').textContent=prefs.name;
   get('folder').textContent=prefs.library;
   get('remote-toggle').textContent=prefs.remote?'Stop':'Start';
   get('pair').hidden=!prefs.remote;
   get('pair').textContent=prefs.remote||'';
   get('cec-status').textContent=prefs.cec?'On':'Off';
   get('card-value').textContent=prefs.capture;
   for(const row of drawer.querySelectorAll('[data-browser]')){
     row.lastElementChild.textContent=prefs.browsers?.[row.dataset.browser]||'Use default';
   }
   const image=get('wallpaper');
   image.hidden=prefs.theme!=='custom'||!prefs.image;
   if(prefs.image)image.src=prefs.image;
   for(const btn of drawer.querySelectorAll('[data-theme],[data-accent]')){
     btn.setAttribute('aria-pressed',String(btn.dataset.theme===prefs.theme||btn.dataset.accent===prefs.accent));
   }
   for(const b of drawer.querySelectorAll('[data-toggle]')){
     b.lastElementChild.textContent=prefs[b.dataset.toggle]?'On':'Off';
   }
   get('scan-value').textContent=prefs.scanning?'Scanning…':'Start';
 }
 function control(key){
   if(!modal.hidden)return modalMove(key);
   if(['home','back'].includes(key))return close();
   const buttons=[...drawer.querySelectorAll('aside button')];
   const pos=buttons.indexOf(document.activeElement);
   if(key==='select'){if(pos>=0)buttons[pos].click();return;}
   if(!['up','down','left','right'].includes(key))return;
   const sign=['down','right'].includes(key)?1:-1;
   const current=buttons[pos];
   let target=pos+sign;
   if(current && ['up','down'].includes(key)){
     while(buttons[target]&&buttons[target].offsetTop===current.offsetTop)target+=sign;
   }
   if(buttons[target]){
     buttons[target].focus({preventScroll:true});
     buttons[target].scrollIntoView({block:'nearest'});
   }
 }
 function diagnose(data){
   const d=get('diagnostics');d.hidden=false;
   d.textContent=Object.entries(data).map(([k,v])=>k+'   '+v).join('\n');
   d.scrollIntoView({block:'nearest'});
 }
 function note(msg){if(!modal.hidden){get('sheet-hint').textContent=msg;return;}const d=get('room-note');d.textContent=msg;d.scrollIntoView({block:'nearest'});}
 return {control,render,open,close,note,diagnose,picker,saved,keyboard,browser,browserDone};
})();

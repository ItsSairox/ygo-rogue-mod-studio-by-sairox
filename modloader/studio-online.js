// Mod Studio 0.7: the game's online side on the Studio's own servers (never Thronior's). The launcher serves this file
// only when <game folder>/mods/.launcher/online.json names the three servers; without it the game stays offline.
//  - usernames: asked once before the first room call, sent with every room call (studioUser), changeable in "Online"
//  - the names of the players in one's room, shown at the top in the lobby and the duel
//  - announcements from the admin panel (text, Core Mod picture/GIF, Core Mod sound) with a volume and a mute switch
//  - the duel log: asked once, never pre-ticked; only with consent, never with custom cards (ids from 100,000,000)
const CONFIG=/*STUDIO_ONLINE_CONFIG*/{servers:{rooms:'',replays:'',stats:''},studio:'',game:''};
const ROOMS=CONFIG.servers.rooms.replace(/\/$/,''),REPLAYS=CONFIG.servers.replays.replace(/\/$/,'');
const KEYS={user:'studio-online-user',consent:'studio-duel-log-consent',volume:'studio-announce-volume',mute:'studio-announce-mute',sent:'studio-duel-log-sent'};
const store={
 get(key,fallback=null){try{const v=localStorage.getItem(key);return v===null?fallback:JSON.parse(v)}catch{return fallback}},
 set(key,value){try{localStorage.setItem(key,JSON.stringify(value))}catch{}},
};
const nativeFetch=globalThis.fetch.bind(globalThis);
const post=(path,body)=>nativeFetch(ROOMS+path,{method:'POST',headers:{'Content-Type':'text/plain'},body:JSON.stringify(body),signal:AbortSignal.timeout(10000)}).then(async r=>({status:r.status,data:await r.json().catch(()=>({}))}));

// ---------- small dialogs (own DOM, plain text only) ----------
function el(tag,props={},...children){const e=document.createElement(tag);for(const [k,v] of Object.entries(props)){if(k==='style')e.style.cssText=v;else if(k.startsWith('on'))e.addEventListener(k.slice(2),v);else if(k in e)e[k]=v;else e.setAttribute(k,v)}for(const c of children)if(c!==null&&c!==undefined)e.append(c);return e}
const STYLE=`
.studio-online-layer{position:fixed;inset:0;z-index:100000;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center;font:15px/1.4 system-ui,sans-serif}
.studio-online-box{background:#1d2230;color:#eef;border:1px solid #556;border-radius:10px;padding:18px 20px;max-width:440px;width:calc(100% - 40px);box-shadow:0 8px 30px #000}
.studio-online-box h2{margin:0 0 8px;font-size:18px}.studio-online-box p{margin:6px 0}
.studio-online-box input[type=text]{width:100%;box-sizing:border-box;padding:8px;font-size:16px;border-radius:6px;border:1px solid #667;background:#0f1320;color:#fff}
.studio-online-box .row{display:flex;gap:8px;justify-content:flex-end;margin-top:12px;flex-wrap:wrap}
.studio-online-box button{padding:8px 14px;border-radius:6px;border:1px solid #778;background:#2c3550;color:#fff;font-size:15px;cursor:pointer}
.studio-online-box button.primary{background:#3d6fd8;border-color:#5b8af0}
.studio-online-box .hint{font-size:13px;color:#aab;min-height:18px}.studio-online-box .error{color:#ff9b9b}
.studio-online-box label{display:flex;gap:8px;align-items:center;margin:8px 0}
.studio-online-names{position:fixed;top:4px;left:50%;transform:translateX(-50%);z-index:99990;background:rgba(10,14,26,.78);color:#fff;border-radius:12px;padding:2px 12px;font:13px system-ui,sans-serif;pointer-events:none;white-space:nowrap}
.studio-online-button{position:fixed;left:6px;bottom:6px;z-index:99990;font:12px system-ui,sans-serif;padding:3px 8px;border-radius:8px;border:1px solid #556;background:rgba(20,26,40,.8);color:#dde;cursor:pointer;opacity:.75}
.studio-announce{position:fixed;top:12%;left:50%;transform:translateX(-50%);z-index:99995;max-width:min(560px,92vw);background:rgba(12,16,30,.92);color:#fff;border:2px solid #d9b44a;border-radius:12px;padding:12px 16px;text-align:center;font:17px/1.4 system-ui,sans-serif;box-shadow:0 6px 30px #000;transition:opacity .4s}
.studio-announce img{display:block;max-width:100%;max-height:40vh;margin:0 auto 8px;border-radius:6px}
.studio-announce.leaving{opacity:0}
.studio-maintenance{position:fixed;left:50%;bottom:6px;transform:translateX(-50%);z-index:99991;max-width:min(620px,92vw);background:rgba(120,70,0,.92);color:#fff;border:1px solid #f0b44a;border-radius:10px;padding:5px 14px;font:14px/1.35 system-ui,sans-serif;text-align:center;pointer-events:none}`;
function ensureStyle(){if(document.getElementById('studio-online-style'))return;document.head.append(el('style',{id:'studio-online-style',textContent:STYLE}))}
function modal(build){ensureStyle();const box=el('div',{className:'studio-online-box',role:'dialog'}),layer=el('div',{className:'studio-online-layer'},box);document.body.append(layer);const close=()=>layer.remove();build(box,close);return close}

// ---------- usernames ----------
export const user=()=>{const u=store.get(KEYS.user);return u&&/^[a-f0-9]{32}$/.test(u.id||'')&&/^[a-f0-9]{64}$/.test(u.token||'')?u:null};
let asking=null;
export function askName({rename=false}={}){
 if(asking)return asking;
 asking=new Promise((resolve,reject)=>{
  const me=user();
  modal((box,close)=>{
   const input=el('input',{type:'text',maxLength:20,value:rename&&me?me.name:'',placeholder:'Username',autocomplete:'off'}),hint=el('p',{className:'hint'});
   const done=(fn,v)=>{close();asking=null;fn(v)};
   let timer;input.addEventListener('input',()=>{clearTimeout(timer);hint.className='hint';hint.textContent='';timer=setTimeout(async()=>{const name=input.value.trim();if(name.length<3)return;try{const {data}=await post('/studio/name/check',{name});if(input.value.trim()!==name)return;hint.textContent=data.free?'✓ This name is free.':(data.error||'This name is taken.');hint.className=data.free?'hint':'hint error'}catch{}},350)});
   const save=async()=>{
    const name=input.value.trim();hint.className='hint';hint.textContent='…';
    try{const {status,data}=await post('/studio/name/claim',rename&&me?{name,id:me.id,token:me.token}:{name});
     if(status!==200){hint.className='hint error';hint.textContent=data.error||'That did not work. Please try another name.';return}
     store.set(KEYS.user,{id:data.id,token:data.token||me?.token,name:data.name});done(resolve,user());
    }catch{hint.className='hint error';hint.textContent='The online server is not reachable right now.'}
   };
   input.addEventListener('keydown',e=>{if(e.key==='Enter')save()});
   box.append(el('h2',{textContent:rename?'Change your username':'Choose your username'}),
    el('p',{textContent:'Other players see it in the lobby and in duels. It must be unique: 3-20 letters, digits, spaces, _ . -'}),
    input,hint,el('div',{className:'row'},el('button',{textContent:'Cancel',onclick:()=>done(rename?resolve:reject,rename?me:Error('Online play needs a username.'))}),el('button',{className:'primary',textContent:'Save',onclick:save})));
   setTimeout(()=>input.focus(),50);
  });
 });
 return asking;
}

// ---------- room calls carry the username; the room's names are shown at the top ----------
const ROOM_CALLS={'/v2/create':['tag','in'],'/v2/join':['tag','in'],'/v2/leave':['tag','out'],'/v2/draft/host':['draft','in'],'/v2/draft/join':['draft','in'],'/v2/draft/leave':['draft','out'],'/v2/collector/host':['collector','in'],'/v2/collector/join':['collector','in'],'/v2/collector/leave':['collector','out']};
let room=null,namesTimer=null,namesBadge=null;
function roomCall(input,init){
 if(!ROOMS||!init||String(init.method||'GET').toUpperCase()!=='POST'||typeof init.body!=='string')return null;
 let url;try{url=new URL(typeof input==='string'||input instanceof URL?String(input):input.url,location.href)}catch{return null}
 if(url.origin!==new URL(ROOMS).origin)return null;
 const call=ROOM_CALLS[url.pathname];return call?{mode:call[0],op:call[1]}:null;
}
globalThis.fetch=async function(input,init){
 const call=roomCall(input,init);
 if(!call)return nativeFetch(input,init);
 let body;try{body=JSON.parse(init.body)}catch{return nativeFetch(input,init)}
 const me=user()||(call.op==='in'?await askName():null);
 if(me&&!body.studioUser)body.studioUser={id:me.id,token:me.token};
 const response=await nativeFetch(input,{...init,body:JSON.stringify(body)});
 if(call.op==='out'){showRoom(null);return response}
 if(response.status===403)refreshName();
 if(response.ok)response.clone().json().then(answer=>{const code=String(answer?.code||answer?.room?.code||body.code||'').toUpperCase();if(/^[A-Z0-9]{4,8}$/.test(code))showRoom({mode:call.mode,code})}).catch(()=>{});
 return response;
};
function showRoom(next){
 room=next;clearInterval(namesTimer);namesTimer=null;
 if(!room){namesBadge?.remove();namesBadge=null;return}
 const update=async()=>{
  const me=user();if(!me||!room)return;
  try{const {status,data}=await post('/studio/room/names',{mode:room.mode,code:room.code,user:{id:me.id,token:me.token}});
   if(status===403){showRoom(null);return}
   if(status!==200||!Array.isArray(data.players))return;
   ensureStyle();namesBadge??=document.body.appendChild(el('div',{className:'studio-online-names',role:'status'}));
   const mine=data.players.find(p=>p.me),others=data.players.filter(p=>!p.me).map(p=>p.name);
   namesBadge.textContent=`👤 ${mine?.name||me.name}`+(others.length?`  ·  ${others.join(', ')}`:'  ·  waiting for a partner');
  }catch{}
 };
 update();namesTimer=setInterval(update,15000);
}

// ---------- announcements (rooms server: {hub:'admin',action} or {t:'admin',action} with kind 'announce') ----------
export const announceVolume=()=>{const v=Number(store.get(KEYS.volume,0.8));return Number.isFinite(v)?Math.max(0,Math.min(1,v)):0.8};
export const announceMuted=()=>store.get(KEYS.mute,false)===true;
// Pictures and sounds come from the installed Core Mod (served by the launcher); web addresses are not loaded.
export function mediaURL(ref){const m=/^core:([A-Za-z0-9_][A-Za-z0-9_ .\/-]{0,200})$/.exec(String(ref||''));if(!m||m[1].includes('..'))return null;return '/__ygomod/core?path='+encodeURIComponent(m[1])}
let shown=null,shownTimer=null,playing=null;
export function showAnnouncement(a){
 if(!a||typeof a!=='object'||!globalThis.document?.body)return false;
 const text=typeof a.text==='string'?a.text.slice(0,280):'',image=mediaURL(a.image),audio=mediaURL(a.audio);
 if(!text&&!image&&!audio)return false;
 ensureStyle();clearTimeout(shownTimer);shown?.remove();
 const box=el('div',{className:'studio-announce',role:'status'});
 if(image)box.append(el('img',{src:image,alt:''}));
 if(text)box.append(el('div',{textContent:text}));
 if(image||text){document.body.append(box);shown=box}
 if(audio&&!announceMuted()){try{playing?.pause();playing=new Audio(audio);playing.volume=Math.max(0,Math.min(1,(Number(a.volume??1)||0)*announceVolume()));playing.play().catch(()=>{})}catch{}}
 const seconds=Math.max(1,Math.min(30,Number(a.seconds)||6));
 shownTimer=setTimeout(()=>{box.classList.add('leaving');setTimeout(()=>{box.remove();if(shown===box)shown=null},450)},seconds*1000);
 return true;
}
// An admin's kick (rooms server: {kind:'kick', user:<studio id>, message}): only the named player leaves. The message
// shows, then the game reloads to the title (the server keeps that player out of the room for a while).
export function kicked(a,me=user()){return !!(a&&a.kind==='kick'&&me&&a.user===me.id)}
let leaving=false;
globalThis.studioHubMessage=data=>{
 if(typeof data!=='string'||!(data.includes('announce')||data.includes('kick')))return;
 try{const m=JSON.parse(data),a=m?.action;if(m?.hub!=='admin'&&m?.t!=='admin')return;
  if(a?.kind==='announce')showAnnouncement(a);
  if(kicked(a)&&!leaving){leaving=true;showAnnouncement({text:typeof a.message==='string'&&a.message?a.message:'An admin removed you from the room.',seconds:8});setTimeout(()=>location.reload(),5000)}
 }catch{}
};
// An admin may rename a username (unsuitable names): the device asks the server for its current name.
export async function refreshName(){
 const me=user();if(!me||!ROOMS)return me;
 try{const {status,data}=await post('/studio/name/me',{id:me.id,token:me.token});if(status===200&&typeof data?.name==='string'&&data.name!==me.name)store.set(KEYS.user,{...me,name:data.name})}catch{}
 return user();
}

// ---------- maintenance (rooms server /studio/status; the admin panel switches it) ----------
// While it is on, no new rooms open (the server refuses them with the same message) and a bar at the bottom says why.
let maintenanceBar=null;
export async function checkMaintenance(){
 try{
  const r=await nativeFetch(ROOMS+'/studio/status',{cache:'no-store',signal:AbortSignal.timeout(10000)});if(!r.ok)return null;
  const m=(await r.json())?.maintenance||{};
  if(m.on){ensureStyle();maintenanceBar??=document.body.appendChild(el('div',{className:'studio-maintenance',role:'status'}));maintenanceBar.textContent='🔧 '+String(m.message||'Server maintenance.').slice(0,200)}
  else{maintenanceBar?.remove();maintenanceBar=null}
  return !!m.on;
 }catch{return null}
}

// ---------- duel log (replays server /v1/duel-logs) ----------
export const consent=()=>store.get(KEYS.consent,null);  // 'yes', 'no' or null (not asked yet)
export function askConsent(){
 return new Promise(resolve=>modal((box,close)=>{
  const answer=v=>{store.set(KEYS.consent,v);close();resolve(v)};
  box.append(el('h2',{textContent:'Help improve the CPU?'}),
   el('p',{textContent:'May the game send your finished duels to the Mod Studio server? A duel log holds the duel replay (decks and moves), the result, the mode, your mods and their versions, and the day.'}),
   el('p',{textContent:'No IP address, no device ID and no username are stored. Duels with custom cards are never sent. The logs help to improve the CPU and mod matching.'}),
   el('p',{className:'hint',textContent:'You can change this at any time under "Online" (bottom left).'}),
   el('div',{className:'row'},el('button',{textContent:'No, thanks',onclick:()=>answer('no')}),el('button',{className:'primary',textContent:'Yes, send duel logs',onclick:()=>answer('yes')})));
 }));
}
export function customCards(start){
 const ids=[];for(const k of [0,1,6,7])if(Array.isArray(start?.[k]))ids.push(...start[k]);
 for(const team of Array.isArray(start?.[10])?start[10]:[])for(const d of Array.isArray(team)?team:[])ids.push(...(d?.main||[]),...(d?.extra||[]));
 return ids.some(c=>Number(c)>=100000000);
}
export function duelMeta(engine,record,{room,mods}){
 const f=engine?.finished,start=record.start||[];
 return {game:CONFIG.game,studio:CONFIG.studio,room,mods,
  mode:Array.isArray(start[10])&&start[10].length?'tag':record.players==='pvp'?'other':'campaign',
  result:!record.ended||!f?'unfinished':f.player===0?'win':f.player===1?'loss':'draw',opponent:null,turns:Number.isInteger(engine?.turn)?engine.turn:0};
}
const base64=bytes=>{let s='';for(let i=0;i<bytes.length;i+=0x8000)s+=String.fromCharCode(...bytes.subarray(i,i+0x8000));return btoa(s)};
export async function sendDuelLog(engine){
 const record=engine?.replayRecord;
 if(!REPLAYS||consent()!=='yes'||!record?.ended||record.noStore||engine.studioLogSent)return 'skipped';
 engine.studioLogSent=true;
 if(customCards(record.start))return 'custom';
 const [{packReplay,hash,stringify},loader,{replayVersion}]=await Promise.all([import('./replays.js'),import('./mod-loader.js'),import('./replay-version.js')]);
 const id=await hash(new TextEncoder().encode(stringify(record.start)));const sent=store.get(KEYS.sent,[]);if(sent.includes(id))return 'duplicate';
 const {meta,...body}=record;
 const log=base64(await packReplay(body));
 const info=loader.modsInfo();
 const payload={consent:true,log,meta:duelMeta(engine,record,{room:loader.roomVersion(replayVersion),mods:info.active?info.mods.map(m=>({id:String(m.id),version:String(m.version||'')})):[]})};
 const r=await nativeFetch(REPLAYS+'/v1/duel-logs',{method:'POST',headers:{'Content-Type':'text/plain'},body:JSON.stringify(payload),signal:AbortSignal.timeout(30000)});
 if(r.ok||r.status===422||r.status===413){store.set(KEYS.sent,[...sent,id].slice(-200));return r.ok?'sent':'refused'}
 engine.studioLogSent=false;return 'later';
}
globalThis.studioDuelLog=engine=>{sendDuelLog(engine).catch(e=>console.warn('Duel log:',e?.message||e))};

// ---------- "Online" button: username, duel log, announcements ----------
function openSettings(){
 modal((box,close)=>{
  const me=user();
  const consentBox=el('input',{type:'checkbox',checked:consent()==='yes',onchange:e=>store.set(KEYS.consent,e.target.checked?'yes':'no')});
  const mute=el('input',{type:'checkbox',checked:announceMuted(),onchange:e=>store.set(KEYS.mute,e.target.checked)});
  const volume=el('input',{type:'range',min:0,max:100,value:Math.round(announceVolume()*100),oninput:e=>store.set(KEYS.volume,Number(e.target.value)/100)});
  const nameLine=el('p',{textContent:'Username: '+(me?.name||'(none yet)')});
  box.append(el('h2',{textContent:'Online'}),nameLine,
   el('div',{className:'row',style:'justify-content:flex-start'},el('button',{textContent:me?'Change username':'Choose username',onclick:async()=>{close();await askName({rename:!!me}).catch(()=>{});openSettings()}})),
   el('label',{},consentBox,el('span',{textContent:'Send my finished duels as anonymous duel logs (no custom cards)'})),
   el('label',{},el('span',{textContent:'Announcement volume'}),volume),
   el('label',{},mute,el('span',{textContent:'Mute announcement sounds'})),
   el('div',{className:'row'},el('button',{className:'primary',textContent:'Close',onclick:close})));
 });
}
function otherDialogOpen(){
 if(document.querySelector('.studio-online-layer'))return true;
 if([...document.querySelectorAll('dialog')].some(d=>d.open))return true;
 return [...document.querySelectorAll('[role=dialog],[aria-modal=true]')].some(e=>!e.closest('.studio-online-layer')&&e.getClientRects().length>0);
}
function start(){
 if(!ROOMS||!globalThis.document?.body)return;
 ensureStyle();
 checkMaintenance();setInterval(checkMaintenance,120000);refreshName();
 document.body.append(el('button',{className:'studio-online-button',textContent:'Online',title:'Online settings (Mod Studio)',onclick:openSettings}));
 // The duel-log question waits until no other dialog of the game is open (e.g. "Start with mods?"), so two
 // dialogs never cover each other.
 if(consent()===null){let quiet=0;const wait=setInterval(()=>{if(consent()!==null){clearInterval(wait);return}quiet=otherDialogOpen()?0:quiet+1;if(quiet>=3){clearInterval(wait);askConsent()}},1000)}
}
globalThis.studioOnline={checkMaintenance,refreshName,kicked,user,askName,showAnnouncement,consent,askConsent,sendDuelLog,openSettings,config:CONFIG};
if(globalThis.document){if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start()}

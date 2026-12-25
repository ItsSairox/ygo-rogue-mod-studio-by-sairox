// Mod Studio 0.7: the game's online side on the Studio's own servers (never Thronior's). The launcher serves this file
// only when <game folder>/mods/.launcher/online.json names the three servers; without it the game stays offline.
//  - usernames: chosen once when the save is made (first start; Studio 0.7.4, Andi: "der name beim spielstand anlegen
//    gegeben werden muss und nicht mehr geändert werden darf"), sent with every room call (studioUser). Only an admin
//    can rename (admin panel); the device picks up the new name from the server.
//  - the Daily leaderboards: the best result of the Vagabund's Daily, Era Daily and Tag Daily (studioRunUpdate), shown
//    with the longest streaks and the server status in the main menu's info panel (studio-stats.js)
//  - the names of the players in one's room, shown at the top in the lobby and the duel
//  - announcements from the admin panel (text, Core Mod picture/GIF, Core Mod sound) with a volume and a mute switch
//  - the duel log: asked once, never pre-ticked; only with consent, never with custom cards (ids from 100,000,000)
const CONFIG=/*STUDIO_ONLINE_CONFIG*/{servers:{rooms:'',replays:'',stats:''},studio:'',game:''};
const ROOMS=CONFIG.servers.rooms.replace(/\/$/,''),REPLAYS=CONFIG.servers.replays.replace(/\/$/,'');
const KEYS={daily:'studio-daily-sent',user:'studio-online-user',consent:'studio-duel-log-consent',volume:'studio-announce-volume',mute:'studio-announce-mute',sent:'studio-duel-log-sent'};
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
// The name is fixed once chosen; required: no Cancel (only "Later" while the server cannot be reached).
export function askName({required=false}={}){
 if(asking)return asking;
 if(user())return Promise.resolve(user());
 asking=new Promise((resolve,reject)=>{
  modal((box,close)=>{
   const input=el('input',{type:'text',maxLength:20,value:'',placeholder:'Username',autocomplete:'off'}),hint=el('p',{className:'hint'});
   const later=el('button',{textContent:'Later',hidden:true,onclick:()=>done(reject,Error('No username yet.'))});
   const done=(fn,v)=>{close();asking=null;fn(v)};
   let timer;input.addEventListener('input',()=>{clearTimeout(timer);hint.className='hint';hint.textContent='';timer=setTimeout(async()=>{const name=input.value.trim();if(name.length<3)return;try{const {data}=await post('/studio/name/check',{name});if(input.value.trim()!==name)return;hint.textContent=data.free?'✓ This name is free.':(data.error||'This name is taken.');hint.className=data.free?'hint':'hint error'}catch{}},350)});
   let sure='';
   const save=async()=>{
    const name=input.value.trim();hint.className='hint';hint.textContent='…';
    if(!sure){sure=name;hint.className='hint';hint.textContent=`"${name}" cannot be changed later. Press Save again to keep it.`;return}
    if(sure!==name){sure='';return save()}
    try{const {status,data}=await post('/studio/name/claim',{name});
     if(status!==200){sure='';hint.className='hint error';hint.textContent=data.error||'That did not work. Please try another name.';return}
     store.set(KEYS.user,{id:data.id,token:data.token,name:data.name});done(resolve,user());
    }catch{sure='';hint.className='hint error';hint.textContent='The online server is not reachable right now. You can choose your name at the next start.';later.hidden=false}
   };
   input.addEventListener('keydown',e=>{if(e.key==='Enter')save()});
   box.append(el('h2',{textContent:'Choose your username'}),
    el('p',{textContent:'Other players see it in the lobby, in duels and on the Daily leaderboards (your best Daily result and your streak). It must be unique: 3-20 letters, digits, spaces, _ . -'}),
    el('p',{className:'hint',textContent:'You choose it once: it cannot be changed later.'}),
    input,hint,el('div',{className:'row'},required?later:el('button',{textContent:'Cancel',onclick:()=>done(reject,Error('Online play needs a username.'))}),el('button',{className:'primary',textContent:'Save',onclick:save})));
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

// An admin may rename a username: the device takes the name the server knows (the board answer carries it too).
export function keepName(name){const me=user();if(me&&typeof name==='string'&&name&&name!==me.name)store.set(KEYS.user,{...me,name})}
export async function refreshName(){
 const me=user();if(!me||!ROOMS)return me;
 try{const {status,data}=await post('/studio/name/me',{id:me.id,token:me.token});if(status===200)keepName(data?.name)}catch{}
 return user();
}

// ---------- Daily leaderboards (rooms server /studio/daily/submit, /studio/board) ----------
// The Vagabund's Daily (Era Mode) marks its run: run.vagabund {kind:'daily', date, journey, tag, seat, team}.
// Board: 'daily' (normal Daily), 'era' (Era Journey Daily), 'tag' (both Tag seats play the Daily; the host sends it).
export function dailyBoard(run){
 const v=run?.vagabund;
 if(!v||v.kind!=='daily'||!/^\d{4}-\d{2}-\d{2}$/.test(v.date||''))return null;
 if(v.tag)return v.team&&v.seat===0?'tag':null;
 return v.journey?'era':'daily';
}
// Duels won in the run (every loop counts); done: the run was completed (or went on to Endless).
export function dailyResult(run,length){
 const per=Math.max(1,Number(length?.(run))||9),loop=Math.max(0,Number(run?.loop)||0),round=Math.max(0,Number(run?.round)||0);
 return {wins:Math.min(999,loop*per+round),done:run?.stage==='complete'||loop>0};
}
let dailyQueue=Promise.resolve();
export function submitDaily(run,length,{send=post,me=user(),code=room?.mode==='tag'?room.code:null}={}){
 const board=dailyBoard(run);if(!board||!me||!ROOMS&&send===post)return null;
 if(board==='tag'&&!code)return null;
 const {wins,done}=dailyResult(run,length),date=run.vagabund.date,key=`${board}:${date}`,last=store.get(KEYS.daily,{})[key];
 if(last&&(last.wins>wins||last.wins===wins&&(last.done||!done)))return null;
 const job=dailyQueue.then(async()=>{
  const {status}=await send('/studio/daily/submit',{user:{id:me.id,token:me.token},board,date,wins,done,...(board==='tag'?{code}:{})});
  // Sent (or refused for good, e.g. a day that is over): not again. Entries of other months are dropped.
  if(status===200||status===400){const all=store.get(KEYS.daily,{});all[key]={wins,done};for(const k of Object.keys(all))if(k.split(':')[1].slice(0,7)!==date.slice(0,7)&&k!==key)delete all[k];store.set(KEYS.daily,all)}
  globalThis.studioStats?.refresh?.();
  return status;
 }).catch(()=>null);
 dailyQueue=job;return job;
}
globalThis.studioRunUpdate=(action,run,length)=>{if(run?.vagabund?.kind==='daily')submitDaily(run,length)};
export async function board(){
 const me=user();
 const {status,data}=await post('/studio/board',me?{user:{id:me.id,token:me.token}}:{});
 if(status!==200)throw Error(data?.error||'HTTP '+status);
 if(data?.me?.name)keepName(data.me.name);
 return data;
}
export async function setVisible(visible){const me=user();if(!me)return null;const {status,data}=await post('/studio/daily/visible',{user:{id:me.id,token:me.token},visible});return status===200?data.visible:null}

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
globalThis.studioHubMessage=data=>{
 if(typeof data!=='string'||!data.includes('announce'))return;
 try{const m=JSON.parse(data),a=m?.action;if((m?.hub==='admin'||m?.t==='admin')&&a?.kind==='announce')showAnnouncement(a)}catch{}
};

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
  const visible=el('input',{type:'checkbox',checked:true,disabled:!me,onchange:async e=>{const v=await setVisible(e.target.checked).catch(()=>null);if(v===null)e.target.checked=!e.target.checked;globalThis.studioStats?.refresh?.()}});
  if(me)board().then(b=>{visible.checked=b?.me?.visible!==false}).catch(()=>{});
  box.append(el('h2',{textContent:'Online'}),nameLine,
   me?el('p',{className:'hint',textContent:'Your username is fixed. Only an admin can change it.'}):el('div',{className:'row',style:'justify-content:flex-start'},el('button',{textContent:'Choose username',onclick:async()=>{close();await askName().catch(()=>{});openSettings()}})),
   el('label',{},visible,el('span',{textContent:'Show my name on the Daily leaderboards'})),
   el('label',{},consentBox,el('span',{textContent:'Send my finished duels as anonymous duel logs (no custom cards)'})),
   el('label',{},el('span',{textContent:'Announcement volume'}),volume),
   el('label',{},mute,el('span',{textContent:'Mute announcement sounds'})),
   el('div',{className:'row'},el('button',{className:'primary',textContent:'Close',onclick:close})));
 });
}
function otherDialogOpen(){
 if(document.querySelector('.studio-online-layer'))return true;
 if([...document.querySelectorAll('dialog')].some(d=>d.open))return true;
 // .loading: the game is still starting (its "Preload game?" question appears there later, a plain section that a
 // Studio dialog would cover) or loads a duel.
 return [...document.querySelectorAll('[role=dialog],[aria-modal=true],.loading')].some(e=>!e.closest('.studio-online-layer')&&e.getClientRects().length>0);
}
function whenQuiet(fn){let quiet=0;const wait=setInterval(()=>{quiet=otherDialogOpen()?0:quiet+1;if(quiet>=3){clearInterval(wait);fn()}},1000)}
function start(){
 if(!ROOMS||!globalThis.document?.body)return;
 ensureStyle();
 checkMaintenance();setInterval(checkMaintenance,120000);refreshName();
 import('./studio-stats.js').then(m=>m.mount()).catch(e=>console.warn('Stats panel:',e?.message||e));
 document.body.append(el('button',{className:'studio-online-button',textContent:'Online',title:'Online settings (Mod Studio)',onclick:openSettings}));
 // The duel-log question waits until no other dialog of the game is open (e.g. "Start with mods?"), so two
 // dialogs never cover each other.
 // The username comes first (made with the save, at the first start), then the duel-log question.
 const ask=async()=>{if(!user()&&await checkMaintenance()!==null)await askName({required:true}).catch(()=>{});globalThis.studioStats?.refresh?.();if(consent()===null)whenQuiet(askConsent)};
 if(!user()||consent()===null)whenQuiet(ask);
}
globalThis.studioOnline={checkMaintenance,refreshName,board,setVisible,submitDaily,user,askName,showAnnouncement,consent,askConsent,sendDuelLog,openSettings,config:CONFIG};
if(globalThis.document){if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start()}

// Studio 0.7.4: the info panel on the right of the main menu (Andi, 2026-12-17: "im hauptmenü auf der rechten seite
// des Menüs ... ein Stats feld ... mit der high score liste für die dailys (single und multiplayer) und evtl auch
// 'Longest Streak' ... und in dem infopanel können wir auch den serverstatus einbauen").
// Today's Daily leaderboards (Daily, Era Daily, Tag Daily), the longest streaks (Solo, Tag) and the server status, from
// the rooms server's /studio/board (studio-online.js board()). Only on the main page of the title screen
// (data-menu-page="main", set by the launcher). Wide windows: docked on the right, the menu cards stay centred and
// leave room for it. Narrower ones (e.g. 1280x800): a tab at the right edge that slides the panel out.
const WIDE=1560,REFRESH=60000;
const TABS=[['daily','Daily'],['era','Era'],['tag','Tag'],['streaks','Streaks']];
const STYLE=`
.studio-stats{position:absolute;right:max(12px,var(--safe-right,0px));top:50%;transform:translateY(-50%);z-index:30;width:var(--studio-stats-width);max-height:min(560px,calc(100dvh - 140px));display:flex;flex-direction:column;
 background:#0b1a28e6;border:1px solid #537e8bcc;border-radius:12px;box-shadow:0 10px 30px #000a;color:#f1ead6;font:13px/1.35 system-ui,sans-serif;transition:transform .25s ease,opacity .25s}
.title{--studio-stats-width:clamp(230px,17vw,270px)}
.studio-stats h3{margin:0;font-size:15px;letter-spacing:.04em;color:#ffd66b;display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.studio-stats h3 small{font-size:11px;font-weight:400;color:#b9c6cc;letter-spacing:0}
.studio-stats-head{padding:10px 12px 6px}
.studio-stats-tabs{display:flex;gap:4px;padding:0 10px 6px}
.studio-stats-tabs button{flex:1;min-height:0;padding:4px 0;font-size:12px;font-weight:600;border-radius:7px;border:1px solid #537e8b88;background:#122636;color:#d8e2e4;cursor:pointer}
.studio-stats-tabs button.on{background:#1d3b47;border-color:#ffd66b;color:#ffd66b}
.studio-stats-view{padding:2px 0 6px}.studio-stats-body{overflow:auto;padding:0 10px;flex:1 1 auto;min-height:60px}
.studio-stats ol{list-style:none;margin:0;padding:0}
.studio-stats li{display:grid;grid-template-columns:22px 1fr auto;gap:6px;align-items:center;padding:4px 4px;border-bottom:1px solid #ffffff12}
.studio-stats li b{color:#ffd66b;text-align:right}.studio-stats li.me{background:#ffd66b1f;border-radius:6px}
.studio-stats li .who{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.studio-stats li .score{white-space:nowrap;color:#e8f3f1}
.studio-stats .sub{margin:8px 0 4px;font-size:12px;color:#b9c6cc;text-transform:uppercase;letter-spacing:.06em}
.studio-stats .empty{color:#9fb0b6;padding:8px 4px}
.studio-stats-me{padding:6px 12px;font-size:12px;color:#d8e2e4;border-top:1px solid #ffffff18}
.studio-stats-status{display:flex;align-items:center;gap:7px;padding:8px 12px;border-top:1px solid #ffffff18;font-size:12px}
.studio-stats-status i{width:9px;height:9px;border-radius:50%;flex:none;background:#7d8b90}
.studio-stats-status.ok i{background:#3fd17a;box-shadow:0 0 8px #3fd17a}.studio-stats-status.maintenance i{background:#f0b44a;box-shadow:0 0 8px #f0b44a}.studio-stats-status.down i{background:#e25555}
.studio-stats-tab{display:none}
/* Docked (wide windows): the four menu cards leave room for the panel on both sides, so they stay centred. */
.title[data-menu-page="main"].studio-stats-docked .carousel.studio-flat .menu-card{--flat-height:min(var(--landscape-card-height,min(calc(56 * var(--menu-vh,1vh)),400px)),calc((100vw - 140px - 2 * var(--studio-stats-width) - 48px) / 4 / var(--menu-card-ratio,.685)),calc(100dvh - 300px))}
/* Drawer (narrower windows): a tab at the right edge; the panel slides out over the menu. */
.title.studio-stats-drawer .studio-stats{transform:translate(calc(100% + 24px),-50%);opacity:0;pointer-events:none}
.title.studio-stats-drawer.studio-stats-open .studio-stats{transform:translateY(-50%);opacity:1;pointer-events:auto}
.title.studio-stats-drawer .studio-stats-tab{display:flex;position:absolute;right:0;top:50%;transform:translateY(-50%);z-index:29;writing-mode:vertical-rl;align-items:center;gap:8px;padding:12px 6px;min-height:0;
 border-radius:10px 0 0 10px;border:1px solid #537e8bcc;border-right:0;background:#0b1a28e6;color:#ffd66b;font:600 13px system-ui,sans-serif;letter-spacing:.08em;cursor:pointer}
.title.studio-stats-drawer.studio-stats-open .studio-stats-tab{opacity:0;pointer-events:none}
.studio-stats-tab i{width:8px;height:8px;border-radius:50%;background:#7d8b90}.studio-stats-tab.ok i{background:#3fd17a}.studio-stats-tab.maintenance i{background:#f0b44a}.studio-stats-tab.down i{background:#e25555}
@media(orientation:portrait),(max-height:520px){.studio-stats,.studio-stats-tab{display:none!important}}`;

const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let data=null,error=null,tab='daily',view='ongoing',loading=null,timer=null,observer=null,open=false;
const online=()=>globalThis.studioOnline;

// Markup of the panel for a board answer (exported for the tests).
export function panelMarkup(d,{tab='daily',view='ongoing',error=null,now=Date.now()}={}){
 const me=d?.me,status=statusOf(d,error);
 const wins=r=>`${r.wins} ${r.wins===1?'win':'wins'}${r.done?' 👑':''}`;
 const row=(i,who,score,mine)=>`<li${mine?' class="me"':''}><b>${i+1}</b><span class="who" title="${esc(who)}">${esc(who)}</span><span class="score">${score}</span></li>`;
 const list=(rows,fmt,mine)=>rows?.length?`<ol>${rows.map((r,i)=>fmt(r,i,mine(r))).join('')}</ol>`:'<p class="empty">No results yet today. Play the Vagabund\'s Daily Run!</p>';
 let body;
 if(!d)body=`<p class="empty">${error?'The leaderboard cannot be loaded right now.':'Loading…'}</p>`;
 else if(tab==='streaks'){
  // Streak = days in a row with a won Daily (Andi). Ongoing: still running, by its length now; All time: the longest ever.
  const all=view==='alltime',src=all?d.streaks:d.ongoing||{};
  const streak=(r,i,m)=>row(i,r.name,all?`${r.best} ${r.best===1?'day':'days'}${r.current?` <small>(now ${r.current})</small>`:''}`:`${r.current} ${r.current===1?'day':'days'}`,m);
  const mine=r=>me&&r.name===me.name,none='<p class="empty">No streak yet.</p>';
  const part=(title,rows)=>`<p class="sub">${title}</p>${rows?.length?`<ol>${rows.map((r,i)=>streak(r,i,mine(r))).join('')}</ol>`:none}`;
  body=`<div class="studio-stats-tabs studio-stats-view">${[['ongoing','Ongoing'],['alltime','All time']].map(([k,l])=>`<button type="button" data-stats-view="${k}" class="${k===view?'on':''}" aria-pressed="${k===view}">${l}</button>`).join('')}</div>
   <p class="empty" style="padding:0 4px 4px">Days in a row with a won Daily.</p>${part('Solo',src.solo)}${part('Tag',src.tag)}`;
 }else{
  const rows=d.boards?.[tab]||[];
  body=list(rows,(r,i,m)=>row(i,r.names.join(' & '),wins(r),m),r=>me&&r.names.includes(me.name));
 }
 const mine=me&&(tab==='streaks'?me.streaks?.solo||me.streaks?.tag:me.boards?.[tab]);
 const meLine=!me?'':tab==='streaks'
  ?`You: Solo ${me.streaks?.solo?.current||0} (best ${me.streaks?.solo?.best||0}) · Tag ${me.streaks?.tag?.current||0} (best ${me.streaks?.tag?.best||0})`
  :mine?`You: #${mine.rank} · ${wins(mine)}`:'You have not played this Daily today.';
 const reset=new Date(now);reset.setUTCHours(24,0,0,0);const left=Math.max(0,reset-now),h=Math.floor(left/3600000),m=Math.floor(left/60000)%60;
 return `<div class="studio-stats-head"><h3>Daily <small>${esc(d?.date||new Date(now).toISOString().slice(0,10))} · new in ${h}h ${m}m</small></h3></div>
  <div class="studio-stats-tabs" role="tablist">${TABS.map(([k,l])=>`<button type="button" role="tab" data-stats-tab="${k}" class="${k===tab?'on':''}" aria-selected="${k===tab}">${l}</button>`).join('')}</div>
  <div class="studio-stats-body">${body}</div>
  ${meLine?`<div class="studio-stats-me">${esc(meLine)}${me&&me.visible===false?' <small>(hidden from the lists)</small>':''}</div>`:''}
  <div class="studio-stats-status ${status.kind}" role="status"><i></i><span>${esc(status.text)}</span></div>`;
}
export function statusOf(d,error){
 if(error||!d)return error?{kind:'down',text:'Server: not reachable'}:{kind:'',text:'Server: checking…'};
 const m=d.status?.maintenance;
 if(m?.on)return {kind:'maintenance',text:'Server: maintenance – '+String(m.message||'').slice(0,120)};
 const n=Number(d.status?.online)||0;
 return {kind:'ok',text:`Server: online · ${n} ${n===1?'player':'players'} in rooms`};
}

function ensureStyle(){if(document.getElementById('studio-stats-style'))return;const s=document.createElement('style');s.id='studio-stats-style';s.textContent=STYLE;document.head.append(s)}
function title(){const t=globalThis.document?.querySelector('.title[data-menu-page="main"]');return t&&t.querySelector('.carousel')?t:null}
function draw(){
 const t=title();if(!t)return;
 const wide=innerWidth>=WIDE;
 t.classList.toggle('studio-stats-docked',wide);t.classList.toggle('studio-stats-drawer',!wide);t.classList.toggle('studio-stats-open',!wide&&open);
 let panel=t.querySelector('.studio-stats'),button=t.querySelector('.studio-stats-tab');
 if(!panel){
  panel=Object.assign(document.createElement('aside'),{className:'studio-stats'});panel.setAttribute('aria-label','Daily leaderboard and server status');
  panel.addEventListener('click',e=>{const b=e.target.closest('[data-stats-tab]'),w=e.target.closest('[data-stats-view]');if(b){e.stopPropagation();tab=b.dataset.statsTab;draw()}if(w){e.stopPropagation();view=w.dataset.statsView;draw()}});
  button=Object.assign(document.createElement('button'),{type:'button',className:'studio-stats-tab'});button.setAttribute('aria-label','Daily leaderboard and server status');
  button.addEventListener('click',e=>{e.stopPropagation();open=true;draw()});
  t.append(button,panel);
 }
 panel.innerHTML=panelMarkup(data,{tab,view,error});
 const st=statusOf(data,error);button.className='studio-stats-tab '+st.kind;button.innerHTML='<i></i>Daily · Status';
}
export async function refresh(){
 if(!online()?.board||!title())return;
 if(loading)return loading;
 loading=(async()=>{try{data=await online().board();error=null}catch(e){error=e;data=data&&!data.stale?{...data,stale:true}:data}finally{loading=null}draw()})();
 return loading;
}
export function mount(){
 if(observer||!globalThis.document?.body)return;
 ensureStyle();
 // The title screen is drawn anew on every visit: put the panel back each time (and load fresh results).
 let seen=null;
 observer=new MutationObserver(()=>{const t=title();if(t&&t!==seen){seen=t;draw();refresh()}else if(!t)seen=null});
 observer.observe(document.body,{childList:true,subtree:true});
 addEventListener('resize',draw);
 // A click outside the open drawer closes it.
 document.addEventListener('click',e=>{if(open&&!e.target.closest?.('.studio-stats,.studio-stats-tab')){open=false;draw()}},true);
 timer=setInterval(()=>{if(title()&&!document.hidden)refresh()},REFRESH);
 if(title())refresh();
}
globalThis.studioStats={refresh,mount};

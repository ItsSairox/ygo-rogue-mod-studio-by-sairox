// Foil collection (Collection > Cards), 3D card viewer and Free Duel foils.
// Cosmetic only: it never grants cards, changes a pool, a deck or a rule.
import {foilLayer,foilBadge,foilName,hiddenCards} from './studio-foils.js';

const FINISHES=['common','rare','super','ultra','secret','ultimate','ghost','divine'];
// Divine Rare is only shown to players who own one.
const ownsDivine=()=>Object.values(data?.cards||{}).some(r=>r.divine);
const listed=()=>FINISHES.filter(f=>f!=='divine'||ownsDivine());
const FOILS=FINISHES.slice(1);
const rank=f=>Math.max(0,FINISHES.indexOf(f));
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

let ctx=null,data=null,loadedAt=0,loading=null,filter='All cards';
export function studioCollectionInit(c){ctx=c}

async function fetchCollection(){
 if(!ctx)return data;
 if(!loading)loading=ctx.command('studio-foil-collection').then(r=>{data=r&&typeof r==='object'?r:data;loadedAt=Date.now();return data}).catch(e=>{console.warn('Foil collection unavailable',e);return data}).finally(()=>{loading=null});
 return loading;
}
// Collection renders often (search, filters, pages). Refresh at most every few seconds and
// redraw only when something actually changed.
export function studioCollectionRefresh(redraw){
 if(Date.now()-loadedAt<4000||loading)return;
 const before=JSON.stringify(data);
 fetchCollection().then(()=>{if(JSON.stringify(data)!==before)redraw?.()});
}

export const unlocked=id=>Object.keys(data?.cards?.[String(id)]||{}).filter(f=>FOILS.includes(f)).sort((a,b)=>rank(a)-rank(b));
export const bestFinish=id=>unlocked(id).at(-1)||'common';

// ---- Collection > Cards --------------------------------------------------------------
// "wiki_hidden" cards and artworks look as if they did not exist until the player owns one (registered or a foil),
// and never count towards the Collection's progress.
const hidden=()=>hiddenCards(ctx?.cards?.()||[]);
const ownsCard=(id,registered)=>!!registered?.(id)||!!data?.cards?.[String(id)];
let visibleCache=null;
export function studioVisibleCards(list,registered){
 const h=hiddenCards(ctx?.cards?.()||list);if(!h.size)return list;
 const owned=[...h].filter(id=>ownsCard(id,registered)).join(',');
 if(visibleCache?.list!==list||visibleCache.h!==h||visibleCache.owned!==owned)visibleCache={list,h,owned,out:list.filter(c=>!h.has(Number(c.id))||ownsCard(c.id,registered))};
 return visibleCache.out;
}
let countedCache=null;
export function studioCountedCards(list){
 const h=hiddenCards(ctx?.cards?.()||list);if(!h.size)return list;
 if(countedCache?.list!==list||countedCache.h!==h)countedCache={list,h,out:list.filter(c=>!h.has(Number(c.id)))};
 return countedCache.out;
}
// Anywhere else a card list is shown (pack contents, deck editors, card picks): the same rule, one card at a time.
export function studioShowCard(id){
 const h=hidden();if(!h.has(Number(id)))return true;
 return ownsCard(id,ctx?.registered);
}
// A pack holding nothing but hidden, unowned cards is left out of the Collection too.
export function studioShowPack(p){
 const ids=[...(p?.common||[]),...(p?.rare||[])];
 return !ids.length||ids.some(studioShowCard);
}
export const studioShownEntries=list=>Array.isArray(list)?list.filter(x=>studioShowCard(x?.id)):list;
globalThis.studioShowCard=studioShowCard;
const countedFoils=()=>{const h=hidden();return Object.entries(data?.cards||{}).filter(([id])=>!h.has(Number(id))).map(([,r])=>r)};
const filters=()=>['All cards','Any foil',...listed().slice(1).map(f=>foilName(f)),'No foil yet'];
export function studioFoilFilterMarkup(){
 const rows=countedFoils(),counts=listed().slice(1).map(f=>[f,rows.filter(r=>r[f]).length]);
 const total=rows.length;
 return `<label>Foils<select data-studio-foil-filter>${filters().map(x=>`<option ${x===filter?'selected':''}>${esc(x)}</option>`).join('')}</select></label><small class="registration-progress studio-foil-progress" title="${counts.map(([f,n])=>`${foilName(f)}: ${n}`).join('\n')}">${total} with foils · ${counts.filter(([,n])=>n).map(([f,n])=>`${foilBadge(f)} ${n}`).join(' ')}</small>`;
}
export function setStudioFoilFilter(value){if(filters().includes(value))filter=value}
export function studioFilterRows(rows){
 if(filter==='All cards')return rows;
 if(filter==='Any foil')return rows.filter(r=>unlocked(r.id).length);
 if(filter==='No foil yet')return rows.filter(r=>!unlocked(r.id).length);
 const f=FOILS.find(x=>foilName(x)===filter);
 return rows.filter(r=>unlocked(r.id).includes(f));
}
export function studioTileAttr(id){const f=bestFinish(id);return f==='common'?'':` data-studio-finish="${f}"`}
export function studioTileFoil(id){
 const list=unlocked(id);if(!list.length)return '';
 const best=list.at(-1);
 return foilLayer(best,'tile')+foilBadge(best)+`<span class="studio-foil-pips" title="${list.map(foilName).join(', ')}">${list.map(f=>`<i class="studio-pip-${f}"></i>`).join('')}</span>`;
}

// ---- Card inspection: "3D view" -----------------------------------------------------------
export function studioViewerButton(id,finish){
 return `<p class="studio-viewer-row"><button type="button" class="studio-viewer-open" data-studio-viewer="${Number(id)}" data-finish="${esc(finish||'common')}">3D view</button>${unlocked(id).length?`<small>${unlocked(id).length} foil${unlocked(id).length>1?'s':''} unlocked</small>`:''}</p>`;
}

// ---- 3D viewer ---------------------------------------------------------------------
// The card is a two-faced 3D object. While it is open, every foil animation on it is paused
// and scrubbed by the card's angle, so the shine moves when the card is tilted by hand.
// [start,end] = the part of each animation that tilting plays through.
const SCRUB={'studio-pass':[.04,.5],'studio-sweep':[0,1],'studio-shine':[0,.65],'studio-shine-mask':[0,.65],'studio-drift':[0,.5],'studio-metal':[0,.5],'studio-stars':[0,.25],'studio-gold-stars':[0,.25],'studio-ink-glint':[0,1],'studio-ink-rainbow':[0,1]};
const LIVE=new Set(['studio-twinkle','studio-breathe']);
let viewer=null;

function viewerShell(){
 const d=document.createElement('dialog');d.className='studio-viewer';d.setAttribute('data-no-i18n','');
 d.innerHTML=`<div class="studio-viewer-top"><h2></h2><button type="button" class="studio-viewer-close" aria-label="Close">✕</button></div>
<div class="studio-viewer-stage"><div class="studio-viewer-card"><div class="studio-viewer-face studio-viewer-front"></div><div class="studio-viewer-face studio-viewer-back"></div></div></div>
<p class="studio-viewer-hint">Drag to turn the card · Scroll or pinch to zoom · Double-click to reset</p>
<div class="studio-viewer-finishes"></div>
<div class="studio-viewer-tools"><button type="button" data-v="flip">Flip</button><button type="button" data-v="reset">Reset</button><button type="button" data-v="spin">Showcase</button></div>
<div class="studio-viewer-free"></div>`;
 document.body.append(d);return d;
}

export async function openViewer(id,finish){
 id=Number(id);await (data?Promise.resolve():fetchCollection());
 const v=viewer||(viewer=createViewer());
 v.open(id,finish);
}

function createViewer(){
 const d=viewerShell(),stage=d.querySelector('.studio-viewer-stage'),cardEl=d.querySelector('.studio-viewer-card'),front=d.querySelector('.studio-viewer-front'),back=d.querySelector('.studio-viewer-back');
 let id=0,finish='common',rx=-6,ry=14,zoom=1,vx=0,vy=0,drag=null,raf=0,spin=false,anims=[];
 const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
 function collect(){
  anims=front.getAnimations({subtree:true}).filter(a=>a.animationName&&!LIVE.has(a.animationName));
  for(const a of anims){try{a.pause()}catch{}}
 }
 function apply(){
  cardEl.style.transform=`scale(${zoom}) rotateX(${rx}deg) rotateY(${ry}deg)`;
  // How far the front face is turned towards the light, -1..1 per axis.
  const yr=((ry%360)+540)%360-180,tx=clamp(yr/45,-1,1),ty=clamp(rx/45,-1,1);
  const p=clamp(.5+tx*.42-ty*.18,0,1);
  for(const a of anims){
   const [s,e]=SCRUB[a.animationName]||[0,1],t=a.effect?.getTiming?.(),dur=Number(t?.duration)||0;
   if(dur>0)try{a.currentTime=(s+(e-s)*p)*dur}catch{}
  }
  front.style.setProperty('--gx',`${50-tx*45}%`);front.style.setProperty('--gy',`${50+ty*45}%`);
  front.style.setProperty('--ga',String(.25+.35*Math.min(1,Math.hypot(tx,ty))));
  for(const f of [front,back]){f.style.setProperty('--shadow-x',`${-tx*18}px`);f.style.setProperty('--shadow-y',`${18+ty*10}px`)}
 }
 function loop(){
  raf=0;
  if(spin){ry+=.6;rx=-8+Math.sin(ry/40)*6}
  else if(!drag&&(Math.abs(vx)>.02||Math.abs(vy)>.02)){ry+=vx;rx=clamp(rx-vy,-70,70);vx*=.86;vy*=.86}
  apply();
  if(spin||(!drag&&(Math.abs(vx)>.02||Math.abs(vy)>.02)))raf=requestAnimationFrame(loop);
 }
 const kick=()=>{if(!raf)raf=requestAnimationFrame(loop)};
 function render(){
  const name=ctx?.cardName?.(id)||String(id),own=unlocked(id);
  d.querySelector('h2').textContent=name+(finish!=='common'?' · '+foilName(finish):'');
  front.innerHTML=`<img src="${esc(ctx?.image?.(id)||`assets/cards/${id}.jpg`)}" alt="${esc(name)}" draggable="false">${foilLayer(finish,'picture')}<i class="studio-viewer-glare"></i>`;
  const sleeve=ctx?.sleeve?.();back.innerHTML=sleeve?`<img src="${esc(sleeve)}" alt="" draggable="false">`:'';
  d.querySelector('.studio-viewer-finishes').innerHTML=listed().map(f=>{
   const ok=f==='common'||own.includes(f)||f===finish;
   return `<button type="button" data-finish="${f}" class="${f===finish?'primary':''}" ${ok?'':'disabled title="Pull this foil in a run to unlock it"'}>${foilBadge(f)}<span>${ok?'':'🔒 '}${esc(foilName(f))}</span></button>`;
  }).join('');
  const pref=data?.free_duel?.[String(id)]||'auto',on=data?.free_duel_enabled!==false;
  d.querySelector('.studio-viewer-free').innerHTML=`<label><input type="checkbox" data-v="free-on" ${on?'checked':''}> Show unlocked foils in Free Duels</label><label>This card in Free Duels <select data-v="free-card" ${on?'':'disabled'}><option value="auto" ${pref==='auto'?'selected':''}>Best unlocked${own.length?` (${esc(foilName(own.at(-1)))})`:' (Common)'}</option><option value="common" ${pref==='common'?'selected':''}>Common</option>${own.map(f=>`<option value="${f}" ${pref===f?'selected':''}>${esc(foilName(f))}</option>`).join('')}</select></label>`;
  // The foil layers' animations exist once the new layers are styled.
  requestAnimationFrame(()=>{collect();apply()});
 }
 async function savePref(value){
  try{data=await ctx.command('studio-foil-pref',value)}catch(e){console.warn(e)}render();
 }
 d.querySelector('.studio-viewer-close').onclick=()=>d.close();
 d.addEventListener('click',e=>{
  if(e.target===d){d.close();return}
  const f=e.target.closest('[data-finish]');if(f&&!f.disabled&&d.contains(f)){finish=f.dataset.finish;render();return}
  const b=e.target.closest('[data-v]');if(!b)return;
  if(b.dataset.v==='flip'){spin=false;vx=vy=0;const to=ry+180,from=ry,t0=performance.now();const step=now=>{const k=Math.min(1,(now-t0)/450),ease=k<.5?2*k*k:1-(-2*k+2)**2/2;ry=from+(to-from)*ease;apply();if(k<1)requestAnimationFrame(step)};requestAnimationFrame(step)}
  if(b.dataset.v==='reset'){spin=false;rx=-6;ry=14;zoom=1;vx=vy=0;apply()}
  if(b.dataset.v==='spin'){spin=!spin;b.classList.toggle('primary',spin);kick()}
 });
 d.addEventListener('change',e=>{
  if(e.target.matches('[data-v="free-on"]'))savePref({enabled:e.target.checked});
  if(e.target.matches('[data-v="free-card"]'))savePref({card:id,finish:e.target.value});
 });
 // Pointer: one finger/mouse turns the card, two fingers zoom.
 const pts=new Map();let pinch=0;
 stage.addEventListener('pointerdown',e=>{stage.setPointerCapture(e.pointerId);pts.set(e.pointerId,[e.clientX,e.clientY]);spin=false;d.querySelector('[data-v="spin"]')?.classList.remove('primary');
  if(pts.size===2){const [a,b]=[...pts.values()];pinch=Math.hypot(a[0]-b[0],a[1]-b[1])/zoom}else drag={x:e.clientX,y:e.clientY,t:performance.now()};vx=vy=0;stage.classList.add('dragging')});
 stage.addEventListener('pointermove',e=>{
  if(!pts.has(e.pointerId))return;pts.set(e.pointerId,[e.clientX,e.clientY]);
  if(pts.size===2&&pinch){const [a,b]=[...pts.values()];zoom=clamp(Math.hypot(a[0]-b[0],a[1]-b[1])/pinch,.6,2.2);apply();return}
  if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  ry+=dx*.45;rx=clamp(rx-dy*.45,-70,70);vx=dx*.2;vy=dy*.2;drag.x=e.clientX;drag.y=e.clientY;apply();
 });
 const up=e=>{pts.delete(e.pointerId);if(pts.size<2)pinch=0;if(!pts.size){drag=null;stage.classList.remove('dragging');kick()}};
 stage.addEventListener('pointerup',up);stage.addEventListener('pointercancel',up);
 stage.addEventListener('wheel',e=>{e.preventDefault();zoom=clamp(zoom*Math.exp(-e.deltaY*.0015),.6,2.2);apply()},{passive:false});
 stage.addEventListener('dblclick',()=>{spin=false;rx=-6;ry=14;zoom=1;vx=vy=0;apply()});
 d.addEventListener('keydown',e=>{
  const k={ArrowLeft:[0,-10],ArrowRight:[0,10],ArrowUp:[8,0],ArrowDown:[-8,0]}[e.key];
  if(k&&!e.target.matches('select')){e.preventDefault();rx=clamp(rx+k[0],-70,70);ry+=k[1];apply()}
 });
 d.addEventListener('close',()=>{spin=false;cancelAnimationFrame(raf);raf=0;front.innerHTML='';anims=[]});
 return {open(cardId,f){id=cardId;finish=FINISHES.includes(f)?f:bestFinish(cardId);rx=-6;ry=14;zoom=1;vx=vy=0;spin=false;render();if(!d.open)d.showModal();apply()}};
}

if(typeof document!=='undefined')document.addEventListener('click',e=>{
 const b=e.target.closest?.('[data-studio-viewer]');if(!b)return;
 e.preventDefault();e.stopImmediatePropagation();openViewer(b.dataset.studioViewer,b.dataset.finish);
},true);

// ---- Free Duels ---------------------------------------------------------------------
// Builds the STUDIO_FOILS marker for the player's shuffled deck (see studio-foils.js
// attachFoilObjects). Every copy of a card gets the same finish.
export async function studioSandboxFoils(){
 await fetchCollection();
 if(!data||data.free_duel_enabled===false)return null;
 const pick=id=>{
  const pref=data.free_duel?.[String(id)];
  if(pref==='common')return 'common';
  if(pref&&unlocked(id).includes(pref))return pref;
  return bestFinish(id);
 };
 return (main,extra)=>{
  const rows={main:(main||[]).map(id=>[Number(id),pick(id)]),extra:(extra||[]).map(id=>[Number(id),pick(id)])};
  if(![...rows.main,...rows.extra].some(r=>r[1]!=='common'))return '';
  return '\n-- STUDIO_FOILS '+JSON.stringify(rows)+'\n';
 };
}

// ---- Duel card preview in 3D ---------------------------------------------------------
// The duel's preview picture becomes a card you can tilt: the pointer over the preview
// panel tilts it and the shine follows, like the 3D viewer. Performance Mode keeps the
// normal 2D picture. Nothing runs while the pointer is elsewhere: the card rests, and its
// foil animations play as usual.
const performanceMode=()=>typeof document!=='undefined'&&document.documentElement.classList.contains('performance-mode');
// shiny: the game's own shiny foil (0.2.65, shiny-cards.js), which must follow the <img> directly.
export function studioPreviewCard(src,finish,flat,shiny=''){
 if(performanceMode())return flat;
 return `<div class="studio-foil-picture-wrap studio-tilt" data-studio-tilt><div class="studio-tilt-card"><img src="${esc(src)}" alt="" draggable="false">${shiny}${foilLayer(finish,'picture')}<i class="studio-viewer-glare"></i></div></div>`;
}
const tilt={el:null,anims:[],raf:0,x:0,y:0,tx:0,ty:0,active:false};
function tiltCollect(card){
 tilt.anims=card.getAnimations({subtree:true}).filter(a=>a.animationName&&!LIVE.has(a.animationName));
}
function tiltFrame(){
 tilt.raf=0;const card=tilt.el;if(!card?.isConnected){tilt.el=null;return}
 tilt.x+=(tilt.tx-tilt.x)*.18;tilt.y+=(tilt.ty-tilt.y)*.18;
 card.style.transform=`rotateX(${(-tilt.y*18).toFixed(2)}deg) rotateY(${(tilt.x*24).toFixed(2)}deg)`;
 card.style.setProperty('--gx',`${50-tilt.x*45}%`);card.style.setProperty('--gy',`${50+tilt.y*45}%`);
 card.style.setProperty('--ga',String(tilt.active?.25+.3*Math.min(1,Math.hypot(tilt.x,tilt.y)):0));
 if(tilt.active){const p=Math.min(1,Math.max(0,.5+tilt.x*.42-tilt.y*.18));
  for(const a of tilt.anims){const [s,e]=SCRUB[a.animationName]||[0,1],dur=Number(a.effect?.getTiming?.().duration)||0;if(dur>0)try{a.currentTime=(s+(e-s)*p)*dur}catch{}}}
 if(Math.abs(tilt.tx-tilt.x)>.002||Math.abs(tilt.ty-tilt.y)>.002)tilt.raf=requestAnimationFrame(tiltFrame);
 else if(!tilt.active){card.style.transform='';for(const a of tilt.anims)try{a.play()}catch{};tilt.anims=[]}
}
function tiltTo(card,x,y,active){
 if(tilt.el!==card){if(tilt.el)for(const a of tilt.anims)try{a.play()}catch{};tilt.el=card;tilt.anims=[];tilt.x=tilt.y=0}
 if(active&&!tilt.active){tiltCollect(card);for(const a of tilt.anims)try{a.pause()}catch{}}
 tilt.active=active;tilt.tx=x;tilt.ty=y;if(!tilt.raf)tilt.raf=requestAnimationFrame(tiltFrame);
}
if(typeof document!=='undefined'){
 document.addEventListener('pointermove',e=>{
  const card=e.target.closest?.('.inspection')?.querySelector(':scope > [data-studio-tilt] > .studio-tilt-card');
  if(!card){if(tilt.active&&tilt.el)tiltTo(tilt.el,0,0,false);return}
  if(performanceMode())return;
  const r=card.getBoundingClientRect(),cx=r.left+r.width/2,cy=r.top+r.height/2;
  const x=Math.max(-1,Math.min(1,(e.clientX-cx)/(r.width*.55))),y=Math.max(-1,Math.min(1,(e.clientY-cy)/(r.height*.55)));
  tiltTo(card,x,y,true);
 },{passive:true});
 // Back to rest when the pointer leaves the preview panel or the window.
 document.addEventListener('pointerout',e=>{if(!tilt.el||!tilt.active)return;const to=e.relatedTarget;if(!to||!to.closest?.('.inspection'))tiltTo(tilt.el,0,0,false)},{passive:true});
}

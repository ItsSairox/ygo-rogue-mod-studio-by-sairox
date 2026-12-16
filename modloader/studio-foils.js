// Cosmetic metadata only. Never change OCG card codes, effects, copy limits or selection indices.
const names={common:'Common',rare:'Rare',super:'Super Rare',ultra:'Ultra Rare',secret:'Secret Rare',ultimate:'Ultimate Rare',ghost:'Ghost Rare',divine:'Divine Rare'};
const values=['common','rare','super','ultra','secret','ultimate','ghost','divine'];
const badges={common:'N',rare:'R',super:'SR',ultra:'UR',secret:'ScR',ultimate:'UtR',ghost:'GR',divine:'DvR'};
// Finishes with foil lettering: a second layer recolours only the letters of the card name.
const inked=new Set(['rare','ultra','secret','ultimate','ghost','divine']);
const INK_DEFS=`<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0" style="position:absolute" aria-hidden="true" data-studio-ink><defs>${[['silver','#dbe8ff'],['gold','#ffcc47'],['pink','#ff5ad9']].map(([n,c])=>`<filter id="studio-ink-${n}" color-interpolation-filters="sRGB"><feColorMatrix in="SourceGraphic" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  -4 -4 -4 0 3.6" result="dark"/><feColorMatrix in="SourceGraphic" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  6 6 6 0 -16.5" result="light"/><feMerge result="ink"><feMergeNode in="dark"/><feMergeNode in="light"/></feMerge><feFlood flood-color="${c}"/><feComposite in2="ink" operator="in"/></filter>`).join('')}</defs></svg>`;
// The ink layer draws the card picture itself. It takes the picture from the <img> next to it,
// so every place that already shows a foil layer gets lettering without knowing the image URL.
function artFor(layer){
 const host=layer.parentElement;if(!host)return '';
 const winner=host.dataset?.winner;const imgs=[...host.querySelectorAll(':scope > img, :scope img')];
 const img=winner!=null&&host.matches('.reward-reel-strip')?host.querySelectorAll(':scope > img')[Number(winner)]:imgs[0];
 return img?.src||img?.currentSrc||'';
}
// The game reuses card elements (a hand slot gets the next card's picture), so a layer is inked again whenever its
// card's picture changes; otherwise it kept the old card's lettering over the new card.
function inkAll(root=document){
 for(const layer of root.querySelectorAll?.('.studio-ink')||[]){
  const src=artFor(layer);if(!src||layer.dataset.inked===src)continue;
  layer.dataset.inked=src;layer.style.setProperty('--studio-art',`url("${src.replace(/["\\]/g,'\\$&')}")`);
 }
}
if(typeof document!=='undefined'&&typeof MutationObserver!=='undefined'){
 const start=()=>{if(!document.querySelector('svg[data-studio-ink]'))document.body.insertAdjacentHTML('afterbegin',INK_DEFS);inkAll();new MutationObserver(()=>inkAll()).observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['src']})};
 if(document.body)start();else document.addEventListener('DOMContentLoaded',start,{once:true});
}
const normalize=v=>values.includes(v)?v:'common';
export const finishAt=(run,index)=>normalize(run?.pool_foils?.[String(index)]);
export const foilName=finish=>names[normalize(finish)];
// A layer occupies the image's layout box; its surface is the actual contained card rectangle.
export function foilLayer(finish,kind='tile'){
 finish=normalize(finish);if(finish==='common')return '';
 const k=['tile','field','hand','pack','picture','reveal'].includes(kind)?kind:'tile';
 return `<i class="studio-foil-layer studio-foil-${finish} studio-foil-${k}" aria-hidden="true"><i class="studio-foil-surface"><i class="studio-foil-circuit"></i></i></i>`+(inked.has(finish)?`<i class="studio-foil-layer studio-ink studio-ink-${finish} studio-foil-${k}" aria-hidden="true"><i class="studio-foil-surface"></i></i>`:'')+(finish==='divine'?`<i class="studio-foil-layer studio-divine-sparks studio-foil-${k}" aria-hidden="true"><i class="studio-foil-surface"><i class="studio-foil-circuit"></i></i></i>`:'');
}
export function foilBadge(finish){
 finish=normalize(finish);
 return `<span class="studio-rarity-label studio-rarity-${finish}" aria-label="${names[finish]}" title="${names[finish]}">${badges[finish]}</span>`;
}
export function foilButton(html,finish,kind='tile',showBadge=true){
 finish=normalize(finish);
 return html.replace('<button ',`<button data-studio-finish="${finish}" `).replace(/<\/button>\s*$/,foilLayer(finish,kind)+(showBadge?foilBadge(finish):'')+'</button>');
}
export function foilPicture(image,finish,showBadge=false){
 if(normalize(finish)==='common'&&!showBadge)return image;
 return `<div class="studio-foil-picture-wrap">${image}${foilLayer(finish,'picture')}${showBadge?foilBadge(finish):''}</div>`;
}

// Lua holds references to the actual core card objects. Equal card codes can have different
// finishes; these references survive shuffle, draw, summon, control changes, etc. No flags,
// counters, effects or rule callbacks are registered. Only read state at engine snapshot boundaries.
const PREFIX='STUDIOFOIL:';
export function readFoilMessage(engine,text){
 if(typeof text!=='string'||!text.startsWith(PREFIX))return false;
 const m=/^STUDIOFOIL:(\d+):(\d+):(\d+):(\d+):([1-7])$/.exec(text);
 if(m&&engine.studioFoilReading)engine.studioFoilMap.set(`${m[1]}:${m[2]}:${m[3]}`,{code:+m[4],finish:values[+m[5]]});
 return true;
}
const rowsFor=(ids,rows)=>ids.map((id,i)=>{
 const row=rows?.[i];return `[${i}]= {${Number(id)>>>0},${Array.isArray(row)&&Number(row[0])===Number(id)?values.indexOf(normalize(row[1])):0}}`;
}).join(',');
export function attachFoilObjects(engine,passives,deck,extra){
 const marker=String(passives||'').match(/^-- STUDIO_FOILS (.+)$/m);if(!marker)return;
 let rows;try{rows=JSON.parse(marker[1])}catch{return}
 if(!rows||!Array.isArray(rows.main)||!Array.isArray(rows.extra))return;
 const lua=`do
 local metadata={[LOCATION_DECK]={${rowsFor(deck,rows.main)}},[LOCATION_EXTRA]={${rowsFor(extra,rows.extra)}}}
 local objects={}
 for location,entries in pairs(metadata) do
  local g=Duel.GetFieldGroup(0,location,0)
  for c in aux.Next(g) do
   local row=entries[c:GetSequence()]
   if row and row[1]==c:GetCode() and row[2]>0 then objects[c]=row[2] end
  end
 end
 function studio_foil_snapshot_v1()
  -- Iterate the actual current zones, not the retained object keys (which may be gone).
  for player=0,1 do
   local g=Duel.GetFieldGroup(player,LOCATION_DECK|LOCATION_HAND|LOCATION_MZONE|LOCATION_SZONE|LOCATION_GRAVE|LOCATION_REMOVED|LOCATION_EXTRA,0)
   for c in aux.Next(g) do
    local f=objects[c]
    if f then Debug.Message('${PREFIX}'..c:GetControler()..':'..c:GetLocation()..':'..c:GetSequence()..':'..c:GetCode()..':'..f) end
   end
  end
 end
end`;
 try{engine.studioFoilObjects=!!engine.core.loadScript(engine.h,'studio-foil-init.lua',lua)}catch(e){engine.studioFoilObjects=false;console.warn('Foil initialization failed',e)}
}
export function readFoilObjects(engine){
 if(!engine.studioFoilObjects||!engine.h)return;
 engine.studioFoilMap.clear();engine.studioFoilReading=true;
 try{if(!engine.core.loadScript(engine.h,'studio-foil-snapshot.lua','studio_foil_snapshot_v1()'))engine.studioFoilObjects=false}
 catch(e){engine.studioFoilObjects=false;engine.studioFoilMap.clear();console.warn('Foil snapshot failed',e)}finally{engine.studioFoilReading=false}
}
export function foilForQuery(engine,p,loc,seq,code){
 const row=engine.studioFoilMap?.get(`${p}:${loc}:${seq}`);return row?.code===Number(code)?row.finish:'common';
}

// Read-only diagnostics from live campaign state, rather than a second foil roll.
export const foilCount=run=>(run?.pool||[]).reduce((n,_,i)=>n+Number(finishAt(run,i)!=='common'),0);
const safe=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Cards and artworks a mod marks "wiki_hidden" (cards/cards.json or mod.json): never counted in any progress.
let hiddenFrom=null,hiddenLength=0,hiddenSet=new Set();
export function hiddenCards(cards){
 // content.cards also grows in place (randomized run cards), so its length is part of the key.
 if(cards!==hiddenFrom||cards?.length!==hiddenLength){hiddenFrom=cards;hiddenLength=cards?.length;hiddenSet=new Set((cards||[]).filter(c=>c?.wiki_hidden).map(c=>Number(c.id)))}
 return hiddenSet;
}
export function foilReport(state,content,screen,engine){
 const run=state?.run,counts=Object.fromEntries(values.map(v=>[v,0])),hidden=hiddenCards(content?.cards);
 for(let i=0;i<(run?.pool||[]).length;i++)if(!hidden.has(Number(run.pool[i])))counts[finishAt(run,i)]++;
 if(!counts.divine)delete counts.divine;
 const packs=content?.packs||[],weighted=packs.filter(p=>p.rarity_draw_weights),withNonCommon=weighted.filter(p=>Object.values(p.rarities||{}).some(v=>['Rare','Super Rare','Ultra Rare','Secret Rare','Ultimate Rare','Ghost Rare'].includes(Array.isArray(v)?v[0]:v)));
 let css=false;try{css=getComputedStyle(document.documentElement).getPropertyValue('--studio-foil-protocol').trim()==='3'}catch{}
 return {studio:'0.7.1',screen,css,pythonProtocol:state?.studioFoilProtocol??null,runLoaded:!!run,hasPerCopyMetadata:!!run&&Object.hasOwn(run,'pool_foils'),counts,weightedPacks:weighted.length,weightedPacksWithNonCommon:withNonCommon.length,startingPackIds:run?.pack_ids||[],duelTracking:engine?.studioFoilObjects??null,trackedDuelCards:engine?.studioFoilMap?.size??null};
}
export function foilCheckMarkup(state,content,screen,src,engine){
 const r=foilReport(state,content,screen,engine),n=values.slice(1).reduce((a,v)=>a+(r.counts[v]||0),0),shown=values.filter(v=>v in r.counts);
 const msg=!r.css?'Foil stylesheet missing or outdated.':r.pythonProtocol!==2?'Campaign runtime is missing the current foil patch.':!r.runLoaded?'Start or resume a Solo run to check your actual cards.':!r.hasPerCopyMetadata?'This run does not have per-copy foil metadata.':!n?'This run currently contains no non-Common finishes. Existing cards from before the update are Common. Open a new booster containing non-Common cards.':`${n} non-Common copies stored in this run.`;
 return `<section class="studio-foil-check" data-no-i18n><p><b>${safe(msg)}</b></p><p>Preview only — all seven use the same image, no cards are granted.</p><div class="studio-foil-demo">${shown.map(f=>`<div>${foilPicture(src?`<img src="${safe(src)}" alt="">`:'<div class="studio-foil-demo-placeholder"></div>',f,true)}<small>${names[f]}</small></div>`).join('')}</div><p>Actual run: ${shown.map(v=>`${badges[v]} ${r.counts[v]}`).join(' · ')}</p><label>Diagnostic report (select and copy)<textarea readonly rows="10">${safe(JSON.stringify(r,null,2))}</textarea></label></section>`;
}

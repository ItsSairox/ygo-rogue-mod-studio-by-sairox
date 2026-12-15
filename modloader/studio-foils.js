// Cosmetic metadata only. Never change OCG card codes, effects, copy limits or selection indices.
const names={common:'Common',rare:'Rare',super:'Super Rare',ultra:'Ultra Rare'};
const values=['common','rare','super','ultra'];
const normalize=v=>values.includes(v)?v:'common';
export const finishAt=(run,index)=>normalize(run?.pool_foils?.[String(index)]);
export const foilName=finish=>names[normalize(finish)];
// A layer occupies the image's layout box; its surface is the actual contained card rectangle.
export function foilLayer(finish,kind='tile'){
 finish=normalize(finish);if(finish==='common')return '';
 const k=['tile','field','hand','pack','picture','reveal'].includes(kind)?kind:'tile';
 return `<i class="studio-foil-layer studio-foil-${finish} studio-foil-${k}" aria-hidden="true"><i class="studio-foil-surface"><i class="studio-foil-circuit"></i></i></i>`;
}
export function foilBadge(finish){
 finish=normalize(finish);
 return `<span class="studio-rarity-label studio-rarity-${finish}" aria-label="${names[finish]}" title="${names[finish]}">${{common:'N',rare:'R',super:'SR',ultra:'UR'}[finish]}</span>`;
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
 const m=/^STUDIOFOIL:(\d+):(\d+):(\d+):(\d+):([1-3])$/.exec(text);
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
export function foilReport(state,content,screen,engine){
 const run=state?.run,counts={common:0,rare:0,super:0,ultra:0};
 for(let i=0;i<(run?.pool||[]).length;i++)counts[finishAt(run,i)]++;
 const packs=content?.packs||[],weighted=packs.filter(p=>p.rarity_draw_weights),withNonCommon=weighted.filter(p=>Object.values(p.rarities||{}).some(v=>['Rare','Super Rare','Ultra Rare','Secret Rare','Ultimate Rare','Ghost Rare'].includes(Array.isArray(v)?v[0]:v)));
 let css=false;try{css=getComputedStyle(document.documentElement).getPropertyValue('--studio-foil-protocol').trim()==='2'}catch{}
 return {studio:'0.4.22',screen,css,pythonProtocol:state?.studioFoilProtocol??null,runLoaded:!!run,hasPerCopyMetadata:!!run&&Object.hasOwn(run,'pool_foils'),counts,weightedPacks:weighted.length,weightedPacksWithNonCommon:withNonCommon.length,startingPackIds:run?.pack_ids||[],duelTracking:engine?.studioFoilObjects??null,trackedDuelCards:engine?.studioFoilMap?.size??null};
}
export function foilCheckMarkup(state,content,screen,src,engine){
 const r=foilReport(state,content,screen,engine),n=r.counts.rare+r.counts.super+r.counts.ultra;
 const msg=!r.css?'Foil stylesheet missing or outdated.':r.pythonProtocol!==2?'Campaign runtime is missing the current foil patch.':!r.runLoaded?'Start or resume a Solo run to check your actual cards.':!r.hasPerCopyMetadata?'This run does not have per-copy foil metadata.':!n?'This run currently contains no non-Common finishes. Existing cards from before the update are Common. Open a new booster containing non-Common cards.':`${n} non-Common copies stored in this run.`;
 return `<section class="studio-foil-check" data-no-i18n><p><b>${safe(msg)}</b></p><p>Preview only — all four use the same image, no cards are granted.</p><div class="studio-foil-demo">${values.map(f=>`<div>${foilPicture(src?`<img src="${safe(src)}" alt="">`:'<div class="studio-foil-demo-placeholder"></div>',f,true)}<small>${names[f]}</small></div>`).join('')}</div><p>Actual run: N ${r.counts.common} · R ${r.counts.rare} · SR ${r.counts.super} · UR ${r.counts.ultra}</p><label>Diagnostic report (select and copy)<textarea readonly rows="10">${safe(JSON.stringify(r,null,2))}</textarea></label></section>`;
}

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
// Name lettering as a picture of its own. The filter fallback below turned every dark pixel of the name band into metal,
// so a long name ran past the band's fixed right edge (its last letters stayed black), the attribute ring and the
// box border were gilded too, and on dark frames (Xyz, Dark Synchro) or light frames (Synchro) the whole band turned
// to metal. Here the band is read once per picture: its background colour is measured, the letters are the pixels
// that clearly contrast with it (dark or light, whichever the band has), and blobs that are as tall as the band
// (attribute, border lines) are left out. Only when the picture cannot be read (another origin) the filter is used.
const INK_COLOURS={rare:[219,232,255],ghost:[219,232,255],ultra:[255,204,71],ultimate:[255,204,71],divine:[255,204,71],secret:[255,90,217]};
// Name band in card fractions; must match .studio-ink[data-ink-mask] .studio-foil-surface::after in studio-foils.css.
export const INK_BAND={left:.05,right:.838,top:.033,bottom:.108};
const letterCache=new Map();
function letteringFor(src,colour){
 const key=colour.join()+'|'+src;
 if(!letterCache.has(key)){
  if(letterCache.size>400)letterCache.delete(letterCache.keys().next().value);
  letterCache.set(key,new Promise(done=>{
   const img=new Image();img.decoding='async';
   img.onload=()=>{paintLettering(img,colour,src).then(done,()=>done({}))};img.onerror=()=>done({});img.src=src;
  }));
 }
 return letterCache.get(key);
}
// English scans: the name box is drawn again with the game's own card drawing (the one that writes translated cards),
// so the letters are known exactly instead of found in the scan. The redrawn box is shown under the foil (the plate)
// and the foil lettering is cut from it. Translated pictures (blob URLs), mod pictures and cards the game cannot
// draw keep the scan and the lettering found in it.
let artModule=null;
async function redrawnName(img,src){
 const id=Number(/(?:^|\/)assets\/cards\/(\d+)\.jpg(?:$|\?)/.exec(src)?.[1]);
 const card=id&&globalThis.studioCardOf?.(id);if(!card?.name)return null;
 artModule??=import('./localized-card-art.js').catch(()=>null);const art=await artModule;if(!art?.drawLocalizedCard)return null;
 await document.fonts?.load?.('600 20px "YGO Matrix SC"').catch(()=>{});
 const kind=card.type==='Spell Card'?'spell':card.type==='Trap Card'?'trap':'monster';
 const canvas=art.drawLocalizedCard(document.createElement('canvas'),img,{kind,name:card.name,desc:card.desc||'',line:'',icon:false},{lang:'en',scale:1});
 return canvas?.width?canvas:null;
}
async function paintLettering(img,[r,g,b],src){
 const W=img.naturalWidth,H=img.naturalHeight;if(!W||!H)return {};
 const sx=Math.round(W*INK_BAND.left),sy=Math.round(H*INK_BAND.top);
 const w=Math.max(1,Math.round(W*INK_BAND.right)-sx),h=Math.max(1,Math.round(H*INK_BAND.bottom)-sy);
 let drawn=null;try{drawn=await redrawnName(img,src)}catch{drawn=null}
 const source=drawn||img,c=document.createElement('canvas');c.width=w;c.height=h;const ctx=c.getContext('2d',{willReadFrequently:true});
 ctx.drawImage(source,sx*(source.width||W)/W,sy*(source.height||H)/H,w*(source.width||W)/W,h*(source.height||H)/H,0,0,w,h);
 const px=ctx.getImageData(0,0,w,h),plate=drawn?c.toDataURL('image/png'):'',a=letteringMask(px.data,w,h);
 for(let i=0;i<a.length;i++){px.data[i*4]=r;px.data[i*4+1]=g;px.data[i*4+2]=b;px.data[i*4+3]=a[i]}
 ctx.putImageData(px,0,0);return {ink:c.toDataURL('image/png'),plate};
}
export function letteringMask(data,w,h){
 // data: RGBA of the band. Returns alpha 0..255 per pixel for the letters only.
 const n=w*h,lum=new Float32Array(n);
 for(let i=0;i<n;i++)lum[i]=(.2126*data[i*4]+.7152*data[i*4+1]+.0722*data[i*4+2])/255;
 // Background = the most common brightness in the left three quarters of the band (the attribute sits at the right
 // end): the name box fills more of the band than its letters, its border or the frame around it. Measured on real
 // card pictures; two rows above and below the letters hit the box border on many cards and turned the whole box
 // of Spells and Traps into ink.
 const lw=Math.max(1,Math.round(w*.75)),left=[],hist=new Float32Array(34);
 for(let y=0;y<h;y++)for(let x=0;x<lw;x++){const v=lum[y*w+x];left.push(v);const k=Math.min(31,Math.floor(v*32));hist[k+1]+=2;hist[k]+=1;hist[k+2]+=1}
 let best=1;for(let k=1;k<33;k++)if(hist[k]>hist[best])best=k;
 const bin=left.filter(v=>Math.abs(Math.min(31,Math.floor(v*32))+1-best)<=1).sort((a,b)=>a-b);
 const bg=bin.length?bin[bin.length>>1]:.5;
 // Printed letters contrast strongly with the box; its texture and shading only a little. So the side is chosen by
 // strong contrast only (a Trap's dark mottling outnumbered its white letters and was gilded instead), and the
 // threshold follows the letters' own contrast, so texture stays out.
 const side=t=>{let dark=0,light=0;for(const v of left){if(v<bg-t)dark++;else if(v>bg+t)light++}return [dark,light]};
 let [dark,light]=side(.35);if(dark+light<w*.5)[dark,light]=side(.2);
 const sign=light>dark?1:-1;
 // Contrast of a pixel = the smaller of its contrast to the box colour and (scaled) to its own surroundings. Letter
 // strokes are thin and have both; the soft glow at the right end of a Spell box or a shadow has only the first.
 const r=Math.max(3,Math.round(h*.22)),sum=new Float64Array((w+1)*(h+1));
 for(let y=0;y<h;y++){let row=0;for(let x=0;x<w;x++){row+=lum[y*w+x];sum[(y+1)*(w+1)+x+1]=sum[y*(w+1)+x+1]+row}}
 const con=new Float32Array(n);
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){
  const xa=Math.max(0,x-r),xb=Math.min(w,x+r+1),ya=Math.max(0,y-r),yb=Math.min(h,y+r+1);
  const local=(sum[yb*(w+1)+xb]-sum[ya*(w+1)+xb]-sum[yb*(w+1)+xa]+sum[ya*(w+1)+xa])/((xb-xa)*(yb-ya));
  const i=y*w+x;con[i]=Math.min((lum[i]-bg)*sign,(lum[i]-local)*sign*2);
 }
 const ds=[];for(let y=0;y<h;y++)for(let x=0;x<lw;x++){const d=con[y*w+x];if(d>0)ds.push(d)}
 ds.sort((a,b)=>a-b);const peak=ds.length?ds[Math.floor(ds.length*.98)]||ds[ds.length-1]:0;
 const alpha=new Float32Array(n);if(peak<.15)return new Uint8ClampedArray(n);
 for(let i=0;i<n;i++)alpha[i]=Math.min(1,Math.max(0,(con[i]-.4*peak)/(.3*peak)));
 // Letter cores (clearly contrasting pixels). Faint pixels (antialiasing, the box's shading) are not used to connect
 // blobs: through them the first letters of a name could join the box border and were dropped with it ("Exploder
 // Dragon" lost its "Ex"). Border lines are removed first: rows that are ink over most of the band, and at the left end columns that are
 // (the right end is cut at the attribute anyway; clearing columns there would split the disc into letter-sized pieces).
 const core=new Uint8Array(n);for(let i=0;i<n;i++)core[i]=alpha[i]>.5?1:0;
 for(let x=0;x<w*.15;x++){let c=0;for(let y=0;y<h;y++)c+=core[y*w+x];if(c>h*.8)for(let y=0;y<h;y++)core[y*w+x]=0}
 for(let y=0;y<h;y++){let c=0;for(let x=0;x<w;x++)c+=core[y*w+x];if(c>w*.85)for(let x=0;x<w;x++)core[y*w+x]=0}
 // Connected blobs; drop blobs that span the band's height, are thin border pieces or are the attribute disc.
 // Everything from the attribute on is cut off.
 const label=new Int32Array(n).fill(-1),keep=[],stack=[];let cut=w;
 for(let i=0;i<n;i++){
  if(label[i]>=0||!core[i])continue;
  const id=keep.length;let x0=w,x1=0,y0=h,y1=0,area=0;stack.push(i);label[i]=id;
  while(stack.length){
   const j=stack.pop(),x=j%w,y=(j-x)/w;area++;
   if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y;
   for(const k of [x>0?j-1:-1,x<w-1?j+1:-1,y>0?j-w:-1,y<h-1?j+w:-1])if(k>=0&&label[k]<0&&core[k]){label[k]=id;stack.push(k)}
  }
  const bh=y1-y0+1,bw=x1-x0+1;
  // The attribute's dark disc is a solid blob at the right end; letters are never that full.
  const disc=x0>w*.75&&bh>h*.6;
  const line=bh<=Math.max(2,h*.15)&&bw>h*.6||(y0===0||y1===h-1)&&bh<h*.2&&bw>h*.5||(x0===0||x1===w-1)&&bw<h*.2&&bh>h*.5;
  // Box border pieces: bits of the left border, and specks along the top or bottom border outside the letters' rows.
  const edge=x1<w*.02||y1<h*.15||y0>h*.88;
  const tall=bh>h*.85||(y0===0&&y1===h-1)||line||disc||edge;
  keep.push(!tall&&area>=2);
  if(disc&&x0<cut)cut=x0;
 }
 // Kept letters plus their faint edge pixels (up to 2px around a kept core) for smooth antialiasing.
 const out=new Uint8ClampedArray(n);
 for(let i=0;i<n;i++){
  if(!(alpha[i]>.05)||i%w>=cut)continue;
  const x=i%w,y=(i-x)/w;let ok=false;
  for(let dy=-2;dy<=2&&!ok;dy++)for(let dx=-2;dx<=2&&!ok;dx++){
   const xx=x+dx,yy=y+dy;if(xx<0||yy<0||xx>=w||yy>=h)continue;const l=label[yy*w+xx];if(l>=0&&keep[l])ok=true;
  }
  if(ok)out[i]=Math.round(alpha[i]*255);
 }
 return out;
}
// The game reuses card elements (a hand slot gets the next card's picture), so a layer is inked again whenever its
// card's picture changes; otherwise it kept the old card's lettering over the new card.
// The surface follows the card picture's own shape: translated and high-resolution pictures are not always 0.685 wide,
// and a picture shown whole (object-fit: contain) then sat inside a surface of another shape, so the lettering and the
// Ultimate Rare's gold art copy sat a few pixels off the printed card (Andi, 2026-12-17: card window, "unscharf").
function fitRatio(layer){
 const host=layer.parentElement;if(!host||host.matches('.reward-reel-strip'))return;
 const img=host.querySelector(':scope > img');if(!img)return;
 const set=()=>{const W=img.naturalWidth,H=img.naturalHeight;if(!W||!H)return;const r=(W/H).toFixed(4);
  if(layer.style.getPropertyValue('--studio-card-ratio')!==r)layer.style.setProperty('--studio-card-ratio',r);
  if(host.matches('.studio-foil-picture-wrap')&&host.style.aspectRatio!==`${W} / ${H}`)host.style.aspectRatio=`${W} / ${H}`};
 if(img.complete)set();else img.addEventListener('load',set,{once:true});
}
function inkAll(root=document){
 for(const layer of root.querySelectorAll?.('.studio-foil-layer')||[])fitRatio(layer);
 for(const layer of root.querySelectorAll?.('.studio-ink')||[]){
  const src=artFor(layer);if(!src||layer.dataset.inked===src)continue;
  layer.dataset.inked=src;delete layer.dataset.inkMask;layer.style.removeProperty('--studio-ink-img');
  layer.style.setProperty('--studio-art',`url("${src.replace(/["\\]/g,'\\$&')}")`);
  const colour=INK_COLOURS[[...layer.classList].find(c=>c.startsWith('studio-ink-'))?.slice(11)];
  layer.previousElementSibling?.matches?.('.studio-plate')&&layer.previousElementSibling.remove();
  for(const old of layer.parentElement?.querySelectorAll(':scope > .studio-plate')||[])old.remove();
  if(colour)letteringFor(src,colour).then(({ink,plate})=>{
   if(!ink||layer.dataset.inked!==src||!layer.isConnected)return;
   layer.style.setProperty('--studio-ink-img',`url("${ink}")`);layer.dataset.inkMask='1';
   if(plate){
    // Under every foil layer of the card, so holo effects still play over the redrawn name box.
    const kind=[...layer.classList].find(c=>/^studio-foil-(tile|field|hand|pack|picture|reveal)$/.test(c))||'studio-foil-tile';
    const el=document.createElement('i');el.className=`studio-foil-layer studio-plate ${kind}`;el.setAttribute('aria-hidden','true');
    el.innerHTML='<i class="studio-foil-surface"></i>';el.style.setProperty('--studio-plate-img',`url("${plate}")`);
    const ratio=layer.style.getPropertyValue('--studio-card-ratio');if(ratio)el.style.setProperty('--studio-card-ratio',ratio);
    layer.parentElement.querySelector(':scope > .studio-foil-layer')?.before(el);
   }
  });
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
 return {studio:'0.7.8',screen,css,pythonProtocol:state?.studioFoilProtocol??null,runLoaded:!!run,hasPerCopyMetadata:!!run&&Object.hasOwn(run,'pool_foils'),counts,weightedPacks:weighted.length,weightedPacksWithNonCommon:withNonCommon.length,startingPackIds:run?.pack_ids||[],duelTracking:engine?.studioFoilObjects??null,trackedDuelCards:engine?.studioFoilMap?.size??null};
}
export function foilCheckMarkup(state,content,screen,src,engine){
 const r=foilReport(state,content,screen,engine),n=values.slice(1).reduce((a,v)=>a+(r.counts[v]||0),0),shown=values.filter(v=>v in r.counts);
 const msg=!r.css?'Foil stylesheet missing or outdated.':r.pythonProtocol!==2?'Campaign runtime is missing the current foil patch.':!r.runLoaded?'Start or resume a Solo run to check your actual cards.':!r.hasPerCopyMetadata?'This run does not have per-copy foil metadata.':!n?'This run currently contains no non-Common finishes. Existing cards from before the update are Common. Open a new booster containing non-Common cards.':`${n} non-Common copies stored in this run.`;
 return `<section class="studio-foil-check" data-no-i18n><p><b>${safe(msg)}</b></p><p>Preview only — all seven use the same image, no cards are granted.</p><div class="studio-foil-demo">${shown.map(f=>`<div>${foilPicture(src?`<img src="${safe(src)}" alt="">`:'<div class="studio-foil-demo-placeholder"></div>',f,true)}<small>${names[f]}</small></div>`).join('')}</div><p>Actual run: ${shown.map(v=>`${badges[v]} ${r.counts[v]}`).join(' · ')}</p><label>Diagnostic report (select and copy)<textarea readonly rows="10">${safe(JSON.stringify(r,null,2))}</textarea></label></section>`;
}

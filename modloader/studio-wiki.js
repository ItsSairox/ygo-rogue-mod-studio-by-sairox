// In-game wiki (Studio 0.8; Andi, 2026-12-16: "eine anständige ingame wiki" and "ein booster finder für karten").
// Every page is made from the game as it runs, the game's own data merged with the active mods (studio_wiki.py), so the
// wiki always shows the installed mods and works offline. Mods add their own pages in wiki/ (Markdown, pictures, GIFs,
// videos; see docs in the Mod Maker guide). studio-wiki.css draws it.
import {studioWikiMods} from './mod-loader.js';
import {assetURL} from './startup-assets.js';
import {relicImage,relicArtwork} from './ui-art.js';
import {currentLanguage} from './i18n.js';

let api=null,data=null,loading=null;
const view={page:'home',arg:'',query:'',era:'all',kind:'all',scroll:0};
const trail=[];

// Official mods by Sairox get their pages first and a badge (cosmetic only).
const OFFICIAL=new Set(['gx_expansion_by_sairox_ed954222255b','era_relics_by_sairox','era_mode_by_sairox','core_by_sairox']);
const official=m=>OFFICIAL.has(m.id)||/_by_sairox(?:_|$)/.test(m.id)&&String(m.manifest?.author||'').toLowerCase()==='sairox';

// ---- Words ---------------------------------------------------------------------------------------------------------
const DE={'Close':'Schließen',
 'Wiki':'Wiki','Home':'Start','Booster finder':'Booster-Finder','Duelists':'Duellanten','Boosters':'Booster','Relics':'Relikte',
 'Opponents':'Gegner','Game modes':'Spielmodi','Eras':'Ären','Foils':'Foils','Mods':'Mods','Back':'Zurück',
 'Search':'Suchen','Search the wiki':'Wiki durchsuchen','Find a card':'Karte suchen','Type a card name':'Kartenname eingeben',
 'All eras':'Alle Ären','Era':'Ära','Rarity':'Rarität','Chance per pack':'Chance pro Pack','Pack':'Pack',
 'Not in any booster.':'In keinem Booster enthalten.','Played by':'Gespielt von','Starter and Structure Decks':'Starter- und Structure Decks',
 'Character pack of':'Charakter-Pack von','Unlock':'Freischaltung','Available from the beginning':'Von Anfang an verfügbar',
 'Starting relic':'Start-Relikt','Starting packs':'Start-Packs','Character pack':'Charakter-Pack','Theme':'Thema','Bonus':'Bonus',
 'Signature cards':'Signaturkarten','Cards':'Karten','Price':'Preis','Fuses from':'Entsteht aus','Part of':'Teil von',
 'Show spoiler':'Spoiler zeigen','Not discovered yet':'Noch nicht entdeckt','Exact odds':'Genaue Chancen','Slot booster':'Slot-Booster',
 'cards':'Karten','duelists':'Duellanten','packs':'Packs','relics':'Relikte','Added by':'Hinzugefügt von','Base game':'Grundspiel',
 'Official':'Offiziell','Version':'Version','Author':'Autor','Changelog':'Änderungen','This mod adds':'Diese Mod fügt hinzu',
 'Playable':'Spielbar','Only opponent':'Nur Gegner','Unlocked':'Freigeschaltet','Locked':'Gesperrt','Where to get it':'Wo bekomme ich die Karte?',
 'Loading the wiki…':'Wiki wird geladen…','No results.':'Keine Treffer.','All':'Alle','Booster packs':'Booster-Packs','Character packs':'Charakter-Packs',
 'Unlock lines':'Freischaltlinien','Released':'Erschienen','1 in':'1 von','packs':'Packs','More':'Mehr','Pages':'Seiten','Open':'Öffnen',
 'Every card, every booster, every duelist and every relic of your game and your mods.':'Alle Karten, Booster, Duellanten und Relikte deines Spiels und deiner Mods.',
 'Search a card and see every booster that holds it, with its rarity, chance and era.':'Such eine Karte und sieh jeden Booster, in dem sie steckt, mit Rarität, Chance und Ära.',
 'The chance is how often a pack holds the card.':'Die Chance gibt an, wie oft ein Pack die Karte enthält.',
 'Relic fusions are a secret until you fuse them once.':'Relikt-Fusionen sind geheim, bis du sie einmal fusioniert hast.',
};
const lang=()=>{try{return String(currentLanguage()||'en').slice(0,2)}catch{return 'en'}};
const L=s=>lang()==='de'?(DE[s]??s):s;
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct=c=>{const v=Number(c)||0;if(!v)return '–';if(v<.01)return '<1%';return Math.round(v*100)+'%'};
const oneIn=c=>{const v=Number(c)||0;return v>0?`${L('1 in')} ${Math.max(1,Math.round(1/v))} ${L('packs')}`:''};
const RARITY_ORDER=['Ghost Rare','Ultimate Rare','Secret Rare','Ultra Rare','Super Rare','Rare','Common'];
const rarityRank=r=>{const i=RARITY_ORDER.indexOf(r);return i<0?RARITY_ORDER.length:i};
const rarityClass=r=>'wiki-rarity-'+String(r||'Common').toLowerCase().replace(/[^a-z]+/g,'-');

// ---- Mods: who added what, what is hidden, their pages ------------------------------------------------------------
const decoder=new TextDecoder();
async function bytesOf(v){if(v instanceof Blob)return new Uint8Array(await v.arrayBuffer());return v}
async function jsonOf(files,path){const v=files.get(path);if(!v)return null;try{return JSON.parse(decoder.decode(await bytesOf(v)).replace(/^﻿/,''))}catch{return null}}
const MEDIA={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',webp:'image/webp',gif:'image/gif',svg:'image/svg+xml',mp4:'video/mp4',webm:'video/webm'};
const isVideo=p=>/\.(mp4|webm)$/i.test(p);

async function readMods(){
 const out={mods:[],packOwner:{},cardOwner:{},relicOwner:{},charOwner:{},hidden:{packs:new Set(),cards:new Set(),relics:new Set(),chars:new Set()}};
 let mods=[];try{mods=studioWikiMods()}catch{}
 for(const m of mods){
  const files=m.files,hideAll=!!m.manifest?.wiki_hidden;
  const entry={id:m.id,manifest:m.manifest||{},official:official(m),hidden:hideAll,pages:[],adds:{packs:[],cards:[],relics:[],chars:[]},files};
  const add=(kind,owner,list,key)=>{for(const row of Array.isArray(list)?list:[]){const k=row&&row[key];if(k===undefined||k===null||k==='')continue;
   if(hideAll||row.wiki_hidden)out.hidden[kind].add(String(k));else{out[owner][String(k)]??=m.id;entry.adds[kind].push(String(k))}}};
  add('packs','packOwner',(await jsonOf(files,'packs.json'))?.add,'id');
  const cards=await jsonOf(files,'cards/cards.json');add('cards','cardOwner',Array.isArray(cards)?cards:cards?.add,'id');
  const relics=await jsonOf(files,'relics.json');add('relics','relicOwner',Array.isArray(relics?.add)?relics.add:Object.entries(relics?.add||{}).map(([key,v])=>({key,...v})),'key');
  add('chars','charOwner',(await jsonOf(files,'characters.json'))?.add,'name');
  if(!hideAll)entry.pages=await readPages(m);
  out.mods.push(entry);
 }
 out.mods.sort((a,b)=>b.official-a.official||String(a.manifest.name).localeCompare(String(b.manifest.name)));
 return out;
}

// wiki/<page>.md (English) and wiki/<page>.<language>.md; wiki/wiki.json may give their order, a cover and a summary.
async function readPages(m){
 const byName=new Map(),meta=(await jsonOf(m.files,'wiki/wiki.json'))||{};
 for(const path of m.files.keys()){
  const x=/^wiki\/([\w-]+?)(?:\.([a-z]{2}))?\.md$/i.exec(path);if(!x)continue;
  const page=byName.get(x[1])||{slug:x[1],files:{}};page.files[(x[2]||'en').toLowerCase()]=path;byName.set(x[1],page);
 }
 const order=Array.isArray(meta.pages)?meta.pages.map(String):[];
 const pages=[...byName.values()].sort((a,b)=>((order.indexOf(a.slug)+1)||999)-((order.indexOf(b.slug)+1)||999)||a.slug.localeCompare(b.slug));
 for(const p of pages){p.mod=m.id;p.title=await pageTitle(m.files,p)||p.slug}
 const pick=v=>v&&typeof v==='object'?(v[lang()]??v.en??Object.values(v)[0]):v;
 pages.meta={cover:meta.cover?'wiki/'+String(meta.cover).replace(/^\.?\//,''):'',summary:pick(meta.summary)||'',title:pick(meta.title)||''};
 return pages;
}
async function pageText(files,page){const path=page.files[lang()]||page.files.en||Object.values(page.files)[0];const v=files.get(path);return v?decoder.decode(await bytesOf(v)).replace(/^﻿/,''):''}
async function pageTitle(files,page){const t=await pageText(files,page);return (/^#\s+(.+)$/m.exec(t)||[])[1]?.trim()||''}

const mediaURLs=new Map();
async function mediaURL(mod,path){
 const key=mod.id+'\n'+path;if(mediaURLs.has(key))return mediaURLs.get(key);
 const v=mod.files.get(path);if(!v){mediaURLs.set(key,'');return ''}
 const type=MEDIA[path.split('.').pop().toLowerCase()]||'application/octet-stream';
 const url=URL.createObjectURL(v instanceof Blob?new Blob([v],{type}):new Blob([v],{type}));mediaURLs.set(key,url);return url;
}

// ---- Data ----------------------------------------------------------------------------------------------------------
async function load(){
 if(data)return data;
 if(!loading)loading=(async()=>{
  const [index,mods]=await Promise.all([api.command('studio-wiki',null),readMods()]);
  const hidden=mods.hidden;
  index.packs=index.packs.filter(p=>!hidden.packs.has(p.id));
  for(const p of index.packs)for(const id of Object.keys(p.cards))if(hidden.cards.has(id))delete p.cards[id];
  index.relics=index.relics.filter(r=>!hidden.relics.has(r.key));
  index.characters=index.characters.filter(c=>!hidden.chars.has(c.name));
  index.packById=Object.fromEntries(index.packs.map(p=>[p.id,p]));
  index.relicByKey=Object.fromEntries(index.relics.map(r=>[r.key,r]));
  index.charByIndex=Object.fromEntries(index.characters.map(c=>[c.index,c]));
  index.eraName=Object.fromEntries(index.eras.map(e=>[e.index,e.name]));
  // Booster finder: card name (folded) -> [{pack, id, rarity}]
  const where=new Map();
  for(const p of index.packs)for(const [id,rarity] of Object.entries(p.cards)){const c=api.card(Number(id));if(!c)continue;const k=c.name.toLowerCase();if(!where.has(k))where.set(k,[]);where.get(k).push({pack:p.id,id:Number(id),rarity})}
  index.where=where;index.mods=mods;
  data=index;return data;
 })().catch(e=>{loading=null;throw e});
 return loading;
}
const cardHidden=id=>data?.mods.hidden.cards.has(String(id));
const eraName=e=>data?.eraName[e]??`Era ${e}`;
const ownerOf=(kind,key)=>{const id=data?.mods[kind]?.[String(key)];return id?data.mods.mods.find(m=>m.id===id):null};
const modBadge=m=>m?`<button class="wiki-badge${m.official?' official':''}" data-wiki-go="mod" data-wiki-arg="${esc(m.id)}">${esc(m.manifest.name||m.id)}</button>`:'';
const packImage=p=>assetURL('assets/packs/'+p.id+'.jpg');
const sprite=c=>c?.sprite?assetURL('assets/'+c.sprite):'';
const cardImg=id=>api.image(Number(id));

// ---- Overlay (Andi, 2026-12-17: the wiki "so gut wie überall auffindbar" instead of a main menu card) -----------------
// The wiki opens over whatever is on screen (menu, shop, deck, duel) and closes back to it: F1 or the book button
// opens it, F1, Esc or × close it. Nothing under it is re-rendered, so a duel or a shop keeps its state.
let overlay=null,lastFocus=null;
const wikiShown=()=>!!overlay||api?.screen?.()==='studio-wiki';
function wikiShell(title,body,tools='',cls=''){
 if(!overlay){api.shell(title,body,tools,cls);return}
 const keep=overlay.querySelector('.wiki-article')?.scrollTop||0,same=overlay.dataset.view===view.page+'|'+view.arg;
 overlay.innerHTML=`<div class="page ${cls}"><header><h2>${title}</h2><div class="tools"><button class="navigation-icon-button" data-studio-wiki-close aria-label="${esc(L('Close'))}" title="${esc(L('Close'))} (F1 / Esc)"><svg class="navigation-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div></header>${body}</div>`;
 overlay.dataset.view=view.page+'|'+view.arg;
 const art=overlay.querySelector('.wiki-article');if(art&&same)art.scrollTop=keep;
}
export function studioWikiShow(){
 if(overlay)return;
 lastFocus=document.activeElement;
 overlay=document.createElement('div');overlay.className='studio-wiki-overlay';overlay.setAttribute('role','dialog');overlay.setAttribute('aria-label','Wiki');
 document.body.append(overlay);document.documentElement.classList.add('studio-wiki-open');
 void (data?render():studioWikiRender());
}
export function studioWikiHide(){
 if(!overlay)return;
 overlay.remove();overlay=null;document.documentElement.classList.remove('studio-wiki-open');
 try{lastFocus?.focus?.({preventScroll:true})}catch{}
}
export function studioWikiToggle(){overlay?studioWikiHide():studioWikiShow()}
export const studioWikiButton=(cls='navigation-icon-button')=>`<button class="${cls} studio-wiki-button" data-do="studio-wiki-toggle" aria-label="Wiki (F1)" title="Wiki (F1)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5Z"/><path d="M4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5"/><path d="M9 7.5h7M9 11h5"/></svg></button>`;
function wikiKeys(e){
 // A card or booster window of the game (a <dialog>) above the wiki handles its own Esc.
 const dialogOpen=!!document.querySelector('dialog[open]');
 if(e.key==='F1'&&!e.repeat){e.preventDefault();e.stopImmediatePropagation();if(dialogOpen&&overlay)return;studioWikiToggle();return}
 if(!overlay)return;
 if(e.key==='Escape'&&!dialogOpen){e.preventDefault();e.stopImmediatePropagation();studioWikiHide();return}
 // While the wiki is open, the game's own hotkeys (duel actions, menu arrows) stay off; typing in the search works.
 if(!dialogOpen)e.stopImmediatePropagation();
}

// ---- Navigation ----------------------------------------------------------------------------------------------------
// Registered when the module loads, before the game installs its hotkeys, so it runs first and can keep keys from them.
window.addEventListener('keydown',e=>{if(api)wikiKeys(e)},true);
export function studioWikiInit(a){api=a;
 document.addEventListener('click',e=>{
  if(e.target.closest('[data-studio-wiki-close]')){e.preventDefault();studioWikiHide();return}
  const go=e.target.closest('[data-wiki-go]');
  if(go&&wikiShown()){e.preventDefault();open(go.dataset.wikiGo,go.dataset.wikiArg||'');return}
  const find=e.target.closest('[data-studio-wiki-card]');
  if(find){e.preventDefault();void finderDialog(Number(find.dataset.studioWikiCard));return}
  const spoiler=e.target.closest('[data-wiki-spoiler]');if(spoiler){spoiler.classList.add('shown');return}
  const insp=e.target.closest('[data-wiki-card]');if(insp){api.inspect(Number(insp.dataset.wikiCard));return}
  const pack=e.target.closest('[data-wiki-odds]');if(pack){api.inspectPack(pack.dataset.wikiOdds);return}
 });
 // Pictures that are missing (a card without a picture, a pack without art) leave an empty space, not a broken icon.
 document.addEventListener('error',e=>{const t=e.target;if(t?.tagName==='IMG'&&t.closest?.('.studio-wiki-page,.studio-wiki-dialog'))t.style.visibility='hidden'},true);
 document.addEventListener('input',e=>{
  if(e.target.matches('[data-wiki-search]')){view.query=e.target.value;scheduleSearch()}
 });
 document.addEventListener('change',e=>{
  if(e.target.matches('[data-wiki-era]')){view.era=e.target.value;void render()}
  if(e.target.matches('[data-wiki-kind]')){view.kind=e.target.value;void render()}
 });
 document.addEventListener('keydown',e=>{if(e.key==='Enter'&&e.target.matches('[data-wiki-search]')){clearTimeout(searchTimer);void render(true)}});
}
let searchTimer=0;
function scheduleSearch(){clearTimeout(searchTimer);searchTimer=setTimeout(()=>void render(true),220)}

function open(page,arg=''){
 if(page==='back'){const prev=trail.pop();if(prev)Object.assign(view,prev,{scroll:0});else{view.page='home';view.arg=''}void render();return}
 trail.push({page:view.page,arg:view.arg,query:view.query,era:view.era,kind:view.kind});if(trail.length>40)trail.shift();
 if(page!==view.page){view.query='';view.kind='all'}
 view.page=page;view.arg=arg;void render();
}
export function studioWikiOpen(page='home',arg=''){view.page=page;view.arg=arg;trail.length=0}

const SECTIONS=[['home','Home'],['finder','Booster finder'],['duelists','Duelists'],['packs','Boosters'],['relics','Relics'],['opponents','Opponents'],['modes','Game modes'],['eras','Eras'],['foils','Foils']];

export async function studioWikiRender(){
 const keepFocus=arguments[0]===true;
 if(!data){wikiShell(L('Wiki'),`<div class="wiki-loading" data-no-i18n>${esc(L('Loading the wiki…'))}</div>`,'','studio-wiki-page');
  try{await load()}catch(e){wikiShell(L('Wiki'),`<p class="wiki-error">${esc(e.message||e)}</p>`,'','studio-wiki-page');return}
  if(!wikiShown())return}
 await render(keepFocus);
}
async function render(keepFocus=false){
 if(!wikiShown())return;
 if(!data){await studioWikiRender();return}
 const focus=keepFocus&&document.activeElement?.matches?.('[data-wiki-search]')?document.activeElement.selectionStart:null;
 const body=await pageBody();
 const nav=`<nav class="wiki-nav" aria-label="Wiki">${SECTIONS.map(([k,label])=>`<button data-wiki-go="${k}" class="${view.page===k?'primary':''}">${esc(L(label))}</button>`).join('')}
  ${data.mods.mods.filter(m=>!m.hidden).length?`<h4>${esc(L('Mods'))}</h4>${data.mods.mods.filter(m=>!m.hidden).map(m=>`<button data-wiki-go="mod" data-wiki-arg="${esc(m.id)}" class="${view.page==='mod'&&view.arg===m.id||view.page==='modpage'&&view.arg.startsWith(m.id+'/')?'primary':''}">${m.official?'<i class="wiki-star" aria-hidden="true">★</i>':''}${esc(m.manifest.name||m.id)}</button>`).join('')}`:''}</nav>`;
 const tools=trail.length?`<button class="wiki-back" data-wiki-go="back">← ${esc(L('Back'))}</button>`:'';
 wikiShell(L('Wiki'),`<div class="wiki-layout" data-no-i18n>${nav}<article class="panel wiki-article">${tools}${body}</article></div>`,'','studio-wiki-page');
 if(focus!==null){const input=document.querySelector('[data-wiki-search]');if(input){input.focus();try{input.setSelectionRange(focus,focus)}catch{}}}
 await hydrate();
}

async function pageBody(){
 switch(view.page){
  case 'finder':return finderPage();
  case 'card':return finderPage(Number(view.arg));
  case 'duelists':return duelistList(true);
  case 'opponents':return duelistList(false);
  case 'duelist':return duelistPage(Number(view.arg));
  case 'packs':return packList();
  case 'pack':return packPage(view.arg);
  case 'relics':return relicList();
  case 'relic':return relicPage(view.arg);
  case 'modes':return modesPage();
  case 'eras':return erasPage();
  case 'foils':return foilsPage();
  case 'mod':return modPage(view.arg);
  case 'modpage':return modWikiPage(view.arg);
  default:return homePage();
 }
}

// ---- Pieces ----------------------------------------------------------------------------------------------------------
const searchBox=(placeholder)=>`<div class="wiki-search"><input type="search" data-wiki-search value="${esc(view.query)}" placeholder="${esc(placeholder)}" autocomplete="off"></div>`;
const eraSelect=()=>data.eras.length>1?`<label class="wiki-filter">${esc(L('Era'))}<select data-wiki-era><option value="all">${esc(L('All eras'))}</option>${data.eras.map(e=>`<option value="${e.index}" ${String(e.index)===view.era?'selected':''}>${esc(e.name)}</option>`).join('')}</select></label>`:'';
const eraOk=e=>view.era==='all'||String(e)===view.era;
const eraTag=e=>`<span class="wiki-era wiki-era-${Number(e)||0}">${esc(eraName(e))}</span>`;
const cardTile=(id,extra='')=>{const c=api.card(Number(id));if(!c)return '';return `<button class="wiki-card" data-wiki-card="${c.id}" title="${esc(c.name)}"><img loading="lazy" src="${cardImg(c.id)}" alt=""><span>${esc(c.name)}</span>${extra}</button>`};
const packTile=p=>`<button class="wiki-tile wiki-pack-tile" data-wiki-go="pack" data-wiki-arg="${esc(p.id)}"><img loading="lazy" src="${packImage(p)}" alt=""><span>${esc(p.name)}</span>${eraTag(p.era)}</button>`;
const duelistTile=c=>`<button class="wiki-tile wiki-duelist-tile" data-wiki-go="duelist" data-wiki-arg="${c.index}" style="--duelist-color:${esc(c.color||'#8aa')}"><img loading="lazy" src="${sprite(c)}" alt=""><span>${esc(c.name)}</span>${eraTag(c.era)}</button>`;
const relicArt=r=>{const art=api.content().artifactInfo?.[r.key]?.art||r.art;return relicArtwork(relicImage(art),'loading="lazy"')};
const relicTile=r=>`<button class="wiki-tile wiki-relic-tile" data-wiki-go="relic" data-wiki-arg="${esc(r.key)}"><div class="wiki-relic-art">${relicArt(r)}</div><span>${esc(r.name)}</span></button>`;
const relicLink=key=>{const r=data.relicByKey[key];return r?`<button class="wiki-link" data-wiki-go="relic" data-wiki-arg="${esc(key)}">${esc(r.name)}</button>`:esc(key)};
const packLink=id=>{const p=data.packById[id];return p?`<button class="wiki-link" data-wiki-go="pack" data-wiki-arg="${esc(id)}">${esc(p.name)}</button>`:''};
const duelistLink=i=>{const c=data.charByIndex[i];return c?`<button class="wiki-link" data-wiki-go="duelist" data-wiki-arg="${c.index}">${esc(c.name)}</button>`:''};
const grid=(items,cls='')=>items.length?`<div class="wiki-grid ${cls}">${items.join('')}</div>`:`<p class="wiki-empty">${esc(L('No results.'))}</p>`;
const q=()=>view.query.trim().toLowerCase();
const fact=(label,value)=>value?`<div class="wiki-fact"><dt>${esc(L(label))}</dt><dd>${value}</dd></div>`:'';

// ---- Home ------------------------------------------------------------------------------------------------------------
function homePage(){
 const s=q();
 let results='';
 if(s){
  const cards=[...data.where.keys()].filter(n=>n.includes(s)).slice(0,12).map(n=>data.where.get(n)[0].id);
  const chars=data.characters.filter(c=>c.name.toLowerCase().includes(s)).slice(0,12);
  const packs=data.packs.filter(p=>p.name.toLowerCase().includes(s)).slice(0,12);
  const relics=data.relics.filter(r=>r.name.toLowerCase().includes(s)).slice(0,12);
  results=`${cards.length?`<h3>${esc(L('Booster finder'))}</h3>`+grid(cards.map(id=>`<button class="wiki-card" data-wiki-go="card" data-wiki-arg="${id}"><img loading="lazy" src="${cardImg(id)}" alt=""><span>${esc(api.card(id)?.name)}</span></button>`),'wiki-cards'):''}
   ${chars.length?`<h3>${esc(L('Duelists'))}</h3>`+grid(chars.map(duelistTile)):''}${packs.length?`<h3>${esc(L('Boosters'))}</h3>`+grid(packs.map(packTile)):''}
   ${relics.length?`<h3>${esc(L('Relics'))}</h3>`+grid(relics.map(relicTile)):''}${!cards.length&&!chars.length&&!packs.length&&!relics.length?`<p class="wiki-empty">${esc(L('No results.'))}</p>`:''}`;
 }
 const count=(n,w)=>`<b>${n}</b> ${esc(L(w))}`;
 const playable=data.characters.filter(c=>c.playable).length;
 const sections=SECTIONS.slice(1).map(([k,label])=>`<button class="wiki-section-tile wiki-section-${k}" data-wiki-go="${k}"><b>${esc(L(label))}</b></button>`).join('');
 const mods=data.mods.mods.filter(m=>!m.hidden).map(m=>`<button class="wiki-mod-tile${m.official?' official':''}" data-wiki-go="mod" data-wiki-arg="${esc(m.id)}" data-wiki-cover="${esc(m.id)}"><span class="wiki-mod-cover"></span><b>${m.official?'★ ':''}${esc(m.manifest.name||m.id)}</b><small>${esc(m.pages.meta?.summary||m.manifest.description||'')}</small></button>`).join('');
 return `<div class="wiki-hero"><h2>${esc(L('Wiki'))}</h2><p>${esc(L('Every card, every booster, every duelist and every relic of your game and your mods.'))}</p>
  <p class="wiki-counts">${count(data.where.size,'cards')} · ${count(data.packs.length,'packs')} · ${count(playable,'duelists')} · ${count(data.relics.length,'relics')}</p>${searchBox(L('Search the wiki'))}</div>
  ${results||`<div class="wiki-sections">${sections}</div>${mods?`<h3>${esc(L('Mods'))}</h3><div class="wiki-mods">${mods}</div>`:''}`}`;
}

// ---- Booster finder --------------------------------------------------------------------------------------------------
function suggestions(){
 const s=q();if(!s)return [];
 const starts=[],has=[];
 for(const name of data.where.keys()){if(name.startsWith(s))starts.push(name);else if(name.includes(s))has.push(name);if(starts.length>=40)break}
 return [...starts.sort(),...has.sort()].slice(0,40).map(n=>data.where.get(n)[0].id);
}
function finderPage(id){
 const head=`<h2>${esc(L('Booster finder'))}</h2><p class="wiki-lead">${esc(L('Search a card and see every booster that holds it, with its rarity, chance and era.'))}</p>${searchBox(L('Type a card name'))}`;
 if(!id||view.query&&view.page==='finder'){
  const list=suggestions();
  return head+(view.query?grid(list.map(cid=>{const rows=data.where.get(api.card(cid).name.toLowerCase())||[];const best=[...rows].sort((a,b)=>rarityRank(a.rarity)-rarityRank(b.rarity))[0];
   return `<button class="wiki-card" data-wiki-go="card" data-wiki-arg="${cid}"><img loading="lazy" src="${cardImg(cid)}" alt=""><span>${esc(api.card(cid).name)}</span><small>${rows.length} ${esc(L('packs'))}${best?` · <i class="${rarityClass(best.rarity)}">${esc(best.rarity)}</i>`:''}</small></button>`}),'wiki-cards'):'');
 }
 return head+`<div class="wiki-finder-result" data-wiki-finder="${id}"><p class="wiki-loading">…</p></div>`;
}
async function finderMarkup(id){
 const c=api.card(id);if(!c||cardHidden(id))return `<p class="wiki-empty">${esc(L('No results.'))}</p>`;
 const packs=data.packs.map(p=>p.id);
 const res=await api.command('studio-wiki-card',{id,packs});
 const rows=res.packs.filter(r=>data.packById[r.pack]).sort((a,b)=>(b.chance||0)-(a.chance||0)||a.era-b.era);
 const decks=(api.content().preconstructedDecks||[]).filter(d=>(d.cards||[]).some(x=>api.card(x)?.name===c.name));
 const table=rows.length?`<table class="wiki-table wiki-finder-table"><thead><tr><th>${esc(L('Pack'))}</th><th>${esc(L('Rarity'))}</th><th>${esc(L('Chance per pack'))}</th><th>${esc(L('Era'))}</th></tr></thead><tbody>${rows.map(r=>{const p=data.packById[r.pack],all=(p.owners||[]).map(i=>data.charByIndex[i]).filter(Boolean).sort((a,b)=>b.playable-a.playable),owners=all.slice(0,3);
  return `<tr><td><button class="wiki-pack-row" data-wiki-go="pack" data-wiki-arg="${esc(p.id)}"><img loading="lazy" src="${packImage(p)}" alt=""><span>${esc(p.name)}${owners.length?`<small>${esc(L('Character pack of'))} ${owners.map(o=>esc(o.name)).join(', ')}${all.length>3?` +${all.length-3}`:''}</small>`:''}${p.lock?`<small class="wiki-lock">🔒 ${esc(p.lock)}</small>`:''}</span></button>${modBadge(ownerOf('packOwner',p.id))}</td>
   <td><i class="${rarityClass(r.rarity)}">${esc(r.rarity)}</i></td><td><b>${pct(r.chance)}</b><small>${esc(oneIn(r.chance))}</small></td><td>${eraTag(r.era)}</td></tr>`}).join('')}</tbody></table>`:`<p class="wiki-empty">${esc(L('Not in any booster.'))}</p>`;
 const opp=res.opponents?.length?`<h4>${esc(L('Played by'))}</h4><div class="wiki-chips">${[...new Map(res.opponents.map(o=>[o.name,o])).values()].map(o=>`<span class="wiki-chip"><img loading="lazy" src="${assetURL('assets/'+o.sprite)}" alt="">${esc(o.name)}</span>`).join('')}</div>`:'';
 const deck=decks.length?`<h4>${esc(L('Starter and Structure Decks'))}</h4><div class="wiki-chips">${decks.map(d=>`<span class="wiki-chip">${esc(d.name)}</span>`).join('')}</div>`:'';
 return `<div class="wiki-finder-card"><button class="wiki-card big" data-wiki-card="${c.id}"><img src="${cardImg(c.id)}" alt=""></button><div><h3>${esc(c.name)}</h3>${modBadge(ownerOf('cardOwner',c.id))}<p class="wiki-hint">${esc(L('The chance is how often a pack holds the card.'))}</p></div></div>${table}${deck}${opp}`;
}
// From a card's inspection anywhere outside duels: the finder in a dialog.
async function finderDialog(id){
 api.dialog(L('Where to get it'),`<div class="studio-wiki-dialog" data-no-i18n><p class="wiki-loading">${esc(L('Loading the wiki…'))}</p></div>`);
 try{await load();const box=document.querySelector('.studio-wiki-dialog');if(box)box.innerHTML=await finderMarkup(id)}
 catch(e){const box=document.querySelector('.studio-wiki-dialog');if(box)box.textContent=String(e.message||e)}
}
export const studioWikiCardButton=id=>`<button class="studio-wiki-card-button" data-studio-wiki-card="${Number(id)}">${esc(L('Where to get it'))}</button>`;

// ---- Duelists and opponents --------------------------------------------------------------------------------------------
function duelistList(playable){
 const s=q(),rows=data.characters.filter(c=>c.playable===playable&&eraOk(c.era)&&(!s||c.name.toLowerCase().includes(s)));
 const lines=playable?`<details class="wiki-lines"><summary>${esc(L('Unlock lines'))}</summary><ul>${data.characters.filter(c=>c.playable&&eraOk(c.era)).map(c=>`<li>${duelistLink(c.index)}: ${esc(c.unlock||L('Available from the beginning'))}</li>`).join('')}</ul></details>`:'';
 return `<h2>${esc(L(playable?'Duelists':'Opponents'))}</h2><div class="wiki-toolbar">${searchBox(L('Search'))}${eraSelect()}</div>${lines}${grid(rows.map(duelistTile))}`;
}
function duelistPage(i){
 const c=data.charByIndex[i];if(!c)return `<p class="wiki-empty">${esc(L('No results.'))}</p>`;
 const pack=data.packById[c.pack];
 const sig=(c.cards||[]).map(n=>{const k=String(n).toLowerCase();const hit=data.where.get(k);const id=hit?hit[0].id:(api.content().cards||[]).find(x=>x.name.toLowerCase()===k)?.id;return id?cardTile(id):''}).filter(Boolean);
 return `<div class="wiki-profile" style="--duelist-color:${esc(c.color||'#8aa')}"><img class="wiki-portrait" src="${sprite(c)}" alt=""><div>
  <h2>${esc(c.name)}</h2><p>${eraTag(c.era)} ${c.playable?`<span class="wiki-chip">${esc(L('Playable'))}</span>`:`<span class="wiki-chip">${esc(L('Only opponent'))}</span>`} ${modBadge(ownerOf('charOwner',c.name))}</p>
  <dl class="wiki-facts">${c.playable?fact('Unlock',esc(c.unlock||L('Available from the beginning'))+(c.unlocked?` <span class="wiki-ok">✓ ${esc(L('Unlocked'))}</span>`:'')):''}${fact('Theme',esc(c.theme))}${fact('Bonus',esc(c.bonus))}
  ${c.playable?fact('Starting relic',relicLink(c.starting_relic)):''}${fact('Character pack',pack?packLink(pack.id):'')}${c.playable?fact('Starting packs',[...new Set(c.starting_packs)].map(packLink).filter(Boolean).join(', ')):''}</dl></div></div>
  ${sig.length?`<h3>${esc(L('Signature cards'))}</h3>${grid(sig,'wiki-cards')}`:''}${pack?`<h3>${esc(L('Character pack'))}</h3>${grid([packTile(pack)])}`:''}`;
}

// ---- Boosters ----------------------------------------------------------------------------------------------------------
function packList(){
 const s=q();
 const rows=data.packs.filter(p=>eraOk(p.era)&&(view.kind==='all'||(view.kind==='character')===(p.owners.length>0||p.draft))&&(!s||p.name.toLowerCase().includes(s)||Object.keys(p.cards).some(id=>api.card(Number(id))?.name.toLowerCase().includes(s))));
 return `<h2>${esc(L('Boosters'))}</h2><div class="wiki-toolbar">${searchBox(L('Search'))}${eraSelect()}<label class="wiki-filter"><select data-wiki-kind>${[['all','All'],['booster','Booster packs'],['character','Character packs']].map(([v,l])=>`<option value="${v}" ${view.kind===v?'selected':''}>${esc(L(l))}</option>`).join('')}</select></label></div>${grid(rows.map(packTile))}`;
}
function packPage(id){
 const p=data.packById[id];if(!p)return `<p class="wiki-empty">${esc(L('No results.'))}</p>`;
 const groups=new Map();
 for(const [cid,r] of Object.entries(p.cards)){if(!api.card(Number(cid)))continue;if(!groups.has(r))groups.set(r,[]);groups.get(r).push(Number(cid))}
 const sections=[...groups.entries()].sort((a,b)=>rarityRank(a[0])-rarityRank(b[0])).map(([r,ids])=>`<h3><i class="${rarityClass(r)}">${esc(r)}</i> <small>${ids.length}</small></h3>${grid(ids.sort((a,b)=>api.card(a).name.localeCompare(api.card(b).name)).map(cid=>cardTile(cid)),'wiki-cards')}`).join('');
 const owners=p.owners.map(i=>data.charByIndex[i]).filter(Boolean);
 return `<div class="wiki-profile"><img class="wiki-pack-image" src="${packImage(p)}" alt=""><div><h2>${esc(p.name)}</h2><p>${eraTag(p.era)} ${modBadge(ownerOf('packOwner',p.id))}</p>
  <dl class="wiki-facts">${fact('Cards',String(Object.keys(p.cards).length))}${fact('Character pack of',owners.map(o=>duelistLink(o.index)).join(', '))}${p.slots?fact('Slot booster','✓'):''}${fact('Unlock',esc(p.lock))}${p.date?fact('Released',esc(p.date)):''}</dl>
  <button class="primary" data-wiki-odds="${esc(p.id)}">${esc(L('Exact odds'))}</button></div></div>${sections}`;
}

// ---- Relics ------------------------------------------------------------------------------------------------------------
function relicList(){
 const s=q(),rows=data.relics.filter(r=>!s||r.name.toLowerCase().includes(s)||String(r.desc).toLowerCase().includes(s));
 return `<h2>${esc(L('Relics'))}</h2><div class="wiki-toolbar">${searchBox(L('Search'))}</div><p class="wiki-hint">${esc(L('Relic fusions are a secret until you fuse them once.'))}</p>${grid(rows.sort((a,b)=>a.name.localeCompare(b.name)).map(relicTile),'wiki-relics')}`;
}
function relicPage(key){
 const r=data.relicByKey[key];if(!r)return `<p class="wiki-empty">${esc(L('No results.'))}</p>`;
 const spoil=(html,known)=>known?html:`<span class="wiki-spoiler" data-wiki-spoiler tabindex="0" title="${esc(L('Show spoiler'))}"><span>${html}</span><em>${esc(L('Show spoiler'))}</em></span>`;
 const from=r.pieces.length?spoil(r.pieces.map(relicLink).join(' + '),r.discovered):'';
 const into=r.into.map(k=>spoil(relicLink(k),data.relicByKey[k]?.discovered)).join(', ');
 const users=data.characters.filter(c=>c.playable&&c.starting_relic===key);
 return `<div class="wiki-profile"><div class="wiki-relic-art big">${relicArt(r)}</div><div><h2>${esc(r.name)}</h2><p>${modBadge(ownerOf('relicOwner',key))}${r.fused?` <span class="wiki-chip">Fusion</span>`:''}</p>
  <p class="wiki-relic-text">${esc(r.desc)}</p><dl class="wiki-facts">${fact('Price',r.price?esc(r.price)+' 🪙':'')}${fact('Fuses from',from)}${fact('Part of',into)}${fact('Unlock',esc(r.lock))}${fact('Starting relic',users.map(c=>duelistLink(c.index)).join(', '))}</dl></div></div>`;
}

// ---- Modes, eras, foils (written pages) ---------------------------------------------------------------------------------
const TEXT={
 en:{
  modes:`<h2>Game modes</h2>
   <section class="wiki-box"><h3>Run</h3><p>Pick a duelist and play a run of duels. Between duels you open boosters, buy cards and relics in the shop and build your deck from your pool. Every third duel is a boss. A run is won after the last boss.</p></section>
   <section class="wiki-box"><h3>Free Duels</h3><p>Any deck against any opponent with any relics. Nothing is saved. Your unlocked foils show on your cards.</p></section>
   <section class="wiki-box"><h3>Watch CPU duel and Shadow Betting</h3><p>Two opponents duel each other; in Shadow Betting you bet on the winner.</p></section>`,
  eraMode:`<section class="wiki-box era"><h3>Era Mode: the Era Journey</h3><p>Pick a Duel Monsters duelist and choose "Era Journey". The Vagabund takes over their packs and cards and picks 1 of 3 relics. After every 9 duels, follow one of 3 duelists of the next era (their starting cards and a character pack) or stay (a free character pack). The journey opens the eras by itself. Relics are only sold after boss duels. The run ends after the last installed era.</p></section>`,
  eras:`<h2>Eras</h2><p>A run plays the era of its duelist and every earlier one: the past always exists, the future only once you live it. Opponents, shop packs, single cards and character packs of later eras stay locked.</p>
   <section class="wiki-box"><h3>Era relics</h3><p>In a standard run the era relics open later eras one after another and in order. Each <b>Era Gate</b> opens the opponents, packs and cards of one era. A run's gates fuse into Era Gate, and Era Gate + Duelist's Catalogue fuse into <b>Time Traveler</b>, which also sells character packs of later eras.</p></section>`,
  foils:`<h2>Foils</h2><p>Every card you pull can come as a foil. Card rarity (Common to Ultra Rare) and foil are separate: each copy rolls its own foil from its card rarity. Every foil you pull in a run is unlocked for that card for good and shows in Collection › Cards and in the 3D viewer.</p>`,
 },
 de:{
  modes:`<h2>Spielmodi</h2>
   <section class="wiki-box"><h3>Run</h3><p>Wähle einen Duellanten und spiele einen Run aus mehreren Duellen. Zwischen den Duellen öffnest du Booster, kaufst Karten und Relikte im Shop und baust dein Deck aus deinem Pool. Jedes dritte Duell ist ein Boss. Ein Run ist nach dem letzten Boss gewonnen.</p></section>
   <section class="wiki-box"><h3>Freie Duelle</h3><p>Jedes Deck gegen jeden Gegner mit beliebigen Relikten. Nichts wird gespeichert. Deine freigeschalteten Foils sind auf deinen Karten zu sehen.</p></section>
   <section class="wiki-box"><h3>CPU-Duell ansehen und Shadow Betting</h3><p>Zwei Gegner duellieren sich, beim Shadow Betting wettest du auf den Sieger.</p></section>`,
  eraMode:`<section class="wiki-box era"><h3>Era Mode: die Ära-Reise</h3><p>Wähle einen Duellanten aus Duel Monsters und dann „Era Journey“. Der Vagabund übernimmt seine Packs und Karten und wählt 1 von 3 Relikten. Nach jeweils 9 Duellen folgst du einem von 3 Duellanten der nächsten Ära (seine Startkarten und ein Charakter-Pack) oder bleibst (ein Charakter-Pack gratis). Die Reise öffnet die Ären selbst. Relikte gibt es nur nach Boss-Duellen zu kaufen. Der Run endet nach der letzten installierten Ära.</p></section>`,
  eras:`<h2>Ären</h2><p>Ein Run spielt die Ära seines Duellanten und alle früheren: Die Vergangenheit gibt es immer, die Zukunft erst, wenn man sie erlebt. Gegner, Shop-Packs, Einzelkarten und Charakter-Packs späterer Ären bleiben gesperrt.</p>
   <section class="wiki-box"><h3>Ära-Relikte</h3><p>In einem normalen Run öffnen die Ära-Relikte spätere Ären, eine nach der anderen und in Reihenfolge. Jedes <b>Era Gate</b> (Ära-Tor) öffnet Gegner, Packs und Karten einer Ära. Die Tore eines Runs fusionieren zum Era Gate, und Era Gate + Duelist's Catalogue fusionieren zum <b>Time Traveler</b>, der auch Charakter-Packs späterer Ären verkauft.</p></section>`,
  foils:`<h2>Foils</h2><p>Jede Karte, die du ziehst, kann als Foil kommen. Kartenrarität (Common bis Ultra Rare) und Foil sind getrennt: Jede Kopie würfelt ihr Foil anhand ihrer Kartenrarität aus. Jedes Foil, das du in einem Run ziehst, wird für die Karte dauerhaft freigeschaltet und erscheint unter Sammlung › Karten und im 3D-Viewer.</p>`,
 },
};
const T=k=>(TEXT[lang()]||TEXT.en)[k]||TEXT.en[k];
function modesPage(){
 const era=data.mods.mods.some(m=>m.id==='era_mode_by_sairox');
 return T('modes')+(era?T('eraMode'):'');
}
function erasPage(){
 const rows=data.eras.map(e=>{const duelists=data.characters.filter(c=>c.playable&&c.era===e.index).length,opponents=data.characters.filter(c=>!c.playable&&c.era===e.index).length,packs=data.packs.filter(p=>p.era===e.index).length;
  return `<tr><td>${eraTag(e.index)}</td><td>${duelists}</td><td>${opponents}</td><td>${packs}</td></tr>`}).join('');
 const relics=['era_gate','time_traveler'].filter(k=>data.relicByKey[k]);
 return T('eras')+`<table class="wiki-table"><thead><tr><th>${esc(L('Era'))}</th><th>${esc(L('Duelists'))}</th><th>${esc(L('Opponents'))}</th><th>${esc(L('Boosters'))}</th></tr></thead><tbody>${rows}</tbody></table>${relics.length?grid(relics.map(k=>relicTile(data.relicByKey[k])),'wiki-relics'):''}`;
}
const FOILS=[['N','Normal','—'],['R','Rare','Rare cards; 75% of Super Rares'],['SR','Super Rare','20% of Super Rares, 55% of Ultra Rares'],['UR','Ultra Rare','5% of Super Rares, 30% of Ultra Rares'],['ScR','Secret Rare','10% of Ultra Rares, a rainbow that loops'],['UtR','Ultimate Rare','4% of Ultra Rares: gold frame, gold artwork, gold sparkles'],['GR','Ghost Rare','1% of Ultra Rares, only in the last slot: ice-white artwork']];
function foilsPage(){
 return T('foils')+`<table class="wiki-table"><thead><tr><th></th><th>Foil</th><th>${esc(L('Chance per pack'))}</th></tr></thead><tbody>${FOILS.map(([k,n,d])=>`<tr><td><b class="wiki-foil wiki-foil-${k.toLowerCase()}">${k}</b></td><td>${esc(n)}</td><td>${esc(d)}</td></tr>`).join('')}</tbody></table>`;
}

// ---- Mods ------------------------------------------------------------------------------------------------------------
function modPage(id){
 const m=data.mods.mods.find(x=>x.id===id);if(!m||m.hidden)return `<p class="wiki-empty">${esc(L('No results.'))}</p>`;
 const a=m.adds,mf=m.manifest;
 const chars=a.chars.map(n=>data.characters.find(c=>c.name===n)).filter(Boolean);
 const packs=a.packs.map(p=>data.packById[p]).filter(Boolean);
 const relics=a.relics.map(k=>data.relicByKey[k]).filter(Boolean);
 const log=Array.isArray(mf.changelog)?mf.changelog.slice(0,3).map(v=>`<li><b>${esc(v.version)}</b>${v.date?` <small>${esc(v.date)}</small>`:''}<ul>${(v.notes||[]).map(n=>`<li>${esc(n)}</li>`).join('')}</ul></li>`).join(''):'';
 const pages=m.pages.map(p=>`<button class="wiki-page-link" data-wiki-go="modpage" data-wiki-arg="${esc(m.id+'/'+p.slug)}">${esc(p.title)}</button>`).join('');
 return `<div class="wiki-mod-hero" data-wiki-cover="${esc(m.id)}"><span class="wiki-mod-cover"></span><div><h2>${m.official?'<i class="wiki-star">★</i> ':''}${esc(mf.name||m.id)}</h2>
  <p>${m.official?`<span class="wiki-badge official">${esc(L('Official'))}</span> `:''}${mf.version?`${esc(L('Version'))} ${esc(mf.version)}`:''}${mf.author?` · ${esc(L('Author'))}: ${esc(mf.author)}`:''}</p><p>${esc(mf.description||'')}</p></div></div>
  ${pages?`<h3>${esc(L('Pages'))}</h3><div class="wiki-page-links">${pages}</div>`:''}
  <h3>${esc(L('This mod adds'))}</h3><p class="wiki-counts"><b>${a.cards.length}</b> ${esc(L('cards'))} · <b>${packs.length}</b> ${esc(L('packs'))} · <b>${chars.length}</b> ${esc(L('duelists'))} · <b>${relics.length}</b> ${esc(L('relics'))}</p>
  ${chars.filter(c=>c.playable).length?`<h4>${esc(L('Duelists'))}</h4>${grid(chars.filter(c=>c.playable).map(duelistTile))}`:''}
  ${packs.length?`<h4>${esc(L('Boosters'))}</h4>${grid(packs.map(packTile))}`:''}
  ${relics.length?`<h4>${esc(L('Relics'))}</h4>${grid(relics.map(relicTile),'wiki-relics')}`:''}
  ${chars.filter(c=>!c.playable).length?`<h4>${esc(L('Opponents'))}</h4>${grid(chars.filter(c=>!c.playable).map(duelistTile))}`:''}
  ${log?`<h3>${esc(L('Changelog'))}</h3><ul class="wiki-changelog">${log}</ul>`:''}`;
}
async function modWikiPage(arg){
 const cut=arg.indexOf('/'),m=data.mods.mods.find(x=>x.id===arg.slice(0,cut));const page=m?.pages.find(p=>p.slug===arg.slice(cut+1));
 if(!page)return `<p class="wiki-empty">${esc(L('No results.'))}</p>`;
 const text=await pageText(m.files,page);
 const others=m.pages.length>1?`<nav class="wiki-page-links small">${m.pages.map(p=>`<button class="wiki-page-link${p===page?' primary':''}" data-wiki-go="modpage" data-wiki-arg="${esc(m.id+'/'+p.slug)}">${esc(p.title)}</button>`).join('')}</nav>`:'';
 return `<p class="wiki-crumb"><button class="wiki-link" data-wiki-go="mod" data-wiki-arg="${esc(m.id)}">${m.official?'★ ':''}${esc(m.manifest.name||m.id)}</button></p>${others}<div class="wiki-md">${markdown(text,{mod:m,base:page.files.en?.replace(/[^/]+$/,'')||'wiki/'})}</div>`;
}

// ---- Markdown (a safe subset) ------------------------------------------------------------------------------------------
// # ## ### headings, paragraphs, **bold**, *italic*, `code`, lists (- and 1.), > quotes, ---, | tables |,
// [text](https://…) and [text](wiki:packs) links, ![caption](media/picture.png|.gif|.webp|.mp4|.webm), and blocks:
// {{card:ID}} {{cards:ID,ID}} {{pack:ID}} {{duelist:Name}} {{relic:key}}.
function inline(s,ctx){
 let out=esc(s);
 out=out.replace(/`([^`]+)`/g,'<code>$1</code>').replace(/\*\*([^*]+)\*\*/g,'<b>$1</b>').replace(/(^|[^*])\*([^*]+)\*/g,'$1<i>$2</i>');
 out=out.replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g,(_,alt,src)=>media(src,alt,ctx));
 out=out.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g,(_,text,href)=>{
  const h=href.replace(/&amp;/g,'&');
  const w=/^wiki:(\w+)(?::(.+))?$/.exec(h);if(w)return `<button class="wiki-link" data-wiki-go="${esc(w[1])}" data-wiki-arg="${esc(w[2]||'')}">${text}</button>`;
  if(/^https:\/\//.test(h))return `<a href="${esc(h)}" target="_blank" rel="noopener noreferrer">${text}</a>`;
  return text;
 });
 out=out.replace(/\{\{(\w+):([^}]+)\}\}/g,(_,kind,v)=>block(kind,v.replace(/&amp;/g,'&').replace(/&#39;/g,"'").replace(/&quot;/g,'"'),true));
 return out;
}
function media(src,alt,ctx){
 const path=(src.startsWith('wiki/')?src:ctx.base+src).replace(/\/\.\//g,'/').replace(/^\.\//,'');
 const id='m'+Math.random().toString(36).slice(2,9);
 ctx.pending=ctx.pending||[];ctx.pending.push({id,path});
 const cap=alt?`<figcaption>${alt}</figcaption>`:'';
 return isVideo(path)?`<figure class="wiki-media"><video data-wiki-media="${id}" data-wiki-mod="${esc(ctx.mod.id)}" data-wiki-path="${esc(path)}" autoplay loop muted playsinline controls></video>${cap}</figure>`
  :`<figure class="wiki-media"><img data-wiki-media="${id}" data-wiki-mod="${esc(ctx.mod.id)}" data-wiki-path="${esc(path)}" alt="${alt}">${cap}</figure>`;
}
function block(kind,value,inlineOnly=false){
 const v=value.trim();
 if(kind==='card'){const c=api.card(Number(v))||(api.content().cards||[]).find(x=>x.name.toLowerCase()===v.toLowerCase());return c&&!cardHidden(c.id)?`<span class="wiki-inline-cards">${cardTile(c.id)}</span>`:''}
 if(kind==='cards')return `<span class="wiki-inline-cards">${v.split(',').map(x=>{const c=api.card(Number(x.trim()))||(api.content().cards||[]).find(y=>y.name.toLowerCase()===x.trim().toLowerCase());return c&&!cardHidden(c.id)?cardTile(c.id):''}).join('')}</span>`;
 if(kind==='pack'){const p=data.packById[v];return p?`<span class="wiki-inline-tiles">${packTile(p)}</span>`:''}
 if(kind==='duelist'){const c=data.characters.find(x=>x.name.toLowerCase()===v.toLowerCase()||String(x.index)===v);return c?`<span class="wiki-inline-tiles">${duelistTile(c)}</span>`:''}
 if(kind==='relic'){const r=data.relicByKey[v]||data.relics.find(x=>x.name.toLowerCase()===v.toLowerCase());return r?`<span class="wiki-inline-tiles">${relicTile(r)}</span>`:''}
 return '';
}
export function markdown(text,ctx){
 const lines=String(text||'').replace(/\r/g,'').split('\n');const out=[];let para=[],list=null,quote=[],table=[];
 const flush=()=>{if(para.length){out.push(`<p>${inline(para.join(' '),ctx)}</p>`);para=[]}if(list){out.push(`<${list.tag}>${list.items.map(i=>`<li>${inline(i,ctx)}</li>`).join('')}</${list.tag}>`);list=null}
  if(quote.length){out.push(`<blockquote>${inline(quote.join(' '),ctx)}</blockquote>`);quote=[]}
  if(table.length){const rows=table.filter(r=>!/^\|?\s*:?-{2,}/.test(r)).map(r=>r.replace(/^\||\|$/g,'').split('|').map(c=>c.trim()));const [head,...body]=rows;
   out.push(`<table class="wiki-table"><thead><tr>${head.map(c=>`<th>${inline(c,ctx)}</th>`).join('')}</tr></thead><tbody>${body.map(r=>`<tr>${r.map(c=>`<td>${inline(c,ctx)}</td>`).join('')}</tr>`).join('')}</tbody></table>`);table=[]}};
 for(const raw of lines){
  const line=raw.trimEnd();
  if(!line.trim()){flush();continue}
  let m;
  if((m=/^(#{1,4})\s+(.*)$/.exec(line))){flush();const n=Math.min(4,m[1].length+1);out.push(`<h${n}>${inline(m[2],ctx)}</h${n}>`);continue}
  if(/^(-{3,}|\*{3,})$/.test(line.trim())){flush();out.push('<hr>');continue}
  if((m=/^\s*\{\{(\w+):([^}]+)\}\}\s*$/.exec(line))){flush();out.push(`<div class="wiki-block">${block(m[1],m[2])}</div>`);continue}
  if((m=/^\s*!\[([^\]]*)\]\(([^)\s]+)\)\s*$/.exec(line))){flush();out.push(media(m[2],esc(m[1]),ctx));continue}
  if(line.trim().startsWith('|')){if(para.length||list||quote.length){const t=table;table=[];flush();table=t}table.push(line.trim());continue}
  if((m=/^\s*>\s?(.*)$/.exec(line))){if(para.length||list)flush();quote.push(m[1]);continue}
  if((m=/^\s*[-*]\s+(.*)$/.exec(line))){if(para.length||quote.length||list?.tag!=='ul')flush();list=list||{tag:'ul',items:[]};list.items.push(m[1]);continue}
  if((m=/^\s*\d+[.)]\s+(.*)$/.exec(line))){if(para.length||quote.length||list?.tag!=='ol')flush();list=list||{tag:'ol',items:[]};list.items.push(m[1]);continue}
  if(list||quote.length||table.length)flush();
  para.push(line.trim());
 }
 flush();return out.join('\n');
}

// After a page is drawn: media from the mods, mod covers, the finder's result.
async function hydrate(){
 for(const el of document.querySelectorAll('[data-wiki-media]')){
  const m=data.mods.mods.find(x=>x.id===el.dataset.wikiMod);if(!m)continue;
  const url=await mediaURL(m,el.dataset.wikiPath);if(url)el.src=url;else el.closest('figure')?.classList.add('missing');
 }
 for(const el of document.querySelectorAll('[data-wiki-cover]')){
  const m=data.mods.mods.find(x=>x.id===el.dataset.wikiCover);const cover=m?.pages?.meta?.cover;if(!cover)continue;
  const url=await mediaURL(m,cover);const box=el.querySelector('.wiki-mod-cover');if(url&&box){box.style.backgroundImage=`url("${url}")`;el.classList.add('has-cover')}
 }
 const box=document.querySelector('[data-wiki-finder]');
 if(box){const id=Number(box.dataset.wikiFinder);try{box.innerHTML=await finderMarkup(id)}catch(e){box.textContent=String(e.message||e)}}
}

// Tests and the Mod Maker's preview.
export const studioWikiTest={load:()=>load(),data:()=>data,reset:()=>{data=null;loading=null},view,finderMarkup:id=>finderMarkup(id)};

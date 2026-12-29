"""Version-pinned transformations for the native campaign and browser modules."""
from pathlib import Path
FILES=('deck-stacks.js','feedback-ui.js','mobile.css','reward-slots.js')
STATIC={'studio-foils.js':'text/javascript','studio-foil-circuit.svg':'image/svg+xml','studio-foil-galaxy.svg':'image/svg+xml'}

def bundle(files,r):
    files['studio_foils.py']=Path(__file__).with_name('studio_foils.py').read_text(encoding='utf8')
    s=files['campaign_expansion.py']
    s=r(s,' def load_run(slot=None):',' import studio_foils as foils\n def load_run(slot=None):')
    s=r(s,"        return r\n\n    def save(run: Run) -> None:\n", "        if r:\n            foils.normalize(r)\n            foils.recover_pending_rewards(r, g.BY_ID, card_rarity.ULTRA)\n        return r\n\n    def save(run: Run) -> None:\n        foils.normalize(run)\n")
    s=r(s,"  r.update(variant=variant,", "  foils.start_packs(r,signatures,pack_ids,packs,PACK_BY_ID,card_rarity.ULTRA)\n  r.update(variant=variant,")
    s=r(s,"r['pool']=sum(r['packs'],[])", "r['pool']=sum(r['packs'],[]);r['pool_foils']={}")
    # Full pool replacements discard old finish indexes. Appended, non-booster cards default to common.
    import re
    s,n=re.subn(r'^(\s*)run\[["\']pool["\']\]\s*=\s*main\s*\+\s*extra\b;?',lambda m:m.group(0).rstrip(';')+'\n'+m.group(1).lstrip('\n')+'run["pool_foils"] = {}',s,flags=re.M)
    if n!=2:r(s,"run['pool']=main+extra (2x)","")
    s=r(s,'  rng.shuffle(main_pairs)\n',"  rng.shuffle(main_pairs)\n  run['duel_foils']=foils.duel_rows(run,main_pairs,extra_pairs)\n")
    s=r(s,"  run['pool']+=obtained;run['purchased']", "  if item['kind']=='pack':foils.record_pack(run,len(run['pool']),PACK_BY_ID.get(item['id']),obtained,card_rarity.ULTRA)\n  elif item['kind']=='single':foils.record_singles(run,len(run['pool']),obtained,g.BY_ID,card_rarity.ULTRA)\n  run['pool']+=obtained;run['purchased']")
    s=r(s,"   _cards=buy(run,i,rng);", "   _start=len(run['pool']);_cards=buy(run,i,rng);")
    s=r(s,"   _out.append(dict(kind=run['shop'][i]['kind'],id=run['shop'][i]['id'],cards=_cards))", "   item=run['shop'][i]\n   _finishes=[foils.finish_at(run,_start+n) for n in range(len(_cards))]\n   _out.append(dict(kind=item['kind'],id=item['id'],cards=_cards,finishes=dict(zip(map(str,_cards),_finishes)),copy_finishes=_finishes))")
    files['campaign_expansion.py']=s
    s=files['mobile_backend.py']
    s=r(s,'return dict(registeredCards=cards,history=history,run=run,','return dict(studioFoilProtocol=2,registeredCards=cards,history=history,run=run,')
    s=r(s,"  # A mod's duel rules may pick Master Rule 2", "  from studio_foils import duel_marker\n  run['mobile_duel']['passives']+=duel_marker(run)\n  # A mod's duel rules may pick Master Rule 2")
    files['mobile_backend.py']=s
    s=files['reward_slots.py']
    s=r(s,"        indices=list(range(start, len(run['pool']))), pending=True)", "        indices=list(range(start, len(run['pool']))), pending=True)\n    import campaign,card_rarity\n    from studio_foils import record_rewards\n    record_rewards(run,source,start,campaign.BY_ID,card_rarity.ULTRA)")
    s=r(s,"    run['pool'][index] = card", "    import campaign,card_rarity\n    from studio_foils import replace_reward\n    replace_reward(run,index,card,campaign.BY_ID,card_rarity.ULTRA)\n    run['pool'][index] = card")
    s=r(s,"        run['pool']=main+extra", "        run['pool']=main+extra\n        run['pool_foils']={}")
    files['reward_slots.py']=s
    if 'tag_campaign.py' in files:
        s=files['tag_campaign.py']
        s=r(s,"            outgoing.append(\n                [\n                    (run[\"pool\"][i], deepcopy(mods.get(str(i))))\n                    for i in trade[\"offers\"][seat]", "            from studio_foils import finish_at\n            outgoing.append(\n                [\n                    (run[\"pool\"][i], deepcopy(mods.get(str(i))), finish_at(run, i))\n                    for i in trade[\"offers\"][seat]")
        # complete_trade keeps its own local dict named remap (old pool index -> new): import the foil helpers under other
        # names, or the import replaces that dict and every Tag trade fails at run['selected'] (Andi, 2026-12-19).
        s=r(s,"   run['pool']=[run['pool'][i] for i in kept];", "   from studio_foils import remap as studio_remap,set_finish as studio_set_finish\n   studio_remap(run,kept)\n   run['pool']=[run['pool'][i] for i in kept];")
        s=r(s,"   for cid,mod in outgoing[1-seat]:", "   for cid,mod,finish in outgoing[1-seat]:\n    studio_set_finish(run,len(run['pool']),finish)")
        s=r(s,"[cid for cid,_ in outgoing[1-seat]]", "[cid for cid,_,_ in outgoing[1-seat]]")
        files['tag_campaign.py']=s
    return files

def transform(name,s,r):
    if name=='deck-stacks.js':
        s=r(s,'const keyOf=(run,i)=>',"import {finishAt} from './studio-foils.js';\nconst keyOf=(run,i)=>")
        return r(s,':String(run.pool[i]);',':`${run.pool[i]}:${finishAt(run,i)}`;')
    if name=='feedback-ui.js':
        s="import {finishAt,foilButton} from './studio-foils.js';\n"+s
        return r(s,'export function deckCardMarkup(html, card, run, index, info) {','export function deckCardMarkup(html, card, run, index, info) {html=foilButton(html,finishAt(run,index));')
    if name=='engine.js':
        s="import {attachFoilObjects,readFoilObjects,readFoilMessage,foilForQuery} from './studio-foils.js';\n"+s
        s=r(s,'this.presentationDuel=(this.presentationDuel||0)+1;', 'this.presentationDuel=(this.presentationDuel||0)+1;this.studioFoilObjects=false;this.studioFoilMap=new Map();')
        s=r(s,'errorHandler:(type,text)=>{','errorHandler:(type,text)=>{if(readFoilMessage(this,text))return;')
        s=r(s,'this.core.startDuel(this.h);', 'this.core.startDuel(this.h);if(!tagTeams)attachFoilObjects(this,passives,deck,extra);')
        s=r(s,'sequence,type:this.data[card.code]?.type||0}', 'sequence,type:this.data[card.code]?.type||0,studioFoil:foilForQuery(this,player,location,sequence,card.code)}')
        s=r(s,'snapshot(){return {lp:this.lp','snapshot(){readFoilObjects(this);return {lp:this.lp')
        return s
    if name=='mobile.js':
        s="import {finishAt,foilButton,foilPicture,foilLayer,foilName,foilCheckMarkup,foilCount} from './studio-foils.js';\n"+s
        # Live, read-only check. The UI version and the Python protocol are independent;
        # a demo card does not get added to the pool or to any save.
        s=r(s,'<small class="title-version">v${esc(replayVersion)}</small>', '<small class="title-version">v${esc(replayVersion)} · Studio 0.8.1</small><button type="button" class="studio-foil-check-btn" data-studio-foil-check>Foil check</button>')
        s=r(s,'<div class="tools">${tools}${', "<div class=\"tools\">${['draft','shop'].includes(screen)?`<button type=\"button\" class=\"studio-foil-check-btn\" data-studio-foil-check>Foils: ${foilCount(state.run)}</button>`:''}${tools}${")
        s=r(s,'window.shadowTest={cloudSyncAsk,command,state:()=>state,', "document.addEventListener('click',e=>{if(!e.target.closest('[data-studio-foil-check]'))return;e.preventDefault();e.stopImmediatePropagation();const sample=(state.run?.pool||[]).find(id=>card(id))||content.cards[0]?.id;dialog('Foil check · Studio 0.8.1',foilCheckMarkup(state,content,screen,sample?image(sample):'',engine));},true);\n window.shadowTest={cloudSyncAsk,command,state:()=>state,")
        # All inventory tiles are styled by feedback-ui.js (including split and stacked views).
        # Deck editor: sort by the finish of each copy (Ghost first), then by card frame.
        s=r(s,'SORTS=["Newest","Default","Name","Type","Attribute","ATK","DEF","Level","Randomized","Oldest"];','SORTS=["Newest","Foil","Default","Name","Type","Attribute","ATK","DEF","Level","Randomized","Oldest"];')
        s=r(s,"if(draftSort==='Default')return base.sort(","if(draftSort==='Foil'){const rank=i=>['common','rare','super','ultra','secret','ultimate','ghost','divine'].indexOf(finishAt(state.run,i));return base.sort((a,b)=>rank(b)-rank(a)||frameLevelName(card(pool[a]),card(pool[b]))||a-b)}if(draftSort==='Default')return base.sort(")
        s=r(s,'function inspect(id, poolIndex = null) {\n  let cardInfo = card(id);','function inspect(id, poolIndex = null, finishOverride = null) {\n  let finish = finishOverride || (poolIndex === null ? "common" : finishAt(inspectDeckRun(), poolIndex));\n  let cardInfo = card(id);')
        s=r(s,"      cardInfo = liveCardFacts(cardInfo, live, content.cards);\n  }\n  const mod = poolIndex", "      { cardInfo = liveCardFacts(cardInfo, live, content.cards); finish = live.studioFoil || 'common'; }\n  }\n  const mod = poolIndex")
        s=r(s,'<div class="inspect${deckStep?\' has-deck-step\':\'\'}"><img src="${image(id)}">','<div class="inspect${deckStep?\' has-deck-step\':\'\'}">${foilPicture(`<img src="${image(id)}">`,finish,screen!==\'duel\'&&(poolIndex!==null||finishOverride!==null))}')
        s=r(s,'${liveCardDetails(Number(id))}', '${screen!==\'duel\'&&finish!==\'common\'?`<p class="studio-finish-caption">${foilName(finish)}</p>`:\'\'}${liveCardDetails(Number(id))}')
        s=r(s,'    inDeck = new Set(run.selected),\n    copies = run.pool.map((x, i) => (x === id ? i : -1)).filter((i) => i >= 0);\n',"    inDeck = new Set(run.selected),\n    shown = box.dataset.poolIndex === '' ? null : Number(box.dataset.poolIndex),\n    all = run.pool.map((x, i) => (x === id ? i : -1)).filter((i) => i >= 0),\n    copies = shown === null ? all : all.filter((i) => finishAt(run, i) === finishAt(run, shown));\n")
        s=r(s,'canAdd=copies.length>ins&&!(limit!=null&&ins>=limit)','canAdd=copies.length>ins&&!(limit!=null&&all.filter(i=>inDeck.has(i)).length>=limit)')
        s=r(s,'const pool=copies.filter(i=>inDeck.has(i)!==add),plain=','const pool=copies.filter(i=>inDeck.has(i)!==add&&(shown===null||finishAt(run,i)===finishAt(run,shown))),plain=')
        s=r(s,'function inspectFromPacks(id){','function inspectFromPacks(id,finish){')
        s=r(s,"covered=!!theatre&&modal.open;inspect(id);", "covered=!!theatre&&modal.open;inspect(id,null,finish);")
        # Visible field cards only. Never mark face-down cards.
        s=r(s,"${known&&!hidden?cardCountersMarkup(live):''}","${known&&!hidden?foilLayer(live.studioFoil,'field'):''}${known&&!hidden?cardCountersMarkup(live):''}")
        s=r(s,"${levelChangeMarkup(entry)}${engine.misprintedHands", "${foilLayer(entry.studioFoil,'hand')}${levelChangeMarkup(entry)}${engine.misprintedHands")
        s=r(s,'<img src="${image(entry.code)}" alt="${esc(engine.name(entry.code))}"></button>', '<img src="${image(entry.code)}" alt="${esc(engine.name(entry.code))}">${foilLayer(entry.studioFoil,\'hand\')}</button>')
        s=r(s,'${img?`<img src="${img}">`:\'\'}<span class="count">','${img?`<img src="${img}">`:\'\'}${visible&&top?foilLayer(top.studioFoil,\'field\'):\'\'}<span class="count">')
        s=r(s,'${cardButton(entry.code,`data-inspect="${entry.code}" data-location="${player},${entry.location??({extra:L.EXTRA,grave:L.GRAVE,banished:L.REMOVED}[kind])},${entry.sequence}"`)}','${foilButton(cardButton(entry.code,`data-inspect="${entry.code}" data-location="${player},${entry.location??({extra:L.EXTRA,grave:L.GRAVE,banished:L.REMOVED}[kind])},${entry.sequence}"`),entry.studioFoil,\'tile\',false)}')
        s=r(s,'({id:run.pack_ids[i+offset],cards})','({id:run.pack_ids[i+offset],cards,finishes:run.starting_pack_finishes?.[i+offset]})')
        s=r(s,"ultra=isShopUltra(x,content.cards),pulled=await command('buy',index)","ultra=isShopUltra(x,content.cards),start=state.run.pool.length,pulled=await command('buy',index)")
        s=r(s,'pulled.map(id=>cardButton(id,`data-inspect="${id}"`))','pulled.map((id,i)=>foilButton(cardButton(id,`data-inspect="${id}"`),finishAt(state.run,start+i)))')
        s=r(s,'x.kind===\'single\'?`data-inspect="${x.id}"`', 'x.kind===\'single\'?`data-inspect="${x.id}" data-studio-finish="${isShopUltra(x,content.cards)?\'ultra\':\'common\'}"`')
        s=r(s,'src="${img}">`}<span class="price-badge">','src="${img}">`}${x.kind===\'single\'&&!x.sold?foilLayer(isShopUltra(x,content.cards)?\'ultra\':\'common\'): \'\'}<span class="price-badge">')
        s=r(s,'const pulls=results.flatMap(x=>x.cards);',"const pulls=results.flatMap(x=>x.cards.map((id,i)=>({id,finish:x.copy_finishes?.[i]||x.finishes?.[String(id)]||'common'})));")
        s=r(s,'pulls.map(id=>cardButton(id,`data-inspect="${id}"`))','pulls.map(({id,finish})=>foilButton(cardButton(id,`data-inspect="${id}"`),finish))')
        s=r(s,'if(el.dataset.inspect){setPreview(+el.dataset.inspect,el);inspect(+el.dataset.inspect);if(screen==="duel")addPileActions(el)','if(el.dataset.inspect){setPreview(+el.dataset.inspect,el);inspect(+el.dataset.inspect,null,el.dataset.studioFinish);if(screen==="duel")addPileActions(el)')
        s=r(s,"if(el.dataset.inspect){if(screen==='duel')setPreview(+el.dataset.inspect,el);inspect(+el.dataset.inspect);if(screen==='duel')addPileActions(el);return}","if(el.dataset.inspect){if(screen==='duel')setPreview(+el.dataset.inspect,el);inspect(+el.dataset.inspect,null,el.dataset.studioFinish);if(screen==='duel')addPileActions(el);return}")
        s=r(s,'noteCardNavSource(el);inspect(id);if(screen==="duel")addPileActions(el);return true}',"noteCardNavSource(el);const index=screen==='draft'&&el.dataset.pick!==undefined?Number(el.dataset.pick):null;inspect(id,index,el.dataset.studioFinish);if(screen==='duel')addPileActions(el);return true}")
        s=r(s,'function previewMarkup() {\n  let cardInfo = card(preview);','function previewMarkup() {\n  let cardInfo = card(preview), finish = "common";')
        s=r(s,'cardInfo=liveCardFacts(cardInfo,live,content.cards);if(player===0&&[L.HAND','finish=live.studioFoil||\'common\';cardInfo=liveCardFacts(cardInfo,live,content.cards);if(player===0&&[L.HAND')
        # Game 0.2.65: the game's own shiny foil (shiny-cards.js) must stay right after the <img>, so it goes inside the wrap.
        s=r(s,'return `<img src="${image(cardInfo.id)}">${shinyFoil(cardInfo.id,inspectOwner())}${cardFactsMarkup(','return `${foilPicture(`<img src="${image(cardInfo.id)}">${shinyFoil(cardInfo.id,inspectOwner())}`,finish)}${cardFactsMarkup(')  # 0.2.69: the facts come from cardFactsMarkup
        return s
    if name=='reward-slots.js':
        s="import {finishAt,foilLayer} from './studio-foils.js';\n"+s
        # The reel is shared with portrait prizes; only actual persisted card reward slots get a foil.
        s=r(s,'[...strip.children].forEach((card, index) => {\n      card.style.width = cardWidth + "px";\n      card.style.left = offset + index * step + "px";\n    });',"[...strip.querySelectorAll(':scope > img')].forEach((card,n)=>{card.style.width=cardWidth+'px';card.style.left=(offset+n*step)+'px'});strip.querySelectorAll(':scope > .studio-foil-layer').forEach(foil=>{foil.style.left=(offset+Number(strip.dataset.winner)*step)+'px';foil.style.width=cardWidth+'px';foil.style.right='auto'})")
        s=r(s,"button.removeAttribute('data-inspect');","button.removeAttribute('data-inspect');button.removeAttribute('data-studio-finish');")
        s=r(s,"const tier=ultra?(ultra(id)?'ultra':'common'):(rarity.get(Number(id))||'common');","const run=getRun(),idx=run.reward_slots?.indices?.[i],stored=!portraitPrize&&!onSelect&&idx!=null&&run.pool?.[idx]===id&&!!run.reward_slots?.studio_finishes,tier=stored?finishAt(run,idx):ultra?(ultra(id)?'ultra':'common'):(rarity.get(Number(id))||'common');if(stored){button.dataset.studioFinish=tier;strip.insertAdjacentHTML('beforeend',foilLayer(tier));reelPosition(strip)}")
        return s
    if name=='pack-opening.js':
        s="import {foilLayer,foilButton,foilBadge} from './studio-foils.js';\n"+s
        s=r(s,'let active=null,rainReady=null;',"const studioFinishes=['common','rare','super','ultra','secret','ultimate','ghost','divine'],studioLabels={'Common':'common','Rare':'rare','Super Rare':'super','Ultra Rare':'ultra','Secret Rare':'secret','Ultimate Rare':'ultimate','Ghost Rare':'ghost'};\nconst pullFinish=(info,pull,id)=>{let f=pull?.finishes?.[String(id)];if(!studioFinishes.includes(f)){const labels=info?.rarities?.[String(id)],label=Array.isArray(labels)?labels[0]:labels;if(info?.rarity_draw_weights||(!info?.rare_display&&!info?.super_rare_display&&label)){f=studioLabels[label]||(info.common?.includes(id)?'common':'rare')}}if(studioFinishes.includes(f))return f;const r=shineOf(info,id);return r.ultra?'ultra':r.superRare?'super':r.rare?'rare':'common'};\nconst pullRarity=(info,pull,id)=>{const f=pullFinish(info,pull,id);return {superRare:f==='super',rare:f!=='common',ultra:['ultra','secret','ultimate','ghost','divine'].includes(f),secret:['secret','ultimate','ghost','divine'].includes(f),label:''}};\nconst finishOf=(pack,pull,id)=>pullFinish(pack,pull,id);\n// The foil layer sits on the card picture, not on the whole tile: the picture is centred in a wider tile (object-fit:\n// contain), and a layer sized by CSS alone sat left of it (Andi, 2026-12-17). Refitted when the tile or picture resizes.\nconst studioFitReveal=el=>{const img=el.querySelector(':scope>img'),layers=[...el.querySelectorAll(':scope>.studio-foil-reveal')];if(!img||!layers.length)return;const fit=()=>{if(!img.offsetWidth)return;for(const layer of layers)Object.assign(layer.style,{inset:'auto',left:img.offsetLeft+'px',top:img.offsetTop+'px',width:img.offsetWidth+'px',height:img.offsetHeight+'px',maxHeight:'none',aspectRatio:'auto'})};fit();img.addEventListener('load',fit,{once:true});if(typeof ResizeObserver==='function')new ResizeObserver(fit).observe(img)};\nlet active=null,rainReady=null;")
        # Game 0.2.64: the pulled card's look comes from shineOf (ultra-rarity.js), which knows no Studio finish. The money
        # rain check (shineOf(pack,id) in packs.some) stays the game's own.
        s=r(s,'const shine = shineOf(info(), id);','const shine = pullRarity(info(), packs[index], id);')
        s=r(s,'shine = shineOf(packInfo, id),','shine = pullRarity(packInfo, pack, id),')
        s=r(s,"tile.dataset.inspect = id;\n", "tile.dataset.inspect = id;\n    tile.dataset.studioFinish = finishOf(info(), packs[index], id);\n")
        s=r(s,'opening=false,jackpot=false;', 'opening=false,jackpot=false;const seenPulls=new Set();')  # 0.2.69: more variables before
        # Replace native full-text rarity banners with our small ribbons, not both.
        s=r(s,'${tile.dataset.label ? `<b>${esc(tile.dataset.label)}</b>` : ""}',"")
        s=r(s,'    if (tile.classList.contains("ultra")) {\n', "    tile.insertAdjacentHTML('beforeend',foilLayer(tile.dataset.studioFinish,'reveal')+foilBadge(tile.dataset.studioFinish)+(owned&&!owned.has(id)&&!seenPulls.has(id)?'<b class=\\\"new-card-marker\\\">NEW</b>':''));seenPulls.add(id);studioFitReveal(tile);\n    if (tile.classList.contains(\"ultra\")) {\n")
        s=r(s,'${shine.label ? `<b class="pack-summary-rarity">${esc(shine.label)}</b>` : ""}',"")
        s=r(s,'const rest=packs.slice(index),seen=new Set(),','const rest=packs.slice(index),seen=new Set(seenPulls),')
        s=r(s,'return `<button class="pack-summary-card ', 'return foilButton(`<button class="pack-summary-card ')
        s=r(s,"${isNew?'<b class=\"new-card-marker\">NEW</b>':''}</button>`}).join('')", "${isNew?'<b class=\"new-card-marker\">NEW</b>':''}</button>`,finishOf(packInfo,pack,id),'pack')}).join('')")
        s=r(s,'inspect(Number(button.dataset.inspect));','inspect(Number(button.dataset.inspect),button.dataset.studioFinish);')
        s=r(s,'inspect(Number(card.dataset.inspect))','inspect(Number(card.dataset.inspect),card.dataset.studioFinish)')
        return s
    if name=='mobile.css':return s+'\n'+Path(__file__).with_name('studio-foils.css').read_text(encoding='utf8')
    return s

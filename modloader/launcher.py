"""Local-only adapter for YGO-Rogue 0.2.55. No original files are patched on disk."""
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlsplit, parse_qs
import argparse, json, os, sys, webbrowser, threading, subprocess, zipfile, shutil, socket, secrets, http.client
from html import escape
ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/'android/web'
MODS=ROOT/'mods'
from archive_limits import MAX_BYTES as MAX, MAX_MIB, MAX_FILES
import studio_foil_patch as foil_patch
PORT=4187
STUDIO_VERSION="0.4.22"
START_PATH="/studio-start.html"
STATUS_PATH="/studio-status.json"
START_ALIASES={START_PATH,"/__ygomod/start-0.4.17.html",f"/__ygomod/start-{STUDIO_VERSION}.html","/studio-start-0.4.18.html","/studio-start-0.4.19.html","/__ygomod/start-0.4.18.html","/__ygomod/start-0.4.19.html","/studio-start-0.4.20.html","/__ygomod/start-0.4.20.html","/studio-start-0.4.21.html","/__ygomod/start-0.4.21.html"}
GAME_PATH=f"/studio-game-{STUDIO_VERSION}.html"
BOOT_FILES={"studio-start.js":"text/javascript; charset=utf-8","studio-start.html":"text/html; charset=utf-8"}

ORDER=r"""export function loadOrder(mods){
 const byId=new Map(),bad=new Set(),done=new Set(),stack=[],out=[],problems=[];
 for(const m of mods){const id=m.manifest.id;if(byId.has(id)){bad.add(id);problems.push('Duplicate mod ID: '+id)}else byId.set(id,m)}
 function visit(id){
  if(bad.has(id))return false;
  if(done.has(id))return true;
  if(stack.includes(id)){for(const x of stack.slice(stack.indexOf(id)))bad.add(x);problems.push('Mod dependency cycle: '+[...stack,id].join(' -> '));return false}
  const m=byId.get(id);if(!m)return false;
  stack.push(id);let ok=true;
  for(const d of m.manifest.requires||[]){if(!visit(d)){problems.push(m.manifest.name+' needs enabled mod '+d);ok=false}}
  for(const d of m.manifest.loadAfter||[])if(byId.has(d)&&!bad.has(d)&&!visit(d)){ok=false}
  stack.pop();
  if(!ok||bad.has(id)){bad.add(id);return false}
  done.add(id);out.push(m);return true;
 }
 for(const id of byId.keys())visit(id);
 return {order:out.filter(m=>!bad.has(m.manifest.id)),problems:[...new Set(problems)]};
}

"""
EXTRA_MASK=0x40|0x2000|0x800000

class PatchMiss(ValueError):pass
# None = a missing anchor stops the launcher. A list = collect every missing anchor and go on (patch_report()).
PATCH_MISSES=None
CURRENT_FILE=''

def miss(old):
 where=f'{CURRENT_FILE}: ' if CURRENT_FILE else ''
 if PATCH_MISSES is None:raise PatchMiss(f'Unsupported game source ({where}anchor not found): '+old[:100])
 PATCH_MISSES.append((CURRENT_FILE,old))

def need(source,old):
 if old not in source:miss(old)
 return old in source

def replace_once(source,old,new):
 if old not in source:
  miss(old);return source
 return source.replace(old,new,1)

def patch_campaign_bundle(raw):
 files=json.loads(raw)
 files['campaign.py']=replace_once(files['campaign.py'],"return bool(BY_ID[cid]['data']['type'] & 64)","return bool(BY_ID[cid]['data']['type'] & (0x40|0x2000|0x800000))")
 files['campaign.py']=replace_once(files['campaign.py'],'0x40|0x80|0x2000000','0x40|0x80|0x2000|0x800000|0x2000000')
 # A declarative shop/choice eligibility predicate: selected cards, duplicates count, hierarchical setcode matching.
 src=files['campaign_expansion.py']
 marker=" effect=ART_INFO[key]['effect']\n # Deck Assembler"
 replacement=""" effect=ART_INFO[key]['effect']
 # Mod Studio: an offer requirement is separate from the relic's duel-time effect.
 requirement=ART_INFO[key].get('offer_requirement')
 if requirement:
  import campaign as g
  check=int(requirement['setcode']);minimum=int(requirement['minimum'])
  matches=lambda code:(int(code)&0xfff)==(check&0xfff) and (int(code)&check)==check
  pool=run.get('pool',[])
  count=sum(1 for i in run.get('selected',[]) if 0<=i<len(pool) and any(matches(x) for x in g.BY_ID.get(pool[i],{}).get('data',{}).get('setcodes',[])))
  if count<minimum:return False
 # Deck Assembler"""
 files['campaign_expansion.py']=replace_once(src,marker,replacement)
 marker="                content.ART_INFO[key]['parameters'] = dict(raw.get('parameters') or {})"
 addition="""
                requirement=raw.get('offer_requirement')
                if requirement:
                    code=int(requirement['setcode']);minimum=int(requirement['minimum'])
                    if not 0<code<=0xffff or not 1<=minimum<=75:
                        raise ValueError('Invalid relic offer requirement')
                    content.ART_INFO[key]['offer_requirement']={'setcode':code,'minimum':minimum}"""
 files['mod_hooks.py']=replace_once(files['mod_hooks.py'],marker,marker+addition)
 # Distinct alternate artwork prints actually present in the mod pool should not be rewritten by old legacy alias maps.
 marker=" aliases={int(k):v for k,v in json.loads((ROOT.parent/'card-aliases.json').read_text(encoding='utf8')).items()}"
 if marker in files.get('deck_files.py',''):
  files['deck_files.py']=replace_once(files['deck_files.py'],marker,marker+"\n aliases={k:v for k,v in aliases.items() if k not in cards}")
 # v0.4.6: keep the original source files intact; extend only the served campaign bundle.
 files['studio_rules.py']=Path(__file__).with_name('studio_rules.py').read_text(encoding='utf8')
 src=files['mod_hooks.py']
 start=src.index("        decks = list(opponent.get('decks') or [])")
 end=src.index('        content.FIXED_OPPONENTS[str(cid)] = rows',start)
 src=src[:start]+'''        from studio_rules import tier_groups
        groups=tier_groups(opponent)
        index=json.loads((ROOT / 'data/decks/index.json').read_text(encoding='utf8'))
        missing=[d for group in groups for d in group if not (ROOT / 'data/decks' / (index.get(d,d)+'.ydk')).exists()]
        if missing:raise ValueError(f'{c["name"]} names decks that do not exist: {", ".join(missing)}')
        rows=[dict(character=cid,name=c['name'],tier=t+1,deck=group[0],alternatives=group) for t,group in enumerate(groups)]
'''+src[end:]
 files['mod_hooks.py']=src
 src=files['content.py']
 src=replace_once(src,'def opponent_record(round_index,index,loop=0):','def opponent_record(round_index,index,loop=0,run=None):')
 src=replace_once(src," return read(row['deck'],row)\n\n# Coin milestones", " from studio_rules import encounter_deck\n deck=encounter_deck(row,round_index,index,loop,run)\n return read(deck,dict(row,deck=deck))\n\n# Coin milestones")
 files['content.py']=src
 src=files['campaign_expansion.py']
 src=replace_once(src,'  # Reserve the premium slot first; exclude already-pulled identities everywhere.', '''  if 'rarity_draw_weights' in p:
   from studio_rules import weighted_pack
   return weighted_pack(p,common,rare,basic,rng,g.print_identity,card_rarity.weight,card_rarity.choose)
  # Reserve the premium slot first; exclude already-pulled identities everywhere.''')
 src=replace_once(src,'def opponent_deck(round_index,rng=random,opponent=None,tutorial_variant=0,loop=0):','def opponent_deck(round_index,rng=random,opponent=None,tutorial_variant=0,loop=0,run=None):')
 src=replace_once(src,"opponent_record(round_index,opponent if opponent is not None else 2,loop)['main']", "opponent_record(round_index,opponent if opponent is not None else 2,loop,run=run)['main']")
 # The same run context for every deck read, including curse planning, Copycat and the actual duel.
 src=src.replace("opponent_record(deck_round(run),opponent,run.get('loop',0))", "opponent_record(deck_round(run),opponent,run.get('loop',0),run=run)")
 src=src.replace("opponent_record(deck_round(run),run['opponent'],run.get('loop',0))", "opponent_record(deck_round(run),run['opponent'],run.get('loop',0),run=run)")
 src=src.replace("run.get('tutorial_variants',{}).get(str(run['opponent']),0),loop=run.get('loop',0))", "run.get('tutorial_variants',{}).get(str(run['opponent']),0),loop=run.get('loop',0),run=run)")
 # Use the caller's RNG for the run seed, while old saves use their original started_at.
 src=replace_once(src,"  r['new_cards_from']=0", "  if any(len(row.get('alternatives',[]))>1 for rows in OPPONENT_TIERS.values() for row in rows):r['mod_deck_seed']=format(rng.getrandbits(64),'016x')\n  r['new_cards_from']=0")
 files['campaign_expansion.py']=src
 src=files['mobile_backend.py']
 src=replace_once(src,"run.get('tutorial_variants',{}).get(str(opponent),0),loop=run.get('loop',0))", "run.get('tutorial_variants',{}).get(str(opponent),0),loop=run.get('loop',0),run=run)")
 src=replace_once(src,"content.opponent_record(content.deck_round(run),opponent,run.get('loop',0))", "content.opponent_record(content.deck_round(run),opponent,run.get('loop',0),run=run)")
 files['mobile_backend.py']=src
 if 'tag_campaign.py' in files:
  src=files['tag_campaign.py']
  src=replace_once(src,"opponent,variant)","opponent,variant,run=run)")
  src=replace_once(src,"i,run.get('tutorial_variants',{}).get(str(i),0))", "i,run.get('tutorial_variants',{}).get(str(i),0),loop=run.get('loop',0),run=run)")
  src=replace_once(src,"content.opponent_record(run['round'],i)['extra']", "content.opponent_record(run['round'],i,run.get('loop',0),run=run)['extra']")
  files['tag_campaign.py']=src
 if 'feedback_update.py' in files:
  files['feedback_update.py']=replace_once(files['feedback_update.py'],"opponent_record(run.get('round',0),run['opponent'],run.get('loop',0))", "opponent_record(run.get('round',0),run['opponent'],run.get('loop',0),run=run)")
 if 'reward_slots.py' in files:
  files['reward_slots.py']=replace_once(files['reward_slots.py'],"record=opponent_record(round_index,opponent,loop)","record=opponent_record(round_index,opponent,loop,run=run)")
 # The native pack inspection uses its own odds algorithm. For new four-rarity packs,
 # estimate inclusion with the actual draw routine, using an isolated deterministic RNG.
 src=files['pack_odds.py']
 src=replace_once(src," p=content.PACK_BY_ID[pid]\n overrides=",''' p=content.PACK_BY_ID[pid]
 if 'rarity_draw_weights' in p:
  from studio_rules import weighted_pack
  from collections import Counter
  import random
  common=[i for i in p['common'] if unlocks.card_allowed(g.BY_ID[i],profile)]
  rare=[i for i in p['rare'] if unlocks.card_allowed(g.BY_ID[i],profile)]
  basic=[i for i in dict.fromkeys(common if p.get('draft_only') else common+rare+p.get('starter_support',[])) if g.normal_starter(i) and unlocks.card_allowed(g.BY_ID[i],profile)]
  ids=list(dict.fromkeys(p['common']+p['rare']+p.get('starter_support',[])))
  if len({g.print_identity(i) for i in common+rare+basic})<9:return []
  rng=random.Random(461);counts=Counter();trials=512
  for _ in range(trials):counts.update(g.print_identity(i) for i in weighted_pack(p,common,rare,basic,rng,g.print_identity,card_rarity.weight,card_rarity.choose))
  seen=set();rows=[]
  for i in ids:
   key=g.print_identity(i)
   if key in seen:continue
   seen.add(key);locked=not unlocks.card_allowed(g.BY_ID[i],profile)
   rows.append(dict(id=i,chance=0 if locked else counts[key]/trials,locked=locked,estimated=True))
  return rows
 overrides=''')
 files['pack_odds.py']=src
 if 'campaign_catalog.py' in files:
  files['campaign_catalog.py']=replace_once(files['campaign_catalog.py'],"  for i in content.eligible_opponents(tier*3+1):add(i,content.opponent_record(tier*3+1,i),'Tier '+str(tier+1))",'''  for i in content.eligible_opponents(tier*3+1):
   record=content.opponent_record(tier*3+1,i)
   alternatives=record.get('alternatives',[])
   if len(alternatives)>1:
    from deck_files import read
    for n,deck in enumerate(alternatives,1):add(i,read(deck,dict(record,deck=deck)),f'Tier {tier+1} / Deck {n}')
   else:add(i,record,'Tier '+str(tier+1))''')
 # v0.4.9: exclude non-boss characters from all boss routes, including fallback and preview.
 src=files['campaign_expansion.py']
 src=replace_once(src,"  eligible=eligible_opponents(deck_round(run),run.get('loop',0))\n  choices+=", "  eligible=eligible_opponents(deck_round(run),run.get('loop',0))\n  if boss:eligible=[i for i in eligible if CHARACTERS[i].get('boss_allowed',True)]\n  choices+=")
 files['campaign_expansion.py']=src
 src=files['boss_preview.py']
 src=replace_once(src," if opponent==run['character'] or opponent in run.get('defeated_opponents',[]) or opponent not in eligible_opponents(rd,loop):return None", " from content import CHARACTERS\n if opponent==run['character'] or opponent in run.get('defeated_opponents',[]) or opponent not in eligible_opponents(rd,loop) or not CHARACTERS[opponent].get('boss_allowed',True):return None")
 # Existing saves may have an invalid boss route already: reroll only if all saved routes are invalid.
 src=replace_once(src,"  if not (plan and run.get('routes') and plan['opponent']==run['routes'][0] and plan.get('curses') is not None):record(run)", "  from content import CHARACTERS\n  if not run.get('routes') or any(not CHARACTERS[i].get('boss_allowed',True) for i in run['routes']):\n   import campaign\n   campaign.routes(run,rng)\n  elif not (plan and run.get('routes') and plan['opponent']==run['routes'][0] and plan.get('curses') is not None):record(run)")
 files['boss_preview.py']=src
 if 'tag_campaign.py' in files:
  files['tag_campaign.py']=replace_once(files['tag_campaign.py'],"choices=[i for i in content.eligible_opponents(run['round']) if i not in excluded and i not in run['routes']]","choices=[i for i in content.eligible_opponents(run['round']) if i not in excluded and i not in run['routes'] and (not boss or content.CHARACTERS[i].get('boss_allowed',True))]")
 # Native affinity already creates Type/Attribute and setcode tags dynamically from every loaded card.
 # Add the additional monster mechanic tags needed by expansion eras.
 src=files['relic_affinity.py']
 src=replace_once(src," if kind&0x80:tags.add('ritual')", " if kind&0x80:tags.add('ritual')\n for bit,label in ((0x1000,'tuner'),(0x2000,'synchro'),(0x800000,'xyz'),(0x800,'gemini')):\n  if kind&bit:tags.add(label)")
 files['relic_affinity.py']=src
 # AI settings are declarative metadata from already merged native weights.json. They never execute mod code.
 files['studio_cpu.py']=Path(__file__).with_name('studio_cpu.py').read_text(encoding='utf8')
 src=files['deck_files.py']
 src=replace_once(src,' result=dict(fallback);result.update(main=[],extra=[],side=[])',' result=dict(fallback);result.update(deck=name,main=[],extra=[],side=[])')
 files['deck_files.py']=src
 src=files['campaign_expansion.py']
 src=replace_once(src,"  rng.shuffle(enemy)\n  run['new_cards_from']=len(run['pool'])", "  rng.shuffle(enemy)\n  if not (fallen or run.get('encore_active') or run.get('secret_challenge') or run.get('history_mode')=='tag' or deck_round(run)==0 and not run.get('loop')):\n   from studio_cpu import profile_for\n   selected_deck=opponent_record(deck_round(run),run['opponent'],run.get('loop',0),run=run).get('deck')\n   profile=profile_for(selected_deck)\n   if profile:request['studio_cpu_profile']=profile\n  run['new_cards_from']=len(run['pool'])")
 files['campaign_expansion.py']=src
 src=files['passives.py']
 src=replace_once(src," lines=['-- SHADOW_RUN_RNG 2'", " profile=(run.get('duel') or {}).get('studio_cpu_profile')\n lines=['-- SHADOW_RUN_RNG 2'")
 src=replace_once(src," recovery=run.get('curses',[]).count('no_recovery')", " if profile:lines.append('-- STUDIO_CPU_PROFILE '+json.dumps(profile))\n recovery=run.get('curses',[]).count('no_recovery')")
 files['passives.py']=src
 foil_patch.bundle(files,replace_once)
 return json.dumps(files,ensure_ascii=False)

def original_transform(name,source):
 if name=='duel.js':
  # The native AI checks legality/eligibility first; change only the ranking of its activation candidates.
  source=replace_once(source,"this.fusionSupport={}","this.studioCpuProfile=JSON.parse(String(args[8]||'').match(/^-- STUDIO_CPU_PROFILE (.+)$/m)?.[1]||'null');this.fusionSupport={}")
  source=replace_once(source,'const rank=rankedDecision(this,m);',"const rank=rankedDecision(this,m);const activationRank=(a,b)=>{const profile=p===1?this.studioCpuProfile:null;if(!profile)return rank(a,b);const score=x=>{const type=Number(this.data[x.c?.code]?.type||0);const key=type&1?'monster':type&2?'spell':type&4?'trap':null;return x.score>0&&Number.isFinite(x.score)&&key?x.score*Number(profile[key]||1):x.score};return rank({...a,score:score(a)},{...b,score:score(b)})};")
  source=replace_once(source,'.filter(x=>x.score!==null&&x.score>=80).sort(rank)', '.filter(x=>x.score!==null&&x.score>=80).sort(activationRank)')
  return replace_once(source,'.filter(x=>Number.isFinite(x.score)&&x.score>=0&&!this.effectYesRepeats({code:x.c.code,player:p})).sort(rank)', '.filter(x=>Number.isFinite(x.score)&&x.score>=0&&!this.effectYesRepeats({code:x.c.code,player:p})).sort(activationRank)')
 if name=='mod-zip.js':
  source=replace_once(source,'MAX_MOD_BYTES=256*1024*1024,MAX_MOD_FILES=20000',f'MAX_MOD_BYTES={MAX},MAX_MOD_FILES={MAX_FILES}')
  return source.replace('256 MB',f'{MAX_MIB} MiB')
 if name=='mod-store.js':
  # Chromium has a per-message limit for inline IndexedDB values. Store large
  # payloads as separate Blobs; expose the original byte-map API to the game.
  old="export const listMods=async()=>((await run('readonly',s=>s.getAll()))||[]).sort((a,b)=>a.order-b.order||a.installedAt-b.installedAt);\nexport const getMod=id=>run('readonly',s=>s.get(id));\nexport const putMod=record=>run('readwrite',s=>s.put(record));"
  new="""const rawList=async()=>((await run('readonly',s=>s.getAll()))||[]).sort((a,b)=>a.order-b.order||a.installedAt-b.installedAt);
const rawGet=id=>run('readonly',s=>s.get(id));
async function restore(record){
 if(!record?.files)return record;
 for(const [path,value] of record.files)if(value instanceof Blob)record.files.set(path,new Uint8Array(await value.arrayBuffer()));
 return record;
}
function forStorage(record){
 if(!record?.files||[...record.files.values()].reduce((n,b)=>n+(b.size??b.byteLength??0),0)<64*1024*1024)return record;
 return {...record,files:new Map([...record.files].map(([path,value])=>[path,value instanceof Blob?value:new Blob([value])]))};
}
export const listMods=async()=>{const records=await rawList();for(const record of records)await restore(record);return records};
export const getMod=async id=>restore(await rawGet(id));
export const putMod=record=>run('readwrite',s=>s.put(forStorage(record)));"""
  source=replace_once(source,old,new)
  source=replace_once(source,'const mods=await listMods(),i=','const mods=await rawList(),i=')
  source=replace_once(source,'mods.forEach((m,n)=>{m.order=n;s.put(m)})','mods.forEach((m,n)=>{m.order=n;s.put(forStorage(m))})')
  source=replace_once(source,'const old=await getMod(manifest.id),mods=await listMods();','const old=await rawGet(manifest.id),mods=await rawList();')
  return source
 if name=='mod-merge.js':
  # Old editor archives used a separate Character booster flag. Honor it as native draft_only.
  source=replace_once(source," const out={region:'EN',code:pack.id,date:'2026-01-01',image:'',size:9,common:[],rare:[],rarities:{},...pack};"," const out={region:'EN',code:pack.id,date:'2026-01-01',image:'',size:9,common:[],rare:[],rarities:{},...pack};\n if(out.character_booster===true)out.draft_only=true;delete out.character_booster;")
  source=replace_once(source,"'Fusion Monster':0x41,","'Fusion Monster':0x41,'Synchro Monster':0x2001,'XYZ Monster':0x800001,")
  source=replace_once(source,'Number(card.data?.type)&0x40','Number(card.data?.type)&(0x40|0x2000|0x800000)')
  return source.replace('is not a Fusion Monster, so it cannot go in the Extra Deck','is not an Extra Deck monster, so it cannot go in the Extra Deck')
 if name=='pack-opening.js':
  # New packs use their own rarity, without altering the base game's global Ultra list.
  helper="""const rarityOf=(pack,id)=>{if(pack?.rarity_draw_weights){const r=pack.rarities?.[String(id)]?.[0]||'Common';return {superRare:r==='Super Rare',rare:r==='Rare'||r==='Super Rare',ultra:r==='Ultra Rare'}}const superRare=!!pack?.super_rare_display?.includes(id);return {superRare,rare:superRare||!!pack?.rare_display?.includes(id),ultra:ULTRA_RARE.has(id)&&!superRare}};
"""
  source=replace_once(source,'let active=null,rainReady=null;',helper+'let active=null,rainReady=null;')
  source=replace_once(source,'Number(ULTRA_RARE.has(a))-Number(ULTRA_RARE.has(b))',"Number(rarityOf(content.packs.find(x=>x.id===p.id),a).ultra)-Number(rarityOf(content.packs.find(x=>x.id===p.id),b).ultra)")
  source=replace_once(source,'p.cards.some(id=>ULTRA_RARE.has(id))',"p.cards.some(id=>rarityOf(content.packs.find(x=>x.id===p.id),id).ultra)")
  source=replace_once(source,'superRare=info()?.super_rare_display?.includes(id),rare=superRare||info()?.rare_display?.includes(id),ultra=ULTRA_RARE.has(id)&&!superRare','{superRare,rare,ultra}=rarityOf(info(),id)')
  source=replace_once(source,'superRare=p?.super_rare_display?.includes(id),rare=superRare||p?.rare_display?.includes(id),ultra=ULTRA_RARE.has(id)&&!superRare','{superRare,rare,ultra}=rarityOf(p,id)')
  return source
 if name=='mobile.js':
  return source.replace('card(r.pool[i]).data.type&64','card(r.pool[i]).data.type&(0x40|0x2000|0x800000)').replace('formatPackChance(x.chance)',"(x.estimated?'~':'')+formatPackChance(x.chance)").replace('Odds per 9-card pack, rounded',"${entries.some(x=>x.estimated)?'Estimated odds per 9-card pack':'Odds per 9-card pack, rounded'}")
 if name=='engine.js':
  # MR2 only when an Xyz monster actually participates in the duel (unless explicit rules were supplied).
  marker='flags:rules===2?D.MODE_MR2:(D.MODE_MR1??D.MODE_GOAT)'
  return replace_once(source,marker,'flags:(rules===2||(rules==null&&[...extra,...enemyExtra,...(tagTeams||[]).flatMap(t=>t.flatMap(d=>d.extra||[]))].some(c=>Number(this.data[c]?.type)&0x800000)))?D.MODE_MR2:(D.MODE_MR1??D.MODE_GOAT)')
 if name=='mod-loader.js':
  old='const MODS_RELEASED=false;'
  if not need(source,old):return source
  source=source.replace(old,'const MODS_RELEASED=true;',1)
  old="if(typeof globalThis.ShadowDesktop?.modsFolder==='function'||typeof globalThis.ShadowNative?.modsFolderList==='function'){"
  if not need(source,old):return source
  source=source.replace(old,'if(true){',1)
  # Await actual local reads rather than giving up after 20 seconds for big packs.
  old="await Promise.race([import('./mod-folder.js').then(m=>m.syncModsFolder()).catch(()=>null),new Promise(resolve=>setTimeout(()=>resolve(null),20000))])"
  if not need(source,old):return source
  source=source.replace(old,"await import('./mod-folder.js').then(m=>m.syncModsFolder()).catch(()=>null)",1)
  source=replace_once(source,"await Promise.race([listMods().catch(()=>[]),new Promise(resolve=>setTimeout(()=>resolve([]),4000))])","await listMods().catch(error=>{state.problems.push('Could not read installed mods: '+error.message);return []})")
  old='const cards=readJSON(mod.files,\'cards/cards.json\');'
  if not need(source,old):return source
  source=source.replace(old,"for(const dep of mod.manifest.requires||[])if(!state.mods.some(m=>m.manifest.id===dep))throw Error('Required mod '+dep+' did not load');\n   "+old,1)
  return source
 if name=='mod-format.js':
  start=source.index('export function loadOrder(mods){')
  end=source.index('// ---- The merge rule',start)
  return source[:start]+ORDER+source[end:]
 if name=='mod-folder.js':
  # Keep original IndexedDB install/trust and seen logic; adapt the folder I/O to HTTP.
  old='function bridge(){'
  if not need(source,old):return source
  source=source.replace(old,old+"""
 return {
  list:async()=>{const r=await fetch('/__ygomod/list',{cache:'no-store'});if(!r.ok)throw Error('Mod folder unavailable');return r.json()},
  read:async name=>{const r=await fetch('/__ygomod/file?name='+encodeURIComponent(name),{cache:'no-store'});if(!r.ok)throw Error('Mod archive unavailable');return new Uint8Array(await r.arrayBuffer())},
  open:null
 };
""",1)
  source=replace_once(source,'64*1024*1024',str(MAX)).replace('larger than 64 MB',f'larger than {MAX_MIB} MiB')
  # Retry failed imports on the next launch, rather than marking them seen.
  source=replace_once(source,';next[name]=mark;',';')
  source=replace_once(source,'if(seen[name]===mark)continue;','if(seen[name]===mark){next[name]=mark;continue;}')
  source=replace_once(source,'}catch(error){out.problems.push(`Mods folder:', ' next[name]=mark;\n  }catch(error){out.problems.push(`Mods folder:')
  source=source.replace('bytesOf(await b.read(name))','await b.read(name)')
  return source
 return source

def transform(name,source):
 global CURRENT_FILE
 CURRENT_FILE=name
 try:return foil_patch.transform(name,original_transform(name,source),replace_once)
 finally:CURRENT_FILE=''

def patch_report(web=None):
 """Every patch anchor that is missing in this game version: [(file, anchor)]. Empty = the Studio supports it."""
 global PATCH_MISSES,CURRENT_FILE
 web=Path(web) if web else WEB
 PATCH_MISSES=[]
 try:
  for n in TRANSFORMED:
   try:transform(n,(web/n).read_text(encoding='utf8'))
   except (ValueError,OSError) as e:PATCH_MISSES.append((n,'('+type(e).__name__+') '+str(e)[:160]))
  CURRENT_FILE='campaign-files.json'
  try:patch_campaign_bundle((web/'campaign-files.json').read_text(encoding='utf8'))
  except (ValueError,OSError) as e:PATCH_MISSES.append(('campaign-files.json','('+type(e).__name__+') '+str(e)[:160]))
  return PATCH_MISSES
 finally:PATCH_MISSES=None;CURRENT_FILE=''

TRANSFORMED=('mod-loader.js','mod-folder.js','mod-format.js','mod-merge.js','mobile.js','engine.js','duel.js','mod-zip.js','mod-store.js','pack-opening.js')+foil_patch.FILES

def archives():
 MODS.mkdir(exist_ok=True)
 rows=[]
 for p in sorted(MODS.iterdir()):
  if p.is_file() and not p.is_symlink() and p.suffix.lower() in ('.ygomod','.zip'):
   s=p.stat();rows.append(dict(name=p.name,size=s.st_size,modified=s.st_mtime_ns//1000000))
 return rows
class StudioServer(ThreadingHTTPServer):
 # On Windows SO_REUSEADDR can let two local servers bind the same endpoint.
 # Require exclusive ownership there. Keep the existing origin for browser saves.
 allow_reuse_address=(os.name!='nt')
 daemon_threads=True
 request_queue_size=128
 def __init__(self,*args,**kwargs):
  self.launch_id=secrets.token_hex(8)
  super().__init__(*args,**kwargs)
 def server_bind(self):
  if os.name=='nt':self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
  super().server_bind()

class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(WEB),**kwargs)
 extensions_map={**SimpleHTTPRequestHandler.extensions_map,'.js':'text/javascript','.mjs':'text/javascript','.wasm':'application/wasm','.json':'application/json'}
 def end_headers(self):
  self.send_header('Cache-Control','no-store');self.send_header('X-YGO-Studio',STUDIO_VERSION);self.send_header('X-YGO-Launch',getattr(self.server,'launch_id',''));super().end_headers()
 def reply(self,data,typ):
  self.send_response(200);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def do_GET(self):
  # Restrict to intended loopback host, so DNS rebinding cannot expose local files.
  if self.headers.get('Host') not in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'):
   self.send_error(403);return
  u=urlsplit(self.path)
  if u.path in ('/__ygomod/status',STATUS_PATH):
   self.reply(json.dumps({'studio':STUDIO_VERSION,'game':'0.2.55','foils':True,'foil_protocol':2,'start':START_PATH,'game_page':GAME_PATH,'game_root':str(ROOT),'launch_id':getattr(self.server,'launch_id','')}).encode(),'application/json');return
  if u.path=='/__ygomod/list':
   self.reply(json.dumps({'path':str(MODS),'files':archives()}).encode(),'application/json');return
  if u.path=='/__ygomod/file':
   name=parse_qs(u.query).get('name',[''])[0]
   if name not in {f['name'] for f in archives()}:self.send_error(404);return
   p=MODS/name
   if p.is_symlink() or p.stat().st_size>MAX:self.send_error(413);return
   with p.open('rb') as stream:
    self.send_response(200);self.send_header('Content-Type','application/octet-stream');self.send_header('Content-Length',str(os.fstat(stream.fileno()).st_size));self.end_headers();shutil.copyfileobj(stream,self.wfile,1024*1024)
   return
  name=u.path.lstrip('/')
  if u.path in START_ALIASES:
   self.reply(Path(__file__).with_name('studio-start.html').read_bytes(),'text/html; charset=utf-8');return
  if name in BOOT_FILES:
   self.reply(Path(__file__).with_name(name).read_bytes(),BOOT_FILES[name]);return
  if name in ('','index.html',GAME_PATH.lstrip('/')):
   html=(WEB/'index.html').read_text(encoding='utf8')
   html=replace_once(html,'mobile.css?v=reward-persistent-1','mobile.css?v=studio-'+STUDIO_VERSION)
   html=replace_once(html,'<script type="module" src="mobile.js?v=reward-persistent-1"></script>',f'<script src="studio-start.js?v={STUDIO_VERSION}" data-entry="mobile.js?v=studio-{STUDIO_VERSION}"></script>')
   html=html.replace('<title>Yu-Gi-Oh: Rogue Duelist</title>',f'<title>Yu-Gi-Oh: Rogue Duelist | Studio {STUDIO_VERSION}</title>')
   self.reply(html.encode(),'text/html; charset=utf-8');return
  if name=='campaign-files.json':
   try:self.reply(patch_campaign_bundle((WEB/name).read_text(encoding='utf8')).encode(),'application/json')
   except Exception as e:self.send_error(500,str(e))
   return
  if name in foil_patch.STATIC:
   self.reply(Path(__file__).with_name(name).read_bytes(),foil_patch.STATIC[name]);return
  if name in TRANSFORMED:
   # CSS must be served as CSS, including when a source transformation is applied.
   mime='text/css; charset=utf-8' if name.endswith('.css') else 'text/javascript; charset=utf-8'
   try:self.reply(transform(name,(WEB/name).read_text(encoding='utf8')).encode(),mime)
   except Exception as e:self.send_error(500,str(e))
   return
  super().do_GET()
 def send_error(self,code,message=None,explain=None):
  # A browser that still shows a generic 404 is not seeing this adapter's error page.
  if code!=404:return super().send_error(code,message,explain)
  print(f'[Studio {STUDIO_VERSION}] HTTP 404: {self.path!r}',file=sys.stderr,flush=True)
  body=(f'<!doctype html><meta charset="utf-8"><title>Studio {STUDIO_VERSION} - 404</title>'
        f'<h1>YGO-Rogue Mod Studio {STUDIO_VERSION}: HTTP 404</h1><p>Requested URL: <code>{escape(self.path)}</code></p>'
        f'<p>Launch: {escape(getattr(self.server,"launch_id",""))}</p><p><a href="{START_PATH}">Open Mod Studio</a> | <a href="{STATUS_PATH}">Server status</a></p>').encode()
  self.send_response(404);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(body)));self.end_headers()
  if self.command!='HEAD':self.wfile.write(body)
 def list_directory(self,path):
  self.send_error(403);return None

def probe_server(server):
 """Use a real TCP connection (not a browser, cache, proxy or direct handler call)."""
 def read(path,needle):
  conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=20)
  try:
   conn.request('GET',path,headers={'Cache-Control':'no-cache','Connection':'close'})
   r=conn.getresponse();data=r.read()
   if r.status!=200 or r.getheader('X-YGO-Studio')!=STUDIO_VERSION or r.getheader('X-YGO-Launch')!=server.launch_id or needle not in data:
    raise RuntimeError(f'{path}: HTTP {r.status}, Studio={r.getheader("X-YGO-Studio")}, launch={r.getheader("X-YGO-Launch")}')
   return data
  finally:conn.close()
 data=json.loads(read(STATUS_PATH,b'"foil_protocol": 2'))
 if data['launch_id']!=server.launch_id or data['start']!=START_PATH:raise RuntimeError('Unexpected server identity or start route')
 read(START_PATH+'?launch='+server.launch_id,b'Start verified modded game')
 read(GAME_PATH,b'data-entry="mobile.js?v=studio-'+STUDIO_VERSION.encode())
 read('/studio-start.js',('const version='+repr(STUDIO_VERSION)).encode())
 read('/mobile.js?v=studio-'+STUDIO_VERSION,('Foil check · Studio '+STUDIO_VERSION).encode())
 read('/mobile.css?v=studio-'+STUDIO_VERSION,b'.studio-foil-layer{')
 read('/studio-foils.js',b'export function foilLayer')
 read('/reward-slots.js',b'studio_finishes')
 read('/studio-foil-galaxy.svg',b'<svg')
 read('/campaign-files.json',b'studio_foils.py')
 return data

def duplicate_archives():
 ids={}
 for row in archives():
  try:
   with zipfile.ZipFile(MODS/row['name']) as z:
    names=[x for x in z.namelist() if x=='mod.json' or (x.endswith('/mod.json') and x.count('/')==1)]
    if len(names)!=1 or z.getinfo(names[0]).file_size>65536:continue
    mid=json.loads(z.read(names[0])).get('id')
    if not isinstance(mid,str):continue
    ids.setdefault(mid,[]).append(row['name'])
  except (OSError,ValueError,KeyError,zipfile.BadZipFile):continue
 return {mid:files for mid,files in ids.items() if len(files)>1}

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--check',action='store_true');parser.add_argument('--build',action='store_true');parser.add_argument('--no-browser',action='store_true');a=parser.parse_args()
 if not (ROOT/'VERSION').exists():raise SystemExit('Extract this add-on into the game source root (next to VERSION).')
 version=(ROOT/'VERSION').read_text().strip()
 if version!='0.2.55':raise SystemExit('This adapter is for YGO-Rogue 0.2.55; found '+version)
 for n in TRANSFORMED:transform(n,(WEB/n).read_text(encoding='utf8'))
 required=['content.json','campaign-files.json','build.json','system-strings.js','assets/rogue-duelist-logo.png']
 missing=[n for n in required if not (WEB/n).is_file()]
 if missing and a.build:
  if not (ROOT/'assets/music/soundtrack.json').is_file():raise SystemExit('Full source assets are missing. Add the original assets/ folder before building.')
  subprocess.run([sys.executable,str(ROOT/'tools/build_android.py'),'--sync-only'],cwd=ROOT,check=True)
  missing=[n for n in required if not (WEB/n).is_file()]
 print('YGO-Rogue Mod Studio',STUDIO_VERSION,'— native mod adapter. Mods folder:',MODS)
 if missing:
  print('Missing game build files:',', '.join(missing))
  print('Use the complete source tree with assets/ and run Start-Modded-YGO.bat --build (requires Pillow and Node.js).')
  raise SystemExit(2)
 # Detect unsupported campaign source or missing foil resources before opening the browser.
 try:
  patch_campaign_bundle((WEB/'campaign-files.json').read_text(encoding='utf8'))
  for n in (*foil_patch.STATIC,*BOOT_FILES): (Path(__file__).with_name(n)).read_bytes()
 except Exception as e:raise SystemExit('Mod Studio campaign/foil preflight failed: '+str(e)) from e
 duplicates=duplicate_archives()
 if duplicates:raise SystemExit('Duplicate mod IDs in mods/: '+json.dumps(duplicates,ensure_ascii=False))
 if a.check:return
 MODS.mkdir(exist_ok=True)
 try:server=StudioServer(('127.0.0.1',PORT),Handler)
 except OSError as e:raise SystemExit(f'Cannot bind localhost port {PORT}: {e}\nClose the previous game launcher console and restart this BAT. Do not start a second server or switch ports (your browser saves use the original address).') from e
 with server:
  # Run the production server first, then verify the exact URL over HTTP.
  worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
  try:
   try:probe_server(server)
   except Exception as e:raise SystemExit('Local HTTP self-test FAILED: '+str(e)+'\nClose all old launchers and retry. The browser was not opened.') from e
   url=f'http://127.0.0.1:{PORT}{START_PATH}?launch={server.launch_id}'
   print('HTTP self-test: PASS (start, status, game, JavaScript, CSS, campaign)',flush=True)
   print('Launch ID:',server.launch_id,flush=True)
   print('Modded game:',url,'(keep this window open; Ctrl+C to stop)',flush=True)
   print('Game root:',ROOT,'\nServer check:',f'http://127.0.0.1:{PORT}{STATUS_PATH}',flush=True)
   if not a.no_browser:
    if not webbrowser.open(url):print('Browser did not open automatically. Open the Modded game URL above.',flush=True)
   while worker.is_alive():worker.join(0.5)
  except KeyboardInterrupt:pass
  finally:server.shutdown();worker.join()
if __name__=='__main__':main()

"""Local-only adapter for YGO-Rogue 0.2.72. No original files are patched on disk."""
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlsplit, parse_qs
import argparse, json, os, re, sys, webbrowser, threading, subprocess, zipfile, shutil, socket, secrets, http.client
from html import escape
ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/'android/web'
MODS=ROOT/'mods'
from archive_limits import MAX_BYTES as MAX, MAX_MIB, MAX_FILES
import game_paths
import studio_match
import studio_foil_patch as foil_patch
import studio_collection_patch as collection_patch
import studio_wiki_patch as wiki_patch
import studio_roster_patch as roster_patch
import studio_menu_patch as menu_patch
import studio_boss_patch as boss_patch
import studio_xyz_patch as xyz_patch
# The launcher's version choice (1.3.0) starts an older installed version on its own address, so its browser saves stay
# apart from the newest version's.
PORT=int(os.environ.get('YGO_ROGUE_PORT') or 4187)
OFFLINE=os.environ.get('YGO_STUDIO_ONLINE')!='1'  # online play stays off until the servers question is settled
STUDIO_VERSION="0.8.2"
START_PATH="/studio-start.html"
STATUS_PATH="/studio-status.json"
START_ALIASES={START_PATH,"/__ygomod/start-0.4.17.html",f"/__ygomod/start-{STUDIO_VERSION}.html","/studio-start-0.4.18.html","/studio-start-0.4.19.html","/__ygomod/start-0.4.18.html","/__ygomod/start-0.4.19.html","/studio-start-0.4.20.html","/__ygomod/start-0.4.20.html","/studio-start-0.4.21.html","/__ygomod/start-0.4.21.html"}
GAME_PATH=f"/studio-game-{STUDIO_VERSION}.html"
# Studio 0.7 online (Andi, 2026-12-16): the game goes online only with the Studio's own servers, named in
# <game folder>/mods/.launcher/online.json as {"rooms": "https://…", "replays": "https://…", "stats": "https://…"}.
# Without that file (or with a bad one) everything stays offline as before. Thronior's servers are never used.
# Studio 0.7.4 (Andi, 2026-12-17): the Studio ships Andi's servers in modloader/online-servers.json and uses them when
# there is no online.json. {"offline": true} in online.json keeps a game offline; other addresses in it win.
ONLINE_FILE=MODS/'.launcher'/'online.json'
DEFAULT_ONLINE_FILE=Path(__file__).with_name('online-servers.json')
THRONIOR_HOSTS=('hadow--un--esktop.workers.dev',)
def online_servers(path=None):
 """The three server addresses from online.json ({rooms, replays, stats}, https origins), or None = offline."""
 try:data=json.loads(Path(path or ONLINE_FILE).read_text(encoding='utf-8-sig'))
 except (OSError,ValueError):return None
 if not isinstance(data,dict):return None
 out={}
 for key in ('rooms','replays','stats'):
  raw=data.get(key)
  if not isinstance(raw,str):return None
  try:u=urlsplit(raw.strip());port=u.port
  except ValueError:return None
  host=(u.hostname or '').lower()
  # The tests (tests/test_online.py) use a local fake server: plain http on this computer, only with this switch.
  if os.environ.get('YGO_STUDIO_ONLINE_TEST')=='1' and u.scheme=='http' and host=='127.0.0.1' and port and not (u.username or u.password or u.query or u.fragment or u.path not in ('','/')):
   out[key]=f'http://127.0.0.1:{port}';continue
  if u.scheme!='https' or not host or u.username or u.password or port or u.query or u.fragment or u.path not in ('','/'):return None
  if not all(part and all(c.isalnum() or c=='-' for c in part) for part in host.split('.')) or '.' not in host:return None
  if any(host==t or host.endswith('.'+t) for t in THRONIOR_HOSTS):return None
  out[key]='https://'+host
 return out
def configured_servers(own=None,default=None):
 own=Path(own or ONLINE_FILE);default=Path(default or DEFAULT_ONLINE_FILE)
 if own.is_file():
  try:
   if json.loads(own.read_text(encoding='utf-8-sig')).get('offline') is True:return None
  except (OSError,ValueError,AttributeError):return None
  return online_servers(own)
 return online_servers(default) if default.is_file() else None
# The release CI's other browser tests run offline (no duel-log question in front of their clicks): YGO_STUDIO_SHIPPED_SERVERS=off.
ONLINE=configured_servers(default=Path(os.devnull+'.none') if os.environ.get('YGO_STUDIO_SHIPPED_SERVERS')=='off' else None)
def online_csp(servers):
 origins=list(dict.fromkeys(servers.values()))
 return "connect-src 'self' blob: data: "+' '.join(f"{o} {'wss' if o.startswith('https:') else 'ws'}:{o.split(':',1)[1]}" for o in origins)
STUDIO_MARK=__import__('hashlib').sha256(f'studio-{STUDIO_VERSION}|'.encode()).hexdigest()[:12]
BOOT_FILES={"studio-start.js":"text/javascript; charset=utf-8","studio-start.html":"text/html; charset=utf-8"}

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
 # Studio 0.8 (game 0.2.67 formats its code): anchors match whatever the formatting (studio_match.py).
 found=studio_match.contains(source,old)
 if not found:miss(old)
 return found

def replace_once(source,old,new):
 out=studio_match.apply(source,old,new,python=CURRENT_FILE.endswith('.py') or CURRENT_FILE=='campaign-files.json')
 if out is None:
  miss(old);return source
 return out

# Game 0.2.67 sorts its web files into android/web/src/<area>/ and android/web/public/. The Studio names them by file
# name as before; web_file() finds the file wherever the game keeps it (game_paths.py).
def web_file(name,web=None):
 return game_paths.web_file(name,web or WEB)

class Bundle(dict):
 """campaign-files.json, its Python modules also found by their file name (game 0.2.67 keeps them under game/<folder>/,
 imported by flat names). A new module goes to game/modding/."""
 def _key(self,k):
  if dict.__contains__(self,k) or '/' in k or not k.endswith('.py'):return k
  for full in self.keys():
   if full.endswith('/'+k):return full
  return k if not any(x.startswith('game/') for x in self.keys()) else 'game/modding/'+k
 def __getitem__(self,k):return dict.__getitem__(self,self._key(k))
 def __setitem__(self,k,v):dict.__setitem__(self,self._key(k),v)
 def __contains__(self,k):return dict.__contains__(self,self._key(k))
 def get(self,k,d=None):return dict.get(self,self._key(k),d)

def patch_campaign_bundle(raw):
 global CURRENT_FILE
 before,CURRENT_FILE=CURRENT_FILE,'campaign-files.json'
 try:return _patch_campaign_bundle(raw)
 finally:CURRENT_FILE=before

def _patch_campaign_bundle(raw):
 files=Bundle(json.loads(raw))
 # Game 0.2.69 ships the campaign precompiled (campaign-pyc.zip), used when its key matches "game/pyc.key" here. That
 # bytecode is of the unpatched sources and Python would run it instead of the Studio's: without the key the game
 # compiles the served (patched) sources itself.
 dict.pop(files,'game/pyc.key',None)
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
 # Game 0.2.66 reads "deck_alternatives" itself but plays only the first deck of a tier; the Studio keeps every
 # alternative (studio_rules.encounter_deck). Game 0.2.68 dropped its "limited_list" handling after the rows.
 start=src.index('        alternatives = opponent.get("deck_alternatives")')
 end=src.index('        content.FIXED_OPPONENTS[str(character_id)] = rows',start)
 src=src[:start]+'''        from studio_rules import tier_groups

        groups = tier_groups(opponent)
        index = json.loads((game_path.DATA / "decks/index.json").read_text(encoding="utf8"))
        missing = [
            d
            for group in groups
            for d in group
            if not (game_path.DATA / "decks" / (index.get(d, d) + ".ydk")).exists()
        ]
        if missing:
            raise ValueError(f"{character['name']} names decks that do not exist: {', '.join(missing)}")
        rows = [
            dict(character=character_id, name=character["name"], tier=t + 1, deck=group[0], alternatives=group)
            for t, group in enumerate(groups)
        ]
'''+src[end:]
 # Studio 0.7: a mod duelist unlocked by a run won with another mod duelist names it by key ("won_as:<key>"). The game
 # reads won_as metrics as numbers in three places, so keys become this start's numbers once every duelist is added.
 marker="    # Mod duelists' progress follows them to this start's numbers (mod_saves.py)."
 src=replace_once(src,marker,"""    for _rule in content.PROGRESSION['unlocks'].values():
        _metric = str(_rule.get('metric', ''))
        if _metric.startswith('won_as:') and not _metric[7:].lstrip('-').isdigit():
            _rule['metric'] = 'won_as:%d' % CHARACTER_KEYS.get(_metric[7:], -1)
"""+marker)
 # Studio 0.7: relics.json "studio_effects" (studio_rules.relic_effects_lua), also beside blocks.
 # Studio 0.7: a relic of an era no installed mod adds is left out (relics.json "era", studio_rules.era_missing).
 src=replace_once(src,"                key = str(raw.get('key', ''))\n                if not RELIC_KEY.match(key):","                key = str(raw.get('key', ''))\n                from studio_rules import era_missing, run_recipe\n                if era_missing(raw):\n                    continue\n                raw = run_recipe(raw)\n                if not RELIC_KEY.match(key):")
 # Game 0.2.66 reads "studio_effects" itself (mod_hooks.studio_effects_lua) but knows only the game's effect kinds; the
 # Studio's own kinds (level_shift, grant_tuner, banish_synchro, level_match, ...) come from studio_rules.relic_effects_lua.
 src=replace_once(src,"                studio = studio_effects_lua(raw.get('studio_effects'))","                from studio_rules import relic_effects_lua\n                studio = relic_effects_lua(raw.get('studio_effects'))")
 # Studio 0.7: a mod's own Synchro and Xyz Monsters and the "detach" cost, built from blocks without Lua (studio_cards.py).
 files['studio_cards.py']=Path(__file__).with_name('studio_cards.py').read_text(encoding='utf8')
 src=replace_once(src,"    import randomizer\n    for cid in ids:","    import randomizer\n    import studio_cards\n    studio_cards.install(randomizer, sys.modules[__name__])\n    for cid in ids:")
 src=replace_once(src,"        problem = block_problem(spec, randomizer) or resolve_boards(spec, game) or summon_spec(card, spec, game, randomizer)","        problem = studio_cards.problem(card) or block_problem(spec, randomizer) or resolve_boards(spec, game) or summon_spec(card, spec, game, randomizer)")
 src=replace_once(src,"            text = card['desc'] or block_card_text(card, spec, randomizer)\n","            text = card['desc'] or block_card_text(card, spec, randomizer)\n            script, text = studio_cards.summon_procedure(card, script, text, randomizer)\n")
 files['mod_hooks.py']=src
 # Studio 0.7: eras in standard runs (studio_rules.era_*): opponents, shop, guaranteed packs; era relics.
 files['mod_shop_items.py']=replace_once(files['mod_shop_items.py'],"    import mod_hooks\n    if not mod_hooks.enabled():\n        return\n    shop = _load()","    import mod_hooks\n    from studio_rules import era_shop\n    era_shop(run, items, rng)\n    if not mod_hooks.enabled():\n        return\n    shop = _load()")
 files['archetype_relics.py']=replace_once(files['archetype_relics.py'],"    remaining = list(options)\n    result = []\n    relic_weights = offer_weights(remaining, run, favored, favor)\n","    from studio_rules import relic_allowed\n    options = [k for k in options if relic_allowed(run, k)]\n    remaining = list(options)\n    result = []\n    relic_weights = offer_weights(remaining, run, favored, favor)\n")
 files['archetype_relics.py']=replace_once(files['archetype_relics.py'],"    remaining = list(options)\n    result = []\n    relic_weights = offer_weights(remaining, run, favored, favor, prices, shop=True)\n","    from studio_rules import relic_allowed\n    options = [k for k in options if relic_allowed(run, k)]\n    remaining = list(options)\n    result = []\n    relic_weights = offer_weights(remaining, run, favored, favor, prices, shop=True)\n")
 # Era Gate fuses from the run's gates (studio_rules.era_recipes) before the game fuses or checks.
 files['relic_fusions.py']=replace_once(files['relic_fusions.py'],' made=[]\n for key in ORDER:',' __import__(\'studio_rules\').era_recipes(run)\n made=[]\n for key in ORDER:')
 files['relic_fusions.py']=replace_once(files['relic_fusions.py'],' owned=run.get(\'artifacts\',[]);sets=[fused',' __import__(\'studio_rules\').era_recipes(run)\n owned=run.get(\'artifacts\',[]);sets=[fused')
 files['relic_fusions.py']=replace_once(files['relic_fusions.py'],"INCLUDES={'jar_of_greed':('dice_jar','cyber_jar','morphing_jar_2'),'grand_bazaar':('booster_shelf',)}","INCLUDES={'jar_of_greed':('dice_jar','cyber_jar','morphing_jar_2'),'grand_bazaar':('booster_shelf',),'time_traveler':('duelist_catalogue',)}")
 src=files['content.py']
 src=replace_once(src,'def opponent_record(round_index, index: int, loop=0):','def opponent_record(round_index, index: int, loop=0, run=None):')
 src=replace_once(src," return read(row['deck'],row)\n\n# Coin milestones", " from studio_rules import encounter_deck\n deck=encounter_deck(row,round_index,index,loop,run)\n return read(deck,dict(row,deck=deck))\n\n# Coin milestones")
 # Strength tiers (Studio 0.5): a mod opponent with "studio_tiers" (e.g. [2,3]) only appears in those tiers, so a duelist
 # whose decks are all weak stays out of tier 3, and one with only strong decks stays out of tier 1.
 src=replace_once(src," return list(GAME_DECKS)+([] if loop else"," return [i for i in GAME_DECKS if not (isinstance(i,int) and 0<=i<len(CHARACTERS)) or tier in CHARACTERS[i].get('studio_tiers',(1,2,3))]+([] if loop else")
 # Studio 0.7 (Andi, 2026-12-16): admin packs ("admin_only", the Core Mod's god boosters) are never offered: no shop,
 # drop, draft or reward list sees them, like retired boosters. They stay in PACK_BY_ID, so a pack given by an admin
 # action still opens; ADMIN_PACKS lists them.
 src=replace_once(src,"PACK_BY_ID.update({old:PACK_BY_ID[new] for old,new in PACK_ALIASES.items()})\n","PACK_BY_ID.update({old:PACK_BY_ID[new] for old,new in PACK_ALIASES.items()})\nADMIN_PACKS=[p for p in PACKS if p.get('admin_only')]\nPACKS[:]=[p for p in PACKS if not p.get('admin_only')]\n")
 # Studio 0.7.1 (Andi 2026-12-16: GX cards in the Purple Millennium Puzzle of a Yami Yugi run): the four Millennium
 # Puzzle packs hold every card of the Duel Monsters era, not the cards of later eras' mod packs (packs.json "era").
 src=replace_once(src,'    for booster in sorted(PACKS, key=lambda p: p["id"] not in kinds):\n','    for booster in sorted(\n        [p for p in PACKS if not int(p.get("era") or 0)], key=lambda p: p["id"] not in kinds\n    ):\n')
 files['content.py']=src
 # Studio 0.7.1 (Andi, 2026-12-16): Era Mode's Era Journey is built from the installed era mods whenever the game reads
 # the mods' timelines (studio_rules.era_journey), so a 5D's mod or a modder's own era extends it without a rebuild.
 files['run_timeline.py']=replace_once(files['run_timeline.py'],"                _problem(f'{mod}: timeline.json \"default\" names \"{raw[\"default\"]}\", which is not one of its timelines')\n    return _data\n","                _problem(f'{mod}: timeline.json \"default\" names \"{raw[\"default\"]}\", which is not one of its timelines')\n    return __import__('studio_rules').era_journey(_data)\n")
 src=files['campaign_expansion.py']
 src=replace_once(src,'  # Reserve the premium slot first; exclude already-pulled identities everywhere.', '''  if 'rarity_draw_weights' in p:
   from studio_rules import weighted_pack
   return weighted_pack(p,common,rare,basic,rng,g.print_identity,card_rarity.weight,card_rarity.choose)
  # Reserve the premium slot first; exclude already-pulled identities everywhere.''')
 src=replace_once(src,'round_index, rng: Rng = random, opponent=None, tutorial_variant=0, loop=0\n    ):','round_index, rng: Rng = random, opponent=None, tutorial_variant=0, loop=0, run=None\n    ):')
 src=replace_once(src,"opponent_record(round_index,opponent if opponent is not None else 2,loop)['main']", "opponent_record(round_index,opponent if opponent is not None else 2,loop,run=run)['main']")
 # The same run context for every deck read, including curse planning, Copycat and the actual duel.
 src=studio_match.apply_all(src,"opponent_record(deck_round(run),opponent,run.get('loop',0))", "opponent_record(deck_round(run),opponent,run.get('loop',0),run=run)",python=True)
 src=studio_match.apply_all(src,"opponent_record(deck_round(run),run['opponent'],run.get('loop',0))", "opponent_record(deck_round(run),run['opponent'],run.get('loop',0),run=run)",python=True)
 src=studio_match.apply_all(src,"run.get('tutorial_variants',{}).get(str(run['opponent']),0),loop=run.get('loop',0))", "run.get('tutorial_variants',{}).get(str(run['opponent']),0),loop=run.get('loop',0),run=run)",python=True)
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
  src=replace_once(src,'                run.get("tutorial_variants", {}).get(str(opponent), 0),\n            )\n            import deck_view', '                run.get("tutorial_variants", {}).get(str(opponent), 0),\n                loop=run.get("loop", 0),\n                run=run,\n            )\n            import deck_view')
  src=replace_once(src,'content.opponent_record(run["round"], opponent)["extra"]', 'content.opponent_record(run["round"], opponent, run.get("loop", 0), run=run)["extra"]')
  files['tag_campaign.py']=src
 if 'feedback_update.py' in files:
  files['feedback_update.py']=replace_once(files['feedback_update.py'],"opponent_record(__import__('content').deck_round(run) if 'round' in run else 0,run['opponent'],run.get('loop',0))", "opponent_record(__import__('content').deck_round(run) if 'round' in run else 0,run['opponent'],run.get('loop',0),run=run)")
 if 'reward_slots.py' in files:
  files['reward_slots.py']=replace_once(files['reward_slots.py'],"record=opponent_record(round_index,opponent,loop)","record=opponent_record(round_index,opponent,loop,run=run)")
 # The native pack inspection uses its own odds algorithm. For new four-rarity packs,
 # estimate inclusion with the actual draw routine, using an isolated deterministic RNG.
 src=files['pack_odds.py']
 src=replace_once(src,"    pack = content.PACK_BY_ID[pid]\n    # A mod pack",'''    pack = content.PACK_BY_ID[pid]
    p = pack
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
    # A mod pack''')
 files['pack_odds.py']=src
 if 'campaign_catalog.py' in files:
  files['campaign_catalog.py']=replace_once(files['campaign_catalog.py'],"""        for opponent in content.eligible_opponents(tier * 3 + 1):
            add(
                opponent,
                content.opponent_record(tier * 3 + 1, opponent),
                "Tier " + str(tier + 1),
            )
""","""        for opponent in content.eligible_opponents(tier * 3 + 1):
            record = content.opponent_record(tier * 3 + 1, opponent)
            alternatives = record.get("alternatives", [])
            if len(alternatives) > 1:
                from deck_files import read

                for n, deck in enumerate(alternatives, 1):
                    add(opponent, read(deck, dict(record, deck=deck)), f"Tier {tier + 1} / Deck {n}")
            else:
                add(opponent, record, "Tier " + str(tier + 1))
""")
 # v0.4.9: exclude non-boss characters from all boss routes, including fallback and preview.
 src=files['campaign_expansion.py']
 src=replace_once(src,"  eligible=eligible_opponents(deck_round(run),run.get('loop',0))\n  choices+=", "  eligible=eligible_opponents(deck_round(run),run.get('loop',0))\n  if boss:eligible=[i for i in eligible if CHARACTERS[i].get('boss_allowed',True)]\n  choices+=")
 # Studio 0.7: a standard run's opponents come from its duelist's era (studio_rules.era_opponents); the screen's
 # guaranteed packs too (era_routes).
 src=replace_once(src,"  if boss:eligible=[i for i in eligible if CHARACTERS[i].get('boss_allowed',True)]\n","  if boss:eligible=[i for i in eligible if CHARACTERS[i].get('boss_allowed',True)]\n  from studio_rules import era_opponents\n  eligible=era_opponents(run,eligible)\n")
 src=replace_once(src,"  mod_hooks.run('routes',run=run,rng=rng)","  from studio_rules import era_routes\n  era_routes(run,rng)\n  mod_hooks.run('routes',run=run,rng=rng)")
 # The shop's own pack picks (restock and the top-up after a purchase) skip packs of locked eras (studio_rules.era_pack_ok).
 for pool in ("options=[p['id'] for p in PACKS if (not p.get('draft_only') or ar.has(run,'duelist_catalogue')) and p['id'] not in current and","pack_pool=[p['id'] for p in PACKS if (not p.get('draft_only') or ar.has(run,'duelist_catalogue')) and p['id'] not in tied_ids and"):
  src=replace_once(src,pool,pool.replace(" and p['id'] not in"," and __import__('studio_rules').era_pack_ok(run,p['id']) and p['id'] not in",1))
 # Studio 0.7 (Andi, 2026-12-16): alternate artworks do not make a card more common in the shop. Every print is its own
 # card in the single stock, so Blue-Eyes with 8 prints came up about 8 times as often; now each name counts once (its
 # weight is shared by its prints) and the shop shows one print of a name at a time.
 old="   return sorted(cards,key=lambda c:rng.random()**(1/((4 if c['id'] in like else 1)*card_rarity.weight(c['id'])*boost.get(c['id'],1.0)*modded.get(c['id'],1.0)*poly.get(c['id'],1.0)*(backrow_boost if c['id'] in backrow_ids else 1)*shop_rewards.focus_weight(c,focus))),reverse=True)[:count]"
 new="   from studio_rules import one_print_each\n   prints=__import__('collections').Counter(g.print_identity(c['id']) for c in cards)\n   return one_print_each(sorted(cards,key=lambda c:rng.random()**(prints[g.print_identity(c['id'])]/((4 if c['id'] in like else 1)*card_rarity.weight(c['id'])*boost.get(c['id'],1.0)*modded.get(c['id'],1.0)*poly.get(c['id'],1.0)*(backrow_boost if c['id'] in backrow_ids else 1)*shop_rewards.focus_weight(c,focus))),reverse=True),count)"
 src=replace_once(src,old,new)
 src=replace_once(src,"  remaining=[c for c in eligible if c not in top]\n  rest=stock_sample(remaining,4,affinity=True)","  shown={g.print_identity(c['id']) for c in top}\n  remaining=[c for c in eligible if c not in top and g.print_identity(c['id']) not in shown]\n  rest=stock_sample(remaining,4,affinity=True)")
 files['campaign_expansion.py']=src
 src=files['boss_preview.py']
 # Game 0.2.69: Tag's paired brother boss may be met in any tier (its own condition after this one).
 src=replace_once(src,"or opponent in run.get('defeated_opponents',[]) or (opponent not in eligible_opponents(","or opponent in run.get('defeated_opponents',[]) or not __import__('content').CHARACTERS[opponent].get('boss_allowed',True) or (opponent not in eligible_opponents(")
 # Existing saves may have an invalid boss route already: reroll only if all saved routes are invalid.
 src=replace_once(src,"  if not (plan and run.get('routes') and plan['opponent']==run['routes'][0] and plan.get('curses') is not None):record(run)", "  from content import CHARACTERS\n  if not run.get('routes') or any(not CHARACTERS[i].get('boss_allowed',True) for i in run['routes']):\n   import campaign\n   campaign.routes(run,rng)\n  elif not (plan and run.get('routes') and plan['opponent']==run['routes'][0] and plan.get('curses') is not None):record(run)")
 files['boss_preview.py']=src
 if 'tag_campaign.py' in files:
  src=files['tag_campaign.py']
  src=replace_once(src,"   need=max(0,count-len(run['routes']))\n   if len(choices)<need:","   if boss:choices=[i for i in choices if content.CHARACTERS[i].get('boss_allowed',True)]\n   need=max(0,count-len(run['routes']))\n   if len(choices)<need:")
  src=replace_once(src,"and i not in run['routes'] and i not in choices]","and i not in run['routes'] and i not in choices and (not boss or content.CHARACTERS[i].get('boss_allowed',True))]")
  files['tag_campaign.py']=src
 # Native affinity already creates Type/Attribute and setcode tags dynamically from every loaded card.
 # Add the additional monster mechanic tags needed by expansion eras.
 src=files['relic_affinity.py']
 src=replace_once(src,'    if card_type & TYPE_RITUAL:\n        tags.add("ritual")\n', '    if card_type & TYPE_RITUAL:\n        tags.add("ritual")\n    for bit,label in ((0x1000,"tuner"),(0x2000,"synchro"),(0x800000,"xyz"),(0x800,"gemini")):\n        if card_type&bit:tags.add(label)\n')
 files['relic_affinity.py']=src
 # AI settings are declarative metadata from already merged native weights.json. They never execute mod code.
 files['studio_cpu.py']=Path(__file__).with_name('studio_cpu.py').read_text(encoding='utf8')
 src=files['deck_files.py']
 src=replace_once(src,' result=dict(fallback);result.update(main=[],extra=[],side=[])',' result=dict(fallback);result.update(deck=name,main=[],extra=[],side=[])')
 # Game 0.2.68 binds no opponent deck to the limited list any more (3 copies of a name stay the maximum), as the Studio
 # did since 2026-12-16 ("die gegnerdecks sind nicht an die banlist gebunden"): that patch is gone.
 files['deck_files.py']=src
 src=files['campaign_expansion.py']
 src=replace_once(src,"  rng.shuffle(enemy)\n  run['new_cards_from']=len(run['pool'])", "  rng.shuffle(enemy)\n  if not (fallen or run.get('encore_active') or run.get('secret_challenge') or run.get('history_mode')=='tag' or deck_round(run)==0 and not run.get('loop')):\n   from studio_cpu import profile_for\n   selected_deck=opponent_record(deck_round(run),run['opponent'],run.get('loop',0),run=run).get('deck')\n   profile=profile_for(selected_deck)\n   if profile:request['studio_cpu_profile']=profile\n  run['new_cards_from']=len(run['pool'])")
 files['campaign_expansion.py']=src
 src=files['passives.py']
 src=replace_once(src," lines=['-- SHADOW_RUN_RNG 2'", " profile=(run.get('duel') or {}).get('studio_cpu_profile')\n lines=['-- SHADOW_RUN_RNG 2'")
 src=replace_once(src," recovery=run.get('curses',[]).count('no_recovery')", " if profile:lines.append('-- STUDIO_CPU_PROFILE '+json.dumps(profile))\n recovery=run.get('curses',[]).count('no_recovery')")
 files['passives.py']=src
 foil_patch.bundle(files,replace_once)
 collection_patch.bundle(files,replace_once)
 wiki_patch.bundle(files,replace_once)
 roster_patch.bundle(files,replace_once)
 boss_patch.bundle(files,replace_once)
 # Studio 0.7 online (Andi, 2026-12-16): the admin panel's run manipulators in Tag runs (studio_admin.py).
 files['mod_hooks.py']=replace_once(files['mod_hooks.py'],'packs=content.PACKS, modCoinRules=coin_rules,',"packs=content.PACKS, adminPacks=getattr(content,'ADMIN_PACKS',[]), modCoinRules=coin_rules,")
 files['studio_admin.py']=Path(__file__).with_name('studio_admin.py').read_text(encoding='utf8')
 if 'tag_campaign.py' in files:
  src=files['tag_campaign.py']
  src=replace_once(src,"  else:raise ValueError('Unknown room tool action.')","  elif kind in __import__('studio_admin').KINDS:__import__('studio_admin').queue(self,action)\n  else:raise ValueError('Unknown room tool action.')")
  src=replace_once(src,"   run['routes']=[i for i in run['routes'] if i not in excluded]\n","   run['routes']=[i for i in run['routes'] if i not in excluded]\n   if boss and seat==0:__import__('studio_admin').boss(self,run,excluded)\n")
  old="  for key in ('gold','lp','artifacts','shop','round','curses','cursed_offer','cursed_artifacts','shop_rerolls','shop_general','relic_locks','relic_skips','relic_banishes'):self.shared[key]=deepcopy(host.get(key))"
  src=replace_once(src,old,old+"\n  __import__('studio_admin').after_duel(self,host,winner)")
  # A booster bought in Tag may use up the queued rarity/foil: the buyer's run hands it back to the team.
  src=replace_once(src,"   for key in ('gold','lp','artifacts','shop','fusion_events','greed_relic_taken','relic_locks'):self.shared[key]","   for key in ('gold','lp','artifacts','shop','fusion_events','greed_relic_taken','relic_locks','studio_admin'):self.shared[key]")
  # Studio 0.7.4: mods see a new Tag run once both seats' runs exist, before the team's coins and relics are worked out
  # (hooks.py on_tag_start; Era Mode: the Vagabund's Tag Daily, Andi 2026-12-17).
  src=replace_once(src,"  # The team starts with the host's coins","  __import__('mod_hooks').run('tag_start',session=self,variants=list(variants))\n\n  # The team starts with the host's coins")
  files['tag_campaign.py']=src
 src=files['campaign_expansion.py']
 old='            obtained = list(item.get("xray") or open_shop_pack(run, item, rng))\n'
 src=replace_once(src,old,old+"            obtained = __import__('studio_admin').pack_cards(run, item, obtained)\n")
 src=replace_once(src,"  run['pool']+=obtained;run['purchased']","  if item['kind']=='pack':__import__('studio_admin').bought(run,item,len(run['pool']),obtained)\n  run['pool']+=obtained;run['purchased']")
 # Studio 0.7.1: every reader of an unlock rule (end of run, achievements, character progression) gets "won_as:<n>"
 # with a number, even when a rule still names a mod duelist by key, or one that is not installed (-1: never met).
 # Andi 2026-12-16: "won_as:gx_expansion_by_sairox_ed95_..." stopped the campaign from loading.
 src=replace_once(src,"  rule=PROGRESSION['unlocks'][str(i)]\n  return rule['metric'],rule['target']","  rule=PROGRESSION['unlocks'][str(i)]\n  return __import__('studio_rules').unlock_metric(rule['metric']),rule['target']")
 files['campaign_expansion.py']=src
 return json.dumps(files,ensure_ascii=False)

def studio_card_art():
 """Official card pictures in the game's assets/cards (the game's own and the ones the launcher downloaded)."""
 try:return sorted(int(p.stem) for p in (game_paths.web_assets(WEB.parent.parent)/'cards').glob('*.jpg') if p.stem.isdigit() and int(p.stem)<=99999999)
 except OSError:return []

# Studio 0.7.3: the Extra Deck window says why its Synchro Monsters cannot be Summoned right now (Andi 2026-12-16: the
# Extra Deck showed the cards but no "Special Summon", with a Tuner and monsters on the field). Outside your Main Phase it
# says so; in it, a Synchro Monster with no Summon gets the rule and the Levels of your Tuners and other monsters.
EXTRA_HINT_JS=r"""
const STUDIO_EXTRA_WORDS={en:{phase:'Extra Deck monsters can only be Summoned in your Main Phase.',synchro:'Synchro Summon: 1 Tuner + non-Tuner monsters whose Levels add up to the Synchro Monster\u2019s Level.',field:'Your field',tuners:'Tuners',others:'non-Tuners',none:'none'},
 de:{phase:'Extra-Deck-Monster kannst du nur in deiner Main Phase beschwören.',synchro:'Synchrobeschwörung: 1 Empfänger + Nicht-Empfänger-Monster, deren Stufen zusammen die Stufe des Synchromonsters ergeben.',field:'Dein Feld',tuners:'Empfänger',others:'Nicht-Empfänger',none:'keine'}};
function studioExtraHint(player,kind){
 if(kind!=='extra'||player!==0||tagUI?.watching||!engine)return '';
 const w=STUDIO_EXTRA_WORDS[currentLanguage()]||STUDIO_EXTRA_WORDS.en,m=engine.pending,type=c=>Number(engine.data?.[c.code]?.type)||0;
 const extra=(engine.query(0,L.EXTRA)||[]).filter(Boolean),synchros=extra.filter(c=>type(c)&0x2000);
 if(!synchros.length)return '';
 if(!(m?.player===0&&m.type===M.SELECT_IDLECMD))return `<p class="studio-extra-hint">${esc(w.phase)}</p>`;
 const offered=new Set((m.special_summons||[]).filter(c=>c.location===L.EXTRA).map(c=>c.code));
 if(synchros.every(c=>offered.has(c.code)))return '';
 const field=(engine.query(0,L.MZONE)||[]).filter(c=>c&&c.position&5),lv=c=>Number(c.level)||0;
 const list=a=>a.length?a.map(c=>`${engine.name(c.code)} (${lv(c)})`).join(', '):w.none;
 const tuners=field.filter(c=>type(c)&0x1000),others=field.filter(c=>!(type(c)&0x1000));
 return `<p class="studio-extra-hint">${esc(w.synchro)}<br>${esc(w.field)}: ${esc(w.tuners)}: ${esc(list(tuners))} \u00b7 ${esc(w.others)}: ${esc(list(others))}</p>`;
}
"""
def extra_deck_hint(source):
 source=replace_once(source,"${cards.length?'':'<p>This pile is empty.</p>'}${riteSpellsMarkup(player,kind)}","${cards.length?'':'<p>This pile is empty.</p>'}${studioExtraHint(player,kind)}${riteSpellsMarkup(player,kind)}")
 return source+EXTRA_HINT_JS

def name_changer_archetypes(source):
 """Name Changer (Studio 0.7.8, Andi 2026-12-19): the game offers only archetypes its own cards and relics support
 (data/archetypes.json, name_changer) and never a mod's. The Studio offers every archetype the active mods support:
 one with monsters that a mod card's text names in quotes ("Blackwing" monster, a "Gem-Knight" card ...), whether it is a mod's own
 archetype, an EDOPro one or a game one the game left out. Grows with the mods, nothing to keep by hand."""
 old=(" const codes=[...new Set([...own.map(entry=>entry[0]),...monsters.keys()])].filter(code=>!have.has(code)&&names.has(code));\n"
      " return [...list,...codes.map(code=>({setcode:code,name:names.get(code),monsters:monsters.get(code)||0,name_changer:false,mod:true}))];")
 new=(" const codes=[...new Set([...own.map(entry=>entry[0]),...monsters.keys()])].filter(code=>!have.has(code)&&names.has(code));\n"
      " const texts=modCards(mods).added.map(({card})=>String(card.desc||'')).join('\\n'),supported=name=>!!name&&texts.includes('\"'+name+'\"');\n"
      " const NOT_OFFERED=new Set([0x1003]);\n"
      " const offer=(code,name,count)=>!NOT_OFFERED.has(Number(code))&&count>0&&supported(name);\n"
      " const base=list.map(a=>a.name_changer===false&&offer(a.setcode,a.name,Number(a.monsters)||0)?{...a,name_changer:true,studio:true}:a);\n"
      " const out=[...base,...codes.map(code=>({setcode:code,name:names.get(code),monsters:monsters.get(code)||0,name_changer:offer(code,names.get(code),monsters.get(code)||0),mod:true}))];\n"
      " // One entry per name in the picker (EDOPro has two \"Number\" codes): the one with more monsters.\n"
      " const best=new Map();for(const a of out)if(a.name_changer!==false&&(!best.has(a.name)||(best.get(a.name).monsters||0)<(a.monsters||0)))best.set(a.name,a);\n"
      " return out.map(a=>a.name_changer!==false&&a.studio||a.mod&&a.name_changer?(best.get(a.name)===a?a:{...a,name_changer:false}):a);")
 return replace_once(source,old,new)

def original_transform(name,source):
 if name=='duel.js':
  # The native AI checks legality/eligibility first; change only the ranking of its activation candidates.
  source=replace_once(source,"this.fusionSupport={}","this.studioCpuProfile=JSON.parse(String(args[8]||'').match(/^-- STUDIO_CPU_PROFILE (.+)$/m)?.[1]||'null');this.fusionSupport={}")
  source=replace_once(source,'const rank=rankedDecision(this,m);',"const rank=rankedDecision(this,m);const activationRank=(a,b)=>{const profile=p===1?this.studioCpuProfile:null;if(!profile)return rank(a,b);const score=x=>{const type=Number(this.data[x.c?.code]?.type||0);const key=type&1?'monster':type&2?'spell':type&4?'trap':null;return x.score>0&&Number.isFinite(x.score)&&key?x.score*Number(profile[key]||1):x.score};return rank({...a,score:score(a)},{...b,score:score(b)})};")
  source=replace_once(source,'.filter(x=>x.score!==null&&x.score>=80).sort(rank)', '.filter(x=>x.score!==null&&x.score>=80).sort(activationRank)')
  return replace_once(source,'.filter(x=>Number.isFinite(x.score)&&x.score>=0&&!this.effectYesRepeats({code:x.c.code,player:p})).sort(rank)', '.filter(x=>Number.isFinite(x.score)&&x.score>=0&&!this.effectYesRepeats({code:x.c.code,player:p})).sort(activationRank)')
 if name=='mod-store.js':
  # Studio 0.4.x kept every file of an installed mod as a Blob in IndexedDB. Since 0.2.62 the game reads text files
  # (cards/cards.json ...) as bytes, so such an old record failed with "is not valid JSON: ... not of type
  # 'ArrayBuffer'" (Andi, 2026-12-16). Turn its text Blobs back into bytes when the mod is read; pictures and sounds
  # may stay Blobs (0.2.62's own large-mod format).
  return replace_once(source," return meta?{...record,...meta,files:record.files}:record;\n}"," if(record.files instanceof Map)for(const [path,value] of record.files)if(typeof Blob!=='undefined'&&value instanceof Blob&&/\\.(json|ydk|lua|js|mjs|py|css|md|txt|csv)$/i.test(path))record.files.set(path,new Uint8Array(await value.arrayBuffer()));\n return meta?{...record,...meta,files:record.files}:record;\n}")
 if name=='mod-merge.js':
  # Game 0.2.66 leaves "admin_only" packs out of the merge (it has no admin tools). The Studio keeps them: they are never
  # offered (ADMIN_PACKS, patch_campaign_bundle), but the admin panel's gift booster opens them (Sairox Core's Divine Ascension).
  source=replace_once(source,"export const adminOnlyPack=pack=>pack?.admin_only===true;","export const adminOnlyPack=pack=>false&&pack?.admin_only===true;")
  # Old editor archives used a separate Character booster flag. Honor it as native draft_only.
  source=replace_once(source,"    rarities: {},\n    ...pack,\n  };\n","    rarities: {},\n    ...pack,\n  };\n  if (filled.character_booster === true) filled.draft_only = true;\n  delete filled.character_booster;\n")
  # Game 0.2.67 knows "Synchro Monster" itself (0x2021, always an effect); a Studio Synchro is an effect monster only
  # when it has effect blocks, like a Fusion (0x41).
  source=replace_once(source,'"Fusion Monster": 0x41,','"Fusion Monster": 0x41,"XYZ Monster":0x800001,')
  source=replace_once(source,'"Synchro Monster": 0x2021,','"Synchro Monster": 0x2001,')
  # Studio 0.7: a mod's own Synchro and Xyz Monsters are built from blocks too (studio_cards.py), effect or not.
  source=replace_once(source,"/Fusion/.test(card.type||'')&&card.materials?.length>0||","/Fusion/.test(card.type||'')&&card.materials?.length>0||!!(card.synchro||card.xyz)||")
  source=name_changer_archetypes(source)
  return source.replace('is not a Fusion Monster, so it cannot go in the Extra Deck','is not an Extra Deck monster, so it cannot go in the Extra Deck')
 if name=='cpu-viewer.js':
  # Studio 0.7.6: Tuner, Synchro and Xyz in the type line (studioTypeLine, card-inspection.js).
  source=replace_once(source,"displayCardText} from './card-inspection.js';","displayCardText,studioTypeLine} from './card-inspection.js';")  # 0.2.69: more names before it
  return replace_once(source,'${typeIcon(card)}${esc(card.type || "")} \u00b7 ','${typeIcon(card)}${esc(studioTypeLine(card))} \u00b7 ')
 if name=='mobile.js':
  # Studio 0.7.6: Tuner, Synchro and Xyz in the card stats' type line (studioTypeLine, card-inspection.js).
  source=replace_once(source,"displayCardText} from './card-inspection.js';","displayCardText,studioTypeLine} from './card-inspection.js';")  # 0.2.69: more names before it
  source=replace_once(source,"${icon('type-'+key)}${esc(cardInfo.type)} \u00b7 ","${icon('type-'+key)}${esc(studioTypeLine(cardInfo))} \u00b7 ")
  return extra_deck_hint(source).replace('card(r.pool[i]).data.type&64','card(r.pool[i]).data.type&(0x40|0x2000|0x800000)').replace('formatPackChance(x.chance)',"(x.estimated?'~':'')+formatPackChance(x.chance)").replace('Odds per 9-card pack, rounded',"${entries.some(x=>x.estimated)?'Estimated odds per 9-card pack':'Odds per 9-card pack, rounded'}")
 if name=='engine.js':
  # MR2 only when an Xyz monster actually participates in the duel (unless explicit rules were supplied).
  marker='flags:rules===2?D.MODE_MR2:(D.MODE_MR1??D.MODE_GOAT)'
  return replace_once(source,marker,'flags:(rules===2||(rules==null&&[...extra,...enemyExtra,...(tagTeams||[]).flatMap(t=>t.flatMap(d=>d.extra||[]))].some(c=>Number(this.data[c]?.type)&0x800000)))?D.MODE_MR2:(D.MODE_MR1??D.MODE_GOAT)')
 if name=='mod-loader.js':
  # The browser has no ShadowDesktop/ShadowNative bridge; the Studio server serves the mods folder (mod-folder.js).
  old="if(typeof globalThis.ShadowDesktop?.modsFolder==='function'||typeof globalThis.ShadowNative?.modsFolderList==='function'){"
  source=replace_once(source,old,'if(true){')
  # Studio 0.7 online: rooms, the room list and Quick Match pair only equal room versions. "+s" + 12 hex of SHA-256 over
  # the Studio version and every active mod's id@version (Core Mod included), so Studio players meet only Studio players
  # with the same mods and versions (in-game "+m" stays as it is).
  old='    (byte) => byte.toString(16).padStart(2, "0"),\n  ).join("");\n'
  source=replace_once(source,old,old+f"state.studioMark=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode('studio-{STUDIO_VERSION}|'+state.mods.map(m=>m.id+'@'+m.manifest.version).sort().join('|')))),n=>n.toString(16).padStart(2,'0')).join('').slice(0,12);")
  # Studio 0.7.1: an official card a mod adds without its own picture uses the picture the launcher downloaded into
  # assets/cards (card_images.py), not the game's drawn stand-in (Andi 2026-12-16: GX starting cards without art).
  source=replace_once(source,"  const id=Number(card.id);if(before.has(id)||state.cardArt.has(id))continue;","  const id=Number(card.id);if(before.has(id)||state.cardArt.has(id)||STUDIO_CARD_ART.has(id))continue;")
  source+='\nconst STUDIO_CARD_ART=new Set('+json.dumps(studio_card_art())+');\n'
  return replace_once(source,"export const roomVersion=version=>state.active?`${version}+m${state.hash.slice(0,12)}`:version;","export const roomVersion=version=>(state.active?`${version}+m${state.hash.slice(0,12)}`:version)+'+s'+(state.active&&state.studioMark||'"+STUDIO_MARK+"');")
 if name=='official-build.js':
  # online.json: the Studio's servers instead of Thronior's (servers.js signs requests to exactly these hosts).
  old=next((line for line in source.splitlines() if line.startswith('export const servers={')),'export const servers={')
  if not need(source,old) or not ONLINE:return source
  return replace_once(source,old,'export const servers='+json.dumps(ONLINE)+';')
 if name=='room-admin.js':
  # The admin panel's run manipulators (studio_admin.py) are run changes: the Tag host applies them (TagSession.admin).
  return replace_once(source,"const RUN_KINDS=new Set(['coins','run-lp','relic-add','relic-remove','curse-add','curse-remove','pool']);","const RUN_KINDS=new Set(['coins','run-lp','relic-add','relic-remove','curse-add','curse-remove','pool','next-boss','next-pack','shop-relic','shop-pack','shop-card','reward-card','gift-pack']);")
 if name=='hub-socket.js':
  # Announcements reach every room hub (Tag, Draft, Collector, spectators): studio-online.js shows them.
  return replace_once(source,"   this.onMessage(e.data);","   globalThis.studioHubMessage?.(e.data);\n   this.onMessage(e.data);")
 if name=='replays.js':
  # The duel log (studio-online.js): only with the player's consent, once per finished duel.
  return replace_once(source,"export function saveRecording(engine){clearTimeout(engine.replaySaveTimer);","export function saveRecording(engine){clearTimeout(engine.replaySaveTimer);if(engine?.replayRecord?.ended)globalThis.studioDuelLog?.(engine);")
 if name=='localized-cards.js':
  # Studio 0.7.3: the type line of a translated card picture names Synchro, Xyz and Tuner (Andi 2026-12-16: "Der weiße
  # Stein der Legende" read [Drache/Effekt], nowhere did a Tuner say Tuner). The game only knew the GX-era kinds.
  # RENDER +100: pictures cached with the old line are drawn again.
  source=replace_once(source,"const RENDER=4;","const RENDER=104;")
  source=replace_once(source,'    [TYPE_RITUAL, "Ritual"],\n    [TYPE_TOON, "Toon"],\n    [TYPE_SPIRIT, "Spirit"],\n    [TYPE_UNION, "Union"],\n',
   '    [TYPE_RITUAL, "Ritual"],\n    [0x2000, "Synchro"],\n    [0x800000, "Xyz"],\n    [TYPE_TOON, "Toon"],\n    [TYPE_SPIRIT, "Spirit"],\n    [TYPE_UNION, "Union"],\n    [0x1000, "Tuner"],\n')
  source=replace_once(source,"      !(type & TYPE_FUSION_OR_RITUAL),","      !(type & (TYPE_FUSION_OR_RITUAL | 0x802000)),")
  # Studio 0.7.11: English cards are drawn again like translated ones (Andi 2026-12-21: "Warum machen wir das anders als
  # bei den deutschen karten?"). 0.7.8 laid a redrawn name box over the English scan as an extra foil layer, which sat
  # wrong in many views. Now the game draws every card picture itself in English too (English name and text in the
  # game's card faces, cached like a translation), and the foil lettering finds the letters on that picture.
  source=replace_once(source,"if(lang!=='en')cache=await caches.open(CACHE_PREFIX+lang);","cache=await caches.open(CACHE_PREFIX+lang);")
  source=replace_once(source,"const eligible=id=>lang!=='en'&&id>0","const eligible=id=>id>0")
  source=replace_once(source,"export function localizedImage(id){\n if(lang==='en')return undefined;\n","export function localizedImage(id){\n")
  source=replace_once(source,"id=Number(id);if(lang==='en'||!eligible(id)","id=Number(id);if(!eligible(id)")
  source=replace_once(source,"export function warmLocalizedCards(ids){\n if(lang==='en'||!ids)return;","export function warmLocalizedCards(ids){\n if(!ids)return;")
  # Game 0.2.72 prints every card through printedText (English included) but still skips cards without a translation.
  return replace_once(source,"return type & TYPE_TOKEN || !localCardText(card) ? null : printedText(card);","return type & TYPE_TOKEN || !(localCardText(card) || (lang === 'en' && card?.name)) ? null : printedText(card);")
 if name=='card-inspection.js':
  # Studio 0.7.3: Synchro and Xyz Monsters are named so in the card window (before: "Effect Monster").
  source=replace_once(source,'  if (cardType & TYPE_MONSTER)\n    return cardType & TYPE_FUSION\n','  if (cardType & TYPE_MONSTER)\n    return cardType & 0x2000 && !(cardType & TYPE_FUSION) ? "Synchro Monster" : cardType & 0x800000 ? "Xyz Monster" : cardType & TYPE_FUSION\n')
  # Studio 0.7.6: the type line under a card's name (the card stats in the duel, the run and the CPU viewer) is built
  # from the card's type bits like the card window, so a Tuner says Tuner (Andi 2026-12-18: Debris Dragon read
  # "Effect Monster · Dragon · WIND"). The card's own type text only knows the GX-era kinds.
  return source+"\nexport const studioTypeLine=c=>Number(c?.data?.type)&1?[...monsterSubtypes(Number(c.data.type)),cardTypeLabel(c)].join(' \u00b7 '):String(c?.type||'');\n"
 if name=='mod-folder.js':
  # Keep original IndexedDB install/trust and seen logic; adapt the folder I/O to HTTP.
  old='function bridge(){'
  if not need(source,old):return source
  # Studio 0.7.3: the standard mods the launcher installed and checked are trusted without asking (archives(), standard).
  source=replace_once(source,"await installMod({files,...info},{from:name});out.installed.push(info.code.length?`${info.manifest.name} (has code: open Mods to trust it)`:info.manifest.name)",
   "const std=!!file.standard&&String(file.standard)===String(info.manifest.id)&&String(file.version||'')===String(info.manifest.version||'');await installMod({files,...info},{from:name,trusted:std});out.installed.push(info.code.length&&!std?`${info.manifest.name} (has code: open Mods to trust it)`:info.manifest.name)")
  # Installed before (untrusted, from an older Studio): trusted now if it is still the launcher's checked file.
  source=replace_once(source," save();\n"," save();\n for(const f of files){if(!f?.standard)continue;try{const m=await getModInfo(String(f.standard));if(m&&!m.trusted&&m.code?.length&&String(m.manifest?.version||'')===String(f.version||''))await updateMod(m.id,{trusted:true})}catch{}}\n")
  source=replace_once(source,"import {getModInfo,installMod} from './mod-store.js';","import {getModInfo,installMod,updateMod} from './mod-store.js';")
  source=replace_once(source,old,old+"""
 return {
  list:async()=>{const r=await fetch('/__ygomod/list',{cache:'no-store'});if(!r.ok)throw Error('Mod folder unavailable');return r.json()},
  // 0.2.63 reads a streamed ZIP as a Blob in slices (up to 2 GB), like Android's modsFolderFileUrl.
  read:null,
  stream:async name=>{const r=await fetch('/__ygomod/file?name='+encodeURIComponent(name),{cache:'no-store'});if(!r.ok)throw Error('it could not be read.');return r.blob()},
  open:null,choose:null,reset:null
 };
""")
  return source
 return source

def online_transform(name,source):
 if name=='mobile.js':
  # Studio 0.7.3: a mod's own start for a duelist (Era Mode: the Vagabund, Andi 2026-12-17 "es gibt den Vagabunden als
  # Charakter"). Each function in globalThis.studioNewRunHooks gets the picked duelist before the New run window; it can
  # start the run itself (select another duelist, start(mode) opens the save slots) and answer true, or hide modes there.
  # studioRun.variant is the picked loadout (Studio 0.7.4: the Vagabund's Daily, Era and Random loadouts).
  source=replace_once(source,"async function newRun(){const level=selectedLevels[selected]||0;","async function newRun(){const studioRun={character:content.characters[selected],index:selected,variant:selectedVariants[selected]||0,select:i=>{selected=i},start:mode=>{newRunEasy=false;newRunMode=mode||'';return showRunSlots(true)},hide:new Set()};for(const hook of globalThis.studioNewRunHooks||[]){try{if(await hook(studioRun))return}catch(error){console.warn('New run hook',error)}}const level=selectedLevels[selected]||0;")
  source=replace_once(source,"${easyRowMarkup(content)}${modeRowsMarkup(content)}","${easyRowMarkup(content)}${modeRowsMarkup(content.modModes?{...content,modModes:{...content.modModes,modes:(content.modModes.modes||[]).filter(m=>!studioRun.hide.has(m.id))}}:content)}")
  # Admin packs (Core Mod god boosters, "admin_only") are not in content.packs; the admin panel can still put one in a
  # Tag shop (studio_admin.py), so the shop and the pack opening find its name and picture in content.adminPacks.
  source=replace_once(source,"const packInfo=id=>content.packs.find(pack=>pack.id===id)||","const packInfo=id=>content.packs.find(pack=>pack.id===id)||(content.adminPacks||[]).find(pack=>pack.id===id)||")
  # Studio 0.7.4: every answer of the campaign reaches studio-online.js (the Daily leaderboard: the Vagabund's Daily, Era
  # Daily and Tag Daily send their best result; Tag: the host's own view of the run).
  source=replace_once(source,"if(!lesson&&!sandbox)noteModCommand(statsRequest.action,statsRequest.value,modRunBefore,state);","if(!lesson&&!sandbox)noteModCommand(statsRequest.action,statsRequest.value,modRunBefore,state);if(!lesson&&!sandbox)try{globalThis.studioRunUpdate?.(statsRequest.action,String(statsRequest.action).startsWith('tag-')?result?.result?.run:state?.run,runLength)}catch(error){console.warn('Run update',error)}")
  # The title screen says which menu page it shows (studio-stats.js puts the info panel on the main page only).
  source=replace_once(source,'<div class="title"><a class="discord-link"','<div class="title" data-menu-page="${menuPage}"><a class="discord-link"')
  source=replace_once(source,"packContent=packs.some(pack=>pack.id===RANDOM_PACK.id)?{...content,packs:[...content.packs,RANDOM_PACK]}:content","packContent=packs.some(pack=>pack.id===RANDOM_PACK.id)?{...content,packs:[...content.packs,...(content.adminPacks||[]),RANDOM_PACK]}:content.adminPacks?.length?{...content,packs:[...content.packs,...content.adminPacks]}:content")
 return source

IMPORT_SPEC=re.compile(r"""((?:\bfrom|\bimport)\s*\(?\s*)(['"])(\.{1,2}/[^'"\n]+?\.js)\2""")
def fix_imports(source,folder=None):
 """Game 0.2.67 keeps its modules in android/web/src/<area>/ and the Studio serves its own at the root. An import the
 Studio added or kept from the flat layout ('./studio-foils.js' in src/packs/, './i18n.js' in a Studio file) points at
 the file's real place, from the root. folder: the importing file's folder (default: android/web)."""
 folder=Path(folder) if folder else WEB
 def fix(m):
  spec=m.group(3)
  if spec.startswith('./studio-') and '/' not in spec[2:]:return f'{m.group(1)}{m.group(2)}/{spec[2:]}{m.group(2)}'
  if (folder/spec).resolve().is_file():return m.group(0)
  found=web_file(Path(spec).name)
  if not found.is_file():return m.group(0)
  return f'{m.group(1)}{m.group(2)}/{found.resolve().relative_to(WEB.resolve()).as_posix()}{m.group(2)}'
 return IMPORT_SPEC.sub(fix,source)

def studio_static(name):
 """A Studio file served at the root: its imports of game modules point at their 0.2.67 folders."""
 data=Path(__file__).with_name(name).read_bytes()
 return fix_imports(data.decode('utf8')).encode() if name.endswith('.js') else data

def transform(name,source):
 found=web_file(name)
 return fix_imports(_transform(name,source),found.parent if found else None)

def _transform(name,source):
 global CURRENT_FILE
 CURRENT_FILE=name
 try:return online_transform(name,xyz_patch.transform(name,boss_patch.transform(name,menu_patch.transform(name,roster_patch.transform(name,wiki_patch.transform(name,collection_patch.transform(name,foil_patch.transform(name,original_transform(name,source),replace_once),replace_once),replace_once),replace_once),replace_once),replace_once),replace_once))
 finally:CURRENT_FILE=''

def online_page(html,servers):
 """The page's own security policy names Thronior's servers: with online.json it names exactly the Studio's servers."""
 import re
 # Game 0.2.67: a comment above the policy names connect-src too, so only the policy's own content attribute is changed.
 html,n=re.subn(r'(http-equiv="Content-Security-Policy"\s+content="[^"]*?)connect-src [^;"]*',lambda m:m.group(1)+online_csp(servers),html,count=1)
 if not n:raise PatchMiss('index.html: connect-src not found')
 return replace_once(html,'<script src="studio-start.js',f'<script type="module" src="studio-online.js?v={STUDIO_VERSION}"></script><script src="studio-start.js')

def online_script(servers):
 src=Path(__file__).with_name('studio-online.js').read_text(encoding='utf8')
 config=json.dumps({'servers':servers,'studio':STUDIO_VERSION,'game':'0.2.72'})
 return replace_once(src,"/*STUDIO_ONLINE_CONFIG*/{servers:{rooms:'',replays:'',stats:''},studio:'',game:''}",config)

CORE_MOD_IDS=('core_by_sairox',)
MEDIA_TYPES={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.gif':'image/gif','.webp':'image/webp','.mp3':'audio/mpeg','.ogg':'audio/ogg','.wav':'audio/wav'}
def core_media(path):
 """A picture or sound of the installed Core Mod for an announcement (core:<path>): (bytes, type) or None."""
 import re
 if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_ ./-]{0,200}',path or '') or '..' in path or '//' in path:return None
 kind=MEDIA_TYPES.get(Path(path).suffix.lower())
 if not kind:return None
 for folder in [MODS/mid for mid in CORE_MOD_IDS]:
  if folder.is_dir() and not folder.is_symlink():
   p=folder/path
   try:
    if p.resolve().is_relative_to(folder.resolve()) and p.is_file() and p.stat().st_size<=20*1024*1024:return p.read_bytes(),kind
   except OSError:pass
 for row in archives():
  try:
   with zipfile.ZipFile(MODS/row['name']) as z:
    names=z.namelist();manifest=[x for x in names if x=='mod.json' or (x.endswith('/mod.json') and x.count('/')==1)]
    if len(manifest)!=1 or z.getinfo(manifest[0]).file_size>65536:continue
    if json.loads(z.read(manifest[0])).get('id') not in CORE_MOD_IDS:continue
    name=manifest[0][:-len('mod.json')]+path
    if name in names and z.getinfo(name).file_size<=20*1024*1024:return z.read(name),kind
  except (OSError,ValueError,KeyError,zipfile.BadZipFile):continue
 return None

def patch_report(web=None):
 """Every patch anchor that is missing in this game version: [(file, anchor)]. Empty = the Studio supports it."""
 global PATCH_MISSES,CURRENT_FILE
 web=Path(web) if web else WEB
 PATCH_MISSES=[]
 try:
  for n in TRANSFORMED:
   try:transform(n,web_file(n,web).read_text(encoding='utf8'))
   except (ValueError,OSError) as e:PATCH_MISSES.append((n,'('+type(e).__name__+') '+str(e)[:160]))
  CURRENT_FILE='campaign-files.json'
  try:patch_campaign_bundle(web_file('campaign-files.json',web).read_text(encoding='utf8'))
  except (ValueError,OSError) as e:PATCH_MISSES.append(('campaign-files.json','('+type(e).__name__+') '+str(e)[:160]))
  return PATCH_MISSES
 finally:PATCH_MISSES=None;CURRENT_FILE=''

TRANSFORMED=('mod-loader.js','official-build.js','room-admin.js','hub-socket.js','replays.js','mod-folder.js','mod-merge.js','mod-store.js','mobile.js','engine.js','duel.js','pack-opening.js','localized-cards.js','card-inspection.js','cpu-viewer.js')+foil_patch.FILES+collection_patch.FILES+tuple(f for f in boss_patch.FILES if f not in foil_patch.FILES+collection_patch.FILES)

STANDARD_SHA={}
def standard_mod(p,s):
 """The id and version of a standard mod the launcher installed and checked (mods/.launcher/standard-mods.json, the
 sha256 from compat.json), or None. The game trusts these without asking (Andi 2026-12-17: Core, GX, Era Relics, Era
 Mode, later 5D's and Zexal: every mod compat.json lists as standard); any other mod with code is still asked about."""
 try:state=json.loads((MODS/'.launcher/standard-mods.json').read_text(encoding='utf8'))
 except (OSError,ValueError):return None
 mid=p.name[:-len('.ygomod')] if p.name.endswith('.ygomod') else ''
 known=state.get(mid) if isinstance(state,dict) else None
 if not isinstance(known,dict) or not known.get('installed') or not known.get('sha256'):return None
 key=(p.name,s.st_size,s.st_mtime_ns)
 if key not in STANDARD_SHA:
  import hashlib
  h=hashlib.sha256()
  with p.open('rb') as f:
   for block in iter(lambda:f.read(1<<20),b''):h.update(block)
  STANDARD_SHA[key]=h.hexdigest()
 if STANDARD_SHA[key]!=str(known['sha256']).lower():return None
 return mid,str(known.get('version') or '')
def archives():
 MODS.mkdir(exist_ok=True)
 rows=[]
 for p in sorted(MODS.iterdir()):
  if p.is_file() and not p.is_symlink() and p.suffix.lower() in ('.ygomod','.zip'):
   s=p.stat();row=dict(name=p.name,size=s.st_size,modified=s.st_mtime_ns//1000000)
   std=standard_mod(p,s)
   if std:row.update(standard=std[0],version=std[1])
   rows.append(row)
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
  # Alpha (Andi, 2026-12-16: "disable alle online modi bis wir sicherheit haben"): the modded game may only talk to
  # this launcher. The browser blocks every other connection: rooms/Tag/Draft, cloud saves, stats, replays, mod downloads.
  if ONLINE:self.send_header('Content-Security-Policy',online_csp(ONLINE))
  elif OFFLINE:self.send_header('Content-Security-Policy',"connect-src 'self' blob: data:")
  self.send_header('Cache-Control','no-store');self.send_header('X-YGO-Studio',STUDIO_VERSION);self.send_header('X-YGO-Launch',getattr(self.server,'launch_id',''));super().end_headers()
 def reply(self,data,typ):
  self.send_response(200);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def do_GET(self):
  # Restrict to intended loopback host, so DNS rebinding cannot expose local files.
  if self.headers.get('Host') not in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'):
   self.send_error(403);return
  u=urlsplit(self.path)
  if u.path in ('/__ygomod/status',STATUS_PATH):
   self.reply(json.dumps({'studio':STUDIO_VERSION,'game':'0.2.72','foils':True,'offline':OFFLINE and not ONLINE,'online':bool(ONLINE),'foil_protocol':2,'start':START_PATH,'game_page':GAME_PATH,'game_root':str(ROOT),'launch_id':getattr(self.server,'launch_id','')}).encode(),'application/json');return
  if u.path=='/studio-online.js':
   if not ONLINE:self.send_error(404);return
   self.reply(fix_imports(online_script(ONLINE)).encode(),'text/javascript; charset=utf-8');return
  if u.path=='/studio-stats.js':
   if not ONLINE:self.send_error(404);return
   self.reply(fix_imports(Path(__file__).with_name('studio-stats.js').read_text(encoding='utf8')).encode(),'text/javascript; charset=utf-8');return
  if u.path=='/__ygomod/core':
   data=core_media(parse_qs(u.query).get('path',[''])[0])
   if data is None:self.send_error(404);return
   self.reply(data[0],data[1]);return
  if u.path=='/multiplayer-config.json' and ONLINE:
   self.reply(json.dumps({'_comment':'Mod Studio: mods/.launcher/online.json','signalingUrl':ONLINE['rooms'],'replaysUrl':ONLINE['replays'],'statsUrl':ONLINE['stats']}).encode(),'application/json');return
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
   if ONLINE:html=online_page(html,ONLINE)
   self.reply(html.encode(),'text/html; charset=utf-8');return
  if name=='campaign-files.json':
   try:self.reply(patch_campaign_bundle(web_file(name).read_text(encoding='utf8')).encode(),'application/json')
   except Exception as e:self.send_error(500,str(e))
   return
  if name in foil_patch.STATIC:
   self.reply(studio_static(name),foil_patch.STATIC[name]);return
  if name in collection_patch.STATIC:
   self.reply(studio_static(name),collection_patch.STATIC[name]);return
  if name in wiki_patch.STATIC:
   self.reply(studio_static(name),wiki_patch.STATIC[name]);return
  if name in roster_patch.STATIC:
   self.reply(studio_static(name),roster_patch.STATIC[name]);return
  if name in menu_patch.STATIC:
   self.reply(studio_static(name),menu_patch.STATIC[name]);return
  base=name.rsplit('/',1)[-1]
  if base in TRANSFORMED and (name==base or (web_file(base) or WEB).resolve()==(WEB/name).resolve()):
   # CSS must be served as CSS, including when a source transformation is applied.
   mime='text/css; charset=utf-8' if base.endswith('.css') else 'text/javascript; charset=utf-8'
   try:self.reply(transform(base,web_file(base).read_text(encoding='utf8')).encode(),mime)
   except Exception as e:self.send_error(500,str(e))
   return
  super().do_GET()
 def translate_path(self,path):
  # Game 0.2.67: android/web/public (Vite's publicDir) ships at the app's root, as in the game's tools/serve_qa.py.
  found=super().translate_path(path)
  if not os.path.exists(found):
   public=super().translate_path('/public'+urlsplit(path).path)
   if os.path.isfile(public):return public
  return found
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
 read('/studio-collection.js',b'export async function openViewer')
 read('/studio-wiki.js',b'export function studioWikiInit')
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

# Runs tools/build_android.py with shutil.copy2 retrying briefly on Windows file locks (Andi, 2026-12-16: WinError 32).
BUILD_WRAPPER="import os,runpy,shutil,sys,time\n_copy2=shutil.copy2\ndef copy2(*a,**k):\n # Windows (WinError 32): a virus scanner or the indexer may hold a freshly written file for a moment. Retry.\n for i in range(8):\n  try:return _copy2(*a,**k)\n  except PermissionError:\n   if i==7:raise\n   time.sleep(0.5*(i+1))\nshutil.copy2=copy2\nimport pathlib,subprocess\n# Game 0.2.67: the build also compiles the styles (sass) and checks the CPU against its JavaScript twin (vitest), both\n# from node_modules, which a player's copy of the game does not have. The built mobile.css ships with the game; the\n# check only guards the game's own development. Both steps are skipped.\nDEV_ONLY=('build_styles.mjs','vitest.mjs')\n_run=subprocess.run\ndef run(cmd,*a,**k):\n if isinstance(cmd,(list,tuple)) and any(str(x).replace(chr(92),'/').endswith(DEV_ONLY) for x in cmd):\n  print('Mod Studio: skipped',' '.join(map(str,cmd[1:2])));return subprocess.CompletedProcess(cmd,0,'','')\n return _run(cmd,*a,**k)\nsubprocess.run=run\n_exists=pathlib.Path.exists\npathlib.Path.exists=lambda self,*a,**k:True if self.as_posix().endswith('node_modules/vitest/vitest.mjs') else _exists(self,*a,**k)\npath=os.path.abspath(sys.argv[1]);sys.argv=sys.argv[1:];sys.path.insert(0,os.path.dirname(path));runpy.run_path(path,run_name='__main__')"

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--check',action='store_true');parser.add_argument('--build',action='store_true');parser.add_argument('--no-browser',action='store_true');a=parser.parse_args()
 if not (ROOT/'VERSION').exists():raise SystemExit('Extract this add-on into the game source root (next to VERSION).')
 version=(ROOT/'VERSION').read_text().strip()
 if version!='0.2.72':raise SystemExit('This adapter is for YGO-Rogue 0.2.72; found '+version)
 for n in TRANSFORMED:transform(n,web_file(n).read_text(encoding='utf8'))
 required=['content.json','campaign-files.json','build.json','system-strings.js','assets/rogue-duelist-logo.png']
 missing=[n for n in required if not web_file(n).is_file()]
 if missing and a.build:
  if not (ROOT/'assets/audio/music/soundtrack.json').is_file():raise SystemExit('Full source assets are missing. Add the original assets/ folder before building.')
  try:subprocess.run([sys.executable,'-c',BUILD_WRAPPER,str(ROOT/'tools/build_android.py'),'--sync-only'],cwd=ROOT,check=True)
  except subprocess.CalledProcessError as e:raise SystemExit(f'Building the game files failed (tools/build_android.py ended with code {e.returncode}). The lines above say why.') from None
  game_paths.forget_files()
  missing=[n for n in required if not web_file(n).is_file()]
 print('YGO-Rogue Mod Studio',STUDIO_VERSION,'— native mod adapter. Mods folder:',MODS)
 if missing:
  print('Missing game build files:',', '.join(missing))
  print('Use the complete source tree with assets/ and run Start-Modded-YGO.bat --build (requires Pillow and Node.js).')
  raise SystemExit(2)
 # Detect unsupported campaign source or missing foil resources before opening the browser.
 try:
  patch_campaign_bundle(web_file('campaign-files.json').read_text(encoding='utf8'))
  for n in (*foil_patch.STATIC,*collection_patch.STATIC,*wiki_patch.STATIC,*roster_patch.STATIC,*menu_patch.STATIC,*BOOT_FILES): (Path(__file__).with_name(n)).read_bytes()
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
    # A window of its own instead of a browser tab, in the browser that has the saves (app_window.py).
    import app_window
    if not app_window.open_game(url,out=lambda t:print(t,flush=True)):print('Browser did not open automatically. Open the Modded game URL above.',flush=True)
   while worker.is_alive():worker.join(0.5)
  except KeyboardInterrupt:pass
  finally:server.shutdown();worker.join()
if __name__=='__main__':main()

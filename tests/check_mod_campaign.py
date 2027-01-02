"""Deep check of mods against the real game campaign, as the Studio launcher loads them (no browser needed).

1. Node merges the mods with the game's own mod-merge.js (Studio patches applied): card, content and campaign
   problems must be empty, exactly what the game shows as "<mod>: ..." messages.
2. CPython imports the patched campaign with the merged mod data and plays every draw a run can make:
   - every opponent a run can meet in each of the 9 duel rounds (eligible_opponents) gets its deck read for that
     round (content.opponent_record): unknown cards, deck size, copy limits;
   - every playable duelist of the mods starts a run (new_run).

Usage (from anywhere; needs Node.js):
  python tests/check_mod_campaign.py --game <game root with modloader/> --mod <file.ygomod> [--mod ...]
Exit code 0 only when nothing failed.
"""
from pathlib import Path
import argparse, json, os, subprocess, sys, tempfile, textwrap

MERGE = r"""
import fs from 'node:fs';
import {readZip} from './mod-zip.js';
import {inspectMod,loadOrder} from './mod-format.js';
import {patchCampaign,patchContent,patchEngineData,patchScripts,modCards} from './mod-merge.js';
const [web,out,...zips]=process.argv.slice(2);
let mods=[];const problems=[];
for(const z of zips){const files=await readZip(fs.readFileSync(z));const info=await inspectMod(files);mods.push({...info,files,id:info.manifest.id,trusted:true,enabled:true});}
const order=loadOrder(mods);mods=order.order;problems.push(...(order.problems||[]));
modCards(mods,problems);
const content=patchContent(JSON.parse(fs.readFileSync(web+'/content.json','utf8')),mods,problems);
const engine=JSON.parse(fs.readFileSync(web+'/engine-data.json','utf8'));patchEngineData(engine,mods);
const scripts=JSON.parse(fs.readFileSync(web+'/scripts.json','utf8'));patchScripts(scripts,mods);
fs.writeFileSync(out+'.content.json',JSON.stringify(content));fs.writeFileSync(out+'.engine.json',JSON.stringify(engine));fs.writeFileSync(out+'.scripts.json',JSON.stringify(scripts));
const files=patchCampaign(JSON.parse(fs.readFileSync(web+'/campaign-files.json','utf8')),mods,problems);
fs.writeFileSync(out,JSON.stringify(files));
console.log(JSON.stringify({problems:[...new Set(problems)],cards:content.cards.length}));
"""

INNER = r"""
import json, sys, traceback
import os
_g = os.path.isfile('game/game_path.py')   # game 0.2.67: the campaign's modules are in game/<area>/
sys.path[:0] = ['game', '.'] if _g else ['.']  # '.': the installed mods' package mods.<name> (mod_hooks)
if _g:
    __import__('game_path').install()
import storage
_profile = storage.profile
def profile():
    p = _profile()
    p['unlocked'] = list(range(5000))
    return p
storage.profile = profile
import campaign, content, run_timeline
base = json.loads(sys.argv[1])
mod_ids = [i for i in range(base, len(content.CHARACTERS))]
failures, read = [], 0
for rd in range(9):
    try:
        eligible = content.eligible_opponents(run_timeline.tier_round({'round': rd}, rd) if hasattr(run_timeline, 'tier_round') else rd, 0)
    except Exception:
        eligible = content.eligible_opponents(rd, 0)
    for idx in eligible:
        if not isinstance(idx, int) or idx < base:
            continue
        try:
            content.opponent_record(rd, idx)
            read += 1
        except Exception as e:
            failures.append(f'round {rd + 1}, opponent {content.CHARACTERS[idx].get("name", idx)}: {e}')
playable = [i for i in mod_ids if i in getattr(content, 'PLAYABLE_IDS', ())]
import campaign as ce
runs = 0
for idx in playable:
    try:
        ce.new_run(idx)
        runs += 1
    except Exception as e:
        failures.append(f'new run as {content.CHARACTERS[idx].get("name", idx)}: {e}')
# Unlock rules: the game reads "won_as:<n>" as a number at the end of every run (campaign_expansion, achievement_model,
# character_progression); a mod duelist named by key must have become this start's number, and name a real duelist.
unlock_rules = 0
for cid, rule in content.PROGRESSION['unlocks'].items():
    metric = str(rule.get('metric', ''))
    if metric.startswith('won_as:'):
        unlock_rules += 1
        try:
            n = int(metric.split(':')[1])
            if not 0 <= n < len(content.CHARACTERS):
                failures.append(f'unlock of {content.CHARACTERS[int(cid)]["name"]}: {metric} names no duelist')
        except ValueError:
            failures.append(f'unlock of {content.CHARACTERS[int(cid)]["name"]}: {metric} is not a duelist number')
try:
    import achievement_model
    p = _profile()
    for i in content.PLAYABLE_IDS:
        metric = str(content.PROGRESSION['unlocks'].get(str(i), {}).get('metric', ''))
        if metric.startswith('won_as:'):
            int(int(metric.split(':')[1]) in p['won_as'])
    achievement_model.entries(p)
    # A rule that still names a duelist by key, or one that is not installed, must not stop the campaign from
    # loading (Andi 2026-12-16: "won_as:gx_expansion_by_sairox_ed95_..." in achievement_model.entries).
    import mod_hooks
    probe = next((str(i) for i in content.PLAYABLE_IDS[2:] if not content.PROGRESSION['unlocks'].get(str(i), {}).get('achievement')), None)
    if probe:
        saved = dict(content.PROGRESSION['unlocks'][probe])
        for key in list(mod_hooks.CHARACTER_KEYS)[:1] + ['no_such_mod_duelist']:
            content.PROGRESSION['unlocks'][probe] = dict(saved, metric='won_as:' + key, target=1)
            achievement_model.entries(p)
            m, _ = campaign.unlock_rule(int(probe))
            int(m.split(':')[1])
        content.PROGRESSION['unlocks'][probe] = saved
except Exception as e:
    failures.append(f'unlock rules cannot be read: {e!r}')
# Eras in standard runs (Studio 0.7): a run plays its duelist's era and every earlier one; Era Gate and
# Time Traveler open the later ones.
import random, relic_fusions, approved_relics, studio_rules
eras_installed = sorted({int(c.get('era') or 0) for c in content.CHARACTERS})
era_report = {}
if len(eras_installed) > 1:
    rng = random.Random(11)
    def play(start, relics=(), rounds=range(1, 9), rolls=3):
        r = campaign.new_run(start, rng)
        r['artifacts'] = list(r['artifacts']) + list(relics)
        relic_fusions.fuse(r)
        seen = dict(opponents=set(), packs=set(), draft=set(), singles=set())
        own = content.CHARACTERS[r['character']]['pack']
        for rd in rounds:
            r['round'] = rd; r['stage'] = 'shop'; r['defeated_opponents'] = []
            for _ in range(rolls):
                campaign.routes(r, rng)
                seen['opponents'] |= {studio_rules.character_era(i) for i in r['routes']}
                for rw in (r.get('route_rewards') or {}).values():
                    if isinstance(rw, dict) and rw.get('key') and not studio_rules.category_open(r, rw['key']):
                        seen.setdefault('locked_categories', set()).add(rw['key'])
                campaign.restock(r, rng)
                for it in r['shop']:
                    if it['kind'] == 'pack' and it['id'] in content.PACK_BY_ID and it['id'] != own:
                        seen['draft' if content.PACK_BY_ID[it['id']].get('draft_only') else 'packs'].add(studio_rules.pack_era(it['id']))
                    if it['kind'] == 'single':
                        seen['singles'] |= studio_rules.card_eras(it['id'])
                        # A single only from packs of eras this run has not opened (Andi 2026-12-16: GX Rock cards
                        # in a Yami Yugi shop).
                        if not any(studio_rules.era_open(r, e, 'era_gate') for e in studio_rules.card_eras(it['id'])):
                            seen.setdefault('locked_singles', set()).add(content.CARD_BY_ID.get(it['id'], {}).get('name', it['id']) if hasattr(content, 'CARD_BY_ID') else it['id'])
        return r, seen
    era1 = next(i for i in content.PLAYABLE_IDS if studio_rules.character_era(i) == 1)
    # The Millennium Puzzle packs (every card of their kind) hold only Duel Monsters era cards.
    for pid in ('WC4-20', 'WC4-21', 'WC4-22', 'WC4-23'):
        pack = content.PACK_BY_ID.get(pid) or {}
        later = [c for c in list(pack.get('common') or []) + list(pack.get('rare') or []) if 0 not in studio_rules.card_eras(c)]
        if later: failures.append(f'{pack.get("name", pid)} holds {len(later)} cards of later eras, e.g. {later[:5]}')
    def report(name, seen):
        era_report[name] = {k: sorted(v) for k, v in seen.items()}
        return era_report[name]
    for name, start, era in (('Yami Yugi', 0, 0), (content.CHARACTERS[era1]['name'], era1, 1)):
        r, seen = play(start)
        report(name, seen)
        past = set(range(era + 1))
        if seen['opponents'] != past: failures.append(f'standard run with {name}: opponents of eras {sorted(seen["opponents"])}, expected {sorted(past)}')
        if seen['packs'] - past or 0 not in seen['packs']: failures.append(f'standard run with {name}: shop packs of eras {sorted(seen["packs"])}')
        if not seen['singles'] & past: failures.append(f'standard run with {name}: no shop singles of eras {sorted(past)}')
        if seen.get('locked_categories'): failures.append(f'standard run with {name}: SHOP BOOST categories of locked eras: {sorted(seen["locked_categories"])}')
        if seen.get('locked_singles'): failures.append(f'standard run with {name}: shop singles of locked eras: {sorted(map(str, seen["locked_singles"]))[:10]}')
    if 'era_gate_gx' in content.ARTIFACTS:   # the Era Relics mod
        # The gates: offered only for a later era; Era Gate GX opens the GX opponents and its packs at once.
        yugi = campaign.new_run(0, rng); jaden = campaign.new_run(era1, rng)
        if not studio_rules.relic_allowed(yugi, 'era_gate_gx'): failures.append('era_gate_gx is not offered in a Duel Monsters run')
        if studio_rules.relic_allowed(jaden, 'era_gate_gx'): failures.append('era_gate_gx is offered in a GX run (no later era is installed)')
        for key in ('era_gate', 'time_traveler'):
            if studio_rules.relic_allowed(yugi, key): failures.append(f'{key} is offered on its own (only by fusing)')
        # Every era gate the mods add, in era order (GX, then 5D's, ZEXAL...): Era Gate fuses from all of them.
        gates = sorted((k for k in content.ARTIFACTS if k.startswith('era_gate_')),
                       key=lambda k: next((i for i, g in enumerate(('era_gate_gx', 'era_gate_5ds', 'era_gate_zexal')) if g == k), 99))
        r, seen = play(0, ['era_gate_gx'], rolls=6)
        report('Era Gate GX', seen)
        if len(gates) == 1 and 'era_gate' not in r['artifacts']: failures.append(f'Era Gate GX did not become Era Gate in a run with only GX after it: {r["artifacts"]}')
        if len(gates) > 1 and 'era_gate' in r['artifacts']: failures.append(f'Era Gate fused from the GX gate alone while {gates[1:]} are installed')
        if seen['opponents'] != {0, 1}: failures.append(f'Era Gate GX: opponents of eras {sorted(seen["opponents"])} only')
        if seen['packs'] != {0, 1}: failures.append(f'Era Gate GX: shop packs of eras {sorted(seen["packs"])} only')
        if len(gates) == 1 and studio_rules.relic_allowed(r, 'era_gate_gx'): failures.append('Era Gate GX is offered again after Era Gate')
        if len(gates) > 1:
            r, seen = play(0, gates, rolls=6)
            report('All era gates', seen)
            if 'era_gate' not in r['artifacts']: failures.append(f'the era gates {gates} did not fuse into Era Gate: {r["artifacts"]}')
            if seen['opponents'] != set(eras_installed): failures.append(f'all era gates: opponents of eras {sorted(seen["opponents"])}, expected {eras_installed}')
        # A 0.7.0 run with Era Rift GX / Time Machine counts as one with the Era Gate.
        old = campaign.new_run(0, rng); old['artifacts'] += ['era_rift_gx', 'time_machine']
        if not studio_rules.era_open(old, 1, 'era_gate') or 'era_gate' not in old['artifacts'] or {'era_rift_gx', 'time_machine'} & set(old['artifacts']):
            failures.append(f'a 0.7.0 run with Era Rift GX and Time Machine did not get the Era Gate: {old["artifacts"]}')
        r, seen = play(0, ['duelist_catalogue'], rolls=8)
        report("Duelist's Catalogue", seen)
        if seen['draft'] != {0}: failures.append(f"Duelist's Catalogue in a Duel Monsters run sells character packs of eras {sorted(seen['draft'])}, expected only 0")
        r, seen = play(era1, ['duelist_catalogue'], rolls=16)
        report("Duelist's Catalogue (GX run)", seen)
        if 1 not in seen['draft'] or seen['draft'] - {0, 1}: failures.append(f"Duelist's Catalogue in a GX run: character packs of eras {sorted(seen['draft'])}")
        r, seen = play(0, gates + ['duelist_catalogue'], rolls=8)
        report('Time Traveler', seen)
        if 'time_traveler' not in r['artifacts']: failures.append(f"Era Gate + Duelist's Catalogue did not fuse: {r['artifacts']}")
        if not approved_relics.has(r, 'duelist_catalogue'): failures.append("Time Traveler does not carry Duelist's Catalogue")
        if seen['opponents'] != set(eras_installed) or seen['packs'] != set(eras_installed) or 1 not in seen['draft']: failures.append(f'Time Traveler: {era_report["Time Traveler"]}')
        # The order with a later era installed too (a 5D's gate, as the 5D's mod would add it): 5D's only after GX, and
        # Era Gate then needs both.
        # Without the 5D's mod a stand-in 5D's gate is added for this check only; the real one is never removed.
        y = campaign.new_run(0, rng); after = campaign.new_run(0, rng)
        fake_5ds = 'era_gate_5ds' not in content.ARTIFACTS
        if fake_5ds: content.ARTIFACTS['era_gate_5ds'] = ('Era Gate 5Ds', 90, 'test')   # only the era checks see it: no run starts meanwhile
        chain = [g for g in gates if g not in ('era_gate_gx', 'era_gate_5ds')]   # gates after 5D's (ZEXAL...)
        try:
            if studio_rules.relic_allowed(y, 'era_gate_5ds'): failures.append('Era Gate 5Ds is offered before Era Gate GX')
            y['artifacts'].append('era_gate_gx'); relic_fusions.fuse(y)
            if 'era_gate' in y['artifacts']: failures.append('Era Gate fused from the GX gate alone while 5Ds is installed')
            if not studio_rules.relic_allowed(y, 'era_gate_5ds'): failures.append('Era Gate 5Ds is not offered after Era Gate GX')
            y['artifacts'].append('era_gate_5ds'); relic_fusions.fuse(y)
            for g in chain:
                if 'era_gate' in y['artifacts']: failures.append(f'Era Gate fused before {g}: {y["artifacts"]}')
                if not studio_rules.relic_allowed(y, g): failures.append(f'{g} is not offered after the gates before it')
                y['artifacts'].append(g); relic_fusions.fuse(y)
            if 'era_gate' not in y['artifacts']: failures.append(f'Era Gate GX + 5Ds{" + " + " + ".join(chain) if chain else ""} did not fuse: {y["artifacts"]}')
            if not studio_rules.relic_allowed(jaden, 'era_gate_5ds'): failures.append('a GX run does not start the chain at 5Ds')
        finally:
            if fake_5ds: content.ARTIFACTS.pop('era_gate_5ds', None)
            studio_rules.era_recipes(after)
# What the game lists as mod problems in Python (relics, shop categories, rules...), and the mods' relics as built.
import mod_hooks, shop_rewards
content.reload_tuning() if hasattr(content, 'reload_tuning') else None
failures += [f'mod problem: {p}' for p in dict.fromkeys(mod_hooks.problems)]
relics = sorted(mod_hooks.MOD_RELICS)
for key in relics:
    if content.ART_INFO[key].get('effect') == 'mod_lua' and not mod_hooks.RELIC_LUA.get(key):
        failures.append(f'relic {key} has no effect code')
print(json.dumps({'mod_characters': len(mod_ids), 'decks_read': read, 'runs_started': runs, 'playable': len(playable),
                  'unlock_rules': unlock_rules, 'relics': relics, 'fusions': {k: v[0] for k, v in mod_hooks.MOD_FUSIONS.items()},
                  'shop_categories': len(shop_rewards.LABELS), 'eras': era_report,
                  'first_playable': playable[0] if playable else None, 'failures': failures}))
"""


VARIANT_INNER = r"""
import json, random, sys, collections
import os
_g = os.path.isfile('game/game_path.py')   # game 0.2.67: the campaign's modules are in game/<area>/
sys.path[:0] = ['game', '.'] if _g else ['.']  # '.': the installed mods' package mods.<name> (mod_hooks)
if _g:
    __import__('game_path').install()
import storage
_profile = storage.profile
def profile():
    p = _profile()
    p['unlocked'] = list(range(5000))
    return p
storage.profile = profile
import campaign, content, studio_foils, studio_rules, campaign as g
failures = []
foil_run = {}
names = collections.defaultdict(list)
for cid, c in g.BY_ID.items():
    names[c['name']].append(cid)
# Alternate artworks: cards sharing a name with another print (the game's own and the mods').
variants = {cid for ids in names.values() if len(ids) > 1 for cid in ids if g.BY_ID[cid]['data'].get('alias') or any(g.BY_ID[o]['data'].get('alias') == cid for o in ids)}
report = dict(packs={}, shop_singles=0, limit_shared=True)
rng = random.Random(5)
for p in content.PACKS:
    mine = [c for c in list(p.get('common') or []) + list(p.get('rare') or []) if isinstance(c, int) and c in variants]
    if not mine or not str(p['id']).startswith('gx_'):
        continue
    got = collections.Counter(); foils = collections.Counter(); sample = None
    for _ in range(1500):
        cards = campaign.open_pack(p['id'], rng)
        sample = sample or cards
        for slot, c in enumerate(cards):
            cid = c['id'] if isinstance(c, dict) else c
            if cid in variants:
                got[cid] += 1
                finish = studio_foils.pack_finish(p, cid, run=foil_run, index=len(got) * 10 + slot + _ * 100, slot=slot)
                if finish != 'common':
                    foils[f'{cid}:{finish}'] += 1
    report['packs'][p['name']] = dict(listed=sorted(mine), pulled={str(k): v for k, v in got.items()}, foils={str(k): v for k, v in foils.items()})
    for cid in mine:
        if not got[cid]:
            failures.append(f'{p["name"]}: the variant {cid} ({g.BY_ID[cid]["name"]}) never came out of 1500 packs')
# Admin packs (Core Mod, "admin_only"): never offered, but they open, and "last_slot_finish" fixes card 9's foil.
admin_ids = {str(p['id']) for p in getattr(content, 'ADMIN_PACKS', [])}
report['admin_packs'] = sorted(admin_ids)
for pid in admin_ids:
    p = content.PACK_BY_ID.get(pid)
    if p is None or any(q['id'] == pid for q in content.PACKS):
        failures.append(f'admin pack {pid}: missing from PACK_BY_ID or still in PACKS')
        continue
    for k in range(50):
        cards = campaign.open_pack(pid, rng)
        if len(cards) != int(p.get('size') or 9):
            failures.append(f'admin pack {pid}: {len(cards)} cards'); break
        last = cards[-1]['id'] if isinstance(cards[-1], dict) else cards[-1]
        if p.get('last_slot_finish') and studio_foils.pack_finish(p, last, run=foil_run, index=k, slot=len(cards) - 1) != p['last_slot_finish']:
            failures.append(f'admin pack {pid}: card 9 is not {p["last_slot_finish"]}'); break
# Mod relics as starting relics (GX: Jesse Andersen starts with Gemstone Gleam).
for i in content.PLAYABLE_IDS:
    want = content.CHARACTERS[i].get('starting_relic')
    if isinstance(want, str) and want.startswith('gx_'):
        got = campaign.new_run(i, rng).get('artifacts') or []
        report.setdefault('mod_starting_relics', {})[content.CHARACTERS[i]['name']] = want
        if want not in got:
            failures.append(f"{content.CHARACTERS[i]['name']} starts without {want}: {got}")
# Shop singles: a run with every era open (a GX duelist) restocked again and again.
run = campaign.new_run(next(i for i in content.PLAYABLE_IDS if int(content.CHARACTERS[i].get('era') or 0) == 1), rng)
seen = collections.Counter(); by_name = collections.Counter(); doubles = 0; shops = 0
for rd in range(1, 9):
    for _ in range(250):
        run['round'] = rd; run['stage'] = 'shop'; run['bias'] = ''
        campaign.restock(run, rng); shops += 1
        names_here = [g.print_identity(it['id']) for it in run['shop'] if it['kind'] == 'single']
        doubles += len(names_here) - len(set(names_here))
        by_name.update(set(names_here))
        for it in run['shop']:
            if it['kind'] == 'single' and it['id'] in variants:
                seen[it['id']] += 1
            if it['kind'] == 'pack' and str(it['id']) in admin_ids:
                failures.append(f'the shop offered the admin pack {it["id"]}')
# A name with many prints must not come up much more often than a name with one print of the same weight.
multi = {g.print_identity(i) for i in variants if studio_rules.card_eras(i) & {0, 1}}
def per_name(keys):
    keys = list(keys)
    return sum(by_name[k] for k in keys) / max(1, len(keys))
# Only cards of eras the GX run has open: later eras' cards (5D's, ZEXAL) never come up there and would pull the
# one-print average down.
single = [g.print_identity(i) for i, c in g.BY_ID.items() if len(names[c['name']]) == 1 and studio_rules.card_eras(i) & {0, 1}]
report['shop_singles'] = {str(k): v for k, v in seen.items()}
report['shop'] = dict(shops=shops, same_name_twice=doubles, multi_print_names=per_name(multi), one_print_names=round(per_name(single), 2))
if doubles: failures.append(f'{doubles} shops showed two prints of one card name')
# Compared with one-print names of the same kind (card type, monster Type, Attribute): since game 0.2.75 the Deck's
# Types weigh much more in the shop (relic_affinity THEME_TYPE_BONUS), so a GX run's Dragons and Spellcasters (Blue-Eyes,
# Red-Eyes, Dark Magician) come up about three times as often as the average card. Counting every print again (Blue-Eyes
# has 8) would still be far above.
def card_kind(cid):
    c = g.BY_ID[cid]
    return (c.get('type'), c.get('race'), c.get('attribute'))
name_kind = {}
for cid in sorted(g.BY_ID):
    name_kind.setdefault(g.print_identity(cid), card_kind(cid))
def alike(k):
    keys = [o for o in single if name_kind[o] == name_kind[k]]
    return per_name(keys) if keys else per_name(single)
expected = sum(alike(k) for k in multi) / max(1, len(multi))
report['shop']['alike_one_print_names'] = round(expected, 2)
if per_name(multi) > 3 * max(expected, 0.5): failures.append(f'cards with alternate artworks come up {per_name(multi):.1f} times per name, one-print cards of the same kind {expected:.2f}')
for ids in names.values():
    if len(ids) > 1 and len({g.limit_identity(i) for i in ids}) > 1 and any(i in variants for i in ids):
        report['limit_shared'] = False
        failures.append(f'{g.BY_ID[ids[0]]["name"]}: its prints do not share the 3-copy limit')
print(json.dumps(dict(report=report, failures=failures)))
"""

ERA_INNER = r"""
import json, random, sys, types
import os
_g = os.path.isfile('game/game_path.py')   # game 0.2.67: the campaign's modules are in game/<area>/
sys.path[:0] = ['game', '.'] if _g else ['.']  # '.': the installed mods' package mods.<name> (mod_hooks)
if _g:
    __import__('game_path').install()
import storage
_profile = storage.profile
def profile():
    p = _profile()
    p['unlocked'] = list(range(5000))
    return p
storage.profile = profile
import campaign, content, mod_hooks, run_timeline, mod_shop_items
failures = []
hooks = next(m for _, m in mod_hooks._hook_modules() if hasattr(m, '_card_eras_of'))
def check(ok, text):
    if not ok:
        failures.append(text)
era_of = lambda i: int(content.CHARACTERS[i].get('era') or 0)
vag = mod_hooks.CHARACTER_KEYS.get('era_vagabund')
check(vag is not None, 'the Vagabund is missing')
rng = random.Random(7)
r = campaign.new_run(0, rng, mode='era-journey')
j = run_timeline.journey(r)
duels = len(j['duels'])
check(r['character'] == vag, f"the run plays {r['character']}, not the Vagabund")
check(r.get('shop_pack_character') == 0, 'the shop does not offer Yami Yugi\'s pack')
check(r.get('era_mode', {}).get('era') == 0, 'no era state')
check(len((r.get('relic_offer') or {}).get('options') or []) == 3, f"no 3-relic choice at the start: {r.get('relic_offer')}")
check('mage' not in r['artifacts'], 'Yami Yugi\'s starting relic stayed')
check([n for n, d in enumerate(j['duels']) if d['boss']] == [n for n in range(duels) if n % 3 == 2], 'bosses are not every 3rd duel')
import studio_rules
last_era = studio_rules.journey_last_era()
check(duels == 9 * (last_era + 1), f'{duels} duels for {last_era + 1} installed eras')
check([d['name'] for d in j['duels'][::9]] == [studio_rules.era_name(e) + ' 1/9' for e in range(last_era + 1)], f"era names: {[d['name'] for d in j['duels'][::9]]}")
backend = types.ModuleType('mobile_backend'); backend.run = r; sys.modules['mobile_backend'] = backend
def command(name, value=None):
    out = mod_hooks.command('era_mode_by_sairox:' + name, value)
    if isinstance(out.get('result'), dict) and out['result'].get('error'):
        raise ValueError(out['result']['error'])
    return out['result']
# The Vagabund on the duelist select (Andi 2026-12-17): playable, unlocked from the start, and the window lists only
# Duel Monsters duelists, not the special ones or the Vagabund.
check(vag in content.PLAYABLE_IDS, 'the Vagabund cannot be picked on the duelist select')
check(vag in mod_hooks.ALWAYS_UNLOCKED, 'the Vagabund is locked')
hosts = command('hosts')
check(hosts['vagabund'] == vag, f"hosts names {hosts['vagabund']} as the Vagabund")
ids = [h['id'] for h in hosts['hosts']]
check(0 in ids and 1 in ids, f'Yami Yugi and Seto Kaiba are not offered: {ids}')
check(all(era_of(i) == 0 and i != vag for i in ids), f'hosts outside Duel Monsters: {ids}')
check(not any(content.CHARACTERS[i].get(k) for i in ids for k in ('copycat', 'engine_deck', 'randomized', 'one_character_packs', 'random_packs')), 'a special duelist is offered')
# Decks per era (characters.json "era_decks", the era test mod): an older duelist plays the later era's decks once
# that era is open, and their own before.
for cid, rows in studio_rules.era_decks().items():
    for era_from, groups in rows:
        own = content.OPPONENT_TIERS.get(str(cid)) or []
        for row in own:
            for era in range(last_era + 1):
                probe = dict(r, era_mode=dict(r['era_mode'], era=era))
                deck = studio_rules.encounter_deck(row, 3 * (row['tier'] - 1), cid, 0, probe)
                want = groups[row['tier'] - 1] if era >= era_from else (row.get('alternatives') or [row['deck']])
                check(deck in want, f"{content.CHARACTERS[cid]['name']} tier {row['tier']} in era {era}: {deck}, not one of {want}")
check(last_era < 2 or {content.CHARACTERS[c]['name'] for c in studio_rules.era_decks()} >= {'Yami Yugi'},
      f"the era test mod's decks per era are missing: {studio_rules.era_decks()}")
seen = {}
seen_categories = set()
for rd in range(duels):
    era = rd // 9
    r['round'] = rd; r['stage'] = 'shop'
    if rd and rd % 9 == 0:
        offer = command('offer')
        check(len(offer['options']) == 3 and all(era_of(d['id']) == era for d in offer['options']), f'era {era} offer: {offer}')
        before = len(r['pool'])
        # Staying (tried on a copy of the run): with the era's colour packs (Andi, 2026-12-17) one character pack and
        # every colour pack; without them two character packs (Andi, 2026-12-16). Each follow option brings one colour pack.
        import copy
        saved = copy.deepcopy(r)
        stay = command('choose', {'pick': 'keep'})
        colors = {p['color'] for p in stay['packs'] if p.get('color')}
        own = [p for p in stay['packs'] if not p.get('color')]
        want_own = 1 if colors else 2
        check(len(own) == want_own and all(p['id'] == stay['pack'] for p in own), f"staying opened {stay['packs']}, expected {want_own} character packs")
        size = sum(int(content.PACK_BY_ID[p['id']].get('size') or 9) for p in stay['packs']) + int(offer['host'].get('signature_cards') or 0)
        check(len(stay['cards']) == size, f"staying gave {len(stay['cards'])} cards, not {size}")
        check([p['id'] for p in offer['stay_packs']] == [p['id'] for p in stay['packs']], f"the offer promised {offer['stay_packs']}, staying opened {stay['packs']}")
        brought = [d['color_pack']['color'] for d in offer['options'] if d.get('color_pack')]
        expected = {pid[-1] for pid, p in content.PACK_BY_ID.items() if int(p.get('era') or 0) == era and pid[:-1].endswith('_color_')}
        check({c[0] for c in colors} == expected, f"era {era}: colour packs {sorted(colors)}, packs with colour ids {sorted(expected)}")
        check(sorted(brought) == sorted(colors) and len(set(brought)) == len(brought), f"era {era}: follow options bring {brought}, the era has {sorted(colors)}")
        check(all(d.get('starting_cards', 0) >= 0 for d in offer['options']), 'the offer does not say how many starting cards')
        r.clear(); r.update(saved); backend.run = r
        check(offer['era_name'] == studio_rules.era_name(era), f"era {era} is called {offer['era_name']}")
        got = command('choose', {'pick': offer['options'][0]['id']})
        if offer['options'][0].get('color_pack'):
            check(offer['options'][0]['color_pack']['id'] in [p['id'] for p in got['packs']], f"following did not open the colour pack: {got['packs']}")
        print(f"  era {era} change: stay {[p['name'] for p in stay['packs']]}, follow {[(d['name'], (d.get('color_pack') or {}).get('name')) for d in offer['options']]}")
        check(r['era_mode']['era'] == era and r['shop_pack_character'] == offer['options'][0]['id'], 'the choice did not change the duelist')
        check(len(r['pool']) > before, 'the choice gave no cards')
    campaign.restock(r, rng)
    items = r['shop']
    after_boss = rd > 0 and j['duels'][rd - 1]['boss']
    check(any(i['kind'] == 'artifact' for i in items) == after_boss, f'shop after duel {rd}: relics {"missing" if after_boss else "sold"}')
    own = content.CHARACTERS[r['shop_pack_character']]['pack']
    for i in items:
        if i['kind'] == 'pack' and i['id'] != own and i['id'] in content.PACK_BY_ID:
            check(int(content.PACK_BY_ID[i['id']].get('era') or 0) <= era, f'shop after duel {rd} (era {era}) sells the pack {i["id"]}')
        if i['kind'] == 'single':
            check(min(hooks._card_eras_of(i['id'])) <= era, f'shop after duel {rd} (era {era}) sells the card {i["id"]} of a later era')
    r['defeated_opponents'] = [0, r['era_mode']['host']]
    for _ in range(3):
        campaign.routes(r, rng)
        for i in r['routes']:
            seen.setdefault(era, set()).add(i)
            check(era_of(i) <= era, f'duel {rd + 1} (era {era}) offers {content.CHARACTERS[i]["name"]} of the later era {era_of(i)}')
        # SHOP BOOST categories belong to an era (Andi 2026-12-18: "an ihrer era oder geringer").
        for rw in (r.get('route_rewards') or {}).values():
            if isinstance(rw, dict) and rw.get('key'):
                check(studio_rules.category_era(rw['key']) <= era, f"duel {rd + 1} (era {era}) offers the SHOP BOOST {rw['key']} of era {studio_rules.category_era(rw['key'])}")
                seen_categories.add((era, rw['key']))
check(any(studio_rules.category_era(k) > 0 for e, k in seen_categories), f'no later-era SHOP BOOST ever offered: {sorted(seen_categories)}')
for e, ids in seen.items():
    check(any(era_of(i) == e for i in ids), f'era {e} never offers a duelist of its own era')
# The era relics of standard runs are never offered in an Era Journey.
import archetype_relics
picked = archetype_relics.sample(['era_gate', 'era_gate_gx', 'time_traveler', 'stone'], 4, r, rng)
check(not set(picked) & {'era_gate', 'era_gate_gx', 'time_traveler'}, f'an Era Journey offers {picked}')
items = [dict(kind='artifact', id='era_gate', price=90, sold=False)]
mod_shop_items.stock(r, items, rng)
check(not items, 'Era Gate is sold in an Era Journey')
# A duelist of a later era cannot start the journey.
jaden = next(i for i in content.PLAYABLE_IDS if era_of(i) == 1)
bad = campaign.new_run(jaden, rng, mode='era-journey')
check(bad.get('era_mode', {}).get('invalid'), 'a GX duelist started an Era Journey')
# The Vagabund's loadouts (Andi, 2026-12-17): 1 Daily Run, 2 Era Journey, 3 Random Run, all open from the start.
import character_variants, relic_fusions, copy
vc = content.CHARACTERS[vag]
names = [character_variants.loadout_name(vc, v) for v in (0, 2, 3)]
check(names == ['Daily Run', 'Era Journey', 'Random Run'], f'the Vagabund\'s loadouts are {names}')
check(all(character_variants.extra_unlocked({}, vag, row) for row in vc.get('extra_loadouts') or []), 'a Vagabund loadout is locked')
check(r.get('variant') == 2 and r.get('variant_name') == 'Era Journey', f"the Era Journey with a duelist plays loadout {r.get('variant')} {r.get('variant_name')}")
fused = set(relic_fusions.RECIPES)
import approved_relics
consumed = set(getattr(approved_relics, 'CONSUMED_RELICS', ()))
def rolled(run, name, era=None):
    st = run.get('vagabund') or {}
    sigs = run['guaranteed']
    check(len(sigs) == 3 and run['pool'][:3] == sigs and set(range(3)) <= set(run['selected']), f'{name}: signature cards {sigs}')
    check(len(run['pack_ids']) == 4 and len(run['packs']) == 4, f"{name}: starting packs {run['pack_ids']}")
    check(run['starting_relic'] not in fused and run['starting_relic'] in run['artifacts'], f"{name}: starting relic {run['starting_relic']} (fused or missing)")
    # Relics used up when gained (Relic Picker, Card Picker, Doppelganger) are never rolled (game 0.2.75 removes them at once).
    vb = next((m for n, m in list(sys.modules.items()) if n.endswith('vagabund') and hasattr(m, 'relics')), None)
    check(vb is not None and not set(vb.relics(run)) & consumed, f"{name}: the rolled start may give a relic used up when gained")
    check(run['character'] == vag, f'{name}: plays {run["character"]}')
    main = [c for c in run['pool'] if not campaign.is_extra(c)]
    check(len(main) >= 20, f'{name}: only {len(main)} Main Deck cards')
    if era is not None:
        check(all(int(content.PACK_BY_ID[p].get('era') or 0) == era for p in run['pack_ids']), f"{name}: packs of later eras {run['pack_ids']}")
        check(all(era in studio_rules.card_eras(c) for c in sigs), f'{name}: signature cards of other eras {sigs}')
        if run.get('era_mode'):
            check(run['starting_relic'] not in ('era_gate', 'era_gate_gx', 'time_traveler'), f"{name}: era relic {run['starting_relic']}")
    return st
def no_character_pack(run, name, rounds=8):
    for n in range(rounds):
        run['round'] = n; run['stage'] = 'shop'
        campaign.restock(run, rng)
        packs = [i for i in run['shop'] if i['kind'] == 'pack']
        if len(packs) > 2:
            check(packs[2]['id'] != vc['pack'], f'{name}: the shop sells the Vagabund\'s character pack in its slot')
backend.run = None
for v, kind in ((0, 'daily'), (3, 'random')):
    for mode in (None, 'era-journey'):
        name = f'{kind} run' + (' (Era Journey)' if mode else '')
        run = campaign.new_run(vag, rng, variant=v, mode=mode)
        # The normal Daily: the Vagabund's era (Duel Monsters); the normal Random: the newest era, every era open (Andi).
        st = rolled(run, name, 0 if mode or kind == 'daily' else None)
        if kind == 'random' and not mode:
            check(studio_rules.run_era(run) == last_era and all(studio_rules.era_open(run, e, 'era_gate') for e in range(last_era + 1)), f'{name}: not every era is open')
            check(not any(studio_rules.relic_allowed(run, k) for k in ('era_gate_gx', 'era_gate', 'time_traveler')), f'{name}: an Era Gate can be offered')
        if kind == 'daily' and not mode:
            check(studio_rules.run_era(run) == 0, f'{name}: plays era {studio_rules.run_era(run)}, not the Vagabund\'s')
        check(st.get('kind') == kind and st.get('journey') == bool(mode), f'{name}: state {st}')
        if mode:
            check((run.get('era_mode') or {}).get('rolled') == kind and not run['era_mode'].get('invalid'), f"{name}: era state {run.get('era_mode')}")
            check('relic_picker' not in run['artifacts'] or run['starting_relic'] == 'relic_picker', f'{name}: got the Relic Picker of the Era Journey with a duelist')
        if kind == 'daily':
            again = campaign.new_run(vag, random.Random(99), variant=v, mode=mode)
            check((again['guaranteed'], again['pack_ids'], again['packs'], again['starting_relic']) == (run['guaranteed'], run['pack_ids'], run['packs'], run['starting_relic']), f'{name}: two Daily Runs of the same day differ')
        no_character_pack(run, name)
        if mode:
            # The next era opens by itself: no bonus, no duelist choice (Andi: "keine Boni ... kein Charakterwechsel").
            size = len(run['pool'])
            run['round'] = 9; run['stage'] = 'shop'
            campaign.restock(run, rng)
            check(run['era_mode']['era'] == 1 and len(run['pool']) == size and run['character'] == vag, f"{name}: era change {run['era_mode']} gave {len(run['pool']) - size} cards")
            backend.run = run
            try:
                command('offer'); check(False, f'{name}: a duelist choice is offered')
            except ValueError:
                pass
            backend.run = None
d1 = campaign.new_run(vag, rng, variant=0); d2 = campaign.new_run(vag, rng, variant=0, mode='era-journey')
check(d1['guaranteed'] != d2['guaranteed'] or d1['pack_ids'] != d2['pack_ids'], 'the normal and the Era Daily Run are the same')
r1 = campaign.new_run(vag, rng, variant=3); r2 = campaign.new_run(vag, rng, variant=3)
check((r1['guaranteed'], r1['pack_ids']) != (r2['guaranteed'], r2['pack_ids']), 'two Random Runs rolled the same')
# Tag Daily (Andi, 2026-12-17): both seats play the Vagabund's Daily; each seat has its own rolled start, the same for
# every team that day, and different from the solo Daily. One Vagabund Daily seat alone is no Tag Daily (team False).
import tag_campaign
tp = profile()
start = lambda r: (r['guaranteed'], r['pack_ids'], r['packs'], r['starting_relic'])
teams = [tag_campaign.TagCampaign([vag, vag], [tp, tp], seed=s, variants=(0, 0)) for s in (1, 2)]
for t in teams:
    for seat, run in enumerate(t.players):
        st = run.get('vagabund') or {}
        check(st.get('kind') == 'daily' and st.get('tag') and st.get('team') and st.get('seat') == seat, f'Tag Daily seat {seat}: state {st}')
        check(run['history_mode'] == 'tag' and str(run.get('variant_name', '')).startswith('Tag Daily Run'), f"Tag Daily seat {seat}: {run.get('variant_name')}")
        rolled(run, f'Tag Daily seat {seat}', 0)
check(all(start(teams[0].players[i]) == start(teams[1].players[i]) for i in (0, 1)), 'two teams got different Tag Daily starts')
check(start(teams[0].players[0]) != start(teams[0].players[1]), 'both seats of a Tag Daily got the same start')
check(start(teams[0].players[0]) != start(d1), 'the Tag Daily start is the solo Daily start')
check(set(teams[0].shared['artifacts']) >= {teams[0].players[0]['starting_relic'], teams[0].players[1]['starting_relic']} - {'none'}, f"the team's relics {teams[0].shared['artifacts']} miss a Tag Daily starting relic")
alone = tag_campaign.TagCampaign([vag, 0], [tp, tp], seed=3, variants=(0, 0))
st = alone.players[0].get('vagabund') or {}
check(st.get('tag') and not st.get('team') and start(alone.players[0]) == start(teams[0].players[0]), f'one Vagabund Daily seat in Tag: {st}')
check(not alone.players[1].get('vagabund'), 'the partner who plays another duelist got a Vagabund start')
direct = campaign.new_run(vag, rng, variant=2, mode='era-journey')
check((direct.get('era_mode') or {}).get('invalid'), 'the Era Journey loadout started without a duelist to follow')
backend.run = r
print(json.dumps({'duels': duels, 'opponents_seen': {str(k): len(v) for k, v in seen.items()}, 'failures': failures}))
"""


RELIC_INNER = r"""
import json, sys
import os
_g = os.path.isfile('game/game_path.py')   # game 0.2.67: the campaign's modules are in game/<area>/
sys.path[:0] = ['game', '.'] if _g else ['.']  # '.': the installed mods' package mods.<name> (mod_hooks)
if _g:
    __import__('game_path').install()
import storage
_profile = storage.profile
def profile():
    p = _profile()
    p['unlocked'] = list(range(5000))
    return p
storage.profile = profile
# Relics of every era (relics.json "era"), also without mods that add the 5D's and ZEXAL duelists.
import studio_rules
studio_rules.installed_eras = lambda: {0, 1, 2, 3}
import campaign, passives, mod_hooks
out = {}
for key in sorted(mod_hooks.MOD_RELICS):
    r = campaign.new_run(0)
    r['artifacts'] = [key]
    out[key] = passives.script(r)
print(json.dumps(out))
"""


# The block cards' Lua and text as the game builds them at start-up (mod_hooks.build_block_cards, Studio patches applied).
CARD_INNER = r"""
import json, sys
import os
_g = os.path.isfile('game/game_path.py')   # game 0.2.67: the campaign's modules are in game/<area>/
sys.path[:0] = ['game', '.'] if _g else ['.']  # '.': the installed mods' package mods.<name> (mod_hooks)
if _g:
    __import__('game_path').install()
import campaign, mod_hooks
print(json.dumps(mod_hooks.block_results))
"""


def engine_folder(js, game, web):
    """The game's web modules plus the Studio's own ones and the engine (vendor/), for node duel scripts: copy_web()
    already put them in js."""


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', type=Path, required=True)
    ap.add_argument('--mod', type=Path, action='append', required=True)
    ap.add_argument('--relic-duels', action='store_true', help='also play the GX relics in the duel engine')
    ap.add_argument('--card-duels', action='store_true',
                    help="also summon the Mod Maker test mod's Synchro and Xyz Monsters in the duel engine (a mod from test_maker.py --export)")
    ap.add_argument('--tuner-duels', action='store_true',
                    help="also Synchro Summon with every Tuner the mods add, in the duel engine (tuner_duels.mjs)")
    ap.add_argument('--era', action='store_true', help='also play an Era Journey (needs the Era Mode mod)')
    ap.add_argument('--json', type=Path, help='write the result here (the browser test reads first_playable)')
    a = ap.parse_args(argv)
    game = a.game.resolve()
    web = game / 'android/web'
    sys.path.insert(0, str(game / 'modloader'))
    import launcher
    import game_web
    ok = True
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        js = game_web.copy_web(game, launcher, t / 'web')
        (js / 'merge.mjs').write_text(MERGE, encoding='utf8')
        merged = t / 'campaign-files.json'
        r = subprocess.run(['node', '--max-old-space-size=6000', 'merge.mjs', str(js), str(merged),
                            *map(str, (m.resolve() for m in a.mod))], cwd=js, capture_output=True, text=True,
                           encoding='utf8')
        if r.returncode:
            print(r.stdout[-3000:], r.stderr[-3000:])
            return 1
        info = json.loads(r.stdout.strip().splitlines()[-1])
        print(f"Merged: {info['cards']} cards, {len(info['problems'])} mod messages")
        for p in info['problems']:
            print('  MOD MESSAGE:', p)
            ok = False
        files = json.loads(launcher.patch_campaign_bundle(merged.read_text(encoding='utf8')))
        camp = t / 'game'
        for name, text in files.items():
            dest = camp / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding='utf8')
        base = len(json.loads(launcher.web_file('content.json').read_text(encoding='utf8'))['characters'])
        (camp / 'inner.py').write_text(INNER, encoding='utf8')
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', HOME=str(t), USERPROFILE=str(t), APPDATA=str(t))
        r = subprocess.run([sys.executable, '-I', 'inner.py', str(base)], cwd=camp, capture_output=True, text=True,
                           encoding='utf8', env=env)
        if r.returncode:
            print(r.stdout[-3000:], r.stderr[-5000:])
            return 1
        res = json.loads(r.stdout.strip().splitlines()[-1])
        print(f"Campaign: {res['mod_characters']} mod duelists, {res['decks_read']} opponent decks read over 9 rounds, "
              f"{res['runs_started']} of {res['playable']} playable duelists started a run")
        print(f"Relics: {res['relics']}, fusions {res['fusions']}, {res['shop_categories']} shop categories")
        for name, seen in res['eras'].items():
            print(f"  eras in a standard run ({name}): {seen}")
        for f in res['failures']:
            print('  FAIL:', f)
            ok = False
        if a.relic_duels:
            (camp / 'relics.py').write_text(RELIC_INNER, encoding='utf8')
            r = subprocess.run([sys.executable, '-I', 'relics.py'], cwd=camp, capture_output=True, text=True,
                               encoding='utf8', env=env)
            if r.returncode:
                print(r.stdout[-3000:], r.stderr[-5000:])
                return 1
            (t / 'relic-lua.json').write_text(r.stdout.strip().splitlines()[-1], encoding='utf8')
            engine_folder(js, game, web)
            (js / 'relic_duels.mjs').write_text((Path(__file__).parent / 'relic_duels.mjs').read_text(encoding='utf8'), encoding='utf8')
            r = subprocess.run(['node', '--max-old-space-size=6000', 'relic_duels.mjs', f'{merged}.content.json', f'{merged}.engine.json',
                                f'{merged}.scripts.json', str(t / 'relic-lua.json')], cwd=js, capture_output=True, text=True, encoding='utf8')
            print(r.stdout[-4000:], r.stderr[-3000:] if r.returncode else '')
            try:
                duels = json.loads(r.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                duels = {'failures': ['the relic duels did not finish']}
            for f in duels['failures']:
                print('  FAIL:', f)
                ok = False
        if a.tuner_duels:
            engine_folder(js, game, web)
            (js / 'tuner_duels.mjs').write_text((Path(__file__).parent / 'tuner_duels.mjs').read_text(encoding='utf8'), encoding='utf8')
            r = subprocess.run(['node', '--max-old-space-size=6000', 'tuner_duels.mjs', f'{merged}.content.json', f'{merged}.engine.json',
                                f'{merged}.scripts.json'], cwd=js, capture_output=True, text=True, encoding='utf8')
            print(r.stdout[-4000:], r.stderr[-3000:] if r.returncode else '')
            try:
                duels = json.loads(r.stdout.strip().splitlines()[-1])
                print(f"Tuners: {duels['summoned']} of {duels['tuners']} Synchro Summoned; {duels['synchros']} Synchro Monsters")
                if duels.get('restricted'):
                    print(f"  {len(duels['restricted'])} Tuners only work for the Synchros their own text allows (not tried):",
                          ', '.join(duels['restricted']))
            except (ValueError, IndexError, KeyError):
                duels = {'failures': ['the Tuner duels did not finish']}
            for f in duels['failures']:
                print('  FAIL:', f)
                ok = False
        (camp / 'variants.py').write_text(VARIANT_INNER, encoding='utf8')
        r = subprocess.run([sys.executable, '-I', 'variants.py'], cwd=camp, capture_output=True, text=True, encoding='utf8', env=env)
        if r.returncode:
            print(r.stdout[-3000:], r.stderr[-5000:])
            return 1
        var = json.loads(r.stdout.strip().splitlines()[-1])
        print('Card variants:', json.dumps(var['report']))
        if any(Path(m).name.startswith('core_by_sairox') for m in a.mod) and not var['report'].get('admin_packs'):
            var['failures'].append('the Core Mod is loaded but has no admin pack')
        for f in var['failures']:
            print('  FAIL:', f)
            ok = False
        if a.card_duels:
            (camp / 'cards.py').write_text(CARD_INNER, encoding='utf8')
            r = subprocess.run([sys.executable, '-I', 'cards.py'], cwd=camp, capture_output=True, text=True,
                               encoding='utf8', env=env)
            if r.returncode:
                print(r.stdout[-3000:], r.stderr[-5000:])
                return 1
            (t / 'block-cards.json').write_text(r.stdout.strip().splitlines()[-1], encoding='utf8')
            engine_folder(js, game, web)
            (js / 'card_duels.mjs').write_text((Path(__file__).parent / 'card_duels.mjs').read_text(encoding='utf8'), encoding='utf8')
            r = subprocess.run(['node', '--max-old-space-size=6000', 'card_duels.mjs', f'{merged}.content.json', f'{merged}.engine.json',
                                f'{merged}.scripts.json', str(t / 'block-cards.json')], cwd=js, capture_output=True, text=True, encoding='utf8')
            print(r.stdout[-4000:], r.stderr[-3000:] if r.returncode else '')
            try:
                duels = json.loads(r.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                duels = {'failures': ['the card duels did not finish']}
            for f in duels['failures']:
                print('  FAIL:', f)
                ok = False
        if a.era:
            (camp / 'era.py').write_text(ERA_INNER, encoding='utf8')
            r = subprocess.run([sys.executable, '-I', 'era.py'], cwd=camp, capture_output=True, text=True,
                               encoding='utf8', env=env)
            if r.returncode:
                print(r.stdout[-3000:], r.stderr[-5000:])
                return 1
            era = json.loads(r.stdout.strip().splitlines()[-1])
            print(f"Era Journey: {era['duels']} duels, opponents seen per era {era['opponents_seen']}")
            for f in era['failures']:
                print('  FAIL:', f)
                ok = False
        if a.json:
            a.json.write_text(json.dumps(res), encoding='utf8')
        if res['decks_read'] == 0:
            print('  FAIL: no mod opponent was ever eligible')
            ok = False
    print('PASS' if ok else 'FAILED')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())

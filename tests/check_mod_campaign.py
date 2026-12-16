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
import {patchCampaign,patchContent,patchEngineData,modCards} from './mod-merge.js';
const [web,out,...zips]=process.argv.slice(2);
let mods=[];const problems=[];
for(const z of zips){const files=await readZip(fs.readFileSync(z));const info=await inspectMod(files);mods.push({...info,files,id:info.manifest.id,trusted:true,enabled:true});}
const order=loadOrder(mods);mods=order.order;problems.push(...(order.problems||[]));
modCards(mods,problems);
const content=patchContent(JSON.parse(fs.readFileSync(web+'/content.json','utf8')),mods,problems);
patchEngineData(JSON.parse(fs.readFileSync(web+'/engine-data.json','utf8')),mods);
const files=patchCampaign(JSON.parse(fs.readFileSync(web+'/campaign-files.json','utf8')),mods,problems);
fs.writeFileSync(out,JSON.stringify(files));
console.log(JSON.stringify({problems:[...new Set(problems)],cards:content.cards.length}));
"""

INNER = r"""
import json, sys, traceback
sys.path.insert(0, '.')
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
except Exception as e:
    failures.append(f'unlock rules cannot be read: {e}')
print(json.dumps({'mod_characters': len(mod_ids), 'decks_read': read, 'runs_started': runs, 'playable': len(playable),
                  'unlock_rules': unlock_rules,
                  'first_playable': playable[0] if playable else None, 'failures': failures}))
"""


ERA_INNER = r"""
import json, random, sys, types
sys.path.insert(0, '.')
import storage
_profile = storage.profile
def profile():
    p = _profile()
    p['unlocked'] = list(range(5000))
    return p
storage.profile = profile
import campaign, content, mod_hooks, run_timeline, mod_shop_items
failures = []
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
backend = types.ModuleType('mobile_backend'); backend.run = r; sys.modules['mobile_backend'] = backend
def command(name, value=None):
    out = mod_hooks.command('era_mode_by_sairox:' + name, value)
    if isinstance(out.get('result'), dict) and out['result'].get('error'):
        raise ValueError(out['result']['error'])
    return out['result']
seen = {}
for rd in range(duels):
    era = rd // 9
    r['round'] = rd; r['stage'] = 'shop'
    if rd and rd % 9 == 0:
        offer = command('offer')
        check(len(offer['options']) == 3 and all(era_of(d['id']) == era for d in offer['options']), f'era {era} offer: {offer}')
        before = len(r['pool'])
        got = command('choose', {'pick': offer['options'][0]['id']})
        check(r['era_mode']['era'] == era and r['shop_pack_character'] == offer['options'][0]['id'], 'the choice did not change the duelist')
        check(len(r['pool']) > before, 'the choice gave no cards')
    items = [dict(kind='artifact', price=1), dict(kind='pack', price=1)]
    mod_shop_items.stock(r, items, rng)
    after_boss = rd > 0 and j['duels'][rd - 1]['boss']
    check(any(i['kind'] == 'artifact' for i in items) == after_boss, f'shop after duel {rd}: relics {"missing" if after_boss else "sold"}')
    r['defeated_opponents'] = [0, r['era_mode']['host']]
    for _ in range(3):
        campaign.routes(r, rng)
        for i in r['routes']:
            seen.setdefault(era, set()).add(i)
            check(era_of(i) == era, f'duel {rd + 1} (era {era}) offers {content.CHARACTERS[i]["name"]} of era {era_of(i)}')
# A duelist of a later era cannot start the journey.
jaden = next(i for i in content.PLAYABLE_IDS if era_of(i) == 1)
bad = campaign.new_run(jaden, rng, mode='era-journey')
check(bad.get('era_mode', {}).get('invalid'), 'a GX duelist started an Era Journey')
print(json.dumps({'duels': duels, 'opponents_seen': {str(k): len(v) for k, v in seen.items()}, 'failures': failures}))
"""


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', type=Path, required=True)
    ap.add_argument('--mod', type=Path, action='append', required=True)
    ap.add_argument('--era', action='store_true', help='also play an Era Journey (needs the Era Mode mod)')
    ap.add_argument('--json', type=Path, help='write the result here (the browser test reads first_playable)')
    a = ap.parse_args(argv)
    game = a.game.resolve()
    web = game / 'android/web'
    sys.path.insert(0, str(game / 'modloader'))
    import launcher
    ok = True
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        js = t / 'web'
        js.mkdir()
        (js / 'package.json').write_text('{"type":"module"}')
        for src in web.glob('*.js'):
            (js / src.name).write_text(launcher.transform(src.name, src.read_text(encoding='utf8')), encoding='utf8')
        (js / 'merge.mjs').write_text(MERGE, encoding='utf8')
        merged = t / 'campaign-files.json'
        r = subprocess.run(['node', '--max-old-space-size=6000', 'merge.mjs', str(web), str(merged),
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
        base = len(json.loads((web / 'content.json').read_text(encoding='utf8'))['characters'])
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
        for f in res['failures']:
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

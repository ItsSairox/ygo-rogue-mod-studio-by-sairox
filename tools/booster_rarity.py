"""Booster rarities by strength (Andi, 2026-12-17: staples were far too easy to pull, weak cards far too rare).

Why: the older boosters took a card's rarity from its printed rarity, and every older card nobody had rated became
Common. So Mirror Force, Mystical Space Typhoon or Monster Reborn sat in the Common slots of many packs (up to 41 % per
pack), while weak fusions like Elemental HERO Tempest were Ultra Rare because they were printed as Ultra Rare.

The rule now, the same for every pack of every mod, so a card has one rarity everywhere:
1. Strength = the card's Master Duel rarity (N, R, SR, UR). Cards that are not in Master Duel use their Duel Links
   rarity one step lower (Duel Links rates generously), and without both the rarity the pack already had.
   Normal Monsters are at most Rare: Master Duel prints aces like Elemental HERO Neos as UR for show, not strength.
2. Staple floor: the more NPC characters (GX, 5D's and Zexal opponents) play a card, the more of a staple it is.
   Played by STAPLE_UR or more characters: Ultra Rare. STAPLE_SR or more: at least Super Rare. STAPLE_R or more:
   at least Rare.
3. Pull weight inside Ultra Rare: the top staples are drawn less often than other Ultra Rares (UR_WEIGHTS), like
   the Secret, Ultimate and Ghost weights before. A Ultra Rare that is no top staple keeps the weight it had.

  python tools/booster_rarity.py data --ygojson cards.json --decks <ydk folders> ...   -> tools/data/card-strength.json
  python tools/booster_rarity.py apply <packs.json> [...] [--report out.json]          -> rewrites the packs in place

`data` needs the YGOJSON aggregate (raw.githubusercontent.com/iconmaster5326/YGOJSON/v1/aggregate/cards.json) and the
NPC decks; `apply` only needs tools/data/card-strength.json.
"""
from pathlib import Path
import argparse, json, re, sys

HERE = Path(__file__).resolve().parent
DATA = HERE / 'data' / 'card-strength.json'
RARITIES = ('Common', 'Rare', 'Super Rare', 'Ultra Rare')
MD = {'n': 0, 'r': 1, 'sr': 2, 'ur': 3}
STAPLE_UR, STAPLE_SR, STAPLE_R = 60, 25, 12
VANILLA_MAX = 1  # Normal Monsters (Elemental HERO Neos, Blue-Eyes) are at most Rare: no effect, no rarity
# (characters playing it, weight): checked top down, first match wins.
UR_WEIGHTS = ((100, .3), (60, .45), (40, .7))


# Pack shape: share of the pack's cards at most (UR, SR) and Common at least. Character boosters are made of a
# character's deck cards and came out with 30 Ultra Rares and only 12 Commons, so each Common was in 40 % of packs.
MAX_SHARE = {'Ultra Rare': .12, 'Super Rare': .20}
MIN_COMMON = .30


def floor_of(entry):
    npc = (entry or {}).get('npc', 0)
    return 3 if npc >= STAPLE_UR else 2 if npc >= STAPLE_SR else 1 if npc >= STAPLE_R else 0


def strength(entry, fallback):
    """entry: {'md', 'dl', 'npc'} or None. fallback: the rarity index the pack had. Returns (index, weight or None)."""
    entry = entry or {}
    if entry.get('md') in MD: tier = MD[entry['md']]
    elif entry.get('dl') in MD: tier = max(0, MD[entry['dl']] - 1)
    else: tier = fallback
    if entry.get('vanilla'): tier = min(tier, VANILLA_MAX)
    npc = entry.get('npc', 0)
    tier = max(tier, floor_of(entry))
    weight = next((w for n, w in UR_WEIGHTS if npc >= n), None) if tier == 3 else None
    return tier, weight


def rarity_of(pack, cid):
    labels = pack.get('rarities', {}).get(str(cid), [])
    if isinstance(labels, str): labels = [labels]
    label = labels[0] if labels else None
    if label in ('Secret Rare', 'Ultimate Rare', 'Ghost Rare'): label = 'Ultra Rare'
    return label if label in RARITIES else ('Common' if cid in pack.get('common', []) else 'Rare')


def rerate(pack, data):
    """Rewrites rarities, rarity_weights, common and rare of one pack. Returns {card id: (old, new)} of changed cards."""
    ids = list(dict.fromkeys(pack.get('common', []) + pack.get('rare', [])))
    old_w = pack.get('rarity_weights', {})
    rar, weights, changed = {}, {}, {}
    for cid in ids:
        old = rarity_of(pack, cid)
        tier, w = strength(data.get(str(cid)), RARITIES.index(old))
        new = RARITIES[tier]
        rar[str(cid)] = [new]
        if new == 'Ultra Rare':
            w = w if w is not None else (old_w.get(str(cid)) if old == 'Ultra Rare' else None)
            if w is not None and w != 1: weights[str(cid)] = w
        if new != old: changed[cid] = (old, new)
    shape(rar, ids, data)
    for cid in ids:
        if rar[str(cid)][0] != 'Ultra Rare': weights.pop(str(cid), None)
        old = rarity_of(pack, cid)
        if rar[str(cid)][0] != old: changed[cid] = (old, rar[str(cid)][0])
        else: changed.pop(cid, None)
    pack['rarities'] = rar
    pack['rarity_weights'] = weights
    pack['common'] = [i for i in ids if rar[str(i)][0] == 'Common']
    pack['rare'] = [i for i in ids if rar[str(i)][0] != 'Common']
    return changed


def shape(rar, ids, data):
    """Moves cards one rarity down until the pack fits MAX_SHARE and MIN_COMMON. The card played by the fewest NPC
    characters moves first (a character's own cards before staples); no card goes below its staple floor."""
    n = len(ids)
    def npc(cid): return data.get(str(cid), {}).get('npc', 0)
    def movable(r):
        k = RARITIES.index(r)
        return sorted((c for c in ids if rar[str(c)][0] == r and floor_of(data.get(str(c))) < k), key=lambda c: (npc(c), c))
    for r in ('Ultra Rare', 'Super Rare'):
        over = sum(1 for c in ids if rar[str(c)][0] == r) - int(MAX_SHARE[r] * n)
        for c in movable(r)[:max(0, over)]: rar[str(c)] = [RARITIES[RARITIES.index(r) - 1]]
    short = -(-int(MIN_COMMON * n * 100) // 100) - sum(1 for c in ids if rar[str(c)][0] == 'Common')
    for c in movable('Rare')[:max(0, short)]: rar[str(c)] = ['Common']


def apply(paths, report=None):
    data = json.loads(DATA.read_text(encoding='utf-8'))
    out = {}
    for path in map(Path, paths):
        raw = path.read_text(encoding='utf-8')
        doc = json.loads(raw)
        packs = doc['add'] if isinstance(doc, dict) else doc
        for p in packs:
            if p.get('admin_only'): continue
            changed = rerate(p, data)
            out[f"{path}: {p['name']}"] = dict(
                sizes={r: sum(1 for v in p['rarities'].values() if v[0] == r) for r in RARITIES},
                changed={data.get(str(c), {}).get('name', str(c)): f'{a} -> {b}' for c, (a, b) in changed.items()})
        indent = 1 if raw.startswith('{\n') else None
        path.write_text(json.dumps(doc, indent=indent, ensure_ascii=False), encoding='utf-8')
        print(path, sum(len(v['changed']) for k, v in out.items() if k.startswith(f"{path}:")), 'changes')
    if report: Path(report).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
    return out


def ydk_ids(path):
    text = Path(path).read_text(encoding='utf-8', errors='replace').split('!side')[0]
    return {int(x) for x in text.split() if x.isdigit()}


def build_data(ygojson, deck_sources, packs):
    """deck_sources: list of (character name, ydk path). packs: packs.json files whose cards get an entry."""
    npc = {}
    for who, path in deck_sources:
        for cid in ydk_ids(path): npc.setdefault(cid, set()).add(who)
    ids = set()
    for path in packs:
        doc = json.loads(Path(path).read_text(encoding='utf-8'))
        for p in doc['add'] if isinstance(doc, dict) else doc: ids |= set(p.get('common', []) + p.get('rare', []))
    cards = {}
    series = Path(ygojson).with_name('series.json')   # YGOJSON aggregate/series.json next to cards.json
    arch = {}
    if series.is_file():
        for x in json.loads(series.read_text(encoding='utf-8')):
            if x.get('archetype'): arch[x['id']] = x['name']['en']
    for c in json.loads(Path(ygojson).read_text(encoding='utf-8')):
        e = dict(name=c['text']['en']['name'], md=(c.get('masterDuel') or {}).get('rarity'), dl=(c.get('duelLinks') or {}).get('rarity'))
        e['kind'] = {'monster': 'm', 'spell': 's', 'trap': 't'}.get(c.get('cardType'))
        if c.get('cardType') == 'monster' and 'effect' not in c.get('classifications', []) and not c.get('monsterCardTypes'):
            e['vanilla'] = 1
        if any(x in arch for x in c.get('series', [])): e['arch'] = sorted(arch[x] for x in c['series'] if x in arch)
        if len(c.get('passwords', [])) > 1: e['alt'] = 1
        if 'synchro' in (c.get('monsterCardTypes') or []) or 'tuner' in (c.get('classifications') or []): e['synchro'] = 1   # printed with other artworks under other passwords
        for pw in c.get('passwords', []):
            m = re.match(r'\d+', pw)
            if m: cards.setdefault(int(m.group()), e)
    out = {}
    for cid in sorted(ids):
        e = dict(cards.get(cid, {}))
        e = {k: v for k, v in e.items() if v}
        if len(npc.get(cid, ())): e['npc'] = len(npc[cid])
        out[str(cid)] = e
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps(out, indent=0, ensure_ascii=False, sort_keys=True), encoding='utf-8')
    print(DATA, len(out), 'cards,', sum('md' in e for e in out.values()), 'with Master Duel rarity')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('apply'); a.add_argument('packs', nargs='+'); a.add_argument('--report')
    d = sub.add_parser('data'); d.add_argument('--ygojson', required=True)
    d.add_argument('--decks', required=True, help='JSON file: [[character, ydk path], ...]')
    d.add_argument('--packs', nargs='+', required=True)
    args = ap.parse_args(argv)
    if args.cmd == 'apply': apply(args.packs, args.report)
    else: build_data(args.ygojson, json.loads(Path(args.decks).read_text(encoding='utf-8')), args.packs)


if __name__ == '__main__':
    main()

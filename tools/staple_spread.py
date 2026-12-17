"""Staples in every booster, not only in the character boosters (Andi, 2026-12-17: "you should be able to get something
good everywhere").

Staple = a card that at least booster_rarity.STAPLE_SR NPC duelists play (all eras) and that the era's own NPCs play.
- Theme and mix boosters get up to PER_PACK staples of the era: those that NPC decks play most often together with the
  booster's cards. A staple goes into at most a fair share of boosters, so they spread over the era.
- Character boosters keep at most CHAR_CAP staples from older eras (those played most with the booster's cards). The others make room for cards
  of the booster's archetypes that it does not hold yet, so a character booster is about its duelist again.
Rarities come from booster_rarity (staples are Super or Ultra Rare). Rerunning changes nothing more.

  python tools/staple_spread.py PACKS.json --decks decks.json --era-cards CARDS.json
"""
from pathlib import Path
import argparse, collections, json, math, sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import booster_rarity as br
from extra_packs import era_ids

PER_PACK, CHAR_CAP, ERA_MIN = 5, 10, 3


def spread(packs_path, decks, era_cards, no_synchro=False):
    """decks: [(character, set of card ids)] of the era's NPCs. no_synchro: add no Synchro or Tuner (GX)."""
    doc = json.loads(Path(packs_path).read_text(encoding='utf-8'))
    data = json.loads(br.DATA.read_text(encoding='utf-8'))
    npc = lambda c: data.get(str(c), {}).get('npc', 0)
    users = collections.defaultdict(set)
    for who, cards in decks:
        for c in cards: users[c].add(who)
    use = lambda c: len(users.get(c, ()))
    staples = sorted((int(c) for c in data if npc(c) >= br.STAPLE_SR and use(int(c)) >= ERA_MIN), key=lambda c: (-use(c), c))
    staples = [c for c in staples if not (no_synchro and data.get(str(c), {}).get('synchro'))]
    is_staple = set(staples).__contains__
    banned = (lambda c: data.get(str(c), {}).get('synchro')) if no_synchro else (lambda c: False)
    era_cards = [c for c in era_cards if not banned(c)]
    era_set = set(era_cards)
    packs = [p for p in doc['add'] if not p.get('admin_only')]
    normal = [p for p in packs if not p.get('draft_only') and not p.get('shop_only')]
    chars = [p for p in packs if p.get('draft_only')]
    name = lambda c: data.get(str(c), {}).get('name', str(c))
    log = {}
    deckset = [cards for _, cards in decks]

    def together(own, pool):
        """How many NPC decks hold a card of `pool` next to a non-staple card of `own`."""
        own = {c for c in own if not is_staple(c)}
        out = collections.Counter()
        for cards in deckset:
            if cards & own:
                for c in cards & pool: out[c] += 1
        return out
    # Character boosters: keep the staples the duelist's cards are played with (Polymerization next to the HEROes).
    for p in chars:
        ids = list(dict.fromkeys(p['common'] + p['rare']))
        # the era's own cards stay (Stardust Dragon in Yusei's booster): only older staples count against the cap
        mine = [c for c in ids if is_staple(c) and c not in era_set]
        if len(mine) <= CHAR_CAP: continue
        # most specific first: the share of a staple's decks that also hold this booster's cards (Stardust Dragon next to
        # Yusei's cards: high; Mystical Space Typhoon, played everywhere: low)
        t = together(ids, set(mine)); total = collections.Counter(c for cards in deckset for c in cards & set(mine))
        mine.sort(key=lambda c: (-t[c] / max(1, total[c]), -t[c], c))
        drop = set(mine[CHAR_CAP:])
        keep = [c for c in ids if c not in drop]
        arch = {a for a, n in collections.Counter(a for c in keep if not is_staple(c) for a in data.get(str(c), {}).get('arch', [])).items() if n >= 2}
        have = {name(c).casefold() for c in keep}
        pool = {c for c in era_cards if c not in set(ids) and not is_staple(c) and not data.get(str(c), {}).get('alt')
                and set(data.get(str(c), {}).get('arch', [])) & arch}
        t = together(keep, pool)
        add = []
        for c in sorted(pool, key=lambda c: (-t[c], -use(c), c)):
            if len(add) == len(drop): break
            if name(c).casefold() in have: continue
            add.append(c); have.add(name(c).casefold())
        p['common'] = keep + add; p['rare'] = []
        p['rarities'] = {str(c): p['rarities'].get(str(c), ['Common']) for c in keep} | {str(c): ['Common'] for c in add}
        br.rerate(p, data)
        log[p['name']] = dict(removed=[name(c) for c in mine[CHAR_CAP:]], added=[name(c) for c in add])
    # Theme and mix boosters: one staple per booster and round, so the best staples spread over all of them.
    cap = math.ceil(len(normal) * PER_PACK / max(1, len(staples))) + 1
    given = collections.Counter(c for p in normal for c in p['common'] + p['rare'] if is_staple(c))
    state = []
    for p in normal:
        ids = list(dict.fromkeys(p['common'] + p['rare']))
        state.append(dict(p=p, need=PER_PACK - sum(1 for c in ids if is_staple(c)), own=set(ids),
                          have={name(c).casefold() for c in ids}, t=together(ids, set(staples)), add=[]))
    for _ in range(PER_PACK):
        for st in state:
            if len(st['add']) >= st['need']: continue
            cand = [c for c in staples if c not in st['own'] and given[c] < cap and name(c).casefold() not in st['have']]
            if not cand: continue
            c = min(cand, key=lambda c: (given[c], -st['t'][c], -use(c), c))
            st['add'].append(c); st['own'].add(c); st['have'].add(name(c).casefold()); given[c] += 1
    for st in state:
        if not st['add']: continue
        p = st['p']
        p['common'] = p['common'] + st['add']
        for c in st['add']: p['rarities'][str(c)] = ['Common']
        br.rerate(p, data)
        log[p['name']] = dict(added=[name(c) for c in st['add']])
    raw = Path(packs_path).read_text(encoding='utf-8')
    Path(packs_path).write_text(json.dumps(doc, indent=1 if raw.startswith('{\n') else None, ensure_ascii=False), encoding='utf-8')
    count = lambda p: sum(1 for c in p['rarities'] if is_staple(int(c)))
    print(f'{len(staples)} staples of the era, at most {cap} boosters each')
    print('theme/mix boosters, staples:', sorted(count(p) for p in normal))
    print('character boosters, staples:', sorted(count(p) for p in chars))
    return log


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('packs'); ap.add_argument('--decks', required=True, help="JSON: [[character, ydk path], ...] of the era's NPCs")
    ap.add_argument('--era-cards', required=True, nargs='+'); ap.add_argument('--report')
    ap.add_argument('--no-synchro', action='store_true', help='add no Synchro or Tuner (GX: Synchros start in 5D\'s)')
    a = ap.parse_args(argv)
    decks = [(who, br.ydk_ids(f)) for who, f in json.loads(Path(a.decks).read_text(encoding='utf-8'))]
    log = spread(a.packs, decks, list({c for f in a.era_cards for c in era_ids(f)}), a.no_synchro)
    if a.report: Path(a.report).write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()

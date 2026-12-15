"""Turns imported deck folders into CPU opponents.

Decks imported with the bulk YDK import are named "<Duelist> / <NN> - <Deck>" (one folder per duelist, as in the
Tag Force deck packs). This tool makes every duelist an opponent of the mod's era:

- The duelist's decks go to the game's three tiers by how strong they really play (--ratings, see rate_decks.py):
  a deck that holds its own against the game's tier-3 CPU decks is tier 3, and so on. A tier with several decks picks
  one of them at random ("deck_alternatives"). A duelist with no deck for a tier stays out of that tier
  ("studio_tiers"), so a duelist with only weak decks never shows up late, and one with only strong decks never early.
  Without --ratings the numbered order is split into three parts, as before.
- A duelist that already exists as a character (e.g. a playable one) only gains the opponent role.
- New duelists are opponent-only characters. Their booster is the mod booster that shares the most cards with their
  decks (a duo partner gets the character booster named after them). Only duelists on the boss list (--bosses, one
  name per line or a JSON list: the main anime characters, never generic Tag Force duelists) may be bosses.
- A duelist without a portrait gets a generated placeholder, so the mod works at once; replace it in the editor.

Usage from the game root:
  python modloader/bulk_opponents.py mod-projects/<project>            (preview only)
  python modloader/bulk_opponents.py mod-projects/<project> --apply    (writes characters.json, backs it up first)
  options: --ratings <folder of rate_decks.py results>  --bosses <file>  --threshold 0.45
"""
from pathlib import Path
from collections import Counter, defaultdict
import argparse, hashlib, json, re, shutil, sys

WIN_THRESHOLD = 0.45  # win rate against a tier's CPU decks from which a deck counts as that tier
SKIP_GROUPS = {'downloadable decks'}  # deck collections that are not a duelist


def read(path, default):
    try:
        return json.loads(Path(path).read_text(encoding='utf8'))
    except (OSError, ValueError):
        return default


def deck_cards(project, key):
    path = project / 'decks' / f'{key}.ydk'
    if not path.is_file():
        return []
    return [int(x) for x in path.read_text(encoding='utf8').split() if x.isdigit()]


def split_tiers(keys):
    """Contiguous split into 3 tiers, extra decks go to the higher tiers: 4 -> 1/1/2, 5 -> 1/2/2, 10 -> 3/3/4.
    Fewer than 3 decks repeat: 1 -> a/a/a, 2 -> a/a/b."""
    if not keys:
        return []
    if len(keys) < 3:
        return [[keys[0]], [keys[0]], [keys[-1]]]
    base, extra = divmod(len(keys), 3)
    sizes = [base + (1 if i >= 3 - extra else 0) for i in range(3)]
    out, start = [], 0
    for size in sizes:
        out.append(keys[start:start + size])
        start += size
    return out


def duelist_groups(names):
    groups = defaultdict(list)
    for key, label in names.items():
        if ' / ' not in label:
            continue
        duelist, deck = label.split(' / ', 1)
        m = re.match(r'\s*(\d+)', deck)
        groups[duelist.strip()].append((int(m.group(1)) if m else 999, deck, key))
    return {d: [k for _, _, k in sorted(rows)] for d, rows in groups.items() if d.casefold() not in SKIP_GROUPS}


def best_pack(packs, cards, name=''):
    """A duo partner's character booster (e.g. Alexis -> "Alexis & Atticus Character Booster"); otherwise the shop
    booster that best fits the decks: shared cards, weighted against pool size so a huge pack does not win by size."""
    first = name.split()[0].casefold() if name.split() else ''
    for p in packs:
        if p.get('draft_only') and first and len(first) > 2 and first in re.findall(r"[\w.]+", p.get('name', '').casefold()):
            return p['id']
    cards = set(cards)
    shop = [p for p in packs if not p.get('draft_only')] or packs
    def score(p):
        pool = set(p.get('common', [])) | set(p.get('rare', []))
        return len(pool & cards) / max(len(pool), 1) ** 0.5
    return max(shop, key=score)['id'] if shop else None


def read_ratings(folder):
    """{deck key: (wr1, wr2, wr3)} from rate_decks.py / simulate_deck_matchups.mjs results (<folder>/<deck>/overview.json)."""
    out = {}
    for f in Path(folder).glob('*/overview.json'):
        tiers = {int(str(t.get('tier')).lstrip('T')): t.get('winRate') for t in read(f, {}).get('tierSummary', [])}
        if all(tiers.get(t) is not None for t in (1, 2, 3)):
            out[f.parent.name] = tuple(float(tiers[t]) for t in (1, 2, 3))
    return out


def deck_level(rates, threshold=WIN_THRESHOLD):
    """3 if the deck holds its own against tier-3 CPU decks, 2 against tier 2, else 1."""
    return 3 if rates[2] >= threshold else 2 if rates[1] >= threshold else 1


def rated_tiers(keys, ratings, threshold=WIN_THRESHOLD):
    """Decks per tier by strength, and the tiers the duelist plays in. Unrated decks are left out; a duelist with no
    rated deck falls back to the numbered split."""
    rated = [k for k in keys if k in ratings]
    if not rated:
        return split_tiers(keys), [1, 2, 3]
    by = {t: sorted((k for k in rated if deck_level(ratings[k], threshold) == t), key=lambda k: -sum(ratings[k])) for t in (1, 2, 3)}
    present = [t for t in (1, 2, 3) if by[t]]
    # The game needs a deck for every tier: a missing tier uses the closest one (that tier stays switched off).
    tiers = []
    for t in (1, 2, 3):
        near = min(present, key=lambda x: (abs(x - t), -x))
        tiers.append(by[t] or by[near])
    return tiers, present


def read_bosses(path):
    if not path:
        return None
    text = Path(path).read_text(encoding='utf8')
    try:
        names = json.loads(text)
    except ValueError:
        names = [line.split('#')[0].strip() for line in text.splitlines()]
    return {n.casefold() for n in names if n}


def placeholder(dest, name):
    """A simple dark portrait with the duelist's initials, until a real portrait is chosen."""
    from PIL import Image, ImageDraw, ImageFont
    w, h = 400, 400
    hue = int(hashlib.sha1(name.encode()).hexdigest()[:2], 16)
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    color = (40 + hue // 4, 60, 90 + hue // 3, 255)
    d.ellipse((130, 40, 270, 180), fill=color)               # head
    d.rounded_rectangle((70, 190, 330, 400), 90, fill=color)  # shoulders
    initials = ''.join(p[0] for p in re.findall(r'[A-Za-z0-9]+', name)[:2]).upper() or '?'
    try:
        font = ImageFont.truetype('arial.ttf', 64)
    except OSError:
        font = ImageFont.load_default(size=64) if hasattr(ImageFont, 'load_default') else None
    d.text((w / 2, 300), initials, fill=(235, 240, 250, 255), font=font, anchor='mm')
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest)


def plan(project, ratings=None, bosses=None, threshold=WIN_THRESHOLD, packs=None, chars=None):
    manifest = read(project / 'mod.json', {})
    mod_id = manifest['id']
    prefix = mod_id[:27]
    names = read(project / 'editor/deck-names.json', {})
    packs = packs if packs is not None else read(project / 'packs.json', {}).get('add', [])
    chars = chars if chars is not None else read(project / 'characters.json', {}).get('add', [])
    by_name = {c['name'].casefold(): c for c in chars}
    by_deck = {d: c for c in chars for d in (c.get('opponent') or {}).get('decks', []) + [x for g in (c.get('opponent') or {}).get('deck_alternatives', []) for x in g]}
    rows = []
    for duelist, keys in sorted(duelist_groups(names).items()):
        if ratings:
            tiers, present = rated_tiers(keys, ratings, threshold)
        else:
            tiers, present = split_tiers(keys), [1, 2, 3]
        cards = [c for k in keys for c in deck_cards(project, k)]
        # The same duelist may already exist under another name (a playable duo such as "Zane & Syrus" with Zane's decks).
        existing = by_name.get(duelist.casefold()) or next((by_deck[k] for k in keys if k in by_deck and by_deck[k].get('playable')), None)
        key = existing['key'] if existing else f'{prefix}_opp_{hashlib.sha1(duelist.encode()).hexdigest()[:8]}'
        own_pack = (existing or {}).get('pack')
        valid = {p['id'] for p in packs}
        rows.append(dict(duelist=duelist, key=key, existing=bool(existing), playable=bool((existing or {}).get('playable')),
                         decks=len(keys), tiers=tiers, present=present,
                         pack=own_pack if own_pack in valid else best_pack(packs, cards, duelist),
                         boss=(duelist.casefold() in bosses or (existing or {}).get('name', '').casefold() in bosses) if bosses is not None else len(keys) >= 4,
                         strength={k: ratings[k] for k in keys if ratings and k in ratings}))
    return manifest, chars, rows


def apply(project, manifest, chars, rows):
    shutil.copy2(project / 'characters.json', project / 'characters.before-opponents.json')
    by_key = {c['key']: c for c in chars}
    era = manifest.get('defaultEra', 0)
    made = 0
    for r in rows:
        opponent = {'decks': [g[0] for g in r['tiers']], 'deck_alternatives': r['tiers']}
        if r['key'] in by_key:
            c = by_key[r['key']]
            c['opponent'] = opponent
            c['boss_allowed'] = r['boss']
            c['studio_tiers'] = r['present']
            if not c.get('playable'):
                c['pack'] = r['pack']
            continue
        sprite = f'mods/{manifest["id"]}/characters/{r["key"]}.png'
        if not (project / 'assets' / sprite).is_file():
            placeholder(project / 'assets' / sprite, r['duelist'])
        chars.append(dict(name=r['duelist'], key=r['key'], era=era, sprite=sprite, playable=False,
                          boss_allowed=r['boss'], studio_tiers=r['present'], pack=r['pack'], opponent=opponent, loadouts=[]))
        made += 1
    (project / 'characters.json').write_text(json.dumps({'add': chars}, ensure_ascii=False, indent=1), encoding='utf8')
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('project', type=Path)
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--ratings', type=Path, help='folder with one rate_decks.py result per deck')
    ap.add_argument('--bosses', type=Path, help='boss list: one name per line, or a JSON list')
    ap.add_argument('--threshold', type=float, default=WIN_THRESHOLD)
    a = ap.parse_args(argv)
    ratings = read_ratings(a.ratings) if a.ratings else None
    manifest, chars, rows = plan(a.project, ratings, read_bosses(a.bosses), a.threshold)
    packs = {p['id']: p['name'] for p in read(a.project / 'packs.json', {}).get('add', [])}
    for r in rows:
        sizes = '/'.join(str(len(t)) if i + 1 in r['present'] else '-' for i, t in enumerate(r['tiers']))
        print(f"{r['duelist'][:30]:30} {r['decks']:2} decks  tiers {sizes:7} {'BOSS ' if r['boss'] else '     '}"
              f"{'(existing) ' if r['existing'] else ''}{packs.get(r['pack'], r['pack'])}")
    if ratings is not None:
        rated = sum(len(r['strength']) for r in rows)
        print(f'\n{rated} of {sum(r["decks"] for r in rows)} decks rated; per tier: '
              + ', '.join(f'T{t} {sum(t in r["present"] for r in rows)} duelists' for t in (1, 2, 3)))
    print(f'\n{len(rows)} opponents, {sum(r["boss"] for r in rows)} may be bosses, '
          f'{sum(not r["existing"] for r in rows)} new characters.')
    if a.apply:
        made = apply(a.project, manifest, chars, rows)
        print(f'characters.json updated ({made} new, backup: characters.before-opponents.json).')
    else:
        print('Preview only. Run again with --apply to write characters.json.')


if __name__ == '__main__':
    sys.exit(main())

"""Turns imported deck folders into CPU opponents.

Decks imported with the bulk YDK import are named "<Duelist> / <NN> - <Deck>" (one folder per duelist, as in the
Tag Force deck packs). This tool makes every duelist an opponent of the mod's era:

- The duelist's decks, in their numbered order, are split into the game's three tiers. Every deck is used: a tier
  with several decks picks one of them at random ("deck_alternatives"), so the later, stronger decks come later.
- A duelist that already exists as a character (e.g. a playable one) only gains the opponent role.
- New duelists are opponent-only characters. Their booster is the mod booster that shares the most cards with their
  decks. Duelists with at least BOSS_MIN_DECKS decks (the named characters in Tag Force) may be bosses.
- A duelist without a portrait gets a generated placeholder, so the mod works at once; replace it in the editor.

Usage from the game root:
  python modloader/bulk_opponents.py mod-projects/<project>            (preview only)
  python modloader/bulk_opponents.py mod-projects/<project> --apply    (writes characters.json, backs it up first)
"""
from pathlib import Path
from collections import Counter, defaultdict
import argparse, hashlib, json, re, shutil, sys

BOSS_MIN_DECKS = 4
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


def best_pack(packs, cards):
    """The shop booster (not a draft-only character booster) that best fits the decks: shared cards, weighted
    against pool size so a huge pack does not win just by being huge."""
    cards = set(cards)
    shop = [p for p in packs if not p.get('draft_only')] or packs
    def score(p):
        pool = set(p.get('common', [])) | set(p.get('rare', []))
        return len(pool & cards) / max(len(pool), 1) ** 0.5
    return max(shop, key=score)['id'] if shop else None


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


def plan(project):
    manifest = read(project / 'mod.json', {})
    mod_id = manifest['id']
    prefix = mod_id[:27]
    names = read(project / 'editor/deck-names.json', {})
    packs = read(project / 'packs.json', {}).get('add', [])
    chars = read(project / 'characters.json', {}).get('add', [])
    by_name = {c['name'].casefold(): c for c in chars}
    rows = []
    for duelist, keys in sorted(duelist_groups(names).items()):
        tiers = split_tiers(keys)
        cards = [c for k in keys for c in deck_cards(project, k)]
        existing = by_name.get(duelist.casefold())
        key = existing['key'] if existing else f'{prefix}_opp_{hashlib.sha1(duelist.encode()).hexdigest()[:8]}'
        rows.append(dict(duelist=duelist, key=key, existing=bool(existing), decks=len(keys), tiers=tiers,
                         pack=(existing or {}).get('pack') or best_pack(packs, cards),
                         boss=len(keys) >= BOSS_MIN_DECKS))
    return manifest, chars, rows


def apply(project, manifest, chars, rows):
    shutil.copy2(project / 'characters.json', project / 'characters.before-opponents.json')
    by_key = {c['key']: c for c in chars}
    era = manifest.get('defaultEra', 0)
    made = 0
    for r in rows:
        opponent = {'decks': [g[0] for g in r['tiers']], 'deck_alternatives': r['tiers']}
        if r['key'] in by_key:
            by_key[r['key']]['opponent'] = opponent
            by_key[r['key']].setdefault('boss_allowed', r['boss'])
            continue
        sprite = f'mods/{manifest["id"]}/characters/{r["key"]}.png'
        if not (project / 'assets' / sprite).is_file():
            placeholder(project / 'assets' / sprite, r['duelist'])
        chars.append(dict(name=r['duelist'], key=r['key'], era=era, sprite=sprite, playable=False,
                          boss_allowed=r['boss'], pack=r['pack'], opponent=opponent, loadouts=[]))
        made += 1
    (project / 'characters.json').write_text(json.dumps({'add': chars}, ensure_ascii=False, indent=1), encoding='utf8')
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('project', type=Path)
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args(argv)
    manifest, chars, rows = plan(a.project)
    packs = {p['id']: p['name'] for p in read(a.project / 'packs.json', {}).get('add', [])}
    for r in rows:
        sizes = '/'.join(str(len(t)) for t in r['tiers'])
        print(f"{r['duelist'][:30]:30} {r['decks']:2} decks  tiers {sizes:7} {'BOSS ' if r['boss'] else '     '}"
              f"{'(existing) ' if r['existing'] else ''}{packs.get(r['pack'], r['pack'])}")
    print(f'\n{len(rows)} opponents, {sum(r["boss"] for r in rows)} may be bosses, '
          f'{sum(not r["existing"] for r in rows)} new characters.')
    if a.apply:
        made = apply(a.project, manifest, chars, rows)
        print(f'characters.json updated ({made} new, backup: characters.before-opponents.json).')
    else:
        print('Preview only. Run again with --apply to write characters.json.')


if __name__ == '__main__':
    sys.exit(main())

"""More boosters per era, with overlap like the real sets (Andi, 2026-12-17: "I can't get my cards because only 1-2 packs
have them").

Every era card is in one theme booster. This adds, from the theme boosters of a packs.json:
- Mix boosters, one per theme: half of one theme's era cards plus half of another theme's. The two halves are split by
  rarity, so both get their share of strong cards, and themes are paired by how often NPC decks play their cards
  together (Elemental HERO with Neo-Spacians, not with Gladiator Beasts), so a mix serves real decks.
  Every era card is then in its theme booster and in exactly one mix booster.
- Three colour boosters with every era Monster, Spell and Trap (shop only, like the base game's Millennium Puzzle
  packs). COLOURS names them per era.
Rarities come from tools/booster_rarity.py, the same rule as every other booster. Running it again replaces the boosters
it made before (their ids start with "<prefix>_mix_" and "<prefix>_color_"), so it can be rerun after theme changes.

Mix booster names: tools/data/mix-names.json.

  python tools/extra_packs.py PACKS.json --era 1 --prefix gx_expansion_by_sairox_ed95 --era-cards CARDS.json
      [--decks decks.json] [--images DIR]
"""
from pathlib import Path
import argparse, collections, colorsys, hashlib, json, sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import booster_rarity as br

# era -> ((name, kind, RGB of the picture), ...)
COLOURS = {
    1: (('Slifer Red Duel Academy Booster', 'm', (178, 34, 34)), ('Ra Yellow Duel Academy Booster', 's', (214, 170, 20)),
        ('Obelisk Blue Duel Academy Booster', 't', (36, 84, 178))),
    2: (('Red Neo Domino Booster', 'm', (190, 60, 30)), ('Green Neo Domino Booster', 's', (30, 140, 90)),
        ('Purple Neo Domino Booster', 't', (140, 50, 150))),
    3: (('Red Heartland Booster', 'm', (200, 50, 60)), ('Green Heartland Booster', 's', (40, 150, 100)),
        ('Purple Heartland Booster', 't', (120, 60, 170))),
}


def era_ids(path):
    """{card id: 'm', 's' or 't'} from a mod's cards.json ("add") or an era list ("cards")."""
    doc = json.loads(Path(path).read_text(encoding='utf-8'))
    rows = doc['add'] if isinstance(doc, dict) and 'add' in doc else doc['cards'] if isinstance(doc, dict) else doc
    kind = lambda t: 's' if 'Spell' in t else 't' if 'Trap' in t else 'm'
    # Tokens (tools/mod_tokens.py) are made by effects only: never in a pack.
    return {int(c['id']): kind(str(c.get('type', ''))) for c in rows if c.get('type') != 'Token'}


def artworks(path):
    """Ids of a mod's cards.json that are another artwork of a card ("alias"), and the cards they point to."""
    doc = json.loads(Path(path).read_text(encoding='utf-8'))
    rows = doc['add'] if isinstance(doc, dict) and 'add' in doc else []
    out = set()
    for c in rows:
        alias = (c.get('data') or {}).get('alias') if isinstance(c.get('data'), dict) else 0
        if alias: out |= {int(c['id']), int(alias)}
    return out


def halves(cards, rarity):
    """Two halves with the same mix of rarities: sorted by rarity, then dealt alternately."""
    order = sorted(cards, key=lambda c: (-br.RARITIES.index(rarity(c)), c))
    return order[0::2], order[1::2]


def pairing(themes, decks):
    """themes: [set of card ids]. Returns perm with perm[i] != i: theme i's first half meets theme perm[i]'s second.
    Greedy by how many NPC decks hold cards of both themes; ties and decks=None by neighbour order."""
    n = len(themes)
    co = [[0] * n for _ in range(n)]
    for deck in decks or []:
        hit = [i for i, t in enumerate(themes) if deck & t]
        for i in hit:
            for j in hit:
                if i != j: co[i][j] += 1
    pairs = sorted(((co[i][j], -((j - i) % n), i, j) for i in range(n) for j in range(n) if i != j), reverse=True)
    perm, used = {}, set()
    for _, _, i, j in pairs:
        if i in perm or j in used or perm.get(j) == i: continue   # no A x B next to B x A
        # never leave the last theme with only itself
        if len(perm) == n - 2:
            rest_i = [k for k in range(n) if k not in perm and k != i]
            rest_j = [k for k in range(n) if k not in used and k != j]
            if rest_i and rest_j and rest_i == rest_j: continue
        perm[i] = j; used.add(j)
    return [perm[i] for i in range(n)]


def picture(path, title, sub, rgb):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 600, 900
    try: font = lambda s: ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', s)
    except OSError: font = lambda s: ImageFont.load_default()
    im = Image.new('RGB', (W, H)); d = ImageDraw.Draw(im)
    dark = tuple(int(c * .25) for c in rgb)
    for y in range(H):
        t = y / H; d.line([(0, y), (W, y)], fill=tuple(int(rgb[i] * (1 - t) + dark[i] * t) for i in range(3)))
    for y in (0, H - 40): d.rectangle([0, y, W, y + 40], fill=(190, 190, 198))
    d.rounded_rectangle([36, 76, W - 36, H - 88], radius=24, outline=(255, 255, 255), width=4)
    d.text((W / 2, 135), sub, font=font(30), fill=(255, 255, 255), anchor='mm')
    words, lines, cur = title.split(), [], ''
    for w in words:
        if len(cur + ' ' + w) > 14 and cur: lines.append(cur); cur = w
        else: cur = (cur + ' ' + w).strip()
    lines.append(cur)
    y = H / 2 - len(lines) * 32
    for line in lines:
        fs = 56
        while d.textlength(line.upper(), font=font(fs)) > 480: fs -= 2
        d.text((W / 2, y), line.upper(), font=font(fs), fill='white', anchor='mm', stroke_width=3, stroke_fill=(0, 0, 0)); y += 68
    d.text((W / 2, H - 70), 'PLATZHALTER', font=font(18), fill=(255, 255, 255), anchor='mm')
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, 'JPEG', quality=88)


def build(packs_path, era, prefix, era_cards, decks=None, images=None, label='GX', variants=()):
    doc = json.loads(Path(packs_path).read_text(encoding='utf-8'))
    data = json.loads(br.DATA.read_text(encoding='utf-8'))
    packs = [p for p in doc['add'] if not p['id'].startswith((prefix + '_mix_', prefix + '_color_'))]
    themes = [p for p in packs if not p.get('draft_only') and not p.get('admin_only') and not p.get('shop_only')]
    template = themes[0]
    eras = era_cards
    # Other artworks of a card (Red-Eyes, Dark Magician in the GX mod) stay in their theme booster only: spread over
    # more boosters, one print would hardly ever come out.
    theme_era = [[c for c in dict.fromkeys(p['common'] + p['rare']) if c in eras and c not in variants
                  and not data.get(str(c), {}).get('alt')] for p in themes]

    def rarity(c):
        return br.RARITIES[br.strength(data.get(str(c)), 0)[0]]
    split = [halves(cards, rarity) for cards in theme_era]
    perm = pairing([set(c) for c in theme_era], decks)
    common = {k: template[k] for k in ('size', 'rarity_draw_weights', 'slot_weights', 'foil_weights') if k in template}

    def pack(pid, name, cards, **extra):
        p = dict(id=pid, name=name, era=era, **{k: common[k] for k in ('size',)}, draft_only=False, **extra,
                 common=list(cards), rare=[], image=f'assets/packs/{pid}.png', rarities={str(c): ['Common'] for c in cards},
                 rarity_weights={}, **{k: v for k, v in common.items() if k != 'size'})
        br.rerate(p, data)
        return p
    names = json.loads((Path(__file__).resolve().parent / 'data' / 'mix-names.json').read_text(encoding='utf-8'))
    new = []
    for i, j in enumerate(perm):
        a, b = themes[i], themes[j]
        key = hashlib.md5(f'{a["id"]}|{b["id"]}'.encode()).hexdigest()[:10]
        new.append(pack(f'{prefix}_mix_{key}', names.get(key, f'{a["name"]} × {b["name"]}'), split[i][0] + split[j][1]))
    all_era = [c for cards in theme_era for c in cards]
    for name, kind, rgb in COLOURS.get(era, ()):
        cards = [c for c in all_era if (data.get(str(c), {}).get('kind') or eras[c]) == kind ]
        new.append(pack(f'{prefix}_color_{kind}', name, cards, shop_only=True))
    doc['add'] = packs + new
    raw = Path(packs_path).read_text(encoding='utf-8')
    Path(packs_path).write_text(json.dumps(doc, indent=1 if raw.startswith('{\n') else None, ensure_ascii=False), encoding='utf-8')
    if images:
        for p, colour in zip(new, [None] * len(perm) + [c[2] for c in COLOURS.get(era, ())]):
            if colour is None:
                hue = int(hashlib.md5(p['name'].encode()).hexdigest()[:4], 16) / 65535
                colour = tuple(int(x * 255) for x in colorsys.hsv_to_rgb(hue, .6, .6))
            picture(Path(images) / f'{p["id"]}.jpg', p['name'], f'{label} ERA', colour)
    covered = collections.Counter(c for p in new if not p.get('shop_only') for c in p['common'] + p['rare'])
    print(f'{len(new)} boosters added; era cards {len(all_era)}, in a mix booster {len(covered)}')
    for p in new:
        sizes = collections.Counter(v[0] for v in p['rarities'].values())
        print(f"  {p['name']:60s} {len(p['rarities']):4d} cards {dict(sizes)}")
    return new


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('packs'); ap.add_argument('--era', type=int, required=True); ap.add_argument('--prefix', required=True)
    ap.add_argument('--era-cards', required=True, nargs='+', help="the era's cards.json files (mod cards or era lists)")
    ap.add_argument('--decks', help='JSON: [[character, ydk path], ...] for pairing themes')
    ap.add_argument('--images', help='folder for placeholder pictures')
    ap.add_argument('--label', default='GX')
    a = ap.parse_args(argv)
    decks = [br.ydk_ids(f) for _, f in json.loads(Path(a.decks).read_text(encoding='utf-8'))] if a.decks else None
    eras, variants = {}, set()
    for f in a.era_cards: eras |= era_ids(f); variants |= artworks(f)
    build(a.packs, a.era, a.prefix, eras, decks, a.images, a.label, variants)


if __name__ == '__main__':
    main()

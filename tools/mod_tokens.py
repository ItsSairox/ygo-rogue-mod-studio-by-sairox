"""Adds the tokens a mod's cards make to the mod's cards/cards.json (Andi, 2026-12-19: "einige kartenbilder fehlen, vor
allem für tokens (Beispiel Black Garden)").

The game knows a token only when its content lists it (content.tokenCards): the game's own (data/tokens.json and
data/custom-tokens.json) and those a mod adds with "type": "Token" (mod-merge.js isToken). Any other token, such as
Black Garden's Rose Token, gets no name and no picture: the duel shows an empty card. This tool reads the duel script of
every card a mod adds (the mod's own cards/scripts/c<id>.lua, else EDOPro's CardScripts), finds the tokens it makes
(Duel.CreateToken with a number, id+N or a TOKEN_ constant) and adds each one the game and the mod do not have yet, with
its name, text, stats and engine data from EDOPro's BabelCDB. Its picture comes like any other official card's: the
launcher downloads it (launcher/card_images.py), or the mod carries one in cards/art/<id>.jpg.

Tokens are marked "wiki_hidden": the in-game wiki does not count them among the cards a mod adds.

  python tools/mod_tokens.py --cardscripts <ProjectIgnis/CardScripts> --babelcdb <ProjectIgnis/BabelCDB> \
      --game <YGO-Rogue checkout> [--check] [mods/gx-expansion ...]

--check only reports and exits with 1 when a mod lacks a token.
"""
from pathlib import Path
import argparse, json, re, sqlite3, sys

REPO = Path(__file__).resolve().parents[1]
STANDARD = ('gx-expansion', '5ds-expansion', 'zexal-expansion')
TOKEN_BIT = 0x4000
SCRIPT_DIRS = ('official', 'unofficial', 'pre-release', 'pre-errata', 'goat')
# mod-merge.js RACES / ATTRIBUTES
RACES = {0x1: 'Warrior', 0x2: 'Spellcaster', 0x4: 'Fairy', 0x8: 'Fiend', 0x10: 'Zombie', 0x20: 'Machine', 0x40: 'Aqua',
         0x80: 'Pyro', 0x100: 'Rock', 0x200: 'Winged Beast', 0x400: 'Plant', 0x800: 'Insect', 0x1000: 'Thunder',
         0x2000: 'Dragon', 0x4000: 'Beast', 0x8000: 'Beast-Warrior', 0x10000: 'Dinosaur', 0x20000: 'Fish',
         0x40000: 'Sea Serpent', 0x80000: 'Reptile', 0x100000: 'Psychic', 0x200000: 'Divine-Beast',
         0x400000: 'Creator God', 0x800000: 'Wyrm', 0x1000000: 'Cyberse', 0x2000000: 'Illusion'}
ATTRIBUTES = {0x1: 'EARTH', 0x2: 'WATER', 0x4: 'FIRE', 0x8: 'WIND', 0x10: 'LIGHT', 0x20: 'DARK', 0x40: 'DIVINE'}


def card_db(babel):
    """{id: row} from every BabelCDB database but Rush and Skills; the first database that has an id wins."""
    out = {}
    for f in sorted(Path(babel).glob('*.cdb')):
        if 'rush' in f.name or 'skill' in f.name:
            continue
        with sqlite3.connect(f) as con:
            for r in con.execute('SELECT d.id,t.name,t.desc,d.type,d.level,d.atk,d.def,d.race,d.attribute,d.setcode,'
                                 'd.alias FROM datas d JOIN texts t USING(id)'):
                out.setdefault(r[0], dict(zip(('id', 'name', 'desc', 'type', 'level', 'atk', 'def', 'race',
                                               'attribute', 'setcode', 'alias'), r)))
    return out


def token_constants(scripts):
    out = {}
    for f in Path(scripts).glob('*.lua'):
        for m in re.finditer(r'^(TOKEN_\w+)\s*=\s*(\d+)', f.read_text(encoding='utf8', errors='ignore'), re.M):
            out[m.group(1)] = int(m.group(2))
    return out


def tokens_in(cid, text, db, consts):
    """Token ids a card's script names."""
    if 'Token' not in text:
        return set()
    cands = {int(n) for n in re.findall(r'(?<![\w.])(\d{4,9})(?!\d)', text)}
    cands |= {cid + int(n) for n in re.findall(r'\b(?:s\.)?id\s*\+\s*(\d+)', text)}
    if re.search(r'\bid\s*\+\s*i\b', text):
        cands |= {cid + i for i in range(1, 10)}
    cands |= {consts[n] for n in re.findall(r'\bTOKEN_\w+', text) if n in consts}
    alias = (db.get(cid) or {}).get('alias')
    if alias and re.search(r'alias\s*\+', text):
        cands |= {alias + i for i in range(1, 5)}
    return {c for c in cands if c in db and db[c]['type'] & TOKEN_BIT}


def setcodes(packed):
    return [c for c in ((packed >> s) & 0xffff for s in (0, 16, 32, 48)) if c]


def token_card(row):
    level = row['level'] & 0xff
    # The engine data exactly as EDOPro's: alias (a second Doomsday Token) and ATK/DEF -2 ("?", set by the effect).
    data = dict(code=row['id'], alias=row['alias'], setcodes=setcodes(row['setcode']), type=row['type'], level=level,
                attribute=row['attribute'], race=str(row['race']), attack=row['atk'], defense=row['def'], lscale=0,
                rscale=0, link_marker=0)
    return dict(id=row['id'], name=row['name'], desc=row['desc'], type='Token', race=RACES.get(row['race'], 'Token'),
                attribute=ATTRIBUTES.get(row['attribute'], ''), level=level, atk=max(row['atk'], 0),
                defense=max(row['def'], 0), sets=[], strings=[], image=f'assets/cards/{row["id"]}.jpg', data=data,
                archetypes_by_name=False, wiki_hidden=True)


def game_tokens(game):
    data = Path(game) / 'assets/data'   # game 0.2.67; data/ before
    data = data if data.is_dir() else Path(game) / 'data'
    return ({t['id'] for t in json.loads((data / 'tokens.json').read_text(encoding='utf8'))}
            | {t['id'] for t in json.loads((data / 'custom-tokens.json').read_text(encoding='utf8'))})


def missing_tokens(mod, db, consts, scripts, known):
    """{token id: [ids of the mod's cards that make it]} the game and the mod don't have."""
    cards = json.loads((mod / 'cards/cards.json').read_text(encoding='utf8'))['add']
    have = known | {int(c['id']) for c in cards}
    out = {}
    for c in cards:
        cid = int(c['id'])
        own = mod / 'cards/scripts' / f'c{cid}.lua'
        path = own if own.exists() else next((p for d in SCRIPT_DIRS for p in [Path(scripts) / d / f'c{cid}.lua']
                                              if p.exists()), None)
        if path is None:
            continue
        for t in tokens_in(cid, path.read_text(encoding='utf8', errors='ignore'), db, consts):
            # A token whose Type is set by the effect (race 0, Waltz Token) has no Type the game accepts: its mod
            # loader rejects it ('unknown Type "Token"'), which failed the v0.7.7 release test. Left to the game.
            if t not in have and db[t]['race'] in RACES:
                out.setdefault(t, []).append(cid)
    return out


def write_cards(path, doc):
    """Keeps the file's layout: one line (GX) or the indent it has."""
    text = path.read_text(encoding='utf8')
    if '\n' not in text.strip():
        out = json.dumps(doc, ensure_ascii=False, separators=(',', ':'))
    else:
        indent = len(re.match(r'\{\n( *)', text).group(1)) or 1
        out = json.dumps(doc, ensure_ascii=False, indent=indent)
    path.write_text(out + ('\n' if text.endswith('\n') else ''), encoding='utf8')


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--cardscripts', required=True)
    ap.add_argument('--babelcdb', required=True)
    ap.add_argument('--game', required=True)
    ap.add_argument('--check', action='store_true')
    ap.add_argument('mods', nargs='*')
    a = ap.parse_args(argv)
    db, consts, known = card_db(a.babelcdb), token_constants(a.cardscripts), game_tokens(a.game)
    mods = [Path(m) for m in a.mods] or [REPO / 'mods' / m for m in STANDARD]
    lacking = 0
    for mod in mods:
        todo = missing_tokens(mod, db, consts, a.cardscripts, known)
        print(f'{mod.name}: {len(todo)} tokens missing')
        for t, makers in sorted(todo.items()):
            print(f'   {t} {db[t]["name"]} (made by {", ".join(map(str, makers))})')
        lacking += len(todo)
        if todo and not a.check:
            path = mod / 'cards/cards.json'
            doc = json.loads(path.read_text(encoding='utf8'))
            doc['add'] += [token_card(db[t]) for t in sorted(todo)]
            write_cards(path, doc)
    return 1 if a.check and lacking else 0


if __name__ == '__main__':
    sys.exit(main())

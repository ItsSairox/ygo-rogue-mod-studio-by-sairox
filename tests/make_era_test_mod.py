"""A test mod with a third era made of copies of GX duelists (era 2, named "Test Era"), so the Era Journey can be checked
for an era that Era Mode was not built with (Andi, 2026-12-16: modders add their own eras), and decks per era
(Andi, 2026-12-17: older duelists get new decks in later eras).

  python tests/make_era_test_mod.py --gx gx_expansion_by_sairox_ed954222255b.ygomod --out era_test.ygomod
"""
import argparse, json, re, sys, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from build_mods import write_zip

NAME = 'Test Era'


def build(gx, out, playable=4, opponents=8):
    with zipfile.ZipFile(gx) as z:
        gx_id = json.loads(z.read('mod.json'))['id']
        chars = json.loads(z.read('characters.json'))['add']
        decks = {n: z.read(n) for n in z.namelist() if re.fullmatch(r'decks/[^/]+\.ydk', n)}
    play = [c for c in chars if c.get('playable') and c.get('opponent')][:playable]
    opp = [c for c in chars if not c.get('playable') and c.get('opponent')][:opponents]
    files, add = {}, []
    for n, c in enumerate(play + opp):
        c = {k: v for k, v in c.items() if not k.startswith('unlock')}
        c.update(key=c['key'] + '_era2t', name=c['name'] + ' (2)', era=2)
        if n == 0:
            c['era_name'] = NAME
        add.append(c)
        for d in (c['opponent'].get('decks') or []) + [x for alts in c['opponent'].get('deck_alternatives') or [] for x in alts]:
            if f'decks/{d}.ydk' in decks:
                files[f'decks/{d}.ydk'] = decks[f'decks/{d}.ydk']
    # Decks per era: from the third era on, Jaden and Yami Yugi (by name: a game duelist) play the first copy's decks.
    era_decks = {c: {'era': 2, 'decks': list(add[0]['opponent'].get('decks') or [])} for c in (play[0]['key'], '0')}
    files['characters.json'] = json.dumps({'add': add, 'era_decks': era_decks}, indent=1).encode()
    files['mod.json'] = json.dumps({'format': 1, 'id': 'era_test_by_sairox', 'name': 'Era test', 'version': '1.0.0',
                                    'author': 'test', 'requires': [gx_id], 'loadAfter': [gx_id]}, indent=1).encode()
    write_zip(out, files)
    return len(add)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--gx', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    print(build(a.gx, a.out), 'duelists of', NAME)

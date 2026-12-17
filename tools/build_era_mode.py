"""Builds the Era Mode mod (mods/era-mode) into a .ygomod.

The run timeline is written here from the era mods' duelists: each era plays 9 duels (a boss every third one), and its
opponents are the duelists of that era and every earlier one: the past always exists, the future only once the journey
reaches it. Duel Monsters (era 0) is the game itself, so each era's duels leave out the duelists of every later era. The run ends after the last era whose mod is given.
This built timeline is only the start: the Studio rebuilds it in the game from the installed era mods
(studio_rules.era_journey), so a new era mod extends the journey without a new Era Mode.

  python tools/build_era_mode.py --era-mod GX.ygomod [--era-mod 5Ds.ygomod ...] --out dist/era_mode.ygomod
"""
import argparse, json, sys, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

SRC = Path(__file__).resolve().parent.parent / 'mods' / 'era-mode'
ERA_NAMES = ['Duel Monsters', 'GX', "5D's", 'ZEXAL']
# Tier of each of an era's 9 duels: later eras start harder (the opening duel's tier 0 is the game's tutorial pool).
TIERS = {0: [0, 1, 1, 2, 2, 2, 3, 3, 3], 1: [1, 1, 2, 2, 2, 3, 3, 3, 3], 2: [2, 2, 2, 3, 3, 3, 3, 3, 3], 3: [3] * 9}


def era_opponents(paths):
    """{era: [opponent keys]} from the era mods' characters.json."""
    out = {}
    for path in paths:
        with zipfile.ZipFile(path) as z:
            chars = json.loads(z.read('characters.json'))
        for c in chars.get('add', []):
            if c.get('opponent') and int(c.get('era') or 0) > 0:
                out.setdefault(int(c['era']), []).append(c['key'])
    return out


def timeline(eras):
    last = max(eras) if eras else 0
    if sorted(eras) != list(range(1, last + 1)):
        raise SystemExit(f'Era mods must cover every era from 1 to {last}; got {sorted(eras)}')
    stops = [{'type': 'packs', 'code': 'era-start'}]
    for era in range(last + 1):
        if era:
            stops.append({'type': 'event', 'code': 'era-change', 'do': [{'text': f'A new era begins: {ERA_NAMES[era]}', 'seconds': 3}]})
        for n, tier in enumerate(TIERS[era]):
            duel = {'type': 'duel', 'tier': tier, 'name': f'{ERA_NAMES[era]} {n + 1}/9'}
            if n % 3 == 2:
                duel['boss'] = True
            later = [k for e, keys in eras.items() if e > era for k in keys]
            if later:
                duel['remove'] = later
            stops.append(duel)
    return {'timelines': [{'id': 'era-journey', 'name': 'Era Journey',
                           'description': f'{9 * (last + 1)} duels through {", ".join(ERA_NAMES[:last + 1])}.',
                           'endless': False, 'stops': stops}]}, last


def modes(last):
    return {'modes': [{
        'id': 'era-journey', 'name': 'Era Journey', 'timeline': 'era-journey', 'endless': False, 'unlocks': True,
        'description': ('The Vagabund travels through every era your mods add, 9 duels each. Pick the Vagabund (Era Journey loadout), then a Duel Monsters duelist: the Vagabund '
                        'takes their packs and cards and picks 1 of 3 relics. After every 9 duels, follow a duelist of '
                        'the next era (their starting cards and a character pack) or stay (two free character packs). Relics are sold only after boss duels.'),
        'rules': [{'when': 'run_start', 'do': {'python': 'modes/era_start.py'}}]}]}


def generated(era_mods):
    """{archive name: bytes} of the files written from the era mods: timeline.json and modes.json."""
    tl, last = timeline(era_opponents(era_mods))
    return {'timeline.json': json.dumps(tl, indent=1).encode(), 'modes.json': json.dumps(modes(last), indent=1).encode()}


def build(era_mods, out):
    from build_mods import folder_files, write_zip
    eras = era_opponents(era_mods)
    last = max(eras) if eras else 0
    files = folder_files(SRC)
    files.update(generated(era_mods))
    write_zip(out, files)
    return dict(eras=last + 1, duels=9 * (last + 1), opponents={ERA_NAMES[e]: len(k) for e, k in eras.items()})


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--era-mod', action='append', default=[], type=Path)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    print(json.dumps(build(a.era_mod, a.out)))

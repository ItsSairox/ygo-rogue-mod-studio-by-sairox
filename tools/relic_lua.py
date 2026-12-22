"""Writes the Lua of Era Relics' Synchro and Xyz relics to mods/era-relics/relics/<key>.lua.

The game's own mod loader (0.2.66) does not know the Studio's kinds level_shift, grant_tuner, banish_synchro,
level_match, level_any, standby_attach and standby_attach_any and leaves such a relic out. As Lua files they load in the
game and in the Studio alike, so relics.json has no "studio_effects" for them. The code stays in modloader/studio_rules.py.

  python tools/relic_lua.py            write the files
  python tools/relic_lua.py --check    exit code 1 when a file is not what studio_rules.py gives
"""
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / 'mods/era-relics/relics'
sys.path.insert(0, str(REPO / 'modloader'))
import studio_rules  # noqa: E402

RELICS = {
    'fiveds_level_modulator': [{'kind': 'level_shift', 'amount': 2}],
    'fiveds_tuning_fork': [{'kind': 'grant_tuner'}],
    'fiveds_synchro_resonance': [{'kind': 'level_shift', 'amount': 2}, {'kind': 'grant_tuner'}, {'kind': 'banish_synchro'}],
    'zexal_level_resonance': [{'kind': 'level_match'}],
    'zexal_overlay_anchor': [{'kind': 'standby_attach'}],
    'zexal_overlay_network': [{'kind': 'level_any'}, {'kind': 'standby_attach_any'}],
}


def files():
    return {f'{key}.lua': (studio_rules.relic_effects_lua(specs) + '\n').encode() for key, specs in RELICS.items()}


def main():
    if '--check' in sys.argv[1:]:
        found = {p.name: p.read_bytes().replace(b'\r\n', b'\n') for p in OUT.glob('*.lua')}
        if found != files():
            sys.exit('mods/era-relics/relics is out of date: run python tools/relic_lua.py')
        print(f'{len(found)} relic files are up to date')
        return
    OUT.mkdir(exist_ok=True)
    for name, data in files().items():
        (OUT / name).write_bytes(data)
    print(f'{len(RELICS)} files written to {OUT.relative_to(REPO)}')


if __name__ == '__main__':
    main()

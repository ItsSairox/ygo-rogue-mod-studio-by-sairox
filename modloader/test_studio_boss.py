"""Special bosses (studio_boss.py, Studio 0.7.6): Emperor's Seal and a solo boss fighting a Tag team 2 v 1.

  python modloader/test_studio_boss.py [game root]     (default: the folder above modloader/, as in the game)
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import launcher


def main():
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    files = {p.name: p.read_text(encoding='utf8') for p in root.glob('*.py')}
    files['mobile_backend.py'] = (root / 'android/mobile_backend.py').read_text(encoding='utf8')
    patched = json.loads(launcher.patch_campaign_bundle(json.dumps(files)))
    with tempfile.TemporaryDirectory() as td:
        game = Path(td)
        for name, src in patched.items():
            compile(src, name, 'exec')
            (game / name).write_text(src, encoding='utf8')
        shutil.copytree(root / 'data', game / 'data')
        (game / 'runtime').mkdir()
        if (root / 'runtime/puzzles').is_dir():
            shutil.copytree(root / 'runtime/puzzles', game / 'runtime/puzzles')
        (game / 'verify_boss.py').write_text(VERIFY, encoding='utf8')
        subprocess.run([sys.executable, 'verify_boss.py'], cwd=game, check=True)


VERIFY = r"""
import random
import campaign as g, content, storage, approved_relics as ar, mod_events, studio_boss
from feedback_update import draw_curses
from tag_campaign import TagCampaign

# The curse exists, never stacks and is never drawn at random.
assert content.CURSES['emperor_seal'][0] == "Emperor's Seal"
rng = random.Random(1)
for level in (0, 2, 6):
    for _ in range(400):
        assert 'emperor_seal' not in draw_curses(rng, 3, level)
print('PASS Emperor\'s Seal is a curse and is never drawn')

# Every relic is sealed in the duel; the saved run keeps them.
run = dict(artifacts=['protection_charm', 'sword_and_shield', 'magic_mirror'], curses=['emperor_seal'], mirror_copy='sword_and_shield', challenge_level=0)
view = ar.duel_run(run)
assert view['artifacts'] == [] and view['relics_suppressed'] and view['mirror_copy'] is None
assert ar.sealed_relics(run) == [0, 1, 2] and run['artifacts'] == ['protection_charm', 'sword_and_shield', 'magic_mirror']
print('PASS Emperor\'s Seal negates every relic in the duel')

# A boss with the curse (bosses.json "curses") keeps it against Protection Charm and Royal Guard.
boss = next(i for i, c in enumerate(content.CHARACTERS) if c.get('boss_allowed', True) and i > 1 and str(i) in content.FIXED_OPPONENTS) if content.FIXED_OPPONENTS else 5
original = mod_events.boss_curses
mod_events.boss_curses = lambda run, curses: list(curses) + (['emperor_seal'] if run.get('opponent') == boss else [])
r = g.new_run(0, random.Random(3))
r['round'] = 2; r['routes'] = [boss]; r['opponent'] = boss; r['artifacts'] = ['protection_charm', 'royal_guard']
g.auto_deck(r)
g.prepare_duel(r, random.Random(4))
assert 'emperor_seal' in r['curses'], r['curses']
assert 'charmed_curse' not in r and not r.get('guarded_curses'), (r.get('charmed_curse'), r.get('guarded_curses'))
print('PASS the boss keeps Emperor\'s Seal; Protection Charm and Royal Guard lift nothing')

# Tag: the admin panel's next boss is a solo boss: it is the only boss, both seats fight it, 2 v 1.
content.CHARACTERS[boss]['studio_solo_boss'] = True
profile = storage.profile()
t = TagCampaign([0, 1], [profile, profile], 0, seed=7)
t.admin({'kind': 'next-boss', 'boss': boss})
t.shared['round'] = 2
for p in t.players:
    p['round'] = 2
t.routes()
assert [p['routes'] for p in t.players] == [[boss], [boss]], [p['routes'] for p in t.players]
try:
    t.reroll_boss(boss)
    raise AssertionError('a solo boss was rerolled')
except ValueError:
    pass
for seat in (0, 1):
    t.apply(seat, 'auto', None)
    t.apply(seat, 'choose', boss)
    t.apply(seat, 'ready', None)
assert t.phase == 'duel', t.phase
d = t.duel
assert len(d['teams'][0]) == 2 and len(d['teams'][1]) == 1 and d['names'][1] == [content.CHARACTERS[boss]['name']], d['names']
assert t.shared['curses'].count('emperor_seal') == 1, t.shared['curses']
seat_curses = [c for c in t.players[0]['curses'] if c != 'emperor_seal']
assert sorted(c for c in t.shared['curses'] if c != 'emperor_seal') == sorted(seat_curses), (t.shared['curses'], seat_curses)
print('PASS Tag: the solo boss is the round\'s only boss, fights 2 v 1 with its curses once, and cannot be rerolled')
mod_events.boss_curses = original
"""

if __name__ == '__main__':
    main()

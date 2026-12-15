"""Rates a mod's CPU decks by how strong they really play, with the game's own AI.

Every deck plays against a fixed panel of the game's tier 1, 2 and 3 CPU decks (the game's deck matchup simulator,
tools/simulate_deck_matchups.mjs, both sides played by the game CPU). The result per deck is its win rate against
each tier. bulk_opponents.py --ratings uses it: a deck that holds its own against tier-3 decks is a tier-3 deck.

The mod's cards (also Synchro/Xyz and anime cards) are merged into a separate copy of the game data in
modloader/cache/deck-sim/, the same way the Studio launcher loads them. The game files are not changed.

Usage from the game root (needs Node.js):
  python modloader/rate_decks.py mod-projects/<project>                 rate every deck of the project
  python modloader/rate_decks.py mod-projects/<project> --jobs 4 --panel 12 --games 4
Results go to <project>/editor/deck-ratings/<deck>/overview.json. Decks already rated are skipped (--again redoes them).
"""
from pathlib import Path
import argparse, concurrent.futures as cf, json, os, shutil, subprocess, sys, tempfile, time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WEB = ROOT / 'android' / 'web'
SIMULATOR = ROOT / 'tools' / 'simulate_deck_matchups.mjs'

MERGE_SCRIPT = r"""
import fs from 'node:fs';
import {readZip} from './mod-zip.js';
import {inspectMod} from './mod-format.js';
import {patchContent,patchEngineData,patchScripts} from './mod-merge.js';
const [out,...zips]=process.argv.slice(2);
const mods=[];
for(const z of zips){const files=await readZip(fs.readFileSync(z));const info=await inspectMod(files);mods.push({...info,files,id:info.manifest.id,trusted:true,enabled:true});}
const problems=[];
const content=patchContent(JSON.parse(fs.readFileSync(out+'/content.json','utf8')),mods,problems);
const data=patchEngineData(JSON.parse(fs.readFileSync(out+'/engine-data.json','utf8')),mods);
const scripts=patchScripts(JSON.parse(fs.readFileSync(out+'/scripts.json','utf8')),mods);
fs.writeFileSync(out+'/content.json',JSON.stringify(content));
fs.writeFileSync(out+'/engine-data.json',JSON.stringify(data));
fs.writeFileSync(out+'/scripts.json',JSON.stringify(scripts));
console.log(JSON.stringify({cards:content.cards.length,problems}));
"""

# Two small options for the game's simulator: a spread panel of N decks per tier instead of all of them, and no replay
# files (thousands of duels). Applied to the copy only.
PANEL_OLD = "  if (args.limit_matchups !== undefined) {"
PANEL_NEW = """  if (args.panel !== undefined) {
    const n = Number(args.panel), picked = [];
    for (const t of [1, 2, 3]) { const l = matchups.filter(m => m.tier === t), step = l.length / n; for (let i = 0; i < Math.min(n, l.length); i++) picked.push(l[Math.floor(i * step)]); }
    matchups = picked;
  }
""" + PANEL_OLD
REPLAY_PATCHES = [
    # The simulator only knows Fusion as an Extra Deck type; mods bring Synchro, Xyz and Link monsters.
    ("const isExtra = !!(Number(card.data?.type) & 64);", "const isExtra = !!(Number(card.data?.type) & (64 | 0x2000 | 0x800000 | 0x4000000));"),
    ("if (nativeReplay) safeWrite(replayFile,", "if (nativeReplay && !process.env.SIM_NO_REPLAY) safeWrite(replayFile,"),
    ("      fs.mkdirSync(replayDir, {recursive: true});", "      if (!process.env.SIM_NO_REPLAY) fs.mkdirSync(replayDir, {recursive: true});"),
]


def node():
    exe = shutil.which('node')
    if not exe:
        raise SystemExit('Node.js is needed to simulate duels: https://nodejs.org')
    return exe


def export_project(project, dest):
    import native
    return Path(native.export(project, dest))


def build_workdir(archives):
    """A copy of the game's duel code and data with the mods merged in. Rebuilt when the mods or the game change."""
    import launcher
    version = (ROOT / 'VERSION').read_text().strip()
    stamp = json.dumps([version, launcher.STUDIO_VERSION] + [[str(a), a.stat().st_size, int(a.stat().st_mtime)] for a in archives])
    work = HERE / 'cache' / 'deck-sim'
    if (work / 'stamp.json').is_file() and (work / 'stamp.json').read_text(encoding='utf8') == stamp:
        return work
    if work.exists():
        shutil.rmtree(work)
    web = work / 'android' / 'web'
    web.mkdir(parents=True)
    for src in WEB.glob('*.js'):
        (web / src.name).write_text(launcher.transform(src.name, src.read_text(encoding='utf8')), encoding='utf8')
    shutil.copytree(WEB / 'vendor', web / 'vendor')
    # The Studio's patched modules import its own scripts (foils), which the launcher serves from modloader/.
    for name in launcher.foil_patch.STATIC:
        if name.endswith('.js') and (HERE / name).is_file():
            shutil.copy2(HERE / name, web / name)
    for name in ('content.json', 'engine-data.json', 'scripts.json'):
        shutil.copy2(WEB / name, web / name)
    (work / 'package.json').write_text('{"type":"module"}')
    (web / 'merge-mods.mjs').write_text(MERGE_SCRIPT, encoding='utf8')
    r = subprocess.run([node(), '--max-old-space-size=6000', 'merge-mods.mjs', str(web), *map(str, archives)],
                       cwd=web, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit('Merging the mods into the simulator data failed:\n' + r.stderr[-2000:])
    info = json.loads(r.stdout.strip().splitlines()[-1])
    print(f"Simulator data: {info['cards']} cards" + (f", {len(info['problems'])} notes" if info['problems'] else ''))
    sim = SIMULATOR.read_text(encoding='utf8')
    if PANEL_OLD in sim:
        sim = sim.replace(PANEL_OLD, PANEL_NEW, 1)
    else:
        print('Note: this game version has no --panel anchor; every CPU deck is played (slower).')
    for old, new in REPLAY_PATCHES:
        sim = sim.replace(old, new, 1)
    (work / 'tools').mkdir()
    (work / 'tools' / 'simulate_deck_matchups.mjs').write_text(sim, encoding='utf8')
    (work / 'stamp.json').write_text(stamp, encoding='utf8')
    return work


def rate(work, deck, out, panel, games, seed):
    if (out / 'overview.json').is_file():
        return deck.stem, 'done'
    if out.exists():
        shutil.rmtree(out)
    cmd = [node(), 'tools/simulate_deck_matchups.mjs', '--deck', str(deck), '--games', str(games), '--seed', str(seed), '--out', str(out)]
    if panel:
        cmd += ['--panel', str(panel)]
    r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, env=dict(os.environ, SIM_NO_REPLAY='1'))
    if r.returncode:
        return deck.stem, 'failed: ' + (r.stderr or r.stdout).strip().splitlines()[-1][:200]
    return deck.stem, 'rated'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('project', type=Path, help='mod project folder (mod-projects/<project>)')
    ap.add_argument('--mods', type=Path, nargs='*', default=None, help='extra .ygomod files the decks need (e.g. a base mod)')
    ap.add_argument('--out', type=Path, help='results folder (default <project>/editor/deck-ratings)')
    ap.add_argument('--panel', type=int, default=12, help='CPU decks per tier to play against (0 = all)')
    ap.add_argument('--games', type=int, default=4, help='duels per matchup (seats alternate)')
    ap.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument('--seed', type=int, default=20261215)
    ap.add_argument('--again', action='store_true', help='rate decks again that already have a result')
    a = ap.parse_args(argv)
    project = a.project.resolve()
    decks = sorted((project / 'decks').glob('*.ydk'))
    if not decks:
        raise SystemExit(f'No decks in {project / "decks"}')
    out = (a.out or project / 'editor' / 'deck-ratings').resolve()
    if a.again and out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        archive = export_project(project, Path(td) / 'project.ygomod')
        work = build_workdir([*(a.mods or []), archive])
    todo = [d for d in decks if not (out / d.stem / 'overview.json').is_file()]
    print(f'{len(decks)} decks, {len(decks) - len(todo)} already rated, {len(todo)} to go with {a.jobs} jobs.')
    start, done, failed = time.time(), 0, []
    with cf.ThreadPoolExecutor(a.jobs) as pool:
        for name, status in pool.map(lambda d: rate(work, d, out / d.stem, a.panel, a.games, a.seed), todo):
            done += 1
            if status.startswith('failed'):
                failed.append((name, status))
            if done % 10 == 0 or done == len(todo):
                left = (time.time() - start) / done * (len(todo) - done)
                print(f'{done}/{len(todo)} rated, about {left / 60:.0f} min left', flush=True)
    for name, status in failed:
        print(name, status)
    print(f'Results: {out}\nNext: python modloader/bulk_opponents.py {a.project} --ratings "{out}" --bosses <list>')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())

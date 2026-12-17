"""Quick picture check of built mods, for a release that only changed pictures (tools/images_only.py).

For every .ygomod:
  - every picture in it opens and is a real image (Pillow verify), at most 8 MB and 4096 px a side;
  - every picture field of its JSON files (art, icon, image, sprite, background, duel_background, banner) that names a
    picture file names one that is in the mod, or one the game has (a name the tested version used already).

  python tools/check_mod_images.py dist/mods/*.ygomod [--game-names names.txt]
"""
import io, json, sys, zipfile
from pathlib import PurePosixPath

from PIL import Image

PICTURES = ('.png', '.jpg', '.jpeg', '.webp', '.gif')
FIELDS = {'art', 'icon', 'image', 'sprite', 'background', 'duel_background', 'banner'}
MAX_BYTES, MAX_SIDE = 8 * 1024 * 1024, 4096


def values(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in FIELDS and isinstance(v, str):
                yield v
            else:
                yield from values(v)
    elif isinstance(node, list):
        for v in node:
            yield from values(v)


def check(path, known=frozenset()):
    problems = []
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        for n in names:
            if not n.lower().endswith(PICTURES):
                continue
            info = z.getinfo(n)
            if info.file_size > MAX_BYTES:
                problems.append(f'{n}: {info.file_size // 1048576} MB, more than 8 MB')
                continue
            data = z.read(n)
            try:
                Image.open(io.BytesIO(data)).verify()
                w, h = Image.open(io.BytesIO(data)).size
                if max(w, h) > MAX_SIDE:
                    problems.append(f'{n}: {w}x{h}, more than {MAX_SIDE} px')
            except Exception as e:
                problems.append(f'{n}: not a readable picture ({e})')
        tails = {PurePosixPath(n).name for n in names}
        for n in sorted(names):
            if not n.endswith('.json'):
                continue
            try:
                data = json.loads(z.read(n))
            except ValueError:
                problems.append(f'{n}: not valid JSON')
                continue
            for v in values(data):
                if not v.lower().endswith(PICTURES) or v in known:
                    continue
                if v in names or 'assets/' + v in names or PurePosixPath(v).name in tails:
                    continue
                problems.append(f'{n}: the picture "{v}" is not in the mod')
    return problems


def mod_values(path):
    out = set()
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n.endswith('.json'):
                try:
                    out |= set(values(json.loads(z.read(n))))
                except ValueError:
                    pass
    return out


if __name__ == '__main__':
    args = sys.argv[1:]
    known = set()
    if '--known' in args:
        # Picture names the tested build used (mods of the tested commit): the game has them, or they were tested.
        i = args.index('--known')
        for p in args[i + 1:]:
            known |= mod_values(p)
        args = args[:i]
    bad = 0
    for p in args:
        problems = check(p, frozenset(known))
        print(f'{p}: {"OK" if not problems else str(len(problems)) + " problems"}')
        for x in problems:
            print('  ', x)
        bad += len(problems)
    sys.exit(1 if bad else 0)

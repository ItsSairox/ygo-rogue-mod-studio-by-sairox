"""Is the change from a tested commit to this one "pictures only"? (Andi, 2026-12-17: "müssen wir ausgetauschte bilder
wirklich testen?" - "ja passt")

A release of such a commit skips the 25-minute Windows test and gets the quick picture check instead
(tools/check_mod_images.py). Pictures only means every changed file is one of:

  - a picture (.png .jpg .jpeg .webp .gif), added or replaced, inside mods/<mod>/;
  - a mod's JSON file whose content is the same as before once the picture fields are left out
    (art, icon, image, sprite, background, duel_background, banner) - so no rule, card, pack or duelist changed;
  - CHANGELOG.md, compat.json (the build job checks it against the built files) or news/news.json (not in the ZIP).

Anything else (code, a deleted file, a renamed mod, a new JSON field) needs the full test.

  python tools/images_only.py <tested commit> <this commit>    exit 0: pictures only, 1: full test
"""
import json, subprocess, sys
from pathlib import PurePosixPath

PICTURES = {'.png', '.jpg', '.jpeg', '.webp', '.gif'}
PICTURE_FIELDS = {'art', 'icon', 'image', 'sprite', 'background', 'duel_background', 'banner'}
FREE = {'CHANGELOG.md', 'compat.json', 'news/news.json'}


def git(*args):
    return subprocess.run(['git', *args], capture_output=True, text=True, encoding='utf8', check=True).stdout


def strip(value):
    if isinstance(value, dict):
        return {k: strip(v) for k, v in value.items() if k not in PICTURE_FIELDS}
    if isinstance(value, list):
        return [strip(v) for v in value]
    return value


def reasons(old, new):
    out = []
    for line in git('diff', '--name-status', '--no-renames', old, new).splitlines():
        status, path = line.split('\t', 1)
        p = PurePosixPath(path)
        if path in FREE:
            continue
        if not (len(p.parts) >= 3 and p.parts[0] == 'mods'):
            out.append(f'{path}: not part of a mod')
        elif status == 'D':
            out.append(f'{path}: deleted')
        elif p.suffix.lower() in PICTURES:
            continue
        elif p.suffix.lower() == '.json' and status == 'M':
            try:
                before, after = json.loads(git('show', f'{old}:{path}')), json.loads(git('show', f'{new}:{path}'))
            except ValueError:
                out.append(f'{path}: not valid JSON')
                continue
            if strip(before) != strip(after):
                out.append(f'{path}: more than picture fields changed')
        else:
            out.append(f'{path}: {status} is not a picture')
    return out


if __name__ == '__main__':
    old, new = sys.argv[1], sys.argv[2]
    found = reasons(old, new)
    for r in found:
        print('full test:', r)
    if not found:
        print(f'{old[:7]}..{new[:7]}: pictures only')
    sys.exit(1 if found else 0)

"""The game's client for Node test scripts, as the Studio serves it (Studio 0.8, game 0.2.67; used by tests).

Game 0.2.67 keeps its modules in android/web/src/<area>/ and the built files in android/web/public/. copy_web() puts
the client in a folder the way the Studio's server shows it: src/ with the Studio's patches applied, the files of
public/ and the other folders (vendor/ ...) at the top, the Studio's own modules beside them, and for every module a
file of its name at the top that re-exports it, so a test script imports './duel.js' or './mod-merge.js' as before.
"""
from pathlib import Path
import re

ABSOLUTE = re.compile(r"""((?:\bfrom|\bimport)\s*\(?\s*)(['"])/([^'"\n]+?\.js)\2""")


def _relative(source, depth):
    """The Studio serves its modules from the root ('/studio-foils.js', '/src/core/i18n.js'): from a file `depth`
    folders down, the same files by a relative path, which Node can load."""
    up = '../' * depth or './'
    return ABSOLUTE.sub(lambda m: f'{m.group(1)}{m.group(2)}{up}{m.group(3)}{m.group(2)}', source)


def copy_web(game, launcher, dest):
    """The client of `game` in dest, patched by `launcher` (the Studio's modloader/launcher.py module)."""
    game, dest = Path(game), Path(dest)
    web = game / 'android/web'
    dest.mkdir(parents=True, exist_ok=True)
    (dest / 'package.json').write_text('{"type":"module"}')
    modules = []
    for path in sorted((web / 'src').rglob('*.js')):
        rel = path.relative_to(web)
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        text = path.read_text(encoding='utf8')
        if path.name in launcher.TRANSFORMED:
            text = launcher.transform(path.name, text)
        out.write_text(_relative(text, len(rel.parts) - 1), encoding='utf8')
        modules.append((rel, text))
    for path in web.glob('*.js'):   # mobile.js and the few scripts at the top
        text = path.read_text(encoding='utf8')
        if path.name in launcher.TRANSFORMED:
            text = launcher.transform(path.name, text)
        (dest / path.name).write_text(_relative(text, 0), encoding='utf8')
    for path in (game / 'modloader').glob('*.js'):   # the Studio's own modules the patched game imports
        text = launcher.fix_imports(path.read_text(encoding='utf8'))
        (dest / path.name).write_text(_relative(text, 0), encoding='utf8')
    for rel, text in modules:   # './duel.js' at the top: the module in src/
        shim = dest / rel.name
        if not shim.exists():
            lines = [f"export * from './{rel.as_posix()}';"]
            if re.search(r'^export default\b', text, re.M):
                lines.append(f"export {{default}} from './{rel.as_posix()}';")
            shim.write_text('\n'.join(lines) + '\n', encoding='utf8')
    for folder in (web, web / 'public'):
        if not folder.is_dir():
            continue
        for sub in folder.iterdir():
            if sub.name in ('src', 'public') or (dest / sub.name).exists():
                continue
            (dest / sub.name).symlink_to(sub, target_is_directory=sub.is_dir())
    return dest

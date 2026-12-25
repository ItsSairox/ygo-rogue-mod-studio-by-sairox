"""Where a game version keeps its files (Studio 0.8).

Game 0.2.67 moved them: the campaign's Python into game/<area>/ (imported by flat names once game_path.install() put
those folders on sys.path), its data from data/ to assets/data/, the client's modules into android/web/src/<area>/ and
everything the build makes or ships as it is (content.json, campaign-files.json, assets/...) into android/web/public/,
which the app serves at its root. Older versions keep all of it in the game folder and android/web. The Studio names
files as before and asks here where they are.
"""
import sys
from pathlib import Path

# Folders of android/web that hold files the app serves by name, in the order the game's own server looks.
WEB_FOLDERS = ('', 'public', 'src/generated')
_SOURCE_INDEX = {}


def web_dir(game):
    return Path(game) / 'android/web'


def data_dir(game):
    """The game's data folder: assets/data (0.2.67), data before."""
    data = Path(game) / 'assets/data'
    return data if data.is_dir() else Path(game) / 'data'


def web_assets(game):
    """android/web/public/assets (0.2.67), android/web/assets before: card pictures and the rest of the app's art."""
    web = web_dir(game)
    return web / 'public/assets' if (web / 'public').is_dir() else web / 'assets'


def web_file(name, web):
    """Where android/web file `name` is: web/<name>, web/public/<name>, or a module of web/src/ found by its file name.
    A file that is nowhere: web/<name>."""
    web = Path(web)
    for folder in WEB_FOLDERS:
        path = web / folder / name
        if path.is_file():
            return path
    key = str(web)
    index = _SOURCE_INDEX.get(key)
    if index is None:
        # Built whole before it is stored: the Studio's servers answer requests in threads, and a half-built index
        # would send a module that exists to 404.
        src, index = web / 'src', {}
        if src.is_dir():
            for path in sorted(src.rglob('*')):
                if path.is_file():
                    index.setdefault(path.name, path)
        _SOURCE_INDEX[key] = index
    return index.get(Path(name).name, web / name)


def forget_files():
    """After a build: files the index did not know yet (src/generated/) are found again."""
    _SOURCE_INDEX.clear()


def campaign_root(root):
    """The folder of a game's (or an unpacked campaign-files.json's) Python: root/game (0.2.67) or root itself."""
    game = Path(root) / 'game'
    return game if (game / 'game_path.py').is_file() else Path(root)


def use_campaign(root):
    """Make the campaign of `root` importable by its flat module names (import campaign, content, storage ...)."""
    folder = str(campaign_root(root))
    if folder not in sys.path:
        sys.path.insert(0, folder)
    if (Path(folder) / 'game_path.py').is_file():
        import game_path
        game_path.install()


# The same for a `python -c` run in the game folder (or an unpacked campaign-files.json) as its working directory.
CAMPAIGN_IMPORT = ("import os,sys;_g=os.path.isfile('game/game_path.py');sys.path.insert(0,'game' if _g else '.');"
                   "_g and __import__('game_path').install();")


def campaign_file(root, name):
    """The campaign module `name` (mod_relic_blocks.py): game/<area>/<name> (0.2.67) or root/<name>."""
    folder = campaign_root(root)
    found = sorted(folder.glob('*/' + name)) if folder != Path(root) else []
    return found[0] if found else folder / name


def art_dir(game):
    """The game's own pictures in its source: assets/img (0.2.67), assets before. The app serves them as assets/..."""
    img = Path(game) / 'assets/img'
    return img if img.is_dir() else Path(game) / 'assets'


def unpack_campaign(dest, files):
    """Write a (patched) campaign-files.json into dest as the app keeps it (/game): game/<area>/*.py, data/ ... Every
    Python file is compiled first, so a broken patch stops here with its file name. A script run there starts with
    CAMPAIGN_IMPORT."""
    dest = Path(dest)
    for name, text in files.items():
        if name.endswith('.py'):
            compile(text, name, 'exec')
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf8')
    return dest

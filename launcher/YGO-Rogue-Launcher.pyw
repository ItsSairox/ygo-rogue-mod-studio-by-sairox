"""YGO-Rogue Launcher without the exe, for PCs where Windows Smart App Control blocks YGO-Rogue-Launcher.exe.

The exe is not signed, so Smart App Control refuses it. This file runs the same launcher with an ordinary Python from
python.org instead, whose files are signed by the Python Software Foundation:

  1. Install Python 3.12 or newer from https://www.python.org/downloads/ (keep "py launcher" ticked).
  2. Put this file where the launcher exe would go and double-click it.

On each start it downloads the launcher's source of the newest Mod Studio release from GitHub into the folder
"YGO-Rogue-Launcher-Dateien" next to this file (offline: the copy from last time), installs Pillow with pip if it is
missing, and starts the launcher as if this file were YGO-Rogue-Launcher.exe: same config file, same game folder.
A .pyw file is not one of the file types Smart App Control blocks; .bat, .cmd and .ps1 files are.
"""
from pathlib import Path
import json, os, subprocess, sys, urllib.request

REPO = os.environ.get('YGO_STUDIO_REPO', 'ItsSairox/ygo-rogue-mod-studio-by-sairox')
HERE = Path(__file__).resolve()
CACHE = HERE.with_name('YGO-Rogue-Launcher-Dateien')
FILES = ['launcher/ygo_launcher.py', 'launcher/game_update.py', 'launcher/card_images.py', 'launcher/news.py',
         'launcher/profiles.py', 'launcher/standard_mods.py', 'launcher/versions.py', 'launcher/channel.py', 'launcher/messages.py',
         'launcher/icon.ico',
         'modloader/update_studio.py']
UA = {'User-Agent': 'YGO-Rogue-Launcher'}
MIN_PYTHON = (3, 11)


def message(text, title='YGO-Rogue Launcher'):
    """An error box, with Tk if it works, else the plain Windows one (pythonw has no console to print to)."""
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(title, text, parent=root)
        root.destroy()
        return
    except Exception:
        pass
    if os.name == 'nt':
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)
    else:
        print(text, file=sys.stderr)


def console_python():
    """python.exe next to pythonw.exe: pip needs a real console interpreter (started without a window)."""
    exe = Path(sys.executable)
    if exe.name.lower() == 'pythonw.exe' and exe.with_name('python.exe').is_file():
        return str(exe.with_name('python.exe'))
    return sys.executable


def _get(url, limit=16 * 1024 * 1024):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read(limit)


def latest_tag():
    return json.loads(_get(f'https://api.github.com/repos/{REPO}/releases/latest'))['tag_name']


def fetch_source(cache=CACHE, get=_get, tag=None):
    """Brings the cached launcher source up to the newest release. Returns the tag in use, or None (no copy at all)."""
    stamp = cache / 'release.txt'
    have = stamp.read_text(encoding='utf8').strip() if stamp.is_file() else None
    try:
        tag = tag or latest_tag()
    except Exception:  # offline or GitHub busy: keep what we have
        return have
    if tag == have and all((cache / f).is_file() for f in FILES):
        return have
    try:
        data = {f: get(f'https://raw.githubusercontent.com/{REPO}/{tag}/{f}') for f in FILES}
    except Exception:
        return have
    for f, content in data.items():
        path = cache / f
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + '.part')
        tmp.write_bytes(content)
        tmp.replace(path)
    stamp.write_text(tag, encoding='utf8')
    return tag


def pillow_problem():
    """None when Pillow loads. Else 'missing' or the error text (Smart App Control blocks unsigned .pyd files)."""
    try:
        from PIL import Image  # noqa: F401  (loads Pillow's native _imaging module)
        return None
    except ModuleNotFoundError:
        return 'missing'
    except Exception as e:
        return str(e) or e.__class__.__name__


def install_pillow():
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    base = [console_python(), '-m', 'pip', 'install', '--disable-pip-version-check', '--upgrade', 'pillow']
    for args in (base, base + ['--user']):
        if subprocess.run(args, capture_output=True, creationflags=flags).returncode == 0:
            break
    import importlib, site
    importlib.invalidate_caches()
    user_site = site.getusersitepackages()
    if os.path.isdir(user_site) and user_site not in sys.path:
        sys.path.append(user_site)


def run_launcher(cache=CACHE):
    """Starts the launcher from the cached source as if this file were the exe next to it."""
    sys.path.insert(0, str(cache / 'launcher'))
    import ygo_launcher as L
    L.APP = HERE
    L.CONFIG = HERE.with_name('YGO-Rogue-Launcher.json')
    L.DEFAULT_INSTALL = HERE.parent / 'YGO-Rogue-Duelist'
    original = L.load_updater

    def load_updater(root):
        # like the exe: its own (newest) update_studio.py first, so an older installed Studio's copy can't refuse
        # a newer Studio
        import importlib.util
        path = cache / 'modloader/update_studio.py'
        if path.is_file():
            spec = importlib.util.spec_from_file_location('update_studio', path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
        return original(root)
    L.load_updater = load_updater
    sys.argv = [str(HERE)] + sys.argv[1:]
    return L.main()


def main():
    if sys.version_info < MIN_PYTHON:
        message(f'Dieser Launcher braucht Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} oder neuer '
                f'(installiert ist {sys.version.split()[0]}).\n\nBitte die neueste Version von python.org installieren.')
        return 1
    try:
        import tkinter  # noqa: F401
    except Exception:
        message('Python wurde ohne "tcl/tk and IDLE" installiert.\n\nBitte den Python-Installer nochmal starten, '
                '"Modify" wählen und "tcl/tk and IDLE" ankreuzen.')
        return 1
    if not fetch_source():
        message('Der Launcher konnte nicht von GitHub geladen werden.\n\nBitte die Internetverbindung prüfen und '
                'nochmal starten.')
        return 1
    problem = pillow_problem()
    if problem == 'missing':
        install_pillow()
        problem = pillow_problem()
    if problem == 'missing':
        message('Pillow (ein Python-Paket für Bilder) konnte nicht installiert werden.\n\nBitte die '
                'Internetverbindung prüfen und nochmal starten.')
        return 1
    if problem and ('dll' in problem.lower() or 'policy' in problem.lower() or 'richtlinie' in problem.lower()):
        message('Windows hat einen Teil von Pillow (ein Python-Paket für Bilder) blockiert, vermutlich Smart App '
                'Control.\n\nDann hilft nur, Smart App Control auszuschalten: Windows-Sicherheit > App- & '
                f'Browsersteuerung > Smart App Control.\n\nFehler: {problem}')
        return 1
    if problem:
        message(f'Pillow (ein Python-Paket für Bilder) lässt sich nicht laden.\n\nFehler: {problem}')
        return 1
    return run_launcher()


if __name__ == '__main__':
    sys.exit(main())

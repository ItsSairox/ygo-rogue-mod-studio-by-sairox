"""Opens the game in a window of its own instead of a browser tab (Andi, 2026-12-17: "dass das spiel nicht im browser
startet sondern in nem eigenen fenster. browser nervt immer weils dann irgendwo bei einem fenster nen tab aufmacht").

The game keeps its saves in the browser (localStorage of http://127.0.0.1:<port>), so the window must come from the
same browser and the same browser profile as before, or the saves would seem gone. Chromium browsers (Edge, Chrome,
Brave, Vivaldi, Chromium) open a page as an app window with --app=URL: no tabs, no address bar, own taskbar entry,
same profile and therefore the same saves. So the window uses the player's default browser when it is one of those.

Other default browsers (Firefox has no app window) keep the old tab, so no save goes missing. YGO_GAME_WINDOW=tab
also keeps the tab, YGO_GAME_WINDOW=edge always uses Edge's window (its saves are Edge's own).
"""
import os, shutil, subprocess, sys, webbrowser
from pathlib import Path

CHROMIUM = ('msedge', 'chrome', 'brave', 'vivaldi', 'chromium')
WINDOW_SIZE = '1600,900'


def _reg(root, key, name=''):
    import winreg
    try:
        with winreg.OpenKey(root, key) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _exe_of(command):
    """The program of a registry open command such as '"C:\\...\\chrome.exe" --single-argument %1'."""
    command = str(command or '').strip()
    if command.startswith('"'):
        return command[1:].split('"', 1)[0]
    return command.split(' ', 1)[0]


def default_browser():
    """Path of the default browser's exe on Windows, or None."""
    if os.name != 'nt':
        return None
    import winreg
    prog = _reg(winreg.HKEY_CURRENT_USER,
                r'Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice', 'ProgId')
    if not prog:
        return None
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        cmd = _reg(root, rf'Software\Classes\{prog}\shell\open\command')
        if cmd:
            return _exe_of(cmd)
    return None


def edge():
    """Edge comes with every Windows 10 and 11."""
    if os.name != 'nt':
        return None
    for base in (os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles'), os.environ.get('LOCALAPPDATA')):
        if base:
            p = Path(base) / 'Microsoft/Edge/Application/msedge.exe'
            if p.is_file():
                return str(p)
    return shutil.which('msedge')


def is_chromium(exe):
    return bool(exe) and Path(exe).stem.lower() in CHROMIUM


def window_browser(mode=None, default=None):
    """The browser exe for an app window, or None for a tab."""
    mode = (mode if mode is not None else os.environ.get('YGO_GAME_WINDOW', '')).strip().lower()
    if mode == 'tab':
        return None
    if mode == 'edge':
        return edge()
    exe = default if default is not None else default_browser()
    return exe if is_chromium(exe) and Path(exe).is_file() else None


def window_args(exe, url):
    return [exe, f'--app={url}', f'--window-size={WINDOW_SIZE}']


def open_game(url, out=print, mode=None):
    """Opens url as an app window if it can, else as a tab. True when something opened."""
    exe = window_browser(mode)
    if exe:
        try:
            flags = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
            subprocess.Popen(window_args(exe, url), close_fds=True, creationflags=flags,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            out(f'Game window opened ({Path(exe).stem}).')
            return True
        except OSError as e:
            out(f'Could not open the game window ({e}); opening a browser tab instead.')
    elif os.name == 'nt' and (os.environ.get('YGO_GAME_WINDOW', '').strip().lower() != 'tab'):
        out('Your default browser has no app window (Edge, Chrome, Brave and Vivaldi have one), so the game opens as a '
            'tab there, where your saves are.')
    return webbrowser.open(url)


if __name__ == '__main__':
    print('Default browser:', default_browser(), '| window browser:', window_browser())
    if len(sys.argv) > 1:
        open_game(sys.argv[1])

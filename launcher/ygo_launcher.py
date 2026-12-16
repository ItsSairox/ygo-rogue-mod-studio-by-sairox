"""YGO-Rogue Launcher: one program that keeps the Mod Studio up to date, starts the modded game and opens the Studio.

Built into YGO-Rogue-Launcher.exe with PyInstaller (see launcher/build_exe.py). The exe contains Python, Tkinter and
Pillow, so players install nothing. Put the exe into the game folder (next to VERSION).

The Studio scripts in modloader/ stay ordinary files that the updater replaces. To run them, the exe also behaves like
a minimal Python interpreter: `YGO-Rogue-Launcher.exe [-B] [-I] script.py args` and `... -c "code"`. The Studio's own
`subprocess.run([sys.executable, ...])` calls therefore keep working inside the exe.
"""
from pathlib import Path
import os, queue, runpy, subprocess, sys, threading, time

LAUNCHER_VERSION = '1.2.0'
FROZEN = getattr(sys, 'frozen', False)
APP = Path(sys.executable if FROZEN else __file__).resolve()


# ---- Python-interpreter mode (must run before anything else) --------------------------------------------------------
def attach_std_streams():
    """A windowed PyInstaller exe starts with sys.stdout/stderr = None. When the launcher runs a Studio script it
    passes pipes as the standard handles; connect Python's streams to them so print() output reaches the log."""
    if os.name != 'nt' or sys.stdout is not None:
        return
    import ctypes, msvcrt
    kernel = ctypes.windll.kernel32
    kernel.GetStdHandle.restype = ctypes.c_void_p
    for handle_id, attr, mode in ((-10, 'stdin', 'r'), (-11, 'stdout', 'w'), (-12, 'stderr', 'w')):
        stream = None
        handle = kernel.GetStdHandle(handle_id)
        if handle not in (None, 0, ctypes.c_void_p(-1).value):
            try:
                stream = open(msvcrt.open_osfhandle(handle, 0), mode, encoding='utf8', errors='replace',
                              buffering=1 if mode == 'w' else -1)
            except OSError:
                stream = None
        setattr(sys, attr, stream or open(os.devnull, mode))


def interpreter_mode(argv):
    """Handles `exe [-B|-I|-u ...] (-c code | script.py) args`. Returns an exit code, or None for the GUI."""
    args = list(argv[1:])
    while args and args[0] in ('-B', '-I', '-u', '-E', '-s', '-3'):
        args.pop(0)
    if not args:
        return None
    if args[0] == '-c' or args[0].lower().endswith('.py'):
        attach_std_streams()
    if args[0] == '-c' and len(args) >= 2:
        sys.argv = ['-c'] + args[2:]
        sys.path.insert(0, os.getcwd())
        exec(compile(args[1], '<string>', 'exec'), {'__name__': '__main__'})
        return 0
    if args[0].lower().endswith('.py'):
        script = Path(args[0]).resolve()
        sys.argv = [str(script)] + args[1:]
        sys.path.insert(0, str(script.parent))
        runpy.run_path(str(script), run_name='__main__')
        return 0
    return None


CONFIG = APP.with_name('YGO-Rogue-Launcher.json')
DEFAULT_INSTALL = APP.parent / 'YGO-Rogue-Duelist'


def remembered_root():
    try:
        import json
        path = Path(json.loads(CONFIG.read_text(encoding='utf8'))['game_root'])
        return path if (path / 'VERSION').is_file() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def remember_root(root):
    import json
    try:
        CONFIG.write_text(json.dumps({'game_root': str(root)}, indent=1), encoding='utf8')
    except OSError:
        pass


def game_root():
    """The game folder (the folder with VERSION): --game-root, the folder the launcher installed the game into, next to
    the exe, one level up, or YGO-Rogue-Duelist/ next to the exe. None: no game yet (the launcher offers to install it)."""
    if '--game-root' in sys.argv:
        return Path(sys.argv[sys.argv.index('--game-root') + 1]).resolve()
    remembered = remembered_root()
    if remembered:
        return remembered
    for base in (APP.parent, APP.parent.parent, DEFAULT_INSTALL):
        if (base / 'VERSION').is_file():
            return base
    return None


def stop_tree(proc):
    """Stops a process and its children. The one-file exe starts a second process that runs the Python code (and holds
    the game's port 4187); terminate() alone stopped only the first, so the next Play found the port taken."""
    if proc is None or proc.poll() is not None:
        return
    if os.name == 'nt':
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        proc.terminate()
    try:
        proc.wait(15)
    except subprocess.TimeoutExpired:
        proc.kill()


def python_cmd():
    """How to start a Studio script: the exe itself when frozen, else this Python."""
    return [sys.executable] if FROZEN else [sys.executable, '-B']


def load_updater(root):
    """update_studio.py from the installed Studio, else the copy bundled in the exe (first install)."""
    import importlib.util
    for path in (root / 'modloader/update_studio.py', Path(getattr(sys, '_MEIPASS', APP.parent)) / 'update_studio.py',
                 APP.parent.parent / 'modloader/update_studio.py'):
        if path.is_file():
            spec = importlib.util.spec_from_file_location('update_studio', path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise RuntimeError('update_studio.py not found')


# ---- Launcher self-update -------------------------------------------------------------------------------------------
def cleanup_old_exe():
    old = APP.with_suffix('.old.exe')
    if FROZEN and old.exists():
        try:
            old.unlink()
        except OSError:
            pass


def self_update(up, compat, asset_url, log):
    """compat.json may carry {"launcher": {"version", "asset", "sha256"}}. Windows can rename a running exe, so the
    new exe takes its place and the old one is deleted at the next start. Returns True when a restart is needed."""
    entry = compat.get('launcher')
    if not FROZEN or not isinstance(entry, dict):
        return False
    if up.version_key(entry.get('version', '0')) <= up.version_key(LAUNCHER_VERSION):
        return False
    log(f'Launcher update {LAUNCHER_VERSION} -> {entry["version"]} ...')
    data = up._get(asset_url(entry))
    import hashlib
    if hashlib.sha256(data).hexdigest().lower() != entry['sha256'].lower():
        raise up.UpdateError('Launcher download has the wrong checksum; kept the current launcher.')
    new = APP.with_suffix('.new.exe')
    new.write_bytes(data)
    os.replace(APP, APP.with_suffix('.old.exe'))
    os.replace(new, APP)
    log('Launcher updated. Please restart it.')
    return True


# ---- GUI -------------------------------------------------------------------------------------------------------------
class LauncherApp:
    def __init__(self, root_dir):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.root_dir = root_dir
        self.game_proc = None
        self.base_server = None
        self.maker_proc = self.maker_url = None
        self.modded = True  # False: no Mod Studio for this game version, Play starts the base game
        self.events = queue.Queue()
        self.win = tk.Tk()
        self.win.title(f'YGO-Rogue Launcher {LAUNCHER_VERSION}')
        if FROZEN and sys.platform == 'win32':
            try:  # Tk reads the icon embedded in the exe, so the title bar matches the taskbar and Explorer
                self.win.iconbitmap(default=sys.executable)
            except tk.TclError:
                pass
        self.win.minsize(520, 360)
        self.win.geometry('720x480')
        self.win.columnconfigure(0, weight=1)
        self.win.rowconfigure(2, weight=1)
        style = ttk.Style(self.win)
        style.configure('Big.TButton', font=('Segoe UI', 12, 'bold'), padding=10)

        head = ttk.Frame(self.win, padding=(14, 12, 14, 4))
        head.grid(row=0, column=0, sticky='ew')
        head.columnconfigure(0, weight=1)
        ttk.Label(head, text='Yu-Gi-Oh! Rogue Duelist', font=('Segoe UI', 16, 'bold')).grid(row=0, column=0, sticky='w')
        self.status = tk.StringVar(value='Checking for updates ...')
        ttk.Label(head, textvariable=self.status).grid(row=1, column=0, sticky='w')

        bar = ttk.Frame(self.win, padding=(14, 6))
        bar.grid(row=1, column=0, sticky='ew')
        self.buttons = {}
        for col, (key, text, cmd) in enumerate([('play', 'Play', self.play), ('maker', 'Mod Maker', self.maker),
                                                ('studio', 'Old editor', self.studio), ('mods', 'Mods folder', self.open_mods),
                                                ('update', 'Check updates', self.check_updates)]):
            bar.columnconfigure(col, weight=1, uniform='b')
            b = ttk.Button(bar, text=text, command=cmd, style='Big.TButton' if key == 'play' else 'TButton')
            b.grid(row=0, column=col, sticky='ew', padx=4)
            self.buttons[key] = b

        logf = ttk.Frame(self.win, padding=(14, 4, 14, 12))
        logf.grid(row=2, column=0, sticky='nsew')
        logf.columnconfigure(0, weight=1)
        logf.rowconfigure(0, weight=1)
        self.text = tk.Text(logf, height=10, wrap='word', state='disabled', font=('Consolas', 9))
        self.text.grid(row=0, column=0, sticky='nsew')
        scroll = ttk.Scrollbar(logf, command=self.text.yview)
        scroll.grid(row=0, column=1, sticky='ns')
        self.text['yscrollcommand'] = scroll.set

        self.win.protocol('WM_DELETE_WINDOW', self.close)
        self.win.after(100, self.pump)
        if self.root_dir is None:
            self.events.put(('status', 'No game found - click "Install game" to download it.'))
            self.buttons['play']['text'] = 'Install game'
            for key in ('maker', 'studio', 'update'):
                self.buttons[key]['state'] = 'disabled'
            self.win.after(300, self.offer_install)
        else:
            self.check_updates()

    # ---- First start without a game: download and install it (Andi, 2026-12-16: the exe alone must be enough) ----
    def offer_install(self):
        import tkinter.messagebox as mb
        from tkinter import filedialog
        self.log('No game found next to the launcher.')
        if mb.askyesno('Install Yu-Gi-Oh! Rogue Duelist',
                       'No game was found next to the launcher.\n\nDownload the newest version of the game (about '
                       f'1.2 GB) and install it into\n\n{DEFAULT_INSTALL}\n\nChoose "No" to pick another folder.',
                       parent=self.win):
            target = DEFAULT_INSTALL
        else:
            chosen = filedialog.askdirectory(parent=self.win, title='Folder for the game (an empty folder)')
            if not chosen:
                self.log('Not installed. Click "Install game" when you are ready.')
                return
            target = Path(chosen)
        self.install_game(target)

    def install_game(self, target):
        def work():
            import game_update as gu
            target.mkdir(parents=True, exist_ok=True)
            version = gu.latest_game()
            self.log(f'Installing game {version} into {target} ...')
            last = [0]

            def progress(done):
                mb = done // (1024 * 1024)
                if mb >= last[0] + 10:
                    last[0] = mb
                    self.events.put(('status', f'Downloading game {version}: {mb} MB ...'))
            gu.update_game(target, version, out=self.log, progress=progress)
            gu.prepare_build(target, out=self.log)
            remember_root(target)
            self.root_dir = target
            self.events.put(('installed', None))
        self.background(work)

    # thread-safe logging: worker threads put, the Tk thread prints
    def log(self, line):
        self.events.put(('log', str(line)))

    def pump(self):
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == 'log':
                self.text['state'] = 'normal'
                self.text.insert('end', value.rstrip() + '\n')
                self.text.see('end')
                self.text['state'] = 'disabled'
            elif kind == 'status':
                self.status.set(value)
            elif kind == 'busy':
                for key in ('play', 'maker', 'studio', 'update'):
                    self.buttons[key]['state'] = 'disabled' if value else 'normal'
                if not value and not self.modded:
                    self.buttons['studio']['state'] = self.buttons['maker']['state'] = 'disabled'
            elif kind == 'playing':
                self.buttons['play']['text'] = 'Stop game' if value else ('Play' if self.modded else 'Play (base game)')
            elif kind == 'mode':
                self.modded = value
                if not (self.game_proc or self.base_server):
                    self.buttons['play']['text'] = 'Play' if value else 'Play (base game)'
                self.buttons['studio']['state'] = self.buttons['maker']['state'] = 'normal' if value else 'disabled'
            elif kind == 'installed':
                self.buttons['play']['text'] = 'Play'
                self.check_updates()
            elif kind == 'ask':
                import tkinter.messagebox as mb
                title, text, holder, done = value
                holder.append(mb.askyesno(title, text, icon='warning', default='no', parent=self.win))
                done.set()
        self.win.after(100, self.pump)

    def background(self, fn):
        def run():
            self.events.put(('busy', True))
            try:
                fn()
            except Exception as e:  # shown to the player, never a crash
                self.log(f'Error: {e}')
                self.events.put(('status', 'Something went wrong; see the log below.'))
            finally:
                self.events.put(('busy', False))
        threading.Thread(target=run, daemon=True).start()

    def ask(self, title, text):
        """Yes/No dialog from a worker thread (shown by the Tk thread)."""
        holder, done = [], threading.Event()
        self.events.put(('ask', (title, text, holder, done)))
        done.wait()
        return bool(holder and holder[0])

    def update_game(self, version):
        import game_update as gu
        last = [0]

        def progress(done):
            mb = done // (1024 * 1024)
            if mb >= last[0] + 10:
                last[0] = mb
                self.events.put(('status', f'Downloading game {version}: {mb} MB ...'))
        gu.update_game(self.root_dir, version, out=self.log, progress=progress)

    def game_updates(self, up, compat, game):
        """Andi, 2026-12-16: a new game version with a matching Mod Studio is installed automatically. A new game
        version without one is only installed after the player confirms it, and the game then runs as the base game."""
        import game_update as gu
        try:
            latest = gu.latest_game()
        except gu.GameUpdateError as e:
            self.log(str(e))
            return game
        if gu.version_key(latest) <= gu.version_key(game):
            self.log(f'Game {game} is the newest version.')
            return game
        if latest in compat.get('games', {}):
            self.log(f'New game version {latest} - a matching Mod Studio exists, updating the game and the Studio ...')
            self.update_game(latest)
            return latest
        self.log(f'New game version {latest} is out, but there is no Mod Studio for it yet.')
        if not self.ask('New game version without Mod Studio',
                        f'Game version {latest} is available, but there is no matching Mod Studio (mod loader) '
                        f'for it yet.\n\nIf you update now, the game will only start in BASE GAME MODE: '
                        f'no mods and no Mod Studio until a matching version is released. The launcher then '
                        f'installs it automatically.\n\nIf you keep {game}, you can keep playing with mods.\n\n'
                        f'Update the game to {latest} now?'):
            self.log(f'Kept game {game}. Click "Check updates" later to update.')
            return game
        self.update_game(latest)
        return latest

    def show_mode(self, game):
        import game_update as gu
        modded = gu.studio_supports(self.root_dir, game)
        self.events.put(('mode', modded))
        if modded:
            self.events.put(('status', f'Game {game} - Mod Studio {load_updater(self.root_dir).installed_studio(self.root_dir)}'))
        else:
            self.log(f'BASE GAME MODE: there is no Mod Studio for game {game} yet. Play starts the game without mods.')
            self.events.put(('status', f'Game {game} - BASE GAME MODE (no mods): no Mod Studio for this version yet'))

    def check_updates(self):
        if self.root_dir is None:
            self.offer_install()
            return

        def work():
            up = load_updater(self.root_dir)
            game = up.game_version(self.root_dir)
            compat_url, asset_url = up.source_urls(os.environ.get('YGO_STUDIO_REPO', up.DEFAULT_REPO),
                                                   os.environ.get('YGO_STUDIO_SOURCE'))
            try:
                import json
                compat = json.loads(up._get(compat_url, 1024 * 1024))
            except up.UpdateError as e:
                self.log(str(e))
                self.show_mode(game)
                self.log('Offline: no update check.')
                return
            if self_update(up, compat, asset_url, self.log):
                self.events.put(('status', 'Launcher updated - please restart it.'))
                return
            game = self.game_updates(up, compat, game)
            up = load_updater(self.root_dir)
            try:
                up.run(self.root_dir, source=os.environ.get('YGO_STUDIO_SOURCE'),
                       repo=os.environ.get('YGO_STUDIO_REPO', up.DEFAULT_REPO), out=self.log)
            except up.UpdateError as e:
                self.log(str(e))
            self.show_mode(game)
        self.background(work)

    def spawn(self, script, *args):
        path = self.root_dir / 'modloader' / script
        if not path.is_file():
            self.log(f'{path} is missing. Click "Check updates" to install the Mod Studio.')
            return None
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        proc = subprocess.Popen(python_cmd() + [str(path), *args], cwd=self.root_dir, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding='utf8', errors='replace',
                                creationflags=flags)
        threading.Thread(target=self.follow, args=(proc, script), daemon=True).start()
        return proc

    def follow(self, proc, name):
        for line in proc.stdout:
            if proc is self.maker_proc and 'Mod Maker running at ' in line:
                self.maker_url = line.split('Mod Maker running at ', 1)[1].strip()
                line = 'Mod Maker is open in your browser. It keeps running until you close the launcher.'
            self.log(line)
        code = proc.wait()
        self.log(f'[{name} ended with code {code}]')
        if proc is self.game_proc:
            self.game_proc = None
            self.events.put(('playing', False))

    def play(self):
        if self.root_dir is None:
            self.offer_install()
            return
        if self.game_proc and self.game_proc.poll() is None:
            stop_tree(self.game_proc)
            return
        if self.base_server:
            self.base_server.shutdown()
            self.base_server.server_close()
            self.base_server = None
            self.log('Base game stopped.')
            self.events.put(('playing', False))
            return
        if not self.modded:
            self.play_base_game()
            return

        def work():
            import game_update as gu
            gu.prepare_build(self.root_dir, out=self.log)  # a ZIP download of the game lacks the EDOPro submodules
            self.log('Starting the modded game ...')
            self.game_proc = self.spawn('launcher.py', '--build')
            if self.game_proc:
                self.events.put(('playing', True))
        self.background(work)

    def play_base_game(self):
        def work():
            import game_update as gu, webbrowser
            if gu.build_missing(self.root_dir):
                gu.build_game(self.root_dir, python_cmd(), out=self.log)
            self.base_server, url = gu.serve_base_game(self.root_dir)
            self.log(f'Base game (no mods) running at {url}')
            self.events.put(('playing', True))
            webbrowser.open(url)
        self.background(work)

    def studio(self):
        self.log('Opening the Mod Studio ...')
        self.spawn('editor.py')

    def maker(self):
        import webbrowser
        if self.maker_proc and self.maker_proc.poll() is None:
            if self.maker_url:
                webbrowser.open(self.maker_url)
            return
        self.log('Opening the Mod Maker ...')
        self.maker_url = None
        self.maker_proc = self.spawn('maker/server.py')

    def open_mods(self):
        folder = self.root_dir / 'mods'
        folder.mkdir(exist_ok=True)
        if os.name == 'nt':
            os.startfile(folder)
        else:
            subprocess.Popen(['xdg-open', str(folder)])

    def close(self):
        if self.game_proc and self.game_proc.poll() is None:
            stop_tree(self.game_proc)
        if self.maker_proc and self.maker_proc.poll() is None:
            self.maker_proc.kill()
        if self.base_server:
            self.base_server.shutdown()
        self.win.destroy()

    def run(self):
        self.win.mainloop()


def main():
    code = interpreter_mode(sys.argv)
    if code is not None:
        return code
    if '--setup' in sys.argv:
        return setup_cli(sys.argv)
    cleanup_old_exe()
    LauncherApp(game_root()).run()
    return 0


def setup_cli(argv):
    """`YGO-Rogue-Launcher.exe --setup DIR [--game-version X]`: what the window does on a first start, without a window
    (the Windows end-to-end test uses it): install or update the game in DIR, fill in its submodules, install the
    matching Mod Studio (YGO_STUDIO_SOURCE: a local folder with compat.json and the ZIP) and build the game files."""
    attach_std_streams()
    import game_update as gu
    target = Path(argv[argv.index('--setup') + 1]).resolve()
    target.mkdir(parents=True, exist_ok=True)
    version = argv[argv.index('--game-version') + 1] if '--game-version' in argv else gu.latest_game()
    have = gu.installed_game(target) if (target / 'VERSION').is_file() else None
    if have != version:
        gu.update_game(target, version)
    gu.prepare_build(target)
    up = load_updater(target)
    try:
        up.run(target, source=os.environ.get('YGO_STUDIO_SOURCE'), repo=os.environ.get('YGO_STUDIO_REPO', up.DEFAULT_REPO))
    except up.UpdateError as e:
        print(e)
    if not gu.studio_supports(target, version):
        print(f'No Mod Studio for game {version}: base game only.')
        gu.build_game(target, python_cmd())
        return 0
    proc = subprocess.run(python_cmd() + [str(target / 'modloader/launcher.py'), '--build', '--check'], cwd=target)
    return proc.returncode


if __name__ == '__main__':
    sys.exit(main())

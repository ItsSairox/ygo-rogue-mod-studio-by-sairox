"""YGO-Rogue Launcher: one program that keeps the Mod Studio up to date, starts the modded game and opens the Studio.

Built into YGO-Rogue-Launcher.exe with PyInstaller (see launcher/build_exe.py). The exe contains Python, Tkinter and
Pillow, so players install nothing. Put the exe into the game folder (next to VERSION).

The Studio scripts in modloader/ stay ordinary files that the updater replaces. To run them, the exe also behaves like
a minimal Python interpreter: `YGO-Rogue-Launcher.exe [-B] [-I] script.py args` and `... -c "code"`. The Studio's own
`subprocess.run([sys.executable, ...])` calls therefore keep working inside the exe.
"""
from pathlib import Path
import os, queue, runpy, subprocess, sys, threading, time

LAUNCHER_VERSION = '1.0.1'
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


def game_root():
    """The folder with VERSION: next to the exe, or one level up (exe in a launcher/ subfolder), or --game-root."""
    if '--game-root' in sys.argv:
        return Path(sys.argv[sys.argv.index('--game-root') + 1]).resolve()
    for base in (APP.parent, APP.parent.parent):
        if (base / 'VERSION').is_file():
            return base
    return APP.parent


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
        for col, (key, text, cmd) in enumerate([('play', 'Play', self.play), ('studio', 'Mod Studio', self.studio),
                                                ('mods', 'Mods folder', self.open_mods),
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
        self.check_updates()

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
                for key in ('play', 'studio', 'update'):
                    self.buttons[key]['state'] = 'disabled' if value else 'normal'
            elif kind == 'playing':
                self.buttons['play']['text'] = 'Stop game' if value else 'Play'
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

    def check_updates(self):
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
                self.events.put(('status', f'Game {game} - offline, using the installed Mod Studio '
                                           f'{up.installed_studio(self.root_dir) or "(none)"}'))
                return
            if self_update(up, compat, asset_url, self.log):
                self.events.put(('status', 'Launcher updated - please restart it.'))
                return
            try:
                up.run(self.root_dir, source=os.environ.get('YGO_STUDIO_SOURCE'),
                       repo=os.environ.get('YGO_STUDIO_REPO', up.DEFAULT_REPO), out=self.log)
            except up.UpdateError as e:
                self.log(str(e))
            have = up.installed_studio(self.root_dir)
            self.events.put(('status', f'Game {game} - Mod Studio {have or "not installed"}'))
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
            self.log(line)
        code = proc.wait()
        self.log(f'[{name} ended with code {code}]')
        if proc is self.game_proc:
            self.game_proc = None
            self.events.put(('playing', False))

    def play(self):
        if self.game_proc and self.game_proc.poll() is None:
            self.game_proc.terminate()
            return
        self.log('Starting the modded game ...')
        self.game_proc = self.spawn('launcher.py', '--build')
        if self.game_proc:
            self.events.put(('playing', True))

    def studio(self):
        self.log('Opening the Mod Studio ...')
        self.spawn('editor.py')

    def open_mods(self):
        folder = self.root_dir / 'mods'
        folder.mkdir(exist_ok=True)
        if os.name == 'nt':
            os.startfile(folder)
        else:
            subprocess.Popen(['xdg-open', str(folder)])

    def close(self):
        if self.game_proc and self.game_proc.poll() is None:
            self.game_proc.terminate()
        self.win.destroy()

    def run(self):
        self.win.mainloop()


def main():
    code = interpreter_mode(sys.argv)
    if code is not None:
        return code
    cleanup_old_exe()
    root = game_root()
    if not (root / 'VERSION').is_file():
        import tkinter.messagebox as mb
        mb.showerror('YGO-Rogue Launcher', f'Put the launcher into the game folder (the folder with VERSION).\n\nNow in: {root}')
        return 1
    LauncherApp(root).run()
    return 0


if __name__ == '__main__':
    sys.exit(main())

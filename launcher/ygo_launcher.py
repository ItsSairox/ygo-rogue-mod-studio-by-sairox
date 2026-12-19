"""YGO-Rogue Launcher: one program that keeps the Mod Studio up to date, starts the modded game and opens the Studio.

Built into YGO-Rogue-Launcher.exe with PyInstaller (see launcher/build_exe.py). The exe contains Python, Tkinter and
Pillow, so players install nothing. Put the exe into the game folder (next to VERSION).

The Studio scripts in modloader/ stay ordinary files that the updater replaces. To run them, the exe also behaves like
a minimal Python interpreter: `YGO-Rogue-Launcher.exe [-B] [-I] script.py args` and `... -c "code"`. The Studio's own
`subprocess.run([sys.executable, ...])` calls therefore keep working inside the exe.
"""
from pathlib import Path
import os, queue, re, runpy, subprocess, sys, threading, time

LAUNCHER_VERSION = '1.5.1'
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
        return run_like_python(lambda: exec(compile(args[1], '<string>', 'exec'), {'__name__': '__main__'}))
    if args[0].lower().endswith('.py'):
        script = Path(args[0]).resolve()
        sys.argv = [str(script)] + args[1:]
        sys.path.insert(0, str(script.parent))
        return run_like_python(lambda: runpy.run_path(str(script), run_name='__main__'))
    return None


def run_like_python(run):
    """Runs a Studio script the way python.exe would: an error prints its traceback to stderr (the launcher's log) and
    gives exit code 1. A windowed exe would show it in an "Unhandled exception in script" window instead, which hides
    the real cause behind the caller's error (Andi, 2026-12-18: the game build failed and only the outer launcher.py
    traceback showed up)."""
    try:
        run()
    except SystemExit:
        raise
    except BaseException:
        import traceback
        traceback.print_exc()
        sys.stderr.flush()
        return 1
    return 0


CONFIG = APP.with_name('YGO-Rogue-Launcher.json')
DISCORD_URL = 'https://discord.gg/QD36Q3VG7F'   # the game's own Discord button (android/web/mobile.js renderTitle)
DEFAULT_INSTALL = APP.parent / 'YGO-Rogue-Duelist'


def remembered_root():
    try:
        import json
        path = Path(json.loads(CONFIG.read_text(encoding='utf8'))['game_root'])
        return path if (path / 'VERSION').is_file() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def remember_root(root):
    import profiles
    profiles.write_config(CONFIG, game_root=str(root))  # keeps the profiles


def alpha_on():
    """The "Alpha versions" switch (channel.py): one for the whole launcher, since every profile on "Newest" plays the
    same game folder and so the same Mod Studio."""
    import profiles
    return bool(profiles.read_config(CONFIG).get('alpha'))


def channel_compat(up, alpha, out=print):
    """(compat.json, label) of the player's release channel. A local source (YGO_STUDIO_SOURCE) is read as before."""
    import json
    repo, source = os.environ.get('YGO_STUDIO_REPO', up.DEFAULT_REPO), os.environ.get('YGO_STUDIO_SOURCE')
    if source:
        compat_url, _ = up.source_urls(repo, source)
        return json.loads(up._get(compat_url, 1024 * 1024)), 'local'
    import channel
    return channel.fetch_compat(repo, alpha, up._get, out=out)


def run_updater(up, root, compat, out=print):
    """The Studio updater with the channel's compat.json; an older updater without that argument reads its own."""
    import inspect
    kw = {'compat': compat} if compat and 'compat' in inspect.signature(up.run).parameters else {}
    return up.run(root, source=os.environ.get('YGO_STUDIO_SOURCE'), repo=os.environ.get('YGO_STUDIO_REPO', up.DEFAULT_REPO),
                  out=out, **kw)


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


def open_game_window(root, url, out=print):
    """The game in a window of its own (modloader/app_window.py of the game folder), else a browser tab."""
    path = Path(root) / 'modloader/app_window.py'
    try:
        if path.is_file():
            return runpy.run_path(str(path))['open_game'](url, out=out)
    except Exception as e:  # an old Studio without it, or a broken file: the tab as before
        out(f'Game window: {e}')
    import webbrowser
    return webbrowser.open(url)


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
    """The exe's own update_studio.py first, else the installed Studio's (running from source). The exe updates itself
    to the newest release first, so its copy knows the newest Studio's files; an older installed Studio's copy may not
    (Andi 2026-12-16: Studio 0.6.0's updater refused 0.7.0 for "Start-Mod-Maker.bat")."""
    import importlib.util
    bundled = Path(getattr(sys, '_MEIPASS', '')) / 'update_studio.py' if FROZEN else None
    for path in (bundled, root / 'modloader/update_studio.py', APP.parent.parent / 'modloader/update_studio.py'):
        if path is None:
            continue
        if path.is_file():
            spec = importlib.util.spec_from_file_location('update_studio', path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise RuntimeError('update_studio.py not found')


# ---- Launcher self-update -------------------------------------------------------------------------------------------
def old_exes(app=None):
    """Leftovers of a self-update next to the launcher: "<name>.old.exe" (the replaced launcher) and "<name>.new.exe"
    (a download that never took its place), also of a copy saved under another name ("YGO-Rogue-Launcher (1).exe")."""
    app = Path(app or APP)
    return sorted(p for p in app.parent.glob('*.exe')
                  if p != app and (p.name.lower().endswith('.old.exe') or p.name.lower().endswith('.new.exe')))


def cleanup_old_exe(app=None, tries=40, wait=0.5):
    """Deletes the replaced launcher. Right after a self-update the old process may still be closing and Windows keeps
    its exe locked, so this keeps trying for about 20 seconds in the background (Andi 2026-12-16: old launchers were
    only renamed, never removed). Returns the thread, or None when there is nothing to do."""
    if not (FROZEN or app):
        return None
    leftovers = old_exes(app)
    if not leftovers:
        return None

    def work():
        left = list(leftovers)
        for _ in range(tries):
            for path in list(left):
                try:
                    path.unlink()
                    left.remove(path)
                except FileNotFoundError:
                    left.remove(path)
                except OSError:
                    pass
            if not left:
                return
            time.sleep(wait)
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    return thread


def restart_launcher():
    """Starts the updated launcher as a fresh process (PyInstaller: its own temp folder, not this one's)."""
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1')
    for key in ('_MEIPASS2', '_PYI_APPLICATION_HOME_DIR', '_PYI_ARCHIVE_FILE', '_PYI_PARENT_PROCESS_LEVEL'):
        env.pop(key, None)
    flags = 0
    if os.name == 'nt':
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(APP)], cwd=str(APP.parent), env=env, close_fds=True, creationflags=flags)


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
    old = APP.with_suffix('.old.exe')
    try:
        old.unlink()
    except OSError:
        pass
    os.replace(APP, old)
    os.replace(new, APP)
    log('Launcher updated. Restarting ...')
    return True


# ---- Standard mods and card pictures (Andi, 2026-12-16) ---------------------------------------------------------------
def install_extras(root, up, compat, game, out=print, progress=None):
    """After the Studio: the standard mods of this game version, then the pictures of official cards the mods use.
    progress(fraction 0..1, text)."""
    import card_images, standard_mods
    _, asset_url = up.source_urls(os.environ.get('YGO_STUDIO_REPO', up.DEFAULT_REPO), os.environ.get('YGO_STUDIO_SOURCE'))

    def mods_progress(i, n, m):
        if progress:
            progress(0.5 * (i / n if n else 1), f'Standard mods: {m.get("name") or m["id"]}' if m else 'Standard mods ready')
    try:
        standard_mods.sync(root, compat, game, asset_url, up._get, out=out, progress=mods_progress)
    except up.UpdateError as e:
        out(str(e))

    def image_progress(done, total):
        if progress:
            progress(0.5 + 0.5 * done / total, f'Card pictures {done}/{total}')
    card_images.fetch(root, out=out, progress=image_progress)
    if progress:
        progress(1.0, 'Ready')


# ---- GUI -------------------------------------------------------------------------------------------------------------
BANNER_HEIGHT = 130
BG, PANEL, CARD, TEXT, MUTED, GOLD, ACCENT = '#14161c', '#1b1e27', '#222634', '#e8e2d0', '#9aa0b4', '#f0c96b', '#c0392b'


class LauncherApp:
    """Left: logo, status, overall progress, Play and the other buttons. Right: the patch notes (news/news.json with
    pictures and animations), or the log."""

    def __init__(self, root_dir):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.root_dir = root_dir
        self.game_proc = None
        self.base_server = None
        self.maker_proc = self.maker_url = self.maker_root = None
        self.modded = True  # False: no Mod Studio for this game version, Play starts the base game
        self.busy = self.playing = False
        self.events = queue.Queue()
        self.images = []      # Tk keeps no reference of its own
        self.news_seq, self.news_lock = 0, threading.Lock()   # only the newest patch notes request is shown
        self.animations = []
        self.win = tk.Tk()
        self.win.title(f'YGO-Rogue Launcher {LAUNCHER_VERSION}')
        if FROZEN and sys.platform == 'win32':
            try:  # Tk reads the icon embedded in the exe, so the title bar matches the taskbar and Explorer
                self.win.iconbitmap(default=sys.executable)
            except tk.TclError:
                pass
        self.win.minsize(860, 520)
        self.win.geometry('1040x640')
        self.win.configure(bg=BG)
        self.win.columnconfigure(1, weight=1)
        self.win.rowconfigure(0, weight=1)
        style = ttk.Style(self.win)
        try:
            style.theme_use('clam')
        except tk.TclError:
            pass
        style.configure('.', background=PANEL, foreground=TEXT, font=('Segoe UI', 10))
        style.configure('TButton', background=CARD, foreground=TEXT, borderwidth=0, padding=(10, 7))
        style.map('TButton', background=[('disabled', '#191b22'), ('active', '#2c3144')], foreground=[('disabled', '#5b6070')])
        style.configure('Play.TButton', background=ACCENT, foreground='white', font=('Segoe UI', 15, 'bold'), padding=(10, 14))
        style.map('Play.TButton', background=[('disabled', '#4a2a28'), ('active', '#d9473a')])
        style.configure('Gold.Horizontal.TProgressbar', troughcolor=CARD, background=GOLD, bordercolor=CARD,
                        lightcolor=GOLD, darkcolor=GOLD, thickness=10)
        style.configure('TCombobox', fieldbackground=CARD, background=CARD, foreground=TEXT, arrowcolor=TEXT)
        style.map('TCombobox', fieldbackground=[('readonly', CARD)], foreground=[('readonly', TEXT)],
                  selectbackground=[('readonly', CARD)], selectforeground=[('readonly', TEXT)])
        style.configure('TEntry', fieldbackground=CARD, foreground=TEXT, insertcolor=TEXT)
        self.win.option_add('*TCombobox*Listbox.background', CARD)
        self.win.option_add('*TCombobox*Listbox.foreground', TEXT)
        style.configure('Vertical.TScrollbar', background=CARD, troughcolor=BG, bordercolor=BG, arrowcolor=MUTED,
                        lightcolor=CARD, darkcolor=CARD, gripcount=0)
        style.map('Vertical.TScrollbar', background=[('active', '#2c3144')])

        left = tk.Frame(self.win, bg=PANEL, width=310)
        left.grid(row=0, column=0, sticky='ns')
        left.grid_propagate(False)
        left.columnconfigure(0, weight=1)
        self.logo = tk.Label(left, bg=PANEL)
        self.logo.grid(row=0, column=0, padx=20, pady=(22, 6))
        tk.Label(left, text='Yu-Gi-Oh! Rogue Duelist', bg=PANEL, fg=GOLD, font=('Segoe UI', 15, 'bold')).grid(row=1, column=0, padx=20, sticky='w')
        tk.Label(left, text=f'Modded launcher {LAUNCHER_VERSION}', bg=PANEL, fg=MUTED, font=('Segoe UI', 9)).grid(row=2, column=0, padx=20, sticky='w')
        self.status = tk.StringVar(value='Checking for updates ...')
        tk.Label(left, textvariable=self.status, bg=PANEL, fg=TEXT, wraplength=270, justify='left',
                 font=('Segoe UI', 10)).grid(row=3, column=0, padx=20, pady=(16, 6), sticky='w')
        self.progress = ttk.Progressbar(left, style='Gold.Horizontal.TProgressbar', maximum=1000)
        self.progress.grid(row=4, column=0, padx=20, sticky='ew')
        self.step = tk.StringVar(value='')
        tk.Label(left, textvariable=self.step, bg=PANEL, fg=MUTED, font=('Segoe UI', 9)).grid(row=5, column=0, padx=20, pady=(4, 14), sticky='w')
        self.buttons = {}
        play = ttk.Button(left, text='Play', command=self.play, style='Play.TButton')
        play.grid(row=6, column=0, padx=20, sticky='ew')
        self.buttons['play'] = play
        vrow = tk.Frame(left, bg=PANEL)
        vrow.grid(row=7, column=0, padx=20, pady=(10, 0), sticky='ew')
        vrow.columnconfigure(1, weight=1)
        tk.Label(vrow, text='Profile', bg=PANEL, fg=MUTED, font=('Segoe UI', 9)).grid(row=0, column=0, padx=(0, 8))
        import profiles
        self.compat, self.newest, self.games = {}, None, []
        self.profiles, self.profile_name = profiles.load(CONFIG)
        self.profile_var = tk.StringVar()
        self.version_box = ttk.Combobox(vrow, textvariable=self.profile_var, state='readonly')
        self.version_box.grid(row=0, column=1, sticky='ew')
        self.version_box.bind('<<ComboboxSelected>>', self.pick_profile)
        edit = ttk.Button(vrow, text='Edit', width=5, command=self.edit_profiles)
        edit.grid(row=0, column=2, padx=(6, 0))
        self.buttons['profiles'] = edit
        self.alpha = tk.BooleanVar(value=alpha_on())
        self.channel_label = None
        alpha = tk.Checkbutton(left, text='Alpha versions (early, less tested)', variable=self.alpha, command=self.toggle_alpha,
                               bg=PANEL, fg=TEXT, activebackground=PANEL, activeforeground=GOLD, selectcolor=CARD,
                               highlightthickness=0, borderwidth=0, font=('Segoe UI', 9), anchor='w')
        alpha.grid(row=8, column=0, padx=16, pady=(8, 0), sticky='w')
        self.buttons['alpha'] = alpha
        small = tk.Frame(left, bg=PANEL)
        small.grid(row=9, column=0, padx=16, pady=12, sticky='ew')
        for i, (key, text, cmd) in enumerate([('maker', 'Mod Maker', self.maker), ('studio', 'Old editor', self.studio), ('mods', 'Mods folder', self.open_mods),
                                              ('update', 'Check updates', self.check_updates), ('log', 'Show log', self.toggle_log),
                                              ('discord', 'Discord', self.discord)]):
            small.columnconfigure(i % 2, weight=1, uniform='s')
            b = ttk.Button(small, text=text, command=cmd)
            b.grid(row=i // 2, column=i % 2, sticky='ew', padx=4, pady=4)
            self.buttons[key] = b
        left.rowconfigure(10, weight=1)
        self.show_profiles()

        right = tk.Frame(self.win, bg=BG)
        right.grid(row=0, column=1, sticky='nsew')
        right.columnconfigure(0, weight=1)
        right.rowconfigure(2, weight=1)
        # The banner (messages.py): shown only while a message of today exists.
        self.banner = tk.Canvas(right, height=BANNER_HEIGHT, bg=BG, highlightthickness=0, borderwidth=0, cursor='arrow')
        self.banner_items, self.banner_i, self.banner_job = [], 0, None
        self.banner.bind('<Configure>', lambda e: self.draw_banner())
        self.banner.bind('<Button-1>', self.banner_click)
        self.right_title = tk.StringVar(value='Patch notes')
        tk.Label(right, textvariable=self.right_title, bg=BG, fg=TEXT, font=('Segoe UI', 14, 'bold')).grid(row=1, column=0, padx=22, pady=(20, 8), sticky='w')
        self.notes = self._text(right, font=('Segoe UI', 10))
        self.text = self._text(right, font=('Consolas', 9))     # the log
        self.notes.master.grid(row=2, column=0, sticky='nsew', padx=(22, 16), pady=(0, 18))
        n = self.notes
        n.tag_configure('h1', font=('Segoe UI', 15, 'bold'), foreground=GOLD, spacing1=14, spacing3=2)
        n.tag_configure('date', font=('Segoe UI', 9), foreground=MUTED, spacing3=8)
        n.tag_configure('h2', font=('Segoe UI', 11, 'bold'), foreground=TEXT, spacing1=10, spacing3=3)
        n.tag_configure('p', spacing3=6, lmargin1=0, lmargin2=0)
        n.tag_configure('li', spacing3=3, lmargin1=8, lmargin2=22)
        n.tag_configure('caption', font=('Segoe UI', 9, 'italic'), foreground=MUTED, spacing3=10)
        self._note('Loading the patch notes ...', 'p')

        self.win.protocol('WM_DELETE_WINDOW', self.close)
        self.win.after(100, self.pump)
        self.load_logo()
        self.reload_news()
        if self.root_dir is None:
            self.events.put(('status', 'No game found - click "Install game" to download it.'))
            self.buttons['play']['text'] = 'Install game'
            for key in ('maker', 'studio', 'update'):
                self.buttons[key]['state'] = 'disabled'
            self.win.after(300, self.offer_install)
        else:
            self.check_updates()

    def _text(self, parent, font):
        frame = self.tk.Frame(parent, bg=BG)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        t = self.tk.Text(frame, wrap='word', state='disabled', font=font, bg=BG, fg=TEXT, relief='flat', borderwidth=0,
                         highlightthickness=0, insertbackground=TEXT, padx=2, cursor='arrow')
        t.grid(row=0, column=0, sticky='nsew')
        bar = self.ttk.Scrollbar(frame, command=t.yview)
        bar.grid(row=0, column=1, sticky='ns')
        t['yscrollcommand'] = bar.set
        return t

    # ---- logo and patch notes ----
    def load_logo(self):
        try:
            from PIL import Image, ImageTk
            path = self.root_dir and Path(self.root_dir) / 'assets/rogue-duelist-logo.png'
            if path and path.is_file():
                im = Image.open(path)
                im.thumbnail((260, 150))
                photo = ImageTk.PhotoImage(im)
                self.images.append(photo)
                self.logo.configure(image=photo)
        except Exception:
            pass

    def _get(self, url, limit):
        up = load_updater(self.root_dir) if self.root_dir else None
        if up:
            return up._get(url, limit)
        import urllib.request
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'YGO-Rogue-Launcher'}), timeout=30) as r:
            return r.read(limit)

    def reload_news(self, alpha=None):
        """Loads the patch notes in the background: at the start, after every "Check updates" (Andi, 2026-12-19: the
        notes stayed old when an update came while the launcher was open) and when the alpha switch changes."""
        with self.news_lock:
            self.news_seq += 1
            seq = self.news_seq
        alpha = bool(self.alpha.get()) if alpha is None else alpha
        threading.Thread(target=self.load_news, args=(alpha, seq), daemon=True).start()

    def load_news(self, alpha=False, seq=None):
        import news
        repo = os.environ.get('YGO_STUDIO_REPO', 'ItsSairox/ygo-rogue-mod-studio-by-sairox')
        source = os.environ.get('YGO_STUDIO_SOURCE')
        tries = []
        if not source:
            import channel
            tries = channel.news_urls(repo, alpha, out=self.log)
        releases = news.load(self.root_dir, repo, source, self._get, out=self.log, tries=tries)[:6]
        media = {}
        for r in releases[:2]:   # pictures of the two newest releases
            for b in r.get('blocks', []):
                if isinstance(b, dict) and b.get('media'):
                    media[(r['version'], b['media'])] = news.media(self.root_dir, repo, source, self._get, r['version'], b['media'])
        self.events.put(('news', (releases, media, seq)))
        try:
            import messages
            items = [(m, messages.picture(self.root_dir, repo, source, self._get, m.get('image')) if m.get('image') else None)
                     for m in messages.load(self.root_dir, repo, source, self._get, out=self.log)]
        except Exception as e:
            self.log(f'Messages: {e}')
            items = []
        self.events.put(('banner', items))

    # ---- banner (Andi, 2026-12-17: news and greetings "so n banner") ----
    def show_banner(self, items):
        self.banner_items, self.banner_i = list(items), 0
        if self.banner_job:
            self.win.after_cancel(self.banner_job)
            self.banner_job = None
        if not items:
            self.banner.grid_remove()
            return
        self.banner.grid(row=0, column=0, sticky='ew', padx=(22, 16), pady=(18, 0))
        self.draw_banner()
        if len(items) > 1:
            self.banner_job = self.win.after(8000, self.next_banner)

    def next_banner(self):
        self.banner_i = (self.banner_i + 1) % len(self.banner_items)
        self.draw_banner()
        self.banner_job = self.win.after(8000, self.next_banner)

    def banner_picture(self, message, path, width, height):
        """The banner's background: the message's picture cut to the banner, else a gradient of its colour."""
        from PIL import Image, ImageDraw, ImageOps
        if path:
            try:
                im = ImageOps.fit(Image.open(path).convert('RGB'), (width, height), Image.Resampling.LANCZOS)
                shade = Image.new('L', (width, 1))
                shade.putdata([int(150 * max(0.0, 1 - x / (width * 0.75))) for x in range(width)])
                return Image.composite(Image.new('RGB', (width, height), (10, 10, 14)), im, shade.resize((width, height)))
            except Exception:
                pass
        color = str(message.get('color') or '')
        rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5)) if re.fullmatch(r'#[0-9a-fA-F]{6}', color) else (120, 30, 28)
        dark = tuple(c // 3 for c in rgb)
        im = Image.new('RGB', (width, height))
        draw = ImageDraw.Draw(im)
        for x in range(width):
            t = x / max(1, width - 1)
            draw.line([(x, 0), (x, height)], fill=tuple(int(a + (b - a) * t) for a, b in zip(rgb, dark)))
        draw.line([(0, height - 3), (width, height - 3)], fill=(240, 201, 107), width=3)
        return im

    def draw_banner(self):
        c = self.banner
        c.delete('all')
        if not self.banner_items:
            return
        width, height = max(200, c.winfo_width()), BANNER_HEIGHT
        message, path = self.banner_items[self.banner_i % len(self.banner_items)]
        try:
            from PIL import ImageTk
            photo = ImageTk.PhotoImage(self.banner_picture(message, path, width, height))
            self.banner_photo = photo
            c.create_image(0, 0, image=photo, anchor='nw')
        except Exception:
            c.create_rectangle(0, 0, width, height, fill=ACCENT, width=0)
        x = 24
        title, text = message.get('title') or '', message.get('text') or ''
        for dx, fill in ((2, '#000000'), (0, GOLD)):
            c.create_text(x + dx, 22 + dx, text=title, anchor='nw', fill=fill, font=('Segoe UI', 18, 'bold'))
        for dx, fill in ((1, '#000000'), (0, '#ffffff')):
            c.create_text(x + dx, 62 + dx, text=text, anchor='nw', fill=fill, font=('Segoe UI', 10), width=width - 2 * x)
        if len(self.banner_items) > 1:   # dots: which message of how many
            for i in range(len(self.banner_items)):
                cx = width - 20 - 14 * (len(self.banner_items) - 1 - i)
                c.create_oval(cx - 4, height - 16, cx + 4, height - 8, width=0,
                              fill=GOLD if i == self.banner_i % len(self.banner_items) else '#5b6070')
        c.configure(cursor='hand2' if message.get('link') else 'arrow')

    def banner_click(self, _event=None):
        if not self.banner_items:
            return
        link = str(self.banner_items[self.banner_i % len(self.banner_items)][0].get('link') or '')
        if link.startswith('https://'):
            import webbrowser
            webbrowser.open(link)

    def _note(self, text, tag):
        self.notes['state'] = 'normal'
        self.notes.insert('end', text + '\n', tag)
        self.notes['state'] = 'disabled'

    def show_news(self, releases, media, seq=None):
        if seq is not None and seq != self.news_seq:
            return   # a newer request is on its way (an older one must not overwrite it)
        n = self.notes
        n['state'] = 'normal'
        n.delete('1.0', 'end')
        n['state'] = 'disabled'
        if not releases:
            self._note('No patch notes available (offline?).', 'p')
            return
        for r in releases:
            self._note(f'Version {r["version"]}' + (f' - {r["title"]}' if r.get('title') else ''), 'h1')
            if r.get('date'):
                self._note(r['date'], 'date')
            for b in r.get('blocks', []):
                if not isinstance(b, dict):
                    continue
                if b.get('h'):
                    self._note(b['h'], 'h2')
                if b.get('p'):
                    self._note(b['p'], 'p')
                for item in b.get('li') or []:
                    self._note('•  ' + item, 'li')
                if b.get('media'):
                    path = media.get((r['version'], b['media']))
                    if path:
                        self._picture(path)
                        if b.get('caption'):
                            self._note(b['caption'], 'caption')

    def _picture(self, path):
        """A picture or a looping animation, scaled to the notes' width."""
        try:
            from PIL import Image, ImageSequence, ImageTk
            im = Image.open(path)
            width = max(300, self.notes.winfo_width() - 30) if self.notes.winfo_width() > 50 else 640
            scale = min(1.0, width / im.width)
            frames, delays = [], []
            for frame in ImageSequence.Iterator(im):
                f = frame.convert('RGBA')
                if scale < 1:
                    f = f.resize((round(f.width * scale), round(f.height * scale)), Image.Resampling.LANCZOS)
                frames.append(ImageTk.PhotoImage(f))
                delays.append(max(40, int(frame.info.get('duration', 100) or 100)))
            self.images.extend(frames)
            label = self.tk.Label(self.notes, image=frames[0], bg=BG, borderwidth=0)
            self.notes['state'] = 'normal'
            self.notes.window_create('end', window=label)
            self.notes.insert('end', '\n')
            self.notes['state'] = 'disabled'
            if len(frames) > 1:
                self._animate(label, frames, delays, 0)
        except Exception as e:
            self.log(f'Patch notes picture {path}: {e}')

    def _animate(self, label, frames, delays, i):
        try:
            label.configure(image=frames[i])
        except self.tk.TclError:
            return
        self.win.after(delays[i], self._animate, label, frames, delays, (i + 1) % len(frames))

    def toggle_log(self):
        showing = self.text.master.winfo_ismapped()
        if showing:
            self.text.master.grid_remove()
            self.notes.master.grid()
            self.right_title.set('Patch notes')
            self.buttons['log']['text'] = 'Show log'
        else:
            self.notes.master.grid_remove()
            self.text.master.grid(row=2, column=0, sticky='nsew', padx=(22, 16), pady=(0, 18))
            self.right_title.set('Log')
            self.buttons['log']['text'] = 'Patch notes'

    # ---- progress: every task maps its own steps onto the whole bar ----
    def set_progress(self, fraction, text=''):
        self.events.put(('progress', (max(0.0, min(1.0, fraction)), text)))

    def phase(self, start, end):
        """A progress function for one part of a task: fraction 0..1 of the part -> start..end of the bar."""
        return lambda f, text='': self.set_progress(start + (end - start) * f, text)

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
            self.update_game(version, target, self.phase(0, 0.9))
            self.set_progress(0.92, 'Card databases')
            gu.prepare_build(target, out=self.log)
            remember_root(target)
            self.root_dir = target
            self.set_progress(1, 'Game installed')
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
            elif kind == 'restart':
                self.close()
                return
            elif kind == 'progress':
                fraction, text = value
                self.progress['value'] = int(fraction * 1000)
                self.step.set(f'{round(fraction * 100)}%' + (f'  {text}' if text else ''))
            elif kind == 'news':
                self.show_news(*value)
            elif kind == 'banner':
                self.show_banner(value)
            elif kind == 'versions':
                self.compat, self.newest, self.games = value
                self.show_profiles()
            elif kind == 'newest':
                if not self.newest:
                    self.newest = value
                    self.show_profiles()
            elif kind == 'busy':
                self.busy = value
                for key in ('play', 'maker', 'studio', 'update', 'profiles', 'alpha'):
                    self.buttons[key]['state'] = 'disabled' if value else 'normal'
                self.version_box['state'] = 'disabled' if value else 'readonly'
                if not value:
                    self.show_mode_buttons()
            elif kind == 'playing':
                self.playing = value
                self.show_mode_buttons()
            elif kind == 'mode':
                self.modded = value
                self.show_mode_buttons()
            elif kind == 'installed':
                self.buttons['play']['text'] = 'Play'
                self.load_logo()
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
                self.events.put(('status', 'Something went wrong; click "Show log" for details.'))
            finally:
                self.events.put(('busy', False))
        threading.Thread(target=run, daemon=True).start()

    def ask(self, title, text):
        """Yes/No dialog from a worker thread (shown by the Tk thread)."""
        holder, done = [], threading.Event()
        self.events.put(('ask', (title, text, holder, done)))
        done.wait()
        return bool(holder and holder[0])

    def update_game(self, version, target=None, progress=None):
        import game_update as gu
        expected = 1300 * 1024 * 1024   # the game's source ZIP, roughly; only for the bar

        def report(done):
            mb = done // (1024 * 1024)
            self.events.put(('status', f'Downloading game {version}: {mb} MB ...'))
            if progress:
                progress(min(0.95, done / expected), f'Game {version}: {mb} MB')
        gu.update_game(target or self.root_dir, version, out=self.log, progress=report)

    def game_updates(self, up, compat, game, progress=None):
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
            self.update_game(latest, progress=progress)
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
        self.update_game(latest, progress=progress)
        return latest

    def show_mode(self, game):
        import game_update as gu
        self.events.put(('newest', game))   # offline: the installed game is the newest one known
        modded = gu.studio_supports(self.root_dir, game)
        self.events.put(('mode', modded))
        if modded:
            alpha = ' (ALPHA)' if (self.channel_label or '').startswith('alpha') else ''
            self.events.put(('status', f'Game {game} - Mod Studio {load_updater(self.root_dir).installed_studio(self.root_dir)}{alpha}. Ready to play.'))
        else:
            self.log(f'BASE GAME MODE: there is no Mod Studio for game {game} yet. Play starts the game without mods.')
            self.events.put(('status', f'Game {game} - BASE GAME MODE (no mods): no Mod Studio for this version yet'))

    def check_updates(self):
        if self.root_dir is None:
            self.offer_install()
            return
        alpha = bool(self.alpha.get())

        def work():
            self.set_progress(0, 'Checking for updates')
            self.events.put(('status', 'Checking for updates ...'))
            up = load_updater(self.root_dir)
            game = up.game_version(self.root_dir)
            _, asset_url = up.source_urls(os.environ.get('YGO_STUDIO_REPO', up.DEFAULT_REPO),
                                          os.environ.get('YGO_STUDIO_SOURCE'))
            try:
                compat, self.channel_label = channel_compat(up, alpha, out=self.log)
                self.log(f'Release channel: {self.channel_label}')
            except Exception as e:
                self.log(str(e))
                self.show_mode(game)
                self.log('Offline: no update check.')
                self.set_progress(1, 'Offline')
                return
            if self_update(up, compat, asset_url, self.log):
                # The new launcher starts and deletes this one's exe once this window has closed (cleanup_old_exe).
                try:
                    restart_launcher()
                    self.events.put(('restart', None))
                except OSError:
                    self.events.put(('status', 'Launcher updated - please restart it.'))
                return
            self.set_progress(0.05, 'Game version')
            game = self.game_updates(up, compat, game, self.phase(0.05, 0.6))
            self.set_progress(0.6, 'Mod Studio')
            up = load_updater(self.root_dir)
            try:
                run_updater(up, self.root_dir, compat, out=self.log)
            except up.UpdateError as e:
                self.log(str(e))
            import game_update as gu, versions
            self.events.put(('versions', (compat, game, versions.choices(compat))))
            if gu.studio_supports(self.root_dir, game):
                self.events.put(('status', 'Standard mods and card pictures ...'))
                install_extras(self.root_dir, up, compat, game, out=self.log, progress=self.phase(0.65, 1))
            self.set_progress(1, 'Up to date')
            self.show_mode(game)
            self.reload_news(alpha)
        self.background(work)

    def toggle_alpha(self):
        """Andi, 2026-12-17: alpha releases (GitHub "Pre-release") only for players who switch them on."""
        import profiles, tkinter.messagebox as mb
        on = bool(self.alpha.get())
        if on and not mb.askyesno('Alpha versions',
                                  'Alpha versions are new releases that are still being tested. They come right away, '
                                  'but may have bugs.\n\nYour save stays the same one. To be safe, use Export save in the '
                                  'game options first.\n\nSwitching alpha versions off later brings back the newest full '
                                  'release.\n\nSwitch alpha versions on?', parent=self.win):
            self.alpha.set(False)
            return
        profiles.write_config(CONFIG, alpha=on)
        self.log('Alpha versions on.' if on else 'Alpha versions off: back to the newest full release.')
        self.reload_news()
        if self.root_dir is not None and not self.busy and not self.playing:
            self.check_updates()
        else:
            self.log('The switch applies at the next "Check updates".')

    def spawn(self, script, *args, root=None, env=None):
        root = Path(root or self.root_dir)
        path = root / 'modloader' / script
        if not path.is_file():
            self.log(f'{path} is missing. Click "Check updates" to install the Mod Studio.')
            return None
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        proc = subprocess.Popen(python_cmd() + [str(path), *args], cwd=root, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding='utf8', errors='replace',
                                creationflags=flags, env=env)
        threading.Thread(target=self.follow, args=(proc, script), daemon=True).start()
        return proc

    def follow(self, proc, name):
        for line in proc.stdout:
            if proc is self.maker_proc and 'Mod Maker running at ' in line:
                self.maker_url = line.split('Mod Maker running at ', 1)[1].strip()
                line = 'Mod Maker is open in your browser. It keeps running until you close the launcher.'
            self.log(line)
            if proc is self.game_proc and 'http://' in line:
                self.set_progress(1, 'Game running')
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
        chosen = self.profile_version()
        # Only the newest version can lack a Mod Studio (base game mode). An older profile version always has one; before,
        # base game mode started the newest version whatever was chosen (Andi, 2026-12-17: "er hat dann aber nur das neue
        # starten lassen").
        if not self.modded and not self.is_older(chosen):
            self.play_base_game()
            return

        def work():
            import game_update as gu, card_images
            root, env = self.profile_root(chosen)
            self.set_progress(0.5, 'Card databases')
            gu.prepare_build(root, out=self.log)  # a ZIP download of the game lacks the EDOPro submodules
            if env:
                env['PATH'] = os.environ.get('PATH', '')  # prepare_build may have put a downloaded Node on it
            self.set_progress(0.55, 'Card pictures')
            card_images.fetch(root, out=self.log, progress=lambda d, t: self.set_progress(0.55 + 0.3 * d / t, f'Card pictures {d}/{t}'))
            if gu.build_missing(root):
                # Only after a fresh install: the game's files are built once, which takes a few minutes (Andi
                # 2026-12-16: "steht bei 85% ... gefühlt 3 Minuten").
                self.set_progress(0.85, 'First start: building the game once (a few minutes)')
                self.log('First start of this game version: building the game files once. This takes a few minutes; '
                         'later starts skip it.')
                self.events.put(('status', 'Building the game once (a few minutes) ...'))
            else:
                self.set_progress(0.85, 'Starting the game')
                self.events.put(('status', 'Starting the game ...'))
            self.log(f'Starting the modded game{" " + chosen if env else ""} (profile {self.profile_name}) ...')
            self.game_proc = self.spawn('launcher.py', '--build', root=root, env=env)
            if self.game_proc:
                self.events.put(('playing', True))
        self.background(work)

    def play_base_game(self):
        def work():
            import game_update as gu
            if gu.build_missing(self.root_dir):
                self.set_progress(0.2, 'Building the game')
                gu.build_game(self.root_dir, python_cmd(), out=self.log)
            self.base_server, url = gu.serve_base_game(self.root_dir)
            self.log(f'Base game (no mods) running at {url}')
            self.set_progress(1, 'Game running')
            self.events.put(('playing', True))
            open_game_window(self.root_dir, url, self.log)
        self.background(work)

    # ---- Profiles (profiles.py) ------------------------------------------------------------------------------------
    def profile(self):
        import profiles
        return profiles.find(self.profiles, self.profile_name)

    def profile_version(self):
        import profiles
        return profiles.game_version(self.profile(), self.newest) or self.newest

    def is_older(self, version):
        return bool(self.newest and version and version != self.newest)

    def profile_root(self, version=None, install=True):
        """(game folder, env) of the chosen profile's version. Worker thread: an older version is installed first."""
        version = version or self.profile_version()
        if not self.is_older(version):
            return self.root_dir, None
        import versions
        if not install:
            return versions.root_for(self.root_dir, version, self.newest), None
        import game_update as gu
        self.events.put(('status', f'Preparing version {version} ...'))
        root = versions.ensure(self.root_dir, version, self.compat, gu, load_updater(self.root_dir), install_extras,
                               out=self.log, progress=self.phase(0, 0.5))
        # The same address as the newest version, so every profile plays the same save.
        return root, dict(os.environ, YGO_ROGUE_PORT=str(versions.port_for(version, self.newest)))

    def profile_modded(self):
        """An older profile version always has its Mod Studio; only the newest can be in base game mode."""
        return self.modded or self.is_older(self.profile_version())

    def show_mode_buttons(self):
        modded = self.profile_modded()
        if self.playing:
            self.buttons['play']['text'] = 'Stop game'
        else:
            self.buttons['play']['text'] = 'Play' if modded else 'Play (base game)'
        if not self.busy:
            self.buttons['studio']['state'] = self.buttons['maker']['state'] = 'normal' if modded else 'disabled'

    def show_profiles(self):
        import profiles
        labels = [profiles.label(p, self.newest) for p in self.profiles]
        self.version_box['values'] = labels
        self.profile_var.set(profiles.label(self.profile(), self.newest))
        self.show_mode_buttons()

    def pick_profile(self, _event=None):
        import profiles
        i = self.version_box.current()
        if 0 <= i < len(self.profiles):
            self.profiles, self.profile_name = profiles.save(CONFIG, self.profiles, self.profiles[i]['name'])
            self.log(f'Profile {self.profile_name}: game {self.profile_version() or "newest"}.')
            self.show_profiles()

    def edit_profiles(self):
        """A small window like the Minecraft launcher's installations: name and game version per profile."""
        import profiles
        tk, ttk = self.tk, self.ttk
        w = tk.Toplevel(self.win)
        w.title('Profiles')
        w.configure(bg=PANEL)
        w.transient(self.win)
        w.resizable(False, False)
        rows = [dict(p) for p in self.profiles]
        newest_label = profiles.version_label(profiles.NEWEST, self.newest)
        versions_ = [newest_label] + [g for g in (self.games or [])]
        box = tk.Listbox(w, height=8, width=34, bg=CARD, fg=TEXT, selectbackground=ACCENT, highlightthickness=0,
                         borderwidth=0, exportselection=False, font=('Segoe UI', 10))
        box.grid(row=0, column=0, rowspan=6, padx=14, pady=14, sticky='ns')
        name, version = tk.StringVar(), tk.StringVar()
        tk.Label(w, text='Name', bg=PANEL, fg=MUTED).grid(row=0, column=1, sticky='w', padx=(0, 14), pady=(14, 0))
        ttk.Entry(w, textvariable=name, width=28).grid(row=1, column=1, sticky='ew', padx=(0, 14))
        tk.Label(w, text='Game version', bg=PANEL, fg=MUTED).grid(row=2, column=1, sticky='w', padx=(0, 14), pady=(8, 0))
        ttk.Combobox(w, textvariable=version, values=versions_, state='readonly', width=26).grid(row=3, column=1, sticky='ew', padx=(0, 14))
        tk.Label(w, text='All profiles share one save.\n"Newest" follows every game update.', bg=PANEL, fg=MUTED,
                 justify='left', font=('Segoe UI', 9)).grid(row=4, column=1, sticky='w', padx=(0, 14), pady=8)
        state = {'i': None}

        def refill(select=None):
            box.delete(0, 'end')
            for p in rows:
                box.insert('end', profiles.label(p, self.newest))
            if select is not None and rows:
                select = max(0, min(select, len(rows) - 1))
                box.selection_clear(0, 'end')
                box.selection_set(select)
                show(select)

        def show(i):
            state['i'] = i
            name.set(rows[i]['name'])
            version.set(profiles.version_label(rows[i]['version'], self.newest))

        def keep():
            i = state['i']
            if i is None or not name.get().strip():
                return
            v = version.get()
            rows[i] = {'name': name.get().strip()[:40], 'version': profiles.NEWEST if v == newest_label else v}

        def selected(_e=None):
            sel = box.curselection()
            if sel and sel[0] != state['i']:
                keep()
                refill(sel[0])

        def add():
            keep()
            n, k = 'New profile', 2
            while any(p['name'].lower() == n.lower() for p in rows):
                n, k = f'New profile {k}', k + 1
            rows.append({'name': n, 'version': self.newest if self.newest else profiles.NEWEST})
            refill(len(rows) - 1)

        def remove():
            i = state['i']
            if i is None or len(rows) < 2:
                return
            del rows[i]
            state['i'] = None
            refill(i)

        def done():
            keep()
            current = self.profile_name
            i = state['i']
            if i is not None and i < len(rows):
                current = rows[i]['name']
            self.profiles, self.profile_name = profiles.save(CONFIG, rows, current)
            self.show_profiles()
            w.destroy()

        box.bind('<<ListboxSelect>>', selected)
        btns = tk.Frame(w, bg=PANEL)
        btns.grid(row=6, column=0, columnspan=2, sticky='ew', padx=14, pady=(0, 14))
        for text, cmd in (('New', add), ('Delete', remove), ('Save', done)):
            ttk.Button(btns, text=text, command=cmd).pack(side='left', padx=(0, 6))
        w.protocol('WM_DELETE_WINDOW', done)
        start = next((i for i, p in enumerate(rows) if p['name'] == self.profile_name), 0)
        refill(start)

    def studio(self):
        def work():
            root, _ = self.profile_root()
            self.log('Opening the Mod Studio ...')
            self.spawn('editor.py', root=root)
        self.background(work)

    def maker(self):
        import webbrowser

        def work():
            root, _ = self.profile_root()
            if self.maker_proc and self.maker_proc.poll() is None:
                if self.maker_root == root:
                    if self.maker_url:
                        webbrowser.open(self.maker_url)
                    return
                self.maker_proc.kill()   # another profile's version: its own Mod Maker
            self.log('Opening the Mod Maker ...')
            self.maker_url, self.maker_root = None, root
            self.maker_proc = self.spawn('maker/server.py', root=root)
        self.background(work)

    def discord(self):
        """The game's Discord, the same invite as the game's own Discord button on the title screen (Andi, 2026-12-17)."""
        import webbrowser
        webbrowser.open(DISCORD_URL)

    def open_mods(self):
        root, _ = self.profile_root(install=False)
        folder = Path(root) / 'mods'
        folder.mkdir(parents=True, exist_ok=True)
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
        compat, label = channel_compat(up, alpha_on())
        print(f'Release channel: {label}')
    except Exception as e:
        print(e)
        compat = None
    try:
        run_updater(up, target, compat, out=print)
    except up.UpdateError as e:
        print(e)
    if compat and gu.studio_supports(target, version):
        try:
            install_extras(target, up, compat, version)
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

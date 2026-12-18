"""Builds dist/YGO-Rogue-Launcher.exe with PyInstaller (run on Windows: py -3 launcher/build_exe.py).

The whole standard library and Pillow are bundled, because the exe also runs the Studio scripts in modloader/ and the
game's own build tools, which are updated separately and may import any stdlib module.
"""
from pathlib import Path
import subprocess, sys

REPO = Path(__file__).resolve().parents[1]
SKIP = {'test', 'idlelib', 'turtledemo', 'ensurepip', 'lib2to3', 'pydoc_data', 'venv', 'antigravity', 'this',
        '__phello__', '_pyrepl'}


def stdlib_modules():
    out = []
    for name in sorted(sys.stdlib_module_names):
        if name in SKIP or name.startswith('_test'):
            continue
        try:
            __import__(name)
        except Exception:  # platform-specific modules (posix-only on Windows, etc.)
            continue
        out.append(name)
    return out


def main():
    args = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed',
            '--name', 'YGO-Rogue-Launcher', '--distpath', str(REPO / 'dist'), '--workpath', str(REPO / 'build'),
            '--specpath', str(REPO / 'build'),
            '--add-data', f'{REPO / "modloader/update_studio.py"}{";" if sys.platform == "win32" else ":"}.',
            '--collect-submodules', 'PIL', '--hidden-import', 'PIL.ImageTk',
            '--paths', str(REPO / 'launcher'), '--hidden-import', 'game_update', '--hidden-import', 'card_images',
            '--hidden-import', 'standard_mods', '--hidden-import', 'news', '--hidden-import', 'versions', '--hidden-import', 'channel', '--hidden-import', 'messages']
    icon = REPO / 'launcher/icon.ico'
    if icon.is_file():
        args += ['--icon', str(icon)]
    for name in stdlib_modules():
        # packages (tkinter, email, xml, ...) need their submodules too, e.g. tkinter.filedialog
        args += ['--collect-submodules' if hasattr(sys.modules.get(name), '__path__') else '--hidden-import', name]
    args.append(str(REPO / 'launcher/ygo_launcher.py'))
    subprocess.run(args, check=True)
    print('Built', REPO / 'dist' / ('YGO-Rogue-Launcher' + ('.exe' if sys.platform == 'win32' else '')))


if __name__ == '__main__':
    main()

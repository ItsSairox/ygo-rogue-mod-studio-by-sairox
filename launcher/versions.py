"""Choosing the game version to play (Andi, 2026-12-16: "Versionssteuerung im Launcher ... standard wäre der
aktuellste stand"). The newest version is the game folder itself. An older one, with the Mod Studio release made for it
in compat.json, is installed beside it in <game>/versions/<version>/ and never touches the newest one:

- it runs on the same local address as the newest one (port_for), so every version and every launcher profile uses the
  same browser save (Andi, 2026-12-17: "die profile müssen sich aber ein safefile teilen"); before, each version had
  its own address and started without a save;
- it has its own mods folder: the standard mods of that version, plus copies of the player's own mods.

Only versions from the first launcher with this choice on are offered (Andi: Studio 0.7.0 and newer).
"""
from pathlib import Path
import os, re, shutil

FIRST_STUDIO = '0.7.0'
NEWEST_PORT = 4187


def version_key(text):
    return tuple(int(p) for p in re.findall(r'\d+', str(text or '')))


def choices(compat):
    """Game versions with a Mod Studio of FIRST_STUDIO or newer, newest first."""
    games = compat.get('games') or {}
    ok = [g for g, e in games.items() if isinstance(e, dict) and version_key(e.get('studio')) >= version_key(FIRST_STUDIO)]
    return sorted(ok, key=version_key, reverse=True)


def port_for(version, newest):
    """One address for every version: the browser keeps the save per address, and all versions share one save."""
    return NEWEST_PORT


def root_for(main_root, version, newest):
    return Path(main_root) if version == newest else Path(main_root) / 'versions' / version


def copy_own_mods(main_root, target, standard_ids):
    """The player's own mods (not the standard ones) into the older version's mods folder, once."""
    src, dst = Path(main_root) / 'mods', Path(target) / 'mods'
    dst.mkdir(parents=True, exist_ok=True)
    copied = []
    for f in sorted(src.glob('*.ygomod')):
        if f.stem in standard_ids or (dst / f.name).exists():
            continue
        shutil.copy2(f, dst / f.name)
        copied.append(f.name)
    return copied


def ensure(main_root, version, compat, gu, up, extras, out=print, progress=None):
    """Installs an older version (game, Studio, mods, card pictures) if it is not there yet. Returns its folder."""
    target = Path(main_root) / 'versions' / version
    step = progress or (lambda f, t='': None)
    have = gu.installed_game(target) if (target / 'VERSION').is_file() else None
    if have != version:
        out(f'Installing game {version} into {target} ...')
        target.mkdir(parents=True, exist_ok=True)
        gu.update_game(target, version, out=out, progress=lambda done: step(min(0.6, 0.6 * done / (1300 << 20)), f'Game {version}'))
    step(0.62, 'Card databases')
    gu.prepare_build(target, out=out)
    step(0.7, 'Mod Studio')
    ready = gu.studio_supports(target, version)
    try:
        import inspect   # the launcher's compat.json (its release channel), when the updater takes it
        kw = {'compat': compat} if compat and 'compat' in inspect.signature(up.run).parameters else {}
        up.run(target, source=os.environ.get('YGO_STUDIO_SOURCE'), repo=os.environ.get('YGO_STUDIO_REPO', up.DEFAULT_REPO), out=out, **kw)
    except Exception as e:
        if not ready:
            raise
        out(f'Version {version}: no Studio update check ({e}); playing the installed one.')
        return target   # offline: an installed version still starts
    standard = {m.get('id') for m in ((compat.get('games') or {}).get(version) or {}).get('mods') or []}
    for name in copy_own_mods(main_root, target, standard):
        out(f'Copied your mod {name} to version {version}.')
    if compat:
        extras(target, up, compat, version, out=out, progress=lambda f, t='': step(0.75 + 0.25 * f, t))
    return target

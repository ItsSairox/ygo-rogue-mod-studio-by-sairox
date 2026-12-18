"""Andi's standard mods, installed and kept up to date by the launcher (Andi, 2026-12-16: "macht es sinn meine
Standardmods automatisch mitzuladen?").

compat.json lists them for each game version, beside the Mod Studio release they belong to:

  "0.2.63": {"studio": "0.7.0", ..., "mods": [{"id": "gx_expansion_by_sairox_ed954222255b", "version": "1.1.0",
            "asset": "gx_expansion_by_sairox_ed954222255b.ygomod", "sha256": "...", "size": 45000000}]}

Each one is a release asset of that Studio release and lands in <game>/mods/<id>.ygomod. Players switch mods on and off
in the game as before. A standard mod the player deletes stays deleted: the launcher remembers what it installed
(mods/.launcher/standard-mods.json) and only brings a deleted one back when the player asks for it (restore()).
A newer version replaces the file only if it is still the one the launcher installed, or an older version of that mod.
"""
from pathlib import Path
import hashlib, io, json, os, re, zipfile

MAX_MOD = 512 * 1024 * 1024


def _state_path(root):
    return Path(root) / 'mods/.launcher/standard-mods.json'


def load_state(root):
    try:
        return json.loads(_state_path(root).read_text(encoding='utf8'))
    except (OSError, ValueError):
        return {}


def save_state(root, state):
    path = _state_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1, sort_keys=True), encoding='utf8')


def version_key(text):
    from channel import version_key as key   # alphas such as "1.2.0-alpha.1" sort before "1.2.0"
    return key(text)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def mod_version(path):
    try:
        with zipfile.ZipFile(path) as z:
            return str(json.loads(z.read('mod.json')).get('version', ''))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return ''


def listed(compat, game):
    entry = (compat.get('games') or {}).get(game) or {}
    return [m for m in entry.get('mods') or [] if isinstance(m, dict) and m.get('id') and m.get('asset')], entry


def plan(root, compat, game):
    """[(mod entry, action)] with action install / update / current / deleted / own (the player's own newer file)."""
    mods, _ = listed(compat, game)
    state = load_state(root)
    out = []
    for m in mods:
        path = Path(root) / 'mods' / f'{m["id"]}.ygomod'
        known = state.get(m['id']) or {}
        if not path.is_file():
            out.append((m, 'deleted' if known.get('installed') else 'install'))
            continue
        sha = sha256_file(path)
        if sha.lower() == str(m.get('sha256', '')).lower():
            out.append((m, 'current'))
        elif sha == known.get('sha256') or version_key(mod_version(path)) < version_key(m.get('version')):
            out.append((m, 'update'))
        else:
            out.append((m, 'own'))
    return out


def sync(root, compat, game, asset_url, get, out=print, progress=None, restore=()):
    """Installs and updates the standard mods. get(url, limit) -> bytes. restore: ids to bring back although the player
    deleted them. Returns the ids written."""
    _, entry = listed(compat, game)
    state = load_state(root)
    written = []
    steps = [(m, a) for m, a in plan(root, compat, game) if a in ('install', 'update') or (a == 'deleted' and m['id'] in restore)]
    for n, (m, action) in enumerate(steps):
        if progress:
            progress(n, len(steps), m)
        verb = 'Updating' if action == 'update' else 'Installing'
        out(f'{verb} standard mod {m.get("name") or m["id"]} {m.get("version", "")} ...')
        data = get(asset_url({'studio': entry.get('studio', ''), 'asset': m['asset'], 'url': m.get('url')}), MAX_MOD)
        sha = hashlib.sha256(data).hexdigest()
        if sha.lower() != str(m.get('sha256', '')).lower():
            out(f'  {m["id"]}: wrong checksum, kept the installed files.')
            continue
        try:
            zipfile.ZipFile(io.BytesIO(data)).testzip()
        except zipfile.BadZipFile:
            out(f'  {m["id"]}: not a valid mod file, kept the installed files.')
            continue
        path = Path(root) / 'mods' / f'{m["id"]}.ygomod'
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix('.part')
        tmp.write_bytes(data)
        os.replace(tmp, path)
        state[m['id']] = {'installed': True, 'version': m.get('version'), 'sha256': sha}
        written.append(m['id'])
    for m, action in plan(root, compat, game):
        if action == 'deleted' and m['id'] not in restore:
            out(f'Standard mod {m.get("name") or m["id"]} was removed by you; it stays removed.')
        elif action == 'current':
            state.setdefault(m['id'], {}).update(installed=True, version=m.get('version'), sha256=m.get('sha256'))
    if progress:
        progress(len(steps), len(steps), None)
    save_state(root, state)
    return written

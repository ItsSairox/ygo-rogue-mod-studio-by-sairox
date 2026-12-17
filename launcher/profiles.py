"""Launcher profiles, like the Minecraft launcher's installations (Andi, 2026-12-17: "wär cool wenn das ungefähr wie
beim minecraft launcher funktionieren würde"). A profile has a name and a game version: "newest" follows every update,
a fixed version (e.g. "0.2.63") stays on it. The launcher remembers the chosen profile, and Play, Mod Maker, Old editor
and Mods folder all work on its version.

All profiles share one save (Andi: "die profile müssen sich aber ein safefile teilen"): every version runs on the same
local address (versions.port_for), and the browser keeps the save per address.

Stored in YGO-Rogue-Launcher.json next to the exe, beside "game_root":
  {"game_root": "...", "profiles": [{"name": "Newest", "version": "newest"}, ...], "profile": "Newest"}
"""
import json
from pathlib import Path

NEWEST = 'newest'
DEFAULT = [{'name': 'Newest', 'version': NEWEST}]


def read_config(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_config(path, **changes):
    """Changes some keys of the config file and keeps the others."""
    data = read_config(path)
    data.update(changes)
    try:
        Path(path).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf8')
    except OSError:
        pass


def clean(profiles):
    """Valid profiles with unique names; never empty."""
    out, seen = [], set()
    for p in profiles if isinstance(profiles, list) else []:
        if not isinstance(p, dict):
            continue
        name = str(p.get('name') or '').strip()[:40]
        version = str(p.get('version') or NEWEST).strip() or NEWEST
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append({'name': name, 'version': version})
    return out or [dict(p) for p in DEFAULT]


def load(path):
    """(profiles, name of the chosen one)."""
    data = read_config(path)
    profiles = clean(data.get('profiles'))
    chosen = data.get('profile')
    if not any(p['name'] == chosen for p in profiles):
        chosen = profiles[0]['name']
    return profiles, chosen


def save(path, profiles, chosen):
    profiles = clean(profiles)
    if not any(p['name'] == chosen for p in profiles):
        chosen = profiles[0]['name']
    write_config(path, profiles=profiles, profile=chosen)
    return profiles, chosen


def find(profiles, name):
    return next((p for p in profiles if p['name'] == name), profiles[0])


def game_version(profile, newest):
    """The game version a profile plays; None while the newest version is not known yet."""
    v = profile.get('version') or NEWEST
    return newest if v == NEWEST else v


def version_label(version, newest):
    if version == NEWEST:
        return f'Newest ({newest})' if newest else 'Newest'
    return version


def label(profile, newest):
    """'Newest (0.2.64)', 'Old save (0.2.63)'."""
    v = profile['version']
    v = (newest or 'newest') if v == NEWEST else v
    return f'{profile["name"]} ({v})'

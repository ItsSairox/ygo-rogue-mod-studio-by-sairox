"""Duelist select: one heading per mod (Andi, 2026-12-17). Runs after studio_wiki_patch on the same files."""
from pathlib import Path
HERE=Path(__file__).parent
STATIC={'studio-roster.js':'text/javascript'}


def bundle(files,r):
    # Every duelist a mod adds remembers the mod's name, so the duelist select can group by mod.
    files['mod_hooks.py']=r(files['mod_hooks.py'],"        for raw in data.get('add', []):\n            attempt(_add_character, content, raw)",
        "        for raw in data.get('add', []):\n            attempt(_add_character, content, dict(raw, studio_mod=mod) if isinstance(raw, dict) else raw)")
    # roster.order: every mod's order counts, in load order (the game keeps only the last mod's), so each mod's group
    # on the duelist select keeps its own order.
    files['mod_hooks.py']=r(files['mod_hooks.py'],"            if listed:\n                roster_order = listed",
        "            if listed:\n                roster_order = (roster_order or []) + [i for i in listed if i not in (roster_order or [])]")
    return files


def transform(name,s,r):
    if name=='mobile.js':
        s="import {studioRosterGroups} from './studio-roster.js';\n"+s
        return r(s,"shell('Choose a duelist',markup,btn('Random character','random-character','','random-character-button'),'character-select-page')",
                 "shell('Choose a duelist',markup,btn('Random character','random-character','','random-character-button'),'character-select-page');studioRosterGroups(app.querySelector('.character-select-page .roster'),content.characters)")
    if name=='mobile.css':
        return s+'\n'+(HERE/'studio-roster.css').read_text(encoding='utf8')
    return s

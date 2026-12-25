"""Read and validate declarative CPU settings in native merged mod weights."""
from pathlib import Path
import json, math
try:  # game 0.2.67: this module sits in game/modding/; the installed mods are in the game root's mods/
    from game_path import ROOT
except ImportError:
    ROOT=Path(__file__).parent
_cache=None

def settings():
 global _cache
 if _cache is not None:return _cache
 profiles={};decks={}
 try:
  import mod_hooks
  path=ROOT/'mods/weights.json'
  entries=json.loads(path.read_text(encoding='utf8')) if path.exists() and mod_hooks.enabled() else []
  for entry in entries:
   data=entry.get('data') or {}
   for key,raw in data.get('studio_ai_profiles',{}).items():
    try:
     p={k:float(raw.get(k,1)) for k in ('monster','spell','trap')}
     if all(math.isfinite(v) and .25<=v<=4 for v in p.values()):profiles[key]=p
    except (TypeError,ValueError,AttributeError):continue
   decks.update(data.get('studio_deck_ai',{}))
 except (OSError,ValueError,TypeError,AttributeError):pass
 _cache=profiles,decks
 return _cache

def profile_for(deck):
 profiles,decks=settings();return profiles.get(decks.get(deck))

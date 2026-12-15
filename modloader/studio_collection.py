"""Persistent foil collection: every finish a card was ever pulled in, across all runs.

Saved next to registered-cards.json as studio-foil-collection.json. Purely cosmetic: it never
grants cards, changes a pool, a deck or a rule. Free Duels read it to show unlocked foils."""
import time
import storage
from studio_rules import FINISHES

NAME='studio-foil-collection.json'
FOILS=FINISHES[1:]
# Randomized run cards (random_cards.py) get new IDs every run, so they are not collectable.
RANDOM_IDS=range(191000000,201000000)
_backfilled=None

def path():return storage.ROOT/NAME

def _valid(data):
 return isinstance(data,dict) and isinstance(data.get('cards'),dict)

def load():
 data=storage.read(path(),None,_valid) or {}
 cards={}
 for cid,row in (data.get('cards') or {}).items():
  if str(cid).isdigit() and isinstance(row,dict):
   kept={f:int(t) for f,t in row.items() if f in FOILS and isinstance(t,(int,float))}
   if kept:cards[str(int(cid))]=kept
 prefs={str(int(k)):v for k,v in (data.get('free_duel') or {}).items() if str(k).isdigit() and v in FINISHES}
 return {'version':1,'cards':cards,'free_duel':prefs,'free_duel_enabled':data.get('free_duel_enabled',True) is not False}

def _save(data):storage.write(path(),data)

def _pool_foils(run):
 pool=run.get('pool');foils=run.get('pool_foils')
 if not isinstance(pool,list) or not isinstance(foils,dict):return []
 out=[]
 for key,finish in foils.items():
  if finish not in FOILS or not str(key).isdigit():continue
  i=int(key)
  if i<len(pool) and type(pool[i])==int and pool[i]>0 and pool[i] not in RANDOM_IDS:out.append((pool[i],finish))
 return out

def found(value,depth=0):
 """(card ID, finish) for every non-Common copy in a run's pool. Tag saves hold one run per seat."""
 if depth>3:return []
 if isinstance(value,list):return [x for v in value for x in found(v,depth+1)]
 if not isinstance(value,dict):return []
 if 'pool' in value and 'pool_foils' in value:return _pool_foils(value)
 return [x for v in value.values() if isinstance(v,(dict,list)) for x in found(v,depth+1)]

def record(run):
 """Merge a run's foils into the collection. Returns the newly unlocked (card, finish) pairs."""
 pairs=found(run)
 if not pairs:return []
 data=load();cards=data['cards'];now=int(time.time());new=[]
 for cid,finish in pairs:
  row=cards.setdefault(str(cid),{})
  if finish not in row:row[finish]=now;new.append((cid,finish))
 if new:_save(data)
 return new

def backfill():
 """Once per saves folder: collect foils of runs saved before this feature existed."""
 global _backfilled
 if _backfilled==storage.ROOT:return
 _backfilled=storage.ROOT
 for name in ('run.json','run-2.json','run-3.json'):
  try:record(storage.read(storage.ROOT/name))
  except Exception:pass
 try:
  for p in sorted(storage.ROOT.glob('tag-*.json')):record(storage.read(p))
 except Exception:pass

def view():
 backfill()
 return load()

def set_preference(value):
 """Free Duel finish for one card ('auto' = best unlocked), or the Free Duel switch."""
 value=value or {};data=load()
 if 'enabled' in value:data['free_duel_enabled']=bool(value['enabled'])
 if 'card' in value:
  cid=str(int(value['card']));finish=value.get('finish')
  if finish in (None,'auto'):data['free_duel'].pop(cid,None)
  elif finish=='common' or finish in data['cards'].get(cid,{}):data['free_duel'][cid]=finish
  else:raise ValueError('This foil is not unlocked for this card yet.')
 _save(data)
 return data

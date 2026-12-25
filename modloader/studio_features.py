"""Project authoring helpers; native shop categories and declarative CPU settings."""
import json, re, sys, importlib, math
from pathlib import Path
import native as n
import game_paths
AI_DEFAULT={'name':'Native AI','monster':1.0,'spell':1.0,'trap':1.0}
AI_KEYS=('monster','spell','trap')

def ai_profile(raw):
 if not isinstance(raw,dict):raise ValueError('Invalid AI profile')
 name=str(raw.get('name','')).strip()
 if not name or len(name)>100:raise ValueError('AI profile needs a name (max 100 characters)')
 out={'name':name}
 for k in AI_KEYS:
  v=float(raw.get(k,1))
  if not math.isfinite(v) or not .25<=v<=4:raise ValueError('AI weights must be between 0.25 and 4')
  out[k]=v
 return out

def project_decks(ws):
 return [{'id':r['id'],'name':r['name'],'sections':ws.read_deck(r['id'])} for r in ws.records('Decks')]

def character_pack_ids(ws):
 base={str(p['id']) for p in ws.base_catalog()['packs']} if hasattr(ws,'base_catalog') else set()
 return {str(c['pack']) for c in ws.characters.values() if c.get('pack') and str(c['pack']) not in base}

def exclusive_pack(p):
 # Legacy Character booster flags now have the native draft-only meaning.
 return bool(p.get('draft_only') or p.get('character_booster'))

def regular_pack(p,character_ids=None):
 return not (exclusive_pack(p) or p.get('shop_chance',1)<=0)

def coverage(ws,exclude=None):
 return sorted({int(i) for p in ws.packs.values() if str(p['id'])!=str(exclude) and regular_pack(p) for i in p.get('common',[])+p.get('rare',[])})

def identity_map(ws):
 # Native aliases in metadata, plus the game's legacy art aliases. Do not equate different implementations by name.
 aliases=n.read(game_paths.data_dir(ws.game)/'card-aliases.json',{})
 def canonical(i):
  seen=set()
  while i not in seen:
   seen.add(i);a=int(ws.cards.get(i,{}).get('data',{}).get('alias',0) or aliases.get(str(i),0) or 0)
   if not a or a==i:return i
   if a in ws.cards and i in ws.cards and (n.normalized_name(ws.cards[a]['name'])!=n.normalized_name(ws.cards[i]['name']) or int(ws.cards[a].get('data',{}).get('type',0))!=int(ws.cards[i].get('data',{}).get('type',0))):return i
   i=a
  return min(seen)
 return {i:canonical(i) for i in ws.cards}

def affinity(ws):
 game_paths.use_campaign(ws.game)
 return importlib.import_module('relic_affinity')

def automatic_labels(ws,c):
 ra=affinity(ws)
 tags=set(ra.card_weight_tags(c,raw=True))
 t=int(c.get('data',{}).get('type',0))
 for bit,label in ((0x1000,'tuner'),(0x2000,'synchro'),(0x800000,'xyz'),(0x800,'gemini')):
  if t&bit:tags.add(label)
 return tags-{ 'race:', 'attr:' }

def label_name(ws,t):
 if t.startswith('set:'):
  try:return ws.set_names.get(int(t[4:]),t)
  except ValueError:pass
 return t

def weight_data(ws):return n.read(ws.project/'weights.json',{})
def save_weights(ws,d):n.save(ws.project/'weights.json',d)

def dependency_weights(ws):
 if hasattr(ws,'dependency_weights'):return ws.dependency_weights
 return [json.loads(rows.get('weights.json',b'{}')) for _,rows in n.mod_index(ws.game,ws.project)]

def inherited_specs(ws):
 out={}
 for data in dependency_weights(ws):
  for tag,spec in data.get('card_categories',{}).items():
   old=out.get(tag,{});out[tag]={**old,**spec,'add':old.get('add',[])+spec.get('add',[]),'remove':old.get('remove',[])+spec.get('remove',[])}
 return out

def apply_specs(ws,c,tags,specs):
 # Same precedence as native mod_weights.member, including exact member lists.
 mw=affinity(ws)._mod_weights;i=int(c['id']);tags=set(tags)
 for tag,spec in specs.items():
  if tag.startswith('relic:'):continue
  if 'cards' in spec:has=i in spec['cards']
  elif i in spec.get('remove',[]):has=False
  elif i in spec.get('add',[]):has=True
  elif spec.get('filter'):has=mw._filter_test(spec['filter'])(c)
  else:has=tag in tags
  if has:tags.add(tag)
  else:tags.discard(tag)
 return tags

def labels(ws,i):
 c=ws.cards[i];specs=inherited_specs(ws)
 for tag,spec in weight_data(ws).get('card_categories',{}).items():
  old=specs.get(tag,{});specs[tag]={**old,**spec,'add':old.get('add',[])+spec.get('add',[]),'remove':old.get('remove',[])+spec.get('remove',[])}
 return sorted(apply_specs(ws,c,automatic_labels(ws,c),specs))

def clean_tags(tags):
 out=[]
 for t in tags:
  t=t.strip()
  if not t:continue
  if len(t)>100 or any(ord(x)<32 for x in t) or t.startswith('relic:'):raise ValueError('Invalid label: '+t)
  if t.startswith('set:') and (not t[4:].isdigit() or not 1<=int(t[4:])<=4095):raise ValueError('Archetype labels use set:<decimal code 1–4095>')
  if t not in out:out.append(t)
 return out

def set_labels(ws,i,wanted):
 wanted=set(clean_tags(wanted));c=ws.cards[i];inherited=inherited_specs(ws);base=apply_specs(ws,c,automatic_labels(ws,c),inherited);d=weight_data(ws);specs=d.setdefault('card_categories',{})
 # Native exact category or dependency removal cannot be overridden by per-card additions without replacing the category globally.
 for tag in wanted|base|set(labels(ws,i)):
  spec=specs.get(tag,{});parent=inherited.get(tag,{})
  if 'cards' in spec:
   ids=set(spec['cards']);ids.discard(i)
   if tag in wanted:ids.add(i)
   spec['cards']=sorted(ids);continue
  if 'cards' in parent or (tag in wanted and i in parent.get('remove',[])):
   if (tag in wanted)!=(tag in base):raise ValueError('Category locked by a dependency: '+tag)
   continue
  add=set(spec.get('add',[]));remove=set(spec.get('remove',[]));add.discard(i);remove.discard(i)
  # If an own filter is present, evaluate it rather than the inherited default.
  default=tag in apply_specs(ws,c,base,{tag:{k:v for k,v in spec.items() if k not in ('add','remove')}})
  if tag in wanted and not default:add.add(i)
  if tag not in wanted and default:remove.add(i)
  if add or remove or spec:
   spec['add']=sorted(add);spec['remove']=sorted(remove);specs[tag]=spec
 save_weights(ws,d)

def relic_themes(ws,key):
 d=weight_data(ws)
 if key in d.get('relic_themes',{}):return d['relic_themes'][key]
 for data in reversed(dependency_weights(ws)):
  themes=data.get('relic_themes',{})
  if key in themes:return themes[key]
 return []

def set_relic_themes(ws,key,themes):
 d=weight_data(ws);out=[]
 for group in themes:
  kind=group['kind'];cats=clean_tags(group['categories'])
  if kind not in ('broad','common','narrow','set'):raise ValueError('Invalid theme kind')
  if cats:out.append({'kind':kind,'categories':cats})
 d.setdefault('relic_themes',{})[key]=out;save_weights(ws,d)

def profiles(ws):
 out={'native':AI_DEFAULT.copy()}
 for data in [*dependency_weights(ws),weight_data(ws)]:
  for k,v in data.get('studio_ai_profiles',{}).items():
   if k=='native':continue
   try:out[k]=ai_profile(v)
   except (ValueError,TypeError):continue
 return out

def set_profile(ws,key,raw):
 d=weight_data(ws);d.setdefault('studio_ai_profiles',{})[key]=ai_profile(raw);save_weights(ws,d)

def deck_profile(ws,key):return weight_data(ws).get('studio_deck_ai',{}).get(key,'native')
def set_deck_profile(ws,key,profile):
 if profile not in profiles(ws):raise ValueError('Unknown AI profile')
 d=weight_data(ws);d.setdefault('studio_deck_ai',{})[key]=profile;save_weights(ws,d)

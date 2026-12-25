"""Project-oriented native authoring model. Paths and IDs are internal implementation details."""
from pathlib import Path
import json, uuid, shutil, tempfile, subprocess, sys, re, hashlib
import native as n
import game_paths
from studio_rules import tier_groups, rarity_weights, card_rarity
FILES={'Booster':'packs.json','Characters':'characters.json','Relics':'relics.json'}
KEY={'Booster':'id','Characters':'key','Relics':'key'}
METRICS={'':'Available immediately','wins':'Duels won','runs':'Runs played','victories':'Runs won','max_gold':'Maximum coins held','max_bought':'Maximum purchases','max_artifacts':'Maximum relics held','decks_bought':'Decks purchased','highest_challenge_level':'Highest challenge level','packs_variety':'Different boosters in one run','singles_bought':'Singles purchased','relic_variety':'Different relics held'}
class Workspace:
 def __init__(self,game):
  self.game=Path(game).resolve(); self.root=self.game/'mod-projects'; self.root.mkdir(exist_ok=True); (self.game/'mods').mkdir(exist_ok=True)
  self.project=None;self.origin={};self.dependencies=[];self.cards={};self.packs={};self.relics={};self.decks={};self.characters={};self.source={};self.catalog=None
 def projects(self):
  result=[]
  for p in sorted(self.root.iterdir()):
   if (p/'mod.json').is_file():
    try:result.append((p,n.manifest(p)))
    except ValueError:pass
  return result
 def new(self,name,era=0):
  name=name.strip()
  if int(era)<0:raise ValueError('Era must be non-negative.')
  if not name:raise ValueError('Enter a mod name.')
  p=self.root/('project_'+uuid.uuid4().hex); m=n.new_project(p,name);m['defaultEra']=int(era);n.save(p/'mod.json',m);self.open(p);return p
 def open(self,p):self.project=Path(p);n.manifest(self.project);self.refresh()
 def import_mod(self,path):
  rows=n.zip_entries(Path(path));m=json.loads(rows['mod.json']); existing=[p for p,x in self.projects() if x['id']==m['id']]
  if existing:raise ValueError('This mod project already exists. Open it from the project list.')
  p=self.root/('project_'+uuid.uuid4().hex)
  try:n.unpack(Path(path),p);self.open(p)
  except Exception:shutil.rmtree(p,ignore_errors=True);raise
  return p
 @property
 def manifest(self):return n.manifest(self.project)
 def set_manifest(self,**values):
  m=self.manifest;m.update({k:v for k,v in values.items() if k not in ('id','format')});n.save(self.project/'mod.json',m);self.refresh()
 def installed(self):
  out={}
  for p in sorted((self.game/'mods').glob('*.ygomod')):
   try:
    import zipfile
    with zipfile.ZipFile(p) as z:
     if z.getinfo('mod.json').file_size>65536:continue
     m=json.loads(z.read('mod.json'));out[m['id']]=(m,p)
   except (ValueError,KeyError,OSError,zipfile.BadZipFile):continue
  return out
 def base_catalog(self):
  if self.catalog is None:
   # Use the game's public Python models, not the exporter that expects excluded docs/examples.
   code=game_paths.CAMPAIGN_IMPORT+'''import json,content;print(json.dumps({'packs':content.PACKS,'characters':[dict(c,id=i,playable=i in content.PLAYABLE_IDS) for i,c in enumerate(content.CHARACTERS)],'relics':[dict(key=k,name=v[0]) for k,v in content.ARTIFACTS.items()]}))'''
   try:
    out=subprocess.check_output([sys.executable,'-c',code],cwd=self.game,text=True,encoding='utf8',timeout=35);self.catalog=json.loads(out)
   except (subprocess.SubprocessError,ValueError,OSError):
    self.catalog={'packs':n.read(game_paths.data_dir(self.game)/'packs.json',[]),'characters':[],'relics':[]}
  return self.catalog
 def refresh(self):
  self.problem='';self.origin={};self.dependencies=[];self.dependency_weights=[];self.dependency_art={};self.art_paths={};self.set_names=n.set_names(self.game);cat=self.base_catalog();self.cards={};self.source={};self.packs={str(x['id']):x for x in cat['packs']};self.characters={str(x['id']):x for x in cat['characters']};self.relics={x['key']:x for x in cat['relics']};self.relics.update({x:{'key':x,'name':x} for x in ('random','none')});self.decks={p.stem:p for p in (self.game/'data/decks').glob('*.ydk')}
  decks=game_paths.data_dir(self.game)/'decks'
  for k,v in n.read(decks/'index.json',{}).items():self.decks[k]=decks/f'{v}.ydk'
  for name in ('era-cards','custom-cards'):
   for c in n.read(game_paths.data_dir(self.game)/f'{name}.json',[]):self.cards[int(c['id'])]=c;self.source[int(c['id'])]='Base game'
  if not self.project:return
  problems=[]
  try:deps=n.mod_index(self.game,self.project,problems)
  except ValueError as e:problems.append(str(e));deps=[]
  self.problem=' '.join(problems);self.origin={};self.dependencies=[m for m,_ in deps]
  for m,rows in deps:
   self.dependency_weights.append(json.loads(rows.get('weights.json',b'{}')))
   for path,blob in rows.items():
    match=re.fullmatch(r'cards/art/(\d+)\.(?:jpg|jpeg|png|webp)',path,re.I)
    if match:self.dependency_art[int(match.group(1))]=blob
   self._merge(m,lambda f:json.loads(rows.get(f,b'{}')),[(p,rows[p]) for p in rows if re.fullmatch(r'(?:data/)?decks/[^/]+\.ydk',p)])
  self._merge(self.manifest,lambda f:n.read(self.project/f,{}),[(p.relative_to(self.project).as_posix(),p) for p in (self.project/'decks').glob('*.ydk')])
 def _merge(self,m,get,decks):
  for c in get('cards/cards.json').get('add',[]):self.cards[int(c['id'])]={**c,'era':c.get('era',m.get('defaultEra',0))};self.source[int(c['id'])]=m['name']
  own=m.get('id')==(self.manifest.get('id') if self.project else None)
  for file,key,store,kind in [('packs.json','id',self.packs,'packs'),('characters.json','key',self.characters,'characters'),('relics.json','key',self.relics,'relics')]:
   for r in get(file).get('add',[]):
    store[str(r[key])]=r
    if not own:self.origin[(kind,str(r[key]))]=m['name']
  for path,p in decks:
   self.decks[Path(path).stem]=p
   if not own:self.origin[('decks',Path(path).stem)]=m['name']
 def card_art(self,i):
  from io import BytesIO
  from image_repair import resolve
  if i not in self.art_paths:self.art_paths[i]=resolve(self,i)
  source=self.art_paths[i]
  return BytesIO(source) if isinstance(source,bytes) else source if source is not None else game_paths.art_dir(self.game)/f'cards/{i}.jpg'
 def has_art(self,i):
  self.card_art(i)
  return self.art_paths[i] is not None
 def archetypes(self,i):
  c=self.cards[i];return [self.set_names.get(int(x),f'0x{int(x):04x}') for x in c.get('data',{}).get('setcodes',[])]
 def records(self,kind):
  if kind=='Decks':return [{'id':p.stem,'name':self.deck_name(p.stem),'era':self.manifest.get('defaultEra',0)} for p in sorted((self.project/'decks').glob('*.ydk'))]
  if kind=='Cards':return n.read(self.project/'cards/cards.json',{}).get('add',[])
  return n.read(self.project/FILES[kind],{}).get('add',[])
 def new_id(self,kind):
  # Stable, unique IDs, compatible with the native relic 40-character constraint.
  mid=self.manifest['id'].replace('-','_');return mid[:27]+'_'+uuid.uuid4().hex[:12]
 def write(self,kind,row):
  if not row.get('name','').strip():raise ValueError('Name missing.')
  n.add_record(self.project,FILES[kind],row,KEY[kind]);self.refresh()
 def delete(self,kind,key):
  if kind=='Decks':
   n.safe_name(key+'.ydk');(self.project/'decks'/f'{key}.ydk').unlink()
   names=n.read(self.project/'editor/deck-names.json',{});names.pop(key,None);n.save(self.project/'editor/deck-names.json',names)
   weights=n.read(self.project/'weights.json',{});assignments=weights.get('studio_deck_ai',{});
   if key in assignments:assignments.pop(key);n.save(self.project/'weights.json',weights)
  else:
   file='cards/cards.json' if kind=='Cards' else FILES[kind];field='id' if kind=='Cards' else KEY[kind];patch=n.read(self.project/file,{'add':[]});patch['add']=[r for r in patch['add'] if str(r[field])!=str(key)];n.save(self.project/file,patch)
  if kind=='Booster':
   for ext in ('jpg','png'):(self.project/'assets/packs'/f'{key}.{ext}').unlink(missing_ok=True)
  elif kind=='Relics':(self.project/'assets/relics'/f'{key}.png').unlink(missing_ok=True)
  elif kind=='Characters':(self.project/'assets/mods'/self.manifest['id']/'characters'/f'{key}.png').unlink(missing_ok=True)
  elif kind=='Cards':
   for rel in (f'cards/art/{key}.jpg',f'assets/artworks/{key}.jpg'):(self.project/rel).unlink(missing_ok=True)
  self.refresh()
 def deck_name(self,key):return n.read(self.project/'editor/deck-names.json',{}).get(key,key)
 def read_deck(self,key):
  p=self.decks[key];text=p.decode('utf-8-sig') if isinstance(p,bytes) else p.read_text(encoding='utf-8-sig');sections={'main':[],'extra':[],'side':[]};part='main'
  for line in text.splitlines():
   line=line.strip()
   if line in ('#main','#extra','!side'):part=line.lstrip('#!')
   elif line.isdigit():sections[part].append(int(line))
  return sections
 def save_deck(self,key,name,sections):
  if not name.strip():raise ValueError('Deck name missing.')
  cards=sum(sections.values(),[])
  if not sections['main']:raise ValueError('Main Deck is empty.')
  if any(i not in self.cards for i in cards):raise ValueError('Deck contains unavailable cards.')
  from collections import Counter
  if max(Counter(self.cards[i]['name'].casefold() for i in cards).values(),default=0)>3:raise ValueError('Maximum three copies per card across all sections.')
  for section in ('main','extra'):
   if any(bool(int(self.cards[i].get('data',{}).get('type',0))&(0x40|0x2000|0x800000))!=(section=='extra') for i in sections[section]):raise ValueError('Fusion, Synchro and Xyz monsters belong in the Extra Deck.')
  p=self.project/'decks'/f'{key}.ydk';p.parent.mkdir(exist_ok=True);p.write_text('#created by Mod Editor\n'+''.join(marker+'\n'+''.join(str(i)+'\n' for i in sections[s]) for marker,s in [('#main','main'),('#extra','extra'),('!side','side')]),encoding='utf8')
  names=n.read(self.project/'editor/deck-names.json',{});names[key]=name;n.save(self.project/'editor/deck-names.json',names);self.refresh()
 def image(self,source,kind,key):
  from PIL import Image,ImageOps
  with Image.open(source) as im:
   im=ImageOps.exif_transpose(im);im.thumbnail((2048,2048));ext='png';dest=self.project/('assets/packs' if kind=='packs' else 'assets/relics' if kind=='relics' else f'assets/mods/{self.manifest["id"]}/{kind}')/f'{key}.{ext}';dest.parent.mkdir(parents=True,exist_ok=True)
   im.convert('RGBA').save(dest)
   # Booster art keeps its transparency (PNG). An older JPEG of the same booster would shadow it.
   if kind=='packs':dest.with_suffix('.jpg').unlink(missing_ok=True)
  return dest.relative_to(self.project).as_posix()
 def validate(self):
  errors=[]
  if self.problem:errors.append(self.problem)
  for r in self.records('Booster'):
   ids=r.get('common',[])+r.get('rare',[])
   if len(ids)!=len(set(ids)) or (not r.get('rarity_draw_weights') and (not r.get('common') or not r.get('rare'))):errors.append(r['name']+': empty or duplicate card pools')
   if 'rarity_draw_weights' in r:
    try:
     weights=rarity_weights(r['rarity_draw_weights'])
     if not any(weights[card_rarity(r,i)]>0 for i in ids):raise ValueError('At least one populated rarity needs a positive weight')
    except ValueError as e:errors.append(r['name']+': '+str(e))
    if len({self.cards[i]['name'].casefold() for i in ids if i in self.cards})<9:errors.append(r['name']+': at least nine different cards required')
   if not set(ids)<=self.cards.keys():errors.append(r['name']+': missing cards')
   if not any((self.project/'assets/packs'/f"{r['id']}.{ext}").is_file() for ext in ('png','jpg')):errors.append(r['name']+': booster image missing')
  names={c['name'] for c in self.cards.values()}
  for r in self.records('Characters'):
   for a in [r,*r.get('loadouts',[])]:
    if not set(a.get('cards',[]))<=names:errors.append(r['name']+': missing signature cards')
    if not set(a.get('starting_packs',[]))-{'character'}<=self.packs.keys():errors.append(r['name']+': missing starter packs')
    if a.get('starting_relic','random') not in self.relics:errors.append(r['name']+': missing relic')
   if r.get('pack') not in self.packs:errors.append(r['name']+': character booster missing')
   if r.get('opponent'):
    try:
     if any(d not in self.decks for group in tier_groups(r['opponent']) for d in group):raise ValueError('Missing opponent deck')
    except ValueError as e:errors.append(r['name']+': '+str(e))
   if not (self.project/'assets'/r.get('sprite','')).is_file():errors.append(r['name']+': character portrait missing')
  for r in self.records('Decks'):
   if not set(sum(self.read_deck(r['id']).values(),[]))<=self.cards.keys():errors.append(r['name']+': missing cards')
  return errors
 def export(self):
  errors=self.validate()
  if errors:raise ValueError('\n'.join(errors))
  target=self.game/'mods'/f'{self.manifest["id"]}.ygomod'
  for mid,(m,p) in self.installed().items():
   if mid==self.manifest['id'] and p!=target:raise ValueError('Mod with the same ID installed under a different filename: '+p.name)
  return n.export(self.project,target)

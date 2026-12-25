"""Native 0.2.67 project files, archive I/O, and card pool import."""
from pathlib import Path, PurePosixPath
import csv, io, json, re, sqlite3, urllib.request, uuid, zipfile, shutil, unicodedata, difflib, threading, time
ROOT=Path(__file__).resolve().parents[1]
MODS=ROOT/'mods'
from archive_limits import MAX_BYTES as MAX, MAX_FILES, check_limits
import game_paths
ID=re.compile(r'^[a-z0-9][a-z0-9_-]{1,39}$')
RACES={1<<i:n for i,n in enumerate(['Warrior','Spellcaster','Fairy','Fiend','Zombie','Machine','Aqua','Pyro','Rock','Winged Beast','Plant','Insect','Thunder','Dragon','Beast','Beast-Warrior','Dinosaur','Fish','Sea Serpent','Reptile','Psychic','Divine-Beast','Creator God','Wyrm','Cyberse'])}
ATTR={1<<i:n for i,n in enumerate(['EARTH','WATER','FIRE','WIND','LIGHT','DARK','DIVINE'])}
def read(p,default=None):
 return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else default
def save(p,obj):
 p.parent.mkdir(parents=True,exist_ok=True)
 tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp')
 tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 tmp.replace(p)
def slug(s):return re.sub(r'[^a-z0-9_]+','_',s.lower()).strip('_') or 'item'
def new_project(path,name):
 path=Path(path);path.mkdir(parents=True,exist_ok=True)
 if (path/'mod.json').exists():raise ValueError('Project already exists')
 mid=slug(name)[:22]+'_'+uuid.uuid4().hex[:12]
 m=dict(format=1,id=mid,name=name,version='1.0.0',game='0.2.67',requires=[],loadAfter=[],separateSave=True)
 save(path/'mod.json',m);return m
def manifest(path):
 m=read(path/'mod.json')
 if not isinstance(m,dict) or not ID.fullmatch(str(m.get('id',''))) or not m.get('name'):raise ValueError('Invalid native mod.json')
 for k in ('requires','loadAfter'):
  if not isinstance(m.get(k,[]),list) or any(not ID.fullmatch(str(x)) for x in m.get(k,[])):raise ValueError('Invalid '+k)
 return m
def safe_name(n):
 p=PurePosixPath(n)
 if not n or n.startswith('/') or '\\' in n or ':' in n or any(x in ('.','..','') for x in n.split('/')) or any(ord(c)<32 for c in n):raise ValueError('Unsafe archive path: '+n)
 return p
def zip_entries(file):
 with zipfile.ZipFile(file) as z:
  rows=[i for i in z.infolist() if not i.is_dir()]
  check_limits(len(rows),sum(i.file_size for i in rows),file.stat().st_size)
  out={}
  for i in rows:
   safe_name(i.filename)
   if i.filename in out:raise ValueError('Duplicate archive entry')
   if (i.external_attr>>16)&0o170000==0o120000:raise ValueError('Archive contains symlink')
   out[i.filename]=z.read(i)
  if 'mod.json' not in out:raise ValueError('Archive needs mod.json at root')
  return out
def unpack(file,target):
 rows=zip_entries(file);target=Path(target)
 if target.exists() and any(target.iterdir()):raise ValueError('Choose an empty directory')
 for name,data in rows.items():
  p=target/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
 return manifest(target)
def archive_name(rel,files,path):
 """The game always loads booster art from assets/packs/<id>.jpg. A transparent PNG is stored
 under that name (browsers decode it by content, transparency included); its .jpg twin is skipped."""
 m=re.fullmatch(r'assets/packs/([^/]+)\.png',rel)
 if m:return f'assets/packs/{m[1]}.jpg'
 return rel
OFFICIAL_MAX=99999999  # official cards have 8-digit passwords; the launcher fetches their pictures itself
def export_skip(rel):
 """Files a mod does not need to carry: pictures of official cards (cards/art/<8-digit id>), the editor's art crops."""
 parts=rel.split('/')
 if parts[0]=='reports' or rel.startswith('assets/artworks/'):return True
 m=re.fullmatch(r'cards/art/(\d+)\.(?:jpg|jpeg|png|webp)',rel,re.I)
 return bool(m and int(m[1])<=OFFICIAL_MAX)
def pack_picture(p,width=600):
 """Booster art for the mod: at most `width` pixels wide; JPEG unless it really uses transparency (then PNG)."""
 from PIL import Image
 try:
  with Image.open(p) as im:
   im.load();alpha=im.mode in ('RGBA','LA') or (im.mode=='P' and 'transparency' in im.info)
   if alpha:
    im=im.convert('RGBA');alpha=im.getchannel('A').getextrema()[0]<255
   if im.width>width:im=im.resize((width,round(im.height*width/im.width)),Image.Resampling.LANCZOS)
   out=io.BytesIO()
   if alpha:im.save(out,format='PNG',optimize=True)
   else:im.convert('RGB').save(out,format='JPEG',quality=88,optimize=True)
   data=out.getvalue()
   return data if len(data)<p.stat().st_size else p.read_bytes()
 except (OSError,ValueError):return p.read_bytes()
def export(path,target):
 manifest(path);target=Path(target)
 if target.resolve().is_relative_to(path.resolve()):raise ValueError('Export outside the project folder')
 files=[p for p in path.rglob('*') if p.is_file() and not p.is_symlink() and not p.name.endswith('.tmp') and not export_skip(p.relative_to(path).as_posix())]
 # A booster with a PNG drops its old JPEG: both would be stored as assets/packs/<id>.jpg.
 files=[p for p in files if not (p.suffix.lower()=='.jpg' and p.parent.relative_to(path).as_posix()=='assets/packs' and p.with_suffix('.png').is_file())]
 check_limits(len(files),sum(p.stat().st_size for p in files))
 for p in files:
  safe_name(p.relative_to(path).as_posix())
  if p.suffix=='.json':read(p)
 target.parent.mkdir(parents=True,exist_ok=True)
 tmp=target.with_suffix('.tmp')
 with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,allowZip64=False) as z:
  for p in files:
   rel=p.relative_to(path).as_posix()
   if rel.startswith('assets/packs/') and p.suffix.lower() in ('.png','.jpg','.jpeg'):z.writestr(archive_name(rel,files,path),pack_picture(p))
   else:z.write(p,archive_name(rel,files,path))
 try:check_limits(len(files),0,tmp.stat().st_size)
 except ValueError:tmp.unlink();raise
 tmp.replace(target)
 return target
def _version(v):
 return tuple(int(x) if x.isdigit() else 0 for x in re.split(r'[.-]',str(v or '0')))
def mod_index(game,project,problems=None):
 """The mods the project requires (and what they require), in load order. With a problems list, a missing or broken
 mod is reported there and the rest still load (the Mod Maker); without one it is an error (old editor, export)."""
 out={}
 def report(text):
  if problems is None:raise ValueError(text)
  problems.append(text)
 for f in sorted((game/'mods').glob('*')):
  if f.suffix.lower() not in ('.ygomod','.zip'):continue
  try:rows=zip_entries(f);m=json.loads(rows['mod.json'])
  except (ValueError,KeyError,OSError,zipfile.BadZipFile) as e:
   if problems is not None:continue  # not every file in mods/ is ours to judge
   raise
  mid=m['id']
  if mid in out:
   # Two files of one mod (e.g. the launcher's standard copy and a download): the newer version wins.
   if problems is None:raise ValueError('Duplicate mod ID in mods/: '+mid)
   if _version(m.get('version'))<=_version(out[mid][0].get('version')):continue
  out[mid]=(m,rows)
 current=manifest(project)
 seen=set();stack=[];result=[]
 def visit(mid):
  if mid in stack:return report('These mods need each other in a circle: '+' -> '.join(stack+[mid]))
  if mid in seen:return
  if mid==current['id']:return report('The mod cannot need itself.')
  if mid not in out:return report(f'The needed mod {mid} is not installed (put its .ygomod file into mods/ or remove it under Mod).')
  m,rows=out[mid];stack.append(mid)
  for dep in m.get('requires',[]):visit(dep)
  stack.pop();seen.add(mid);result.append((m,rows))
 for dep in current.get('requires',[]):visit(dep)
 return result
def pool(game,project):
 base={}
 for name in ('era-cards','custom-cards'):
  for c in read(game_paths.data_dir(game)/f'{name}.json',[]):base[int(c['id'])]=c
 for m,rows in mod_index(game,project):
  patch=json.loads(rows.get('cards/cards.json',b'{}'))
  for c in patch.get('add',[]):base[int(c['id'])]=c
 for c in read(project/'cards/cards.json',{}).get('add',[]):base[int(c['id'])]=c
 return base
def parse_list(path):
 text=path.read_text(encoding='utf-8-sig')
 if path.suffix.lower()=='.json':
  rows=json.loads(text)
  if isinstance(rows,dict):rows=rows.get('cards',[])
  if not isinstance(rows,list):raise ValueError('JSON needs an array or cards array')
  return [str(row.get('id') or row.get('name') or '') if isinstance(row,dict) else str(row) for row in rows]
 if path.suffix.lower()=='.csv':
  rows=list(csv.reader(io.StringIO(text)))
  if not rows:return []
  hdr=[x.strip().lower() for x in rows[0]]
  if any(k in hdr for k in ('id','card_id','passcode','name','card_name')):
   ix=next(hdr.index(k) for k in ('id','card_id','passcode','name','card_name') if k in hdr);rows=rows[1:]
  else:ix=0
  return [row[ix].strip() for row in rows if len(row)>ix and row[ix].strip()]
 return [x.strip() for x in text.splitlines() if x.strip() and not x.startswith(('#','!'))]
def local_catalog(game):
 allrows={}
 for filename in ('cards.cdb','cards-unofficial.cdb','cards-unofficial-new.cdb'):
  f=game/'runtime/expansions'/filename
  if not f.exists():continue
  with sqlite3.connect(f.as_uri()+'?mode=ro',uri=True) as db:
   db.row_factory=sqlite3.Row
   for row in db.execute('select datas.*, texts.name, texts.desc, '+','.join('texts.str'+str(i) for i in range(1,17))+' from datas join texts using(id)'):
    allrows.setdefault(row['id'],dict(row))
 return allrows
def card_type(t):
 if t&0x4000 or t&0x4000000 or t&0x1000000 or t&0x8000000 or t&0x40000000:return None # token, link, pendulum, skill
 if t&0x2000:return 'Synchro Monster'
 if t&0x800000:return 'XYZ Monster'
 if t&2:return 'Spell Card'
 if t&4:return 'Trap Card'
 if not t&1:return None
 for bit,name in [(0x40,'Fusion Monster'),(0x80,'Ritual Effect Monster' if t&0x20 else 'Ritual Monster'),(0x200000,'Flip Effect Monster'),(0x200,'Spirit Monster'),(0x400000,'Toon Monster'),(0x400,'Union Effect Monster'),(0x800,'Gemini Monster'),(0x20,'Effect Monster'),(0x10,'Normal Monster')]:
  if t&bit:return name
 return None
def make_card(row,engine):
 t=int(engine['type']);kind=card_type(t)
 if not kind:raise ValueError('Card type not supported by this modkit (Link, Pendulum, Token or Skill)')
 if kind=='Spell Card':race=next((v for bit,v in [(0x10000,'Quick-Play'),(0x20000,'Continuous'),(0x40000,'Equip'),(0x80000,'Field'),(0x80,'Ritual')] if t&bit),'Normal')
 elif kind=='Trap Card':race='Counter' if t&0x100000 else 'Continuous' if t&0x20000 else 'Normal'
 else:race=RACES.get(int(engine['race']),'')
 if not race:raise ValueError('Unknown engine race')
 return dict(id=int(row['id']),name=row['name'],desc=row['desc'],type=kind,race=race,attribute=ATTR.get(int(engine['attribute']),''),level=int(engine['level']),atk=int(engine['attack']),defense=int(engine['defense']),sets=[],strings=[row.get('str'+str(i)) or '' for i in range(1,17)],image=f"assets/cards/{row['id']}.jpg",data=engine)
def valid_image(path):
 try:
  from PIL import Image
  with Image.open(path) as im:im.verify()
  return True
 except (OSError,ValueError,ImportError,SyntaxError):return False
def get_image(url,path):
 if path.is_file() and valid_image(path):return
 req=urllib.request.Request(url,headers={'User-Agent':'YGO-Rogue-ModStudio/0.4'})
 with urllib.request.urlopen(req,timeout=20) as f:data=f.read(8*1024*1024+1)
 if len(data)>8*1024*1024 or not data.startswith(b'\xff\xd8\xff') or not valid_image(io.BytesIO(data)):raise ValueError('Invalid or incomplete JPEG response')
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_name(path.name+'.tmp');tmp.write_bytes(data);tmp.replace(path)
 # This importer deliberately downloads sequentially rather than hammering the image service.
 time.sleep(.25)
def find_full_image(game,project,cid):
 # A full card must have a plausible portrait aspect ratio; reject square art.
 from PIL import Image
 for root in (project/'cards/art',game_paths.art_dir(game)/'cards',game_paths.web_assets(game)/'cards',game_paths.art_dir(game)/'cards-thumb'):
  for ext in ('jpg','jpeg','png','webp'):
   p=root/f'{cid}.{ext}'
   if not p.is_file():continue
   try:
    with Image.open(p) as im:
     w,h=im.size
     if w>=60 and h>=90 and .60<=w/h<=.82 and valid_image(p):return p
   except (OSError,ValueError):pass
 return None

def write_jpeg(im,dest,quality=94):
 dest.parent.mkdir(parents=True,exist_ok=True)
 tmp=dest.with_name(dest.name+'.'+uuid.uuid4().hex+'.tmp')
 try:
  im.convert('RGB').save(tmp,format='JPEG',quality=quality,optimize=True)
  if not valid_image(tmp):raise ValueError('Generated image is invalid')
  tmp.replace(dest)
 finally:tmp.unlink(missing_ok=True)

def crop_card_art(source,dest):
 from PIL import Image
 with Image.open(source) as im:
  w,h=im.size
  if w<60 or h<90 or not .60<=w/h<=.82:raise ValueError('Source is not a recognizable full card image')
  # Same standard-card crop coordinates as the original tools/generate_art_crops.py.
  art=im.crop((round(w*.12),round(h*.192),round(w*.88),round(h*.70))).convert('RGB')
  art.thumbnail((512,512),Image.Resampling.LANCZOS)
  write_jpeg(art,dest)

def ensure_card_images(game,project,cid,images=True,cropped=True):
 import tempfile
 from PIL import Image
 errors=[];full=project/f'cards/art/{cid}.jpg';art=project/f'assets/artworks/{cid}.jpg'
 source=find_full_image(game,project,cid) if (images or cropped) else None
 if images and not valid_image(full):
  try:
   if source:
    with Image.open(source) as im:write_jpeg(im,full)
   else:get_image(f'https://images.ygoprodeck.com/images/cards/{cid}.jpg',full)
   source=find_full_image(game,project,cid)
   if source is None:raise ValueError('Full card image has an unexpected layout')
  except Exception as ex:errors.append({'id':cid,'kind':'card','reason':str(ex)})
 if cropped and not valid_image(art):
  # Prefer already available art; never replace a valid project crop.
  try:
   artworks=game_paths.art_dir(game)/'artworks';local=next((artworks/f'{cid}.{ext}' for ext in ('jpg','png','webp') if valid_image(artworks/f'{cid}.{ext}')),None)
   if local:
    with Image.open(local) as im:write_jpeg(im,art)
   else:get_image(f'https://images.ygoprodeck.com/images/cards_cropped/{cid}.jpg',art)
  except Exception as download_error:
   try:
    if source:crop_card_art(source,art)
    elif not images:
     # Obtain a temporary full card only for the crop; honor the Card images checkbox.
     with tempfile.TemporaryDirectory() as td:
      temp=Path(td)/f'{cid}.jpg';get_image(f'https://images.ygoprodeck.com/images/cards/{cid}.jpg',temp);crop_card_art(temp,art)
    else:raise ValueError('No valid full card image available for cropping')
   except Exception as fallback_error:errors.append({'id':cid,'kind':'cropped','reason':f'{download_error}; fallback: {fallback_error}'})
 return errors

# Names used in older video games, checked against the local catalogue before use.
HISTORICAL = {
 "Alkana Knight Joker":"Arcana Knight Joker", "Harpie's Brother":"Sky Scout", "Frog the Jam":"Slime Toad",
 "Summon Priest":"Summoner Monk", "Red-Eyes B. Dragon":"Red-Eyes Black Dragon", "Red-Eyes B. Chick":"Black Dragon's Chick",
 "B. Skull Dragon":"Black Skull Dragon", "F.G.D.":"Five-Headed Dragon", "Arms Hole":"Hidden Armory",
 "Amazon Archer":"Amazoness Archer", "Kinetic Soldier":"Cipher Soldier", "Marie the Fallen One":"Darklord Marie",
 "Nurse Reficule the Fallen One":"Darklord Nurse Reficule", "Big Core":"B.E.S. Big Core",
 "Machiners Defender":"Machina Defender", "Machiners Force":"Machina Force", "Machiners Sniper":"Machina Sniper", "Machiners Soldier":"Machina Soldier",
 "Flamvell Magical":"Flamvell Magician", "Flamvell Paun":"Flamvell Poun", "Guard of Flamvell":"Flamvell Guard",
 "Rancer Dragonute":"Lancer Dragonute", "Earth Giant Gaia Plate":"Gaia Plate the Earth Giant",
 "Fiend Roar Deity Raven":"Fabled Raven", "Blizzed, Guard of the Ice Barrier":"Blizzed, Defender of the Ice Barrier",
 "Soldier of Mist Valley":"Mist Valley Soldier", "Shaman of Mist Valley":"Mist Valley Shaman", "Thunder Bird of Mist Valley":"Mist Valley Thunderbird",
 "X-Saber Anapelera":"X-Saber Anu Piranha", "X-Saber Palomlo":"X-Saber Palomuro", "X-Saber Passiul":"X-Saber Pashuul",
 "Armityle the Chaos Phantom":"Armityle the Chaos Phantasm", "Worm Gurus":"Worm Gulse", "Worm Jeetrikups":"Worm Jetelikpse",
}
HISTORICAL.update({
 "Cliff the Trap Remover":"Dark Scorpion - Cliff the Trap Remover", "Double-Edge Sword Technique":"Double-Edged Sword Technique",
 "Hidden Book of Spell":"Hidden Spellbook", "Judgment of Pharaoh":"Judgment of the Pharaoh", "Mask of Remnant":"The Mask of Remnants",
 "Masked Beast Des Guardius":"Masked Beast Des Gardius", "Meteor B. Dragon":"Meteor Black Dragon", "Mystical Beast Serket":"Mystical Beast of Serket",
 "Tethys the Light Divine":"Tethys, Goddess of Light", "Red-Moon Baby":"Vampire Baby", "Makiu":"Makiu, the Magical Mist",
 "Pigeonholing Books of Spell":"Spellbook Organization", "Oscillo Hero #2":"Wattkid", "Dryad":"Doriado",
 "Swordsman from a Foreign Land":"Swordsman from a Distant Land", "Vampire Orchis":"Vampiric Orchis", "X-Saber Urz":"X-Saber Uruz",
 "Synchro Blast Wave":"Synch Blast Wave", "Synchronized Realm":"Synch Realm", "The Unchosen One":"The Unselected One", "Eternal Draught":"Eternal Drought",
 "Flamvell Urquizas":"Flamvell Uruquizas", "Divine Fowl King Alector":"Alector, Sovereign of Birds", "Armoroid Gaidengo":"Armoroid",
 "Cupid Kiss":"Cupid's Kiss", "Emperor Setem":"Emperor Sem"
})
HISTORICAL.update({'Allsword Commander Gatmuz': 'Commander Gottoms, Swordmaster', 'Ally Bomb': 'Ally Salvo', 'Black Magic Revival Casket': 'Dark Renewal', 'Bright Castle': 'Shine Palace', 'Cathedral of Nobles': 'Temple of the Kings', 'Cenozoic Fossil Knight - Skullger': 'Fossil Warrior Skull Bone', 'Crystal Counter': 'Counter Gem', 'Cyril, Monk of Dark World': 'Ceruli, Guru of Dark World', 'Declaration of Rebirth': 'Rebirth Judgment', 'Defender of the Sea': 'Sentinel of the Seas', 'Destiny Mind': 'D - Mind', 'Detonating': 'Detonate', 'Efflorescent Knight': 'Weathering Soldier', 'Ice Blast User Rice': 'Reese the Ice Mistress', 'Intoxicated Bug of the Ice Barrier': 'Numbing Grub in the Ice Barrier', 'Lord of Dark Summons': 'Dark Summoning Beast', 'Mechanical Spider': 'Karakuri Spider', 'Mesozoic Fossil Knight - Skullknight': 'Fossil Warrior Skull Knight', 'Null and Void': 'Muko', 'Paleozoic Fossil Dragon - Skullgeoth': 'Fossil Dragon Skullgios', 'Paleozoic Fossil Knight - Skullking': 'Fossil Warrior Skull King', "Philosopher's Stone - Sabatier": "Sabatiel - The Philosopher's Stone", 'Practitioner of the Ice Barrier': 'Cryomancer of the Ice Barrier', 'Ritual of Lithmus': 'Litmus Doom Ritual', 'Saber Slasher': 'Sword Slasher', 'Saurobeast Brachion': 'Sauropod Brachion', 'Swordsman Of Doom Lithmus': 'Litmus Doom Swordsman', 'Watchkeeper of Mist Valley': 'Mist Valley Watcher', 'Wind User of Mist Valley': 'Mist Valley Windmaster', 'Alchemic Kettle - Chaos Distill': 'Chaos Distill', 'Arcana Force XII - The Hanged Man': 'Arcana Force XII - The Hangman', 'Fog Palace': 'Fog Castle', 'Sacred Protective Barrier': 'Sacred Defense Barrier', 'Satellite Laser X-06S, Balsam': 'Satellite Laser Balsam'})
def normalized_name(value):
 return ''.join(c for c in unicodedata.normalize('NFKD',str(value)).casefold() if c.isalnum())
def engine_from_row(row):
 packed=int(row['setcode']) & ((1<<64)-1);level=int(row['level']);t=int(row['type'])
 return dict(code=int(row['id']),alias=int(row['alias']),setcodes=[(packed>>shift)&0xffff for shift in range(0,64,16) if (packed>>shift)&0xffff],type=t,level=level&255,attribute=int(row['attribute']),race=str(row['race']),attack=int(row['atk']),defense=0 if t&0x4000000 else int(row['def']),lscale=(level>>24)&255,rscale=(level>>16)&255,link_marker=int(row['def']) if t&0x4000000 else 0)
def set_names(game):
 p=game/'runtime/config/strings.conf';out={}
 if p.is_file():
  for line in p.read_text(encoding='utf8',errors='replace').splitlines():
   m=re.match(r'!setname 0x([0-9a-fA-F]+) (.+)',line.strip())
   if m:out[int(m[1],16)]=m[2].split('\t')[0].split('|')[0].strip()
 return out
class Resolver:
 def __init__(self,game,project,known,catalog):
  self.known=known;self.catalog=catalog;allcards={**catalog,**known};self.aliases={int(k):int(v) for k,v in read(game_paths.data_dir(game)/'card-aliases.json',{}).items()};self.aliases.update({i:int(c['alias']) for i,c in catalog.items() if c.get('alias')});self.aliases.update({i:int(c.get('data',{}).get('alias',0)) for i,c in known.items() if c.get('data',{}).get('alias')});self.aliases={i:j for i,j in self.aliases.items() if i in allcards and j in allcards and normalized_name(allcards[i]['name'])==normalized_name(allcards[j]['name']) and int(catalog.get(i,{}).get('type',known.get(i,{}).get('data',{}).get('type',0)))==int(catalog.get(j,{}).get('type',known.get(j,{}).get('data',{}).get('type',0)))};self.manual=read(project/'editor/card-name-mappings.json',{});self.names={}
  for i,c in {**catalog,**known}.items():self.names.setdefault(normalized_name(c['name']),set()).add(i)
  self.historical={normalized_name(k):v for k,v in HISTORICAL.items()}
 def canonical(self,i):
  seen=set()
  while i in self.aliases and i not in seen:seen.add(i);i=self.aliases[i]
  return i
 def resolve(self,entry):
  key=normalized_name(entry)
  if key in self.manual:return [int(self.manual[key])]
  if entry.isdigit() and (int(entry) in self.catalog or int(entry) in self.known or key not in self.names):return [int(entry)] # Explicit ID, except numeric card names such as 7.
  ids=self.names.get(key,set())
  if not ids and key in self.historical:ids=self.names.get(normalized_name(self.historical[key]),set())
  groups={}
  for i in ids:groups.setdefault(self.canonical(i),[]).append(i)
  return sorted(next((i for i in sorted(v) if i in self.known),k if k in self.catalog or k in self.known else min(v)) for k,v in groups.items())
 def suggestions(self,entry):
  matches=difflib.get_close_matches(normalized_name(entry),self.names.keys(),n=6,cutoff=.64)
  return list(dict.fromkeys(i for name in matches for i in sorted(self.names[name])))[:20]
def script_path(game,cid):
 for folder in ('official','unofficial','custom','goat','pre-errata',''):
  p=game/'runtime/script'/folder/f'c{cid}.lua'
  if p.is_file():return p
 return None
LANGUAGES=('ar','de','es','fr','it','ja','ko','pt','zh')
API_LANGUAGES=('de','fr','it','pt')
def translation_catalog(game):
 out={lang:{} for lang in LANGUAGES}
 for f in (game_paths.data_dir(game)/'i18n/cards').glob('*.json'):
  if f.stem in out:
   try:out[f.stem]=read(f,{})
   except (OSError,ValueError):pass
 # Optional user-provided EDOPro language CDBs: modloader/translations/<lang>.cdb
 for f in (game/'modloader/translations').glob('*.cdb'):
  if f.stem not in out:continue
  try:
   with sqlite3.connect(f.as_uri()+'?mode=ro',uri=True) as db:
    out[f.stem].update({str(i):[name,desc,list(strings)] for i,name,desc,*strings in db.execute('select id,name,desc,'+','.join('str'+str(i) for i in range(1,17))+' from texts')})
  except sqlite3.Error:pass
 return out
def fetch_translations(game,lang):
 if lang not in API_LANGUAGES:raise ValueError('Language not available from YGOPRODeck')
 p=game/'modloader/cache'/f'ygoprodeck-{lang}.json'
 if p.is_file():return read(p,{})
 req=urllib.request.Request(f'https://db.ygoprodeck.com/api/v7/cardinfo.php?language={lang}',headers={'User-Agent':'YGO-Rogue-ModStudio/0.4'})
 with urllib.request.urlopen(req,timeout=20) as f:raw=f.read(100*1024*1024+1)
 if len(raw)>100*1024*1024:raise ValueError('Translation response exceeds 100 MiB')
 rows=json.loads(raw)['data'];out={}
 for c in rows:
  if type(c.get('id'))==int and isinstance(c.get('name'),str) and isinstance(c.get('desc'),str):out[str(c['id'])]=[c['name'],c['desc']]
 if not out:raise ValueError('Empty translation catalogue')
 save(p,out);return out
def import_cards(game,project,source,images=True,cropped=False,era=None,progress=lambda s:None,translations=True,allow_local_scripts=True,alternate_prints=False,network_translations=True,preserve_report=False):
 known=pool(game,project);catalog=local_catalog(game);resolver=Resolver(game,project,known,catalog);canonical={resolver.canonical(i) for i in known}
 web=game_paths.web_dir(game);engine=read(game_paths.web_file('engine-data.json',web),{});scripts=read(game_paths.web_file('scripts.json',web),{});names=set_names(game);langs=translation_catalog(game) if translations else {}
 patch=read(project/'cards/cards.json',{'add':[]});patch.setdefault('add',[])
 report=dict(added=[],duplicates=[],unresolved=[],unsupported=[],image_errors=[],script_imports=[],translation_missing=[],translation_errors=[])
 own_ids={int(c['id']) for c in patch['add']};entries=parse_list(source)
 def download_art(cid):
  report['image_errors'].extend(ensure_card_images(game,project,cid,images,cropped))
 translation_ids=set()
 def translate(cid):
  if translations:translation_ids.add(cid)
 for ix,entry in enumerate(entries,1):
  entry=entry.strip()
  if not entry:continue
  if ix%20==0:progress(f'Importing {ix}/{len(entries)} — {entry}')
  ids=resolver.resolve(entry)
  if len(ids)!=1:report['unresolved'].append({'entry':entry,'candidates':ids,'suggestions':resolver.suggestions(entry) if not ids else []});continue
  cid=ids[0];identity=resolver.canonical(cid)
  if cid in known or (identity in canonical and not (alternate_prints and cid!=identity and entry.isdigit())):
   report['duplicates'].append(cid)
   if cid in own_ids:download_art(cid);translate(cid)
   continue
  row=catalog.get(cid)
  if not row:report['unsupported'].append({'id':cid,'entry':entry,'reason':'Missing local card database entry'});continue
  e=dict(engine.get(str(cid)) or engine_from_row(row))
  if cid!=identity and resolver.canonical(cid)==identity:
   base=engine.get(str(identity)) or (engine_from_row(catalog[identity]) if identity in catalog else {})
   if base:e['setcodes']=base.get('setcodes',e.get('setcodes',[]))
  try:c=make_card(row,e)
  except ValueError as ex:report['unsupported'].append({'id':cid,'entry':entry,'reason':str(ex)});continue
  t=int(e['type']);need_script=not (t&1 and t&0x10 and not t&0x20)
  if need_script and f'c{cid}.lua' not in scripts:
   src=script_path(game,cid)
   if not src and cid!=identity and f'c{identity}.lua' in scripts and allow_local_scripts:
    # Core supplies the current card ID through GetID; scripts hardcoding the original ID may need review.
    src_text=scripts[f'c{identity}.lua']
    if 'GetID()' not in src_text:report['unsupported'].append({'id':cid,'entry':entry,'reason':'Alternate print has no independently compatible script'});continue
    dest=project/'cards/scripts'/f'c{cid}.lua';dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(src_text,encoding='utf8');report['script_imports'].append(cid)
   elif src and allow_local_scripts:
    dest=project/'cards/scripts'/src.name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dest);report['script_imports'].append(cid)
   else:report['unsupported'].append({'id':cid,'entry':entry,'reason':'Missing bundled Lua script (local script unavailable or not allowed)'});continue
  if era is not None:c['era']=int(era)
  c['archetypes']=[names.get(int(code),f'0x{int(code):04x}') for code in e.get('setcodes',[])]
  patch['add'].append(c);known[cid]=c;canonical.add(identity);report['added'].append(cid);own_ids.add(cid)
  save(project/'cards/cards.json',patch);progress(f"Imported {ix}/{len(entries)} — {c['name']}")
  download_art(cid);translate(cid)
 save(project/'cards/cards.json',patch)
 if translations and translation_ids:
  for lang in LANGUAGES:
   rows=langs[lang];dest=project/'i18n'/f'{lang}.json';bundle=read(dest,{});translated=bundle.setdefault('cards',{});missing=[]
   if network_translations and lang in API_LANGUAGES and any(str(i) not in rows and str(resolver.canonical(i)) not in rows and str(i) not in translated for i in translation_ids):
    progress('Downloading '+lang+' translation catalogue (cached)')
    try:
     for k,v in fetch_translations(game,lang).items():rows.setdefault(k,v)
    except Exception as ex:report['translation_errors'].append({'language':lang,'reason':str(ex)})
   for cid in sorted(translation_ids):
    value=rows.get(str(cid)) or rows.get(str(resolver.canonical(cid)))
    if str(cid) not in translated and value:translated[str(cid)]=value
    if str(cid) not in translated:missing.append(cid)
   if translated:save(dest,bundle)
   if missing:report['translation_missing'].append({'language':lang,'ids':missing})
 if preserve_report:
  old=read(project/'reports/card-import.json',{});report['unresolved']=old.get('unresolved',[])+report['unresolved'];report['unsupported']=old.get('unsupported',[])+report['unsupported'];report['translation_missing']=([] if translations else old.get('translation_missing',[]))+report['translation_missing'];report['translation_errors']=([] if translations else old.get('translation_errors',[]))+report['translation_errors'];report['image_errors']=[r for r in old.get('image_errors',[]) if not ((images and r.get('kind')=='card' or cropped and r.get('kind')=='cropped') and r.get('id') in report['duplicates']+report['added'])]+report['image_errors']
 save(project/'reports/card-import.json',report)
 return report

def asset(project,source,kind):
 m=manifest(project);source=Path(source)
 if source.suffix.lower() not in ('.jpg','.jpeg','.png','.webp','.gif'):raise ValueError('Choose a supported image format')
 dest=Path('assets')/'mods'/m['id']/slug(kind)/(slug(source.stem)+'_'+uuid.uuid4().hex[:8]+source.suffix.lower())
 (project/dest).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,project/dest)
 return dest.as_posix()
def add_record(project,file,row,key='id'):
 p=project/file;data=read(p,{'add':[]})
 rows=data.setdefault('add',[]);rows[:]=[c for c in rows if c.get(key)!=row.get(key)];rows.append(row);save(p,data)

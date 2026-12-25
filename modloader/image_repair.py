"""Resolve actual card images and repair missing files without altering card definitions."""
from pathlib import Path
from io import BytesIO
import native as n
import game_paths

EXTS=('jpg','jpeg','png','webp')

def valid_full(source):
 if source is None:return False
 try:
  from PIL import Image
  if hasattr(source,'seek'):source.seek(0)
  with Image.open(source) as im:
   w,h=im.size
   if w<60 or h<90 or not .60<=w/h<=.82:return False
   im.load()
  return True
 except (OSError,ValueError,TypeError,SyntaxError,ImportError):return False
 finally:
  if hasattr(source,'seek'):source.seek(0)

def local_paths(game,project,cid):
 roots=[]
 if project:roots.append(project/'cards/art')
 art,web=game_paths.art_dir(game),game_paths.web_assets(game)
 roots.extend((art/'cards',web/'cards',game/'assets/assets/cards',art/'cards-thumb',web/'cards-thumb',game/'assets/assets/cards-thumb'))
 for folder in roots:
  for stem in dict.fromkeys((str(cid),f'{cid:08d}')):
   for ext in EXTS:
    p=folder/f'{stem}.{ext}'
    if p.is_file():yield p

def resolve(ws,cid):
 # Project override, dependency archive, then base/build files. Skip corrupt files.
 if ws.project:
  for p in local_paths(ws.game,ws.project,cid):
   if p.parent!=ws.project/'cards/art':continue
   if valid_full(p):return p
 if cid in ws.dependency_art:
  blob=ws.dependency_art[cid]
  if valid_full(BytesIO(blob)):return blob
 for p in local_paths(ws.game,None,cid):
  if valid_full(p):return p
 return None

def repair(ws,ids,progress=lambda s:None):
 from PIL import Image
 report={'repaired':[],'already_available':[],'image_errors':[]}
 own={int(c['id']) for c in ws.records('Cards')};game=ws.game;p=ws.project
 for ix,cid in enumerate(dict.fromkeys(ids),1):
  if cid not in ws.cards:continue
  progress(f'Repairing images {ix}/{len(ids)} — {ws.cards[cid]["name"]} ({cid})')
  source=resolve(ws,cid);base=ws.source.get(cid)=='Base game';full=(game_paths.art_dir(game)/'cards' if base else p/'cards/art')/f'{cid}.jpg'
  changed=False
  # Restore missing base originals, or supply an archive-level override for a missing mod image.
  if (base and not valid_full(full)) or (cid in own and not valid_full(full)) or source is None:
   try:
    if source is not None:
     with Image.open(BytesIO(source) if isinstance(source,bytes) else source) as im:n.write_jpeg(im,full)
    else:
     # Download into a temporary location; never leave an invalid full card behind.
     import tempfile
     with tempfile.TemporaryDirectory() as td:
      temp=Path(td)/f'{cid}.jpg';n.get_image(f'https://images.ygoprodeck.com/images/cards/{cid}.jpg',temp)
      if not valid_full(temp):raise ValueError('Downloaded file is not a valid full card image')
      with Image.open(temp) as im:n.write_jpeg(im,full)
    changed=True;source=full
   except Exception as e:report['image_errors'].append({'id':cid,'kind':'card','reason':str(e)})
  if base and source is not None and game_paths.web_assets(game).is_dir():
   web=game_paths.web_assets(game)/'cards'/f'{cid}.jpg'
   if not valid_full(web):
    try:
     with Image.open(BytesIO(source) if isinstance(source,bytes) else source) as im:
      im.thumbnail((288,420));n.write_jpeg(im,web)
     changed=True
    except Exception as e:report['image_errors'].append({'id':cid,'kind':'web card','reason':str(e)})
  if cid in own and not n.valid_image(p/f'assets/artworks/{cid}.jpg'):
   # Existing importer's online crop / full-card fallback; no card import or translations.
   errors=n.ensure_card_images(game,p,cid,False,True)
   report['image_errors'].extend(errors);changed=changed or not errors
  if changed:report['repaired'].append(cid)
  elif source is not None:report['already_available'].append(cid)
 n.save(p/'reports/image-repair.json',report)
 return report

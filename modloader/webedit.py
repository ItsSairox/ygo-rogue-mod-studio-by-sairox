"""Local, capability-token protected visual deck/booster editor. Writes via desktop callback, never arbitrary paths."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import json, secrets, threading, webbrowser, queue, io, logging
from collections import OrderedDict
import game_paths

class StudioHTTPServer(ThreadingHTTPServer):
 request_queue_size=128
 daemon_threads=True

 def handle_error(self,request,client_address):
  # Disconnects during resize/navigation are normal; report other failures.
  import sys
  if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):return
  logging.getLogger("studio.web").exception("Web editor request failed")
from studio_rules import RARITIES, rarity_weights
import studio_features as sf

class Session:
 def __init__(self,ws,mode,initial):
  self.ws=ws;self.mode=mode;self.initial=initial;self.token=secrets.token_urlsafe(24);self.results=queue.Queue();self.closed=False;self.thumbnails=OrderedDict();self.cache_lock=threading.Lock();self.image_slots=threading.BoundedSemaphore(8)
  cards=[]
  ultra=set()
  import native as n
  ultra.update(n.read(game_paths.data_dir(ws.game)/'champion-ultra.json',{}).get('cards',[]))
  ultra.update(int(i) for i,v in n.read(game_paths.data_dir(ws.game)/'collector-banlist.json',{}).get('limits',{}).items() if v==1)
  for i,c in ws.cards.items():
   cards.append(dict(id=i,name=c['name'],desc=c.get('desc',''),type=c.get('type',''),race=c.get('race',''),attribute=c.get('attribute',''),level=c.get('level',0),atk=c.get('atk',0),defense=c.get('defense',0),era=c.get('era',0),source=ws.source.get(i,''),archetypes=ws.archetypes(i),art=ws.has_art(i),weight=.252393 if i==190000050 else .65 if i in ultra else 1,extra=bool(int(c.get('data',{}).get('type',0))&(0x40|0x2000|0x800000))))
  self.cards={c['id']:c for c in cards};self.profiles={'native':sf.AI_DEFAULT};extra={}
  if getattr(ws,'project',None):
   self.profiles=sf.profiles(ws)
   if mode=='pack':extra=dict(decks=sf.project_decks(ws),covered=sf.coverage(ws,initial.get('pack_id')),identities=sf.identity_map(ws))
  self.payload=json.dumps(dict(mode=mode,initial=initial,cards=cards,ai_profiles=self.profiles,**extra),ensure_ascii=False).encode();self.page=Path(__file__).with_name('webedit.html').read_bytes();owner=self
  logger=logging.getLogger('studio.web')
  if not logger.handlers:
   try:
    handler=logging.FileHandler(Path(__file__).with_name('web-editor.log'),encoding='utf8');handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'));logger.addHandler(handler);logger.setLevel(logging.INFO)
   except OSError:pass
  logger.info('Opened %s session (%s cards)',mode,len(cards))
  class H(BaseHTTPRequestHandler):
   def log_message(self,*a):pass
   def ok(self):return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}' and self.path.startswith('/'+owner.token+'/')
   def reply(self,code,content,typ,cache=False):
    self.send_response(code);self.send_header('Content-Type',typ);self.send_header('Cache-Control','private, max-age=3600' if cache else 'no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content)
   def do_GET(self):
    if not self.ok():return self.send_error(403)
    path=urlsplit(self.path).path.removeprefix('/'+owner.token+'/')
    if path=='':return self.reply(200,owner.page,'text/html; charset=utf-8')
    if path=='data':return self.reply(200,owner.payload,'application/json')
    if path=='status':return self.reply(200,b'{"ok":true}','application/json')
    if path.startswith('art/'):
     try:i=int(path.split('/')[1]);assert i in owner.cards;from PIL import Image
     except (ValueError,AssertionError,ImportError):return self.send_error(404)
     try:
      with owner.cache_lock:
       blob=owner.thumbnails.get(i)
       if blob is not None:owner.thumbnails.move_to_end(i)
      if blob is None:
       with owner.image_slots:
        with Image.open(owner.ws.card_art(i)) as im:
         im.thumbnail((260,380));b=io.BytesIO();im.convert('RGB').save(b,'JPEG',quality=84);blob=b.getvalue()
       with owner.cache_lock:
        owner.thumbnails[i]=blob;owner.thumbnails.move_to_end(i)
        while len(owner.thumbnails)>512:owner.thumbnails.popitem(last=False)
      return self.reply(200,blob,'image/jpeg',cache=True)
     except (OSError,ValueError,TypeError) as e:
      logger.warning('Image %s could not be opened: %s',i,type(e).__name__);return self.send_error(404)
    self.send_error(404)
   def do_POST(self):
    if not self.ok() or self.path!='/'+owner.token+'/save' or self.headers.get('Origin')!=f'http://127.0.0.1:{self.server.server_port}':return self.send_error(403)
    try:
     size=int(self.headers.get('Content-Length',0));assert 0<size<=2_000_000
     data=json.loads(self.rfile.read(size));owner.validate(data)
     if owner.closed:raise ValueError('Session ended')
     response=queue.Queue();owner.results.put((data,response));ok,msg=response.get(timeout=180)
     logger.info("Save result: %s", "OK" if ok else "rejected")
     self.reply(200 if ok else 400,json.dumps({'ok':ok,'message':msg}).encode(),'application/json')
    except queue.Empty:self.reply(503,b'{"ok":false,"message":"Save confirmation timed out. Check the desktop project before retrying."}','application/json')
    except (ValueError,TypeError,KeyError,AssertionError) as e:self.reply(400,json.dumps({'ok':False,'message':str(e) or 'Invalid payload'}).encode(),'application/json')
  self.server=StudioHTTPServer(('127.0.0.1',0),H);self.url=f'http://127.0.0.1:{self.server.server_port}/{self.token}/';threading.Thread(target=self.server.serve_forever,daemon=True).start()
 def validate(self,d):
  if not isinstance(d,dict) or not isinstance(d.get('name'),str) or not d['name'].strip() or len(d['name'])>150:raise ValueError('Name required (max 150 characters)')
  if self.mode=='deck':
   from collections import Counter
   if d.get('ai_profile','native') not in getattr(self,'profiles',{'native':{}}):raise ValueError('Unknown AI profile')
   sections=d['sections'];assert set(sections)=={'main','extra','side'}
   for zone,limit in [('main',60),('extra',15),('side',15)]:
    ids=sections[zone];assert isinstance(ids,list) and len(ids)<=limit
    if any(type(i)!=int or i not in self.cards for i in ids):raise ValueError('Unknown card')
    if zone!='side' and any(self.cards[i]['extra']!=(zone=='extra') for i in ids):raise ValueError('Card in wrong deck section')
   if not sections['main']:raise ValueError('Main Deck is empty')
   if max(Counter(self.cards[i]['name'].casefold() for i in sum(sections.values(),[])).values(),default=0)>3:raise ValueError('Maximum three copies per card name')
  else:
   assert type(d['era'])==int and d['era']>=0
   assert type(d['draft_only'])==bool
   assert type(d.get('character_booster',False))==bool
   rows=d['entries'];assert isinstance(rows,list) and len(rows)<=20000
   seen=set();names=set();common=rare=0
   for row in rows:
    i=row['id'];assert type(i)==int and i in self.cards and i not in seen;seen.add(i);names.add(self.cards[i]['name'].casefold())
    assert row['rarity'] in RARITIES
    assert type(row['weight']) in (int,float) and .0001<=row['weight']<=10000
    if row['rarity']=='Common':common+=1
    else:rare+=1
   weights=rarity_weights(d['rarity_draw_weights'])
   if len(names)<9:raise ValueError('At least nine different card names are required')
   if not any(weights[r['rarity']]>0 for r in rows):raise ValueError('At least one populated rarity needs a positive weight')
   if not any((not d['draft_only'] or r['rarity']=='Common') and not self.cards[r['id']]['extra'] and self.cards[r['id']]['type'].endswith('Monster') and self.cards[r['id']]['type'] not in ('Ritual Monster','Ritual Effect Monster','Synchro Monster','XYZ Monster') and 1<=self.cards[r['id']]['level']<=4 and 'cannot be normal summoned' not in self.cards[r['id']]['desc'].lower() for r in rows):raise ValueError('Pack needs at least one playable starter monster')
 def launch(self):webbrowser.open(self.url)
 def stop(self):
  self.closed=True;threading.Thread(target=lambda:(self.server.shutdown(),self.server.server_close()),daemon=True).start()

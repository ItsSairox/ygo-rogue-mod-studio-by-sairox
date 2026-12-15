"""Local HTTP regression checks, run: python modloader/test_web048.py."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from PIL import Image
from studio_rules import DEFAULT_WEIGHTS
from webedit import Session
import json, threading, time

def run():
 with TemporaryDirectory() as td:
  class WS:
   game=Path(td);cards={i:{'name':f'Card {i}','type':'Normal Monster','level':4} for i in range(1,151)};source={}
   def archetypes(self,i):return []
   def has_art(self,i):return True
   def card_art(self,i):return self.game/'card.jpg'
  ws=WS();Image.new('RGB',(288,420),'red').save(ws.game/'card.jpg')
  data={'name':'Test','era':1,'draft_only':False,'entries':[{'id':i,'rarity':'Common','weight':1} for i in range(1,10)],'rarity_draw_weights':dict(DEFAULT_WEIGHTS)}
  s=Session(ws,'pack',data);saved=[]
  def consumer():
   for _ in range(2):
    row,q=s.results.get(timeout=15);saved.append(row);q.put((True,'Saved'))
  t=threading.Thread(target=consumer,daemon=True);t.start()
  def get(path):
   with urlopen(s.url+path,timeout=15) as r:return r.read(),r.headers
  def save():
   req=Request(s.url+'save',data=json.dumps(data).encode(),headers={'Origin':s.url.rstrip('/').rsplit('/',1)[0],'Content-Type':'application/json'})
   with urlopen(req,timeout=15) as r:return json.load(r)
  try:
   assert b'Export draft' in get('')[0]
   assert json.loads(get('status')[0])['ok']
   with ThreadPoolExecutor(max_workers=48) as pool:
    images=[pool.submit(get,f'art/{i}') for i in range(1,101)]
    post=pool.submit(save)
    for f in images:
     blob,headers=f.result();assert blob[:2]==b'\xff\xd8';assert 'max-age' in headers['Cache-Control']
    assert post.result()['ok']
   assert save()['ok'];assert len(saved)==2
   assert len(s.thumbnails)==100
   assert json.loads(get('status')[0])['ok']
   try:get('art/999')
   except HTTPError as e:assert e.code==404
   else:raise AssertionError('Unknown image accepted')
   print('PASS: 100 concurrent image requests (48 workers), cache, simultaneous save, second save, session status, unknown image')
  finally:s.stop();t.join(timeout=1)
if __name__=='__main__':run()

"""Chromium startup-guard test using actual launcher HTTP responses relayed by Playwright.
The final game module is a fixture after verification. Not a full game boot or SW integration test.
"""
import json, os, tempfile, threading
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from playwright.sync_api import sync_playwright
import launcher

GAME=Path(os.environ.get('YGO_TEST_GAME',Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as td:
 web=Path(td)
 for name in ('index.html','mobile.js','mobile.css','startup-status.js','animation-speed.js','frame-cap.js','reward-slots.js'):
  (web/name).write_bytes((GAME/'android/web'/name).read_bytes())
 files={p.name:p.read_text(encoding='utf8') for p in GAME.glob('*.py')}
 files['mobile_backend.py']=(GAME/'android/mobile_backend.py').read_text(encoding='utf8')
 (web/'campaign-files.json').write_text(json.dumps(files),encoding='utf8')
 with patch.object(launcher,'WEB',web):
  server=ThreadingHTTPServer(('127.0.0.1',0),launcher.Handler)
  t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
  base=f'http://127.0.0.1:{server.server_port}'
  try:
   with sync_playwright() as pw:
    opts={'headless':True,'args':['--no-sandbox','--disable-dev-shm-usage']}
    if os.environ.get('CHROMIUM'):opts['executable_path']=os.environ['CHROMIUM']
    b=pw.chromium.launch(**opts)
    def run(stale=False,old_worker=False):
     ctx=b.new_context(service_workers='block');pg=ctx.new_page();errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
     # Scope-specific registration behavior, including the still-controlled retry branch.
     if old_worker:ctx.add_init_script("Object.defineProperty(navigator,'serviceWorker',{value:{controller:location.pathname.includes('studio-game')?{}:null,getRegistrations:async()=>[{scope:location.origin+'/',unregister:async()=>{localStorage.setItem('test-unregistered','1');return true}},{scope:location.origin+'/unrelated/',unregister:async()=>{localStorage.setItem('wrong-worker','1');return true}}]}})")
     def route(r):
      req=r.request;u=urlsplit(req.url);p=u.path
      if p=='/mobile.js' and req.resource_type=='script':
       r.fulfill(status=200,content_type='text/javascript',body='document.documentElement.dataset.fixtureGameStarted="yes";');return
      if stale and p=='/mobile.css' and req.resource_type=='fetch':
       r.fulfill(status=200,content_type='text/css',body='/* old cached CSS */');return
      if p.startswith('/assets/') or p.startswith('/textures/'):
       r.fulfill(status=200,content_type='image/svg+xml',body='<svg xmlns="http://www.w3.org/2000/svg"/>');return
      try:
       with urlopen(base+p+('?' +u.query if u.query else ''),timeout=10) as res:
        r.fulfill(status=res.status,headers=dict(res.headers),body=res.read())
      except Exception:r.fulfill(status=404,body='Not available in fixture')
     pg.route('**/*',route)
     pg.goto('http://studio.test'+launcher.START_PATH)
     pg.locator('#studio-launch').wait_for();pg.wait_for_function("!document.getElementById('studio-launch').disabled")
     assert 'Server verified: '+launcher.STUDIO_VERSION in pg.locator('#studio-launch-report').inner_text()
     pg.evaluate("localStorage.setItem('shadow-run-mobile','save-fixture')")
     pg.locator('#studio-launch').click()
     if stale or old_worker:
      pg.wait_for_function("document.getElementById('loading-status')?.textContent.includes('Launch blocked:')")
      message=pg.locator('#loading-status').inner_text()
      assert ('Stale or unavailable resource' if stale else 'old offline worker still controls') in message,message
      assert pg.evaluate("document.documentElement.dataset.fixtureGameStarted") is None
      if old_worker:assert pg.evaluate("localStorage.getItem('test-unregistered')")=='1' and pg.evaluate("localStorage.getItem('wrong-worker')") is None
     else:
      pg.wait_for_function("document.documentElement.dataset.fixtureGameStarted==='yes'")
      assert pg.locator('#studio-verified-badge').inner_text()=='Studio '+launcher.STUDIO_VERSION+' · verified'
      assert pg.evaluate("document.documentElement.dataset.studioVerified")==launcher.STUDIO_VERSION
     assert pg.evaluate("localStorage.getItem('shadow-run-mobile')")=='save-fixture'
     assert not errors,errors
     ctx.close()
    run();run(stale=True);run(old_worker=True);b.close();print('PASS: new start page, verified module launch, stale resource blocked, worker retry blocked, save origin retained; browser relay and mock worker')
  finally:server.shutdown();server.server_close();t.join()

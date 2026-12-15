"""Verify the new launch path through the real HTTP handler and a browser fixture.
The browser fixture stubs only the final game entrypoint, not the guard. No real saves touched.
"""
import json, os, tempfile, threading, unittest
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from unittest.mock import patch
import launcher

GAME=Path(os.environ.get('YGO_TEST_GAME',Path(__file__).resolve().parents[1]))

class LaunchTest(unittest.TestCase):
 def test_http(self):
  # The source release has no generated bundle until the first build. Use its exact Python modules.
  with tempfile.TemporaryDirectory() as td:
   web=Path(td)
   for name in ('index.html','mobile.js','mobile.css','reward-slots.js'):
    (web/name).write_bytes((GAME/'android/web'/name).read_bytes())
   files={p.name:p.read_text(encoding='utf8') for p in GAME.glob('*.py')}
   files['mobile_backend.py']=(GAME/'android/mobile_backend.py').read_text(encoding='utf8')
   (web/'campaign-files.json').write_text(json.dumps(files),encoding='utf8')
   with patch.object(launcher,'WEB',web):
    server=launcher.StudioServer(('127.0.0.1',0),launcher.Handler)
    t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
     def get(path):
      with urlopen(base+path,timeout=10) as r:
       self.assertEqual(r.headers['X-YGO-Studio'],launcher.STUDIO_VERSION)
       self.assertEqual(r.headers['Cache-Control'],'no-store')
       return r.read().decode()
     self.assertEqual(launcher.probe_server(server)['launch_id'],server.launch_id)
     for path in launcher.START_ALIASES:self.assertIn('Start verified modded game',get(path))
     with self.assertRaises(HTTPError) as error:get('/nonexistent-studio-page')
     self.assertEqual(error.exception.code,404);self.assertIn(server.launch_id,error.exception.read().decode())
     with self.assertRaises(OSError):launcher.StudioServer(('127.0.0.1',server.server_port),launcher.Handler)
     start=get(launcher.START_PATH);self.assertIn('Start verified modded game',start)
     game=get(launcher.GAME_PATH);self.assertIn('data-entry="mobile.js?v=studio-'+launcher.STUDIO_VERSION,game)
     self.assertNotIn('<script type="module" src="mobile.js',game)
     self.assertIn('getRegistrations',get('/studio-start.js'))
     self.assertIn('Foil check · Studio '+launcher.STUDIO_VERSION,get('/mobile.js'))
     self.assertIn('.studio-foil-layer{',get('/mobile.css'))
     self.assertIn('export function foilLayer',get('/studio-foils.js'))
     patched=json.loads(get('/campaign-files.json'));self.assertIn('studio_foils.py',patched)
     self.assertIn('studioFoilProtocol=2',patched['mobile_backend.py'])
     status=json.loads(get('/__ygomod/status'));self.assertEqual(status['game_page'],launcher.GAME_PATH)
    finally:server.shutdown();server.server_close();t.join()

if __name__=='__main__':unittest.main()

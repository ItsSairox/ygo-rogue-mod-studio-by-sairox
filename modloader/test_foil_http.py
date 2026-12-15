"""HTTP regression: test the actual launcher handler, not a separately inlined stylesheet."""
import json, tempfile, threading, unittest
from pathlib import Path
from urllib.request import urlopen
from http.server import ThreadingHTTPServer
from unittest.mock import patch
import launcher

class FoilHTTPTest(unittest.TestCase):
    def test_delivery(self):
        root=Path(__file__).resolve().parents[1]
        # Installed game path, or explicit test fixture set by caller.
        import os
        game=Path(os.environ.get('YGO_TEST_GAME',root))
        web=game/'android/web'
        self.assertTrue((web/'mobile.css').is_file(),web)
        with patch.object(launcher,'WEB',web):
            server=ThreadingHTTPServer(('127.0.0.1',0),launcher.Handler)
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            base=f'http://127.0.0.1:{server.server_port}'
            try:
                def get(name,typ):
                    with urlopen(base+'/'+name,timeout=10) as r:
                        self.assertEqual(r.status,200)
                        self.assertEqual(r.headers.get_content_type(),typ)
                        self.assertEqual(r.headers['Cache-Control'],'no-store')
                        return r.read().decode('utf-8')
                index=get('?studio='+launcher.STUDIO_VERSION,'text/html')
                self.assertIn('mobile.css?v=studio-'+launcher.STUDIO_VERSION,index)
                self.assertIn('mobile.js?v=studio-'+launcher.STUDIO_VERSION,index)
                css=get('mobile.css?v=studio-'+launcher.STUDIO_VERSION,'text/css')
                self.assertIn('.studio-foil-layer{',css)
                self.assertIn('studio-foil-circuit.svg',css)
                self.assertIn('studio-foil-galaxy',css)
                self.assertIn('<svg',get('studio-foil-galaxy.svg','image/svg+xml'))
                self.assertIn('export function foilLayer',get('studio-foils.js','text/javascript'))
                self.assertIn('<svg',get('studio-foil-circuit.svg','image/svg+xml'))
                for name in launcher.TRANSFORMED:
                    if name.endswith('.js'):get(name+'?v=reward-persistent-1','text/javascript')
                status=json.loads(get('__ygomod/status','application/json'))
                self.assertEqual(status['studio'],launcher.STUDIO_VERSION)
                self.assertEqual(status['foil_protocol'],2)
            finally:
                server.shutdown();server.server_close();t.join()

if __name__=='__main__':unittest.main()

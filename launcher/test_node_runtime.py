"""game_update.ensure_node: the launcher fetches a portable Node.js when the game build needs one (no network: fakes)."""
import hashlib, io, json, os, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent))
import game_update as gu

VERSION, NAME = 'v26.1.0', 'node-v26.1.0-win-x64.zip'


def node_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('node-v26.1.0-win-x64/node.exe', b'MZ fake node')
        z.writestr('node-v26.1.0-win-x64/npm.cmd', b'@echo off')
    return buf.getvalue()


class EnsureNode(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / 'node'
        self.zip = node_zip()
        self.sha = hashlib.sha256(self.zip).hexdigest()
        self.path = os.environ.get('PATH', '')

    def tearDown(self):
        os.environ['PATH'] = self.path
        self.tmp.cleanup()

    def fetch_text(self, url, limit=0):
        if url.endswith('index.json'):
            return json.dumps([{'version': 'v27.0.0', 'lts': False, 'files': ['win-x64-zip']},
                               {'version': VERSION, 'lts': 'Lithium', 'files': ['win-x64-zip']}])
        return f'{"0" * 64}  node-v26.1.0-x64.msi\n{self.sha}  {NAME}\n'

    def download(self, url, target, limit, progress=None):
        self.assertTrue(url.endswith(f'/{VERSION}/{NAME}'), url)
        Path(target).write_bytes(self.zip)
        return len(self.zip)

    def run_ensure(self):
        with mock.patch('shutil.which', return_value=None), mock.patch.object(gu, '_windows', return_value=True), \
                mock.patch.object(gu, '_fetch_text', self.fetch_text), mock.patch.object(gu, '_download', self.download):
            return gu.ensure_node(out=lambda *_: None, home=self.home)

    def test_node_on_path_needs_nothing(self):
        with mock.patch('shutil.which', return_value='C:/node/node.exe'):
            self.assertIsNone(gu.ensure_node(out=lambda *_: None, home=self.home))
        self.assertFalse(self.home.exists())

    def test_downloads_latest_lts_and_puts_it_on_path(self):
        self.assertEqual(self.run_ensure(), self.home)
        self.assertEqual((self.home / 'node.exe').read_bytes(), b'MZ fake node')
        self.assertEqual(os.environ['PATH'].split(os.pathsep)[0], str(self.home))
        self.assertFalse(self.home.with_name('node.download').exists())

    def test_second_start_reuses_the_download(self):
        self.run_ensure()
        os.environ['PATH'] = self.path
        with mock.patch.object(gu, '_download', side_effect=AssertionError('downloaded again')):
            self.assertEqual(self.run_ensure(), self.home)

    def test_checksum_mismatch_is_refused(self):
        self.sha = '1' * 64
        with self.assertRaisesRegex(gu.GameUpdateError, 'checksum'):
            self.run_ensure()
        self.assertFalse(self.home.exists())

    def test_other_systems_get_a_clear_message(self):
        with mock.patch('shutil.which', return_value=None), mock.patch.object(gu, '_windows', return_value=False):
            with self.assertRaisesRegex(gu.GameUpdateError, 'nodejs.org'):
                gu.ensure_node(out=lambda *_: None, home=self.home)


if __name__ == '__main__':
    unittest.main()

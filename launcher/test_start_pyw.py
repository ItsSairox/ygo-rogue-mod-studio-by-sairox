"""YGO-Rogue-Launcher.pyw, the start without the exe for PCs with Smart App Control (no network: fake downloads)."""
import importlib.machinery, importlib.util, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader('start_pyw', str(HERE / 'YGO-Rogue-Launcher.pyw'))  # .pyw: no default loader
spec = importlib.util.spec_from_loader('start_pyw', loader)
start = importlib.util.module_from_spec(spec)
spec.loader.exec_module(start)


class FetchSource(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name) / 'YGO-Rogue-Launcher-Dateien'
        self.urls = []

    def tearDown(self):
        self.tmp.cleanup()

    def get(self, url, limit=0):
        self.urls.append(url)
        return url.encode()

    def test_downloads_every_file_of_the_release(self):
        self.assertEqual(start.fetch_source(self.cache, self.get, 'v1.0.0'), 'v1.0.0')
        for f in start.FILES:
            self.assertTrue((self.cache / f).is_file(), f)
            self.assertIn('/v1.0.0/' + f, (self.cache / f).read_text())
        self.assertTrue((self.cache / 'launcher/ygo_launcher.py').is_file())
        self.assertTrue((self.cache / 'modloader/update_studio.py').is_file())

    def test_same_release_is_not_downloaded_again(self):
        start.fetch_source(self.cache, self.get, 'v1.0.0')
        self.urls.clear()
        self.assertEqual(start.fetch_source(self.cache, self.get, 'v1.0.0'), 'v1.0.0')
        self.assertEqual(self.urls, [])

    def test_new_release_replaces_the_copy(self):
        start.fetch_source(self.cache, self.get, 'v1.0.0')
        self.assertEqual(start.fetch_source(self.cache, self.get, 'v1.1.0'), 'v1.1.0')
        self.assertIn('/v1.1.0/', (self.cache / 'launcher/ygo_launcher.py').read_text())

    def test_failed_download_keeps_the_old_copy(self):
        start.fetch_source(self.cache, self.get, 'v1.0.0')

        def broken(url, limit=0):
            raise OSError('offline')
        self.assertEqual(start.fetch_source(self.cache, broken, 'v1.1.0'), 'v1.0.0')
        self.assertIn('/v1.0.0/', (self.cache / 'launcher/ygo_launcher.py').read_text())

    def test_no_copy_and_no_download(self):
        def broken(url, limit=0):
            raise OSError('offline')
        self.assertIsNone(start.fetch_source(self.cache, broken, 'v1.0.0'))


class Launcher(unittest.TestCase):
    def test_launcher_files_are_all_downloaded(self):
        """Every launcher module ygo_launcher.py imports must be in FILES, or the source start fails."""
        import re
        names = set()
        for path in HERE.glob('*.py'):
            if path.name.startswith(('test_', 'build_')):
                continue
            names.add(f'launcher/{path.name}')
        self.assertEqual(names - set(start.FILES), set())
        self.assertIn('modloader/update_studio.py', start.FILES)
        self.assertTrue(re.search(r"^LAUNCHER_VERSION = ", (HERE / 'ygo_launcher.py').read_text(), re.M))


if __name__ == '__main__':
    unittest.main()

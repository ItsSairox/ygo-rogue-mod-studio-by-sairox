"""Standard mods, card pictures and patch notes of the launcher (no network: everything comes from a local folder)."""
import hashlib, io, json, sys, tempfile, time, unittest, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import card_images, news, standard_mods


def ygomod(mod_id, version, cards=(), own_art=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('mod.json', json.dumps({'id': mod_id, 'version': version}))
        z.writestr('cards/cards.json', json.dumps({'add': [{'id': c} for c in cards]}))
        for c in own_art:
            z.writestr(f'cards/art/{c}.jpg', b'x')
    return buf.getvalue()


def jpeg(w=813, h=1185):
    from PIL import Image
    out = io.BytesIO()
    Image.new('RGB', (w, h), (90, 40, 20)).save(out, 'JPEG')
    return out.getvalue()


class StandardMods(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.files = {}

    def compat(self, version='1.0.0'):
        data = ygomod('gx', version)
        self.files['gx.ygomod'] = data
        return {'games': {'0.2.63': {'studio': '0.7.0', 'mods': [
            {'id': 'gx', 'name': 'GX', 'version': version, 'asset': 'gx.ygomod', 'sha256': hashlib.sha256(data).hexdigest()}]}}}

    def get(self, url, limit):
        return self.files[url.rsplit('/', 1)[1]]

    def sync(self, compat, **kw):
        return standard_mods.sync(self.tmp, compat, '0.2.63', lambda e: 'x/' + e['asset'], self.get, out=lambda *_: None, **kw)

    def test_install_update_and_keep_deleted(self):
        self.assertEqual(self.sync(self.compat('1.0.0')), ['gx'])
        self.assertEqual(self.sync(self.compat('1.0.0')), [])                    # current: nothing to do
        self.assertEqual(self.sync(self.compat('1.1.0')), ['gx'])                # newer: replaced
        self.assertEqual(standard_mods.mod_version(self.tmp / 'mods/gx.ygomod'), '1.1.0')
        (self.tmp / 'mods/gx.ygomod').unlink()
        self.assertEqual(self.sync(self.compat('1.2.0')), [])                    # the player deleted it: stays deleted
        self.assertEqual(self.sync(self.compat('1.2.0'), restore=('gx',)), ['gx'])

    def test_players_own_newer_file_is_kept(self):
        (self.tmp / 'mods').mkdir()
        (self.tmp / 'mods/gx.ygomod').write_bytes(ygomod('gx', '2.0.0'))
        self.assertEqual(self.sync(self.compat('1.1.0')), [])
        self.assertEqual(standard_mods.mod_version(self.tmp / 'mods/gx.ygomod'), '2.0.0')

    def test_older_file_is_updated_and_bad_checksum_refused(self):
        (self.tmp / 'mods').mkdir()
        (self.tmp / 'mods/gx.ygomod').write_bytes(ygomod('gx', '0.9.0'))
        compat = self.compat('1.1.0')
        compat['games']['0.2.63']['mods'][0]['sha256'] = '0' * 64
        self.assertEqual(self.sync(compat), [])
        self.assertEqual(standard_mods.mod_version(self.tmp / 'mods/gx.ygomod'), '0.9.0')
        self.assertEqual(self.sync(self.compat('1.1.0')), ['gx'])


class CardImages(unittest.TestCase):
    def test_downloads_only_official_cards_without_own_art(self):
        root = Path(tempfile.mkdtemp())
        (root / 'mods').mkdir()
        (root / 'mods/a.ygomod').write_bytes(ygomod('a', '1', cards=[89631139, 12345678, 511000046, 46986415], own_art=[12345678]))
        (root / 'android/web/assets/cards').mkdir(parents=True)
        (root / 'android/web/assets/cards/46986415.jpg').write_bytes(b'already')
        self.assertEqual(card_images.missing(root), [89631139])
        asked = []
        res = card_images.fetch(root, out=lambda *_: None, get=lambda url: asked.append(url) or jpeg())
        self.assertEqual(res, {'downloaded': 1, 'failed': []})
        self.assertEqual(asked, ['https://images.ygoprodeck.com/images/cards/89631139.jpg'])
        from PIL import Image
        self.assertEqual(Image.open(root / 'android/web/assets/cards/89631139.jpg').size, (288, 420))
        self.assertTrue((root / 'android/web/assets/cards-thumb/89631139.jpg').is_file())
        self.assertEqual(card_images.missing(root), [])

    def test_failed_pictures_wait_a_week(self):
        root = Path(tempfile.mkdtemp())
        (root / 'mods').mkdir()
        (root / 'mods/a.ygomod').write_bytes(ygomod('a', '1', cards=[89631139]))

        def fail(url):
            raise OSError('offline')
        self.assertEqual(card_images.fetch(root, out=lambda *_: None, get=fail)['failed'], [89631139])
        self.assertEqual(card_images.missing(root), [])
        self.assertEqual(card_images.missing(root, now=time.time() + card_images.RETRY_AFTER + 1), [89631139])


class News(unittest.TestCase):
    def test_load_and_media_from_a_local_folder(self):
        src, root = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        (src / 'news.json').write_text(json.dumps({'releases': [{'version': '0.6.1'}, {'version': '0.7.0', 'blocks': [{'media': 'foils.gif'}]}]}))
        (src / 'news-0.7.0-foils.gif').write_bytes(b'GIF89a')
        import urllib.request

        def get(url, limit):
            with urllib.request.urlopen(url) as r:
                return r.read(limit)
        releases = news.load(root, 'x/y', str(src), get)
        self.assertEqual([r['version'] for r in releases], ['0.7.0', '0.6.1'])
        path = news.media(root, 'x/y', str(src), get, '0.7.0', 'foils.gif')
        self.assertEqual(path.read_bytes(), b'GIF89a')
        self.assertIsNone(news.media(root, 'x/y', str(src), get, '0.7.0', '../evil.gif'))
        (src / 'news.json').unlink()                     # offline: the cached notes
        self.assertEqual(len(news.load(root, 'x/y', str(src), get, out=lambda *_: None)), 2)

    def test_repository_notes_cover_this_studio_version(self):
        repo = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(repo / 'modloader'))
        import update_studio
        version = update_studio.installed_studio(repo)
        data = json.loads((repo / 'news/news.json').read_text(encoding='utf8'))
        self.assertIn(version, [r['version'] for r in data['releases']], 'news/news.json needs notes for ' + version)



class Versions(unittest.TestCase):
    def test_choices_ports_and_own_mods(self):
        import versions
        compat = {'games': {'0.2.55': {'studio': '0.4.22'}, '0.2.62': {'studio': '0.5.0'}, '0.2.63': {'studio': '0.7.0'},
                            '0.2.64': {'studio': '0.7.1'}}}
        self.assertEqual(versions.choices(compat), ['0.2.64', '0.2.63'])       # nothing before Studio 0.7.0
        self.assertEqual(versions.port_for('0.2.64', '0.2.64'), 4187)
        self.assertEqual(versions.port_for('0.2.63', '0.2.64'), 4187)  # one shared save
        main, target = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        (main / 'mods').mkdir()
        (main / 'mods/gx.ygomod').write_bytes(b'standard')
        (main / 'mods/mine.ygomod').write_bytes(b'own')
        self.assertEqual(versions.copy_own_mods(main, target, {'gx'}), ['mine.ygomod'])
        self.assertEqual(versions.copy_own_mods(main, target, {'gx'}), [])
        self.assertEqual(versions.root_for(main, '0.2.63', '0.2.64'), main / 'versions/0.2.63')

class Profiles(unittest.TestCase):
    def test_profiles_remembered_and_cleaned(self):
        import profiles
        cfg = Path(tempfile.mkdtemp()) / 'YGO-Rogue-Launcher.json'
        self.assertEqual(profiles.load(cfg), (profiles.DEFAULT, 'Newest'))
        profiles.write_config(cfg, game_root='C:/game')
        rows = [{'name': 'Newest', 'version': 'newest'}, {'name': ' Old ', 'version': '0.2.63'}, {'name': 'old', 'version': 'x'}, {}]
        self.assertEqual(profiles.save(cfg, rows, 'Old')[1], 'Old')
        got, chosen = profiles.load(cfg)
        self.assertEqual(chosen, 'Old')
        self.assertEqual([p['name'] for p in got], ['Newest', 'Old'])                 # unique names, empty ones dropped
        self.assertEqual(profiles.read_config(cfg)['game_root'], 'C:/game')          # the game folder stays
        self.assertEqual(profiles.game_version(got[0], '0.2.64'), '0.2.64')
        self.assertEqual(profiles.game_version(got[1], '0.2.64'), '0.2.63')
        self.assertEqual(profiles.save(cfg, [], 'gone'), (profiles.DEFAULT, 'Newest'))  # never without a profile


class GameWindow(unittest.TestCase):
    def test_app_window_only_in_the_browser_with_the_saves(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'modloader'))
        import app_window
        exe = Path(tempfile.mkdtemp()) / 'chrome.exe'
        exe.write_bytes(b'')
        self.assertEqual(app_window.window_browser('', str(exe)), str(exe))
        self.assertIsNone(app_window.window_browser('tab', str(exe)))
        self.assertIsNone(app_window.window_browser('', r'C:/Program Files/Mozilla Firefox/firefox.exe'))
        self.assertEqual(app_window._exe_of('"C:\\B\\brave.exe" --single-argument %1'), 'C:\\B\\brave.exe')
        self.assertIn('--app=http://127.0.0.1:4187/x', app_window.window_args(str(exe), 'http://127.0.0.1:4187/x'))


class OldLauncher(unittest.TestCase):
    def test_leftovers_go_once_unlocked(self):
        import ygo_launcher
        tmp = Path(tempfile.mkdtemp())
        app = tmp / 'YGO-Rogue-Launcher.exe'
        keep = [app, tmp / 'Other-Tool.exe']
        gone = [tmp / 'YGO-Rogue-Launcher.old.exe', tmp / 'YGO-Rogue-Launcher (1).old.exe', tmp / 'YGO-Rogue-Launcher.new.exe']
        for p in keep + gone:
            p.write_bytes(b'x')
        self.assertEqual(ygo_launcher.old_exes(app), sorted(gone))
        ygo_launcher.cleanup_old_exe(app, tries=5, wait=0.01).join(5)
        self.assertEqual(sorted(p.name for p in tmp.iterdir()), sorted(p.name for p in keep))
        self.assertIsNone(ygo_launcher.cleanup_old_exe(app))


if __name__ == '__main__':
    unittest.main()

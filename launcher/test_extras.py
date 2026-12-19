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


class AlphaChannel(unittest.TestCase):
    """Andi, 2026-12-17: GitHub pre-releases reach only players with "Alpha versions" on."""
    REPO = 'o/r'

    def rel(self, tag, pre=False, draft=False, compat=True):
        base = f'https://github.com/o/r/releases/download/{tag}/'
        assets = [{'name': 'compat.json', 'browser_download_url': base + 'compat.json'},
                  {'name': 'news.json', 'browser_download_url': base + 'news.json'}] if compat else []
        return {'tag_name': tag, 'prerelease': pre, 'draft': draft, 'assets': assets, 'published_at': '2026-12-17'}

    def setUp(self):
        import channel
        channel._cache.clear()
        self.channel = channel
        self.releases = [self.rel('v0.7.5', pre=True), self.rel('v0.7.6', draft=True), self.rel('v0.7.4'),
                         self.rel('v0.7.3', compat=False), self.rel('v0.7.10', pre=True, compat=False)]

    def test_pick(self):
        self.assertEqual(self.channel.pick(self.releases, alpha=False)['tag_name'], 'v0.7.4')
        self.assertEqual(self.channel.pick(self.releases, alpha=True)['tag_name'], 'v0.7.5')
        # the alpha made full (Pre-release unticked): everyone gets it
        self.releases[0]['prerelease'] = False
        self.assertEqual(self.channel.pick(self.releases, alpha=False)['tag_name'], 'v0.7.5')
        self.assertIsNone(self.channel.pick([self.rel('v0.7.3', compat=False)], alpha=True))

    def test_alpha_version_scheme(self):
        """Andi's scheme: 0.8.0-alpha.1, -alpha.2, ... then the same version as the full 0.8.0."""
        order = ['0.7.3', '0.8.0-alpha.1', '0.8.0-alpha.2', '0.8.0-alpha.10', '0.8.0', '0.8.1-alpha.1', '0.10.0']
        self.assertEqual(sorted(reversed(order), key=self.channel.version_key), order)
        self.assertEqual(self.channel.version_key('v0.8'), self.channel.version_key('0.8.0'))
        rel = [self.rel('v0.8.0-alpha.2', pre=True), self.rel('v0.8.0-alpha.1', pre=True), self.rel('v0.7.3')]
        self.assertEqual(self.channel.pick(rel, alpha=True)['tag_name'], 'v0.8.0-alpha.2')
        self.assertEqual(self.channel.pick(rel, alpha=False)['tag_name'], 'v0.7.3')
        rel.append(self.rel('v0.8.0'))   # the tested alpha comes out as the full 0.8.0: alpha players move on to it
        self.assertEqual(self.channel.pick(rel, alpha=True)['tag_name'], 'v0.8.0')
        self.assertEqual(standard_mods.version_key('1.2.0-alpha.1') < standard_mods.version_key('1.2.0'), True)

    def test_fetch_and_fallbacks(self):
        files = {'https://github.com/o/r/releases/download/v0.7.5/compat.json': {'games': {'0.2.64': {'studio': '0.7.5'}}},
                 'https://github.com/o/r/releases/download/v0.7.4/compat.json': {'games': {'0.2.64': {'studio': '0.7.4'}}},
                 'https://raw.githubusercontent.com/o/r/main/compat.json': {'games': {'0.2.64': {'studio': '0.7.3'}}}}

        def get(url, limit):
            if url not in files:
                raise OSError('404 ' + url)
            return json.dumps(files[url]).encode()
        quiet = lambda *_: None
        compat, label = self.channel.fetch_compat(self.REPO, True, get, lister=lambda r: self.releases, out=quiet)
        self.assertEqual((compat['games']['0.2.64']['studio'], label), ('0.7.5', 'alpha v0.7.5'))
        compat, label = self.channel.fetch_compat(self.REPO, False, get, lister=lambda r: self.releases, out=quiet)
        self.assertEqual((compat['games']['0.2.64']['studio'], label), ('0.7.4', 'stable v0.7.4'))

        def down(repo):
            raise OSError('rate limit')
        self.channel._cache.clear()
        compat, label = self.channel.fetch_compat(self.REPO, True, get, lister=down, out=quiet)
        self.assertEqual((compat['games']['0.2.64']['studio'], label), ('0.7.3', 'stable'))  # main as the last resort
        self.assertEqual(self.channel.news_urls(self.REPO, True, lister=down, out=quiet)[-1],
                         'https://raw.githubusercontent.com/o/r/main/news/news.json')

    def test_news_tries_channel_first(self):
        tmp = Path(tempfile.mkdtemp())
        seen = []

        def get(url, limit):
            seen.append(url)
            if 'alpha' in url:
                return json.dumps({'releases': [{'version': '0.7.5'}]}).encode()
            raise OSError('no')
        got = news.load(tmp, self.REPO, None, get, out=lambda *_: None, tries=['https://x/alpha/news.json'])
        self.assertEqual([r['version'] for r in got], ['0.7.5'])
        self.assertEqual(seen, ['https://x/alpha/news.json', 'https://raw.githubusercontent.com/o/r/main/news/news.json'])

    def test_news_written_after_the_release(self):
        """Andi, 2026-12-19: notes fixed or added on main after a release was built show; notes of a version that is
        not released for the channel yet (0.7.7: its release build failed) do not."""
        tmp = Path(tempfile.mkdtemp())
        release = {'releases': [{'version': '0.7.6', 'title': 'old text'}, {'version': '0.7.5'}]}
        main = {'releases': [{'version': '0.7.7', 'title': 'not out yet'}, {'version': '0.7.6', 'title': 'hotfix added'},
                             {'version': '0.7.5'}, {'version': '0.7.4'}]}
        files = {'https://x/v0.7.6/news.json': release, 'https://raw.githubusercontent.com/o/r/main/news/news.json': main}

        def get(url, limit):
            if url not in files:
                raise OSError('no')
            return json.dumps(files[url]).encode()
        got = news.load(tmp, self.REPO, None, get, out=lambda *_: None, tries=['https://x/v0.7.6/news.json'])
        self.assertEqual([r['version'] for r in got], ['0.7.6', '0.7.5', '0.7.4'])
        self.assertEqual(got[0]['title'], 'hotfix added')
        # an alpha channel that has 0.7.7 shows it
        files['https://x/v0.7.7/news.json'] = {'releases': [{'version': '0.7.7', 'title': 'alpha'}]}
        got = news.load(tmp, self.REPO, None, get, out=lambda *_: None, tries=['https://x/v0.7.7/news.json'])
        self.assertEqual([r['version'] for r in got][:2], ['0.7.7', '0.7.6'])
        self.assertEqual(got[0]['title'], 'not out yet')
        # main not reachable: the release's own notes; both gone: the cache of the last load
        del files['https://raw.githubusercontent.com/o/r/main/news/news.json']
        got = news.load(tmp, self.REPO, None, get, out=lambda *_: None, tries=['https://x/v0.7.6/news.json'])
        self.assertEqual([r.get('title') for r in got], ['old text', None])
        files.clear()
        got = news.load(tmp, self.REPO, None, get, out=lambda *_: None, tries=['https://x/v0.7.6/news.json'])
        self.assertEqual([r.get('title') for r in got], ['old text', None])
        # only main (release list down, old releases without news.json): all of main, as before
        files['https://raw.githubusercontent.com/o/r/main/news/news.json'] = main
        got = news.load(tmp, self.REPO, None, get, out=lambda *_: None, tries=['https://x/v0.7.6/news.json'])
        self.assertEqual(got[0]['version'], '0.7.7')

    def test_launcher_reloads_news_after_updates(self):
        """The notes are loaded again after every "Check updates", and an older load cannot overwrite a newer one."""
        src = (Path(__file__).resolve().parent / 'ygo_launcher.py').read_text(encoding='utf8')
        check = src[src.index('    def check_updates(self):'):src.index('    def toggle_alpha(self):')]
        self.assertIn('self.reload_news(alpha)', check)
        self.assertNotIn('target=self.load_news', src.replace('threading.Thread(target=self.load_news, args=(alpha, seq)', ''))
        self.assertIn('seq != self.news_seq', src)

    def test_release_compat(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
        import release_channel
        out = release_channel.release_compat({'schema': 1, 'games': {}}, 'v0.7.5', b'exe', '1.5.0', 'o/r')
        self.assertEqual(out['launcher']['version'], '1.5.0')
        self.assertEqual(out['launcher']['url'], 'https://github.com/o/r/releases/download/v0.7.5/YGO-Rogue-Launcher.exe')
        self.assertEqual(out['launcher']['sha256'], hashlib.sha256(b'exe').hexdigest())
        self.assertRegex(release_channel.launcher_version(), r'^\d+\.\d+\.\d+$')

    def test_updater_takes_the_channel_compat(self):
        import importlib.util, inspect
        path = Path(__file__).resolve().parents[1] / 'modloader/update_studio.py'
        spec = importlib.util.spec_from_file_location('update_studio_t', path)
        up = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(up)
        self.assertIn('compat', inspect.signature(up.run).parameters)
        root = Path(tempfile.mkdtemp())
        (root / 'VERSION').write_text('0.2.64')
        (root / 'modloader').mkdir()
        (root / 'modloader/launcher.py').write_text("STUDIO_VERSION = '0.7.5'\n")
        lines = []
        up.run(root, compat={'schema': 1, 'games': {'0.2.64': {'studio': '0.7.5', 'asset': 'a.zip', 'sha256': 'x'}}},
               out=lines.append)
        self.assertIn('Mod Studio is up to date.', lines)


class Banner(unittest.TestCase):
    """Andi, 2026-12-17: news and greetings as a banner, news/messages.json, no release needed."""
    def test_active_by_date(self):
        import datetime, messages
        data = {'messages': [{'id': 'a', 'title': 'Always'},
                             {'id': 'x', 'title': 'Xmas', 'from': '2026-12-20', 'until': '2026-12-27'},
                             {'id': 'bad', 'title': 'Bad date', 'until': 'soon'},
                             {'id': 'empty'}, 'junk']}
        ids = lambda d: [m['id'] for m in messages.active(data, datetime.date(*d))]
        self.assertEqual(ids((2026, 12, 19)), ['a'])
        self.assertEqual(ids((2026, 12, 20)), ['a', 'x'])
        self.assertEqual(ids((2026, 12, 27)), ['a', 'x'])
        self.assertEqual(ids((2026, 12, 28)), ['a'])

    def test_repo_file_and_cache(self):
        import datetime, messages
        repo_file = json.loads((Path(__file__).resolve().parents[1] / 'news/messages.json').read_text(encoding='utf8'))
        self.assertIsInstance(repo_file['messages'], list)
        tmp = Path(tempfile.mkdtemp())
        got = messages.load(tmp, 'o/r', None, lambda u, l: json.dumps(repo_file).encode(), today=datetime.date(2026, 12, 24))
        def offline(u, l):
            raise OSError('offline')
        self.assertEqual(messages.load(tmp, 'o/r', None, offline, today=datetime.date(2026, 12, 24)), got)
        self.assertIsNone(messages.picture(tmp, 'o/r', None, offline, '../evil.png'))


if __name__ == '__main__':
    unittest.main()

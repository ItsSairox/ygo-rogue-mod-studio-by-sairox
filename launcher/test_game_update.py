"""Tests for launcher/game_update.py and the launcher's update decision (no network: downloads are faked)."""
from pathlib import Path
import http.client, io, sys, tempfile, threading, types, unittest, zipfile
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import game_update as gu


def game_zip(path, version, extra=()):
    top = f'ygo-rogue-duelist-{version}/'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr(top + 'VERSION', version + '\n')
        z.writestr(top + 'campaign.py', f'# campaign {version}\n')
        z.writestr(top + 'android/web/index.html', f'<title>{version}</title>')
        z.writestr(top + 'android/web/mobile.js', f'// {version}')
        for name, data in extra:
            z.writestr(top + name, data)


def make_game(root, version):
    (root / 'android/web').mkdir(parents=True)
    (root / 'VERSION').write_text(version)
    (root / 'campaign.py').write_text('# old')
    (root / 'android/web/index.html').write_text('old')
    for n in gu.BUILD_OUTPUTS:
        (root / 'android/web' / n).write_text('built')
    (root / 'android/web/assets').mkdir()
    (root / 'android/web/assets/rogue-duelist-logo.png').write_bytes(b'png')
    (root / 'mods').mkdir()
    (root / 'mods/my.ygomod').write_text('mine')
    (root / 'modloader').mkdir()
    (root / 'modloader/launcher.py').write_text("STUDIO_VERSION=\"0.6.0\"\n if version!='%s':raise SystemExit\n" % version)


class GameUpdateTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.t = Path(self.td.name)
        self.root = self.t / 'game'
        make_game(self.root, '0.2.63')

    def tearDown(self):
        self.td.cleanup()

    def test_install_keeps_user_files_and_forces_rebuild(self):
        z = self.t / 'g.zip'
        game_zip(z, '0.2.64', [('mods/evil.ygomod', 'x'), ('modloader/launcher.py', 'x'), ('new_module.py', 'n')])
        gu.install_game(self.root, z, '0.2.64', out=lambda *_: None)
        self.assertEqual(gu.installed_game(self.root), '0.2.64')
        self.assertEqual((self.root / 'campaign.py').read_text(), '# campaign 0.2.64\n')
        self.assertTrue((self.root / 'new_module.py').is_file())
        self.assertEqual((self.root / 'mods/my.ygomod').read_text(), 'mine')
        self.assertFalse((self.root / 'mods/evil.ygomod').exists())
        self.assertIn("'0.2.63'", (self.root / 'modloader/launcher.py').read_text())
        self.assertEqual(gu.build_missing(self.root), list(gu.BUILD_OUTPUTS))
        self.assertFalse(gu.studio_supports(self.root, '0.2.64'))

    def test_new_layout_removes_old_copies(self):
        # Game 0.2.67: Python in game/<area>/, web modules in android/web/src/<area>/, built files in public/.
        (self.root / 'content.py').write_text('# old')
        (self.root / 'android/web/pack-opening.js').write_text('// old')
        z = self.t / 'g.zip'
        game_zip(z, '0.2.67', [('game/core/campaign.py', '# new'), ('android/web/src/packs/pack-opening.js', '// new'),
                               ('android/web/package.json', '{}')])
        gu.install_game(self.root, z, '0.2.67', out=lambda *_: None)
        self.assertFalse((self.root / 'content.py').exists())
        self.assertFalse((self.root / 'android/web/pack-opening.js').exists())
        self.assertTrue((self.root / 'campaign.py').is_file())  # in the download (game_zip writes it)
        self.assertTrue((self.root / 'android/web/mobile.js').is_file())
        self.assertTrue((self.root / 'android/web/package.json').is_file())
        self.assertEqual((self.root / 'mods/my.ygomod').read_text(), 'mine')
        self.assertEqual((self.root / 'modloader/launcher.py').read_text()[:12], 'STUDIO_VERSI')
        (self.root / 'android/web/public').mkdir()
        for n in gu.BUILD_REQUIRED:
            (self.root / 'android/web/public' / n).parent.mkdir(parents=True, exist_ok=True)
            (self.root / 'android/web/public' / n).write_text('built')
        self.assertEqual(gu.build_missing(self.root), [])

    def test_wrong_version_or_unsafe_zip_changes_nothing(self):
        z = self.t / 'g.zip'
        game_zip(z, '0.2.64')
        with self.assertRaises(gu.GameUpdateError):
            gu.install_game(self.root, z, '0.2.65', out=lambda *_: None)
        bad = self.t / 'bad.zip'
        game_zip(bad, '0.2.64', [('../escape.txt', 'x')])
        with self.assertRaises(gu.GameUpdateError):
            gu.install_game(self.root, bad, '0.2.64', out=lambda *_: None)
        self.assertEqual(gu.installed_game(self.root), '0.2.63')
        self.assertEqual((self.root / 'campaign.py').read_text(), '# old')
        self.assertFalse((self.t / 'escape.txt').exists())

    def test_incomplete_game_folder_is_reported(self):
        for n in gu.REQUIRED_GAME_FILES:
            n = n.split(' | ')[0]
            (self.root / n).parent.mkdir(parents=True, exist_ok=True)
            (self.root / n).touch()
        self.assertEqual(gu.missing_game_files(self.root), [])
        (self.root / 'tools/build_android.py').unlink()
        with self.assertRaisesRegex(gu.GameUpdateError, 'still extracting'):
            gu.prepare_build(self.root, out=lambda *_: None)

    def test_studio_supports(self):
        self.assertTrue(gu.studio_supports(self.root, '0.2.63'))
        self.assertFalse(gu.studio_supports(self.root, '0.2.64'))

    def test_latest_game_reads_release_redirect(self):
        resp = mock.MagicMock()
        resp.__enter__.return_value.geturl.return_value = 'https://github.com/Thronior/ygo-rogue-duelist/releases/tag/v0.2.64'
        with mock.patch('urllib.request.urlopen', return_value=resp):
            self.assertEqual(gu.latest_game(), '0.2.64')

    def test_base_game_server_is_offline_and_local(self):
        server, url = gu.serve_base_game(self.root, port=0)
        try:
            port = server.server_address[1]
            c = http.client.HTTPConnection('127.0.0.1', port)
            c.request('GET', '/index.html')
            r = c.getresponse()
            self.assertEqual(r.status, 200)
            self.assertEqual(r.read(), b'old')
            self.assertEqual(r.getheader('Content-Security-Policy'), "connect-src 'self' blob: data:")
            c.request('GET', '/index.html', headers={'Host': 'evil.example'})
            self.assertEqual(c.getresponse().status, 403)
        finally:
            server.shutdown()
            server.server_close()


class SubmoduleTest(unittest.TestCase):
    """A ZIP download of the game has empty submodule folders (Andi, 2026-12-16: git submodule update, exit 128)."""

    def test_fills_empty_submodules_from_pinned_commits(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'game'
            make_game(root, '0.2.63')
            (root / '.gitmodules').write_text(
                '[submodule "third_party/CardScripts"]\n\tpath = third_party/CardScripts\n'
                '\turl = https://github.com/ProjectIgnis/CardScripts.git\n'
                '[submodule "third_party/BabelCDB"]\n\tpath = third_party/BabelCDB\n'
                '\turl = https://github.com/ProjectIgnis/BabelCDB.git\n')
            (root / 'third_party/BabelCDB').mkdir(parents=True)
            (root / 'third_party/CardScripts').mkdir()
            zips = {}
            for name, marker in (('BabelCDB', 'cards.cdb'), ('CardScripts', 'constant.lua')):
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, 'w') as z:
                    z.writestr(f'{name}-abc/{marker}', name)
                    z.writestr(f'{name}-abc/sub/x.txt', 'x')
                zips[name] = buf.getvalue()
            urls = []

            def fake(req, timeout=None):
                urls.append(req.full_url)
                if 'api.github.com' in req.full_url:
                    raise OSError('offline')
                r = io.BytesIO(zips['BabelCDB' if 'BabelCDB' in req.full_url else 'CardScripts'])
                r.__enter__ = lambda *a: r
                return mock.MagicMock(__enter__=lambda *a: r, __exit__=lambda *a: None)
            self.assertEqual(len(gu.missing_submodules(root)), 2)
            with mock.patch('urllib.request.urlopen', fake):
                filled = gu.ensure_submodules(root, out=lambda *_: None)
            self.assertEqual(sorted(filled), ['third_party/BabelCDB', 'third_party/CardScripts'])
            self.assertEqual((root / 'third_party/BabelCDB/cards.cdb').read_text(), 'BabelCDB')
            self.assertTrue((root / 'third_party/CardScripts/sub/x.txt').is_file())
            self.assertIn(f'https://codeload.github.com/ProjectIgnis/BabelCDB/zip/{gu.KNOWN_PINS["third_party/BabelCDB"]}', urls)
            self.assertEqual(gu.missing_submodules(root), [])
            self.assertEqual(gu.ensure_submodules(root, out=lambda *_: None), [])  # nothing to do the second time


class LauncherDecisionTest(unittest.TestCase):
    """The rule from Andi (2026-12-16) inside LauncherApp.game_updates, without Tk."""

    def setUp(self):
        import ygo_launcher
        self.app = types.SimpleNamespace(root_dir=Path('/nonexistent'), log=lambda *_: None, asked=[], updated=[])
        self.app.ask = lambda title, text: self.app.asked.append(text) or self.answer
        self.app.update_game = lambda v, progress=None: self.app.updated.append(v)
        self.run_ = lambda compat, game: ygo_launcher.LauncherApp.game_updates(self.app, None, compat, game)

    def test_matching_studio_updates_without_asking(self):
        with mock.patch.object(gu, 'latest_game', return_value='0.2.64'):
            self.answer = False
            self.assertEqual(self.run_({'games': {'0.2.64': {}}}, '0.2.63'), '0.2.64')
        self.assertEqual(self.app.updated, ['0.2.64'])
        self.assertEqual(self.app.asked, [])

    def test_no_studio_asks_and_warns_about_base_game(self):
        with mock.patch.object(gu, 'latest_game', return_value='0.2.64'):
            self.answer = False
            self.assertEqual(self.run_({'games': {'0.2.63': {}}}, '0.2.63'), '0.2.63')
            self.assertEqual(self.app.updated, [])
            self.assertIn('BASE GAME MODE', self.app.asked[0])
            self.answer = True
            self.assertEqual(self.run_({'games': {'0.2.63': {}}}, '0.2.63'), '0.2.64')
            self.assertEqual(self.app.updated, ['0.2.64'])

    def test_up_to_date_does_nothing(self):
        with mock.patch.object(gu, 'latest_game', return_value='0.2.63'):
            self.assertEqual(self.run_({'games': {}}, '0.2.63'), '0.2.63')
        self.assertEqual(self.app.updated + self.app.asked, [])


if __name__ == '__main__':
    unittest.main()

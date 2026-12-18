"""The game server stops when the game window closes (launcher.py WindowWatch, studio-start.js).
Needs no game files: the start page and studio-start.js are the Studio's own. The browser part needs Playwright."""
import os, threading, time, unittest
import launcher


class WatchTest(unittest.TestCase):
    def test_rules(self):
        w = launcher.WindowWatch()
        later = lambda: time.monotonic() + 999
        self.assertFalse(w.all_closed(grace=0))             # no page yet: keep running (the browser did not open)
        w.opened('a')
        self.assertFalse(w.all_closed(now=later(), grace=0))
        w.closed('a')                                        # the window closed: stop after the grace time
        self.assertFalse(w.all_closed(grace=60))
        self.assertTrue(w.all_closed(now=later(), grace=60))
        w.opened('b')                                        # start page -> game page, F5: a new page in time
        self.assertFalse(w.all_closed(now=later(), grace=0))
        w.freeze('b', True); w.closed('b')                   # discarded while frozen (sleeping tab): keep running
        self.assertFalse(w.all_closed(now=later(), grace=0))
        w.opened('b'); w.freeze('b', True); w.freeze('b', False); w.closed('b')   # resumed, then closed: stop
        self.assertTrue(w.all_closed(now=later(), grace=0))

    def test_page_id(self):
        self.assertEqual(launcher.page_id('page=ab12'), 'ab12')
        self.assertIsNone(launcher.page_id('page=a/b'))
        self.assertIsNone(launcher.page_id(''))


class BrowserTest(unittest.TestCase):
    def test_close_and_navigate(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright is not installed')
        server = launcher.StudioServer(('127.0.0.1', 0), launcher.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{server.server_port}'
        w = server.windows
        def wait(cond, limit=10):
            end = time.monotonic() + limit
            while time.monotonic() < end:
                if cond():
                    return True
                time.sleep(0.1)
            return False
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(**({'executable_path': os.environ['YGO_TEST_CHROMIUM']} if os.environ.get('YGO_TEST_CHROMIUM') else {}))
                page = browser.new_page()
                page.goto(base + launcher.START_PATH)
                self.assertTrue(wait(lambda: len(w.open) == 1), 'the page opened no stream')
                page.reload()                                # F5: the old page goes, a new one comes
                self.assertTrue(wait(lambda: len(w.open) == 1 and w.last is not None))
                self.assertFalse(w.all_closed(grace=0))
                time.sleep(6)                                # longer than one ping: still open
                self.assertEqual(len(w.open), 1)
                page.close()                                 # the window closes
                self.assertTrue(wait(lambda: not w.open), 'the server did not see the window close')
                self.assertFalse(w.all_closed(grace=5))
                self.assertTrue(w.all_closed(now=time.monotonic() + 5, grace=5))
                browser.close()
        finally:
            w.stopping.set()
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    unittest.main()

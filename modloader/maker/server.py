"""The Mod Maker's local web server: 127.0.0.1 only, every API call carries a random token, files are served only
from maker/web. Start: python modloader/maker/server.py [--game <folder>] [--port N] [--no-browser]"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote
import argparse, json, mimetypes, secrets, sys, threading, traceback, webbrowser, logging

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from maker.project import Maker, Problem  # noqa: E402
from maker import schema  # noqa: E402
import game_paths  # noqa: E402

WEB = HERE / 'web'
MAX_BODY = 64 * 1024 * 1024
from archive_limits import MAX_BYTES  # noqa: E402  (a mod file may be as large as the Studio allows)
log = logging.getLogger('maker')


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, addr, maker, token):
        super().__init__(addr, Handler)
        self.maker, self.token = maker, token

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        log.exception('request failed')


class Handler(BaseHTTPRequestHandler):
    server_version = 'YGOModMaker'

    def log_message(self, fmt, *args):
        log.debug(fmt, *args)

    def send(self, code, body, ctype='application/json; charset=utf-8', cache=False):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'max-age=3600' if cache else 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'")
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def authorised(self, query):
        token = self.headers.get('X-Maker-Token') or (query.get('t') or [''])[0]
        return secrets.compare_digest(token, self.server.token)

    def body(self):
        size = int(self.headers.get('Content-Length') or 0)
        if size > MAX_BODY:
            raise Problem(f'This file is too large ({size / 1048576:,.0f} MB, at most {MAX_BODY // 1048576} MB here).')
        raw = self.rfile.read(size) if size else b''
        return raw

    def body_file(self, folder):
        """A mod file from the page, streamed to a temporary file in `folder` (old mods with every picture can be
        hundreds of MB; the archive limit of the Studio applies, not the 64 MB of ordinary requests)."""
        size = int(self.headers.get('Content-Length') or 0)
        if size > MAX_BYTES:
            raise Problem(f'This mod file is too large ({size / 1048576:,.0f} MB, at most {MAX_BYTES // 1048576:,} MB).')
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / ('.upload-' + secrets.token_hex(8) + '.part')
        left = size
        with open(tmp, 'wb') as f:
            while left > 0:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        if left:
            tmp.unlink(missing_ok=True)
            raise Problem('The upload stopped before the whole file arrived. Try again.')
        return tmp

    def do_GET(self):
        self.route('GET')

    def do_POST(self):
        self.route('POST')

    def do_DELETE(self):
        self.route('DELETE')

    def route(self, method):
        url = urlsplit(self.path)
        path, query = unquote(url.path), parse_qs(url.query)
        try:
            if not path.startswith('/api/'):
                if method != 'GET':
                    return self.send(405, {'error': 'Method not allowed'})
                if path.startswith('/game/'):
                    return self.game_file(path[6:])
                return self.static(path)
            # The host header must be ours: stops DNS rebinding from other sites.
            host = (self.headers.get('Host') or '').split(':')[0]
            if host not in ('127.0.0.1', 'localhost'):
                return self.send(403, {'error': 'Forbidden'})
            if not self.authorised(query):
                return self.send(403, {'error': 'This Mod Maker window is outdated. Start the Mod Maker again.'})
            m = self.server.maker
            parts = path[5:].strip('/').split('/')
            if method == 'GET' and parts[0] == 'card' and len(parts) == 2:
                data, ctype = m.card_image(parts[1].split('.')[0], int((query.get('s') or ['200'])[0]))
                return self.send(200, data, ctype, cache=True)
            if method == 'GET' and parts[0] == 'asset':
                rel = (query.get('p') or [''])[0]
                data, ctype = m.thumbnail(m.asset_path(rel), int((query.get('s') or ['400'])[0]))
                return self.send(200, data, ctype)
            raw = self.body() if method == 'POST' and parts[0] not in ('import-mod', 'import-deck', 'upload', 'install-mod', 'wiki-media') else b''
            args = json.loads(raw or b'{}') if raw else {}
            if method == 'POST' and parts[0] == 'import-mod':
                tmp = self.body_file(m.ws.root)
                try:
                    result = m.import_mod((query.get('name') or ['mod.ygomod'])[0], tmp)
                finally:
                    tmp.unlink(missing_ok=True)  # before the answer: the page may look at the folder right away
                return self.send(200, result)
            if method == 'POST' and parts[0] == 'install-mod':
                tmp = self.body_file(m.ws.game / 'mods')
                try:
                    result = m.install_mod((query.get('name') or ['mod.ygomod'])[0], tmp)
                finally:
                    tmp.unlink(missing_ok=True)  # before the answer: the page may look at the folder right away
                return self.send(200, result)
            if method == 'POST' and parts[0] == 'wiki-media':
                tmp = self.body_file(m.ws.root)
                try:
                    return self.send(200, m.wiki_add_media((query.get('name') or ['media'])[0], tmp))
                finally:
                    tmp.unlink(missing_ok=True)
            if method == 'GET' and parts[0] == 'wiki-media':
                data, ctype = m.wiki_media((query.get('p') or [''])[0])
                return self.send(200, data, ctype)
            if method == 'POST' and parts[0] == 'import-deck':
                return self.send(200, m.import_deck((query.get('name') or ['deck.ydk'])[0], self.body()))
            if method == 'POST' and parts[0] == 'upload':
                q = lambda k: (query.get(k) or [''])[0]
                return self.send(200, {'value': m.upload_image(q('kind'), q('field'), q('key'), self.body())})
            return self.send(200, self.api(m, method, parts, query, args))
        except Problem as e:
            self.send(400, {'error': str(e)})
        except (ValueError, KeyError, TypeError) as e:
            traceback.print_exc()
            self.send(400, {'error': str(e) or e.__class__.__name__})
        except Exception as e:
            traceback.print_exc()
            self.send(500, {'error': 'Something went wrong: ' + str(e)})

    def api(self, m, method, parts, query, a):
        p0 = parts[0]
        if method == 'GET':
            if p0 == 'schema':
                return schema.public()
            if p0 == 'projects':
                return dict(projects=m.projects(), open=m.summary() if m.ws.project else None)
            if p0 == 'summary':
                return m.summary()
            if p0 == 'mods':
                return m.installed_mods()
            if p0 == 'card-blocks':
                return m.card_blocks()
            if p0 == 'card-lua-official' and len(parts) == 2:
                return {'text': m.official_script(parts[1])}
            if p0 == 'catalog':
                return m.catalog()
            if p0 == 'list':
                return m.list(parts[1])
            if p0 == 'record':
                return m.get(parts[1], parts[2])
            if p0 == 'blank':
                return m.blank(parts[1])
            if p0 == 'document':
                return m.document(parts[1])
            if p0 == 'validate':
                return m.validate()
            if p0 == 'job':
                return m.jobs.get(parts[1]) or {'state': 'failed', 'text': 'Unknown job'}
            if p0 == 'files':
                return m.raw_files()
            if p0 == 'wiki':
                return m.wiki_list()
            if p0 == 'wiki-page' and len(parts) == 3:
                return m.wiki_read(parts[1], parts[2])
            if p0 == 'file':
                return {'text': m.read_raw('/'.join(parts[1:]))}
        if method == 'POST':
            if p0 == 'open':
                return m.open(a.get('folder', ''))
            if p0 == 'new':
                return m.new(a.get('name', ''), a.get('era', 0))
            if p0 == 'manifest':
                return m.save_manifest(a)
            if p0 == 'record':
                return {'key': m.save(parts[1], a)}
            if p0 == 'duplicate':
                return {'key': m.duplicate(parts[1], parts[2])}
            if p0 == 'document':
                m.save_document(parts[1], a.get('value'))
                return {'ok': True}
            if p0 == 'card-preview':
                return m.card_preview(a)
            if p0 == 'card-lua':
                return m.card_lua(a)
            if p0 == 'card-test':
                return m.card_test(a)
            if p0 == 'import-cards':
                return {'job': m.import_cards(a.get('lines', []), a.get('era'), bool(a.get('images', True)))}
            if p0 == 'export':
                return m.export()
            if p0 == 'file':
                m.write_raw('/'.join(parts[1:]), a.get('text', ''))
                return {'ok': True}
            if p0 == 'wiki-page' and len(parts) == 3:
                return m.wiki_save(parts[1], parts[2], a.get('text', ''))
            if p0 == 'wiki-meta':
                return m.wiki_meta(a.get('value'))
        if method == 'DELETE' and p0 == 'wiki-page' and len(parts) == 2:
            return m.wiki_delete(parts[1])
        if method == 'DELETE' and p0 == 'wiki-media':
            return m.wiki_delete_media((query.get('p') or [''])[0])
        if method == 'DELETE' and p0 == 'record':
            m.delete(parts[1], parts[2])
            return {'ok': True}
        raise Problem('Unknown request.')

    GAME_FILE = ('.js', '.json')

    def game_file(self, rel):
        """The game's own web build (android/web), read-only: the test duel runs the game's duel engine in the page."""
        host = (self.headers.get('Host') or '').split(':')[0]
        if host not in ('127.0.0.1', 'localhost'):
            return self.send(403, 'Forbidden', 'text/plain')
        web = (Path(self.server.maker.game) / 'android/web').resolve()
        f = (web / rel).resolve()
        if f.is_relative_to(web) and f.suffix in self.GAME_FILE and not f.is_file() and '/' not in rel:
            # Game 0.2.67 keeps duel.js and the other modules in src/<area>/ and built files in public/: the page asks by
            # file name and is sent to the file's real place, so a module's own relative imports work there.
            found = game_paths.web_file(rel, web).resolve()
            if found.is_file() and found.is_relative_to(web):
                self.send_response(302)
                self.send_header('Location', '/game/' + found.relative_to(web).as_posix())
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
        if not f.is_relative_to(web) or f.suffix not in self.GAME_FILE or not f.is_file():
            return self.send(404, 'Not found', 'text/plain')
        ctype = 'text/javascript; charset=utf-8' if f.suffix == '.js' else 'application/json; charset=utf-8'
        self.send(200, f.read_bytes(), ctype)

    def static(self, path):
        rel = 'index.html' if path in ('/', '') else path.lstrip('/')
        f = (WEB / rel).resolve()
        if not f.is_relative_to(WEB.resolve()) or not f.is_file():
            return self.send(404, 'Not found', 'text/plain')
        ctype = mimetypes.guess_type(f.name)[0] or 'application/octet-stream'
        if ctype.startswith('text/') or ctype.endswith('javascript'):
            ctype += '; charset=utf-8'
        if f.suffix == '.js':
            ctype = 'text/javascript; charset=utf-8'
        self.send(200, f.read_bytes(), ctype)


def start(game, port=0, browser=True):
    token = secrets.token_urlsafe(24)
    srv = Server(('127.0.0.1', port), Maker(game), token)
    url = f'http://127.0.0.1:{srv.server_address[1]}/#t={token}'
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if browser:
        webbrowser.open(url)
    return srv, url


def main():
    ap = argparse.ArgumentParser(description='YGO-Rogue Mod Maker')
    ap.add_argument('--game', default=str(HERE.parents[1]))
    ap.add_argument('--port', type=int, default=0)
    ap.add_argument('--no-browser', action='store_true')
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO)
    srv, url = start(a.game, a.port, not a.no_browser)
    print('Mod Maker running at', url, flush=True)
    print('Keep this window open while you use the Mod Maker. Close it to stop.', flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == '__main__':
    main()

"""Online side of the Mod Studio (0.7.0) against a local fake server: never Thronior's servers, never real ones.

1. Launcher (no browser): without mods/.launcher/online.json everything stays offline (CSP connect-src 'self', the
   game's own server list untouched); with it, the game's config, server list and page security policy name exactly
   the Studio's servers, and studio-online.js is served. Bad files (http, Thronior's hosts, paths) keep it offline.
   Every patch anchor is found (patch_report() == []).
2. Campaign (CPython, the patched campaign): the admin panel's run manipulators in a Tag run: refused values, next boss,
   shop relic/booster/card, the booster's chosen last card in Divine foil, next booster foil, reward card.
3. Browser (--browser, needs Playwright): the real launcher with online.json pointing at a fake server on 127.0.0.1:
   the username at the first start (fixed: asked to confirm, Taken refused), then the duel-log question; the room call
   carries the username (studioUser), the room's names at the top, an announcement with a Core Mod picture, "+s" in the
   room version, a duel log (and none with custom cards), the Daily leaderboard panel on the main menu and a Daily
   result sent once (Studio 0.7.4), and no connection to any other host.

  python tests/test_online.py --game <game root with modloader/> [--browser] [--python <exe or python>]
"""
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import argparse, base64, gzip, http.client, json, os, re, shutil, subprocess, sys, tempfile, threading, time
# Windows consoles default to cp1252; page texts (names with emoji) must still print.
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError): pass

failures = []


def check(ok, text):
    print(('PASS: ' if ok else 'FAIL: ') + text, flush=True)
    if not ok:
        failures.append(text)


# ---------------------------------------------------------------- fake server
class Fake(BaseHTTPRequestHandler):
    calls = []
    maintenance = {'on': False}

    def do_GET(self):
        if self.path.split('?')[0] == '/studio/status':
            return self.answer(200, {'maintenance': Fake.maintenance})
        return self.answer(404, {'error': 'unknown'})

    def log_message(self, *a):
        pass

    def answer(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, GET')
        self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
        Fake.calls.append((self.path.split('?')[0], body))
        path = self.path.split('?')[0]
        if path == '/studio/name/check':
            return self.answer(200, {'free': body.get('name') != 'Taken', 'name': body.get('name')})
        if path == '/studio/name/claim':
            if body.get('name') == 'Taken':
                return self.answer(409, {'error': 'Dieser Name ist schon vergeben.'})
            return self.answer(200, {'id': 'a' * 32, 'token': 'b' * 64, 'name': body.get('name')})
        if path == '/studio/name/me':
            return self.answer(200, {'name': 'Tester'})
        if path == '/studio/daily/submit':
            return self.answer(200, {'ok': True, 'best': body.get('wins'), 'improved': True})
        if path == '/studio/board':
            return self.answer(200, {'date': time.strftime('%Y-%m-%d', time.gmtime()), 'boards': {'daily': [{'names': ['Sairox'], 'wins': 9, 'done': True}, {'names': ['Tester'], 'wins': 3, 'done': False}], 'era': [], 'tag': [{'names': ['Tester', 'Partner'], 'wins': 2, 'done': False}]},
                                     'streaks': {'solo': [{'name': 'Sairox', 'best': 4, 'current': 4}], 'tag': []}, 'status': {'maintenance': Fake.maintenance, 'online': 3, 'rooms': 2},
                                     **({'me': {'name': 'Tester', 'visible': True, 'boards': {'daily': {'rank': 2, 'wins': 3, 'done': False}}, 'streaks': {}}} if body.get('user') else {})})
        if path == '/studio/room/names':
            return self.answer(200, {'players': [{'name': 'Tester', 'seat': 0, 'me': True}, {'name': 'Partner', 'seat': 1, 'me': False}]})
        if path == '/v2/create':
            return self.answer(200, {'code': 'ABCDE', 'seat': 0, 'token': 'c' * 64})
        if path == '/v1/duel-logs':
            return self.answer(200, {'ok': True, 'duplicate': False})
        return self.answer(404, {'error': 'unknown'})


def fake_server():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


# ---------------------------------------------------------------- 1. launcher
def get(port, path):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=60)
    try:
        c.request('GET', path)
        r = c.getresponse()
        return r.status, dict(r.getheaders()), r.read()
    finally:
        c.close()


def launcher_checks(game):
    sys.path.insert(0, str(game / 'modloader'))
    import launcher as l
    check(l.patch_report() == [], 'every patch anchor is found (patch_report() == [])')
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / 'online.json'
        good = {'rooms': 'https://ygomod-rooms.example.workers.dev', 'replays': 'https://ygomod-replays.example.workers.dev/', 'stats': 'https://ygomod-stats.example.workers.dev'}
        f.write_text(json.dumps(good))
        servers = l.online_servers(f)
        check(servers == {k: v.rstrip('/') for k, v in good.items()}, f'online.json is read: {servers}')
        check(l.online_servers(Path(td) / 'missing.json') is None, 'no online.json: offline')
        for bad in ({**good, 'rooms': 'http://ygomod-rooms.example.workers.dev'}, {**good, 'stats': 'https://ygo-rogue-stats.hadow--un--esktop.workers.dev'},
                    {**good, 'replays': 'https://x.example.dev/path'}, {**good, 'rooms': 'https://x.example.dev:8443'}, {'rooms': good['rooms']}, ['x']):
            f.write_text(json.dumps(bad))
            check(l.online_servers(f) is None, f'bad online.json stays offline: {json.dumps(bad)[:90]}')
        f.write_text('{broken')
        check(l.online_servers(f) is None, 'broken online.json stays offline')
        own, default = Path(td) / 'own.json', Path(td) / 'default.json'
        default.write_text(json.dumps(good))
        check(l.configured_servers(own, default) == servers, 'no online.json: the shipped servers are used')
        own.write_text('{"offline": true}')
        check(l.configured_servers(own, default) is None, 'online.json {"offline": true}: offline')
        other = {k: v.replace('example', 'other') for k, v in good.items()}
        own.write_text(json.dumps(other))
        check(l.configured_servers(own, default) == l.online_servers(own), 'an own online.json wins over the shipped servers')
        check(l.configured_servers(own, Path(td) / 'none.json') == l.online_servers(own) and l.configured_servers(Path(td) / 'x.json', Path(td) / 'none.json') is None, 'nothing configured: offline')
    if l.DEFAULT_ONLINE_FILE.is_file():
        check(l.online_servers(l.DEFAULT_ONLINE_FILE) is not None, f'the shipped servers are valid ({l.DEFAULT_ONLINE_FILE.name})')
    web = l.WEB
    original_build = l.web_file('official-build.js', web).read_text(encoding='utf8')
    for mode, online in (('offline', None), ('online', {'rooms': 'https://ygomod-rooms.example.workers.dev', 'replays': 'https://ygomod-replays.example.workers.dev', 'stats': 'https://ygomod-stats.example.workers.dev'})):
        l.ONLINE = online
        server = l.StudioServer(('127.0.0.1', 0), l.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_port
        try:
            status, headers, body = get(port, '/studio-status.json')
            data = json.loads(body)
            csp = headers.get('Content-Security-Policy', '')
            _, _, page = get(port, l.GAME_PATH)
            page = page.decode('utf8')
            _, _, build = get(port, '/official-build.js')
            build = build.decode('utf8')
            _, _, config = get(port, '/multiplayer-config.json')
            config = json.loads(config)
            script_status = get(port, '/studio-online.js')[0]
            if online is None:
                check(data['online'] is False and data['offline'] is (os.environ.get('YGO_STUDIO_ONLINE') != '1'), f'offline: status {data}')
                if os.environ.get('YGO_STUDIO_ONLINE') != '1':
                    check(csp == "connect-src 'self' blob: data:", f"offline: CSP connect-src 'self' ({csp})")
                check(build == original_build, 'offline: the game\'s server list is unchanged')
                check('studio-online.js' not in page and script_status == 404, 'offline: no online script')
            else:
                hosts = sorted(set(re.findall(r'https://([a-z0-9.-]+)', csp)))
                check(hosts == sorted(u[8:] for u in online.values()), f'online: CSP names exactly the Studio servers ({csp})')
                check('wss://ygomod-rooms.example.workers.dev' in csp and 'hadow--un--esktop' not in csp, 'online: rooms WebSocket allowed, Thronior not')
                meta = re.search(r'http-equiv="Content-Security-Policy"\s+content="[^"]*?(connect-src [^;"]*)', page).group(1)  # not the comment above it (0.2.67)
                check('hadow--un--esktop' not in meta and 'ygomod-rooms.example.workers.dev' in meta and 'api.github.com' not in meta, f'online: the page policy names only the Studio servers ({meta[:120]})')
                check('export const servers=' + json.dumps(online) + ';' in build, 'online: official-build.js lists the Studio servers')
                check(config['signalingUrl'] == online['rooms'] and config['replaysUrl'] == online['replays'] and config['statsUrl'] == online['stats'], 'online: multiplayer-config.json lists the Studio servers')
                check('src="studio-online.js' in page and script_status == 200, 'online: studio-online.js is served and loaded')
                _, _, js = get(port, '/studio-online.js')
                check(json.dumps(online) in js.decode('utf8'), 'online: studio-online.js carries the addresses')
            _, _, room_admin = get(port, '/room-admin.js')
            check(b"'shop-pack','shop-card','reward-card','gift-pack'" in room_admin, f'{mode}: Tag hosts apply the run manipulators (gift booster too)')
            _, _, loader = get(port, '/mod-loader.js')
            check(b"+'+s'+" in loader, f'{mode}: room version carries the Studio mark')
        finally:
            server.shutdown()
            server.server_close()
    l.ONLINE = None
    check(l.core_media('../secret.png') is None and l.core_media('a/../../x.png') is None and l.core_media('x.exe') is None, 'Core Mod media: no paths outside, only pictures and sounds')


# ---------------------------------------------------------------- 2. campaign
INNER = r'''
import json, sys, random
import os
_g = os.path.isfile('game/game_path.py')   # game 0.2.67: the campaign's modules are in game/<area>/
sys.path[:0] = ['game', '.'] if _g else ['.']  # '.': the installed mods' package mods.<name> (mod_hooks)
if _g:
    __import__('game_path').install()
import storage
_profile = storage.profile
def profile():
    p = _profile(); p['unlocked'] = list(range(5000)); return p
storage.profile = profile
import campaign, content, tag_campaign, studio_admin, studio_foils
failures = []
def check(ok, text):
    if not ok: failures.append(text)
prof = profile()
tag = tag_campaign.TagCampaign([0, 1], [prof, prof], seed=7)
# Unknown values are refused, nothing is queued.
for bad in ({'kind': 'next-boss', 'boss': 99999}, {'kind': 'shop-relic', 'key': 'nope'}, {'kind': 'shop-card', 'code': 1},
            {'kind': 'shop-pack', 'pack': 'NOPE'}, {'kind': 'next-pack', 'foil': 'gold'}, {'kind': 'next-pack', 'rarity': None, 'foil': None},
            {'kind': 'reward-card', 'code': 1}, {'kind': 'shop-pack', 'pack': 'EN-LOB', 'last': {'code': 1, 'foil': 'divine'}}):
    try:
        tag.admin(bad); failures.append(f'accepted {bad}')
    except ValueError: pass
check(not studio_admin.pending(tag.shared), f'something was queued: {tag.shared.get("studio_admin")}')
# next-boss: the next boss round's boss is the chosen character, with the curses the drawn boss had.
boss = next(i for i in content.eligible_opponents(2) if i not in (0, 1) and content.CHARACTERS[i].get('boss_allowed', True))
tag.admin({'kind': 'next-boss', 'id': 'x1', 'boss': boss})
check(studio_admin.pending(tag.shared).get('next-boss') == boss, 'next-boss was not queued')
tag.shared['round'] = 2; tag.sync()
tag.routes()
check(tag.players[0]['routes'][0] == boss and tag.players[1]['routes'][0] == boss, f'boss round: {tag.players[0]["routes"]}, expected {boss} first')
check('next-boss' not in studio_admin.pending(tag.shared), 'next-boss was not used up')
# Shop items and the reward card join after the next duel (finish -> after_duel): for sale at a price, the card free.
relic = next(k for k in content.ARTIFACTS if k in content.ART_INFO)
pack = next(p['id'] for p in content.PACKS if not p.get('draft_only'))
card = campaign.CARDS[0]['id']
last = next(c['id'] for c in campaign.CARDS if c['id'] != card)
tag.admin({'kind': 'shop-relic', 'key': relic})
tag.admin({'kind': 'shop-pack', 'pack': pack, 'last': {'code': last, 'foil': None}})
tag.admin({'kind': 'shop-card', 'code': card})
tag.admin({'kind': 'reward-card', 'code': card, 'side': 1})
host = tag.players[0]; host['stage'] = 'shop'; tag.shared['shop'] = []
pools = [len(r['pool']) for r in tag.players]
studio_admin.after_duel(tag, host, 0)
shop = tag.shared['shop']
check([(i['kind'], i['id']) for i in shop] == [('artifact', relic), ('pack', pack), ('single', card)], f'shop: {shop}')
check(all(i['price'] >= 1 and i['sold'] is False for i in shop), f'prices: {shop}')
check(shop[1].get('studio_last') == {'code': last, 'foil': 'divine'}, f'last card: {shop[1]}')
check(len(tag.players[0]['pool']) == pools[0] and tag.players[1]['pool'][-1] == card, 'reward card did not go to seat 1 only')
check(not studio_admin.pending(tag.shared), f'left over: {tag.shared.get("studio_admin")}')
# A lost duel keeps the reward card for the next victory.
tag.admin({'kind': 'reward-card', 'code': card, 'side': None})
studio_admin.after_duel(tag, host, 1)
check(studio_admin.pending(tag.shared).get('reward'), 'reward card was given after a lost duel')
studio_admin.after_duel(tag, host, 0)
check(tag.players[0]['pool'][-1] == card and tag.players[1]['pool'][-1] == card, 'reward card for both seats')
# Buying that booster: its last card is the admin's card in Divine foil; a booster without "last" is drawn normally.
run = campaign.new_run(0, random.Random(3)); run['_save_slot'] = 3; storage.write = lambda *a, **k: None  # nothing is saved
run.update(stage='shop', gold=9999, shop=[dict(shop[1]), {'kind': 'pack', 'id': pack, 'price': 1, 'sold': False}])
start = len(run['pool']); got = campaign.buy(run, 0)
check(got[-1] == last, f'last card {got[-1]}, expected {last}')
check(studio_foils.finish_at(run, start + len(got) - 1) == 'divine', f'last foil {studio_foils.finish_at(run, start + len(got) - 1)}')
# next-pack: the next booster's last card has the foil (and the rarity, if the pack has it); then it is used up.
run['studio_admin'] = {'next-pack': {'foil': 'ghost', 'rarity': 'rare'}}
start = len(run['pool']); got = campaign.buy(run, 1)
check(studio_foils.finish_at(run, start + len(got) - 1) == 'ghost', 'next-pack foil missing')
check('next-pack' not in run['studio_admin'], 'next-pack was not used up')
# gift-pack (Andi 2026-12-19): bad values are refused; a good one waits in the next shop for 0 coins, for its seat only,
# with the chosen cards and foils in their slots and the empty slots drawn normally.
for bad in ({'kind': 'gift-pack', 'pack': 'NOPE', 'side': 0, 'slots': []}, {'kind': 'gift-pack', 'pack': pack, 'side': 2, 'slots': []},
            {'kind': 'gift-pack', 'pack': pack, 'side': 0, 'slots': [{'code': 1}]}, {'kind': 'gift-pack', 'pack': pack, 'side': 0, 'slots': [{'foil': 'gold'}]}):
    try:
        tag.admin(bad); failures.append(f'accepted {bad}')
    except ValueError: pass
check(not studio_admin.pending(tag.shared).get('gift'), 'a bad gift was queued')
tag.admin({'kind': 'gift-pack', 'id': 'g1', 'pack': pack, 'side': 1, 'slots': [{'code': card, 'foil': 'ghost'}, None, {'code': None, 'foil': 'secret'}]})
tag.shared['shop'] = []
studio_admin.after_duel(tag, host, 1)
gifts = [i for i in tag.shared['shop'] if i.get('studio_gift')]
check(len(gifts) == 1 and gifts[0]['price'] == 0 and gifts[0]['id'] == pack and gifts[0]['studio_gift']['side'] == 1, f'gift in shop: {tag.shared["shop"]}')
check(not studio_admin.pending(tag.shared).get('gift'), 'gift was not used up')
run['studio_admin'] = {}
run.update(tag_seat=0, shop=[dict(gifts[0])])
try:
    campaign.buy(run, 0); failures.append('the partner could open the gift booster')
except ValueError: pass
run.update(tag_seat=1, shop=[dict(gifts[0])])
start = len(run['pool']); got = campaign.buy(run, 0)
check(got[0] == card and studio_foils.finish_at(run, start) == 'ghost', f'gift slot 1: {got[:3]} {studio_foils.finish_at(run, start)}')
check(studio_foils.finish_at(run, start + 2) == 'secret', f'gift slot 3 foil: {studio_foils.finish_at(run, start + 2)}')
print(json.dumps({'failures': failures}))
'''


def campaign_checks(game):
    sys.path.insert(0, str(game / 'modloader'))
    import launcher as l
    files = json.loads(l.patch_campaign_bundle(l.web_file('campaign-files.json').read_text(encoding='utf8')))
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        camp = t / 'game'
        for name, text in files.items():
            dest = camp / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding='utf8')
        (camp / 'online_inner.py').write_text(INNER, encoding='utf8')
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', HOME=str(t), USERPROFILE=str(t), APPDATA=str(t))
        r = subprocess.run([sys.executable, '-I', 'online_inner.py'], cwd=camp, capture_output=True, text=True, encoding='utf8', env=env)
        if r.returncode:
            check(False, 'campaign manipulators ran: ' + (r.stdout[-1500:] + r.stderr[-3000:]))
            return
        res = json.loads(r.stdout.strip().splitlines()[-1])
        for f in res['failures']:
            check(False, 'campaign: ' + f)
        check(not res['failures'], 'campaign: next boss, shop relic/booster/card, last card in Divine foil, next booster foil, reward card')


# ---------------------------------------------------------------- 3. browser
def browser_checks(game, python):
    from playwright.sync_api import sync_playwright
    fake = fake_server()
    origin = f'http://127.0.0.1:{fake.server_port}'
    launcher_dir = game / 'mods/.launcher'
    online_file = launcher_dir / 'online.json'
    core = game / 'mods/core_by_sairox'
    if online_file.exists() or core.exists():
        check(False, f'browser: {online_file} or {core} already exists; the test does not touch real files')
        return
    port = 4197
    launcher_dir.mkdir(parents=True, exist_ok=True)
    online_file.write_text(json.dumps({'rooms': origin, 'replays': origin, 'stats': origin}))
    (core / 'announce').mkdir(parents=True)
    # 1x1 PNG
    (core / 'announce/test.png').write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='))
    log = Path(tempfile.gettempdir()) / 'studio-online-test.log'
    env = dict(os.environ, YGO_STUDIO_ONLINE_TEST='1', YGO_ROGUE_PORT=str(port))
    out = open(log, 'w', encoding='utf8')
    proc = subprocess.Popen(python + [str(game / 'modloader/launcher.py'), '--no-browser'], cwd=game, stdout=out, stderr=subprocess.STDOUT, env=env)
    try:
        for _ in range(240):
            time.sleep(1)
            if re.search(r'Modded game: http://127\.0\.0\.1:\d+/', log.read_text(encoding='utf8', errors='replace')) or proc.poll() is not None:
                break
        check(proc.poll() is None, 'browser: the launcher started with online.json')
        if proc.poll() is not None:
            print(log.read_text(encoding='utf8', errors='replace')[-3000:])
            return
        sys.path.insert(0, str(game / 'modloader'))
        import launcher as l
        with sync_playwright() as pw:
            # STUDIO_TEST_CHROMIUM: a Chromium that is already installed (e.g. one Playwright did not download itself).
            browser = pw.chromium.launch(**({'executable_path': os.environ['STUDIO_TEST_CHROMIUM'], 'args': ['--no-sandbox']} if os.environ.get('STUDIO_TEST_CHROMIUM') else {}))
            page = browser.new_page()
            blocked = []
            page.on('requestfailed', lambda r: blocked.append(r.url))
            page.goto(f'http://127.0.0.1:{port}{l.GAME_PATH}')
            page.wait_for_function('()=>!!window.studioOnline', timeout=120000)
            # With mods installed the game asks first ("Start modded?"): answer like a player. The duel-log question waits for it.
            for _ in range(120):
                if page.evaluate('()=>!!document.querySelector(".studio-online-layer")'):
                    break
                for label in ('Start modded', 'Start sooner', 'Not now'):  # 'Not now': the game's own cloud save offer
                    button = page.get_by_text(label, exact=True)
                    if button.count() and button.first.is_visible():
                        button.first.click()
                page.wait_for_timeout(1000)
            # Studio 0.7.4: the username comes first, made with the save; it is fixed, so Save asks to confirm it. No Cancel.
            page.wait_for_selector('text=Choose your username', timeout=30000)
            check(page.locator('.studio-online-box button', has_text='Cancel').count() == 0, 'browser: the first-start username has no Cancel')
            page.fill('.studio-online-box input[type=text]', 'Taken')
            page.click('.studio-online-box button.primary')
            page.wait_for_selector('text=cannot be changed later. Press Save again', timeout=5000)
            check(not [1 for p, _ in Fake.calls if p == '/studio/name/claim'], 'browser: the name is not claimed before it is confirmed')
            page.click('.studio-online-box button.primary')
            page.wait_for_selector('text=Dieser Name ist schon vergeben.', timeout=10000)
            page.fill('.studio-online-box input[type=text]', 'Tester')
            page.click('.studio-online-box button.primary')
            page.click('.studio-online-box button.primary')
            page.wait_for_function('()=>studioOnline.user()?.name==="Tester"', timeout=10000)
            # Then the duel-log question, once, nothing pre-ticked.
            page.wait_for_selector('text=Help improve the CPU?', timeout=30000)
            page.click('text=Yes, send duel logs')
            check(page.evaluate('()=>studioOnline.consent()') == 'yes', 'browser: duel-log question answered')
            # The settings name the fixed username and have no way to change it.
            page.evaluate('()=>studioOnline.openSettings()')
            page.wait_for_selector('text=Your username is fixed', timeout=5000)
            check(page.locator('.studio-online-box button', has_text='Change username').count() == 0, 'browser: no "Change username" in the settings')
            page.click('.studio-online-box button.primary')
            # The info panel on the main menu: today's Daily board, the player's own line and the server status.
            # The username comes before the game has loaded: finish loading like a player, up to the title screen.
            for _ in range(180):
                if page.evaluate('()=>!!document.querySelector(".title")'):
                    break
                for label in ('Start modded', 'Start sooner', 'Not now'):  # 'Not now': the game's own cloud save offer
                    button = page.get_by_text(label, exact=True)
                    if button.count() and button.first.is_visible():
                        button.first.click()
                page.wait_for_timeout(1000)
            page.evaluate('()=>{const m=document.querySelector("#modal");if(m?.open)m.close();window.shadowTest?.go?.("title")}')
            page.wait_for_selector('.title[data-menu-page="main"] .studio-stats li', timeout=30000)
            panel = page.evaluate('()=>document.querySelector(".studio-stats").textContent')
            check('Sairox' in panel and 'You: #2' in panel and 'Server: online' in panel, f'browser: the Daily panel on the main menu ({panel[:160]!r})')
            # A Daily run sends its best result once (a worse or equal one is not sent again).
            daily = "{vagabund:{kind:'daily',date:new Date().toISOString().slice(0,10),journey:false},round:%d,loop:0,stage:'shop'}"
            before = len([1 for p, _ in Fake.calls if p == '/studio/daily/submit'])
            page.evaluate('async()=>{await studioOnline.submitDaily(' + daily % 4 + ',()=>9);await studioOnline.submitDaily(' + daily % 4 + ',()=>9);await studioOnline.submitDaily(' + daily % 2 + ',()=>9)}')
            sent = [b for p, b in Fake.calls if p == '/studio/daily/submit'][before:]
            check(len(sent) == 1 and sent[0]['board'] == 'daily' and sent[0]['wins'] == 4 and sent[0]['user'] == {'id': 'a' * 32, 'token': 'b' * 64}, f'browser: the Daily result is sent once ({sent})')
            # The first room call carries the username (already chosen: no question).
            page.evaluate(f'()=>{{window.created=fetch("{origin}/v2/create",{{method:"POST",headers:{{"Content-Type":"text/plain"}},body:JSON.stringify({{version:"0.2.63"}})}}).then(r=>r.json())}}')
            created = page.evaluate('()=>window.created')
            check(created.get('code') == 'ABCDE', f'browser: room created {created}')
            create = [b for p, b in Fake.calls if p == '/v2/create']
            check(create and create[-1].get('studioUser') == {'id': 'a' * 32, 'token': 'b' * 64}, f'browser: the room call carries the username ({create})')
            page.wait_for_selector('.studio-online-names', timeout=15000)
            names = page.inner_text('.studio-online-names')
            check('Tester' in names and 'Partner' in names, f'browser: names at the top: {names}')
            # An announcement from the admin panel, through a room hub, with a Core Mod picture.
            page.evaluate('()=>studioHubMessage(JSON.stringify({hub:"admin",action:{kind:"announce",id:"a1",text:"<b>Hallo</b> zusammen",image:"core:announce/test.png",volume:1,seconds:5}}))')
            page.wait_for_selector('.studio-announce', timeout=5000)
            text = page.inner_text('.studio-announce')
            loaded = page.wait_for_function('()=>{const i=document.querySelector(".studio-announce img");return i&&i.complete&&i.naturalWidth===1}', timeout=10000)
            check(text.strip() == '<b>Hallo</b> zusammen' and bool(loaded), f'browser: announcement as plain text with the picture ({text!r})')
            # The room version carries the Studio mark.
            # The modules from where the game loads them (game 0.2.67: /src/<area>/<name>).
            import e2e_browser
            e2e_browser.GAME = game
            version = page.evaluate('async()=>{const L=await import("%s");const {replayVersion}=await import("%s");return L.roomVersion(replayVersion)}' % (e2e_browser.module_url('mod-loader.js'), e2e_browser.module_url('replay-version.js')))
            check(bool(re.search(r'\+s[0-9a-f]{12}$', version)) and len(version) <= 64, f'browser: room version {version}')
            # A finished duel goes out as a duel log; one with a custom card never does.
            engine = "{turn:4,finished:{player:0},replayRecord:{format:'ygo-replay',version:1,players:'pve',ended:true,responses:[[1]],start:[[89631139,89631139],[46986414],8000,8000,5,%s,[],[]]}}"
            result = page.evaluate('async()=>studioOnline.sendDuelLog(' + engine % '11' + ')')
            logs = [b for p, b in Fake.calls if p == '/v1/duel-logs']
            ok = result == 'sent' and logs and logs[-1]['consent'] is True and logs[-1]['meta']['result'] == 'win' and logs[-1]['meta']['studio'] == l.STUDIO_VERSION
            if ok:
                record = json.loads(gzip.decompress(base64.b64decode(logs[-1]['log'])))
                ok = record['start'][0] == [89631139, 89631139]
            check(ok, f'browser: duel log sent ({result}, {logs[-1]["meta"] if logs else None})')
            result = page.evaluate('async()=>studioOnline.sendDuelLog(' + engine.replace('[46986414]', '[180000001]') % '12' + ')')
            check(result == 'custom' and len([1 for p, _ in Fake.calls if p == '/v1/duel-logs']) == len(logs), f'browser: no duel log with custom cards ({result})')
            # Maintenance from the admin panel: a bar at the bottom while it is on.
            Fake.maintenance = {'on': True, 'message': 'Update läuft, gleich wieder da', 'since': 1}
            on = page.evaluate('()=>studioOnline.checkMaintenance()')
            bar = page.inner_text('.studio-maintenance') if on else ''
            Fake.maintenance = {'on': False}
            off = page.evaluate('()=>studioOnline.checkMaintenance()')
            check(on is True and 'Update läuft, gleich wieder da' in bar and off is False and page.locator('.studio-maintenance').count() == 0,
                  f'browser: maintenance bar shown and removed ({on}, {bar!r}, {off})')
            # No other host: the page policy blocks it.
            refused = page.evaluate('async()=>{try{await fetch("https://example.com/");return false}catch{return true}}')
            check(refused, 'browser: other hosts are blocked')
            browser.close()
    finally:
        try:
            # The launcher's own "Stop game" (a one-file exe runs Python in a child process).
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'launcher'))
            from ygo_launcher import stop_tree
            stop_tree(proc)
        except Exception:
            proc.terminate()
            try:
                proc.wait(20)
            except subprocess.TimeoutExpired:
                proc.kill()
        out.close()
        fake.shutdown()
        online_file.unlink(missing_ok=True)
        try:
            launcher_dir.rmdir()
        except OSError:
            pass
        shutil.rmtree(core, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', type=Path, required=True)
    ap.add_argument('--browser', action='store_true')
    ap.add_argument('--python', default=None, help='Python (or the launcher exe) that runs the launcher for --browser')
    a = ap.parse_args(argv)
    game = a.game.resolve()
    os.environ.setdefault('YGO_STUDIO_ONLINE_TEST', '0')
    launcher_checks(game)
    campaign_checks(game)
    if a.browser:
        browser_checks(game, [a.python] if a.python else [sys.executable])
    print(f'{len(failures)} failed' if failures else 'All online checks passed.')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())

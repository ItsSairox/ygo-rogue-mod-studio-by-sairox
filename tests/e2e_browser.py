"""Browser end-to-end test of the modded game, the way a player starts it (Andi, 2026-12-16: "das muss stabil laufen").

Starts the Studio launcher server with the given Python (in CI: the launcher exe in interpreter mode), then in one
persistent browser profile:
  1. first start: the mod from mods/ is installed, trusted, loads with no message; a run with a mod duelist reaches
     its first duel;
  2. old browser data: the installed mod is rewritten the way Studio 0.4.x stored it (every file a Blob); after a
     reload it must still load with no message;
  3. restart: the server is stopped and started again (new launch id); the mod still loads with no message.
Only 127.0.0.1 is reachable from the page; every other request is blocked.

  python tests/e2e_browser.py --game <game root> --mod-id <id> --character <index> [--python <exe or python>]
"""
from pathlib import Path
import argparse, json, re, subprocess, sys, tempfile, time

from playwright.sync_api import sync_playwright

PORT = 4187


GAME = None   # the game root of the running server (start_server)


def module_url(name):
    """The URL the game itself loads its module `name` from (game 0.2.67: /src/<area>/<name>; older games: /<name>).
    Importing it from another URL would load a second copy of the module, with its own state."""
    web = Path(GAME) / 'android/web'
    found = sorted((web / 'src').glob('*/' + name)) if (web / 'src').is_dir() else []
    return '/' + (found[0].relative_to(web).as_posix() if found else name)


def start_server(python, game, log):
    global GAME
    GAME = game
    out = open(log, 'w', encoding='utf8')
    cmd = python + [str(game / 'modloader/launcher.py'), '--no-browser']
    proc = subprocess.Popen(cmd, cwd=game, stdout=out, stderr=subprocess.STDOUT)
    for _ in range(240):
        time.sleep(1)
        text = Path(log).read_text(encoding='utf8', errors='replace')
        m = re.search(r'Modded game: (http://127\.0\.0\.1:\d+/studio-start\.html\?launch=[0-9a-f]+)', text)
        if m:
            return proc, m.group(1)
        if proc.poll() is not None:
            break
    raise SystemExit('The launcher server did not start:\n' + Path(log).read_text(encoding='utf8', errors='replace')[-4000:])


def stop_server(proc):
    # The same way the launcher's "Stop game" does it (a one-file exe runs Python in a child process).
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'launcher'))
    from ygo_launcher import stop_tree
    stop_tree(proc)


def open_game(page, url):
    page.goto(url)
    page.wait_for_function("()=>!document.getElementById('studio-launch').disabled", timeout=120000)
    page.click('#studio-launch')
    # The game may ask "Start with mods?" and "Preload game?"; answer like a player who wants the mods.
    for _ in range(480):
        if page.evaluate('()=>!!(window.shadowTest&&window.shadowTest.state().profile&&document.querySelector(".title,.title-version,main,#app"))&&!document.querySelector(".loading")'):
            break
        for text in ('Start modded', 'Start sooner'):
            button = page.get_by_text(text, exact=True)
            if button.count() and button.first.is_visible():
                button.first.click()
        page.wait_for_timeout(500)
    else:
        raise AssertionError('the game did not reach its title screen: ' + page.inner_text('body')[:300])
    page.wait_for_timeout(3000)
    # Studio 0.8.0: a broken page head (the security policy rewritten inside a comment) dropped the game's stylesheet.
    rules = page.evaluate('()=>[...document.styleSheets].filter(s=>(s.href||"").includes("/mobile.css")).map(s=>s.cssRules.length)')
    assert rules and rules[0] > 1000, f'the game\'s stylesheet is not loaded: {rules}'


def python_run(page, code):
    """Runs Python in the game's own Python worker (the test's way to set up a save, like a cheat code would)."""
    worker = next(w for w in page.workers if 'python-worker' in w.url)
    worker.evaluate('code=>{self.onmessage({data:{id:"e2e-test",op:"run",args:[code,{}]}})}', code)
    page.wait_for_timeout(1500)


def unlock(page, character):
    """GX duelists unlock by winning runs (GX mod 1.1.0); the test unlocks the one it plays, as a debug code does."""
    python_run(page, f"import storage, debug_codes\np = storage.profile()\ndebug_codes.apply(p, {int(character)}, 0)\n"
                     "storage.write(storage.ROOT / 'profile.json', p)")


def mods_info(page):
    return page.evaluate('(async()=>{const L=await import("%s");return L.modsInfo()})()' % module_url('mod-loader.js'))


def check_loaded(page, mod_id, step):
    info = mods_info(page)
    ids = [m['id'] for m in info['mods']]
    problems = info.get('problems') or []
    print(f'[{step}] mods: {ids}, messages: {problems}', flush=True)
    assert mod_id in ids, f'{step}: mod {mod_id} is not loaded'
    assert not problems, f'{step}: the game shows mod messages: {problems}'


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', type=Path, required=True)
    ap.add_argument('--mod-id', required=True)
    ap.add_argument('--character', type=int, required=True)
    ap.add_argument('--python', default=sys.executable)
    ap.add_argument('--shots', type=Path, default=Path('e2e-shots'))
    a = ap.parse_args(argv)
    game = a.game.resolve()
    python = [a.python] if a.python.lower().endswith('.exe') else [a.python, '-B']
    a.shots.mkdir(exist_ok=True)
    errors, blocked = [], []
    with tempfile.TemporaryDirectory() as profile, sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(profile, viewport={'width': 1280, 'height': 860},
                                                    args=['--no-sandbox'])

        def route(r):
            u = r.request.url
            if u.startswith(('http://127.0.0.1', 'blob:', 'data:')):
                r.continue_()
            else:
                blocked.append(u)
                r.abort()
        ctx.route('**/*', route)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)))
        proc, url = start_server(python, game, a.shots / 'server-1.log')
        try:
            # 1. First start
            open_game(page, url)
            page.evaluate(f'(async()=>{{const S=await import({json.dumps(module_url('mod-store.js'))});await S.updateMod({json.dumps(a.mod_id)},{{trusted:true}});return 1}})()')
            page.reload()
            open_game(page, url)
            check_loaded(page, a.mod_id, 'first start')
            # The in-game wiki (Studio 0.7): index from the running game, the booster finder, the page itself.
            wiki = page.evaluate("""(async()=>{const t=window.shadowTest;const d=await t.command('studio-wiki',null);
                const neos=Object.keys(d.packs.find(p=>Object.keys(p.cards).includes('89943723'))?.cards||{}).length;
                const f=await t.command('studio-wiki-card',{id:89943723});
                return {packs:d.packs.length,duelists:d.characters.filter(c=>c.playable).length,relics:d.relics.length,eras:d.eras.length,neos,finder:f.packs.length}})()""")
            print('[first start] wiki:', wiki, flush=True)
            assert wiki['packs'] > 100 and wiki['eras'] >= 2 and wiki['finder'] > 0, f'the wiki index is incomplete: {wiki}'
            # The wiki is no main menu card (Studio 0.7.3): the book button on the title screen opens it over the screen.
            page.evaluate("""(async()=>{const m=await import('/studio-wiki.js');m.studioWikiOpen('finder');document.querySelector('.studio-wiki-title-button').click()})()""")
            page.wait_for_selector('.studio-wiki-overlay .wiki-layout', timeout=120000)
            page.wait_for_selector('.studio-wiki-overlay .wiki-nav [data-wiki-go="mod"]', timeout=60000)
            page.screenshot(path=str(a.shots / '0-wiki.png'))
            # A game window over the wiki (the "What's new" of a fresh profile) takes the first Esc, as it should.
            for _ in range(5):
                if not page.evaluate("!!document.querySelector('dialog[open]')"):
                    break
                page.keyboard.press('Escape')
                page.wait_for_timeout(300)
            page.keyboard.press('Escape')
            page.wait_for_selector('.studio-wiki-overlay', state='detached', timeout=10000)
            assert page.evaluate("window.shadowTest.screen()") == 'title', 'Esc did not close the wiki back to the title screen'
            unlock(page, a.character)
            run = page.evaluate(f'''(async()=>{{const t=window.shadowTest;await t.command("new",{{character:{a.character},level:0,variant:0,slot:1,replace:true}});
                await t.command("auto");const r=t.state().run;return {{character:r.character,packs:r.pack_ids,routes:r.routes}}}})()''')
            print('[first start] run:', run, flush=True)
            assert run['character'] == a.character
            duel = page.evaluate('''(async()=>{const t=window.shadowTest;const run=t.state().run;t.startDuel(false,run.routes[0]);
                for(let i=0;i<120&&!(t.screen()==='duel'&&t.engine());i++)await new Promise(r=>setTimeout(r,1000));
                const e=t.engine(),d=e?.data||{};return {screen:t.screen(),engine:!!e,synchro:Object.keys(d).filter(i=>Number(d[i].type)&0x2000).length}})()''')
            print('[first start] duel:', duel, flush=True)
            page.screenshot(path=str(a.shots / '1-duel.png'))
            assert duel['screen'] == 'duel' and duel['engine'], f'the first duel did not start: {duel}'
            assert duel['synchro'] > 0, 'the engine knows no Synchro Monster'
            # 2. Old browser data (Studio 0.4.x stored every file as a Blob)
            converted = page.evaluate(f'''(async()=>{{const db=await new Promise((ok,no)=>{{const r=indexedDB.open("ygo-mods");r.onsuccess=()=>ok(r.result);r.onerror=()=>no(r.error)}});
                const st=db.transaction("mods","readwrite").objectStore("mods");
                const rec=await new Promise(ok=>{{const g=st.get({json.dumps(a.mod_id)});g.onsuccess=()=>ok(g.result)}});
                let n=0;for(const [p,v] of rec.files)if(!(v instanceof Blob)){{rec.files.set(p,new Blob([v]));n++}}
                await new Promise(ok=>{{const q=st.put(rec);q.onsuccess=ok}});return n}})()''')
            print(f'[old data] {converted} stored files turned into Blobs', flush=True)
            assert converted > 0
            page.reload()
            open_game(page, url)
            check_loaded(page, a.mod_id, 'old data')
        finally:
            stop_server(proc)
        # 3. Restart (new server, new launch id, same browser profile)
        proc, url = start_server(python, game, a.shots / 'server-2.log')
        try:
            open_game(page, url)
            check_loaded(page, a.mod_id, 'restart')
            page.screenshot(path=str(a.shots / '3-restart.png'))
        finally:
            stop_server(proc)
        ctx.close()
    print('page errors:', errors[:10])
    print('blocked non-local requests:', len(blocked), blocked[:5])
    assert not errors, f'page errors: {errors[:5]}'
    print('PASS: first start, first duel, old browser data, restart')
    return 0


if __name__ == '__main__':
    sys.exit(main())

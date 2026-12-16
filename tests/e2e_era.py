"""Browser test of the Era Mode mod on the modded game (needs the GX mod and the Era Mode mod in the game's mods/).

  1. Both mods load with no message once trusted.
  2. An Era Journey started with Yami Yugi plays the Vagabund, offers 1 of 3 relics and sells Yami Yugi's pack.
  3. The run is moved to the shop after duel 9 (the end of the Duel Monsters era): the era choice opens by itself,
     a GX duelist is picked, their cards join the pool and their pack becomes the run's character pack.
  4. After a reload the choice is kept and not asked again; the next opponents are GX duelists.

  python tests/e2e_era.py --game <game root> [--python <exe or python>]
"""
from pathlib import Path
import argparse, json, sys, tempfile

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e2e_browser import start_server, stop_server, open_game, check_loaded

GX = 'gx_expansion_by_sairox_ed954222255b'
ERA = 'era_mode_by_sairox'
# The run jumps to the shop after duel 9, the way the game leaves it after a won boss duel.
JUMP = """
import mobile_backend as m, campaign, random
r = m.run
r['round'] = 9; r['stage'] = 'shop'; r['duel'] = None
campaign.restock(r, random.Random(3))
campaign.routes(r, random.Random(4))
campaign.save(r)
"""


def python_run(page, code):
    worker = next(w for w in page.workers if 'python-worker' in w.url)
    worker.evaluate('code=>{self.onmessage({data:{id:"era-test",op:"run",args:[code,{}]}})}', code)
    page.wait_for_timeout(1500)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', type=Path, required=True)
    ap.add_argument('--python', default=sys.executable)
    ap.add_argument('--shots', type=Path, default=Path('e2e-shots'))
    a = ap.parse_args(argv)
    game = a.game.resolve()
    python = [a.python] if a.python.lower().endswith('.exe') else [a.python, '-B']
    a.shots.mkdir(exist_ok=True)
    errors = []
    with tempfile.TemporaryDirectory() as profile, sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(profile, viewport={'width': 1280, 'height': 860}, args=['--no-sandbox'])
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('http://127.0.0.1', 'blob:', 'data:')) else r.abort())
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)))
        proc, url = start_server(python, game, a.shots / 'era-server.log')
        try:
            open_game(page, url)
            for mod in (GX, ERA):
                page.evaluate(f'(async()=>{{const S=await import("/mod-store.js");await S.updateMod({json.dumps(mod)},{{trusted:true}});return 1}})()')
            page.reload()
            open_game(page, url)
            check_loaded(page, GX, 'era: GX')
            check_loaded(page, ERA, 'era: Era Mode')
            start = page.evaluate('''(async()=>{const t=window.shadowTest;
                await t.command("new",{character:0,level:0,variant:0,slot:1,replace:true,mode:"era-journey"});
                const r=t.state().run;
                return {character:r.character,shop_pack_character:r.shop_pack_character,era:r.era_mode,offer:r.relic_offer,duels:r.journey?.duels?.length}})()''')
            print('[start]', json.dumps(start)[:600], flush=True)
            assert start['era'] and start['era']['era'] == 0 and not start['era'].get('invalid'), start
            assert start['shop_pack_character'] == 0, start
            assert len(start['offer']['options']) == 3, start
            assert start['duels'] == 18, start
            page.evaluate('(()=>{const m=document.querySelector("#modal");if(m?.open)m.close();window.shadowTest.go("draft")})()')
            page.wait_for_timeout(2500)
            page.screenshot(path=str(a.shots / 'era-1-start.png'))
            relic = start['offer']['options'][0]
            page.evaluate(f'window.shadowTest.command("relic-pick",{json.dumps(relic)})')
            page.wait_for_timeout(1000)
            python_run(page, JUMP)
            page.evaluate('(async()=>{const t=window.shadowTest;await t.command("free-packs-seen");t.go("shop")})()')
            page.wait_for_selector('#modal [data-era-pick]', timeout=30000)
            page.wait_for_timeout(800)
            page.screenshot(path=str(a.shots / 'era-2-choice.png'))
            options = page.eval_on_selector_all('#modal [data-era-pick]', 'bs=>bs.map(b=>b.dataset.eraPick)')
            print('[choice] options:', options, flush=True)
            assert len(options) == 4 and options[-1] == 'keep', options
            before = page.evaluate('window.shadowTest.state().run.pool.length')
            page.click(f'#modal [data-era-pick="{options[0]}"]')
            page.wait_for_function('()=>{const r=window.shadowTest.state().run;return r.era_mode&&r.era_mode.era===1}', timeout=30000)
            page.wait_for_timeout(1500)
            page.screenshot(path=str(a.shots / 'era-3-picked.png'))
            after = page.evaluate('(()=>{const r=window.shadowTest.state().run;return {pool:r.pool.length,host:r.era_mode.host,shop_pack_character:r.shop_pack_character,routes:r.routes}})()')
            print('[choice] after:', after, 'pool before', before, flush=True)
            assert after['host'] == int(options[0]) and after['shop_pack_character'] == int(options[0]), after
            assert after['pool'] > before, 'the choice gave no cards'
            page.reload()
            open_game(page, url)
            page.evaluate('(async()=>{const t=window.shadowTest;await t.command("select-slot",1);t.go("shop")})()')
            page.wait_for_timeout(4000)
            again = page.evaluate('''(async()=>{const t=window.shadowTest,r=t.state().run,e=await t.command("mod:era_mode_by_sairox:state");
                return {era:r.era_mode.era,host:r.era_mode.host,asked:!!document.querySelector('#modal[open] [data-era-pick]'),
                        routes:e.result?.routes||e.routes||[]}})()''')
            print('[reload]', json.dumps(again)[:600], flush=True)
            page.evaluate('(()=>{const m=document.querySelector("#modal");if(m?.open)m.close();window.shadowTest.go("routes")})()')
            page.wait_for_timeout(2500)
            page.screenshot(path=str(a.shots / 'era-4-reload.png'))
            assert again['era'] == 1 and again['host'] == after['host'] and not again['asked'], again
            assert again['routes'] and all(o['era'] == 1 for o in again['routes']), again
        finally:
            stop_server(proc)
        ctx.close()
    print('page errors:', errors[:10])
    assert not errors, f'page errors: {errors[:5]}'
    print('PASS: Era Journey start, era choice, reload')
    return 0


if __name__ == '__main__':
    sys.exit(main())

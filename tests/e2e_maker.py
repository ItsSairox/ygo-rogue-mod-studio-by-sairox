"""Browser test of the Mod Maker: starts the Maker server like the launcher does, imports a mod in the page, opens every
page, edits and saves entries with the forms, duplicates and deletes a duelist, checks and exports the mod.

python tests/e2e_maker.py --game <game folder> --mod tests/fixtures/<mod>.ygomod [--python <exe>] [--shots <folder>]
The game folder needs the Studio files (modloader/). The test project is deleted at the end."""
from pathlib import Path
import argparse, json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.request, zipfile

ROOT = Path(__file__).resolve().parents[1]
FAILED = []


def check(ok, text):
    print(('ok   ' if ok else 'FAIL ') + text, flush=True)
    if not ok:
        FAILED.append(text)


def start_server(python, game):
    script = Path(game) / 'modloader/maker/server.py'
    if not script.is_file():
        script = ROOT / 'modloader/maker/server.py'
    env = dict(os.environ, PYTHONIOENCODING='utf8', PYTHONUNBUFFERED='1')
    proc = subprocess.Popen([python, str(script), '--game', str(game), '--no-browser'], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding='utf8', errors='replace', env=env)
    found, lines = [], []

    def read():
        for line in proc.stdout:
            lines.append(line.rstrip())
            m = re.search(r'(http://127\.0\.0\.1:\d+/\S*)', line)
            if m and not found:
                found.append(m.group(1))
    threading.Thread(target=read, daemon=True).start()
    end = time.time() + 120
    while not found and time.time() < end and proc.poll() is None:
        time.sleep(0.2)
    if not found:
        proc.kill()
        print('\n'.join(lines[-40:]))
        raise SystemExit('The Mod Maker did not start.')
    return proc, found[0], lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', required=True)
    ap.add_argument('--mod', required=True)
    ap.add_argument('--python', default=sys.executable)
    ap.add_argument('--shots')
    ap.add_argument('--chromium', help='a Chromium binary when Playwright has no browser of its own')
    a = ap.parse_args()
    game, mod = Path(a.game).resolve(), Path(a.mod).resolve()
    with zipfile.ZipFile(mod) as z:
        mod_id = json.loads(z.read('mod.json').decode('utf-8-sig'))['id']
    projects = game / 'mod-projects'
    if projects.is_dir() and any(json.loads((p / 'mod.json').read_text(encoding='utf-8-sig')).get('id') == mod_id
                                 for p in projects.iterdir() if (p / 'mod.json').is_file()):
        raise SystemExit(f'{projects} already has a project of {mod_id}; the test does not touch it.')
    exported = game / 'mods' / f'{mod_id}.ygomod'
    backup = exported.read_bytes() if exported.is_file() else None
    shots = Path(a.shots) if a.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright
    proc, url, log = start_server(a.python, game)
    folder = None
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(**({'executable_path': a.chromium} if a.chromium else {}))
            page = browser.new_page(viewport={'width': 1400, 'height': 900}, bypass_csp=True)  # the test waits with page scripts
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('console', lambda m: errors.append(m.text) if m.type == 'error' and not m.text.startswith(('Failed to load resource', 'OCG')) else None)  # OCG: the test's own broken Lua
            token = re.search(r't=([^&]+)', url).group(1)
            api = lambda path: json.loads(urllib.request.urlopen(urllib.request.Request(url.split('#')[0] + 'api/' + path, headers={'X-Maker-Token': token}), timeout=60).read())

            def shot(name):
                if shots:
                    page.screenshot(path=str(shots / f'maker-{name}.png'))

            def clear_toast():
                page.evaluate("document.getElementById('toast').textContent = ''")

            def toast_text():
                page.wait_for_function("document.getElementById('toast').textContent.trim() !== ''", timeout=60000)
                return page.inner_text('#toast')

            def main_ok(name):
                page.wait_for_function("!document.getElementById('main').innerText.includes('Loading…')", timeout=60000)
                text = page.inner_text('#main')
                bad = [w for w in ('Something went wrong', '[object ', 'undefined', 'NaN') if w in text]
                check(not bad, f'page {name} shows no broken text' + (f' ({", ".join(bad)})' if bad else ''))

            page.goto(url)
            page.wait_for_selector('text=My mods')
            check(True, 'the Maker page loads')
            shot('1-projects')
            with page.expect_response(lambda r: 'import-mod' in r.url, timeout=300000) as resp:
                page.set_input_files('input[type=file]', str(mod))
            check(resp.value.ok, 'importing the .ygomod in the page works')
            page.wait_for_url(re.compile(r'#/mod$'), timeout=300000)
            page.wait_for_selector('#nav >> text=Boosters')
            summary = api('summary')
            folder = summary.get('folder') or summary.get('manifest', {}).get('folder')
            check(summary['manifest']['id'] == mod_id, 'the imported mod is open')
            shot('2-mod')

            for kind in ('mod', 'packs', 'characters', 'relics', 'decks', 'cards', 'shop_categories', 'relic_weights', 'shop_items',
                         'starter_decks', 'achievements', 'curses', 'sleeves', 'lines', 'wiki', 'check', 'advanced'):
                page.evaluate('k => location.hash = "#/" + k', kind)
                main_ok(kind)
                shot('page-' + kind)

            # The guide, in both languages.
            for lang, title in (('English', 'Mod Maker guide'), ('Deutsch', 'Anleitung zum Mod Maker')):
                page.evaluate('location.hash = "#/guide"')
                page.click(f'button:text-is("{lang}")')
                page.wait_for_function('t => document.querySelector(".guide h1")?.textContent === t', arg=title, timeout=30000)
                check(page.locator('.guide h2').count() >= 10, f'the guide ({lang}) shows its chapters')
            shot('guide')

            # Wiki pages: the mod's own pages, a new page with a picture, saved into the mod (Studio 0.8).
            page.evaluate('location.hash = "#/wiki"')
            main_ok('wiki')
            listed = api('wiki')
            check(isinstance(listed.get('pages'), list), f'the wiki page lists the mod\'s pages ({len(listed.get("pages", []))})')
            req = urllib.request.Request(url.split('#')[0] + 'api/wiki-page/e2e-test/en', data=json.dumps({'text': '# E2E test page\n\nHello **wiki**.\n\n{{card:89631139}}\n'}).encode(),
                                         method='POST', headers={'X-Maker-Token': token, 'Content-Type': 'application/json'})
            urllib.request.urlopen(req, timeout=60).read()
            page.evaluate('location.hash = "#/wiki/e2e-test"')
            page.wait_for_selector('.wiki-preview b', timeout=30000)
            check(page.inner_text('.wiki-preview') .find('Hello') >= 0, 'a wiki page opens in the editor with its preview')
            import base64
            png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
            pic = Path(tempfile.gettempdir()) / 'e2e-wiki.png'
            pic.write_bytes(png)
            with page.expect_response(lambda r: 'wiki-media' in r.url and r.request.method == 'POST', timeout=60000) as resp:
                page.set_input_files('.wiki-maker ~ .panel input[type=file]', str(pic))
            check(resp.value.ok, 'uploading a picture for the wiki works')
            page.wait_for_selector('.wiki-media-item:has-text("e2e-wiki") button:text-is("Insert")', timeout=60000)
            page.click('.wiki-media-item:has-text("e2e-wiki") button:text-is("Insert")')
            clear_toast()
            page.click('.wiki-edit button:text-is("Save")')
            text = toast_text()
            check('Saved' in text, 'saving a wiki page works: ' + text)
            saved = api('wiki-page/e2e-test/en')['text']
            check('![Picture](media/e2e-wiki' in saved, 'the inserted picture is in the saved page')
            shot('wiki')

            # Rename the first booster with the form and save it.
            page.evaluate('location.hash = "#/packs"')
            page.wait_for_selector('#main tbody tr')
            page.click('#main tbody tr >> nth=0')
            page.wait_for_selector('.sticky-actions >> text=Save')
            main_ok('booster form')
            for i in range(page.locator('.tabs .tab').count()):
                tab = page.locator('.tabs .tab').nth(i)
                label = tab.inner_text()
                tab.click()
                main_ok('booster tab ' + label)
            page.click('.tabs .tab >> nth=0')
            key = page.evaluate('decodeURIComponent(location.hash.split("/")[2])')
            name = page.locator('.field:has(.label:text-is("Name")) input').first
            name.fill('Renamed by the browser test')
            clear_toast()
            page.click('.sticky-actions >> text=Save')
            text = toast_text()
            check('Saved' in text, 'saving the booster form shows "Saved": ' + text)
            rec = api(f'record/packs/{key}')
            check(rec.get('name') == 'Renamed by the browser test', 'the new booster name is in the project')
            shot('3-booster')

            # Every tab of a duelist renders.
            page.evaluate('location.hash = "#/characters"')
            page.wait_for_selector('#main tbody tr')
            page.click('#main tbody tr >> nth=0')
            page.wait_for_selector('.sticky-actions >> text=Save')
            for i in range(page.locator('.tabs .tab').count()):
                tab = page.locator('.tabs .tab').nth(i)
                label = tab.inner_text()
                tab.click()
                main_ok('duelist tab ' + label)
            shot('4-duelist')

            # A new relic made with the form.
            page.evaluate('location.hash = "#/relics/new"')
            page.wait_for_selector('.sticky-actions >> text=Save')
            page.locator('.field:has(.label:text-is("Name")) input').first.fill('Browser Test Relic')
            page.locator('.field:has(.label:text-is("Text (empty = written from the effects)")) textarea').first.fill('Gain 100 LP.')
            before = len(api('list/relics'))
            clear_toast()
            page.click('.sticky-actions >> text=Save')
            check('Saved' in toast_text(), 'saving a new relic shows "Saved"')
            page.wait_for_function('!location.hash.endsWith("/new")', timeout=30000)
            check(len(api('list/relics')) == before + 1, 'the new relic is in the list')

            # Duplicate a duelist, then delete the copy.
            page.evaluate('location.hash = "#/characters"')
            page.wait_for_selector('#main tbody tr')
            count = len(api('list/characters'))
            page.click('#main tbody tr >> nth=0 >> text=Duplicate')
            page.wait_for_function('/#\\/characters\\/./.test(location.hash)', timeout=30000)
            copy_key = page.evaluate('decodeURIComponent(location.hash.split("/")[2])')
            check(len(api('list/characters')) == count + 1, 'duplicating a duelist adds one')
            page.evaluate('location.hash = "#/characters"')
            page.wait_for_selector('#main tbody tr')
            copy_name = api(f'record/characters/{copy_key}')['name']
            page.fill('#main input[type=search]', copy_name)
            row = page.locator('#main tbody tr', has_text=copy_name).last
            clear_toast()
            row.locator('text=Delete').click()
            page.locator('.modal button', has_text='Delete').click()
            page.wait_for_function(f'document.getElementById("toast").textContent.includes("Deleted")', timeout=30000)
            check(len(api('list/characters')) == count, 'deleting the copy removes it again')

            # A new card of the mod's own: stats, an effect from the game's blocks with the game's text, an artwork.
            page.evaluate('location.hash = "#/cards"')
            page.wait_for_selector('text=+ New card')
            page.click('text=+ New card')
            page.wait_for_selector('.sticky-actions >> text=Save')
            page.locator('.field:has(.label:text-is("Name")) input').first.fill('Browser Test Dragon')
            page.select_option('.inline.stack:has-text("Type") select', 'Dragon')
            page.click('.tab:has-text("Effects")')
            page.click('text=+ Effect')
            page.click('.lane-conds >> text=+ Timing or condition')
            page.fill('.modal input[type=search]', 'Normal Summoned')
            page.click('.modal .ref-row >> nth=0')
            page.click('.lane-acts >> text=+ Action')
            page.fill('.modal input[type=search]', 'draw')
            page.click('.modal .ref-row:has-text("Draw 1 card")')
            page.wait_for_function("document.querySelector('.card-text') && /draw 1 card/i.test(document.querySelector('.card-text').textContent)", timeout=60000)
            check(True, 'the effect editor shows the text the game writes: ' + page.inner_text('.card-text'))
            shot('6-card-effects')
            clear_toast()
            page.click('.sticky-actions >> text=Save')
            text = toast_text()
            check('Saved' in text, 'saving the new card shows "Saved": ' + text)
            page.wait_for_function('/#\\/cards\\/\\d+/.test(location.hash)', timeout=30000)
            card_id = page.evaluate('location.hash.split("/")[2]')
            rec = api(f'record/cards/{card_id}')
            check(rec.get('race') == 'Dragon' and rec.get('effects', [{}])[0].get('acts', [{}])[0].get('k') == 'draw', 'the card is in the mod with its effect')
            page.wait_for_selector('.tab:has-text("Picture")')
            page.click('.tab:has-text("Picture")')
            from io import BytesIO
            from PIL import Image
            buf = BytesIO(); Image.new('RGB', (480, 480), (40, 120, 200)).save(buf, 'PNG')
            clear_toast()
            with page.expect_file_chooser() as fc:
                page.click('text=Upload picture…')
            fc.value.set_files(files=[{'name': 'art.png', 'mimeType': 'image/png', 'buffer': buf.getvalue()}])
            text = toast_text()
            check('Artwork added' in text, 'an artwork upload makes the card picture: ' + text)
            page.wait_for_selector('img.card-pic')
            shot('7-card-picture')

            # The same card as its own Lua script (Andi, 2026-12-17): the blocks become Lua, the script is checked and
            # played in the game's duel engine in the page, an error names its line, and the script is saved with the card.
            page.click('.tab:has-text("Effects")')
            page.click('.segmented button:has-text("Own Lua script")')
            page.click('.modal button:has-text("Turn the blocks into Lua")')
            page.wait_for_selector('textarea.lua-code', timeout=60000)
            good = page.input_value('textarea.lua-code')
            check('Randomizer.BuildReal' in good, 'the blocks become the Lua script the game makes from them')
            page.click('button:has-text("Check the script")')
            page.wait_for_selector('.lua-result', timeout=180000)
            text = page.inner_text('.lua-test-out')
            check('without errors' in text and 'Summon' in text, 'the script loads in the game\'s duel engine: ' + text[:200].replace('\n', ' '))
            page.fill('textarea.lua-code', 'local s,id=GetID()\nfunction s.initial_effect(c)\n\tlocal e1=Effect.CreateEffect(c)\n\te1:SetTypo(1)\nend\n')
            page.click('button:has-text("Check the script")')
            page.wait_for_selector('.lua-result.bad', timeout=60000)
            text = page.inner_text('.lua-result.bad')
            check('Line 4' in text and 'SetTypo' in text, 'a script error is shown with its line: ' + text[:200].replace('\n', ' '))
            page.fill('textarea.lua-code', good)
            page.click('button:has-text("Test duel…")')
            page.click('button:has-text("Start the duel")')
            page.wait_for_selector('.duel-board', timeout=180000)
            page.click('.duel-choices button.primary:has-text("Summon · Browser Test Dragon")')
            for _ in range(6):   # where it goes, then "If this card is Normal Summoned: You can draw 1 card." asks
                labels = page.eval_on_selector_all('.duel-choices button', 'bs => bs.map(b => b.textContent)')
                pick = next((x for x in labels if x.startswith('Yes') or x.startswith('Your monster zone')), None)
                if not pick:
                    break
                page.click(f'.duel-choices button:text-is("{pick}")')
            log = page.inner_text('.duel-log')
            check(('Browser Test Dragon activates' in log or 'You activate Browser Test Dragon' in log) and  # 0.2.69: "You activate X."
                  not page.query_selector('.duel-test .lua-result.bad'),
                  'in the test duel the Summoned card\'s Lua effect activates without errors')
            shot('7b-card-lua-test-duel')
            page.click('.modal-head button')
            clear_toast()
            page.click('.sticky-actions >> text=Save')
            text = toast_text()
            rec = api(f'record/cards/{card_id}')
            check('Saved' in text and 'Randomizer.BuildReal' in (rec.get('_lua') or '') and not rec.get('effects') and rec.get('desc'),
                  'the card is saved with its own Lua script instead of blocks: ' + text)
            # The saved card's page draws again (its picture), on its first tab, before we leave it.
            page.wait_for_selector('.tab.on:text-is("Card")', timeout=60000)
            check('draw 1 card' in page.input_value('textarea').lower(), 'the Lua card keeps the text its blocks wrote')

            # A Synchro Monster: its own timing block in the picker (not the Fusion/Ritual one), materials line, saved.
            page.evaluate('location.hash = "#/cards"')
            page.wait_for_selector('text=+ New card')
            page.click('text=+ New card')
            page.wait_for_selector('.sticky-actions >> text=Save')
            page.locator('.field:has(.label:text-is("Name")) input').first.fill('Browser Test Synchro')
            page.select_option('.inline.stack:has-text("Card kind") select', 'Synchro Monster')
            page.fill('.inline.stack:has-text("Level") input', '7')
            page.click('.tab:has-text("Effects")')
            page.click('text=+ Effect')
            page.click('.lane-conds >> text=+ Timing or condition')
            page.fill('.modal input[type=search]', 'Summoned')
            rows = page.locator('.modal .ref-row').all_inner_texts()
            check(any('If this card is Synchro Summoned' in r for r in rows) and not any('{how}' in r or 'Fusion Summoned' in r for r in rows),
                  'the picker offers "If this card is Synchro Summoned" for a Synchro Monster')
            page.click('.modal .ref-row:has-text("If this card is Synchro Summoned")')
            page.click('.lane-acts >> text=+ Action')
            page.fill('.modal input[type=search]', 'draw')
            page.click('.modal .ref-row:has-text("Draw 1 card")')
            page.wait_for_function("document.querySelector('.card-text') && /Synchro Summoned/.test(document.querySelector('.card-text').textContent)", timeout=60000)
            text = page.inner_text('.card-text')
            check(text.startswith('1 Tuner + 1+ non-Tuner monsters'), 'a Synchro Monster shows its materials line: ' + text)
            shot('8-synchro')
            clear_toast()
            page.click('.sticky-actions >> text=Save')
            text = toast_text()
            check('Saved' in text, 'saving the Synchro Monster shows "Saved": ' + text)
            page.wait_for_function('/#\\/cards\\/\\d+/.test(location.hash)', timeout=30000)
            synchro_id = page.evaluate('location.hash.split("/")[2]')
            rec = api(f'record/cards/{synchro_id}')
            check(rec.get('type') == 'Synchro Monster' and rec.get('synchro', {}).get('min') == 1, 'the Synchro Monster is in the mod with its materials')

            # A .ydk deck file imported on the decks page.
            page.evaluate('location.hash = "#/decks"')
            page.wait_for_selector('text=Import .ydk')
            some = [c[0] for c in api('catalog')['cards'][:40]]  # Extra Deck monsters among them move to the Extra Deck
            clear_toast()
            page.set_input_files('#main input[type=file]', files=[{'name': 'Browser_Test.ydk', 'mimeType': 'text/plain',
                                                                  'buffer': ('#main\n' + '\n'.join(map(str, some)) + '\n').encode()}])
            text = toast_text()
            nums = [int(x) for x in re.findall(r'(\d+) (?:main|extra|side)', text)]
            check(sum(nums) == 40, 'importing a .ydk deck on the decks page works: ' + text)
            page.wait_for_function('/#\\/decks\\/./.test(location.hash)', timeout=30000)
            main_ok('imported deck')
            deck_key = page.evaluate('decodeURIComponent(location.hash.split("/")[2])')
            urllib.request.urlopen(urllib.request.Request(url.split('#')[0] + 'api/record/decks/' + deck_key, method='DELETE', headers={'X-Maker-Token': token}), timeout=60)

            # Check and export.
            page.evaluate('location.hash = "#/check"')
            main_ok('check')
            shot('5-check')
            problems = api('validate')
            missing = [p for p in problems if not p['text'].endswith(('booster image missing', 'portrait missing'))]
            check(not missing, 'the mod passes the checks' + (': ' + '; '.join(p['text'] for p in missing[:5]) if missing else ''))
            if not problems:
                clear_toast()
                page.click('#btn-export')
                text = toast_text()
                check('Exported' in text, 'export from the page works: ' + text)
                check(exported.is_file() and zipfile.is_zipfile(exported), 'the exported .ygomod is in mods/')
                with zipfile.ZipFile(exported) as z:
                    names = set(z.namelist())
                check('wiki/e2e-test.md' in names and any(n.startswith('wiki/media/e2e-wiki') for n in names), 'the export holds the wiki page and its picture')
            check(not errors, 'no script errors in the page' + (': ' + ' | '.join(errors[:5]) if errors else ''))
            browser.close()
    finally:
        proc.kill()
        for p in (game / 'mod-projects').iterdir() if (game / 'mod-projects').is_dir() else []:
            try:
                if json.loads((p / 'mod.json').read_text(encoding='utf-8-sig')).get('id') == mod_id:
                    shutil.rmtree(p, ignore_errors=True)
            except (OSError, ValueError):
                pass
        if backup is not None:
            exported.write_bytes(backup)
        elif exported.is_file():
            exported.unlink()
    if FAILED:
        print(f'\n{len(FAILED)} failed')
        print('\n'.join(log[-30:]))
        raise SystemExit(1)
    print('\nAll Mod Maker browser checks passed.')


if __name__ == '__main__':
    main()

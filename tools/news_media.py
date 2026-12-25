"""Pictures and animations for the launcher's patch notes, recorded from the real game files (Andi, 2026-12-16: "für
jedes release ... patchnotes und vorschauen").

news/news.json names them per release ({"media": "<recipe>.<ext>"}); this tool records every one the current Studio version
needs into dist/news/news-<version>-<recipe>.<ext>, and CI attaches them to the release. A release whose notes are
missing, or name a recipe that does not exist, fails here.

  python tools/news_media.py --game GAME_DIR [--version 0.7.0]

Recipes:
  foils       every Studio foil finish on real card pictures, as a looping GIF
  era-relics  the Era Relics mod's relics (names and rules) as a picture
"""
from pathlib import Path
import argparse, base64, json, math, os, sys
from io import BytesIO

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'modloader'))
FINISHES = ['rare', 'super', 'ultra', 'secret', 'ultimate', 'ghost']
FOIL_CARDS = [89631139, 46986414, 74677422, 44519536, 40640057, 83764718]   # Blue-Eyes, Dark Magician, Red-Eyes, Left Leg, Kuriboh, Monster Reborn


def news(version):
    data = json.loads((REPO / 'news/news.json').read_text(encoding='utf8'))
    entry = next((e for e in data.get('releases', []) if e.get('version') == version), None)
    if not entry:
        raise SystemExit(f'news/news.json has no patch notes for {version}: add them before the release.')
    return entry


def media_names(entry):
    """Blocks name their media as <recipe>.<ext>, e.g. {"media": "foils.gif"}."""
    return [b['media'] for b in entry.get('blocks', []) if isinstance(b, dict) and b.get('media')]


def _card_picture(game, cid):
    for folder in ('android/web/public/assets/cards', 'android/web/assets/cards', 'assets/img/cards', 'assets/cards'):
        p = Path(game) / folder / f'{cid}.jpg'
        if p.is_file():
            return 'data:image/jpeg;base64,' + base64.b64encode(p.read_bytes()).decode()
    return None


def foils(game, out):
    from playwright.sync_api import sync_playwright
    from PIL import Image
    from test_foil_render import module
    here = REPO / 'modloader'
    css = (here / 'studio-foils.css').read_text(encoding='utf8')
    for name in ('studio-foil-galaxy.svg', 'studio-foil-circuit.svg'):
        css = css.replace(name, 'data:image/svg+xml;base64,' + base64.b64encode((here / name).read_bytes()).decode())
    pictures = [p for p in (_card_picture(game, c) for c in FOIL_CARDS) if p]
    if not pictures:
        raise SystemExit('No card pictures found in the game folder for the foil preview.')
    foil = module((here / 'studio-foils.js').read_text(encoding='utf8'), '', 'foilLayer')
    w, h, gap = 180, 262, 16
    cards = ''.join(f'<div class="card" style="left:{gap + i * (w + gap)}px"><img src="{pictures[i % len(pictures)]}">'
                    + '${F.foilLayer("' + f + '")}' + f'<b>{f.title()}</b></div>' for i, f in enumerate(FINISHES))
    script = f'const F={foil};document.querySelector("#cards").innerHTML=`{cards}`;window.ready=true;'
    page_css = (f'body{{margin:0;background:#14161c;font:600 14px Segoe UI,Arial}}.card{{position:absolute;top:{gap}px;width:{w}px;'
                f'height:{h}px}}.card>img{{width:{w}px;height:{h}px;display:block;border-radius:6px}}.card>b{{position:absolute;'
                f'top:{h + 8}px;width:100%;text-align:center;color:#e8e2d0}}')
    size = (gap + len(FINISHES) * (w + gap), h + 2 * gap + 22)
    with sync_playwright() as pw:
        opts = {'headless': True, 'args': ['--no-sandbox']}
        if os.environ.get('CHROMIUM'):
            opts['executable_path'] = os.environ['CHROMIUM']
        browser = pw.chromium.launch(**opts)
        pg = browser.new_page(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1)
        pg.set_content('<!doctype html><style>' + css + page_css + '</style><div id="cards"></div><script type="module">' + script + '</script>')
        pg.wait_for_function('window.ready===true', timeout=10000)
        pg.wait_for_function('[...document.images].every(i=>i.complete&&i.naturalWidth)')
        durs = pg.evaluate('document.getAnimations().map(a=>a.effect.getTiming().duration)')
        cycle = min(12.0, math.lcm(*[max(1, round(d / 100)) for d in durs]) / 10) if durs else 4.0
        frames = []
        n = 24
        for k in range(n):
            t = cycle * k / n
            pg.evaluate('t=>{for(const a of document.getAnimations()){const d=a.effect.getTiming().duration,del=a.effect.getTiming().delay||0;a.pause();a.currentTime=del+((t*1000)%d)}}', t)
            pg.evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
            frames.append(Image.open(BytesIO(pg.screenshot())).convert('RGB'))
        browser.close()
    scale = 0.75
    frames = [f.resize((round(f.width * scale), round(f.height * scale)), Image.Resampling.LANCZOS) for f in frames]
    pal = [f.quantize(colors=160, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in frames]
    pal[0].save(out, save_all=True, append_images=pal[1:], duration=round(cycle * 1000 / n), loop=0, optimize=True)
    return out


def era_relics(game, out):
    from playwright.sync_api import sync_playwright
    import html
    relics = json.loads((REPO / 'mods/era-relics/relics.json').read_text(encoding='utf8'))['add']
    rows = [r for r in relics if not r['key'].endswith(('_5ds', '_zexal'))]
    tiles = ''.join(f'<div class="r"><b>{html.escape(r["name"])}</b><p>{html.escape(r["description"])}</p></div>' for r in rows)
    page = ('<!doctype html><style>body{margin:0;background:#14161c;font:15px Segoe UI,Arial;color:#e8e2d0}'
            '#w{display:grid;grid-template-columns:1fr 1fr;gap:12px;padding:16px;width:728px}'
            '.r{background:#1f2330;border:1px solid #3a3f52;border-radius:8px;padding:10px 14px}'
            '.r b{color:#f0c96b;font-size:17px}.r p{margin:6px 0 0;line-height:1.35}</style><div id="w">' + tiles + '</div>')
    with sync_playwright() as pw:
        opts = {'headless': True, 'args': ['--no-sandbox']}
        if os.environ.get('CHROMIUM'):
            opts['executable_path'] = os.environ['CHROMIUM']
        browser = pw.chromium.launch(**opts)
        pg = browser.new_page(viewport={'width': 760, 'height': 400}, device_scale_factor=1)
        pg.set_content(page)
        pg.locator('#w').screenshot(path=str(out))
        browser.close()
    return out


RECIPES = {'foils': (foils, 'gif'), 'era-relics': (era_relics, 'png')}


def asset_name(version, recipe):
    return f'news-{version}-{recipe}.{RECIPES[recipe][1]}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', type=Path, required=True)
    ap.add_argument('--version')
    a = ap.parse_args()
    import update_studio as up
    version = a.version or up.installed_studio(REPO)
    entry = news(version)
    out_dir = REPO / 'dist/news'
    out_dir.mkdir(parents=True, exist_ok=True)
    for media in media_names(entry):
        recipe, _, ext = media.rpartition('.')
        if recipe not in RECIPES or RECIPES[recipe][1] != ext:
            raise SystemExit(f'news/news.json: no recipe "{media}" in tools/news_media.py')
        fn, _ = RECIPES[recipe]
        path = fn(a.game, out_dir / asset_name(version, recipe))
        print(f'{path.relative_to(REPO)}  {path.stat().st_size // 1024} KiB')


if __name__ == '__main__':
    main()

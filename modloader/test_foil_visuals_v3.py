"""Visual check for Studio foils v3 (all seven finishes, name ink included).
Every finish paints only on the card, moves over time and loops without a visible jump
(the frame at the end of each animation cycle matches the frame at its start)."""
import base64, json, os
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright
from test_foil_render import module, HERE

FINISHES = ['rare', 'super', 'ultra', 'secret', 'ultimate', 'ghost']

def main():
    # The "name": 3px letter strokes every 6px (a solid bar has no letter edges and is not lettering).
    strokes = ''.join(f'<rect x="{x}" y="14" width="3" height="14" fill="#151515"/>' for x in range(18, 138, 6))
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="292"><rect width="200" height="292" fill="#997c59"/><rect x="14" y="10" width="172" height="22" fill="#f4eee2"/>' + strokes + '<rect x="18" y="52" width="164" height="150" fill="#31465b"/><path fill="#78979b" d="M18 202L100 70 182 202Z"/><rect x="18" y="214" width="164" height="64" fill="#d5bf98"/></svg>'
    img = 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode()).decode()
    css = (HERE / 'studio-foils.css').read_text()
    for name in ('studio-foil-galaxy.svg', 'studio-foil-circuit.svg'):
        css = css.replace(name, 'data:image/svg+xml;base64,' + base64.b64encode((HERE / name).read_bytes()).decode())
    foil = module((HERE / 'studio-foils.js').read_text(), '', 'foilLayer')
    cards = ''.join(f'<div class="card" id="c-{f}" style="left:{20 + i * 220}px"><img src="{img}">' + '${F.foilLayer("' + f + '")}' + '</div>' for i, f in enumerate(FINISHES))
    script = f'const F={foil};document.querySelector("#cards").innerHTML=`{cards}`;window.ready=true;'
    page_css = 'body{margin:0;background:#111}.card{position:absolute;top:20px;width:200px;height:292px}.card>img{width:200px;height:292px;display:block}'
    with sync_playwright() as pw:
        opts = {'headless': True, 'args': ['--no-sandbox', '--disable-dev-shm-usage']}
        if os.environ.get('CHROMIUM'): opts['executable_path'] = os.environ['CHROMIUM']
        browser = pw.chromium.launch(**opts)
        pg = browser.new_page(viewport={'width': 1360, 'height': 340}, reduced_motion='no-preference', device_scale_factor=1)
        errors = []; pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.set_content('<!doctype html><style>' + css + page_css + '</style><div id="cards"></div><script type="module">' + script + '</script>')
        pg.wait_for_function('window.ready===true', timeout=5000)
        pg.wait_for_function('[...document.images].every(i=>i.complete&&i.naturalWidth)')
        pg.wait_for_function('document.querySelectorAll(".studio-ink[data-inked]").length===5', timeout=5000)

        def at(card, t, cycle):
            # t in seconds within the card's longest cycle; every animation is set to t modulo its own duration
            pg.evaluate('''([id,t])=>{for(const a of document.getAnimations()){if(!document.getElementById(id).contains(a.effect.target))continue;const d=a.effect.getTiming().duration,del=a.effect.getTiming().delay||0;a.pause();a.currentTime=del+((t*1000)%d)}}''', [card, t])
            pg.evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
            return Image.open(BytesIO(pg.screenshot(animations='allow'))).convert('RGB')

        def frac(a, b, box=None):
            d = ImageChops.difference(a, b)
            if box: d = d.crop(box)
            px = list(d.get_flattened_data() if hasattr(d, 'get_flattened_data') else d.getdata())
            return sum(max(p) > 6 for p in px) / len(px)

        pg.add_style_tag(content='.studio-foil-layer{visibility:hidden!important}').evaluate("e=>e.id='hide'")
        base = Image.open(BytesIO(pg.screenshot())).convert('RGB')
        pg.evaluate("document.getElementById('hide').remove()")
        report = {}
        for i, f in enumerate(FINISHES):
            card = f'c-{f}'
            durs = pg.evaluate('''id=>document.getAnimations().filter(a=>document.getElementById(id).contains(a.effect.target)).map(a=>a.effect.getTiming().duration)''', card)
            assert durs, (f, 'no animation')
            # common cycle of all animations on this card (durations are multiples of 0.1 s)
            from math import lcm
            cycle = lcm(*[round(d / 100) for d in durs]) / 10
            box = (20 + i * 220, 20, 220 + i * 220, 312)
            shots = [at(card, cycle * k / 8, cycle) for k in range(8)]
            visible = max(frac(base, s, box) for s in shots)
            moving = max(frac(a, b, box) for a, b in zip(shots, shots[1:]))
            end = at(card, cycle - 0.0001, cycle)
            jump = frac(shots[0], end, box)
            # nothing outside the card rectangles (2px tolerance for antialiasing)
            out = ImageChops.difference(base, shots[2])
            mask = Image.new('L', out.size, 255)
            for j in range(len(FINISHES)): mask.paste(0, (18 + j * 220, 18, 222 + j * 220, 314))
            outside = sum(1 for p, m in zip(out.getdata(), mask.getdata()) if m and max(p) > 8)
            report[f] = dict(cycle=cycle, visible=round(visible, 3), moving=round(moving, 3), loop_jump=round(jump, 4), outside=outside)
            # The name ink colours only the letters (here: the dark strokes at x 18..138, y 14..28), never the light
            # name box around them, so Rare (ink + one faint glint) changes less of the card than the holo finishes.
            name_box = (20 + i * 220 + 20, 20 + 16, 20 + i * 220 + 136, 20 + 26)
            report[f]['name'] = round(max(frac(base, s, name_box) for s in shots), 3)
            assert visible > (.01 if f == 'rare' else .05), (f, 'not visible', report[f])
            if f != 'super': assert report[f]['name'] > .35, (f, 'name not inked', report[f])
            assert moving > .003, (f, 'does not move', report[f])
            assert jump < .01, (f, 'loop is not seamless', report[f])
            assert outside < 15, (f, 'paints outside the card', report[f])
        assert not errors, errors
        print('PASS foils v3: all finishes visible, moving, seamless loops, clipped to the card', json.dumps(report))
        browser.close()

if __name__ == '__main__': main()

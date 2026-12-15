from pathlib import Path
import base64, os
from io import BytesIO
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright
HERE=Path(__file__).parent
def main():
    css=(HERE/'studio-foils.css').read_text()
    for name in ('studio-foil-galaxy.svg','studio-foil-circuit.svg'):
        css=css.replace(name,'data:image/svg+xml;base64,'+base64.b64encode((HERE/name).read_bytes()).decode())
    with sync_playwright() as pw:
        opts={'headless':True,'args':['--no-sandbox','--disable-dev-shm-usage']}
        if os.environ.get('CHROMIUM'): opts['executable_path']=os.environ['CHROMIUM']
        browser=pw.chromium.launch(**opts)
        pg=browser.new_page(viewport={'width':500,'height':430},reduced_motion='no-preference')
        pg.set_content('<style>'+css+'''body{margin:0;background:#111} .card{position:absolute;left:100px;top:40px;width:200px;height:292px;background:#283744}</style>
        <div class="card"><div class="studio-foil-layer studio-foil-ultra"><div class="studio-foil-surface"><span class="studio-foil-circuit"></span></div></div></div>''')
        pg.wait_for_function("document.getAnimations().length===2")
        def phase(t):
            pg.evaluate('''t=>{for(const a of document.getAnimations()){a.pause();a.currentTime=t*a.effect.getTiming().duration}}''',t)
            pg.evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
            return Image.open(BytesIO(pg.screenshot(animations='allow'))).convert('RGB')
        pg.add_style_tag(content='.studio-foil-layer{visibility:hidden!important}').evaluate("e=>e.id='hide'")
        base=phase(0)
        pg.evaluate("document.getElementById('hide').remove()")
        def centroid(im):
            d=ImageChops.difference(base,im);total=xsum=ysum=outside=0
            for y in range(d.height):
                for x in range(d.width):
                    w=max(d.getpixel((x,y)))
                    if w<=3:continue
                    if not (100<=x<300 and 40<=y<332):outside+=1
                    total+=w;xsum+=x*w;ysum+=y*w
            assert outside==0,outside
            return total,(xsum/total if total else 0),(ysum/total if total else 0)
        a,b,c=[centroid(phase(t)) for t in (.15,.275,.40)]
        assert min(a[0],b[0],c[0])>10000,(a,b,c)
        assert a[1]+15<b[1] and b[1]+15<c[1] and a[2]+15<b[2] and b[2]+15<c[2],(a,b,c)
        for t in (0,.55,.7,.999):
            assert centroid(phase(t))[0]==0,('visible at idle/reset',t)
        phase(.275)
        style=pg.locator('.studio-foil-surface').evaluate("e=>{const s=getComputedStyle(e,'::before');return {mask:s.maskImage,transform:s.transform,center:s.getPropertyValue('--studio-galactic-center')}}")
        assert '135deg' in style['mask'] and style['transform']=='none',style
        assert ('0.04)' in style['mask'] or '0.0392' in style['mask']) and '0.69)' in style['mask'],style
        print('PASS: diagonal centroid movement, no translated rectangle, graded alpha mask, no overflow, blank dwell/reset',a,b,c)
        browser.close()
if __name__=='__main__':main()

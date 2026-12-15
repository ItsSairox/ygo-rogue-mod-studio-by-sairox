"""Visual regression: original CSS and transformed zone/pile markup; synthetic card art.
Tests actual compositor output at controlled animation times, no game saves or network."""
import base64, json, os, re
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright
from test_foil_render import source, module, HERE

def main():
    svg='<svg xmlns="http://www.w3.org/2000/svg" width="137" height="200"><rect width="137" height="200" fill="#997c59"/><rect x="12" y="36" width="113" height="103" fill="#31465b"/><path fill="#78979b" d="M12 139L70 45 125 139Z"/><rect x="12" y="149" width="113" height="41" fill="#d5bf98"/></svg>'
    img='data:image/svg+xml;base64,'+base64.b64encode(svg.encode()).decode()
    if os.environ.get('FOIL_TEST_CARD'):
        img='data:image/jpeg;base64,'+base64.b64encode(Path(os.environ['FOIL_TEST_CARD']).read_bytes()).decode()
    mask='data:image/svg+xml;base64,'+base64.b64encode((HERE/'studio-foil-circuit.svg').read_bytes()).decode()
    galaxy='data:image/svg+xml;base64,'+base64.b64encode((HERE/'studio-foil-galaxy.svg').read_bytes()).decode()
    css=source('mobile.css').replace('studio-foil-circuit.svg',mask).replace('studio-foil-galaxy.svg',galaxy)
    foil=module((HERE/'studio-foils.js').read_text(),'','foilLayer,foilButton,foilPicture,foilBadge')
    mobile=source('mobile.js'); start=mobile.index('function zone(c,'); end=mobile.index('\n// Contact Fusions',start); zone=mobile[start:end]
    start=mobile.index('function pile(player,');end=mobile.index('\nconst phases=',start);pile=mobile[start:end]
    # Native board renderer is executed with controlled state; it produces the actual zone and pile DOM.
    script=f'const F={foil};const {{foilLayer,foilButton,foilPicture}}=F;const img={json.dumps(img)};'+'''
    const engine={pending:null};const M={},R={},B={},L={MZONE:4,SZONE:8};const autoPlaces=()=>false,selectionEntries=()=>[],pickSet=new Set(),legalCardActions=()=>[],card=()=>({name:'Test',atk:1000,defense:800}),cardFrame=()=> 'normal',image=()=>img,fieldBack=()=>img,esc=x=>x||'',statText=x=>x,cardCountersMarkup=()=>'',levelChangeMarkup=()=>'',extraSummonReady=()=>false,backFor=()=>img;
    const snapshot={players:[{locked:0,grave:[{code:1,position:1,studioFoil:'ultra'}]},{locked:0}]};
    '''+zone+'\n'+pile+'''
    const cardRow=(studioFoil,position=1)=>({code:1,position,attack:1000,defense:800,studioFoil});
    document.querySelector('#tiles').innerHTML=['common','rare','super','ultra'].map(f=>foilButton(`<button class="cardbtn"><img src="${img}"></button>`,f)).join('');
    document.querySelector('#zones').innerHTML=zone(cardRow('rare'),0,L.MZONE,0,1,1)+zone(cardRow('ultra',4),0,L.MZONE,1,2,1)+zone(cardRow('super',8),0,L.MZONE,2,3,1)+pile(0,'grave',4,1)+`<div class="hand"><button data-hand="0"><img src="${img}">${foilLayer('super','hand')}</button></div>`;
    document.querySelector('#duel-preview').innerHTML=foilPicture(`<img src="${img}">`,'ultra');
    document.querySelector('#pile').innerHTML=foilButton(`<button class="cardbtn"><img src="${img}"></button>`,'rare','tile',false);
    window.ready=true;
    '''
    # Native zone grid is intentionally given non-card proportions to exercise contain-fit and defense rotation.
    fixture='''<div id="tiles" class="draft-scroll"></div><div class="duel" id="field"><div id="zones"></div><aside id="duel-preview"></aside></div><div class="pile-inspection" id="pile"></div>'''
    layout='''body{background:#131c26!important;overflow:visible!important}#tiles{display:grid;grid-template-columns:repeat(4,137px);gap:10px;padding:8px}#field{display:flex;width:100%;height:auto;overflow:visible;background:#192934;padding:32px;gap:30px}#zones{display:flex;align-items:center;gap:32px}#zones>.zone{width:120px;height:220px;flex:none}#zones>.hand{position:relative;width:120px;height:150px;display:block}#zones>.hand>button{width:80px;height:150px;max-width:none}#duel-preview{width:100px}#pile{width:100px}'''
    with sync_playwright() as pw:
        opts={'headless':True,'args':['--no-sandbox','--disable-dev-shm-usage']}
        if os.environ.get('CHROMIUM'):opts['executable_path']=os.environ['CHROMIUM']
        b=pw.chromium.launch(**opts);pg=b.new_page(viewport={'width':1100,'height':750},reduced_motion='no-preference',device_scale_factor=1);errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
        pg.set_content('<!doctype html><style>'+css+layout+'</style>'+fixture+'<script>'+script+'</script>')
        pg.wait_for_function('window.ready===true',timeout=5000)
        pg.evaluate('document.fonts.ready');pg.wait_for_function('[...document.images].every(i=>i.complete&&i.naturalWidth)')
        assert pg.locator('#tiles .studio-rarity-label').all_text_contents()==['N','R','SR','UR']
        assert pg.locator('#field .studio-rarity-label, #pile .studio-rarity-label').count()==0
        assert pg.locator('#zones .zone').count()==4
        assert pg.locator('#zones .zone').nth(2).locator('.studio-foil-layer').count()==0 # face-down
        for label in pg.locator('#tiles .studio-rarity-label').all():
            info=label.evaluate('e=>({w:e.offsetWidth,parent:e.parentElement.offsetWidth,left:e.offsetLeft,clip:getComputedStyle(e).clipPath})')
            assert info['w']<=info['parent']*.45 and info['left']>info['parent']*.5 and 'polygon' in info['clip'],info
        assert pg.locator('#tiles .studio-rarity-super').evaluate("e=>getComputedStyle(e,'::before').content")=='none'
        assert pg.locator('#tiles .studio-rarity-rare').evaluate("e=>getComputedStyle(e).backgroundImage")!=pg.locator('#tiles .studio-rarity-ultra').evaluate("e=>getComputedStyle(e).backgroundImage")
        def at(frac):
            pg.evaluate('''f=>{for(const a of document.getAnimations()){if(a.animationName?.startsWith('studio-foil-')){a.pause();a.currentTime=a.effect.getTiming().duration*f}}}''',frac)
        def shot():
            pg.evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
            return Image.open(BytesIO(pg.screenshot(animations='allow'))).convert('RGB')
        def crop(im,rect):return im.crop(tuple(round(rect[k]) for k in ('left','top','right','bottom')))
        def box(loc):return loc.evaluate('e=>{const r=e.getBoundingClientRect();return {left:r.left,top:r.top,right:r.right,bottom:r.bottom,width:r.width,height:r.height}}')
        def diff_fraction(a,b):
            d=ImageChops.difference(a,b);return sum(max(px)>6 for px in d.getdata())/(d.width*d.height)
        # Base image without any foil. Compare animated phases without changing layout.
        pg.add_style_tag(content='.studio-foil-layer{visibility:hidden!important}').evaluate("e=>e.id='hide-foils'")
        baseline=shot();pg.evaluate("document.getElementById('hide-foils').remove()")
        # Only the single moving light is visible in Rare; it must disappear during its dwell and before resetting.
        at(.23);mid=shot();at(.60);idle=shot();at(.995);end=shot();at(0);reset=shot()
        for cls in ('rare','super','ultra'):
            r=box(pg.locator(f'#tiles .studio-foil-{cls} .studio-foil-surface'))
            base=crop(baseline,r)
            assert diff_fraction(base,crop(mid,r))>.06,(cls,'pass missing')
            assert max(diff_fraction(base,crop(im,r)) for im in (idle,end,reset))<.003,(cls,'visible during dwell/reset')
        sr=pg.locator('#tiles .studio-foil-super .studio-foil-circuit');ur=pg.locator('#tiles .studio-foil-ultra .studio-foil-circuit')
        assert sr.evaluate("e=>getComputedStyle(e).maskImage")!='none'
        assert sr.evaluate("e=>getComputedStyle(e).maskImage")!=ur.evaluate("e=>getComputedStyle(e).maskImage")
        assert sr.evaluate("e=>getComputedStyle(e,'::before').animationName")=='studio-foil-pass'
        assert ur.evaluate("e=>getComputedStyle(e).maskImage")!='none'
        assert ur.evaluate("e=>getComputedStyle(e,'::before').animationName")=='studio-foil-galaxy'
        # Match the card's *painted* contain-fit rectangle (not the whole zone). All four live overlays
        # should match it within a pixel, even for the 90-degree rotated defense card.
        for layer in pg.locator('#zones .studio-foil-layer').all():
            geometry=layer.evaluate('''e=>{const img=e.parentElement.querySelector('img'), s=e.querySelector('.studio-foil-surface'),cs=getComputedStyle(img),w=img.offsetWidth,h=img.offsetHeight, ratio=img.naturalWidth/img.naturalHeight,aw=Math.min(w,h*ratio),ah=Math.min(h,w/ratio),m=new DOMMatrix(cs.transform==='none'?undefined:cs.transform),r=img.getBoundingClientRect(),t=s.getBoundingClientRect();return {expected:[Math.abs(m.a)*aw+Math.abs(m.c)*ah,Math.abs(m.b)*aw+Math.abs(m.d)*ah,(r.left+r.right)/2,(r.top+r.bottom)/2],actual:[t.width,t.height,(t.left+t.right)/2,(t.top+t.bottom)/2]}}''')
            assert max(abs(a-b) for a,b in zip(geometry['expected'],geometry['actual']))<1.6,geometry
        # Pixel check: no overlay paints beyond any visible field card rectangle, even when rotated.
        at(.23); active=shot();field=box(pg.locator('#zones'));left,top,right,bottom=[round(field[k]) for k in ('left','top','right','bottom')]
        rects=[box(e) for e in pg.locator('#zones .studio-foil-surface').all()]
        d=ImageChops.difference(baseline,active);outside=0;inside=0
        for y in range(top,bottom):
            for x in range(left,right):
                if max(d.getpixel((x,y)))<=8:continue
                if any(r['left']-2<=x<=r['right']+2 and r['top']-2<=y<=r['bottom']+2 for r in rects):inside+=1
                else:outside+=1
        assert inside>100 and outside<15,(inside,outside)
        assert not errors,errors
        print('PASS compact N/R/SR/UR ribbons; no duel badges; R/SR/UR dwell/reset pixel checks; SR circuit/UR galaxy moving masks; face-down exclusion; native field, defense, pile and hand contain-fit clipping; pixels outside card:',outside)
        if os.environ.get('FOIL_PREVIEW'):
            at(.23)
            shot()
            pg.locator('#tiles').screenshot(path=os.environ['FOIL_PREVIEW'],animations='allow')
        b.close()
if __name__=='__main__':main()

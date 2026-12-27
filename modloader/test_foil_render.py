"""Integration test: actual transformed pack renderer and inventory renderer with the original game's CSS.
Optional: pip install playwright; install Chromium; set CHROMIUM to its executable if needed.
No network, no save mutation; only audio/haptics and card images are fixtures.
"""
import base64, os, re, json
from pathlib import Path
from playwright.sync_api import sync_playwright
import launcher
HERE=Path(__file__).parent
ROOT=Path(os.environ.get('YGO_TEST_GAME',HERE.parent));WEB=ROOT/'android/web'

def source(name):return launcher.transform(name,launcher.web_file(name,WEB).read_text(encoding='utf8'))
def module(src,bindings,returns):
    src=re.sub(r'^import .*?;\s*','',src,flags=re.M)
    src=src.replace('export ','')
    return '(()=>{'+bindings+'\n'+src+'\nreturn {'+returns+'};})()'

def main():
    # Use one identical image for each finish. Pixels must differ inside the card, not just at rarity labels.
    svg='<svg xmlns="http://www.w3.org/2000/svg" width="180" height="260"><rect width="180" height="260" fill="#273847"/><rect x="12" y="12" width="156" height="236" rx="4" fill="#917249"/><rect x="22" y="46" width="136" height="135" fill="#213f53"/><path d="M22 170L87 62l71 108" fill="#536d8f"/><circle cx="110" cy="80" r="24" fill="#8296a0"/><rect x="22" y="190" width="136" height="47" fill="#b9aa89"/></svg>'
    img='data:image/svg+xml;base64,'+base64.b64encode(svg.encode()).decode()
    mask='data:image/svg+xml;base64,'+base64.b64encode((HERE/'studio-foil-circuit.svg').read_bytes()).decode()
    galaxy='data:image/svg+xml;base64,'+base64.b64encode((HERE/'studio-foil-galaxy.svg').read_bytes()).decode()
    css=source('mobile.css').replace('studio-foil-circuit.svg',mask).replace('studio-foil-galaxy.svg',galaxy)
    foil=module((HERE/'studio-foils.js').read_text(),'','finishAt,foilButton,foilPicture,foilLayer,foilBadge,foilName,foilCheckMarkup,foilCount,foilReport')
    feedback=module(source('feedback-ui.js'),'const {finishAt,foilButton}=F;','deckCardMarkup')
    stack=module(source('deck-stacks.js'),'const {finishAt}=F;','groupStacks,stackButton,applyTaps')
    # 0.2.62: the pack opening takes each card's shine from ultra-rarity.js (pack "mod_rarity").
    ultra=module(launcher.web_file('ultra-rarity.js',WEB).read_text(encoding='utf8'),'const LIMITS={};const championCards=[];','shineOf')
    pack=module(source('pack-opening.js'),'const {foilLayer,foilButton,foilBadge}=F;const {shineOf}=U;const ULTRA_RARE=new Set();const buzz=()=>{};const shinyFoil=()=>\'\';const fitPulls=()=>()=>{};','openPacks')  # 0.2.69: fitPulls (pull-layout.js)  # game 0.2.65: no shiny cards here
    script=f'const F={foil};const U={ultra};const D={feedback};const S={stack};const P={pack};const img={json.dumps(img)};'+'''\nconst ids=[1,2,3,4],finishes=['common','rare','super','ultra'];
    const cards=ids.map(id=>({id,name:'Sample',data:{type:2}}));
    const p={id:'test',name:'Test Pack',common:[1],rare:[2,3,4],rarities:{1:['Common'],2:['Rare'],3:['Super Rare'],4:['Ultra Rare']},rarity_draw_weights:{Common:70,Rare:20,'Super Rare':8,'Ultra Rare':2}};
    const run={pool:[1,1,1,1,1],pool_foils:{2:'rare',3:'super',4:'ultra'},selected:[],new_cards_from:5};
    const g=S.groupStacks([0,1,2,3,4],run,[],3);if(g.order.length!==4||g.stack(0).all.length!==2)throw Error('Incorrect stacks');
    const tile=(i)=>D.deckCardMarkup(`<button class="cardbtn" data-pick="${i}"><img src="${img}"><span>Sample</span></button>`,cards[0],run,i,{});
    document.querySelector('#tiles').innerHTML=g.order.map(i=>S.stackButton(tile(i),g.stack(i),{attr:'data-pick'})).join('');
    document.querySelector('#check').innerHTML=F.foilCheckMarkup({run,studioFoilProtocol:2},{packs:[p]},'draft',img,null);
    window.report=F.foilReport({run,studioFoilProtocol:2},{packs:[p]},'draft',null);
    window.openFixture=(skip,explicit=true,legacy=false)=>{const cfg={...p};if(legacy)delete cfg.rarity_draw_weights;return P.openPacks({packs:[{id:'test',cards:ids,...(explicit?{finishes:Object.fromEntries(ids.map((id,i)=>[id,finishes[i]]))}:{})}],content:{cards,packs:[cfg]},image:()=>img,inspect:()=>{},owned:new Set([1]),skip});};
    window.ready=true;'''
    with sync_playwright() as pw:
        opts={'headless':True,'args':['--no-sandbox','--disable-dev-shm-usage']}
        if os.environ.get('CHROMIUM'):opts['executable_path']=os.environ['CHROMIUM']
        b=pw.chromium.launch(**opts);pg=b.new_page(viewport={'width':1050,'height':800},reduced_motion='reduce');errs=[];pg.on('pageerror',lambda e:errs.append(str(e)))
        pg.set_content('<!doctype html><style>'+css+'\n#tiles{display:grid;grid-template-columns:repeat(4,120px);gap:10px}#check{max-width:500px}</style><main><div class="draft-scroll"><div id="tiles"></div></div><div id="check"></div></main><script>'+script+'</script>')
        pg.wait_for_function('window.ready===true||window.failed',timeout=5000);assert not errs,errs
        assert pg.locator('#tiles .cardbtn').count()==4
        # One card-surface layer per foiled card; Rare and Ultra also get a separate name-ink layer.
        assert pg.locator('#tiles .studio-foil-layer:not(.studio-ink)').count()==3
        assert pg.locator('#tiles .studio-foil-layer.studio-ink').count()==2
        assert pg.locator('#tiles .studio-rarity-label').all_text_contents()==['N','R','SR','UR']
        assert pg.evaluate('window.report.css && window.report.pythonProtocol===2 && window.report.counts.common===2 && window.report.counts.ultra===1')
        # Actual computed styles and layout under native CSS, not only markup existence.
        for el in pg.locator('#tiles .studio-foil-layer').all():
            info=el.evaluate('(e)=>({w:e.offsetWidth,h:e.offsetHeight,display:getComputedStyle(e).display,z:getComputedStyle(e).zIndex})')
            assert info['w']>20 and info['h']>20 and info['display']!='none',info
        # Pixel check inside identical artwork, avoiding badges and stack pips.
        from PIL import Image,ImageChops
        from io import BytesIO
        shots=[Image.open(BytesIO(el.screenshot())).convert('RGB') for el in pg.locator('#tiles .cardbtn>img').all()]
        # Sample the central artwork, with edges and UI badges excluded.
        def middle(im):return im.crop((im.width//5,im.height//4,im.width*4//5,im.height*3//4))
        base=middle(shots[0]);changes=[]
        for im in shots[1:]:
            target=middle(im);assert target.size==base.size
            diff=ImageChops.difference(base,target);fraction=sum(max(px)>8 for px in diff.getdata())/(base.width*base.height);changes.append(fraction)
        assert min(changes)>.015,changes
        print('Artwork pixel-change fraction C vs R/SR/UR:',[round(v,3) for v in changes])
        for explicit,legacy in [(True,False),(False,False),(False,True)]:
            pg.evaluate(f'()=>{{openFixture(true,{str(explicit).lower()},{str(legacy).lower()});}}');pg.wait_for_selector('.pack-summary-card',timeout=3000)
            assert pg.locator('.pack-summary-card .studio-foil-layer:not(.studio-ink)').count()==3
            assert pg.locator('.pack-summary-card .studio-rarity-label').all_text_contents()==['N','R','SR','UR']
            assert pg.locator('.pack-summary-card[data-studio-finish="super"] .studio-foil-super').count()==1
            assert pg.locator('.pack-summary-rarity').count()==0
            assert pg.locator('.pack-summary-card .new-card-marker').count()==3
            for el in pg.locator('.pack-summary-card .new-card-marker').all():
                assert el.evaluate("e=>e.getBoundingClientRect().right<=e.parentElement.querySelector('.studio-rarity-label').getBoundingClientRect().left")
            pg.locator('.pack-close').click()
        pg.evaluate('()=>{openFixture(false);}');pg.locator('.pack-open').click();pg.wait_for_selector('.pack-skip',state='visible',timeout=10000);pg.locator('.pack-skip').click()
        assert pg.locator('.pack-pull.turned').count()==4
        assert pg.locator('.pack-pull.turned .studio-foil-layer:not(.studio-ink)').count()==3
        assert pg.locator('.pack-pull.turned .studio-rarity-label').all_text_contents()==['N','R','SR','UR']
        assert pg.locator('.pack-pull.turned > b:not(.new-card-marker)').count()==0
        assert pg.locator('.pack-pull.turned .new-card-marker').count()==3
        for el in pg.locator('.pack-pull.turned .new-card-marker').all():
            assert el.evaluate("e=>e.getBoundingClientRect().right<=e.parentElement.querySelector('.studio-rarity-label').getBoundingClientRect().left")
        assert pg.locator('.pack-pull.turned[data-studio-finish="ultra"] .studio-foil-ultra').count()==1
        assert not errs,errs
        b.close();print('PASS actual pack opening (animated and skip), inventory renderer, split stacks, computed CSS, runtime diagnostic')
if __name__=='__main__':main()

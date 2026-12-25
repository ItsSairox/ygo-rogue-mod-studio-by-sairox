"""Hidden cards ("wiki_hidden"): not in the Collection until owned, never in its progress or the Foil Check.
The mod-merge part needs the game's web files (YGO_TEST_GAME=<game root>, default: the parent folder)."""
import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
HERE=Path(__file__).parent
GAME=Path(os.environ.get('YGO_TEST_GAME',HERE.parent))
WEB=GAME/'android/web'
sys.path.insert(0,str(HERE))
import launcher

NODE=shutil.which('node')

def node(script,cwd):
    p=Path(cwd)/'check.mjs';p.write_text(script,encoding='utf8')
    out=subprocess.run([NODE,str(p)],capture_output=True,text=True,timeout=60)
    if out.returncode:raise AssertionError(out.stderr)
    return json.loads(out.stdout.strip().splitlines()[-1])

@unittest.skipUnless(NODE,'node not found')
class HiddenCollection(unittest.TestCase):
    def test_collection_and_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            for n in ('studio-collection.js','studio-foils.js'):shutil.copy(HERE/n,tmp)
            r=node("""
import {studioCollectionInit,studioVisibleCards,studioCountedCards,studioFoilFilterMarkup,studioCollectionRefresh,studioShowCard,studioShowPack,studioShownEntries} from './studio-collection.js';
import {foilReport} from './studio-foils.js';
const cards=[{id:1,name:'A'},{id:2,name:'B',wiki_hidden:true},{id:3,name:'C',wiki_hidden:true},{id:4,name:'D',wiki_hidden:true}];
const collection={cards:{'1':{rare:1},'3':{ultra:1},'4':{divine:1}},free_duel:{}};
const registered=new Set([1,2]);const reg=id=>registered.has(Number(id));
studioCollectionInit({command:async()=>collection,image:()=>'',cards:()=>cards,registered:reg});
await new Promise(ok=>{studioCollectionRefresh(ok);setTimeout(ok,50)});
const before=studioVisibleCards(cards,()=>false).map(c=>c.id);
const visible=studioVisibleCards(cards,reg).map(c=>c.id);
const counted=studioCountedCards(cards).map(c=>c.id);
const markup=studioFoilFilterMarkup();
const report=foilReport({run:{pool:[1,2,3],pool_foils:{'0':'rare','1':'ultra','2':'secret'}}},{cards},'draft',null);
cards.push({id:5,name:'E',wiki_hidden:true});
const shown=[1,2,3,4,5].filter(studioShowCard),global=globalThis.studioShowCard===studioShowCard;
const packs=[{common:[1],rare:[5]},{common:[5],rare:[]},{common:[],rare:[]}].map(studioShowPack);
const entries=studioShownEntries([{id:1},{id:5},{id:2}]).map(x=>x.id);
console.log(JSON.stringify({before,visible,counted,markup,counts:report.counts,shown,global,packs,entries}));
""",tmp)
        # Owned by a foil (3, 4) or registered (2): shown. Not owned: as if it did not exist.
        self.assertEqual(r['before'],[1,3,4])
        self.assertEqual(r['visible'],[1,2,3,4])
        self.assertEqual(r['counted'],[1])
        self.assertIn('1 with foils',r['markup'])
        self.assertEqual(r['shown'],[1,2,3,4]);self.assertTrue(r['global'])
        self.assertEqual(r['packs'],[True,False,True]);self.assertEqual(r['entries'],[1,2])
        self.assertEqual(r['counts']['rare'],1);self.assertEqual(r['counts']['ultra'],0);self.assertEqual(r['counts']['secret'],0)

    @unittest.skipUnless((WEB/'mod-merge.js').exists(),'game files not found')
    def test_mod_marks_its_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in WEB.glob('*.js'):shutil.copy(f,tmp)
            (Path(tmp)/'mod-merge.js').write_text(launcher.transform('mod-merge.js',(WEB/'mod-merge.js').read_text(encoding='utf8')),encoding='utf8')
            r=node("""
import {patchContent} from './mod-merge.js';
const enc=o=>new TextEncoder().encode(JSON.stringify(o));
const mod=(id,hidden,cards)=>({manifest:{id,name:id,...(hidden?{wiki_hidden:true}:{})},files:new Map([['cards/cards.json',enc({add:cards})]])});
const card=(id,extra={})=>({id,name:'Card '+id,type:'Normal Monster',attribute:'LIGHT',race:'Dragon',level:4,atk:1000,defense:1000,...extra});
const out=patchContent({cards:[],packs:[],artifacts:{}},[mod('core',true,[card(201000001)]),mod('open',false,[card(201000002),card(201000003,{wiki_hidden:true})])],[]);
console.log(JSON.stringify(Object.fromEntries(out.cards.map(c=>[c.id,!!c.wiki_hidden]))));
""",tmp)
        self.assertEqual(r,{'201000001':True,'201000002':False,'201000003':True})


@unittest.skipUnless((WEB/'mobile.js').exists(),'game files not found')
class Patched(unittest.TestCase):
    def test_every_list_is_patched(self):
        for name,needle in [('mobile.js','studioShownEntries(await command'),('mobile.js','card(id)&&studioShowCard(id)'),('mobile.js','content.packs.filter(studioShowPack)'),
                            ('mobile.js','studioCountedCards(studioAllCollectionCards())'),('cpu-deck-editor.js','globalThis.studioShowCard'),('choice-relics-ui.js','globalThis.studioShowCard')]:
            self.assertIn(needle,launcher.transform(name,launcher.web_file(name,WEB).read_text(encoding='utf8')),name)

if __name__=='__main__':unittest.main()

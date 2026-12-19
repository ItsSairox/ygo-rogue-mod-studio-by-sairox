"""Name Changer offers the archetypes the active mods support (launcher.name_changer_archetypes).
Needs the game's web files (YGO_TEST_GAME=<game root>, default: the parent folder) and node."""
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

@unittest.skipUnless(NODE and (WEB/'mod-merge.js').exists(),'node or game files not found')
class NameChanger(unittest.TestCase):
    def test_patched(self):
        self.assertIn('offer(code,names.get(code)',launcher.transform('mod-merge.js',(WEB/'mod-merge.js').read_text(encoding='utf8')))

    def test_supported_mod_archetypes_are_offered(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in WEB.glob('*.js'):shutil.copy(f,tmp)
            (Path(tmp)/'mod-merge.js').write_text(launcher.transform('mod-merge.js',(WEB/'mod-merge.js').read_text(encoding='utf8')),encoding='utf8')
            r=node("""
import {withModArchetypes} from './mod-merge.js';
const enc=o=>new TextEncoder().encode(JSON.stringify(o));
const card=(id,setcodes,desc)=>({id,name:'Card '+id,desc,type:'Effect Monster',attribute:'DARK',race:'Winged Beast',level:4,atk:1000,defense:1000,data:{code:id,setcodes,type:33}});
const mod={manifest:{id:'m',name:'m'},files:new Map([['cards/cards.json',enc({add:[
 card(81105204,[0x33],'You can Special Summon this card if you control a "Blackwing" monster.'),
 card(81105205,[0x1047],'A Gem monster.'),
 card(81105206,[],'Target 1 "Chaos" monster; it gains 500 ATK.'),
]})]])};
const list=[{setcode:0xcf,name:'Chaos',monsters:3,name_changer:false},{setcode:0x2b,name:'Ninja',monsters:5,name_changer:true}];
const out=withModArchetypes(list,[mod]);
console.log(JSON.stringify(Object.fromEntries(out.map(a=>[a.name,a.name_changer]))));
""",tmp)
        self.assertEqual(r['Blackwing'],True)   # a mod card names it
        self.assertEqual(r['Gem-Knight'],False) # only a member, nothing supports it
        self.assertEqual(r['Chaos'],True)       # the game left it out, a mod card supports it
        self.assertEqual(r['Ninja'],True)       # the game's own stay as they are

if __name__=='__main__':unittest.main()

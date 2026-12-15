"""Regression tests for the unified booster switch. Optionally run with game.zip path."""
import sys, unittest, tempfile, subprocess, zipfile, json
from pathlib import Path
from types import SimpleNamespace
import studio_features as sf
import launcher

class PackTests(unittest.TestCase):
 def test_coverage(self):
  ws=SimpleNamespace(packs={p['id']:p for p in [dict(id='general',common=[1]),dict(id='draft',common=[2],draft_only=True),dict(id='old',common=[3],draft_only=False,character_booster=True),dict(id='assigned',common=[4],draft_only=False),dict(id='unavailable',common=[5],shop_chance=0)]},characters={'1':dict(pack='assigned')})
  self.assertEqual(sf.coverage(ws),[1,4]);self.assertEqual(sf.coverage(ws,'general'),[4])
  self.assertTrue(sf.exclusive_pack(ws.packs['old']));self.assertTrue(sf.exclusive_pack(ws.packs['draft']));self.assertFalse(sf.exclusive_pack(ws.packs['assigned']))
 def test_single_control(self):
  html=Path(__file__).with_name('webedit.html').read_text(encoding='utf8')
  self.assertEqual(html.count('id="draft"'),1);self.assertNotIn('id="characterBooster"',html);self.assertIn("$('draft').checked=v.draft_only||!!v.character_booster",html)
  self.assertIn("draft_only:$('draft').checked",html)

def check_merge(archive):
 with zipfile.ZipFile(archive) as z, tempfile.TemporaryDirectory() as td:
  root=Path(td);(root/'package.json').write_text('{"type":"module"}')
  for name in ['mod-format.js','mod-merge.js']:
   (root/name).write_text(launcher.transform(name,z.read('android/web/'+name).decode('utf8')),encoding='utf8')
  (root/'test.mjs').write_text('''import assert from 'node:assert/strict';
import {normalizePack,patchCampaign} from './mod-merge.js';
for(const [raw,expected] of [[{id:'a',draft_only:false,character_booster:true},true],[{id:'b',draft_only:true},true],[{id:'c',draft_only:false},false],[{id:'d',character_booster:false},false]]){
 const p=normalizePack(raw);assert.equal(!!p.draft_only,expected);assert(!('character_booster' in p));
}
const files={'data/packs.json':'[]'};const mod={id:'test',manifest:{name:'test'},files:new Map([['packs.json',new TextEncoder().encode(JSON.stringify({add:[{id:'legacy',name:'Legacy',character_booster:true},{id:'general',name:'General',draft_only:false}]}))]])};
patchCampaign(files,[mod]);const packs=JSON.parse(files['data/packs.json']);assert.equal(packs.length,2);assert.equal(packs[0].draft_only,true);assert.equal(packs[1].draft_only,false);
console.log('PASS: actual native JS pack merger normalizes old character booster and retains general stock');''',encoding='utf8')
  subprocess.run(['node',str(root/'test.mjs')],check=True)
if __name__=='__main__':
 archive=sys.argv[1] if len(sys.argv)>1 else None
 result=unittest.main(argv=[sys.argv[0]],exit=False)
 if not result.result.wasSuccessful():sys.exit(1)
 if archive:check_merge(archive)

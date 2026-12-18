"""Run from the installed overlay, using the original 0.2.63 local source data."""
import tempfile, pathlib, json, shutil, subprocess
import native as n
import launcher as l

def main():
 game=n.ROOT
 assert (game/'VERSION').read_text().strip()=='0.2.64'
 with tempfile.TemporaryDirectory() as td:
  t=pathlib.Path(td)
  p=t/'project';n.new_project(p,'Integration test')
  f=t/'list.txt';f.write_text('86988864\nCyber Dragon\n70095155\n83104731\nStardust Dragon\nunknown card\n')
  result=n.import_cards(game,p,f,images=False,translations=False)
  assert result['added']==[70095154,83104731,44508094],result
  assert result['duplicates']==[86988864,70095155],result
  assert not result['unsupported'],result
  assert result['unresolved'][0]['entry']=='unknown card',result
  arc=n.export(p,t/'test.ygomod')
  assert set(n.zip_entries(arc))=={'mod.json','cards/cards.json'}
  restored=t/'restored';assert n.unpack(arc,restored)['id']==n.manifest(p)['id']
  print('PASS: card pool, duplicates, unresolved/unsupported, native archive round trip')
  if not shutil.which('node'):print('SKIP: Node.js not installed');return
  # Translated card pictures and the card window name Synchro, Xyz and Tuner (Andi 2026-12-16).
  lc=l.transform('localized-cards.js',(game/'android/web/localized-cards.js').read_text(encoding='utf8'))
  assert "[0x2000,'Synchro'],[0x800000,'Xyz']" in lc and "[0x1000,'Tuner']" in lc and 'const RENDER=104;' in lc
  ci=l.transform('card-inspection.js',(game/'android/web/card-inspection.js').read_text(encoding='utf8'))
  assert "t&0x2000?'Synchro Monster':t&0x800000?'Xyz Monster':" in ci
  assert 'export const studioTypeLine=' in ci
  assert 'esc(studioTypeLine(c))' in l.transform('mobile.js',(game/'android/web/mobile.js').read_text(encoding='utf8'))
  assert 'esc(studioTypeLine(c))' in l.transform('cpu-viewer.js',(game/'android/web/cpu-viewer.js').read_text(encoding='utf8'))
  print('PASS: Tuner, Synchro and Xyz in the type lines')
  mj=l.transform('mobile.js',(game/'android/web/mobile.js').read_text(encoding='utf8'))
  assert '${studioExtraHint(player,kind)}' in mj and 'function studioExtraHint(' in mj
  print('PASS: the Extra Deck window says why a Synchro Monster cannot be Summoned')
  for name in ('mod-loader.js','mod-folder.js','mod-format.js','mod-merge.js','mobile.js','engine.js','localized-cards.js','card-inspection.js','cpu-viewer.js'):
   patched=l.transform(name,(game/'android/web'/name).read_text(encoding='utf8'))
   (t/name.replace('.js','.mjs')).write_text(patched,encoding='utf8')
   subprocess.run(['node','--check',str(t/name.replace('.js','.mjs'))],check=True)
  # Run actual native merger without modifying the original game tree.
  (t/'package.json').write_text('{"type":"module"}')
  # 0.2.63 splits the mod system over many modules: copy all of them, transformed where the launcher patches them.
  for src in (game/'android/web').glob('*.js'):
   (t/src.name).write_text(l.transform(src.name,src.read_text(encoding='utf8')),encoding='utf8')
  script=r"""
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {loadOrder} from './mod-format.js';
import {modCards,patchEngineData,patchContent} from './mod-merge.js';
import {studioTypeLine} from './card-inspection.js';
// The card stats' type line names Tuners, Synchro and Xyz Monsters (Andi 2026-12-18: Debris Dragon).
assert.equal(studioTypeLine({type:'Effect Monster',data:{type:0x1021}}),'Tuner \u00b7 Effect Monster');
assert.equal(studioTypeLine({type:'Synchro Monster',data:{type:0x3021}}),'Tuner \u00b7 Synchro Monster');
assert.equal(studioTypeLine({type:'Spell Card',data:{type:0x20002}}),'Spell Card');
const m=(id,requires=[])=>({manifest:{id,name:id,requires,loadAfter:[]}});
assert.deepEqual(loadOrder([m('z',['s']),m('s',['g']),m('g')]).order.map(x=>x.manifest.id),['g','s','z']);
// 0.2.63 keeps such mods in the order and reports them as problems instead.
assert.equal(loadOrder([m('z',['s'])]).problems.length,1);
assert.ok(loadOrder([m('s',['z']),m('z',['s'])]).problems.length>0);
const bytes=fs.readFileSync(process.argv[2]);
const mod={manifest:{name:'Test'},files:new Map([['cards/cards.json',bytes]])};
const problems=[],result=modCards([mod],problems);
assert.deepEqual(problems,[]);
assert.equal(result.added.length,3);
assert.equal(patchEngineData({},[mod])['70095154'].code,70095154);
assert.equal(patchContent({cards:[]},[mod]).cards.length,3);
assert.equal(patchEngineData({},[mod])['44508094'].type & 0x2000,0x2000);
console.log('PASS: load order, missing deps, cycle; native card normalization/merge');
"""
  (t/'test.mjs').write_text(script)
  subprocess.run(['node',str(t/'test.mjs'),str(p/'cards/cards.json')],check=True)
if __name__=='__main__':main()

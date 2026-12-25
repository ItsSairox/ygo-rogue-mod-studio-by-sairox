"""Run from the installed overlay, using the original 0.2.67 local source data."""
import tempfile, pathlib, json, shutil, subprocess
import native as n
import launcher as l

def main():
 game=n.ROOT
 assert (game/'VERSION').read_text().strip()=='0.2.67'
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
  # Game 0.2.67 keeps its modules in android/web/src/<area>/ (launcher.web_file finds them by name).
  web=game/'android/web';l.WEB=web
  src=lambda name:l.web_file(name,web).read_text(encoding='utf8')
  lc=l.transform('localized-cards.js',src('localized-cards.js'))
  assert '[0x2000, "Synchro"],\n    [0x800000, "Xyz"],' in lc and '[0x1000, "Tuner"],' in lc and 'const RENDER =104;' in lc
  ci=l.transform('card-inspection.js',src('card-inspection.js'))
  assert 'cardType & 0x2000 && !(cardType & TYPE_FUSION) ? "Synchro Monster" : cardType & 0x800000 ? "Xyz Monster"' in ci
  assert 'export const studioTypeLine=' in ci
  assert 'esc(studioTypeLine(cardInfo))' in l.transform('mobile.js',src('mobile.js'))
  assert 'esc(studioTypeLine(card))' in l.transform('cpu-viewer.js',src('cpu-viewer.js'))
  print('PASS: Tuner, Synchro and Xyz in the type lines')
  mj=l.transform('mobile.js',src('mobile.js'))
  assert '${studioExtraHint(player,kind)}' in mj and 'function studioExtraHint(' in mj
  print('PASS: the Extra Deck window says why a Synchro Monster cannot be Summoned')
  # Run actual native merger without modifying the original game tree: the whole client, transformed where the
  # launcher patches it, in the game's own folders.
  (t/'package.json').write_text('{"type":"module"}')
  for path in web.joinpath('src').rglob('*.js'):
   out=t/path.relative_to(web);out.parent.mkdir(parents=True,exist_ok=True)
   out.write_text(l.transform(path.name,path.read_text(encoding='utf8')) if path.name in l.TRANSFORMED else path.read_text(encoding='utf8'),encoding='utf8')
  for name in ('mod-loader.js','mod-folder.js','mod-format.js','mod-merge.js','engine.js','localized-cards.js','card-inspection.js','cpu-viewer.js'):
   subprocess.run(['node','--check',str(t/l.web_file(name,web).relative_to(web))],check=True)
  (t/'mobile.mjs').write_text(mj,encoding='utf8');subprocess.run(['node','--check',str(t/'mobile.mjs')],check=True)
  script=r"""
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {loadOrder} from './src/mods/mod-format.js';
import {modCards,patchEngineData,patchContent} from './src/mods/mod-merge.js';
import {studioTypeLine} from './src/cards/card-inspection.js';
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

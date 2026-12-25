"""Run: python modloader/test_bulk_decks.py [path-to-game]."""
from pathlib import Path
import tempfile, shutil, sys, unittest
import native as n
import game_paths
from workspace import Workspace
from bulk_decks import discover, inspect, commit, parse_ydk, render
GAME=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else n.ROOT

class BulkImport(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  # Keep the actual game and its installed mods untouched.
  game=self.root/'game';game.mkdir()
  (game/'data').mkdir()
  for f in ('era-cards.json','custom-cards.json','card-aliases.json'):
   if (game_paths.data_dir(GAME)/f).exists():shutil.copy2(game_paths.data_dir(GAME)/f,game/'data'/f)
  (game/'runtime/expansions').mkdir(parents=True)
  for f in ('cards.cdb','cards-unofficial.cdb','cards-unofficial-new.cdb'):
   if (GAME/'runtime/expansions'/f).exists():shutil.copy2(GAME/'runtime/expansions'/f,game/'runtime/expansions'/f)
  self.ws=Workspace(game);self.ws.catalog={'packs':[],'characters':[],'relics':[]};self.project=self.ws.new('Bulk test',1)
  self.normal=[i for i,c in self.ws.cards.items() if c['type']=='Normal Monster'][:5]
  self.extra=next(i for i,c in self.ws.cards.items() if c['type']=='Fusion Monster')
  self.source=self.root/'input';self.source.mkdir()
 def tearDown(self):self.tmp.cleanup()
 def write(self,path,main=None,extra=None,side=None):
  p=self.source/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(render({'main':main if main is not None else self.normal[:2],'extra':extra or [],'side':side or []}),encoding='utf-8-sig');return p
 def test_recursive_roundtrip_and_retry(self):
  a=self.write('Jaden/Tier 1.ydk',extra=[self.extra],side=[self.normal[2]])
  self.write('Zane/deep/Tier 1.YDK');self.write('Root.ydk');self.write('Broken/missing.ydk',[4294967294]);self.write('Broken/empty.ydk',[]);self.write('Broken/copies.ydk',[self.normal[0]]*4);self.write('Broken/wrong.ydk',[self.extra]);self.write('Broken/too-many.ydk',self.normal[:1]*61)
  (self.source/'invalid.ydk').write_text('#main\nno card\n');(self.source/'readme.txt').write_text('ignored')
  self.assertEqual(len(discover(self.source)),9);self.assertEqual(len(discover(self.source,False)),2)
  rows=inspect(self.ws,discover(self.source),self.source);self.assertEqual(sum(r['status']=='Ready' for r in rows),3)
  self.assertEqual(sum(r['status']=='Missing cards' for r in rows),1)
  self.assertEqual(sum(r['status']=='Invalid' for r in rows),5)
  before=a.read_bytes();report=commit(self.ws,rows);self.assertEqual(a.read_bytes(),before)
  self.assertEqual(sum(r['status']=='Imported' for r in report),3);self.assertEqual(len(self.ws.records('Decks')),3)
  jad=next(r for r in self.ws.records('Decks') if r['name']=='Jaden / Tier 1');self.assertEqual(self.ws.read_deck(jad['id']),parse_ydk(a))
  self.assertFalse(self.ws.validate());arc=self.ws.export();entries=n.zip_entries(arc);self.assertIn(f'decks/{jad["id"]}.ydk',entries);self.assertNotIn('reports/deck-import.json',entries)
  retry=inspect(self.ws,discover(self.source),self.source);self.assertEqual(sum(r['status']=='Duplicate' for r in retry),3)
  self.assertEqual(sum(r['status']=='Imported' for r in commit(self.ws,retry)),0)
  # A conflicting name with different cards is imported under a new name, never overwriting.
  self.write('Jaden/Tier 1.ydk',main=self.normal[2:4]);r=commit(self.ws,inspect(self.ws,[a],self.source))[0];self.assertEqual(r['status'],'Imported');self.assertEqual(r['name'],'Jaden / Tier 1 (2)');self.assertNotEqual(r['id'],jad['id'])
 def test_historical_extra_deck(self):
  fusions=[i for i,c in self.ws.cards.items() if c['type']=='Fusion Monster'][:16]
  p=self.write('Historical.ydk',extra=fusions)
  r=inspect(self.ws,[p],self.source)[0];self.assertEqual(r['status'],'Ready');self.assertIn('Historical Extra Deck',r['detail']);self.assertEqual(len(r['sections']['extra']),16)
  r=commit(self.ws,[r])[0];self.assertEqual(len(self.ws.read_deck(r['id'])['extra']),16)
 def test_explicit_alias_resolution(self):
  resolver=n.Resolver(self.ws.game,self.project,self.ws.cards,n.local_catalog(self.ws.game))
  pair=next(((i,resolver.canonical(i)) for i in resolver.aliases if i not in self.ws.cards and resolver.canonical(i) in self.ws.cards and not int(self.ws.cards[resolver.canonical(i)].get("data",{}).get("type",0))&(0x40|0x2000|0x800000)),None)
  if pair is None:self.skipTest('No missing artwork aliases in catalog')
  alias,base=pair;p=self.write('Alias.ydk',[alias]);rows=inspect(self.ws,[p],self.source)
  self.assertEqual(rows[0]['status'],'Ready');self.assertEqual(rows[0]['sections']['main'],[base]);self.assertEqual(rows[0]['aliases'],{str(alias):base})
  self.assertEqual(inspect(self.ws,[p],self.source,False)[0]['status'],'Missing cards')
if __name__=='__main__':unittest.main(verbosity=2)

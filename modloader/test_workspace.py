"""Authoring and native archive round-trip test against actual game data."""
from pathlib import Path
import tempfile, shutil, json, os, sys
import native as n
import game_paths
from workspace import Workspace

def main():
 game=n.ROOT;w=Workspace(game);p=w.new('Studio test',1);arc=None;w.refresh();print('Catalog',len(w.cards),len(w.packs),len(w.relics),len(w.characters),len(w.decks));assert len(w.packs)>50 and len(w.relics)>100 and len(w.characters)>30
 try:
  oldid=w.manifest['id'];w.set_manifest(name='Studio test renamed');assert w.manifest['id']==oldid
  cids=list(w.cards);normal=[i for i in cids if w.cards[i]['type']=='Normal Monster'];fusion=next(i for i in cids if w.cards[i]['type']=='Fusion Monster');a,b=normal[:2]
  image=next((game_paths.art_dir(game)/'cards').glob('*.jpg'));pack=w.new_id('Booster');img=w.image(image,'packs',pack);assert img==f'assets/packs/{pack}.png';w.write('Booster',dict(id=pack,name='Test Pack',common=[a],rare=[b],size=9,image=img,era=1,draft_only=True))
  deck=w.new_id('Decks');w.save_deck(deck,'Test deck',{'main':[a,b], 'extra':[fusion], 'side':[]});assert w.read_deck(deck)['extra']==[fusion]
  rid=w.new_id('Relics');import importlib.util;game_paths.use_campaign(game);spec=importlib.util.spec_from_file_location('blocks',game_paths.campaign_file(game,'mod_relic_blocks.py'));mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);effects=[{'when':{'k':'duel_start'},'if':[],'do':[{'k':'gain_lp','n':500}]}];mod.check(effects);art=w.image(image,'relics',rid);w.write('Relics',dict(key=rid,name='Test relic',price=80,art=Path(art).name,blocks=effects,description=mod.text(effects)))
  char=w.new_id('Characters');sprite=w.image(image,'characters',char).removeprefix('assets/');sig=[w.cards[a]['name'],w.cards[b]['name']];basepack=next(iter(w.packs));w.write('Characters',dict(key=char,name='Test duelist',sprite=sprite,pack=pack,cards=sig,starting_packs=[pack,pack,basepack,basepack],starting_relic=rid,playable=True,opponent={'decks':[deck]*3},unlock={'metric':'wins','target':5,'description':'Win five duels'},loadouts=[{'name':'Alt','cards':sig,'starting_packs':[pack]*4,'starting_relic':rid,'unlock_level':2}]))
  assert not w.validate(),w.validate();arc=w.export();rows=n.zip_entries(arc);assert 'mod.json' in rows and f'assets/packs/{pack}.jpg' in rows and f'decks/{deck}.ydk' in rows and f'assets/relics/{rid}.png' in rows;print('PASS: project creation, stable ID, automatic paths, pack, deck, character, unlock, loadout, relic, validation, archive export')
  # round-trip without importing duplicate ID into the same workspace
  with tempfile.TemporaryDirectory() as td:
   p2=Path(td)/'roundtrip';n.unpack(arc,p2);assert n.manifest(p2)['id']==oldid;assert n.read(p2/'characters.json')['add'][0]['opponent']['decks']==[deck]*3
  if '--keep' in sys.argv:
   print('Test archive:',arc);print('Project:',p);return
 finally:
  if '--keep' not in sys.argv:
   shutil.rmtree(p,ignore_errors=True)
   if arc:arc.unlink(missing_ok=True)
if __name__=='__main__':main()

"""Run python modloader/test_v049.py against installed game source."""
from pathlib import Path
import sys, tempfile, subprocess, json, shutil
import native as n
import studio_features as sf
import launcher
from workspace import Workspace
from webedit import Session
ROOT=Path(__file__).resolve().parents[1]

def check_workspace():
 w=Workspace(ROOT);p=w.new('Studio 049 tests',1)
 try:
  # Native labels exist even for old projects, and manual edits persist as native membership overrides.
  cid=next(i for i,c in w.cards.items() if c.get('race')=='Dragon' and c['data']['type']&1)
  auto=set(sf.labels(w,cid));assert 'race:Dragon' in auto
  edited=(auto-{'race:Dragon'})|{'test:custom'};sf.set_labels(w,cid,edited);assert set(sf.labels(w,cid))==edited
  sf.set_relic_themes(w,'testrelic',[{'kind':'narrow','categories':['test:custom']}]);assert sf.relic_themes(w,'testrelic')[0]['categories']==['test:custom']
  sf.set_profile(w,'testprofile',{'name':'Trap focus','monster':.5,'spell':1,'trap':2});assert sf.profiles(w)['testprofile']['trap']==2
  for value in (0,float('nan'),5):
   try:sf.ai_profile({'name':'Bad','trap':value})
   except ValueError:pass
   else:raise AssertionError('bad AI weight accepted')
  ids=[i for i,c in w.cards.items() if c['data']['type']&1 and not c['data']['type']&(0x40|0x2000|0x800000)][:22]
  for key,seq in [('deck_a',ids[:20]),('deck_b',ids[2:])]:w.save_deck(key,key,dict(main=seq,extra=[],side=[]))
  sf.set_deck_profile(w,'deck_a','testprofile');assert sf.deck_profile(w,'deck_a')=='testprofile'
  assert len(sf.project_decks(w))==2
  w.packs={'a':dict(id='a',common=[1,2],rare=[3]),'b':dict(id='b',common=[4],rare=[5]),'c':dict(id='c',draft_only=True,common=[6],rare=[]),'d':dict(id='d',character_booster=True,common=[7],rare=[]),'e':dict(id='e',shop_chance=0,common=[8],rare=[])};w.characters={'1':dict(pack='b')}
  assert sf.coverage(w)==[1,2,3,4,5];assert sf.coverage(w,'a')==[4,5]
  session=Session.__new__(Session);session.mode='deck';session.cards={i:dict(name=str(i),extra=False) for i in ids};session.profiles=sf.profiles(w)
  session.validate(dict(name='Deck',sections=dict(main=ids[:20],extra=[],side=[]),ai_profile='testprofile'))
  try:session.validate(dict(name='Deck',sections=dict(main=ids[:20],extra=[],side=[]),ai_profile='missing'))
  except ValueError:pass
  else:raise AssertionError('unknown AI accepted')
  # Export and load the exact native weights into the campaign test.
  archive=p.parent/'studio49-test.ygomod';n.export(p,archive);weights=json.loads(n.zip_entries(archive)['weights.json']);archive.unlink()
  print('PASS: project deck enumeration, regular booster coverage and exclusions, native card label edits, relic themes, AI profiles and archive round-trip')
  return cid,weights
 finally:shutil.rmtree(p,ignore_errors=True)

def check_runtime(cid,weights):
 files={p.name:p.read_text(encoding='utf8') for p in ROOT.glob('*.py')};files['mobile_backend.py']=(ROOT/'android/mobile_backend.py').read_text(encoding='utf8');patched=json.loads(launcher.patch_campaign_bundle(json.dumps(files)))
 with tempfile.TemporaryDirectory() as td:
  root=Path(td)
  for name,src in patched.items():compile(src,name,'exec');(root/name).write_text(src,encoding='utf8')
  shutil.copytree(ROOT/'data',root/'data');(root/'mods').mkdir();n.save(root/'mods/enabled.json',[{'id':'studio49','name':'Studio49','package':'m_studio49','trusted':False}]);n.save(root/'mods/weights.json',[{'mod':'Studio49','data':weights}]);
  code=f'''import content,campaign as g,mod_hooks,relic_affinity as ra,mod_weights,studio_cpu,boss_preview,random
c=g.BY_ID[{cid}]
assert 'race:Dragon' not in ra.card_tags(c) and 'test:custom' in ra.card_weight_tags(c)
assert mod_weights.data()['relic_themes']['testrelic'][0]['categories']==['test:custom']
assert studio_cpu.profile_for('deck_a')['trap']==2 and studio_cpu.profile_for('missing') is None
# Add a character with valid native decks, then prove it can appear on ordinary rounds but not as a boss.
row=next(rows for rows in content.OPPONENT_TIERS.values() if len(rows)>=3);decks=[x['deck'] for x in row[:3]];pack=content.PACKS[0]['id']
new=mod_hooks._add_character(content,dict(key='no_boss',name='Nova test',sprite='test.png',pack=pack,playable=False,boss_allowed=False,opponent={{'decks':decks}}))
base={{'character':0,'round':1,'loop':0,'defeated_opponents':[]}}
assert new in g.route_choices(base,random.Random(1))
assert new not in g.route_choices(dict(base,round=2),random.Random(1))
plan=dict(base,next_boss={{'opponent':new,'round':2,'loop':0,'curses':[]}})
assert boss_preview.planned(plan) is None
# If only the excluded NPC remains, it must not be reintroduced by the fallback.
blocked=dict(base,round=2,defeated_opponents=[i for i in content.eligible_opponents(2) if i!=new]);
try:g.route_choices(blocked,random.Random(1))
except ValueError:pass
else:raise AssertionError('No-boss character reintroduced')
print('PASS: real shop tag overrides, relic theme registration, CPU profile resolution, ordinary routes, boss filter, saved boss invalidation, fallback protection')
'''
  subprocess.run([sys.executable,'-c',code],cwd=root,check=True)
if __name__=='__main__':check_runtime(*check_workspace())

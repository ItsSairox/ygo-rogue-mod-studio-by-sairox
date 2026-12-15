"""Run from the installed game: python modloader/test_v046.py. No source changes."""
import json, random, tempfile, shutil, subprocess, sys
from pathlib import Path
import launcher
from studio_rules import tier_groups, encounter_deck, rarity_weights, weighted_pack, DEFAULT_WEIGHTS
from webedit import Session

ROOT=Path(__file__).resolve().parents[1]

def check_rules():
 assert tier_groups({'decks':['a','b','c']})==[['a'],['b'],['c']]
 for invalid in ({'deck_alternatives':[['a'],[],['c']]},{'deck_alternatives':[['a','a'],['b'],['c']]}):
  try:tier_groups(invalid)
  except ValueError:pass
  else:raise AssertionError('Invalid tier groups accepted')
 row={'deck':'a','alternatives':['a','b','c']}
 counts={x:0 for x in row['alternatives']}
 for i in range(3000):
  run={'mod_deck_seed':str(i)};choice=encounter_deck(row,2,5,0,run);counts[choice]+=1
  assert choice==encounter_deck(row,2,5,0,json.loads(json.dumps(run)))
 assert all(850<v<1150 for v in counts.values()),counts
 p={'common':list(range(1,11)),'rare':list(range(11,41)),'rarities':{str(i):[r] for r,g in zip(DEFAULT_WEIGHTS,(range(1,11),range(11,21),range(21,31),range(31,41))) for i in g},'rarity_draw_weights':dict(DEFAULT_WEIGHTS)}
 rng=random.Random(44);counts=dict.fromkeys(DEFAULT_WEIGHTS,0)
 for _ in range(5000):
  pulled=weighted_pack(p,p['common'],p['rare'],[1,2,3],rng,lambda i:i,lambda i:1,lambda ids,rng,o:rng.choice(ids))
  assert len(pulled)==len(set(pulled))==9 and set(pulled[:3])=={1,2,3}
  counts[p['rarities'][str(pulled[3])][0]]+=1
 assert all(abs(counts[r]/5000-DEFAULT_WEIGHTS[r]/100)<.025 for r in counts),counts
 p['rarity_draw_weights']={'Common':0,'Rare':0,'Super Rare':0,'Ultra Rare':100}
 pulled=weighted_pack(p,p['common'],p['rare'],[1,2,3],rng,lambda i:i,lambda i:1,lambda ids,rng,o:rng.choice(ids))
 assert all(i>=31 for i in pulled[3:])
 # Exercise validation exactly as the local HTTP save endpoint does.
 s=Session.__new__(Session);s.mode='pack';s.cards={i:dict(name=str(i),extra=False,type='Normal Monster',level=4,desc='') for i in range(1,41)}
 payload=dict(name='Example',era=1,draft_only=False,entries=[dict(id=i,rarity=p['rarities'][str(i)][0],weight=1) for i in range(1,41)],rarity_draw_weights=dict(DEFAULT_WEIGHTS))
 s.validate(payload)
 for bad in ({**payload,'rarity_draw_weights':dict.fromkeys(DEFAULT_WEIGHTS,0)},{**payload,'rarity_draw_weights':{**DEFAULT_WEIGHTS,'Rare':float('nan')}}):
  try:s.validate(bad)
  except ValueError:pass
  else:raise AssertionError('Invalid weights accepted')
 print('PASS: legacy tier migration, stable unbiased tier choice, 5000 weighted draws, no duplicates, starter guarantee, zero weights, browser save validation')
 print('First flexible slot distribution:',counts)

def check_campaign():
 # Use the actual 0.2.55 source, not a mock of the campaign.
 files={p.name:p.read_text(encoding='utf8') for p in ROOT.glob('*.py')}
 files['mobile_backend.py']=(ROOT/'android/mobile_backend.py').read_text(encoding='utf8')
 patched=json.loads(launcher.patch_campaign_bundle(json.dumps(files)))
 with tempfile.TemporaryDirectory() as td:
  root=Path(td)
  for name,src in patched.items():compile(src,name,'exec');(root/name).write_text(src,encoding='utf8')
  shutil.copytree(ROOT/'data',root/'data')
  # Native character records and two existing YDKs per tier.
  (root/'verify46.py').write_text('''import json,random,collections
import campaign as g,content,mod_hooks,pack_odds,storage
from deck_files import read
p=next(x for x in content.PACKS if not x.get('draft_only') and len(x['common']+x['rare'])>=30)
# Select two valid original deck files for each tier; the tests exercise actual YDK reads.
choices=[]
for t in range(1,4):
 group=[]
 for rows in content.OPPONENT_TIERS.values():
  if len(rows)<t:continue
  name=rows[t-1]['deck']
  try:read(name,rows[t-1])
  except ValueError:continue
  if name not in group:group.append(name)
  if len(group)==2:break
 assert len(group)==2
 choices.append(group)
cid=mod_hooks._add_character(content,dict(key='studio46test',name='Studio Test',sprite='test.png',pack=p['id'],playable=False,opponent={'decks':[r[0] for r in choices],'deck_alternatives':choices}))
for t in range(3):
 seen=set()
 for seed in range(30):
  run={'mod_deck_seed':str(seed)};rd=t*3+1
  record=content.opponent_record(rd,cid,run=run);seen.add(record['deck']);assert record['deck'] in choices[t]
  assert sorted(g.opponent_deck(rd,random.Random(1),cid,run=run))==sorted(record['main'])
  assert content.opponent_record(rd,cid,run=json.loads(json.dumps(run)))['extra']==record['extra']
 assert seen==set(choices[t]),seen
# Real open_pack and pack inspection, using real unlocked cards.
profile=storage.profile();import unlocks
ids=[i for i in g.BY_ID if unlocks.card_allowed(g.BY_ID[i],profile)]
starters=[i for i in ids if g.normal_starter(i)][:12];others=[i for i in ids if i not in starters and not g.normal_starter(i)][:30]
rarities=['Common','Rare','Super Rare','Ultra Rare'];groups=[starters,others[:10],others[10:20],others[20:30]]
new=dict(id='STUDIO46TEST',name='Studio Test',region='EN',common=starters,rare=others,rarities={str(i):[r] for r,group in zip(rarities,groups) for i in group},rarity_draw_weights=dict(zip(rarities,[70,20,8,2])),size=9)
# The actual native unlock predicate treats unknown pack IDs as open unless a rule exists.
content.PACK_BY_ID[new['id']]=new;content.PACKS.append(new)
for i in range(120):
 out=g.open_pack(new['id'],random.Random(i));assert len(out)==9 and len(set(map(g.print_identity,out)))==9;assert all(g.normal_starter(c) for c in out[:3])
rows=pack_odds.inspect_pack(new['id'],profile);assert rows and all(x['estimated'] for x in rows);assert abs(sum(x['chance'] for x in rows)-9)<.00001
print('PASS: original campaign hooks, three tier pools with two real YDK alternatives each, stable main/extra after serialization, native open_pack and inspection')
''',encoding='utf8')
  subprocess.run([sys.executable,'verify46.py'],cwd=root,check=True)
if __name__=='__main__':check_rules();check_campaign()

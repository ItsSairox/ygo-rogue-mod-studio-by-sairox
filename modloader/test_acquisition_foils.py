"""Regression: native singles and victory reward slots preserve their cosmetic finish."""
import json, random, tempfile, shutil, subprocess, sys
from pathlib import Path
import launcher
ROOT=Path(__file__).resolve().parents[1]
def main():
    files={p.name:p.read_text(encoding='utf8') for p in ROOT.glob('*.py')}
    files['mobile_backend.py']=(ROOT/'android/mobile_backend.py').read_text(encoding='utf8')
    patched=json.loads(launcher.patch_campaign_bundle(json.dumps(files)))
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        for name,src in patched.items():compile(src,name,'exec');(root/name).write_text(src,encoding='utf8')
        shutil.copytree(ROOT/'data',root/'data')
        (root/'runtime').mkdir()
        (root/'verify_acquisitions.py').write_text(VERIFY,encoding='utf8')
        subprocess.run([sys.executable,'verify_acquisitions.py'],cwd=root,check=True)
VERIFY=r"""
import random,json
import campaign as g, content, storage, unlocks, studio_foils as f, card_rarity, reward_slots
rng=random.Random(422)
r=g.new_run(0,rng)
profile=storage.profile()
eligible=[i for i,c in g.BY_ID.items() if unlocks.card_allowed(c,profile)]
u=next(i for i in eligible if f.single_finish(i,g.BY_ID,card_rarity.ULTRA)=='ultra')
c=next(i for i in eligible if f.single_finish(i,g.BY_ID,card_rarity.ULTRA)=='common')
r.update(stage='shop',gold=10000,shop=[dict(kind='single',id=u,price=15,sold=False),dict(kind='single',id=c,price=15,sold=False),dict(kind='single',id=u,price=15,sold=False)])
# Existing common copy of the same ID must not be upgraded.
r['pool'].append(u);old=len(r['pool'])-1
start=len(r['pool']);result=g.buy_many(r,[0,1],rng)
assert result[0]['cards']==[u] and result[0]['copy_finishes']==['ultra']
assert result[1]['cards']==[c] and result[1]['copy_finishes']==['common']
assert [f.finish_at(r,i) for i in (old,start,start+1)]==['common','ultra','common']
assert g.buy(r,2,rng)==[u] and f.finish_at(r,len(r['pool'])-1)=='ultra'
g.save(r);again=g.load_run();assert again['pool_foils']==r['pool_foils']
print('PASS native single/bulk purchases, same-ID distinct finishes, reload')
# Play through the actual campaign victory handler with a deterministic result.
# Choose a legal deck from the starting pool, with all guaranteed signatures.
r['selected']=[];counts={}
for i,cid in enumerate(r['pool']):
    key=g.limit_identity(cid)
    if counts.get(key,0)>=3:continue
    counts[key]=counts.get(key,0)+1;r['selected'].append(i)
r['stage']='draft'
g.prepare_duel(r,rng)
source=r['duel']['enemy_deck'][:]
# Use a native valid source, deterministically force a rare reward to prove assignment.
tiers=f.reward_rarities(source,g.BY_ID,card_rarity.ULTRA)
assert 'rare' in tiers.values() and 'ultra' in tiers.values()
class RewardRng(random.Random):
    def sample(self,pop,k,*args,**kwargs):
        if list(pop)==source and k==1:return [next(cid for cid in source if tiers[str(cid)]=='rare')]
        return super().sample(pop,k,*args,**kwargs)
g.finish_duel(r,dict(protocol=1,id=r['duel']['id'],winner=0,lp=8000,events=[]),RewardRng(7))
offer=r['reward_slots'];idx=offer['indices'][0]
assert offer['studio_finishes']==tiers
assert f.finish_at(r,idx)=='rare'
assert f.finish_at(r,old)=='common' and f.finish_at(r,start)=='ultra'
class Fixed:
    def __init__(self,id):self.id=id
    def choice(self,source):assert self.id in source;return self.id
for target in ('ultra','common','rare'):
    cid=next(cid for cid in source if tiers[str(cid)]==target)
    assert reward_slots.reroll(r,0,Fixed(cid))==cid
    assert r['pool'][idx]==cid and f.finish_at(r,idx)==target
    assert f.finish_at(r,start)=='ultra'
g.save(r);again=g.load_run();assert again['pool_foils']==r['pool_foils']
# Recover one unconfirmed reward saved by a previous version.
legacy=json.loads(json.dumps(r));legacy['reward_slots'].pop('studio_finishes')
legacy['pool_foils'].pop(str(idx),None)
storage.write(storage.run_path(legacy['_save_slot']),legacy)
restored=g.load_run();assert f.finish_at(restored,idx)=='rare' and f.finish_at(restored,old)=='common'
reward_slots.accept(restored);g.save(restored);assert f.finish_at(g.load_run(),idx)=='rare'
print('PASS native victory, slot reroll R/UR/N, pending legacy recovery, confirmation and reload')
"""
if __name__=='__main__':main()

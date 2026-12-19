"""Run from installed game: python modloader/test_foils.py (temporary save directory)."""
import json, random, tempfile, shutil, subprocess, sys
from pathlib import Path
import launcher
from studio_foils import *
ROOT=Path(__file__).resolve().parents[1]

def check_model():
    p={'common':[7],'rare':[8,9,10],'rarities':{'7':['Common'],'8':['Rare'],'9':['Super Rare'],'10':['Ultra Rare']},'rarity_draw_weights':{'Common':70,'Rare':20,'Super Rare':8,'Ultra Rare':2}}
    legacy_pack={k:v for k,v in p.items() if k!='rarity_draw_weights'};assert [pack_finish(legacy_pack,i) for i in [7,8,9,10]]==['common','rare','super','ultra']
    old={'pool':[7,8]};assert normalize(old)=={} and finish_at(old,1)=='common'
    # The foil comes from the slot (Studio 0.7.3): two packs with fixed foils per slot; the last card is slot 9.
    pa=dict(p,slot_foils=[{'rare':1}]+[{'common':1}]*8);pb=dict(p,slot_foils=[{'super':1},{'ultra':1}]+[{'common':1}]*6+[{'rare':1}])
    r={'pool':[7,8,7,9,10,8]};start_packs(r,[7],['a','b'],[[8,7],[9,10,8]],{'a':pa,'b':pb})
    assert [finish_at(r,i) for i in range(6)]==['common','rare','common','super','ultra','rare']
    assert normalize(json.loads(json.dumps(r)))=={'1':'rare','3':'super','4':'ultra','5':'rare'}
    assert duel_rows(r,[(4,10),(0,7),(1,8)],[(3,9)])=={'main':[[10,'ultra'],[7,'common'],[8,'rare']],'extra':[[9,'super']]}
    remap(r,[0,3,5]);r['pool']=[r['pool'][i] for i in [0,3,5]];assert normalize(r)=={'1':'super','2':'rare'}
    set_finish(r,1,'common');assert finish_at(r,1)=='common';assert finish_at(r,2)=='rare'
    print('PASS per-copy saves, legacy default, ordered deck mapping, trade remap, replacement')

def check_campaign():
    files={p.name:p.read_text(encoding='utf8') for p in ROOT.glob('*.py')}
    files['mobile_backend.py']=(ROOT/'android/mobile_backend.py').read_text(encoding='utf8')
    patched=json.loads(launcher.patch_campaign_bundle(json.dumps(files)))
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        for name,src in patched.items():compile(src,name,'exec');(root/name).write_text(src,encoding='utf8')
        shutil.copytree(ROOT/'data',root/'data')
        (root/'verify_foils.py').write_text('''import json,random
import campaign as g, content, storage, unlocks, studio_foils as f, card_rarity, mobile_backend as mb
r=g.new_run(0,random.Random(501));expected=[]
o=len(r['guaranteed'])
for pid,ids in zip(r['pack_ids'],r['packs']):
    expected += [f.pack_finish(content.PACK_BY_ID.get(pid),cid,card_rarity.ULTRA,r,o+n,f.foil_slot(n,len(ids))) for n,cid in enumerate(ids)];o+=len(ids)
assert [f.finish_at(r,i) for i in range(len(r['guaranteed']),len(r['guaranteed'])+len(expected))]==expected
assert any(x!='common' for x in expected)
# Real weighted native booster, with the same card available at a different rarity in two packs.
profile=storage.profile();ids=[i for i in g.BY_ID if unlocks.card_allowed(g.BY_ID[i],profile)];starters=[i for i in ids if g.normal_starter(i)][:12];others=[i for i in ids if i not in starters and not g.normal_starter(i)][:30]
rarities=['Common','Rare','Super Rare','Ultra Rare'];groups=[starters,others[:10],others[10:20],others[20:30]]
p=dict(id='FOILTEST',name='Foil test',region='EN',common=starters,rare=others,rarities={str(i):[label] for label,group in zip(rarities,groups) for i in group},rarity_draw_weights=dict(zip(rarities,[70,20,8,2])),size=9)
content.PACK_BY_ID[p['id']]=p;content.PACKS.append(p)
r.update(stage='shop',gold=1000,shop=[dict(kind='pack',id=p['id'],price=35,sold=False)])
offset=len(r['pool']);result=g.buy_many(r,[0],random.Random(31))[0];pulls=result['cards'];assert len(pulls)==9
assert [f.finish_at(r,i) for i in range(offset,offset+len(pulls))]==[f.pack_finish(p,cid,card_rarity.ULTRA,r,offset+n,n) for n,cid in enumerate(pulls)]
assert all(result['finishes'][str(cid)]==f.finish_at(r,offset+n) for n,cid in enumerate(pulls))
g.save(r);again=g.load_run();assert again['pool']==r['pool'] and again['pool_foils']==r['pool_foils']
mb.run=again;public=mb.state();assert public['studioFoilProtocol']==2 and public['run']['pool_foils']==r['pool_foils']
# Old saves load without losing cards and without inventing their original rarities.
old=dict(r);old.pop('pool_foils',None);storage.write(storage.run_path(r['_save_slot']),old);legacy=g.load_run();assert legacy['pool']==r['pool'] and legacy['pool_foils']=={}
print('PASS native starter packs, weighted purchase, per-copy persisted metadata, reload and legacy migration')
''',encoding='utf8')
        subprocess.run([sys.executable,'verify_foils.py'],cwd=root,check=True)
        if 'tag_campaign.py' in patched:
            # Online/Tag card trade (Andi, 2026-12-19): the foil patch must not break complete_trade, and the foils travel
            # with the traded copies.
            (root/'verify_tag_trade.py').write_text('''import uuid,json,storage
from tag_campaign import TagCampaign
p=storage.profile();p['unlocked']=[0,1];p['character_levels']={'0':2}
s=TagCampaign([0,1],[p,p],level=0,seed=7)
def command(seat,action,value):return s.command(seat,{'id':uuid.uuid4().hex,'revision':s.revision,'action':action,'value':value})['result']
s.phase='draft';s.shared['round']=1
for run in s.players:run['round']=1
a,b=s.players;a['pool_foils']={'0':'ultra','3':'rare'};b['pool_foils']={'2':'super'}
a['selected']=[0,1,3,4];before_a,before_b=a['pool'][:],b['pool'][:]
tid=s.trade['id']
command(0,'trade-vote',{'id':tid,'ready':True});command(1,'trade-vote',{'id':tid,'ready':True});assert s.trade['status']=='select'
command(1,'trade-send',{'id':tid,'cards':[2]});command(0,'trade-send',{'id':tid,'cards':[0,1]})
assert s.trade['status']=='received',s.trade['status']
assert a['pool']==before_a[2:]+[before_b[2]] and b['pool']==before_b[:2]+before_b[3:]+before_a[:2]
assert a['selected']==[1,2],a['selected']
assert a['pool_foils']=={'1':'rare',str(len(a['pool'])-1):'super'},a['pool_foils']
assert b['pool_foils']=={str(len(b['pool'])-2):'ultra'},b['pool_foils']
command(0,'trade-ack',{'id':tid});command(1,'trade-ack',{'id':tid});assert s.trade['status']=='idle'
TagCampaign.restore(json.loads(json.dumps(s.checkpoint())))
print('PASS Tag card trade: copies, deck indices and foils move with the trade')
''',encoding='utf8')
            subprocess.run([sys.executable,'verify_tag_trade.py'],cwd=root,check=True)
if __name__=='__main__':
    check_model();check_campaign()

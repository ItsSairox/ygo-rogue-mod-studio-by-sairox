"""Per-copy cosmetic finishes. Numeric card IDs and all rule checks remain unchanged."""
import json,hashlib,secrets
from studio_rules import card_rarity as custom_rarity, roll_finish, foil_slot, FINISHES

LABELS=dict(zip(('Common','Rare','Super Rare','Ultra Rare'),FINISHES))

def finish_at(run,index):
    value=(run.get('pool_foils') or {}).get(str(index),'common')
    return value if value in FINISHES else 'common'

def normalize(run):
    raw=run.get('pool_foils')
    run['pool_foils']={str(i):raw[str(i)] for i in range(len(run.get('pool',[]))) if isinstance(raw,dict) and raw.get(str(i)) in FINISHES[1:]}
    return run['pool_foils']

def set_finish(run,index,finish):
    data=run.setdefault('pool_foils',{})
    if finish in FINISHES[1:]:data[str(index)]=finish
    else:data.pop(str(index),None)

def _unit(run,index,cid):
    """A stable number in [0,1) for one pulled copy: random per run, repeatable within it."""
    salt=run.setdefault('studio_foil_salt',secrets.token_hex(8))
    return int.from_bytes(hashlib.sha256(f'{salt}:{index}:{cid}'.encode()).digest()[:8],'big')/2**64

def pack_finish(pack,cid,ultra=(),run=None,index=None,slot=None):
    if not pack:return 'common'
    # Every booster, the game's own packs included, rolls the foil from the slot (Studio 0.7.3).
    if run is not None and slot is not None:return roll_finish(pack,cid,slot,_unit(run,index,cid))
    # Without a run (old callers) the printed rarity is shown, as before.
    if 'rarity_draw_weights' in pack:return LABELS[custom_rarity(pack,cid)]
    # Older authored packs did not write native display arrays. Their explicit
    # rarity map is still authoritative, even before opting into weighted draws.
    if 'rare_display' not in pack and 'super_rare_display' not in pack and str(cid) in pack.get('rarities',{}):
        return LABELS[custom_rarity(pack,cid)]
    # Mirror the original pack-opening rarity, not a random second foil roll.
    if cid in pack.get('super_rare_display',[]):return 'super'
    if cid in ultra:return 'ultra'
    if cid in pack.get('rare_display',[]):return 'rare'
    return 'common'

def record_pack(run,start,pack,cards,ultra=()):
    for slot,cid in enumerate(cards):set_finish(run,start+slot,pack_finish(pack,cid,ultra,run,start+slot,foil_slot(slot,len(cards))))

def start_packs(run,signatures,pack_ids,packs,lookup,ultra=()):
    run['pool_foils']={}
    offset=len(signatures)
    run['starting_pack_finishes']=[]
    for pid,cards in zip(pack_ids,packs):
        pack=lookup.get(pid)
        record_pack(run,offset,pack,cards,ultra)
        run['starting_pack_finishes'].append({str(cid):finish_at(run,offset+slot) for slot,cid in enumerate(cards)})
        offset+=len(cards)

def remap(run,kept):
    old=run.get('pool_foils') or {}
    run['pool_foils']={str(j):old[str(i)] for j,i in enumerate(kept) if old.get(str(i)) in FINISHES[1:]}

def duel_rows(run,main,extra):
    return {loc:[[cid,finish_at(run,i)] for i,cid in pairs] for loc,pairs in [('main',main),('extra',extra)]}

def duel_marker(run):
    rows=run.get('duel_foils') or {}
    if not any(row[1]!='common' for arr in rows.values() for row in arr):return ''
    return '\n-- STUDIO_FOILS '+json.dumps(rows,separators=(',',':'))+'\n'

# Native singles have an Ultra flag (forced Ultra or a printed Ultra Rare).
# Ordinary shop offers do not have a native Rare/Super Rare tier.
def single_finish(cid,byid,ultra=()):
    c=byid.get(cid,{})
    return 'ultra' if cid in ultra or any(p.get('rarity')=='Ultra Rare' for p in (c.get('sets') or [])) else 'common'

def record_singles(run,start,cards,byid,ultra=()):
    for i,cid in enumerate(cards,start):set_finish(run,i,single_finish(cid,byid,ultra))

def reward_rarities(source,byid,ultra=()):
    """Port of native reward-rarity.js: deterministic classification, never a new RNG roll."""
    from collections import Counter
    counts=Counter(int(cid) for cid in source)
    def score(cid):
        c=byid.get(cid,{})
        printed=c.get('sets') or []
        return (1000000 if cid in ultra else 0)+(100000 if any(s.get('rarity')=='Ultra Rare' for s in printed) else 0)+(10000 if any(s.get('rarity') in ('Rare','Super Rare') for s in printed) else 0)+max(0,c.get('attack') or (c.get('data') or {}).get('attack') or 0)+max(0,c.get('level') or 0)*100
    entries=sorted([(cid,count,score(cid)) for cid,count in counts.items()],key=lambda e:(-e[2],e[0]))
    def pick(pool,target):
        dp={0:(0,())}
        for cid,count,score_ in pool:
            for n,(value,ids) in list(dp.items()):
                next_=n+count;value+=score_*count
                if next_ not in dp or value>dp[next_][0]:dp[next_]=(value,ids+(cid,))
        n=min(dp,key=lambda x:(abs(x-target),x))
        return set(dp[n][1])
    n=sum(counts.values())
    ultras=pick(entries,(n+4)//8)
    rares=pick([e for e in entries if e[0] not in ultras],(n+2)//4)
    return {str(cid):'ultra' if cid in ultras else 'rare' if cid in rares else 'common' for cid in counts}

def record_rewards(run,source,start,byid,ultra=()):
    offer=run['reward_slots']
    tiers=reward_rarities(source,byid,ultra)
    offer['studio_finishes']=tiers
    for i in range(start,len(run['pool'])):set_finish(run,i,tiers.get(str(run['pool'][i]),'common'))

def recover_pending_rewards(run,byid,ultra=()):
    offer=run.get('reward_slots') or {}
    if offer.get('kind')=='deck' or not offer.get('pending') or not offer.get('source') or 'studio_finishes' in offer:return
    indices=offer.get('indices',[])
    cards=run.get('last_reward_cards',[])
    pool=run.get('pool',[])
    if len(indices)!=len(cards) or not all(type(i) is int and 0<=i<len(pool) and pool[i]==cid for i,cid in zip(indices,cards)):return
    tiers=reward_rarities(offer['source'],byid,ultra)
    offer['studio_finishes']=tiers
    for i,cid in zip(indices,cards):set_finish(run,i,tiers.get(str(cid),'common'))

def replace_reward(run,index,cid,byid,ultra=()):
    recover_pending_rewards(run,byid,ultra)
    offer=run['reward_slots']
    tiers=offer.get('studio_finishes') or reward_rarities(offer.get('source') or [],byid,ultra)
    set_finish(run,index,tiers.get(str(cid),'common'))

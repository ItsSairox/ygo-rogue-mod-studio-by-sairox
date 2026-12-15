"""Shared v0.4.6 data rules. Also injected into the browser's Python campaign bundle."""
import hashlib
import math

RARITIES=('Common','Rare','Super Rare','Ultra Rare')
DEFAULT_WEIGHTS=dict(zip(RARITIES,(70,20,8,2)))

def rarity_name(value, fallback='Common'):
    if value in RARITIES:return value
    if value in ('Secret Rare','Ultimate Rare','Ghost Rare'):return 'Ultra Rare'
    return fallback

def tier_groups(opponent):
    groups=opponent.get('deck_alternatives')
    if groups is None:groups=[[x] for x in opponent.get('decks',[])]
    if not isinstance(groups,list) or len(groups)!=3 or any(not isinstance(g,list) or not g or any(not isinstance(d,str) or not d.strip() for d in g) or len(g)!=len(set(g)) for g in groups):
        raise ValueError('Each of the three tiers needs at least one distinct deck reference.')
    return groups

def encounter_deck(row,round_index,opponent,loop=0,run=None):
    choices=row.get('alternatives') or [row['deck']]
    if len(choices)==1 or run is None:return choices[0]
    # Stable across preview, main/extra reads, retries and save/reload; no global RNG consumption.
    seed=run.get('mod_deck_seed',run.get('started_at',0))
    key=repr((seed,round_index,opponent,loop)).encode('utf-8')
    return choices[int.from_bytes(hashlib.sha256(key).digest()[:8],'big')%len(choices)]

def rarity_weights(raw):
    if not isinstance(raw,dict) or set(raw)!=set(RARITIES):raise ValueError('Specify weights for all four rarities.')
    if any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=10000 for x in raw.values()):raise ValueError('Rarity weights must be numbers from 0 to 10000.')
    if not any(raw.values()):raise ValueError('At least one rarity needs a positive weight.')
    return raw

def card_rarity(p,cid):
    labels=p.get('rarities',{}).get(str(cid),[])
    if isinstance(labels,str):labels=[labels]
    return rarity_name(labels[0] if labels else None,'Common' if cid in p['common'] else 'Rare')

# Slot boosters (Studio 0.5): each of the nine slots has its own card-rarity weights, and the
# foil of every pulled copy is rolled from the card's rarity. Card rarity follows strength;
# the foil is luck. Ghost Rare foils only happen in the last slot.
FINISHES=('common','rare','super','ultra','secret','ultimate','ghost')
DEFAULT_SLOTS=[{'Common':100}]*5+[{'Common':80,'Rare':20}]*2+[{'Rare':87,'Super Rare':10,'Ultra Rare':3},{'Rare':70,'Super Rare':20,'Ultra Rare':10}]
DEFAULT_FOILS={'Common':{'common':1},'Rare':{'rare':1},'Super Rare':{'rare':75,'super':20,'ultra':5},'Ultra Rare':{'super':55,'ultra':30,'secret':10,'ultimate':4,'ghost':1}}

def slot_weights(raw):
    if not isinstance(raw,list) or len(raw)!=9:raise ValueError('Slot boosters need weights for exactly nine slots.')
    out=[]
    for i,row in enumerate(raw,1):
        if not isinstance(row,dict) or not row or not set(row)<=set(RARITIES):raise ValueError(f'Slot {i}: use Common, Rare, Super Rare and Ultra Rare.')
        if any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=10000 for x in row.values()) or not any(row.values()):raise ValueError(f'Slot {i}: weights must be 0 to 10000, at least one positive.')
        out.append({r:row.get(r,0) for r in RARITIES})
    return out

def foil_weights(raw):
    raw=raw if raw is not None else DEFAULT_FOILS
    if not isinstance(raw,dict) or not set(raw)<=set(RARITIES):raise ValueError('Foil weights are grouped by card rarity.')
    out={}
    for r in RARITIES:
        row=raw.get(r,DEFAULT_FOILS[r])
        if not isinstance(row,dict) or not row or not set(row)<=set(FINISHES) or any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=10000 for x in row.values()) or not any(row.values()):raise ValueError(f'{r}: foil weights must be finishes with weights 0 to 10000.')
        out[r]=dict(row)
    return out

def roll_finish(p,cid,slot,unit):
    """unit is a number in [0,1). Ghost needs the last slot; without it the other weights are used."""
    row=dict(foil_weights(p.get('foil_weights'))[card_rarity(p,cid)])
    if slot!=8:row.pop('ghost',None)
    if not any(row.values()):return 'common'
    total=sum(row.values());x=unit*total
    for f in FINISHES:
        w=row.get(f,0)
        if x<w:return f
        x-=w
    return max(row,key=row.get)

def slot_pack(p,pool,rng,identity,choose):
    plan=slot_weights(p['slot_weights']);overrides=p.get('rarity_weights',{})
    groups={r:[] for r in RARITIES}
    for i in pool:groups[card_rarity(p,i)].append(i)
    used=set();pulls=[]
    for row in plan:
        available={r:[i for i in ids if identity(i) not in used] for r,ids in groups.items()}
        choices=[r for r in RARITIES if available[r] and row[r]>0]
        if choices:r=rng.choices(choices,weights=[row[r] for r in choices],k=1)[0]
        else:
            # An empty slot tier falls back to the nearest rarity that still has cards (lower first).
            want=max(RARITIES,key=lambda r:row[r]);k=RARITIES.index(want)
            r=next((x for x in sorted(RARITIES,key=lambda x:(abs(RARITIES.index(x)-k),RARITIES.index(x)>k)) if available[x]),None)
            if r is None:raise ValueError('Booster needs at least nine different cards.')
        i=choose(available[r],rng,overrides);used.add(identity(i));pulls.append(i)
    return pulls

def weighted_pack(p,common,rare,basic,rng,identity,weight,choose):
    """Nine different identities: up to three starter picks, then weighted rarity picks.
    Empty/zero weight tiers are excluded. If all positive tiers exhaust, use remaining cards.
    Existing native packs never call this function unless they opt in via rarity_draw_weights.
    """
    rw=rarity_weights(p['rarity_draw_weights']);overrides=p.get('rarity_weights',{})
    def unique(ids):
        out={}
        for i in ids:out.setdefault(identity(i),i)
        return list(out.values())
    pool=unique(common+rare+basic);basic=unique(basic)
    if len(pool)<9:raise ValueError('Booster needs at least nine different cards.')
    if 'slot_weights' in p:return slot_pack(p,unique(common+rare),rng,identity,choose)
    groups={r:[] for r in RARITIES}
    common_set=set(p['common'])
    for i in pool:
        labels=p.get('rarities',{}).get(str(i),[])
        if isinstance(labels,str):labels=[labels]
        r=rarity_name(labels[0] if labels else None,'Common' if i in common_set else 'Rare')
        groups[r].append(i)
    used=set();pulls=[]
    def take(ids):
        i=choose(ids,rng,overrides);used.add(identity(i));pulls.append(i)
    for _ in range(min(3,len(basic))):take([i for i in basic if identity(i) not in used])
    while len(pulls)<9:
        available={r:[i for i in ids if identity(i) not in used] for r,ids in groups.items()}
        choices=[r for r in RARITIES if available[r] and rw[r]>0]
        if choices:
            r=rng.choices(choices,weights=[rw[r] for r in choices],k=1)[0];take(available[r])
        else:take([i for i in pool if identity(i) not in used])
    return pulls

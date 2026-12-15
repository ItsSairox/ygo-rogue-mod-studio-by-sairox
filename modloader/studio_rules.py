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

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
    later=era_tier_decks(row,run)
    if later:choices=later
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

# Slot boosters (Studio 0.5): each of the nine slots has its own card-rarity weights. Card rarity follows strength.
# Foils (Studio 0.7.3, Andi 2026-12-17: "die foil logik zielt nur auf den boosterplatz"): every pulled copy rolls its
# foil from the weights of its slot ("slot_foils"), whatever the card is, so a weak card can come as a Ghost Rare like
# in real boosters. This holds for every booster, the game's own Duel Monsters packs included. Ghost Rare foils only
# happen in the last slot. "foil_weights" (the old per-card-rarity foils) is still accepted but no longer used.
FINISHES=('common','rare','super','ultra','secret','ultimate','ghost','divine')
DEFAULT_SLOTS=[{'Common':100}]*5+[{'Common':80,'Rare':20}]*2+[{'Rare':87,'Super Rare':10,'Ultra Rare':3},{'Rare':70,'Super Rare':20,'Ultra Rare':10}]
DEFAULT_FOILS={'Common':{'common':1},'Rare':{'rare':1},'Super Rare':{'rare':75,'super':20,'ultra':5},'Ultra Rare':{'super':55,'ultra':30,'secret':10,'ultimate':4,'ghost':1}}
DEFAULT_SLOT_FOILS=[{'common':90,'rare':7,'super':2,'ultra':.8,'secret':.15,'ultimate':.05}]*5+\
    [{'common':80,'rare':13,'super':4.5,'ultra':1.8,'secret':.5,'ultimate':.2}]*2+\
    [{'common':60,'rare':25,'super':10,'ultra':4,'secret':.8,'ultimate':.2},
     {'common':40,'rare':30,'super':18,'ultra':8,'secret':2.5,'ultimate':1,'ghost':.5}]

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

def slot_foils(raw):
    raw=raw if raw is not None else DEFAULT_SLOT_FOILS
    if not isinstance(raw,list) or len(raw)!=9:raise ValueError('Foils per slot need weights for exactly nine slots.')
    out=[]
    for i,row in enumerate(raw,1):
        if not isinstance(row,dict) or not row or not set(row)<=set(FINISHES[:7]) or any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=10000 for x in row.values()) or not any(row.values()):raise ValueError(f'Slot {i}: foil weights must be finishes (no Divine) with weights 0 to 10000.')
        out.append(dict(row))
    return out

def foil_slot(index,count):
    """The slot (0 to 8) of card index of a pack of count cards: the last card is always the last slot."""
    return index if count==9 else 8 if index==count-1 else min(index,7)

def roll_finish(p,cid,slot,unit):
    """unit is a number in [0,1). The foil depends on the slot only, not on the card. Ghost needs the last slot."""
    # A pack may fix the finish of its last card (e.g. 'divine' in admin packs).
    if slot==8 and p.get('last_slot_finish') in FINISHES:return p['last_slot_finish']
    row=dict(slot_foils(p.get('slot_foils'))[min(max(slot,0),8)])
    if slot!=8:row.pop('ghost',None);row.pop('divine',None)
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

# Studio 0.7: relics.json "studio_effects" ([{"kind", "amount", "filter"}]) adds effects of the game's own kinds to a mod
# relic, also beside "blocks" (the game takes either an "effect" or blocks). "archetype_szone_atk" is the Studio's own:
# face-up monsters of the archetype `filter` gain `amount` ATK for each monster card of that archetype face-up in your
# Spell & Trap Zone (Crystal Beasts placed there as Continuous Spells).
SZONE_ATK='''do local e=Effect.GlobalEffect() e:SetType(EFFECT_TYPE_FIELD) e:SetCode(EFFECT_UPDATE_ATTACK) e:SetTargetRange(LOCATION_MZONE,0)
e:SetTarget(function(e,c) return c:IsFaceup() and c:IsSetCard({code}) end)
e:SetValue(function(e,c) return {amount}*Duel.GetMatchingGroupCount(function(m) return m:IsFaceup() and m:IsSetCard({code}) and m:IsOriginalType(TYPE_MONSTER) end,c:GetControler(),LOCATION_SZONE,0,nil) end)
Duel.RegisterEffect(e,0) end'''

# Summon mechanics of the 5D's and ZEXAL eras (Andi, 2026-12-18), the Era Relics mod's Synchro and Xyz relics. Actions
# are Ignition Effects the relic gives each of your monsters (the game's own way, Living Monolith: on the field, your
# Main Phase), shared once per turn by the relic; the Standby Phase ones ask at the start of your Standby Phase.
#   level_shift     (amount: 1-11) a face-up monster's Level goes up or down by up to `amount` until the End Phase
#   grant_tuner     a face-up monster with a Level becomes a Tuner until the End Phase
#   banish_synchro  each Synchro Monster in your Extra Deck can also be Synchro Summoned with its own materials taken
#                   from your field and/or GY, banished (its own procedure, Synchro.Condition with that material group)
#   level_match     pick a face-up monster with a Level: your other face-up monsters with a Level take its Level
#   level_any       your face-up monsters with a Level all become the Level you name (1-12)
#   standby_attach  / standby_attach_any: attach 1 monster from your GY / either GY to a face-up Xyz Monster you control
# Each relic's own `used` keeps its once per turn: a fusion of two parts has both of them, each once per turn.
_MONSTERS='Duel.GetMatchingGroup(Card.IsMonster,0,LOCATION_HAND|LOCATION_DECK|LOCATION_EXTRA|LOCATION_GRAVE|LOCATION_REMOVED|LOCATION_MZONE,0,nil)'
_EACH_START='local given={} local function give() for c in @GROUP@:Iter() do if not given[c] then given[c]=true\n'
_EACH_END='\nend end end give()\nlocal d=Effect.GlobalEffect() d:SetType(EFFECT_TYPE_FIELD|EFFECT_TYPE_CONTINUOUS) d:SetCode(EVENT_PHASE_START|PHASE_DRAW) d:SetOperation(function() give() end) Duel.RegisterEffect(d,0)'
_UNTIL_END='RESET_EVENT|RESETS_STANDARD|RESET_PHASE|PHASE_END'

def _action(description,category,able,operation):
    """An Ignition Effect on each of your monsters, once per turn for the relic: `able` (h, tp) says it can be used,
    `operation` (h, tp) does it."""
    return ('do local used=-1\n'+_EACH_START.replace('@GROUP@',_MONSTERS)+
            f' local s=Effect.CreateEffect(c) s:SetDescription({description}) s:SetCategory({category}) s:SetType(EFFECT_TYPE_IGNITION) s:SetProperty(EFFECT_FLAG_UNCOPYABLE) s:SetRange(LOCATION_MZONE)\n'
            ' s:SetCondition(function(e,tp) local h=e:GetHandler() return h:GetOwner()==tp and used~=Duel.GetTurnCount() end)\n'
            f' s:SetTarget(function(e,tp,eg,ep,ev,re,r,rp,chk) local h=e:GetHandler() if chk==0 then return {able} end used=Duel.GetTurnCount() end)\n'
            f' s:SetOperation(function(e,tp) local h=e:GetHandler() Relic.Flash() {operation} end)\n'
            ' c:RegisterEffect(s)'+_EACH_END+' end')

def _set_level(card,level):
    return (f'local x=Effect.CreateEffect({card}) x:SetType(EFFECT_TYPE_SINGLE) x:SetProperty(EFFECT_FLAG_CANNOT_DISABLE) '
            f'x:SetCode(EFFECT_CHANGE_LEVEL) x:SetValue({level}) x:SetReset({_UNTIL_END}) {card}:RegisterEffect(x)')

_LEVELED='function(m) return m:IsFaceup() and m:HasLevel() end'

def level_shift_lua(amount):
    n=max(1,min(11,int(amount or 2)))
    return _action(1111,'CATEGORY_LVCHANGE','h:IsFaceup() and h:HasLevel()',
        f'if not (h:IsRelateToEffect(e) and h:IsFaceup() and h:HasLevel()) then return end '
        f'local lv=h:GetLevel() local t={{}} for i=math.max(1,lv-{n}),math.min(12,lv+{n}) do if i~=lv then t[#t+1]=i end end '
        f'if #t==0 then return end Duel.Hint(HINT_SELECTMSG,tp,HINTMSG_LVRANK) local v=Duel.AnnounceNumber(tp,table.unpack(t)) '+_set_level('h','v'))

def grant_tuner_lua():
    return _action(1125,'0','h:IsFaceup() and h:HasLevel() and not h:IsType(TYPE_TUNER)',
        'if not (h:IsRelateToEffect(e) and h:IsFaceup()) then return end '
        f'local x=Effect.CreateEffect(h) x:SetType(EFFECT_TYPE_SINGLE) x:SetProperty(EFFECT_FLAG_CANNOT_DISABLE) x:SetCode(EFFECT_ADD_TYPE) x:SetValue(TYPE_TUNER) x:SetReset({_UNTIL_END}) h:RegisterEffect(x)')

def level_match_lua():
    return _action(1111,'CATEGORY_LVCHANGE',f'Duel.GetMatchingGroupCount({_LEVELED},tp,LOCATION_MZONE,0,nil)>=2',
        f'local g=Duel.GetMatchingGroup({_LEVELED},tp,LOCATION_MZONE,0,nil) if #g<2 then return end '
        'Duel.Hint(HINT_SELECTMSG,tp,HINTMSG_FACEUP) local ref=g:Select(tp,1,1,nil):GetFirst() local lv=ref:GetLevel() '
        'for m in g:Iter() do if m~=ref then '+_set_level('m','lv')+' end end')

def level_any_lua():
    return _action(1111,'CATEGORY_LVCHANGE',f'Duel.IsExistingMatchingCard({_LEVELED},tp,LOCATION_MZONE,0,1,nil)',
        f'local g=Duel.GetMatchingGroup({_LEVELED},tp,LOCATION_MZONE,0,nil) if #g==0 then return end '
        'Duel.Hint(HINT_SELECTMSG,tp,HINTMSG_LVRANK) local lv=Duel.AnnounceNumber(tp,1,2,3,4,5,6,7,8,9,10,11,12) '
        'for m in g:Iter() do '+_set_level('m','lv')+' end')

def standby_attach_lua(either):
    gy='LOCATION_GRAVE,LOCATION_GRAVE' if either else 'LOCATION_GRAVE,0'
    xyz='function(m) return m:IsFaceup() and m:IsType(TYPE_XYZ) end'
    mat='function(m) return m:IsMonster() and not m:IsType(TYPE_TOKEN) end'
    return f'''do local used=-1
local e=Effect.GlobalEffect() e:SetType(EFFECT_TYPE_FIELD|EFFECT_TYPE_CONTINUOUS) e:SetCode(EVENT_PHASE_START|PHASE_STANDBY)
e:SetCondition(function() return Duel.GetTurnPlayer()==0 and used~=Duel.GetTurnCount() and Duel.IsExistingMatchingCard({xyz},0,LOCATION_MZONE,0,1,nil) and Duel.IsExistingMatchingCard({mat},0,{gy},1,nil) end)
e:SetOperation(function() used=Duel.GetTurnCount() Relic.Show() if not Duel.SelectYesNo(0,1126) then return end
 Duel.Hint(HINT_SELECTMSG,0,HINTMSG_XMATERIAL) local m=Duel.SelectMatchingCard(0,{mat},0,{gy},1,1,nil):GetFirst()
 Duel.Hint(HINT_SELECTMSG,0,HINTMSG_FACEUP) local x=Duel.SelectMatchingCard(0,{xyz},0,LOCATION_MZONE,0,1,1,nil):GetFirst()
 if m and x then Relic.Flash() Duel.Overlay(x,m) end end)
Duel.RegisterEffect(e,0) end'''

def banish_synchro_lua():
    mats='local function mats(tp) return Duel.GetMatchingGroup(function(m) return m:IsMonster() and (m:IsLocation(LOCATION_GRAVE) or m:IsFaceup()) and m:IsAbleToRemove() end,tp,LOCATION_MZONE|LOCATION_GRAVE,0,nil) end'
    return ('do '+mats+'\n'+_EACH_START.replace('@GROUP@','Duel.GetMatchingGroup(Card.IsType,0,LOCATION_EXTRA,0,nil,TYPE_SYNCHRO)')+
            ' local mt=c:GetMetatable() local p=mt and mt.synchro_type==1 and mt.synchro_parameters\n'
            ' if p then local e=Effect.CreateEffect(c) e:SetDescription(1172) e:SetType(EFFECT_TYPE_FIELD) e:SetCode(EFFECT_SPSUMMON_PROC) e:SetProperty(EFFECT_FLAG_UNCOPYABLE|EFFECT_FLAG_IGNORE_IMMUNE) e:SetRange(LOCATION_EXTRA) e:SetValue(SUMMON_TYPE_SYNCHRO)\n'
            '  e:SetCondition(function(e,c,smat,mg) if c==nil then return true end local tp=c:GetControler() if c:GetOwner()~=tp then return false end\n'
            '   local g=mats(tp) if not g:IsExists(Card.IsLocation,1,nil,LOCATION_GRAVE) then return false end return Synchro.Condition(table.unpack(p,1,11))(e,c,smat,g) end)\n'
            '  e:SetTarget(function(e,tp,eg,ep,ev,re,r,rp,chk,c,smat,mg) return Synchro.Target(table.unpack(p,1,11))(e,tp,eg,ep,ev,re,r,rp,chk,c,smat,mats(tp)) end)\n'
            '  e:SetOperation(function(e,tp,eg,ep,ev,re,r,rp,c,smat,mg) Relic.Flash() Synchro.Send=2 Synchro.Operation(e,tp,eg,ep,ev,re,r,rp,c,smat,mg) end)\n'
            '  c:RegisterEffect(e) end'+_EACH_END+' end')

SUMMON_RELIC_EFFECTS={'level_shift':lambda s:level_shift_lua(s.get('amount',2)),'grant_tuner':lambda s:grant_tuner_lua(),
                      'banish_synchro':lambda s:banish_synchro_lua(),'level_match':lambda s:level_match_lua(),
                      'level_any':lambda s:level_any_lua(),'standby_attach':lambda s:standby_attach_lua(False),
                      'standby_attach_any':lambda s:standby_attach_lua(True)}

def relic_effects_lua(specs):
    if not specs:return ''
    if not isinstance(specs,list) or len(specs)>4:raise ValueError('"studio_effects" is a list of up to 4 effects')
    out=[]
    for spec in specs:
        if not isinstance(spec,dict):raise ValueError('each of "studio_effects" is {"kind", "amount", "filter"}')
        kind=str(spec.get('kind',''));amount=int(spec.get('amount',0));code=str(spec.get('filter',''))
        if not 0<=amount<=10000:raise ValueError('a studio effect\'s "amount" is 0-10000')
        if kind in ('archetype_atk','archetype_szone_atk'):
            if not code.startswith('0x') or not 0<int(code,16)<=0xffff:raise ValueError(f'"{kind}" needs an archetype code like "0xf" as "filter"')
            code='0x%x'%int(code,16)
        if kind=='archetype_szone_atk':
            out.append(SZONE_ATK.format(code=code,amount=amount));continue
        if kind in SUMMON_RELIC_EFFECTS:
            out.append(SUMMON_RELIC_EFFECTS[kind](spec));continue
        from artifact_effects import effect
        lua=effect(kind,amount,code)
        if not lua:raise ValueError(f'there is no relic effect "{kind}"')
        out.append(lua)
    return '\n'.join(out)

# Studio 0.7: eras (Andi, 2026-12-16). "The past always exists, the future only once it is lived": a run plays the era of
# its duelist (characters.json "era"; the game's own duelists are era 0) and every earlier one. Opponents, the shop's
# packs and single cards and the opponents' guaranteed packs of later eras stay locked.
# In a standard run the era relics open them, one era at a time and in order (Andi: "dass die reihenfolge erzwungen ist"):
#   Era Gate <Era> (era_gate_gx, era_gate_5ds, era_gate_zexal) opens that era's opponents, packs and single cards
#   (Studio 0.7.1, Andi: one purchase instead of Era Rift + Time Machine, "das Ära-Tor").
# A gate is offered only for an era after the run's, and only once the gate of the era before it is owned. The run's
# gates fuse into Era Gate (every era after the run's that is installed: the recipe is the run's, set by era_recipes
# before the game fuses); Era Gate + Duelist's Catalogue fuse into Time Traveler, which also lets Duelist's Catalogue
# sell character packs of later eras. A run of the last installed era has no era relics.
# Runs from 0.7.0: an owned Era Rift / Time Machine (or one of their parts) becomes the Era Gate (era_migrate).
# An Era Journey (Era Mode, run "era_mode") moves through the eras itself and never offers them; tag runs are left alone.
ERA_LINES=('era_gate',)
ERA_RELICS=ERA_LINES+('time_traveler',)
PART_ERAS={'gx':1,'5ds':2,'zexal':3}
_NO_RECIPE=('studio_no_era_left',)   # a recipe nothing fuses: the run has no later era

OLD_ERA_RELICS={**{f'{l}_{s}':f'era_gate_{s}' for l in ('era_rift','time_machine') for s in PART_ERAS},'era_rift':'era_gate','time_machine':'era_gate'}

def era_migrate(run):
    """0.7.0 runs: Era Rift / Time Machine and their parts count as the Era Gate of the same era."""
    arts=run.get('artifacts') if isinstance(run,dict) else None
    if not isinstance(arts,list) or not any(a in OLD_ERA_RELICS for a in arts):return
    out=[]
    for a in arts:
        a=OLD_ERA_RELICS.get(a,a)
        if a not in out or a not in OLD_ERA_RELICS.values():out.append(a)
    arts[:]=out

def _owns(run,key):
    import relic_fusions
    era_migrate(run)
    era_recipes(run)
    return relic_fusions.have(run.get('artifacts') or [],key)

def _standard(run):
    return isinstance(run,dict) and not run.get('era_mode') and run.get('history_mode')!='tag'

def _journey_era(run):
    e=run.get('era_mode') if isinstance(run,dict) else None
    return int(e.get('era') or 0) if isinstance(e,dict) and not e.get('invalid') else None

def character_era(index):
    from content import CHARACTERS
    try:return int(CHARACTERS[int(index)].get('era') or 0)
    except (IndexError,TypeError,ValueError):return 0

def run_era(run):
    # A run may set its own era (run['studio_era']): the Vagabund's Random Run counts as the newest era (Andi 2026-12-17:
    # "random ist also immer wie die neuste era zu betrachten"), so every era is open and no Era Gate is offered.
    if isinstance(run,dict) and run.get('studio_era') is not None:
        try:return int(run['studio_era'])
        except (TypeError,ValueError):pass
    return character_era(run.get('character',0))

def pack_era(pid):
    from content import PACK_BY_ID
    return int((PACK_BY_ID.get(pid) or {}).get('era') or 0)

_card_eras=None
def card_eras(cid):
    """Every era with a pack that holds the card (a reprint belongs to each); cards in no pack: era 0."""
    global _card_eras
    if _card_eras is None:
        from content import PACKS
        _card_eras={}
        for p in PACKS:
            era=int(p.get('era') or 0)
            for c in list(p.get('common') or [])+list(p.get('rare') or []):
                try:_card_eras.setdefault(int(c),set()).add(era)
                except (TypeError,ValueError):pass
    try:return _card_eras.get(int(cid),{0})
    except (TypeError,ValueError):return {0}

def installed_eras():
    """Eras with duelists: the game's own (0) and those of the installed mods (mods/characters.json, which the game
    merges before it loads relics; characters.json "era")."""
    eras={0}
    try:
        import json,mod_hooks
        if mod_hooks.enabled():
            path=mod_hooks.ROOT/'mods/characters.json'
            if path.exists():
                for entry in json.loads(path.read_text(encoding='utf8')):
                    for c in (entry.get('data') or {}).get('add',[]):
                        try:eras.add(int(c.get('era') or 0))
                        except (TypeError,ValueError):pass
    except Exception:pass
    return eras

# A mod relic's era (relics.json "era", read as the game loads relics): the Synchro and Xyz relics of Era Relics are
# offered only in runs where their era is open (Andi, 2026-12-18), so a Duel Monsters run without the gates never sees them.
RELIC_ERAS={}

def era_missing(raw):
    """relics.json "era": a relic for an era no installed mod adds is left out (Era Relics: the 5D's and ZEXAL parts
    appear only with their mods)."""
    try:era=int(raw.get('era')) if isinstance(raw,dict) and raw.get('era') is not None else None
    except (TypeError,ValueError):return False
    if era:RELIC_ERAS[str(raw.get('key',''))]=era
    return era is not None and not (era in installed_eras() or (era==1 and len(installed_eras())>1))

def run_recipe(raw):
    """relics.json "fused_from" of Era Gate is for the game's own mod loader, which has one recipe for every run. The
    Studio sets the recipe per run (era_recipes), and a gate of an era that is not installed is left out here."""
    if isinstance(raw,dict) and raw.get('key') in ERA_LINES and 'fused_from' in raw:
        return {k:v for k,v in raw.items() if k!='fused_from'}
    return raw

def era_parts(line):
    """[(key, era)] of a line's parts that some installed mod adds, oldest era first."""
    from content import ARTIFACTS
    return [(f'{line}_{s}',e) for s,e in sorted(PART_ERAS.items(),key=lambda x:x[1]) if f'{line}_{s}' in ARTIFACTS]

def part_of(key):
    for line in ERA_LINES:
        for s,e in PART_ERAS.items():
            if key==f'{line}_{s}':return line,e
    return None

def era_open(run,era,line):
    """Whether `era` is open in this run (opponents and shop alike since the Era Gate; `line` stays for callers)."""
    j=_journey_era(run)
    if j is not None:return era<=j
    if not _standard(run) or era<=run_era(run):return True
    if _owns(run,'era_gate') or _owns(run,'time_traveler'):return True
    return any(e==era and _owns(run,k) for k,e in era_parts('era_gate'))

def era_recipes(run):
    """The run's recipe for Era Gate: the gates of every installed era after the run's."""
    import relic_fusions
    from content import ARTIFACTS
    era=run_era(run) if isinstance(run,dict) else 0
    changed=False
    for line in ERA_LINES:
        if line not in ARTIFACTS:continue
        pieces=tuple(k for k,e in era_parts(line) if e>era) or _NO_RECIPE
        if relic_fusions.RECIPES.get(line)!=pieces:relic_fusions.RECIPES[line]=pieces;changed=True
        if line not in relic_fusions.ORDER:
            # Before Time Traveler, so a run's last part fuses all the way in one purchase.
            at=relic_fusions.ORDER.index('time_traveler') if 'time_traveler' in relic_fusions.ORDER else len(relic_fusions.ORDER)
            relic_fusions.ORDER.insert(at,line)
    if changed:relic_fusions.KEYS=frozenset(relic_fusions.RECIPES)

def era_opponents(run,ids):
    if not _standard(run):return ids
    out=[i for i in ids if era_open(run,character_era(i),'era_gate')]
    return out or ids

def _draft_ok(run,era):
    return era<=run_era(run) or _owns(run,'time_traveler') if _standard(run) else era_open(run,era,'era_gate')

def era_pack_ok(run,pid):
    """A pack the shop may sell this run (the game's own top-ups too: ensure_shop_packs, restock)."""
    from content import PACK_BY_ID
    p=PACK_BY_ID.get(pid)
    if not p or not isinstance(run,dict):return True
    try:
        from content import CHARACTERS
        if pid==(CHARACTERS[run.get('shop_pack_character',run.get('character',0))] or {}).get('pack'):return True
    except (IndexError,TypeError):pass
    era=pack_era(pid)
    return _draft_ok(run,era) if p.get('draft_only') else era_open(run,era,'era_gate')

def _era_packs(run,exclude,draft=False):
    from content import PACKS
    return [p['id'] for p in PACKS if bool(p.get('draft_only'))==draft and not p.get('shop_chance') and p['id'] not in exclude and era_pack_ok(run,p['id'])]

def era_shop(run,items,rng):
    """mod_shop_items.stock: packs and single cards of locked eras are swapped for open ones; era relics the run may not
    have yet leave the shop."""
    if not _standard(run):return
    from content import PACK_BY_ID,PACKS
    items[:]=[i for i in items if not (i.get('kind')=='artifact' and not i.get('sold') and not relic_allowed(run,i.get('id')))]
    present={i.get('id') for i in items}
    for item in items:
        kind,iid=item.get('kind'),item.get('id')
        if kind=='pack' and iid in PACK_BY_ID and not era_pack_ok(run,iid):
            options=_era_packs(run,present,bool(PACK_BY_ID[iid].get('draft_only')))
            if options:item['id']=rng.choice(options);present.add(item['id'])
        elif kind=='single' and not any(era_open(run,e,'era_gate') for e in card_eras(iid)):
            options=sorted({int(c) for p in PACKS if not p.get('draft_only') and era_open(run,int(p.get('era') or 0),'era_gate')
                            for c in list(p.get('common') or [])+list(p.get('rare') or []) if str(c).isdigit() and int(c) not in present})
            if options:item['id']=rng.choice(options);present.add(item['id'])

def era_routes(run,rng):
    """campaign.routes: the opponents' guaranteed packs of locked eras are swapped too (standard runs; Era Mode swaps
    its own), and so are SHOP BOOST categories of locked eras (standard runs and the Era Journey)."""
    if not (_standard(run) or _journey_era(run) is not None):return
    from content import PACK_BY_ID
    rewards=[r for r in (run.get('route_rewards') or {}).values() if isinstance(r,dict)]
    if _standard(run):
        for reward in rewards:
            if reward.get('pack') in PACK_BY_ID and not era_open(run,pack_era(reward['pack']),'era_gate'):
                options=_era_packs(run,set())
                if options:reward['pack']=rng.choice(options)
    # A SHOP BOOST category belongs to an era (Andi 2026-12-18: "an die era binden ... an ihrer era oder geringer"):
    # one of a later era than the run has open (Andi 2026-12-16: "Cloudian" in a Yami Yugi run; 2026-12-18: "Elemental
    # HERO cards" in the Era Journey's first era) becomes another category of the run's open eras.
    used={r.get('key') for r in rewards}
    for reward in rewards:
        if reward.get('key') and not category_open(run,reward['key']):
            import shop_rewards
            keys=[k for k in shop_rewards.reward_keys() if k not in used]
            rng.shuffle(keys)
            new=next((k for k in keys if category_open(run,k)),None)
            if new:
                used.add(new)
                reward['key']=new
                reward['label']=shop_rewards.LABELS.get(new,new+' monsters')

_CATEGORY_ERAS={}

def category_era(key):
    """A shop category's era: the era most of its cards first came out in (ties: the older one). Mods' categories
    (GX "Elemental HERO cards") belong to their era even if a card or two of them was printed earlier; the game's own
    belong to Duel Monsters."""
    if key in _CATEGORY_ERAS:return _CATEGORY_ERAS[key]
    import shop_rewards
    from collections import Counter
    try:cards=shop_rewards.category_cards(key)
    except Exception:cards=[]
    firsts=Counter(min(card_eras(c)) for c in cards)
    era=min(firsts,key=lambda e:(-firsts[e],e)) if firsts else 0
    _CATEGORY_ERAS[key]=era
    return era

def category_open(run,key):
    """Whether a shop category's era is open in this run (its own era or an earlier one)."""
    return era_open(run,category_era(key),'era_gate')

def relic_allowed(run,key):
    """Era relics: parts in standard runs only, for a later era, in order; the fused ones only by fusing."""
    part=part_of(key)
    if key not in ERA_RELICS and not part:
        era=RELIC_ERAS.get(key)
        return not era or not isinstance(run,dict) or era_open(run,era,'era_gate')
    if not isinstance(run,dict):return False
    if key in ERA_RELICS or not _standard(run):return False
    line,era=part
    if era<=run_era(run) or _owns(run,key) or _owns(run,line) or _owns(run,'time_traveler'):return False
    return all(_owns(run,k) for k,e in era_parts(line) if run_era(run)<e<era)

def one_print_each(cards,count):
    """The first `count` cards of a sorted stock with one print per card name (alternate artworks: campaign.print_identity)."""
    import campaign as g
    out,seen=[],set()
    for c in cards:
        key=g.print_identity(c['id'])
        if key in seen:continue
        seen.add(key);out.append(c)
        if len(out)>=count:break
    return out

# ---- Era Journey from the installed mods (Andi, 2026-12-16: "so können modder eigene eras einfügen") ----------------
# Era Mode's timeline is rebuilt whenever the game reads the mods' timelines: 9 duels for every era from Duel Monsters
# (0) up to the last era an installed mod has duelists of, without a gap. A mod names a new era with "era_name" on any
# of its duelists of that era; the four eras of the anime have their names already.
ERA_NAMES=['Duel Monsters','GX',"5D's",'ZEXAL','ARC-V','VRAINS','SEVENS','GO RUSH!!']
ERA_TIERS={0:[0,1,1,2,2,2,3,3,3],1:[1,1,2,2,2,3,3,3,3],2:[2,2,2,3,3,3,3,3,3]}
ERA_MODE_ID='era_mode_by_sairox'

def mod_characters():
    """Every duelist the installed mods add, as written in their characters.json (mods/characters.json)."""
    out=[]
    try:
        import json,mod_hooks
        if mod_hooks.enabled():
            path=mod_hooks.ROOT/'mods/characters.json'
            if path.exists():
                for entry in json.loads(path.read_text(encoding='utf8')):
                    out+=[c for c in (entry.get('data') or {}).get('add',[]) if isinstance(c,dict)]
    except Exception:pass
    return out

def _era_of(c):
    try:return max(0,int(c.get('era') or 0))
    except (TypeError,ValueError):return 0

def journey_last_era(chars=None):
    """The last era of the Era Journey: eras 1, 2, ... as long as a mod has opponents of each."""
    have={_era_of(c) for c in (mod_characters() if chars is None else chars) if c.get('opponent')}
    last=0
    while last+1 in have:last+=1
    return last

def era_name(era,chars=None):
    for c in (mod_characters() if chars is None else chars):
        if _era_of(c)==era and isinstance(c.get('era_name'),str) and c['era_name'].strip():return c['era_name'].strip()[:40]
    return ERA_NAMES[era] if 0<=era<len(ERA_NAMES) else f'Era {era+1}'

def era_journey_raw(chars=None):
    """The Era Journey's timeline.json entry for the installed mods."""
    chars=mod_characters() if chars is None else chars
    last=journey_last_era(chars)
    names=[era_name(e,chars) for e in range(last+1)]
    keys={}
    for c in chars:
        if c.get('opponent') and c.get('key'):keys.setdefault(_era_of(c),[]).append(str(c['key']))
    stops=[{'type':'packs','code':'era-start'}]
    for era in range(last+1):
        if era:stops.append({'type':'event','code':'era-change','do':[{'text':f'A new era begins: {names[era]}','seconds':3}]})
        later=[k for e,ks in keys.items() if e>era for k in ks]
        for n,tier in enumerate(ERA_TIERS.get(era,[3]*9)):
            duel={'type':'duel','tier':tier,'name':f'{names[era]} {n+1}/9'}
            if n%3==2:duel['boss']=True
            if later:duel['remove']=later
            stops.append(duel)
    return {'id':'era-journey','name':'Era Journey','description':f'{9*(last+1)} duels through {", ".join(names)}.',
            'endless':False,'stops':stops}

def era_journey(data):
    """run_timeline.data(): Era Mode's timeline follows the installed era mods."""
    try:
        import run_timeline
        for src,t in list(data['timelines'].items()):
            if t.get('mod_id')!=ERA_MODE_ID or t.get('id')!='era-journey':continue
            new=run_timeline.check(era_journey_raw(),t.get('mod') or ERA_MODE_ID)
            new.update(src=src,mod_id=t.get('mod_id'))
            for k in ('unlocks',):
                if k in t:new[k]=t[k]
            data['timelines'][src]=new
    except Exception as error:
        try:
            import run_timeline
            run_timeline._problem(f'Era Mode: the Era Journey could not follow the installed eras ({error}); it plays as built.')
        except Exception:pass
    return data


def unlock_metric(metric):
    """An unlock rule's metric as the game reads it: "won_as:<n>" always ends in a number. A mod duelist named by key
    becomes its number in this start; an unknown key or a broken value becomes -1, which no run is won with."""
    metric = str(metric or '')
    if not metric.startswith('won_as:'):
        return metric
    ref = metric[7:]
    if ref.lstrip('-').isdigit():
        return metric
    try:
        import mod_hooks
        cid = mod_hooks.CHARACTER_KEYS.get(ref)
    except Exception:
        cid = None
    return 'won_as:%d' % (cid if isinstance(cid, int) else -1)


# Decks per era (Andi 2026-12-17: "Zane in Zexal ein Cyber Drachen Infinity Deck", Brron and Camula stay relevant): a mod
# gives an older duelist new decks from an era on, in its characters.json (the Mod Maker's "Decks per era"):
#   "era_decks": {"<duelist>": {"era": 3, "deck_alternatives": [[tier 1 decks], [tier 2 decks], [tier 3 decks]]}}
#   (or "decks": [tier 1, tier 2, tier 3], one deck each). <duelist> is a mod duelist's fixed key, a game duelist's
#   number (Yami Yugi: "0") or a duelist's name.
# The duelist plays the decks of the latest such era that is open in the run (Era Journey: the current era; a standard
# run: its duelist's era and every era a gate opened), else their own decks.
_ERA_DECKS=None
def era_decks():
    """{character index: [(era, tier groups)], latest era first} from the installed mods."""
    global _ERA_DECKS
    if _ERA_DECKS is not None:return _ERA_DECKS
    out={}
    try:
        import json,mod_hooks
        from content import CHARACTERS
        if mod_hooks.enabled() and (mod_hooks.ROOT/'mods/characters.json').exists():
            # Game 0.2.67: the data folder is game_path.DATA (assets/data, data/ in the app).
            import game_path
            decks=game_path.DATA/'decks'
            index=json.loads((decks/'index.json').read_text(encoding='utf8'))
            exists=lambda d:(decks/(index.get(d,d)+'.ydk')).exists()
            by_key={c.get('mod_key'):i for i,c in enumerate(CHARACTERS) if c.get('mod_key')}
            by_name={}
            for i,c in enumerate(CHARACTERS):by_name.setdefault(c.get('name'),i)
            for entry in json.loads((mod_hooks.ROOT/'mods/characters.json').read_text(encoding='utf8')):
                rows=(entry.get('data') or {}).get('era_decks') or {}
                for who,raw in (rows.items() if isinstance(rows,dict) else []):
                    try:
                        who=str(who)
                        cid=int(who) if who.isdigit() and int(who)<len(CHARACTERS) else by_key.get(who,by_name.get(who))
                        era=int(raw.get('era'))
                        groups=tier_groups(raw)
                    except (AttributeError,TypeError,ValueError):continue
                    if cid is None or not all(exists(d) for g in groups for d in g):continue
                    out.setdefault(cid,[]).append((era,groups))
    except Exception:out={}
    for rows in out.values():rows.sort(key=lambda x:-x[0])
    _ERA_DECKS=out
    return out

def deck_era(run):
    """The latest era open in the run, for era decks."""
    j=_journey_era(run)
    if j is not None:return j
    if not isinstance(run,dict):return 0
    return max([e for e in installed_eras() if era_open(run,e,'era_gate')] or [0])

def era_tier_decks(row,run):
    """The decks of the row's tier from the duelist's latest open era deck set, or None."""
    if not isinstance(run,dict):return None
    try:rows=era_decks().get(int(row.get('character')))
    except (TypeError,ValueError):return None
    if not rows:return None
    era=deck_era(run)
    for e,groups in rows:
        if e<=era:
            try:return groups[int(row.get('tier'))-1]
            except (IndexError,TypeError,ValueError):return None
    return None

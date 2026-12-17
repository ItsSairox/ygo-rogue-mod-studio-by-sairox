"""Studio 0.7: the admin panel's run manipulators in a Tag run (Andi, 2026-12-16).

The admin panel sends them through the Studio's own rooms server to both seats of a Tag room; the host's engine queues
them here (TagCampaign.admin) and the run applies each one once, at its moment:

next-boss    the next boss duel is against this character
next-pack    the next booster bought contains a card of this rarity and/or with this foil (its last card)
shop-relic   the next shop offers this relic to buy
shop-pack    the next shop offers this booster to buy; with "last" its last card (the Divine Rare slot) is exactly this
             card in this foil, even if the pack can't normally hold it. Without "last" the last card is drawn normally.
shop-card    the next shop offers this card to buy
reward-card  the next duel victory adds this card (to one seat's pool, or both)
gift-pack    after the current match, one seat opens this booster for free (Andi 2026-12-17): each slot may be a chosen
             card (any card of the pool) and/or a chosen foil; an empty slot is drawn normally from the booster

Nothing is gifted for free except the reward card: shop items still cost their normal price.
Pending actions live in the team's shared run data ('studio_admin'), so they survive a save and reach both devices.
"""
import re

KINDS=('next-boss','next-pack','shop-relic','shop-pack','shop-card','reward-card','gift-pack')
GIFT_SLOTS_MAX=15
KEY=re.compile(r'^[a-z0-9_-]{1,64}$')
RARITY_NAMES={'common':'Common','rare':'Rare','super':'Super Rare','super_rare':'Super Rare','super-rare':'Super Rare','ultra':'Ultra Rare','ultra_rare':'Ultra Rare','ultra-rare':'Ultra Rare'}


def _finishes():
    from studio_rules import FINISHES
    return FINISHES


def _card(code):
    import campaign
    if type(code) is not int or code not in campaign.BY_ID:raise ValueError('Unknown card.')
    return code


def admin_boss_ready(cid):
    """An admin-only boss (Core Mod: Sairox, "admin_boss") needs every card of his Deck in the card pool. Sairox plays
    Synchros and an Xyz: without the 5D's and Zexal cards the game would cut his Deck apart, so he is refused."""
    import content, campaign
    rows=content.FIXED_OPPONENTS.get(str(cid)) or []
    if not rows:raise ValueError('This boss has no Deck.')
    try:record=content.opponent_record(7,cid)
    except Exception as error:raise ValueError(f'This boss has no Deck ({error}).')
    missing=[c for c in list(record.get('main') or [])+list(record.get('extra') or []) if c not in campaign.BY_ID]
    if missing:raise ValueError(f"{content.CHARACTERS[cid]['name']} needs cards the installed mods don't have yet (from the Zexal expansion on): {len(set(missing))} missing.")


def regular(choices):
    """Admin-only bosses never come in a normal run: they leave every list of opponents to pick from (they stay
    eligible, so a boss an admin set is still accepted)."""
    import content
    return [i for i in choices if not (0<=i<len(content.CHARACTERS) and content.CHARACTERS[i].get('admin_boss'))]


def pending(run_or_shared):
    value=run_or_shared.get('studio_admin')
    return value if isinstance(value,dict) else {}


def queue(tag,action):
    """TagCampaign.admin on the host: check one action and keep it for its moment (nothing is kept when it is refused)."""
    kind=action.get('kind');store=dict(pending(tag.shared))
    store.update(_checked(kind,action,store))
    tag.shared['studio_admin']=store


def _checked(kind,action,store):
    import content
    store={k:list(v) if isinstance(v,list) else v for k,v in store.items()}
    if kind=='next-boss':
        boss=action.get('boss')
        if isinstance(boss,str):  # a mod duelist's key (its number depends on the installed mods)
            import mod_hooks
            boss=getattr(mod_hooks,'CHARACTER_KEYS',{}).get(boss)
        if type(boss) is not int or not 0<=boss<len(content.CHARACTERS):raise ValueError('Unknown boss.')
        c=content.CHARACTERS[boss]
        if c.get('admin_boss'):admin_boss_ready(boss)
        elif not c.get('boss_allowed',True):raise ValueError('Unknown boss.')
        store['next-boss']=boss
    elif kind=='next-pack':
        rarity,foil=action.get('rarity'),action.get('foil')
        if rarity is not None and rarity not in RARITY_NAMES:raise ValueError('Unknown rarity.')
        if foil is not None and foil not in _finishes():raise ValueError('Unknown foil.')
        if rarity is None and foil is None:raise ValueError('Choose a rarity or a foil.')
        store['next-pack']={k:v for k,v in (('rarity',rarity),('foil',foil)) if v is not None}
    elif kind=='shop-relic':
        key=action.get('key')
        if key not in content.ARTIFACTS:raise ValueError('Unknown relic.')
        store.setdefault('shop',[]).append({'kind':'artifact','id':key})
    elif kind=='shop-pack':
        pack=action.get('pack')
        if not isinstance(pack,str) or pack not in content.PACK_BY_ID:raise ValueError('Unknown booster.')
        item={'kind':'pack','id':pack}
        last=action.get('last')
        if last is not None:
            if not isinstance(last,dict):raise ValueError('Unknown last card.')
            foil=last.get('foil') or 'divine'
            if foil not in _finishes():raise ValueError('Unknown foil.')
            item['studio_last']={'code':_card(last.get('code')),'foil':foil}
        store.setdefault('shop',[]).append(item)
    elif kind=='shop-card':
        store.setdefault('shop',[]).append({'kind':'single','id':_card(action.get('code'))})
    elif kind=='reward-card':
        side=action.get('side')
        if side not in (0,1,None):raise ValueError('Seat must be 0 or 1.')
        store.setdefault('reward',[]).append({'code':_card(action.get('code')),'side':side})
    elif kind=='gift-pack':
        pack,side,slots=action.get('pack'),action.get('side'),action.get('slots')
        if not isinstance(pack,str) or pack not in content.PACK_BY_ID:raise ValueError('Unknown booster.')
        if side not in (0,1):raise ValueError('Seat must be 0 or 1.')
        if not isinstance(slots,list) or len(slots)>GIFT_SLOTS_MAX:raise ValueError('Unknown slots.')
        clean=[]
        for slot in slots:
            if slot is None:clean.append(None);continue
            if not isinstance(slot,dict):raise ValueError('Unknown slot.')
            code,foil=slot.get('code'),slot.get('foil')
            if code is not None:_card(code)
            if foil is not None and foil not in _finishes():raise ValueError('Unknown foil.')
            clean.append(None if code is None and foil is None else {'code':code,'foil':foil})
        store.setdefault('gift',[]).append({'pack':pack,'side':side,'slots':clean})
    else:raise ValueError('Unknown room tool action.')
    for key in ('shop','reward','gift'):
        if key in store:store[key]=store[key][-12:]
    return store


def boss(tag,run,excluded):
    """TagCampaign.routes, a boss round, seat 0: this round's boss is the chosen one, with the curses the drawn boss had."""
    store=pending(tag.shared);chosen=store.pop('next-boss',None)
    if chosen is None:return
    if chosen in excluded or chosen==run.get('character'):return  # beaten already or a duelist of this team: dropped
    old=run['routes'][0] if run.get('routes') else None
    curses=run.setdefault('route_curses',{})
    moved=curses.pop(str(old),None) if old is not None else None
    run['routes']=[chosen]
    if moved is not None:curses[str(chosen)]=moved


def _price(run,item):
    import content, campaign, mod_shop, approved_relics as ar
    if item['kind']=='single':
        card=campaign.BY_ID[item['id']];value=15+(10 if (card.get('level') or 0)>=5 else 0)
    elif item['kind']=='pack':value=mod_shop.pack_price(content.PACK_BY_ID.get(item['id']))
    else:value=content.ARTIFACTS[item['id']][1]
    return max(1,ar.price(run,item['kind'],max(1,int(value))))


def after_duel(tag,host,winner):
    """TagCampaign.finish, after the team's shop came from the host: queued shop items join this shop (for sale, at
    their price) and a queued reward card joins the winners' pools."""
    store=pending(tag.shared)
    if not store:return
    if host.get('stage')=='shop' and isinstance(tag.shared.get('shop'),list) and store.get('shop'):
        for raw in store.pop('shop'):
            item=dict(raw,sold=False)
            try:item['price']=_price(host,item)
            except Exception:continue
            if item['kind']=='pack':item['opponent_pack']=False
            tag.shared['shop'].append(item)
    if winner==0 and store.get('reward'):
        for gift in store.pop('reward'):
            seats=(0,1) if gift.get('side') is None else (gift['side'],)
            for seat in seats:
                run=tag.players[seat];run.setdefault('pool',[]).append(gift['code'])
                run['studio_gift']=list(run.get('studio_gift') or [])[-8:]+[gift['code']]
    for gift in store.pop('gift',None) or []:
        try:give_pack(tag.players[gift['side']],gift)
        except Exception as error:print('Studio gift pack:',error)
    for key in [k for k,v in store.items() if v in ([],{},None)]:store.pop(key)


def give_pack(run,gift,rng=None):
    """A gift booster for one seat: drawn normally, then the admin's slots replace cards and/or foils. The seat's client
    opens it like a free Random Pack (run['free_packs'], tag-ui), and the cards and foils are in the pool already."""
    import random, campaign, content, studio_foils
    from card_rarity import ULTRA
    pack=content.PACK_BY_ID[gift['pack']]
    cards=list(campaign.open_pack(gift['pack'],rng or random))
    slots=gift.get('slots') or []
    while len(cards)<len(slots):cards.append(slots[len(cards)]['code'] if slots[len(cards)] and slots[len(cards)].get('code') else cards[-1] if cards else None)
    for i,slot in enumerate(slots):
        if slot and slot.get('code') is not None:cards[i]=slot['code']
    cards=[c for c in cards if c is not None]
    pool=run.setdefault('pool',[]);start=len(pool)
    studio_foils.record_pack(run,start,pack,cards,ULTRA)
    for i,slot in enumerate(slots):
        if slot and slot.get('foil') and i<len(cards):studio_foils.set_finish(run,start+i,slot['foil'])
    pool.extend(cards)
    run['free_packs']=list(run.get('free_packs') or [])+[{'id':gift['pack'],'cards':cards,'studio_gift':True}]
    run['studio_gift']=list(run.get('studio_gift') or [])[-8:]+cards


def pack_cards(run,item,cards):
    """campaign.buy, right after a booster was opened: the admin's last card, or the queued rarity/foil. Remembers the
    last slot's foil for bought() (the foil patch records the pack's finishes in between)."""
    if not isinstance(cards,list) or not cards:return cards
    last=item.get('studio_last') if isinstance(item,dict) else None
    store=pending(run);wish=store.pop('next-pack',None) if 'next-pack' in store else None
    foil=None
    if isinstance(last,dict):
        import campaign
        if last.get('code') in campaign.BY_ID:
            cards=cards[:-1]+[last['code']];foil=last.get('foil') or 'divine'
    if isinstance(wish,dict):
        rarity=RARITY_NAMES.get(wish.get('rarity'))
        if rarity and not isinstance(last,dict):
            import content
            from studio_rules import card_rarity
            p=content.PACK_BY_ID.get(item.get('id'))
            if p:
                pool=[cid for cid in dict.fromkeys(p.get('common',[])+p.get('rare',[])) if card_rarity(p,cid)==rarity]
                if pool:
                    import random
                    cards=cards[:-1]+[random.choice(pool)]
        if wish.get('foil'):foil=wish['foil']
    if foil:run['_studio_last_foil']=[len(cards)-1,foil]
    return cards


def bought(run,item,start,obtained):
    """campaign.buy, after the pack's finishes were recorded: the forced foil of the last card."""
    mark=run.pop('_studio_last_foil',None)
    if not mark:return
    slot,foil=mark
    import studio_foils
    if 0<=slot<len(obtained):studio_foils.set_finish(run,start+slot,foil)

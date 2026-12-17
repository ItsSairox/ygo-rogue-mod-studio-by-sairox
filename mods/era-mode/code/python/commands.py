"""Era Journey: the duelist choice at the start of each new era (code/main.js asks, this answers).

  offer  -> {"era", "era_name", "host": duelist, "options": [duelist, ...], "stay_packs": [pack, ...]}
            3 random duelists of the next era; each brings one of the era's colour packs (duelist "color_pack")
  hosts  -> {"vagabund": index, "hosts": [duelist + "unlocked"]}: the Duel Monsters duelists the Vagabund can start with
  choose {"pick": <id> | "keep"} -> {"era", "host", "cards": [ids], "pack": id, "packs": [pack, ...]}

Colour packs (Andi, 2026-12-17): an era's Monster, Spell and Trap boosters, such as GX's Slifer Red, Ra Yellow and
Obelisk Blue Duel Academy Boosters. A pack is one by packs.json "era_color": "monster" | "spell" | "trap", or by an id
ending in "_color_m", "_color_s" or "_color_t". Following a duelist adds the colour pack it brings; staying gives one
character pack, every colour pack of the new era and the
duelist's signature cards again (Andi, 2026-12-17). An era without colour packs keeps the old rule (staying: two
character packs).

A duelist is {"id", "name", "sprite", "pack"}. The run is the game's current run; the game saves it with the next
command, which code/main.js sends right after (it also redraws the screen)."""
import random
import sys

ERA_NAMES = ['Duel Monsters', 'GX', "5D's", 'ZEXAL']


def _era_name(era):
    """The era's name: the Studio's (a mod may name its own era), else the anime's."""
    try:
        import studio_rules
        return studio_rules.era_name(era)
    except (ImportError, AttributeError):
        return ERA_NAMES[era] if 0 <= era < len(ERA_NAMES) else f'Era {era + 1}'


def _last_era():
    try:
        import studio_rules
        return studio_rules.journey_last_era()
    except (ImportError, AttributeError):
        return len(ERA_NAMES) - 1


PACKS_FOR_STAYING = 2
# The order the three duelists get the colour packs in (Andi's list: Spell, Trap, Monster).
COLORS = ('spell', 'trap', 'monster')
COLOR_SUFFIX = {'_color_m': 'monster', '_color_s': 'spell', '_color_t': 'trap'}
SPECIAL = ('copycat', 'engine_deck', 'randomized', 'one_character_packs', 'random_packs')


def _run():
    backend = sys.modules.get('mobile_backend')
    run = getattr(backend, 'run', None)
    if not run or not isinstance(run.get('era_mode'), dict) or run['era_mode'].get('invalid'):
        raise ValueError('No Era Journey is in progress.')
    return run


def _duelist(i):
    import content
    import campaign as g
    c = content.CHARACTERS[i]
    return dict(id=i, name=c.get('name', ''), sprite=c.get('sprite', ''), pack=c.get('pack', ''),
                starting_cards=len(_starting_cards(c, g)))


def _starting_cards(c, g):
    """A duelist's starting cards: its signature cards and starter core."""
    return [g.BY_NAME[n]['id'] for n in list(c.get('cards') or []) + list(c.get('starter_core') or []) if n in g.BY_NAME]


def _pack_color(p):
    color = str(p.get('era_color') or '').lower()
    if color in COLORS:
        return color
    return next((c for suffix, c in COLOR_SUFFIX.items() if str(p.get('id', '')).endswith(suffix)), None)


def color_packs(era):
    """{colour: pack id} of the era's colour packs."""
    import content
    out = {}
    for p in {id(p): p for p in content.PACK_BY_ID.values()}.values():
        color = _pack_color(p)
        if color and int(p.get('era') or 0) == era and color not in out:
            out[color] = p['id']
    return out


def _pack(pid):
    import content
    p = content.PACK_BY_ID.get(pid) or {}
    return dict(id=pid, name=p.get('name', pid), color=_pack_color(p))


def _option_colors(state, era):
    """{duelist: colour pack id}: the offered duelists in order get the era's Spell, Trap and Monster packs."""
    packs = color_packs(era)
    colors = [c for c in COLORS if c in packs]
    return {i: packs[c] for i, c in zip(state.get('offer') or [], colors)}


def _stay_packs(host, era):
    """What staying gives: one character pack and every colour pack of the era, or two character packs without any."""
    import content
    own = [host.get('pack')] if host.get('pack') in content.PACK_BY_ID else []
    colors = list(color_packs(era).values())
    if colors:
        return own + colors
    return own * PACKS_FOR_STAYING


def _signature_cards(c, g):
    """A duelist's signature cards (content.py: character-signatures.json)."""
    return [g.BY_NAME[n]['id'] for n in list(c.get('cards') or []) if n in g.BY_NAME]


def _candidates(era, exclude):
    import content
    return [i for i in content.PLAYABLE_IDS
            if int(content.CHARACTERS[i].get('era') or 0) == era and i not in exclude
            and not any(content.CHARACTERS[i].get(k) for k in SPECIAL)]


def _next_era(run):
    """The era the coming duels belong to: one more for every 9 duels played."""
    return min(_last_era(), int(run.get('round', 0)) // 9)


def offer(run):
    state = run['era_mode']
    era = _next_era(run)
    if era <= state['era']:
        raise ValueError('The next era has not begun yet.')
    if state.get('offer_era') != era:
        pool = _candidates(era, {state['host']})
        state['offer'] = random.sample(pool, min(3, len(pool)))
        state['offer_era'] = era
        import campaign as g
        g.save(run)
    import content
    import campaign as g
    colors = _option_colors(state, era)
    options = []
    for i in state['offer']:
        d = _duelist(i)
        if i in colors:
            d['color_pack'] = _pack(colors[i])
        options.append(d)
    host = _duelist(state['host'])
    host['signature_cards'] = len(_signature_cards(content.CHARACTERS[state['host']], g))
    return dict(era=era, era_name=_era_name(era), host=host, options=options,
                stay_packs=[_pack(p) for p in _stay_packs(content.CHARACTERS[state['host']], era)])


def choose(run, value):
    import campaign as g
    import content
    state = run['era_mode']
    era = _next_era(run)
    if era <= state['era'] or state.get('offer_era') != era:
        raise ValueError('There is no duelist choice now.')
    pick = (value or {}).get('pick')
    cards = []
    if pick != 'keep':
        if pick not in state['offer']:
            raise ValueError('This duelist is not on offer.')
        c = content.CHARACTERS[pick]
        # The new duelist's starting cards (its signature cards and starter core), then one of its character packs
        # and the colour pack it brings.
        cards = _starting_cards(c, g)
        packs = ([c['pack']] if c.get('pack') in content.PACK_BY_ID else []) + \
            [p for p in [_option_colors(state, era).get(pick)] if p]
        state['host'] = pick
        run['shop_pack_character'] = pick
        run['defeated_opponents'] = list(dict.fromkeys(list(run.get('defeated_opponents') or []) + [pick]))
    else:
        # Staying (Andi, 2026-12-17): the duelist's signature cards again, one character pack and the era's colour packs.
        cards = _signature_cards(content.CHARACTERS[state['host']], g)
        packs = _stay_packs(content.CHARACTERS[state['host']], era)
    host = content.CHARACTERS[state['host']]
    pack = host.get('pack', '')
    for pid in packs:
        cards += g.open_pack(pid, random)
    run['pool'] = list(run.get('pool') or []) + cards
    state['changes'] = list(state.get('changes') or []) + [dict(era=era, pick='keep' if pick == 'keep' else state['host'])]
    state['era'] = era
    state.pop('offer', None)
    state.pop('offer_era', None)
    g.save(run)
    return dict(era=era, era_name=_era_name(era), host=_duelist(state['host']), cards=cards, pack=pack,
                packs=[_pack(p) for p in packs])


def hosts():
    """The duelists the Vagabund can follow at the start (Andi, 2026-12-15: every Duel Monsters duelist but the special
    ones): {"vagabund": index, "hosts": [duelist + "unlocked"]}. Locked ones are listed too, so the window can show them."""
    import content
    import mod_hooks
    import storage
    unlocked = set(storage.profile().get('unlocked') or [])
    out = []
    for i in content.PLAYABLE_IDS:
        c = content.CHARACTERS[i]
        if int(c.get('era') or 0) != 0 or c.get('mod_key') == 'era_vagabund' or any(c.get(k) for k in SPECIAL):
            continue
        out.append(dict(_duelist(i), unlocked=i in unlocked))
    return dict(vagabund=mod_hooks.CHARACTER_KEYS.get('era_vagabund'), hosts=out)


def dispatch(name, value, save):
    if name == 'hosts':
        return hosts()
    run = _run()
    if name == 'offer':
        return offer(run)
    if name == 'choose':
        return choose(run, value)
    if name == 'state':
        state = run['era_mode']
        import content
        return dict(era=state['era'], era_name=_era_name(state['era']), host=_duelist(state['host']),
                    routes=[dict(_duelist(i), era=int(content.CHARACTERS[i].get('era') or 0)) for i in run.get('routes') or []])
    raise ValueError(f'Unknown Era Mode command {name}')

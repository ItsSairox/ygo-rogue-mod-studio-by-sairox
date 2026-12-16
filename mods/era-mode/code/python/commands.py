"""Era Journey: the duelist choice at the start of each new era (code/main.js asks, this answers).

  offer  -> {"era", "era_name", "host": duelist, "options": [duelist, ...]}   3 random duelists of the next era
  choose {"pick": <id> | "keep"} -> {"era", "host", "cards": [ids], "pack": id}

A duelist is {"id", "name", "sprite", "pack"}. The run is the game's current run; the game saves it with the next
command, which code/main.js sends right after (it also redraws the screen)."""
import random
import sys

ERA_NAMES = ['Duel Monsters', 'GX', "5D's", 'ZEXAL']
SPECIAL = ('copycat', 'engine_deck', 'randomized', 'one_character_packs', 'random_packs')


def _run():
    backend = sys.modules.get('mobile_backend')
    run = getattr(backend, 'run', None)
    if not run or not isinstance(run.get('era_mode'), dict) or run['era_mode'].get('invalid'):
        raise ValueError('No Era Journey is in progress.')
    return run


def _duelist(i):
    import content
    c = content.CHARACTERS[i]
    return dict(id=i, name=c.get('name', ''), sprite=c.get('sprite', ''), pack=c.get('pack', ''))


def _candidates(era, exclude):
    import content
    return [i for i in content.PLAYABLE_IDS
            if int(content.CHARACTERS[i].get('era') or 0) == era and i not in exclude
            and not any(content.CHARACTERS[i].get(k) for k in SPECIAL)]


def _next_era(run):
    """The era the coming duels belong to: one more for every 9 duels played."""
    return min(3, int(run.get('round', 0)) // 9)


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
    return dict(era=era, era_name=ERA_NAMES[era], host=_duelist(state['host']),
                options=[_duelist(i) for i in state['offer']])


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
        # The new duelist's starting cards (its signature cards and starter core), then one of its character packs.
        cards = [g.BY_NAME[n]['id'] for n in list(c.get('cards') or []) + list(c.get('starter_core') or []) if n in g.BY_NAME]
        state['host'] = pick
        run['shop_pack_character'] = pick
        run['defeated_opponents'] = list(dict.fromkeys(list(run.get('defeated_opponents') or []) + [pick]))
    host = content.CHARACTERS[state['host']]
    pack = host.get('pack', '')
    if pack in content.PACK_BY_ID:
        cards += g.open_pack(pack, random)
    run['pool'] = list(run.get('pool') or []) + cards
    state['changes'] = list(state.get('changes') or []) + [dict(era=era, pick='keep' if pick == 'keep' else state['host'])]
    state['era'] = era
    state.pop('offer', None)
    state.pop('offer_era', None)
    g.save(run)
    return dict(era=era, era_name=ERA_NAMES[era], host=_duelist(state['host']), cards=cards, pack=pack)


def dispatch(name, value, save):
    run = _run()
    if name == 'offer':
        return offer(run)
    if name == 'choose':
        return choose(run, value)
    if name == 'state':
        state = run['era_mode']
        import content
        return dict(era=state['era'], era_name=ERA_NAMES[state['era']], host=_duelist(state['host']),
                    routes=[dict(_duelist(i), era=int(content.CHARACTERS[i].get('era') or 0)) for i in run.get('routes') or []])
    raise ValueError(f'Unknown Era Mode command {name}')

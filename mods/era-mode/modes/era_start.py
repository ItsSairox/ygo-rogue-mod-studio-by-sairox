"""Era Journey, run start: the Vagabund takes over the duelist the player picked (its packs, cards and character pack)
and gets 1 of 3 random relics instead of that duelist's starting relic. Started with the Vagabund himself (his Daily Run
or Random Run as an Era Journey), the start is rolled instead (rules/vagabund_start.py)."""
SPECIAL = ('copycat', 'engine_deck', 'randomized', 'one_character_packs', 'random_packs')


def apply(run, info):
    import content
    import mod_hooks
    host = run['character']
    c = content.CHARACTERS[host]
    vagabund = mod_hooks.CHARACTER_KEYS.get('era_vagabund')
    era = int(c.get('era') or 0)
    if vagabund is not None and host == vagabund:
        # The Vagabund's Daily Run (loadout 1) and Random Run (loadout 3) as an Era Journey (Andi, 2026-12-17: a switch
        # between Era and normal): no duelist to follow; rules/vagabund_start.py rolls the start from the Duel Monsters
        # era, and every new era rolls again (code/python/vagabund.py).
        variant = int(run.get('variant') or 0)
        if variant in (0, 3):
            run['era_mode'] = dict(era=0, host=host, start_host=host, changes=[], rolled='daily' if variant == 0 else 'random')
        else:
            # The Era Journey loadout starts from a Duel Monsters duelist (code/main.js asks for one first).
            run['era_mode'] = dict(era=0, host=host, start_host=host, changes=[], invalid=c.get('name', ''))
        return
    state = dict(era=0, host=host, start_host=host, changes=[])
    if era != 0 or any(c.get(k) for k in SPECIAL) or vagabund is None:
        # Shown by code/main.js at the first stop; the run cannot go on as an Era Journey.
        state['invalid'] = c.get('name', '')
        run['era_mode'] = state
        return
    run['era_mode'] = state
    run['shop_pack_character'] = host
    run['character'] = vagabund
    # The Vagabund's Era Journey loadout (loadout 2: variant 2, after the game's alternate slot).
    run['variant'] = 2
    run['variant_name'] = 'Era Journey'
    # The duelist the Vagabund follows never comes as an opponent.
    run['defeated_opponents'] = list(dict.fromkeys(list(run.get('defeated_opponents') or []) + [host]))
    # 1 of 3 random relics (the game's Relic Picker) instead of the duelist's starting relic.
    start = run.get('starting_relic')
    if start and start != 'none' and start in run.get('artifacts', []):
        run['artifacts'].remove(start)
        if start == 'ankh':
            run['lp'] = max(1, int(run.get('lp') or 0) - 2000)
    run['starting_relic'] = 'none'
    if 'relic_picker' not in run['artifacts']:
        run['artifacts'].append('relic_picker')

"""Era Journey, run start: the Vagabund takes over the duelist the player picked (its packs, cards and character pack)
and gets 1 of 3 random relics instead of that duelist's starting relic."""
SPECIAL = ('copycat', 'engine_deck', 'randomized', 'one_character_packs', 'random_packs')


def apply(run, info):
    import content
    import mod_hooks
    host = run['character']
    c = content.CHARACTERS[host]
    vagabund = mod_hooks.CHARACTER_KEYS.get('era_vagabund')
    era = int(c.get('era') or 0)
    state = dict(era=0, host=host, start_host=host, changes=[])
    if era != 0 or any(c.get(k) for k in SPECIAL) or vagabund is None:
        # Shown by code/main.js at the first stop; the run cannot go on as an Era Journey.
        state['invalid'] = c.get('name', '')
        run['era_mode'] = state
        return
    run['era_mode'] = state
    run['shop_pack_character'] = host
    run['character'] = vagabund
    run['variant'] = 0
    run['variant_name'] = 'Wanderer'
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

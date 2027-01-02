"""The Vagabund's rolled loadouts (Andi, 2026-12-17): Daily Run (loadout 1) and Random Run (loadout 3).

Both roll the start: 1 random relic (never a fused one: "sonst zu OP"), 3 signature cards from the whole card pool and
4 starting boosters, each rolled on its own. They have no character pack: the shop's character pack slot is a random
pack like the others. Each can be a normal run or an Era Journey (the switch in the New run window, code/main.js):
  - normal Daily: from the era of the duelist played (the Vagabund: Duel Monsters), like any run of that duelist;
  - normal Random: from the whole game; the run counts as the newest era (run['studio_era']), so every era is open
    in the shop and the opponents and no Era Gate is offered;
  - Era Journey: the start comes from the Duel Monsters era only; a new era brings no bonus and no duelist to follow
    (the Vagabund is the duelist), only its packs and cards in the shop and its opponents.
The Daily Run rolls from the date (UTC): everyone gets the same start on the same day (with the same mods), the normal
Daily and the Era Daily each their own. Locked packs, cards and relics count for it too, so the start is the same for
everyone. The Random Run rolls anew each time, from what the player has unlocked.

Tag Daily (Andi, 2026-12-17: "selbes system wie im singleplayer nur diesmal eben auf zwei spieler angewandt"): in a
Tag run every seat that plays the Vagabund's Daily gets the rolled start of its seat (seat 1 and seat 2 each have their
own, the same for every team that day). When both seats play it, the run is a Tag Daily for the leaderboard
(run['vagabund']['team']). tag_start is called by the Studio once both seats' runs exist (hooks.py on_tag_start).

Loadouts (characters.json): 0 Daily Run, 2 Era Journey (the duelist the Vagabund follows, modes/era_start.py), 3 Random
Run; variant 1 is the game's alternate, which mod duelists do not have."""
import contextlib
import datetime
import random

KEY = 'era_vagabund'
DAILY, ERA, RANDOM = 0, 2, 3
KINDS = {DAILY: 'daily', RANDOM: 'random'}
NAMES = {'daily': 'Daily Run', 'random': 'Random Run'}
SIGNATURES = 3
BOOSTERS = 4
JOURNEY = 'era-journey'
# Era relics an Era Journey never has (its own rules: code/python/hooks.py).
ERA_RELICS = ('era_gate', 'time_traveler', 'era_rift', 'time_machine')


def index():
    import mod_hooks
    return mod_hooks.CHARACTER_KEYS.get(KEY)


def kind(run):
    """'daily', 'random' or None: the run's rolled loadout (saved by roll_start)."""
    if not isinstance(run, dict) or run.get('history_mode') == 'tag' or index() is None or run.get('character') != index():
        return None
    return (run.get('vagabund') or {}).get('kind')


def start_kind(run, tag=False):
    """The rolled loadout a new run was started with (run.json starts roll_start for loadouts 1 and 3 only)."""
    if not isinstance(run, dict) or (run.get('history_mode') == 'tag' and not tag) or index() is None or run.get('character') != index():
        return None
    return KINDS.get(int(run.get('variant') or 0))


def journey(run):
    return run.get('mode') == JOURNEY


def _character_era(run):
    try:
        import studio_rules
        return studio_rules.character_era(run.get('character', 0))
    except ImportError:
        return 0


def _newest_era():
    try:
        import studio_rules
        return studio_rules.journey_last_era()
    except (ImportError, AttributeError):
        import content
        return max(int(c.get('era') or 0) for c in content.CHARACTERS)


def _relic_open(run, key):
    """The era rules for a relic: the Studio's, or in the game's own mod loader Sairox Core's on_relic_allowed."""
    try:
        import studio_rules
        return studio_rules.relic_allowed(run, key)
    except ImportError:
        import mod_hooks
        return not (hasattr(mod_hooks, 'vetoed') and mod_hooks.vetoed('relic_allowed', run=run, key=key))


def today():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def rng_for(run, era):
    """Daily: the same numbers for everyone that day (normal and Era Journey apart, one per era); Random: new ones."""
    state = run.get('vagabund') or {}
    if state.get('kind') == 'daily' and state.get('tag'):
        return random.Random(f"vagabund-tag-daily:{state.get('date')}:{state.get('seat')}:{'era' if state.get('journey') else 'normal'}:{era}")
    if state.get('kind') == 'daily':
        return random.Random(f"vagabund-daily:{state.get('date')}:{'era' if state.get('journey') else 'normal'}:{era}")
    return random.Random()


@contextlib.contextmanager
def everything_open(run):
    """The Daily Run rolls from every pack, card and relic, locked or not, so everyone gets the same."""
    if (run.get('vagabund') or {}).get('kind') != 'daily':
        yield
        return
    import unlocks
    old = unlocks.available, unlocks.card_allowed
    unlocks.available = lambda *a, **k: True
    unlocks.card_allowed = lambda *a, **k: True
    try:
        yield
    finally:
        unlocks.available, unlocks.card_allowed = old


def _pack_era(p):
    try:
        return int(p.get('era') or 0)
    except (TypeError, ValueError):
        return 0


def packs(era=None, draft=True):
    """Pack ids the rolls may give: every pack (character boosters too, like Ryou Bakura's random packs) but the rare
    shop-chance ones, of `era` only when it is given."""
    import content
    import unlocks
    out = []
    for p in content.PACKS:
        if p.get('shop_chance') or p.get('admin_only') or (p.get('draft_only') and not draft):
            continue
        if era is not None and _pack_era(p) != era:
            continue
        if unlocks.available('pack', p['id']):
            out.append(p['id'])
    return sorted(set(out))


def cards(era=None):
    """Card ids of those packs: the whole card pool (or the era's)."""
    import campaign as g
    import content
    import unlocks
    ids = set(packs(era))
    out = set()
    for p in content.PACKS:
        if p['id'] not in ids:
            continue
        for c in list(p.get('common') or []) + list(p.get('rare') or []):
            try:
                cid = int(c)
            except (TypeError, ValueError):
                continue
            if cid in g.BY_ID and unlocks.card_allowed(g.BY_ID[cid]):
                out.add(cid)
    return sorted(out)


def signatures(era, rng):
    """3 different cards (by name) of the pool."""
    import campaign as g
    pool = cards(era)
    out, seen = [], set()
    for cid in rng.sample(pool, min(len(pool), 40)):
        if g.card_identity(cid) not in seen:
            seen.add(g.card_identity(cid))
            out.append(cid)
        if len(out) == SIGNATURES:
            break
    return out


def relics(run, journey=False):
    """Relics a rolled start may give: no fused relic, no shadow relic, no loadout-only relic, none used up when gained; an Era Journey has none of
    the era relics, and every run only those the era rules allow it (no Era Gate for the Random Run, the newest era)."""
    import content
    import cursed_relics
    import relic_fusions
    import unlocks
    try:
        import mod_hooks
        fused = set(relic_fusions.RECIPES) | set(getattr(mod_hooks, 'MOD_FUSIONS', {}) or {})
    except ImportError:
        fused = set(relic_fusions.RECIPES)
    cursed = set(cursed_relics.approved())
    # Relics used up the moment they are gained (Relic Picker, Card Picker, Doppelganger; approved_relics.CONSUMED_RELICS)
    # would leave the rolled start without its relic.
    try:
        import approved_relics
        consumed = set(getattr(approved_relics, 'CONSUMED_RELICS', ()))
    except ImportError:
        consumed = set()
    out = []
    for k in sorted(content.ARTIFACTS):
        info = content.ART_INFO.get(k, {})
        if k in content.RETIRED_ARTIFACTS or k in cursed or k.startswith('cursed_') or k in fused or k in consumed or k == 'none':
            continue
        if str(info.get('effect', '')).startswith('variant_'):
            continue
        if not unlocks.available('relic', k):
            continue
        if journey and (k in ERA_RELICS or k.startswith('era_gate_')):
            continue
        if not _relic_open(run, k):
            continue
        if k == 'absolute_random':
            import random_cards
            if not random_cards.allowed(run):
                continue
        out.append(k)
    return out


def _legal(sigs, opened, strict):
    import campaign as g
    from collections import Counter
    every = sigs + sum(opened, [])
    counts = Counter(g.card_identity(c) for c in every if not g.is_extra(c))
    if sum(min(3, n) for n in counts.values()) < 20:
        return False
    if not strict:
        return True
    starters = Counter(c for c in every if g.normal_starter(c))
    return sum(min(3, n) for n in starters.values()) >= 9


def boosters(era, sigs, rng, count=BOOSTERS):
    """`count` packs, each rolled on its own, opened: ([pack ids], [[cards] per pack]). Rolled again until the cards make
    a legal Deck (the game's own start check), like a duelist's starting packs."""
    import campaign as g
    pool = packs(era)
    if not pool:
        raise ValueError('No booster can be rolled.')
    ids, opened = [], []
    for attempt in range(500):
        ids, opened = [], []
        while len(ids) < count:
            pid = rng.choice(pool)
            try:
                got = g.open_pack(pid, rng)
            except ValueError:
                pool = [p for p in pool if p != pid] or pool
                continue
            ids.append(pid)
            opened.append(got)
        if count < BOOSTERS or _legal(sigs, opened, attempt < 400):
            break
    return ids, opened


def _swap_relic(run, relic, rng):
    """The run's starting relic becomes `relic` (what new_run did for the old one is undone first)."""
    import campaign as g
    old = run.get('starting_relic')
    if old and old != 'none' and old in run.get('artifacts', []):
        run['artifacts'].remove(old)
        if old == 'ankh':
            run['lp'] = max(1, int(run.get('lp') or 0) - 2000)
        if old == 'final_hour':
            fc = g.BY_NAME.get('Final Countdown', {}).get('id')
            pool = run['pool']
            spot = next((i for i in range(len(pool) - 1, -1, -1) if pool[i] == fc and i not in run.get('selected', [])), None)
            if spot is not None:
                _drop(run, spot)
        if old == 'bounty_list':
            run.pop('bounty_objective', None)
    run['starting_relic'] = relic or 'none'
    if not relic or relic == 'none' or relic in run['artifacts']:
        return
    run['artifacts'].insert(0, relic)
    if relic == 'ankh':
        run['lp'] = int(run.get('lp') or 0) + 2000
    if relic == 'final_hour':
        run['pool'].append(g.BY_NAME['Final Countdown']['id'])
    if relic == 'bounty_list' and hasattr(g, 'ensure_bounty'):
        g.ensure_bounty(run, rng)


def _start_foils(run, sigs, pack_ids, opened):
    """The Mod Studio's foils (studio_foils.py) of the rolled packs: new_run gave the foils of the packs it opened, so
    the pack opening found no foil for the rolled cards and stayed face-down (Andi, 2026-12-17)."""
    try:
        import studio_foils, card_rarity, campaign_expansion
    except ImportError:
        return
    # The same pack table and Ultra Rares as new_run (campaign_expansion.new_run calls start_packs too).
    studio_foils.start_packs(run, sigs, pack_ids, opened, campaign_expansion.PACK_BY_ID, card_rarity.ULTRA)


def _drop(run, spot):
    run['pool'].pop(spot)
    run['selected'] = [i - (i > spot) for i in run.get('selected', []) if i != spot]


def roll_start(run, tag=None):
    """run_start (rules/vagabund_start.py): the rolled start of the Daily or Random Run. `tag` {seat, team}: the
    Tag Daily start of that seat (tag_start)."""
    k = start_kind(run, tag=bool(tag))
    if not k:
        return
    state = dict(kind=k, journey=journey(run))
    if k == 'daily':
        state['date'] = today()
    if tag:
        state.update(tag=True, seat=int(tag['seat']), team=bool(tag.get('team')))
    run['vagabund'] = state
    # Andi, 2026-12-17: the normal Daily Run belongs to the era of the duelist played (the Vagabund: Duel Monsters); the
    # normal Random Run counts as the newest era, so every era is open and the Era Gates are never offered.
    if state['journey']:
        era = 0
    elif k == 'daily':
        era = _character_era(run)
    else:
        era = None
        run['studio_era'] = _newest_era()
    rng = rng_for(run, 0)
    with everything_open(run):
        sigs = signatures(era, rng)
        pack_ids, opened = boosters(era, sigs, rng)
        relic = 'none' if int(run.get('challenge_level') or 0) == -1 else (rng.choice(relics(run, state['journey']) or ['none']))
    # The cards new_run gave (signature cards, then the starting packs) make room for the rolled ones; what came after
    # them (Easy's removal cards, a mode's cards...) stays, and stays in the Deck if it was.
    head = len(run.get('guaranteed') or []) + sum(len(p) for p in run.get('packs') or [])
    rest = run['pool'][head:]
    new_head = len(sigs) + sum(len(p) for p in opened)
    kept = [i - head + new_head for i in run.get('selected', []) if i >= head]
    run['pool'] = sigs + sum(opened, []) + rest
    run['guaranteed'] = list(sigs)
    run['selected'] = list(range(len(sigs))) + kept
    run['packs'] = opened
    run['pack_ids'] = pack_ids
    run['new_cards_from'] = 0
    _start_foils(run, sigs, pack_ids, opened)
    _swap_relic(run, relic, rng)
    name = ('Tag ' if state.get('tag') and state.get('team') else '') + NAMES[k] + (f" {state['date']}" if k == 'daily' else '')
    run['variant_name'] = name + (' (Era Journey)' if state['journey'] else '')
    state.update(signatures=list(sigs), packs=pack_ids, relic=run['starting_relic'])


def tag_start(session):
    """A new Tag run (Studio: tag_campaign on_tag_start, both seats' runs made, the team's shared coins and relics not
    yet): each seat playing the Vagabund's Daily rolls the Tag Daily start of its seat. new_run already rolled the solo
    Daily for it; roll_start replaces that start (cards, packs and relic) like it replaces the duelist's own."""
    vag = index()
    if vag is None:
        return
    daily = [seat for seat, run in enumerate(session.players)
             if run.get('character') == vag and KINDS.get(int(run.get('variant') or 0)) == 'daily']
    for seat in daily:
        with session.scope(seat):
            roll_start(session.players[seat], tag=dict(seat=seat, team=len(daily) == 2))


def era_advance(run):
    """A rolled Era Journey moves on to the next era by itself, after every 9 duels: no bonus, no duelist to follow
    (Andi, 2026-12-17: "keine Boni ... und kein Charakterwechsel da man ja der Vagabund ist"). Only the shop and the
    opponents' packs open the new era."""
    e = run.get('era_mode')
    if not (isinstance(e, dict) and e.get('rolled') and not e.get('invalid')):
        return
    from . import commands
    era = commands._next_era(run)
    if era > int(e.get('era') or 0):
        e['changes'] = list(e.get('changes') or []) + [dict(era=era, pick='rolled')]
        e['era'] = era


def shop_pack_slot(run, items, rng):
    """No character pack: the shop's character pack slot (the 3rd booster) is a random pack like the others, of the
    open eras."""
    if not kind(run):
        return
    import content
    personal = (content.CHARACTERS[run['character']] or {}).get('pack')
    shelf = [i for i in items if i.get('kind') == 'pack']
    if len(shelf) < 3 or shelf[2].get('id') != personal or shelf[2].get('opponent_pack'):
        return
    present = {i.get('id') for i in shelf}
    e = run.get('era_mode')
    if isinstance(e, dict) and not e.get('invalid'):
        era = int(e.get('era') or 0)
        options = [p for p in packs(draft=False) if _pack_era(content.PACK_BY_ID[p]) <= era]
    else:
        options = packs(draft=False)
        try:
            import studio_rules
            options = [p for p in options if studio_rules.era_pack_ok(run, p)]
        except ImportError:
            pass
    options = [p for p in options if p not in present and p != personal]
    if not options:
        return
    pid = rng.choice(options)
    shelf[2]['id'] = pid
    try:
        import mod_shop
        import mod_shop_items
        shelf[2]['price'] = max(1, round(mod_shop.pack_price(content.PACK_BY_ID.get(pid)) * mod_shop_items.price_factor('pack')))
    except (ImportError, AttributeError, TypeError):
        pass

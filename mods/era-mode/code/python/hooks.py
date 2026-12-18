"""Era Journey: what the shop and the opponents' guaranteed packs offer.

- Relics are sold only in the shop right after a boss duel (3 times per era).
- Packs and single cards come from the current era and every earlier one: the past always exists, the future only
  once the journey reaches it (the duelist's own character pack always stays).
- The era relics of standard runs (Era Rift, Time Machine, Time Traveler) are never sold here.
A pack's era is its "era" (the game's packs: 0); a card belongs to every era with a shop pack it is in."""
import random

ERA_RELICS = ('era_gate', 'time_traveler', 'era_rift', 'time_machine')
_card_eras = None


def _pack_era(pid):
    import content
    p = content.PACK_BY_ID.get(pid) or {}
    return int(p.get('era') or 0)


def _card_eras_of(cid):
    global _card_eras
    if _card_eras is None:
        import content
        _card_eras = {}
        for p in content.PACKS:
            if p.get('draft_only'):
                continue
            era = int(p.get('era') or 0)
            for c in list(p.get('common') or []) + list(p.get('rare') or []):
                try:
                    _card_eras.setdefault(int(c), set()).add(era)
                except (TypeError, ValueError):
                    continue
    return _card_eras.get(int(cid), {0})


def _era(run):
    return int((run.get('era_mode') or {}).get('era') or 0)


def _limited(run):
    e = run.get('era_mode')
    return isinstance(e, dict) and not e.get('invalid')


def _shop_packs(era, exclude):
    import content
    return [p['id'] for p in content.PACKS if _pack_era(p['id']) <= era and not p.get('draft_only')
            and not p.get('shop_chance') and p['id'] not in exclude]


def _era_cards(era, exclude):
    import content
    return sorted({int(c) for p in content.PACKS if _pack_era(p['id']) <= era and not p.get('draft_only')
                   for c in list(p.get('common') or []) + list(p.get('rare') or []) if str(c).isdigit() and int(c) not in exclude})


def on_shop_stocked(run, items, rng):
    from . import vagabund
    vagabund.era_advance(run)
    if not isinstance(run.get('era_mode'), dict):
        vagabund.shop_pack_slot(run, items, rng or random)
        return
    items[:] = [i for i in items if not (i.get('kind') == 'artifact' and i.get('id') in ERA_RELICS)]
    import content
    import run_timeline
    rng = rng or random
    duels = run_timeline.journey(run)['duels']
    last = int(run.get('round', 0)) - 1   # the shop comes after duel `round` (0-based: round - 1) was won
    if not (0 <= last < len(duels) and duels[last].get('boss')):
        items[:] = [i for i in items if i.get('kind') != 'artifact']
    if not _limited(run):
        return
    vagabund.shop_pack_slot(run, items, rng)
    era = _era(run)
    own = (content.CHARACTERS[run.get('shop_pack_character', run.get('character'))] or {}).get('pack')
    present = {i.get('id') for i in items}
    for item in items:
        if item.get('kind') == 'pack' and item.get('id') != own and item.get('id') in content.PACK_BY_ID and _pack_era(item['id']) > era:
            options = _shop_packs(era, present)
            if options:
                item['id'] = rng.choice(options)
                present.add(item['id'])
        elif item.get('kind') == 'single' and min(_card_eras_of(item['id'])) > era:
            options = _era_cards(era, present)
            if options:
                item['id'] = rng.choice(options)
                present.add(item['id'])


def on_routes(run, rng):
    """The opponents' guaranteed packs come from the current era or an earlier one too."""
    from . import vagabund
    vagabund.era_advance(run)
    if not _limited(run):
        return
    import content
    rng = rng or random
    era = _era(run)
    for reward in (run.get('route_rewards') or {}).values():
        if isinstance(reward, dict) and reward.get('pack') in content.PACK_BY_ID and _pack_era(reward['pack']) > era:
            options = _shop_packs(era, set())
            if options:
                reward['pack'] = rng.choice(options)


def on_tag_start(session, variants=None):
    """A new Tag run (Studio 0.7.4): the Vagabund's Tag Daily (vagabund.tag_start)."""
    from . import vagabund
    vagabund.tag_start(session)

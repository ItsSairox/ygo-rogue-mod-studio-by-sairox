"""Era Journey: relics are sold only in the shop right after a boss duel (3 times per era)."""


def on_shop_stocked(run, items, rng):
    if not isinstance(run.get('era_mode'), dict):
        return
    import run_timeline
    duels = run_timeline.journey(run)['duels']
    last = int(run.get('round', 0)) - 1   # the shop comes after duel `round` (0-based: round - 1) was won
    if 0 <= last < len(duels) and duels[last].get('boss'):
        return
    items[:] = [item for item in items if item.get('kind') != 'artifact']

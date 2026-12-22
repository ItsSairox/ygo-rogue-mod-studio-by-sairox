"""Sairox Core: the era rules of the Mod Studio, on the game's own mod hooks (no patched game files).

A run plays the era of its duelist (characters.json "era"; the game's own duelists are era 0) and every earlier one.
Opponents, shop packs, single cards and the opponents' guaranteed packs of later eras stay locked, until an Era Gate
relic opens them: era_gate_<gx|5ds|zexal> opens that era, era_gate or time_traveler opens every era. Gates are offered
one era at a time and in order. An Era Journey (Era Mode, run["era_mode"]) uses the era it has reached; Tag runs are
left alone.

Written by Thronior (2026-12-22) after studio_rules.py. In the Mod Studio's own launcher these rules are already patched
into the game, so every hook here steps aside (_studio). Added to Thronior's file: that, a run's own era
(run["studio_era"], the Vagabund's Random Run) and the eras of Era Relics' Synchro and Xyz relics (RELIC_ERAS).

Hooks the game calls (YGO Rogue Duelist, docs/modding/MODDING.md "Code"):
  on_opponents(run, ids, boss)   who may come in a duel: take ids out of the list (in place)
  on_routes(run, rng)            after the opponent screen is made: its guaranteed packs
  on_shop_stocked(run, items, rng)  the shop's packs, singles and relics
  on_relic_allowed(run, key)     return False to keep a relic out of this run's offers
"""
import random

PART_ERAS = {'era_gate_gx': 1, 'era_gate_5ds': 2, 'era_gate_zexal': 3}
OPENS_ALL = ('era_gate', 'time_traveler')
# relics.json "era", which the game does not read: offered only where that era is installed and open.
RELIC_ERAS = {'fiveds_level_modulator': 2, 'fiveds_tuning_fork': 2, 'fiveds_synchro_resonance': 2,
              'zexal_level_resonance': 3, 'zexal_overlay_anchor': 3, 'zexal_overlay_network': 3}
_card_eras = None


def _studio():
    """The Mod Studio's launcher runs the game: studio_rules.py applies the era rules, per-run Era Gate recipe included."""
    try:
        import studio_rules  # noqa: F401
        return True
    except ImportError:
        return False


def _content():
    import content
    return content


def _owns(run, key):
    import relic_fusions
    return relic_fusions.have(run.get('artifacts') or [], key)


def _standard(run):
    return isinstance(run, dict) and not run.get('era_mode') and run.get('history_mode') != 'tag'


def _journey_era(run):
    e = run.get('era_mode') if isinstance(run, dict) else None
    return int(e.get('era') or 0) if isinstance(e, dict) and not e.get('invalid') else None


def character_era(index):
    try:
        return int(_content().CHARACTERS[int(index)].get('era') or 0)
    except (IndexError, TypeError, ValueError):
        return 0


def run_era(run):
    if run.get('studio_era') is not None:   # the Vagabund's Random Run counts as the newest era
        try:
            return int(run['studio_era'])
        except (TypeError, ValueError):
            pass
    return character_era(run.get('character', 0))


def pack_era(pid):
    return int((_content().PACK_BY_ID.get(pid) or {}).get('era') or 0)


def card_eras(cid):
    """Every era with a pack that holds the card; cards in no pack are era 0."""
    global _card_eras
    if _card_eras is None:
        _card_eras = {}
        for p in _content().PACKS:
            era = int(p.get('era') or 0)
            for c in list(p.get('common') or []) + list(p.get('rare') or []):
                try:
                    _card_eras.setdefault(int(c), set()).add(era)
                except (TypeError, ValueError):
                    pass
    try:
        return _card_eras.get(int(cid), {0})
    except (TypeError, ValueError):
        return {0}


def installed_eras():
    return {character_era(i) for i in range(len(_content().CHARACTERS))}


def era_open(run, era):
    j = _journey_era(run)
    if j is not None:
        return era <= j
    if not _standard(run) or era <= run_era(run):
        return True
    if any(_owns(run, k) for k in OPENS_ALL):
        return True
    return any(e == era and _owns(run, k) for k, e in PART_ERAS.items())


def pack_ok(run, pid):
    c = _content()
    p = c.PACK_BY_ID.get(pid)
    if not p:
        return True
    try:
        if pid == (c.CHARACTERS[run.get('shop_pack_character', run.get('character', 0))] or {}).get('pack'):
            return True   # the duelist's own character pack always stays
    except (IndexError, TypeError):
        pass
    era = pack_era(pid)
    if p.get('draft_only') and _standard(run):
        return era <= run_era(run) or _owns(run, 'time_traveler')
    return era_open(run, era)


def _open_packs(run, exclude, draft=False):
    return [p['id'] for p in _content().PACKS if bool(p.get('draft_only')) == draft and not p.get('shop_chance')
            and p['id'] not in exclude and pack_ok(run, p['id'])]


# ---- the game's hooks ------------------------------------------------------------------------------------------------

def on_opponents(run, ids, boss):
    if _studio():
        return
    keep = [i for i in ids if era_open(run, character_era(i))]
    if keep:
        ids[:] = keep


def on_routes(run, rng):
    if _studio():
        return
    rng = rng or random
    for reward in (run.get('route_rewards') or {}).values():
        if isinstance(reward, dict) and reward.get('pack') in _content().PACK_BY_ID and not pack_ok(run, reward['pack']):
            options = _open_packs(run, set())
            if options:
                reward['pack'] = rng.choice(options)


def on_shop_stocked(run, items, rng):
    if _studio() or not _standard(run):
        return
    rng = rng or random
    c = _content()
    items[:] = [i for i in items if not (i.get('kind') == 'artifact' and not i.get('sold') and on_relic_allowed(run, i.get('id')) is False)]
    present = {i.get('id') for i in items}
    for item in items:
        kind, iid = item.get('kind'), item.get('id')
        if kind == 'pack' and iid in c.PACK_BY_ID and not pack_ok(run, iid):
            options = _open_packs(run, present, bool(c.PACK_BY_ID[iid].get('draft_only')))
            if options:
                item['id'] = rng.choice(options)
                present.add(item['id'])
        elif kind == 'single' and not any(era_open(run, e) for e in card_eras(iid)):
            options = sorted({int(x) for p in c.PACKS if not p.get('draft_only') and era_open(run, int(p.get('era') or 0))
                              for x in list(p.get('common') or []) + list(p.get('rare') or [])
                              if str(x).isdigit() and int(x) not in present})
            if options:
                item['id'] = rng.choice(options)
                present.add(item['id'])


def on_relic_allowed(run, key):
    """Era Gates: only in standard runs, for an installed era after the run's, in order; the fused ones only by fusing.
    Relics of an era (RELIC_ERAS): only where that era is installed and open."""
    if _studio():
        return None
    if key in RELIC_ERAS:
        return None if RELIC_ERAS[key] in installed_eras() and era_open(run, RELIC_ERAS[key]) else False
    if key in OPENS_ALL:
        return False
    era = PART_ERAS.get(key)
    if era is None:
        return None
    if not _standard(run) or era <= run_era(run) or era not in installed_eras() or _owns(run, key):
        return False
    if any(_owns(run, k) for k in OPENS_ALL):
        return False
    before = [k for k, e in PART_ERAS.items() if run_era(run) < e < era and e in installed_eras()]
    return None if all(_owns(run, k) for k in before) else False

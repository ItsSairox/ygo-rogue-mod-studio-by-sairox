"""In-game wiki (Studio 0.7.3, Andi 2026-12-16: "eine anständige ingame wiki" with a booster finder).

Everything here is read from the game as it runs: the game's own data merged with every active mod (content.py after
mod_hooks), so the wiki is always the one of the installed mods and works offline. studio-wiki.js adds what only the
browser knows (which mod added an entry, hidden entries, the mods' own wiki pages) and draws the pages.

Actions (mobile_backend.dispatch):
  studio-wiki       the index: eras, packs with their cards and rarities, duelists, relics with fusion recipes
  studio-wiki-card  one card: every pack that holds it with its rarity and chance per pack, and the opponents that
                    play it
"""
ERA_NAMES = ['Duel Monsters', 'GX', "5D's", 'ZEXAL', 'ARC-V', 'VRAINS']
_PACK_ODDS = {}


def _era(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _rarity(pack, cid):
    r = (pack.get('rarities') or {}).get(str(cid))
    if isinstance(r, list) and r:
        return str(r[0])
    if isinstance(r, str) and r:
        return r
    return 'Rare' if cid in (pack.get('rare') or []) else 'Common'


def _pack_cards(pack):
    """{card id: rarity} of a pack: its common and rare lists, its slots' own cards and its starter support."""
    out = {}
    ids = list(pack.get('common') or []) + list(pack.get('rare') or []) + list(pack.get('starter_support') or [])
    for slot in pack.get('slots') or []:
        if isinstance(slot, dict) and isinstance(slot.get('from'), list):
            ids += slot['from']
    for cid in ids:
        try:
            cid = int(cid)
        except (TypeError, ValueError):
            continue
        out.setdefault(cid, _rarity(pack, cid))
    return out


def _fusions():
    """{fused relic: [pieces]} for every fusion the game knows (its own and the mods'). The era relics' recipes depend
    on the run (studio_rules.era_recipes); the wiki lists every part an installed mod adds."""
    import relic_fusions
    out = {k: list(v) for k, v in relic_fusions.RECIPES.items()}
    try:
        import content
        import studio_rules
        for line in studio_rules.ERA_LINES:
            parts = [k for k, _ in studio_rules.era_parts(line)]
            if line in content.ARTIFACTS and parts:
                out[line] = parts
    except Exception:
        pass
    return {k: [p for p in v if not str(p).startswith('studio_no_')] for k, v in out.items()}


def index(profile=None):
    import content
    try:
        import mod_unlocks
        lock_text = mod_unlocks.lock_text
    except Exception:
        lock_text = lambda kind, key: ''
    profile = profile or {}
    eras = {0}
    owners = {}
    for i, c in enumerate(content.CHARACTERS):
        if c.get('pack'):
            owners.setdefault(c['pack'], []).append(i)
    packs = []
    for p in content.PACKS:
        era = _era(p.get('era'))
        eras.add(era)
        packs.append(dict(
            id=p['id'], name=p.get('name') or p['id'], era=era, size=int(p.get('size') or 9),
            date=p.get('date') or '', image=p.get('image') or '', draft=bool(p.get('draft_only')),
            shop_only=bool(p.get('shop_only')), reward=bool(p.get('reward_pack')),
            owners=owners.get(p['id'], []), lock=lock_text('pack', p['id']),
            slots=bool(p.get('slot_weights') or p.get('slots')), cards=_pack_cards(p)))
    progression = (getattr(content, 'PROGRESSION', None) or {}).get('unlocks', {})
    playable = set(content.PLAYABLE_IDS)
    characters = []
    for i, c in enumerate(content.CHARACTERS):
        if c.get('retired'):
            continue
        era = _era(c.get('era'))
        eras.add(era)
        rule = progression.get(str(i)) or {}
        unlock = 'Available from the beginning' if i in (0, 1) or (i in playable and not rule) else str(rule.get('description') or '')
        characters.append(dict(
            index=i, name=c.get('name') or f'Duelist {i}', era=era, sprite=c.get('sprite') or '',
            playable=i in playable, unlock=unlock if i in playable else '', pack=c.get('pack') or '',
            starting_packs=[x for x in c.get('starting_packs') or [] if isinstance(x, str)],
            starting_relic=c.get('starting_relic') or '', theme=c.get('theme') or '',
            loadout=c.get('loadout_name') or '', bonus=c.get('bonus') or '', color=c.get('color') or '',
            cards=[x for x in c.get('cards') or [] if isinstance(x, (str, int))][:12],
            unlocked=i in (profile.get('unlocked') or []) or i in (0, 1)))
    fusions = _fusions()
    into = {}
    for fused, pieces in fusions.items():
        for piece in pieces:
            into.setdefault(piece, []).append(fused)
    retired = set(getattr(content, 'RETIRED_ARTIFACTS', ()) or ())
    discovered = set(profile.get('fused_relics') or [])
    relics = []
    for key, row in content.ARTIFACTS.items():
        if key in retired:
            continue
        info = content.ART_INFO.get(key) or {}
        name, price, desc = (list(row) + ['', 0, ''])[:3]
        relics.append(dict(
            key=key, name=name, price=price, desc=desc, art=info.get('art') or '', tag=info.get('tag') or '',
            fused=key in fusions, pieces=fusions.get(key, []), into=into.get(key, []), discovered=key in discovered,
            lock=lock_text('relic', key)))
    return dict(eras=[dict(index=e, name=ERA_NAMES[e] if e < len(ERA_NAMES) else f'Era {e}') for e in sorted(eras)],
                packs=packs, characters=characters, relics=relics)


def _odds(pid, profile):
    if pid not in _PACK_ODDS:
        try:
            from pack_odds import inspect_pack
            _PACK_ODDS[pid] = {int(r['id']): float(r.get('chance') or 0) for r in inspect_pack(pid, profile)}
        except Exception as e:
            print('Wiki: no odds for', pid, e)
            _PACK_ODDS[pid] = {}
    return _PACK_ODDS[pid]


def card(cid, profile=None, packs=None):
    """Where a card comes from: [{pack, rarity, chance, era}] and the opponents that play it. `packs`: the pack ids to
    look at (the browser leaves out hidden ones); None = every pack."""
    import content
    import campaign as g
    cid = int(cid)
    if cid not in g.BY_ID:
        return dict(packs=[], opponents=[])
    identity = g.print_identity(cid)
    wanted = set(packs) if packs is not None else None
    rows = []
    for p in content.PACKS:
        if wanted is not None and p['id'] not in wanted:
            continue
        cards = _pack_cards(p)
        hits = [x for x in cards if x in g.BY_ID and g.print_identity(x) == identity]
        if not hits:
            continue
        odds = _odds(p['id'], profile or {})
        chance = max((odds.get(x, 0) for x in hits), default=0)
        rows.append(dict(pack=p['id'], rarity=cards[hits[0]], chance=chance, era=_era(p.get('era')),
                         print=hits[0]))
    opponents = []
    try:
        import campaign_catalog
        opponents = campaign_catalog.card_sources(cid).get('opponents', [])
    except Exception as e:
        print('Wiki: no opponents for', cid, e)
    return dict(packs=rows, opponents=opponents)


def reset():
    """Mods changed (a new start): odds are worked out again."""
    _PACK_ODDS.clear()

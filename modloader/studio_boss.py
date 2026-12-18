"""Studio 0.7.6: special bosses (Andi, 2026-12-18: the Sairox boss of the ZEXAL mod).

Two character fields a mod can give a boss (characters.json "add"):

studio_solo_boss  true: in a Tag run this boss fights both players alone, 2 against 1. When it is one of the round's
                  bosses (the admin panel's "next boss" puts it there) the round offers only this boss, both seats lock
                  in on it, and the duel has the two players against its one deck. It cannot be rerolled away.
                  Sent by the admin panel with "Ich spiele selbst" (next-boss live), the duel is marked
                  studio_live_boss: the host's game lets the admin's own game (a spectator holding the room's boss key,
                  the servers' boss-hub.mjs) answer the boss side's prompts; the CPU answers while it is not connected.

The curse "emperor_seal" (Emperor's Seal) negates every relic of the player for the whole duel, benefits and drawbacks,
like Relic Seal at Challenge Level 2+. Protection Charm and Royal Guard cannot lift it (they are relics, sealed too).
It is never drawn at random: a mod gives it to a boss with bosses.json {"<boss>": {"curses": ["emperor_seal"]}}.
"""

SEAL = 'emperor_seal'
SEAL_NAME = "Emperor's Seal"
SEAL_TEXT = ('Negate the effects of all your relics during this Duel, including their benefits and drawbacks. '
             'This curse cannot be lifted. Shop and post-duel effects are unaffected.')


def solo(opponent):
    """True when this opponent fights a Tag team alone (characters.json "studio_solo_boss")."""
    import content
    try:
        return bool(opponent is not None and content.CHARACTERS[opponent].get('studio_solo_boss'))
    except (IndexError, TypeError, KeyError):
        return False


def solo_routes(tag, shared):
    """TagCampaign.routes, a boss round, after both seats drew their boss: a solo boss is the round's only boss."""
    chosen = next((i for i in shared['routes'] if solo(i)), None)
    if chosen is None:
        return
    shared['routes'] = [chosen]
    shared['route_curses'] = {str(chosen): list(shared['route_curses'].get(str(chosen), []))}
    shared['tutorial_variants'] = {k: v for k, v in shared['tutorial_variants'].items() if k == str(chosen)}


def solo_duel(tag):
    """The Tag duel's opponent team: one boss deck instead of two when both seats face the same solo boss."""
    return solo(tag.players[0].get('opponent')) and tag.players[0].get('opponent') == tag.players[1].get('opponent')


def curse_seats(tag):
    """The seats whose boss curses count: both bosses' curses, or once for a solo boss both seats face."""
    return (0,) if solo_duel(tag) else (0, 1)


def trim_duel(tag):
    """TagCampaign.prepare, once self.duel exists: 2 against 1 (the solo boss plays its seat 0 deck)."""
    if not solo_duel(tag) or not tag.duel:
        return
    tag.duel['teams'][1] = tag.duel['teams'][1][:1]
    tag.duel['names'][1] = tag.duel['names'][1][:1]
    tag.duel['studio_solo_boss'] = True
    # The admin panel's "Ich spiele selbst" (studio_admin.boss): the host's game lets the admin's game answer for it.
    store = tag.shared.get('studio_admin') if isinstance(tag.shared.get('studio_admin'), dict) else {}
    if store.get('live-boss') == tag.players[0].get('opponent'):
        store.pop('live-boss')
        tag.duel['studio_live_boss'] = True


def check_reroll(old):
    if solo(old):
        raise ValueError('This boss cannot be rerolled.')

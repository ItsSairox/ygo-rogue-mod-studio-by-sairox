"""The game's card effect blocks for the Mod Maker. Runs in the game folder as its own process, because it imports the
game's randomizer.py and mod_hooks.py (the same code that builds a mod's block cards when the game starts):

  python card_blocks.py <game folder>      reads one JSON request on stdin, writes one JSON answer on stdout
  {"cmd": "catalog"}                       every block a card effect can use, with its parameters
  {"cmd": "preview", "card": {...}, "cards": [{"id", "name", "type", "level"}...]}
                                           the card text the game writes from the blocks, and what would stop the card
  {"cmd": "script", "card": {...}, "cards": [...]}
                                           as preview, plus the Lua script the game makes from the blocks (the start
                                           of a card's own Lua in the Maker's "Lua script" mode)
"""
import io, json, os, re, sys, traceback, types
from contextlib import redirect_stdout

CATS = ('conds', 'costs', 'acts', 'limits', 'others')
# Parameters a block can carry, as the Maker shows them. Values not listed here are kept as they are.
SIDES = [['opp', 'your opponent'], ['you', 'you'], ['both', 'both players'], ['any', 'either player']]
ZONES = [['mzone', 'Monster Zone'], ['st', 'Spell & Trap Zone'], ['field', 'field'], ['hand', 'hand'], ['deck', 'Deck'],
         ['gy', 'GY'], ['banished', 'banished'], ['field_gy', 'field or GY'], ['extra', 'Extra Deck']]
KINDS = [['monster', 'monster'], ['spell', 'Spell'], ['trap', 'Trap'], ['st', 'Spell/Trap'], ['card', 'card'], ['all', 'any card']]
TO = [['destroy', 'destroy'], ['hand', 'to the hand'], ['banish', 'banish'], ['grave', 'to the GY'], ['deck', 'into the Deck'],
      ['decktop', 'on top of the Deck'], ['facedown', 'change to face-down'], ['toggle', 'change position']]


def load(game):
    os.chdir(game)
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # the Studio's modloader/
    import game_paths
    game_paths.use_campaign(game)
    with redirect_stdout(io.StringIO()):
        import randomizer
        import mod_hooks
    import studio_cards
    studio_cards.install(randomizer, mod_hooks)
    return randomizer, mod_hooks


def catalog(r, h):
    import studio_cards
    races = sorted(r.RACES)
    params = {
        'n': dict(label='Amount', type='int'), 'd': dict(label='Second amount', type='int'), 'l': dict(label='Level', type='int'),
        'def_n': dict(label='DEF', type='int'), 'atk_max': dict(label='ATK at most', type='int'), 'atk_min': dict(label='ATK at least', type='int'),
        'def_max': dict(label='DEF at most', type='int'), 'level_max': dict(label='Level at most', type='int'),
        'level_min': dict(label='Level at least', type='int'), 'level_eq': dict(label='Level exactly', type='int'),
        'side': dict(label='Whose', type='select', options=SIDES), 'zone': dict(label='Where', type='select', options=ZONES),
        'kind': dict(label='Card kind', type='select', options=KINDS), 'to': dict(label='What happens', type='select', options=TO),
        'race': dict(label='Type', type='select', options=[['', 'any']] + [[x, x] for x in races]),
        'attr': dict(label='Attribute', type='select', options=[['', 'any']] + [[x, x] for x in r.ATTRIBUTES]),
        'races': dict(label='Types', type='multi', options=[[x, x] for x in races]),
        'stat': dict(label='Stat', type='select', options=[['ATK', 'ATK'], ['DEF', 'DEF']]),
        'sign': dict(label='Gain or lose', type='select', options=[['plus', 'gain'], ['minus', 'lose']]),
        'pos': dict(label='Position', type='select', options=[['', 'any'], ['attack', 'Attack Position'], ['defense', 'Defense Position']]),
        'position': dict(label='Position', type='select', options=[['attack', 'Attack Position'], ['defense', 'Defense Position'], ['faceup', 'face-up'], ['facedown', 'face-down']]),
        'methods': dict(label='Summoned by', type='multi', options=[['normal', 'Normal'], ['flip', 'Flip'], ['special', 'Special']]),
        'faceup': dict(label='Face-up only', type='bool'), 'up_to': dict(label='"Up to" the amount', type='bool'),
        'mandatory': dict(label='Forced (no "You can")', type='bool'), 'exclude_self': dict(label='Not this card', type='bool'),
        'filter': dict(label='Card text for the cards it picks', type='text', auto=True),
        'names': dict(label='Card names', type='cardnames'), 'board': dict(label='Card', type='cardname'),
    }
    seen = {}
    blocks = []
    for cat in CATS:
        for key, m in r.CATEGORIES[cat].items():
            text = m.get('text') or ''
            if m.get('tclause'):
                text = m['tclause'] + ': ' + text if text else m['tclause']
            uses = []
            for t in m.get('templates') or []:
                for pk in t[1]:
                    if pk not in uses:
                        uses.append(pk)
                    if isinstance(t[1][pk], (str, int, float, bool)):
                        seen.setdefault(pk, set()).add(json.dumps(t[1][pk]))
            for ph in re.findall(r'\{(\w+)\}', text):
                pk = {'names_or': 'names', 'verb': 'to', 'mon_race': 'race', 'mon_attr': 'attr'}.get(ph, ph)
                if pk in params and pk not in uses:
                    uses.append(pk)
            if (m.get('race') and 'race' not in uses):
                uses.append('race')
            if (m.get('attr') and 'attr' not in uses):
                uses.append('attr')
            n = [m['n']] if isinstance(m.get('n'), int) else list(m['n']) if m.get('n') else None
            if n and 'n' not in uses:
                uses.append('n')
            examples = [dict(slot=t[0], params=t[1], event=t[2], kind=t[3]) for t in (m.get('templates') or [])[:8]]
            blocks.append(dict(k=key, cat=cat, text=text, label=m.get('label', ''), fits=sorted(m.get('fits') or []),
                               event=m.get('kind') == 'event' or None, n=[n[0], n[-1], (n[1] - n[0]) if len(n) > 1 else 1] if n else None,
                               uses=uses, examples=examples, target=bool(m.get('target')) or None, ctx=m.get('ctx'),
                               wrap=bool(m.get('wrap')) or None, aura=key in r.AURAS or None,
                               only=studio_cards.ONLY_FOR.get(key), skip=list(studio_cards.NOT_FOR.get(key, ())) or None))
    # Values seen on real cards for parameters the Maker has no list for: a choice of those.
    for pk, vals in seen.items():
        if pk not in params:
            opts = sorted(json.loads(v) for v in vals)
            if len(opts) <= 12 and all(isinstance(v, (str, bool)) for v in opts):
                params[pk] = dict(label=pk.replace('_', ' ').capitalize(), type='bool' if all(isinstance(v, bool) for v in opts) else 'select',
                                  options=[[v, str(v)] for v in opts])
            else:
                params[pk] = dict(label=pk.replace('_', ' ').capitalize(), type='int' if all(isinstance(v, int) for v in opts) else 'text')
    tokens = sorted(getattr(r, 'TOKEN_BLOCKS', {}))
    return dict(blocks=blocks, params=params, tokens=tokens, slots=sorted({s for b in blocks for s in b['fits']}),
                spell_slots=h.SPELL_SLOTS, trap_slots=h.TRAP_SLOTS)


def preview(r, h, card, cards, want_script=False):
    by_id = {int(c['id']): c for c in cards}
    by_id[int(card['id'])] = card
    game = types.SimpleNamespace(BY_ID=by_id, BY_NAME={c['name']: c for c in by_id.values()})
    keys = h.EFFECT_KEYS
    spec = dict(name=card['name'], slot=card.get('slot') or h.card_slot(card), frame=h.card_frame(card),
                effects=[{'kind': e.get('kind', 'activated'), **{k: [b for b in e.get(k, []) if not (isinstance(b, dict) and not b.get('k'))] for k in keys}}
                         for e in card.get('effects') or []])
    spec['effects'] = [h.band_acts(e) for e in h.split_always_on(spec['effects'], r)]
    for key in ('monster_kind', 'union'):
        if card.get(key):
            spec[key] = card[key]
    import studio_cards
    if not spec['effects'] and not card.get('materials') and not card.get('ritual_for') and not card.get('synchro') and not card.get('xyz'):
        return dict(text=card.get('desc') or '', problem=None, script=None)
    problem = studio_cards.problem(card) or h.block_problem(spec, r) or h.resolve_boards(spec, game) or h.summon_spec(card, spec, game, r)
    if problem:
        return dict(text='', problem=problem, script=None)
    try:
        with redirect_stdout(io.StringIO()):
            script = r._deal_script({k: v for k, v in spec.items() if k != 'ritual_monster'})
            text = card.get('desc') or h.block_card_text(card, spec, r)
            script, text = studio_cards.summon_procedure(card, script, text, r)
    except Exception as e:
        return dict(text='', problem=f'the game cannot build these blocks ({e.__class__.__name__}: {e})', script=None)
    return dict(text=text, problem=None, script=script if want_script else None)


def main():
    game = sys.argv[1]
    req = json.loads(sys.stdin.buffer.read().decode('utf-8'))
    try:
        r, h = load(game)
        if req['cmd'] == 'catalog':
            out = catalog(r, h)
        elif req['cmd'] == 'preview':
            out = preview(r, h, req['card'], req.get('cards') or [])
        elif req['cmd'] == 'script':
            out = preview(r, h, req['card'], req.get('cards') or [], want_script=True)
        else:
            out = dict(error='unknown command')
    except Exception:
        out = dict(error=traceback.format_exc(limit=4))
    sys.stdout.buffer.write(json.dumps(out, default=list).encode('utf-8'))


if __name__ == '__main__':
    main()

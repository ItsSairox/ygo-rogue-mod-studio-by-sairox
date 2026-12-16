"""Studio 0.7: a mod's own Synchro and Xyz Monsters, built from the game's effect blocks without Lua (Andi, 2026-12-16:
"warum ab synchro nicht?"). The game builds Fusion and Ritual block cards itself (mod_hooks.build_block_cards); this adds:

- cards/cards.json "synchro": {"tuner": {"k": "any"|"race"|"attr", "v": ...}, "nontuner": {...}, "min": 1, "max": 99}
  -> Synchro.AddProcedure, "1 DARK Tuner + 1+ non-Tuner monsters" in front of the card text
- cards/cards.json "xyz": {"count": 2, "filter": {"k": "any"|"race"|"attr", "v": ...}}, Rank = "level"
  -> Xyz.AddProcedure, "2 Level 4 monsters" in front of the card text
- the cost block "detach" ("detach {n} material(s) from this card"), its Lua carried in the card's own script
- "tuner": true on any monster: the engine's Tuner bit (the Mod Maker writes it into "data")

The game calls install() before it builds the block cards (launcher.py patches mod_hooks.py); the Mod Maker calls it to
check cards and show their text (maker/card_blocks.py). Everything stays data: no mod code runs."""

DETACH_LUA = ('if Randomizer and Randomizer.Cost and not Randomizer.Cost.detach then Randomizer.Cost.detach={'
              'check=function(e,tp,p) return e:GetHandler():CheckRemoveOverlayCard(tp,p.n or 1,REASON_COST) end,'
              'pay=function(e,tp,p) e:GetHandler():RemoveOverlayCard(tp,p.n or 1,p.n or 1,REASON_COST) end} end')
EXTRA_TYPES = ('Synchro Monster', 'XYZ Monster')
# Blocks only one card type can use (card type, Lua of its timing). The game's own "If this card is {how} Summoned"
# (special_summoned) fires for Fusion and Ritual Summons only, so Synchro and Xyz Monsters get their own.
ONLY_FOR = {'synchro_summoned': 'Synchro Monster', 'xyz_summoned': 'XYZ Monster', 'detach': 'XYZ Monster'}
NAMES = {'synchro_summoned': 'If this card is Synchro Summoned', 'xyz_summoned': 'If this card is Xyz Summoned',
         'detach': 'Detach material'}
NOT_FOR = {'special_summoned': EXTRA_TYPES}
EVENT_LUA = {
    'synchro_summoned': 'IsSynchroSummoned',
    'xyz_summoned': 'IsXyzSummoned',
}


def _event_lua(k, test):
    return (f'if Randomizer and Randomizer.Event and not Randomizer.Event.{k} then Randomizer.Event.{k}='
            f'{{single=true,code=EVENT_SPSUMMON_SUCCESS,delay=true,con=function(e) return e:GetHandler():{test}() end}} end')


def install(randomizer, mod_hooks):
    if getattr(randomizer, '_studio_cards', False):
        return
    # real_only: the game's random card generator never picks these (they only work on a Studio Synchro/Xyz card).
    randomizer.COSTS['detach'] = dict(fits={'m_fusion'}, text='detach {n} material{s} from this card', n=randomizer.R(1, 3),
                                      label='Detach', real_only=True)
    randomizer.CONDS['synchro_summoned'] = dict(kind='event', fits={'m_fusion'}, text='If this card is Synchro Summoned',
                                                label='Synchro Summoned', real_only=True)
    randomizer.CONDS['xyz_summoned'] = dict(kind='event', fits={'m_fusion'}, text='If this card is Xyz Summoned',
                                            label='Xyz Summoned', real_only=True)
    original = mod_hooks.card_slot

    def card_slot(card):
        # Synchro and Xyz Monsters take the blocks of the Extra Deck slot, as Fusion Monsters do.
        if card.get('type') in EXTRA_TYPES or card.get('synchro') or card.get('xyz'):
            return 'm_fusion'
        return original(card)
    mod_hooks.card_slot = card_slot
    randomizer._studio_cards = True


def _bits(table, value):
    return value if isinstance(value, int) else table.get(str(value), 0)


def _filter(f, randomizer, tuner=False):
    """(Lua filter, words) for one material rule."""
    f = f or {}
    k, v = f.get('k', 'any'), f.get('v')
    if k == 'race' and _bits(randomizer.RACES, v):
        return f'aux.FilterBoolFunctionEx(Card.IsRace,{_bits(randomizer.RACES, v)})', '', str(v)
    if k == 'attr' and _bits(randomizer.ATTRIBUTES, v):
        return f'aux.FilterBoolFunctionEx(Card.IsAttribute,{_bits(randomizer.ATTRIBUTES, v)})', str(v), ''
    return 'nil', '', ''


def _blocks(card):
    for e in card.get('effects') or []:
        if isinstance(e, dict):
            for lane in e.values():
                if isinstance(lane, list):
                    for b in lane:
                        if isinstance(b, dict) and b.get('k'):
                            yield b['k']


def problem(card):
    syn, xyz = card.get('synchro'), card.get('xyz')
    kind = card.get('type')
    for k in _blocks(card):
        if k in ONLY_FOR and kind != ONLY_FOR[k]:
            return f'the block "{NAMES[k]}" is only for {ONLY_FOR[k].replace("XYZ", "Xyz")}s'
        if kind in NOT_FOR.get(k, ()):
            how = kind.split()[0].replace('XYZ', 'Xyz')
            return f'the block "If this card is Special Summoned" only fires for Fusion and Ritual Summons: use "If this card is {how} Summoned"'
    if card.get('type') == 'Synchro Monster' and not isinstance(syn, dict):
        return 'a Synchro Monster needs its Synchro Materials'
    if card.get('type') == 'XYZ Monster' and not isinstance(xyz, dict):
        return 'an Xyz Monster needs its Xyz Materials'
    if isinstance(syn, dict):
        lo, hi = int(syn.get('min') or 1), int(syn.get('max') or 99)
        if not 1 <= lo <= hi or hi > 99:
            return 'its non-Tuner monsters need a count from 1 up'
    if isinstance(xyz, dict) and not 2 <= int(xyz.get('count') or 2) <= 5:
        return 'an Xyz Monster needs 2 to 5 materials'
    return None


def material_text(card, randomizer):
    syn, xyz = card.get('synchro'), card.get('xyz')
    if isinstance(syn, dict):
        _, t_attr, t_race = _filter(syn.get('tuner'), randomizer)
        _, n_attr, n_race = _filter(syn.get('nontuner'), randomizer)
        lo, hi = int(syn.get('min') or 1), int(syn.get('max') or 99)
        count = f'{lo}+' if hi >= 99 else str(lo) if lo == hi else f'{lo} to {hi}'
        tuner = ' '.join(x for x in (t_attr, t_race, 'Tuner') if x)
        many = hi > 1 or lo > 1
        nontuner = ' '.join(x for x in (n_attr, 'non-Tuner', n_race, 'monsters' if many else 'monster') if x)
        return f'1 {tuner} + {count} {nontuner}'
    if isinstance(xyz, dict):
        _, attr, race = _filter(xyz.get('filter'), randomizer)
        n = int(xyz.get('count') or 2)
        kind = ' '.join(x for x in (attr, race) if x)
        return f"{n} Level {int(card.get('level') or 4)} {kind + ' ' if kind else ''}monsters"
    return ''


def summon_procedure(card, script, text, randomizer):
    """The card's script with its Synchro or Xyz Summon (and the detach cost's Lua), and its text with the materials."""
    syn, xyz = card.get('synchro'), card.get('xyz')
    lines = []
    if isinstance(syn, dict):
        tf, _, _ = _filter(syn.get('tuner'), randomizer)
        nf = syn.get('nontuner') or {}
        k, v = nf.get('k', 'any'), nf.get('v')
        if k == 'race' and _bits(randomizer.RACES, v):
            nlua = f'Synchro.NonTunerEx(Card.IsRace,{_bits(randomizer.RACES, v)})'
        elif k == 'attr' and _bits(randomizer.ATTRIBUTES, v):
            nlua = f'Synchro.NonTunerEx(Card.IsAttribute,{_bits(randomizer.ATTRIBUTES, v)})'
        else:
            nlua = 'Synchro.NonTuner(nil)'
        lines.append(f"Synchro.AddProcedure(c,{tf},1,1,{nlua},{int(syn.get('min') or 1)},{min(99, int(syn.get('max') or 99))})")
    elif isinstance(xyz, dict):
        f, _, _ = _filter(xyz.get('filter'), randomizer)
        lines.append(f"Xyz.AddProcedure(c,{f},{int(card.get('level') or 4)},{int(xyz.get('count') or 2)})")
    if lines:
        lines.append('c:EnableReviveLimit()')
        script = script.replace('function s.initial_effect(c) ', 'function s.initial_effect(c) ' + ' '.join(lines) + ' ', 1)
    extra = [DETACH_LUA] if 'k="detach"' in script else []
    extra += [_event_lua(k, test) for k, test in EVENT_LUA.items() if f'k="{k}"' in script]
    if extra:
        script = script.replace('local s,id=GetID()', '\n'.join(extra) + '\nlocal s,id=GetID()', 1)
    words = material_text(card, randomizer)
    if words and not card.get('desc'):
        text = words + ('\n' + text if text else '')
    return script, text

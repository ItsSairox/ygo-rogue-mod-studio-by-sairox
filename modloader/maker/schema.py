"""What the Mod Maker edits: one description per kind of mod content, read by the browser (forms) and by Python
(checks before saving and exporting). No-code first: every field has a form widget; raw JSON and code live only in the
"Advanced" parts.

Field types (the browser's form.js draws each):
  text, textarea, int, number, bool, select (options), era, image (dir), ref (kind, multi, extra), cards (card ids),
  cardnames (card names), unlock, slot_weights, slot_foils, rarity_weights, pack_cards, tiers (opponent decks),
  list (fields: a list of small forms), studio_effects, blocks (relic effect blocks), archetype, json (advanced only).
Fields the form does not know stay in the record untouched (round trip), and show under Advanced.
"""
import math

ERAS = [[0, 'Duel Monsters'], [1, 'GX'], [2, "5D's"], [3, 'ZEXAL'], [4, 'ARC-V'], [5, 'VRAINS'], [6, 'SEVENS'], [7, 'GO RUSH!!']]
RARITIES = ['Common', 'Rare', 'Super Rare', 'Ultra Rare']
FINISHES = [['common', 'Normal (N)'], ['rare', 'Rare (R)'], ['super', 'Super Rare (SR)'], ['ultra', 'Ultra Rare (UR)'],
            ['secret', 'Secret Rare (ScR)'], ['ultimate', 'Ultimate Rare (UtR)'], ['ghost', 'Ghost Rare (GR)']]
METRICS = [['wins', 'Runs won'], ['runs', 'Runs played'], ['victories', 'Runs won, challenge runs included'], ['max_gold', 'Most coins held'],
           ['max_bought', 'Most purchases in a run'], ['max_artifacts', 'Most relics held'],
           ['decks_bought', 'Decks bought'], ['highest_challenge_level', 'Highest Challenge Level beaten'],
           ['packs_variety', 'Different packs in one run'], ['singles_bought', 'Single cards bought'],
           ['relic_variety', 'Different relics held']]
# Special conditions (the game's character_progression.py): done once, so their target is 1.
SPECIAL = [['six_attributes', 'Win a duel with monsters of all six Attributes in the Deck'],
           ['tribute_roster', 'Win a duel with 6 or more Level 5+ monsters in the Deck'],
           ['ten_thousand_lp', 'Win a duel with 10,000 LP or more'],
           ['singleton_win', 'Win a duel with no card twice in the Deck'],
           ['clutch_boss', 'Beat a boss with 500 LP or less left'],
           ['two_rituals', 'Ritual Summon twice in one duel'],
           ['five_banished', 'Banish 5 cards in one duel'],
           ['fusion_win', 'Win a duel with a Fusion Summon'],
           ['sixty_win', 'Win a duel with a 60-card Deck'],
           ['normal_win', 'Win a duel with only monsters in the Deck'],
           ['champion_win', 'Beat the World Champion'],
           ['relicless_shop', 'Win a run without buying a relic'],
           ['frugal_run', 'Win a run without buying cards'],
           ['dice_and_coins', 'Roll dice and toss coins (count)']]
METRICS = METRICS + SPECIAL
RELIC_TAGS = ['offense', 'defense', 'healing', 'draw', 'economy', 'other']
RELIC_RARITY = [['common', 'Common (1)'], ['uncommon', 'Uncommon (1/2)'], ['rare', 'Rare (1/4)'],
                ['very_rare', 'Very rare (1/10)'], ['legendary', 'Legendary (1/20)']]
STUDIO_EFFECTS = [['archetype_atk', 'Archetype monsters gain ATK'],
                  ['archetype_szone_atk', 'Archetype monsters gain ATK per archetype card in the Spell & Trap Zone'],
                  ['atk', 'Your monsters of a Type/Attribute gain ATK'], ['def', 'Your monsters of a Type/Attribute gain DEF'],
                  ['both', 'Your monsters of a Type/Attribute gain ATK and DEF']]
START_RELIC_EXTRA = [['random', 'Random relic'], ['random_archetype', 'Random archetype relic'], ['none', 'No relic']]
PACK_EXTRA = [['character', "The duelist's own character pack"]]


def F(key, label, type='text', **kw):
    return dict(key=key, label=label, type=type, **kw)


UNLOCK_HELP = ('Who can play this right away? Pick a condition to lock it. "Run won with a duelist" also works with '
               'duelists of other mods: they are named by their fixed key, so the condition survives updates.')

LOADOUT_FIELDS = [
    F('name', 'Loadout name', required=True),
    F('sprite', 'Portrait for this loadout (optional)', 'image', dir='assets/mods/{mod}/characters', value='assets', unique=True, help='Shown instead of the duelist\'s portrait while this loadout is picked.'),
    F('cards', 'Signature cards', 'cardnames', help='Every run with this loadout starts with these cards.'),
    F('starter_core', 'Guaranteed starting cards', 'cardnames'),
    F('starting_relic', 'Starting relic', 'ref', kind='relics', extra=START_RELIC_EXTRA),
    F('more_starting_relics', 'More starting relics', 'ref', kind='relics', multi=True, extra=START_RELIC_EXTRA),
    F('starting_packs', 'Starting packs (in order)', 'ref', kind='packs', multi=True, max=6, extra=PACK_EXTRA, ordered=True),
    F('unlock_level', 'Unlocked by beating Challenge Level', 'select', options=[[i, f'Level {i}' if i else 'Open from the start'] for i in range(7)], default=2),
    F('unlock', 'Or unlocked by a condition', 'unlock', help=UNLOCK_HELP),
]

KINDS = {
    'packs': dict(
        label='Boosters', one='Booster', file='packs.json', id='id', icon='pack', image_field='image',
        help='Packs players buy in the shop or get as character packs. Card rarity decides how strong a pull is; the foil is luck.',
        columns=[['name', 'Name'], ['era', 'Era'], ['draft_only', 'Character pack'], ['cards', 'Cards']],
        sections=[
            dict(title='Basics', fields=[
                F('name', 'Name', required=True), F('era', 'Era', 'era'),
                F('image', 'Booster picture', 'image', dir='assets/packs', value='path', help='Transparent PNG works. The game shows it as the pack.'),
                F('draft_only', 'Character pack (only through its duelist, never in the random shop slots)', 'bool'),
                F('price', 'Price in coins', 'int', min=0, max=9999, placeholder='35'),
                F('shop_chance', 'Share of shops that stock it (0 to 1, empty = normal)', 'number', min=0, max=1),
                F('characters', 'Only in the shops of these duelists', 'ref', kind='characters', multi=True),
            ]),
            dict(title='Cards and rarities', fields=[
                F('cards', 'Cards in this booster', 'pack_cards',
                  help='Add cards and give each a rarity. A card\'s weight makes it more or less likely inside its rarity.'),
            ]),
            dict(title='Odds', fields=[
                F('slot_weights', 'Rarity per slot (9 slots)', 'slot_weights',
                  help='Each slot of the pack rolls its own rarity. Slot 9 is the last, most generous card.'),
                F('slot_foils', 'Foil per slot (9 slots)', 'slot_foils',
                  help='Every pulled copy rolls its foil from its slot, whatever the card is. Ghost Rare only happens in the last slot.'),
            ]),
            dict(title='Unlock', fields=[F('unlock', 'Locked until', 'unlock', help=UNLOCK_HELP)]),
        ]),
    'characters': dict(
        label='Duelists', one='Duelist', file='characters.json', id='key', icon='person', image_field='sprite',
        help='Playable duelists and opponents. One duelist can be both.',
        columns=[['name', 'Name'], ['era', 'Era'], ['playable', 'Playable'], ['opponent', 'Opponent'], ['unlock', 'Unlock']],
        sections=[
            dict(title='Basics', fields=[
                F('name', 'Name', required=True), F('era', 'Era', 'era'),
                F('era_name', 'Name of the era (optional)', help='Era Mode shows this name for the era, e.g. for your own era. '
                  'Leave empty to use the usual name. One duelist of the era is enough. Era Mode\'s journey grows by 9 duels '
                  'for each era that has opponents, without a gap.'),
                F('sprite', 'Portrait', 'image', dir='assets/mods/{mod}/characters', value='assets', required=True),
                F('background', 'Background picture (character screen)', 'image', dir='assets/mods/{mod}/character-backgrounds', value='assets'),
                F('playable', 'Playable', 'bool', default=True),
                F('key', 'Fixed key', 'readonly', help='Other mods and unlock conditions name this duelist by this key. It never changes.'),
            ]),
            dict(title='Starting gear', fields=[
                F('pack', 'Character pack', 'ref', kind='packs', required=True),
                F('loadout_name', 'Name of the main loadout', placeholder='Standard'),
                F('cards', 'Signature cards', 'cardnames'),
                F('starter_core', 'Guaranteed starting cards', 'cardnames'),
                F('starting_relic', 'Starting relic', 'ref', kind='relics', extra=START_RELIC_EXTRA),
                F('more_starting_relics', 'More starting relics', 'ref', kind='relics', multi=True, extra=START_RELIC_EXTRA),
                F('starting_packs', 'Starting packs (in order)', 'ref', kind='packs', multi=True, max=6, extra=PACK_EXTRA, ordered=True,
                  help='The game\'s duelists start with 4: their character pack twice, then two supporting packs.'),
                F('theme', 'Theme shown on the character screen'), F('bonus', 'Bonus text'),
            ]),
            dict(title='More loadouts', fields=[
                F('loadouts', 'Extra loadouts (up to 3)', 'list', fields=LOADOUT_FIELDS, max=3, item='Loadout'),
            ]),
            dict(title='Unlock', fields=[F('unlock', 'Locked until', 'unlock', help=UNLOCK_HELP)]),
            dict(title='As an opponent', fields=[
                F('opponent', 'Opponent decks', 'tiers',
                  help='Three tiers: early, middle and late in a run. Give each tier one or more decks; an encounter picks one.'),
                F('boss_allowed', 'Can be a boss', 'bool', default=True),
                F('duel_background', 'Duel background', 'image', dir='assets/mods/{mod}/backgrounds', value='assets'),
            ]),
        ]),
    'relics': dict(
        label='Relics', one='Relic', file='relics.json', id='key', icon='gem', image_field='art',
        help='Relics change duels or runs. Build effects from blocks; no code needed.',
        columns=[['name', 'Name'], ['price', 'Price'], ['era', 'Era'], ['fused_from', 'Fusion of']],
        sections=[
            dict(title='Basics', fields=[
                F('name', 'Name', required=True), F('era', 'Era', 'era'),
                F('art', 'Picture', 'relic_art', help='Pick a card to use its artwork, or upload your own square picture.'),
                F('description', 'Text (empty = written from the effects)', 'textarea'),
                F('price', 'Price in coins', 'int', min=0, max=9999),
                F('rarity', 'How often it is offered', 'select', options=RELIC_RARITY, empty='Normal'),
                F('tag', 'Group', 'select', options=[[t, t.capitalize()] for t in RELIC_TAGS]),
                F('key', 'Fixed key', 'readonly'),
            ]),
            dict(title='Fusion', fields=[
                F('fused_from', 'Fuses from these relics', 'ref', kind='relics', multi=True,
                  help='Two or more relics. Once a player owns them all, they fuse into this one.'),
                F('needed', 'Pieces needed (empty = all)', 'int', min=2, max=10),
            ]),
            dict(title='Effects', fields=[
                F('blocks', 'Effects', 'blocks', help='When something happens, if conditions hold, do actions.'),
                F('studio_effects', 'Archetype effects', 'studio_effects', max=4),
            ]),
            dict(title='Unlock', fields=[F('unlock', 'Locked until', 'unlock', help=UNLOCK_HELP)]),
        ]),
    'decks': dict(
        label='Decks', one='Deck', icon='deck', id='id',
        help='Decks for opponents. Build them with the deck builder or import .ydk files.',
        columns=[['name', 'Name'], ['main', 'Main'], ['extra', 'Extra'], ['ai_profile', 'AI']]),
    'cards': dict(
        label='Cards', one='Card', file='cards/cards.json', id='id', icon='card',
        help='Cards your mod adds. Import them by name or ID; the Maker fetches text, data and artwork.',
        columns=[['name', 'Name'], ['era', 'Era'], ['type', 'Type'], ['archetypes', 'Archetypes']],
        sections=[dict(title='Card', fields=[
            F('name', 'Name', required=True), F('era', 'Era', 'era'), F('desc', 'Card text', 'textarea'),
            F('atk', 'ATK', 'int'), F('defense', 'DEF', 'int'), F('level', 'Level / Rank', 'int', min=0, max=13),
        ])]),
}

# Custom cards: what the game's cards/cards.json takes (docs/modding/MODDING.md, "Cards").
CARD_TYPES = [['Normal Monster', 'Normal Monster (no effect)'], ['Effect Monster', 'Effect Monster'],
              ['Flip Effect Monster', 'Flip Effect Monster'], ['Fusion Monster', 'Fusion Monster'],
              ['Ritual Monster', 'Ritual Monster'], ['Ritual Effect Monster', 'Ritual Effect Monster'],
              ['Synchro Monster', 'Synchro Monster'], ['XYZ Monster', 'Xyz Monster'],
              ['Spirit Monster', 'Spirit Monster'], ['Toon Monster', 'Toon Monster'], ['Union Effect Monster', 'Union Monster'],
              ['Gemini Monster', 'Gemini Monster'], ['Token', 'Token (only made by effects)'], ['Spell Card', 'Spell Card'],
              ['Trap Card', 'Trap Card']]
MONSTER_RACES = ['Aqua', 'Beast', 'Beast-Warrior', 'Creator God', 'Cyberse', 'Dinosaur', 'Divine-Beast', 'Dragon', 'Fairy', 'Fiend',
                 'Fish', 'Insect', 'Machine', 'Plant', 'Psychic', 'Pyro', 'Reptile', 'Rock', 'Sea Serpent', 'Spellcaster', 'Thunder',
                 'Warrior', 'Winged Beast', 'Wyrm', 'Zombie']
SPELL_RACES = ['Normal', 'Quick-Play', 'Continuous', 'Equip', 'Field', 'Ritual']
TRAP_RACES = ['Normal', 'Continuous', 'Counter']
ATTRIBUTES = ['DARK', 'LIGHT', 'EARTH', 'WATER', 'FIRE', 'WIND', 'DIVINE']
CHAIN_ASK = [['any', 'whenever possible'], ['summon', 'a monster is Summoned'], ['attack', 'an attack is declared'],
             ['chain', 'in answer to a chain'], ['damage_step', 'in the Damage Step'], ['before_battle', "end of the opponent's Main Phase 1"],
             ['battle_start', 'start of the Battle Phase'], ['draw_phase', 'Draw Phase'], ['standby', 'Standby Phase'],
             ['end_phase', 'End Phase'], ['set', 'a card is Set'], ['destroyed', 'a card is destroyed'], ['to_grave', 'a card goes to the GY'],
             ['damage', 'damage is taken'], ['recover', 'LP are gained'], ['draw', 'a card is drawn'], ['position', 'a position changes']]
CARD_TEXT_HELP = 'Leave it empty: the game writes the text from the effects, in every language. Text you write here is shown instead.'
KINDS['cards']['custom_sections'] = [
    dict(title='Card', fields=[
        F('name', 'Name', required=True), F('era', 'Era', 'era'),
        F('type', 'Card', 'card_basics'),
        F('archetypes', 'Archetypes', 'archetypes', help='The card is in every archetype its name says ("Red-Eyes ..."). Add more here, or a new archetype of your mod.'),
        F('desc', 'Card text', 'textarea', help=CARD_TEXT_HELP),
    ]),
    dict(title='Effects', fields=[F('effects', 'Effects', 'card_effects')]),
    dict(title='Summoning', fields=[
        F('materials', 'Fusion Materials', 'materials', help='At least 2. Polymerization and other Fusion Spells then Fusion Summon it.'),
        F('synchro', 'Synchro Materials', 'synchro', help='1 Tuner and the non-Tuner monsters whose Levels add up to this card\'s Level.'),
        F('xyz', 'Xyz Materials', 'xyz', help='Monsters with the same Level as this card\'s Rank. They stay under it as materials its effects can detach (cost block "Detach").'),
        F('ritual_for', 'Ritual Monster it summons', 'card_ritual', help='Only for a Ritual Spell: the player Tributes monsters whose Levels add up to that monster\'s Level.'),
        F('chain_ask', 'When "Chain sometimes" asks about this card', 'checks', options=CHAIN_ASK,
          help='Without a choice the game asks when a monster is Summoned, an attack is declared or an effect is activated.'),
    ]),
    dict(title='Picture', fields=[F('art', 'Card picture', 'card_art')]),
]

SLEEVE_TIERS = [['', 'Plain'], ['bronze', 'Bronze'], ['silver', 'Silver'], ['gold', 'Gold'], ['rainbow', 'Rainbow']]
KINDS.update({
    'achievements': dict(
        label='Achievements', one='Achievement', file='achievements.json', id='id', icon='trophy', image_field='image',
        help='Goals players see in Collection › Achievements. Duelists, loadouts, boosters and relics can be locked until one is done.',
        columns=[['name', 'Name'], ['target', 'Target']],
        sections=[dict(title='Achievement', fields=[
            F('name', 'Name', required=True), F('description', 'What to do', 'textarea'),
            F('metric', 'Counts', 'select', options=METRICS),
            F('target', 'Target', 'int', min=1, default=1),
            F('reward', 'Reward text'),
            F('image', 'Picture', 'image', dir='assets/achievements', value='assets'),
            F('id', 'Fixed id (use it in unlock conditions)', 'readonly'),
        ])]),
    'curses': dict(
        label='Curses', one='Curse', file='curses.json', id='key', icon='skull', image_field='icon',
        help='Curses come with boss duels. "You" is the player, "opponent" the boss.',
        columns=[['name', 'Name']],
        sections=[dict(title='Curse', fields=[
            F('name', 'Name', required=True), F('description', 'Text (empty = written from the effects)', 'textarea'),
            F('icon', 'Icon', 'image', dir='assets/curses', value='file'),
            F('blocks', 'Effects', 'blocks', help='The same effect blocks as relics, for one duel.'),
            F('key', 'Fixed key', 'readonly'),
        ])]),
    'starter_decks': dict(
        label='Starter decks', one='Starter deck', file='starter-decks.json', id='id', icon='box', image_field=None,
        help='Decks the shop sometimes offers: taking one replaces every card the player owns.',
        columns=[['name', 'Name'], ['cards', 'Cards']],
        sections=[dict(title='Starter deck', fields=[
            F('name', 'Name', required=True),
            F('cards', 'Cards (40 to 60, 3 copies at most)', 'deck_cards'),
        ])]),
    'sleeves': dict(
        label='Card sleeves', one='Sleeve', file='sleeves.json', id='id', icon='sleeve', image_field='image',
        help='Card backs players unlock and pick. Looks only: no trust question.',
        columns=[['name', 'Name'], ['tier', 'Shine']],
        sections=[dict(title='Sleeve', fields=[
            F('name', 'Name', required=True), F('text', 'How to unlock it (shown to players)'),
            F('image', 'Sleeve picture (2:3, e.g. 400 × 580)', 'image', dir='assets/sleeves', value='path'),
            F('tier', 'Shine', 'select', options=SLEEVE_TIERS),
            F('rule', 'Unlocked by', 'unlock', sleeve=True),
        ])]),
    'shop_items': dict(
        label='Shop specials', one='Special', file='shop.json', path=['items'], id='id', icon='shop', image_field='icon',
        help='Things to buy in the shop\'s Specials row, next to the relics.',
        columns=[['name', 'Name'], ['price', 'Price']],
        sections=[dict(title='Special', fields=[
            F('name', 'Name', required=True), F('text', 'Text', 'textarea'),
            F('price', 'Price in coins', 'int', min=0, max=9999),
            F('icon', 'Icon', 'image', dir='assets/shop', value='path'),
            F('chance', 'Share of shops that have it (0 to 1)', 'number', min=0, max=1, default=1),
            F('limit', 'How often one run can buy it (empty = no limit)', 'int', min=1, max=99),
            F('characters', 'Only in the shops of these duelists', 'ref', kind='characters', multi=True),
            F('gives', 'What buying it gives', 'gives'),
            F('unlock', 'Locked until', 'unlock', help=UNLOCK_HELP),
        ])]),
})

DOCUMENTS = {
    'shop_categories': dict(
        label='Shop categories', file='weights.json', path=['shop_categories'], icon='shop', extend='shop_categories',
        help='Card groups the shop sells together (archetype rows). Make a new category or extend one of the game\'s. '
             'Relics listed here favour the category\'s cards after a duel.',
        item='Category', fields=[
            F('name', 'Name (empty = keep the game\'s name)'),
            F('add_cards', 'Cards in this category', 'cards'),
            F('only_cards', 'Only the cards listed here (no automatic matches by Type or archetype)', 'bool'),
            F('remove_cards', 'Cards taken out of this category', 'cards'),
            F('add_relics', 'Relics that favour this category', 'ref', kind='relics', multi=True),
            F('remove_relics', 'Relics that no longer favour it', 'ref', kind='relics', multi=True),
        ]),
    'relic_weights': dict(
        label='Relic weights', file='weights.json', path=['relics'], icon='scale', keyed_by='relics',
        help='How likely each relic is offered. 1 = as usual, 2 = twice as likely, 0 = never.',
        item='Relic', fields=[
            F('weight', 'Weight', 'number', min=0, max=100, default=1),
            F('deck', "Use the game's deck-based boosts", 'bool', default=True),
        ]),
    'era_decks': dict(
        label='Decks per era', file='characters.json', path=['era_decks'], icon='person', keyed_by='characters',
        help='New decks for a duelist of an earlier era, from your era on: e.g. Zane plays Cyber Dragon Infinity in ZEXAL. '
             'Pick any duelist (the game\'s, another mod\'s or your own). In a run where this era is open (Era Journey: '
             'once it is reached), the duelist plays these decks instead of their own. Your decks are listed under Decks.',
        item='Duelist', fields=[
            F('era', 'From era', 'era', default=1),
            F('deck_alternatives', 'Decks from this era on', 'tiers',
              help='Three tiers: early, middle and late in a run. Give each tier one or more decks; an encounter picks one.'),
        ]),
    'lines': dict(
        label='Opponent lines', file='lines.json', path=['opponents'], icon='speech', keyed_by='characters',
        help='What opponents say when a duel starts, in boss duels, and when they win or lose. One line is picked at random.',
        item='Opponent', fields=[
            F('start', 'At the start of a duel (one line per row)', 'lines'),
            F('boss_start', 'At the start of a boss duel', 'lines'),
            F('win', 'When they win', 'lines'),
            F('lose', 'When they lose', 'lines'),
        ]),
}


def era_name(v):
    return dict(ERAS).get(v, str(v))


def check_weights(row, keys, label):
    if not isinstance(row, dict) or not row:
        raise ValueError(f'{label}: give at least one weight')
    for k, v in row.items():
        if k not in keys:
            raise ValueError(f'{label}: unknown "{k}"')
        if type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 10000:
            raise ValueError(f'{label}: weights are numbers from 0 to 10000')
    if not any(row.values()):
        raise ValueError(f'{label}: at least one weight must be above 0')


def public():
    """The schema as the browser reads it."""
    return dict(kinds=KINDS, documents=DOCUMENTS, eras=ERAS, rarities=RARITIES, finishes=FINISHES, metrics=METRICS,
                studio_effects=STUDIO_EFFECTS, card_types=CARD_TYPES, monster_races=MONSTER_RACES, spell_races=SPELL_RACES,
                trap_races=TRAP_RACES, attributes=ATTRIBUTES)

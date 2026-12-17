"""Mod Maker checks against a real game folder and a real mod (the GX mod in tests/fixtures).

  python -B modloader/maker/test_maker.py --game <game folder> --mod tests/fixtures/<mod>.ygomod

1. The mod opens and every entry saves unchanged (boosters, duelists, relics, and every other kind it has).
2. One new entry of every kind is made the way the forms make it, and passes the checks.
3. Wrong entries get a message for the person, not a crash.
4. The export is a mod the game's own format check accepts.
5. The server only answers its own page with the right token.
The project the test makes is deleted at the end; a project of the same mod already in the game folder stops the test.
"""
import argparse, copy, io, json, re, shutil, subprocess, sys, tempfile, threading, urllib.request, urllib.error, uuid, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from maker.project import Maker, Problem  # noqa: E402
from maker import schema, server  # noqa: E402
import native as n  # noqa: E402

FAILS = []


def check(ok, text):
    print(('ok   ' if ok else 'FAIL ') + text, flush=True)
    if not ok:
        FAILS.append(text)


def expect_problem(fn, words, text):
    try:
        fn()
    except Problem as e:
        return check(words.lower() in str(e).lower(), f'{text}: "{str(e)[:120]}"')
    except Exception as e:  # anything else is a crash the person would see as "Something went wrong"
        return check(False, f'{text}: crashed with {e.__class__.__name__}: {e}')
    check(False, text + ': no message')


def png(w=64, h=64, color=(200, 40, 40, 255)):
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGBA', (w, h), color).save(buf, 'PNG')
    return buf.getvalue()


def roundtrip(m):
    root = m.ws.project
    for kind, k in schema.KINDS.items():
        if kind in ('decks', 'cards') or not (root / k['file']).is_file():
            continue
        before = (root / k['file']).read_text(encoding='utf8')
        rows = m._own_rows(kind)
        for r in rows:
            form = json.loads(json.dumps(m.get(kind, r[k['id']])))
            m.save(kind, form)
        after = (root / k['file']).read_text(encoding='utf8')
        check(json.loads(before) == json.loads(after), f'{kind}: {len(rows)} entries open and save unchanged')
    # Decks keep their cards and names.
    decks = m.list('decks')[:25]
    before = {d['key']: m.get('decks', d['key']) for d in decks}
    for key, d in before.items():
        m.save('decks', copy.deepcopy(d))
    check(all(m.get('decks', k) == v for k, v in before.items()), f'decks: {len(decks)} open and save unchanged')


def make_everything(m):
    cards = [c for c in m.ws.cards.values() if 'Monster' in c.get('type', '') and not int(c.get('data', {}).get('type', 0)) & (0x40 | 0x2000 | 0x800000)]
    spells = [c for c in m.ws.cards.values() if 'Spell' in c.get('type', '')]
    ids = [c['id'] for c in cards[:12]]
    made = {}
    # A booster with a picture.
    p = m.blank('packs')
    p.update(name='Test Booster', cards=[dict(id=i, rarity=['Common', 'Rare', 'Super Rare', 'Ultra Rare'][j % 4], weight=1 if j % 3 else 0.5) for j, i in enumerate(ids)])
    p['image'] = m.upload_image('packs', 'image', p['id'], png(200, 300))
    made['packs'] = m.save('packs', p)
    rec = next(r for r in m._own_rows('packs') if r['id'] == made['packs'])
    check(len(rec['common']) == 3 and len(rec['rare']) == 9 and rec['rarities'][str(ids[1])] == ['Rare'], 'booster: cards split into common and rare lists with their rarities')
    check(rec['slot_weights'] and rec['slot_foils'] and (m.ws.project / rec['image']).is_file(), 'booster: slot and foil odds and the picture are saved')
    # A relic with an effect, an archetype effect and a fusion.
    r = m.blank('relics')
    r.update(name='Test Relic', art=cards[0]['name'], blocks=[{'when': {'k': 'duel_start'}, 'if': [], 'do': [{'k': 'gain_lp', 'n': 500}]}],
             studio_effects=[{'kind': 'archetype_atk', 'amount': 200, 'filter': '0xf'}])
    made['relics'] = m.save('relics', r)
    f = m.blank('relics')
    f.update(name='Test Fusion', fused_from=[made['relics'], 'mage'], description='Both relics at once.')
    made['fusion'] = m.save('relics', f)
    # A deck and a duelist that is playable and an opponent, with a loadout and unlocks.
    main = [c['id'] for c in cards[:14] for _ in range(3)][:40]
    made['decks'] = m.save('decks', dict(key=m.blank('decks')['key'], name='Test Deck', sections=dict(main=main, extra=[], side=[]), ai_profile='native'))
    ydk = '#created by test\n#main\n' + '\n'.join(map(str, main)) + '\n99999999\n#extra\n!side\n' + str(next(i for i in m.ws.cards if i not in main)) + '\n'
    got = m.import_deck('Test_Ydk_Deck.ydk', ydk.encode())
    check(got['main'] == len(main) and got['side'] == 1 and got['missing'] == [99999999] and got['name'] == 'Test Ydk Deck',
          'a .ydk file becomes a deck, unknown cards are reported')
    m.delete('decks', got['key'])
    c = m.blank('characters')
    sprite = m.upload_image('characters', 'sprite', c['key'], png(300, 400))
    other = next(x for x in m.ws.characters.values() if x.get('key') and x.get('playable', True))
    c.update(name='Test Duelist', sprite=sprite, pack=made['packs'], cards=[cards[0]['name']], starting_relic=made['relics'],
             starting_packs=[made['packs'], 'character', made['packs'], made['packs']],
             unlock={'metric': 'won_as:' + other['key'], 'target': 1, 'description': 'Win a run with ' + other['name']},
             opponent=[[made['decks']], [made['decks']], [made['decks']]],
             loadouts=[{'name': 'Second', 'unlock_level': 1, 'cards': [cards[1]['name']], 'starting_relic': 'random'},
                       {'name': 'Third', 'unlock': {'metric': 'clutch_boss', 'target': 1, 'description': 'Beat a boss with 500 LP or less left'}}])
    made['characters'] = m.save('characters', c)
    rec = next(x for x in m._own_rows('characters') if x['key'] == made['characters'])
    check(rec['opponent']['decks'] == [made['decks']] * 3 and rec['opponent']['deck_alternatives'] == [[made['decks']]] * 3, 'duelist: opponent tiers are saved as decks and deck_alternatives')
    check(rec['unlock']['metric'] == 'won_as:' + other['key'] and len(rec['loadouts']) == 2, 'duelist: unlock by a fixed duelist key and two loadouts are saved')
    # The rest of the kinds.
    a = m.blank('achievements'); a.update(name='Test Achievement', metric='victories', target=3, description='Win 3 runs')
    made['achievements'] = m.save('achievements', a)
    cu = m.blank('curses'); cu.update(name='Test Curse', blocks=[{'when': {'k': 'standby', 'whose': 'you'}, 'do': [{'k': 'lose_lp', 'n': 300}]}])
    made['curses'] = m.save('curses', cu)
    sd = m.blank('starter_decks'); sd.update(name='Test Starter', cards=main)
    made['starter_decks'] = m.save('starter_decks', sd)
    sl = m.blank('sleeves'); sl.update(name='Test Sleeve', tier='gold', rule={'metric': 'achievement:' + made['achievements']})
    sl['image'] = m.upload_image('sleeves', 'image', sl['id'], png(400, 580))
    made['sleeves'] = m.save('sleeves', sl)
    si = m.blank('shop_items'); si.update(name='Test Tent', text='Gain 1000 LP.', gives={'lp': 1000}, limit=2)
    made['shop_items'] = m.save('shop_items', si)
    m.save_document('shop_categories', {**m.document('shop_categories'), 'test_cat': {'name': 'Test Category', 'add_cards': ids[:5], 'only_cards': True, 'add_relics': [made['relics']]}, 'Dragon': {'add_relics': [made['relics']]}})
    m.save_document('relic_weights', {**m.document('relic_weights'), made['relics']: {'weight': 2, 'deck': False}})
    m.save_document('lines', {**m.document('lines'), made['characters']: {'start': ['Let us duel!'], 'win': ['Too easy.']}})
    # Decks per era (Andi 2026-12-17): a game duelist (Yami Yugi, "0") plays the mod's deck from era 2 on.
    m.save_document('era_decks', {'0': {'era': '2', 'deck_alternatives': [[made['decks']]] * 3}})
    check(m.document('era_decks') == {'0': {'era': 2, 'deck_alternatives': [[made['decks']]] * 3}}, 'decks per era: saved with the era as a number')
    try:
        m.save_document('era_decks', {'0': {'era': 2, 'deck_alternatives': [[made['decks']], [], []]}})
        check(False, 'decks per era: a tier without a deck is refused')
    except Problem:
        pass
    for kind in ('achievements', 'curses', 'starter_decks', 'sleeves', 'shop_items'):
        check(any(str(x[schema.KINDS[kind]['id']]) == made[kind] for x in m._own_rows(kind)), f'{kind}: a new entry is saved')
    problems = [p for p in m.validate() if 'Test' in p['text']]
    check(not problems, 'new entries pass the checks' + (': ' + '; '.join(p['text'] for p in problems) if problems else ''))
    return made, ids


def custom_cards(m, made):
    """New cards of the mod's own: stats, effects from the game's blocks with the game's text, a Fusion, a Ritual Spell,
    an artwork the Maker draws the card around, and refusals of what the game cannot build."""
    B = m.card_blocks()
    check(len(B['blocks']) > 1000 and {'n', 'side', 'zone', 'filter'} <= set(B['params']), f"the game's card blocks load ({len(B['blocks'])} blocks)")
    c = m.blank('cards')
    check(c['_custom'] and 201_000_000 <= int(c['id']) <= 299_999_999, 'a new card gets an ID of the mod\'s own range')
    c.update(name='Test Sprite', type='Effect Monster', race='Fairy', attribute='LIGHT', level=4, atk=1500, defense=1000,
             effects=[{'kind': 'activated', 'conds': [{'k': 'summoned'}], 'costs': [{'k': 'lp', 'n': 500}], 'acts': [{'k': 'draw', 'n': 2}],
                       'limits': [{'k': 'hopt'}], 'others': []},
                      {'kind': 'activated', 'conds': [], 'costs': [], 'limits': [{'k': 'opt'}], 'others': [],
                       'acts': [{'k': 'move_target', 'side': 'opp', 'zone': 'mzone', 'kind': 'monster', 'n': 1, 'to': 'destroy', 'filter': 'monster your opponent controls'}]}])
    pv = m.card_preview(c)
    check(not pv['problem'] and 'draw 2 cards' in pv['text'] and 'destroy it' in pv['text'], 'the game writes the card text from the blocks: ' + (pv['text'] or str(pv['problem'])))
    made['card'] = m.save('cards', c)
    rec = next(r for r in m.ws.records('Cards') if str(r['id']) == made['card'])
    check(rec['data']['type'] == 0x21 and rec['data']['race'] == 0x4 and rec['data']['attribute'] == 0x10 and not rec.get('image'),
          'the card is saved with the engine data the game expects')
    value = m.upload_image('cards', 'art', made['card'], png(500, 500))
    art = m.ws.project / 'cards/art' / f"{made['card']}.png"
    check(value == 'artwork' and art.is_file() and m.ws.has_art(int(made['card'])), 'a square artwork becomes a whole card picture')
    value = m.upload_image('cards', 'art', made['card'], png(421, 614))
    check(value == 'whole' and not (m.ws.project / 'reports/maker-art' / f"{made['card']}.png").exists(), 'a whole card picture is used as it is')
    f = m.blank('cards')
    f.update(name='Test Fusion', type='Fusion Monster', race='Dragon', attribute='DARK', level=7, atk=2500, defense=2000,
             materials=[{'k': 'code', 'v': int(made['card'])}, {'k': 'race', 'v': 'Dragon'}])
    made['fusion_card'] = m.save('cards', f)
    check(m.card_preview(f)['text'].startswith('"Test Sprite" + 1 Dragon monster'), 'a Fusion Monster gets its materials line')
    r = m.blank('cards')
    r.update(name='Test Ritual', type='Ritual Monster', race='Spellcaster', attribute='DARK', level=6, atk=2300, defense=2000)
    made['ritual_card'] = m.save('cards', r)
    sp = m.blank('cards')
    sp.update(name='Test Ritual Spell', type='Spell Card', race='Ritual', ritual_for=int(made['ritual_card']))
    made['ritual_spell'] = m.save('cards', sp)
    check('Test Ritual' in m.card_preview(sp)['text'], 'a Ritual Spell names its Ritual Monster')
    synchro_xyz(m, made)
    own_lua(m, made)
    bad = m.get('cards', made['card'])
    bad['effects'] = [{'kind': 'activated', 'acts': [{'k': 'no_such_block'}]}]
    expect_problem(lambda: m.save('cards', bad), 'unknown', 'an effect with a block the game does not know is refused')
    bad = m.get('cards', made['fusion_card'])
    bad['materials'] = bad['materials'][:1]
    expect_problem(lambda: m.save('cards', bad), '2 fusion materials', 'a Fusion Monster with one material is refused')
    bad = m.blank('cards')
    bad.update(name='Test Bad Level', type='Normal Monster', level=20)
    expect_problem(lambda: m.save('cards', bad), 'level', 'a Level above 12 is refused')
    problems = [p['text'] for p in m.validate() if 'Test' in p['text']]
    check(not problems, 'the new cards pass the checks' + (': ' + '; '.join(problems) if problems else ''))


def own_lua(m, made):
    """A card's own Lua script instead of blocks (cards/scripts/c<id>.lua, saved with the card as "_lua")."""
    c = m.blank('cards')
    check(c.get('_lua', ...) is None, 'a new card has no Lua script')
    c.update(name='Test Lua', type='Effect Monster', race='Spellcaster', attribute='DARK', level=4, atk=1600, defense=1200,
             effects=[{'kind': 'activated', 'conds': [{'k': 'summoned'}], 'costs': [], 'acts': [{'k': 'draw', 'n': 1}], 'limits': [], 'others': []}])
    r = m.card_lua(c)
    check(not r['problem'] and 'Randomizer.BuildReal(c,s,id)' in r['script'] and 'draw 1 card' in r['text'],
          'the blocks become the Lua script the game makes from them, with their text')
    ex = m.card_lua({**c, 'effects': []})
    check('function s.initial_effect(c)' in ex['script'] and not ex['from_blocks'], 'a card without blocks starts from an example script')
    made['lua_card'] = key = m.save('cards', c)
    path = m.ws.project / 'cards/scripts' / f'c{key}.lua'
    f = m.get('cards', key)
    f.update(_lua=r['script'], effects=[], desc='')
    expect_problem(lambda: m.save('cards', f), 'card text', 'a Lua card without card text is refused')
    check(not path.exists(), 'a refused save writes no script')
    f['desc'] = r['text']
    f['strings'] = ['Draw']
    m.save('cards', f)
    g = m.get('cards', key)
    check(path.is_file() and g['_lua'].rstrip() == r['script'].rstrip() and not g.get('effects') and g.get('strings') == ['Draw'],
          'the script is saved as cards/scripts/c<id>.lua, the blocks are gone, the effect names are kept')
    test = m.card_test(g)
    check(test['script'] == g['_lua'] and test['card']['data']['code'] == int(key) and len(test['card']['strings']) == 16 and not test['problem'],
          'the test duel gets the card and its own script')
    blocks = m.card_test(m.get('cards', made['card']))
    check(not blocks['problem'] and 'Randomizer' in (blocks['script'] or ''), 'a card made of blocks is tested with the script the game makes')
    check('initial_effect' in (m.official_script(55144522) or ''), 'a real card\'s EDOPro script is found in the game folder (Pot of Greed)')
    expect_problem(lambda: m.save('cards', {**m.get('cards', key), '_lua': 'x' * (m.MAX_SCRIPT + 1)}), 'too long', 'a huge script is refused')
    g['_lua'] = None
    expect_problem(lambda: m.save('cards', g), 'no effect yet', 'back to blocks without blocks: the card has no effect')
    g['effects'] = c['effects']
    m.save('cards', g)
    check(not path.exists() and m.get('cards', key)['_lua'] is None, 'back to blocks deletes the script')
    g = m.get('cards', key)
    g['_lua'] = r['script']
    m.save('cards', g)
    m.delete('cards', key)
    check(not path.exists(), 'deleting the card deletes its script')


def synchro_xyz(m, made):
    """Studio Synchro and Xyz Monsters (modloader/studio_cards.py): materials, their own timing blocks, detach as a cost.
    tests/check_mod_campaign.py --card-duels summons them in the duel engine from the exported mod."""
    t = m.blank('cards')
    t.update(name='Test Tuner', type='Normal Monster', race='Machine', attribute='EARTH', level=3, atk=1000, defense=500, tuner=True)
    made['tuner'] = m.save('cards', t)
    rec = next(r for r in m.ws.records('Cards') if str(r['id']) == made['tuner'])
    check(rec['data']['type'] == 0x1011, 'a Tuner gets the Tuner type bit')
    s = m.blank('cards')
    s.update(name='Test Synchro', type='Synchro Monster', race='Dragon', attribute='WIND', level=7, atk=2500, defense=2000,
             synchro={'tuner': {'k': 'any'}, 'nontuner': {'k': 'any'}, 'min': 1, 'max': 99},
             effects=[{'kind': 'activated', 'conds': [{'k': 'synchro_summoned'}], 'costs': [], 'acts': [{'k': 'draw', 'n': 1}], 'limits': [], 'others': []}])
    pv = m.card_preview(s)
    check(pv['text'] == '1 Tuner + 1+ non-Tuner monsters\nIf this card is Synchro Summoned: You can draw 1 card.', 'a Synchro Monster gets its materials and timing: ' + (pv['text'] or str(pv['problem'])))
    made['synchro'] = m.save('cards', s)
    rec = next(r for r in m.ws.records('Cards') if str(r['id']) == made['synchro'])
    check(rec['data']['type'] == 0x2021, 'a Synchro Monster is saved as an Extra Deck monster')
    x = m.blank('cards')
    x.update(name='Test Xyz', type='XYZ Monster', race='Warrior', attribute='LIGHT', level=4, atk=2400, defense=1800, xyz={'count': 2, 'filter': {'k': 'any'}},
             effects=[{'kind': 'activated', 'conds': [], 'costs': [{'k': 'detach', 'n': 1}], 'limits': [{'k': 'opt'}], 'others': [],
                       'acts': [{'k': 'move_target', 'side': 'opp', 'zone': 'mzone', 'kind': 'monster', 'n': 1, 'to': 'destroy', 'filter': 'monster your opponent controls'}]}])
    pv = m.card_preview(x)
    check(pv['text'].startswith('2 Level 4 monsters\n') and 'detach 1 material from this card' in pv['text'], 'an Xyz Monster gets its materials and the detach cost: ' + (pv['text'] or str(pv['problem'])))
    made['xyz'] = m.save('cards', x)
    bad = m.get('cards', made['synchro'])
    bad['effects'][0]['conds'] = [{'k': 'special_summoned'}]
    expect_problem(lambda: m.save('cards', bad), 'synchro summoned', 'a Synchro Monster cannot use the Fusion/Ritual timing')
    bad = m.get('cards', made['fusion_card'])
    bad['effects'] = [{'kind': 'activated', 'costs': [{'k': 'detach', 'n': 1}], 'acts': [{'k': 'draw', 'n': 1}]}]
    expect_problem(lambda: m.save('cards', bad), 'only for xyz', 'detach is refused on a Fusion Monster')
    bad = m.blank('cards')
    bad.update(name='Test No Effect', type='Effect Monster', race='Machine', attribute='EARTH', level=3)
    expect_problem(lambda: m.save('cards', bad), 'no effect yet', 'an Effect Monster without an effect is refused')
    bad = m.blank('cards')
    bad.update(name='Test No Materials', type='Synchro Monster', race='Dragon', attribute='DARK', level=8)
    expect_problem(lambda: m.save('cards', bad), 'synchro materials', 'a Synchro Monster without materials is refused')


def dependencies(game, mod):
    """A new mod that builds on another: install its file, tick it, use its cards and relics without copying them."""
    m = Maker(game)
    rows = n.zip_entries(Path(mod))
    dep = json.loads(rows['mod.json'])
    dest = Path(game) / 'mods' / f"{dep['id']}.ygomod"
    had = dest.is_file()
    m.new('Dependency Test')
    folder = m.ws.project
    try:
        r = m.install_mod(Path(mod).name, Path(mod).read_bytes())
        check(r['id'] == dep['id'] and dest.is_file(), 'a mod file is installed into mods/ from the Maker')
        expect_problem(lambda: m.install_mod('x.ygomod', b'not a zip'), 'not a mod file', 'a file that is not a mod is refused')
        ids = [int(c['id']) for c in json.loads(rows['cards/cards.json'])['add'][:12]]
        p = m.blank('packs'); p.update(name='Dep Booster', cards=[dict(id=i, rarity=['Common', 'Rare', 'Super Rare', 'Ultra Rare'][j % 4], weight=1) for j, i in enumerate(ids)])
        expect_problem(lambda: m.save('packs', p), dep['name'], 'cards of an installed mod that is not needed yet point to that mod')
        m.save_manifest(dict(m.ws.manifest, requires=[dep['id']]))
        cat = m.catalog()
        from_dep = [c for c in cat['cards'] if c[11] == dep['name']]
        relic = next((x for x in cat['relics'] if x['source'] == dep['name']), None)
        check(len(from_dep) >= 12 and relic, f"the needed mod's cards ({len(from_dep)}) and relics show up with their source")
        info = next(x for x in m.installed_mods() if x['id'] == dep['id'])
        check(info['needed'] and info['counts']['cards'] >= 12, 'the list of mods says what the needed mod brings')
        made = m.save('packs', p)
        check(made and not m.ws.problem, 'a booster of the needed mod\'s cards is saved')
        f = m.blank('relics'); f.update(name='Dep Fusion', fused_from=[relic['key'], 'mage'], description='Both at once.')
        m.save('relics', f)
        problems = [x['text'] for x in m.validate() if 'image missing' not in x['text']]
        check(not problems, 'the mod that builds on another passes the checks' + (': ' + '; '.join(problems[:3]) if problems else ''))
        m.save_manifest(dict(m.ws.manifest, requires=[dep['id'], 'no_such_mod_here']))
        check('not installed' in m.summary()['problem'] and any(c[11] == dep['name'] for c in m.catalog()['cards']),
              'a missing needed mod is named, the other needed mods still load')
    finally:
        m.ws.project = None
        shutil.rmtree(folder, ignore_errors=True)
        if not had:
            dest.unlink(missing_ok=True)


def wrong_entries(m, made, ids):
    p = m.blank('packs'); p.update(name='Too small', cards=[dict(id=i, rarity='Common', weight=1) for i in ids[:4]])
    expect_problem(lambda: m.save('packs', p), 'nine different cards', 'a booster with 4 cards is refused')
    p = m.blank('packs'); p.update(name='Bad odds', cards=[dict(id=i, rarity='Common', weight=1) for i in ids[:10]], slot_weights=[{'Common': 0}] * 9)
    expect_problem(lambda: m.save('packs', p), 'slot', 'slot odds without any weight are refused')
    c = m.get('characters', made['characters']); c['unlock'] = {'metric': 'won_as:nobody_like_this', 'target': 1}
    expect_problem(lambda: m.save('characters', c), 'does not exist', 'an unlock naming a missing duelist is refused')
    c = m.get('characters', made['characters']); c['opponent'] = [[made['decks']], [], [made['decks']]]
    expect_problem(lambda: m.save('characters', c), 'tier', 'an opponent tier without a deck is refused')
    c = m.get('characters', made['characters']); c['loadouts'] = [{'name': str(i)} for i in range(4)]
    expect_problem(lambda: m.save('characters', c), '4 loadouts', 'a fifth loadout is refused')
    f = m.get('relics', made['fusion']); f['fused_from'] = ['nothing_like_this', 'mage']
    expect_problem(lambda: m.save('relics', f), 'unknown relic', 'a fusion of a missing relic is refused')
    s = m.get('starter_decks', made['starter_decks']); s['cards'] = s['cards'][:20]
    expect_problem(lambda: m.save('starter_decks', s), '40 to 60', 'a starter deck of 20 cards is refused')
    expect_problem(lambda: m.upload_image('packs', 'image', made['packs'], b'not a picture'), 'png', 'a file that is not a picture is refused')
    expect_problem(lambda: m.write_raw('../outside.json', '{}'), 'text files', 'a file outside the mod is refused')
    expect_problem(lambda: m.write_raw('run.json', '{broken'), 'valid json', 'broken JSON in Advanced is refused')
    expect_problem(lambda: m.write_raw('mod.json', json.dumps({**m.ws.manifest, 'id': 'other_id'})), 'cannot be changed', 'the mod id cannot be changed in Advanced')


def export_check(m, game):
    out = Path(tempfile.mkdtemp()) / 'test.ygomod'
    # The test fixture leaves out booster pictures and portraits to stay small, so only those may be missing.
    problems = [p for p in m.validate() if not p['text'].endswith(('booster image missing', 'portrait missing'))]
    check(not problems, 'the whole mod passes the checks' + (': ' + '; '.join(p['text'] for p in problems[:5]) if problems else ''))
    n.export(m.ws.project, out)
    with zipfile.ZipFile(out) as z:
        names = set(z.namelist())
        heavy = [x for x in names if x.startswith('assets/artworks/') or re.fullmatch(r'cards/art/\d{1,8}\.\w+', x)]
        check(not heavy, 'the export leaves out pictures of official cards and art crops' + (': ' + ', '.join(heavy[:3]) if heavy else ''))
        for f in ('mod.json', 'packs.json', 'characters.json', 'relics.json', 'achievements.json', 'curses.json', 'starter-decks.json', 'sleeves.json', 'shop.json', 'weights.json', 'lines.json'):
            check(f in names, f'export has {f}')
            if f in names:
                json.loads(z.read(f))
    # The game's own manifest and description check (android/web/mod-format.js), when Node is there.
    fmt = Path(game) / 'android/web/mod-format.js'
    node = shutil.which('node')
    if node and fmt.is_file():
        script = (f"import {{inspectMod, describeMod}} from {json.dumps(fmt.as_uri())};"
                  "import {readFileSync} from 'fs';"
                  "const files=new Map(JSON.parse(readFileSync(0,'utf8')).map(([k,v])=>[k,Buffer.from(v,'base64')]));"
                  "inspectMod(files).then(r=>{console.log(JSON.stringify({id:r.manifest.id,describe:describeMod(files)}))}).catch(e=>{console.log(JSON.stringify({error:e.message}));process.exit(1)});")
        import base64
        with zipfile.ZipFile(out) as z:
            payload = json.dumps([[k, base64.b64encode(z.read(k)).decode()] for k in z.namelist() if k.endswith('.json')])
        tmp = Path(tempfile.mkdtemp()) / 'check.mjs'
        tmp.write_text(script, encoding='utf8')
        r = subprocess.run([node, str(tmp)], input=payload, capture_output=True, text=True, encoding='utf8')
        ok = r.returncode == 0 and '"error"' not in r.stdout
        check(ok, "the game's mod format check accepts the export " + (r.stdout.strip()[:300] or r.stderr.strip()[:300]))
    else:
        print('skip the game\'s format check (no Node or no android/web/mod-format.js)')
    return out


def server_check(game):
    srv, url = server.start(game, 0, browser=False)
    base = url.split('/#')[0]
    token = url.split('#t=')[1]
    def req(path, headers=None, method='GET', data=None):
        try:
            with urllib.request.urlopen(urllib.request.Request(base + path, headers=headers or {}, method=method, data=data), timeout=20) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
    check(req('/')[0] == 200, 'the page loads')
    check(req('/api/schema')[0] == 403, 'the API refuses a request without the token')
    check(req('/api/schema', {'X-Maker-Token': token})[0] == 200, 'the API answers with the token')
    check(req('/api/schema', {'X-Maker-Token': token, 'Host': 'evil.example:80'})[0] == 403, 'the API refuses another host name')
    check(req('/../../VERSION')[0] == 404 and req('/%2e%2e/maker/project.py')[0] == 404, 'files outside the page are not served')
    check(req('/api/projects', {'X-Maker-Token': token})[0] == 200, 'the project list loads')
    # The test duel runs the game's own duel engine in the page: its web build is served read-only under /game/.
    status, _ = req('/game/duel.js')
    check(status == 200, 'the game\'s duel engine is served for the test duel')
    check(req('/game/../VERSION')[0] == 404 and req('/game/%2e%2e/campaign.py')[0] == 404 and req('/game/index.html')[0] == 404,
          'only the game\'s web scripts and data are served, nothing outside android/web')
    with urllib.request.urlopen(base + '/', timeout=20) as r:
        check("'wasm-unsafe-eval'" in (r.headers.get('Content-Security-Policy') or ''), 'the page may run the engine (WebAssembly)')
    # A mod file above the 64 MB of ordinary requests (old mods carried every card picture): streamed, imported.
    import os
    big = Path(tempfile.mkdtemp()) / 'big.ygomod'
    mid = 'big_test_' + uuid.uuid4().hex[:8]
    with zipfile.ZipFile(big, 'w', zipfile.ZIP_STORED) as z:
        z.writestr('mod.json', json.dumps(dict(format=1, id=mid, name='Big Test', version='1.0.0')))
        z.writestr('assets/big.bin', os.urandom(70 * 1024 * 1024))
    status, body = req('/api/import-mod?name=big.ygomod', {'X-Maker-Token': token, 'Content-Type': 'application/octet-stream'}, 'POST', big.read_bytes())
    check(status == 200, f'a 70 MB mod file is imported ({status} {body[:200]!r})')
    srv.maker.ws.project = None
    for p, man in srv.maker.ws.projects():
        if man['id'] == mid:
            shutil.rmtree(p, ignore_errors=True)
    big.unlink()
    check(not list(Path(game, 'mod-projects').glob('.upload-*')), 'no temporary upload is left behind')
    srv.shutdown()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', required=True)
    ap.add_argument('--mod', required=True)
    ap.add_argument('--keep', action='store_true', help='keep the test project')
    ap.add_argument('--export', type=Path, help='also copy the exported test mod here (tests/check_mod_campaign.py --card-duels plays it)')
    a = ap.parse_args()
    m = Maker(a.game)
    mid = json.loads(n.zip_entries(Path(a.mod))['mod.json'])['id']
    if any(x['id'] == mid for x in m.projects()):
        sys.exit(f'A project of {mid} is already in {a.game}/mod-projects; move it away first.')
    m.import_mod(Path(a.mod).name, Path(a.mod).read_bytes())
    folder = m.ws.project
    try:
        print('Mod:', m.ws.manifest['name'], m.summary()['counts'])
        roundtrip(m)
        made, ids = make_everything(m)
        custom_cards(m, made)
        wrong_entries(m, made, ids)
        out = export_check(m, a.game)
        dependencies(a.game, a.mod)
        if a.export:
            shutil.copyfile(out, a.export)
        server_check(a.game)
    finally:
        if not a.keep:
            m.ws.project = None
            shutil.rmtree(folder, ignore_errors=True)
    print(f'\n{len(FAILS)} failed' if FAILS else '\nAll Mod Maker checks passed.')
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()

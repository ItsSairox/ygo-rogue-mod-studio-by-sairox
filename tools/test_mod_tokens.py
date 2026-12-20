"""tools/mod_tokens.py and the tokens of the standard mods.  python -B tools/test_mod_tokens.py"""
from pathlib import Path
import json, sys, unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mod_tokens as mt

REPO = Path(__file__).resolve().parents[1]
ROSE = dict(id=71645243, name='Rose Token', desc='Special Summoned with the effect of "Black Garden".', type=0x4011,
            level=2, atk=800, defense=800, race=0x400, attribute=0x20, setcode=0x123, alias=0)
ROSE['def'] = ROSE.pop('defense')
DB = {71645243: ROSE, 71645242: dict(ROSE, id=71645242, type=0x80002, name='Black Garden'),
      46173680: dict(ROSE, id=46173680, name='Doomsday Token', atk=-2, alias=0),
      46173681: dict(ROSE, id=46173681, name='Doomsday Token', atk=-2, alias=46173680)}


class Tokens(unittest.TestCase):
    def test_finds_tokens_by_constant_offset_and_number(self):
        consts = {'TOKEN_ROSE': 71645243}
        self.assertEqual(mt.tokens_in(71645242, 'local t=Duel.CreateToken(tp,TOKEN_ROSE)', DB, consts), {71645243})
        self.assertEqual(mt.tokens_in(71645242, 'Duel.CreateToken(tp,id+1) -- Token', DB, {}), {71645243})
        self.assertEqual(mt.tokens_in(1, 'Duel.CreateToken(tp,46173680+i) Token', DB, {}), {46173680})
        # Only Token rows count, and a script without tokens gives none.
        self.assertEqual(mt.tokens_in(1, 'Token 71645242', DB, {}), set())
        self.assertEqual(mt.tokens_in(71645242, 'Duel.Draw(tp,id+1)', DB, {}), set())

    def test_token_card_keeps_engine_data(self):
        c = mt.token_card(ROSE)
        self.assertEqual((c['type'], c['race'], c['attribute'], c['level'], c['atk']), ('Token', 'Plant', 'DARK', 2, 800))
        self.assertEqual(c['data'], dict(code=71645243, alias=0, setcodes=[0x123], type=0x4011, level=2, attribute=0x20,
                                         race='1024', attack=800, defense=800, lscale=0, rscale=0, link_marker=0))
        self.assertTrue(c['wiki_hidden'])
        d = mt.token_card(DB[46173681])
        self.assertEqual((d['data']['alias'], d['data']['attack'], d['atk']), (46173680, -2, 0))

    def test_standard_mods_carry_their_tokens(self):
        """Andi, 2026-12-19: Black Garden's Rose Token had no picture."""
        seen = set()
        for mod in mt.STANDARD:
            cards = json.loads((REPO / 'mods' / mod / 'cards/cards.json').read_text(encoding='utf8'))['add']
            tokens = {c['id']: c for c in cards if c.get('type') == 'Token'}
            self.assertTrue(tokens, mod)
            self.assertFalse(seen & set(tokens), 'two mods add the same token')
            seen |= set(tokens)
            for cid, c in tokens.items():
                self.assertEqual(c['data']['code'], cid)
                self.assertTrue(c['data']['type'] & mt.TOKEN_BIT)
                # The game's mod loader only takes real Types (v0.7.7 release test: Waltz Token, race 0).
                self.assertIn(c['race'], mt.RACES.values(), cid)
                # A token above the official range has no download: the mod carries its picture.
                if cid > 99_999_999:
                    self.assertTrue((REPO / 'mods' / mod / f'cards/art/{cid}.jpg').is_file(), cid)
        self.assertIn(71645243, seen)


if __name__ == '__main__':
    unittest.main()

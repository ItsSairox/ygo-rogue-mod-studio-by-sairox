"""python -B tools/test_booster_rarity.py"""
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import booster_rarity as br

REPO = Path(__file__).resolve().parents[1]


class Rarity(unittest.TestCase):
    def test_strength(self):
        self.assertEqual(br.strength({'md': 'r'}, 3), (1, None))                 # printed UR, plays like a Rare
        self.assertEqual(br.strength({'md': 'n', 'npc': 35}, 0)[0], 2)          # staple floor
        self.assertEqual(br.strength({'md': 'r', 'npc': 231}, 0), (3, .3))      # top staple: UR, drawn least
        self.assertEqual(br.strength({'md': 'ur', 'vanilla': 1}, 3)[0], 1)      # Normal Monster at most Rare
        self.assertEqual(br.strength({'dl': 'ur'}, 0)[0], 2)                    # Duel Links one step lower
        self.assertEqual(br.strength(None, 2)[0], 2)                            # unknown: keeps its rarity

    def test_gx_packs(self):
        data = json.loads(br.DATA.read_text(encoding='utf-8'))
        packs = json.loads((REPO / 'mods/gx-expansion/packs.json').read_text(encoding='utf-8'))['add']
        name = {v['name']: int(k) for k, v in data.items() if 'name' in v}
        for p in packs:
            n = len(p['rarities'])
            self.assertGreaterEqual(sum(v[0] == 'Common' for v in p['rarities'].values()), int(br.MIN_COMMON * n), p['name'])
            for cid, (r,) in p['rarities'].items():
                self.assertEqual(br.RARITIES.index(r) >= br.floor_of(data.get(cid)), True, (p['name'], cid))
            for staple in ('Mystical Space Typhoon', 'Mirror Force', 'Gold Sarcophagus', 'Sakuretsu Armor'):
                cid = str(name[staple])
                if cid in p['rarities']: self.assertIn(p['rarities'][cid][0], ('Super Rare', 'Ultra Rare'), (p['name'], staple))
            self.assertEqual(sorted(p['common'] + p['rare']), sorted(map(int, p['rarities'])), p['name'])


if __name__ == '__main__':
    unittest.main()

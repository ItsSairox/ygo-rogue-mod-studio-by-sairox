"""Slot boosters: card rarity per slot; the foil of every copy is rolled from its slot only."""
import random, unittest
from collections import Counter
import studio_rules as rules
import studio_foils as foils

def choose(pool, rng, overrides=None):
    overrides = overrides or {}
    return rng.choices(pool, weights=[float(overrides.get(str(i), 1)) for i in pool], k=1)[0]

TIERS = rules.RARITIES
def make_pack(sizes=(40, 30, 20, 15), **extra):
    ids, rar, n = [], {}, 1
    for tier, count in zip(TIERS, sizes):
        for _ in range(count):
            ids.append(n); rar[str(n)] = [tier]; n += 1
    p = {'id': 't', 'common': [i for i in ids if rar[str(i)] == ['Common']], 'rare': [i for i in ids if rar[str(i)] != ['Common']],
         'rarities': rar, 'rarity_draw_weights': {'Common': 55, 'Rare': 25, 'Super Rare': 11, 'Ultra Rare': 5.5},
         'slot_weights': rules.DEFAULT_SLOTS}
    p.update(extra); return p

class SlotBoosters(unittest.TestCase):
    def test_slots(self):
        p = make_pack(); rng = random.Random(7); per_slot = [Counter() for _ in range(9)]
        for _ in range(4000):
            pulls = rules.weighted_pack(p, p['common'], p['rare'], [], rng, lambda i: i, None, choose)
            self.assertEqual(len(pulls), 9); self.assertEqual(len(set(pulls)), 9)
            for slot, cid in enumerate(pulls): per_slot[slot][rules.card_rarity(p, cid)] += 1
        for slot in range(5): self.assertEqual(set(per_slot[slot]), {'Common'})
        for slot in (5, 6): self.assertEqual(set(per_slot[slot]), {'Common', 'Rare'})
        self.assertNotIn('Common', per_slot[7]); self.assertNotIn('Common', per_slot[8])
        self.assertGreater(per_slot[8]['Ultra Rare'], 2 * per_slot[7]['Ultra Rare'])
        self.assertAlmostEqual(per_slot[8]['Ultra Rare'] / 4000, .10, delta=.02)

    def test_empty_tier_falls_back(self):
        p = make_pack(sizes=(12, 6, 0, 0)); rng = random.Random(1)
        for _ in range(200):
            pulls = rules.weighted_pack(p, p['common'], p['rare'], [], rng, lambda i: i, None, choose)
            self.assertEqual(len(set(pulls)), 9)

    def test_foils(self):
        # The foil depends on the slot, never on the card: a Common can be a Ghost Rare in the last slot.
        p = make_pack(); seen = [{t: Counter() for t in TIERS} for _ in range(9)]
        for slot in range(9):
            for k in range(4000):
                for tier, cid in (('Common', 1), ('Rare', 41), ('Super Rare', 71), ('Ultra Rare', 91)):
                    f = rules.roll_finish(p, cid, slot, (k + .5) / 4000)
                    seen[slot][tier][f] += 1
                    if f == 'ghost': self.assertEqual(slot, 8)
        for slot in range(9):
            self.assertTrue(all(seen[slot][t] == seen[slot]['Common'] for t in TIERS))
        self.assertIn('ghost', seen[8]['Common']); self.assertIn('ultimate', seen[0]['Common'])
        for slot, row in enumerate(rules.DEFAULT_SLOT_FOILS):
            total = sum(v for f, v in row.items() if slot == 8 or f != 'ghost')
            self.assertAlmostEqual(seen[slot]['Common']['common'] / 4000, row['common'] / total, delta=.002)

    def test_slot_foils_override(self):
        p = make_pack(slot_foils=[{'rare': 1}] * 8 + [{'ghost': 1}])
        self.assertEqual({rules.roll_finish(p, 1, s, .5) for s in range(8)}, {'rare'})
        self.assertEqual(rules.roll_finish(p, 1, 8, .5), 'ghost')
        self.assertEqual([rules.foil_slot(i, 9) for i in range(9)], list(range(9)))
        self.assertEqual([rules.foil_slot(i, 5) for i in range(5)], [0, 1, 2, 3, 8])
        self.assertEqual([rules.foil_slot(i, 12) for i in range(12)], [0, 1, 2, 3, 4, 5, 6, 7, 7, 7, 7, 8])

    def test_last_slot_finish(self):
        p = make_pack(last_slot_finish='divine')
        for k in range(500):
            u = (k + .5) / 500
            for cid in (1, 41, 71, 91):
                self.assertEqual(rules.roll_finish(p, cid, 8, u), 'divine')
                for slot in range(8): self.assertNotEqual(rules.roll_finish(p, cid, slot, u), 'divine')
        self.assertNotIn('divine', {rules.roll_finish(make_pack(), 91, 8, (k + .5) / 500) for k in range(500)})

    def test_record_pack(self):
        p = make_pack(slot_foils=[{'common': 1}] * 5 + [{'rare': 1}] * 2 + [{'super': 1}, {'secret': 1}])
        run = {'pool': list(range(1, 10)) * 30}
        cards = [91, 71, 41, 2, 3, 1, 42, 4, 5]
        for n in range(30): foils.record_pack(run, n * 9, p, cards)
        finishes = [foils.finish_at(run, i) for i in range(len(run['pool']))]
        self.assertEqual(finishes[:9], ['common'] * 5 + ['rare'] * 2 + ['super', 'secret'])
        # Classic packs (no slot_weights) roll by slot too.
        classic = {k: v for k, v in p.items() if k != 'slot_weights'}
        run2 = {'pool': list(range(1, 10))}; foils.record_pack(run2, 0, classic, cards)
        self.assertEqual([foils.finish_at(run2, i) for i in range(9)], finishes[:9])
        # Repeatable within a run (same salt), saved through normalize.
        p = make_pack(); run = {'pool': list(range(1, 10)) * 30}
        for n in range(30): foils.record_pack(run, n * 9, p, cards)
        again = dict(run); again['pool_foils'] = {}
        for n in range(30): foils.record_pack(again, n * 9, p, cards)
        self.assertEqual(foils.normalize(run), foils.normalize(again))

    def test_legacy_four_tier_packs_unchanged(self):
        p = make_pack(); del p['slot_weights']; rng = random.Random(3)
        pulls = rules.weighted_pack(p, p['common'], p['rare'], [], rng, lambda i: i, None, choose)
        self.assertEqual(len(pulls), 9)
        self.assertEqual(foils.pack_finish(p, 91), 'ultra')

    def test_validation(self):
        with self.assertRaises(ValueError): rules.slot_weights([{'Common': 1}] * 8)
        with self.assertRaises(ValueError): rules.slot_weights([{'Secret Rare': 1}] * 9)
        with self.assertRaises(ValueError): rules.foil_weights({'Rare': {'holo': 1}})
        with self.assertRaises(ValueError): rules.slot_foils([{'common': 1}] * 8)
        with self.assertRaises(ValueError): rules.slot_foils([{'divine': 1}] * 9)
        self.assertEqual(len(rules.slot_foils(None)), 9)
        self.assertEqual(len(rules.slot_weights(rules.DEFAULT_SLOTS)), 9)

class PackArtPNG(unittest.TestCase):
    def test_png_booster_art_keeps_transparency(self):
        import tempfile, zipfile, io, pathlib
        import native as n
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            t = pathlib.Path(td); p = t / 'project'; n.new_project(p, 'PNG test')
            (p / 'assets/packs').mkdir(parents=True)
            Image.new('RGBA', (20, 30), (255, 0, 0, 0)).save(p / 'assets/packs/b1.png')
            Image.new('RGB', (20, 30)).save(p / 'assets/packs/b1.jpg')       # stale twin
            Image.new('RGB', (20, 30)).save(p / 'assets/packs/b2.jpg')       # old JPEG booster
            arc = n.export(p, t / 'x.ygomod')
            with zipfile.ZipFile(arc) as z:
                names = [i for i in z.namelist() if i.startswith('assets/packs/')]
                self.assertEqual(sorted(names), ['assets/packs/b1.jpg', 'assets/packs/b2.jpg'])
                data = z.read('assets/packs/b1.jpg')
            self.assertTrue(data.startswith(b'\x89PNG'))
            self.assertEqual(Image.open(io.BytesIO(data)).getpixel((0, 0))[3], 0)

if __name__ == '__main__':
    unittest.main()

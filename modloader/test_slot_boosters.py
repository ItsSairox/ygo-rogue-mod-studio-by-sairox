"""Slot boosters: card rarity per slot, foil rolled per copy from the card's rarity."""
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
        p = make_pack(); seen = {t: Counter() for t in TIERS}
        for slot in range(9):
            for k in range(3000):
                for tier, cid in (('Common', 1), ('Rare', 41), ('Super Rare', 71), ('Ultra Rare', 91)):
                    f = rules.roll_finish(p, cid, slot, (k + .5) / 3000)
                    seen[tier][f] += 1
                    if f == 'ghost': self.assertEqual(slot, 8)
        self.assertEqual(set(seen['Common']), {'common'})
        self.assertEqual(set(seen['Rare']), {'rare'})
        self.assertEqual(set(seen['Super Rare']), {'rare', 'super', 'ultra'})
        self.assertEqual(set(seen['Ultra Rare']), {'super', 'ultra', 'secret', 'ultimate', 'ghost'})

    def test_last_slot_finish(self):
        p = make_pack(last_slot_finish='divine')
        for k in range(500):
            u = (k + .5) / 500
            for cid in (1, 41, 71, 91):
                self.assertEqual(rules.roll_finish(p, cid, 8, u), 'divine')
                for slot in range(8): self.assertNotEqual(rules.roll_finish(p, cid, slot, u), 'divine')
        self.assertNotIn('divine', {rules.roll_finish(make_pack(), 91, 8, (k + .5) / 500) for k in range(500)})

    def test_record_pack(self):
        p = make_pack(); run = {'pool': list(range(1, 10)) * 30}
        cards = [1, 2, 3, 4, 5, 41, 42, 71, 91]
        for n in range(30): foils.record_pack(run, n * 9, p, cards)
        finishes = [foils.finish_at(run, i) for i in range(len(run['pool']))]
        self.assertTrue(all(f == 'common' for i, f in enumerate(finishes) if i % 9 < 5))
        self.assertTrue(all(f == 'rare' for i, f in enumerate(finishes) if i % 9 in (5, 6)))
        self.assertTrue(all(f in ('super', 'ultra', 'secret', 'ultimate', 'ghost') for i, f in enumerate(finishes) if i % 9 == 8))
        # Repeatable within a run (same salt), saved through normalize.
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

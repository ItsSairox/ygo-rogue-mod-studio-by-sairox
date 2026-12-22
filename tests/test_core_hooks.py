"""Sairox Core's hooks.py (the era rules for the game's own mod loader), with a small stand-in for the game.

  python tests/test_core_hooks.py
"""
from pathlib import Path
import importlib.util, random, sys, types, unittest

sys.dont_write_bytecode = True   # no __pycache__ in the mod's folder
HOOKS = Path(__file__).resolve().parents[1] / 'mods/core/code/python/hooks.py'
GATES = ('era_gate_gx', 'era_gate_5ds', 'era_gate_zexal')
RECIPES = {'era_gate': GATES, 'time_traveler': ('era_gate', 'duelist_catalogue')}


def have(artifacts, key):
    return key in artifacts or any(key in pieces and have(artifacts, fused) for fused, pieces in RECIPES.items())


def load(eras=4):
    """hooks.py with one duelist (index = era), one pack and one character pack per era."""
    packs = [dict(id=f'p{e}', era=e, common=[100 + e], rare=[]) for e in range(eras)]
    packs += [dict(id=f'd{e}', era=e, common=[200 + e], rare=[], draft_only=True) for e in range(eras)]
    content = types.ModuleType('content')
    content.CHARACTERS = [dict(era=e, pack=f'd{e}') for e in range(eras)]
    content.PACKS, content.PACK_BY_ID = packs, {p['id']: p for p in packs}
    fusions = types.ModuleType('relic_fusions')
    fusions.have = have
    sys.modules.update(content=content, relic_fusions=fusions)
    sys.modules.pop('studio_rules', None)
    spec = importlib.util.spec_from_file_location('core_hooks', HOOKS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def opponents(h, run):
    ids = [0, 1, 2, 3]
    h.on_opponents(run, ids, False)
    return ids


class CoreHooks(unittest.TestCase):
    def tearDown(self):
        for name in ('content', 'relic_fusions', 'studio_rules'):
            sys.modules.pop(name, None)

    def test_opponents(self):
        h = load()
        self.assertEqual(opponents(h, dict(character=0)), [0])
        self.assertEqual(opponents(h, dict(character=1)), [0, 1])
        self.assertEqual(opponents(h, dict(character=0, artifacts=['era_gate_gx'])), [0, 1])
        self.assertEqual(opponents(h, dict(character=0, artifacts=['era_gate'])), [0, 1, 2, 3])
        self.assertEqual(opponents(h, dict(character=0, era_mode=dict(era=2))), [0, 1, 2])

    def test_random_run_is_the_newest_era(self):
        h = load()
        run = dict(character=0, studio_era=3)
        self.assertEqual(opponents(h, run), [0, 1, 2, 3])
        self.assertTrue(all(h.on_relic_allowed(run, g) is False for g in GATES))

    def test_gates_in_order(self):
        h = load()
        run = dict(character=0, artifacts=[])
        self.assertEqual([h.on_relic_allowed(run, g) for g in GATES], [None, False, False])
        run['artifacts'].append('era_gate_gx')
        self.assertEqual([h.on_relic_allowed(run, g) for g in GATES], [False, None, False])
        self.assertIs(h.on_relic_allowed(run, 'era_gate'), False)
        self.assertIsNone(h.on_relic_allowed(run, 'stone'))
        gx_only = load(2)
        self.assertIs(gx_only.on_relic_allowed(dict(character=0, artifacts=['era_gate_gx']), 'era_gate_5ds'), False)

    def test_synchro_and_xyz_relics_keep_their_era(self):
        h = load()
        self.assertIs(h.on_relic_allowed(dict(character=1), 'fiveds_tuning_fork'), False)
        self.assertIsNone(h.on_relic_allowed(dict(character=2), 'fiveds_tuning_fork'))
        self.assertIs(h.on_relic_allowed(dict(character=2), 'zexal_overlay_anchor'), False)
        # Every era open, but no ZEXAL mod installed.
        self.assertIs(load(2).on_relic_allowed(dict(character=0, artifacts=['era_gate']), 'zexal_overlay_anchor'), False)

    def test_shop_and_routes(self):
        h = load()
        run = dict(character=0, route_rewards={'0': dict(pack='p2')})
        items = [dict(kind='pack', id='p3'), dict(kind='single', id=101), dict(kind='artifact', id='era_gate_5ds'),
                 dict(kind='artifact', id='stone')]
        h.on_shop_stocked(run, items, random.Random(1))
        self.assertEqual([i['id'] for i in items], ['p0', 100, 'stone'])
        h.on_routes(run, random.Random(1))
        self.assertEqual(run['route_rewards']['0']['pack'], 'p0')

    def test_steps_aside_in_the_studio(self):
        h = load()
        sys.modules['studio_rules'] = types.ModuleType('studio_rules')
        run = dict(character=0, route_rewards={'0': dict(pack='p2')})
        items = [dict(kind='pack', id='p3')]
        h.on_shop_stocked(run, items, random.Random(1))
        h.on_routes(run, random.Random(1))
        self.assertEqual((opponents(h, run), items[0]['id'], run['route_rewards']['0']['pack']), ([0, 1, 2, 3], 'p3', 'p2'))
        self.assertIsNone(h.on_relic_allowed(run, 'era_gate'))


if __name__ == '__main__':
    unittest.main()

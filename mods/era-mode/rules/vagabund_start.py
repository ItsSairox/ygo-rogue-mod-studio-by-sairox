"""run_start of the Vagabund's Daily Run and Random Run (run.json): the rolled start (code/python/vagabund.py)."""


def apply(run, info):
    import importlib
    import mod_hooks
    mod = next((m for m in mod_hooks.enabled() if m.get('id') == 'era_mode_by_sairox'), None)
    if not mod:
        return
    importlib.import_module('mods.' + mod['package'] + '.vagabund').roll_start(run)

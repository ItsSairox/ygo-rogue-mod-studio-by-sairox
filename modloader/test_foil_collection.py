"""Foil collection: run saves unlock foils permanently; preferences; patched storage/backend.
Needs the game's storage.py (YGO_TEST_GAME=<game root>, default: the parent folder)."""
import json, os, sys, tempfile, types, unittest
from pathlib import Path
HERE=Path(__file__).parent
GAME=Path(os.environ.get('YGO_TEST_GAME',HERE.parent))
sys.path.insert(0,str(HERE))
import launcher
import game_paths

def patched_modules(root):
    files=launcher.Bundle(json.loads(launcher.patch_campaign_bundle(launcher.web_file('campaign-files.json',GAME/'android/web').read_text(encoding='utf8'))))
    mods={}
    game_paths.use_campaign(GAME)
    # 0.2.62: storage.register_collection asks mod_modes whether a run counts (mod modes without progress). A normal run does.
    stub=types.ModuleType('mod_modes');stub.no_progress=lambda run:False;sys.modules['mod_modes']=stub
    for name in ('studio_rules','storage','studio_collection'):
        m=types.ModuleType(name);m.__file__=str(GAME/(name+'.py'))
        sys.modules[name]=m;exec(compile(files[name+'.py'],name+'.py','exec'),m.__dict__);mods[name]=m
    mods['storage'].ROOT=root/'saves'
    return mods,files

@unittest.skipUnless(launcher.web_file('campaign-files.json',GAME/'android/web').exists(),'game files not found')
class FoilCollection(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.mods,self.files=patched_modules(Path(self.tmp.name))
        self.storage=self.mods['storage'];self.col=self.mods['studio_collection']
    def tearDown(self):self.tmp.cleanup()

    def run_save(self,name,pool,foils):
        self.storage.write(self.storage.ROOT/name,{'pool':pool,'pool_foils':foils,'stage':'shop'})

    def test_run_save_unlocks_and_persists(self):
        self.run_save('run.json',[10,11,12,10],{'0':'rare','2':'ghost','3':'secret','1':'common'})
        cards=self.col.load()['cards']
        self.assertEqual(set(cards),{'10','12'})
        self.assertEqual(set(cards['10']),{'rare','secret'});self.assertEqual(set(cards['12']),{'ghost'})
        # A later save without those cards (sold, new run, cleared slot) keeps the unlocks.
        self.storage.write(self.storage.ROOT/'run.json',None)
        self.run_save('run-2.json',[99],{})
        self.assertEqual(set(self.col.load()['cards']['10']),{'rare','secret'})

    def test_first_unlock_time_kept(self):
        self.run_save('run.json',[10],{'0':'rare'});t=self.col.load()['cards']['10']['rare']
        self.run_save('run.json',[10,10],{'0':'rare','1':'rare'})
        self.assertEqual(self.col.load()['cards']['10']['rare'],t)

    def test_ignores_random_cards_and_bad_data(self):
        self.run_save('run.json',[195000001,5,'x'],{'0':'ultra','1':'shiny','2':'rare','9':'rare'})
        self.assertEqual(self.col.load()['cards'],{})

    def test_tag_slot_nested_runs(self):
        self.storage.write(self.storage.ROOT/'tag-run-1.json',{'phase':'shop','runs':[{'pool':[7],'pool_foils':{'0':'ultimate'}},{'pool':[8],'pool_foils':{'0':'super'}}]})
        self.assertEqual(set(self.col.load()['cards']),{'7','8'})

    def test_backfill_existing_saves(self):
        # Written before the collection existed: bypass the patched write.
        path=self.storage.ROOT/'run-3.json';path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(self.storage._envelope(self.storage.encoded({'pool':[3],'pool_foils':{'0':'ultra'}})))
        self.assertEqual(set(self.col.view()['cards']),{'3'})

    def test_free_duel_preferences(self):
        self.run_save('run.json',[10],{'0':'super'})
        self.assertEqual(self.col.set_preference({'card':10,'finish':'super'})['free_duel'],{'10':'super'})
        self.assertEqual(self.col.set_preference({'card':10,'finish':'common'})['free_duel'],{'10':'common'})
        with self.assertRaises(ValueError):self.col.set_preference({'card':10,'finish':'ghost'})
        self.assertEqual(self.col.set_preference({'card':10,'finish':'auto'})['free_duel'],{})
        self.assertFalse(self.col.set_preference({'enabled':False})['free_duel_enabled'])

    def test_backend_actions_patched(self):
        src=self.files['mobile_backend.py']
        self.assertIn("action in ('studio-foil-collection','studio-foil-pref')",src)
        compile(src,'mobile_backend.py','exec')

class Transform(unittest.TestCase):
    @unittest.skipUnless(launcher.web_file('mobile.js',GAME/'android/web').exists(),'game files not found')
    def test_mobile_js(self):
        s=launcher.transform('mobile.js',launcher.web_file('mobile.js',GAME/'android/web').read_text(encoding='utf8'))
        for needle in ('studioFoilFilterMarkup()','studioTileFoil(row.id)','studioViewerButton(id,finish)','studioFoilMarker(main[0],setup.decks[0].extra)','studioCollectionInit({command','studioPreviewCard(image(cardInfo.id),finish,'):
            self.assertIn(needle,s)
        css=launcher.transform('mobile.css',launcher.web_file('mobile.css',GAME/'android/web').read_text(encoding='utf8'))
        self.assertIn('dialog.studio-viewer',css)

if __name__=='__main__':unittest.main()

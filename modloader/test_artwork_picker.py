"""Artwork regression tests; run in a graphical session (xvfb-run on Linux)."""
import tempfile, time, unittest, tkinter as tk
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from io import BytesIO
from PIL import Image
import artwork_picker as ap
import editor, native as n


def img(path,color):
    path.parent.mkdir(parents=True,exist_ok=True)
    Image.new('RGB',(177,258),color).save(path)


def card(cid,name,alias=0,kind=17):
    return dict(id=cid,name=name,alias=alias,type=kind)


class ArtworkTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        game=Path(tmp.name);project=game/'project';n.new_project(project,'Test project')
        self.ws=SimpleNamespace(game=game,project=project,cards={10:dict(name='Alpha',data={'type':17}),11:dict(name='Alpha',data={'type':17,'alias':10}),20:dict(name='Beta',data={'type':17})},dependency_art={})
        self.catalog={10:card(10,'Alpha'),11:card(11,'Alpha',10),12:card(12,'Alpha',10),13:card(13,'Alpha',10),20:card(20,'Beta'),21:card(21,'Beta',20),22:card(22,'Beta',20,33),30:card(30,'Other',10)}
        self.rows=ap.candidates(self.ws,[11,20,10],self.catalog)

    def test_multiple_identities_only_real_new_aliases(self):
        self.assertEqual(self.rows,[(12,'Alpha',10),(13,'Alpha',10),(21,'Beta',20)])
        self.assertEqual(ap.candidates(self.ws,[11],self.catalog),self.rows[:2])

    def test_preview_exact_print_and_no_project_mutation(self):
        img(self.ws.game/'assets/cards/10.jpg','blue')
        img(self.ws.game/'assets/cards/12.jpg','red')
        with patch.object(n,'get_image',side_effect=AssertionError('unexpected network')):
            data,status=ap.preview_bytes(self.ws,12)
        self.assertEqual(status,'Local image')
        self.assertGreater(Image.open(BytesIO(data)).getpixel((5,5))[0],240)
        def download(url,dest):
            self.assertTrue(url.endswith('/13.jpg'));img(dest,'green')
        with patch.object(n,'get_image',side_effect=download):
            data,status=ap.preview_bytes(self.ws,13)
        self.assertEqual(status,'Online preview')
        self.assertGreater(Image.open(BytesIO(data)).getpixel((5,5))[1],100)
        self.assertFalse((self.ws.project/'cards').exists())
        with patch.object(n,'get_image',side_effect=OSError('404')):
            with self.assertRaisesRegex(OSError,'404'):ap.preview_bytes(self.ws,21)

    def test_ui_multiselect_search_preview_and_confirm(self):
        root=tk.Tk();root.withdraw();self.addCleanup(root.destroy)
        for cid,color in [(12,'red'),(13,'green'),(21,'blue')]:img(self.ws.game/f'assets/cards/{cid}.jpg',color)
        d=ap.ArtworkPicker(root,self.ws,self.rows,editor.modal,editor.image_preview)
        root.update();d.tree.selection_set(('12','13'));d.tree.focus('13');d.mark_selected()
        d.query.set('Beta');root.update();d.mark_all();self.assertEqual(d.selected,{12,13,21})
        d.query.set('');d.marked_only.set(True);d.refresh();self.assertEqual(len(d.tree.get_children()),3)
        d.tree.selection_set('13');d.tree.focus('13');d.selection_changed()
        end=time.monotonic()+3
        while time.monotonic()<end:
            root.update()
            if getattr(d.photo,'image',None) and d.focused==13 and 13 in d.cache:break
            time.sleep(.02)
        self.assertIsNotNone(getattr(d.photo,'image',None));self.assertEqual(d.status.cget('text'),'Local image')
        d.tree.selection_set('12');d.unmark_selected();self.assertEqual(d.selected,{13,21})
        d.confirm();self.assertEqual(d.result,[13,21]);self.assertFalse(d.window.winfo_exists())

    def test_editor_passes_all_selected_ids_to_existing_importer(self):
        app=SimpleNamespace(ws=self.ws,require_idle=lambda:None,start_import=lambda *args,**kw:None)
        with patch.object(ap,'candidates',return_value=self.rows) as discover,patch.object(ap,'choose',return_value=[12,21]),patch.object(app,'start_import') as run:
            editor.Editor.alternate_art(app,[10,20]);discover.assert_called_once_with(self.ws,[10,20]);run.assert_called_once()
            path,images,cropped,alternate=run.call_args.args
            self.assertEqual(path.read_text().splitlines(),['12','21']);self.assertTrue(images and cropped and alternate)
        with patch.object(ap,'candidates',return_value=self.rows),patch.object(ap,'choose',return_value=[]),patch.object(app,'start_import') as run:
            editor.Editor.alternate_art(app,[10,20]);run.assert_not_called()

if __name__=='__main__':unittest.main()

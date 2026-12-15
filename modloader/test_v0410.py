"""Regression: run under a graphical Tk session (or xvfb-run -a on Linux)."""
import contextlib, io, json, tempfile, tkinter as tk, unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen
from PIL import Image
import editor, native, webedit, image_repair

class BoosterStartupTests(unittest.TestCase):
 def test_startup_error_keeps_dialog_then_success(self):
  with tempfile.TemporaryDirectory() as td:
   app=editor.Editor(Path(td));app.withdraw();self.addCleanup(app.destroy)
   ws=app.ws;ws.project=ws.root/'test';native.new_project(ws.project,'Test project');ws.catalog={'packs':[],'characters':[],'relics':[]};ws.cards={1:dict(id=1,name='Example',type='Normal Monster',level=4,data={'type':17,'setcodes':[]})};ws.source={1:'Base game'};ws.set_names={};ws.art_paths={};ws.dependency_art={}
   for file in (ws.game/'assets/cards/1.jpg',ws.project/'assets/packs/test.jpg'):
    file.parent.mkdir(parents=True,exist_ok=True);Image.new('RGB',(177,258),'red').save(file)
   app.booster(dict(id='test',name='Test booster',image='assets/packs/test.jpg',common=[1],rare=[]));app.update()
   old=next(x for x in app.winfo_children() if isinstance(x,tk.Toplevel))
   def descendants(w):
    for child in w.winfo_children():
     yield child;yield from descendants(child)
   button=next(x for x in descendants(old) if isinstance(x,editor.ttk.Button) and x.cget('text')=='Continue to Booster Studio')
   with patch.object(webedit,'Session',side_effect=ModuleNotFoundError('simulated missing dependency')),patch.object(editor.mb,'showerror') as error,contextlib.redirect_stderr(io.StringIO()):
    button.invoke();error.assert_called_once();self.assertEqual(error.call_args.kwargs['parent'],old);self.assertTrue(old.winfo_exists())
   sessions=[];real=webedit.Session
   def capture(*args):
    s=real(*args);sessions.append(s);self.addCleanup(s.stop);return s
   with patch.object(webedit,'Session',side_effect=capture),patch.object(webedit.webbrowser,'open',return_value=True):button.invoke();app.update()
   self.assertFalse(old.winfo_exists());self.assertEqual(len(sessions),1)
   with urlopen(sessions[0].url+'data',timeout=5) as r:self.assertTrue(json.load(r)['cards'][0]['art'])
   with urlopen(sessions[0].url+'art/1',timeout=5) as r:self.assertTrue(r.read().startswith(b'\xff\xd8'))
 def test_destroyed_parent_falls_back_to_root(self):
  root=tk.Tk();root.withdraw();self.addCleanup(root.destroy);child=tk.Toplevel(root)
  def fail():child.destroy();raise ValueError('original error')
  with patch.object(editor.mb,'showerror') as error,contextlib.redirect_stderr(io.StringIO()):
   editor.guarded(child,fail);error.assert_called_once_with('Mod Editor','original error',parent=root)

if __name__=='__main__':unittest.main()

"""GUI regression for signature-card selection (xvfb-run -a on Linux)."""
import tempfile, tkinter as tk, unittest
from pathlib import Path
from PIL import Image
import editor
from workspace import Workspace


def descendants(w):
    for child in w.winfo_children():
        yield child
        yield from descendants(child)


def button(w, text):
    return next(x for x in descendants(w) if isinstance(x,editor.ttk.Button) and x.cget('text')==text)


class SignaturePickerTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=tk.Tk();self.addCleanup(self.root.destroy)
        self.root.geometry('850x620')
        self.ws=Workspace(Path(td.name));self.ws.cards={i:dict(name=f'Card {i:03}',type='Effect Monster',race='Dragon',attribute='LIGHT',level=4,desc='Long effect text. '*100,data={'setcodes':[]}) for i in range(1,101)}
        self.ws.source={i:'Base game' for i in self.ws.cards};self.ws.set_names={};self.ws.art_paths={};self.ws.dependency_art={}
        p=self.ws.game/'assets/cards/2.jpg';p.parent.mkdir(parents=True);Image.new('RGB',(177,258),'red').save(p)

    def interact(self, callback, initial=(), duplicates=False):
        errors=[]
        parent=editor.modal(self.root,'Character / Duelist','850x600')
        def drive():
            w=next(x for x in parent.winfo_children() if isinstance(x,tk.Toplevel))
            try:
                self.root.update_idletasks();callback(w)
            except BaseException as e:
                errors.append(e)
                if w.winfo_exists():w.destroy()
        parent.after(150,drive)
        result=editor.choose_cards(parent,self.ws,'Signature Cards',initial,duplicates)
        self.assertEqual(parent.grab_current(),parent)
        parent.destroy()
        if errors:raise errors[0]
        return result

    def assert_visible(self,w,widget):
        self.assertTrue(widget.winfo_ismapped(),str(widget))
        self.assertGreater(widget.winfo_width(),10)
        self.assertGreater(widget.winfo_height(),10)
        self.assertLessEqual(widget.winfo_rootx()+widget.winfo_width(),w.winfo_rootx()+w.winfo_width())
        self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(),w.winfo_rooty()+w.winfo_height())

    def test_select_apply_after_resize(self):
        def drive(w):
            tree=next(x for x in descendants(w) if isinstance(x,editor.ttk.Treeview))
            for geometry in ('800x460','950x540','1190x620'):
                w.geometry(geometry);self.root.update_idletasks()
                for name in ('Add selection →','Apply','Cancel','Remove','Remove all'):self.assert_visible(w,button(w,name))
                self.assert_visible(w,tree)
            tree.selection_set(('2','3'));self.root.update()
            self.assertTrue(any(getattr(x,'image',None) for x in descendants(w) if isinstance(x,editor.ttk.Label)))
            button(w,'Add selection →').invoke();button(w,'Add selection →').invoke()
            lb=next(x for x in descendants(w) if isinstance(x,tk.Listbox));self.assertEqual(lb.get(0,'end'),('Card 001','Card 002','Card 003'))
            lb.selection_set(0);button(w,'Remove').invoke();button(w,'Apply').invoke()
        self.assertEqual(self.interact(drive,[1]),[2,3])

    def test_double_click_add(self):
        def drive(w):
            tree=next(x for x in descendants(w) if isinstance(x,editor.ttk.Treeview));tree.see('2');self.root.update_idletasks()
            x,y,ww,hh=tree.bbox('2');x+=10;y+=hh//2
            for _ in range(2):
                tree.event_generate('<ButtonPress-1>',x=x,y=y);tree.event_generate('<ButtonRelease-1>',x=x,y=y)
            self.root.update_idletasks();button(w,'Apply').invoke()
        self.assertEqual(self.interact(drive),[2])

    def test_cancel_and_empty_apply(self):
        self.assertIsNone(self.interact(lambda w:button(w,'Cancel').invoke(),[1]))
        def drive(w):
            button(w,'Remove all').invoke();button(w,'Apply').invoke()
        self.assertEqual(self.interact(drive,[1]),[])

    def test_character_group_updates_list(self):
        parent=editor.modal(self.root,'Starter gear variant','850x600')
        from types import SimpleNamespace
        data,_=editor.Editor.card_group(SimpleNamespace(ws=self.ws),parent,'Signature Cards',[1])
        errors=[]
        def drive():
            w=next(x for x in parent.winfo_children() if isinstance(x,tk.Toplevel))
            try:
                tree=next(x for x in descendants(w) if isinstance(x,editor.ttk.Treeview));tree.selection_set('2');button(w,'Add selection →').invoke();button(w,'Apply').invoke()
            except BaseException as e:errors.append(e);w.destroy()
        parent.after(150,drive);button(parent,'Choose cards…').invoke()
        self.assertEqual(errors,[]);self.assertEqual(data,[1,2]);parent.destroy()

if __name__=='__main__':unittest.main()

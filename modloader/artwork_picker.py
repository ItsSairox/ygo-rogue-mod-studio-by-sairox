"""Multi-print artwork selection. Preview downloads never write to the project."""
from collections import OrderedDict
from io import BytesIO
from pathlib import Path
from queue import Queue, Empty
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk

import native as n
from image_repair import resolve, valid_full


def candidates(ws, ids, catalog=None):
    """Only actual, not-yet-present aliases of any selected card identity."""
    if catalog is None:
        catalog = n.local_catalog(ws.game)
    resolver = n.Resolver(ws.game, ws.project, ws.cards, catalog)
    identities = {resolver.canonical(i) for i in ids if i in ws.cards}
    rows = []
    for cid, card in catalog.items():
        identity = resolver.canonical(cid)
        if identity in identities and cid != identity and cid not in ws.cards:
            rows.append((cid, card['name'], identity))
    return sorted(rows, key=lambda row: (row[1].casefold(), row[0]))


def preview_bytes(source, cid):
    """Exact print only: resolve local image or download into a temporary directory."""
    from PIL import Image, ImageOps

    def encode(raw):
        if not valid_full(raw):
            raise ValueError('Not a valid full card image')
        with Image.open(raw) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((360, 520), Image.Resampling.LANCZOS)
            output = BytesIO()
            image.convert('RGB').save(output, format='JPEG', quality=92)
            return output.getvalue()

    local = resolve(source, cid)
    if local is not None:
        return encode(BytesIO(local) if isinstance(local, bytes) else local), 'Local image'
    with TemporaryDirectory(prefix='ygo-print-preview-') as tmp:
        dest = Path(tmp) / f'{cid}.jpg'
        n.get_image(f'https://images.ygoprodeck.com/images/cards/{cid}.jpg', dest)
        return encode(dest), 'Online preview'


def _load(result_queue, source, cid):
    try:
        data, status = preview_bytes(source, cid)
        result_queue.put((cid, data, status))
    except Exception as exc:
        result_queue.put((cid, None, f'Preview unavailable: {exc}'))


class ArtworkPicker:
    def __init__(self, parent, ws, rows, modal, image_preview):
        self.image_preview = image_preview
        self.rows = {cid: (name, identity) for cid, name, identity in rows}
        self.source = SimpleNamespace(game=ws.game, project=ws.project,
                                      dependency_art={i: ws.dependency_art[i] for i in self.rows if i in ws.dependency_art})
        self.selected = set()
        self.result = []
        self.cache = OrderedDict()
        self.jobs = Queue()
        self.inflight = None
        self.focused = None
        self.closed = False
        self.after_id = None
        self.window = w = modal(parent, 'Add alternate artworks', '1060x720')
        w.minsize(820, 570)
        w.protocol('WM_DELETE_WINDOW', self.cancel)
        w.bind('<Escape>', lambda _: self.cancel())
        body = ttk.Frame(w, padding=14)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='Add alternate artworks', style='Title.TLabel').pack(anchor='w')
        ttk.Label(body, text='Mark any number of prints. Click a row to preview its exact artwork. Ctrl / Shift selects multiple rows.', wraplength=950).pack(anchor='w', pady=(3, 10))
        bar = ttk.Frame(body)
        bar.pack(fill='x', pady=(0, 6))
        ttk.Label(bar, text='Search name or print ID').pack(side='left')
        self.query = tk.StringVar(master=w)
        ttk.Entry(bar, textvariable=self.query).pack(side='left', fill='x', expand=True, padx=8)
        self.marked_only = tk.BooleanVar(master=w, value=False)
        ttk.Checkbutton(bar, text='Marked only', variable=self.marked_only, command=self.refresh).pack(side='left')
        panes = ttk.Panedwindow(body, orient='horizontal')
        panes.pack(fill='both', expand=True)
        left = ttk.Frame(panes)
        right = ttk.Frame(panes, padding=(12, 0, 0, 0))
        panes.add(left, weight=3)
        panes.add(right, weight=2)
        table = ttk.Frame(left)
        table.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(table, columns=('marked','name','id','base'), show='headings', selectmode='extended')
        for col, title, width in [('marked','Add',60),('name','Card name',230),('id','Print ID',100),('base','Base ID',100)]:
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, minwidth=45, stretch=(col=='name'), anchor='w' if col=='name' else 'center')
        scroll = ttk.Scrollbar(table, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')
        actions = ttk.Frame(left)
        actions.pack(fill='x', pady=6)
        for text, command in [('Mark selected',self.mark_selected),('Unmark selected',self.unmark_selected),('Mark all filtered',self.mark_all),('Clear marks',self.clear)]:
            ttk.Button(actions, text=text, command=command).pack(side='left', padx=(0, 3))
        self.tree.bind('<<TreeviewSelect>>', self.selection_changed)
        self.tree.bind('<Double-1>', self.double_click)
        self.tree.bind('<space>', self.toggle_selected)
        self.tree.bind('<Button-1>', self.click)
        self.title = ttk.Label(right, text='Card preview', style='Sub.TLabel', wraplength=330)
        self.title.pack(anchor='w')
        self.details = ttk.Label(right, wraplength=330)
        self.details.pack(anchor='w', pady=4)
        self.photo = ttk.Label(right, text='Select a print to preview', anchor='center')
        self.photo.pack(fill='both', expand=True, pady=5)
        self.status = ttk.Label(right, wraplength=330)
        self.status.pack(fill='x', pady=5)
        ttk.Button(right, text='Retry preview', command=self.retry).pack(anchor='e')
        footer = ttk.Frame(body)
        footer.pack(fill='x', pady=(8,0))
        self.count = ttk.Label(footer)
        self.count.pack(side='left')
        ttk.Button(footer, text='Cancel', command=self.cancel).pack(side='right')
        self.add = ttk.Button(footer, text='Import marked artworks', command=self.confirm)
        self.add.pack(side='right', padx=8)
        self.query.trace_add('write', lambda *_: self.refresh())
        self.refresh()
        self.after_id = w.after(75, self.poll)
        if self.tree.get_children():
            first = self.tree.get_children()[0]
            self.tree.selection_set(first)
            self.tree.focus(first)

    def refresh(self):
        q = self.query.get().strip().casefold()
        highlighted = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        for cid, (name, identity) in self.rows.items():
            if self.marked_only.get() and cid not in self.selected:
                continue
            if q not in f'{name} {cid} {cid:08d} {identity}'.casefold():
                continue
            self.tree.insert('', 'end', iid=str(cid), values=('☑' if cid in self.selected else '☐', name, cid, identity))
        retained = [i for i in highlighted if self.tree.exists(i)]
        if retained:
            self.tree.selection_set(retained)
            self.tree.focus(retained[0])
        elif self.focused is not None and not self.tree.exists(str(self.focused)):
            self.focused = None
            self.title.configure(text='Card preview')
            self.details.configure(text='')
            self.photo.configure(image='', text='Select a print to preview')
            self.photo.image = None
            self.status.configure(text='')
        self.update_marks()

    def update_marks(self):
        for iid in self.tree.get_children():
            self.tree.set(iid, 'marked', '☑' if int(iid) in self.selected else '☐')
        self.count.configure(text=f'{len(self.selected)} marked / {len(self.rows)} available · {len(self.tree.get_children())} visible')
        self.add.configure(state='normal' if self.selected else 'disabled')

    def changed(self):
        if self.marked_only.get():
            self.refresh()
        else:
            self.update_marks()

    def mark_selected(self):
        self.selected.update(map(int, self.tree.selection()))
        self.changed()

    def unmark_selected(self):
        self.selected.difference_update(map(int, self.tree.selection()))
        self.changed()

    def mark_all(self):
        self.selected.update(map(int, self.tree.get_children()))
        self.changed()

    def clear(self):
        self.selected.clear()
        self.changed()

    def toggle(self, ids):
        for cid in ids:
            if cid in self.selected:
                self.selected.remove(cid)
            else:
                self.selected.add(cid)
        self.changed()

    def click(self, event):
        iid = self.tree.identify_row(event.y)
        if iid and self.tree.identify_column(event.x) == '#1' and self.tree.identify_region(event.x,event.y) == 'cell':
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.toggle([int(iid)])
            return 'break'

    def double_click(self, event):
        iid = self.tree.identify_row(event.y)
        if iid and self.tree.identify_column(event.x) != '#1':
            self.toggle([int(iid)])
        return 'break'

    def toggle_selected(self, _):
        self.toggle(list(map(int, self.tree.selection())))
        return 'break'

    def selection_changed(self, _=None):
        selected = self.tree.selection()
        focus = self.tree.focus()
        if not selected:
            return
        self.show(int(focus if focus in selected else selected[0]))

    def show(self, cid):
        self.focused = cid
        name, identity = self.rows[cid]
        self.title.configure(text=name)
        self.details.configure(text=f'Print ID: {cid:08d}   |   Base ID: {identity:08d}')
        if cid in self.cache:
            data, status = self.cache[cid]
            self.cache.move_to_end(cid)
            if data is not None:
                self.image_preview(self.photo, BytesIO(data), (300, 435))
            else:
                self.photo.configure(image='', text='No image available')
                self.photo.image = None
            self.status.configure(text=status)
            return
        self.photo.configure(image='', text='Loading card preview…')
        self.photo.image = None
        self.status.configure(text='Looking for the exact print locally or online.')
        if self.inflight is None:
            self.inflight = cid
            Thread(target=_load, args=(self.jobs,self.source,cid), daemon=True).start()

    def poll(self):
        self.after_id = None
        if self.closed:
            return
        try:
            cid, data, status = self.jobs.get_nowait()
            self.inflight = None
            self.cache[cid] = (data,status)
            while len(self.cache) > 48:
                self.cache.popitem(last=False)
            if self.focused is not None:
                self.show(self.focused)
        except Empty:
            pass
        self.after_id = self.window.after(75, self.poll)

    def retry(self):
        if self.focused is not None:
            self.cache.pop(self.focused, None)
            self.show(self.focused)

    def confirm(self):
        if self.selected:
            self.result = [cid for cid in self.rows if cid in self.selected]
            self.cancel()

    def cancel(self):
        self.closed = True
        if self.after_id is not None:
            self.window.after_cancel(self.after_id)
            self.after_id = None
        self.window.destroy()


def choose(parent, ws, rows, modal, image_preview):
    dialog = ArtworkPicker(parent, ws, rows, modal, image_preview)
    parent.wait_window(dialog.window)
    return dialog.result

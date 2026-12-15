"""Visual, project-based Windows desktop editor. No JSON or filenames in the authoring workflow."""
import tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as mb, simpledialog as sd
from pathlib import Path
import copy, queue, threading, importlib.util, json, shutil, tempfile, subprocess, sys, traceback
from collections import OrderedDict
import native as n
from workspace import Workspace, METRICS
from studio_rules import DEFAULT_WEIGHTS, card_rarity as pack_card_rarity
import studio_features as sf

BG='#eef1f5'; INK='#1a2636'; NAV='#182638'; ACCENT='#2463a5'

def scroll_tree(parent,cols,select='browse'):
 frame=ttk.Frame(parent);frame.pack(fill='both',expand=True)
 tree=ttk.Treeview(frame,columns=[c[0] for c in cols],show='headings',selectmode=select)
 sy=ttk.Scrollbar(frame,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=sy.set)
 tree.pack(side='left',fill='both',expand=True);sy.pack(side='right',fill='y')
 for name,label,width in cols:
  tree.heading(name,text=label);tree.column(name,width=width,minwidth=65,stretch=name=='name')
 return tree

def modal(parent,title,size='820x650'):
 w=tk.Toplevel(parent);w.title(title);w.geometry(size);w.minsize(500,350);w.transient(parent.winfo_toplevel());w.grab_set();return w

def guarded(parent,fn):
 # Capture the root before callbacks can destroy their own dialog.
 root=parent._root()
 try:return fn()
 except Exception as e:
  traceback.print_exc()
  try:
   target=parent if parent.winfo_exists() else root
   if target.winfo_exists():mb.showerror('Mod Editor',str(e),parent=target)
  except tk.TclError:
   # The application itself may have closed while handling the exception.
   try:
    if root.winfo_exists():mb.showerror('Mod Editor',str(e),parent=root)
   except tk.TclError:pass

def buttons(parent,items):
 f=ttk.Frame(parent);f.pack(fill='x',pady=6)
 for text,cmd in items:ttk.Button(f,text=text,command=cmd).pack(side='left',padx=(0,6))
 return f

def field(parent,label,value='',choices=None):
 f=ttk.Frame(parent);f.pack(fill='x',pady=4);ttk.Label(f,text=label,width=25).pack(side='left')
 v=tk.StringVar(value=str(value));w=ttk.Combobox(f,textvariable=v,values=choices,state='readonly') if choices is not None else ttk.Entry(f,textvariable=v)
 w.pack(side='left',fill='x',expand=True);return v

def check(parent,label,value=False):
 v=tk.BooleanVar(value=value);ttk.Checkbutton(parent,text=label,variable=v).pack(anchor='w',pady=3);return v

def image_preview(label,path,size=(140,190)):
 try:
  from PIL import Image,ImageTk,ImageOps
  with Image.open(path) as im:
   im=ImageOps.exif_transpose(im);im.thumbnail(size);photo=ImageTk.PhotoImage(im.copy(),master=label)
  label.configure(image=photo,text='');label.image=photo
 except Exception as ex:label.configure(image='',text='No preview: '+('Pillow missing' if isinstance(ex,ImportError) else 'image missing or unreadable'));label.image=None

def pick(parent,title,rows,multiple=False):
 """Rows: (stable ID, display name, context). Search is always available, IDs never typed."""
 w=modal(parent,title,'700x510');body=ttk.Frame(w,padding=14);body.pack(fill='both',expand=True)
 ttk.Label(body,text=title,style='Title.TLabel').pack(anchor='w');q=field(body,'Search');tree=scroll_tree(body,[('name','Name',380),('source','Source / Details',210)],'extended' if multiple else 'browse')
 mapping={};result=[]
 def filter_(*_):
  tree.delete(*tree.get_children());mapping.clear();query=q.get().casefold()
  for i,(key,name,detail) in enumerate(sorted(rows,key=lambda r:str(r[1]).casefold())):
   if query not in f'{name} {detail} {key}'.casefold():continue
   iid=str(i);mapping[iid]=key;tree.insert('','end',iid=iid,values=(name,detail))
 def choose():
  if tree.selection():result.extend(mapping[i] for i in tree.selection());w.destroy()
 q.trace_add('write',filter_);filter_();tree.bind('<Double-1>',lambda e:choose());buttons(body,[('Select',choose),('Cancel',w.destroy)]);parent.wait_window(w);
 if isinstance(parent.winfo_toplevel(),tk.Toplevel):parent.winfo_toplevel().grab_set()
 return result if multiple else (result[0] if result else None)

class Reference:
 def __init__(self,parent,label,rows,value=''):
  self.rows=rows;self.value=value;f=ttk.Frame(parent);f.pack(fill='x',pady=3);ttk.Label(f,text=label,width=25).pack(side='left');self.text=tk.StringVar();ttk.Label(f,textvariable=self.text,wraplength=390).pack(side='left',fill='x',expand=True);ttk.Button(f,text='Select…',command=lambda:self.choose(parent,label)).pack(side='right');self.set(value)
 def set(self,v):self.value=v;self.text.set(next((name for k,name,_ in self.rows if k==v),str(v) or 'Not selected'))
 def choose(self,parent,label):
  k=pick(parent,label,self.rows)
  if k is not None:self.set(k)
 def get(self):return self.value

class CardTable:
 def __init__(self,parent,ws,ids=None,select='extended',compact=False):
  self.ws=ws;self.ids=ids;self.frame=ttk.Frame(parent);self.frame.pack(fill='both',expand=True);bar=ttk.Frame(self.frame);bar.pack(fill='x',pady=4)
  self.q=tk.StringVar();self.search_scope=tk.StringVar(value='All');ttk.Label(bar,text='Search').pack(side='left');ttk.Entry(bar,textvariable=self.q,width=24).pack(side='left',padx=5)
  ttk.Combobox(bar,textvariable=self.search_scope,values=['All','Name','Effect text','ID','Archetype'],state='readonly',width=11).pack(side='left');self.search_scope.trace_add('write',lambda *_:self.refresh())
  self.filters=[];self.cache=OrderedDict();self.pending=None;self.thumbnails=tk.BooleanVar(value=True)
  ttk.Checkbutton(bar,text='Thumbnails',variable=self.thumbnails,command=self.refresh).pack(side='left',padx=5)
  if not compact:ttk.Label(bar,text='Double-click for card details').pack(side='left',padx=8)
  filterbar=ttk.Frame(self.frame);filterbar.pack(fill='x',pady=3)
  for ix,(label,key) in enumerate([('Type','type'),('Race','race'),('Attribute','attribute'),('Source','source'),('Era','era'),('Artwork','art'),('Archetype','archetype'),('Level / Rank','level')]):
   v=tk.StringVar(value='All');self.filters.append((v,key));group=ttk.Frame(filterbar)
   if compact:group.grid(row=ix//4,column=ix%4,sticky='ew',padx=2);filterbar.columnconfigure(ix%4,weight=1)
   else:group.pack(side='left',padx=2)
   ttk.Label(group,text=label,font=('Segoe UI',8)).pack(anchor='w')
   values=['Available','Missing'] if key=='art' else sorted({a for i in ws.cards for a in ws.archetypes(i)}) if key=='archetype' else sorted({self.val(i,c,key) for i,c in ws.cards.items()}-{''})
   box=ttk.Combobox(group,textvariable=v,values=['All']+values,state='readonly',width=11 if key not in ('era','level') else 5);box.pack(fill='x');v.trace_add('write',lambda *_:self.refresh())
  stats=ttk.Frame(self.frame);stats.pack(fill='x');self.min_atk=field(stats,'Min. ATK');self.min_def=field(stats,'Min. DEF');self.min_atk.trace_add('write',lambda *_:self.refresh());self.min_def.trace_add('write',lambda *_:self.refresh())
  self.tree=scroll_tree(self.frame,[('name','Card',245),('type','Type',125),('race','Race',100),('attribute','Attribute',75),('level','Level',55),('era','Era',50),('source','Source',110),('art','Artwork',85)],select)
  ttk.Style(self.tree).configure('Cards.Treeview',rowheight=66);self.tree.configure(show='tree headings',style='Cards.Treeview');self.tree.heading('#0',text='Art');self.tree.column('#0',width=52,minwidth=52,stretch=False)
  if compact:
   sx=ttk.Scrollbar(self.frame,orient='horizontal',command=self.tree.xview);sx.pack(fill='x');self.tree.configure(xscrollcommand=sx.set)
  self.tree.bind('<Destroy>',self.cancel_pending);self.tree.bind('<Double-1>',self.details);self.tree.bind('<Configure>',lambda _:self.schedule());self.tree.bind('<MouseWheel>',lambda _:self.schedule(),add='+');self.tree.bind('<ButtonRelease-1>',lambda _:self.schedule(),add='+');self.tree.bind('<KeyRelease>',lambda _:self.schedule(),add='+')
  # The scrollbar is a sibling of the tree. Refresh only currently visible thumbnails on scrolling.
  for child in self.tree.master.winfo_children():
   if isinstance(child,ttk.Scrollbar):
    self.tree.configure(yscrollcommand=lambda a,b,c=child:(c.set(a,b),self.schedule()));break
  self.count=tk.StringVar();ttk.Label(self.frame,textvariable=self.count).pack(anchor='w');self.q.trace_add('write',lambda *_:self.refresh());self.refresh()
 def val(self,i,c,k):
  if k=='art':return 'Available' if self.ws.has_art(i) else 'Missing'
  if k=='source':return str(self.ws.source.get(i,''))
  return str(c.get(k,0 if k=='era' else ''))
 def cancel_pending(self,event=None):
  if self.pending is not None:
   try:self.tree.after_cancel(self.pending)
   except tk.TclError:pass
   self.pending=None
 def schedule(self):
  if not self.tree.winfo_exists():return
  if self.pending is not None:self.tree.after_cancel(self.pending)
  self.pending=self.tree.after(55,self.draw_thumbnails)
 def draw_thumbnails(self):
  self.pending=None
  if not self.thumbnails.get() or not self.tree.winfo_exists():return
  try:from PIL import Image,ImageTk
  except ImportError:return
  ids=self.tree.get_children();a,b=self.tree.yview();lo=max(0,int(a*len(ids))-1);hi=min(len(ids),int(b*len(ids))+3)
  for iid in ids[lo:hi]:
   i=int(iid)
   if i not in self.cache:
    try:
     with Image.open(self.ws.card_art(i)) as im:im.thumbnail((43,61));self.cache[i]=ImageTk.PhotoImage(im.copy(),master=self.tree)
    except (OSError,ValueError,SyntaxError,TypeError):self.cache[i]=None
   self.cache.move_to_end(i)
   if self.cache[i] is not None:self.tree.item(iid,image=self.cache[i])
  while len(self.cache)>250:
   i,_=self.cache.popitem(last=False)
   if self.tree.exists(str(i)):self.tree.item(str(i),image='')
 def refresh(self):
  self.tree.delete(*self.tree.get_children());q=self.q.get().casefold();rows=self.ws.cards;count=0
  self.tree.configure(show='tree headings' if self.thumbnails.get() else 'headings',style='Cards.Treeview' if self.thumbnails.get() else 'Treeview')
  try:atk=int(self.min_atk.get() or -9999);defense=int(self.min_def.get() or -9999)
  except ValueError:return
  for i,c in sorted(rows.items(),key=lambda x:x[1]['name'].casefold()):
   if self.ids is not None and i not in self.ids:continue
   search_fields={'Name':c['name'],'Effect text':c.get('desc',''),'ID':str(i),'Archetype':' '.join(self.ws.archetypes(i))};hay=search_fields.get(self.search_scope.get(),' '.join(search_fields.values()))
   if q not in hay.casefold():continue
   if any(v.get()!='All' and (v.get() not in self.ws.archetypes(i) if k=='archetype' else v.get()!=self.val(i,c,k)) for v,k in self.filters):continue
   if int(c.get('atk',0) or 0)<atk or int(c.get('defense',0) or 0)<defense:continue
   self.tree.insert('','end',iid=str(i),values=(c['name'],*[self.val(i,c,k) for k in ('type','race','attribute','level','era','source','art')]));count+=1
  self.count.set(f'{count:,} cards');self.schedule()
 def selected(self):return [int(i) for i in self.tree.selection()]
 def details(self,event=None):
  ids=self.selected()
  if not ids:return
  i=ids[0];c=self.ws.cards[i];w=tk.Toplevel(self.tree);w.title(c['name']);w.geometry('790x570');f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True);photo=ttk.Label(f,anchor='center');photo.pack(side='left',padx=(0,18));image_preview(photo,self.ws.card_art(i),(300,445));right=ttk.Frame(f);right.pack(side='left',fill='both',expand=True);ttk.Label(right,text=c['name'],style='Title.TLabel',wraplength=390).pack(anchor='w');ttk.Label(right,text=f"ID: {i}  |  {c.get('type','')} / {c.get('race','')}\n{c.get('attribute','')}  |  Level / Rank: {c.get('level','')}  |  ATK {c.get('atk','')} / DEF {c.get('defense','')}\nEra: {c.get('era',0)}  |  {self.ws.source.get(i,'')}\nArchetypes: {', '.join(self.ws.archetypes(i)) or 'None'}",wraplength=390).pack(anchor='w',pady=9);desc=tk.Text(right,wrap='word',height=12);desc.pack(fill='both',expand=True);desc.insert('end',c.get('desc',''));desc.configure(state='disabled');ttk.Button(right,text='Close',command=w.destroy).pack(anchor='e',pady=8)
  if self.ws.project:
   def edit_labels():
    owner=self.tree.winfo_toplevel()
    app=owner
    while not hasattr(app,'require_idle') and getattr(app,'master',None):app=app.master
    if hasattr(app,'require_idle'):app.require_idle()
    label_dialog(w,self.ws,i)
   ttk.Button(right,text='Edit shop labels…',command=lambda:guarded(w,edit_labels)).pack(anchor='w',pady=4)

def label_dialog(parent,ws,cid):
 current=sf.labels(ws,cid);w=modal(parent,'Shop labels — '+ws.cards[cid]['name'],'720x570');f=ttk.Frame(w,padding=12);f.pack(fill='both',expand=True)
 ttk.Label(f,text='Automatic and custom shop labels. Changes apply through this mod, not the base files.',wraplength=660).pack(anchor='w')
 lb=tk.Listbox(f,selectmode='extended');lb.pack(fill='both',expand=True,pady=8);values=list(current)
 def fill():
  lb.delete(0,'end')
  for t in values:lb.insert('end',f'{sf.label_name(ws,t)}  [{t}]' if sf.label_name(ws,t)!=t else t)
 def add():
  # Include all native labels from the available cards, plus named archetypes.
  tags={t for c in ws.cards.values() for t in sf.automatic_labels(ws,c)}|set(sf.weight_data(ws).get('card_categories',{}))
  tags|={f'set:{k&0xfff}' for k in ws.set_names if k&0xfff}
  choice=pick(w,'Choose existing label',[(t,sf.label_name(ws,t),t) for t in sorted(tags) if not t.startswith('relic:')]);w.grab_set()
  if choice and choice not in values:values.append(choice);fill()
 def custom():
  t=sd.askstring('Custom label','Enter label (e.g. gx:contact_fusion)',parent=w)
  if t:
   for tag in sf.clean_tags([t]):
    if tag not in values:values.append(tag)
   fill()
 def remove():
  for ix in reversed(lb.curselection()):values.pop(ix)
  fill()
 def save():sf.set_labels(ws,cid,values);w.destroy()
 buttons(f,[('Add existing…',lambda:guarded(w,add)),('New label…',lambda:guarded(w,custom)),('Remove selected',remove),('Restore automatic',lambda:(values.__setitem__(slice(None),sorted(sf.automatic_labels(ws,ws.cards[cid]))),fill())),('Save labels',lambda:guarded(w,save)),('Cancel',w.destroy)]);fill()
 parent.wait_window(w)

def choose_cards(parent,ws,title,initial=(),duplicates=False):
 # Reserve the action areas first: Tk's packer otherwise clips later children
 # when the large catalogue requests more room than the window can provide.
 width=min(1190,max(800,parent.winfo_screenwidth()-60));height=min(740,max(460,parent.winfo_screenheight()-100))
 w=modal(parent,title,f'{width}x{height}');w.minsize(800,460)
 body=ttk.Frame(w,padding=10);body.pack(fill='both',expand=True)
 ttk.Label(body,text=title,style='Title.TLabel').pack(anchor='w')
 ttk.Label(body,text='Double-click a card to add it. Ctrl / Shift selects multiple cards.').pack(anchor='w',pady=(0,4))
 result=[];chosen=list(initial)
 footer=ttk.Frame(body);footer.pack(side='bottom',fill='x',pady=(5,0))
 count=tk.StringVar(master=w);ttk.Label(footer,textvariable=count).pack(side='left')
 def done():result.append(chosen.copy());w.destroy()
 ttk.Button(footer,text='Cancel',command=w.destroy).pack(side='right')
 ttk.Button(footer,text='Apply',command=done).pack(side='right',padx=6)
 pan=ttk.Panedwindow(body,orient='horizontal');pan.pack(fill='both',expand=True)
 left=ttk.Frame(pan);right=ttk.Frame(pan,padding=(8,0,0,0));pan.add(left,weight=3);pan.add(right,weight=1)
 # Keep enough room for the selected-card list even when the catalogue is wide.
 def fit_panes(event):
  if event.width>300:pan.sashpos(0,min(int(event.width*.72),event.width-245))
 pan.bind('<Configure>',fit_panes)
 actions=ttk.Frame(left);actions.pack(fill='x',pady=(0,4))
 ttk.Label(right,text='Selected cards',style='Sub.TLabel').pack(anchor='w')
 removebar=ttk.Frame(right);removebar.pack(fill='x',pady=3)
 previewbox=ttk.Frame(right);previewbox.pack(side='bottom',fill='x',pady=3)
 photo=ttk.Label(previewbox,text='Card preview',anchor='center');photo.pack(fill='x')
 desc=tk.Text(previewbox,height=4,width=24,wrap='word',relief='flat',takefocus=False);desc.pack(fill='x');desc.configure(state='disabled')
 lb=tk.Listbox(right,selectmode='extended',height=5,width=24,exportselection=False);lb.pack(fill='both',expand=True)
 cards=CardTable(left,ws,compact=True)
 def show():
  lb.delete(0,'end')
  for i in chosen:lb.insert('end',ws.cards.get(i,{}).get('name',str(i)))
  count.set(f'{len(chosen)} selected')
 def add(ids=None):
  for i in cards.selected() if ids is None else ids:
   if (duplicates and chosen.count(i)<3) or i not in chosen:chosen.append(i)
  show()
 def remove():
  for j in reversed(lb.curselection()):chosen.pop(j)
  show()
 def preview(*_):
  ids=cards.selected()
  if ids:
   i=ids[0];image_preview(photo,ws.card_art(i),(100,135));desc.configure(state='normal');desc.delete('1.0','end');desc.insert('end',ws.cards[i].get('desc',''));desc.configure(state='disabled')
 def double_add(event):
  iid=cards.tree.identify_row(event.y)
  if iid:add([int(iid)])
  return 'break'
 ttk.Button(actions,text='Add selection →',command=add).pack(side='left')
 ttk.Button(removebar,text='Remove',command=remove).pack(side='left')
 ttk.Button(removebar,text='Remove all',command=lambda:(chosen.clear(),show())).pack(side='left',padx=3)
 cards.tree.bind('<<TreeviewSelect>>',preview);cards.tree.bind('<Double-1>',double_add)
 cards.tree.bind('<Return>',lambda _:(add(),'break')[1]);w.bind('<Escape>',lambda _:w.destroy())
 show();parent.wait_window(w)
 if isinstance(parent.winfo_toplevel(),tk.Toplevel) and parent.winfo_toplevel().winfo_exists():parent.winfo_toplevel().grab_set()
 return result[0] if result else None

class Editor(tk.Tk):
 def __init__(self,game=n.ROOT):
  super().__init__();self.title('YGO-Rogue • Mod Studio 0.4.22');self.geometry('1320x820');self.minsize(1080,690);self.configure(bg=BG);self.ws=Workspace(game);self.busy=False;self.jobs=queue.Queue();self.page='Projects';self.kind=None;self.relic_catalog=None
  style=ttk.Style(self);style.theme_use('clam');style.configure('.',font=('Segoe UI',10));style.configure('TFrame',background=BG);style.configure('TLabel',background=BG,foreground=INK);style.configure('Title.TLabel',font=('Segoe UI',20,'bold'));style.configure('Sub.TLabel',font=('Segoe UI',12,'bold'));style.configure('TButton',padding=(9,6));style.configure('Treeview',rowheight=27,background='white',fieldbackground='white');style.configure('Treeview.Heading',font=('Segoe UI',10,'bold'));style.map('Treeview',background=[('selected',ACCENT)],foreground=[('selected','white')]);style.configure('TNotebook',background=BG)
  top=tk.Frame(self,bg=NAV,height=66);top.pack(fill='x');tk.Label(top,text='YGO-ROGUE  /  MOD STUDIO',font=('Segoe UI',15,'bold'),bg=NAV,fg='white',padx=18,pady=14).pack(side='left');self.project_label=tk.StringVar(value='No project open');tk.Label(top,textvariable=self.project_label,bg=NAV,fg='#b6cadd',font=('Segoe UI',11)).pack(side='left',padx=18);ttk.Button(top,text='Export mod',command=lambda:self.guard(self.export)).pack(side='right',padx=16)
  shell=ttk.Frame(self);shell.pack(fill='both',expand=True);nav=tk.Frame(shell,bg=NAV,width=206);nav.pack(side='left',fill='y');nav.pack_propagate(False);self.nav={}
  for label in ('Projects','Settings','Cards','Booster','Decks','Characters','Relics','AI Profiles','Validation'):
   b=tk.Button(nav,text=label,anchor='w',relief='flat',bd=0,padx=19,pady=13,font=('Segoe UI',11),bg=NAV,fg='white',activebackground=ACCENT,activeforeground='white',command=lambda x=label:self.guard(lambda:self.navigate(x)));b.pack(fill='x');self.nav[label]=b
  self.main=ttk.Frame(shell,padding=18);self.main.pack(side='left',fill='both',expand=True);self.status=tk.StringVar(value='Ready');ttk.Label(self,textvariable=self.status,padding=8).pack(fill='x');self.navigate('Projects');self.after(100,self.poll);self.protocol('WM_DELETE_WINDOW',self.close)
 def close(self):
  if self.busy:
   mb.showinfo('Import running','The import is still running. Wait for it to finish before closing the editor.',parent=self);return
  self.destroy()
 def guard(self,fn):
  return guarded(self,fn)
 def require_idle(self):
  if self.busy:raise ValueError('This operation changes the active card pool or project. Finish the current import first.')
 def navigate(self,page):
  if page!='Projects' and not self.ws.project:raise ValueError('Create or open a project first.')
  self.page=page
  for w in self.main.winfo_children():w.destroy()
  for p,b in self.nav.items():b.configure(bg=ACCENT if p==page else NAV)
  ttk.Label(self.main,text=page,style='Title.TLabel').pack(anchor='w',pady=(0,8))
  if self.ws.project:self.project_label.set(self.ws.manifest['name']+'  •  v'+self.ws.manifest.get('version','1.0'))
  if page=='Projects':self.projects()
  elif page=='Settings':self.settings()
  elif page=='Cards':self.card_page()
  elif page=='Validation':self.validation()
  elif page=='AI Profiles':self.ai_page()
  else:self.list_page(page)
 def projects(self):
  ttk.Label(self.main,text='Projects are managed automatically. Exported mods are installed in mods/.').pack(anchor='w')
  q=field(self.main,'Search projects');tree=scroll_tree(self.main,[('name','Project',300),('version','Version',110),('era','Era',90),('deps','Dependencies',120)])
  rows=self.ws.projects()
  def project_filter(*_):
   tree.delete(*tree.get_children())
   for i,(p,m) in enumerate(rows):
    if q.get().casefold() in m['name'].casefold():tree.insert('','end',iid=str(i),values=(m['name'],m.get('version',''),m.get('defaultEra',0),len(m.get('requires',[]))))
  q.trace_add('write',project_filter);project_filter()
  def open_():
   self.require_idle()
   if tree.selection():self.ws.open(rows[int(tree.selection()[0])][0]);self.navigate('Settings')
  def new():
   self.require_idle()
   w=modal(self,'New mod project','540x320');f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True);name=field(f,'Display name');era=field(f,'Default era',0)
   def save():self.ws.new(name.get(),int(era.get()));w.destroy();self.navigate('Settings')
   buttons(f,[('Create project',lambda:guarded(w,save)),('Cancel',w.destroy)])
  def import_():
   self.require_idle()
   path=fd.askopenfilename(parent=self,filetypes=[('YGO Mods','*.ygomod *.zip')]);
   if path:self.ws.import_mod(path);self.navigate('Settings')
  def old():
   self.require_idle()
   path=fd.askdirectory(parent=self,title='Import existing project')
   if path:
    import tempfile
    with tempfile.TemporaryDirectory() as td:
     arc=n.export(Path(path),Path(td)/'old.ygomod');self.ws.import_mod(arc)
    self.navigate('Settings')
  buttons(self.main,[('+ New project',new),('Open',lambda:self.guard(open_)),('Import mod',lambda:self.guard(import_)),('Import old project',lambda:self.guard(old))]);tree.bind('<Double-1>',lambda _:self.guard(open_))
 def settings(self):
  m=self.ws.manifest;f=ttk.Frame(self.main,padding=8);f.pack(fill='x');name=field(f,'Display name',m['name']);version=field(f,'Version',m.get('version','1.0.0'));era=field(f,'Default era',m.get('defaultEra',0));author=field(f,'Author',m.get('author',''));description=field(f,'Description',m.get('description',''));ttk.Label(f,text='Technical mod ID (automatic): '+m['id']).pack(anchor='w',pady=8)
  ttk.Label(self.main,text='Dependencies',style='Sub.TLabel').pack(anchor='w',pady=(18,4));ttk.Label(self.main,text='Select the required installed mods. Unrelated mods are ignored during card import.').pack(anchor='w');installed=self.ws.installed();options={};q=field(self.main,'Search mods');area=ttk.Frame(self.main);area.pack(fill='both',expand=True)
  for mid in sorted(set(installed)|set(m.get('requires',[]))):
   if mid!=m['id']:options[mid]=tk.BooleanVar(value=mid in m.get('requires',[]))
  def refresh(*_):
   for w in area.winfo_children():w.destroy()
   for mid,v in options.items():
    label=installed.get(mid,({'name':'MISSING: '+mid},None))[0]['name'];
    if q.get().casefold() in (label+' '+mid).casefold():ttk.Checkbutton(area,text=label,variable=v).pack(anchor='w')
  q.trace_add('write',refresh);refresh()
  def save():
   if self.busy and ([k for k,v in options.items() if v.get()]!=m.get('requires',[]) or int(era.get())!=m.get('defaultEra',0)):raise ValueError('Dependency and era changes must wait for the import; other settings are editable.')
   if not name.get().strip() or int(era.get())<0:raise ValueError('Name and non-negative era required.')
   requires=[k for k,v in options.items() if v.get()];self.ws.set_manifest(name=name.get().strip(),version=version.get(),defaultEra=int(era.get()),author=author.get(),description=description.get(),requires=requires,loadAfter=requires);self.status.set(self.ws.problem or 'Project settings saved.');self.navigate('Settings')
  buttons(self.main,[('Save settings',lambda:self.guard(save))]);ttk.Label(self.main,text='Era is stored as metadata; in-game era filtering is not connected yet.').pack(anchor='w')
 def card_page(self):
  top=ttk.Frame(self.main);top.pack(fill='x');own=tk.BooleanVar(value=False);images=tk.BooleanVar(value=True);cropped=tk.BooleanVar(value=True)
  ttk.Button(top,text='+ Import card list',command=lambda:self.guard(lambda:self.import_list(images.get(),cropped.get()))).pack(side='left',padx=4);ttk.Checkbutton(top,text='Card images',variable=images).pack(side='left');ttk.Checkbutton(top,text='Artworks',variable=cropped).pack(side='left');ttk.Checkbutton(top,text='Project cards only',variable=own,command=lambda:filter_()).pack(side='left',padx=8)
  cards=CardTable(self.main,self.ws);photo=ttk.Label(self.main,text='Select a card');photo.pack(side='left',padx=8);detail=ttk.Label(self.main,wraplength=640,justify='left');detail.pack(side='left',fill='x',expand=True)
  def filter_():cards.ids={int(x['id']) for x in self.ws.records('Cards')} if own.get() else None;cards.refresh()
  def preview(*_):
   ids=cards.selected()
   if ids:
    i=ids[0];c=self.ws.cards[i];image_preview(photo,self.ws.card_art(i),(95,130));detail.configure(text=f"{c['name']}  ·  ATK {c.get('atk',0)} / DEF {c.get('defense',0)}\n{c.get('desc','')}")
  cards.tree.bind('<<TreeviewSelect>>',preview)
  def delete():
   self.require_idle()
   ownids={int(x['id']) for x in self.ws.records('Cards')};ids=[i for i in cards.selected() if i in ownids]
   if ids and mb.askyesno('Remove cards',f'{len(ids)} project cards to remove?',parent=self):
    for i in ids:self.ws.delete('Cards',i)
    self.navigate('Cards')
  buttons(top,[('Remove project cards',lambda:self.guard(delete)),('Add alternate artworks…',lambda:self.guard(lambda:self.alternate_art(cards.selected()))),('Repair missing artwork',lambda:self.guard(self.repair_images)),('Repair selected images',lambda:self.guard(lambda:self.repair_images(cards.selected()))),('Refresh translations',lambda:self.guard(self.refresh_translations))])
 def alternate_art(self,ids):
  self.require_idle()
  if not ids:raise ValueError('Select a card first.')
  from artwork_picker import candidates, choose
  options=candidates(self.ws,ids)
  if not options:raise ValueError('No additional matching artwork IDs found for the selected cards.')
  choices=choose(self,self.ws,options,modal,image_preview)
  if choices:
   path=self.ws.project/'reports/alternate-print.txt';path.parent.mkdir(exist_ok=True);path.write_text('\n'.join(map(str,choices))+'\n',encoding='utf8');self.start_import(path,True,True,True,preserve_report=True,translations=False)
 def repair_images(self,selected=None):
  self.require_idle()
  if selected is not None and not selected:raise ValueError('Select at least one card.')
  ids=list(selected) if selected is not None else list(self.ws.cards)
  if not mb.askyesno('Repair card images',f'Check {len(ids)} cards (including base game and dependencies)? Missing images will be restored locally or downloaded. Existing valid images are preserved. No card definitions will change.',parent=self):return
  self.busy=True;self.status.set('Checking card images…')
  from image_repair import repair
  def run():
   try:self.jobs.put(('done',repair(self.ws,ids,lambda s:self.jobs.put(('progress',s)))))
   except Exception as e:self.jobs.put(('error',str(e)))
  threading.Thread(target=run,daemon=True).start()
 def refresh_translations(self):
  self.require_idle();ids=[int(c['id']) for c in self.ws.records('Cards')]
  if not ids:raise ValueError('This project has no added cards.')
  path=self.ws.project/'reports/translation-refresh.txt';path.parent.mkdir(exist_ok=True);path.write_text('\n'.join(map(str,ids)),encoding='utf8');self.start_import(path,False,False,preserve_report=True,translations=True)
 def import_list(self,images,cropped):
  self.require_idle()
  if self.ws.problem:raise ValueError(self.ws.problem)
  path=fd.askopenfilename(parent=self,filetypes=[('Card lists','*.txt *.csv *.json *.ydk'),('All files','*.*')]);
  if not path:return
  self.start_import(Path(path),images,cropped)
 def start_import(self,path,images=True,cropped=True,alternate_prints=False,preserve_report=False,translations=True):
  self.require_idle();self.busy=True;self.status.set('Import running…');p=self.ws.project;era=int(self.ws.manifest.get('defaultEra',0))
  def run():
   try:self.jobs.put(('done',n.import_cards(self.ws.game,p,Path(path),images,cropped,era,lambda s:self.jobs.put(('progress',s)),alternate_prints=alternate_prints,preserve_report=preserve_report,translations=translations)))
   except Exception as e:self.jobs.put(('error',str(e)))
  threading.Thread(target=run,daemon=True).start()
 def poll(self):
  try:
   while True:
    kind,data=self.jobs.get_nowait()
    if kind=='progress':self.status.set(data)
    else:
     self.busy=False;self.ws.refresh()
     if self.page=='Cards' and not self.grab_current():self.navigate('Cards')
     if kind=='error':self.status.set('Import failed: '+str(data))
     else:self.status.set('Import finished — '+', '.join(f'{k}: {len(v)}' for k,v in data.items())+' | See Validation')
  except queue.Empty:pass
  self.after(100,self.poll)
 def list_page(self,kind):
  q=field(self.main,'Search');era_filter=field(self.main,'Era','All',['All']+sorted({str(r.get('era',self.ws.manifest.get('defaultEra',0))) for r in self.ws.records(kind)}));role=field(self.main,'Role','All',['All','Playable','Opponent only','Has opponent deck']) if kind=='Characters' else None;tree=scroll_tree(self.main,[('name','Name',320),('info','Details',350),('era','Era',70)]);rows=self.ws.records(kind);lookup={}
  def filter_(*_):
   tree.delete(*tree.get_children());lookup.clear()
   for i,r in enumerate(sorted(rows,key=lambda x:x['name'].casefold())):
    if q.get().casefold() not in r['name'].casefold():continue
    if era_filter.get()!='All' and era_filter.get()!=str(r.get('era',self.ws.manifest.get('defaultEra',0))):continue
    if role and ((role.get()=='Playable' and not r.get('playable',True)) or (role.get()=='Opponent only' and r.get('playable',True)) or (role.get()=='Has opponent deck' and not r.get('opponent'))):continue
    key=str(r.get('key',r.get('id')));info={'Booster':lambda:f"{len(r.get('common',[]))} Common · {len(r.get('rare',[]))} Rare",'Decks':lambda:f"{len(self.ws.read_deck(key)['main'])} Main",'Characters':lambda:('Playable' if r.get('playable',True) else 'Opponent only')+(' · Opponent' if r.get('opponent') else ''),'Relics':lambda:r.get('description','')}[kind]();lookup[str(i)]=r;tree.insert('','end',iid=str(i),values=(r['name'],info,r.get('era',self.ws.manifest.get('defaultEra',0))))
  q.trace_add('write',filter_);era_filter.trace_add('write',filter_)
  if role:role.trace_add('write',filter_)
  filter_()
  def selected():return lookup.get(tree.selection()[0]) if tree.selection() else None
  def edit(r=None):{'Booster':self.booster,'Decks':self.deck,'Characters':self.character,'Relics':self.relic}[kind](r)
  def remove():
   r=selected()
   if r and mb.askyesno('Remove',f"{r['name']} remove?",parent=self):self.ws.delete(kind,str(r.get('key',r.get('id'))));self.navigate(kind)
  buttons(self.main,[('+ New',lambda:self.guard(edit)),('Edit',lambda:self.guard(lambda:edit(selected())) if selected() else None),('Remove',lambda:self.guard(remove))]);tree.bind('<Double-1>',lambda _:self.guard(lambda:edit(selected())) if selected() else None)
  if kind=='Decks':buttons(self.main,[('Import single YDK',lambda:self.guard(lambda:self.deck(None,True))),('Bulk import folder…',lambda:self.guard(lambda:self.bulk_deck_import(True))),('Import multiple YDKs…',lambda:self.guard(lambda:self.bulk_deck_import(False))),('Last import report',lambda:self.guard(self.deck_import_report))])
 def bulk_deck_import(self,folder):
  from bulk_decks import discover,inspect,commit,GX_REPLACEMENTS,GX_NAMES
  self.require_idle()
  root=None
  if folder:
   root=fd.askdirectory(parent=self,title='Select the deck folder (all subfolders included)')
   if not root:return
   paths=discover(root)
  else:
   paths=fd.askopenfilenames(parent=self,title='Select YDK files',filetypes=[('YDK decks','*.ydk *.YDK'),('All files','*.*')])
  if not paths:
   mb.showinfo('Bulk deck import','No YDK files found.',parent=self);return
  self.status.set(f'Checking {len(paths)} decks…');self.update_idletasks()
  rows=inspect(self.ws,paths,root)
  candidates=sorted({i for r in rows for i in r.get('missing',[]) if i in GX_REPLACEMENTS})
  if candidates:
   message='Some unavailable GX card IDs have older or official alternative implementations. These are NOT artwork aliases and may have different effects. Use these alternatives for this import? Original YDK files will not be modified.\n\n'+'\n'.join(f'{GX_NAMES[i]}: {i} -> {GX_REPLACEMENTS[i]}' for i in candidates)
   if mb.askyesno('Optional GX card replacements',message,parent=self):rows=inspect(self.ws,paths,root,replace_gx=True)
  self.status.set('Deck import review ready.')
  self.deck_import_dialog(rows,lambda:commit(self.ws,rows))
 def deck_import_report(self):
  rows=n.read(self.ws.project/'reports/deck-import.json',[])
  if not rows:mb.showinfo('Deck import','No bulk deck import report yet.',parent=self);return
  self.deck_import_dialog(rows)
 def deck_import_dialog(self,rows,apply=None):
  from collections import Counter
  w,f=self.edit_window('Bulk deck import' if apply else 'Last deck import','1050x690')
  counts=Counter(r['status'] for r in rows)
  ttk.Label(f,text=f'{len(rows)} decks · '+ ' · '.join(f'{k}: {v}' for k,v in counts.items()),wraplength=950).pack(anchor='w',pady=4)
  if apply:ttk.Label(f,text='All ready decks will be imported. Missing or invalid decks are skipped. Existing decks are never overwritten.',wraplength=950).pack(anchor='w',pady=4)
  query=field(f,'Search decks');status=field(f,'Status','All',['All']+sorted(counts));tree=scroll_tree(f,[('name','Deck / folder',380),('status','Status',130),('counts','Main / Extra / Side',145),('info','Details',280)])
  detail=tk.Text(f,height=5,wrap='word',font=('Segoe UI',10));detail.pack(fill='x',pady=8);detail.configure(state='disabled')
  def show(*_):
   tree.delete(*tree.get_children())
   for i,r in enumerate(rows):
    if status.get()!='All' and status.get()!=r['status']:continue
    if query.get().casefold() not in (r['name']+' '+r['relative']+' '+r['detail']).casefold():continue
    sections=r.get('sections');size=' / '.join(str(len(sections[z])) for z in ('main','extra','side')) if sections else ' / '.join(map(str,r['counts'])) if r.get('counts') else '—'
    tree.insert('','end',iid=str(i),values=(r['name'],r['status'],size,r['detail']))
  def selected(*_):
   if not tree.selection():return
   r=rows[int(tree.selection()[0])];message=r['relative']+'\n'+r['detail']
   if r.get('replacements'):message+='\nHistorical implementation replacements (effects may differ): '+', '.join(f'{a} → {b}' for a,b in r['replacements'].items())
   if r.get('aliases'):message+='\nArtwork substitutions: '+', '.join(f'{a} → {b}' for a,b in r['aliases'].items())
   detail.configure(state='normal');detail.delete('1.0','end');detail.insert('end',message);detail.configure(state='disabled')
  query.trace_add('write',show);status.trace_add('write',show);tree.bind('<<TreeviewSelect>>',selected);show()
  def save():
   self.require_idle();report=apply();w.destroy();self.navigate('Decks');counts=Counter(r['status'] for r in report);self.status.set('Deck import: '+', '.join(f'{k}: {v}' for k,v in counts.items()));self.deck_import_dialog(report)
  def missing():
   ids=sorted({i for r in rows for i in r.get('missing',[])})
   if not ids:mb.showinfo('Missing cards','No missing cards in this import.',parent=w);return
   path=fd.asksaveasfilename(parent=w,defaultextension='.txt',initialfile='missing-deck-cards.txt',filetypes=[('Card ID list','*.txt')])
   if path:Path(path).write_text(''.join(f'{i}\n' for i in ids),encoding='utf8')
  items=[('Export missing card IDs…',lambda:guarded(w,missing)),('Close',w.destroy)]
  if apply:items.insert(0,(f'Import {counts.get("Ready",0)} ready decks',lambda:guarded(w,save)))
  buttons(f,items)
 def refs(self,kind):
  store={'packs':self.ws.packs,'relics':self.ws.relics,'decks':self.ws.decks}[kind];return [(k,(v.get('name',k) if isinstance(v,dict) else self.ws.deck_name(k)),k) for k,v in store.items()]
 def edit_window(self,title,size='800x670'):
  w=modal(self,title,size);f=ttk.Frame(w,padding=14);f.pack(fill='both',expand=True);ttk.Label(f,text=title,style='Title.TLabel').pack(anchor='w',pady=(0,8));return w,f
 def image_field(self,parent,kind,key,current=''):
  frame=ttk.Frame(parent);frame.pack(fill='x',pady=5);label=ttk.Label(frame,text='No image',anchor='center');label.pack(side='left');state={'old':current,'source':None};p=self.ws.project/current
  size=(260,130) if kind=='character-backgrounds' else (96,116)
  if current:image_preview(label,p if p.is_file() else self.ws.game/current,size)
  def choose():
   path=fd.askopenfilename(parent=parent,filetypes=[('Images','*.png *.jpg *.jpeg *.webp *.gif')]);
   if path:state['source']=Path(path);image_preview(label,path,size)
  ttk.Button(frame,text='Choose / replace image',command=choose).pack(side='left',padx=8)
  def save():return self.ws.image(state['source'],kind,key) if state['source'] else state['old']
  return save
 def card_group(self,parent,label,initial,duplicates=False):
  data=list(initial);frame=ttk.Frame(parent);frame.pack(fill='x',pady=4);ttk.Label(frame,text=label,width=25).pack(side='left');value=tk.StringVar();ttk.Label(frame,textvariable=value,wraplength=440).pack(side='left',fill='x',expand=True)
  def refresh():value.set(f'{len(data)} cards · '+', '.join(self.ws.cards.get(i,{}).get('name',str(i)) for i in data[:4])+(' …' if len(data)>4 else ''))
  def choose():
   selected=choose_cards(parent,self.ws,label,data,duplicates)
   if selected is not None:data[:]=selected;refresh()
  ttk.Button(frame,text='Choose cards…',command=lambda:guarded(parent,choose)).pack(side='right');refresh();return data,refresh
 def open_web(self,mode,initial,save,previous=None):
  from webedit import Session
  session=Session(self.ws,mode,initial);w=modal(self,'Deck Studio' if mode=='deck' else 'Booster Studio','690x350');f=ttk.Frame(w,padding=18);f.pack(fill='both',expand=True);ttk.Label(f,text='Continue in your browser',style='Title.TLabel').pack(anchor='w');ttk.Label(f,text='Keep this window open while working in the browser. After saving, click Close studio here. You can save repeatedly. Export a draft in the browser before closing if needed.',wraplength=620).pack(anchor='w',pady=8);url=field(f,'Local editor URL',session.url)
  def close():
   if not mb.askyesno('Close studio','Close the browser connection? Unsaved browser edits will not be written to the project.',parent=w):return
   session.stop();w.destroy();self.navigate('Decks' if mode=='deck' else 'Booster')
  def check_results():
   if not w.winfo_exists():return
   try:data,response=session.results.get_nowait()
   except queue.Empty:w.after(120,check_results);return
   try:save(data)
   except Exception as e:response.put((False,str(e)));w.after(120,check_results);return
   response.put((True,'Saved to your mod project. You can keep editing or close the studio.'));w.after(120,check_results)
  buttons(f,[('Open browser',lambda:guarded(w,session.launch)),('Close studio',close)]);w.protocol('WM_DELETE_WINDOW',close);w.after(120,check_results)
  if previous is not None:previous.destroy()
  guarded(w,session.launch)
 def booster(self,raw=None):
  r=copy.deepcopy(raw or {});key=r.get('id') or self.ws.new_id('Booster');w,f=self.edit_window('Booster artwork','630x330');image=self.image_field(f,'packs',key,r.get('image',''));ttk.Label(f,text='Choose an image. The browser editor handles cards, rarities and weights.',wraplength=550).pack(anchor='w',pady=8)
  def start():
   # Copy to the project before opening; no JSON file is created until Save.
   path=image()
   if not path:raise ValueError('Choose a booster image.')
   entries=[{'id':i,'rarity':pack_card_rarity(r,i),'weight':float(r.get('rarity_weights',{}).get(str(i),1))} for i in dict.fromkeys(r.get('common',[])+r.get('rare',[]))]
   def save(d):
    common=[x['id'] for x in d['entries'] if x['rarity']=='Common'];rare=[x['id'] for x in d['entries'] if x['rarity']!='Common'];self.ws.write('Booster',{**{k:v for k,v in r.items() if k!='character_booster'},'id':key,'name':d['name'].strip(),'era':d['era'],'size':9,'draft_only':d['draft_only'],'common':common,'rare':rare,'image':path,'rarities':{str(x['id']):[x['rarity']] for x in d['entries']},'rarity_weights':{str(x['id']):x['weight'] for x in d['entries']},'rarity_draw_weights':d['rarity_draw_weights']})
   self.open_web('pack',dict(pack_id=key,name=r.get('name',''),era=r.get('era',self.ws.manifest.get('defaultEra',0)),draft_only=sf.exclusive_pack(r),entries=entries,rarity_draw_weights=r.get('rarity_draw_weights',dict(DEFAULT_WEIGHTS)),legacy=bool(r and 'rarity_draw_weights' not in r)),save,previous=w)
  buttons(f,[('Continue to Booster Studio',lambda:guarded(w,start)),('Cancel',w.destroy)])
 def deck(self,raw=None,import_=False):
  key=raw['id'] if raw else self.ws.new_id('Decks');sections=self.ws.read_deck(key) if raw else {'main':[],'extra':[],'side':[]};initial=raw['name'] if raw else ''
  if import_:
   p=fd.askopenfilename(parent=self,filetypes=[('YDK Deck','*.ydk')]);
   if not p:return
   tmp='__import';self.ws.decks[tmp]=Path(p);sections=self.ws.read_deck(tmp);del self.ws.decks[tmp];initial=Path(p).stem
  def save(d):
   self.ws.save_deck(key,d['name'],d['sections']);sf.set_deck_profile(self.ws,key,d.get('ai_profile','native'))
  self.open_web('deck',dict(name=initial,sections=sections,ai_profile=sf.deck_profile(self.ws,key)),save)
 def character(self,raw=None):
  r=copy.deepcopy(raw or {});key=r.get('key') or self.ws.new_id('Characters');w,f=self.edit_window('Character / Duelist','850x730');name=field(f,'Name',r.get('name',''));era=field(f,'Era',r.get('era',self.ws.manifest.get('defaultEra',0)));playable=check(f,'Playable character',r.get('playable',True));opponent=check(f,'Available as opponent',bool(r.get('opponent')));image=self.image_field(f,'characters',key,'assets/'+r['sprite'] if r.get('sprite') else '')
  notebook=ttk.Notebook(f);notebook.pack(fill='both',expand=True);start=ttk.Frame(notebook,padding=8);enemy=ttk.Frame(notebook,padding=8);unlock=ttk.Frame(notebook,padding=8);variants=ttk.Frame(notebook,padding=8);artwork=ttk.Frame(notebook,padding=8)
  for pane,label in [(start,'Starter gear'),(enemy,'Opponent decks'),(unlock,'Unlock'),(variants,'Variants'),(artwork,'Banner')]:notebook.add(pane,text=label)
  ttk.Label(artwork,text='Character selection / encounter background').pack(anchor='w');banner=self.image_field(artwork,'character-backgrounds',key,'assets/'+r['background'] if r.get('background') and r['background']!='character-select-background.png' else '')
  names={c['name']:i for i,c in self.ws.cards.items()};pack=Reference(start,'Character Booster',self.refs('packs'),r.get('pack',''));sig,_=self.card_group(start,'Signature Cards',[names[x] for x in r.get('cards',[]) if x in names]);relic=Reference(start,'Starting relic',self.refs('relics'),r.get('starting_relic','random'));packs=[Reference(start,f'Starter pack {i+1}',self.refs('packs'),(r.get('starting_packs',[])+['']*4)[i]) for i in range(4)]
  boss_allowed=check(enemy,'Eligible as boss opponent',r.get('boss_allowed',True));oldopp=r.get('opponent') or {};olddecks=oldopp.get('decks',[]);decks=[list(g) for g in oldopp.get('deck_alternatives',[[d] for d in olddecks]+[[] for _ in range(3-len(olddecks))])]
  ttk.Label(enemy,text='Add one or more decks per tier. The game selects one complete deck per encounter.',wraplength=650).pack(anchor='w',pady=4)
  refs=self.refs('decks');deck_names={k:name for k,name,_ in refs}
  for i in range(3):
   frame=ttk.LabelFrame(enemy,text=f'Tier {i+1}',padding=5);frame.pack(fill='both',expand=True,pady=3)
   lst=tk.Listbox(frame,height=3,selectmode='extended',exportselection=False);lst.pack(side='left',fill='both',expand=True)
   scroll=ttk.Scrollbar(frame,orient='vertical',command=lst.yview);scroll.pack(side='left',fill='y');lst.config(yscrollcommand=scroll.set)
   controls=ttk.Frame(frame);controls.pack(side='right',padx=5)
   def refresh(i=i,lst=lst):
    lst.delete(0,'end');[lst.insert('end',deck_names.get(d,d)) for d in decks[i]]
   def add(i=i,refresh=refresh):
    for d in pick(enemy,f'Add Tier {i+1} decks',[(k,n,t) for k,n,t in refs if k not in decks[i]],multiple=True):decks[i].append(d)
    refresh()
   def remove(i=i,lst=lst,refresh=refresh):
    for j in reversed(lst.curselection()):decks[i].pop(j)
    refresh()
   ttk.Button(controls,text='Add decks…',command=add).pack(fill='x',pady=2);ttk.Button(controls,text='Remove selected',command=remove).pack(fill='x',pady=2);refresh()
  old=r.get('unlock',{});metrics=dict(METRICS);metrics.update({f'won_as:{k}':f'Run won with {v["name"]}' for k,v in self.ws.characters.items() if k.isdigit() and v.get('playable',True)});metric=field(unlock,'Condition',metrics.get(old.get('metric',''),'Available immediately'),list(metrics.values()));target=field(unlock,'Count / threshold',old.get('target',1));text=field(unlock,'Display text',old.get('description',''));ttk.Label(unlock,text='Native stat conditions and wins with base characters. AND/OR and wins with mod characters are not yet supported.',wraplength=650).pack(anchor='w',pady=8)
  loadouts=list(r.get('loadouts',[]));lb=tk.Listbox(variants,height=5);lb.pack(fill='both',expand=True)
  def refresh():lb.delete(0,'end');[lb.insert('end',x.get('name','Variant')+'  ·  LVL '+str(x.get('unlock_level',2))) for x in loadouts]
  def variant(edit=False):
   ix=lb.curselection()[0] if edit and lb.curselection() else None
   if ix is None and len(loadouts)>=2:raise ValueError('Native 0.2.55 supports up to two additional loadouts.')
   a=copy.deepcopy(loadouts[ix]) if ix is not None else {};v,body=self.edit_window('Starter gear variant','760x560');vn=field(body,'Name',a.get('name',''));lvl=field(body,'Challenge Level',a.get('unlock_level',2),[str(i) for i in range(7)]);cs,_=self.card_group(body,'Signature Cards',[names[x] for x in a.get('cards',[]) if x in names]);rr=Reference(body,'Starting relic',self.refs('relics'),a.get('starting_relic',relic.get()));pp=[Reference(body,f'Starter pack {i+1}',self.refs('packs'),(a.get('starting_packs',[])+[x.get() for x in packs])[i]) for i in range(4)]
   def savev():
    if not vn.get().strip() or not all(x.get() in self.ws.packs for x in pp):raise ValueError('Name and four valid boosters required.')
    row={'name':vn.get(),'unlock_level':int(lvl.get()),'cards':[self.ws.cards[i]['name'] for i in cs],'starting_relic':rr.get(),'starting_packs':[x.get() for x in pp]}
    if ix is None:loadouts.append(row)
    else:loadouts[ix]=row
    v.destroy();refresh();w.grab_set()
   buttons(body,[('Save',lambda:guarded(v,savev)),('Cancel',v.destroy)]);w.wait_window(v);w.grab_set()
  buttons(variants,[('+ Variant',lambda:guarded(w,variant)),('Edit',lambda:guarded(w,lambda:variant(True))),('Remove',lambda:(loadouts.pop(lb.curselection()[0]),refresh()) if lb.curselection() else None)]);refresh()
  def save():
   if not name.get().strip() or int(era.get())<0 or not (playable.get() or opponent.get()):raise ValueError('Name, era and at least one role required.')
   if pack.get() not in self.ws.packs:raise ValueError('Select a character booster.')
   ps=[p.get() or pack.get() for p in packs]
   if opponent.get() and (not all(decks) or any(d not in self.ws.decks for group in decks for d in group)):raise ValueError('Select at least one valid opponent deck for each tier.')
   imagepath=image()
   if not imagepath:raise ValueError('Choose a character portrait.')
   row={**r,'key':key,'name':name.get().strip(),'era':int(era.get()),'sprite':imagepath.removeprefix('assets/'),'playable':playable.get(),'boss_allowed':boss_allowed.get(),'pack':pack.get(),'cards':[self.ws.cards[i]['name'] for i in sig],'starting_packs':ps,'starting_relic':relic.get(),'loadouts':loadouts}
   bannerpath=banner()
   if bannerpath:row['background']=bannerpath.removeprefix('assets/')
   row.pop('opponent',None);row.pop('unlock',None)
   if opponent.get():row['opponent']={'decks':[group[0] for group in decks],'deck_alternatives':decks}
   met=next(k for k,v in metrics.items() if v==metric.get())
   if met:
    if int(target.get())<1:raise ValueError('A positive unlock threshold is required.')
    row['unlock']={'metric':met,'target':1 if met.startswith('won_as:') else int(target.get()),'description':text.get() or f'{metric.get()}: {target.get()}'}
   self.ws.write('Characters',row);w.destroy();self.navigate('Characters')
  buttons(f,[('Save',lambda:guarded(w,save)),('Cancel',w.destroy)])
 def relic(self,raw=None):
  if self.relic_catalog is None:
   spec=importlib.util.spec_from_file_location('game_relic_blocks',self.ws.game/'mod_relic_blocks.py');self.relic_catalog=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.relic_catalog)
  mod=self.relic_catalog;r=copy.deepcopy(raw or {});key=r.get('key') or self.ws.new_id('Relics');w,f=self.edit_window('Relic Generator','900x790');name=field(f,'Name',r.get('name',''));price=field(f,'Price (coins)',r.get('price',80));era=field(f,'Era',r.get('era',self.ws.manifest.get('defaultEra',0)));art=Reference(f,'Artwork card',[(c['name'],c['name'],c.get('type','')) for c in self.ws.cards.values()],r.get('art','Pot of Greed'));custom_art=self.image_field(f,'relics',key,'assets/relics/'+r['art'] if str(r.get('art','')).endswith('.png') else '');effects=copy.deepcopy(r.get('blocks',[]));ttk.Label(f,text='Effects (trigger + conditions + actions)',style='Sub.TLabel').pack(anchor='w',pady=8);lb=tk.Listbox(f,height=7);lb.pack(fill='both',expand=True);preview=ttk.Label(f,wraplength=750);preview.pack(fill='x',pady=8)
  themes=copy.deepcopy(sf.relic_themes(self.ws,key));theme_dirty=[False]
  def edit_themes():
   v=modal(w,'Relic shop themes','680x520');body=ttk.Frame(v,padding=12);body.pack(fill='both',expand=True);ttk.Label(body,text='Each group matches ANY of its labels. Set groups count archetype membership; broad/common/narrow affect weighting. These are not hard offer requirements.',wraplength=620).pack(anchor='w');lb2=tk.Listbox(body);lb2.pack(fill='both',expand=True);working=copy.deepcopy(themes)
   def refresh_themes():
    lb2.delete(0,'end');[lb2.insert('end',x['kind']+': '+', '.join(x['categories'])) for x in working]
   def add_theme():
    tags={t for c in self.ws.cards.values() for t in sf.automatic_labels(self.ws,c)}|set(sf.weight_data(self.ws).get('card_categories',{}));selected=pick(v,'Choose theme labels',[(t,sf.label_name(self.ws,t),t) for t in sorted(tags) if not t.startswith('relic:')],multiple=True);v.grab_set()
    if not selected:return
    kind=pick(v,'Weighting kind',[(k,k,k) for k in (['set'] if all(t.startswith('set:') for t in selected) else ['broad','common','narrow','set'])]);v.grab_set()
    if kind:working.append({'kind':kind,'categories':selected});refresh_themes()
   def custom_theme():
    tag=sd.askstring('Custom theme label','Existing or new custom label',parent=v)
    if tag:working.append({'kind':'narrow','categories':sf.clean_tags([tag])});refresh_themes()
   def remove_theme():
    if lb2.curselection():working.pop(lb2.curselection()[0]);refresh_themes()
   def save_themes():themes[:]=working;theme_dirty[0]=True;v.destroy()
   buttons(body,[('Add group…',lambda:guarded(v,add_theme)),('Add custom label…',lambda:guarded(v,custom_theme)),('Remove group',remove_theme),('Apply',save_themes),('Cancel',v.destroy)]);refresh_themes();w.wait_window(v);w.grab_set()
  ttk.Button(f,text='Edit shop weighting labels / themes…',command=lambda:guarded(w,edit_themes)).pack(anchor='w',pady=4)
  condition=r.get('offer_requirement',{});archetypes=[('', 'Any deck','No offer restriction')]+[(str(k),v,f'0x{k:04x}') for k,v in self.ws.set_names.items()]
  offer=Reference(f,'Offer requires archetype',archetypes,str(condition.get('setcode','')));minimum=field(f,'Minimum cards in deck',condition.get('minimum',3));ttk.Label(f,text='Applies to shop and eligible random relic choices; not forced starter relics.',wraplength=730).pack(anchor='w')
  def refresh():
   lb.delete(0,'end')
   for x in effects:
    try:t=mod.text([x])
    except Exception:t='Incomplete effect'
    lb.insert('end',t)
   preview.configure(text=' '.join(mod.text([x]) for x in effects) if effects else 'No effects yet')
  def block(parent,kind,current=None):
   cat=mod.CATALOGUE[kind];k=pick(parent,{'when':'Trigger','if':'Condition','do':'Action'}[kind],[(k,v['text'],k) for k,v in cat.items()]);
   if k is None:return None
   fields=cat[k]['params'];b={'k':k}
   if not fields:return b
   child=modal(parent,'Effect parameters','620x370');body=ttk.Frame(child,padding=14);body.pack(fill='both',expand=True);ttk.Label(body,text=cat[k]['text'],wraplength=540).pack(anchor='w',pady=6);vs={};out=[]
   for p,t in fields.items():
    if isinstance(t,tuple):vs[p]=(field(body,f'{p} ({t[1]}–{t[2]})',(current or {}).get(p,t[1])),t)
    else:
     choices={'side':['you','opponent'],'whose':['you','opponent','each'],'monster':['any',*mod.RACE_CONST,*mod.ATTRIBUTES]}.get(t)
     vs[p]=(field(body,p,(current or {}).get(p,choices[0] if choices else ''),choices),t)
   def saveb():
    for p,(v,t) in vs.items():
     value=int(v.get()) if isinstance(t,tuple) else v.get()
     if isinstance(t,tuple) and not t[1]<=value<=t[2]:raise ValueError('Parameter outside allowed range.')
     b[p]=value
    out.append(b);child.destroy()
   buttons(body,[('Apply',lambda:guarded(child,saveb)),('Cancel',child.destroy)]);parent.wait_window(child);parent.grab_set();return out[0] if out else None
  def effect(edit=False):
   ix=lb.curselection()[0] if edit and lb.curselection() else None;x=copy.deepcopy(effects[ix]) if ix is not None else {'when':{'k':'duel_start'},'if':[],'do':[]};v,body=self.edit_window('Compose effect','780x570');trigger=tk.StringVar();ttk.Label(body,textvariable=trigger).pack(anchor='w',pady=6)
   def update():trigger.set('Trigger: '+mod.CATALOGUE['when'][x['when']['k']]['text']);
   def setwhen():
    b=block(v,'when',x['when']);
    if b:x['when']=b;update()
    v.grab_set()
   ttk.Button(body,text='Choose trigger',command=setwhen).pack(anchor='w');lists={}
   for kind,title in [('if','Conditions (AND)'),('do','Actions')]:
    ttk.Label(body,text=title,style='Sub.TLabel').pack(anchor='w',pady=(10,3));box=tk.Listbox(body,height=4);box.pack(fill='both',expand=True);lists[kind]=box
    def fill(k=kind):
     bx=lists[k];bx.delete(0,'end');[bx.insert('end',mod.CATALOGUE[k][b['k']]['text']+' '+str({p:z for p,z in b.items() if p!='k'})) for b in x[k]]
    def add(k=kind,fill=fill):
     b=block(v,k);
     if b:x[k].append(b);fill()
     v.grab_set()
    def remove(k=kind,fill=fill):
     bx=lists[k]
     if bx.curselection():x[k].pop(bx.curselection()[0]);fill()
    buttons(body,[('+ Add',add),('Remove',remove)]);fill()
   def savee():
    mod.check([x]);
    if not x['do']:raise ValueError('At least one action is required.')
    if ix is None:effects.append(x)
    else:effects[ix]=x
    v.destroy();refresh();w.grab_set()
   update();buttons(body,[('Apply effect',lambda:guarded(v,savee)),('Cancel',v.destroy)]);w.wait_window(v);w.grab_set()
  buttons(f,[('+ Effect',lambda:guarded(w,effect)),('Edit',lambda:guarded(w,lambda:effect(True))),('Remove',lambda:(effects.pop(lb.curselection()[0]),refresh()) if lb.curselection() else None)]);refresh()
  def save():
   if not effects or not name.get().strip() or int(price.get())<0:raise ValueError('Name, price and effects required.')
   mod.check(effects);artpath=custom_art();row={**r,'key':key,'name':name.get().strip(),'price':int(price.get()),'era':int(era.get()),'art':Path(artpath).name if artpath else art.get(),'blocks':effects,'description':mod.text(effects)};row.pop('offer_requirement',None)
   if offer.get():
    count=int(minimum.get());code=int(offer.get())
    if not 1<=count<=75:raise ValueError('Minimum cards must be between 1 and 75')
    row['offer_requirement']={'setcode':code,'minimum':count}
   self.ws.write('Relics',row)
   if theme_dirty[0]:sf.set_relic_themes(self.ws,key,themes)
   w.destroy();self.navigate('Relics')
  buttons(f,[('Save',lambda:guarded(w,save)),('Cancel',w.destroy)])
 def ai_page(self):
  ttk.Label(self.main,text='AI profiles adjust the priority of already eligible monster, spell and trap activations. The native AI still makes legal moves. Assign a profile in Deck Studio.',wraplength=850).pack(anchor='w',pady=6)
  rows=sf.profiles(self.ws);tree=scroll_tree(self.main,[('name','Profile',270),('monster','Monster',110),('spell','Spell',110),('trap','Trap',110)])
  for k,r in rows.items():tree.insert('','end',iid=k,values=(r['name'],r['monster'],r['spell'],r['trap']))
  def edit(key=None,raw=None):
   self.require_idle();key=key or self.ws.new_id('AI');r=raw or rows.get(key,sf.AI_DEFAULT);v,body=self.edit_window('AI profile','620x410');name=field(body,'Profile name',r['name']);controls={k:field(body,k.title()+' activation weight',r[k]) for k in sf.AI_KEYS};ttk.Label(body,text='1.0 = native score. Range 0.25–4.0. Only ranked activation decisions are changed; not a new AI engine.',wraplength=520).pack(anchor='w',pady=8)
   def save():sf.set_profile(self.ws,key,dict(name=name.get(),**{k:x.get() for k,x in controls.items()}));v.destroy();self.navigate('AI Profiles')
   buttons(body,[('Save',lambda:guarded(v,save)),('Cancel',v.destroy)])
  def selected():return tree.selection()[0] if tree.selection() else None
  def edit_selected():
   k=selected()
   if k is None:return
   if k not in sf.weight_data(self.ws).get('studio_ai_profiles',{}):edit(raw=rows[k])
   else:edit(k)
  def import_profile():
   p=fd.askopenfilename(parent=self,filetypes=[('AI profile JSON','*.json')]);
   if p:edit(raw=sf.ai_profile(n.read(Path(p))))
  def export_profile():
   k=selected()
   if not k:return
   p=fd.asksaveasfilename(parent=self,defaultextension='.json',filetypes=[('AI profile JSON','*.json')]);
   if p:n.save(Path(p),rows[k])
  buttons(self.main,[('New profile',lambda:self.guard(edit)),('Edit / duplicate',lambda:self.guard(edit_selected)),('Import profile JSON',lambda:self.guard(import_profile)),('Export profile JSON',lambda:self.guard(export_profile))]);tree.bind('<Double-1>',lambda _:self.guard(edit_selected))
 def validation(self):
  errors=self.ws.validate();ttk.Label(self.main,text='No reference errors detected.' if not errors else f'{len(errors)} issues found',style='Sub.TLabel').pack(anchor='w');box=tk.Text(self.main,wrap='word',font=('Segoe UI',11));box.pack(fill='both',expand=True);box.insert('end','\n'.join(errors) or 'Project can be exported.\n');report=n.read(self.ws.project/'reports/card-import.json',None)
  if report:box.insert('end','\nLast card import\n'+'\n'.join(f'{k}: {len(v)}' for k,v in report.items())+'\n');[box.insert('end',f'\n{k}: {x}') for k in ('unresolved','unsupported','image_errors','translation_errors','translation_missing','script_imports') for x in report.get(k,[])]
  image_report=n.read(self.ws.project/'reports/image-repair.json',None)
  if image_report:
   box.insert('end','\nLast image repair\n'+'\n'.join(f'{k}: {len(v)}' for k,v in image_report.items())+'\n')
   for x in image_report.get('image_errors',[]):box.insert('end',f'\n{x}')
  box.configure(state='disabled');buttons(self.main,[('Recheck',lambda:self.navigate('Validation')),('Export',lambda:self.guard(self.export)),('Resolve / retry imports',lambda:self.guard(self.resolve_import))])
 def resolve_import(self):
  self.require_idle();p=self.ws.project;report=n.read(p/'reports/card-import.json',{});rows=report.get('unresolved',[]);catalog=n.local_catalog(self.ws.game);w=modal(self,'Resolve card import','940x620');f=ttk.Frame(w,padding=14);f.pack(fill='both',expand=True);ttk.Label(f,text='Unresolved card names — choose the correct database entry',style='Sub.TLabel').pack(anchor='w');tree=scroll_tree(f,[('name','Input name',420),('state','Status',230)]);mapping=n.read(p/'editor/card-name-mappings.json',{});q=field(f,'Search')
  def populate(*_):
   tree.delete(*tree.get_children())
   for i,r in enumerate(rows):
    entry=r['entry'];key=n.normalized_name(entry)
    if q.get().casefold() in entry.casefold():tree.insert('','end',iid=str(i),values=(entry,catalog.get(mapping.get(key),{}).get('name','Needs review')))
  def assign(all_cards=False):
   if not tree.selection():return
   r=rows[int(tree.selection()[0])];ids=r.get('candidates') or r.get('suggestions') or [];options=catalog.keys() if all_cards or not ids else ids
   k=pick(w,'Choose correct card',[(i,catalog[i]['name'],str(i)) for i in options if i in catalog])
   if k is not None:mapping[n.normalized_name(r['entry'])]=k;n.save(p/'editor/card-name-mappings.json',mapping);populate()
  def retry():
   from bulk_decks import retry_replacements,retry_card_entries,GX_NAMES
   replacements=retry_replacements(report);replace_gx=False
   if replacements:
    message='The following failed card IDs have alternative local implementations. Their effects may differ. Import the replacement IDs instead? Original YDK files will not be modified. Confirm the replacements again when bulk-importing decks.\n\n'+'\n'.join(f'{GX_NAMES[i]}: {i} -> {j}' for i,j in replacements.items())
    answer=mb.askyesnocancel('Optional GX card replacements',message,parent=w)
    if answer is None:return
    replace_gx=answer
   entries=retry_card_entries(report,replace_gx)
   if not entries:raise ValueError('No failed entries to retry.')
   path=p/'reports/retry-cards.txt';path.parent.mkdir(exist_ok=True);path.write_text('\n'.join(dict.fromkeys(entries)),encoding='utf8');w.destroy();self.start_import(path)
  q.trace_add('write',populate);populate();tree.bind('<Double-1>',lambda _:assign());buttons(f,[('Choose suggested card',lambda:assign()),('Search full database',lambda:assign(True)),('Retry failed entries',lambda:guarded(w,retry)),('Close',w.destroy)])
 def export(self):
  self.require_idle()
  if not self.ws.project:raise ValueError('No project open.')
  target=self.ws.game/'mods'/f'{self.ws.manifest["id"]}.ygomod'
  if target.exists() and not mb.askyesno('Update mod','Replace the installed mod archive?',parent=self):return
  p=self.ws.export();self.status.set('Exported: '+p.name);mb.showinfo('Mod exported',f'{self.ws.manifest["name"]} was installed in the mods folder.\n{p.name}\nRestart the game to load the mod.',parent=self)
if __name__=='__main__':Editor().mainloop()

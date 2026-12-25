"""Extended integration smoke tests against the installed 0.2.55 source."""
import tempfile, json, shutil, urllib.request, re, subprocess
from pathlib import Path
import native as n
import launcher as l
from workspace import Workspace
from webedit import Session

def main():
 game=n.ROOT; w=Workspace(game); p=w.new('v040 smoke test',1)
 try:
  catalog=n.local_catalog(game);r=n.Resolver(game,p,w.cards,catalog)
  assert r.resolve('Cyber Dragon')==[70095154]
  assert r.resolve('Harpie\'s Brother') and r.resolve('Ally of Justice - Catastor')
  assert len(r.resolve('Black Luster Soldier'))==2
  assert r.resolve('7') and r.resolve('7')!=[7]
  f=p/'test-list.txt';f.write_text('Cyber Dragon\nStardust Dragon\nNumber 39: Utopia\n',encoding='utf8')
  result=n.import_cards(game,p,f,images=False,translations=False);f.unlink();assert not result['unsupported'],result;assert not result['unresolved'],result
  w.refresh();assert w.cards[44508094]['data']['type']&0x2000;assert any(c['data']['type']&0x800000 for c in w.cards.values());assert w.cards[70095154]['data']['setcodes']
  bundle=l.Bundle(json.loads(l.patch_campaign_bundle(l.web_file('campaign-files.json',game/'android/web').read_text(encoding='utf8'))))
  for name in ('campaign.py','campaign_expansion.py','mod_hooks.py','deck_files.py'):compile(bundle[name],name,'exec')
  print('PASS: historical names, ambiguous identities, numeric card name, Synchro/Xyz import, setcodes, campaign patch compilation')
  s=Session(w,'deck',{'name':'Test','sections':{'main':[],'extra':[],'side':[]}})
  try:
   data=json.load(urllib.request.urlopen(s.url+'data',timeout=5));assert len(data['cards'])>=2143
   normal=next(i for i,c in s.cards.items() if not c['extra']);s.validate({'name':'Deck','sections':{'main':[normal],'extra':[44508094],'side':[]}})
   try:s.validate({'name':'Invalid','sections':{'main':[44508094],'extra':[],'side':[]}});raise AssertionError('invalid deck accepted')
   except ValueError:pass
   image=next(i for i,c in s.cards.items() if c['art']);assert urllib.request.urlopen(s.url+'art/'+str(image),timeout=5).read().startswith(b'\xff\xd8')
   print('PASS: local browser editor catalog, card thumbnail endpoint, deck validation')
  finally:s.stop()
  if shutil.which('node'):
   script=re.search(r'<script>(.*?)</script>',Path(__file__).with_name('webedit.html').read_text(),re.S)[1]
   with tempfile.TemporaryDirectory() as td:
    js=Path(td)/'ui.js';js.write_text(script);subprocess.run(['node','--check',str(js)],check=True)
   print('PASS: browser editor JavaScript syntax')
 finally:shutil.rmtree(p,ignore_errors=True)
if __name__=='__main__':main()

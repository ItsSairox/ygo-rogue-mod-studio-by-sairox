"""In-game wiki (studio_wiki.py, studio-wiki.js). Runs after studio_collection_patch on the same files."""
from pathlib import Path
HERE=Path(__file__).parent
STATIC={'studio-wiki.js':'text/javascript'}
FILES=()

def bundle(files,r):
    files['studio_wiki.py']=(HERE/'studio_wiki.py').read_text(encoding='utf8')
    s=files['mobile_backend.py']
    s=r(s," if action=='draft-duel-setup':",
        " if action in ('studio-wiki','studio-wiki-card'):\n"
        "  import studio_wiki\n"
        "  if action=='studio-wiki':return partial(studio_wiki.index(storage.profile()))\n"
        "  value=value if isinstance(value,dict) else {'id':value}\n"
        "  return partial(studio_wiki.card(value['id'],storage.profile(),value.get('packs')))\n"
        " if action=='draft-duel-setup':")
    files['mobile_backend.py']=s
    return files

def transform(name,s,r):
    if name=='mod-loader.js':
        # The wiki reads the active mods' own files: who added what, hidden entries, wiki/ pages and their media.
        return s+"\nexport const studioWikiMods=()=>state.active?state.mods.map(m=>({id:m.id,manifest:m.manifest,files:m.files})):[];\n"
    if name=='mobile.js':
        s="import {studioWikiInit,studioWikiRender,studioWikiOpen,studioWikiCardButton} from './studio-wiki.js';\n"+s
        s=r(s,' window.shadowTest={cloudSyncAsk,command,state:()=>state,',
            "studioWikiInit({command,image,card:id=>card(id),content:()=>content,dialog:(t,b)=>dialog(t,b),inspect:id=>inspect(id),inspectPack:id=>inspectPack(id),shell,screen:()=>screen});\n"
            " window.shadowTest={cloudSyncAsk,command,state:()=>state,")
        # Main menu: a Wiki card after Collection (Royal Magical Library).
        s=r(s,"['Collection',75500286,'spell','Every card, booster and relic.','collection'],",
            "['Collection',75500286,'spell','Every card, booster and relic.','collection'],['Wiki',70791313,'spell','Duelists, boosters, relics and the booster finder.','studio-wiki'],")
        s=r(s,"'assets/menu/'+m[1]+'.jpg'+(m[4]==='online'","(m[4]==='studio-wiki'?'assets/cards/':'assets/menu/')+m[1]+'.jpg'+(m[4]==='online'")
        s=r(s,"'mod-page':renderModPage})[screen]()","'mod-page':renderModPage,'studio-wiki':()=>void studioWikiRender()})[screen]()")
        s=r(s,"async function action(a,el={dataset:{}},silent=false){\n",
            "async function action(a,el={dataset:{}},silent=false){\n if(a==='studio-wiki'){studioWikiOpen();go('studio-wiki');return}\n")
        # Card inspection outside duels: "Where to get it" opens the booster finder for the card.
        s=r(s,"${screen!=='duel'?studioViewerButton(id,finish):''}","${screen!=='duel'?studioViewerButton(id,finish)+studioWikiCardButton(id):''}")
        return s
    if name=='mobile.css':return s+'\n'+(HERE/'studio-wiki.css').read_text(encoding='utf8')
    return s

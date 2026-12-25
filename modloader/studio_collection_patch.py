"""Foil collection, 3D viewer and Free Duel foils. Runs after studio_foil_patch on the same files."""
from pathlib import Path
HERE=Path(__file__).parent
STATIC={'studio-collection.js':'text/javascript'}
# Game files patched here besides the ones launcher.py already lists.
FILES=('cpu-deck-editor.js','choice-relics-ui.js')

def bundle(files,r):
    files['studio_collection.py']=(HERE/'studio_collection.py').read_text(encoding='utf8')
    # Every run save (solo slots, tag slots) records the run's foils in the collection.
    s=files['storage.py']
    s=r(s,"    body = _envelope(encoded(value))\n    temporary = path.with_name(",
        "    if path.parent==ROOT and path.name!='studio-foil-collection.json' and isinstance(value,dict) and ('pool_foils' in value or path.name.startswith('tag-')):\n"
        "        try:\n            import studio_collection;studio_collection.record(value)\n        except Exception as e:print('Foil collection not updated:',e)\n"
        "    body = _envelope(encoded(value))\n    temporary = path.with_name(")
    files['storage.py']=s
    s=files['mobile_backend.py']
    s=r(s," if action=='draft-duel-setup':",
        " if action in ('studio-foil-collection','studio-foil-pref'):\n"
        "  import studio_collection\n"
        "  return partial(studio_collection.view() if action=='studio-foil-collection' else studio_collection.set_preference(value),persist=True)\n"
        " if action=='draft-duel-setup':")
    files['mobile_backend.py']=s
    return files

def transform(name,s,r):
    if name=='mod-merge.js':
        # "wiki_hidden": true on a card (cards/cards.json) or a whole mod (mod.json) marks it on the content card,
        # so the Collection can hide it until it is owned.
        return r(s,'const fresh = added\n    .map((entry) => entry.card)','const fresh = added\n    .map((entry) => entry.mod?.manifest?.wiki_hidden===true?{...entry.card,wiki_hidden:true}:entry.card)')
    if name=='mobile.js':
        s="import {studioCollectionInit,studioCollectionRefresh,studioFoilFilterMarkup,setStudioFoilFilter,studioFilterRows,studioTileAttr,studioTileFoil,studioViewerButton,studioSandboxFoils,studioPreviewCard,studioVisibleCards,studioCountedCards,studioShowPack,studioShownEntries,studioShowCard} from './studio-collection.js';\n"+s
        s=r(s,'window.shadowTest={cloudSyncAsk,command,state:()=>state,',
            "studioCollectionInit({command,image,cards:()=>content.cards,registered:id=>registeredCard(id),cardName:id=>card(id)?.name,sleeve:()=>{try{return chosenSleeveImage(content,state.settings,state.profile)}catch{return ''}}});\n"
            "document.addEventListener('change',e=>{if(!e.target.matches('[data-studio-foil-filter]'))return;setStudioFoilFilter(e.target.value);collectionPage=0;renderCollection()});\n"
            " window.shadowTest={cloudSyncAsk,command,state:()=>state,")
        # Collection > Cards: foil filter, progress, and each card shows its best unlocked foil.
        # Hidden cards and artworks ("wiki_hidden"): not in the Collection until owned, and never in its progress.
        s=r(s,'const collectionCards=()=>{','const studioAllCollectionCards=()=>{')
        s=r(s,'return collectionCache.list};','return collectionCache.list};const collectionCards=()=>studioVisibleCards(studioAllCollectionCards(),registeredCard);')
        s=r(s,'${collectionCards().filter(cardInfo=>registeredCard(cardInfo.id)).length} / ${collectionCards().length} registered','${studioCountedCards(studioAllCollectionCards()).filter(c=>registeredCard(c.id)).length} / ${studioCountedCards(studioAllCollectionCards()).length} registered')
        s=r(s,"...content.packs.map((pack) =>","...content.packs.filter(studioShowPack).map((pack) =>")
        # Pack and category card lists (shop and Collection).
        s=r(s,"const entries=(Array.isArray(ids)?ids:[]).filter(id=>card(id)).map(id=>({id}));","const entries=(Array.isArray(ids)?ids:[]).filter(id=>card(id)&&studioShowCard(id)).map(id=>({id}));")
        s=r(s,"const entries=await command('pack-inspect',pid);","const entries=studioShownEntries(await command('pack-inspect',pid));")
        s=r(s,'function renderCollection(){',"function renderCollection(){if(collectionKind==='cards')studioCollectionRefresh(()=>{if(screen==='collection'&&collectionKind==='cards'&&!modal.open)renderCollection()});")
        s=r(s,"if(collectionKind==='cards'&&collectionRegistration!=='All cards')","if(collectionKind==='cards')rows=studioFilterRows(rows);if(collectionKind==='cards'&&collectionRegistration!=='All cards')")
        s=r(s,'<label>Registration<select data-collection-filter="registration">','${studioFoilFilterMarkup()}<label>Registration<select data-collection-filter="registration">')
        s=r(s,'`data-inspect="${row.id}"`:`data-do="collection-item"','`data-inspect="${row.id}"${studioTileAttr(row.id)}`:`data-do="collection-item"')
        # Game 0.2.65 puts its own shiny foil right after the tile's picture; the Studio's foil and badge follow it.
        s=r(s,'${collectionKind===\'cards\'?shinyFoil(row.id):\'\'}`}<span>${esc(row.name)}</span>','${collectionKind===\'cards\'?shinyFoil(row.id)+studioTileFoil(row.id):\'\'}`}<span>${esc(row.name)}</span>')
        # Card inspection outside duels: open the 3D viewer.
        s=r(s,'${liveCardDetails(Number(id))}','${screen!==\'duel\'?studioViewerButton(id,finish):\'\'}${liveCardDetails(Number(id))}')
        # Free Duels: the player's cards show their unlocked foils (Mod Maker test duels stay plain).
        s=r(s,"const relics=await command('sandbox-setup',","const studioFoilMarker=setup.modTest?null:await studioSandboxFoils();\n  const relics=await command('sandbox-setup',")
        s=r(s,"relics.passives+(setup.destiny?.passives?","relics.passives+(studioFoilMarker?studioFoilMarker(main[0],setup.decks[0].extra):'')+(setup.destiny?.passives?")
        # Duel card preview: a tiltable 3D card unless Performance Mode is on.
        s=r(s,'return `${foilPicture(`<img src="${image(cardInfo.id)}">${shinyFoil(cardInfo.id,inspectOwner())}`,finish)}<h3>','return `${studioPreviewCard(image(cardInfo.id),finish,foilPicture(`<img src="${image(cardInfo.id)}">${shinyFoil(cardInfo.id,inspectOwner())}`,finish),shinyFoil(cardInfo.id,inspectOwner()))}<h3>')
        return s
    # Free Duel / Dueling Engine deck editor and "pick any card" relics: hidden cards only once owned.
    if name=='cpu-deck-editor.js':
        return r(s,'this.cards = content.cards.filter((card) => !isRandomId(card.id));','this.cards = content.cards.filter((card) => !isRandomId(card.id) && (globalThis.studioShowCard?.(card.id) ?? true));')
    if name=='choice-relics-ui.js':
        return r(s,'card.id !== ANCIENT_TREASURE &&\n      !isRandomId(card.id) &&','card.id !== ANCIENT_TREASURE &&\n      !isRandomId(card.id) &&\n      (globalThis.studioShowCard?.(card.id) ?? true) &&')
    if name=='mobile.css':return s+'\n'+(HERE/'studio-collection.css').read_text(encoding='utf8')
    return s

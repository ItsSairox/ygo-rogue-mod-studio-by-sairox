"""Xyz Materials on the field (Andi, 2026-12-18: "die xyz karten beschwören funktioniert, allerdings hab ich keine
visuellen marker fürs material das darunter liegt und auch keinen weg das einzusehen").

- engine.js: every card query also asks the core for the card's Xyz Materials (OVERLAY_CARD; the ocgcore-wasm wrapper
  reads them as `overlayCards`, a list of card codes). The duel snapshot, and with it Tag guests, carry them along.
- mobile.js: an Xyz Monster on the field shows its materials as cards peeking out from under it (up to 3) and a badge
  with their number. Its card panel and its card window list the materials by name and picture; tapping one opens it.
- mobile.js (detach): when an effect detaches materials, the core asks for them as cards in the Xyz Monster's zone
  (ocgcore-wasm: location MZONE plus `overlay_sequence`). The game took them for field cards, so the Xyz Monster's zone
  stood for all of them and only one could be picked (Andi, 2026-12-18: "wenn ich material für einen xyz effekt abhängen
  soll kann ich nicht wählen welche karte ich ablege"). They are now listed one by one as cards, marked "Xyz Material".
- mobile.css: the look of both.
"""
FILES=('engine.js','mobile.js','mobile.css')

FLAGS='flags:Q.CODE|Q.POSITION|Q.ATTACK|Q.DEFENSE|Q.LEVEL|Q.IS_PUBLIC|Q.COUNTERS|Q.STATUS|Q.ATTRIBUTE|Q.RACE|Q.EQUIP_CARD|Q.OWNER}'

JS=r"""
// Studio: Xyz Materials on the field (studio_xyz_patch.py).
const STUDIO_XYZ_WORDS={en:{title:'Xyz Materials',one:'Xyz Material',none:'No materials attached.',open:'Tap a material to read it.',opp:'Opp '},
 de:{title:'Xyz-Material',one:'Xyz-Material',none:'Kein Material angehängt.',open:'Tippe ein Material an, um es zu lesen.',opp:'Gegn. '}};
function studioXyzWords(){try{return STUDIO_XYZ_WORDS[currentLanguage()]||STUDIO_XYZ_WORDS.en}catch{return STUDIO_XYZ_WORDS.en}}
// A card that is attached as Xyz Material (in a selection prompt): not a field card of its own.
function studioIsMaterialEntry(c){return c?.overlay_sequence!=null}
function studioMaterialBadge(c){const own=(c?.controller??c?.player)===0,w=studioXyzWords();return `<small class="card-place ${own?'':'enemy'}">${esc((own?'':w.opp)+w.one)}</small>`}
function studioXyzMaterials(c){return Array.isArray(c?.overlayCards)?c.overlayCards.map(Number).filter(x=>x>0):[]}
function studioIsXyz(c){return !!(Number(c?.type??engine?.data?.[c?.code]?.type)&0x800000)}
// Under the card, as YGOPro showed them (Andi's screenshot, 2026-12-18): the materials fanned out to both sides, each
// tilted a little, the first to the right, the second to the left, the third further right.
function studioXyzStack(c){
 const m=studioXyzMaterials(c);if(!m.length)return '';
 const shown=m.slice(0,3);
 return shown.map((code,i)=>`<span class="studio-xyz-layer" style="--studio-xyz-s:${(shown.length-i)%2?1:-1};--studio-xyz-d:${Math.ceil((shown.length-i)/2)};background-image:url(&quot;${esc(image(code))}&quot;)" aria-hidden="true"></span>`).join('');
}
function studioXyzBadge(c){
 const m=studioXyzMaterials(c);if(!m.length&&!studioIsXyz(c))return '';
 const w=studioXyzWords(),label=`${m.length} ${m.length===1?w.one:w.title}`;
 return `<span class="studio-xyz-count${m.length?'':' studio-xyz-empty'}" role="img" aria-label="${esc(label)}" title="${esc(label)}">${m.length}</span>`;
}
// The card panel and the card window: the materials of the monster in that Monster Zone.
function studioXyzSection(location,code){
 if(screen!=='duel'||!snapshot||!location)return '';
 const [p,loc,seq]=location;if(loc!==L.MZONE)return '';
 const live=snapshot.players?.[p]?.monsters?.[seq];
 if(!live||Number(live.code)!==Number(code)||!(p===0||live.position&5))return '';
 const m=studioXyzMaterials(live);if(!m.length&&!studioIsXyz(live))return '';
 const w=studioXyzWords(),name=x=>card(x)?.name||engine?.name?.(x)||'';
 return `<div class="studio-xyz-materials" data-no-i18n><h4>${esc(w.title)} (${m.length})</h4>${m.length?`<div class="studio-xyz-list">${m.map(x=>`<button class="studio-xyz-material" data-inspect="${x}" title="${esc(name(x))}"><img src="${esc(image(x))}" alt="${esc(name(x))}"><span>${esc(name(x))}</span></button>`).join('')}</div><small>${esc(w.open)}</small>`:`<p>${esc(w.none)}</p>`}</div>`;
}
"""

CSS=r"""
/* Studio: Xyz Materials on the field (studio_xyz_patch.py). */
.zone .studio-xyz-layer{position:absolute;inset:0;background:center/contain no-repeat;pointer-events:none;filter:brightness(.8) drop-shadow(0 1px 3px #000);transform:translateX(calc(var(--studio-xyz-s)*var(--studio-xyz-d)*9%)) rotate(calc(var(--studio-xyz-s)*var(--studio-xyz-d)*5deg))}
.zone.defense .studio-xyz-layer{transform:translateY(calc(var(--studio-xyz-s)*var(--studio-xyz-d)*9%)) rotate(calc(90deg + var(--studio-xyz-s)*var(--studio-xyz-d)*5deg)) scale(.85)}
.zone .studio-xyz-count{position:absolute;right:-4px;bottom:24%;z-index:6;min-width:1.5em;height:1.5em;padding:0 .25em;box-sizing:border-box;border-radius:999px;display:flex;align-items:center;justify-content:center;background:radial-gradient(circle at 35% 30%,#fff6c4,#e8b437 45%,#8a5a07);color:#1d1300;border:1px solid #fff3b0;box-shadow:0 0 6px #ffd76acc,0 1px 3px #000;font-weight:bold;font-size:clamp(10px,1.3vw,15px);line-height:1;pointer-events:none}
.zone .studio-xyz-count.studio-xyz-empty{background:#2a2f3ae6;color:#c9cfdb;border-color:#8a93a6;box-shadow:0 1px 3px #000}
.studio-xyz-materials h4{margin:4px 0 4px;color:var(--ui-accent,#ffd76a)}
.studio-xyz-materials p,.studio-xyz-materials small{margin:2px 0;opacity:.8;font-size:.85em}
.studio-xyz-list{display:flex;flex-wrap:wrap;gap:6px}
.studio-xyz-material{display:flex;flex-direction:column;align-items:center;gap:2px;width:72px;padding:3px;border-radius:5px;background:#0b1d26d9;border:1px solid #e8b43799;color:inherit;cursor:pointer}
.studio-xyz-material img{width:100%;height:auto;aspect-ratio:59/86;object-fit:contain}
.studio-xyz-material span{font-size:10px;line-height:1.15;text-align:center;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.inspection .studio-xyz-material{width:calc(33% - 4px);min-width:48px}
"""


def transform(name,s,r):
    if name=='engine.js':
        return r(s,FLAGS,FLAGS.replace('|Q.OWNER}','|Q.OWNER|Q.OVERLAY_CARD}'))
    if name=='mobile.js':
        # The field: material cards under the monster's picture, the count beside its level marks.
        s=r(s,'${live?`<img src="${hidden&&!live.watchRevealed?fieldBack(live,player,loc,seq)',
            '${live?`${mon&&known&&!hidden?studioXyzStack(live):\'\'}<img src="${hidden&&!live.watchRevealed?fieldBack(live,player,loc,seq)')
        s=r(s,"${known&&mon?levelChangeMarkup(live):''}","${known&&mon?levelChangeMarkup(live):''}${known&&mon&&!hidden?studioXyzBadge(live):''}")
        # The card panel beside the field, above the card text.
        # Game 0.2.69 builds it with cardFactsMarkup (also for revealed cards): the section goes in the preview's note only.
        s=r(s,'${cardFactsMarkup(cardInfo, declaredCardLine())}`','${cardFactsMarkup(cardInfo, studioXyzSection(previewLocation,cardInfo.id)+declaredCardLine())}`')
        # The card window (inspect).
        s=r(s,'${liveCardDetails(Number(id))}','${liveCardDetails(Number(id))}${studioXyzSection(previewLocation,id)}')
        # Detaching: the materials are picked one by one from a list, not through the Xyz Monster's zone.
        s=r(s,'function fieldEntry(entry){return [L.MZONE,L.SZONE].includes(entry.location)}',
            'function fieldEntry(entry){return [L.MZONE,L.SZONE].includes(entry.location)&&!studioIsMaterialEntry(entry)}')
        s=r(s,'const target=selectionEntries(pending).find(x=>x.c.controller===player&&x.c.location===loc&&x.c.sequence===seq);',
            'const target=selectionEntries(pending).find(x=>x.c.controller===player&&x.c.location===loc&&x.c.sequence===seq&&!studioIsMaterialEntry(x.c));')
        s=r(s,'function placeBadge(entry){const place=','function placeBadge(entry){if(studioIsMaterialEntry(entry))return studioMaterialBadge(entry);const place=')
        return s+JS
    if name=='mobile.css':
        return s+CSS
    return s

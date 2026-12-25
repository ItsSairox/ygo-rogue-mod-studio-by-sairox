"""Main menu cleanup (Andi, 2026-12-17: "das hauptmenü etwas aufräumen damits übersichtlicher wird", option A): the
four ways to play as big cards, everything else as tiles under them (studio-menu.js). Also puts the wiki button
(studio-wiki.js) on the title screen and in every page header. Runs after studio_roster_patch on the same files."""
from pathlib import Path
HERE=Path(__file__).parent
STATIC={'studio-menu.js':'text/javascript'}

TILE=("<nav class=\"studio-menu-tiles\" aria-label=\"More\">${studioTiles.map(m=>`<button class=\"studio-tile ${esc(m[2])}\" "
      "data-do=\"${esc(m[4])}\" title=\"${esc(tr(m[3]||''))}\"><img src=\"${m[4]==='gallery'?'assets/Meerkat.png':'assets/menu/'+m[1]+'.jpg'}\" "
      "alt=\"\" loading=\"lazy\"><span>${esc(tr(m[0]))}</span></button>`).join('')}</nav>")


def transform(name,s,r):
    if name=='mobile.js':
        s="import {studioMenuSplit,studioFlatMenu} from './studio-menu.js';\n"+s
        # Main and Online page: the play modes stay menu cards, the rest becomes tiles.
        s=r(s,"menuIndex=menu.findIndex(item=>item[4]===activeMenu);",
            "let studioTiles=[];if(menuPage==='main'||menuPage==='online'){const split=studioMenuSplit(menu,menuPage);menu=split.play;studioTiles=split.tiles}menuIndex=menu.findIndex(item=>item[4]===activeMenu);")
        s=r(s,'<div class="carousel">','<div class="carousel${menuPage===\'main\'||menuPage===\'online\'?\' studio-flat\':\'\'}">')
        s=r(s,"}).join('')}</div><div class=\"title-meta\">","}).join('')}</div>${studioTiles.length?`"+TILE+"`:''}<div class=\"title-meta\">")
        s=r(s,"titleMotion=mountMenuMotion(app.querySelector('.carousel'),","titleMotion=(menuPage==='main'||menuPage==='online'?studioFlatMenu:mountMenuMotion)(app.querySelector('.carousel'),")
        # The wiki button: on the title screen beside the patch notes, and in every page's header beside Settings.
        s=r(s,'</svg></button><button class="language-button" data-do="language"',
            '</svg></button>${studioWikiButton(\'studio-wiki-title-button\')}<button class="language-button" data-do="language"')
        s=r(s,"${screen==='settings'?'':btn('Settings','settings')}","${screen==='studio-wiki'?'':studioWikiButton()}${screen==='settings'?'':btn('Settings','settings')}")
        return s
    if name=='mobile.css':
        return s+'\n'+(HERE/'studio-menu.css').read_text(encoding='utf8')
    return s

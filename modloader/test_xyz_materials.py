"""Xyz Materials on the field (studio_xyz_patch.py): the patches find their places in the game, the patched files still
parse, and the field, the card panel and the card window show an Xyz Monster's materials.

  python modloader/test_xyz_materials.py [game root]     (default: the folder above modloader/, as in the game)
"""
import json, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import launcher
import studio_match
import studio_xyz_patch as xyz

# The helpers alone, with the few game names they use stubbed (no game code runs here).
CHECK = r"""
const L={MZONE:4},esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const image=id=>`assets/cards/${id}.jpg`,card=id=>({1:{name:'Gem-Knight'},2:{name:'Material <A>'},3:{name:'Material B'}})[id];
let lang='en';const currentLanguage=()=>lang;let screen='duel',engine={data:{}};
const xyz={code:1,type:0x800001,position:1,overlayCards:[2,3]},empty={code:1,type:0x800001,position:1,overlayCards:[]},plain={code:2,type:0x21,position:1};
let snapshot={players:[{monsters:[xyz,empty,plain,null,null]},{monsters:[{...xyz,position:10},null,null,null,null]}]};
//JS//
const out={stack:studioXyzStack(xyz),badge:studioXyzBadge(xyz),emptyBadge:studioXyzBadge(empty),plainBadge:studioXyzBadge(plain),
 section:studioXyzSection([0,4,0],1),emptySection:studioXyzSection([0,4,1],1),wrongCode:studioXyzSection([0,4,0],2),
 hiddenFoe:studioXyzSection([1,4,0],1),spellZone:studioXyzSection([0,8,0],1),noLocation:studioXyzSection(null,1)};
const mat={code:2,controller:0,location:4,sequence:0,position:1,overlay_sequence:1},onField={code:1,controller:0,location:4,sequence:0,position:1};
out.isMat=studioIsMaterialEntry(mat);out.isField=studioIsMaterialEntry(onField);out.matBadge=studioMaterialBadge(mat);out.foeBadge=studioMaterialBadge({...mat,controller:1});
lang='de';out.de=studioXyzSection([0,4,0],1);out.deBadge=studioMaterialBadge(mat);
console.log(JSON.stringify(out));
"""


def main():
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    web = root / 'android/web'
    misses = [m for m in launcher.patch_report(web) if m[0] in xyz.FILES]
    assert not misses, misses
    patched = {n: launcher.transform(n, launcher.web_file(n, web).read_text(encoding='utf8')) for n in xyz.FILES}
    assert 'Q.OWNER|Q.OVERLAY_CARD' in patched['engine.js']
    assert '.studio-xyz-layer' in patched['mobile.css']
    m = patched['mobile.js']
    # game 0.2.67: Prettier format and new variable names (studio_match compares without spaces and quotes)
    for part in ('[L.MZONE,L.SZONE].includes(entry.location)&&!studioIsMaterialEntry(entry)', 'x.c.sequence===seq&&!studioIsMaterialEntry(x.c)', 'if(studioIsMaterialEntry(entry))return studioMaterialBadge(entry);', 'studioXyzStack(live)', 'studioXyzBadge(live)', 'studioXyzSection(previewLocation,cardInfo.id)', 'studioXyzSection(previewLocation,id)'):
        assert studio_match.contains(m, part), part
    with tempfile.TemporaryDirectory() as td:
        for n in ('mobile.js', 'engine.js'):
            f = Path(td) / n.replace('.js', '.mjs')
            f.write_text(patched[n], encoding='utf8')
            subprocess.run(['node', '--check', str(f)], check=True)
        f = Path(td) / 'check.mjs'
        f.write_text(CHECK.replace('//JS//', xyz.JS), encoding='utf8')
        out = json.loads(subprocess.run(['node', str(f)], check=True, capture_output=True, text=True).stdout)
    assert out['stack'].count('studio-xyz-layer') == 2 and 'assets/cards/2.jpg' in out['stack'], out['stack']
    assert '>2</span>' in out['badge'] and '2 Xyz Materials' in out['badge'], out['badge']
    assert 'studio-xyz-empty' in out['emptyBadge'] and '>0</span>' in out['emptyBadge'], out['emptyBadge']
    assert out['plainBadge'] == '', out['plainBadge']
    s = out['section']
    assert 'Xyz Materials (2)' in s and 'data-inspect="2"' in s and 'data-inspect="3"' in s and 'Material &lt;A&gt;' in s, s
    assert 'No materials attached.' in out['emptySection'], out['emptySection']
    for k in ('wrongCode', 'hiddenFoe', 'spellZone', 'noLocation'):
        assert out[k] == '', (k, out[k])
    assert 'Xyz-Material (2)' in out['de'], out['de']
    # Detaching: a material in a selection prompt is not a field card, and its badge says what it is.
    assert out['isMat'] is True and out['isField'] is False, out
    assert '>Xyz Material</small>' in out['matBadge'] and 'enemy' not in out['matBadge'], out['matBadge']
    assert 'enemy' in out['foeBadge'] and 'Opp Xyz Material' in out['foeBadge'], out['foeBadge']
    assert '>Xyz-Material</small>' in out['deBadge'], out['deBadge']
    print('Xyz Materials: OK')


if __name__ == '__main__':
    main()

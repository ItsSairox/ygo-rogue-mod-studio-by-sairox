"""In-game wiki: the Mod Maker's wiki files (maker/wiki.py) and the wiki patch's anchors.
python -B modloader/test_wiki.py   (from the game root: the patch is checked against the game too)"""
from pathlib import Path
import json, sys, tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from maker import wiki  # noqa: E402

PNG = bytes.fromhex('89504e470d0a1a0a0000000d4948445200000001000000010806000000'
                    '1f15c4890000000d49444154789c63f8cfc0f00f0004850180848a8c210000000049454e44ae426082')

with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    assert wiki.listing(root) == {'pages': [], 'meta': {'cover': '', 'summary': {}}, 'media': []}
    wiki.save(root, 'overview', 'en', '# My mod\n\nHello.')
    wiki.save(root, 'overview', 'de', '# Meine Mod\n\nHallo.')
    wiki.save(root, 'cards', 'en', '# Cards\n')
    rows = wiki.listing(root)
    assert [p['slug'] for p in rows['pages']] == ['overview', 'cards'], rows
    assert rows['pages'][0]['title'] == 'My mod' and sorted(rows['pages'][0]['langs']) == ['de', 'en']
    assert (root / 'wiki/overview.de.md').read_text(encoding='utf8').startswith('# Meine Mod')
    for bad in ('../x', 'Overview', 'a/b', ''):
        try:
            wiki.save(root, bad, 'en', 'x')
            raise AssertionError('accepted page name ' + bad)
        except wiki.WikiProblem:
            pass
    rel = wiki.add_media(root, 'Cover Picture.png', PNG)
    assert rel == 'media/Cover-Picture.png' and (root / 'wiki' / rel).is_file()
    assert wiki.add_media(root, 'Cover Picture.png', PNG) == 'media/Cover-Picture-2.png'
    assert wiki.add_media(root, 'clip.webm', b'\x1aE\xdf\xa3' + b'\0' * 32) == 'media/clip.webm'
    try:
        wiki.add_media(root, 'evil.html', b'<html>')
        raise AssertionError('accepted a non-media file')
    except wiki.WikiProblem:
        pass
    try:
        wiki.media_file(root, 'media/../../mod.json')
        raise AssertionError('served a file outside wiki/media')
    except wiki.WikiProblem:
        pass
    wiki.save_meta(root, {'pages': ['cards', 'overview'], 'cover': rel, 'summary': {'en': 'A mod.', 'de': 'Eine Mod.'}})
    meta = json.loads((root / 'wiki/wiki.json').read_text(encoding='utf8'))
    assert meta == {'pages': ['cards', 'overview'], 'cover': rel, 'summary': {'en': 'A mod.', 'de': 'Eine Mod.'}}, meta
    assert [p['slug'] for p in wiki.listing(root)['pages']] == ['cards', 'overview']
    wiki.delete_media(root, rel)
    assert 'cover' not in json.loads((root / 'wiki/wiki.json').read_text(encoding='utf8'))
    wiki.delete(root, 'overview')
    assert not list((root / 'wiki').glob('overview*.md')) and [p['slug'] for p in wiki.listing(root)['pages']] == ['cards']
    wiki.save(root, 'cards', 'en', '   ')
    assert not (root / 'wiki/cards.md').exists()
print('maker wiki files: ok')

# The wiki patch on the game (anchors in mobile.js, mobile_backend.py, mod-loader.js), when run from a game root.
game = HERE.parent
import launcher  # noqa: E402
if launcher.web_file('mobile.js',game/'android/web').is_file():
    assert not launcher.patch_report(), launcher.patch_report()
    js = launcher.transform('mobile.js', launcher.web_file('mobile.js',game/'android/web').read_text(encoding='utf8'))
    for needle in ("'studio-wiki':()=>void studioWikiRender()", 'studioWikiCardButton(id)', 'studioWikiInit({',
                   "if(a==='studio-wiki-toggle'){studioWikiToggle();return}", "studioWikiButton('studio-wiki-title-button')",
                   'studioFlatMenu:mountMenuMotion', 'studioMenuSplit(menu,menuPage)'):
        assert needle in js, needle
    assert "['Wiki',70791313," not in js   # no main menu card any more: F1 and the book button
    files = launcher.Bundle(json.loads(launcher.patch_campaign_bundle(launcher.web_file('campaign-files.json',game/'android/web').read_text(encoding='utf8'))))
    assert 'studio_wiki.py' in files and "action in ('studio-wiki','studio-wiki-card')" in files['mobile_backend.py']
    print('wiki patch on the game: ok')

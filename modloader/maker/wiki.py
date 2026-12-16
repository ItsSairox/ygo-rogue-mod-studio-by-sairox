"""The Mod Maker's wiki pages: a mod's own pages in the game's wiki (studio-wiki.js).

In the mod:
  wiki/<page>.md             the page in English (its first "# " line is its title)
  wiki/<page>.<lang>.md      the same page in another language (de, fr, it, pt, es, ...)
  wiki/media/<file>          pictures (PNG, JPEG, WebP, GIF) and short videos (WebM, MP4) the pages show
  wiki/wiki.json             {"pages": [order], "cover": "media/<picture>", "summary": {"en": "...", "de": "..."}}
"""
import json
import re
import uuid

SLUG = re.compile(r'^[a-z0-9][a-z0-9-]{0,39}$')
LANG = re.compile(r'^[a-z]{2}$')
PAGE = re.compile(r'^wiki/([a-z0-9][a-z0-9-]{0,39})(?:\.([a-z]{2}))?\.md$')
MEDIA_TYPES = {b'\x89PNG': 'png', b'\xff\xd8\xff': 'jpg', b'GIF8': 'gif', b'\x1aE\xdf\xa3': 'webm'}
MEDIA_CTYPE = {'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'webp': 'image/webp', 'gif': 'image/gif',
               'webm': 'video/webm', 'mp4': 'video/mp4'}
MAX_MEDIA = 40 * 1024 * 1024
MAX_PAGE = 200 * 1024


class WikiProblem(ValueError):
    pass


def _kind(data):
    for sig, ext in MEDIA_TYPES.items():
        if data.startswith(sig):
            return ext
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'webp'
    if data[4:8] == b'ftyp':
        return 'mp4'
    return None


def _title(text, fallback):
    m = re.search(r'^#\s+(.+)$', text or '', re.M)
    return m.group(1).strip() if m else fallback


def meta(root):
    p = root / 'wiki/wiki.json'
    try:
        data = json.loads(p.read_text(encoding='utf-8-sig')) if p.is_file() else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def listing(root):
    pages = {}
    folder = root / 'wiki'
    if folder.is_dir():
        for f in sorted(folder.glob('*.md')):
            m = PAGE.match('wiki/' + f.name)
            if not m:
                continue
            page = pages.setdefault(m.group(1), dict(slug=m.group(1), langs=[], title=m.group(1)))
            lang = m.group(2) or 'en'
            page['langs'].append(lang)
            if lang == 'en' or page['title'] == page['slug']:
                page['title'] = _title(f.read_text(encoding='utf-8-sig'), page['title'])
    info = meta(root)
    order = [str(x) for x in info.get('pages') or []]
    rows = sorted(pages.values(), key=lambda p: (order.index(p['slug']) if p['slug'] in order else 999, p['slug']))
    media = []
    mf = root / 'wiki/media'
    if mf.is_dir():
        for f in sorted(mf.iterdir()):
            if f.is_file() and f.suffix.lower().lstrip('.') in MEDIA_CTYPE:
                media.append(dict(path='media/' + f.name, size=f.stat().st_size,
                                  video=f.suffix.lower() in ('.webm', '.mp4')))
    return dict(pages=rows, meta=dict(cover=info.get('cover', ''), summary=info.get('summary') or {}), media=media)


def _page_path(root, slug, lang):
    if not SLUG.match(slug or ''):
        raise WikiProblem('A page name uses lowercase letters, digits and - (for example "overview").')
    if not LANG.match(lang or ''):
        raise WikiProblem('Pick a language.')
    return root / 'wiki' / (f'{slug}.md' if lang == 'en' else f'{slug}.{lang}.md')


def read(root, slug, lang):
    p = _page_path(root, slug, lang)
    return p.read_text(encoding='utf-8-sig') if p.is_file() else ''


def _write_text(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + '.' + uuid.uuid4().hex + '.tmp')
    tmp.write_text(text, encoding='utf8')
    tmp.replace(p)


def save(root, slug, lang, text):
    text = str(text or '')
    if len(text.encode()) > MAX_PAGE:
        raise WikiProblem('This page is too long (at most 200 KB of text).')
    p = _page_path(root, slug, lang)
    if not text.strip():
        p.unlink(missing_ok=True)
    else:
        _write_text(p, text.replace('\r\n', '\n'))
    info = meta(root)
    order = [str(x) for x in info.get('pages') or []]
    if text.strip() and slug not in order:
        info['pages'] = order + [slug]
        save_meta(root, info)


def delete(root, slug):
    if not SLUG.match(slug or ''):
        raise WikiProblem('Unknown page.')
    for f in (root / 'wiki').glob(f'{slug}*.md'):
        m = PAGE.match('wiki/' + f.name)
        if m and m.group(1) == slug:
            f.unlink()
    info = meta(root)
    if slug in (info.get('pages') or []):
        info['pages'] = [x for x in info['pages'] if x != slug]
        save_meta(root, info)


def save_meta(root, value):
    out = {}
    pages = [str(x) for x in value.get('pages') or [] if SLUG.match(str(x))]
    if pages:
        out['pages'] = pages
    cover = str(value.get('cover') or '')
    if cover:
        if not re.fullmatch(r'media/[A-Za-z0-9_.-]+', cover) or not (root / 'wiki' / cover).is_file():
            raise WikiProblem('The cover must be a picture from the wiki media.')
        out['cover'] = cover
    summary = value.get('summary')
    if isinstance(summary, str):
        summary = {'en': summary}
    if isinstance(summary, dict):
        summary = {k: str(v)[:300] for k, v in summary.items() if LANG.match(str(k)) and str(v).strip()}
        if summary:
            out['summary'] = summary
    p = root / 'wiki/wiki.json'
    if out:
        _write_text(p, json.dumps(out, ensure_ascii=False, indent=1) + '\n')
    else:
        p.unlink(missing_ok=True)


def add_media(root, name, data):
    if len(data) > MAX_MEDIA:
        raise WikiProblem('This file is larger than 40 MB. Shorten the video or make it smaller (WebM is best).')
    ext = _kind(data)
    if not ext:
        raise WikiProblem('Use a PNG, JPEG, WebP or GIF picture, or a WebM or MP4 video.')
    stem = re.sub(r'[^A-Za-z0-9_-]+', '-', str(name or '').rsplit('.', 1)[0]).strip('-')[:40] or 'media'
    folder = root / 'wiki/media'
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f'{stem}.{ext}'
    i = 2
    while target.exists():
        target = folder / f'{stem}-{i}.{ext}'
        i += 1
    target.write_bytes(data)
    return 'media/' + target.name


def media_file(root, rel):
    rel = str(rel or '').removeprefix('wiki/')
    if not re.fullmatch(r'media/[A-Za-z0-9_.-]+', rel):
        raise WikiProblem('Unknown file.')
    p = root / 'wiki' / rel
    if not p.is_file():
        raise WikiProblem('Unknown file.')
    return p, MEDIA_CTYPE.get(p.suffix.lower().lstrip('.'), 'application/octet-stream')


def delete_media(root, rel):
    p, _ = media_file(root, rel)
    p.unlink()
    info = meta(root)
    if info.get('cover') == 'media/' + p.name:
        info.pop('cover')
        save_meta(root, info)

"""Messages for the launcher's banner (Andi, 2026-12-17: "custom nachrichten in dem patcher ... sowas wie news oder frohe
weihnachtswünsche" - "lieber und schöner wäre da so n banner").

news/messages.json on the main branch, read at every start, no release needed:

  {"messages": [
    {"id": "xmas-2026", "title": "Merry Christmas!", "text": "Thanks for playing ...",
     "from": "2026-12-20", "until": "2026-12-27",       optional, both days included
     "image": "banner-xmas.jpg",                         optional, a picture in news/ (wide, e.g. 1200x240)
     "color": "#8e1b1b",                                 optional, the banner colour without a picture
     "link": "https://..."}                              optional, the banner opens it when clicked
  ]}

Only messages of today show; several take turns. Cached in <game>/mods/.launcher/news/ for offline starts.
"""
from pathlib import Path
import datetime, json, re

BRANCH = 'main'


def urls(repo, source=None):
    """messages.json URL and a function name -> picture URL."""
    if source:
        base = source.rstrip('/')
        base = base if re.match(r'^[a-z]+://', base) else Path(base).resolve().as_uri()
        return base + '/messages.json', lambda name: f'{base}/{name}'
    raw = f'https://raw.githubusercontent.com/{repo}/{BRANCH}/news'
    return raw + '/messages.json', lambda name: f'{raw}/{name}'


def _day(text):
    try:
        return datetime.date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def active(data, today=None):
    """The messages to show today, in file order."""
    today = today or datetime.date.today()
    out = []
    for m in (data or {}).get('messages') or []:
        if not isinstance(m, dict) or not (m.get('title') or m.get('text') or m.get('image')):
            continue
        start, end = _day(m.get('from')) if m.get('from') else None, _day(m.get('until')) if m.get('until') else None
        if (m.get('from') and not start) or (m.get('until') and not end):
            continue   # a date that cannot be read: rather not shown than shown forever
        if (start and today < start) or (end and today > end):
            continue
        out.append(m)
    return out


def load(root, repo, source, get, out=print, today=None):
    """Today's messages. get(url, limit) -> bytes. Falls back to the cache."""
    url, _ = urls(repo, source)
    cache = Path(root) / 'mods/.launcher/news' if root else None
    try:
        data = json.loads(get(url, 256 * 1024))
        if cache:
            cache.mkdir(parents=True, exist_ok=True)
            (cache / 'messages.json').write_text(json.dumps(data), encoding='utf8')
    except Exception:
        try:
            data = json.loads((cache / 'messages.json').read_text(encoding='utf8'))
        except Exception:
            return []
    return active(data, today)


def picture(root, repo, source, get, name):
    """Local path of a message's picture (downloaded once), or None."""
    if not re.fullmatch(r'[\w-]+\.(gif|png|jpg|jpeg|webp)', name or ''):
        return None
    cache = Path(root) / 'mods/.launcher/news' if root else None
    if cache is None:
        import tempfile
        cache = Path(tempfile.gettempdir())
    path = cache / f'message-{name}'
    if path.is_file():
        return path
    _, pic_url = urls(repo, source)
    try:
        data = get(pic_url(name), 8 * 1024 * 1024)
    except Exception:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path

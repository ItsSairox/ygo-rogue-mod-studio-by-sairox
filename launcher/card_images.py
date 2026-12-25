"""Pictures of official cards that mods use, downloaded once into the game (Andi, 2026-12-16: "für die offiziellen karten
machen wir die bilder raus"). A mod only carries pictures of its own cards (anime, unofficial and Maker cards, passwords
above 99,999,999, and official cards with their own art); the game's web build reads every other card picture from
android/web/assets/cards/<id>.jpg. Before the game starts, the launcher fetches the missing ones from YGOPRODeck's image
server and stores them the way the game's own build does (288x420, thumbnails 96x140). The game itself stays offline.

Standard library and Pillow only (both are in the launcher exe).
"""
from pathlib import Path
import io, json, re, threading, time, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor

OFFICIAL_MAX = 99_999_999
IMAGE_URL = 'https://images.ygoprodeck.com/images/cards/{id}.jpg'
USER_AGENT = 'YGO-Rogue-Launcher'
FULL, THUMB = (288, 420), (96, 140)       # tools/build_android.py: the game's own card pictures
WORKERS = 4
RETRY_AFTER = 7 * 24 * 3600               # a picture the server did not have is asked for again after a week


def web_dir(root):
    """Where the app's pictures are: android/web/public (game 0.2.67, served at the root), android/web before."""
    web = Path(root) / 'android/web'
    return web / 'public' if (web / 'public').is_dir() else web


def _state_path(root):
    return Path(root) / 'mods/.launcher/card-images.json'


def _load_state(root):
    try:
        return json.loads(_state_path(root).read_text(encoding='utf8'))
    except (OSError, ValueError):
        return {}


def _save_state(root, state):
    path = _state_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1, sort_keys=True), encoding='utf8')


def mod_card_ids(mod_path):
    """Official card ids a .ygomod adds without a picture of its own."""
    with zipfile.ZipFile(mod_path) as z:
        names = set(z.namelist())
        try:
            data = json.loads(z.read('cards/cards.json'))
        except KeyError:
            return set()
    own = {int(m.group(1)) for n in names for m in [re.fullmatch(r'cards/art/(\d+)\.\w+', n)] if m}
    cards = data.get('add', []) if isinstance(data, dict) else data
    out = set()
    for c in cards or []:
        try:
            cid = int(c.get('id'))
        except (TypeError, ValueError, AttributeError):
            continue
        if 0 < cid <= OFFICIAL_MAX and cid not in own:
            out.add(cid)
    return out


def wanted(root):
    """{card id} official cards of the installed mods."""
    ids = set()
    for path in sorted((Path(root) / 'mods').glob('*.ygomod')):
        try:
            ids |= mod_card_ids(path)
        except (OSError, zipfile.BadZipFile, ValueError):
            continue
    return ids


def missing(root, now=None):
    now = time.time() if now is None else now
    cards = web_dir(root) / 'assets/cards'
    failed = _load_state(root).get('failed', {})
    return sorted(cid for cid in wanted(root) if not (cards / f'{cid}.jpg').is_file()
                  and now - failed.get(str(cid), 0) >= RETRY_AFTER)


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(8 * 1024 * 1024)


def store(root, cid, data):
    """Writes the picture like the game's build: full size and thumbnail, JPEG."""
    from PIL import Image
    web = web_dir(root)
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert('RGB')
        for folder, size in (('assets/cards', FULL), ('assets/cards-thumb', THUMB)):
            out = web / folder / f'{cid}.jpg'
            out.parent.mkdir(parents=True, exist_ok=True)
            copy = im.copy()
            copy.thumbnail(size, Image.Resampling.LANCZOS)
            tmp = out.with_suffix('.part')
            copy.save(tmp, 'JPEG', quality=85, optimize=True)
            tmp.replace(out)


def fetch(root, out=print, progress=None, get=_get, url=IMAGE_URL):
    """Downloads every missing picture. progress(done, total). Returns {'downloaded': n, 'failed': [ids]}."""
    todo = missing(root)
    if not todo:
        return {'downloaded': 0, 'failed': []}
    out(f'Downloading {len(todo)} card pictures for your mods ...')
    lock, done, failed = threading.Lock(), [0], []

    def one(cid):
        try:
            store(root, cid, get(url.format(id=cid)))
            ok = True
        except Exception:
            ok = False
        with lock:
            done[0] += 1
            if not ok:
                failed.append(cid)
            if progress:
                progress(done[0], len(todo))

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(one, todo))
    state = _load_state(root)
    stamps = state.setdefault('failed', {})
    for cid in todo:
        if cid in failed:
            stamps[str(cid)] = time.time()
        else:
            stamps.pop(str(cid), None)
    _save_state(root, state)
    if failed:
        out(f'{len(failed)} card pictures could not be downloaded (the game shows a stand-in): '
            + ', '.join(map(str, failed[:20])) + (' ...' if len(failed) > 20 else ''))
    return {'downloaded': len(todo) - len(failed), 'failed': failed}

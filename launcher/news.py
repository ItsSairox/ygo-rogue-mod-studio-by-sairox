"""Patch notes for the launcher window (news/news.json in the repository; media are release assets made by
tools/news_media.py). Read from GitHub, or from YGO_STUDIO_SOURCE when the launcher installs from a local folder, and
cached in <game>/mods/.launcher/news/ so the notes still show offline."""
from pathlib import Path
import json, re

BRANCH = 'main'


def urls(repo, source=None):
    """news.json URL and a function (version, media) -> media URL."""
    if source:
        base = source.rstrip('/')
        base = base if re.match(r'^[a-z]+://', base) else Path(base).resolve().as_uri()
        return base + '/news.json', lambda version, media: f'{base}/news-{version}-{media}'
    return (f'https://raw.githubusercontent.com/{repo}/{BRANCH}/news/news.json',
            lambda version, media: f'https://github.com/{repo}/releases/download/v{version}/news-{version}-{media}')


def cache_dir(root):
    return Path(root) / 'mods/.launcher/news' if root else None


def load(root, repo, source, get, out=print, tries=None):
    """[release] newest first. get(url, limit) -> bytes. tries: news.json URLs to try first (the release channel's,
    channel.news_urls). Falls back to the cache."""
    url, _ = urls(repo, source)
    cache = cache_dir(root)
    try:
        data = None
        for candidate in dict.fromkeys(([] if source else list(tries or [])) + [url]):
            try:
                data = json.loads(get(candidate, 1024 * 1024))
                break
            except Exception:
                if candidate == url:
                    raise
        if cache:
            cache.mkdir(parents=True, exist_ok=True)
            (cache / 'news.json').write_text(json.dumps(data), encoding='utf8')
    except Exception as e:  # offline: the cached notes
        try:
            data = json.loads((cache / 'news.json').read_text(encoding='utf8'))
        except Exception:
            out(f'No patch notes: {e}')
            return []
    releases = [r for r in data.get('releases', []) if isinstance(r, dict) and r.get('version')]
    from channel import version_key   # "0.8.0-alpha.2" after "0.8.0-alpha.1", before "0.8.0"
    return sorted(releases, key=lambda r: version_key(r['version']), reverse=True)


def media(root, repo, source, get, version, name):
    """Local path of a release's picture or animation (downloaded once), or None."""
    if not re.fullmatch(r'[a-z0-9-]+\.(gif|png|jpg|webp)', name or '') or not re.fullmatch(r'[\w.-]+', version):
        return None
    cache = cache_dir(root)
    path = cache / f'news-{version}-{name}' if cache else None
    if path and path.is_file():
        return path
    _, media_url = urls(repo, source)
    try:
        data = get(media_url(version, name), 16 * 1024 * 1024)
    except Exception:
        return None
    if path is None:
        import tempfile
        path = Path(tempfile.gettempdir()) / f'ygo-news-{version}-{name}'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path

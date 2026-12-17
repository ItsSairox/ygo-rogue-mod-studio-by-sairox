"""Release channels (Andi, 2026-12-17: "Alpha releases die man dann im Patcher optional aktivieren kann ... dass ich
solche dinge immer sofort pushen kann aber wir das dann erst zu ner vollversion machen wenn die alpha genug getestet
wurde").

Every GitHub release carries its own compat.json and news.json as assets (the release workflow attaches them, with the
launcher entry filled in). The launcher reads them from the release that fits the player's channel:

- stable (default): the newest release that is NOT marked "Pre-release" on GitHub;
- alpha (the "Alpha versions" switch in the launcher): the newest release, pre-release or not.

So an alpha is a GitHub release with "Set as a pre-release" ticked: only players with the switch on get it. Untick it
later and it is a full release for everyone, nothing else to do. A release still building (no compat.json attached
yet) is skipped until its files are there.

Fallbacks, in order: github.com/<repo>/releases/latest/download/compat.json (no API needed), then compat.json on the
main branch (releases made before this existed carry no compat.json).
"""
import json, os, re, time, urllib.request

BRANCH = 'main'
API = 'https://api.github.com/repos/{repo}/releases?per_page=30'
_cache = {}
CACHE_SECONDS = 60


def version_key(text):
    return tuple(int(p) for p in re.findall(r'\d+', str(text or '')))


def _assets(release):
    return {a.get('name'): a.get('browser_download_url') for a in release.get('assets') or [] if isinstance(a, dict)}


def pick(releases, alpha):
    """The release a channel reads: the highest version among the published releases that carry compat.json, pre-releases
    only for alpha. None when there is none."""
    ok = [r for r in releases if isinstance(r, dict) and not r.get('draft') and (alpha or not r.get('prerelease'))
          and _assets(r).get('compat.json')]
    if not ok:
        return None
    return max(ok, key=lambda r: (version_key(r.get('tag_name')), r.get('published_at') or ''))


def list_releases(repo, timeout=20):
    headers = {'User-Agent': 'YGO-Rogue-Launcher', 'Accept': 'application/vnd.github+json'}
    token = os.environ.get('GITHUB_TOKEN')
    if token:
        headers['Authorization'] = 'Bearer ' + token
    with urllib.request.urlopen(urllib.request.Request(API.format(repo=repo), headers=headers), timeout=timeout) as r:
        data = json.loads(r.read(4 * 1024 * 1024))
    if not isinstance(data, list):
        raise ValueError('unexpected answer from the GitHub API')
    return data


def candidates(repo, alpha, lister=list_releases, out=print):
    """[(label, compat URL, news URL)] to try in order. label: 'alpha <tag>', 'stable <tag>' or 'stable'."""
    key = (repo, bool(alpha))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    out_list = []
    try:
        release = pick(lister(repo), alpha)
        if release:
            assets = _assets(release)
            kind = 'alpha' if release.get('prerelease') else 'stable'
            out_list.append((f'{kind} {release.get("tag_name")}', assets['compat.json'], assets.get('news.json')))
    except Exception as e:  # rate limit, offline, ...: the fallbacks below
        out(f'Release list not available ({e}); using the newest full release.')
    out_list.append(('stable', f'https://github.com/{repo}/releases/latest/download/compat.json',
                     f'https://github.com/{repo}/releases/latest/download/news.json'))
    out_list.append(('stable', f'https://raw.githubusercontent.com/{repo}/{BRANCH}/compat.json',
                     f'https://raw.githubusercontent.com/{repo}/{BRANCH}/news/news.json'))
    _cache[key] = (time.time(), out_list)
    return out_list


def fetch_compat(repo, alpha, get, lister=list_releases, out=print):
    """(compat dict, label) of the player's channel. get(url, limit) -> bytes. Raises the last error when nothing could
    be read (offline)."""
    error = None
    for label, url, _ in candidates(repo, alpha, lister, out):
        try:
            compat = json.loads(get(url, 1024 * 1024))
            if isinstance(compat, dict) and compat.get('games'):
                return compat, label
        except Exception as e:
            error = e
    raise error or ValueError('no compat.json found')


def news_urls(repo, alpha, lister=list_releases, out=print):
    return [news for _, _, news in candidates(repo, alpha, lister, out) if news]

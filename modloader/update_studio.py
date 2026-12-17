"""YGO-Rogue Mod Studio updater.

Reads the game's VERSION file, looks up the matching Mod Studio release in compat.json on GitHub, downloads it,
checks its SHA-256, backs up the installed Studio files and installs the new overlay. Only the Python standard library
is used. Game files, mod-projects/, mods/ and saves are never touched.

Usage (from the game root):  python modloader/update_studio.py [--check] [--force] [--repo OWNER/NAME]
"""
from pathlib import Path, PurePosixPath
import argparse, datetime, hashlib, io, json, os, re, sys, tempfile, urllib.request, zipfile

ROOT = Path(__file__).resolve().parents[1]
STUDIO_DIR = ROOT / 'modloader'
MANIFEST = STUDIO_DIR / '.studio-files.json'
BACKUPS = ROOT / 'studio-backups'

# The GitHub repository that publishes compat.json and the release ZIPs. Override with --repo or YGO_STUDIO_REPO.
DEFAULT_REPO = 'ItsSairox/ygo-rogue-mod-studio-by-sairox'
BRANCH = 'main'
USER_AGENT = 'YGO-Rogue-ModStudio-Updater/1'
MAX_DOWNLOAD = 64 * 1024 * 1024
# A release may only write these paths. Everything else (game source, mods, projects, saves) is off limits.
ALLOWED_TOP = {'modloader', 'Start-Mod-Editor.bat', 'Start-Mod-Maker.bat', 'Start-Modded-YGO.bat', 'Update-Mod-Studio.bat',
               'README-ModStudio.md', 'README-ModStudio.de.md', 'CHANGELOG-ModStudio.md'}
KEEP = {'modloader/cache', 'modloader/translations'}  # user data inside modloader/, never removed


class UpdateError(Exception):
    pass


def version_key(text):
    """Sort key for versions like "0.8.0" and alphas like "0.8.0-alpha.1" (Andi, 2026-12-17): an alpha sorts after
    the version before it and before its own full release (0.7.3 < 0.8.0-alpha.1 < 0.8.0-alpha.2 < 0.8.0)."""
    m = re.match(r'\s*v?(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?', str(text or ''))
    if not m:
        return ((), 1, ())
    nums = [int(p) for p in m.group(1).split('.')]
    while len(nums) > 1 and nums[-1] == 0:
        nums.pop()
    if not m.group(2):
        return (tuple(nums), 1, ())
    pre = tuple((0, int(p), '') if p.isdigit() else (1, 0, p.lower()) for p in m.group(2).split('.'))
    return (tuple(nums), 0, pre)


def game_version(root=ROOT):
    path = root / 'VERSION'
    if not path.is_file():
        raise UpdateError(f'No VERSION file in {root}. Run the updater from the game folder.')
    return path.read_text(encoding='utf8').strip()


def installed_studio(root=ROOT):
    launcher = root / 'modloader/launcher.py'
    if not launcher.is_file():
        return None
    m = re.search(r'^STUDIO_VERSION\s*=\s*["\']([^"\']+)', launcher.read_text(encoding='utf8'), re.M)
    return m.group(1) if m else None


def _get(url, limit=MAX_DOWNLOAD):
    headers = {'User-Agent': USER_AGENT}
    token = os.environ.get('GITHUB_TOKEN')  # only needed while the repository is private
    if token and url.startswith('https://'):
        headers['Authorization'] = 'Bearer ' + token
    if url.startswith('https://api.github.com/'):
        headers['Accept'] = 'application/octet-stream'
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
            data = r.read(limit + 1)
    except OSError as e:
        raise UpdateError(f'Download failed: {url}\n  {e}') from None
    if len(data) > limit:
        raise UpdateError(f'Download larger than {limit // (1024 * 1024)} MiB: {url}')
    return data


def source_urls(repo, source=None):
    """compat.json URL and a function that turns a release entry into its download URL."""
    if source:  # a local folder or mirror holding compat.json and the ZIPs (testing, offline installs)
        base = source.rstrip('/')
        base = base if re.match(r'^[a-z]+://', base) else Path(base).resolve().as_uri()
        return base + '/compat.json', lambda e: base + '/' + e['asset']
    return (f'https://raw.githubusercontent.com/{repo}/{BRANCH}/compat.json',
            lambda e: e.get('url') or f'https://github.com/{repo}/releases/download/v{e["studio"]}/{e["asset"]}')


def pick_release(compat, game):
    if compat.get('schema') != 1:
        raise UpdateError('compat.json has an unknown format. Download the newest updater from GitHub.')
    entry = compat.get('games', {}).get(game)
    if not entry:
        known = ', '.join(sorted(compat.get('games', {}), key=version_key)) or 'none'
        raise UpdateError(f'Game version {game} is not supported by any Mod Studio release yet.\n'
                          f'  Supported game versions: {known}\n'
                          f'  Your installed Mod Studio was left unchanged.')
    for key in ('studio', 'asset', 'sha256'):
        if not isinstance(entry.get(key), str):
            raise UpdateError(f'compat.json entry for {game} has no "{key}".')
    return entry


def check_archive(data, sha256):
    digest = hashlib.sha256(data).hexdigest()
    if digest.lower() != sha256.lower():
        raise UpdateError(f'Checksum mismatch: expected {sha256}, got {digest}. Nothing was installed.')
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise UpdateError('The downloaded file is not a valid ZIP. Nothing was installed.') from None
    files = {}
    for info in z.infolist():
        name = info.filename.replace('\\', '/')
        p = PurePosixPath(name)
        if p.is_absolute() or '..' in p.parts or ':' in name:
            raise UpdateError(f'Unsafe path in release: {name}')
        if (info.external_attr >> 16) & 0o170000 == 0o120000:
            raise UpdateError(f'Symbolic link in release: {name}')
        if p.parts[0] not in ALLOWED_TOP:
            raise UpdateError(f'Release writes outside the Mod Studio files: {name}')
        if any(str(p).startswith(k) for k in KEEP):
            raise UpdateError(f'Release would overwrite user data: {name}')
        if not info.is_dir():
            files[str(p)] = info
    if 'modloader/launcher.py' not in files:
        raise UpdateError('Release has no modloader/launcher.py.')
    return z, files


def current_files(root=ROOT):
    """(files to back up, files the updater installed itself). Only files a previous update installed (listed in
    modloader/.studio-files.json) may be removed; a first update removes nothing, so hand-added files survive."""
    manifest = root / 'modloader/.studio-files.json'
    if manifest.is_file():
        try:
            listed = [f for f in json.loads(manifest.read_text(encoding='utf8'))['files'] if (root / f).is_file()]
            return listed, listed
        except (ValueError, KeyError, TypeError):
            pass
    out = [str(p.relative_to(root)).replace('\\', '/') for p in (root / 'modloader').rglob('*') if p.is_file()]
    out += [n for n in ALLOWED_TOP if n != 'modloader' and (root / n).is_file()]
    return [f for f in out if not any(f.startswith(k) for k in KEEP) and '__pycache__' not in f], []


def backup(root, files, old_version):
    if not files:
        return None
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    target = root / 'studio-backups' / f'mod-studio-{old_version or "unknown"}-{stamp}.zip'
    target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(root / f, f)
    return target


def install(root, z, files, old_files):
    new = set(files)
    for name, info in files.items():
        dest = root / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + '.studio-new')
        tmp.write_bytes(z.read(info))
        os.replace(tmp, dest)
    removed = []
    for f in old_files:
        if f not in new and f.startswith('modloader/') and (root / f).is_file():
            (root / f).unlink()
            removed.append(f)
    (root / 'modloader/.studio-files.json').write_text(json.dumps({'files': sorted(new)}, indent=1), encoding='utf8')
    return removed


def fetch_compat(repo=DEFAULT_REPO, source=None):
    """compat.json: from a local source, else the newest full (not pre-release) GitHub release's own compat.json, else
    the one on the main branch (releases before Launcher 1.5.0 carry none). Alpha releases reach only the launcher's
    "Alpha versions" switch (launcher/channel.py)."""
    compat_url, _ = source_urls(repo, source)
    urls = [compat_url] if source else [f'https://github.com/{repo}/releases/latest/download/compat.json', compat_url]
    for i, url in enumerate(urls):
        try:
            return json.loads(_get(url, 1024 * 1024))
        except ValueError:
            if i == len(urls) - 1:
                raise UpdateError('compat.json is not valid JSON.') from None
        except UpdateError:
            if i == len(urls) - 1:
                raise


def run(root=ROOT, repo=DEFAULT_REPO, source=None, check=False, force=False, out=print, compat=None):
    """compat: the compat.json the launcher already read for the player's release channel; None reads it here."""
    game = game_version(root)
    have = installed_studio(root)
    _, asset_url = source_urls(repo, source)
    out(f'Game version:        {game}')
    out(f'Installed Studio:    {have or "not installed"}')
    if compat is None:
        compat = fetch_compat(repo, source)
    entry = pick_release(compat, game)
    out(f'Matching Studio:     {entry["studio"]}')
    if have == entry['studio'] and not force:
        out('Mod Studio is up to date.')
        return 0
    if check:
        out('An update is available. Run without --check to install it.')
        return 0
    out(f'Downloading {entry["asset"]} ...')
    z, files = check_archive(_get(asset_url(entry)), entry['sha256'])
    old_files, owned = current_files(root)
    saved = backup(root, old_files, have)
    if saved:
        out(f'Backup of the old Studio files: {saved.relative_to(root)}')
    removed = install(root, z, files, owned)
    out(f'Installed Mod Studio {entry["studio"]} ({len(files)} files, {len(removed)} old files removed).')
    out('mod-projects/, mods/ and your saves were not touched.')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description='Install the Mod Studio release that matches this game version.')
    ap.add_argument('--check', action='store_true', help='only report whether an update is available')
    ap.add_argument('--force', action='store_true', help='reinstall even if the version already matches')
    ap.add_argument('--repo', default=os.environ.get('YGO_STUDIO_REPO', DEFAULT_REPO), help='GitHub OWNER/NAME')
    ap.add_argument('--source', help='local folder or URL with compat.json and release ZIPs instead of GitHub')
    ap.add_argument('--game-root', type=Path, default=ROOT, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    try:
        return run(a.game_root.resolve(), a.repo, a.source, a.check, a.force)
    except UpdateError as e:
        print('\n' + str(e), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())

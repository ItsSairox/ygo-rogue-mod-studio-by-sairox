"""The compat.json and news.json a GitHub release carries as assets (launcher/channel.py reads them; Andi, 2026-12-17:
alpha releases as GitHub pre-releases).

compat.json is the repository's, with the "launcher" entry set to the exe built for this release (its version from
launcher/ygo_launcher.py, its checksum, and the download URL of this release's asset). So a release, alpha or full,
needs no second commit for the launcher's self-update.

Usage: python tools/release_channel.py --tag v0.7.4 --exe dist/YGO-Rogue-Launcher.exe --out dist
"""
from pathlib import Path
import argparse, hashlib, json, os, re, shutil

REPO = Path(__file__).resolve().parents[1]


def launcher_version(path=REPO / 'launcher/ygo_launcher.py'):
    m = re.search(r"^LAUNCHER_VERSION\s*=\s*['\"]([^'\"]+)", Path(path).read_text(encoding='utf8'), re.M)
    if not m:
        raise SystemExit('LAUNCHER_VERSION not found')
    return m.group(1)


def release_compat(compat, tag, exe_bytes, version, repo):
    out = json.loads(json.dumps(compat))
    out['launcher'] = {
        'version': version,
        'studio': tag.lstrip('v'),
        'asset': 'YGO-Rogue-Launcher.exe',
        'url': f'https://github.com/{repo}/releases/download/{tag}/YGO-Rogue-Launcher.exe',
        'sha256': hashlib.sha256(exe_bytes).hexdigest(),
    }
    out['release'] = tag
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag', required=True)
    ap.add_argument('--exe', required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--repo', default=os.environ.get('GITHUB_REPOSITORY', 'ItsSairox/ygo-rogue-mod-studio-by-sairox'))
    a = ap.parse_args(argv)
    compat = json.loads((REPO / 'compat.json').read_text(encoding='utf8'))
    data = release_compat(compat, a.tag, a.exe.read_bytes(), launcher_version(), a.repo)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / 'compat.json').write_text(json.dumps(data, indent=1), encoding='utf8')
    shutil.copyfile(REPO / 'news/news.json', a.out / 'news.json')
    print(f'Release {a.tag}: compat.json with launcher {data["launcher"]["version"]} ({data["launcher"]["sha256"][:12]}), news.json')


if __name__ == '__main__':
    main()

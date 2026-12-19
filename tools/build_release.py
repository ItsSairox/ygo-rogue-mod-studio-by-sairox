"""Builds the Mod Studio release ZIP and records it in compat.json.

  python tools/build_release.py --game 0.2.55            -> dist/YGO-Rogue-Mod-Studio-<studio>.zip, compat.json updated

The standard mods (mods/, tools/build_mods.py) are built into dist/mods/ too and listed in compat.json beside the Studio
release; they are attached to the same GitHub release and the launcher installs them.

The Studio version is read from modloader/launcher.py (STUDIO_VERSION). Tests, caches and logs are left out.
Then create the GitHub release tag v<studio> and upload the ZIP, and commit compat.json.
"""
from pathlib import Path
import argparse, hashlib, json, re, sys, zipfile

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'modloader'))
import update_studio as up  # noqa: E402

TOP_FILES = ['Start-Mod-Editor.bat', 'Start-Mod-Maker.bat', 'Start-Modded-YGO.bat', 'Update-Mod-Studio.bat']
DOCS = {'README.md': 'README-ModStudio.md', 'README.de.md': 'README-ModStudio.de.md', 'CHANGELOG.md': 'CHANGELOG-ModStudio.md'}
SKIP = re.compile(r'(^|/)(test_[^/]*|tests\.py|cache/.*|\.pytest_cache/.*|__pycache__/.*|[^/]*\.log|\.studio-files\.json)$')


def studio_version():
    v = up.installed_studio(REPO)
    if not v:
        sys.exit('STUDIO_VERSION not found in modloader/launcher.py')
    return v


def release_files():
    out = {}
    for p in sorted((REPO / 'modloader').rglob('*')):
        rel = p.relative_to(REPO).as_posix()
        if p.is_file() and not SKIP.search(rel):
            out[rel] = p
    for name in TOP_FILES:
        out[name] = REPO / name
    for src, name in DOCS.items():
        if (REPO / src).is_file():
            out[name] = REPO / src
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', action='append', required=True, help='game version this release supports (repeatable)')
    ap.add_argument('--no-compat', action='store_true', help='build the ZIP only, leave compat.json alone (CI)')
    a = ap.parse_args()
    version = studio_version()
    asset = f'YGO-Rogue-Mod-Studio-{version}.zip'
    dist = REPO / 'dist'
    dist.mkdir(exist_ok=True)
    target = dist / asset
    files = release_files()
    # Stored, not deflated: zlib output differs between platforms, and the SHA-256 in compat.json must match the
    # ZIP that CI builds on Windows byte for byte.
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_STORED) as z:
        for name, path in files.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))  # reproducible archive
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            info.create_system = 0
            z.writestr(info, path.read_bytes())
    data = target.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    up.check_archive(data, sha)  # the updater must accept what we publish
    sys.path.insert(0, str(REPO / 'tools'))
    import build_mods
    mods = build_mods.build_all()
    if a.no_compat:
        print(f'{target.relative_to(REPO)}  sha256 {sha}')
        for m in mods:
            print(f'dist/mods/{m["asset"]}  sha256 {m["sha256"]}')
        return
    compat_path = REPO / 'compat.json'
    compat = json.loads(compat_path.read_text(encoding='utf8')) if compat_path.is_file() else {'schema': 1, 'games': {}}
    for game in a.game:
        compat['games'][game] = {'studio': version, 'asset': asset, 'sha256': sha, 'mods': mods}
    compat['games'] = dict(sorted(compat['games'].items(), key=lambda kv: up.version_key(kv[0])))
    compat_path.write_text(json.dumps(compat, indent=2) + '\n', encoding='utf8')
    print(f'{target.relative_to(REPO)}  {len(files)} files  {len(data) / 1024:.0f} KiB\nsha256 {sha}')
    print(f'compat.json: {", ".join(a.game)} -> {version}')
    print(f'Standard mods: {", ".join(m["id"] + " " + m["version"] for m in mods)}')
    print(f'Next: create GitHub release v{version}; CI attaches {asset} and the mods. Commit and push compat.json.')


if __name__ == '__main__':
    main()

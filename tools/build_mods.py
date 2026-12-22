"""Builds the standard mods from mods/ into dist/mods/<id>.ygomod (Andi, 2026-12-16: the launcher brings them along).

  python tools/build_mods.py              -> dist/mods/*.ygomod and dist/mods/mods.json (id, name, version, asset, sha256)

The archives are stored, not deflated, with fixed dates, so the same sources give the same bytes on every platform and
the SHA-256 in compat.json (tools/build_release.py) matches what CI builds on Windows.
Era Mode's timeline comes from the era mods (tools/build_era_mode.py).
"""
from pathlib import Path
import hashlib, json, sys, zipfile

REPO = Path(__file__).resolve().parents[1]
MODS = REPO / 'mods'
DIST = REPO / 'dist/mods'
# Built in this order: Era Mode reads the era mods.
PLAIN = ('core', 'gx-expansion', '5ds-expansion', 'zexal-expansion', 'era-relics')
ERA_MODS = ('gx-expansion', '5ds-expansion', 'zexal-expansion')


def write_zip(out, files):
    """files: {archive name: bytes}. Reproducible: stored, sorted, fixed date and attributes."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            info.create_system = 0
            z.writestr(info, files[name])
    return out


def folder_files(src):
    return {f.relative_to(src).as_posix(): f.read_bytes() for f in sorted(src.rglob('*'))
            if f.is_file() and '__pycache__' not in f.parts}


def manifest(src):
    return json.loads((src / 'mod.json').read_text(encoding='utf8'))


def build_all():
    sys.path.insert(0, str(REPO / 'tools'))
    import build_era_mode
    built = []
    for folder in PLAIN:
        src = MODS / folder
        m = manifest(src)
        built.append((m, write_zip(DIST / f'{m["id"]}.ygomod', folder_files(src))))
    era_inputs = [DIST / f'{manifest(MODS / f)["id"]}.ygomod' for f in ERA_MODS]
    files = folder_files(MODS / 'era-mode')
    files.update(build_era_mode.generated(era_inputs))
    m = manifest(MODS / 'era-mode')
    built.append((m, write_zip(DIST / f'{m["id"]}.ygomod', files)))
    out = []
    for m, path in built:
        data = path.read_bytes()
        out.append({'id': m['id'], 'name': m.get('name', m['id']), 'version': str(m.get('version', '')),
                    'asset': path.name, 'sha256': hashlib.sha256(data).hexdigest(), 'size': len(data)})
    (DIST / 'mods.json').write_text(json.dumps(out, indent=1) + '\n', encoding='utf8')
    return out


if __name__ == '__main__':
    for m in build_all():
        print(f'{m["asset"]}  {m["version"]}  {m["size"] / 2 ** 20:.1f} MiB  {m["sha256"]}')

"""Unpacks a .ygomod as exported by the Mod Studio into a slim source folder for the repo (Andi, 2026-12-16).

- Pictures of official cards (passwords up to 99,999,999) are left out when they are the plain card scan: the launcher
  downloads them once into the game (launcher/card_images.py). Anime, unofficial and Maker cards keep theirs, and so
  does an official card whose picture is not the plain scan (another size: own art).
- assets/artworks/ (the editor's cropped artworks) is left out: the game never reads it.
- Pack pictures larger than 600 px are scaled to 600 px wide: JPEG, or WebP when the picture uses transparency (the
  file keeps its name; browsers read the picture by its content).

  python tools/slim_mod.py MOD.ygomod OUT_DIR
"""
from pathlib import Path
import argparse, io, json, re, shutil, sys, zipfile

OFFICIAL_MAX = 99_999_999
SCAN_SIZES = {(813, 1185), (421, 614), (420, 614)}   # images.ygoprodeck.com card scans
PACK_WIDTH = 600


def official_scan(name, data):
    m = re.fullmatch(r'cards/art/(\d+)\.(jpg|jpeg|png|webp)', name)
    if not m or int(m.group(1)) > OFFICIAL_MAX:
        return False
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        return im.size in SCAN_SIZES


def slim_pack(data):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        if im.width <= PACK_WIDTH and im.format == 'JPEG':
            return data
        im.load()
        alpha = im.mode in ('RGBA', 'LA', 'PA') and im.getchannel('A').getextrema()[0] < 255
        if im.width > PACK_WIDTH:
            im = im.resize((PACK_WIDTH, round(im.height * PACK_WIDTH / im.width)), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        if alpha:
            im.convert('RGBA').save(out, 'WEBP', quality=90, method=6)
        else:
            im.convert('RGB').save(out, 'JPEG', quality=88, optimize=True, progressive=True)
        return out.getvalue()


def slim(src, out):
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    kept = dropped = 0
    with zipfile.ZipFile(src) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            name, data = info.filename, z.read(info)
            if name.startswith('assets/artworks/') or official_scan(name, data):
                dropped += 1
                continue
            if name.startswith('assets/packs/'):
                data = slim_pack(data)
            path = out / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            kept += 1
    size = sum(p.stat().st_size for p in out.rglob('*') if p.is_file())
    return dict(kept=kept, dropped=dropped, mb=round(size / 2 ** 20, 1))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mod')
    ap.add_argument('out')
    a = ap.parse_args()
    print(json.dumps(slim(a.mod, a.out)))

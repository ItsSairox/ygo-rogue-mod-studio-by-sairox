"""Draws a whole card picture around an artwork (the Mod Maker's "artwork only" upload): frame colour by card type, name,
Attribute, Level stars or the Spell/Trap line, the artwork, the type line, the text and ATK/DEF. The game wants whole card
pictures (cards/art/<id>.png); a person with only an artwork gets one without another program."""
from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H = 421, 614
FRAMES = {'Normal Monster': (201, 163, 90), 'Effect Monster': (196, 105, 59), 'Flip Effect Monster': (196, 105, 59),
          'Spirit Monster': (196, 105, 59), 'Toon Monster': (196, 105, 59), 'Union Effect Monster': (196, 105, 59),
          'Gemini Monster': (196, 105, 59), 'Fusion Monster': (139, 95, 179), 'Ritual Monster': (90, 127, 192),
          'Ritual Effect Monster': (90, 127, 192), 'Synchro Monster': (226, 226, 226), 'XYZ Monster': (40, 40, 44),
          'Token': (180, 180, 180), 'Spell Card': (29, 154, 131), 'Trap Card': (184, 65, 125)}
ATTR_COLOURS = {'DARK': (90, 40, 120), 'LIGHT': (220, 190, 60), 'EARTH': (120, 90, 50), 'WATER': (40, 110, 200),
                'FIRE': (210, 60, 40), 'WIND': (60, 160, 80), 'DIVINE': (190, 150, 40)}
FONT_FILES = ('DejaVuSans.ttf', 'arial.ttf', 'Arial.ttf', 'segoeui.ttf', 'LiberationSans-Regular.ttf', 'Helvetica.ttc')
BOLD_FILES = ('DejaVuSans-Bold.ttf', 'arialbd.ttf', 'Arial Bold.ttf', 'segoeuib.ttf', 'LiberationSans-Bold.ttf')


def font(size, bold=False):
    for name in (BOLD_FILES if bold else ()) + FONT_FILES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def wrap(draw, text, fnt, width):
    lines = []
    for para in str(text or '').split('\n'):
        line = ''
        for word in para.split():
            test = (line + ' ' + word).strip()
            if draw.textlength(test, font=fnt) <= width or not line:
                line = test
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return [x for x in lines if x is not None]


def fit_text(draw, text, box, start=15, low=8):
    x0, y0, x1, y1 = box
    for size in range(start, low - 1, -1):
        fnt = font(size)
        lines = wrap(draw, text, fnt, x1 - x0)
        if len(lines) * (size + 2) <= y1 - y0:
            return fnt, lines, size
    fnt = font(low)
    lines = wrap(draw, text, fnt, x1 - x0)
    keep = max(1, (y1 - y0) // (low + 2))
    return fnt, lines[:keep - 1] + [lines[keep - 1][:-1] + '…'] if len(lines) > keep else lines, low


def fit_line(draw, text, width, start, bold=False, low=10):
    for size in range(start, low - 1, -1):
        fnt = font(size, bold)
        if draw.textlength(text, font=fnt) <= width:
            return fnt
    return font(low, bold)


def render(card, artwork, text):
    """card: the mod's card record; artwork: a PIL image; text: the card text. Returns an RGB image W x H."""
    kind = card.get('type') or 'Effect Monster'
    monster = kind not in ('Spell Card', 'Trap Card')
    frame = FRAMES.get(kind, (150, 150, 150))
    dark = sum(frame) < 200
    ink = (240, 240, 240) if dark else (20, 20, 20)
    im = Image.new('RGB', (W, H), (30, 30, 30))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((6, 6, W - 7, H - 7), 14, fill=frame)
    # name bar
    d.rectangle((22, 22, W - 22, 64), fill=tuple(min(255, c + 30) for c in frame), outline=(40, 40, 40), width=2)
    d.text((32, 43), card.get('name') or '', font=fit_line(d, card.get('name') or '', W - 110, 26, True), fill=ink, anchor='lm')
    # Attribute badge
    attr = 'SPELL' if kind == 'Spell Card' else 'TRAP' if kind == 'Trap Card' else str(card.get('attribute') or '')
    colour = (29, 154, 131) if attr == 'SPELL' else (184, 65, 125) if attr == 'TRAP' else ATTR_COLOURS.get(attr, (120, 120, 120))
    d.ellipse((W - 62, 24, W - 24, 62), fill=colour, outline=(250, 250, 250), width=2)
    d.text((W - 43, 43), attr[:1], font=font(20, True), fill=(255, 255, 255), anchor='mm')
    # Level stars or the Spell/Trap line
    if monster:
        level = max(0, min(12, int(card.get('level') or 0)))
        star = '★' if kind != 'XYZ Monster' else '✪'
        d.text((W - 30, 82), star * level, font=font(20), fill=(230, 60, 30) if kind != 'XYZ Monster' else (240, 200, 60), anchor='rm')
    else:
        label = f"[{'Spell' if kind == 'Spell Card' else 'Trap'} Card{'' if card.get('race') in (None, '', 'Normal') else ' · ' + card['race']}]"
        d.text((W - 30, 82), label, font=font(18, True), fill=ink, anchor='rm')
    # artwork
    box = (48, 100, W - 48, 100 + (W - 96))
    art = ImageOps.fit(artwork.convert('RGB'), (box[2] - box[0], box[3] - box[1]), Image.LANCZOS)
    d.rectangle((box[0] - 3, box[1] - 3, box[2] + 2, box[3] + 2), fill=(40, 40, 40))
    im.paste(art, box[:2])
    # text box
    tb = (26, box[3] + 14, W - 26, H - 26)
    d.rectangle(tb, fill=(240, 232, 212), outline=(60, 60, 60), width=2)
    y = tb[1] + 6
    if monster:
        tags = [card.get('race') or 'Monster']
        word = {'Normal Monster': 'Normal', 'Effect Monster': 'Effect', 'Flip Effect Monster': 'Flip / Effect', 'Fusion Monster': 'Fusion',
                'Ritual Monster': 'Ritual', 'Ritual Effect Monster': 'Ritual / Effect', 'Spirit Monster': 'Spirit / Effect',
                'Toon Monster': 'Toon / Effect', 'Union Effect Monster': 'Union / Effect', 'Gemini Monster': 'Gemini / Effect',
                'Synchro Monster': 'Synchro', 'XYZ Monster': 'Xyz', 'Token': 'Token'}.get(kind, '')
        if card.get('tuner'):
            tags.append('Tuner')
        if word:
            tags.append(word)
        d.text((tb[0] + 8, y), '[' + ' / '.join(tags) + ']', font=font(14, True), fill=(20, 20, 20))
        y += 20
    bottom = tb[3] - (24 if monster else 6)
    fnt, lines, size = fit_text(d, text, (tb[0] + 8, y, tb[2] - 8, bottom), 14, 7)
    for line in lines:
        d.text((tb[0] + 8, y), line, font=fnt, fill=(20, 20, 20))
        y += size + 2
    if monster:
        d.line((tb[0] + 6, tb[3] - 24, tb[2] - 6, tb[3] - 24), fill=(60, 60, 60), width=1)
        stats = f"ATK/{card.get('atk', 0)}" + ('' if kind == 'Link Monster' else f"  DEF/{card.get('defense', 0)}")
        d.text((tb[2] - 8, tb[3] - 12), stats, font=font(15, True), fill=(20, 20, 20), anchor='rm')
    return im

"""Render Chinese mockups of nameent1/nameent2 to preview translation."""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from ecg_codec import decode_ecg, image_to_screen
from variant import font_spec, resolve_variant, ui_text, variant_from_argv

ROOT = Path(__file__).resolve().parent.parent
VARIANT = resolve_variant(variant_from_argv())
UI = ui_text(VARIANT['key'])
OUT = ROOT / 'preview' / VARIANT['key']
FONT_SPEC = font_spec(VARIANT, 'name')
FONT = FONT_SPEC['path']
SIZE = FONT_SPEC.get('size', 16)
FONT_OBJ = ImageFont.truetype(FONT, SIZE, index=FONT_SPEC.get('index', 0))
_ASCENT = FONT_OBJ.getmetrics()[0]


def load(name):
    d = (ROOT / 'ear_jp' / f'{name}.ecg').read_bytes()
    img = decode_ecg(d)
    scr = np.frombuffer(image_to_screen(img), dtype=np.uint8).reshape(400, 640).copy()
    palette = [tuple(d[8 + i * 3:8 + i * 3 + 3]) for i in range(16)]
    return scr, palette


def text_mask(text):
    im = Image.new('L', (len(text) * SIZE + 8, SIZE + 8), 0)
    ImageDraw.Draw(im).text((0, SIZE - _ASCENT - 2), text, font=FONT_OBJ, fill=255)
    return np.array(im) > 128


def draw_text(scr, x, y, text, color, shadow=None, outline=None):
    m = text_mask(text)
    h, w = m.shape
    if outline is not None:
        pad = np.zeros((h + 2, w + 2), dtype=bool)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                pad[1 + dy:1 + dy + h, 1 + dx:1 + dx + w] |= m
        scr[y - 1:y - 1 + h + 2, x - 1:x - 1 + w + 2][pad] = outline
    if shadow is not None:
        sdx, sdy, scolor = shadow
        scr[y + sdy:y + sdy + h, x + sdx:x + sdx + w][m] = scolor
    scr[y:y + h, x:x + w][m] = color


def erase_glyphs(scr, x0, y0, x1, y1):
    """White out black text pixels only, leaving box borders untouched."""
    r = scr[y0:y1 + 1, x0:x1 + 1]
    r[r == 0] = 15


def patch(scr, palette, dx0, dy0, dx1, dy1, sx, sy, feather=4, ft=None, fl=None, fr=None, fb=None,
          force=None):
    """Copy a source rect over the destination with per-edge feathered blending.

    force: optional bool mask in destination coordinates; alpha is 1 there so
    old glyph pixels are always replaced fully, even inside the feather band.
    """
    pal = np.array(palette, dtype=np.float32)
    ft = feather if ft is None else ft
    fl = feather if fl is None else fl
    fr = feather if fr is None else fr
    fb = feather if fb is None else fb
    h, w = dy1 - dy0 + 1, dx1 - dx0 + 1
    src = pal[scr[sy:sy + h, sx:sx + w]]
    dst = pal[scr[dy0:dy1 + 1, dx0:dx1 + 1]]
    ax = np.ones(w)
    ay = np.ones(h)
    for i in range(fl):
        ax[i] = (i + 1) / (fl + 1)
    for i in range(fr):
        ax[w - 1 - i] = (i + 1) / (fr + 1)
    for i in range(ft):
        ay[i] = (i + 1) / (ft + 1)
    for i in range(fb):
        ay[h - 1 - i] = (i + 1) / (fb + 1)
    alpha = np.outer(ay, ax)
    if force is not None:
        alpha = alpha.copy()
        alpha[force[dy0:dy1 + 1, dx0:dx1 + 1]] = 1
    alpha = alpha[:, :, None]
    mixed = dst * (1 - alpha) + src * alpha
    d = ((mixed[:, :, None, :] - pal[None, None, :, :]) ** 2).sum(axis=3)
    scr[dy0:dy1 + 1, dx0:dx1 + 1] = d.argmin(axis=2).astype(np.uint8)


def inpaint(scr, mask, palette, rounds=300):
    """Diffuse masked pixels in RGB, then snap back to palette indices."""
    pal = np.array(palette, dtype=np.float32)
    rgb = pal[scr]
    a = rgb.astype(np.float32)
    m = mask.copy()
    for _ in range(rounds):
        up = np.roll(a, 1, 0); up[0] = a[0]
        dn = np.roll(a, -1, 0); dn[-1] = a[-1]
        lf = np.roll(a, 1, 1); lf[:, 0] = a[:, 0]
        rt = np.roll(a, -1, 1); rt[:, -1] = a[:, -1]
        a[m] = (up[m] + dn[m] + lf[m] + rt[m]) / 4
    d = ((a[mask][:, None, :] - pal[None, :, :]) ** 2).sum(axis=2)
    scr[mask] = d.argmin(axis=1).astype(np.uint8)


def save(scr, palette, path, scale=2):
    rgb = np.array(palette, dtype=np.uint8)[scr]
    im = Image.fromarray(rgb)
    if scale != 1:
        im = im.resize((640 * scale, 400 * scale), Image.NEAREST)
    im.save(path)


def top_banner(scr, pal, texts=None):
    # 提示行原有白字和下方倒影一并覆盖；字形像素强制全替换，纹理边缘做羽化
    force = np.zeros_like(scr, dtype=bool)
    m = scr[44:62, 55:336] == 15
    for _ in range(2):
        d = m.copy()
        d[1:] |= m[:-1]; d[:-1] |= m[1:]; d[:, 1:] |= m[:, :-1]; d[:, :-1] |= m[:, 1:]
        m = d
    force[44:62, 55:336] = m
    patch(scr, pal, 55, 44, 335, 80, 345, 44, ft=4, fl=2, fr=6, fb=6, force=force)
    t = texts or UI['nameent1']
    draw_text(scr, 62, 44, t['banner'], color=15, shadow=(1, 2, 13))

    # 框内白底 x123..164 / x331..372，黑字只在其内部清除
    erase_glyphs(scr, 123, 96, 164, 111)
    draw_text(scr, 128, 96, t['surname'], color=0)
    erase_glyphs(scr, 331, 96, 372, 111)
    draw_text(scr, 336, 96, t['given'], color=0)


def nameent1():
    scr, pal = load('nameent1')
    top_banner(scr, pal)

    t = UI['nameent1']
    erase_glyphs(scr, 446, 272, 512, 287)
    draw_text(scr, 448, 272, t['surnameBtn'], color=0)
    erase_glyphs(scr, 542, 272, 608, 287)
    draw_text(scr, 544, 272, t['givenBtn'], color=0)
    erase_glyphs(scr, 574, 304, 609, 319)
    draw_text(scr, 576, 304, t['ok'], color=0)

    save(scr, pal, OUT / 'nameent1_cn.png')


def nameent2():
    scr, pal = load('nameent2')
    top_banner(scr, pal)
    # 抹掉原文字笔画，并连带抹掉下方约 13px 处的倒影副本
    y0, y1, x0, x1 = 148, 174, 208, 430
    m = (scr[y0:y1 + 1, x0:x1 + 1] == 1)
    for _ in range(3):
        d = m.copy()
        d[1:] |= m[:-1]; d[:-1] |= m[1:]; d[:, 1:] |= m[:, :-1]; d[:, :-1] |= m[:, 1:]
        m = d
    mask = np.zeros_like(scr, dtype=bool)
    for dy, dx in ((0, 0), (13, 1)):
        part = np.zeros_like(mask)
        part[y0 + dy:y1 + 1 + dy, x0 + dx:x1 + 1 + dx] = m
        mask |= part
    inpaint(scr, mask, pal, rounds=500)
    t = UI['nameent2']
    draw_text(scr, 256, 152, t['question'], color=1, outline=3)

    erase_glyphs(scr, 242, 190, 273, 208)
    draw_text(scr, 241, 192, t['ok'], color=0)
    erase_glyphs(scr, 340, 190, 422, 208)
    draw_text(scr, 365, 192, t['cancel'], color=0)

    save(scr, pal, OUT / 'nameent2_cn.png')


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    nameent1()
    nameent2()
    print('saved to', OUT)

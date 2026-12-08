"""Render game.txt onto the clean GAME.ECG (fiction disclaimer page).

Three lines, white (index 15) on blue (index 12), centered at x=320,
ink tops 157/188/221. Output is equal-length to the original member
(2,296 B) so it can be injected in place.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from ecg_codec import decode_ecg, encode_ecg_slim, image_to_screen, screen_to_image

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / 'assets' / 'game.base.ecg'
TEXT = ROOT / 'game.txt'
OUT = ROOT / 'build' / 'game.ecg'
PREVIEW = ROOT / 'preview' / 'game_cn.png'
FONT = '/usr/share/fonts/opentype/source-han-cjk/SourceHanSansSC-Medium.otf'
SIZE = 23
TOPS = [157, 188, 221]
CX, BG, FG = 320, 12, 15
W, H = 640, 400
LIMIT = 2296 - 0x38  # max bitstream bytes for the 2,296 B member


def render(lines):
    if len(lines) != len(TOPS):
        sys.exit(f'game.txt must have exactly {len(TOPS)} lines')
    font = ImageFont.truetype(FONT, SIZE)
    scr = np.full((H, W), BG, np.uint8)
    for txt, top in zip(lines, TOPS):
        mask = Image.new('L', (W, SIZE * 3), 0)
        ImageDraw.Draw(mask).text((0, SIZE), txt, font=font, fill=255)
        ink = np.array(mask) > 128
        ys, xs = np.nonzero(ink)
        if not len(ys):
            continue
        crop = ink[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        h, w = crop.shape
        x0 = CX - w // 2
        scr[top:top + h, x0:x0 + w][crop] = FG
    return scr


def main():
    lines = [l.rstrip('\n') for l in TEXT.read_text('utf-8').splitlines() if l.strip()]
    scr = render(lines)
    image = screen_to_image(scr.ravel().tobytes())
    ecg = encode_ecg_slim(image, BASE.read_bytes())
    if len(ecg) - 0x38 > LIMIT:
        sys.exit(f'bitstream {len(ecg) - 0x38} B exceeds {LIMIT} B; shorten game.txt')
    ecg += b'\0' * (2296 - len(ecg))
    assert decode_ecg(ecg) == image
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_bytes(ecg)
    pal = [tuple(BASE.read_bytes()[8 + i * 3:8 + i * 3 + 3]) for i in range(16)]
    PREVIEW.parent.mkdir(exist_ok=True)
    Image.fromarray(np.array([[pal[c] for c in row] for row in scr], np.uint8)).save(PREVIEW)
    print(f'wrote {OUT} ({len(ecg)} B, {len(lines)} lines)')
    print(f'wrote {PREVIEW}')


if __name__ == '__main__':
    main()

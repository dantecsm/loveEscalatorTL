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
from variant import font_spec, resolve_variant, ui_text, variant_from_argv

ROOT = Path(__file__).resolve().parent.parent
VARIANT = resolve_variant(variant_from_argv())
UI = ui_text(VARIANT['key'])
BASE = ROOT / 'assets' / 'game.base.ecg'
TEXT = ROOT / 'game.txt'
OUT = ROOT / 'build' / VARIANT['key'] / 'game.ecg'
PREVIEW = ROOT / 'preview' / VARIANT['key'] / 'game_cn.png'
FONT_SPEC = font_spec(VARIANT, 'game')
FONT = FONT_SPEC['path']
SIZE = FONT_SPEC.get('size', 23)
TOPS = [157, 188, 221]
CX, BG, FG = 320, 12, 15
W, H = 640, 400
LIMIT = 2296 - 0x38  # max bitstream bytes for the 2,296 B member


def render(lines):
    if len(lines) != len(TOPS):
        sys.exit(f'画面文案必须正好 {len(TOPS)} 行')
    font = ImageFont.truetype(FONT, SIZE, index=FONT_SPEC.get('index', 0))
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
    lines = list(UI['game'])
    if VARIANT['key'] == 'zh-Hans' and TEXT.exists():
        ref = [l.rstrip('\n') for l in TEXT.read_text('utf-8').splitlines() if l.strip()]
        if ref != lines:
            sys.exit('game.txt 与 assets/ui_text.json 的 zh-Hans 文案不一致，请同步')
    scr = render(lines)
    image = screen_to_image(scr.ravel().tobytes())
    ecg = encode_ecg_slim(image, BASE.read_bytes())
    if len(ecg) - 0x38 > LIMIT:
        sys.exit(f'bitstream {len(ecg) - 0x38} B exceeds {LIMIT} B; shorten game.txt')
    ecg += b'\0' * (2296 - len(ecg))
    assert decode_ecg(ecg) == image
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(ecg)
    pal = [tuple(BASE.read_bytes()[8 + i * 3:8 + i * 3 + 3]) for i in range(16)]
    PREVIEW.parent.mkdir(exist_ok=True)
    Image.fromarray(np.array([[pal[c] for c in row] for row in scr], np.uint8)).save(PREVIEW)
    print(f'wrote {OUT} ({len(ecg)} B, {len(lines)} lines)')
    print(f'wrote {PREVIEW}')


if __name__ == '__main__':
    main()

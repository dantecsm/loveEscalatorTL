"""Render staff.txt onto the clean BOOTMENU.ECG (unsigned base) and re-encode.

The signature is bottom-left, 4+ lines, DejaVu Sans Bold 17px, pure black
(index 0), no outline. Output is equal-length to the original member
(109,584 B) so it can be injected in place.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from ecg_codec import decode_ecg, encode_ecg_slim, image_to_screen, screen_to_image
from variant import resolve_variant, variant_from_argv

ROOT = Path(__file__).resolve().parent.parent
VARIANT = resolve_variant(variant_from_argv())
BASE = ROOT / 'assets' / 'bootmenu.base.ecg'
STAFF = ROOT / 'staff.txt'
OUT = ROOT / 'build' / VARIANT['key'] / 'bootmenu.ecg'
SIZE = 17
X0 = 6
W, H = 640, 400
HEADER = 0x38  # ECG 文件头长度（调色板之前）
LIMIT = 109584 - HEADER  # max bitstream bytes for the 109,584 B member


def render(lines):
    scr = np.frombuffer(image_to_screen(decode_ecg(BASE.read_bytes())),
                        np.uint8).reshape(H, W)
    font = ImageFont.truetype(
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', SIZE)
    mask = Image.new('L', (W, H), 0)
    dr = ImageDraw.Draw(mask)
    top0 = H - 2 - len(lines) * (SIZE + 2)
    for i, ln in enumerate(lines):
        dr.text((X0, top0 + i * (SIZE + 2)), ln, font=font, fill=255)
    m = np.array(mask)
    scr = scr.copy()
    scr[m >= 128] = 0
    return screen_to_image(scr.ravel().tobytes())


def main():
    lines = [l.rstrip('\n') for l in STAFF.read_text('utf-8').splitlines() if l.strip()]
    image = render(lines)
    ecg = encode_ecg_slim(image, BASE.read_bytes())
    bitstream = len(ecg) - HEADER
    if bitstream > LIMIT:
        sys.exit(f'bitstream {bitstream} B exceeds {LIMIT} B; shorten staff.txt')
    ecg += b'\0' * (109584 - len(ecg))
    assert decode_ecg(ecg) == image
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(ecg)
    print(f'wrote {OUT} ({len(ecg)} B, {len(lines)} lines)')


if __name__ == '__main__':
    main()

"""Render the engine's 4-bitplane dump to a PNG.

Input is the 128000-byte dump of the four EGA planes (B/R/G/E, 0x7d00 each)
as the decoder leaves them; the palette is read from the ECG header.

Usage: python3 tools/render_planes.py <source.ecg> <planes.bin> <out.png>
"""

import sys

import numpy as np
from PIL import Image

W, H = 640, 400
PLANE = 0x7D00


def main():
    ecg, planes_path, out = sys.argv[1:4]
    hdr = open(ecg, 'rb').read(0x38)
    pal = hdr[8:8 + 48]
    colors = [tuple(pal[3 * i:3 * i + 3]) for i in range(16)]
    p = np.frombuffer(open(planes_path, 'rb').read(), np.uint8)[:4 * PLANE]
    planes = p.reshape(4, PLANE)
    scr = np.zeros((H, W), np.uint8)
    for y in range(H):
        base = y * 80
        for x in range(W):
            o = base + (x >> 3)
            bit = 7 - (x & 7)
            idx = 0
            for k in range(4):
                idx |= ((planes[k][o] >> bit) & 1) << k
            scr[y, x] = idx
    Image.fromarray(np.array(colors, np.uint8)[scr]).save(out)
    print(f'wrote {out}')


if __name__ == '__main__':
    main()

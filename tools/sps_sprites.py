"""Dump NAMEENT.SPS tail sprites (hover buttons) as PNG + ASCII for inspection."""

import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'preview'
SPS = ROOT / 'ear_cn' / 'nameent.sps'


def load_records(d):
    ptrs = struct.unpack('<451I', d[4:4 + 451 * 4])
    recs = []
    for r in range(448):
        recs.append(d[ptrs[r]:ptrs[r + 1]])
    recs.append(d[ptrs[448]:])
    return recs


def decode(blk):
    w8, h8 = blk[0], blk[1]
    W, H = w8 * 8, h8 * 8
    body = blk[6:]
    img = np.full((H, W), -1, dtype=np.int16)
    k = 0
    for band in range(h8):
        if band > 0:
            k += 2
        for g in range(w8):
            for yy in range(8):
                M, B, R, G, E = body[k:k + 5]
                k += 5
                for b in range(8):
                    bit = 7 - b
                    if (M >> bit) & 1:
                        continue
                    img[band * 8 + yy, g * 8 + b] = ((B >> bit) & 1) | (((R >> bit) & 1) << 1) | \
                        (((G >> bit) & 1) << 2) | (((E >> bit) & 1) << 3)
    return img


def encode(img):
    H, W = img.shape
    h8, w8 = H // 8, W // 8
    out = bytearray([w8, h8, 0, 0, 0, w8])
    for band in range(h8):
        if band > 0:
            out += bytes([0, w8])
        for g in range(w8):
            for yy in range(8):
                M = B = R = G = E = 0
                for b in range(8):
                    v = img[band * 8 + yy, g * 8 + b]
                    nb = 7 - b
                    if v < 0:
                        M |= 1 << nb
                    else:
                        B |= (v & 1) << nb
                        R |= ((v >> 1) & 1) << nb
                        G |= ((v >> 2) & 1) << nb
                        E |= ((v >> 3) & 1) << nb
                out += bytes([M, B, R, G, E])
    return bytes(out)


PAL = [(0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0),
       (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 204), (0, 0, 0), (255, 255, 255)]


def save(img, path, scale=6):
    h, w = img.shape
    rgb = np.zeros((h, w, 3), dtype=np.uint8)
    for i, c in enumerate(PAL):
        rgb[img == i] = c
    rgb[img < 0] = (128, 128, 128)
    Image.fromarray(rgb).resize((w * scale, h * scale), Image.NEAREST).save(path)


def ascii_dump(img):
    chars = {-1: '.', 0: 'K', 13: 'B', 15: 'W'}
    out = []
    for row in img:
        out.append(''.join(chars.get(int(v), '?') for v in row))
    return '\n'.join(out)


def main():
    d = SPS.read_bytes()
    recs = load_records(d)
    OUT.mkdir(exist_ok=True)
    targets = [int(a) for a in sys.argv[1:]] or [443, 444, 445, 446, 447, 448]
    for r in targets:
        blk = recs[r]
        img = decode(blk)
        save(img, OUT / f'sps_rec{r}.png')
        print(f'--- rec{r} ({len(blk)} B, {img.shape[1]}x{img.shape[0]}) ---')
        vals, cnt = np.unique(img, return_counts=True)
        print('colors:', dict(zip(vals.tolist(), cnt.tolist())))
        print(ascii_dump(img))


if __name__ == '__main__':
    main()

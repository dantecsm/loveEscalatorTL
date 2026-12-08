"""Patch NAMEENT.SPS hover/button sprites in place (same record sizes).

rec444 (80x16) 名字入力 -> 姓氏输入   (left button hover, blue plate white text)
rec445 (80x16) 名前入力 -> 名字输入   (right button hover)
rec447 (112x32) black OK -> black 决定 (focused OK button)
rec448 (112x32) black CANCEL -> black 取消 (focused CANCEL button)
"""

import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sps_sprites import load_records, decode, encode
from nameent_preview import text_mask
from ecg_codec import decode_ecg, image_to_screen
from variant import resolve_variant, ui_text, variant_from_argv

ROOT = Path(__file__).resolve().parent.parent
VARIANT = resolve_variant(variant_from_argv())
UI = ui_text(VARIANT['key'])
BUILD = ROOT / 'build' / VARIANT['key']
SPS = ROOT / 'ear_jp' / 'nameent.sps'
OUT = ROOT / 'preview' / VARIANT['key']

BLUE, WHITE, BLACK = 13, 15, 0


def label_sprite(text):
    """80x16 blue plate, white text; canvas pasted at (8,0) == art text position."""
    img = np.full((16, 80), BLUE, dtype=np.int16)
    m = text_mask(text)  # 24 x 72
    sub = img[0:16, 8:80]
    sub[m[0:16, :72]] = WHITE
    return img


def button_sprite(orig, text, plate_x0, plate_x1, canvas_x, canvas_y):
    img = orig.copy()
    reg = img[0:28, plate_x0:plate_x1 + 1]
    reg[reg == WHITE] = BLACK
    m = text_mask(text)[0:24, :40]
    sub = img[canvas_y:canvas_y + 24, canvas_x:canvas_x + 40]
    h = min(sub.shape[0], m.shape[0])
    sub[0:h][m[0:h]] = WHITE
    return img


def build():
    d = SPS.read_bytes()
    recs = load_records(d)
    ptrs = struct.unpack('<451I', d[4:4 + 451 * 4])

    t = UI['sps']
    new = {
        444: label_sprite(t['surnameBtn']),
        445: label_sprite(t['givenBtn']),
        447: button_sprite(decode(recs[447]), t['ok'], 4, 107, 41, 8),
        448: button_sprite(decode(recs[448]), t['cancel'], 0, 107, 39, 8),
    }
    out = bytearray(d)
    for r, img in new.items():
        blk = recs[r]
        nb = blk[:6] + encode(img)[6:]
        assert len(nb) == len(blk), (r, len(nb), len(blk))
        start = ptrs[r]
        out[start:start + len(blk)] = nb
    assert len(out) == len(d)
    return bytes(out), recs, new


def save_sprite(img, path, scale=6):
    pal = np.array([(0, 0, 0)] * 16, dtype=np.uint8)
    pal[13] = (47, 79, 207)
    pal[15] = (255, 255, 255)
    rgb = np.zeros((*img.shape, 3), dtype=np.uint8)
    rgb[img < 0] = (128, 128, 128)
    for i in range(16):
        rgb[img == i] = pal[i]
    Image.fromarray(rgb).resize((img.shape[1] * scale, img.shape[0] * scale), Image.NEAREST).save(path)


def save_screen(ecg_path, sprites, path):
    d = ecg_path.read_bytes()
    scr = np.frombuffer(image_to_screen(decode_ecg(d)), dtype=np.uint8).reshape(400, 640).copy()
    for (sx, sy), img in sprites:
        h, w = img.shape
        tgt = scr[sy:sy + h, sx:sx + w]
        tgt[img >= 0] = img[img >= 0]
    pal = [tuple(d[8 + i * 3:8 + i * 3 + 3]) for i in range(16)]
    rgb = np.array(pal, dtype=np.uint8)[scr]
    Image.fromarray(rgb).resize((1280, 800), Image.NEAREST).save(path)


def main():
    data, recs, new = build()
    OUT.mkdir(parents=True, exist_ok=True)
    BUILD.mkdir(parents=True, exist_ok=True)
    for r, img in new.items():
        save_sprite(img, OUT / f'sps_new_{r}.png')
    save_screen(BUILD / 'nameent1.ecg',
                [((440, 272), new[444]), ((536, 272), new[445])],
                OUT / 'hover_sim_nameent1.png')
    save_screen(BUILD / 'nameent2.ecg',
                [((200, 184), new[447]), ((326, 184), new[448])],
                OUT / 'hover_sim_nameent2.png')
    (BUILD / 'nameent.sps.new').write_bytes(data)
    print('built', len(data), 'bytes, diff records:', sorted(new))


if __name__ == '__main__':
    main()

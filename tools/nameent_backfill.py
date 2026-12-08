"""Rebuild nameent1/nameent2 with the approved Chinese text.

Draws on the decoded 640x400 index screen (same code as the previews),
re-encodes with the slim encoder, zero-pads to the original member length,
and verifies the round-trip is pixel-identical.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from ecg_codec import decode_ecg, encode_ecg_slim, image_to_screen, screen_to_image
from nameent_preview import (ROOT, draw_text, erase_glyphs, inpaint, load,
                             patch, save, top_banner)
from variant import resolve_variant, ui_text, variant_from_argv

VARIANT = resolve_variant(variant_from_argv())
UI = ui_text(VARIANT['key'])
BUILD = ROOT / 'build' / VARIANT['key']


def build_nameent1():
    scr, pal = load('nameent1')
    top_banner(scr, pal)
    t = UI['nameent1']
    erase_glyphs(scr, 446, 272, 512, 287)
    draw_text(scr, 448, 272, t['surnameBtn'], color=0)
    erase_glyphs(scr, 542, 272, 608, 287)
    draw_text(scr, 544, 272, t['givenBtn'], color=0)
    erase_glyphs(scr, 574, 304, 609, 319)
    draw_text(scr, 576, 304, t['ok'], color=0)
    return scr, pal


def build_nameent2():
    scr, pal = load('nameent2')
    top_banner(scr, pal)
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
    return scr, pal


def check(scr, data, name):
    roundtrip = np.frombuffer(image_to_screen(decode_ecg(data)), dtype=np.uint8).reshape(400, 640)
    if not np.array_equal(roundtrip, scr):
        diff = int((roundtrip != scr).sum())
        raise SystemExit(f'{name}: round-trip mismatch ({diff} px)')


def rebuild(name, scr, pal):
    original = (ROOT / 'ear_jp' / f'{name}.ecg').read_bytes()
    image = screen_to_image(scr.tobytes())
    data = encode_ecg_slim(image, original)
    stream_len = len(data)
    if stream_len > len(original):
        raise SystemExit(f'{name}: encoded {stream_len} > original {len(original)}')
    data += b'\0' * (len(original) - stream_len)
    check(scr, data, name)
    BUILD.mkdir(parents=True, exist_ok=True)
    (BUILD / f'{name}.ecg').write_bytes(data)
    save(scr, pal, BUILD / f'{name}_cn.png', scale=1)
    print(f'{name}: stream {stream_len} / {len(original)} bytes, round-trip OK')


if __name__ == '__main__':
    rebuild('nameent1', *build_nameent1())
    rebuild('nameent2', *build_nameent2())

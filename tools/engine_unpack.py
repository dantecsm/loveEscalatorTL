"""Unpack EQAP32.EXE (32-bit LE) into the flat image the ECG harness runs.

LE page objects are loaded at their virtual addresses, relocations applied,
then the few DOS/BIOS I/O instructions (out 0x7c/0x7e, int 0x31/0x21) are
NOPed so the decoder can run freestanding on Linux. VA == file offset.

Usage: python3 tools/engine_unpack.py [--out PATH]
"""

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXE = ROOT / 'tools' / 'engine' / 'EQAP32.EXE'
OUT = ROOT / 'build' / 'engine' / 'eqap32_run.bin'

# (file offset, expected original byte) -> 0x90, applies to the relocated image
RUN_PATCHES = [
    (0x1739D, 0xE6), (0x1739E, 0x7C),
    (0x17988, 0xE6), (0x17989, 0x7E), (0x17992, 0xE6), (0x17993, 0x7E),
    (0x17999, 0xE6), (0x1799A, 0x7E), (0x1799D, 0xE6), (0x1799E, 0x7E),
    (0x179AB, 0xE6), (0x179AC, 0x7E), (0x179AF, 0xE6), (0x179B0, 0x7E),
    (0x179B6, 0xE6), (0x179B7, 0x7E), (0x179BA, 0xE6), (0x179BB, 0x7E),
    (0x17AC0, 0xCD), (0x17AC1, 0x31), (0x17AD4, 0xCD), (0x17AD5, 0x31),
    (0x17AE6, 0xCD), (0x17AE7, 0x21), (0x17B05, 0xCD), (0x17B06, 0x21),
]


def unpack(exe):
    at = struct.unpack_from('<I', exe, 0x3C)[0]
    u32 = lambda o: struct.unpack_from('<I', exe, at + o)[0]
    page_size, last = u32(0x28), u32(0x2C)
    obj_tab, nobj, page_tab = at + u32(0x40), u32(0x44), at + u32(0x48)
    fix_pages, fix_recs = at + u32(0x68), at + u32(0x6C)
    data_off, npages = u32(0x80), u32(0x14)

    pages = []
    for k in range(npages):
        b = exe[page_tab + 4 * k:page_tab + 4 * k + 4]
        num = (b[0] << 16) | (b[1] << 8) | b[2]
        pages.append((data_off + (num - 1) * page_size,
                      last if k == npages - 1 else page_size))

    objs = []
    for n in range(nobj):
        vsize, base, _flags, first, count, _ = struct.unpack_from(
            '<6I', exe, obj_tab + 24 * n)
        data = bytearray()
        for p in range(first - 1, first - 1 + count):
            off, size = pages[p]
            data += exe[off:off + size]
            if p != npages - 1:
                data += bytes(page_size - size)
        data = data[:max(vsize, len(data))] + bytes(max(0, vsize - len(data)))
        objs.append(dict(base=base, size=vsize, first=first, count=count, data=data))

    fixups = []
    for n, o in enumerate(objs):
        for p in range(o['count']):
            a, b = struct.unpack_from('<2I', exe, fix_pages + 4 * (o['first'] - 1 + p))
            i = fix_recs + a
            while i < fix_recs + b:
                src, flags = exe[i], exe[i + 1]
                i += 2
                if src & 0x20:
                    cnt = exe[i]
                    i += 1
                else:
                    offs = [struct.unpack_from('<h', exe, i)[0]]
                    i += 2
                if flags & 3 != 0:
                    raise SystemExit('import/entry fixup is not supported')
                if flags & 0x40:
                    tobj = struct.unpack_from('<H', exe, i)[0]
                    i += 2
                else:
                    tobj = exe[i]
                    i += 1
                kind = src & 0x0F
                toff = 0
                if kind != 2:
                    if flags & 0x10:
                        toff = struct.unpack_from('<I', exe, i)[0]
                        i += 4
                    else:
                        toff = struct.unpack_from('<H', exe, i)[0]
                        i += 2
                if src & 0x20:
                    offs = list(struct.unpack_from('<%dh' % cnt, exe, i))
                    i += 2 * cnt
                for s in offs:
                    fixups.append((n, p * page_size + s, kind, tobj - 1, toff))

    img = bytearray(max(o['base'] + len(o['data']) for o in objs))
    for o in objs:
        img[o['base']:o['base'] + len(o['data'])] = o['data']
    for n, off, kind, tobj, toff in fixups:
        addr = objs[n]['base'] + off
        if not 0 <= off <= len(objs[n]['data']) - 4:
            continue
        if kind == 7:
            struct.pack_into('<I', img, addr, objs[tobj]['base'] + toff)
        elif kind == 8:
            struct.pack_into('<i', img, addr, objs[tobj]['base'] + toff - (addr + 4))
    return img


def build(out=OUT):
    img = unpack(EXE.read_bytes())
    for off, old in RUN_PATCHES:
        if img[off] != old:
            raise SystemExit(f'unexpected byte at {off:#x}: {img[off]:#x} != {old:#x}')
        img[off] = 0x90
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(img)
    return out


def ensure():
    if not OUT.exists():
        build()
    return OUT


def main():
    out = OUT
    if '--out' in sys.argv:
        out = Path(sys.argv[sys.argv.index('--out') + 1])
    print(f'wrote {build(out)} ({out.stat().st_size} B)')


if __name__ == '__main__':
    main()

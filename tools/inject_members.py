"""Equal-length, member-only in-place injection into the delivered HDI.

Replaces only BOOTMENU.ECG / NAMEENT.SPS / NAMEENT1.ECG / NAMEENT2.ECG /
GAME.ECG at their fixed physical locations (LOVE.EAR member data is
contiguous from 0x184A00 in this image). Nothing else is touched: no
pack.js, no cluster rearrangement, FAT and directory entries stay as-is.
"""

import hashlib
import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from variant import ensure_output_rom, resolve_variant, variant_from_argv  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
VARIANT = resolve_variant(variant_from_argv())
# 输出 ROM 固定落在 output_rom/；不存在时从 source_rom/ 原版复制
HDI = ensure_output_rom(VARIANT)
EAR_DATA = 0x184A00
BUILD = Path('build') / VARIANT['key']

MEMBERS = [
    ('BOOTMENU.ECG', 3052702, 109584, BUILD / 'bootmenu.ecg'),
    ('NAMEENT.SPS', 14424418, 72760, BUILD / 'nameent.sps.new'),
    ('NAMEENT1.ECG', 14497178, 37333, BUILD / 'nameent1.ecg'),
    ('NAMEENT2.ECG', 14534511, 51352, BUILD / 'nameent2.ecg'),
    ('GAME.ECG', 13526014, 2296, BUILD / 'game.ecg'),
]


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    dry = '--dry-run' in sys.argv
    img = bytearray(HDI.read_bytes())
    out = bytearray(img)
    spans = []
    for name, start, length, rel in MEMBERS:
        data = (ROOT / rel).read_bytes()
        if len(data) != length:
            sys.exit(f'{name}: {len(data)} B != member {length} B')
        off = EAR_DATA + start
        if name.endswith('.ECG') and out[off:off + 4] != b'ZFC\x1a':
            sys.exit(f'{name}: no ZFC magic at {off:#x}')
        out[off:off + length] = data
        spans.append((off, off + length, name))

    changed = sorted({i for i in range(len(img)) if img[i] != out[i]})
    inside = all(any(a <= i < b for a, b, _ in spans) for i in changed) if changed else True
    print(f'diff bytes: {len(changed)}' + (f' ({changed[0]:#x}..{changed[-1]:#x})' if changed else ''))
    if not inside:
        sys.exit('refusing: diff escapes member ranges')
    for a, b, name in spans:
        print(f'  {name}: {a:#x}..{b:#x}')

    if dry or not changed:
        print('dry run, nothing written' if dry else 'already up to date')
        return
    bak = HDI.with_name(f'{HDI.name}.bak.{time.strftime("%Y%m%d-%H%M%S")}')
    shutil.copy2(HDI, bak)
    tmp = HDI.with_name(HDI.name + '.tmp')
    tmp.write_bytes(out)
    os.replace(tmp, HDI)
    print(f'backup: {bak.name}')
    print(f'written {HDI.name} {len(out)} B md5 {md5(out)}')


if __name__ == '__main__':
    main()

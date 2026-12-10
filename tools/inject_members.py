"""Equal-length, member-only in-place injection into the delivered HDI.

Replaces only the 5 image members (BOOTMENU.ECG / NAMEENT.SPS / NAMEENT1.ECG /
NAMEENT2.ECG / GAME.ECG) at their fixed physical locations inside LOVE.EAR
(constants shared with verify_rom.py in tools/ear.py). Nothing else is
touched: no pack.js, no cluster rearrangement, FAT and directory entries
stay as-is.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ear import EAR_DATA, IMAGE_MEMBERS  # noqa: E402
from variant import (  # noqa: E402
    backup_and_write, ensure_output_rom, resolve_variant, variant_from_argv)

ROOT = Path(__file__).resolve().parent.parent
VARIANT = resolve_variant(variant_from_argv())
HDI = ensure_output_rom(VARIANT)
BUILD = Path('build') / VARIANT['key']

# 画面成员 -> build/<变体>/ 里的等长产物
BUILD_FILES = {
    'BOOTMENU.ECG': BUILD / 'bootmenu.ecg',
    'NAMEENT.SPS': BUILD / 'nameent.sps.new',
    'NAMEENT1.ECG': BUILD / 'nameent1.ecg',
    'NAMEENT2.ECG': BUILD / 'nameent2.ecg',
    'GAME.ECG': BUILD / 'game.ecg',
}


def main():
    dry = '--dry-run' in sys.argv
    img = bytearray(HDI.read_bytes())
    out = bytearray(img)
    spans = []
    for name, start, length in IMAGE_MEMBERS:
        rel = BUILD_FILES[name]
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
    backup_and_write(HDI, out)


if __name__ == '__main__':
    main()

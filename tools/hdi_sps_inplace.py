"""In-place NAMEENT.SPS patch in the HDI image (same length, no FAT change).

The EAR member table stores members contiguously at physical 0x184A00+start;
NAMEENT.SPS lives at image offset 0xF46362 (verified against ear_cn copy).
"""

import hashlib
import os
import sys
from pathlib import Path

# [已废弃] 本脚本按「镜像内仍是 ear_cn/nameent.sps」来定位 NAMEENT.SPS；
# 而 npm run inject 已经把镜像里的 NAMEENT.SPS 换成 build/nameent.sps.new，
# find_unique() 只会得到 0 个命中。请改用 tools/inject_members.py
# （等长单成员原地覆盖，见 docs/05）。

ROOT = Path(__file__).resolve().parent.parent
HDI = ROOT / 'output_rom' / 'Love Escalator_CN.zh-Hans.hdi'
OLD = (ROOT / 'ear_cn' / 'nameent.sps').read_bytes()
NEW = (ROOT / 'build' / 'nameent.sps.new').read_bytes()


def find_unique(img, needle):
    hits = []
    i = img.find(needle)
    while i >= 0:
        hits.append(i)
        i = img.find(needle, i + 1)
    assert len(hits) == 1, f'{len(hits)} matches'
    return hits[0]


def main():
    img = HDI.read_bytes()
    assert len(NEW) == len(OLD)
    off = find_unique(img, OLD)
    assert img[off:off + len(OLD)] == OLD
    print('SPS at', hex(off), 'len', len(OLD))

    out = bytearray(img)
    out[off:off + len(OLD)] = NEW

    # only the intended region may differ
    diff = [i for i in range(len(img)) if img[i] != out[i]]
    assert diff and off <= diff[0] and diff[-1] < off + len(OLD)
    print('diff bytes', len(diff), 'range', hex(diff[0]), hex(diff[-1]))

    tmp = HDI.with_suffix('.hdi.tmp')
    tmp.write_bytes(out)
    os.replace(tmp, HDI)
    print('written', HDI.name, len(out), 'md5', hashlib.md5(out).hexdigest())


if __name__ == '__main__':
    main()

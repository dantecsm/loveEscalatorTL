"""LOVE.EAR 归档在 HDI 镜像内的单一事实源。

镜像里 LOVE.EAR 的簇链在文件偏移 0x2000 处跳过一个簇（簇 181 属于 LOVE.BAT）：
文件偏移 <0x2000 映射到 0x182A00，其余映射到 0x184A00；跨 0x2000 的目录项
（k=341，DTSUMMER.ECG）要两侧拼接。ear_read()/ear_members()/member_span()
是这套映射的唯一实现，所有需要读 EAR 成员的工具一律从这里 import，
不要在本工具内复制常量或函数（AGENTS §6：ear_read 要处理 FAT 空洞）。

IMAGE_MEMBERS 是 5 个画面成员（BOOTMENU/NAMEENT/NAMEENT1/NAMEENT2/GAME）
在归档内的 (name, start, length)——inject_members.py 写入、verify_rom.py
校验用的是同一份常量。
"""
import struct
from bisect import bisect_right

EAR_TABLE = 0x182A00
EAR_DATA = 0x184A00
EAR_HOLE = 0x2000

IMAGE_MEMBERS = [
    ('BOOTMENU.ECG', 3052702, 109584),
    ('NAMEENT.SPS', 14424418, 72760),
    ('NAMEENT1.ECG', 14497178, 37333),
    ('NAMEENT2.ECG', 14534511, 51352),
    ('GAME.ECG', 13526014, 2296),
]


def ear_read(img, logical, size):
    """Read `size` bytes at file offset `logical` inside LOVE.EAR."""
    out = bytearray()
    while size > 0:
        if logical < EAR_HOLE:
            take = min(size, EAR_HOLE - logical)
            out += img[EAR_TABLE + logical:EAR_TABLE + logical + take]
        else:
            take = size
            out += img[EAR_DATA + logical:EAR_DATA + logical + take]
        logical += take
        size -= take
    return bytes(out)


def ear_members(img):
    """Parse the 961-entry directory table into {NAME: (start, length)}."""
    count = struct.unpack_from('<I', img, EAR_TABLE)[0]
    members = {}
    for k in range(count):
        raw = ear_read(img, 4 + k * 24, 24)
        name = raw[:16].split(b'\0')[0].decode('latin1')
        start, length = struct.unpack_from('<II', raw, 16)
        members[name.upper()] = (start, length)
    return members


def member_span(start, length):
    """Physical [begin, end) of a member payload inside the image."""
    if start < EAR_HOLE:
        raise SystemExit(f'成员起始偏移 {start:#x} 落在 FAT 空洞之前，未处理')
    off = EAR_DATA + start
    return off, off + length


def _diff_positions(a, b):
    """Yield indices where two byte strings differ (chunked so 31 MB stays cheap)."""
    step = 1 << 20
    for off in range(0, min(len(a), len(b)), step):
        ca = a[off:off + step]
        cb = b[off:off + step]
        if ca == cb:
            continue
        for i, (x, y) in enumerate(zip(ca, cb)):
            if x != y:
                yield off + i


def diff_indices(a, b):
    """List of indices where two images differ."""
    return list(_diff_positions(a, b))


def merge_spans(spans):
    """Merge (begin, end) spans; return (sorted begins, merged spans)."""
    merged = []
    for begin, end in sorted(spans):
        if merged and begin <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((begin, end))
    begins = [x[0] for x in merged]
    return begins, merged


def diff_outside(a, b, allowed):
    """(total, outside) diffs between images; outside = not inside allowed spans."""
    begins, spans = merge_spans(allowed)
    total = 0
    outside = []
    for pos in _diff_positions(a, b):
        total += 1
        j = bisect_right(begins, pos) - 1
        if j < 0 or not (spans[j][0] <= pos < spans[j][1]):
            outside.append(pos)
    return total, outside

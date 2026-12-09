"""校验成品 ROM 是否从 source_rom 原版独立派生且译文已完整写回。

检查两件事：

1. 每份脚本的 ROM 内容与 source_rom 底包原文逐字节一致——新模型下注入器
   只在镜像内已装脚本上等长替换；底包自带上游译文，绝大多数条目本就地存在，
   所以成品脚本应当与底包一致。唯一例外是 STARTUP.EQA（角色名表），它是
   name.js 产物经整成员写回。任何"整份重建写回"都会让别的脚本偏离底包，
   在这里被拒绝（防复发关键，见 docs/10-文本注入崩溃根因与交接.md）；
2. 原版 ROM 与成品 ROM 的差异字节全部落在「5 个画面成员」的允许区间内，
   证明没有把另一个变体的成品当基线、也没有越界改写。

用法：
    python3 tools/verify_rom.py --variant zh-Hans
    python3 tools/verify_rom.py --variant zh-Hant --source source_rom/Love Escalator_CN.hdi
"""
import argparse
import hashlib
import json
import sys
from bisect import bisect_right
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from variant import resolve_variant, rom_paths, variant_from_argv  # noqa: E402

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
    count = int.from_bytes(img[EAR_TABLE:EAR_TABLE + 4], 'little')
    members = {}
    for k in range(count):
        raw = ear_read(img, 4 + k * 24, 24)
        name = raw[:16].split(b'\0')[0].decode('latin1').upper()
        start = int.from_bytes(raw[16:20], 'little')
        length = int.from_bytes(raw[20:24], 'little')
        members[name] = (start, length)
    return members


def member_span(start, length):
    off = EAR_DATA + start
    return off, off + length


def merge_spans(spans):
    merged = []
    for begin, end in sorted(spans):
        if merged and begin <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((begin, end))
    begins = [x[0] for x in merged]
    return begins, merged


def diff_indices(a, b, allowed):
    step = 1 << 20
    begins, spans = allowed
    outside = []
    total = 0
    for off in range(0, min(len(a), len(b)), step):
        ca = a[off:off + step]
        cb = b[off:off + step]
        if ca == cb:
            continue
        for i, (x, y) in enumerate(zip(ca, cb)):
            if x == y:
                continue
            total += 1
            pos = off + i
            j = bisect_right(begins, pos) - 1
            if j < 0 or not (spans[j][0] <= pos < spans[j][1]):
                outside.append(pos)
    return total, outside


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variant', default=None, help='变体名，默认取 VARIANT 或 zh-Hans')
    ap.add_argument('--source', default='source_rom/Love Escalator_CN.hdi',
                    help='原版 ROM（相对项目根或绝对路径）')
    ap.add_argument('--output', default=None, help='成品 ROM，默认取 variant.json 的 hdi')
    ap.add_argument('--build-dir', default=None,
                    help='重建脚本目录，默认 build/ear_<变体>')
    args = ap.parse_args()

    variant = resolve_variant(args.variant or variant_from_argv())
    _, default_output = rom_paths(variant)
    source = Path(args.source)
    if not source.is_absolute():
        source = ROOT / source
    output = Path(args.output) if args.output else default_output
    if not output.is_absolute():
        output = ROOT / output
    build_dir = Path(args.build_dir) if args.build_dir else ROOT / 'build' / ('ear_' + variant['key'])
    if not build_dir.is_absolute():
        build_dir = ROOT / build_dir

    for path in (source, output, build_dir):
        if not path.exists():
            raise SystemExit(f'缺少路径：{path}')

    src = source.read_bytes()
    img = output.read_bytes()
    if len(src) != len(img):
        raise SystemExit(f'长度不一致：source {len(src)} B != output {len(img)} B')

    members = ear_members(img)
    src_members = ear_members(src)
    image_names = {name for name, _, _ in IMAGE_MEMBERS}
    built = sorted(p for p in build_dir.iterdir() if p.is_file())
    # STARTUP.EQA 是唯一合法的整成员写回：name.js 产物（繁体名字表）由
    # inject_text.py 写回；其余脚本必须等于底包原文（注入器只在镜像内做等长替换）。
    name_src = ROOT / 'build' / variant['key'] / 'startup.eqa'
    name_bytes = name_src.read_bytes() if name_src.exists() else None
    missing = []
    mismatched = []
    spans = []
    checked = 0
    for path in built:
        name = path.name.upper()
        member = members.get(name)
        # 5 个画面成员由 build/<变体>/ 的素材覆盖，本来就不等于 ear_jp 原版；
        # 它们只参与下面的差异区间校验，不参与脚本逐字节比对。
        if name in image_names:
            continue
        if member is None:
            missing.append(name)
            continue
        checked += 1
        begin, end = member_span(*member)
        actual = img[begin:end]
        # 期望值一律取 source_rom 底包原文——这是"脚本零改动"模型的硬要求：
        # 任何整份重建写回都会让脚本偏离底包，在这里被拒绝（防复发关键）。
        # 仅 STARTUP.EQA 例外，允许等于 name.js 产物。
        baseline = src_members.get(name)
        baseline_bytes = (src[EAR_DATA + baseline[0]:EAR_DATA + baseline[0] + baseline[1]]
                          if baseline else None)
        expected = baseline_bytes
        if name == 'STARTUP.EQA' and name_bytes is not None:
            expected = name_bytes
        if expected is None or actual != expected:
            mismatched.append((name, len(expected) if expected else -1, len(actual)))
            continue
        spans.append((begin, end))

    for name, start, length in IMAGE_MEMBERS:
        spans.append((EAR_DATA + start, EAR_DATA + start + length))

    allowed = merge_spans(spans)
    total, outside = diff_indices(src, img, allowed)

    print(f'变体：{variant["key"]}')
    print(f'  原版：{source}  {len(src)} B  md5 {hashlib.md5(src).hexdigest()}')
    print(f'  成品：{output}  {len(img)} B  md5 {hashlib.md5(img).hexdigest()}')
    print(f'  重建脚本：{checked} 份待比对，LOVE.EAR 成员匹配 '
          f'{checked - len(missing) - len(mismatched)} 份；另跳过 {len(image_names)} 个画面成员')
    print(f'  原版→成品差异字节：{total}，允许区间外：{len(outside)}')
    if missing:
        print('  ROM 中找不到以下重建脚本：', ', '.join(missing[:12]))
    if mismatched:
        print('  以下脚本与 ROM 内容不一致：', mismatched[:12])
    if outside:
        print('  越界差异前几处：', [hex(x) for x in outside[:8]])
    if missing or mismatched or outside:
        raise SystemExit(1)
    print('VERIFY_OK: 成品从原版独立派生，脚本与底包逐字节一致（除名字表），差异未越界')


if __name__ == '__main__':
    main()

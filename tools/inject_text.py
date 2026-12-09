"""Patch changed text entries in the HDI's .EQA scripts (equal length, in place).

SAFETY (see docs/10-文本注入崩溃根因与交接.md): the .EQA scripts installed in
the image are NOT the same build as ear_jp (61 of 63 differ byte-for-byte).
We therefore NEVER rebuild a script and NEVER whole-member-overwrite one.
Each entry is patched in place by locating a payload inside the INSTALLED
member and replacing an equal-length slice.  If the payload cannot be located,
the entry is SKIPPED (the installed translation is kept): never guessed, never
rebuilt.  startIdx/addr are ONLY anchors to disambiguate multiple hits -- they
are NEVER used as write offsets.

Locating a slot
---------------
Baseline payloads to search for: build/text_applied.<variant>.json (entries
this tool wrote before) -> the git HEAD table.  Old payload first, then the
new payload (a no-op that advances the cursor).  Unequal-length candidates are
never substituted; every real replacement asserts len(new) == len(old).
An ambiguous payload aborts instead of silently patching the wrong slot.

The character-name table (STARTUP.EQA) is the one intentional whole-member
write, from build/<variant>/startup.eqa (output of name.js).
"""

import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from variant import ensure_output_rom, resolve_variant, variant_from_argv  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
VARIANT = resolve_variant(variant_from_argv())
VARIANT_KEY = VARIANT['key']
# 输出 ROM 固定落在 output_rom/；不存在时从 source_rom/ 原版复制
HDI = ensure_output_rom(VARIANT)
APPLIED = ROOT / 'build' / ('text_applied.' + VARIANT_KEY + '.json')
NAME_SRC = ROOT / 'build' / VARIANT_KEY / 'startup.eqa'
NAME_SCRIPT = 'startup.eqa'
# 新文本来自变体自己的表；旧文本（镜像里当前装的那一版）来自基线表的 HEAD。
# source_rom 是自带上游中文译本的底包，baseline=null；prepare_rom --fresh 会清空
# 本变体的 text_applied 状态。镜像里装的就是中文，绝大多数新载荷能直接找到
# （no-op）；找不到的条目一律保留底包原文并记入 skipped，绝不整份重建脚本
# （ear_jp 与镜像内脚本 61/63 不配套，整份写回会破坏控制码导致崩溃，见 docs/10）。
# 槽位 -> (变体表, 基线表或 None)。
_BASELINE = VARIANT.get('baseline')
SLOTS = []
for _slot in ('table', 'table2'):
    _table = VARIANT[_slot]
    if _BASELINE is None:
        _base = None
    elif isinstance(_BASELINE, dict):
        _base = _BASELINE.get(_slot, _table)
    else:
        _base = _BASELINE
    SLOTS.append((_slot, _table, _base))
EAR_TABLE = 0x182A00
EAR_DATA = 0x184A00
EAR_HOLE = 0x2000   # 簇链在文件偏移 0x2000 处跳过一个簇（簇 181 属于 LOVE.BAT）
# 锚点与实际落位的最大允许偏差。实测镜像内 15,259 条唯一命中的条目里
# 99.8% 偏差 <= 4 B；偏差过大说明脚本布局已经漂远，或者这一串只是碰巧
# 出现在别处，此时必须中止而不是猜。
TOLERANCE = 64


def load_json(path):
    return json.loads(path.read_text('utf-8'))


_HEAD_CACHE = {}


def head_table(name):
    """基线表的 HEAD 版本（无基线或 git 仓库缺失时返回空表）。"""
    if not name:
        return {}
    if name in _HEAD_CACHE:
        return _HEAD_CACHE[name]
    try:
        raw = subprocess.check_output(['git', 'show', f'HEAD:{name}'], cwd=ROOT)
        data = json.loads(raw)
    except subprocess.CalledProcessError:
        data = {}
    _HEAD_CACHE[name] = data
    return data




def ear_read(img, logical, size):
    """Read `size` bytes at file offset `logical` inside LOVE.EAR.

    The cluster chain is 180 → 182 → … (cluster 181 holds LOVE.BAT), so file
    offsets below 0x2000 map to 0x182A00 and offsets from 0x2000 on map to
    0x184A00.  A record straddling 0x2000 — the table entry k=341,
    DTSUMMER.ECG — has to be stitched from both sides.
    """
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
        sys.exit(f'成员起始偏移 {start:#x} 落在 FAT 空洞之前，未处理')
    off = EAR_DATA + start
    return off, off + length


def hex_bytes(s):
    return bytes.fromhex(s.replace(' ', ''))


def occurrences(buf, pat):
    hits = []
    i = buf.find(pat)
    while i >= 0:
        hits.append(i)
        i = buf.find(pat, i + 1)
    return hits


def pick(hits, anchor, what, where, strict=True):
    """Choose the occurrence of a payload that belongs to this entry.

    The anchor ONLY disambiguates when a payload matches more than once; it is
    never a write offset (see docs/10 §5).  A single match is unambiguous by
    definition: even when it sits far from the anchor -- startIdx/addr are
    relative to ear_jp and drift from the installed image -- it is the only
    place the payload occurs, so it must be the intended one.

    strict=True  (old-payload replacement, WRITES bytes): multiple matches must
        be pinned by a nearby anchor, else abort rather than guess.
    strict=False (new-payload confirmation, NO-OP): nothing is written, so we
        just take the closest match; ambiguity here cannot corrupt anything.
    """
    if not hits:
        return None
    if len(hits) == 1:
        return hits[0]
    ordered = sorted(hits, key=lambda h: (abs(h - anchor), h)) if anchor is not None else hits
    if not strict:
        return ordered[0]
    if anchor is None:
        sys.exit(f'{where}: {what} 出现 {len(hits)} 次且没有位置锚点，'
                 f'无法确定改哪一处')
    if abs(ordered[0] - anchor) > TOLERANCE:
        sys.exit(f'{where}: {what} 出现 {len(hits)} 次，最近的一处离锚点 {anchor} '
                 f'差 {abs(ordered[0] - anchor)} B（超过 {TOLERANCE} B），'
                 f'不确定是不是这一处')
    if len(ordered) > 1 and abs(ordered[0] - anchor) == abs(ordered[1] - anchor):
        sys.exit(f'{where}: {what} 出现 {len(hits)} 次，锚点 {anchor} 距离相同，'
                 f'无法确定改哪一处')
    return ordered[0]


def anchor_of(item):
    """Where this entry is expected to sit inside the script."""
    start = item.get('startIdx')
    if isinstance(start, int) and start >= 0:
        return start
    addr = item.get('addr')
    if addr is not None:
        try:
            return int(str(addr), 16)
        except ValueError:
            return None
    return None


def base_hex_of(entry):
    """Baseline payload recorded for this entry, if any."""
    if isinstance(entry, dict):
        return entry.get('hex')
    return entry


def diff_indices(a, b):
    """Indices where two images differ (chunked so 31 MB stays cheap)."""
    out = []
    step = 1 << 20
    for off in range(0, len(a), step):
        ca = a[off:off + step]
        cb = b[off:off + step]
        if ca == cb:
            continue
        for i in range(len(ca)):
            if ca[i] != cb[i]:
                out.append(off + i)
    return out


def in_spans(i, spans):
    # spans 不保证按偏移排序，不能提前 return False
    for begin, end in spans:
        if begin <= i < end:
            return True
    return False


def main():
    dry = '--dry-run' in sys.argv
    img = bytearray(HDI.read_bytes())
    out = bytearray(img)
    applied = load_json(APPLIED) if APPLIED.exists() else {}
    written = []          # (table, script, idx, new hex, off) 真正等长替换的条目
    present = []          # (table, script, idx) 新载荷已在镜像里，no-op
    skipped = []          # (where, reason) 定位失败或长度不等，保留镜像原文
    applied_entries = []  # (table, script, idx, new hex, off) 成功后记入 text_applied
    spans = []            # (off, end, script) 发生写入的成员（"是否有改动"用）
    exact_spans = []      # 允许 diff 的精确绝对区间：等长替换段 + 名字表整成员
    missing = []

    members = ear_members(img)

    for slot, table, base in SLOTS:
        head = head_table(base)
        cur = load_json(ROOT / table)
        for script, items in cur.items():
            head_items = head.get(script, [])
            entry_applied = applied.get(table, {}).get(script, {})
            member = members.get(script.upper())
            if member is None:
                missing.append(script)
                continue
            off, end = member_span(*member)
            buf = bytearray(out[off:end])
            orig = bytes(buf)
            cursor = 0

            # 角色名表：name.js 的产物整成员写回（等长）
            if script.lower() == NAME_SCRIPT and NAME_SRC.exists():
                data = NAME_SRC.read_bytes()
                if len(data) != len(buf):
                    sys.exit(f'{script}: name.js 产物 {len(data)} B != 成员 '
                             f'{len(buf)} B（先跑 npm run hex）')
                buf = bytearray(data)
                # 唯一合法的整成员覆盖：名字表。登记整段为允许 diff 区间。
                if bytes(buf) != orig:
                    exact_spans.append((off, end))

            for idx, item in enumerate(items):
                new_hex = item.get('cnHex')
                if not new_hex:
                    continue
                has_head = idx < len(head_items)
                head_hex = head_items[idx].get('cnHex') if has_head else None
                head_cn = head_items[idx].get('cn') if has_head else None
                applied_entry = entry_applied.get(str(idx))
                applied_hex = base_hex_of(applied_entry)
                applied_off = (applied_entry.get('off')
                               if isinstance(applied_entry, dict) else None)
                if not applied_hex and (new_hex == head_hex or
                                        (has_head and item.get('cn') == head_cn)):
                    continue  # unchanged, or only cnHex recomputation
                where = f'{table} {script}[{idx}]'
                new = hex_bytes(new_hex)
                # 锚点优先级：本工具上次写入时记录的落位偏移（最准）> 表里的 startIdx/addr
                anchor = applied_off if applied_off is not None else anchor_of(item)

                # 1) 先按旧载荷定位（可能有多个命中，用锚点消歧）
                old = None
                pos = None
                for cand in (applied_hex, head_hex):
                    if not cand or cand == new_hex:
                        continue
                    cb = hex_bytes(cand)
                    hits = [h for h in occurrences(buf, cb) if h >= cursor]
                    hit = pick(hits, anchor, '旧载荷', where)
                    if hit is None:
                        continue
                    # 等长硬断言：长度不等的候选绝不能替换，否则成员长度漂移、
                    # 2 字节字形错位、控制码被移动——这就是两次崩溃的根因。
                    if len(cb) != len(new):
                        skipped.append((where, f'旧载荷 {len(cb)} B != 新载荷 '
                                               f'{len(new)} B（长度不等，跳过）'))
                        old = None
                        pos = None
                    else:
                        old, pos = cb, hit
                    break

                if old is not None:
                    buf[pos:pos + len(old)] = new
                    cursor = pos + len(new)
                    written.append((table, script, idx, new_hex, pos))
                    applied_entries.append((table, script, idx, new_hex, pos))
                    # 登记这段等长替换的精确绝对区间，供写盘前不变量自检。
                    exact_spans.append((off + pos, off + pos + len(new)))
                    continue

                # 2) 旧载荷不存在：新载荷在脚本里才算"已经写入"（no-op）。
                #    这里不写入任何字节，多命中/锚点远近都无害，宽松取最近处。
                hits = occurrences(buf, new)
                hit = pick(hits, anchor, '新载荷', where, strict=False)
                if hit is None:
                    # 镜像里这一行是另一版译文（或旧载荷已长度不等）。
                    # 绝不整份重建脚本——ear_jp 与镜像内脚本 61/63 不配套，
                    # 整成员写回会破坏控制码。保留镜像原文，记入跳过清单。
                    if not any(w == where for w, _ in skipped):
                        skipped.append((where, '旧载荷与新载荷都不在脚本里，'
                                              '保留镜像原文'))
                    continue
                cursor = hit + len(new)
                present.append((table, script, idx))
                applied_entries.append((table, script, idx, new_hex, hit))

            if bytes(buf) != orig:
                if len(buf) != len(orig):
                    sys.exit(f'{script}: length changed {len(orig)} -> {len(buf)}; '
                             'needs group rebalance, not supported')
                out[off:end] = buf
                spans.append((off, end, script))

    if missing:
        sys.exit('无法在 LOVE.EAR 中定位以下脚本: ' + ', '.join(sorted(set(missing))))

    changed = diff_indices(img, out)
    print(f'written entries: {len(written)}; already present: {len(present)}; '
          f'skipped: {len(skipped)}; diff bytes: {len(changed)}')
    for table, script, idx, _, _ in written:
        print(f'  [写入] {table} {script}[{idx}]')
    for where, why in skipped:
        print(f'  [跳过] {where}: {why}')
    if not spans:
        print('nothing to do')
        return
    # 最后一道防线（运行时不变量自检）：任何字节差异都必须能被解释为
    # 「定位到的等长替换」或「名字表整成员写回」。即使有人误把整份重建兜底
    # 加回来，它产生的 diff 会散布整个脚本、落在这些精确区间之外，被拒绝写盘。
    outside = [i for i in changed if not in_spans(i, exact_spans)]
    if outside:
        print(f'不变量自检失败：越界差异 {len(outside)} 字节，前几个：{outside[:8]}')
        for begin, end in exact_spans[:12]:
            print(f'  允许区间 {begin:#x}..{end:#x}')
        sys.exit('refusing: diff escapes exact equal-length replacement ranges '
                 '(possible whole-script rebuild)')
    if len(out) != len(img):
        sys.exit(f'refusing: image length changed {len(img)} -> {len(out)}')
    if dry:
        print('dry run, nothing written')
        return

    bak = HDI.with_name(f'{HDI.name}.bak.{time.strftime("%Y%m%d-%H%M%S")}')
    shutil.copy2(HDI, bak)
    tmp = HDI.with_name(HDI.name + '.tmp')
    tmp.write_bytes(out)
    os.replace(tmp, HDI)
    for table, script, idx, new_hex, pos in applied_entries:
        applied.setdefault(table, {}).setdefault(script, {})[str(idx)] = {
            'hex': new_hex, 'off': pos}
    APPLIED.parent.mkdir(exist_ok=True)
    APPLIED.write_text(json.dumps(applied, ensure_ascii=False), 'utf-8')
    print(f'backup: {bak.name}')
    print(f'written {HDI.name} {len(out)} B md5 {hashlib.md5(out).hexdigest()}')


if __name__ == '__main__':
    main()

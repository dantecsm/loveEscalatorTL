"""Patch changed text entries in the HDI's .EQA scripts (equal length).

table.json / table2.json only carry cnHex after `npm run hex`.  Rewriting the
whole ear_cn script is unsafe: 56 .EQA files there differ from the installed
set.  This tool locates each changed entry's previous cnHex payload inside the
installed script and replaces only those bytes.

Baseline payloads come from build/text_applied.json (entries patched by this
tool before), falling back to the last git HEAD table for everything else.

Locating the right slot
-----------------------
Every replacement is equal length, so the installed script keeps the byte
layout of the source table and each entry knows where it should sit:
table.json carries `startIdx` (offset inside ear_jp/<script>, written by
cn.js), table2.json carries `addr` (offset inside the script).  When the same
payload occurs several times in one script, the occurrence closest to that
anchor wins and a monotonically increasing cursor keeps entries in file
order.  An ambiguous payload aborts the run instead of silently patching the
wrong slot.

The character-name table (STARTUP.EQA) is written back as a whole member from
build/startup.eqa, the output of name.js.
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

ROOT = Path(__file__).resolve().parent.parent
HDI = ROOT / 'Love Escalator_CN.hdi'
APPLIED = ROOT / 'build' / 'text_applied.json'
NAME_SRC = ROOT / 'build' / 'startup.eqa'
NAME_SCRIPT = 'startup.eqa'
TABLES = ('table.json', 'table2.json')
EAR_TABLE = 0x182A00
EAR_DATA = 0x184A00
EAR_HOLE = 0x2000   # 簇链在文件偏移 0x2000 处跳过一个簇（簇 181 属于 LOVE.BAT）


def load_json(path):
    return json.loads(path.read_text('utf-8'))


def head_table(name):
    try:
        raw = subprocess.check_output(['git', 'show', f'HEAD:{name}'], cwd=ROOT)
    except subprocess.CalledProcessError:
        return {}
    return json.loads(raw)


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


def pick(hits, anchor, what, where):
    """Choose the occurrence of a payload that belongs to this entry."""
    if not hits:
        return None
    if len(hits) == 1:
        return hits[0]
    if anchor is None:
        sys.exit(f'{where}: {what} 出现 {len(hits)} 次且没有位置锚点，'
                 f'无法确定改哪一处')
    ordered = sorted(hits, key=lambda h: (abs(h - anchor), h))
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
    for begin, end in spans:
        if begin <= i < end:
            return True
        if i < begin:
            return False
    return False


def main():
    dry = '--dry-run' in sys.argv
    img = bytearray(HDI.read_bytes())
    out = bytearray(img)
    applied = load_json(APPLIED) if APPLIED.exists() else {}
    patched = []          # (table, script, entry idx, new hex, offset)
    spans = []
    missing = []

    members = ear_members(img)

    for table in TABLES:
        cur = load_json(ROOT / table)
        head = head_table(table)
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
                    old, pos = cb, hit
                    break

                if old is not None:
                    buf[pos:pos + len(old)] = new
                    cursor = pos + len(new)
                    patched.append((table, script, idx, new_hex, pos))
                    continue

                # 2) 旧载荷不存在：新载荷在脚本里才算"已经写入"
                hits = occurrences(buf, new)
                hit = pick(hits, anchor, '新载荷', where)
                if hit is None:
                    sys.exit(f'{where}: 旧载荷不存在，新载荷也不在脚本里'
                             f'（镜像内脚本与基线不一致；提交 table*.json '
                             f'或保留 build/text_applied.json）')
                cursor = hit + len(new)
                patched.append((table, script, idx, new_hex, hit))

            if bytes(buf) != orig:
                if len(buf) != len(orig):
                    sys.exit(f'{script}: length changed {len(orig)} -> {len(buf)}; '
                             'needs group rebalance, not supported')
                out[off:end] = buf
                spans.append((off, end, script))

    if missing:
        sys.exit('无法在 LOVE.EAR 中定位以下脚本: ' + ', '.join(sorted(set(missing))))

    changed = diff_indices(img, out)
    print(f'changed entries: {len(patched)}; diff bytes: {len(changed)}')
    for table, script, idx, _, _ in patched:
        print(f'  {table} {script}[{idx}]')
    if not spans:
        print('nothing to do')
        return
    outside = [i for i in changed if not in_spans(i, [(s, e) for s, e, _ in spans])]
    if outside:
        sys.exit('refusing: diff escapes patched script ranges')
    if dry:
        print('dry run, nothing written')
        return

    bak = HDI.with_name(f'{HDI.name}.bak.{time.strftime("%Y%m%d-%H%M%S")}')
    shutil.copy2(HDI, bak)
    tmp = HDI.with_name(HDI.name + '.tmp')
    tmp.write_bytes(out)
    os.replace(tmp, HDI)
    for table, script, idx, new_hex, pos in patched:
        applied.setdefault(table, {}).setdefault(script, {})[str(idx)] = {
            'hex': new_hex, 'off': pos}
    APPLIED.parent.mkdir(exist_ok=True)
    APPLIED.write_text(json.dumps(applied, ensure_ascii=False), 'utf-8')
    print(f'backup: {bak.name}')
    print(f'written {HDI.name} {len(out)} B md5 {hashlib.md5(out).hexdigest()}')


if __name__ == '__main__':
    main()

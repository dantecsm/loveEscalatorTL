"""由简体表生成繁体表（初始种子），之后由人工维护。

规则：

* 只覆盖「繁体表里当前的 cn 仍等于简体表的 cn」的条目——人工改过的条目不动；
* 转换链：utils/s2t.json 逐字 → utils/tw_chars.json 台标字形 →
  utils/tw_vocab.json 台湾用词（词级替换可能改变长度，会列出来）；
* 再做一次台标体例润色：引号「」/『』、数字全角、女性用「妳」；
* 其它字段（jpHex / addr / startIdx / jp / jpName / minusLen ...）原样保留；
* cnHex 不在这里生成——它由 `npm run hex -- --variant zh-Hant` 按繁体文本重算。

用法：

    python3 tools/make_hant.py                 # 生成/同步（保留人工修改）
    python3 tools/make_hant.py --force         # 覆盖全部（丢弃人工修改）
"""
import copy
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from variant import resolve_variant, variant_from_argv  # noqa: E402
from tw_rules import (NIN_OVERRIDE_SET, apply_chars, apply_vocab,  # noqa: E402
                      polish_digits, polish_nin, polish_quotes)

S2T = json.loads((ROOT / 'utils' / 's2t.json').read_text('utf-8'))
OVERRIDES = json.loads((ROOT / 'utils' / 'variant_overrides.json').read_text('utf-8'))


def to_traditional(text):
    """简体 → 台湾正体：s2t 逐字 → 字级台标字形 → 词级台湾用词。"""
    out = []
    for c in text:
        if c in OVERRIDES:
            out.append(OVERRIDES[c])
        elif c in S2T:
            out.append(S2T[c])
        else:
            out.append(c)
    text = ''.join(out)
    text = apply_chars(text)     # 裏→裡、爲→為、着→著 ……
    text = apply_vocab(text)     # 軟件→軟體、網絡→網路 ……
    return text


def convert_table(src_path, dst_path, force):
    src = json.loads(src_path.read_text('utf-8'))
    fresh = not dst_path.exists()
    if fresh:
        dst = {}
    else:
        dst = json.loads(dst_path.read_text('utf-8'))
    changed = kept = 0
    len_changes = []
    stats = {'quotes': 0, 'digits': 0, 'nin': 0}
    for script, items in src.items():
        if fresh:
            # 首次生成：以简体表为骨架复制一份，人工之后再单独维护
            dst_items = [copy.deepcopy(it) for it in items]
        else:
            dst_items = dst.get(script)
            if dst_items is None:
                dst_items = [copy.deepcopy(it) for it in items]
            elif len(dst_items) != len(items):
                raise SystemExit(
                    f'{script}: 条目数不一致（简 {len(items)} / 繁 {len(dst_items)}），'
                    f'请手工对齐后再同步')
        converted = set()
        for i, item in enumerate(items):
            scn = item.get('cn') or ''
            dcn = dst_items[i].get('cn')
            if not force and dcn is not None and dcn != scn:
                kept += 1          # 人工改过，保持不动
                continue
            tcn = to_traditional(scn)
            if len(tcn) != len(scn):
                # 词级替换可能变长（如 互聯網→網際網路）：.EQA 是定长槽位，
                # 记录下来，交给构建阶段按组内余量校验
                len_changes.append((script, i, len(scn), len(tcn), scn, tcn))
            converted.add(i)
            if dcn == tcn:
                continue
            dst_items[i]['cn'] = tcn
            changed += 1
        # 体例润色：引号「」/『』、数字全角、女性用「妳」（按说话人判断）
        prev_speaker = ''
        for i, item in enumerate(dst_items):
            speaker = item.get('jpName') or ''
            if i in converted:
                cn = item.get('cn') or ''
                cn, q = polish_quotes(cn)
                cn, d = polish_digits(cn)
                cn, n = polish_nin(cn, speaker, prev_speaker,
                                    force=(script, i) in NIN_OVERRIDE_SET)
                item['cn'] = cn
                stats['quotes'] += q
                stats['digits'] += d
                stats['nin'] += n
            if speaker:
                prev_speaker = speaker
        dst[script] = dst_items
    # 与 cn.js 的 JSON.stringify(table, null, 2) 保持一致：不带末尾换行。
    # 否则 make_hant 与 hex 轮流写同一份表，每次构建都会产生一次纯换行差异。
    dst_path.write_text(json.dumps(dst, ensure_ascii=False, indent=2), 'utf-8')
    print(f'{dst_path.name}: 新增/更新 {changed} 条，保留人工修改 {kept} 条')
    print(f'  体例润色：引号 {stats["quotes"]} 处，数字 {stats["digits"]} 个，妳 {stats["nin"]} 处')
    if len_changes:
        print(f'  ⚠ 长度变化的条目 {len(len_changes)} 条（.EQA 定长槽位，构建时按组内余量校验）：')
        for script, i, a, b, scn, tcn in len_changes[:12]:
            print(f'    {script}[{i}] {a}→{b}  {scn[:24]}  =>  {tcn[:28]}')
    return changed, kept


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    force = '--force' in sys.argv
    hans = resolve_variant('zh-Hans')
    hant = resolve_variant('zh-Hant')
    total_changed = total_kept = 0
    for key in ('table', 'table2'):
        src = ROOT / hans[key]
        dst = ROOT / hant[key]
        c, k = convert_table(src, dst, force)
        total_changed += c
        total_kept += k
    print(f'合计：更新 {total_changed} 条，保留人工修改 {total_kept} 条')
    print('提示：繁体表生成后请人工校对人名与多义字，再跑 '
          'npm run hex -- --variant zh-Hant')


if __name__ == '__main__':
    main()

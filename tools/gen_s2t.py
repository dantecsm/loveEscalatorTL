"""[离线生成器] 由 OpenCC 生成 utils/s2t.json（简体 → 繁体 逐字映射）。

只在开发期运行，仓库本身不依赖 OpenCC：
    python3 tools/gen_s2t.py --opencc-path /path/to/opencc-python-reimplemented

覆盖范围：基础码表 utils/JIS_DICT.json 的全部字符 + 两个译文表里出现的全部字符。
约束：
  * 逐字 1:1（转换结果必须是单个字符），不满足的条目保持原样并计数；
  * 同一个字只能有一个映射（重复取首次出现）。
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def collect_chars():
    chars = set()
    for code, ch in json.loads((ROOT / 'utils' / 'JIS_DICT.json').read_text('utf-8')).items():
        chars.add(ch)
    for name in ('table.json', 'table2.json', 'table_zhHant.json', 'table2_zhHant.json'):
        path = ROOT / name
        if not path.exists():
            continue
        table = json.loads(path.read_text('utf-8'))
        for items in table.values():
            for item in items:
                cn = item.get('cn')
                if cn:
                    chars.update(cn)
    return {c for c in chars if len(c) == 1 and ord(c) > 0x2000}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--opencc-path', required=True,
                    help='opencc-python-reimplemented 的解压目录（里面要有 opencc/ 包）')
    ap.add_argument('--out', default=str(ROOT / 'utils' / 's2t.json'))
    args = ap.parse_args()

    sys.path.insert(0, args.opencc_path)
    try:
        import opencc
    except ImportError as exc:
        raise SystemExit(f'导入 opencc 失败：{exc}') from exc
    conv = opencc.OpenCC('s2t')

    chars = collect_chars()
    mapping = {}
    skipped = []
    for ch in sorted(chars):
        out = conv.convert(ch)
        if len(out) != 1:
            skipped.append((ch, out))
            continue
        mapping[ch] = out

    Path(args.out).write_text(json.dumps(mapping, ensure_ascii=False, indent=1), 'utf-8')
    changed = sum(1 for k, v in mapping.items() if k != v)
    print(f'{args.out}: {len(mapping)} 条（{changed} 条与原字不同）')
    if skipped:
        print(f'非 1:1 已跳过 {len(skipped)} 条：{skipped[:10]}')


if __name__ == '__main__':
    main()

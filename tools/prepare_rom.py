"""准备变体的输出 ROM。

ROM 位置约定（项目内固定）：

* `source_rom/` —— 原版 ROM（基线，只读不改）；
* `output_rom/` —— 各变体的成品 ROM。

用法：

    python3 tools/prepare_rom.py --variant zh-Hant          # 输出不存在时从基线复制
    python3 tools/prepare_rom.py --variant zh-Hant --fresh  # 强制用基线覆盖现有输出
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from variant import ensure_output_rom, resolve_variant, rom_paths, variant_from_argv  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variant', default=None)
    ap.add_argument('--fresh', action='store_true', help='用基线覆盖现有输出 ROM')
    args = ap.parse_args()

    variant = resolve_variant(args.variant or variant_from_argv())
    source, output = rom_paths(variant)
    root = Path(__file__).resolve().parent.parent
    print(f"变体 {variant['key']}（{variant.get('label', '')}）")
    print(f"  基线 ROM: {source.relative_to(root)}")
    print(f"  输出 ROM: {output.relative_to(root)}")
    fresh_copy = args.fresh or not output.exists()
    ensure_output_rom(variant, fresh=args.fresh)
    if fresh_copy:
        # 每次从 source_rom/ 原版重新派生，旧中文载荷状态必须一起清掉，
        # 否则注入器会误以为输出 ROM 里已经装过上一版中文。
        applied = root / 'build' / ('text_applied.' + variant['key'] + '.json')
        if applied.exists():
            applied.unlink()
            print(f'  已重置注入状态: {applied.relative_to(root)}')
    print(f'  大小: {output.stat().st_size} B')


if __name__ == '__main__':
    main()

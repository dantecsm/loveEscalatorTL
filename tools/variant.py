"""变体（简/繁）配置：读取项目根目录的 variant.json。"""
import hashlib
import json
import os
import pathlib
import shutil
import sys
import time
from pathlib import Path

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / 'variant.json'
UI_TEXT_PATH = ROOT / 'assets' / 'ui_text.json'
# ROM 位置约定（项目内固定，不随变体改变）：
#   source_rom/ —— 原版 ROM；简/繁两个变体都以此独立派生，只读不改
#   output_rom/ —— 各变体的成品 ROM
SOURCE_DIR = ROOT / 'source_rom'
OUTPUT_DIR = ROOT / 'output_rom'


def load_config():
    return json.loads(CONFIG_PATH.read_text('utf-8'))


def resolve_variant(name=None):
    """返回该变体的配置字典（含 key 字段）。"""
    config = load_config()
    key = name or config['default']
    variants = config['variants']
    if key not in variants:
        raise SystemExit(f"未知变体 {key!r}；可用：{', '.join(variants)}")
    variant = dict(variants[key])
    variant['key'] = key
    return variant


def variant_from_argv(argv=None):
    """从命令行参数 --variant zh-Hant 或环境变量 VARIANT 取变体名。"""
    argv = list(sys.argv[1:] if argv is None else argv)
    for i, a in enumerate(argv):
        if a == '--variant' and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith('--variant='):
            return a.split('=', 1)[1]
    return os.environ.get('VARIANT') or None


def ui_text(variant_key):
    """该变体的画面文案。"""
    data = json.loads(UI_TEXT_PATH.read_text('utf-8'))
    if variant_key not in data:
        raise SystemExit(f"assets/ui_text.json 里没有变体 {variant_key!r}")
    return data[variant_key]


def build_dir(variant_key):
    """该变体的素材目录 build/<variant>/。"""
    return ROOT / 'build' / variant_key


def rom_paths(variant):
    """该变体的 (基线 ROM, 输出 ROM) 绝对路径。

    基线在 variant['source'] 里（相对仓库根目录）；输出固定落在 output_rom/。
    """
    source = ROOT / variant['source'] if variant.get('source') else None
    output = OUTPUT_DIR / variant['hdi']
    return source, output


def ensure_output_rom(variant, fresh=False):
    """准备该变体的输出 ROM。

    输出不存在（或 fresh=True）时从基线复制一份；已存在则原地打补丁（幂等）。
    """
    source, output = rom_paths(variant)
    if fresh or not output.exists():
        if source is None:
            raise SystemExit(f"变体 {variant['key']!r} 没有配置 source（基线 ROM）")
        if not source.exists():
            raise SystemExit(
                f"缺少基线 ROM {source}\n"
                f"（简/繁两个变体的基线都在 source_rom/，互不依赖）")
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, output)
        print(f"已从 {source.relative_to(ROOT)} 准备 {output.relative_to(ROOT)}")
    return output


def backup_and_write(output, data):
    """写 ROM 前备份（AGENTS §3.3）：先复制 .bak.<时间戳>，再经 tmp 原子替换。

    所有会改写成品 ROM 的注入器共用这一个写盘点，保证备份与原子性只有一份实现。
    """
    bak = output.with_name(f'{output.name}.bak.{time.strftime("%Y%m%d-%H%M%S")}')
    shutil.copy2(output, bak)
    tmp = output.with_name(output.name + '.tmp')
    tmp.write_bytes(data)
    os.replace(tmp, output)
    print(f'backup: {bak.name}')
    print(f'written {output.name} {len(data)} B md5 {hashlib.md5(data).hexdigest()}')


def font_spec(variant, slot):
    """变体的画面字体配置：{'path':..., 'index':..., 'size':...}。"""
    spec = (variant.get('fonts') or {}).get(slot)
    if not spec:
        raise SystemExit(
            f"变体 {variant['key']!r} 缺少 fonts.{slot} 配置（variant.json）")
    path = spec['path']
    if not Path(path).exists():
        raise SystemExit(f"字体不存在：{path}（变体 {variant['key']!r}）")
    return spec

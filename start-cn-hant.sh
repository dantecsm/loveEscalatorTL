#!/bin/sh
# 启动 Love Escalator 繁體中文（wxnp21kai）
#
# 用法：
#   ./start-cn-hant.sh                 # 启动繁體中文
#   ./start-cn-hant.sh --fullscreen    # 其余参数转交给模拟器
#
# 资源：
#   镜像  output_rom/Love Escalator_CN.zh-Hant.hdi
#   字体  PC98_TC.bmp（繁体字形画在简体用的同一套 JIS 码位上）
#   配置  .emu-cn/zh-Hant/（与简体版各用各的，可以同时开两个模拟器）
#
# 镜像/字体文件名取自 variant.json 的 zh-Hant 变体，缺文件时按提示先构建：
#   VARIANT=zh-Hant npm run all
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
VARIANT=zh-Hant

# 字体与镜像的文件名都在 variant.json 里，这里只做读取
read_cfg() {
    python3 -c "
import json, sys
cfg = json.load(open('$ROOT/variant.json'))
v = cfg['variants'].get('$VARIANT')
if v is None:
    sys.exit('未知变体 %s；可用：%s' % ('$VARIANT', ', '.join(cfg['variants'])))
print(v['$1'])
"
}

HDI_NAME=$(read_cfg hdi)
FONT_NAME=$(read_cfg font)
# ROM 位置约定：原版在 source_rom/，各变体成品在 output_rom/
HDI="$ROOT/output_rom/$HDI_NAME"
FONT="$ROOT/$FONT_NAME"
BASE="$HOME/.config/wxnp21kai"
# 本变体专用配置目录：避免和另一个变体互相改写镜像路径与字体软链
PROFILE=${EMU_PROFILE:-$ROOT/.emu-cn/zh-Hant}
BIN=${WXNP21KAI_BIN:-wxnp21kai}

[ -f "$HDI" ] || { echo "缺少镜像 $HDI（先跑 VARIANT=zh-Hant npm run all）" >&2; exit 1; }
[ -f "$ROOT/source_rom/Love Escalator_CN.hdi" ] || echo "提示：source_rom/ 里没有原版 ROM，构建时会自动准备" >&2
[ -f "$FONT" ] || { echo "缺少字体 $FONT（繁体变体需先跑 npm run font 生成 PC98_TC.bmp）" >&2; exit 1; }
[ -f "$BASE/wxnp21kai.toml" ] || { echo "缺少基础配置 $BASE/wxnp21kai.toml" >&2; exit 1; }

mkdir -p "$PROFILE"

# 模拟器只按固定文件名在配置文件所在目录找 ROM：
# bios.rom 必需；字体优先加载 font.bmp，失败才退回 font.rom
ln -sf "$FONT" "$PROFILE/font.bmp"
[ -e "$PROFILE/bios.rom" ] || ln -sf "$BASE/bios.rom" "$PROFILE/bios.rom"
[ -e "$PROFILE/font.rom" ] || ln -sf "$BASE/font.rom" "$PROFILE/font.rom"

# 首次从现有配置复制一份专用配置，之后保留模拟器写回的窗口位置等设置
if [ ! -f "$PROFILE/wxnp21kai.toml" ]; then
    cp "$BASE/wxnp21kai.toml" "$PROFILE/wxnp21kai.toml"
fi
sed -i \
    -e '/^fontfile = /d' \
    -e "s|^HDD1FILE = .*|HDD1FILE = '$HDI'|" \
    -e "s|^SCSIHDD0 = .*|SCSIHDD0 = '$HDI'|" \
    "$PROFILE/wxnp21kai.toml"

# 配置里没有 HDD1FILE 行时上面的 sed 会静默失败，这里确认镜像真的写进去了
grep -q "HDD1FILE = '$HDI'" "$PROFILE/wxnp21kai.toml" || {
    echo "配置 $PROFILE/wxnp21kai.toml 里没有 HDD1FILE 行，无法指定镜像 $HDI" >&2
    exit 1
}

echo "繁體中文：镜像 $(basename "$HDI")，字体 $(basename "$FONT")"
: "${DISPLAY:=:0}"
export DISPLAY
exec "$BIN" -c "$PROFILE/wxnp21kai.toml" "$@"

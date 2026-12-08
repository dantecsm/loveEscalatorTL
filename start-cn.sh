#!/bin/sh
# 启动 Love Escalator 中文版：wxnp21kai + 项目根目录 PC98_CN.bmp 字体
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
HDI="$ROOT/Love Escalator_CN.hdi"
FONT="$ROOT/PC98_CN.bmp"
BASE="$HOME/.config/wxnp21kai"
PROFILE="$ROOT/.emu-cn"
BIN=${WXNP21KAI_BIN:-wxnp21kai}

[ -f "$HDI" ] || { echo "缺少 $HDI" >&2; exit 1; }
[ -f "$FONT" ] || { echo "缺少 $FONT" >&2; exit 1; }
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

: "${DISPLAY:=:0}"
export DISPLAY
exec "$BIN" -c "$PROFILE/wxnp21kai.toml"

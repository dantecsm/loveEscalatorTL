#!/bin/sh
# Love Escalator 汉化工程 · 交互式主菜单
#
# 用法：
#   ./menu.sh                        进入交互菜单
#   ./menu.sh build hans|hant|both   构建指定版本
#   ./menu.sh run   hans|hant        启动指定版本模拟器
#   ./menu.sh setup                  一键配置环境
#   ./menu.sh check  [hans|hant|both]  校验（引擎逐字节 + 字库覆盖）
#   ./menu.sh status                 查看当前状态
#
# 两条约定（别踩）：
#   * 简/繁都从 source_rom/ 原版独立派生，互不把对方成品当基线；
#     构建步骤用 rom --fresh 保证每次回到原版起点；
#   * 简繁共用同一套 JIS 码位，繁体字形另配 PC98_TC.bmp；
#     改了字形/用字必须重建字库，否则屏幕上还是旧字形。
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$ROOT"

HANS=zh-Hans
HANT=zh-Hant
C_B=$(printf '\033[1m'); C_D=$(printf '\033[2m'); C_R=$(printf '\033[0m')
C_G=$(printf '\033[32m'); C_Y=$(printf '\033[33m'); C_E=$(printf '\033[31m')

# ------------------------------------------------------------------ 小工具
say()  { printf '%s\n' "$*"; }
info() { printf '  %s\n' "$*"; }
warn() { printf '  %s! %s\n' "$C_Y" "$*" >&2; }
fail() { printf '  %s✗ %s%s\n' "$C_E" "$*" "$C_R" >&2; }
ok()   { printf '  %s✓ %s%s\n' "$C_G" "$*" "$C_R"; }
banner() {
    printf '\n%s%s%s\n' "$C_B" "== $*" "$C_R"
    printf '%s%s%s\n' "$C_D" "--------------------------------------------------" "$C_R"
}

# 跑一步；失败返回非 0（输出直接透传，便于定位问题）
step() {
    _desc=$1; shift
    printf '  %s-> %s%s\n' "$C_B" "$_desc" "$C_R"
    if "$@"; then
        printf '     %s完成%s\n' "$C_G" "$C_R"
        return 0
    fi
    printf '     %s失败%s\n' "$C_E" "$C_R"
    return 1
}

variant_field() {   # variant_field <变体> <字段>
    python3 - "$1" "$2" <<'PY'
import json, sys
cfg = json.load(open('variant.json'))
v = cfg['variants'].get(sys.argv[1])
if v is None:
    sys.exit('未知变体 %s' % sys.argv[1])
print(v.get(sys.argv[2], ''))
PY
}
variant_label() {
    python3 - "$1" <<'PY'
import json, sys
cfg = json.load(open('variant.json'))
print(cfg['variants'][sys.argv[1]].get('label', sys.argv[1]))
PY
}
rom_path()  { printf '%s/output_rom/%s' "$ROOT" "$(variant_field "$1" hdi)"; }
font_path() { printf '%s/%s' "$ROOT" "$(variant_field "$1" font)"; }
base_rom()  { printf '%s/%s' "$ROOT" "$(variant_field "$1" source)"; }
have() { [ -e "$1" ]; }

show_rom() {
    _rom=$(rom_path "$1")
    if have "$_rom"; then
        info "$(variant_label "$1")：$(basename "$_rom")  $(wc -c < "$_rom" | tr -d ' ') B  md5 $(md5sum "$_rom" | cut -d" " -f1)"
    else
        warn "$(variant_label "$1")：镜像不存在（$_rom）"
    fi
}

# ------------------------------------------------------------------ 构建
build_hans() {
    banner "构建简体中文版（$HANS）"
    step "准备输出 ROM（从原版 fresh 复制）" env VARIANT="$HANS" npm run rom -- --fresh || return 1
    step "重算译文码位（hex）" env VARIANT="$HANS" npm run hex || return 1
    step "写回文本（text）" env VARIANT="$HANS" npm run text || return 1
    step "生成画面素材（assets）" env VARIANT="$HANS" npm run assets || return 1
    step "写回图片成员（inject）" env VARIANT="$HANS" npm run inject || return 1
    step "引擎逐字节校验（check）" env VARIANT="$HANS" npm run check || return 1
    step "字库覆盖校验（fontcheck）" env VARIANT="$HANS" npm run fontcheck || return 1
    step "ROM 独立性与脚本完整性（verify）" env VARIANT="$HANS" npm run verify || return 1
    show_rom "$HANS"
}

build_hant() {
    banner "构建繁體中文版（$HANT）"
    # 繁体表：只同步「繁体 cn 仍等于简体 cn」的条目，人工改过的不动
    step "同步繁体译文表（保留人工修改）" npm run hant || return 1
    step "重建繁体码表与字库（font）" env VARIANT="$HANT" npm run font || return 1
    step "准备输出 ROM（从原版 fresh 复制）" env VARIANT="$HANT" npm run rom -- --fresh || return 1
    step "重算译文码位（hex）" env VARIANT="$HANT" npm run hex || return 1
    step "写回文本（text）" env VARIANT="$HANT" npm run text || return 1
    step "生成画面素材（assets）" env VARIANT="$HANT" npm run assets || return 1
    step "写回图片成员（inject）" env VARIANT="$HANT" npm run inject || return 1
    step "引擎逐字节校验（check）" env VARIANT="$HANT" npm run check || return 1
    step "字库覆盖校验（fontcheck）" env VARIANT="$HANT" npm run fontcheck || return 1
    step "ROM 独立性与脚本完整性（verify）" env VARIANT="$HANT" npm run verify || return 1
    show_rom "$HANT"
}

build_both() {
    # 顺序执行只是为了共用一次日志流；两者都从 source_rom/ 独立生成，
    # 没有「先简后繁」的数据依赖。
    build_hans || return 1
    build_hant
}

# ------------------------------------------------------------------ 运行
run_hans() {
    banner "启动简体中文版模拟器"
    [ -f "$(rom_path "$HANS")" ] || { fail "缺少简体镜像，先执行「构建简体中文版」"; return 1; }
    ./start-cn-hans.sh "$@"
}

run_hant() {
    banner "启动繁體中文版模拟器"
    [ -f "$(rom_path "$HANT")" ] || { fail "缺少繁体镜像，先执行「构建繁體中文版」"; return 1; }
    ./start-cn-hant.sh "$@"
}

# ------------------------------------------------------------------ 校验
check_one() {
    banner "校验 $1"
    step "引擎逐字节比对（check）" env VARIANT="$1" npm run check || return 1
    step "字库覆盖校验（fontcheck）" env VARIANT="$1" npm run fontcheck || return 1
    step "ROM 独立性与脚本完整性（verify）" env VARIANT="$1" npm run verify || return 1
}

check_all() {
    check_one "$HANS" || return 1
    check_one "$HANT"
}

# ------------------------------------------------------------------ 环境配置
pkg_for_font() {
    case "$1" in
        */unifont/unifont.ttf)                 echo fonts-unifont ;;
        */wqy/wqy-zenhei.ttc)                  echo fonts-wqy-zenhei ;;
        */source-han-cjk/*)                    echo fonts-adobe-source-han-cjk ;;
        */noto/NotoSansCJK-Regular.ttc)        echo fonts-noto-cjk ;;
        *)                                     echo '' ;;
    esac
}

setup_system_deps() {
    _miss_pkgs=''
    _miss_desc=''

    _need_cmd() {   # _need_cmd <命令> <apt 包> <说明>
        if command -v "$1" >/dev/null 2>&1; then
            ok "$1（$3）"
        else
            warn "$1 缺失 —— $3"
            [ -n "$2" ] && _miss_pkgs="$_miss_pkgs $2"
        fi
    }
    _need_font() {  # _need_font <路径> <说明>
        if have "$1"; then
            ok "$(basename "$1")（$2）"
        else
            warn "缺少字体 $1 —— $2"
            _p=$(pkg_for_font "$1")
            [ -n "$_p" ] && _miss_pkgs="$_miss_pkgs $_p"
        fi
    }

    _need_cmd node npm "构建脚本"
    _need_cmd npm npm "构建脚本"
    _need_cmd python3 python3 "构建脚本"
    _need_cmd wxnp21kai '' "启动模拟器（启动游戏必需）"
    _need_cmd as binutils "引擎校验 harness（npm run check）"
    _need_cmd ld binutils "引擎校验 harness（npm run check）"

    if python3 -c 'import numpy' 2>/dev/null; then
        ok "python3 numpy"
    else
        warn "python3 numpy 缺失 —— 素材渲染"
        _miss_pkgs="$_miss_pkgs python3-numpy"
    fi
    if python3 -c 'import PIL' 2>/dev/null; then
        ok "python3 PIL"
    else
        warn "python3 PIL 缺失 —— 素材渲染"
        _miss_pkgs="$_miss_pkgs python3-pil"
    fi

    _need_font /usr/share/fonts/truetype/unifont/unifont.ttf "字库生成与覆盖校验"
    for _v in "$HANS" "$HANT"; do
        for _slot in name game; do
            _f=$(python3 - "$_v" "$_slot" <<'PY'
import json, sys
cfg = json.load(open('variant.json'))
v = cfg['variants'][sys.argv[1]]
spec = (v.get('fonts') or {}).get(sys.argv[2]) or {}
print(spec.get('path', ''))
PY
)
            [ -n "$_f" ] && _need_font "$_f" "$_v 画面字体（$_slot）"
        done
    done

    if [ -n "$_miss_pkgs" ]; then
        info ""
        warn "缺失项可用系统包管理器补齐："
        info "  sudo apt-get install -y$_miss_pkgs"
        if [ -t 0 ] && command -v sudo >/dev/null 2>&1; then
            printf '  现在安装？（需要 sudo 密码）[y/N] '
            _ans=''
            read -r _ans || _ans=''
            case "$_ans" in
                [yY]*)
                    if sudo apt-get install -y$_miss_pkgs; then
                        ok "系统包安装完成"
                    else
                        fail "系统包安装失败，请手动执行上面的命令"
                    fi
                    ;;
                *) info "跳过（稍后手动执行即可）" ;;
            esac
        else
            info "非交互环境，跳过自动安装"
        fi
    fi
}

setup_env() {
    banner "一键配置环境"

    info "[1/6] 系统依赖"
    setup_system_deps

    info ""
    info "[2/6] Node 依赖"
    if [ -d node_modules/iconv-lite ]; then
        ok "node_modules 已就绪"
    else
        step "npm install" npm install || fail "npm install 失败"
    fi

    info ""
    info "[3/6] 目录、原版 ROM 与构建素材"
    mkdir -p source_rom output_rom
    if have "$(base_rom "$HANS")"; then
        ok "原版 ROM：$(base_rom "$HANS")"
    else
        warn "缺少原版 ROM：$(base_rom "$HANS")"
        warn "请把原版《Love Escalator》的 HDI 放进 source_rom/ 后重跑本选项"
    fi
    # 构建素材：日文原版脚本（cn.js 的输入）、底包素材、引擎校验用的 EQAP32.EXE
    if [ -d ear_jp ]; then
        ok "ear_jp/（日文原版脚本 $(ls ear_jp | wc -l | tr -d " ") 个）"
    else
        warn "缺少 ear_jp/ —— cn.js 需要日文原版脚本才能定位文本槽位"
    fi
    for _f in assets/bootmenu.base.ecg assets/game.base.ecg assets/names.json assets/ui_text.json tools/engine/EQAP32.EXE; do
        if have "$_f"; then
            ok "$_f"
        else
            warn "缺少 $_f —— 构建素材"
        fi
    done

    info ""
    info "[4/6] 字库"
    if have "$(font_path "$HANS")"; then
        ok "$(basename "$(font_path "$HANS")")（简体字库，随仓库提供）"
    else
        warn "缺少 $(font_path "$HANS")：简体字库是仓库基线文件，可用 git checkout 恢复"
    fi
    if have "$(font_path "$HANT")"; then
        ok "$(basename "$(font_path "$HANT")")（繁体字库）"
    else
        step "生成繁体字库（font）" env VARIANT="$HANT" npm run font || fail "字库生成失败"
    fi

    info ""
    info "[5/6] 输出 ROM"
    step "准备简体输出 ROM" env VARIANT="$HANS" npm run rom || fail "准备失败"
    step "准备繁体输出 ROM" env VARIANT="$HANT" npm run rom || fail "准备失败"

    info ""
    info "[6/6] 模拟器"
    if command -v wxnp21kai >/dev/null 2>&1; then
        ok "wxnp21kai（$(command -v wxnp21kai)）"
    else
        warn "未找到 wxnp21kai —— 启动游戏必需（仓库不附带模拟器，请自行安装到 PATH）"
    fi
    _base=$HOME/.config/wxnp21kai
    for _f in wxnp21kai.toml bios.rom font.rom; do
        if have "$_base/$_f"; then
            ok "$_base/$_f"
        else
            warn "缺少 $_base/$_f —— 模拟器基础配置（随 wxnp21kai 一起提供）"
        fi
    done

    banner "环境配置完成"
    show_rom "$HANS"
    show_rom "$HANT"
}

# ------------------------------------------------------------------ 状态
show_status() {
    banner "当前状态"
    for _v in "$HANS" "$HANT"; do
        info "$(variant_label "$_v")（$_v）"
        _rom=$(rom_path "$_v"); _font=$(font_path "$_v")
        if have "$_rom"; then
            info "  镜像  $(basename "$_rom")  $(wc -c < "$_rom" | tr -d " ") B  md5 $(md5sum "$_rom" | cut -d" " -f1)"
        else
            info "  镜像  缺失"
        fi
        if have "$_font"; then
            info "  字库  $(basename "$_font")  $(wc -c < "$_font" | tr -d " ") B"
        else
            info "  字库  缺失"
        fi
    done
    info ""
    info "译文表"
    for _t in table.json table2.json table_zhHant.json table2_zhHant.json; do
        if have "$_t"; then
            info "  $_t  $(wc -c < "$_t" | tr -d " ") B"
        else
            info "  $_t  缺失"
        fi
    done
    info ""
    info "工具链"
    for _c in node npm python3 wxnp21kai; do
        if command -v "$_c" >/dev/null 2>&1; then
            info "  $_c  $(command -v "$_c")"
        else
            info "  $_c  缺失"
        fi
    done
    _base=$HOME/.config/wxnp21kai
    if have "$_base/wxnp21kai.toml"; then
        info "  模拟器配置  $_base/wxnp21kai.toml"
    else
        info "  模拟器配置  缺失（$_base/wxnp21kai.toml）"
    fi
}

# ------------------------------------------------------------------ 菜单
print_menu() {
    printf '%sLove Escalator 汉化工程 · 主菜单%s\n' "$C_B" "$C_R"
    printf '%s--------------------------------------------------%s\n' "$C_D" "$C_R"
    printf '  %s1%s) 构建简体中文版（zh-Hans）\n' "$C_B" "$C_R"
    printf '  %s2%s) 构建繁體中文版（zh-Hant）\n' "$C_B" "$C_R"
    printf '  %s3%s) 构建两个版本（各自从原版独立生成）\n' "$C_B" "$C_R"
    printf '  %s4%s) 运行简体中文版模拟器\n' "$C_B" "$C_R"
    printf '  %s5%s) 运行繁體中文版模拟器\n' "$C_B" "$C_R"
    printf '  %s6%s) 一键配置环境\n' "$C_B" "$C_R"
    printf '  %s7%s) 校验（引擎逐字节 + 字库覆盖）\n' "$C_B" "$C_R"
    printf '  %s8%s) 查看当前状态\n' "$C_B" "$C_R"
    printf '  %s0%s) 退出\n' "$C_B" "$C_R"
    printf '\n'
}

menu_loop() {
    while :; do
        print_menu
        printf '请输入编号 [1-8，0 退出]：'
        _choice=''
        if ! read -r _choice; then
            printf '\n'
            return 0
        fi
        case "$_choice" in
            1) build_hans ;;
            2) build_hant ;;
            3) build_both ;;
            4) run_hans ;;
            5) run_hant ;;
            6) setup_env ;;
            7)
                printf '校验哪个版本？1=简体 2=繁体 3=两者 [3]：'
                _c2=''
                read -r _c2 || _c2=3
                case "${_c2:-3}" in
                    1) check_one "$HANS" ;;
                    2) check_one "$HANT" ;;
                    *) check_all ;;
                esac
                ;;
            8) show_status ;;
            0) say "再见。"; return 0 ;;
            '') ;;
            *) warn "无效选项：$_choice" ;;
        esac
        printf '\n按回车继续…'
        read -r _dummy || return 0
    done
}

# ------------------------------------------------------------------ 入口
usage() {
    cat <<USAGE
用法：./menu.sh [命令]
  （不带命令进入交互菜单）
  build hans|hant|both   构建指定版本
  run   hans|hant        启动指定版本模拟器
  setup                  一键配置环境
  check  [hans|hant|both] 校验（默认两者）
  status                 查看当前状态
USAGE
}

case "${1:-}" in
    build) case "${2:-}" in
                hans) build_hans ;;
                hant) build_hant ;;
                both) build_both ;;
                *) usage; exit 2 ;;
            esac ;;
    run)   case "${2:-}" in
                hans) run_hans ;;
                hant) run_hant ;;
                *) usage; exit 2 ;;
            esac ;;
    setup) setup_env ;;
    check) case "${2:-both}" in
                hans) check_one "$HANS" ;;
                hant) check_one "$HANT" ;;
                both) check_all ;;
                *) usage; exit 2 ;;
            esac ;;
    status) show_status ;;
    ''|-h|--help) menu_loop ;;
    *) usage; exit 2 ;;
esac

"""[变体字库] 识别 PC98_CN.bmp 每个码位的实际字形，生成变体码表与变体字库。

背景（全部由实测得出）：

* 字库是 2048x2048 的 1bpp 位图，8x16 半角区在第 0 行；
  全角字形是 16x16 单元，位置 = (行 32+ten, 列 ku)，即 JIS 网格的转置。
* 每个单元的字形由 GNU Unifont 16px 逐字渲染得到（实测样本逐像素完全一致），
  少数符号/假名区保留原 BIOS 字形。
* 同一码位上画的是**简体**字形（例如 JIS「馬」位画的是「马」，JIS「龜」位画的是「吗」），
  所以繁体变体必须另配字库：码表换成繁体字，位图相应重绘。

用法：

    python3 tools/make_variant_font.py --variant zh-Hant   # 生成码表 + 字库
    python3 tools/make_variant_font.py --variant zh-Hant --check   # 只做覆盖校验
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from variant import resolve_variant, variant_from_argv  # noqa: E402

UNIFONT = '/usr/share/fonts/truetype/unifont/unifont.ttf'
CELL = 16
BASE_CHARSET = ROOT / 'utils' / 'JIS_DICT.json'

# 与 romCode2JP.js 的 normalizeSpaces 保持一致：各种空白归一化成全角空格
SPACE_NORMALIZE = {
    '\u0020': '\u3000', '\u00A0': '\u3000', '\u2002': '\u3000',
    '\u2003': '\u3000', '\u2004': '\u3000', '\u2005': '\u3000',
    '\u2006': '\u3000', '\u2007': '\u3000', '\u2008': '\u3000',
    '\u2009': '\u3000', '\u200A': '\u3000', '\u202F': '\u3000',
    '\u205F': '\u3000', '\uFEFF': '',
}


# ---------------------------------------------------------------- 字库位图

def load_font(path):
    """读 1bpp 字库，返回 (ink 布尔数组, 原始字节, 数据偏移, 行字节数, 高度)。"""
    raw = path.read_bytes()
    data_off = int.from_bytes(raw[10:14], 'little')
    width = int.from_bytes(raw[18:22], 'little')
    height = int.from_bytes(raw[22:26], 'little')
    bpp = int.from_bytes(raw[28:30], 'little')
    if bpp != 1 or width != 2048 or height != 2048:
        raise SystemExit(f'{path}: 不是 2048x2048 1bpp 位图（{width}x{height} {bpp}bpp）')
    row_bytes = (width + 31) // 32 * 4
    white = np.array(Image.open(path).convert('L')) > 127
    return ~white, raw, data_off, row_bytes, height


def cell_of(ink, row, col):
    return ink[row * CELL:(row + 1) * CELL, col * CELL:(col + 1) * CELL]


def patch_cell(raw, data_off, row_bytes, height, row, col, glyph):
    """把 16x16 字形写进位图原始字节（1bpp、MSB 在左、BMP 自下而上）。"""
    out = bytearray(raw)
    for y in range(CELL):
        for x in range(CELL):
            px = col * CELL + x
            src_row = height - 1 - (row * CELL + y)   # BMP 行自下而上
            addr = data_off + src_row * row_bytes + px // 8
            mask = 0x80 >> (px % 8)
            if glyph[y, x]:
                out[addr] &= ~mask & 0xFF           # 笔画（0 = 墨）
            else:
                out[addr] |= mask                   # 白底（1 = 白）
    return bytes(out)


# ---------------------------------------------------------------- 字形渲染

def make_renderer():
    if not Path(UNIFONT).exists():
        raise SystemExit(f'缺少 Unifont 字体 {UNIFONT}（字库生成与校验都依赖它）')
    font = ImageFont.truetype(UNIFONT, 16)
    cache = {}

    def render(ch):
        if ch in cache:
            return cache[ch]
        im = Image.new('L', (24, 24), 0)
        ImageDraw.Draw(im).text((6, 6), ch, font=font, fill=255)
        g = (np.asarray(im) > 128)[6:22, 6:22]
        cache[ch] = g
        return g
    return render


# ---------------------------------------------------------------- 文本辅助

def to_fullwidth(text):
    """半角转全角（与 utils/index.js 的规则一致）。

    用来判断「译文里真正会出现的字」：隧道字典里像「·」这种半角键，
    在编码前就已经被全角化，永远走不到隧道那一步。
    """
    table = {' ': '　', '/': '／', '.': '．', '(': '（', ')': '）',
             ',': '、', ':': '：', '-': '─', chr(92): '＼', "'": '＇',
             '%': '％', '<': '＜', '>': '＞', '·': '．', '+': '＋', '､': '、'}
    out = []
    for c in text:
        if '0' <= c <= '9':
            out.append(chr(ord(c) - ord('0') + 0xFF10))
        elif 'a' <= c <= 'z':
            out.append(chr(ord(c) - ord('a') + 0xFF41))
        elif 'A' <= c <= 'Z':
            out.append(chr(ord(c) - ord('A') + 0xFF21))
        else:
            out.append(table.get(c, c))
    return ''.join(out)


def is_ideograph(ch):
    """是不是汉字（排除假名与符号）。

    汉字码位如果字库没画对，声明进码表就会让编码挑中错误码位；
    符号/假名区是 BIOS 原字形，声明成基础码表的值是安全的。
    """
    cp = ord(ch)
    return 0x3400 <= cp <= 0x9FFF or 0xF900 <= cp <= 0xFAFF


def code_cell(code):
    ku = int(code[0:2], 16) - 0x20
    ten = int(code[2:4], 16) - 0x20
    return 32 + ten, ku


def parse_cnhex(hexstr):
    """从 cnHex 里取出用到的双字节码位（跳过单字节控制符与补零）。"""
    out = []
    b = hexstr.split()
    i = 0
    single = {0x81, 0x82, 0x83, 0x90, 0x92, 0xC4, 0xC6, 0xC8, 0xCA, 0xCC, 0xCE}
    while i < len(b) - 1:
        x, y = b[i], b[i + 1]
        if x == '00':
            i += 2
            continue
        first = int(x, 16)
        if first in single:
            i += 1
            continue
        out.append('%02X%02X' % (first + 0x20, int(y, 16)))
        i += 2
    return out


def table_chars(path):
    """一张译文表里出现的所有字（半角已转全角）。"""
    chars = set()
    table = json.loads(path.read_text('utf-8'))
    for items in table.values():
        for item in items:
            cn = item.get('cn') or ''
            if cn:
                chars.update(to_fullwidth(cn))
    return chars


def used_codes(variant):
    """该变体译文里实际用到的码位集合。"""
    codes = set()
    for key in ('table', 'table2'):
        table = json.loads((ROOT / variant[key]).read_text('utf-8'))
        for items in table.values():
            for item in items:
                hx = item.get('cnHex')
                if hx:
                    codes.update(parse_cnhex(hx))
    return codes


# ---------------------------------------------------------------- 主流程

def build(variant, args):
    base_font = args.font or variant.get('baseFont') or resolve_variant('zh-Hans')['font']
    base_path = ROOT / base_font
    charset_path = ROOT / variant.get('charset', 'utils/JIS_DICT.json')
    out_font = ROOT / variant['font']

    base_charset = json.loads(BASE_CHARSET.read_text('utf-8'))
    s2t = json.loads((ROOT / 'utils' / 's2t.json').read_text('utf-8'))
    tw_chars = json.loads((ROOT / 'utils' / 'tw_chars.json').read_text('utf-8'))
    subs = json.loads((ROOT / 'utils' / 'subs_cn_jp.json').read_text('utf-8'))
    hans = resolve_variant('zh-Hans')

    def tw(ch):
        """台标字形覆盖（裏→裡、爲→為、着→著……），键是 s2t 之后的繁体字。"""
        return tw_chars.get(ch, ch)

    # 简体译文用到的字（表 + 人名）
    sc_chars = table_chars(ROOT / hans['table']) | table_chars(ROOT / hans['table2'])
    names = json.loads((ROOT / 'assets' / 'names.json').read_text('utf-8'))
    for v in names.values():
        sc_chars.update(to_fullwidth(v))
    sc_chars = {c for c in sc_chars if len(c) == 1 and c not in ('\n',)}

    ink, raw, data_off, row_bytes, height = load_font(base_path)
    render = make_renderer()

    # 1) 逐像素识别每个码位上画的是哪个字
    bitmap = {}
    candidates = set(base_charset.values()) | sc_chars | set(s2t.keys()) | set(s2t.values())
    for ch in sorted(candidates):
        if len(ch) != 1:
            continue
        bitmap.setdefault(render(ch).tobytes(), []).append(ch)
    identified = {}
    for code in base_charset:
        row, col = code_cell(code)
        hit = bitmap.get(cell_of(ink, row, col).tobytes())
        if hit:
            identified[code] = base_charset[code] if base_charset[code] in hit else hit[0]
    print(f'{Path(base_font).name}: 识别出 {len(identified)} / {len(base_charset)} 个码位的字形'
          f'（其余为 BIOS 原字形，多为符号/假名区）')

    # 2) 隧道优先：译文里的简体字先被隧道字典换成日区字再编码，
    #    字库那个码位画的是**简体原字**（实测 2996 个隧道目标全部如此）。
    #    同形的字（例如「晚」与「晩」在 16px 下位图完全一致）必须按隧道目标还原。
    rev_base = {}
    for code, ch in base_charset.items():      # 同字多码时取最后一个（与 JS 一致）
        rev_base[ch] = code
    tunnel_display = {}
    for key, jp in subs.items():
        if key not in sc_chars or to_fullwidth(key) != key:
            continue                              # 死键：编码前已被全角化
        code = rev_base.get(jp)
        if code is not None:
            tunnel_display[code] = key
    print(f'隧道目标码位 {len(tunnel_display)} 个（显示简体原字）')

    # 3) 码位上显示的字
    #    verified：这个码位的字库单元确实画着这个字（像素可识别，或隧道目标已知）。
    #    未验证的单元是 BIOS 原字形，**不能**假定它画的就是基础码表里那个字：
    #    实测 JIS 第二水准的 5D2F/6E2E 上画的是别的字，基础码表却写着「櫻」「隨」，
    #    照抄进变体码表会让 reverse 挑中它们，屏幕上显示成别的字。
    display = {}
    verified = set()
    for code, v in base_charset.items():
        d = tunnel_display.get(code) or identified.get(code)
        if d is not None:
            display[code] = d
            verified.add(code)
        else:
            display[code] = v

    # 4) 变体码表：每个码位换成对应字形的繁体形（基础变体保持原样）
    is_base = charset_path.resolve() == BASE_CHARSET.resolve()
    dropped = []
    if is_base:
        variant_charset = dict(base_charset)
    else:
        variant_charset = {}
        for code, ch in display.items():
            if code not in verified and is_ideograph(ch):
                # 字库这个单元画的不是这个字，不能声明成它
                dropped.append((code, ch))
                continue
            variant_charset[code] = tw(s2t.get(ch, ch))
        print(f'丢弃 {len(dropped)} 个「字库没画该字」的汉字码位'
              f'（不丢弃的话 reverse 会挑中它们，屏幕上显示成别的字）')
        for code, ch in dropped[:12]:
            print(f'    {code} {ch}')

    # 4b) 变体自己的译文用到的字（繁体变体用自己的表）：
    #     词级台湾用词会引入简体表里从没出现过的字（軟體的「體」、螢幕的「幕」…），
    #     台标字（眾/啟/麵/菸/妳）本身也不在 JIS X 0208 里——都要在这里补码位。
    var_chars = set()
    if not is_base:
        var_chars = (table_chars(ROOT / variant['table'])
                      | table_chars(ROOT / variant['table2']))
        for v in names.values():
            var_chars.update(to_fullwidth(''.join(tw(s2t.get(c, c)) for c in v)))
        var_chars = {c for c in var_chars if len(c) == 1 and c != '\n'}
        # 编码器（romCode2JP.js normalizeSpaces）会把各种空格归一化成全角空格，
        # 码表要按归一化之后的字符来算，否则会多分配码位
        var_chars = {SPACE_NORMALIZE.get(c, c) for c in var_chars}
        var_chars.discard('')

    # 5) 一码两字的情况：简体表里两个不同的字共用一个码位（实测 4 处），
    #    繁体形不同就需要额外的码位，从没被用到的码位里挑。
    primary_values = set(variant_charset.values())
    need = {s2t.get(ch, ch) for ch in sc_chars}   # 繁体译文真正用到的字
    sc_code_of = {}
    for ch in sc_chars:
        jp = subs.get(ch, ch)
        code = rev_base.get(jp)
        if code:
            sc_code_of.setdefault(code, set()).add(ch)
    if is_base:
        # 基础变体：简体表里两个不同的字共用一个码位时，繁体形不同才需要额外码位
        extra = {}
        for code, chars in sc_code_of.items():
            for ch in chars:
                t = s2t.get(ch, ch)
                if t != variant_charset.get(code) and t not in primary_values:
                    extra.setdefault(t, []).append(code)
        free = [code for code in base_charset
                if variant_charset[code] not in need and code not in sc_code_of]
        for t in sorted(extra):
            if not free:
                sys.exit(f'没有空闲码位可分配繁体字 {t}')
            code = free.pop(0)
            variant_charset[code] = t
            need.add(t)
            print(f'额外码位：{t} -> {code}（简体表里 {extra[t]} 共用一码）')

    # 5b) 变体译文用到的字必须都有码位：JIS 之外的台标字（眾/啟/麵/菸/妳）
    #     与词级替换引入的新字（體/幕/者…）都在这里从空闲码位分配并重绘。
    if not is_base:
        have = set(variant_charset.values())
        missing = sorted(ch for ch in var_chars if ch not in have)
        if missing:
            free2 = [code for code in base_charset
                     if code in variant_charset
                     and variant_charset[code] not in var_chars]
            for ch in missing:
                if not free2:
                    sys.exit(f'没有空闲码位可分配台标字 {ch}')
                code = free2.pop(0)
                variant_charset[code] = ch
                print(f'额外码位：{ch} -> {code}（台湾用字）')
            print(f'共分配 {len(missing)} 个新码位')

    changed = [(code, display[code], t) for code, t in variant_charset.items()
               if t != display.get(code)]
    print(f'变体码表：{len(changed)} 个码位与基础码表不同')

    # 简体正文的真实编码映射：中文转日区 → JIS reverse。控制符/人名占位符
    # 不参与双字节字库检查；Unicode 空白按 jp2RomCode 的规则归一化。
    base_reverse = {}
    base_reverse_missing = []
    if is_base:
        control_chars = set('\n*※↑↓→○☀×√☁')
        for ch in sorted(sc_chars - control_chars):
            ch = SPACE_NORMALIZE.get(ch, ch)
            if not ch:
                continue
            code = rev_base.get(subs.get(ch, ch))
            if code is None:
                base_reverse_missing.append((ch, '<无码位>'))
            else:
                base_reverse[ch] = code

    # 6) 重绘字库
    out = raw
    if not is_base:
        for code, src, t in changed:
            row, col = code_cell(code)
            out = patch_cell(out, data_off, row_bytes, height, row, col, render(t))
    print(f'重绘单元 {len(changed)} 个')

    repaired = []
    if args.fix_base and is_base:
        # 只修复简体正文真正会用到、且字库没有画出预期汉字的单元。
        for code in sorted(set(base_reverse.values())):
            shown = display.get(code)
            if shown is None or not is_ideograph(shown):
                continue
            row, col = code_cell(code)
            if (render(shown) == cell_of(ink, row, col)).all():
                continue
            out = patch_cell(out, data_off, row_bytes, height, row, col, render(shown))
            repaired.append((code, shown))
        if repaired:
            stamp = datetime.now().strftime('%Y%m%d%H%M%S%f')
            backup = out_font.with_name(out_font.name + f'.bak.{stamp}')
            backup.write_bytes(raw)
            out_font.write_bytes(out)
            print(f'修复基础字库 {len(repaired)} 个单元：{repaired}')
            print(f'原字库已备份为 {backup.name}')
        else:
            print('基础字库无需修复')

    if args.fix_base and is_base:
        pass
    elif not args.check and not is_base:
        charset_path.write_text(json.dumps(variant_charset, ensure_ascii=False, indent=1) + '\n', 'utf-8')
        out_font.write_bytes(out)
        print(f'已写入 {charset_path.relative_to(ROOT)} 与 {out_font.name}')
    elif is_base:
        print('基础变体：码表与字库即原始文件，不做写入')

    # 7) 覆盖校验：变体译文用到的每个码位，字库单元必须正好显示该码位对应的字。
    #    简体的 cnHex 里还保留着人名/控制符等非正文字节，不能把其中所有双字节
    #    都当作显示字符；这里按真实编码路径反推出正文实际使用的码位。

    new_ink = load_font(out_font)[0] if out_font.exists() else ink
    codes = used_codes(variant)
    ok = bad = bios = 0
    badlist = []
    # 繁体：码表里的每个码位都要查（used_codes 里的 cnHex 是上一轮 hex 生成的，
    # 重新生成码表后可能过时，不能只依赖它）。简体：只查真实正文编码用到的码位。
    check_codes = (sorted(set(base_reverse.values())) if is_base
                   else sorted(set(codes) | set(variant_charset)))
    for code in check_codes:
        # 基础变体：码位上显示的是简体原字（隧道目标）；繁体变体：显示对应的繁体字
        want = (display.get(code) if is_base else variant_charset.get(code))
        if want is None:
            continue
        row, col = code_cell(code)
        if (render(want) == cell_of(new_ink, row, col)).all():
            ok += 1
        elif is_base:
            # 只有未验证的符号/假名单元才允许保留 BIOS 原字形；汉字不一致
            # 必须是真错误，不能像旧版那样一律计入 BIOS 而掩盖缺字。
            if not is_ideograph(want):
                bios += 1
            else:
                bad += 1
                if len(badlist) < 12:
                    badlist.append((code, want))
        elif not is_ideograph(want) and want == display.get(code):
            # 符号/假名区保留 BIOS 原字形（如 213D 的横线），由原字库负责
            bios += 1
        else:
            bad += 1
            if len(badlist) < 12:
                badlist.append((code, want))
    print(f'覆盖校验：检查 {len(check_codes)} 个码位，逐像素一致 {ok} 个，'
          f'BIOS 原字形 {bios} 个，不一致 {bad} 个')
    for x in badlist:
        print('   ', x)
    if bad:
        sys.exit(1)

    # 8) reverse 一致性：编码时按 reverse[字] 取码位（同字多码取最后一个），
    #    所以那个码位的字库单元必须正好画着这个字，否则屏幕上显示成别的字。
    #    繁体没有隧道，直接检查变体码表；简体必须先复现真实编码路径
    #    「中文转日区 → JIS reverse」，不能拿 JIS_DICT 的日文字去检查简体字库，
    #    否则会把所有正常的简体借字位误报成乱码。
    if is_base:
        reverse = base_reverse
        rev_bad = list(base_reverse_missing)
        rev_bios = 0
        for ch, code in reverse.items():
            # 简体字库在部分 JIS 码位上画的是简化形；只要该码位的实际显示字形
            # 与字库一致，就说明编码路径不会落到错误字形。
            shown = display.get(code)
            if shown is None:
                rev_bad.append((ch, code))
                continue
            row, col = code_cell(code)
            if (render(shown) == cell_of(new_ink, row, col)).all():
                continue
            if not is_ideograph(shown):
                rev_bios += 1     # 符号/假名区保留 BIOS 原字形
                continue
            rev_bad.append((ch, code))
        reverse_mode = '真实编码路径'
    else:
        reverse = {}
        for code, ch in variant_charset.items():
            reverse[ch] = code
        rev_bad = []
        rev_bios = 0
        for ch, code in reverse.items():
            row, col = code_cell(code)
            if (render(ch) == cell_of(new_ink, row, col)).all():
                continue
            if not is_ideograph(ch) and ch == display.get(code):
                rev_bios += 1     # 符号/假名区保留 BIOS 原字形
                continue
            rev_bad.append((ch, code))
        reverse_mode = '变体码表'
    print(f'reverse 校验（{reverse_mode}）：{len(reverse)} 个字，BIOS 原字形 {rev_bios} 个，'
          f'取码位后显示不一致 {len(rev_bad)} 个')
    for x in rev_bad[:12]:
        print('   ', x)
    if rev_bad:
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variant', default=None)
    ap.add_argument('--check', action='store_true', help='只做覆盖校验，不写文件')
    ap.add_argument('--fix-base', action='store_true',
                    help='修复简体正文实际用到但字库缺失的汉字单元（先备份 PC98_CN.bmp）')
    ap.add_argument('--font', default=None, help='基础字库（默认取变体 baseFont 或 zh-Hans 的 font）')
    args = ap.parse_args()
    if args.check and args.fix_base:
        ap.error('--check 与 --fix-base 不能同时使用')
    variant = resolve_variant(args.variant or variant_from_argv())
    if args.fix_base and variant['key'] != 'zh-Hans':
        ap.error('--fix-base 只适用于 zh-Hans 基础字库')
    build(variant, args)


if __name__ == '__main__':
    main()

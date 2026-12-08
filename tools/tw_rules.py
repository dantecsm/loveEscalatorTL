"""台湾正体（TW）规则：词级用词 + 字形 + 体例润色。

规则表都是静态 JSON（utils/ 下），构建期不依赖任何外部包：

* utils/tw_vocab.json —— 词级：大陆惯用词 → 台湾惯用词。
  键与值都是**繁体**形态，作用在 s2t 转换之后的文本上，最长匹配优先
  （「程序員」先于「程序」命中）。
* utils/tw_chars.json —— 字级：s2t 之后仍不合台标的异体字。
  OpenCC 的 s2t 输出的是大陆传统写法（裏/爲/衆/啓/峯），
  台湾标准用 裡/為/眾/啟/峰；「着」是简体残留，台湾作「著」。

体例润色（本模块）：

* polish_quotes —— “” → 「」／『』（台湾用「」，嵌套用『』）；
* polish_digits —— 半角数字 → 全角（编码期本来就会全角化，这里只统一表里的写法，
  屏幕显示不受影响）；
* polish_nin —— 「你」→「妳」（台湾对女性用「妳」；按说话人/被称者判断）。

角色性别与称呼依据见 tools/tw_rules.py 里的常量，全部来自译文的 jpName 字段
（脇谷彻=男、贵志=男主、雏子/理惠等=女，见语料实测）。
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(name):
    return json.loads((ROOT / 'utils' / name).read_text('utf-8'))


VOCAB = _load('tw_vocab.json')
CHARS = _load('tw_chars.json')
# 人工判定的「妳」条目：脚本名 -> 条目序号。受话者是女性但自动规则判不出来的，
# 由人工逐条裁定后记在这里（见 docs/09_妳字复核清单.md），保证重建可复现。
NIN_OVERRIDES = _load('tw_nin_overrides.json')
NIN_OVERRIDE_SET = {(s, i) for s, idxs in NIN_OVERRIDES.items() for i in idxs}

# 最长匹配优先
_VOCAB_RE = re.compile(
    '|'.join(re.escape(k) for k in sorted(VOCAB, key=len, reverse=True)))


# 词级替换后的人工例外：宽规则偶尔会误伤同形异义的词
# （「水平」→「水準」在「水平掃描頻率」里是错的，扫描频率的「水平」要留着）
VOCAB_EXCEPT = [
    ('水準掃描', '水平掃描'),
    ('水準線', '水平線'),
    ('水準方向', '水平方向'),
]


def apply_vocab(text):
    """词级：大陆惯用词 → 台湾惯用词（作用在繁体文本上）。"""
    if not text:
        return text
    text = _VOCAB_RE.sub(lambda m: VOCAB[m.group(0)], text)
    for wrong, right in VOCAB_EXCEPT:
        text = text.replace(wrong, right)
    return text


def apply_chars(text):
    """字级：异体字 → 台湾标准字形（作用在 s2t 转换之后的文本上）。"""
    if not text:
        return text
    return ''.join(CHARS.get(c, c) for c in text)


# ------------------------------------------------------------------ 体例

def polish_quotes(text):
    """引号转成「」／『』。返回 (新文本, 改动的引号对数)。

    原文里引号常不成对（“谷种美术馆” 两边都是右引号），
    这里按出现顺序两两配对：先出现的是开引号。
    """
    if not text or ('“' not in text and '”' not in text):
        return text, 0
    spans = []
    stack = []
    for i, c in enumerate(text):
        if c == '「':
            stack.append(i)
        elif c == '」' and stack:
            spans.append((stack.pop(), i))
    out = []
    opened = None
    pairs = 0
    for i, c in enumerate(text):
        if c in '“”':
            if opened is None:
                inside = any(a < i < b for a, b in spans)
                out.append('『' if inside else '「')
                opened = inside
                pairs += 1
            else:
                out.append('』' if opened else '」')
                opened = None
        else:
            out.append(c)
    new = ''.join(out)
    # 台湾体例：引号外不加空格
    new = re.sub(r'[ \t]+([「『])', r'\1', new)
    new = re.sub(r'([」』])[ \t]+', r'\1', new)
    return new, pairs


def polish_digits(text):
    """半角数字 → 全角（只统一表里的写法；编码期本来就会全角化）。"""
    if not text:
        return text, 0
    new = re.sub(r'[0-9]',
                 lambda m: chr(ord(m.group(0)) - ord('0') + 0xFF10), text)
    return new, sum(1 for c in text if '0' <= c <= '9')


# ------------------------------------------------------------------ 「妳」

# jpName 里的女性角色
FEMALE_SPEAKERS = {
    'ひな子', '理恵', '真由美', '美紀', 'のり子', '貴久美', '美奈代', 'まりな',
    'あゆか', '美里', '洋子', '薫子', 'ともみ', 'さおり', '華奈', 'みずき',
    '由美', '女性', '女', '女の子', '女の子１', '女の子２', '女の子３',
}

# 译文里出现的女性角色名（简体写法 + 繁体写法）
FEMALE_NAME_RE = re.compile(
    '雏子|雛子|理惠|紀子|纪子|真由美|美纪|美紀|友美|贵久美|貴久美|'
    '美奈代|麻里奈|步香|美里|洋子|薰子|纱织|紗織|華奈|华奈|美月|由美')


def polish_nin(text, speaker, prev_speaker, force=False):
    """「你」→「妳」。返回 (新文本, 改动数)。

    判定规则（保守）：
      * 说话人是女性 → 受话者是男主（贵志），保持「你」；
      * 说话人是男性或旁白，且句中出现女性角色名 → 「妳」；
      * 否则看上一句的说话人：上一句是女性 → 受话者是她 → 「妳」；
      * force=True 表示人工已判定受话者是女性（utils/tw_nin_overrides.json）；
      * 其余保持「你」。
    """
    if not text or '你' not in text:
        return text, 0
    if speaker in FEMALE_SPEAKERS and not force:
        return text, 0
    female_target = (force
                     or bool(FEMALE_NAME_RE.search(text))
                     or prev_speaker in FEMALE_SPEAKERS)
    if not female_target:
        return text, 0
    new, n = re.subn(r'你(?!們|们)', '妳', text)
    return new, n

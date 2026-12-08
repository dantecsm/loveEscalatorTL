// 简繁变体文本转换。
//
// 译文唯一来源仍是简体表；繁体变体在转码前做一次 S→T 转换。
// utils/s2t.json 是「简体 → 繁体」的静态映射表（离线用 OpenCC 生成，
// 已逐字校验 1:1 等长且落在游戏类JIS码表内），构建期不依赖任何外部包。
//
// 管线顺序：半角转全角 →（繁）S→T 转换 → 隧道字典（简体键 → 可显示形）
// 隧道字典之后仍不可显示的字符会在 jp2RomCode 阶段报错。
const fs = require('fs')
const path = require('path')
const { 半角转全角 } = require('./index')

const S2T = require('./s2t.json')
const TW_CHARS = require('./tw_chars.json')
const OVERRIDES_PATH = path.join(__dirname, 'variant_overrides.json')
const OVERRIDES = fs.existsSync(OVERRIDES_PATH)
    ? JSON.parse(fs.readFileSync(OVERRIDES_PATH, 'utf-8'))
    : {}

// 繁体变体：逐字转换，严格 1:1，不改变长度
function toTraditional(text) {
    const chars = Array.from(text)
    for (let i = 0; i < chars.length; i++) {
        const c = chars[i]
        if (Object.prototype.hasOwnProperty.call(OVERRIDES, c)) {
            chars[i] = OVERRIDES[c]
        } else if (Object.prototype.hasOwnProperty.call(S2T, c)) {
            const t = S2T[c]
            // 台湾标准字形覆盖（裏→裡、爲→為、着→著……）
            chars[i] = Object.prototype.hasOwnProperty.call(TW_CHARS, t) ? TW_CHARS[t] : t
        } else if (Object.prototype.hasOwnProperty.call(TW_CHARS, c)) {
            chars[i] = TW_CHARS[c]
        }
    }
    return chars.join('')
}

// 半角转全角 + 变体转换
function toVariant(text, variantKey) {
    const s = 半角转全角(text)
    if (variantKey === 'zh-Hant') {
        return toTraditional(s)
    }
    return s
}

module.exports = { toVariant, toTraditional, S2T, OVERRIDES }

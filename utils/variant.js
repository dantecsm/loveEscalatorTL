// 变体（简/繁）配置：读取项目根目录的 variant.json
const fs = require('fs')
const path = require('path')

const ROOT = path.join(__dirname, '..')
const CONFIG_PATH = path.join(ROOT, 'variant.json')

function loadConfig() {
    return JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf-8'))
}

// name 为空时用 variant.json 的 default
function resolveVariant(name) {
    const config = loadConfig()
    const key = name || config.default
    const variant = config.variants[key]
    if (!variant) {
        throw new Error(
            `未知变体 "${key}"；可用：${Object.keys(config.variants).join(', ')}`)
    }
    return Object.assign({ key }, variant)
}

// 命令行参数 --variant zh-Hant；也支持环境变量 VARIANT=zh-Hant
// （npm 脚本把参数透传给多个命令时，用环境变量最省事）
function variantFromArgv(argv = process.argv.slice(2)) {
    const i = argv.indexOf('--variant')
    if (i >= 0 && argv[i + 1]) {
        return argv[i + 1]
    }
    const inline = argv.find(a => a.startsWith('--variant='))
    if (inline) {
        return inline.slice('--variant='.length)
    }
    return process.env.VARIANT || null
}

// 该变体的字符表：{码位: 该变体显示的字}
// zh-Hans 用 utils/JIS_DICT.json（基础类JIS码表）；
// zh-Hant 用 utils/charset_zhHant.json（繁体变体码表，由 tools/make_variant_font.py 生成）。
function charsetPath(variant) {
    return path.join(ROOT, variant.charset || 'utils/JIS_DICT.json')
}

const _charsetCache = new Map()

// 返回 {forward: {code: char}, reverse: {char: code}}
// reverse 里同字多码时取最后一个（与 Python 端 dict 行为一致）
function loadCharset(variantKey) {
    const key = variantKey || loadConfig().default
    if (_charsetCache.has(key)) {
        return _charsetCache.get(key)
    }
    const variant = resolveVariant(key)
    const file = charsetPath(variant)
    if (!fs.existsSync(file)) {
        throw new Error(`变体 ${key} 的字符表不存在：${file}`)
    }
    const forward = JSON.parse(fs.readFileSync(file, 'utf-8'))
    const reverse = {}
    for (const [code, ch] of Object.entries(forward)) {
        reverse[ch] = code
    }
    const data = { forward, reverse }
    _charsetCache.set(key, data)
    return data
}

module.exports = { ROOT, CONFIG_PATH, loadConfig, resolveVariant, variantFromArgv, charsetPath, loadCharset }

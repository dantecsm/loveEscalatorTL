const fs = require('fs')
const path = require('path')
const { romCode2JP, jp2RomCode } = require('./romCode2JP')
const { 中文转日区, replaceBuffer } = require('./utils')
const { resolveVariant, variantFromArgv } = require('./utils/variant')
const { toVariant } = require('./utils/zh_variant')

const variant = resolveVariant(variantFromArgv())
const refDir = 'ear_jp'
const destDir = path.join('build', 'ear_' + variant.key)
const filename = 'startup.eqa' // 专门存储角色名字的游戏文件
translateNames(refDir, destDir, filename)

function translateNames(refDir, destDir, filename) {
    const refFile = path.join(refDir, filename)
    const destFile = path.join(destDir, filename)

    let buffer = fs.readFileSync(refFile)
    const nameDict = JSON.parse(fs.readFileSync(path.join(__dirname, 'assets', 'names.json'), 'utf-8'))
    const REG = /\x83\x01\x5A[\s\S]{2,100}?\x01\x5B\x82/g
    const matches = buffer.toString('latin1').match(REG)
    const repls = []
    let totDiff = 0
    matches.forEach((match) => {
        const jpBuffer = Buffer.from(match, 'latin1')
        const matchHex = jpBuffer.toString('hex').toUpperCase().match(/../g)
        const romCode = matchHex.slice(3, -3)
        const jp = romCode2JP(romCode)
        if (!nameDict[jp]) {
            return
        }
        let cn = nameDict[jp]
        cn = toVariant(cn, variant.key)
        cn = 中文转日区(cn, 'none', '占用文本.txt', variant.key)
        const cnCode = jp2RomCode(cn, variant.key)
        const cnHex = '83,01,5A,' + cnCode + ',01,5B,82'
        const cnBuffer = Buffer.from(cnHex.split(',').join(''), 'hex')
        const lenDiff = jpBuffer.length - cnBuffer.length
        totDiff += lenDiff
        repls.push({ jpBuffer, cnBuffer })
    })

    if (totDiff < 0) {
        throw `中文人名总长比日文多 ${-totDiff} 字节，无法等长写回`
    }

    // 补零挂在「最后一条被替换的记录」上，保证文件总长与日文原版一致。
    // 不能只在「最后一个正则匹配」上补：若它不在字典里，补零会整段丢失，
    // 输出的脚本会比原版短，注入时的长度校验会失败。
    if (totDiff > 0 && repls.length > 0) {
        const last = repls[repls.length - 1]
        last.cnBuffer = Buffer.concat([last.cnBuffer, Buffer.alloc(totDiff, 0x00)])
    }

    repls.forEach(({ jpBuffer, cnBuffer }) => {
        buffer = replaceBuffer(buffer, jpBuffer, cnBuffer)
    })

    fs.writeFileSync(destFile, buffer)
    // 交付产物：tools/inject_text.py 把它整成员写回镜像里的 STARTUP.EQA
    const buildFile = path.join('build', variant.key, 'startup.eqa')
    fs.mkdirSync(path.dirname(buildFile), { recursive: true })
    fs.writeFileSync(buildFile, buffer)
    console.log(`已翻译人名文件，保存为 ${path.resolve(destFile)}`)
    console.log(`人名表产物已保存为 ${path.resolve(buildFile)}（供 tools/inject_text.py 写回镜像）`)
}
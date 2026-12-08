// [已废弃] FatImage.replaceFile 会释放旧簇链、重新分配簇、改写 FAT 与目录项，
// 即使长度不变也可能重排簇；成员数据不再连续位于 0x184A00+start，
// tools/inject_members.py 的物理偏移映射会全部失效（见 docs/05）。
// 正确做法是 npm run inject（等长单成员原地覆盖）。
if (!process.argv.includes('--force-replace')) {
    console.error([
        '',
        '[已废弃] npm run hdi 用 FatImage.replaceFile 变长替换整个 LOVE.EAR，会重排簇链、',
        '        破坏成员物理偏移映射，可能导致启动异常（见 docs/05）。',
        '        请改用 npm run inject（tools/inject_members.py，等长单成员原地覆盖）。',
        '        确需替换请显式加 --force-replace。',
        ''
    ].join('\n'))
    process.exit(1)
}

const fs = require('fs')
const path = require('path')
const FatImage = require('./utils/replaceHdiFile');

// 将修改后的 LOVE.EAR 文件注入 hdi
const MY_FILE = "LOVE.EAR"
const HDI_FILE = "output_rom/Love Escalator_CN.zh-Hans.hdi"
const TARGET_FILE = "//LOVE/LOVE.EAR"

const img = new FatImage(HDI_FILE);
img.replaceFile(TARGET_FILE, fs.readFileSync(MY_FILE));
img.close();
console.log(`汉化文件 ${MY_FILE} 已注入 ${path.resolve(HDI_FILE)}`)

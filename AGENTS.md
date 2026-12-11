# Love Escalator 汉化工程 — 协作约定

本文件是给 AI 助手（及任何接手者）的项目约定。改代码前先读这里，改完同步这里。

## 1. ROM 位置（固定，不随变体改变）

| 目录 | 内容 | 规则 |
|------|------|------|
| `source_rom/` | **原版 ROM**（基线） | 只读。构建时不修改、不覆盖 |
| `output_rom/` | **各变体的成品 ROM** | 构建产物。简体 `Love Escalator_CN.zh-Hans.hdi`、繁体 `Love Escalator_CN.zh-Hant.hdi` |

- 变体的成品 ROM 由 `variant.json` 的 `source`（基线）+ `hdi`（输出文件名）决定，
  输出**一律**落在 `output_rom/`，不要往仓库根目录再放 `.hdi`。
- **简 / 繁两个变体都从 `source_rom/Love Escalator_CN.hdi` 原版独立派生**，互不把
  对方成品当基线；`baseline` 为 `null`，表示原版镜像里没有中文旧载荷。
- `npm run rom -- --fresh` 负责从原版强制覆盖输出 ROM，并重置该变体的
  `build/text_applied.<变体>.json`；菜单构建固定使用 fresh。注入器在输出缺失时也会
  自动从原版复制一份。

## 2. 变体（简 / 繁）

- 唯一开关是 `variant.json`；命令行 `--variant zh-Hant` 或环境变量 `VARIANT=zh-Hant`
  （npm 脚本用环境变量透传给一串命令）。默认简体。
- **繁简共用同一套 JIS 码位**：字库 `PC98_CN.bmp` 在每个码位上画的是**简体**字形，
  繁体必须另配字库 `PC98_TC.bmp`（`tools/make_variant_font.py` 生成）。
  只改译文表不改字体，屏幕上仍是简体。
- 产物隔离：`build/<变体>/`、`build/text_applied.<变体>.json`、`preview/<变体>/`。
- 文档配图归档在 `docs/img/`（**入库**）；`preview/` 是工作产物（不入库）。

## 3. 不可破坏的不变式

1. 只做**等长**原地覆盖：镜像里 `LOVE.EAR` 总长恒为 25,531,617 B，961 个成员的
   start/len 不变，FAT 与目录项不动。
2. **不要**用 `npm run pk`（`pack.js` 整包重建）与 `npm run hdi`（`FatImage.replaceFile`
   变长重排）：`ear_cn` 里 56 个 `.EQA` 与镜像内已安装版本不配套，整包注入会在剧情中
   报 `必要なファイルが存在しません`。两个脚本已加拦截，必须显式 `--force-rebuild` /
   `--force-replace` 才会执行。
3. 写 ROM 前必须备份（注入器自动生成 `.bak.<时间戳>`）。
4. 每个生成的 ECG 必须通过 `npm run check`（真实引擎解码逐字节比对）。
5. 译文文本必须**等长**（`.EQA` 是定长槽位，长度变化会破坏后续条目）。

## 4. 常用命令

```
./menu.sh          # 数字菜单：选版本构建 / 运行 / 一键配置环境 / 校验 / 看状态
npm run all        # hex + text + assets + inject（对现有输出 ROM 增量构建）
npm run rom -- --fresh  # 从 source_rom/ 原版重置该变体 ROM（菜单构建固定调用）
npm run check      # 引擎逐字节校验 4 个 ECG
npm run font       # 生成该变体的码表与字体（繁体）
npm run fontcheck  # 字库覆盖校验，不写文件
npm run verify     # 校验成品从原版独立派生、译文脚本完整、差异不越界
./start-cn-hans.sh   # 启动简体版模拟器（镜像 + PC98_CN.bmp）
./start-cn-hant.sh   # 启动繁体版模拟器（镜像 + PC98_TC.bmp）
```

`menu.sh` 只是把既有 npm 脚本按正确顺序串起来，不引入新的构建逻辑；改构建流程时
要同时改 `menu.sh` 里的步骤顺序。它把 `VARIANT` 显式传给每条命令，所以不受调用
者环境里的 `VARIANT` 影响。两个变体可任意单独构建；菜单的「构建两个版本」只是
顺序执行，没有数据依赖。简体顺序为
`rom --fresh` → `hex` → `text` → `assets` → `inject` → `check` → `fontcheck` →
`verify`；繁体顺序为
`hant`（同步表，保留人工修改）→ `font`（重建码表与 `PC98_TC.bmp`）→
`rom --fresh` → `hex` → `text` → `assets` → `inject` → `check` → `fontcheck` → `verify`。

两个启动脚本只是薄包装（各 3 行，传变体名给 `tools/start_emu.sh`）；
共用主体负责建配置目录 → 链字体 → 改写 toml 里的镜像路径等启动逻辑。
各变体一份模拟器配置目录
（`.emu-cn/zh-Hans/`、`.emu-cn/zh-Hant/`），互不覆盖镜像路径与字体软链，
可以同时开两个模拟器。

繁体是**台湾正体**：规则表 `utils/tw_chars.json`（字级）、`utils/tw_vocab.json`
（词级）、`tools/tw_rules.py`（体例：引号「」、数字全角、女性用「妳」）。
改了规则要 `npm run hant -- --force` → `npm run font` → `npm run hex` →
`npm run text` → `npm run assets` → `npm run inject`，缺一步屏幕上就是旧字形。

## 5. 约定

- 回复与文档用中文；结论必须基于实测（字节级比对 / 逐像素校验），不接受推测。
- 改动后同步 `README.md` 与 `docs/`（`docs/README.md` 是索引）。
- 不引入运行时外部依赖：OpenCC 只作**离线**生成器（`tools/gen_s2t.py`），产物固化为
  静态 JSON（`utils/s2t.json`）。
- 译文表的繁体版由 `tools/make_hant.py` 从简体表生成，之后**人工维护**；同步时不要
  覆盖人工改过的条目。

## 6. 已知的坑（实测结论，别重复踩）

- 字库布局：全角 16×16 单元在 **(行 32+ten, 列 ku)**（JIS 网格转置），字形由
  GNU Unifont 16px 渲染；符号/假名区保留原 BIOS 字形。BMP 是 1bpp、自下而上、
  MSB 在左。
- 反查字库字形时**隧道优先**：译文里的简体字先被隧道字典换成日区字，字库那个码位
  画的仍是简体原字；不还原隧道目标会把「晚/晩」这类同形字认错码位。
- 注入器按**旧载荷**定位；`source_rom` 是自带上游中文译本的底包，`baseline=null`。
  绝大多数新载荷能在镜像里直接找到（no-op），找不到的条目**一律保留底包原文并
  记入 skipped，绝不整份重建/覆盖脚本**——`ear_jp` 与镜像内已装脚本 63 个里有 61 个
  不配套，整份写回会破坏控制码，导致 `Not defined function 0x..` 或
  `必要なファイルが存在しません` 后执行流跑飞（根因见 `docs/10`）。`startIdx/addr`
  只作多命中消歧，绝不作为写入偏移。不要恢复「繁体以简体 `cnHex` 为基线」或
  「定位失败整份兜底」的旧逻辑。
- `fontcheck` 的简体 reverse 必须模拟「中文转日区 → JIS reverse」真实编码路径，
  不能拿 `JIS_DICT.json` 的日文字去比对简体字库；基础字库汉字单元不一致是真缺字，
  不能被笼统计入 BIOS 原字形。`python3 tools/make_variant_font.py --fix-base`
  可修复实际用到的汉字单元并自动备份。
- `ear_read()` 要处理 FAT 空洞（文件偏移 0x2000 处跳过一个簇），跨簇的目录项要拼接。
  唯一实现与 EAR 常量、5 个画面成员表（`IMAGE_MEMBERS`）、镜像 diff 工具都在
  `tools/ear.py`——需要读 EAR 成员的工具一律 import，不要复制常量或函数。
- `utils/index.js` 的 `ReadDword()` 不要原地反转调用方数组。

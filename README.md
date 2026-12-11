# Love Escalator 汉化（PC-98）

本仓库是 PC-98 游戏《Love Escalator》的汉化工程。除了译文和可直接运行的
ROM（成品在 `output_rom/`），这里还沉淀了一套可复用的 PC-98 汉化方法与工具：
HDI/FAT12 结构与等长原地写回、LE 引擎解包与无依赖校验 harness、
ZFC（ECG）图像编解码、SPS 精灵修改、文本栅格化烧入等。
所有结论都做过逐字节验证，过程记录在 [docs/](docs/README.md)
（01 解包 → 07 历史记录）。

PC-98 汉化的资料零散、工具往往是一次性脚本，希望这些经验与工具能帮到后来者
少走弯路——无论是汉化本作，还是迁移到别的 PC-98 游戏。不同引擎/文件格式仍需
按目标游戏重新逆向与验证，但方法论和大部分脚手架可以直接复用。

## ROM 位置

| 目录 | 内容 |
|------|------|
| `source_rom/` | **原版 ROM**（基线，只读） |
| `output_rom/` | **各变体的成品 ROM**：`Love Escalator_CN.zh-Hans.hdi`、`Love Escalator_CN.zh-Hant.hdi` |

构建时先把原版复制到 `output_rom/` 再就地打补丁（`npm run rom` 可单独准备，
`--fresh` 用原版覆盖）。**简 / 繁两个变体都从 `source_rom/` 独立派生**，互不依赖；
菜单构建固定使用 fresh，保证每次回到同一个原版起点。

## 用法

同一套流程有两条入口，做的事完全一样：

| 入口 | 适合场景 | 特点 |
|---|---|---|
| `./menu.sh`（菜单） | 日常使用 | 交互选择，自动按顺序跑完整套步骤，任何一步失败立即停 |
| `npm run <脚本>`（直调） | 只跑某一步、写脚本、CI | 单步执行，需要自己保证顺序和 `VARIANT` |

菜单内部只是把这些 npm 脚本按顺序串起来，并把 `VARIANT` 显式传给每一步，所以
两种方式产出的镜像一致；差别只在「谁来保证顺序和参数」。

### 环境准备

- Node.js + `npm install`（`cn.js` 等，`iconv-lite` 是唯一 npm 依赖）。
- Python 渲染链依赖 `numpy`、`Pillow`，一次性安装：
  `python3 -m pip install -r requirements.txt`。缺这两个库时 `npm run assets`
  会以 `ModuleNotFoundError` 中断（实测 Python 3.13 / numpy 2.5.5 / Pillow 13.0.0）。
- `npm run check` 还需要 32 位 binutils（`as --32`、`ld -m elf_i386`）来构建
  引擎校验 harness。若该 harness 在当前环境段错误（exit -11），不影响文本注入
  与镜像产物，可用 `verify_rom.py` 做字节级结构校验替代。
- OpenCC 无需安装：`tools/gen_s2t.py` 通过 `--opencc-path` 从解压目录导入，
  产物 `utils/s2t.json` 已固化（见 AGENTS.md §5）。

### 方式一：菜单

```
./menu.sh            # 数字菜单：构建 / 运行 / 配置 / 校验 / 状态
npm run menu         # 同上
```

菜单里能做的事：

| 选项 | 做什么 |
|---|---|
| 1 / 2 / 3 | 构建**简体 / 繁体 / 两个版本**（都从原版独立生成；「两个版本」只是顺序执行） |
| 4 / 5 | 运行简体 / 繁体模拟器 |
| 6 | **一键配置环境**：检查并补齐依赖、字库、ROM、模拟器配置 |
| 7 | 校验（引擎逐字节比对 + 字库覆盖 + 成品独立性） |
| 8 | 查看当前状态（镜像 md5、字库、译文表、工具链） |

构建选项等价于按顺序执行
`rom --fresh` → `hex` → `text` → `assets` → `inject` → `check` → `fontcheck` →
`verify`；繁体在前面多两步：`hant`（同步繁体表）→ `font`（重建码表与字库）。

「一键配置环境」会检查 node/npm/python3/wxnp21kai、numpy/PIL、unifont 与各变体
画面字体、原版 ROM、`ear_jp/` 构建素材、输出 ROM、模拟器配置目录；缺什么会列出
对应的 `apt-get install` 命令并询问是否代装，缺繁体字库会自动跑 `npm run font`
生成，缺输出 ROM 会自动准备。

菜单也支持子命令（不进交互界面，便于写脚本）：

```
./menu.sh build hans|hant|both     # 构建
./menu.sh run   hans|hant          # 启动模拟器
./menu.sh setup                    # 一键配置环境
./menu.sh check  [hans|hant|both]  # 校验，默认两者
./menu.sh status                   # 查看状态
```

### 方式二：直接执行 npm 命令

变体由 `VARIANT` 环境变量（部分脚本也接受 `--variant`）选择，默认 `zh-Hans`。
一次完整构建就是下面这一串，顺序不能乱：

```sh
# 简体
npm run rom -- --fresh    # 1. 从 source_rom/ 原版复制，并清空注入状态
npm run all               # 2. hex → text → assets → inject
npm run check             # 3. 引擎逐字节校验 4 个 ECG
npm run fontcheck         # 4. 字库覆盖校验
npm run verify            # 5. 成品独立性与脚本完整性
```

```sh
# 繁体：前面多两步，后面每步带 VARIANT=zh-Hant
npm run hant                                # 0. 同步繁体译文表（人工改过的不动）
VARIANT=zh-Hant npm run font                # 0. 重建繁体码表与 PC98_TC.bmp
VARIANT=zh-Hant npm run rom -- --fresh
VARIANT=zh-Hant npm run all
VARIANT=zh-Hant npm run check
VARIANT=zh-Hant npm run fontcheck
VARIANT=zh-Hant npm run verify
```

注意 `npm run all` 只是 `hex + text + assets + inject` 四步的合并，**不包含**
`rom`：直接跑它是对现有镜像做增量更新；要从原版重新派生，必须先
`rom --fresh`（输出 ROM 不存在时 `rom` 也会自动复制，但仍建议显式加 `--fresh`，
这样每次起点一致）。

脚本速查：

| 命令 | 作用 | 选变体 |
|---|---|---|
| `npm run all` / `npm run cn` | `hex + text + assets + inject` | `VARIANT` |
| `npm run hex` | 重算 `cnHex`，产出 `build/ear_<变体>/` 与 `startup.eqa` | `VARIANT` |
| `npm run text` | 把译文条目等长写回镜像里的 `.EQA` | `VARIANT` |
| `npm run assets` | 按 `staff.txt` / `game.txt` 渲染 ECG / SPS | `VARIANT` |
| `npm run inject` | 把图片成员等长写回镜像 | `VARIANT` |
| `npm run rom -- --fresh` | 从 `source_rom/` 重置该变体输出 ROM | `VARIANT` / `--variant` |
| `npm run font` | 重建变体码表与字体（繁体用） | `VARIANT` / `--variant` |
| `npm run fontcheck` | 字库覆盖校验，不写文件 | `VARIANT` / `--variant` |
| `npm run check` | 用游戏自带解码器逐字节校验 ECG | 仅 `VARIANT` |
| `npm run verify` | 成品是否从原版独立派生、956 份脚本是否完整 | `VARIANT` / `--variant` |
| `npm run hant` | 从简体表同步繁体表（改规则后加 `--force`） | — |

常用最小组合：

- 只改译文：`npm run all`（不用 fresh，增量写回即可）
- 改了用字或字形：先 `npm run font`，再 `npm run all`（不重建字库屏幕上还是旧字形）
- 只改人名：`npm run hex`（`name.js` 产出 `startup.eqa`）+ `npm run text`

## 简 / 繁双变体

`variant.json` 是唯一的开关：选简体走简体管道，选繁体走繁体管道，各产出一份镜像
与一份模拟器字体。完整命令见上面的「方式二」，要点只有两条：

- 两个变体的 `source` 都指向 `source_rom/` 原版，`baseline` 都是 `null`，谁都不以
  对方成品为基线；
- 繁体额外需要 `npm run hant`（同步表）和 `VARIANT=zh-Hant npm run font`
  （重建码表与字库），其余步骤与简体相同，只是带上 `VARIANT=zh-Hant`。

定位问题时可以单独补跑：

```
npm run fontcheck                    # 字库覆盖校验（简/繁字形与编码是否一致）
npm run verify                       # 校验成品从原版独立派生、译文脚本完整、差异不越界
python3 tools/make_variant_font.py --fix-base
                                     # 修复简体正文实际用到的缺失汉字单元（自动备份）
```

启动模拟器（根目录两个专用脚本，各用各的镜像、字体与配置目录）：

```
./start-cn-hans.sh     # 简体：output_rom/Love Escalator_CN.zh-Hans.hdi + PC98_CN.bmp
./start-cn-hant.sh     # 繁体：output_rom/Love Escalator_CN.zh-Hant.hdi + PC98_TC.bmp
```

繁体变体换的不只是译文：游戏里的字符是 JIS 码位，简体繁体共用同一套码位，
繁体字形必须由**另一份字体**提供（本项目实测 `PC98_CN.bmp` 在每个码位上画的是
简体字形，繁体版为 `PC98_TC.bmp`）。详见
[docs/08_变体与字库.md](docs/08_变体与字库.md)。

### 繁体是台湾正体（TW），不是大陆繁体

`table_zhHant.json` / `table2_zhHant.json` 按**台湾正体**生成，规则分三层：

| 层 | 规则表 | 例子 | 规模 |
|---|---|---|---|
| 字级 | `utils/tw_chars.json` | 裏→**裡**、爲→**為**、着→**著**、衆→**眾**、啓→**啟**、峯→**峰**、熒→**螢** | 约 5,800 处 |
| 词级 | `utils/tw_vocab.json` | 軟件→**軟體**、網絡→**網路**、信息→**訊息**、鼠標→**滑鼠**、關系→**關係**、操作系統→**作業系統** | 约 260 处 |
| 体例 | `tools/tw_rules.py` | “”→**「」**、数字全角、女性用**妳** | 引号 85 / 数字 650 / 妳 629 处 |

`npm run hant` 生成（改规则后要 `--force` 重建），随后**必须**依次跑
`npm run font`（重生成码表与 `PC98_TC.bmp`）、`npm run hex`、`npm run text`、
`npm run assets`、`npm run inject`——字形变了不重建字库，屏幕上仍是旧字形。

图片只替换 `BOOTMENU.ECG` / `NAMEENT.SPS` / `NAMEENT1.ECG` / `NAMEENT2.ECG` /
`GAME.ECG` 五个成员；文本按条替换改过的 `.EQA` 条目。两者都只做等长原地覆盖，
FAT、目录项和其他成员保持原样。

两个变体的 `variant.json` `baseline` 都是 `null`：原版镜像里没有中文旧载荷。
`npm run rom -- --fresh` 复制原版时会清空 `build/text_applied.<变体>.json`，
文本注入因此在 fresh 起点上逐行找不到中文旧载荷，改用 `cn.js` 从 `ear_jp` +
变体译文表重建的整份脚本等长写回（差异只落在译文条目内）。增量构建时则以
`text_applied` 记录的上一轮载荷做幂等替换。它不会整包重建
`ear_cn`（`ear_cn` 里 56 个 `.EQA` 与 HDI 内已安装版本不配套，整包注入会在
剧情中报 `必要なファイルが存在しません`）。`npm run pk` / `npm run hdi`
（整包重建与变长替换）仍属废弃路径，现已加拦截，必须显式加 `--force-rebuild`
/ `--force-replace` 才会执行。

角色名表走同一条通路：`npm run hex` 里的 `name.js` 产出 `build/<变体>/startup.eqa`，
`npm run text` 把它整成员等长写回镜像里的 `STARTUP.EQA`（长度必须等于成员
长度 4,667 B）——改人名不再只落在 `ear_cn` 里不生效。

详细格式与原理见 [docs/README.md](docs/README.md)；给 AI 助手/接手者的项目约定
（ROM 位置、不可破坏的不变式、已知的坑）见 [AGENTS.md](AGENTS.md)。
文档配图（署名预览、悬停模拟图）归档在 `docs/img/`，随仓库提交；`preview/`
只是各变体的工作预览目录，不入库。


## Note
- table2.json 是对 table.json 的补充翻译，主要内容是选项，然后是一些自动播放的特殊文本（比如主角出车祸时回忆跟别人对话的情境）

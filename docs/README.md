# Love Escalator 汉化技术文档（索引）

按“解包 → 反编译 → 作图 → 烧入文字 → 烧入内容 → 构建操作 → 历史记录”的顺序编排。
所有结论均经逐字节验证；历史实现记录保留在 07 篇。

| 编号 | 文档 | 内容 |
|------|------|------|
| 01 | [01_解包.md](01_解包.md) | HDI/FAT12、LOVE.EAR 容器、EQAP32 LE 解包、ECG/SPS 结构 |
| 02 | [02_反编译.md](02_反编译.md) | 反汇编方法、ECG 解码算法、关键地址与静态表、引擎校验 harness |
| 03 | [03_作图.md](03_作图.md) | ECG 图像管线、NAMEENT 预览合成、SPS 精灵制作 |
| 04 | [04_烧入文字.md](04_烧入文字.md) | staff 署名、NAMEENT 正文、SPS 按钮文字的烧制配方 |
| 05 | [05_烧入内容.md](05_烧入内容.md) | 等长原地注入 HDI、禁止路径与失败模式、回滚 |
| 06 | [06_npm管道.md](06_npm管道.md) | npm 脚本、素材生成与注入的日常操作流程 |
| 07 | [07_开场画面破解记录.md](07_开场画面破解记录.md) | 开场 ECG 破解的完整历史记录与最终产物 md5 |
| 08 | [08_变体与字库.md](08_变体与字库.md) | 简/繁双变体切换、字库实测结构、繁体码表与字库生成、台湾正体规则 |
| 09 | [09_妳字复核清单.md](09_妳字复核清单.md) | 「妳」字自动判定之外的人工复核清单与裁定结果 |

## 文档配图

文档引用的配图统一归档在 `docs/img/`，**随仓库提交**；`preview/` 是各变体的
工作预览目录（不入库），`npm run assets` 每次重新生成。

| 归档图 | 来源 |
|--------|------|
| `docs/img/hover_sim_nameent1.png`、`docs/img/hover_sim_nameent2.png` | `tools/nameent_sps_patch.py` 生成的悬停/选中按钮模拟图 |
| `docs/img/staff_preview.png`、`docs/img/staff_corner.png` | 开场署名 ECG（BOOTMENU）的整幅预览与角落放大 |

## 关键不变式（任何改动都不得破坏）

1. `output_rom/` 下各变体 ROM 中 `LOVE.EAR` 总长恒为 **25,531,617 B**，
   961 个成员的 start/len 全部不变，只做等长成员覆盖。
2. **不要**用 `npm run pk`（`pack.js` 整包重建）和 `npm run hdi`
   （`FatImage.replaceFile` 变长重排）；原因见 05 篇。
3. 写 HDI 前必须备份（`inject_members.py` 自动生成 `.bak.<时间戳>`）。
4. 每个生成的 ECG 必须通过 `npm run check`（真实引擎解码逐字节比对）。

## 工具地图

| 工具 | 用途 |
|------|------|
| `tools/engine_unpack.py` | EQAP32.EXE（LE）→ freestanding 平坦镜像 |
| `tools/run_engine_ecg.py` | 用真实解码器校验 ECG（构建 i386 harness） |
| `tools/ecg_codec.py` | ECG 纯 Python 编解码（decode/encode/encodeslim） |
| `tools/sps_sprites.py` | NAMEENT.SPS 记录解析/编码 |
| `tools/nameent_preview.py` | NAMEENT 画面预览合成（字形绘制/抹除） |
| `tools/nameent_backfill.py` | 回填 NAMEENT1/2 中文并重编码 |
| `tools/nameent_sps_patch.py` | 生成悬停/选中按钮精灵 |
| `tools/staff_render.py` | staff.txt → 开场署名 ECG |
| `tools/game_render.py` | game.txt → 虚构声明 ECG（GAME.ECG） |
| `tools/inject_members.py` | 5 个成员等长原地写入 HDI |
| `tools/inject_text.py` | 把改动的 `.EQA` 文本条目等长写回 HDI（基线 `build/text_applied.<变体>.json` + git HEAD） |
| `tools/render_planes.py` | 引擎 4 位面转储 → PNG |
| `tools/make_variant_font.py` | 反查字库字形 → 生成变体码表与变体字库，并做覆盖校验 |
| `tools/verify_rom.py` | 校验成品是否从 `source_rom/` 独立派生、译文脚本是否与重建脚本逐字节一致、差异是否都在允许区间 |
| `tools/make_hant.py` | 由简体表生成繁体表（保留人工修改） |
| `tools/gen_s2t.py` | [离线] 用 OpenCC 生成 `utils/s2t.json`（简→繁逐字映射） |
| `tools/variant.py` | Python 侧的变体配置读取 |

## npm 命令

```
npm run rom -- --fresh # 从 source_rom/ 重置该变体输出 ROM（并清空注入状态）
npm run assets   # 生成 build/<变体>/bootmenu.ecg、nameent*.ecg、nameent.sps.new、game.ecg
npm run inject   # 等长写入 HDI（支持 -- --dry-run）
npm run text     # 只把 table*.json 中改动的文本条目等长写回 HDI（支持 --dry-run）
npm run check    # 引擎逐字节校验 4 个 ECG
npm run font     # 生成该变体的码表与字库（繁体变体专用）
npm run fontcheck # 只做字库覆盖校验，不写文件
npm run verify   # 校验成品从原版独立派生、译文脚本完整、差异不越界
npm run hant     # 由简体表同步繁体表（人工改过的不动，--force 重建）
npm run all      # hex + text + assets + inject（npm run cn 同义）
```

变体用 `--variant zh-Hant` 或环境变量 `VARIANT=zh-Hant` 选择，默认简体；
详见 [08_变体与字库.md](08_变体与字库.md)。

## 菜单脚本

`menu.sh`（`npm run menu`）是带数字菜单的入口，覆盖「选版本构建 / 运行 / 一键配置
环境 / 校验 / 看状态」：

| 选项 | 做什么 |
|---|---|
| 1 / 2 / 3 | 构建简体 / 繁体 / 两个版本（都从原版独立生成） |
| 4 / 5 | 运行简体 / 繁体模拟器 |
| 6 | 一键配置环境（依赖、素材、字库、ROM、模拟器配置） |
| 7 | 校验（引擎逐字节 + 字库覆盖 + 成品独立性） |
| 8 | 查看当前状态 |

命令形态：`./menu.sh build hans|hant|both`、`./menu.sh run hans|hant`、
`./menu.sh setup`、`./menu.sh check [hans|hant|both]`、`./menu.sh status`。

菜单只是把既有 npm 脚本按正确顺序串起来：简 / 繁都先 `rom --fresh` 回到
`source_rom/`，繁体另有 `hant` → `font` → `hex` → `text` → `assets` →
`inject` 的重建顺序；两个变体互不依赖，「构建两个版本」只是顺序执行。
详见根目录 [README.md](../README.md)。

## 启动模拟器

```
./start-cn-hans.sh   # 简体：output_rom/Love Escalator_CN.zh-Hans.hdi + PC98_CN.bmp
./start-cn-hant.sh   # 繁体：output_rom/Love Escalator_CN.zh-Hant.hdi + PC98_TC.bmp
```

两个脚本只是薄包装，共用主体在 `tools/start_emu.sh`（建配置目录 → 链字体 →
改写 toml 里的 `HDD1FILE` / `SCSIHDD0` → 启动 wxnp21kai），各变体一份配置目录
`.emu-cn/zh-Hans/`、`.emu-cn/zh-Hant/`，因此可以同时开两个模拟器。

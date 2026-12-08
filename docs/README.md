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

## 关键不变式（任何改动都不得破坏）

1. `Love Escalator_CN.hdi` 中 `LOVE.EAR` 总长恒为 **25,531,617 B**，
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
| `tools/inject_text.py` | 把改动的 `.EQA` 文本条目等长写回 HDI（基线 `build/text_applied.json` + git HEAD） |
| `tools/render_planes.py` | 引擎 4 位面转储 → PNG |

## npm 命令

```
npm run assets   # 生成 build/bootmenu.ecg、nameent*.ecg、nameent.sps.new、game.ecg
npm run inject   # 等长写入 HDI（支持 -- --dry-run）
npm run text     # 只把 table*.json 中改动的文本条目等长写回 HDI（支持 --dry-run）
npm run check    # 引擎逐字节校验 4 个 ECG
npm run all      # hex + text + assets + inject（npm run cn 同义）
```

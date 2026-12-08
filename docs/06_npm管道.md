# 06 npm 管道：素材生成 + 等长原地注入

> 适用于本仓库当前的交付方式。`npm run all` 与 `npm run cn` 等价，都是
> 素材生成 + 等长原地注入。
> 深入的格式与原理说明见 [README.md](README.md)（文档索引）。

## 脚本

| 命令 | 作用 |
|------|------|
| `npm run assets` | 生成 5 个素材：`build/bootmenu.ecg`、`build/nameent.sps.new`、`build/nameent1.ecg`、`build/nameent2.ecg`、`build/game.ecg` |
| `npm run inject` | 把 5 个素材等长写进该变体的成品 ROM（`output_rom/`，先自动备份 `.bak.<时间戳>`） |
| `npm run rom` | 准备输出 ROM：把 `source_rom/` 原版复制到 `output_rom/`；`--fresh` 强制覆盖并清空该变体的文本注入状态 |
| `npm run text` | 把 `table*.json` 中改动过的 `.EQA` 文本条目等长写进 HDI（先自动备份） |
| `npm run all` / `npm run cn` | = `hex` + `text` + `assets` + `inject`，中文版交付命令 |
| `npm run check` | 用游戏自带解码器（EQAP32）逐字节校验 4 个生成 ECG、无需模拟器 |
| `npm run hex` | 重算 `table*.json` 的 `cnHex` 并回写 `ear_cn`；同时产出 `build/startup.eqa`（角色名表，供 `npm run text` 写回镜像） |
| `npm run font` / `npm run fontcheck` | 生成 / 校验该变体的字符表与字体（font 写繁体产物；fontcheck 简 / 繁都可用） |
| `npm run verify` | 校验成品从 `source_rom/` 独立派生、956 份译文脚本与重建脚本逐字节一致、原版→成品差异不越出允许区间 |
| `npm run pk` / `npm run hdi` | **已废弃**：整包重建 EAR 并重排簇，见下文 |
| `npm run menu`（`./menu.sh`） | 数字菜单：选版本构建 / 运行 / 一键配置环境 / 校验 / 看状态 |

变体用 `--variant zh-Hant`（命令行）或 `VARIANT=zh-Hant`（环境变量，npm 脚本用
它把参数透传给一串命令）选择，默认简体；变体细节见 [08_变体与字库.md](08_变体与字库.md)。

`inject` 与 `text` 都支持 `--dry-run`：只报告差异字节数和范围，不写文件。

## 素材来源（全部只读）

- `nameent_backfill.py`：从 `ear_jp/nameent1.ecg`、`ear_jp/nameent2.ecg`（日文原版）上绘制中文，
  `encodeslim` 重编码并补 0 到原成员长度（37,333 / 51,352 B）。
- `nameent_sps_patch.py`：从 `ear_jp/nameent.sps`（md5 `8ce3f2b2…`）
  替换 rec444/445/447/448 悬停/选中图块，输出 72,760 B。
- `staff_render.py`：读项目根目录 `staff.txt`，在 `assets/bootmenu.base.ecg`
  （未签名原版，109,584 B，md5 `4674ece8…`）左下角绘制署名：
  DejaVu Sans Bold 17px、纯黑（索引 0）、无描边、行距 19px、x=6；
  从最后一行往上排，总高 `len(lines)*19`。
  编码位流必须 ≤109,528 B，超出即报错（需缩短文本）。
- `game_render.py`：读项目根目录 `game.txt`（虚构声明三行），在
  `assets/game.base.ecg`（原版 2,296 B，md5 `56652321…`）上绘制：
  Source Han Sans SC Medium 23px、白字（索引 15）、蓝底（索引 12）、
  三行居中对齐，行顶 157/188/221；编码后补 0 到 2,296 B。

## 注入方式（为什么不用 pk/hdi）

- `pack.js` 会从 `ear_cn` 整包重建 EAR：其中 56 个 `.EQA` 与游戏内安装版本不配套，
  会在剧情中报 `必要なファイルが存在しません`。**不要用**。
- `hdi.js`（`FatImage.replaceFile`）是变长替换并重排簇，有启动异常风险。**不要用**。
- 两个脚本现在都会在启动时打印禁止原因并退出（退出码 1），必须显式加
  `--force-rebuild` / `--force-replace` 才会继续。
- `inject_members.py` 只做 5 段等长覆盖（写入 `output_rom/` 下的该变体成品）：成员在镜像中连续存放，
  物理地址 = `0x184A00 + 成员起始偏移`：

| 成员 | start | len |
|------|-------|-----|
| BOOTMENU.ECG | 3,052,702 | 109,584 |
| NAMEENT.SPS | 14,424,418 | 72,760 |
| NAMEENT1.ECG | 14,497,178 | 37,333 |
| NAMEENT2.ECG | 14,534,511 | 51,352 |
| GAME.ECG | 13,526,014 | 2,296 |

  写前断言：新素材长度必须等于成员长度、ECG 位置附近应有 `ZFC\x1a` 魔数、
  所有差异字节必须落在 5 个成员区间内，否则拒绝写入。
  FAT、目录项、其他 956 个成员均不动，`LOVE.EAR` 总长保持 25,531,617 B。

## 文本注入（inject_text.py）

`npm run hex` 只重算 `table*.json` 的 `cnHex`，不会碰 HDI；`npm run text`
负责把真正改动过的条目写进镜像：

- 基线：`build/text_applied.<变体>.json`（本工具上次写入的新 `cnHex` 及其落位偏移）。
  两个变体的 `variant.json` `baseline` 均为 `null`；从原版 fresh 起点构建时
  `npm run rom -- --fresh` 会清空这个状态，因此没有中文旧载荷，所有条目都要处理；
- 增量构建时只处理 `cn` / `cnHex` 相对 `text_applied` 发生变化的条目；fresh 起点
  没有基线记录，不会跳过任何条目；
- **先按旧 `cnHex` 定位再替换**。同一脚本里同一句译文可能出现多次，此时用
  位置锚点消歧：`table.json` 用 `startIdx`（`cn.js` 写入的日文槽位偏移）、
  `table2.json` 用 `addr`，取离锚点最近的命中；再用一个单调递增的游标保证
  条目按文件顺序落位。锚点缺失或两个候选距离相同时**中止并报错**，
  不会静默改错地方；
- 旧载荷完全不存在时，只有新载荷确实在脚本里才算「已写入」；两者都找不到时
  改用整份脚本 `build/ear_<变体>/<script>` 写回（`cn.js` 从 `ear_jp` + 译文表
  重建，等长，差异只在译文条目内），长度不等则中止；
- 角色名表：`STARTUP.EQA` 整成员用 `build/<变体>/startup.eqa` 覆盖（等长，长度不符
  即中止），因此 `name.js` 改人名能真正进到镜像里；
- 断言成员长度不变、差异字节全部落在该成员区间内；`--dry-run` 只报告；
- 成功后备份 HDI、原子替换，并把新 `cnHex` 与落位偏移记入
  `build/text_applied.<变体>.json`。重复执行同一批改动为 0 差异。

注意：本工具不重新打包分组。单个条目的槽位长度变化只要不改变整个脚本长度
（如这次 47+48 → 43+52）即可；否则会因长度断言失败而拒绝写入。

## 日常流程

1. 改署名：编辑 `staff.txt` 后 `npm run assets`，看 `preview/<变体>/` 下的预览。
2. 确认后 `npm run inject`（或直接 `npm run all`），用模拟器实机验证。
3. 改译文：直接编辑 `table*.json` 的 `cn`，然后 `npm run all`；
   `hex` 重算 `cnHex`，`text` 只把变化的条目等长写回 HDI。
   不要用 `pk`/`hdi` 整包重打。
4. 繁体变体：先 `python3 tools/make_hant.py` 生成/同步繁体表（人工改过的条目
   不会被覆盖），`VARIANT=zh-Hant npm run font` 生成字库，再
   `VARIANT=zh-Hant npm run rom -- --fresh` 从原版重置镜像，最后
   `VARIANT=zh-Hant npm run all` 与 `npm run fontcheck`。它与简体构建互不依赖。
5. 不想记命令顺序就跑 `./menu.sh`（数字菜单）：1/2/3 选版本构建、4/5 运行、
   6 一键配置环境（检查并补齐依赖、素材、字库、ROM、模拟器配置）、7 校验、8 看状态。
   菜单只是把上面的命令按正确顺序串起来，并显式传 `VARIANT`，不受调用者环境里
   `VARIANT` 的影响。

注：`assets/bootmenu.base.ecg` 是从干净底包（现放在 `source_rom/`，md5 `1c7390a0…`）
提取的未签名原版；若换底包需重新提取。

## 引擎校验工具（不需要 unlove）

仓库已自带所需全部输入，`/home/edo/unlove` 不再是构建依赖。

- `tools/engine/EQAP32.EXE`：引擎本体（LE 32 位，从 L.O.V.E. 目录拷贝，89,352 B）。
- `tools/engine_unpack.py`：LE 分页加载 + 重定位，再把 `out 0x7c/0x7e`、
  `int 0x31/0x21` 共 26 字节 NOP 掉，生成 freestanding 镜像
  `build/engine/eqap32_run.bin`（1,535,712 B，VA == 文件偏移）。
- `tools/run_engine_ecg.py`：用 `as`/`ld` 构建 i386 harness，加载 ECG 并调用
  VA `0x17270` 的解码器，导出 256000 B 中间图像；默认与
  `tools/ecg_codec.decode_ecg` 比较，一致则输出 `ENGINE_MATCH`。
  `--out` 指定输出路径，`--no-verify` 只导出，`--keep` 保留临时 harness。
- `tools/engine/stub.S`、`harness_raw.S.tmpl`：harness 源码（路径模板化）。
- `tools/render_planes.py`：把引擎导出的 4 位面（B/R/G/E 各 `0x7d00`）渲染成 PNG，
  调色板取自 ECG 头。

依赖：`as`、`ld`（binutils，需支持 `elf_i386`）。

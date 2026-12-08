# Love Escalator 汉化（PC-98）

本仓库是 PC-98 游戏《Love Escalator》的汉化工程。除了译文和可直接运行的
`Love Escalator_CN.hdi`，这里还沉淀了一套可复用的 PC-98 汉化方法与工具：
HDI/FAT12 结构与等长原地写回、LE 引擎解包与无依赖校验 harness、
ZFC（ECG）图像编解码、SPS 精灵修改、文本栅格化烧入等。
所有结论都做过逐字节验证，过程记录在 [docs/](docs/README.md)
（01 解包 → 07 历史记录）。

PC-98 汉化的资料零散、工具往往是一次性脚本，希望这些经验与工具能帮到后来者
少走弯路——无论是汉化本作，还是迁移到别的 PC-98 游戏。不同引擎/文件格式仍需
按目标游戏重新逆向与验证，但方法论和大部分脚手架可以直接复用。

## 用法

`npm run all` 就是中文版交付命令（等价于 `npm run cn`）：

```
npm run all       # = hex（重算 cnHex）+ text（把改过的 .EQA 文本等长写回 HDI）
                  #   + assets（按 staff.txt / game.txt 生成署名与画面）+ inject（等长写回图片成员）
npm run check     # 用游戏自带解码器逐字节校验生成的 ECG，无需模拟器
```

图片只替换 `BOOTMENU.ECG` / `NAMEENT.SPS` / `NAMEENT1.ECG` / `NAMEENT2.ECG` /
`GAME.ECG` 五个成员；文本按条替换改过的 `.EQA` 条目。两者都只做等长原地覆盖，
FAT、目录项和其他成员保持原样。

文本注入以 `build/text_applied.json` + git HEAD 的 `table*.json` 作为“已安装
基线”，只搜索并替换内容真正变化的条目；重复执行是幂等的。它不会整包重建
`ear_cn`（`ear_cn` 里 56 个 `.EQA` 与 HDI 内已安装版本不配套，整包注入会在
剧情中报 `必要なファイルが存在しません`）。`npm run pk` / `npm run hdi`
（整包重建与变长替换）仍属废弃路径，现已加拦截，必须显式加 `--force-rebuild`
/ `--force-replace` 才会执行。

角色名表走同一条通路：`npm run hex` 里的 `name.js` 产出 `build/startup.eqa`，
`npm run text` 把它整成员等长写回镜像里的 `STARTUP.EQA`（长度必须等于成员
长度 4,667 B）——改人名不再只落在 `ear_cn` 里不生效。

详细格式与原理见 [docs/README.md](docs/README.md)。


## Note
- table2.json 是对 table.json 的补充翻译，主要内容是选项，然后是一些自动播放的特殊文本（比如主角出车祸时回忆跟别人对话的情境）

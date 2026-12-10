#!/bin/sh
# 启动 Love Escalator 繁體中文（wxnp21kai）——薄包装，主体在 tools/start_emu.sh
#
# 用法：
#   ./start-cn-hant.sh                 # 启动繁體中文
#   ./start-cn-hant.sh --fullscreen    # 其余参数转交给模拟器
exec sh "$(dirname -- "$0")/tools/start_emu.sh" zh-Hant "$@"

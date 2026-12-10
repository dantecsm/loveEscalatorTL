#!/bin/sh
# 启动 Love Escalator 简体中文（wxnp21kai）——薄包装，主体在 tools/start_emu.sh
#
# 用法：
#   ./start-cn-hans.sh                 # 启动简体中文
#   ./start-cn-hans.sh --fullscreen    # 其余参数转交给模拟器
exec sh "$(dirname -- "$0")/tools/start_emu.sh" zh-Hans "$@"

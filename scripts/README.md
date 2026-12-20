# 工程脚本

只维护可重复使用的工程入口。操作权限见[根规则](../AGENTS.md#沟通与协作)，实际命令见[开发指南](../docs/development.md#常用命令)。

| 入口 | 用途与边界 |
|---|---|
| [start_astrophoto_dev_host.ps1](start_astrophoto_dev_host.ps1) | 默认从项目回到原 ComfyUI 根，调用该宿主的 .venv 和 main.py。传入已有端口与设备参数，为子进程设置开发数据根及 MCP 端口。不会另建宿主，也不负责停止占用端口的进程。 |
| [ci_tests.py](ci_tests.py) | 从仓库根按 `core`、`business` 或 `all` 运行公共后端，额外参数交给 pytest |
| [release.py](release.py) | 同步依赖与发行元数据、检查和打包。构建授权不包含发布 |

重启前核对[原实例与恢复条件](../docs/development.md#宿主验证)，保留实际设备参数。前端已由 watch 生成对应产物时，核对加载版本即可。一次性文件放在 .artifact/temp/，性能实验见[实验规范](../benchmark/README.md)。

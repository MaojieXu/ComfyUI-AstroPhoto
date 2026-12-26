# 工程脚本

只维护可重复使用的工程入口。操作权限见[根规则](../AGENTS.md#沟通与协作)，实际命令见[开发指南](../docs/development.md#常用命令)。

| 入口 | 用途与边界 |
|---|---|
| [start_astrophoto_dev_host.ps1](start_astrophoto_dev_host.ps1) | [日常开发统一入口](../docs/development.md#日常开发启动)。复用或并行启动原 ComfyUI 与本工作树 Vite 监听，返回 URL、进程和耗时。冲突时退出，不停止进程。 |
| [local_tests.py](local_tests.py) | [本地分级入口](../docs/testing/execution.md#本地分级入口)。`quick` 选用例或文件，`targeted` 选模块或路径，`public` 和 `full` 仅在全量授权范围内执行。`--plan` 只预览 |
| [ci_tests.py](ci_tests.py) | 从仓库根按 `core`、`business` 或 `all` 运行公共后端，额外参数交给 pytest |
| [check_standards.py](check_standards.py) 和 [check_policy.py](check_policy.py) | [全量命名与文档诊断](../docs/standards/naming.md#本地检查)及维护权限检查。只读，不执行重命名 |
| [check_semantic_rename.ps1](check_semantic_rename.ps1) | [Windows 逐文件命名任务](../docs/development.md#命名任务的-windows-入口)的环境预检、清单、标准检查、Ruff 和专项测试 |
| [check_architecture.py](check_architecture.py) 和 [check_i18n.py](check_i18n.py) | 静态检查[模块依赖](../docs/backend/architecture.md)及[中英文资源](../docs/development.md#文案归属) |
| [release.py](release.py) | 同步依赖与发行元数据、检查和打包。构建授权不包含发布 |

重启前核对[原实例与恢复条件](../docs/development.md#宿主验证)，保留实际设备参数。前端已由 watch 生成对应产物时，核对加载版本即可。一次性文件放在 .artifact/temp/，性能实验见[实验规范](../tests/performance/README.md)。

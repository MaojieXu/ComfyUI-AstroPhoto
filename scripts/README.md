# 工程脚本

开发者、CI 或多个流程直接依赖的工具放在这里。专用脚本随所属 Skill 维护。[操作权限](../AGENTS.md#沟通与协作) · [常用命令](../docs/dev-host.md#常用命令)

| 入口 | 用途与边界 |
|---|---|
| [start_astrophoto_dev_host.ps1](start_astrophoto_dev_host.ps1) | [日常开发统一入口](../docs/dev-host.md#日常开发启动)。复用或并行启动原 ComfyUI 与本工作树 Vite 监听，返回 URL、进程和耗时。冲突时退出，不停止进程。 |
| [local_tests.py](local_tests.py) | 见[本地入口](../docs/testing.md#本地分级入口)。`quick` 也接受集成用例，没有自动限时。日常按需精确选一个轻量目标，遵守[行为测试预算](../docs/testing.md#行为测试预算与停止)。`--plan` 只预览 |
| [ci_tests.py](ci_tests.py) | CI 或明确授权对应范围时，从仓库根按 `core`、`business` 或 `all` 运行公共后端，额外参数交给 pytest |
| [check_standards.py](check_standards.py) 和 [check_policy.py](check_policy.py) | [定向命名与文档诊断](../docs/standards/naming.md#本地检查)及维护权限检查。只读，不执行重命名 |
| [共享词表](standards/vocabulary.json) | 术语检索与前后端静态检查共用。修改需独立规则维护授权 |
| [check_architecture.py](check_architecture.py) 和 [check_i18n.py](check_i18n.py) | 静态检查[模块依赖](../docs/backend/architecture.md)及[中英文资源](../docs/development.md#文案归属) |
| [release.py](release.py) | 同步依赖与发行元数据、检查和打包。构建授权不包含发布 |

重启前核对[原实例与恢复条件](../docs/dev-host.md#宿主验证)，保留实际设备参数。前端已由 watch 生成对应产物时，核对加载版本即可。一次性文件放在 .artifact/temp/，性能实验见[实验规范](../tests/performance/README.md)。

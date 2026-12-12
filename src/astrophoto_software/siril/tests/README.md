# Siril 测试说明

`src/astrophoto_software/siril/tests/` 负责 Siril 的 Python 行为测试，包括命令生成、进程树、会话清理、节点声明与 Schema。Siril 前端组件与客户端测试统一放在 `src/frontend/tests/`。

## 与项目测试的分工

- 核心与 Siril 的交互仍在根 `tests/` 验证。例如 `tests/backend/test_fits_png.py` 使用 Siril 的 FITS 预处理，`tests/integration/test_canvas_api.py` 导入 `SirilBundle` 和预览模块。这些测试依赖 Siril 源码。
- 迁移时保留两个整文件例外。`integration/test_siril_api.py` 也验证未装配 Siril 时的路由边界（D3）。`units/test_siril.py` 保留输入解析、FITS 检查和存储配置相关的项目级断言（D4）。单跑根 `tests/` 不覆盖这些断言。

## 目录

| 目录 | 内容 | 来源 |
| --- | --- | --- |
| `units/` | 后端单元与契约，文件名沿用 `test_siril*.py` | 原 `tests/backend/` |
| `nodes/` | 节点命令、Schema 与注册契约 | 原 `tests/nodes/` 的 Siril 部分 |
| `integration/` | 真实 aiohttp 路由与可选真实 CLI | 原 `tests/integration/test_siril_api.py` |
| `fixtures/siril_schema.json` | 66 个 Siril 节点的输入输出快照，手工维护，无生成器 | 原 `tests/nodes/` |

## 运行

从仓库根执行；Siril 测试树在 `testpaths` 内，`uv run pytest` 会一并收集。

```sh
uv run pytest src/astrophoto_software/siril/tests
uv run pytest src/astrophoto_software/siril/tests/units
uv run pytest src/astrophoto_software/siril/tests/nodes
uv run pytest src/astrophoto_software/siril/tests/integration -m "not host"
uv run pytest src/astrophoto_software/siril/tests/units/test_siril_process_tree.py
```

宿主替身与子进程 `PYTHONPATH` 由 `tests/support/host_doubles.py` 提供，本目录 `conftest.py` 只做导入；不要在此复制一份替身。`tests/support` 缺失时收集阶段会失败，而不是静默跳过。

## 环境变量

| 变量 | 作用 | 未设置时 |
| --- | --- | --- |
| `ASTROPHOTO_SIRIL_TEST_CLI` | 为读取该变量的 pytest 用例和前端完整验证指定 Siril 1.4.5 可执行文件 | 依赖该变量的 pytest 用例跳过，前端完整模式报错 |
| `ASTROPHOTO_SIRIL_TEST_FITS` | 前端 `siril-host.mjs` 完整模式使用的真实 FITS | 完整模式报错 |
| `ASTROPHOTO_SIRIL_EVIDENCE` | 前端 `siril-host.mjs` 完整模式的证据目录和测试工作区父目录 | 完整模式报错 |

另有用例直接检查 `C:/Program Files/Siril/bin/siril-cli.exe`，例如 `units/test_siril_region_fill.py` 和 `units/test_siril_richardson_lucy.py`。文件存在时，即使没有设置 CLI 环境变量也会启动真实程序。运行前核对安装路径，使用隔离环境。通过 `-v -rs` 区分实际执行与跳过的用例。

前端 `--registration-only` 模式只需 `COMFYUI_TEST_URL`。解板插件的路径由宿主生产环境变量 `ASTROPHOTO_SIRIL_ASTROMETRY` 配置，相关测试用 `monkeypatch` 注入。

## 快照维护

Python 节点测试 `test_background.py`、`test_rgb_composition.py`、`test_siril_registration.py` 依据 `__file__` 读取 `fixtures/siril_schema.json`。前端宿主脚本 `siril-host.mjs` 和 `siril-presentation.mjs` 依据 `import.meta.url` 读取同一份快照。修改节点端口后同步快照与 `locales/zh/nodeDefs.json`，并单独核对两条前端路径。

## 未覆盖

- 真实 Siril 1.4.5 的全量命令矩阵（需要 `ASTROPHOTO_SIRIL_TEST_CLI` 与样本数据）。
- 真实宿主中的画布交互与结果发布（由 `src/frontend/tests/host/` 的两个脚本负责，见 [前端测试说明](../../../frontend/tests/README.md)）。
- Windows 进程树回收只在 Windows 上执行，其他平台该用例 skip。

# Siril 测试说明

`src/astrophoto_software/siril/tests/` 只放 Siril 软件自身的行为测试：命令生成、进程树、会话清理、节点声明与 Schema。业务核心如何调用 Siril 的接缝测试留在根 `tests/`，例如 `tests/backend/test_fits_png.py`、`tests/integration/test_canvas_api.py`；这些断言在删除 Siril 后仍然成立。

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
| `ASTROPHOTO_SIRIL_TEST_CLI` | 指向官方 Siril 1.4.5 可执行文件，启用真实 CLI 用例 | 相应用例 skip，原因写在 `-rs` 输出 |
| `ASTROPHOTO_SIRIL_ASTROMETRY` | 指向真实 Astrometry 配置，启用解板用例 | skip |
| `ASTROPHOTO_SIRIL_TEST_FITS` | 前端 `siril-host.mjs` 使用的真实 FITS | 由该脚本报错 |
| `ASTROPHOTO_SIRIL_EVIDENCE` | 前端 `siril-host.mjs` 的证据输出目录 | 由该脚本报错 |

`ASTROPHOTO_TEST_ENV` 只用于隔离运行环境，不改变断言。真实 CLI 用例会产生子进程与磁盘写入，运行前确认指向的二进制与工作目录，不要把生产数据根或正式处理目录指给它。

## 快照维护

`fixtures/siril_schema.json` 被三处 Python 测试（`nodes/test_background.py`、`nodes/test_rgb_composition.py`、`nodes/test_siril_registration.py`）和两个前端宿主脚本（`src/frontend/tests/host/siril-host.mjs`、`siril-presentation.mjs`）按 `__file__` 相对路径读取。修改节点端口后同时更新快照与 `locales/zh/nodeDefs.json`；前端脚本不在 pytest 内，路径写错只会在实际运行那两个脚本时报 ENOENT。

## 未覆盖

- 真实 Siril 1.4.5 的全量命令矩阵（需要 `ASTROPHOTO_SIRIL_TEST_CLI` 与样本数据）。
- 真实宿主中的画布交互与结果发布（由 `src/frontend/tests/host/` 的两个脚本负责，见 [前端测试说明](../../../frontend/tests/README.md)）。
- Windows 进程树回收只在 Windows 上执行，其他平台该用例 skip。

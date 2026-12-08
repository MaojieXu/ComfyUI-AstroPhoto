# Lane D 报告：固定用户目录数据根与开发测试隔离

## 范围与结论
- 已完成：生产数据根固定为当前用户目录下的 `~/.astrophoto`，路径解析不再读取任何覆盖环境变量；`ASTROPHOTO_HOME` 的产品入口、错误分支和来源标注已移除。
- 已完成：自动化测试与开发宿主的隔离方式改为重定向用户配置（`HOME`/`USERPROFILE`），不再设置 `ASTROPHOTO_HOME`。
- 未改动：`astrophoto/storage/*`（含 `data_root.py` 搬迁实现和生命周期）、`mcp/`、`extension/`、`frontend/`、`docs/*.md`。搬迁实现与其测试仍存在，由父 Agent 另行评估。
- 关联验收项：A01（正式根 = 当前用户目录 `.astrophoto`，产品入口不可配置其他根）已覆盖；A02（导入、`bootstrap`、`on_load` 不创建根）已覆盖；A11 中 `ASTROPHOTO_HOME` 部分已覆盖，`ASTROPHOTO_MCP_LOG_DATA_ROOT` 属于 lane C；A12 只在产品路径入口层面成立，搬迁的 HTTP、前端与存储实现仍存在（见“剩余搬迁表面”）。

## 实现
### 1. 生产路径解析
- `astrophoto/core/paths.py`：`data_home()` 只返回 `Path.home() / ".astrophoto"`，不再接受 `environ`，不再读取 `ASTROPHOTO_HOME`，不再抛 `ConfigurationError`，仍不做 `exists()`/`mkdir()`/扫描/建库。同时删除仅为覆盖分支存在的 `Mapping` 与 `ConfigurationError` 导入。
- `astrophoto/core/config.py`：`load_config()` 去掉已无意义的 `environ` 参数，改为调用 `data_home()`；删除 `Mapping` 导入。`pyproject.toml` 身份读取失败仍抛 `ConfigurationError`，因为那是真实环境错误，不再被“回退到默认根”掩盖。
- `astrophoto/host/bootstrap.py`：
  - 删除 `ASTROPHOTO_HOME` 环境判断、`source = "ASTROPHOTO_HOME"` 标注、`config_error` 分支与 `load_config({})` 回退；`config` 为 `None` 时直接 `load_config()`。
  - 删除 `Runtime.storage_source` 属性与 `_lifecycle(..., source=..., config_error=...)` 参数；`StorageLifecycle` 自身默认 `source="default"` 保持不变（`astrophoto/storage/lifecycle.py` 不在本 Lane）。
  - `initialize_storage_runtime` 同步改为不传递 `source`。

### 2. 开发宿主脚本
- `scripts/start_astrophoto_dev_host.ps1`：改为创建 `.artifact\dev-home` 并在启动宿主前设置 `$env:USERPROFILE = $hostHome`，数据根因此解析为 `.artifact\dev-home\.astrophoto`；删除 `$env:ASTROPHOTO_HOME` 与随之无用的 `$dataRoot`。Windows 上 `Path.home()` 走 `USERPROFILE`，脚本为 Windows 专用（`$hostRoot\.venv\Scripts\python.exe`），因此不额外设置 `HOME`。PowerShell 语法解析通过。

### 3. 测试更新
- `tests/conftest.py`：`extension` fixture 在既有 `HOME`/`USERPROFILE` 重定向基础上，把隔离用户目录 `home` 一并暴露到 yield 的命名空间，使“数据根 = `home/.astrophoto`”在测试中可读、可核验。
- `tests/backend/test_core.py`（重写）：
  - `test_import_and_config_do_not_create_directories`：导入/重载 `astrophoto.core.paths` 与 `load_config()` 后根路径为隔离用户目录下的 `.astrophoto`，用户目录无任何新条目。
  - `test_data_home_follows_the_redirected_user_profile`：`Path.home()` 重定向被采纳，且不创建根。
  - `test_astrophoto_home_does_not_move_the_root`：`ASTROPHOTO_HOME` 与 `HOME` 冲突时（两者指向不同目录），路径与配置仍解析到用户目录，旧路径不被创建。
  - `test_invalid_astrophoto_home_is_ignored`：`""`、`" "`、`"relative/data"` 等旧“非法值”不再报错，也不分流。
  - `test_bootstrap_does_not_create_the_root_before_open`：`bootstrap()` 组装运行时后 `not_open`，用户目录仍为空（对应 on_load 前的 A02）。
  - 删除原 `test_invalid_home`（`data_home({...})` 抛错的断言），因为该产品行为已被取消。
- `tests/integration/test_status_api.py`：两处测试改用 `extension.home / ".astrophoto"` 作为根，不再设置 `ASTROPHOTO_HOME`；`on_load`、状态查询、被拒开库后仍断言根不存在，开库后断言根内出现 `database/assets.db`。
- `tests/integration/test_siril_api.py`：两处 `ASTROPHOTO_HOME` 行直接删除——这两个测试已使用 `extension` fixture，隔离由 fixture 提供；其中不涉及根路径断言。
- `tests/integration/test_storage_api.py`：`test_invalid_storage_config_preserves_status_route` 改为 `test_unexpected_data_root_content_preserves_status_route`，在 `extension.home / ".astrophoto"` 内预置无关文件，仍断言 `waiting_user` / `TARGET_NOT_EMPTY` 且该文件未被改动。名称改为描述实际条件（根内已有未知内容），历史引用见 `.agents/features/archive/paused/refactor/2026-12-06_V1遗留收尾/evidence/V1-AUDIT-台账.md`。

## 开发与测试隔离机制
- 自动化测试：`tests/conftest.py` 的 `extension` fixture 为每个测试新建 `tmp_path/home` 并设置 `HOME`、`USERPROFILE`；生产代码只通过 `Path.home()` 解析，因此测试数据根落在 `tmp_path/home/.astrophoto`，与真实用户目录无关。显式传 `AppConfig` 的测试（如 `tests/integration/test_storage_init.py`、`test_storage_api.py` 的 fixture）保持原有注入方式，不受环境影响。
- 开发宿主：`scripts/start_astrophoto_dev_host.ps1` 以 `.artifact\dev-home` 作为 `USERPROFILE` 启动宿主，宿主与同进程 MCP 的 `Path.home()` 都落在该隔离目录内。
- 不依赖 `ASTROPHOTO_HOME`：生产解析不读任何覆盖变量，测试注入机制不会泄漏到产品入口。

## 命令与结果
工作目录：仓库根目录，独立 uv 环境。

| 命令 | 结果 |
| --- | --- |
| `uv run ruff check astrophoto` | All checks passed |
| `uv run ruff check tests/backend/test_core.py tests/conftest.py tests/integration/test_status_api.py tests/integration/test_siril_api.py tests/integration/test_storage_api.py` | All checks passed |
| `uv run pytest tests/backend/test_core.py -q` | 7 passed |
| `uv run pytest tests/integration/test_status_api.py tests/integration/test_storage_api.py -q` | 67 passed |
| `uv run pytest tests/integration/test_siril_api.py -q` | 3 passed, 1 skipped（需要 `ASTROPHOTO_SIRIL_TEST_CLI` 的真实 Siril 用例） |
| `uv run pytest tests/backend tests/integration -q -m "not host"` | 1054 passed, 58 skipped, 1 failed, 1 deselected，用时 309.66s |
| `uv run pytest tests/backend/test_storage.py::test_copy_name_race_finishes_without_leaving_staged_bytes -q`（单独复现） | 1 failed（与本次改动无关，见下） |
| 基线对照：`git archive HEAD` 解包到临时目录，用同一 `.venv` 运行同一用例 | 1 failed（HEAD 上同样失败，证明为既有失败） |
| `USERPROFILE=.../<隔离目录> ASTROPHOTO_HOME=.../<旧目录> uv run python -c "data_home(); load_config().data_home"` | 输出均为隔离目录下的 `.astrophoto`；两个目录事后都不存在，证明解析不建目录 |
| `powershell -NoProfile` 对 `scripts/start_astrophoto_dev_host.ps1` 做 `Parser::ParseFile` | parse ok（仅语法解析，未启动宿主） |

失败项说明：`tests/backend/test_storage.py::test_copy_name_race_finishes_without_leaving_staged_bytes` 在等待并发导入检查点 15 秒处超时；在未修改的 HEAD 快照上同样失败，且该用例直接注入临时根、不读取 `HOME`/`ASTROPHOTO_HOME`，因此不是本次改动引入。

## 已核验与未核验
- 已核验（源码检查 + 自动化测试，真实文件与真实 SQLite）：
  - 生产路径解析指向当前用户目录、不受 `ASTROPHOTO_HOME` 影响、解析过程不建目录。
  - 导入模块、`load_config()`、`bootstrap()` 不创建数据根；`on_load` 与状态查询阶段根不存在，开库后创建数据库。
  - 根内已有未知内容时仍报 `TARGET_NOT_EMPTY` 且不覆盖用户内容。
- 未核验：
  - 未启动真实 ComfyUI 宿主，`scripts/start_astrophoto_dev_host.ps1` 只做了语法解析；`USERPROFILE` 重定向在真实宿主进程中的效果（宿主自身临时目录、MCP 日志落点、`/system_stats` 可用性）未实际运行验证。
  - 未执行需要真实 Siril 的用例（`ASTROPHOTO_SIRIL_TEST_CLI`）。
  - 未验证多实例锁、搬迁、清理与异常退出等场景（不属于本 Lane）。
  - 未运行 `mcp/tests`；本 Lane 未改动 MCP 代码，但 MCP 日志根仍读取 `ASTROPHOTO_HOME`（见下）。

## 剩余搬迁与自定义根表面（未删除，需父 Agent 评估）
- `astrophoto/storage/data_root.py`：`DataRoots.plan/move/rollback`、`config/root-catalog`、`root-link`/`TRANSFER_MARKER` 等搬迁实现及其测试（`tests/backend/test_storage.py`、`tests/backend/test_storage_init.py`、`tests/integration/test_storage_data_root_relocation.py`）。
- `astrophoto/storage/lifecycle.py`：`relocate`/`_finish_relocate`/`_relocation` 状态与 `status()["data_root"]["source"]` 字段；`source` 现恒为 `"default"`，`_config_error` 分支仍留在生命周期中但已无生产调用方传入。
- HTTP 契约：`astrophoto/storage/routes.py:205` `POST /storage/data-root/preflight`、`:207` `POST /storage/data-root/move`。
- 前端：`frontend/src/api/status.ts:99,110` 的搬迁请求、`frontend/src/features/storage/DataRootSection.vue` 的搬迁表单与 `source` 展示；`frontend/src/api/storage.ts:14` 仍要求 `data_root.source` 字段。
- MCP 日志：`mcp/src/astrophoto_mcp/runtime/runlog.py:39` 仍以 `ASTROPHOTO_MCP_LOG_DATA_ROOT` 或 `ASTROPHOTO_HOME` 决定日志根，属于 lane C；A11 要求产品路径不被这些旧配置分流，需要 lane C 移除 `ASTROPHOTO_HOME` 回退（`ASTROPHOTO_MCP_LOG_DATA_ROOT` 的取舍由其决定）。
- 缓存等其他 `Path.home()` 使用（`astrophoto/storage/paths.py`、`extension/siril/software.py`）是宿主机外部程序检测/路径安全判断，不是数据根配置入口。

## 需要的文档更新（父 Agent 执行，本 Lane 未改）
- `docs/architecture.md:23`：删除“可用 `ASTROPHOTO_HOME` 指定”，明确数据根固定为当前用户目录。
- `docs/development.md:54-55`：开发宿主启动示例改为设置 `USERPROFILE`（或 `HOME`）到 `.artifact\dev-home`，并说明数据根为 `.artifact\dev-home\.astrophoto`。
- `docs/development.md:142`：预览用环境变量段落中的 `ASTROPHOTO_HOME` 需改为隔离用户配置下的路径。
- `docs/development.md:263`：“`ASTROPHOTO_HOME` 可设为绝对目录”需删除，改为通过隔离用户配置获得测试根。
- `docs/modules/storage.md:117`：初始配置根“也可以用 `ASTROPHOTO_HOME` 指定”需删除（该段同时描述 `root-catalog`/`root-link` 搬迁记录，其存废待搬迁评估结论）。
- `docs/modules/storage.md:180`：`DEV_SCHEMA_RESET_REQUIRED` 的处理方式不能再要求用户指向新的 `ASTROPHOTO_HOME`，需改为隔离用户配置或按新的重建规则表述；同段“整库搬迁沿用上述存储规则”需与搬迁存废结论一致。
- `README.md:44`、`benchmark/README.md:7`：启动示例/基准说明中的 `ASTROPHOTO_HOME` 需改为隔离用户配置，并写明标记文件应创建在隔离根内。
- `frontend/src/i18n/locales/{en,zh}/sidebar.json:469` 的 `ASTROPHOTO_HOME: "Environment override"` 文案：`data_root.source` 已恒为 `default`，该键与 `DataRootSection.vue:124` 的来源展示需由前端 Lane 决定删除或改写。

## 备注
- `scripts/start_astrophoto_dev_host.ps1` 在本 Lane 开始前已有未提交的端口检查与日志重定向改动（工作区并行状态），本次只追加了用户配置隔离相关行。
- 未清理任何真实用户数据；自动化测试只写入各自 `tmp_path`。
- 未暂存任何文件（`git diff --cached` 为空）。

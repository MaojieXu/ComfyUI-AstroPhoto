# 配置缺失或损坏时报告缺项并保留现场

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：`manifest.json`/`settings.json` 缺失、JSON 损坏、语义无效或整个 `config/` 缺失时，报 `RECOVERY_REQUIRED` 并指出具体文件，不重建、不覆盖。
- 进度：manifest 缺失/损坏、settings 缺失、配置目录整体不可用三条路径均已实现并各自报错。
- 剩余工作：无（后端路径有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：配置缺失或损坏报 `RECOVERY_REQUIRED`，并给出具体文件线索：`missing_config` 列两份 JSON 绝对路径，或 `path`、`config_invalid`（已确认，历史 PRD FR-04）。
- R2：报错时不动现场：不重建配置、不覆盖、不删除已有内容（已确认，同上）。
- R3：恢复有效配置后可以用同一数据根再次开库（已确认，同上）。

## 方案与决策
- `load_or_create_manifest` 只在根内完全无内容时新建；一旦发现 `database/config/storage` 有内容或 `runtime` 有非 `locks/logs` 项，直接报 `RECOVERY_REQUIRED`（`astrophoto/storage/initializer.py:136-148`）。
- `load_or_create_settings` 在 `initialized` 或数据库已存在时不再补建（`initializer.py:170-183`）；`DataRoots._require_manifest` 汇总 `missing_config`（`astrophoto/storage/data_root.py:178-193`）。
- 以上为历史决定，本轮无新增取舍。

## 验收场景
### S1：配置缺失或损坏时报缺项（关联 R1、R2）
- 前置条件：已初始化数据根；分别制造 manifest 回退（`initialized:false` + 数据库移走）、settings 缺失/无效、`config/` 整体不可用。
- 操作与输入：开库（`DataRoots.open` 或 `POST /storage/open`）。
- 预期结果：报 `RECOVERY_REQUIRED`；错误细节指出文件；现场字节不变；不重建配置。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_init.py::test_registered_root_never_reenters_creation_after_manifest_regression` 与 `tests/integration/test_storage_init.py::test_http_open_preserves_missing_or_invalid_settings_then_retries`、`::test_open_reports_missing_database_or_default_workspace` 全部通过（分别 1、1、3 例；该参数化用例共 3 passed）。
- 未覆盖项：`config/` 目录被整体删除的宿主变体；真实宿主 8188 的错误展示。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-11-22_配置缺失或损坏时报告缺项并保留现场/log.md｜单一场景归档记录。
- 2026-12-06｜共享证据｜.agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/evidence/host-acceptance.py｜含 `invalid()`/`absent()` 宿主用例（未执行），由首建场景持有。

## 关键变化
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init` 迁出。判为已完成：三条当前版本用例本轮实跑通过，覆盖 manifest 回退不重进首建、settings 缺失/无效保留现场、缺库报缺项。

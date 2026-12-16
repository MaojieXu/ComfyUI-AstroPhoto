# 交付报告 01：默认素材目录身份冲突的开库拦截

## 任务范围

按 [guide_prompt.md](guide_prompt.md) 实施并验收 R2：默认素材目录的位置记录与数据库登记路径冲突时，开库必须在发布就绪前阻止，进入需要用户处理的恢复状态，并保留位置记录、目录标记、素材文件和数据库登记路径。依据为 [log.md](log.md)、[数据目录主线](../2026-12-07_重新设计AstroPhoto数据目录搭建方式/log.md)、[主线验收清单](../2026-12-07_重新设计AstroPhoto数据目录搭建方式/acceptance-matrix.md) 和 `docs/modules/storage.md`「就绪检查与位置记录」。

## 实际完成内容

1. `astrophoto/storage/locations.py`
   - `require_default_workspace()` 在状态核对通过后调用 `verify_location(workspace_id, Path(location.root_path))`。默认工作区的位置记录与数据库登记目录的 path、volume 或 inode 不一致时报告 `WORKSPACE_IDENTITY_MISMATCH`，不再继续发布就绪。
   - `verify_location()` 的错误详情补充 `workspace_id` 和当前目录 `path`，让生命周期诊断能定位冲突位置；`ensure_layout()` 原有包装仍覆盖为同样的两项。
2. `astrophoto/storage/lifecycle.py`
   - `StorageLifecycle.USER_ERRORS` 增加 `WORKSPACE_IDENTITY_MISMATCH`。开库失败进入 `waiting_user`，`_storage` 保持为空，`POST /storage/open` 的调用方通过 `GET /storage` 看到恢复诊断（现有 `config_invalid`、`database_recovery_available`、`diagnostic_id`）。
3. `tests/integration/test_storage_init.py`
   - 新增 `test_open_reports_conflicting_default_location_record`：经 `POST /astrophoto/v1/storage/open` 复现，断言 `waiting_user`、错误码、`details.workspace_id/path`、未发布存储服务，以及位置记录、目录标记、测试素材字节和数据库登记路径保持原样。
4. `tests/backend/test_storage_lifecycle_recovery.py`
   - 新增 `test_restore_rejects_conflicting_default_location_record`：数据库恢复前的默认工作区核对复用同一路径，冲突时以 `RECOVERY_REQUIRED` 拒绝并保留记录与现场。
5. `docs/modules/storage.md`
   - 「就绪检查与位置记录」补充开库在发布就绪前核对默认工作区位置记录、冲突时等待用户处理并保留现场的契约。

## 关键发现与证据

- 根因在 `WorkspaceRegistry.check_status()`：`wrong_directory` 只在位置记录的 `path` 等于数据库登记路径时比较 volume/inode。记录指向 B、登记指向 A 时 `known_path` 为 False，目录标记匹配即得到 `online`。开库（`validate_default=True`）只调用 `require_default_workspace()`，因此该冲突被忽略，而 `/storage/init` 的 `ensure_layout()` 因先调用 `verify_location()` 会报错。
- `verify_location()` 已定义冲突语义：记录中的 path、volume、inode 任一与当前目录不同即不一致。修复复用该语义，未新增判断分支。
- 位置记录缺失时 `verify_location()` 对空记录直接返回，仍凭数据库登记与目录标记确认归属；关联 Feature「无位置记录旧数据根的恢复路径」的开库用例继续通过。
- 未改前端：`waiting_user` 的通知、诊断展示和 i18n 文案（`WORKSPACE_IDENTITY_MISMATCH`）已存在。

## 验证方式和结果

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/integration/test_storage_init.py -q` | 17 passed |
| `uv run pytest tests/backend/test_storage_lifecycle_recovery.py -q` | 34 passed |
| `uv run pytest tests/backend -q` | 812 passed, 57 skipped |
| `uv run pytest tests/integration -m "not host" -q` | 312 passed, 1 skipped, 1 deselected |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | 4 passed |
| `uv run ruff check astrophoto/storage/locations.py astrophoto/storage/lifecycle.py tests/integration/test_storage_init.py tests/backend/test_storage_lifecycle_recovery.py` | All checks passed |

新增用例的实际断言：

- 开库状态 `waiting_user`，`runtime.storage is None`。
- `error.code == "WORKSPACE_IDENTITY_MISMATCH"`，`details` 含预期的 `workspace_id` 与默认工作区路径。
- `runtime/workspace-<id>.json` 内容等于改动后的冲突记录，目录标记字节不变，`objects/kept.fit` 字节不变。
- 只读打开 `database/assets.db`，`storage_locations` 中该工作区的 `root_path` 仍为原目录 A。

布局复核回归：`tests/backend/test_storage_init.py::test_reentry_preserves_conflicting_evidence_and_accepts_absent_record`、`test_missing_record_opens_ready_and_reconciles_asset_free_root` 在 backend 全量中通过。

## 未覆盖范围

- 真实宿主界面提示和用户预览未执行。本次无前端改动，沿用既有 `waiting_user` 通知与错误文案；界面展示仍需用户在实际宿主确认。
- 非默认工作区的记录冲突不在本次开库拦截范围，仍由 `/storage/init` 的布局复核覆盖。
- 未构造外置盘离线/恢复卷场景下的记录冲突；该组合沿用现有离线登记和重试契约，本次未单独验证。

## 风险与后续建议

- 行为变化：默认工作区目录被整体替换（inode 改变）时，开库结果由 `waiting_retry` 归入 `waiting_user`，与「需要用户处理」语义一致，重试与恢复入口不变。
- 数据库恢复请求在默认工作区记录冲突时现在返回 `RECOVERY_REQUIRED`（由 `STARTUP_UNAVAILABLE` 映射），保留源文件和现场；已补专项用例。
- 如需让界面显示冲突双方的记录路径，可在后续单独扩展错误详情白名单；本次按要求只提供工作区 ID 和当前目录路径。

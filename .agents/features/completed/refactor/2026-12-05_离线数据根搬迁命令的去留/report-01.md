# 整库搬迁残留清理交付报告

**请将此报告发送给 Codex 聊天 agent3。**

## 1. 任务范围

按 [guide_prompt.md](guide_prompt.md) 清理已取消的整库数据根搬迁残留，保留外部素材位置、素材迁移、数据库恢复、重置、锁和防止误接管的安全行为。未提交、未推送，未操作真实用户数据根。

## 2. 实际完成

### 后端

- `astrophoto/storage/data_root.py`
  - 删除无公开入口的 `DataRoots.plan/move/rollback` 及 `_move_entry`、`_inspect_move`、`_copy`、`_inventory`。
  - 删除搬迁专用的复制、校验、工作区重绑定和目录清单逻辑。
  - 保留 `config/root-link.json` 检查：存在时报告 `RECOVERY_REQUIRED`，不再跟随链接。
  - 保留固定数据根与活动登记不一致时的 `RECOVERY_REQUIRED`。
  - 保留 `runtime/root-transfer.json` 旧中断现场检查与清理。
  - 删除只由搬迁写入的 `data_root_receipt` 赋值。
- `astrophoto/storage/lifecycle.py`
  - 删除 `StorageLifecycle.relocate` 与 `_finish_relocate`。
  - 删除 `relocation` 状态字段和 `relocating` 生命周期阶段。
  - 保留开库、重置、数据库恢复、锁和重试逻辑。
- `astrophoto/storage/schemas.py`
  - 删除 `DataRootRelocation` 和 `StorageStatus.relocation`。
- `astrophoto/storage/runtime.py`
  - 删除只由整库搬迁产生的 `data_root_receipt`。
- `mcp/src/astrophoto_mcp/api/status.py`
  - 删除 `relocating` 状态。

### 前端

- `frontend/src/api/status.ts`、`storage.ts`
  - 删除搬迁类型、解析分支、`relocating` 状态和 `data_root_receipt` 类型。
- `frontend/src/features/storage/useStorageLifecycle.ts`
  - 删除搬迁成功/失败通知和搬迁轮询分支。
- `frontend/src/features/storage/StorageLifecyclePanel.vue`
  - 删除搬迁进度区块。
- `frontend/src/features/tasks/TaskPanel.vue`
  - 删除搬迁生命周期任务及对应设置入口分支。
- `frontend/src/features/sidebar/Sidebar.tsx`
  - 任务面板在重置阶段继续可用，不再判断搬迁阶段。
- 中英文 `sidebar.json`
  - 删除搬迁表单、进度、步骤、成功/失败通知和未使用词条。
- `js/main.js`、`js/assets/main.css`
  - 已通过 `pnpm -C frontend test` 重新构建。

### 测试

- 删除已取消功能的测试：
  - `tests/backend/test_storage.py`：整库搬迁、回滚和旧快照保护用例。
  - `tests/backend/test_storage_init.py`：离线 `plan/move/rollback`、中断、锁清理和目录身份用例。
  - `tests/backend/test_storage_review.py`：整库搬迁预检和崩溃恢复用例。
  - `tests/backend/test_storage_lifecycle_async.py`：搬迁生命周期用例。
  - `frontend/tests/components/TaskPanel.test.ts`：搬迁任务展示用例。
- 保留并调整：
  - `tests/backend/test_storage_notices_recovery.py` 不再调用已删除的 `DataRoots.move`，改为直接构造旧 `root-link.json` 与活动登记，验证固定根拒绝接管且不打开任一数据库。
  - `tests/integration/test_storage_data_root_relocation.py` 继续验证整库搬迁 HTTP 入口 404，同时验证外部位置登记和固定根路径。
  - `tests/backend/test_runlog.py` 的日志迁移测试事件名改为 `storage.reset`。

### 文档

- `docs/architecture.md`：存储职责改为开库与重建状态机。
- `docs/modules/storage.md`：8 状态值、删除 `relocating` 行、删除 `relocation` 契约说明，并区分素材/工作区迁移与已取消的整库搬迁。
- `docs/api/http/contracts.md`：状态响应不再包含 `relocation`。
- `docs/modules/frontend.md`：任务面板说明去除数据目录搬迁。
- `docs/api/README.md`：按当前注册路由更新数量（146 条，其中 astrophoto 131、Siril 15）。
- `docs/api/inventory.json`：重新生成，删除 `DataRootRelocation` 和 3 条已移除旧路由的快照。
- `docs/README.md`、`AGENTS.md`：删除过时的数据根搬迁引用。

## 3. 关键证据

- 全仓已无 `DataRootRelocation`、`relocating`、`relocation-failed`、`data_root_receipt` 和搬迁前端词条引用。
- `astrophoto/storage/data_root.py` 中只保留根协调、开库和旧现场保护；`plan/move/rollback` 已无定义和调用。
- `astrophoto/storage/lifecycle.py` 的 `StoragePhase` 为 `not_open/opening/waiting_retry/waiting_user/ready/resetting/closing/closed`。
- `docs/api/inventory.json` 不再包含 `relocation` 或 `relocating`。
- 执行 `uv run python -m astrophoto.storage.data_root plan ...` 退出码为 0，但模块已无 CLI 入口和子命令解析；实际 HTTP 入口由 404 测试覆盖。

## 4. 验证命令与结果

以下均在项目独立 uv/pnpm 环境中执行，未操作真实用户数据根。

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 存储后端核心 | `uv run pytest tests/backend/test_storage.py -q` | 49 passed, 2 skipped |
| 初始化/生命周期/通知/审查/日志 | `uv run pytest tests/backend/test_storage_init.py tests/backend/test_storage_lifecycle_async.py tests/backend/test_storage_review.py tests/backend/test_runlog.py -q` | 108 passed |
| 通知与旧根拒绝接管 | `uv run pytest tests/backend/test_storage_notices_recovery.py -q` | 21 passed |
| 外部位置/恢复/重置/声明布局 | `uv run pytest tests/backend/test_storage_lifecycle_recovery.py tests/backend/test_storage_reset.py tests/backend/test_data_root_layout.py -q` | 77 passed, 1 skipped |
| 存储 HTTP 与入口移除 | `uv run pytest tests/integration/test_storage_data_root_relocation.py tests/integration/test_storage_init.py tests/integration/test_storage_reset.py tests/integration/test_storage_api.py -q` | 92 passed |
| MCP 状态 | `uv run pytest -c mcp/pyproject.toml mcp/tests/runtime/host_binding/test_target_discovery.py -q` | 2 passed |
| MCP 全量 | `uv run pytest -c mcp/pyproject.toml mcp/tests -q` | 392 passed |
| Ruff | `uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py` | All checks passed |
| 前端类型 | `pnpm -C frontend typecheck` | 通过 |
| 前端 lint | `pnpm -C frontend lint` | 通过 |
| 前端全量测试与构建 | `pnpm -C frontend test` | 47 files, 396 tests passed；已更新 `js/` 产物 |
| 文档/翻译/清单 | `uv run pytest tests/packaging/test_document_navigation.py tests/packaging/test_frontend_translation_keys.py tests/packaging/test_api_inventory.py -q` | 13 passed |

## 5. 未覆盖项

- 完整 `tests/backend` 集合两次启动后被中断，未取得最终结果；已针对本次受影响的存储、生命周期、通知、恢复和集成套件执行并通过。
- 未在真实宿主 8188 上做界面预览。本次只移除已确认取消的搬迁状态和控件，没有新增用户可见功能；仍不能将真实宿主界面标记为已验收。
- 未执行真实跨卷、真实磁盘离线、真实用户数据根或人工恢复演练。

## 6. 风险与后续建议

- 旧版本创建的 `root-link.json`、旧活动登记和 `root-transfer.json` 现在只用于拒绝误接管或保留现场，不提供自动迁移/清理。用户若确实存在此类旧目录，需要人工核对后再决定处置；本轮未删除任何真实数据。
- `docs/api/inventory.json` 已按当前代码重新生成；并行变更如果继续修改路由或 Schema，需要再次运行生成命令和 `tests/packaging/test_api_inventory.py`。
- 前端构建产物已更新，但真实宿主页面由用户预览确认；未确认前不要把界面标记为验收通过。
- 工作树包含其他聊天的并行修改，本报告只记录本 Feature 实际改动，未提交、未暂存、未推送。

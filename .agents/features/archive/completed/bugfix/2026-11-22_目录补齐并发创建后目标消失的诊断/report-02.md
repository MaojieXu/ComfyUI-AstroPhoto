# report-02：最终复查与自动重试

**请将此报告发送给 Codex 聊天 agent2。**

- 执行时间：2026-12-07
- 交接依据：[guide_prompt.md](guide_prompt.md) 的「第二轮任务：最终复查与自动重试」、[log.md](log.md) 的 R4、[report-01.md](report-01.md)
- 结论：R4 已实现，并通过受控注入的单元与生命周期级用例、相关回归、Ruff 与文档导航检查；已按 feature-lifespan 归档为 `archive/completed/bugfix/`。

## 1. 需求与实现

用户确认的 R4：目录准备结束时最后检查本阶段必需目录；先前检查过的必需目录消失则失败、报告路径、保留现场，并由现有生命周期自动重试；允许缺失的存储目录不得误报或被重新创建。

改动仅一处生产代码，`astrophoto/storage/layout.py`：

- `DataRootLayout.prepare` 在创建缺项后、返回前，按声明顺序复查本阶段全部声明路径中不在 `preserve_missing` 的项；`_directory_exists` 返回 `False` 时抛 `STORAGE_INITIALIZATION_FAILED`、消息 `Storage directory disappeared after preparation`、`details={"path": str(path)}`。该错误码不在 `StorageLifecycle.USER_ERRORS` 中，因此沿用既有 `waiting_retry` 与 30 秒自动重试，未新增重试器或分类逻辑。
- 删除 `_create_directory` 末尾的 `if not _directory_exists(path): raise INVALID_STORAGE_PATH("Storage directory is missing")`。该检查只覆盖“`mkdir()` 成功后目录立刻消失”，与末轮复查同一现象，却报需要用户处理的 `INVALID_STORAGE_PATH`，与用户确认的“必需目录消失 → `STORAGE_INITIALIZATION_FAILED` → 自动重试”冲突；末轮复查覆盖同一批路径后它已成重复分支。`mkdir()` 抛 `FileExistsError` 且目标消失的原有分支与异常链未变。
- 未改动点：创建前仍对全部声明路径（含 `preserve_missing`）执行 `_directory_exists`，因此“允许缺失的路径被普通文件占位”照旧报 `INVALID_STORAGE_PATH`；权限错误照旧由 `OSError` 经 `_public_failure` 映射；身份/登记冲突仍由 `data_root.py`、`locations.py` 处理。

`preserve_missing` 语义核查：`ensure_top_level_directories` 是唯一传入它的调用方（`frozenset({PurePosixPath("storage")})`），含义是“离线工作区允许缺失、不得补建”。末轮复查按相对路径整体排除这些项，因此首次缺失与“此前存在后被移除”都不再参与必需目录检查，也不会被创建；工作区状况仍由后续 `locations`/工作区核对报告（现有用例 `test_open_reports_missing_database_or_default_workspace[workspace]` 断言缺工作区时 `WORKSPACE_OFFLINE` 且目录不被重建）。

阶段核对：末轮复查遍历的是 `self.directories(create_at)`，只覆盖当前阶段声明的路径。`open`（`initializer.ensure_data_root`、`ensure_top_level_directories`）、`component_enable`（缓存 `runtime/cache`，由 `cache.py` 自行 `claim_directory`）、`storage_recovery`（`reset.py:648` 的 `DEFAULT_LAYOUT.prepare(root, "storage_recovery")`）均只复查自己阶段的目录，不会把其他阶段不存在的路径当作必需目录。

与 `/storage/init` 的区别：`POST /storage/init` 的「补齐空的必需子目录并再复核实际布局」是 `runtime.py` 的业务布局核对，按数据库登记路径与工作区状态判断、返回 `checks`/`created`；本轮改动只属于声明式 `prepare` 的结构性末轮复查，两者不重叠、未合并。

## 2. 新增与修改的测试

`tests/backend/test_data_root_layout.py`

- `test_prepare_rejects_a_required_directory_that_disappears_during_preparation`（参数化两个用例）：在最后一个声明目录 `runtime/logs` 的 `mkdir` 注入，删除一个更早声明的必需目录——`database`（阶段开始时已存在）与 `config`（本次调用创建）。断言 `STORAGE_INITIALIZATION_FAILED`、消息、精确 `details.path`、`__cause__ is None`、其余目录与 `runtime/logs` 保留；解除注入后重试补齐，`storage` 仍缺失。
- `test_storage_recovery_phase_requires_only_its_own_directory`：`DEFAULT_LAYOUT.prepare(root, "storage_recovery")` 只要求并创建 `storage-recovery`，不与开库阶段目录互相牵连。
- 首轮的两个用例保持原样，作为并发创建消失分支与“另一进程抢先创建”的回归。

`tests/integration/test_storage_init.py`

- `test_required_directory_missing_after_preparation_retries_and_recovers_without_another_open`：隔离 `HOME` 与数据根，先正常开库一次取得 `instance_id`；删除 `runtime/logs`，在 `Path.mkdir` 上注入“创建 `runtime/logs` 时删除 `runtime/locks`”。首次 `POST /storage/open` 后断言生命周期为 `waiting_retry`、`error.code == "STORAGE_INITIALIZATION_FAILED"`、`error.details["path"]` 指向被删目录、存在 `next_retry_at`、`storage_instance_id` 为 `None`、`runtime.storage is None`（未发布就绪服务）、`runtime/logs` 与 `config/manifest.json` 保留；随后不再次 POST，等待 0.2 秒重试周期（`RETRY_SECONDS`）内 `on_ready` 触发，断言恢复 `ready`、错误清空、实例 ID 不变、`runtime/locks/host.lock` 重建、`storage` 仍在。

## 3. 实际执行结果

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/backend/test_data_root_layout.py -q` | 23 passed（含本轮 3 个新用例） |
| `uv run pytest tests/backend/test_storage_init.py tests/backend/test_data_root_layout.py -q` | 81 passed |
| `uv run pytest tests/integration/test_storage_init.py -q` | 24 passed（含本条自动重试用例） |
| `uv run pytest tests/backend/test_storage_lifecycle_recovery.py tests/backend/test_storage_lifecycle_async.py -q` | 41 passed |
| `uv run pytest tests/backend/test_storage_reset.py -q` | 20 passed, 1 skipped（`storage_recovery` 阶段调用） |
| `uv run ruff check astrophoto/storage/layout.py tests/backend/test_data_root_layout.py tests/integration/test_storage_init.py` | All checks passed |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | 4 passed |

## 4. 中断与恢复记录（并行改写，非本 Feature）

本次会话中途，另一会话正在重构 `astrophoto/storage/data_root.py`（移除整库搬迁，`git diff` 14 插入 / 367 删除）。该文件的中间状态在 18:41:25 丢失了 `_verify_link` 定义而保留 `astrophoto/storage/data_root.py:109` 的调用，导致 `DataRoots.open` 抛 `AttributeError`，`tests/integration/test_storage_init.py` 与 `test_storage_lifecycle_recovery.py` 等在那一时段整体失败（含本轮早段的自动重试用例复跑尝试）。按指南未修改其他会话的文件；19:01:46 该调用被移除后，上述命令全部重跑并通过。

同一次重构里，本轮早段已通过的 `-k required_directory` 单例运行产生于 18:41:25 之前；上表结果是 19:02 之后在当前工作树上重新执行所得。

## 5. 未覆盖与限制

- 真实多进程并发、真实宿主（8188）开库未执行；注入只证明受控时序。
- 末轮复查不能保证复查之后外部进程不再改动目录。
- `component_enable` 阶段由缓存所有者 `claim_directory` 建立，`prepare(..., "component_enable")` 只在开库阶段目录已存在时可用，未新增用例。
- 同一工作区仍存在其他会话的未完成改动，上述结果只对应本次执行时的文件状态。

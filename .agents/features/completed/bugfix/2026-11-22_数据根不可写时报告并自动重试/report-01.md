# 交付报告 01：初始化权限失败与自动恢复补测

## 任务与范围
- 依据：本 Feature `log.md` 与 `guide_prompt.md`，用户已确认补齐初始化写入阶段的权限失败、现场保留和自动恢复测试。
- 输入：`AGENTS.md`、feature-lifespan skill、本 Feature 记录、数据目录主线日志与验收清单、`astrophoto/storage/{lifecycle,initializer,runtime,data_root,notices,recovery}.py`、`tests/backend/test_storage_lifecycle_async.py`、`tests/integration/test_storage_init.py`。
- 范围：只补测试与验证记录。未修改产品代码，未改长期文档。

## 实际完成
- 新增 `tests/integration/test_storage_init.py` 中的初始化写入权限拒绝用例（现名 `test_failed_initialization_write_keeps_state_and_recovers_without_another_open`），参数化两个真实初始化写入边界：
  - `settings`：首建 `config/settings.json`（此时目录与 seed manifest 已落盘、数据库未创建）。
  - `final_manifest`：首建定稿 `config/manifest.json`（此时数据库、设置、缓存与创建通知已落盘）。
- 注入方式：替换 `astrophoto.storage.initializer.write_json_atomically` / `astrophoto.storage.runtime.write_json_atomically`，对被选文件抛 `PermissionError(errno.EACCES)`，用可变开关模拟「权限恢复」；`RETRY_SECONDS` 压到 0.2 秒。
- 新增辅助 `_wait_for_phase`，用 `lifecycle.phase` 轮询等待 `waiting_retry`，避免与 0.2 秒后台重试竞争。
- 用例经由正常开库入口 `POST /astrophoto/v1/storage/open`（隔离 `HOME`/`USERPROFILE` 与数据根，`DataRoots` 协调模式），随后只用 `GET /astrophoto/v1/storage/lifecycle` 观察，不再发第二次开库请求。
- 该用例现为共享载体：`2026-11-22_数据根写入遇到磁盘空间不足` 的并行工作在同一函数上补充了 `insufficient_space` / `insufficient_space_winerror` 参数并改名，本 Feature 只主张 `denied` 两个参数。

## 关键发现与证据
- 失败时（两项断言均通过）：`status=waiting_retry`、`error.code=STORAGE_PATH_UNWRITABLE`、`error.diagnostic_id` 非空、`next_retry_at` 非空、`capabilities={write:false,import:false}`、`storage_instance_id=null`、`notices=[]`，`runtime.storage is None`，即服务未伪装就绪。
- 现场保留：四个顶层目录（`config/ database/ storage/ runtime/`）、`config/roots.json`（`opened=false`）、未定稿 manifest（`initialized=false`）保留；`settings` 边界上 `config/settings.json` 与 `database/assets.db` 均未创建；`final_manifest` 边界上设置可读、数据库存在且 manifest 的 `bootstrap_database` 设备/索引与该文件一致。
- 自动恢复：解除拒绝后无需再次开库即 `ready`，`error` 与 `next_retry_at` 清空，`capabilities={write:true,import:true}`；`instance_id` 与失败前一致，`storage_instance_id` 等于该实例 ID，`default_workspace_id == initial_workspace_id`，`roots.json` 转为 `opened=true`，`storage_created` 通知恰一条（重试未重复记录）。
- 真实 ACL 探针（临时脚本，执行后删除）：当前会话令牌启用 `SeBackupPrivilege`/`SeRestorePrivilege`（`whoami /priv`）；对独立临时根执行 `icacls /deny *<SID>:(AD)`（`AD` 为 append data/add subdirectory）返回 0 后，同用户 `mkdir` 仍成功，整条开库流程在拒绝生效期间直接达到 `ready`。这与 Microsoft「Restore files and directories」策略说明一致：该权限允许绕过文件/目录权限。因此本机无法构造真实 ACL 不可写，恢复 ACL（`/remove:d`，返回 0）后清理临时根成功。
- 结论：现有实现对已确认的 R1–R3 已满足，无需修改产品代码；缺的只是初始化写入边界上的证据，本轮已补齐故障注入部分。

## 验证与结果
全部命令在 `custom_nodes/ComfyUI_AstroPhoto` 下执行。

| 命令 | 结果 |
| --- | --- |
| `uv run pytest -q "tests/integration/test_storage_init.py::test_failed_initialization_write_keeps_state_and_recovers_without_another_open"` | 6 passed（3.73s），含本 Feature 的 `denied-settings`、`denied-final_manifest` |
| `uv run pytest -q tests/integration/test_storage_init.py -k "failed_initialization_write and denied"` | 2 passed, 21 deselected（1.58s） |
| `uv run pytest -q tests/integration/test_storage_init.py` | 23 passed（9.16s，共享载体含磁盘空间不足参数） |
| `uv run ruff check tests/integration/test_storage_init.py` | All checks passed |
| `uv run pytest -q tests/backend/test_storage_lifecycle_async.py` | 9 passed（1.41s） |
| `uv run pytest -q tests/backend/test_storage.py tests/backend/test_storage_init.py tests/backend/test_storage_lifecycle_async.py tests/backend/test_storage_lifecycle_recovery.py tests/backend/test_storage_notices_recovery.py tests/backend/test_storage_reset.py tests/backend/test_data_root_layout.py` | 231 passed, 3 skipped（60.34s） |

- 已执行：源码静态阅读、故障注入自动化（正常 HTTP 开库入口）、真实 Windows ACL 探针、相关后端与集成分组回归、Ruff。
- 未执行：真实宿主（8188）自动恢复、界面文案与用户预览、只读文件系统/满盘、Linux/macOS 行为。故障注入与真实 ACL 结果分开记录，未把探针结果当作通过。

## 未覆盖范围
- 真实 Windows ACL 不可写：当前高权限令牌下 ACL 拒绝不生效，无法在本机复现；正常用户账户或标准权限宿主仍待验证。
- 真实宿主：未重启 8188 开发宿主做端到端验证；本轮未改动后端代码，回归只覆盖测试进程内。
- 界面：错误文案、`next_retry_at` 展示与自动恢复后的界面刷新以用户预览为准。
- 只读文件系统与 `EROFS`：仓库无对应用例，与实际 ACL 同属环境条件限制。

## 风险与建议
- 用例按 `path.name` 选择注入文件，依赖当前初始化写入顺序；若写入边界调整，用例会在失败态断言处显式失败，而不是静默通过。
- 用例是与磁盘空间不足 Feature 共享的载体，同一函数可能继续被该并行工作修改（参数、命名）；本 Feature 的结论只对应 `denied` 参数。今后调整该函数需同时核对其 Feature 记录。
- 建议在具备普通（非备份/还原特权）Windows 账户的环境补一条真实 ACL 用例：`icacls /deny *<SID>:(AD)` → 开库报 `STORAGE_PATH_UNWRITABLE` → `/remove:d` 后自动就绪；现有用例可直接复用其断言。

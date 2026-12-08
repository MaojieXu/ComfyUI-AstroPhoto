# 数据根不可写时报告并自动重试

## 当前状态
- 状态：已完成（2026-12-07 归档至 `archive/completed/bugfix/`）。
- 目标：数据根或其子目录不可写（ACL、只读文件系统）时报告 `STORAGE_PATH_UNWRITABLE` 并进入 `waiting_retry`，权限恢复后无需再次请求即自动就绪。
- 进度：错误映射、状态判定、30 秒自动重试，以及初始化关键写入失败的现场保留与自动恢复均有自动化覆盖。
- 剩余工作：无自动化缺口。真实 Windows ACL 与真实宿主的自动恢复未能在当前环境复现，原因与未覆盖项见 S2；界面验收待用户预览。
- 待决定：无。
- 交付报告：[report-01.md](report-01.md)；交接指南 [guide_prompt.md](guide_prompt.md) 作为历史任务入口保留。

## 当前需求
- R1：不可写时报告 `STORAGE_PATH_UNWRITABLE`，状态为 `waiting_retry` 而非 `waiting_user`（已确认，历史 PRD FR-04 与设计稿失败表「权限、磁盘空间或占用问题……按 30 秒重试」）。
- R2：报错后已建目录与已写配置保留，不清理、不回滚现场（已确认，同上）。
- R3：权限恢复后后台自动重试成功，不需要用户再次发起开库（已确认，同上）。

## 方案与决策
- `OSError` 的 `EACCES`/`EPERM`/`EROFS` 统一映射为 `STORAGE_PATH_UNWRITABLE`；该码不在 `USER_ERRORS`，因此落入 `waiting_retry`（`astrophoto/storage/lifecycle.py:94-107,118-120,348-350`）。
- 自动重试用 `RETRY_SECONDS = 30` 与 `next_retry_at`；重试期间保留上一次错误，成功后清空错误与时间戳（`lifecycle.py:733-735`）。
- 2026-12-07 用户确认补齐初始化失败测试。选定两个真实初始化写入边界作为注入点：首建 `config/settings.json`（目录与 manifest 已落盘、数据库尚未创建）与首建定稿 `config/manifest.json`（数据库、设置、缓存与创建通知已落盘）。两处都经正常开库入口覆盖，故障注入与真实 ACL 证据分别记录。
- 本轮未修改实现：注入用例证明现有实现已满足 R1–R3；测试与生产默认的唯一差别是 `RETRY_SECONDS` 被压到 0.2 秒。

## 验收场景
### S1：不可写时报错并自动重试（关联 R1–R3）
- 前置条件：数据根初始化时第一次打开抛 `PermissionError(errno.EACCES)`，第二次成功。
- 操作与输入：发起一次开库后不再请求，等待后台重试。
- 预期结果：首次为 `waiting_retry` + `STORAGE_PATH_UNWRITABLE` + `next_retry_at`；重试中保留同一错误；成功转 `ready` 且错误与 `next_retry_at` 清空。
- 当前验证：通过（注入异常级）。2026-12-07 `uv run pytest -q tests/backend/test_storage_lifecycle_async.py` → **9 passed**，其中 `test_retry_keeps_error_during_attempt_and_recovers_without_another_request` 断言上述状态序列，`RETRY_SECONDS` 被压到 0.1 秒以加速。
- 未覆盖项：本场景只验证状态机与错误映射，真实不可写路径见 S2 的未覆盖项。

### S2：初始化写入遇权限错误后保留现场并自动恢复（关联 R1–R3）
- 前置条件：隔离用户目录（`HOME`/`USERPROFILE`）与隔离数据根，按实际初始化流程准备受控故障注入。
- 操作与输入：`POST /astrophoto/v1/storage/open` 首次开库，在关键持久写入阶段注入 `PermissionError(errno.EACCES)`；观察状态与已有文件；解除注入后不再开库，等待后台重试。
- 预期结果：错误可见且存储未伪装就绪；已创建的目录、配置及归属明确的已有数据按当前契约保留；恢复写入后无须再次请求即可重试并达到就绪。
- 当前验证：通过（自动化，正常开库入口）。2026-12-07 `uv run pytest -q "tests/integration/test_storage_init.py::test_failed_initialization_write_keeps_state_and_recovers_without_another_open"` → **6 passed**，含本场景的 `denied-settings` 与 `denied-final_manifest` 两个参数；`-k "failed_initialization_write and denied"` → **2 passed**，全文件 **23 passed**。用例通过 `POST /astrophoto/v1/storage/open` 开库，在隔离 `HOME`/`USERPROFILE` 与数据根下模拟 ACL 拒绝写入 `config/settings.json` 与定稿 `config/manifest.json`：失败时 `waiting_retry` + `STORAGE_PATH_UNWRITABLE` + `diagnostic_id` + `next_retry_at` + `capabilities.write=false`、`storage_instance_id=null`、`notices=[]`、`lifecycle.storage is None`；四个顶层目录、`config/roots.json`（`opened=false`）与未定稿 `config/manifest.json`（`initialized=false`）保留，`settings` 边界额外断言设置与数据库尚未创建，`final_manifest` 边界额外断言设置可读、已发布数据库与 manifest 的 `bootstrap_database` 设备/索引记录一致；解除注入后仅轮询状态（不再 POST 开库）即 `ready`，错误与 `next_retry_at` 清空，`instance_id` 与失败前一致、`storage_instance_id` 等于该实例 ID、`default_workspace_id == initial_workspace_id`、`roots.json` 的 `opened=true`、`storage_created` 通知恰一条。`RETRY_SECONDS` 压到 0.2 秒（生产默认 30 秒）。该用例是与 `2026-11-22_数据根写入遇到磁盘空间不足` 共享的载体，同一函数的 `insufficient_space` 参数由该 Feature 的并行工作补充，本 Feature 只主张 `denied` 参数。
- 未覆盖项：**真实 Windows ACL 与真实宿主未复现**。当前会话令牌启用 `SeBackupPrivilege`/`SeRestorePrivilege`（`whoami /priv`），对隔离根执行 `icacls /deny *<SID>:(AD)` 返回 0 后，同用户 `mkdir` 与整条开库流程仍成功（探针结果 `ready`），故本机无法构造真实 ACL 不可写；未提交依赖 ACL 的测试。只读文件系统/满盘、界面文案与用户预览未验收。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-11-22_数据根不可写时报告并自动重试/log.md｜单一场景记录。
- 2026-12-06｜共享证据｜.agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/evidence/host-acceptance.py｜`permission()`/`deny_mkdir()` 是唯一 ACL 取证代码，按共享证据由首建场景持有。
- 2026-12-07｜修改｜.agents/features/2026-11-22_数据根不可写时报告并自动重试/log.md｜记录用户决定及待执行验收场景。
- 2026-12-07｜新增｜.agents/features/2026-11-22_数据根不可写时报告并自动重试/guide_prompt.md｜交接补测、报告与归档。
- 2026-12-07｜修改｜tests/integration/test_storage_init.py｜新增两个初始化写入边界（`settings.json`、定稿 `manifest.json`）的权限拒绝注入用例与 `_wait_for_phase` 助手；该函数现与磁盘空间不足 Feature 共享（其 `insufficient_space` 参数由并行工作补充）。
- 2026-12-07｜新增｜.agents/features/2026-11-22_数据根不可写时报告并自动重试/report-01.md｜本轮补测、环境探针与验证结果的交付报告。
- 2026-12-07｜修改｜.agents/features/2026-11-22_数据根不可写时报告并自动重试/log.md｜更新验收状态、实际验证、未覆盖项、影响文件与交付报告链接。
- 2026-12-07｜修改｜.agents/features/2026-11-22_数据根不可写时报告并自动重试/guide_prompt.md｜归档后修正指向数据目录主线的相对链接。
- 2026-12-07｜移动｜.agents/features/2026-11-22_数据根不可写时报告并自动重试/ → .agents/features/archive/completed/bugfix/2026-11-22_数据根不可写时报告并自动重试/｜判定完成后按 feature-lifespan 归档。

## 关键变化
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init` 迁出。判定未验证：注入 `PermissionError` 的状态机行为有本轮证据，但真实不可写路径与「现场保留」无自动化或宿主证据。
- 2026-12-07：用户确认补齐初始化写入阶段的权限失败、现场保留和自动恢复测试。真实 ACL 按环境条件执行，单独记录验证结果。
- 2026-12-07：新增两个初始化写入边界的故障注入用例并通过，覆盖 S2 的 R1–R3；真实 ACL 探针证明当前高权限令牌下 ACL 拒绝不生效，记录为环境未覆盖项。用例随后作为共享载体被 `2026-11-22_数据根写入遇到磁盘空间不足` 的并行工作扩展出 ENOSPC 参数并改名，本 Feature 按 `denied` 参数复核通过。判定完成并归档。

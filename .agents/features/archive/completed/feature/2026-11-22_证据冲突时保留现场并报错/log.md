# 证据冲突时保留现场并报错

## 当前状态

- 状态：已完成并归档。开库在发布就绪前核对默认工作区的位置记录，冲突时进入需要用户处理的恢复状态并保留现场。
- 当前进度：R1、R2 已实施；隔离数据根的开库与恢复接口用例、布局复核用例、全量 backend 与 integration（`not host`）用例通过。交付记录见 [report-01.md](report-01.md)。
- 剩余工作：真实宿主中的恢复提示与界面预览未执行，需用户在实际宿主确认；不影响已确认的存储契约。
- 待决定事项：无。
- 执行指南见 [guide_prompt.md](guide_prompt.md)。

## 当前需求

- R1（已确认，现行存储契约「就绪检查与位置记录」段；同原日志 R3）：证据冲突时必须保留现场并报错，不得自动接管目录。
- R2（2026-12-07 用户确认）：默认素材目录的位置记录与数据库登记路径冲突时，开库必须在进入就绪状态前阻止，并通过现有存储生命周期提示需要恢复。保留原位置记录、目录标记、素材文件和数据库路径登记。

## 方案与决策

- 身份核对：已有记录或本会话读到的证据与目录不一致时报 `WORKSPACE_IDENTITY_MISMATCH`（`astrophoto/storage/locations.py:117-126`）；错误详情包含 `workspace_id` 和当前目录 `path`。
- 布局复核：按数据库登记的启用工作区逐个核对目录、标记、未登记内容与必需子目录，缺目录时报明确错误码（`astrophoto/storage/runtime.py:199-249`）。
- 开库拦截：`require_default_workspace()` 在状态核对通过后复用 `verify_location()`。位置记录与数据库登记目录不一致时报告 `WORKSPACE_IDENTITY_MISMATCH`；`StorageLifecycle.USER_ERRORS` 包含该错误码，开库进入 `waiting_user`，不发布就绪服务。未新增并行校验逻辑。
- 根因与取舍：`check_status()` 仅在位置记录路径等于登记路径时比较 volume/inode，记录指向其他路径时目录标记匹配即报 `online`，导致开库与布局复核不一致。修复选择复用布局复核已用的 `verify_location()` 语义，不修改 `check_status()` 对在线状态的判定，避免影响迁移与重新绑定流程的 `underlying_status`。
- 开库验收以[数据目录主线](../2026-12-07_重新设计AstroPhoto数据目录搭建方式/log.md)为准。使用现有身份核对和恢复提示；补齐开库校验后继续保留布局复核对冲突的检查。
- 代理与历史记录中提到的 `missing_layout_evidence` 符号在当前 `locations.py` 不存在，本条按实际函数定位，不沿用旧符号名。

## 验收场景

### S1：布局复核发现位置记录冲突时保留记录（关联 R1）

- 前置条件：隔离数据根已有默认素材目录，位置记录路径与数据库登记不一致。
- 操作与输入：使用后端测试入口执行布局复核。
- 预期结果：报告 `WORKSPACE_IDENTITY_MISMATCH`，原位置记录保持原值。
- 当前验证：通过。2026-12-07 复跑 `uv run pytest tests/backend -q` → 812 passed, 57 skipped，其中 `test_reentry_preserves_conflicting_evidence_and_accepts_absent_record` 断言错误码和位置记录 JSON 内容。详细执行记录见[无位置记录旧数据根的恢复路径](../2026-11-22_无位置记录旧数据根的恢复路径/log.md)。

### S2：默认素材目录的位置记录冲突时阻止开库（关联 R1、R2）

- 前置条件：隔离的既有数据根已关闭。数据库登记默认素材目录为 A，A 的目录标记匹配且含测试素材，`runtime/workspace-<id>.json` 登记路径为 B。
- 操作与输入：请求 `POST /astrophoto/v1/storage/open`，等待后台尝试结束并查询开库状态。
- 预期结果：本次开库进入需要用户处理的状态，提供恢复诊断，存储服务未发布为就绪。位置记录、目录标记和测试素材字节保持原样，数据库登记仍指向 A。
- 当前验证：通过。2026-12-07 新增 `tests/integration/test_storage_init.py::test_open_reports_conflicting_default_location_record`，断言 `waiting_user`、`WORKSPACE_IDENTITY_MISMATCH`、`details.workspace_id/path`、`runtime.storage is None`，并核对记录内容、标记和素材字节不变，只读数据库确认 `storage_locations.root_path` 仍为 A；`uv run pytest tests/integration/test_storage_init.py -q` → 17 passed。
- 附带覆盖：数据库恢复前的默认工作区核对复用同一路径，新增 `tests/backend/test_storage_lifecycle_recovery.py::test_restore_rejects_conflicting_default_location_record`，冲突时以 `RECOVERY_REQUIRED` 拒绝并保留记录与现场；该文件 34 passed。
- 未覆盖项：真实宿主中的恢复提示和用户预览未执行，需用户预览确认。

## 影响文件

- 2026-12-07｜新增｜`.agents/features/2026-11-22_证据冲突时保留现场并报错/log.md`｜由 `2026-11-22_无位置记录旧数据根的恢复路径` 的 S2 迁出建档；无附件搬迁。
- 2026-12-07｜无代码变更｜`astrophoto/storage/locations.py`、`astrophoto/storage/runtime.py`｜仅记录现状，未修改。
- 2026-12-07｜修改｜`.agents/features/2026-11-22_证据冲突时保留现场并报错/log.md`｜补充开库决定与可独立验证的场景，明确已有测试范围。
- 2026-12-07｜新增｜`.agents/features/2026-11-22_证据冲突时保留现场并报错/guide_prompt.md`｜供 Pi Agent 实施和验收。
- 2026-12-07｜修改｜`astrophoto/storage/locations.py`｜`require_default_workspace()` 复用 `verify_location()`，默认工作区位置记录与登记目录冲突时阻止开库；`verify_location()` 错误详情补 `workspace_id`、`path`。
- 2026-12-07｜修改｜`astrophoto/storage/lifecycle.py`｜`USER_ERRORS` 增加 `WORKSPACE_IDENTITY_MISMATCH`，开库冲突进入 `waiting_user`。
- 2026-12-07｜修改｜`tests/integration/test_storage_init.py`｜新增 `test_open_reports_conflicting_default_location_record`，经开库接口验收 S2。
- 2026-12-07｜修改｜`tests/backend/test_storage_lifecycle_recovery.py`｜新增 `test_restore_rejects_conflicting_default_location_record`，覆盖数据库恢复前的同一核对。
- 2026-12-07｜修改｜`docs/modules/storage.md`｜「就绪检查与位置记录」补充开库拦截默认工作区位置记录冲突并保留现场的契约。
- 2026-12-07｜新增｜`.agents/features/2026-11-22_证据冲突时保留现场并报错/report-01.md`｜实施与验收交付报告。
- 2026-12-07｜移动｜`.agents/features/2026-11-22_证据冲突时保留现场并报错/` → `.agents/features/archive/completed/feature/2026-11-22_证据冲突时保留现场并报错/`｜完成归档，同步相对链接。

## 关键变化

- 2026-12-06（历史）：该分支在原日志中作为 S2 与「缺位置记录旧根的处置」并存，两者共用一条用例取证。
- 2026-12-07：从原日志迁出为独立场景。理由：本场景的前置是证据冲突，操作与可观察结果是报错并保现场；原 S1 的前置是位置记录缺失，可观察结果是待决定的处置方向，两者不能由同一前置 + 同一操作验收。验证状态保持通过，证据命令由原日志单点持有。
- 2026-12-07：用户确认默认素材目录记录与数据库登记冲突时在开库阶段阻止并提示恢复。已有通过记录限于布局复核，新开库场景待验收。
- 2026-12-07：实施开库拦截。静态核查确认根因是 `check_status()` 对记录路径不同的情况不比较 volume/inode；改为在 `require_default_workspace()` 复用 `verify_location()`，不改变 `check_status()` 的在线判定。开库错误码归入 `waiting_user`，恢复提示沿用现有生命周期通知。原 S2 与新增恢复用例通过，剩余未覆盖项仅为真实宿主界面预览。

# 直传目标位置移除后需重新预检

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 / 未验证。
- 目标：直传条目所属存储位置被移除后，继续上传或重试该条目必须返回 `DIRECT_IMPORT_REPLAN_REQUIRED` 并记入逐帧错误，其他帧不受影响。
- 进度：服务层已实现该分支并把错误写入逐帧回执；单帧变体本轮实测通过，多帧隔离与界面展示未验证。
- 剩余工作：补一条「同组另一帧仍可完成」的断言；核对任务框错误列表是否显示该码。
- 待决定：无（需求已确认，只是验证不完整）。

## 当前需求

- R1：目标位置被移除后该帧不能继续写入，返回 `DIRECT_IMPORT_REPLAN_REQUIRED`（已确认，`docs/domains/storage.md` 直传段「目标位置已被移除时，该帧需要重新预检」）。
- R2：错误必须记入逐帧错误清单，且已登记的其他帧仍可在素材库查看（已确认）。
- R3：同组其他帧的写入不受该帧错误影响（已确认，但本轮无断言）。
- R4：前端任务框保留近期的逐帧错误（已确认，界面验收属前端 lane）。

## 方案与决策

- 实现位置：`astrophoto/assets/direct_imports/service.py:543-544` 在写入前解析条目所属工作区失败时调用 `_try_record_failure(..., "DIRECT_IMPORT_REPLAN_REQUIRED")` 并抛 `StorageError`。
- 错误码登记：`astrophoto/core/error_catalog.py:23`。
- 历史取舍：复用「重新预检」而不是自动改派到其他位置，避免用户在不知情时把文件写到别处；自动改派另有人工触发路径（位置迁移）。

## 验收场景

### S1：单帧位置移除后续传报需重新预检（关联 R1、R2）

- 前置条件：隔离数据根，单帧直传作业已启动但尚未写入；随后注册另一个位置并把原位置移除。
- 操作与输入：对原条目继续 `put` 上传字节。
- 预期结果：报 `DIRECT_IMPORT_REPLAN_REQUIRED`；任务回执 `receipt.errors` 含 `{"entry": 1, "code": "DIRECT_IMPORT_REPLAN_REQUIRED"}`；取消后任务为 `cancelled` 且错误仍在。
- 当前验证：通过（部分）。本轮 `uv run pytest -q tests/integration/test_direct_import.py::test_paused_failure_releases_location_and_preserves_cancelled_errors` → **1 passed**，覆盖单帧报码、逐帧错误与取消后保留。
- 未覆盖项：**同组其他帧不受影响**无断言（用例只有一帧），因此不判已完成；任务框显示未验。

## 影响文件

- 2026-12-06｜新增｜.agents/features/paused/bugfix/2026-11-22_直传目标位置移除后需重新预检/log.md｜单一场景活动记录。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：由旧 Feature `2026-11-22-02-equipment-image-data-integration`（TC-112、TECH 直传暂停与写入恢复段）迁出（源场景 SC-L2-26）。判为活动未验证：单帧变体本轮实测通过，但登记表要求的多帧隔离断言缺失，且错误展示未在真实宿主核对。

# 开库生命周期九状态与五步骤对外一致

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：`GET /storage` 与 `GET /storage/lifecycle` 的 `lifecycle_status` 对同一时刻取一致值；`/storage` 的 `status` 可在已开库根健康检查失败时为 `degraded`；`step` 在 `opening` 期间取五个固定步骤之一，`waiting_retry`/`waiting_user` 保留最近失败的步骤，其余阶段为 null。
- 进度：两接口共用同一生命周期对象；`/storage/lifecycle` 走轻量查询，不做全量扫描。
- 剩余工作：无（状态与步骤有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：生命周期状态为 9 个（`not_open`、`opening`、`waiting_retry`、`waiting_user`、`ready`、`relocating`、`resetting`、`closing`、`closed`），两接口取同值（已确认，历史设计稿的 7 状态契约经搬迁/重置扩展而来）。
- R2：`step` 取值 `checking_directory`、`preparing_config`、`preparing_database`、`preparing_storage`、`finalizing`；`waiting_retry`/`waiting_user` 时保留最后一次 opening 步骤，`ready`/`relocating`/`resetting`/`closing`/`closed` 为 null（已确认；2026-12-07 按实现更正原「仅 opening 期间非 null」的表述）。
- R3：搬迁与重置的细分阶段走 `relocation.step`/`reset.step`，不写 `step`（已确认）。
- R4：`/storage/lifecycle` 必须是轻量查询，不触发全量存储扫描（已确认）。

## 方案与决策
- 状态与步骤定义为 `StoragePhase`/`StorageStep` 两个字面量类型（`astrophoto/storage/lifecycle.py:29-31`），两路由共用 `lifecycle_status`（`astrophoto/storage/routes.py:156-162`）。
- MCP 侧 `StorageStatus` 复用同一状态集合（`mcp/src/astrophoto_mcp/api/status.py:31`）；对外的 9 状态表在 `docs/modules/storage.md` 的「生命周期状态」节。
- 已知偏差：`GET /storage` 走运行时快照，健康度可能返回 `degraded`（`astrophoto/storage/runtime.py:323`、`astrophoto/storage/schemas.py:79` 的 `StoragePhase | Literal["degraded"]`）。`degraded` 是健康值而非生命周期阶段，两接口「同值」只在 9 个生命周期状态上成立。

## 验收场景
### S1：状态与步骤对外一致（关联 R1–R4）
- 前置条件：已开库实例；分别处于 `ready`、缺库（`preparing_database`）、搬迁与重置中。
- 操作与输入：`GET /storage`、`GET /storage/lifecycle`，MCP 读宿主状态。
- 预期结果：两接口 `lifecycle_status` 同值；`/storage` 的 `status` 仅在健康检查失败时为 `degraded`；`step` 在 `opening` 取五值之一，`waiting_retry`/`waiting_user` 保留最近失败步骤，其余阶段为 null；搬迁/重置细分阶段不写 `step`；轻量接口不做全量扫描。
- 当前验证：通过（后端面）。第七阶段复核（2026-12-07）复跑 `uv run pytest -q tests/integration/test_storage_api.py tests/integration/test_status_api.py tests/integration/test_storage_init.py::test_open_reports_missing_database_or_default_workspace tests/backend/test_storage_lifecycle_async.py tests/integration/test_storage_data_root_relocation.py tests/integration/test_storage_reset.py`，全部通过；此时 `test_storage_api.py` 为 64 passed，`test_status_api.py` 为 3 passed，缺库用例 3 passed，生命周期异步 9 passed，搬迁与重置 7 passed。`test_lifecycle_status_avoids_full_storage_scan` 仍以必失败的 `snapshot` 替身验证轻量查询。
- 未覆盖项：两接口在同一时刻逐字段比对的专门用例（现由上述用例分头覆盖）；真实宿主界面的状态展示。`degraded` 与 9 状态的取值口径已在 `docs/modules/storage.md` 说明。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_开库生命周期九状态与五步骤对外一致/log.md｜单一场景归档记录。
- 2026-12-06｜未搬迁｜archive/2026-11-22-01-mcp-storage-init/assets/dev/host-init.json｜历史 `checks` 回执形态，主属 MCP 初始化场景（另一区间）。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization` 迁出。判为已完成：状态迁移、`step` 取值与轻量查询三条均有当前版本用例本轮通过。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验更正两点事实——`step` 在 `waiting_retry`/`waiting_user` 时保留最后一次 opening 步骤；`/storage` 快照可另报 `degraded` 健康值，9 个生命周期状态仍与 `lifecycle_status` 同值。场景维持已完成，其余断言由当前用例支持。
- 2026-12-07：第七阶段复核按 `lifecycle.py` 与设计稿统一目标与预期文字（此前只改了 R2），复跑存储 API、状态、缺库、异步生命周期、搬迁与重置用例并全部通过；状态维持 completed。

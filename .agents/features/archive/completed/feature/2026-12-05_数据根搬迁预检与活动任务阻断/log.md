# 数据根搬迁预检与活动任务阻断

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：整库搬迁前返回源与目标路径、可用空间、复制字节与目录外工作区清单；存在活动任务时列出阻断项且不取消任务、不开始复制。
- 进度：`DataRoots.plan` 在实例锁内解析根登记、扫描受管文件、选择可用空间并汇总计划；路由 `POST /storage/data-root/preflight` 返回该计划；活动任务判定在路由层前置。
- 剩余工作：无（阻断与计划字段均有当前版本用例）。
- 待决定：无。界面展示属界面记录。

## 当前需求
- R1：搬迁前检查目标路径、可用空间、活动任务和待搬迁内容（已确认，2026-12-05 数据目录需求 R3）。
- R2：存在活动任务时列出阻断任务，等待结束后重新检查，不取消任务（已确认，同上）。
- R3：检查通过后返回源路径、目标路径、复制量、可用空间与目录外工作区（已确认，同上）。

## 方案与决策
- 计划由 `DataRoots.plan` 生成：规范化两条路径，要求实例已登记，在根目录锁内取移动条目后做 `_inspect_move`（`astrophoto/storage/data_root.py:332-345`）。
- 计划字段固定为 `source`、`target`、`instance_id`、`copy_bytes`、`free_bytes`、`files`、`external_workspaces`，可用空间按目标或目标父目录实测（`data_root.py:405-413`）。
- 预检不改动任何文件：只读扫描受管清单并计算总量，暂存目录在 `move` 才创建。
- 阻断判断在 API 层完成，不进入搬迁状态机，因此活动任务不会被取消（`astrophoto/storage/routes.py:205-207`）。
- 以上取自历史设计稿 R3 与现行实现，本轮未新增取舍。

## 验收场景
### S1：有活动任务时预检阻断（关联 R1–R2）
- 前置条件：已就绪数据根，存在在途的素材或迁移任务，目标目录为空目录。
- 操作与输入：调用 `POST /storage/data-root/preflight`（等价单元层 `DataRoots.plan`）。
- 预期结果：返回阻断信息并拒绝开始搬迁；任务保持原状不被取消；数据根与目标目录内容不变。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_storage_data_root_relocation.py tests/backend/test_storage_lifecycle_async.py` → **12 passed**，其中 `test_data_root_move_rejects_active_work_before_starting` 断言活动任务下搬移被拒且未进入 `relocating`。
- 未覆盖项：真实宿主界面上的阻断列表展示。

### S2：预检返回计划字段（关联 R3）
- 前置条件：已就绪数据根，存在一个数据根外的工作区与若干受管文件。
- 操作与输入：同一预检入口。
- 预期结果：返回源、目标、复制字节、可用空间、文件数与目录外工作区清单，不写入目标目录。
- 当前验证：通过。同一 **12 passed** 组内 `test_http_data_root_move_reopens_target_and_keeps_old_copy` 与 `test_failed_data_root_move_reports_failure_without_claiming_success` 均先走预检并断言字段与目标未提前写入。
- 未覆盖项：跨卷目标的可用空间计算（见跨卷记录）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_数据根搬迁预检与活动任务阻断/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R3 前两条）迁出。判为已完成：阻断行为与计划字段由本轮用例实跑覆盖。

# 数据根搬迁成功后重开目标并保留旧副本

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：受理搬迁后在后台完成复制、校验与切换，成功后在新根重新打开运行时并返回新路径，旧目录保留为不再更新的副本。
- 进度：`lifecycle.relocate` 在 `ready` 且无在途尝试时进入 `relocating`，分阶段报告 `preparing`/`copying`/`verifying`/`switching`；`DataRoots.move` 复制受管文件与数据库快照后切换根登记，生命周期随即在新根重建运行时。
- 剩余工作：无（成功路径与旧副本处理均有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：搬迁受理后返回 202 并在后台执行，界面可看到阶段（已确认，2026-12-05 数据目录需求 R3）。
- R2：数据根内受管文件随根搬迁，根外工作区保留原址（已确认，同上）。
- R3：成功后重新打开目标根、重新绑定素材变更事件并返回新路径（已确认，同上）。
- R4：旧目录保留为副本，不再接收更新（已确认，同上）。

## 方案与决策
- 搬迁只在 `ready` 且无在途尝试时启动，否则报 `STORAGE_BUSY`；关闭阶段报 `STORAGE_UNAVAILABLE`（`astrophoto/storage/lifecycle.py:252-262`）。
- 复制在同卷暂存目录完成，逐文件写入并校验哈希，数据库走在线备份，全部校验后才切换根登记（`astrophoto/storage/data_root.py:414-440`、`494-543`）。
- 切换后生命周期把阶段置 `opening`/`finalizing` 并在新根重建运行时，再发布给就绪回调（`lifecycle.py:314-330`）。
- 根外工作区登记保留原路径，只在计划里列出，不复制（`data_root.py:405-413`）。
- 旧副本不再被写入：原根在切换后只作为历史快照存在，开库按 `config/root-link.json` 回到初始配置根。
- 以上为历史设计稿 R3 与现行实现的取舍，本轮未新增决定。

## 验收场景
### S1：搬迁成功后重开目标并保留旧副本（关联 R1–R4）
- 前置条件：已就绪数据根，目标为空可写目录，存在一个根外工作区。
- 操作与输入：调用 `POST /storage/data-root/preflight` 后 `POST /storage/data-root/move`。
- 预期结果：受理返回 202；`relocation.step` 依次推进并以完成态结束；返回新路径；新根可正常开库并读到原有素材与设置；旧目录内容保留且不再更新；根外工作区仍在原址。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_storage_data_root_relocation.py tests/backend/test_storage_lifecycle_async.py` → **12 passed**，其中 `test_http_data_root_move_reopens_target_and_keeps_old_copy` 断言新根重开、返回新路径与旧副本保留；`test_relocation_publishes_the_reopened_runtime_to_ready_callbacks` 断言新运行时发布给就绪回调。
- 未覆盖项：真实宿主界面上的搬迁进度与旧副本说明文案；跨卷目标（见跨卷记录）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_数据根搬迁成功后重开目标并保留旧副本/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R3 成功路径）迁出。判为已完成：受理、阶段推进、新根重开与旧副本保留由本轮用例实跑覆盖。

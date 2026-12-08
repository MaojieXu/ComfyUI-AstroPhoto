# 项目批量引用整批回滚

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：批量向项目加入素材引用时，只要有一项无效就整批回滚，不留下部分结果。
- 当前进度：判定与回滚在同一写事务内，backend 用例本轮通过。
- 剩余工作与待决定：无。范围外：同文件夹重复引用、项目节点改名与删除项目后保留素材属其他场景。

## 当前需求

- R1（已确认，历史 PRD R2）：批量引用是原子操作，含无效资源时整批不写入。
- R2（已确认，现行契约）：失败返回 `LIBRARY_RECORD_NOT_FOUND` 等明确错误码，项目树保持调用前状态。

## 方案与决策

- 批量引用在 `astrophoto/assets/projects/service.py` 的单个写事务内逐项解析资源，任一项缺失即抛 `StorageError`，事务回滚。
- 判定与写入同事务，避免「先校验后写入」之间出现资源被删的窗口。
- 错误码区分「资源不存在」与「节点归属/类型不符」，调用方按码决定提示方式。

## 验收场景

### S1：批次含无效资源时整批不落地（关联 R1、R2）

- 前置条件：临时 SQLite，已建项目与一个已登记子帧组。
- 操作与输入：提交一次批量引用，条目为「已存在的子帧组 + 一个随机 UUID」。
- 预期结果：调用抛 `LIBRARY_RECORD_NOT_FOUND`；读取项目树为 0 个节点，即有效项也未写入。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_projects.py tests/backend/test_equipment.py tests/backend/test_camera_presets.py tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_catalog_preset_collection.py` → **27 passed**，其中 `test_project_batch_reference_domain_operation_rolls_back_on_missing_resource` 断言 `pytest.raises(StorageError, match="LIBRARY_RECORD_NOT_FOUND")` 且回读节点为空。
- 未覆盖项：HTTP 层同一批次的响应形态（422/409 与错误体）；大批量（>100 条）的部分成功统计。

- 2026-12-07 复核（第七阶段 C3）：六个 backend 文件合并运行 → 27 passed（本场景用例在其内），退出码 0；`test_project_batch_reference_domain_operation_rolls_back_on_missing_resource` 断言 `LIBRARY_RECORD_NOT_FOUND` 且项目树为空。HTTP 层批次响应形态仍未覆盖。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-01_项目批量引用整批回滚/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜服务与用例都在源码内，无单属附件。

## 关键变化

- 2026-12-01（历史）：批量引用改为单事务原子语义。
- 2026-12-06（本轮）：从聚合归档日志 `2026-12-01_素材设备HTTP分层` 的 S4 拆出单一场景，复跑 backend 用例 27 条通过，按已完成归档。

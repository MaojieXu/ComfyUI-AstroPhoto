# 移除子帧与整组注销保留原件

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：移除单个子帧或整组注销只删除素材登记与组关系，受管副本按归属删除、原始文件保留；清理失败以 `cleanup_pending` 与登记结果分开报告。
- 当前进度：注销与文件清理分阶段执行并各自回报；本轮复跑通过。
- 剩余工作与待决定：无。
- 范围外：项目引用与校准来源的删除保护（属影响确认场景）、存储位置移除时的整体迁移。

## 当前需求

- R1（已确认，历史 PRD 素材结构段）：子帧可通过列表移除，取消该帧在素材库和组内的登记，磁盘文件保留；最后一帧移除后空组仍保留。
- R2（已确认，历史 TECH-015 子帧移除与设备快照展示）：子帧移除带版本校验与确认提示，删除登记与组成员记录并保留文件。
- R3（已确认，历史 TECH-017 素材详情编辑和登记移除）：目录 DELETE 在事务内检查项目与校准来源引用，保留原始文件；单文件沿用库删除并保护项目引用。
- R4（现行，`docs/domains/assets.md`）：删除受管副本，保留导入来源的原文件。

## 方案与决策

- 注销先写登记事务，再执行受管文件删除；文件已删除但登记回滚时报告未确认状态，清理失败记录 `cleanup_pending`（`astrophoto/assets/library/managed_delete.py:47-49,110-245`）。
- 单帧移除不把「目录仍含其他帧」当作清理失败（`tests/integration/test_unified_asset_removal.py:436`）。
- 整组注销共享同一写事务，分批删除成员登记，文件逐条按归属处理。
- 来源为 2026-11-24 源 Feature 的 DEV-052/107/110 与 PRD、TECH；属历史决策。

## 验收场景

### S1：移除子帧与整组注销保留原件（关联 R1、R2、R4）

- 前置条件：隔离数据根，一个含多帧的复制子帧组。
- 操作与输入：逐帧移除至最后一帧；再对一个整组执行注销；制造清理失败重试。
- 预期结果：登记与组关系被删除，源文件与磁盘上的其他帧保留；清理失败以 `cleanup_pending` 报告且可重试；空组仍可回读。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_unified_asset_removal.py::test_removing_one_managed_subframe_does_not_report_nonempty_directory_as_cleanup_failure tests/integration/test_unified_asset_removal.py::test_successful_deletion_reports_marker_cleanup_failure tests/integration/test_unified_asset_removal.py::test_collection_reports_completed_members_and_retries` → **5 passed in 3.81s**（其中一条参数化两档）。
- 未覆盖项：真实宿主中组详情移除子帧的确认交互；10,000 帧整组注销的规模复跑（历史 DEV-110 记录）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-24_移除子帧与整组注销保留原件/log.md`｜单一场景归档。
- 2026-12-06｜无附件搬迁｜—｜证据在 `tests/integration/test_unified_asset_removal.py` 与本轮运行记录内。

## 关键变化

- 2026-11-23 至 11-24：DEV-052 子帧移除、DEV-107 目录归属、DEV-110 整组注销事务化。
- 2026-12-06：本场景自旧 Feature `2026-11-24_素材设备与存储整合` 的 S6 拆出（来源目录 `2026-11-24-03-asset-equipment-storage-integration`）。
- 2026-12-06：本轮复跑 5 项通过，判 completed。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。

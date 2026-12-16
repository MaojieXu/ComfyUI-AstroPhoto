# 移除高斯模糊与反相节点

## 当前状态

- **状态**：已放弃（2026-12-07 归档为 abandoned）。放弃原因：用户 2026-12-07 明确决定保留高斯模糊（`AstroPhotoSiril_gauss`）与图像反相（`AstroPhotoSiril_neg`）两个业务节点，本场景目标被该决定取代。
- **目标与范围**：按 `2026-11-28_移除通用命令节点` 原 R1 后半句，移除未经业务设计的高斯模糊、反相节点。
- **实际结果**：节点、注册与文档条目保持现行实现，未删除。`extension/siril/registry.py:26,32,87` 注册 `INVERT`、`GAUSSIAN_BLUR`；`tests/nodes/test_registration.py` 的 66 个注册节点 ID 含 `AstroPhotoSiril_neg`、`AstroPhotoSiril_gauss`；`docs/modules/nodes.md` 同时列出这两个节点。
- **未完成事项**：无（场景已放弃）。两个保留节点的参数与效果验收分别见 `.agents/features/paused/feature/2026-11-28_高斯模糊/` 与 `.agents/features/paused/feature/2026-11-28_图像反相/`，两者当前为「候选、待决定」。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node` 的 `PRD.md` R31 后半句。

## 当前需求

- R1（已作废，2026-12-07）：移除未经业务设计的高斯模糊与图像反相节点。
- 现行需求：两个节点保留为业务节点；节点代码与注册不改动，具体参数是否确认由上述两份活动 Feature 记录。2026-12-07 用户决定不自动确认这两个节点历史上未确认的参数。

## 方案与决策

- 2026-11-28 历史记录把「移除通用命令节点」与「移除高斯模糊、反相节点」写在同一需求下；原 `PRD.md` R31 无 `@chat1` 标记，该句没有可定位的用户确认（见 `report-06-completed-core.md` §3.1）。
- 2026-12-07 用户确认保留两个节点。本场景的目标与现行实现相反，因此按放弃归档，不删除代码、注册或文档条目。
- 影响：`2026-11-28_移除通用命令节点` 只保留「通用命令不登记为节点」子场景。

## 验收场景

### S1：移除高斯模糊与反相节点（已放弃）
- 关联需求：原 R1 后半句。
- 前置条件：原目标为不注册 `AstroPhotoSiril_gauss`、`AstroPhotoSiril_neg`。
- 操作与输入：读注册集合与节点目录，确认两个节点 ID 不存在。
- 可观察预期：注册集合不含这两个 ID；`docs/modules/nodes.md` 无对应行。
- 当前验证：不适用（场景已放弃）。现行事实相反——两个 ID 都在 66 个注册节点中（2026-12-07 复跑 `tests/nodes/test_registration.py` 6 passed），文档也有对应行。
- 未覆盖：无（不再验收）。

## 影响文件

- 2026-12-07｜新增｜`.agents/features/abandoned/feature/2026-11-28_移除高斯模糊与反相节点/log.md`｜承接被 2026-12-07 用户决定取代的场景。
- 未改动：`extension/siril/registry.py`、`extension/siril/nodes/gaussian_blur.py`、`extension/siril/nodes/invert.py`、`tests/backend/test_siril_gaussian_blur.py`、`tests/backend/test_siril_invert.py`、`docs/modules/nodes.md`。

## 关键变化

- 2026-11-28：历史 PRD R31 提出移除两个节点，该句无 `@chat1` 标记。
- 2026-12-07：用户确认保留两个节点；本场景从 `2026-11-28_移除通用命令节点` 拆出并按「被用户决定取代」归档为 abandoned。

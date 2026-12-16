# 公共节点树无 Siril 特判

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：活动、待验收（2026-12-07 从 `archive/completed/refactor/2026-11-28_公共节点树与处理Bundle边界/` 拆出并移回）。缺失项：该约束的来源是历史 PRD R31/R32 的工程约束，原文件无 `@chat1` 标记，没有可定位的用户确认；原归档日志自述未运行 pytest。
- **目标与范围**：公共前端不得因 Siril 处理能力出现分类、排序或请求特判；Siril 目录排序与分组由处理 Bundle 提供，公共树只按传入的分类名渲染。
- **实际结果**：`frontend/src/features/nodes/NodeTree.tsx` 的 `buildNodeTree` 只处理 `AstroPhoto` 段前缀，没有 Siril 排序或分类分支；`tests/packaging/test_contents.py:145-157` 扫描公共前端源码，断言不含 `siril`（大小写不敏感）与 `extension/` 导入。
- **剩余工作**：用户确认该架构约束（或补一份当代决定）后可按本轮打包用例归档；真实宿主的节点树外观由用户预览。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node` 的 `TEST.md` R31 打包边界失败项。

## 当前需求

- R1（工程约束，来自 R31/R32，无 `@chat1` 标记）：公共前端不因 Siril 处理能力而特判；排序、分类与目录入口由 Bundle 提供。

## 方案与决策

- 把 Siril 分组前缀与目录排序放在 `extension/siril/command_presentation.py`，公共前端只按传入的分类名渲染。
- 把约束写成可执行断言，而不是评审约定（`tests/packaging/test_contents.py:145-157`）。
- 影响：新增处理 Bundle 时不能改公共树；改公共树需要说明为什么不是 Bundle 职责。
- 2026-12-07：不保留原 completed 状态，因为约束来源缺用户确认；实现与断言本身没有变化。

## 验收场景

### S1：公共节点树无 Siril 特判（关联 R1）
- 前置条件：源码树可读。
- 操作与输入：运行打包边界用例；检查 `frontend/src/features/nodes/NodeTree.tsx` 与公共前端是否出现 Siril 分类或排序分支。
- 预期结果：公共树只有通用的分组渲染；无 Siril 名称、排序权重或特例分支；公共前端不导入 `extension/`。
- 当前验证：2026-12-07 复核 `uv run pytest -q tests/packaging/test_contents.py` → **9 passed**（退出码 0），其中 `test_public_sources_stay_independent_of_the_processing_bundle`（`:145`）在同一用例内断言公共前端与公共后端，本场景对应 `:152-157` 的前端扫描。
- 未覆盖：用户对该架构约束的确认；真实宿主渲染后的节点树外观与排序。

## 影响文件

- 2026-12-07｜移动｜`.agents/features/archive/completed/refactor/2026-11-28_公共节点树与处理Bundle边界/log.md` → `.agents/features/2026-11-28_公共节点树无Siril特判/log.md`｜拆出前端边界场景并移回活动目录。
- 未改动：`frontend/src/features/nodes/NodeTree.tsx`、`tests/packaging/test_contents.py`、历史源目录。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`TEST.md` 记录公共节点树包边界用例失败，列为待修复。
- 2026-12-06：静态核对显示公共树无 Siril 特判，打包用例含对应断言，提取为归档日志并判 completed。
- 2026-12-07：第七阶段复核确认该约束只有历史 PRD R31/R32 依据、无 `@chat1` 标记，原日志也未运行 pytest；拆出本场景为活动 Feature，本轮复跑打包用例 9 passed。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-11-28_公共节点树无Siril特判` → `completed/refactor/2026-11-28_公共节点树无Siril特判`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：公共前端不因 Siril 出现分类/排序/请求特判，仍是现行边界。
- 已完成与证据：本文件记录拆分回活动的核对。
- 未完成与遗留：需用户确认该架构约束或补当代决定
- 未执行验证：打包用例未运行；节点树外观未由用户预览
- 承接：后续承接待定

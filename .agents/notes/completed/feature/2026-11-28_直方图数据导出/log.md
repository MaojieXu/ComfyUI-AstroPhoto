# 直方图数据导出（`histo`）

> 迁移说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S35，行 1284-1313）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动，**待决定候选**。历史评审结论为「内用」，但没有任何节点、端口或文档承诺，也没有用户确认。
- 目标与范围：用 `histo` 计算单张图像某一图层的直方图，输出 Siril 的 `histo_<channel>.dat` 供外部分析。
- 实际结果：未实现。`command_table.py:70` 有 `histo` 的元数据行，`registry.py` 的 66 个节点中没有直方图节点，`extension/siril/nodes/` 无对应模块。
- 剩余工作：决定是否公开该能力；若公开，先核对 DAT 列结构、bin 数与值域，并确定通用文件端口的类型。
- 待决定事项：Q1 是否作为单张单通道节点公开；Q2 输出端口是否新增「非图像数据文件」类型；Q3 是否附带源图路径传递（GOAL 建议首版不传）。

## 当前需求
- R1（历史评审结论「内用」，未获用户确认）：`histo channel` 只做单张、单通道，节点不改图像。
- R2（候选待决定）：输出为通用文件路径承载 `.dat`，不得伪装成 `IMAGE_PATH`。
- R3（候选待决定）：解析失败时输出原始文件并说明曲线不可用，输出文件缺失则节点失败，不得伪造统计。
- R4（候选待决定）：Inspector 曲线只按核实后的列、区间、单位绘制，不对数据套用图像自动拉伸。

## 方案与决策
- 现状：`extension/siril/command_table.py:70` 记录 `histo channel`（0/1/2 对应红/绿/蓝）；`extension/siril/command_presentation.py` 未为其建立节点分组键。
- 未实现依据：`extension/siril/registry.py` 的 `NODE_DEFINITIONS` 66 项与 `docs/domains/node-list.md` 都没有直方图节点；`command_presentation.py:172` 附近的 `histo` 只出现在命令元数据。
- 取舍（历史评审）：不进入首版节点集，因为需要新的非图像数据端口与曲线视图，成本高于单次分析价值。
- 影响：目前只能离机调用 Siril CLI 取 DAT，工作流内无法获取直方图数据。

## 验收场景

### S1：单张单通道直方图数据可导出（关联 R1、R2）
- 前置条件：一张可加载的 FITS；已确定图层与通道编号。
- 操作与输入：运行节点并选择图层（红/绿/蓝或单色）。
- 预期结果：输出一份 `histo_<channel>.dat` 的通用文件路径，内容与 Siril 直接运行 `histo` 一致；端口类型不是 `IMAGE_PATH`。
- 当前验证：**未运行，未实现**。静态依据：`extension/siril/nodes/` 无 `histo` 模块，`registry.py` 无对应 `NodeDefinition`，`tests/` 无任何 `histo` 断言。
- 未覆盖：DAT 列结构、bin 数、RGB 与单色编号、位深与值域、非有限像素处理；界面曲线。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-28_直方图数据导出/log.md`｜登记该候选场景。
- 只读引用｜`extension/siril/command_table.py:70`、`extension/siril/registry.py`、`docs/domains/node-list.md`｜未实现证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S35 在业务去留评审中被判「内用」，未进入首版节点集。
- 2026-12-06：从归档提取为独立待决定 Feature；无代码、无测试、无用户决定，故不判完成也不判放弃。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_直方图数据导出` → `completed/feature/2026-11-28_直方图数据导出`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：历史评审结论为「内用」，但没有节点、端口或文档承诺，也未获用户确认。
- 已完成与证据：本文件记录判定为待决定候选。
- 未完成与遗留：是否作为节点暴露未决定
- 未执行验证：未实施
- 承接：后续承接待定

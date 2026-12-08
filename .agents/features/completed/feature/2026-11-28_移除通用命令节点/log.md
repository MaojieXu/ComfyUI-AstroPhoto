# 移除通用命令节点（只注册业务节点）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`PRD.md` R31、`DEV.md` R31 段、`TEST.md` R31 验证）提取生成。原文件**保留未删除**，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-a.md`。
>
> 2026-12-07 拆分说明：原 R1 同时要求「移除通用命令节点」与「移除高斯模糊、反相节点」。用户于 2026-12-07 确认保留这两个节点，后半句作废，其场景移入 `.agents/features/abandoned/feature/2026-11-28_移除高斯模糊与反相节点/log.md`；本日志只保留「通用命令不登记为节点」子场景。处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-nodes.md`。

## 当前状态

- **状态**：已完成并归档（2026-12-06 整理，2026-12-07 复核保留）。判定依据：2026-12-07 用户决定保留高斯模糊与图像反相两个业务节点，现行注册集合、注册用例与长期文档三者一致。
- **目标与范围**：Siril 命令是否成为 ComfyUI 节点由显式业务登记决定；未经业务设计的通用命令不登记为节点，只保留业务节点及其内部执行所需的 Siril 命令。
- **实际结果**：`extension/siril/registry.py` 的 `NODE_DEFINITIONS` 为 66 项业务节点；命令表的 201 条命令中其余 135 条不产生节点。高斯模糊（`AstroPhotoSiril_gauss`）与图像反相（`AstroPhotoSiril_neg`）按 2026-12-07 用户决定保留为业务节点。
- **未完成事项**：真实宿主的节点目录渲染与搜索交互未验收，界面验收归 `.agents/features/paused/research/2026-11-28_目录排序与搜索宿主验收/` 与 `.agents/features/paused/research/2026-11-28_真实宿主视觉与观测数据验收/`。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node` 的 `PRD.md` R31。

## 当前需求

- R1（用户决定，2026-12-07）：保留高斯模糊与图像反相两个业务节点。本决定推翻原 R31 后半句「移除未经业务设计的高斯模糊、反相节点」。
- R2（历史需求，2026-11-28）：移除通用命令节点，只保留业务节点及其内部执行所需的 Siril 命令。原记录写「已确认，@chat1」，但源 `PRD.md` R31 未见 `@chat1` 标记（`report-06-completed-core.md` §3.1 F2）；2026-12-07 用户对两个争议节点的去留决定认可现行 66 个业务节点集合，本项按现行实现与长期文档成立。
- R3（历史需求）：节点目录不再出现通用命令分类与命令级节点。

## 方案与决策

- 注册为显式业务登记：`extension/siril/registry.py` 的 `NODE_DEFINITIONS`（66 项）决定哪些命令成为节点，宿主装配、HTTP 节点目录与翻译生成共用同一份表。
- 命令仍以元数据形式存在于 `extension/siril/command_table.py`（201 条）与 `extension/siril/command_presentation.py`（16 个公开分组、29 个 `GROUPS` 键），供参数映射、目录文案与搜索别名使用，但不再各自成为节点。
- 历史数字「148 个通用命令节点」是当时的命令表口径；现行口径为 201 条命令中 66 条登记为节点，其余 135 条不产生节点。
- 2026-12-07：原 R1 后半句作废，节点代码、注册与文档条目均未改动。

## 验收场景

### S1：通用命令不登记为节点，只有业务节点进入注册表（关联 R2、R3）
- 前置条件：扩展已加载并注册节点；节点定义表与命令表可读。
- 操作与输入：读取插件节点列表与 `COMMANDS` 表，比较注册集合与命令集合，检查每个业务节点的分类与搜索别名来源。
- 预期结果：注册节点恰为 5 个公用节点与 66 个 `AstroPhotoSiril*` 业务节点；`COMMANDS` 为 201 条，其中 135 条不产生节点；没有任何通用命令级节点；每个业务节点的 `category` 与 `search_aliases` 由其命令元数据派生。
- 当前验证：2026-12-07 复核 `uv run pytest -q tests/nodes/test_registration.py` → **6 passed**（退出码 0）。断言依据：`:143` 断言 `len(COMMANDS) == 201`；`:131` 断言公用节点恰为 5 个；`:144-154` 的注册集合与 66 个节点 ID 集合相等（多一个即失败）；`:211-215` 断言每个节点的 `category`、`search_aliases` 与其命令元数据一致。`:220` 的 `describe()["node_id"] is None` 是恒真断言，不构成本场景证据（`report-06-completed-core.md` F9）。
- 未覆盖：真实宿主 `/object_info` 与节点目录的渲染和搜索交互；宿主验收脚本对旧节点 id 的引用。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_移除通用命令节点/log.md`｜从历史 Feature 提取该场景并归档。
- 2026-12-07｜修改｜`.agents/features/completed/feature/2026-11-28_移除通用命令节点/log.md`｜场景收窄为「通用命令不登记为节点」；R1 后半句按 2026-12-07 用户决定作废；补本轮复核证据与现行数字。
- 2026-12-07｜新增｜`.agents/features/abandoned/feature/2026-11-28_移除高斯模糊与反相节点/log.md`｜承接被用户决定取代的「移除高斯模糊与反相节点」场景。
- 未改动：`extension/siril/registry.py`、`extension/siril/command_table.py`、`extension/siril/command_presentation.py`、`docs/modules/nodes.md`、历史源目录。

## 关键变化

- 2026-11-28：历史记录要求在保留业务节点的同时移除未业务设计的高斯模糊与反相节点。
- 2026-12-06：从 `.agents/features/archive/2026-11-28-02-autostretch-node/` 提取为独立归档日志。
- 2026-12-07：用户确认保留高斯模糊与图像反相，原 R1 后半句作废，该子场景拆入 `archive/abandoned/feature/`；本日志保留「只注册业务节点、通用命令不登记」子场景，复跑注册用例 6 passed 并更正为现行的 201 条命令 / 66 个节点口径。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

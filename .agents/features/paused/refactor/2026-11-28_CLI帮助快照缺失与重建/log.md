# CLI 帮助快照缺失与重建

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：**活动 Feature（2026-11-28 需求登记，2026-12-06 重建；research 性质）**，判定为**待决定候选**。
- 目标：提供 164 条命令的 Siril 1.4.5 `help` 快照，供节点适配与核对引用；当前该参考文件与采集产物都不存在。
- 范围：`reference/Siril/Siril-1.4.5-CLI-help.md` 与 `.artifact/siril-1.4.5-command-help.txt`；不含命令表实现（`command_table.py`）。
- 当前进度：两处引用均失效，全仓无该文件。
- 剩余工作：决定是否重新采集、采集口径（版本、语言、是否含示例）与存放位置。
- 待决定事项：Q1 是否恢复该参考文件；Q2 采集脚本是否随仓库提供；Q3 与 `command_table.py` 的命令数口径（文档 201 vs 本轮解析 194 元组）如何统一。

## 当前需求
- R1（历史引用）：`GOAL.md:3` 以该文件为 66 份节点规格的依据；`DEV.md:188-190` 与 `TEST.md:215` 记录 164 次 `help` 采集与产物。
- R2（现行事实）：`reference/` 下只有 `ComfyUI_frontend`；`git ls-files reference` 无该路径；`.artifact/` 现只有 4 个 MCP 规划文件。

## 方案与决策
- 可选方案 A：按目标版本重新采集 164 条 `help` 并入库，作为只读参考；缺点是版本升级需重采且新增文本量大。
- 可选方案 B：不保留快照，只在需要时按命令即时查询本机 CLI；缺点是历史核对不可复现。
- 影响：无论哪种方案，历史测试计数（158 通过 / 123 通过 2 跳过）都不可复现，只能作历史口径。
- 来源为历史记录与本轮文件系统核对，未新增用户决定。

## 验收场景

### S1：参考文件存在且与命令表一致（关联 R1）
- 前置条件：仓库可读。
- 操作与输入：打开 `reference/Siril/Siril-1.4.5-CLI-help.md`，与 `extension/siril/command_table.py` 的命令集合比对。
- 预期结果：文件存在，覆盖 164 条命令；与命令表的命令名集合与语法要点一致，差异有说明。
- 当前验证：**未执行且前置不满足**（本轮禁止采集 CLI、无真实 Siril）。静态依据：`find`/`git ls-files` 均无该文件；`report-05-siril.md` §3 记录同一缺失；命令数口径差异为文档 201 与 `command_table.py` 本轮解析 194 条元组。
- 未覆盖：重建后的比对结果；其他被引用但不存在的附件（JUnit `results.xml`、隔离宿主目录）。

## 影响文件

- 2026-12-06｜移动｜`archive/2026-11-28-02-autostretch-node/SIRIL-CLI-AUDIT.md` → `evidence/SIRIL-CLI-AUDIT.md`｜164 条 CLI 实测的唯一载体，本 Feature 为其所有者（主 Agent 执行）。
- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-11-28_CLI帮助快照缺失与重建/log.md`｜按六章节重建该缺口；无代码、docs、测试变更。
- 未改动：`reference/**`、`.artifact/**`、`extension/siril/command_table.py`、历史归档目录。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：以 164 条 `help` 采集作为节点规格依据，快照路径写入 GOAL/DEV/TEST。
- 2026-12-06：从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md:3`、`DEV.md:188-190`、`TEST.md:215`）提取本场景；实测文件缺失，判定待决定候选：是否重建由用户决定，本轮不采集。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

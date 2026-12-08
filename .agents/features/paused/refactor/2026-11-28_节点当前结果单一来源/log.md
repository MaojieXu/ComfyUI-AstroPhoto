# 节点当前结果单一来源

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：**活动 Feature（2026-11-28 需求登记，2026-12-06 重建）**。「当前结果一套」的路径存在，但它与 `versions/<版本>` 队列结果并存，需用户确认口径。
- 目标：Siril 处理节点只维护一份当前结果，人工调参、下游读取与 MCP 共用它；新参数替换旧结果，不保留候选历史、不另建正式 outputs；源文件字节不变。
- 范围：自动拉伸当前的 FITS 与 PNG 结果、下游与 HTTP 读取路径、源文件不变性。
- 当前进度：静态阅读显示当前结果由 `NodeResultStore.publish()` 整体替换 `outputs/`+`previews/`；同时存在 `publish_version()` / `versions/<版本>` 供队列保留交付版本，`docs/domains/workflow.md` 已把该机制写成现行契约。
- 剩余工作：确认真实宿主中一次调参后只有一份当前结果、HTTP 与下游读到同一份；就 `versions/` 与「不另建正式 outputs」的关系取得用户确认。
- 待决定事项：Q1（`versions/` 是否属于本条排除的「候选历史／正式 outputs」）。

## 当前需求

- R1（已确认 2026-11-28，@chat1）：Siril 直接读取输入路径，节点只维护当前 FITS 与 PNG；新参数替换旧结果。
- R2（已确认）：不保留候选历史，不另建正式 outputs；人工、下游和 MCP 共用当前结果。
- R3（已确认）：结果放在指定数据根下，源文件字节不变。
- R4（已确认，2026-11-28 R19）：AutoStretch 复用通用节点结果目录，按端口组织产物，预览另存；本项更新 R16 的具体存储路径。

## 方案与决策

- 结果按节点实例作用域落在 `runtime/cache/nodes/<作用域 UUID>/`，端口目录 `outputs/<端口标识>/`，预览 `previews/`，草稿 `working-*`（来源：`docs/domains/workflow.md` 节点结果目录段、`astrophoto/storage/node_results.py`）。
- 发布整体替换：`NodeResults.publish()` 只保留 `outputs`、`previews` 两套目录；成功替换，失败保留上次成功结果。
- 与 R2 的偏差：现有 `publish_version()`/`mark_formal_version()` 与 `docs/domains/siril.md` 的「在节点作用域的 `versions/<版本>` 下发布 FITS 和 PNG」「交付给队列的版本保留到作用域清理」记录表明后一版设计引入了版本目录。该偏差本轮不判断对错，交用户决定。
- 影响：若确认 `versions/` 属于必要机制，则 R2 的「不另建正式 outputs」需改写为「不保留候选历史，队列交付版本另行保留」。

## 验收场景

全部场景**验证状态：未执行**。

### S1：换参数后只留一份当前结果（关联 R1、R2）
- 前置条件：节点已成功运行过一次，存在当前结果。
- 操作与输入：改参数再次运行，随后从下游节点与 HTTP 读取结果。
- 预期结果：只有一份当前结果；无候选历史列表；下游与 HTTP 读到同一份；`formal_outputs` 一类目录不产生。
- 当前验证：未执行（静态阅读：`publish()` 覆盖 `outputs`/`previews`；`versions/` 的存在构成对「无版本目录」的偏差）。
- 未覆盖：真实宿主与并发替换。

### S2：源文件字节不变（关联 R3）
- 前置条件：输入为宿主上的原始 FITS。
- 操作与输入：运行节点并与运行前比对输入文件校验和。
- 预期结果：源文件字节与元数据不变；结果只出现在节点缓存。
- 当前验证：未执行（历史记录曾用真实 Siril 1.4.5 验证通过，本轮未复跑）。
- 未覆盖：特殊 FITS（多 HDU、压缩、带扩展头）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-11-28_节点当前结果单一来源/log.md`｜按六章节重建；记录「当前结果 + `versions/`」并存的待决偏差。
- 未改动：`astrophoto/storage/node_results.py`、`extension/siril/`、`docs/domains/workflow.md`、历史归档目录。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`PRD.md` R3、`DEV.md` R3 段、`TEST.md` R3 验证）提取本单一场景重建。判定活动：完整回归与用户界面验收未做，且与现行 `versions/` 契约存在偏差。
- 2026-12-06：新增待决定 Q1，需用户确认版本目录与「不另建正式 outputs」的关系。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

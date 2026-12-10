# 真实 Drizzle 到叠加链路稳定

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：**活动 Feature（2026-11-28 需求登记，2026-12-06 重建；bugfix 性质）**。首轮真实 Drizzle 发布失败，定向复跑通过，Windows 稳定性未证明。
- 目标：真实 Siril 下 Drizzle 配准后直接叠加，主图与剔除图可读且两次运行结果稳定。
- 范围：`registration.py` 的 Drizzle 输出与 `stacking.py` 的消费链路，重点是发布阶段的 Windows 文件占用。
- 当前进度：普通与 Drizzle 两条真实链路在隔离目录定向复跑通过；首轮发布报 WinError 5。
- 剩余工作：在默认数据根连续两次运行，确认发布与清理不再失败。
- 待决定事项：无。

## 当前需求
- R1（已确认 2026-11-28 @chat1，PRD R28/R29）：Drizzle 结果保留 Siril 序列与 `drizztmp` 逐帧权重供叠加消费，权重缺失则不发布；叠加在临时副本上执行。
- R2（历史缺陷）：`TEST.md:31` 记「首轮真实 Drizzle 发布出现 WinError 5；换隔离目录后两条链路通过，未证明 Windows 发布稳定」。

## 方案与决策
- Drizzle 产物与权重不重建、不复制成新序列，叠加直接读原序列与 `drizztmp`（`docs/domains/siril.md:57`）。
- 发布与清理共用有限重试助手，短暂冲突重试，持续占用报失败并回滚（另一场景覆盖助手本身）。
- 影响：Drizzle 链路的失败点集中在发布时序，而非算法本身。
- 来源为 2026-11-28 历史记录与本轮静态核对，不含新决定。

## 验收场景

### S1：Drizzle 配准到叠加两次运行稳定（关联 R1、R2）
- 前置条件：真实 Siril、多帧可 Drizzle 的数据集、默认数据根。
- 操作与输入：Drizzle 配准 → 叠加，连续执行两次并读取主图与剔除图。
- 预期结果：两次都产出可读的主图与剔除图；发布阶段不出现 WinError 5/32；权重缺失时明确不发布。
- 当前验证：**未执行（本轮无真实 Siril，未运行 pytest）**。静态依据：`extension/siril/nodes/registration.py` 的 Drizzle 分支、`extension/siril/nodes/stacking.py` 对序列与权重的读取、`astrophoto/storage/node_results.py:184` 的发布重试；历史证据为 `TEST.md:10`（通过）与 `:31`（待复测），`:242` 记「真实 Siril、配准和 Drizzle 联调未执行」。
- 未覆盖：默认数据根下的两次连续运行；权重目录的清理时序；真实宿主队列并发。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-11-28_真实Drizzle到叠加链路稳定/log.md`｜按六章节重建该缺陷场景；无代码、docs、测试变更。
- 未改动：`extension/siril/nodes/registration.py`、`extension/siril/nodes/stacking.py`、`astrophoto/storage/node_results.py`、历史归档目录。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：用户确认 Drizzle 保留序列与逐帧权重、叠加消费该结构（PRD R28/R29）。
- 2026-11-28：首轮真实 Drizzle 发布失败（WinError 5），定向复跑通过，标记待复测。
- 2026-12-06：从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（PRD R28/R29、`TEST.md:10,31,242`）提取本单一场景重建；判定活动：稳定性未证明。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/research/2026-11-28_真实Drizzle到叠加链路稳定` → `completed/research/2026-11-28_真实Drizzle到叠加链路稳定`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：Drizzle 到叠加仍是叠加节点的重要链路。
- 已完成与证据：本文件记录首轮真实 Drizzle 发布失败、定向复跑通过。
- 未完成与遗留：Windows 稳定性未证明；默认数据根连续两次运行未做
- 未执行验证：真实 Siril 稳定性验证未完成
- 承接：后续承接待定

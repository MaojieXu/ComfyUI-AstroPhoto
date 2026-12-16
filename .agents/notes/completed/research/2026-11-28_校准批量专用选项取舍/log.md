# 校准批量专用选项取舍（`-all` / `-fitseq`）

> 迁移说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`SIRIL-CALIBRATION-PROPOSAL.md:10`、`PRD.md` R26）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动，**待决定候选**。需求未获用户追认，当前实现已自选一种做法，需用户确认或改回。
- 目标与范围：确定校准节点是否公开 `calibrate` 的批量专用选项 `-all` 与 `-fitseq`，或明确维持不公开并记录理由。
- 实际结果：现行校准节点只传 `-prefix`，`-all`/`-fitseq` 均未暴露，也没有任何界面或文档解释该取舍。
- 剩余工作：请用户任选其一并记录理由；若选择公开，需先核对 1.4.5 对序列选择与配准标记的实际语义。
- 待决定事项：Q1 是否公开；Q2 若不公开，是否需要在文档中写明「批量按整目录成员处理，不支持 Siril 的帧选择标记」。

## 当前需求
- R1（历史提案，未获用户确认）：`SIRIL-CALIBRATION-PROPOSAL.md:10` 把 `-cc`/`-fix_xtrans` 与 `-all`/`-fitseq` 一并列为「待用户确认」。
- R2（已确认，2026-11-28 @chat1）：校准节点必须能处理单张与整组子帧，单张走 `calibrate_single`、批量走 `calibrate`。
- R3（候选待决定）：首版不暴露或明确公开 `-all`/`-fitseq`，两者择一并有依据。

## 方案与决策
- 现行实现（静态阅读）：`extension/siril/nodes/calibration.py:39` 批量命令为 `calibrate src <args> -prefix=cc_`，`:48` 单张为 `calibrate_single <file> <args> -prefix=out_`；全文没有 `-all`、`-fitseq` 分支。
- 判据来源：`SIRIL-NODE-INVENTORY.md` 与 `PRD.md` R26 只要求「暗场或坏像素图修复与阈值」「校准单张与批量」，未提帧选择标记。
- 影响：批量校准按传入目录的全部成员执行，无法复用 Siril 序列里已排除/已配准的帧；该限制目前没有任何用户可见说明。
- 决策来源为 2026-11-28 历史提案，**不是现行用户决定**。

## 验收场景

### S1：`-all` / `-fitseq` 的公开与否有明确结论（关联 R1、R3）
- 前置条件：源码树可读；校准节点已注册。
- 操作与输入：读 `extension/siril/nodes/calibration.py` 的命令拼装；读 `/object_info` 中 `AstroPhotoSiril_calibrate` 的输入列表。
- 预期结果：二者要么都不出现且文档写明理由，要么以明确开关出现并说明与目录成员的关系；不存在「部分拼接、状态未定」的中间态。
- 当前验证：**静态阅读，未运行**。证据：`calibration.py:26-48` 只有 `-bias=`/`-dark=`/`-flat=`/`-cc=`/`-opt=`/`-cfa`/`-debayer`/`-equalize_cfa`/`-prefix=`，无 `-all`/`-fitseq`；`docs/domains/siril.md` 校准段未提这两项。
- 未覆盖：真实 Siril 1.4.5 下 `-all`/`-fitseq` 对序列选择与配准标记的实际行为；界面说明文案。

## 影响文件

- 2026-12-06｜移动｜`archive/2026-11-28-02-autostretch-node/SIRIL-CALIBRATION-PROPOSAL.md` → `evidence/SIRIL-CALIBRATION-PROPOSAL.md`｜校准选项提案的唯一载体（主 Agent 执行）。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-11-28_校准批量专用选项取舍/log.md`｜登记该待决定取舍。
- 只读引用｜`extension/siril/nodes/calibration.py`、`docs/domains/siril.md`、历史 `SIRIL-CALIBRATION-PROPOSAL.md`｜实现与提案证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：`SIRIL-CALIBRATION-PROPOSAL.md:10` 把批量专用选项列为待确认，未获用户回复。
- 2026-12-06：从归档提取为独立待决定 Feature；现行实现选择「不暴露」，但仍缺用户追认与文档说明，故不判 completed。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/research/2026-11-28_校准批量专用选项取舍` → `completed/research/2026-11-28_校准批量专用选项取舍`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：校准节点是否公开 `-all` 与 `-fitseq` 仍待决定。
- 已完成与证据：本文件记录当前实现已自选一种做法。
- 未完成与遗留：需求未获用户追认；若选择公开需先核对 1.4.5 序列选择与配准标记语义
- 未执行验证：未核对真实 Siril 语义
- 承接：后续承接待定

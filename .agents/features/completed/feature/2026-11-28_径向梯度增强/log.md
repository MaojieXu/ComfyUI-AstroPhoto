# 径向梯度增强

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S61，行 2258-2290）提取生成；原文件保留未删除。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：需求未见用户追认（GOAL 对 S09 之后逐条为「待确认取舍」），且当前验证中「真实 Siril 实际执行」与用例证据不符（证据类别：mixed）；等待用户确认与真实验收后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：本轮实跑用例通过，且实现、注册表与节点清单三者一致。
- **第七阶段更正（2026-12-07）**：证据类别为混合（2 项真实 + 2 项替身或纯单测）。第六阶段状态行的「真实 Siril 结论不成立（证据类别：混合）」应写成「真实 CLI 与替身并存」；真实部分成立，且源评审结论为暂缓（`GOAL-节点草图与规范.md` S61，行 2260），未见解除暂缓的用户决定；2026-12-07 用户决定「其他现存或待定节点相关内容先保留」只表示节点内容先保留，不等同暂缓解除或参数确认。状态保持活动、候选、待决定，不改为 completed。
- **目标**：用 `rgradient` 的 Larson–Sekanina 滤波以指定中心组合径向与旋转位移，突出径向结构。
- **实际结果**：四参数（中心 X/Y、径向位移、角度位移）映射、FITS 校验、失败保留上次结果、两种行序下预览与正式结果一致均已实现。
- **未完成事项**：真实彗星素材上的分析效果；无。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node`（`GOAL.md` S61，行 2258-2290）。

## 当前需求

- R1（历史方案 2026-11-28，来源为 `GOAL.md` S61，行 2258-2290 的评审结论与参数表；未见针对本节点的用户逐条追认，本轮按现行实现记录）：单张单色或 RGB FITS 输入输出，结果为分析性变换而非保留原始光度。
- R2（历史方案，同上）：中心与位移显式传入，允许负值；非有限值拒绝。

## 方案与决策

- `gradient_command` 校验数值允许负值并拒绝非有限（`extension/siril/nodes/rgradient.py:15-25`）。
- `gradient_operations` 在 TOP-DOWN 行序时先镜像工作副本，失败保留上次结果（同文件 `:26-60`）。
- 以上来源为 2026-11-28 历史记录与 2026-12-06 本轮静态核对，本轮未产生新决定。

## 验收场景

### S1：四参数传递与行序一致性（关联 R1、R2）
- 前置条件：节点已注册 `AstroPhotoSiril_rgradient`，有单帧 FITS（含 TOP-DOWN 与 BOTTOM-UP 两种行序）。
- 操作与输入：设定中心与位移运行；再以两种行序比对预览与正式结果；最后构造非有限参数。
- 预期结果：命令为 `rgradient xc yc dR dalpha`，负值被接受、非有限值报错；两种行序下预览与正式结果一致；失败保留旧结果。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_siril_rgradient.py` → **4 passed**（本机 `C:/Program Files/Siril/bin/siril-cli.exe`；`ASTROPHOTO_SIRIL_TEST_CLI` 指向该文件，需真实 Siril 的用例因此实际执行而非跳过）。
- 2026-12-07 证据补充：上句需分层。`tests/backend/test_siril_rgradient.py` 4 项用例中 `test_real_gradient_preview_matches_formal_for_both_row_orders` 的两个参数（TOP-DOWN、BOTTOM-UP）由 `ASTROPHOTO_SIRIL_TEST_CLI` 门控并启动真实 Siril，断言预览 PNG 与同参数正式拉伸的缩略图相同、源文件字节不变；另 2 项为无门控的数值参数与失败保留单测。第七阶段复跑：设环境变量 **4 passed**，不设 **2 passed / 2 skipped**。真实 Siril 效果覆盖两种行序下预览与正式结果一致；真实彗发素材的结构增强、宿主中心选点交互未验证。
- 未覆盖：真实彗发素材的结构增强效果；真实宿主的中心选点交互。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-28_径向梯度增强/log.md｜按六章节归档该单一场景。
- 2026-12-06｜只读引用，未修改｜`extension/siril/nodes/rgradient.py`、`extension/siril/registry.py`、`docs/domains/node-list.md`、历史源目录｜实现与文档证据。
- 未改动：代码、测试、`docs/`、`AGENTS.md`、`locales/`、`frontend/`、`mcp/`；未删除或移动任何旧文件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_径向梯度增强/` → `.agents/features/paused/feature/2026-11-28_径向梯度增强/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`GOAL.md` S61，行 2258-2290 记录该能力的评审结论与参数面。
- 2026-12-06：从历史 Feature 提取为独立归档日志；判定完成，因为本轮 `tests/backend/test_siril_rgradient.py` 实跑 4 passed（docs/domains/node-list.md:116 登记 `AstroPhotoSiril_rgradient`），实现与文档一致。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求无用户追认，且真实 Siril 结论不成立（证据类别：混合），按补验规则由 completed 移回活动目录，状态改为候选、待决定；原文保留，证据见 report-06-siril.md §3.5。
- 2026-12-07（第七阶段）：证据类别为混合，补充 2 项真实 CLI / 2 项替身或纯单测的分层与两种复跑结果；补充记录源评审结论为暂缓且无解除依据，2026-12-07 保留节点内容的决定不构成解除暂缓。状态保持活动、候选、待决定，不改为 completed；逐条判定见 [report-07-siril-d.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md) SC-L10-121。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_径向梯度增强` → `completed/feature/2026-11-28_径向梯度增强`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/rgradient.py`，需求未获用户追认。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实增强效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

# 图像反相（`neg`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S15，行 655-681）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动、已确认保留（2026-12-07）；参数与界面未确认（2026-12-07 由 completed 移回活动）。用户 2026-12-07 确认高斯模糊与图像反相保留，并要求其他现存或待定节点相关内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`）；原「暂缓」（`GOAL.md` S15，行 657）是历史评审结论，不是用户要求。证据类别：stub（见 report-06-siril.md §3.4），只覆盖发布/失败契约，真实 Siril 效果未验证。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行用例通过（发布、源文件不变、失败保留旧结果）。
- 保留决定范围：节点内容与注册保留；位深换算语义、界面预览与滑动比较、真实 1.4.5 反相数值均未确认。原「移除高斯模糊与反相节点」需求已按同一决定作废，见 `.agents/features/abandoned/feature/2026-11-28_移除高斯模糊与反相节点/log.md`。
- 目标与范围：反转单张图像像素亮度，产出可供下游使用的反相图；无参数。
- 实际结果：`AstroPhotoSiril_neg` 已注册，命令为 `neg`，单张进单张出。
- 未完成事项：真实 Siril 位深换算核对、界面滑动比较；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S15。

## 当前需求
- R1（历史评审结论「暂缓」，用户确认：无）：提供无参数的单图反相节点。
- R2（候选）：整图反相取决于输入像素格式，位深不作为业务选项。
- R3（候选）：核验当前运行器的位深转换（浮点 `1-value`、16 位 `65535-value`）与范围外浮点值。
- R4（候选）：预览直接显示，不在两图上独立做自动拉伸。

## 方案与决策
- 实现：`extension/siril/nodes/invert.py:11-25` 隔离目录 `load` → `neg` → `save result`，校验产物为单张图后按节点作用域发布。
- 失败语义：任何失败保留上一次正式结果，源文件只读。
- 取舍理由（历史记录）：不暴露任何参数，位深由输入决定，避免让用户在无意义选项间选择。

## 验收场景

### S1：反相结果发布且失败不替换旧结果（关联 R1、R3）
- 前置条件：一张单色或 RGB FITS。
- 操作与输入：运行反相；再让 CLI 失败后重试。
- 预期结果：命令为 `neg`；输出为实际反相的 FITS；源文件字节不变；失败时旧结果仍可读。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_invert.py`（`ASTROPHOTO_SIRIL_TEST_CLI=...siril-cli.exe`）→ `1 passed`：`test_invert_publishes_result_and_preserves_source_and_previous_on_failure` 用替身 CLI 断言发布、源文件不变、失败后旧结果保留。
- 2026-12-07 更正：本文件不读 `ASTROPHOTO_SIRIL_TEST_CLI`，用例不调用 Siril。`test_invert_publishes_result_and_preserves_source_and_previous_on_failure` 只断言命令为 `neg`，反相数值 `1 - pixels` 由测试自己写入 `result.fit`；其余断言为源文件不变与失败后旧结果保留。覆盖发布/失败契约，真实 Siril 的位深换算（浮点 `1-value`、16 位 `65535-value`）与范围外浮点值未验证。本轮复跑 `tests/backend/test_siril_invert.py` → `1 passed`。
- 未覆盖：真实 Siril 的位深换算与范围外浮点值行为；界面预览与滑动比较。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_图像反相/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/invert.py`、`tests/backend/test_siril_invert.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_图像反相/` → `.agents/features/paused/feature/2026-11-28_图像反相/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S15 评审结论「暂缓」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 1 passed，发布与失败保留均被断言。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_invert.py`，证据类别 stub 成立，反相数学由测试构造而非 Siril 产出。节点保留已由用户 2026-12-07 确认（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），状态改为活动、已确认保留；历史暂缓仍为历史评审结论，参数、真实效果与界面仍未确认。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_图像反相` → `completed/feature/2026-11-28_图像反相`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：用户 2026-12-07 确认高斯模糊与图像反相保留，节点仍在 `extension/siril/nodes/invert.py`。
- 已完成与证据：本文件记录保留确认与参数/界面未确认的状态。
- 未完成与遗留：参数与界面未确认
- 未执行验证：真实 Siril 与宿主未验证
- 承接：后续承接待定

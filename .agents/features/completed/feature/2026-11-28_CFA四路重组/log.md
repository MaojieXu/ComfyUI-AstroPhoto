# CFA 四路重组（`merge_cfa` / `seqmerge_cfa`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S14，行 621-654）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行真实 Siril 往返用例通过（含去马赛克一致性）。
- 目标与范围：把四个处理后的单色采样平面写回一个 Bayer 马赛克，供后续去马赛克或科学处理。
- 实际结果：`AstroPhotoSiril_merge_cfa` 已注册，四个文件槽 + 四个文件夹槽 + 显式 Bayer 排列；单张走 `merge_cfa`、批量走 `seqmerge_cfa`。
- 未完成事项：界面预览（未去马赛克网格提示）；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 待决定事项：历史评审结论为暂缓，解除依据缺失；用户 2026-12-07 保留节点内容，不代表暂缓解除或参数确认。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S14。

## 当前需求
- R1（历史评审结论「暂缓」，用户确认：无）：单独提供重组节点，要求完整四路输入并显式确认 Bayer 排列。
- R2（候选）：只能连接完整一套；批量四个序列须同尺寸、同位深、同帧数并按成员一一配对。
- R3（候选）：独立来源目录无法验证逐帧对应时提示缺少配对信息，不按文件名排序盲配。
- R4（候选）：图样位置按 1.4.5 解析证据定案（帮助语法行与正文冲突处），记录实际 Bayer 排列。

## 方案与决策
- 单张：`extension/siril/nodes/merge_cfa.py:42-82` 先校验四个平面的尺寸/位深/行序（`:58-63`），再以受控别名调用 `merge_cfa CFA0..CFA3 <pattern>`。
- 批量：`merge_cfa.py:83-172` 按帧身份分组后逐帧重组，失败重试一次，已验证帧保留、失败帧不发布。
- 校验：未选排列时用 `CHOOSE_PATTERN` 占位值拒绝（`:181-204` 的 `pattern` 输入），不默认某个图样。
- 取舍理由（历史记录）：重组是重建传感器采样，不并入 RGB 合成。

## 验收场景

### S1：四路输入往返为原始 Bayer 图（关联 R1、R2、R4）
- 前置条件：真实 Siril 1.4.5；一张带 `BAYERPAT` 与 `ROWORDER` 的图，先用 `split_cfa` 拆成 CFA0-CFA3。
- 操作与输入：分别以 TOP-DOWN/RGGB 整数与 BOTTOM-UP/GBRG 浮点两组运行重组。
- 预期结果：重组结果与原始像素逐元素相等，`BAYERPAT`/`ROWORDER` 头保持，且与原始图同时去马赛克后颜色一致。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril.py -k merge_cfa`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `2 passed`（`test_merge_cfa_real_round_trip[TOP-DOWN-RGGB-False]`、`[BOTTOM-UP-GBRG-True]`）：真实 Siril 拆分→重组后 `assert_array_equal` 通过、头字段保持、与原始图的 debayer 结果同形。另 `uv run pytest -q tests/backend/test_siril_frame_identity.py` → `10 passed`，覆盖批量只发布完整已验证组、失败重试保留已验证帧、被替换平面被拒绝。
- 2026-12-07 更正：真实证据只有 2 项（`test_merge_cfa_real_round_trip[TOP-DOWN-RGGB-False]`、`[BOTTOM-UP-GBRG-True]`），读 `ASTROPHOTO_SIRIL_TEST_CLI`，不设时 skip；`test_siril_frame_identity.py` 的 10 项为替身，覆盖批量只发布完整已验证组与失败重试契约。真实用例的断言除 `assert_array_equal` 外还包含 `BAYERPAT`/`ROWORDER` 保持、与原始图 debayer 结果逐像素相同，以及 `CHOOSE_PATTERN`/尺寸偏差/非零 offset/取消四类拒绝。本轮设变量复跑 `tests/backend/test_siril.py -k "merge_cfa or icc"` → `3 passed`（其中 merge_cfa 2 项）。
- 未覆盖：界面预览语义（未去马赛克网格）；`seqmerge_cfa` 图样参数位置的 1.4.5 原始解析证据（以实际往返结果为准）。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_CFA四路重组/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/merge_cfa.py`、`extension/siril/frame_identity.py`、`tests/backend/test_siril.py:137-175`、`tests/backend/test_siril_frame_identity.py`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_CFA四路重组/` → `.agents/features/paused/feature/2026-11-28_CFA四路重组/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S14 评审结论「暂缓」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行真实 Siril 往返 2 passed，批量身份校验 10 passed。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril.py:138-196` 与 `test_siril_frame_identity.py`，证据类别 real 成立（真实往返 2 项 + 替身 10 项）。历史评审结论为暂缓（`GOAL.md` S14，行 623），解除依据缺失；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表暂缓解除或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_CFA四路重组` → `completed/feature/2026-11-28_CFA四路重组`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/merge_cfa.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实样本重建未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

# CFA 四路拆分（`split_cfa` / `seqsplit_cfa`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S13，行 590-620）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：stub，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行用例通过（四路发布、缺一路不发布、帧身份随输出）。
- 目标与范围：把 Bayer 图的四个采样位置分别导出，供单独修复/去噪或之后重组；单张与原生批量共用一个节点。
- 实际结果：`AstroPhotoSiril_split_cfa` 已注册，8 个输出槽（CFA0-CFA3 文件与文件夹各四个），无用户参数。
- 未完成事项：单张分支真实运行；界面位置切换与网格差异提示；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 待决定事项：历史评审结论为暂缓，解除依据缺失；用户 2026-12-07 保留节点内容，不代表暂缓解除或参数确认。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S13。

## 当前需求
- R1（历史评审结论「暂缓」，用户确认：无）：以四个位置为输出，单张与原生批量两套固定槽。
- R2（候选）：位置名与分量顺序沿用 Siril 的 CFA0-CFA3，不把不同 Bayer 图样强行映射成同一颜色顺序。
- R3（候选）：需要已知 Bayer 源与可验证尺寸；未知输出元数据不作承诺。
- R4（候选）：缺一位置不发布其他三套；内部序列前缀不暴露。

## 方案与决策
- 单张：`extension/siril/nodes/split_cfa.py:29-52` 一次 `split_cfa` 调用后逐个读取 `CFA0_…/CFA3_…` 产物，缺项抛 `SIRIL_OUTPUT_INVALID`。
- 批量：`split_cfa.py:54-82` 经 `process_batch` 产出四套目录，并用 `frame_identity` 清单记录每帧的 `frame_id` 与位置标签，供重组配对。
- 清单：`extension/siril/frame_identity.py` 的 `write_manifest`/`group_planes` 负责身份与缺成员检测。
- 取舍理由（历史记录）：不把位置名改成颜色名，避免错误映射。

## 验收场景

### S1：四路拆分发布与帧身份记录（关联 R1、R4）
- 前置条件：Bayer 序列（≥2 帧）；四个输出目录按 CFA0-CFA3 排列。
- 操作与输入：运行批量拆分；再构造缺少某一位置成员的四目录集合。
- 预期结果：四套目录各含相同帧数与相同 `frame_id`；缺一路时 `group_planes` 报错，缺成员帧不进入重组配对。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_frame_identity.py` → `10 passed`，其中 `test_split_batch_records_same_ids_for_all_four_planes` 断言四路同名同 `frame_id`、`test_four_branches_match_identity_and_detect_missing_members` 断言缺一路报错、`test_manifest_rejects_replaced_extra_and_unsafe_files` 断言清单拒绝被替换与越界文件。
- 2026-12-07 更正：`test_siril_frame_identity.py` 的 10 项均属替身：逐项替换 `script_target`/`run_script` 或 `process_batch` 的 runner，本文件不读 `ASTROPHOTO_SIRIL_TEST_CLI`。真实 Siril 的 `split_cfa` 只在 `tests/backend/test_siril.py::test_merge_cfa_real_round_trip` 中作为前置命令运行，本场景尚未对其四路产物做断言；单张 `split_image` 本次未验证。当前用例覆盖四路发布、四路同名同 `frame_id`、缺一路报错与清单拒绝被替换/越界文件的发布/失败契约。本轮复跑 `tests/backend/test_siril_frame_identity.py` → `10 passed`。
- 未覆盖：单张 `split_image` 的真实 Siril 运行；界面位置切换预览；未知输出元数据清单。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_CFA四路拆分/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/split_cfa.py`、`extension/siril/frame_identity.py`、`tests/backend/test_siril_frame_identity.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_CFA四路拆分/` → `.agents/features/paused/feature/2026-11-28_CFA四路拆分/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S13 评审结论「暂缓」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 10 passed，四路发布与帧身份/缺成员检测均被断言。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_frame_identity.py`，证据类别 stub 成立。历史评审结论为暂缓（`GOAL.md` S13，行 592），解除依据缺失；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表暂缓解除或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_CFA四路拆分` → `completed/feature/2026-11-28_CFA四路拆分`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/split_cfa.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实 CFA 样本验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

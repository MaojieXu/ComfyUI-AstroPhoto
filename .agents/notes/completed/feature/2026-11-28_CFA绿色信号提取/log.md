# CFA 绿色信号提取（`extract_Green` / `seqextract_Green`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S11，行 530-557）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行真实 Siril 批量用例通过。
- 目标与范围：平均同一 Bayer 单元的绿色采样，得到宽高约为原图一半的单色图；单张与原生批量共用一个节点。
- 实际结果：`AstroPhotoSiril_extract_Green` 已注册，输出「绿色信号 · 文件路径」与「绿色信号 · 文件夹路径」，无用户参数。
- 未完成事项：单张分支真实运行、Bayer 缺失报错文案、界面单结果预览。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S11。

## 当前需求
- R1（历史评审结论「保留」，用户确认：无）：保持无参数，单张与原生批量共用一个节点。
- R2（候选）：仅接收尚未去马赛克、已知 Bayer 排列的 FITS；排列从输入元数据取得，不从偏好猜测。
- R3（候选）：输出尺寸约为原图一半，需在工作目录核对 `Green_` 产物与成员对应后再发布。
- R4（候选）：源图是马赛克且输出网格改变，不开放滑动比较。

## 方案与决策
- 实现落点：`extension/siril/cfa_extraction.py:17-56` 与 Hα/O III 共用一条提取链，`kind="green"` 走 `extract_Green`/`seqextract_Green`。
- 校验：`cfa_extraction.py:37-39` 对不含 Bayer 标记或非单通道的帧抛 `SIRIL_FRAME_INVALID`，不静默使用无关图样。
- 发布：批量经 `batch.process_batch` 只发布核对过的帧，帧身份随输出传播。
- 取舍理由（历史记录）：不合并进 S05，因为输入滤镜语义与输出尺寸不同。

## 验收场景

### S1：批量绿色信号提取与失败帧排除（关联 R1、R3）
- 前置条件：4 帧 RGGB Bayer 序列，其中 1 帧不可读。
- 操作与输入：以文件夹输入运行绿色信号提取。
- 预期结果：产出绿色单色序列，帧数为 3、尺寸为原图一半、失败帧不进入结果。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_mixed_batch.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `11 passed`，其中 `test_mixed_batch_keeps_successful_frames[green]` 用真实 Siril 跑 4 帧（含 1 帧不可读），断言 `report == {"total": 4, "failed": 1}` 且发布 3 张非空结果。另 `uv run pytest -q tests/nodes/test_cfa_extraction.py` 中 `AstroPhotoSiril_extract_Green` 端口契约（`image_result`/`folder_result`、可选输入、分类 `01 Preprocessing/03 CFA Signals and Channels`）通过（3 项之一）。
- 2026-12-07 更正：S1 的失败帧不是「不可读」——`test_mixed_batch_keeps_successful_frames[green]` 为 `b.fit` 写的是可读的 uint16 FITS，只是缺 `BAYERPAT` 头，由 `cfa_extraction` 的 Bayer 标记校验拒绝，故仍得到 `{"total": 4, "failed": 1}` 与 3 张非空结果。真实 Siril 执行发生在 `seqextract_Green` 批量；`tests/nodes/test_cfa_extraction.py` 只校验 Schema 端口、可选输入与分类，不调用 Siril。`test_mixed_batch_keeps_successful_frames` 的 10 个参数全部读 `ASTROPHOTO_SIRIL_TEST_CLI`，不设时 skip（本轮实测 `1 passed, 10 skipped`）；本轮设变量复跑 `test_siril_mixed_batch.py` → `11 passed`、`tests/nodes/test_cfa_extraction.py` → `3 passed`。
- 未覆盖：单张分支真实运行；Bayer 排列不可确认时的报错表现；界面尺寸标注与预览。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_CFA绿色信号提取/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/cfa_extraction.py`、`extension/siril/nodes/extract_green.py`、`tests/backend/test_siril_mixed_batch.py`、`tests/nodes/test_cfa_extraction.py`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_CFA绿色信号提取/` → `.agents/features/paused/feature/2026-11-28_CFA绿色信号提取/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S11 评审结论「保留」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：批量路径本次真实 Siril 运行通过，端口契约用例通过。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `test_siril_mixed_batch.py` 的 green 分支与 `tests/nodes/test_cfa_extraction.py`，证据类别 real（批量）成立，失败帧原因是缺 Bayer 标记而非不可读。历史评审结论为「保留」（`GOAL.md` S11，行 532），无用户逐项追认；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表需求追认或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_CFA绿色信号提取` → `completed/feature/2026-11-28_CFA绿色信号提取`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/extract_green.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实 CFA 样本验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

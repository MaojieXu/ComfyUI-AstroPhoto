# 窄带 Hα 与 O III 信号提取（`extract_Ha` / `extract_HaOIII`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S05，行 305-342）提取生成。原文件保留未删除，处置记录见 `.agents/features/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态
- 状态：已完成并归档（2026-12-06 整理）。判定依据：需求已确认 + 节点与端口存在 + 本次实际运行真实 Siril 批量用例通过。
- 目标与范围：从 Bayer CFA 采样提取 Hα，或从双窄带 OSC 素材生成 Hα 与 O III；单张与原生批量共用实现。
- 实际结果：两个节点 `AstroPhotoSirilExtractHa`（双输出）与 `AstroPhotoSiril_extract_HaOIII`（四输出）；批量命令 `seqextract_Ha` / `seqextract_HaOIII`。单张 Hα 节点 ID 为 `AstroPhotoSirilExtractHa`（无下划线），序列变体为 `AstroPhotoSiril_extract_HaOIII`。
- 未完成事项：单张分支真实运行、`-upscale`/`-resample` 的单张映射、界面选通道预览由用户验收。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S05。

## 当前需求
- R1（已确认 2026-11-28 @chat1）：合并 Hα 与 Hα+O III 两种业务，原生批量与单张共用实现。
- R2（已确认）：输入须为未去马赛克且 Bayer 排列可确认的 FITS；不能确定排列时明确报错，不借用全局偏好。
- R3（已确认）：输出顺序固定为 Hα 文件、O III 文件、Hα 文件夹、O III 文件夹；只发布实际生成的信号，其他槽占位。
- R4（已确认）：按模式映射 `-upscale`、`-resample=ha`、`-resample=oiii`；两套输出目录不混放。

## 方案与决策
- 实现落点：`extension/siril/cfa_extraction.py:17-56` 统一处理 Hα/O III/绿色三种信号；`extension/siril/nodes/extract_ha.py`、`extract_haoiii.py` 只做 Schema 与参数透传。
- 校验：`cfa_extraction.py:37-39` 对非 Bayer 单通道帧抛 `SIRIL_FRAME_INVALID`；`:55` 缺少任一信号产物即 `SIRIL_RUN_FAILED`，不发布半边结果。
- 批量发布：`extension/siril/batch.py` 按 `Ha_`/`OIII_` 前缀配对，帧身份与成员映射逐帧核对。
- 取舍理由（历史记录）：不把绿色 CFA 提取并入本节点（其输入输出语义不同，见独立 Feature）。

## 验收场景

### S1：批量双窄带提取发布成对信号（关联 R1、R3、R4）
- 前置条件：4 帧 RGGB 标记的 Bayer 序列，其中 1 帧不可读。
- 操作与输入：以「Hα + O III」模式运行文件夹输入。
- 预期结果：发布 Hα 与 O III 两套各 3 帧、同名配对、形状一致；失败帧不进入任何一套。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_mixed_batch.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `11 passed`，其中 `test_mixed_batch_keeps_successful_frames[ha]` 与 `[haoiii]` 用真实 Siril 跑 `seqextract_Ha` / `seqextract_HaOIII`：断言 `report == {"total": 4, "failed": 1}`、两套各 3 帧、`Ha_`/`OIII_` 去前缀同名、逐帧形状一致。另 `uv run pytest -q tests/nodes/test_cfa_extraction.py` → 端口契约 3 项之 2 与本场景相关，均 passed。
- 2026-12-07 复核：`uv run pytest -q tests/backend/test_siril_mixed_batch.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`，siril 1.4.5）→ **11 passed**，`[ha]` 与 `[haoiii]` 为真实调用；`uv run pytest -q tests/nodes/test_cfa_extraction.py` → **3 passed**。注册节点 ID 已按 `extension/siril/registry.py` 与 `tests/nodes/test_registration.py` 核实（上条更正）。
- 未覆盖：单张分支真实运行；`-upscale` 与 `-resample` 的显式参数断言；界面信号切换预览。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-28_窄带Hα与OIII信号提取/log.md`｜从归档提取该单一场景并归档。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-11-28_窄带Hα与OIII信号提取/log.md`｜追加第七阶段复核命令与结果；更正单张 Hα 节点 ID 为 `AstroPhotoSirilExtractHa`。
- 只读引用｜`extension/siril/cfa_extraction.py`、`extension/siril/nodes/extract_ha.py`、`extract_haoiii.py`、`tests/backend/test_siril_mixed_batch.py`、`tests/nodes/test_cfa_extraction.py`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。

## 关键变化
- 2026-11-28：S05 获用户确认，Hα 与 Hα+O III 合并为共用实现，四固定槽。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次真实 Siril 批量运行发布成对信号，失败帧被排除。
- 2026-12-07：第七阶段复核，复跑 11 passed（含 `[ha]`/`[haoiii]` 真实 Siril）+ 3 passed；更正单张 Hα 节点 ID 为 `AstroPhotoSirilExtractHa`，维持 completed。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

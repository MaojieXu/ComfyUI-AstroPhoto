# 图像重采样（`resample` / `seqresample`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S07，行 379-421）提取生成。原文件保留未删除，处置记录见 `.agents/features/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态
- 状态：已完成并归档（2026-12-06 整理）。判定依据：需求已确认 + 节点与命令映射存在 + 本次实际运行真实 Siril 批量用例通过。
- 目标与范围：按倍率或目标尺寸调整分辨率并保留纵横比；单张 `resample`，批量 `seqresample`。
- 实际结果：`AstroPhotoSiril_resample` 已注册；单张支持 `scale/width/height/maxdim` 四种互斥方式，批量只传 `-scale=`。
- 未完成事项：单张真实运行与预览尺寸标记；批量排除标记语义由真实宿主验收。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S07。

## 当前需求
- R1（已确认 2026-11-28 @chat1）：首版单张支持倍率或目标尺寸，批量仅倍率；批量目标尺寸另行核对。
- R2（已确认）：默认插值省略标志；`none` 插值在帮助与该版本解析线索不一致，暂不暴露。
- R3（已确认）：目标尺寸必须精确，禁止为绕过原生解析缺陷改用误差不可控的计算倍率。
- R4（已确认）：发布前检查输出尺寸、系列成员与元数据；被 Siril 跳过的帧不得静默报告为成功。

## 方案与决策
- 命令拼装：`extension/siril/nodes/resampling.py:17-36` —— `-scale=`、`-width=`、`-height=`、`-maxdim=` 互斥，插值以 `-interp=` 显式给出，`clamp` 关闭才传 `-noclamp`。
- 单张：`resampling.py:63-97` 在隔离目录 `load` → 命令 → `save result`，核对输出宽高后发布。
- 批量：`resampling.py:38-61` 经 `process_batch` 仅传倍率，逐帧核对尺寸，部分成功时只发布已核对帧。
- 取舍理由（历史记录）：批量的目标尺寸解析与帮助正文冲突，未复验前不公开该路径。

## 验收场景

### S1：倍率与目标尺寸映射及批量部分成功发布（关联 R1、R2、R4）
- 前置条件：一张 FITS 与一组可成序列的 FITS。
- 操作与输入：单张分别以倍率、宽、高、最长边四种方式运行；批量以 `scale=0.5`、`area` 插值运行并含 1 帧不可读。
- 预期结果：单张命令分别含 `-scale=`/`-width=`/`-height=`/`-maxdim=`；批量 `seqresample src 0.5 -interp=area`；发布帧尺寸为输入的一半。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_resampling.py` → `3 passed`：命令与互斥方式断言、非法模式与倍率拒绝、批量部分成功只发布已核对帧。另 `uv run pytest -q tests/backend/test_siril_mixed_batch.py`（`ASTROPHOTO_SIRIL_TEST_CLI=...siril-cli.exe`）→ `11 passed`，其中 `[resize]` 用真实 Siril 跑 4 帧（1 帧不可读），断言 `{"total": 4, "failed": 1}` 且发布 3 张非空图。
- 2026-12-07 复核：`uv run pytest -q tests/backend/test_siril_resampling.py` → **3 passed**（批量发布为替身）；`uv run pytest -q tests/backend/test_siril_mixed_batch.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`，siril 1.4.5）→ **11 passed**，`[resize]` 为真实调用。单张分支仍只有命令拼装断言。
- 未覆盖：单张分支的真实运行；`-maxdim` 在 1.4.5 的实际舍入；预览尺寸标记与界面。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-28_图像重采样/log.md`｜从归档提取该单一场景并归档。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-11-28_图像重采样/log.md`｜追加第七阶段复核命令与结果（记录真实 CLI 版本）；未改实现与结论。
- 只读引用｜`extension/siril/nodes/resampling.py`、`tests/backend/test_siril_resampling.py`、`tests/backend/test_siril_mixed_batch.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。

## 关键变化
- 2026-11-28：S07 获用户确认，单张支持倍率与目标尺寸，批量只提供倍率。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：批量路径本次真实 Siril 运行通过，单张四种方式命令映射用例通过。
- 2026-12-07：第七阶段复核，复跑 3 passed（替身批量）+ 11 passed（含 `[resize]` 真实 Siril 1.4.5），维持 completed。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

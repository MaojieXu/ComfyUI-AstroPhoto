# 背景提取拟合与减去（`subsky` / `seqsubsky`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S01，行 154-197）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态
- 状态：已完成并归档（2026-12-06 整理）。判定依据：需求已确认 + 节点与命令映射存在 + 本次实际运行真实 Siril 用例通过（含批量部分成功）。
- 目标与范围：从图像中拟合并减去天空背景梯度，单张 `subsky`、原生批量 `seqsubsky`，输出背景校正图像。
- 实际结果：`AstroPhotoSiril_background` 已注册；命令为 `subsky <degree| -rbf> -samples= -tolerance= [-smooth=] [-dither|-nodither]`。
- 未完成事项：单张真实运行与预览并排显示由真实宿主验收；背景模型产物按需求保留、不公开。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S01。

## 当前需求
- R1（已确认 2026-11-28 @chat1）：首版采用自动采样并输出校正图像，背景模型另行探查，不承诺模型文件产物。
- R2（已确认）：参数为拟合模型（多项式/RBF）、多项式阶数（1-4，仅多项式）、每行采样数（初值 20）、亮区容差（初值 1.0，MAD 倍数）、RBF 平滑（初值 0.5，仅 RBF）、抖动（Siril 默认/启用/关闭）。
- R3（已确认）：单张/批量二选一，只发布对应输出槽；`-existing` 依赖已设置的样本且只支持单张，首版不暴露。
- R4（已确认）：CFA（尤其 X-Trans）的支持与限制待核对，确认前只承诺单色与已去马赛克 RGB。

## 方案与决策
- 命令拼装：`extension/siril/nodes/background.py:12-26` —— `-rbf` 替代阶数、`-smooth=` 仅 RBF 追加、单张启用抖动才传 `-dither`、批量仅关闭抖动时传 `-nodither`。
- 输入输路由：`background.py:29-49` 单张进单张出、文件夹进文件夹出，两者冲突报错；`tests/nodes/siril_schema.json` 固定端口名。
- 边界：阶数超出 1-4 直接拒绝（`background.py:19-20` 校验）；不把 1.5 帮助里的扩展选项写成 1.4.5 能力。
- 取舍理由（历史记录）：本节点只做「拟合并减去」，背景模型与差值语义未获证实前不公开。

## 验收场景

### S1：拟合参数映射与背景校正产物（关联 R1、R2）
- 前置条件：Siril 1.4.5 已配置；一张 FITS 或一组可成序列的 FITS。
- 操作与输入：单张选多项式 1 阶、采样 20、容差 0、开启抖动；批量选 RBF、平滑 0.25、关闭抖动；再尝试阶数 5。
- 预期结果：单张命令 `subsky 1 -samples=20 -tolerance=0 -dither`；批量命令 `seqsubsky src_ -rbf -samples=20 -tolerance=1 -smooth=0.25 -nodither`；阶数 5 报错；产出背景校正图。
- 当前验证：**本次实际运行** `uv run pytest -q tests/nodes/test_background.py` → `2 passed`（命令与端口契约）；`uv run pytest -q tests/backend/test_siril_mixed_batch.py`（带 `ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `11 passed`，其中 `test_mixed_batch_keeps_successful_frames[background]` 用真实 Siril 跑 4 帧序列（1 帧不可读），断言 `report == {"total": 4, "failed": 1}`、发布 3 张非空校正图、源目录只读。
- 2026-12-07 复核：`uv run pytest -q tests/nodes/test_background.py` → **2 passed**（命令与端口契约）；`uv run pytest -q tests/backend/test_siril_mixed_batch.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`，siril 1.4.5）→ **11 passed**，`[background]` 为真实调用。
- 未覆盖：单张分支的真实运行（只验证了命令拼装）；并排预览与显示拉伸；CFA/X-Trans 输入。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_背景提取拟合与减去/log.md`｜从归档提取该单一场景并归档。
- 2026-12-07｜修改｜`.agents/features/completed/feature/2026-11-28_背景提取拟合与减去/log.md`｜追加第七阶段复核命令与结果；未改实现与结论。
- 只读引用｜`extension/siril/nodes/background.py`、`tests/nodes/test_background.py`、`tests/backend/test_siril_mixed_batch.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。

## 关键变化
- 2026-11-28：S01 获用户确认，首版只输出校正图像，不公开背景模型产物。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：批量路径本次真实 Siril 运行通过，单张路径命令拼装用例通过。
- 2026-12-07：第七阶段复核，复跑 2 passed + 11 passed（含 `[background]` 真实 Siril 1.4.5），维持 completed。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

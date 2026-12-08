# 传感器条带去除（`fixbanding` / `seqfixbanding`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S06，行 343-378）提取生成。原文件保留未删除，处置记录见 `.agents/features/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态
- 状态：已完成并归档（2026-12-06 整理）。判定依据：需求已确认 + 节点与命令映射存在 + 本次实际运行对应用例通过（含批量发布校验）。
- 目标与范围：降低有方向的传感器条带，单张 `fixbanding`、原生批量 `seqfixbanding`。
- 实际结果：命令为 `[seq]fixbanding <amount> <sigma> [-vert]`，垂直模式才追加 `-vert`。
- 未完成事项：真实 Siril 像素效果与界面滑动比较由真实宿主验收。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S06。

## 当前需求
- R1（已确认 2026-11-28 @chat1）：合并单张与原生批量，初始水平、校正强度 1、高光保护 1。
- R2（已确认）：只有垂直模式附加 `-vert`；批量前缀由适配器提供。
- R3（已确认）：核实产物与输入帧映射、结果格式、方向解释与 `sigma=0` 特殊语义。
- R4（已确认）：处理失败时不发布不完整集合（该批量失败策略在历史记录中标为待用户确认，现行实现按「部分成功只发布已核对帧」执行）。

## 方案与决策
- 命令与边界：`extension/siril/nodes/banding.py:12-21` —— `amount` 限定 `(0, 4]`、`sigma` 限定 `[0, 5]`、方向仅 `horizontal|vertical`；批量命令首词换为 `seqfixbanding src`。
- 单张：`banding.py:20-22` 复用 `stretch_common.stretch_image`，`load` → 命令 → `save result`，产物做有限值检查。
- 批量：`banding.py:24-42` 经 `process_batch` 逐帧校验几何一致，`propagate_cfa_identity=True` 保留 CFA 帧身份。
- 取舍理由（历史记录）：批量失败不发布不完整集合，改为按帧核对后只发布成功帧。

## 验收场景

### S1：方向与强度映射及批量只发布已核对帧（关联 R1、R2）
- 前置条件：2 帧 FITS 目录（第 2 帧构造为不可读或异常）。
- 操作与输入：`amount=1/sigma=1/水平`、`amount=4/sigma=0/垂直`；以及 6 组越界参数。
- 预期结果：命令 `fixbanding 1 1` 与 `seqfixbanding src 4 0 -vert`；越界参数报错；批量只发布通过几何校验的帧。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_banding.py` → `2 passed`：`test_banding_command_and_bounds` 断言两条命令与 6 组拒绝；`test_batch_fails_bad_frame_and_publishes_verified_frame` 用替身 CLI 产出 `unband_*` 文件，断言失败帧不发布、成功帧进当前结果作用域。
- 2026-12-07 复核：`uv run pytest -q tests/backend/test_siril_banding.py`（设 `ASTROPHOTO_SIRIL_TEST_CLI`）→ **2 passed**（退出码 0）。证据类别：命令拼装为纯函数断言，批量发布为替身 CLI；真实 Siril 的条带抑制效果仍未验收。
- 未覆盖：真实 Siril 的条带抑制效果与 `sigma=0` 语义；单张真实运行；界面预览。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-28_传感器条带去除/log.md`｜从归档提取该单一场景并归档。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-11-28_传感器条带去除/log.md`｜追加第七阶段复核命令、结果与证据类别；未改实现与结论。
- 只读引用｜`extension/siril/nodes/banding.py`、`tests/backend/test_siril_banding.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。

## 关键变化
- 2026-11-28：S06 获用户确认，单张与批量合并，初始水平、强度 1、高光保护 1。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 2 passed，覆盖命令映射、越界拒绝与批量部分成功发布。
- 2026-12-07：第七阶段复核，复跑 2 passed，维持 completed；真实 Siril 像素效果、`sigma=0` 语义与界面滑动比较仍属未覆盖项。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

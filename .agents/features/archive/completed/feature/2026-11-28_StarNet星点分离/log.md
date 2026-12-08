# StarNet 星点分离（`starnet` / `seqstarnet`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S08，行 422-459）提取生成。原文件保留未删除，处置记录见 `.agents/features/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态
- 状态：已完成并归档（2026-12-06 整理）。判定依据：需求已确认 + 节点与命令映射存在 + 本次实际运行对应用例通过（单张与批量成对产物）。
- 目标与范围：调用外部 StarNet 输出无星图与可选星点图，单张与原生批量各一套输出。
- 实际结果：命令为 `[seq]starnet [-stretch] [-upscale] [-stride=] [-nostarmask]`，无星图必需、星点图可选。
- 未完成事项：本机未配置 StarNet，真实分离效果与依赖缺失文案由配置方验收。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S08。

## 当前需求
- R1（已确认 2026-11-28 @chat1）：要求配置 StarNet，单张与批量均使用原生命令，正式运行后查看无星图与可选星点图。
- R2（已确认）：星点图是图像产品，不得标成 ComfyUI 的 `MASK` 张量端口。
- R3（已确认）：线性输入传 `-stretch`；首版省略 `-stride`，不让普通用户设置分块。
- R4（已确认）：依赖缺失时说明配置位置；整套产物核对后才发布，禁止移用素材目录同名旧文件。

## 方案与决策
- 命令拼装：`extension/siril/nodes/star_separation.py:29-49` —— 批量首词换 `seqstarnet source_`，`stride` 仅在与默认 256 不同时显式写出，关闭星点图传 `-nostarmask`。
- 单张：`star_separation.py:64-92` 要求同时出现无星图与（可选）星点图，缺一即 `StorageError`。
- 批量：`star_separation.py:93-128` 只发布成对完整且几何一致的帧，失败帧不进结果目录。
- 取舍理由（历史记录）：预览默认显示无星图，可切已存在的星点图；调参不自动重跑。

## 验收场景

### S1：单张与批量只发布成对完整产物（关联 R1、R3、R4）
- 前置条件：已配置可用的 StarNet CLI（本机未配置）；单张 FITS 或 FITS 目录。
- 操作与输入：单张以 `stretch=True/upscale=True/starmask=False/stride=128` 运行；批量同参数运行，并制造缺一对产物的情形。
- 预期结果：命令 `seqstarnet source_ -stretch -upscale -stride=128 -nostarmask`；缺一项产物时报错并保留上次正式结果。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_star_separation.py` → `3 passed`：命令与非法 stride 拒绝、单张要求完整配对且失败保留旧结果、批量只发布完整配对。
- 2026-12-07 复核：`uv run pytest -q tests/backend/test_siril_star_separation.py`（设 `ASTROPHOTO_SIRIL_TEST_CLI`）→ **3 passed**（退出码 0）。证据类别：全部为替身 `run_script`，未调用真实 StarNet；本机仍未配置 StarNet，真实分离效果与依赖缺失文案仍属未覆盖项。
- 未覆盖：真实 StarNet 分离效果；依赖缺失时的配置位置提示文案；界面无星图/星点图切换；用户对 S08 参数面的逐项确认。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-28_StarNet星点分离/log.md`｜从归档提取该单一场景并归档。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-11-28_StarNet星点分离/log.md`｜追加第七阶段复核命令、结果与证据类别；未改实现与结论。
- 只读引用｜`extension/siril/nodes/star_separation.py`、`tests/backend/test_siril_star_separation.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。

## 关键变化
- 2026-11-28：S08 获用户确认，单张与批量均使用原生命令，星点图可选。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 3 passed，覆盖命令映射、成对产物校验与失败保留。
- 2026-12-07：第七阶段复核，复跑 3 passed，维持 completed；明确该场景的证据为替身 CLI，真实 StarNet 分离效果仍待配置后验收。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

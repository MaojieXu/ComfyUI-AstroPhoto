# 颜色饱和度调整（`satu`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S03，行 233-267）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态
- 状态：已完成并归档（2026-12-06 整理）。判定依据：需求已确认 + 节点与命令映射存在 + 本次实际运行真实 Siril 1.4.5 用例通过。
- 目标与范围：单张已拉伸 RGB 图像的饱和度调整，含背景保护系数与六段色相加「全部」。
- 实际结果：`AstroPhotoSiril_satu` 已注册；实际命令为 `satu <amount> <background> <hueIndex>`；0 调整量仍返回正常结果路径。
- 未完成事项：真实宿主界面的色相下拉与预览切换由用户自行预览。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S03。

## 当前需求
- R1（已确认 2026-11-28 @chat1）：用 `satu` 调整单张已拉伸 RGB 的饱和度，默认保护背景、支持六段色相与全部色相。
- R2（已确认）：调整量初始为 0；背景保护系数初始为 1；单色与未去马赛克 CFA 不参与。
- R3（已确认）：调整量为 0 时仍返回该节点的正常输出回执，是否省略 CLI 需先验证保存、位深与元数据语义。
- R4（已确认）：预览前后用同一直接显示策略，避免二次拉伸掩盖颜色变化。

## 方案与决策
- 命令映射：`extension/siril/nodes/saturation.py:38-45` 固定三段位置参数（`amount:.17g`、`background:.17g`、色相索引），`HUES` 顺序即 Siril 的 `hueRed…hueAll`。
- 数值域：`amount` 取浮点全区间、`background` 非负（`saturation.py:92-96`），不在节点内自造业务上下限。
- 单张执行：`saturation.py:53-75` 在隔离目录 `load` → `satu` → `save result`，校验产物后按节点作用域发布，源文件不变。
- 取舍理由（历史记录）：色相用宿主下拉而非整数索引，避免用户手输 Siril 内部编号。

## 验收场景

### S1：单张 `satu` 参数映射与 0 值回执（关联 R1、R2、R3）
- 前置条件：Siril 1.4.5 已配置；连入一张已拉伸 RGB FITS。
- 操作与输入：分别设置 `amount=0/background=1/hue=全部`，以及非零调整量与不同色相段运行。
- 预期结果：命令分别为 `satu 0 1 6`（全部）与对应色相索引；输出为 RGB FITS；0 值仍返回正常结果路径且源文件不变。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril.py -k satu`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `2 passed`（`test_satu_real_adjustment_and_preview[False]`、`[True]`）。断言覆盖：真实 CLI 产出结果、源文件字节不变、`amount=0.0` 的中性预览读取的前后图一致。
- 2026-12-07 复核：`uv run pytest -q tests/backend/test_siril.py -k satu`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`，siril 1.4.5）→ **2 passed**（106 deselected，退出码 0）；真实 CLI 仍然执行，非跳过。
- 未覆盖：真实宿主的色相下拉显示名与预览切换；批量路径（`satu` 无原生序列命令）。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_颜色饱和度调整/log.md`｜从归档提取该单一场景并归档。
- 2026-12-07｜修改｜`.agents/features/completed/feature/2026-11-28_颜色饱和度调整/log.md`｜追加第七阶段复核命令与结果；未改实现与结论。
- 只读引用｜`extension/siril/nodes/saturation.py`、`tests/backend/test_siril.py:112-133`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。

## 关键变化
- 2026-11-28：S03 规格获用户确认（饱和度、背景保护、六段色相加全部）。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行真实 Siril 用例 2 passed，覆盖命令拼装、产物发布与 0 值回执。
- 2026-12-07：第七阶段复核，复跑真实 CLI 2 passed，维持 completed；界面与色相下拉显示仍未验收。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

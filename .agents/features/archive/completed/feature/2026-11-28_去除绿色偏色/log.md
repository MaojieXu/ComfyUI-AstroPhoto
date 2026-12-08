# 去除绿色偏色（`rmgreen`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S02，行 198-232）提取生成。原文件保留未删除，处置记录见 `.agents/features/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态
- 状态：已完成并归档（2026-12-06 整理）。判定依据：需求已确认 + 节点与命令映射存在 + 本次实际运行对应用例通过。
- 目标与范围：对已拉伸 RGB 图像用 `rmgreen` 减弱绿色色偏；单张、无原生批量命令。
- 实际结果：节点命令为 `rmgreen [-nopreserve] <methodIndex> [amount]`，四种保护方式与强度门限均已实现。
- 未完成事项：真实 Siril 下的像素结果与界面预览由真实宿主验收。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S02。

## 当前需求
- R1（已确认 2026-11-28 @chat1）：单张已拉伸 RGB，四种保护方式（平均中性/最大中性/最大蒙版/加性蒙版），默认保持明度并直接显示处理前后。
- R2（已确认）：方法映射为 `0-3`，仅 `2/3` 追加 `amount`；保持明度关闭才传 `-nopreserve`。
- R3（已确认）：拒绝单色与未去马赛克的 CFA；无法从元数据推断是否已拉伸时在提示文案说明前置操作。
- R4（已确认）：预览不再次独立拉伸两图，避免掩盖颜色变化。

## 方案与决策
- 命令映射：`extension/siril/nodes/green_reduction.py:green_reduction_command` —— 四种方式对应 `rmgreen 0`、`rmgreen [-nopreserve] 1`、`rmgreen 2 <amount>`、`rmgreen [-nopreserve] 3 <amount>`。
- 强度门限：仅蒙版方式接受 `amount`，中性方式忽略该值（1.1 仍返回 `rmgreen 0`），与 1.4.5 参数语义一致。
- 诊断白名单：`SCNR_DIAGNOSTICS` 只允许 Siril 该命令的既有告警，其他 `error:` 行向上抛错，避免把真实失败当成功。
- 1.5 帮助中的新选项不加入本设计（历史记录明确）。

## 验收场景

### S1：四种保护方式与强度映射（关联 R1、R2、R3）
- 前置条件：一张已拉伸 RGB FITS；参数取平均中性/最大中性/最大蒙版/加性蒙版。
- 操作与输入：分别以四种方式运行，并在蒙版方式下把强度设为 1.1 与在非蒙版方式下设为 1.1。
- 预期结果：四条命令分别为 `rmgreen 0`、`rmgreen -nopreserve 1`、`rmgreen 2 1`、`rmgreen -nopreserve 3 0.5`；蒙版强度超过 1 报错，中性方式忽略强度不报错。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_green_reduction.py` → `6 passed`：4 条参数化命令映射 + 强度越界行为 + 「只接受预期告警，其他 error 行报错」。
- 2026-12-07 复核：`uv run pytest -q tests/backend/test_siril_green_reduction.py`（设 `ASTROPHOTO_SIRIL_TEST_CLI`）→ **6 passed**（退出码 0）。证据类别：命令映射与强度越界为纯函数断言，诊断白名单用替身 `run_cli`；本文件不调用真实 Siril，真实像素结果仍未验收。
- 未覆盖：真实 Siril 的像素结果与单色/CFA 拒绝的真实报错文案；界面预览与滑动比较。（2026-12-07 复核：本文件全部为替身/纯函数断言，真实像素结果仍未取得。）

## 影响文件
- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-28_去除绿色偏色/log.md`｜从归档提取该单一场景并归档。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-11-28_去除绿色偏色/log.md`｜追加第七阶段复核命令、结果与证据类别；未改实现与结论。
- 只读引用｜`extension/siril/nodes/green_reduction.py`、`tests/backend/test_siril_green_reduction.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。

## 关键变化
- 2026-11-28：S02 获用户确认，四种保护方式 + 默认保持明度。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 6 passed，覆盖参数映射、强度门限与诊断白名单。
- 2026-12-07：第七阶段复核，复跑 6 passed，维持 completed；明确该文件不调用真实 Siril，真实像素效果与界面预览仍属未覆盖项。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

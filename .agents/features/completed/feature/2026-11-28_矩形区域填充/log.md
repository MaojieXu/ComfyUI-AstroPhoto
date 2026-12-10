# 矩形区域填充（`fill`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S26，行 997-1030）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行真实 Siril 行序/边界用例通过。
- 目标与范围：给一张图像的矩形区域或整图赋同一像素值，可用于屏蔽后续操作区域。
- 实际结果：`AstroPhotoSiril_fill` 已注册，参数为范围模式（矩形/整图）、填充值、矩形四点（x/y/宽/高）。
- 未完成事项：界面拖拽选区与坐标显示；CFA 填充语义；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 待决定事项：历史评审结论为暂缓，解除依据缺失；用户 2026-12-07 保留节点内容，不代表暂缓解除或参数确认。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S26。

## 当前需求
- R1（历史评审结论「暂缓」，用户确认：无）：支持矩形与整图两种范围，复用现有拖拽选区交互。
- R2（候选）：矩形模式显式传 `fill value x y width height`，整图传 `fill value`。
- R3（候选）：坐标的 CLI 行序与原图坐标的转换必须为此节点验证，不直接复用裁剪行为。
- R4（候选）：填充值受输入位深 ADU 范围限制；异常或取消不替换上次正式结果。

## 方案与决策
- 命令：`extension/siril/nodes/region_fill.py:12-24` —— 整图返回 `fill <value>`；矩形先校验四点均在图像内，再返回 `fill <value> <x> <y> <w> <h>`。
- 位深：填充值上限按 `bitpix` 取 255 或 65535（`region_fill.py:14`），不做跨位深换算。
- 执行：`fill_image`（`:25-40`）隔离目录执行后校验产物尺寸与图层。
- 取舍理由（历史记录）：整图模式禁用选区编辑并保留已有参数，避免两套输入互相污染。

## 验收场景

### S1：矩形与整图填充及边界校验（关联 R1、R2、R3、R4）
- 前置条件：真实 Siril 1.4.5；一张已知宽高的 16 位 FITS。
- 操作与输入：整图 `value=0`；矩形 `value=1234, x=4, y=6, w=8, h=10`；再测越界矩形与超出 ADU 的值。
- 预期结果：命令分别为 `fill 0` 与 `fill 1234 4 6 8 10`；越界矩形与非法值报错；结果中该区域像素等于填充值、其他区域不变、源图不变。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_region_fill.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `2 passed`：`test_fill_modes_ignore_inactive_region_and_enforce_bitdepth` 断言未启用参数被忽略与位深限制；`test_real_siril_fill_respects_row_order_and_keeps_source` 用真实 Siril 断言行序正确、源图保持。
- 2026-12-07 更正：真实 CLI 由用例内硬编码 `C:/Program Files/Siril/bin/siril-cli.exe` 启用（不存在时 skip），不读 `ASTROPHOTO_SIRIL_TEST_CLI`；`test_real_siril_fill_respects_row_order_and_keeps_source` 对 TOP-DOWN/BOTTOM-UP/无 `ROWORDER` 三种输入各调一次 `region_fill.fill_image`（命令为 `fill 65535 1 0 2 1`），断言行序换算后目标区域像素与源文件字节不变。`test_fill_modes_ignore_inactive_region_and_enforce_bitdepth` 只比对命令与拒绝，不调 Siril。本轮复跑 `tests/backend/test_siril_region_fill.py` → `2 passed`。
- 未覆盖：界面拖拽选区与坐标显示；CFA 输入；8 位输入的填充范围。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_矩形区域填充/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/region_fill.py`、`tests/backend/test_siril_region_fill.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_矩形区域填充/` → `.agents/features/paused/feature/2026-11-28_矩形区域填充/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S26 评审结论「暂缓」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 2 passed，含真实 Siril 行序与源图保护。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_region_fill.py`，证据类别 real 成立（硬编码路径启用）。历史评审结论为暂缓（`GOAL.md` S26，行 999），解除依据缺失；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表暂缓解除或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_矩形区域填充` → `completed/feature/2026-11-28_矩形区域填充`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/region_fill.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实填充效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

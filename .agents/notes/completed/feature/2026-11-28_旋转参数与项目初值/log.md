# 旋转参数与项目初值

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：**活动 Feature（2026-11-28 需求登记，2026-12-06 重建）**。参数映射与默认值已实现，真实 Siril 与真实宿主未验证。
- 目标：旋转单张图像，角度、扩展画布、插值与范围限制可用；角度 90° 是 AstroPhoto 项目初值，不是 Siril 默认；插值默认省略由 Siril 决定。
- 范围：`extension/siril/nodes/rotate.py` 的 Schema、默认值与 `rotate` 参数拼接。
- 当前进度：默认值与参数拼接已实现，含 `-nocrop`、`-interp`、`-noclamp` 的条件规则。
- 剩余工作：真实 Siril 像素结果、真实宿主控件行为、`scripts/check_node.py` 核查。
- 待决定事项：无。

## 当前需求
- R1（已确认 2026-11-28 @chat1，PRD R36）：单张文件输入输出，角度、画布扩展、插值及范围限制，复用结果缓存与预览，不自建批量。
- R2（已确认）：角度初始值 90° 属项目设置；插值默认省略，由 Siril 决定。
- R3（已确认）：两处重置共用节点默认值，工作流重载后保留已保存参数（另一场景，见预览倍率与快速预览的对应节）。

## 方案与决策
- 默认值常量：`DEFAULT_ANGLE = 90.0`、`DEFAULT_EXPAND = False`、`DEFAULT_INTERPOLATION = "default"`、`DEFAULT_CLAMP = True`（`rotate.py:10-14`）。
- 参数拼接：仅 `expand` 为真时加 `-nocrop`；`interpolation` 非 `default` 时才加 `-interp=`；`clamp` 为假且插值为 `default`/`cubic`/`lanczos4` 时加 `-noclamp`（`rotate.py:18-27`）。
- 角度用 `format(angle, ".17g")` 保留完整精度，避免界面步长造成截断。
- 来源为 2026-11-28 历史记录与本轮静态核对，不含新决定。

## 验收场景

### S1：默认值与参数拼接（关联 R1、R2）
- 前置条件：节点已注册，且有可读单帧 FITS。
- 操作与输入：读节点 Schema 默认值；分别保持默认、开扩展画布、改插值、关范围限制后执行。
- 预期结果：界面默认 90°、扩展画布关、插值「默认」、范围限制开；命令仅在对应条件下带 `-nocrop`/`-interp=`/`-noclamp`；源文件不变。
- 当前验证：**未执行**（本轮禁止真实 Siril 与宿主，未运行 pytest）。静态依据：`rotate.py:10-14`（默认常量）、`:18-27`（条件拼接）、`:48-58`（Schema 默认与 tooltip 说明「90° 是 AstroPhoto 初值，不是 Siril 命令默认」）；`tests/backend/test_siril.py:628` 的参数化用例覆盖参数映射与源文件不变。
- 未覆盖：真实 Siril 各插值方法的像素差异、`-noclamp` 对默认插值的实际语义、真实宿主中的选项文案与禁用态。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-28_旋转参数与项目初值/log.md`｜按六章节重建该场景；无代码、docs、测试变更。
- 未改动：`extension/siril/nodes/rotate.py`、`extension/siril/registry.py`、`tests/backend/test_siril.py`、历史归档目录。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：用户确认旋转节点需求与「90° 是项目初值、插值默认省略」两条取舍（PRD R36）。
- 2026-12-06：从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（PRD R36、`TEST.md:281`）提取本单一场景重建；判定活动：真实 Siril 与真实宿主未验证。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_旋转参数与项目初值` → `completed/feature/2026-11-28_旋转参数与项目初值`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/rotate.py`。
- 已完成与证据：本文件记录 `-nocrop`、`-interp`、`-noclamp` 条件规则与默认值。
- 未完成与遗留：真实 Siril 与真实宿主未验证
- 未执行验证：用例未运行
- 承接：后续承接待定

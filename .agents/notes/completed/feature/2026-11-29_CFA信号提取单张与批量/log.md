# CFA信号提取单张与批量

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，实现与节点契约成立、真实 CFA 样本未验证（2026-12-06 建档）。
- 目标：绿色、Hα、HαOIII 三个 CFA 信号提取节点分别支持单张与两种批量模式，按所选模式产出对应通道结果；缺 Bayer 元数据时明确失败且不发布。
- 当前进度：静态核对 `extension/siril/cfa_extraction.py:17` 的 `extract_channels(..., batch, kind, option)` 为三节点共用入口；`extension/siril/nodes/extract_green.py`、`extract_ha.py`、`extract_haoiii.py` 分别注册同名单张与批量节点。
- 剩余工作：用真实 Bayer FITS 跑三节点单张与两帧批量，核对产物命名、通道数与缺元数据失败提示。
- 待决定事项：无。

## 当前需求

- R1：绿色/Hα/HαOIII 提取各提供单张与批量模式，绿色可用 Bayer 模式，Hα 与 HαOIII 使用对应双通道模式（来源历史 PRD 的 CFA 提取需求，无单独用户确认记录）。
- R2：输入缺 Bayer 元数据、尺寸非图案倍数或模式不适用时明确失败，不发布半成品结果。

## 方案与决策

- 三个节点共用同一个提取实现，差异只在 `kind` 与 `option`，避免三份命令拼装与日志解析。
- 单张与批量用同一节点定义内的模式字段切换，批量按文件夹逐帧处理，不要求用户建两份工作流。
- HαOIII 需要完整配对的两帧输入；配对不完整时不发布。
- 来源：历史归档 Feature「节点双语与本地化跟进」的 R5 与相关验收行，属历史记录，不是现行用户决定。

## 验收场景

### S1：三节点单张提取出对应产物

- 前置条件：有一张未去马赛克的 Bayer FITS。
- 操作与输入：分别在绿色、Hα、HαOIII 节点选单张模式并执行。
- 预期结果：各自产出对应通道的 FITS；结果带通道语义，单色输出不误标为彩色。
- 当前验证：部分执行。2026-12-06 运行 `uv run pytest tests/nodes/test_cfa_extraction.py`（与 crop、preview refs、background、rgbcomp 合并）得 12 passed / 1 skipped；真实 Siril 用例跳过。
- 未覆盖项：真实 Bayer 样本下的通道正确性与产物命名。
- 变体场景：前置 一个含多帧 Bayer FITS 的文件夹，其中含至少一帧缺 Bayer 元数据；操作 选批量模式执行；预期 可处理帧产出结果并按数量回执；缺元数据帧明确失败且不发布，不静默跳过整批。当前验证：未执行（真实 CLI 批量用例跳过）；静态依据 `extension/siril/cfa_extraction.py:17-45` 的逐帧预处理与失败路径。
- 变体未覆盖项：混合好坏帧的实际回执文案与发布边界。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-29_CFA信号提取单张与批量/log.md`｜从归档 Feature「节点双语与本地化跟进」拆出本单一场景并建档。
- 相关实现与测试：`extension/siril/cfa_extraction.py`、`extension/siril/nodes/extract_green.py`、`extract_ha.py`、`extract_haoiii.py`；`tests/nodes/test_cfa_extraction.py`。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从历史归档 Feature 中拆出 CFA 提取场景独立建档；单张/批量共用实现与节点契约已在，真实 CFA 样本验收未做。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-29_CFA信号提取单张与批量` → `completed/feature/2026-11-29_CFA信号提取单张与批量`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：三节点共用 `extension/siril/cfa_extraction.py` 的 `extract_channels` 入口。
- 已完成与证据：本文件记录三个 `extract_*.py` 节点与共享入口的静态核对。
- 未完成与遗留：真实 CFA 样本未验证
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

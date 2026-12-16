# 线性匹配（`linear_match`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S18，行 743-774）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行真实 Siril 双图匹配用例通过。
- 目标与范围：按参考图计算线性变换并应用到待匹配图，使不同通道或批次的亮度尺度一致；不负责几何配准。
- 实际结果：`AstroPhotoSiril_linear_match` 已注册，两个必需图像输入（待匹配、亮度参考）与参考上下限参数；命令为 `linear_match <reference> <low> <high>`。
- 未完成事项：界面双输入预览与参考图切换；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S18。

## 当前需求
- R1（历史评审结论「保留」，用户确认：无）：作为两个单图输入的独立节点，参考像素范围默认 0-1，核实后确定。
- R2（候选）：两输入均必需；输入应预先配准、尺寸与图层组合符合 Siril 要求。
- R3（候选）：核实 1.4.5 的归一化单位、尺寸/通道条件及文件引用语义，不凭帮助推定初值合法。
- R4（候选）：输入不足或拟合失败时提示并保留上次正式结果。

## 方案与决策
- 命令：`extension/siril/nodes/linear_matching.py:17-25` 以引用路径 + 两个阈值拼装，路径含空格时加引号。
- 校验：`linear_matching.py:26-36` 用 `y_0 = a + b*x_0` 正则校验每个通道都取得有限系数，缺通道或 NaN 即报错。
- 单张：`linear_matching.py:37-53` 隔离目录内以受控别名提供参考图，`load` → 命令 → `save result`。
- 取舍理由（历史记录）：阈值变更防抖并取消旧候选；参考图不作为处理前图逐像素比较。

## 验收场景

### S1：参考图引用与通道系数校验（关联 R1、R3、R4）
- 前置条件：真实 Siril 1.4.5；一张三层待匹配图与一张同名含空格的参考图。
- 操作与输入：以 `low=0/high=1` 运行；再以 `low=1/high=1`（拟合样本不足）运行；另测越界阈值与缺失通道的日志。
- 预期结果：命令 `linear_match "…/reference image.fit" 0 1`；结果与参考图数值一致；样本不足或系数缺失时报错且不发布。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_linear_match.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `3 passed`：命令与阈值拒绝、每通道有限系数校验、真实 Siril 匹配结果与参考图 `allclose` 且静默失败被识别。
- 2026-12-07 更正：真实 CLI 由用例内硬编码 `C:/Program Files/Siril/bin/siril-cli.exe` 启用（不存在时 skip），不读 `ASTROPHOTO_SIRIL_TEST_CLI`。`test_real_siril_reference_match_and_silent_failure` 除与参考图 `allclose` 外，还用 `low=1/high=1` 触发参数不足并把静默失败转为 `StorageError`；另 2 项只比对命令、阈值拒绝与日志正则，不调用 Siril。本轮复跑 `tests/backend/test_siril_linear_match.py` → `3 passed`。
- 未覆盖：界面双输入预览与参考图切换；多通道支持的真实边界。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_线性匹配/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/linear_matching.py`、`tests/backend/test_siril_linear_match.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_线性匹配/` → `.agents/features/paused/feature/2026-11-28_线性匹配/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S18 评审结论「保留」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 3 passed，含真实 Siril 匹配与静默失败识别。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_linear_match.py`，证据类别 real 成立（真实 1 项，硬编码路径启用，不依赖环境变量）。历史评审结论为「保留」（`GOAL.md` S18，行 745），无用户逐项追认；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表需求追认或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_线性匹配` → `completed/feature/2026-11-28_线性匹配`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/linear_matching.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实匹配效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

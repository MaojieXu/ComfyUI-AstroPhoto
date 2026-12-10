# 星点 PSF 测量

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S46，行 1707-1740）提取生成；原文件保留未删除。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：需求未见用户追认（GOAL 对 S09 之后逐条为「待确认取舍」），且当前验证中「真实 Siril 实际执行」与用例证据不符（证据类别：real）；等待用户确认与真实验收后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：本轮实跑用例通过，且实现、注册表与节点清单三者一致。
- **第七阶段更正（2026-12-07）**：证据类别为真实 CLI（1 项真实 + 1 项纯日志解析单测）。第六阶段状态行把「真实 Siril 结论不成立」一并写入，对本场景不成立：真实 CLI 证据成立，但源评审结论为暂缓（`GOAL-节点草图与规范.md` S46，行 1709），未见解除暂缓的用户决定；2026-12-07 用户决定「其他现存或待定节点相关内容先保留」只表示节点内容先保留，不等同暂缓解除或参数确认。状态保持活动、候选、待决定，不改为 completed。
- **目标**：对选定星点测量点扩散函数：单张用 `boxselect` + `psf`，输出 FWHM、单位、峰值与信噪比。
- **实际结果**：选区与通道校验、日志解析带实际单位、行序处理与平坦区域拒绝均已实现；序列 `seqpsf` 未公开。
- **未完成事项**：序列 `seqpsf` 逐帧结果仍在 `2026-12-06_Siril候选能力` 的待决定项内。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node`（`GOAL.md` S46，行 1707-1740）。

## 当前需求

- R1（历史方案 2026-11-28，来源为 `GOAL.md` S46，行 1707-1740 的评审结论与参数表；未见针对本节点的用户逐条追认，本轮按现行实现记录）：单张 `IMAGE_PATH` 输入，矩形选区圈住一颗星，输出结构化测量值。
- R2（历史方案，同上）：解析必须报告实际单位（像素或角秒），缺字段或峰值退化为零时报错而不返回伪数据。

## 方案与决策

- `parse_psf` 从日志提取 FWHMx/FWHMy/单位/峰值/信噪比，缺项或峰值为零报错（`extension/siril/nodes/star_psf_measurement.py:16-32`）。
- `validate_region` 依据图像尺寸与通道校验选区，`measure` 在 TOP-DOWN 行序时先镜像工作副本（同文件 `:33-60`）。
- 以上来源为 2026-11-28 历史记录与 2026-12-06 本轮静态核对，本轮未产生新决定。

## 验收场景

### S1：测量解析与行序处理（关联 R1、R2）
- 前置条件：节点已注册 `AstroPhotoSiril_star_psf`，有含孤立星点的单帧 FITS。
- 操作与输入：在星点上框选并运行测量；再以缺失字段、峰值退化为零与越界选区运行。
- 预期结果：返回实际单位与五项数值；缺字段、峰值为零与越界选区分别报错；TOP-DOWN 行序图像结果与预览一致。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_siril_star_psf.py` → **2 passed**（本机 `C:/Program Files/Siril/bin/siril-cli.exe`；`ASTROPHOTO_SIRIL_TEST_CLI` 指向该文件，需真实 Siril 的用例因此实际执行而非跳过）。
- 2026-12-07 证据补充：上句成立于其中的真实部分，但需分层。`tests/backend/test_siril_star_psf.py` 2 项用例里`test_real_siril_row_order_and_flat_region` 调用真实 Siril，对 TOP-DOWN 与 BOTTOM-UP 两种 ROWORDER 断言 FWHM≈5.27 px、单位 `px`、源文件字节不变，并断言平坦区域报错；`test_parse_reports_actual_unit_and_rejects_missing_or_flat_fit` 为纯日志解析单测。真实用例的跳过条件是硬编码 `C:/Program Files/Siril/bin/siril-cli.exe` 是否存在，不读 `ASTROPHOTO_SIRIL_TEST_CLI`。第七阶段复跑（不设环境变量）：**2 passed**。真实 Siril 效果覆盖 128×128 合成星点的像素单位测量；真实素材、相邻星点污染与宿主选区绘制未验证。
- 未覆盖：真实素材中相邻星点污染拟合的情况；真实宿主的选区绘制。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-28_星点PSF测量/log.md｜按六章节归档该单一场景。
- 2026-12-06｜只读引用，未修改｜`extension/siril/nodes/star_psf_measurement.py`、`extension/siril/registry.py`、`docs/domains/node-list.md`、历史源目录｜实现与文档证据。
- 未改动：代码、测试、`docs/`、`AGENTS.md`、`locales/`、`frontend/`、`mcp/`；未删除或移动任何旧文件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_星点PSF测量/` → `.agents/features/paused/feature/2026-11-28_星点PSF测量/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`GOAL.md` S46，行 1707-1740 记录该能力的评审结论与参数面。
- 2026-12-06：从历史 Feature 提取为独立归档日志；判定完成，因为本轮 `tests/backend/test_siril_star_psf.py` 实跑 2 passed（docs/domains/node-list.md:137 登记 `AstroPhotoSiril_star_psf`），实现与文档一致。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求无用户追认，且真实 Siril 结论不成立（证据类别：真实），按补验规则由 completed 移回活动目录，状态改为候选、待决定；原文保留，证据见 report-06-siril.md §3.5。
- 2026-12-07（第七阶段）：证据类别为真实 CLI 为主（1 真实 + 1 纯解析），确认原表述在真实部分成立并补充分层与行序断言；补充记录源评审结论为暂缓且无解除依据，2026-12-07 保留节点内容的决定不构成解除暂缓。状态保持活动、候选、待决定，不改为 completed；逐条判定见 [report-07-siril-d.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md) SC-L10-106。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_星点PSF测量` → `completed/feature/2026-11-28_星点PSF测量`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/star_psf_measurement.py`，需求未获用户追认。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实测量输出验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

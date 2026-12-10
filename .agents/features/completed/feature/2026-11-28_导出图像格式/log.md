# 导出图像格式

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S51，行 1903-1939）提取生成；原文件保留未删除。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：需求未见用户追认（GOAL 对 S09 之后逐条为「待确认取舍」），且当前验证中「真实 Siril 实际执行」与用例证据不符（证据类别：stub）；等待用户确认与真实验收后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：本轮实跑用例通过，且实现、注册表与节点清单三者一致。
- **第七阶段更正（2026-12-07）**：证据类别为替身 CLI（无真实 Siril 调用）。需求仍未获用户追认（`GOAL-节点草图与规范.md` S51 的「待确认取舍」，行 1924）。状态保持活动、候选、待决定，不改为 completed。
- **目标**：把单张 FITS 导出为分享所需的格式：首版为 PNG 与 16 位 TIFF，写入宿主输出目录。
- **实际结果**：`savepng`/`savetif` 等命令映射、位深与元数据保留、并发命名、提交前后失败处理、禁止覆盖同名目标均已实现。
- **未完成事项**：永久保存位置选择与烘焙显示拉伸仍在产品交互待确认项内。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node`（`GOAL.md` S51，行 1903-1939）。

## 当前需求

- R1（历史方案 2026-11-28，来源为 `GOAL.md` S51，行 1903-1939 的评审结论与参数表；未见针对本节点的用户逐条追认，本轮按现行实现记录）：单张 `IMAGE_PATH` 输入，输出真实可解码的 PNG 或 16 位 TIFF，并返回导出路径。
- R2（历史方案，同上）：FITS 仍由处理节点输出；导出不走 CLI 文本接收任意路径，文件名与目录由节点分配。

## 方案与决策

- `export_command` 按格式只拼接相关选项，未启用项不写（`extension/siril/nodes/image_export.py:42-66`）。
- `export_image` 用签名比对、并发命名与提交后同步错误处理确保不覆盖已有文件，取消时保留旧文件（同文件 `:67-155`）。
- 以上来源为 2026-11-28 历史记录与 2026-12-06 本轮静态核对，本轮未产生新决定。

## 验收场景

### S1：格式与位深导出及同名冲突处理（关联 R1、R2）
- 前置条件：节点已注册 `AstroPhotoSiril_export`，有可读单帧 FITS。
- 操作与输入：分别导出 PNG 与 16 位 TIFF；再在目标目录已存在同名文件与提交前取消的情况下重复导出。
- 预期结果：输出文件可解码且保留整数像素值与扩展、元数据；同名目标不被覆盖；提交前取消保留旧文件。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_siril_image_export.py` → **6 passed**（本机 `C:/Program Files/Siril/bin/siril-cli.exe`；`ASTROPHOTO_SIRIL_TEST_CLI` 指向该文件，需真实 Siril 的用例因此实际执行而非跳过）。
- 2026-12-07 更正：上句「需真实 Siril 的用例因此实际执行而非跳过」不成立。`tests/backend/test_siril_image_export.py` 的 6 项用例全部 monkeypatch 掉 `run_script` 或 `script_target`，没有一项调用真实 Siril；替身 CLI 覆盖发布/失败契约，真实 Siril 效果未验证。第七阶段复跑：设 `ASTROPHOTO_SIRIL_TEST_CLI` 时 **6 passed**，不设该变量时同为 **6 passed**，说明该文件的 6 项用例全部不触达真实 CLI。
- 未覆盖：真实宿主输出目录的选择界面；JPEG/JXL 等后续格式。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-28_导出图像格式/log.md｜按六章节归档该单一场景。
- 2026-12-06｜只读引用，未修改｜`extension/siril/nodes/image_export.py`、`extension/siril/registry.py`、`docs/domains/node-list.md`、历史源目录｜实现与文档证据。
- 未改动：代码、测试、`docs/`、`AGENTS.md`、`locales/`、`frontend/`、`mcp/`；未删除或移动任何旧文件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_导出图像格式/` → `.agents/features/paused/feature/2026-11-28_导出图像格式/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`GOAL.md` S51，行 1903-1939 记录该能力的评审结论与参数面。
- 2026-12-06：从历史 Feature 提取为独立归档日志；判定完成，因为本轮 `tests/backend/test_siril_image_export.py` 实跑 6 passed（docs/domains/node-list.md:163 登记 `AstroPhotoSiril_export`），实现与文档一致。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求无用户追认，且真实 Siril 结论不成立（证据类别：替身），按补验规则由 completed 移回活动目录，状态改为候选、待决定；原文保留，证据见 report-06-siril.md §3.5。
- 2026-12-07（第七阶段）：证据类别为替身 CLI，原有「真实 Siril 实际执行」表述不成立，已追加更正；状态保持活动、候选、待决定，不改为 completed。逐条判定与实际命令见 [report-07-siril-d.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md) SC-L10-111。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_导出图像格式` → `completed/feature/2026-11-28_导出图像格式`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/image_export.py`，需求未获用户追认。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实导出结果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

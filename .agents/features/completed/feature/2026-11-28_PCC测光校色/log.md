# PCC 测光校色

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S44，行 1608-1641）提取生成；原文件保留未删除。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：需求未见用户追认（GOAL 对 S09 之后逐条为「待确认取舍」），且当前验证中「真实 Siril 实际执行」与用例证据不符（证据类别：stub）；等待用户确认与真实验收后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：本轮实跑用例通过，且实现、注册表与节点清单三者一致。
- **第七阶段更正（2026-12-07）**：证据类别为替身 CLI（无真实 Siril 调用）。需求仍未获用户追认（`GOAL-节点草图与规范.md` S44 的「待确认取舍」，行 1625）。状态保持活动、候选、待决定，不改为 completed。
- **目标**：用 `pcc` 依星表校准已完成星空解析的单张 RGB 图像颜色，缺 WCS 或星表时给出具体反馈。
- **实际结果**：星表、极限星等三态（自动/绝对/偏移）与背景容差上下限映射到 `-catalog=`、`-limitmag=`、`-bgtol=`；未成功不发布。
- **未完成事项**：真实宿主中两图一致显示映射的对比界面；无。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node`（`GOAL.md` S44，行 1608-1641）。

## 当前需求

- R1（历史方案 2026-11-28，来源为 `GOAL.md` S44，行 1608-1641 的评审结论与参数表；未见针对本节点的用户逐条追认，本轮按现行实现记录）：单张 `IMAGE_PATH` 输入输出，要求具有可用 WCS 的 RGB 图像。
- R2（历史方案，同上）：极限星等区分绝对与带符号偏移；背景容差下限为负、上限为正。

## 方案与决策

- `pcc_arguments` 用 17 位有效数字写出容差，按模式加符号，容差为零报参数错误（`extension/siril/nodes/pcc.py:16-32`）。
- `calibrate` 只在命令成功且结果可读时发布，未成功时作用域的 `publish` 不被调用（同文件 `:33-47`）。
- 以上来源为 2026-11-28 历史记录与 2026-12-06 本轮静态核对，本轮未产生新决定。

## 验收场景

### S1：参数三态映射与失败不发布（关联 R1、R2）
- 前置条件：节点已注册 `AstroPhotoSiril_pcc`，有带 WCS 的 RGB 单帧。
- 操作与输入：分别以自动、绝对星等、正偏移、负偏移运行；再运行一次命令失败的路径。
- 预期结果：命令含正确的 `-limitmag=` 符号与 `-bgtol=` 数值；容差为零报参数错误；失败路径不发布任何结果。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_siril_pcc.py` → **2 passed**（本机 `C:/Program Files/Siril/bin/siril-cli.exe`；`ASTROPHOTO_SIRIL_TEST_CLI` 指向该文件，需真实 Siril 的用例因此实际执行而非跳过）。
- 2026-12-07 更正：上句「需真实 Siril 的用例因此实际执行而非跳过」不成立。`tests/backend/test_siril_pcc.py` 的 2 项用例全部 monkeypatch 掉 `run_script` 或 `script_target`，没有一项调用真实 Siril；替身 CLI 覆盖发布/失败契约，真实 Siril 效果未验证。第七阶段复跑：设 `ASTROPHOTO_SIRIL_TEST_CLI` 时 **2 passed**，不设该变量时同为 **2 passed**，说明该文件的 2 项用例全部不触达真实 CLI。
- 未覆盖：真实星表访问与离线失败反馈；真实宿主的对比显示。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-28_PCC测光校色/log.md｜按六章节归档该单一场景。
- 2026-12-06｜只读引用，未修改｜`extension/siril/nodes/pcc.py`、`extension/siril/registry.py`、`docs/domains/node-list.md`、历史源目录｜实现与文档证据。
- 未改动：代码、测试、`docs/`、`AGENTS.md`、`locales/`、`frontend/`、`mcp/`；未删除或移动任何旧文件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_PCC测光校色/` → `.agents/features/paused/feature/2026-11-28_PCC测光校色/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`GOAL.md` S44，行 1608-1641 记录该能力的评审结论与参数面。
- 2026-12-06：从历史 Feature 提取为独立归档日志；判定完成，因为本轮 `tests/backend/test_siril_pcc.py` 实跑 2 passed（docs/domains/node-list.md:58 登记 `AstroPhotoSiril_pcc`），实现与文档一致。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求无用户追认，且真实 Siril 结论不成立（证据类别：替身），按补验规则由 completed 移回活动目录，状态改为候选、待决定；原文保留，证据见 report-06-siril.md §3.5。
- 2026-12-07（第七阶段）：证据类别为替身 CLI，原有「真实 Siril 实际执行」表述不成立，已追加更正；状态保持活动、候选、待决定，不改为 completed。逐条判定与实际命令见 [report-07-siril-d.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md) SC-L10-104。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_PCC测光校色` → `completed/feature/2026-11-28_PCC测光校色`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/pcc.py`，需求未获用户追认。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实星表校准验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

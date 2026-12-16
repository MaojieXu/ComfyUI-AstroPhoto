# 自动 GHS 拉伸

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S58，行 2160-2198）提取生成；原文件保留未删除。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：需求未见用户追认（GOAL 对 S09 之后逐条为「待确认取舍」），且当前验证中「真实 Siril 实际执行」与用例证据不符（证据类别：stub）；等待用户确认与真实验收后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：本轮实跑用例通过，且实现、注册表与节点清单三者一致。
- **第七阶段更正（2026-12-07）**：证据类别为替身 CLI（无真实 Siril 调用）。需求仍未获用户追认（`GOAL-节点草图与规范.md` S58 的「待确认取舍」，行 2180）。状态保持活动、候选、待决定，不改为 completed。
- **目标**：用 `autoghs` 依图像统计自动选择对称点再应用广义双曲拉伸，强度仍由用户指定。
- **实际结果**：阴影裁剪、强度、B、LP、HP 与联动映射到命令；输入有限性检查与非有限结果拒绝已实现。
- **未完成事项**：真实素材上自动与手动 GHS 的对比；无。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node`（`GOAL.md` S58，行 2160-2198）。

## 当前需求

- R1（历史方案 2026-11-28，来源为 `GOAL.md` S58，行 2160-2198 的评审结论与参数表；未见针对本节点的用户逐条追认，本轮按现行实现记录）：单张单色或已去马赛克 RGB FITS 输入输出。
- R2（历史方案，同上）：与手动 GHS 的 SP 不混用；参数显式传入，不依赖 Siril 会话遗留值。

## 方案与决策

- `autoghs_command` 按联动与否拼接 `-linked` 与各参数（`extension/siril/nodes/auto_ghs.py:34-43`）。
- `check_finite_image` 拒绝非有限输入，`stretch` 拒绝非有限结果并保留上次结果（同文件 `:44-81`）。
- 以上来源为 2026-11-28 历史记录与 2026-12-06 本轮静态核对，本轮未产生新决定。

## 验收场景

### S1：参数映射与有限性校验（关联 R1、R2）
- 前置条件：节点已注册 `AstroPhotoSiril_autoghs`，有单帧 FITS。
- 操作与输入：以联动开启与关闭分别运行；再以非有限输入与非有限结果运行。
- 预期结果：命令出现阴影裁剪与强度参数，联动开关改变 `-linked` 有无；非有限输入与结果分别报错且保留上次结果。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_siril_auto_ghs.py` → **2 passed**（本机 `C:/Program Files/Siril/bin/siril-cli.exe`；`ASTROPHOTO_SIRIL_TEST_CLI` 指向该文件，需真实 Siril 的用例因此实际执行而非跳过）。
- 2026-12-07 更正：上句「需真实 Siril 的用例因此实际执行而非跳过」不成立。`tests/backend/test_siril_auto_ghs.py` 的 2 项用例全部 monkeypatch 掉 `run_script` 或 `script_target`，没有一项调用真实 Siril；替身 CLI 覆盖发布/失败契约，真实 Siril 效果未验证。第七阶段复跑：设 `ASTROPHOTO_SIRIL_TEST_CLI` 时 **2 passed**，不设该变量时同为 **2 passed**，说明该文件的 2 项用例全部不触达真实 CLI。
- 未覆盖：真实素材的自动对称点效果；真实宿主的参数界面。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-28_自动GHS拉伸/log.md｜按六章节归档该单一场景。
- 2026-12-06｜只读引用，未修改｜`extension/siril/nodes/auto_ghs.py`、`extension/siril/registry.py`、`docs/domains/node-list.md`、历史源目录｜实现与文档证据。
- 未改动：代码、测试、`docs/`、`AGENTS.md`、`locales/`、`frontend/`、`mcp/`；未删除或移动任何旧文件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_自动GHS拉伸/` → `.agents/features/paused/feature/2026-11-28_自动GHS拉伸/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`GOAL.md` S58，行 2160-2198 记录该能力的评审结论与参数面。
- 2026-12-06：从历史 Feature 提取为独立归档日志；判定完成，因为本轮 `tests/backend/test_siril_auto_ghs.py` 实跑 2 passed（docs/domains/node-list.md:75 登记 `AstroPhotoSiril_autoghs`），实现与文档一致。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求无用户追认，且真实 Siril 结论不成立（证据类别：替身），按补验规则由 completed 移回活动目录，状态改为候选、待决定；原文保留，证据见 report-06-siril.md §3.5。
- 2026-12-07（第七阶段）：证据类别为替身 CLI，原有「真实 Siril 实际执行」表述不成立，已追加更正；状态保持活动、候选、待决定，不改为 completed。逐条判定与实际命令见 [report-07-siril-d.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md) SC-L10-118。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_自动GHS拉伸` → `completed/feature/2026-11-28_自动GHS拉伸`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/auto_ghs.py`，需求未获用户追认。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实拉伸效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

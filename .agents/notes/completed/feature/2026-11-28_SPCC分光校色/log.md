# SPCC 分光校色

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S45，行 1642-1706）提取生成；原文件保留未删除。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：需求未见用户追认（GOAL 对 S09 之后逐条为「待确认取舍」），且当前验证中「真实 Siril 实际执行」与用例证据不符（证据类别：stub）；等待用户确认与真实验收后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：本轮实跑用例通过，且实现、注册表与节点清单三者一致。
- **第七阶段更正（2026-12-07）**：证据类别为替身 CLI（无真实 Siril 调用）。需求仍未获用户追认：该节只有「评审结论：合入」与参数表内的「待审核」，没有独立的「待确认取舍」段（`GOAL-节点草图与规范.md` S45，行 1642-1706）。状态保持活动、候选、待决定，不改为 completed。
- **目标**：用 `spcc` 将已解析 RGB 星点与 Gaia 光谱、传感器和滤镜响应比较并计算颜色校准。
- **实际结果**：宽带（单色/OSC）、窄带与大气校正三类条件字段互斥映射；参考项来自 `spcc_list`，缺失参考与本地回退不发布。
- **未完成事项**：真实设备响应名称与项目设备记录的映射提示；无。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node`（`GOAL.md` S45，行 1642-1706）。

## 当前需求

- R1（历史方案 2026-11-28，来源为 `GOAL.md` S45，行 1642-1706 的评审结论与参数表；未见针对本节点的用户逐条追认，本轮按现行实现记录）：单张 `IMAGE_PATH` 输入输出，要求可靠 WCS；所需光谱信息显式保存到工作流，不依赖会话遗留值。
- R2（历史方案，同上）：宽带必传传感器与滤镜响应；窄带传中心波长与带宽；大气模式只能传一种压力来源。

## 方案与决策

- `parse_references` 与 `spcc_arguments` 只写当前模式适用的选项，未启用项被忽略，非法参考名报参数错误（`extension/siril/nodes/spcc.py:23-95`）。
- 校准前读取 `spcc_list` 校验所选参考，本地回退路径永不发布（同文件 `:44-133`）。
- 以上来源为 2026-11-28 历史记录与 2026-12-06 本轮静态核对，本轮未产生新决定。

## 验收场景

### S1：条件字段互斥映射与参考校验（关联 R1、R2）
- 前置条件：节点已注册 `AstroPhotoSiril_spcc`，有带 WCS 的 RGB 单帧。
- 操作与输入：以单色宽带、OSC 宽带与窄带分别运行；再以不存在的参考名运行并触发本地回退。
- 预期结果：每组只出现该模式的选项（`-monosensor=`/`-rfilter=` 或 `-narrowband` 与波长带宽）；缺参考与本地回退都不发布结果。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_siril_spcc.py` → **4 passed**（本机 `C:/Program Files/Siril/bin/siril-cli.exe`；`ASTROPHOTO_SIRIL_TEST_CLI` 指向该文件，需真实 Siril 的用例因此实际执行而非跳过）。
- 2026-12-07 更正：上句「需真实 Siril 的用例因此实际执行而非跳过」不成立。`tests/backend/test_siril_spcc.py` 的 4 项用例全部 monkeypatch 掉 `run_script` 或 `script_target`，没有一项调用真实 Siril；替身 CLI 覆盖发布/失败契约，真实 Siril 效果未验证。第七阶段复跑：设 `ASTROPHOTO_SIRIL_TEST_CLI` 时 **4 passed**，不设该变量时同为 **4 passed**，说明该文件的 4 项用例全部不触达真实 CLI。
- 未覆盖：真实 Gaia 数据与本机响应库的端到端校准；真实宿主的条件控件禁用说明。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-28_SPCC分光校色/log.md｜按六章节归档该单一场景。
- 2026-12-06｜只读引用，未修改｜`extension/siril/nodes/spcc.py`、`extension/siril/registry.py`、`docs/domains/node-list.md`、历史源目录｜实现与文档证据。
- 未改动：代码、测试、`docs/`、`AGENTS.md`、`locales/`、`frontend/`、`mcp/`；未删除或移动任何旧文件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_SPCC分光校色/` → `.agents/features/paused/feature/2026-11-28_SPCC分光校色/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`GOAL.md` S45，行 1642-1706 记录该能力的评审结论与参数面。
- 2026-12-06：从历史 Feature 提取为独立归档日志；判定完成，因为本轮 `tests/backend/test_siril_spcc.py` 实跑 4 passed（docs/domains/node-list.md:59 登记 `AstroPhotoSiril_spcc`），实现与文档一致。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求无用户追认，且真实 Siril 结论不成立（证据类别：替身），按补验规则由 completed 移回活动目录，状态改为候选、待决定；原文保留，证据见 report-06-siril.md §3.5。
- 2026-12-07（第七阶段）：证据类别为替身 CLI，原有「真实 Siril 实际执行」表述不成立，已追加更正；状态保持活动、候选、待决定，不改为 completed。逐条判定与实际命令见 [report-07-siril-d.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md) SC-L10-105。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_SPCC分光校色` → `completed/feature/2026-11-28_SPCC分光校色`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/spcc.py`，需求未获用户追认。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实光谱校准成功链验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

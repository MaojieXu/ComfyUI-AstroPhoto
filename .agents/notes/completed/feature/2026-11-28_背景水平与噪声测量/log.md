# 背景水平与噪声测量

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S66，行 2405-2430）提取生成；原文件保留未删除。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：需求未见用户追认（GOAL 对 S09 之后逐条为「待确认取舍」），且当前验证中「真实 Siril 实际执行」与用例证据不符（证据类别：real）；等待用户确认与真实验收后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：本轮实跑用例通过，且实现、注册表与节点清单三者一致。
- **第七阶段更正（2026-12-07）**：证据类别为真实 CLI（1 项真实 + 1 项纯日志解析单测）。第六阶段状态行把「真实 Siril 结论不成立」一并写入，对本场景不成立：真实 CLI 证据成立，缺口只有需求未追认（`GOAL-节点草图与规范.md` S66 的「待确认取舍」，行 2417）。状态保持活动、候选、待决定，不改为 completed。
- **目标**：在单张图像上组合 `bg` 与 `bgnoise`，报告每通道的背景水平与背景噪声。
- **实际结果**：单会话依次执行 `bg` 与 `bgnoise`，解析每通道数值并输出六个浮点槽；单色图像只填对应通道，缺值返回空而不伪造。
- **未完成事项**：`stat`/`seqstat` 的结构化统计仍在 `2026-12-06_Siril候选能力` 的待决定项内。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node`（`GOAL.md` S66，行 2405-2430）。

## 当前需求

- R1（历史方案 2026-11-28，来源为 `GOAL.md` S66，行 2405-2430 的评审结论与参数表；未见针对本节点的用户逐条追认，本轮按现行实现记录）：单张 `IMAGE_PATH` 输入，输出背景水平与噪声共六个数值槽。
- R2（历史方案，同上）：通道数不支持、重复通道、非有限值或缺失通道必须报错；单色图像不得用零填充缺失通道。

## 方案与决策

- `parse_statistics` 按通道解析并对重复、越界、非有限与缺通道报错，RGB 返回六值、单色返回仅对应通道（`extension/siril/nodes/background_statistics.py:15-32`）。
- `measure` 在单个隔离会话中依次执行 `bg` 与 `bgnoise`，不依赖其他节点的会话状态（同文件 `:33-45`）。
- 以上来源为 2026-11-28 历史记录与 2026-12-06 本轮静态核对，本轮未产生新决定。

## 验收场景

### S1：单色与 RGB 的六值解析（关联 R1、R2）
- 前置条件：节点已注册 `AstroPhotoSiril_background_statistics`，有单色与 RGB 单帧 FITS 各一。
- 操作与输入：分别对单色与 RGB 图像运行测量；再构造缺通道与重复通道日志。
- 预期结果：RGB 返回每通道水平与噪声六个值，单色只填对应通道而其余为空；缺通道与重复通道报错。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_siril_background_statistics.py` → **2 passed**（本机 `C:/Program Files/Siril/bin/siril-cli.exe`；`ASTROPHOTO_SIRIL_TEST_CLI` 指向该文件，需真实 Siril 的用例因此实际执行而非跳过）。
- 2026-12-07 证据补充：上句成立于其中的真实部分，但需分层。`tests/backend/test_siril_background_statistics.py` 2 项用例里`test_real_siril_mono_and_rgb_statistics` 直接调用真实 Siril 的 `bg`/`bgnoise`，断言单色水平≈0.2、噪声≈0.02 与 RGB 三通道偏移、源文件字节不变；`test_parse_rgb_and_single_channel_outputs` 为纯日志解析单测。真实用例的跳过条件是硬编码 `C:/Program Files/Siril/bin/siril-cli.exe` 是否存在，不读 `ASTROPHOTO_SIRIL_TEST_CLI`。第七阶段复跑（不设环境变量）：**2 passed**。真实 Siril 效果覆盖 64×64 合成帧的数值读取；不同位深与归一化约定的可比性、宿主数值展示未验证。
- 未覆盖：不同位深与归一化约定之间数值可比性的结论；真实宿主的数值展示。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-28_背景水平与噪声测量/log.md｜按六章节归档该单一场景。
- 2026-12-06｜只读引用，未修改｜`extension/siril/nodes/background_statistics.py`、`extension/siril/registry.py`、`docs/domains/node-list.md`、历史源目录｜实现与文档证据。
- 未改动：代码、测试、`docs/`、`AGENTS.md`、`locales/`、`frontend/`、`mcp/`；未删除或移动任何旧文件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_背景水平与噪声测量/` → `.agents/features/paused/feature/2026-11-28_背景水平与噪声测量/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`GOAL.md` S66，行 2405-2430 记录该能力的评审结论与参数面。
- 2026-12-06：从历史 Feature 提取为独立归档日志；判定完成，因为本轮 `tests/backend/test_siril_background_statistics.py` 实跑 2 passed（docs/domains/node-list.md:134 登记 `AstroPhotoSiril_background_statistics`），实现与文档一致。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求无用户追认，且真实 Siril 结论不成立（证据类别：真实），按补验规则由 completed 移回活动目录，状态改为候选、待决定；原文保留，证据见 report-06-siril.md §3.5。
- 2026-12-07（第七阶段）：证据类别为真实 CLI 为主（1 真实 + 1 纯解析），确认原表述在真实部分成立并补充分层与跳过条件；第六阶段状态行中「真实 Siril 结论不成立」对本场景不成立，已追加更正。状态保持活动、候选、待决定，不改为 completed；逐条判定见 [report-07-siril-d.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md) SC-L10-126。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_背景水平与噪声测量` → `completed/feature/2026-11-28_背景水平与噪声测量`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/background_statistics.py`，需求未获用户追认。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实测量输出验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

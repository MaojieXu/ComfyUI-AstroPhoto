# Richardson–Lucy 反卷积

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S37，行 1353-1391）提取生成；原文件保留未删除。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：需求未见用户追认（GOAL 对 S09 之后逐条为「待确认取舍」），且当前验证中「真实 Siril 实际执行」与用例证据不符（证据类别：real）；等待用户确认与真实验收后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：本轮实跑用例通过，且实现、注册表与节点清单三者一致。
- **第七阶段更正（2026-12-07）**：证据类别为真实 CLI（3 项真实 + 3 项替身或纯单测）。第六阶段状态行把「真实 Siril 结论不成立」一并写入，对本场景不成立：真实 CLI 证据成立，缺口只有需求未追认（`GOAL-节点草图与规范.md` S37 的「待确认取舍」，行 1372）。状态保持活动、候选、待决定，不改为 completed。
- **目标**：对模糊图像按显式 PSF 文件复原：单张走 `rl`，原生批量走 `seqrl`，PSF 由外部文件提供而不依赖会话遗留状态。
- **实际结果**：单张与批量两条命令分支、PSF 校验与几何校验、失败保留上次结果均已实现；PSF 由 `loadpsf` 显式载入。
- **未完成事项**：真实宿主的画布与参数界面由用户自行预览；无。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node`（`GOAL.md` S37，行 1353-1391）。

## 当前需求

- R1（历史方案 2026-11-28，来源为 `GOAL.md` S37，行 1353-1391 的评审结论与参数表；未见针对本节点的用户逐条追认，本轮按现行实现记录）：单张与批量二选一输入，单张输出 `IMAGE_PATH`、批量输出 `FOLDER_PATH`，PSF 为必需输入。
- R2（历史方案，同上）：迭代、正则化、正则化 α、求解方式、梯度步长、停止阈值按互斥关系映射；乘法方式不传梯度步长。

## 方案与决策

- `rl_command` 只写与所选求解方式相关的选项，`rl_psf_load_command` 生成 `makepsf load` 前置命令，避免 `-loadpsf=` 内联写法（`extension/siril/nodes/richardson_lucy.py:20-55`）。
- 批量在隔离工作目录重载首帧并快照 PSF，逐帧结果收集后才发布；非有限输出被拒绝并保留上次结果（同文件 `:70-125`）。
- 以上来源为 2026-11-28 历史记录与 2026-12-06 本轮静态核对，本轮未产生新决定。

## 验收场景

### S1：单张与批量命令映射及 PSF 显式传入（关联 R1、R2）
- 前置条件：节点已注册 `AstroPhotoSiril_rl`，有可读单帧 FITS 与方形 PSF。
- 操作与输入：分别以梯度下降与乘法求解运行单张，再以同一 PSF 运行文件夹批量。
- 预期结果：命令包含正确的求解/正则化选项且不含 `-loadpsf=`；批量用 `seqrl` 并对未变更的 PSF 快照重试；非有限结果不发布。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_siril_richardson_lucy.py` → **6 passed**（本机 `C:/Program Files/Siril/bin/siril-cli.exe`；`ASTROPHOTO_SIRIL_TEST_CLI` 指向该文件，需真实 Siril 的用例因此实际执行而非跳过）。
- 2026-12-07 证据补充：上句成立于其中的真实部分，但需分层。`tests/backend/test_siril_richardson_lucy.py` 6 项用例里 3 项调用真实 Siril（`test_real_siril_explicit_psf_sizes_match_same_session_reference` 对 9/19 核尺寸做单张与批量的像素 `allclose` 比对，`test_real_siril_managed_timeout_releases_work_directory`、`test_real_siril_managed_cancellation_releases_work_directory` 断言工作目录释放），另 3 项为命令映射、替身批量重试与非有限输出测试。真实用例的跳过条件是硬编码 `C:/Program Files/Siril/bin/siril-cli.exe` 是否存在，不读 `ASTROPHOTO_SIRIL_TEST_CLI`。第七阶段复跑（不设环境变量，本机 CLI 存在）：**6 passed**。真实 Siril 效果覆盖显式 PSF 的像素一致性与托管进程释放；真实素材的画质、宿主参数界面未验证。
- 未覆盖：真实宿主的参数界面与预览；极端 PSF 形状下的画质比较。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-28_RL反卷积/log.md｜按六章节归档该单一场景。
- 2026-12-06｜只读引用，未修改｜`extension/siril/nodes/richardson_lucy.py`、`extension/siril/registry.py`、`docs/domains/node-list.md`、历史源目录｜实现与文档证据。
- 未改动：代码、测试、`docs/`、`AGENTS.md`、`locales/`、`frontend/`、`mcp/`；未删除或移动任何旧文件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_RL反卷积/` → `.agents/features/paused/feature/2026-11-28_RL反卷积/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`GOAL.md` S37，行 1353-1391 记录该能力的评审结论与参数面。
- 2026-12-06：从历史 Feature 提取为独立归档日志；判定完成，因为本轮 `tests/backend/test_siril_richardson_lucy.py` 实跑 6 passed（docs/domains/node-list.md:118 登记 `AstroPhotoSiril_rl`），实现与文档一致。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求无用户追认，且真实 Siril 结论不成立（证据类别：真实），按补验规则由 completed 移回活动目录，状态改为候选、待决定；原文保留，证据见 report-06-siril.md §3.5。
- 2026-12-07（第七阶段）：证据类别为真实 CLI 为主（3 真实 + 3 替身），确认原表述在真实部分成立，并补充分层与跳过条件；第六阶段状态行中「真实 Siril 结论不成立」对本场景不成立，已追加更正。状态保持活动、候选、待决定，不改为 completed；逐条判定见 [report-07-siril-d.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md) SC-L10-97。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_RL反卷积` → `completed/feature/2026-11-28_RL反卷积`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/richardson_lucy.py`，需求未获用户追认。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实反卷积效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定

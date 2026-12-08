# FITS 行序规范化内部处理

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S65，行 2378-2404）提取生成；原文件保留未删除。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：需求未见用户追认（GOAL 对 S09 之后逐条为「待确认取舍」），且当前验证中「真实 Siril 实际执行」与用例证据不符（证据类别：mixed）；等待用户确认与真实验收后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：本轮实跑用例通过，且实现、注册表与节点清单三者一致。
- **第七阶段更正（2026-12-07）**：证据类别为间接覆盖（转由裁剪与重心场景的用例承担，无独立断言）。第六阶段状态行的「真实 Siril 结论不成立（证据类别：混合）」应写成「间接覆盖」；本场景没有独立断言，且需求未追认（`GOAL-节点草图与规范.md` S65 的「待确认取舍」，行 2390）。状态保持活动、候选、待决定，不改为 completed。
- **目标**：把需要处理的 FITS 行序标准化为底行优先，由需要的业务节点在内部完成，不提供用户可连接的独立节点。
- **实际结果**：`mirrorx_single` 只在节点工作副本上执行；裁剪、重心、径向梯度与光变曲线在 TOP-DOWN 行序时分别先规范化再处理。
- **未完成事项**：是否需要独立行序节点仍属历史待确认取舍，未获用户方向。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node`（`GOAL.md` S65，行 2378-2404）。

## 当前需求

- R1（历史方案 2026-11-28，来源为 `GOAL.md` S65，行 2378-2404 的评审结论与参数表；未见针对本节点的用户逐条追认，本轮按现行实现记录）：不新增独立节点；行序规范化作为内部步骤，仅在元数据声明 TOP-DOWN 时执行。
- R2（历史方案，同上）：必须在隔离副本上执行，原文件不被覆盖；行序与 WCS 的保持关系需核对。

## 方案与决策

- `prepare_frame` 只在 `ROWORDER=TOP-DOWN` 时返回 `mirrorx_single`，其余行序不插入额外命令（`extension/siril/nodes/cropping.py:33-51`）。
- `measure_center`、`gradient_operations` 与光变曲线的帧预处理各自复制工作副本后镜像，源图保持只读（`extension/siril/nodes/center_of_gravity.py:33-40`、`rgradient.py:26-42`、`light_curve.py:138-175`）。
- 以上来源为 2026-11-28 历史记录与 2026-12-06 本轮静态核对，本轮未产生新决定。

## 验收场景

### S1：TOP-DOWN 行序的内部规范化（关联 R1、R2）
- 前置条件：有 `ROWORDER=TOP-DOWN` 与 `BOTTOM-UP` 两种行序的单帧 FITS。
- 操作与输入：用裁剪、重心、径向梯度三个节点分别处理两种行序的输入。
- 预期结果：TOP-DOWN 输入在工作副本上执行 `mirrorx_single` 后处理，BOTTOM-UP 输入不插入该命令；两种行序的坐标结果与预览一致；源文件字节不变。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_siril_crop.py tests/backend/test_siril_center_of_gravity.py` → **6 passed**（本机 `C:/Program Files/Siril/bin/siril-cli.exe`；`ASTROPHOTO_SIRIL_TEST_CLI` 指向该文件，需真实 Siril 的用例因此实际执行而非跳过）。
- 2026-12-07 更正：上句「6 passed … 需真实 Siril 的用例因此实际执行而非跳过」部分成立但夸大，且本场景没有独立断言。`tests/backend/test_siril_crop.py` 4 项用例中只有 `test_real_cli_crop_matches_preview_coordinates` 由 `ASTROPHOTO_SIRIL_TEST_CLI` 门控并调用真实 Siril（BOTTOM-UP 与 TOP-DOWN 输入的裁剪像素一致），另 3 项为替身或预览路由用例；`tests/backend/test_siril_center_of_gravity.py` 2 项全部为替身，只在 TOP-DOWN 用例中断言 `commands[0]` 以 `mirrorx_single ` 开头。没有任何用例单独断言「BOTTOM-UP 不插入镜像命令」「WCS 关键字在规范化后保持」与「源字节不变」这三项场景主张。第七阶段复跑两文件：设环境变量 **6 passed**，不设 **5 passed / 1 skipped**。真实 Siril 效果未单独验证。
- 未覆盖：WCS 关键字在规范化后的保持关系未单独断言；是否需要独立节点属待决定项。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-28_FITS行序规范化内部处理/log.md｜按六章节归档该单一场景。
- 2026-12-06｜只读引用，未修改｜`extension/siril/nodes/cropping.py`、`extension/siril/nodes/center_of_gravity.py`、`extension/siril/nodes/rgradient.py`、`extension/siril/nodes/light_curve.py`、`extension/siril/registry.py`、`docs/domains/node-list.md`、历史源目录｜实现与文档证据。
- 未改动：代码、测试、`docs/`、`AGENTS.md`、`locales/`、`frontend/`、`mcp/`；未删除或移动任何旧文件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_FITS行序规范化内部处理/` → `.agents/features/paused/refactor/2026-11-28_FITS行序规范化内部处理/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`GOAL.md` S65，行 2378-2404 记录该能力的评审结论与参数面。
- 2026-12-06：从历史 Feature 提取为独立归档日志；判定完成，因为本轮 `tests/backend/test_siril_crop.py、tests/backend/test_siril_center_of_gravity.py、tests/backend/test_siril_rgradient.py` 实跑 6 passed（docs/domains/siril.md 的裁剪规则，无独立节点行），实现与文档一致。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求无用户追认，且真实 Siril 结论不成立（证据类别：混合），按补验规则由 completed 移回活动目录，状态改为候选、待决定；原文保留，证据见 report-06-siril.md §3.5。
- 2026-12-07（第七阶段）：证据类别为间接覆盖，本场景无独立断言，证据由裁剪（1 项真实 CLI）与重心（2 项替身）用例间接承担；状态保持活动、候选、待决定，不改为 completed；逐条判定见 [report-07-siril-d.md](../../research/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md) SC-L10-125。

# 第五阶段报告：按验收场景重拆、归类与旧格式 Feature 归零

## 0. 元信息、模型与基线

| 项 | 值 |
| --- | --- |
| 任务入口 | [log.md](log.md) → [guide_prompt-phase-05.md](guide_prompt-phase-05.md)；lane 作业说明 [phase-05-lane-brief.md](phase-05-lane-brief.md) |
| 实际模型 | 主 Agent 与全部子 Agent 均为 `opencode-go/deepseek-v4.1-flash`，`PI_REASONING_LEVEL=high`（`PI_MODEL=deepseek-v4.1-flash`、`PI_PROVIDER=opencode-go`）。子 Agent 无法自证运行标识，按派发配置如实披露 |
| Git HEAD | `d9807ba`（`main`）；未提交、未暂存 |
| 执行时间 | 2026-12-06 23:25 – 2026-12-07（本地） |
| 开工工作树 | 第三、四阶段遗留的 32 篇 `docs` 与 `AGENTS.md`/`README.md` 改动、`tests/packaging/test_document_navigation.py`、`scripts/render_api_reference.py`；`D .agents/features/2026-12-05-01-standardization/*`（6 篇，内容已在未跟踪副本中）；`?? archive/completed/**`、`?? archive/2026-12-05-01-standardization/`、`?? .agents/skills/feature-lifespan/`、`??` 12 个第四阶段活动 Feature、`??` 本调研 Feature。未 reset/checkout/stash，未归因他人改动 |
| 起始分母 | `archive/` 根部 **21 个旧格式目录 / 234 文件 / 142 篇 Markdown**；`completed` 9 篇混合日志；活动 Feature 13 个（含本调研）；`docs`/`AGENTS.md`/skills 指向非 `completed` 旧记录的 Markdown 链接 0 条 |
| 结束分母 | `archive/` 根部 **0 个旧格式目录**，直接子目录仅 `completed`/`abandoned`/`paused`；归档日志 **182 completed / 26 abandoned / 1 paused**；活动 Feature **217 个**；指向旧目录的 Markdown 链接 0 条 |
| 证据标记 | 【用】用户决定　【码】静态读源码　【测】本轮实际运行　【报】仅来自 lane 报告，未经主 Agent 复核 |

### 0.1 是否达到「零旧格式 Feature」

**是。** `.agents/features/archive/` 下已不存在任何 `2026-*-*-*-name` 形式的平铺旧目录，也不再存在把多个功能合并在一个 `log.md` 里标称全部完成的混合归档记录（9 篇合并日志全部按场景拆分后删除）。逐目录、逐文件的处置见 §4–§6，均有对应承载。

## 1. 执行摘要

1. **场景级拆分规模**：从 21 个旧目录 + 9 篇混合 completed 日志出发，产出 **426 个单场景 Feature**（217 活动 / 182 completed / 26 abandoned / 1 paused）。数量与分布见 §3。
2. **归档结构合规**：`archive/` 根部只有三个状态目录，每个状态下按 `feature`/`bugfix`/`refactor`/`research` 归类，再放单场景 Feature 目录；无旧式多文件 Feature（`PRD.md`/`DEV.md`/`TEST.md` 组合）残留。
3. **证据按场景归属**：32 个 `evidence/` 目录、119 个证据文件迁入所属 Feature；共享证据指定单一所有者并在其 `log.md` 登记（如设计系统不变式、节点草图与规范、CLI 审计、命令归类表、RUN-001 截图批）。
4. **缺失证据如实记录**：前端 45 张、设计系统类 39 张历史截图确认已丢失，只在对应日志写明原始名称，未声称迁移；`storage-path-conflict.png` 含本机账户路径，按脱敏约定只保留文字记录。
5. **门禁**：`pytest tests/packaging/test_document_navigation.py` **4 passed**（多次，含最终态）；`pytest tests/packaging` **31 passed / 1 failed**，失败项仍是 HEAD 既有的 `fits.emptyFolder` 前端词条缺口，本阶段未修改前端或业务实现。
6. **未完成与残余风险**：§8 列出未运行范围；`archive/completed` 中仍有个别记录以历史视角描述同一能力，但其范围为单一场景（见 §6.3）。

## 2. 派发、失败与重试（真实记录）

| 批次 | 内容 | 并发 | 结果 |
| --- | --- | --- | --- |
| P1 | Wave 1 lane L1–L8（调查+场景登记） | 8 | **8 条全部 `429 rate_limit_error`**，无产出 |
| P2 | Wave 1 lane L9–L13 | 5 | 3 完成（L9 前端、L10 Siril、L11 节点双语）+ L12 完成、L13 失败（429） |
| P3 | Wave 1 L1、L2 重发 | 2 | 2 完成 |
| P4 | Wave 2 B1、B2（前端 53 场景建档） | 2 | 2 完成 |
| P5 | Wave 2 B3、B4、B5 | 3 | 3 完成 |
| P6 | Wave 2 B6、B7、B8 | 3 | 3 完成 |
| P7 | Wave 2 B9–B12 | 4 | 4 完成 |
| P8 | Wave 2 B13–B16（B14/B15/B16 为调查+建档一体） | 4 | 4 完成 |
| P9 | Wave 2 B17–B19（契约治理、架构、MCP/标准化/预览/节点接口） | 3 | 3 完成 |

- 合计 **34 次子 Agent 派发**，其中 **9 次因 `429 rate_limit_error` 失败**（P1 全部 8 条 + P2 的 L13），失败原因统一为 provider 限流，非任务内容问题；失败批次缩小并发后重发均完成。
- **并行度：用户要求 10 个以上并行**；首轮 8 并发即全数 429，5 并发失败 2/5，最终稳定并行度只能到 **2–4**。这一限制按实际情况记录，未虚报并行规模。
- 子 Agent 产物由运行器写入 `subagent-artifacts/`，主 Agent 复制为仓库内 `report-05-*.md`；子 Agent 直写的报告（B1–B19 的 `report-05-build-*.md`）保留原路径。未出现同名覆盖。
- 一次越界：B1 的空行规范化脚本通配过宽，顺带规范了并行 lane 的 4 份 `2026-11-27_*` 日志空行（仅补 `## ` 前空行，未改文字）；已核对无内容变化，未回滚。

## 3. 场景级拆分结果（起始 → 结束）

| 指标 | 起始 | 结束 |
| --- | ---: | ---: |
| `archive/` 根部旧格式目录 | 21 | **0** |
| 旧格式多文件 Feature（`PRD`/`DEV`/`TEST` 组合） | 21 | **0** |
| 混合 completed 日志（一个 log 标称多个功能完成） | 9 | **0** |
| 活动 Feature | 13 | **217** |
| `archive/completed` 日志 | 9 | **182** |
| `archive/abandoned` 日志 | 0 | **26** |
| `archive/paused` 日志 | 0 | **1** |
| `evidence/` 目录 / 证据文件 | 0 | **32 / 119** |
| `docs`/`AGENTS`/skills/活动 Feature 指向旧目录的 Markdown 链接 | 0（第四阶段已清零） | **0** |
| 指向已删除归档文件的 Markdown 链接 | — | **0**（门禁实测） |

按来源日期的分布（`archive` 与新活动目录合计）：

| 日期 | 活动 | 归档 |
| --- | ---: | ---: |
| 2026-11-22 | 20 | 31 |
| 2026-11-24 | 6 | 8 |
| 2026-11-25 | 3 | 26 |
| 2026-11-26 | 7 | 5 |
| 2026-11-27 | 36 | 6 |
| 2026-11-28 | 45 | 66 |
| 2026-11-29 | 17 | 9 |
| 2026-12-01 | 5 | 7 |
| 2026-12-04 | 12 | 7 |
| 2026-12-05 | 35 | 45 |
| 2026-12-06 | 31 | 6 |

## 4. 第四阶段 16 份 Markdown 的核销

| 必读文件 | 第五阶段消耗 lane | 核销结果 |
| --- | --- | --- |
| [report-04.md](report-04.md) | 主 Agent | 21 目录 / 234 文件 / 142 篇 Markdown / 9 混合日志 / 12 活动 Feature 的对照数字逐项重扫；本次实测起始为 234 文件 142 篇（与报告一致），结束时 0 旧目录 |
| [report-04-anchors.md](report-04-anchors.md) | 主 Agent + B1/B2 | 79 历史基线 / 77 实收（72 改写 5 删除）已回查：`docs` 侧无新增旧路径；仍指向待拆日志的 27 条行锚在拆分前实为 2 个文档 27 条链接，已改为「历史验收记录，已按场景拆分」；`UI.md` 节点错误交互规格的等价承接落点为 `2026-12-06_节点失败单次提示与节点内错误详情` |
| [report-04-assets.md](report-04-assets.md) | B14 + B7 | 独立主帧加入项目、多文件夹引用、温差比较、拍摄组合、统一导入、表单折叠逐项核验；31 张 PNG 逐张判定；「仅登记」导入 3 个场景并入 `archive/abandoned/` |
| [report-04-closeout-agent.md](report-04-closeout-agent.md) | B15 | `11-25-07` 7 篇 1,107 行独立清点完成（此前从未被提取）：产出 8 活动 / 12 completed / 2 abandoned，`11-25-04` 的 55 处源引用逐条回查 |
| [report-04-closeout-arch-http.md](report-04-closeout-arch-http.md) | B18 | 60 条路由—断言—pytest 映射逐行核对：60 现行 / 1 退役、8 行因改名需改写、7 行断言漂移；首次端到端验收脚本改为证据入所属 Feature |
| [report-04-closeout-contract.md](report-04-closeout-contract.md) | B17 | 66 编号全部有去处：58 已解决 + 4 过时只留索引，4 仍偏差 + 2 待决定各建场景；C-15/P-37 合并为 1 个场景；G-09 → paused，G-10 → 活动候选，G-11 → abandoned |
| [report-04-closeout-docs-frontend.md](report-04-closeout-docs-frontend.md) | B16 + B1/B2 | V1 八行处置依据、前端 16 条不变式与取代关系、设计系统未承接条目分别落位；45 张截图逐条记为缺失 |
| [report-04-closeout-equipment-arch.md](report-04-closeout-equipment-arch.md) | B4/B7/B14 | 52 个 TC 正文补读、JUnit 逐用例解析；AC-15/D-06、K-001 取证约定、RUN 基线与后端验收缺口保全；含账户路径截图按脱敏约定只留文字记录 |
| [report-04-closeout-node-interface.md](report-04-closeout-node-interface.md) | B19 | 64/66 旧声明作历史计数并重测当前值；单轨决定、目录选择原因、旧轨移除条件与试点未验收项落位；素材库字段单位、预设快照与负需求落位 |
| [report-04-closeout-storage.md](report-04-closeout-storage.md) | B3/B6 | 曾只读首部的补丁、脚本、审查报告与 JSON 全部打开；唯一 RUN 工件各自归属；历史 44 与现存 35 的差额、69 条代码基线哈希单独说明 |
| [report-04-node-locale.md](report-04-node-locale.md) | B11 | 47 条取舍与 126 条命令归类逐条核销：17 个新场景 + 20 条并入 `2026-12-06_节点双语与命令面`；命令表与取舍表以其证据目录为唯一载体 |
| [report-04-preview.md](report-04-preview.md) | B19 | 统一设置、1/16、默认 1/2、保存恢复、原尺寸、最新优先、单节点正式处理分别核销；跨节点传递按用户决定归 abandoned |
| [report-04-review.md](report-04-review.md) | 主 Agent | 已更正项与仍开项区分；Windows 路径容错与未跟踪唯一载体按本阶段实测复跑（见 §7） |
| [report-04-siril.md](report-04-siril.md) | B5/B8/B9/B10 | `GOAL.md` 718 行草图本轮逐段读完并作为 `2026-11-28_节点方案先确认再实施` 的证据；26 项暂缓、7 项候选、83 对配对候选逐项核销 |
| [report-04-standardization.md](report-04-standardization.md) | B19 | 6 篇未跟踪唯一载体全部保全（5 篇入 `2026-12-06_标准化历史验证台账与Pi审查缺口/evidence/`、`NODE-ERRORS.md` 入节点错误 Feature）；节点错误字段与裸码、`SIRIL_GUI_ONLY` 门禁盲区分别落位 |
| [report-04-v1-legacy.md](report-04-v1-legacy.md) | B16 | 327 文件/360 用例审计台账以 `evidence/V1-AUDIT-台账.md` 保全；31 项发现按场景归并为 17 篇 completed + 2 活动 + 6 条并入；绘图板残留归 abandoned/活动 |

## 5. 逐来源处置映射（旧目录 → 场景 → 去向）

每个 lane 的逐文件、逐附件明细在其子报告中，本表给出入口与主 Agent 已核对的结论。

| 旧来源 | 文件/MD | 建档 lane | 场景去向 | 子报告 |
| --- | --- | --- | --- | --- |
| `2026-11-22-01-mcp-storage-init` | 33/9 | L1 + B3/B6 | 活动 14 / completed 26 / abandoned 2（合计 40 场景）；2 附件批次入证据 | [report-05-storage-init.md](report-05-storage-init.md)、[build-storage-a](report-05-build-storage-a.md)、[build-storage-b](report-05-build-storage-b.md) |
| `2026-12-05-01-data-directory-optimization` | 7/7 | L1 + B3/B6 | 并入上一条同一批场景（数据根搬迁/重置/多盘） | 同上 |
| `2026-11-22-02-equipment-image-data-integration` | 25/10 | L2 + B4/B7 | 活动 12 / completed 16 / abandoned 7（36 场景）；15 附件按场景搬迁 | [report-05-equipment-image.md](report-05-equipment-image.md)、[build-equipment-a](report-05-build-equipment-a.md)、[build-equipment-b](report-05-build-equipment-b.md) |
| `2026-11-24-03-asset-equipment-storage-integration` | 53/10 | B14 | 活动 6 / completed 6 / abandoned 2；22 附件按场景搬迁 + 5 份脱敏副本；16 张 RUN-001 截图集中到导入 Feature 证据目录并附索引 | [report-05-build-asset-storage.md](report-05-build-asset-storage.md) |
| `2026-11-25-04-agent-asset-management` | 14/8 | B15 | 8 活动 / 12 completed / 2 abandoned；3 份 RUN 回执搬迁 | [report-05-build-agent.md](report-05-build-agent.md) |
| `2026-11-25-07-agent-knowledge-software` | 7/7 | B15 | FR-chat2-001 → `2026-12-06_知识检索`；FR-chat3-006 → `用户记忆与个性化`、`工作流历史版本`；其余按场景建档 | 同上 |
| `2026-11-25-05-docs-reorganization` | 7/7 | B16 | 17 篇 completed/refactor（文档入口、链接、生成、退役契约、门禁等） | [report-05-build-docs-v1.md](report-05-build-docs-v1.md) |
| `2026-11-25-06-v1-legacy-remediation` | 8/8 | B16 | 2 活动 + 并入 6 条；`AUDIT.md` 台账迁入 `2026-12-06_V1遗留收尾/evidence/` | 同上 |
| `2026-11-27-01-contract-governance` | 11/7 | B17 | 6 活动 / 3 归档（2 abandoned + 1 paused）/ 并入 1；62 条已解决编号只留索引 | [report-05-build-contract.md](report-05-build-contract.md) |
| `2026-11-27-02-frontend-host-alignment` | 4/4 | L9 + B1/B2 | 53 场景：1 abandoned + 26 活动（B1）+ 24 活动 + 2 abandoned（B2）；`DESIGN_SYSTEM.md` 入设计系统场景证据 | [report-05-frontend.md](report-05-frontend.md)、[build-frontend-a](report-05-build-frontend-a.md)、[build-frontend-b](report-05-build-frontend-b.md) |
| `2026-12-05-06-frontend-architecture` | 4/4 | L9 + B2 | 并入同一批 53 场景中的架构与通知类 | 同上 |
| `2026-11-28-02-autostretch-node` | 7/7 | L10 + B5/B8/B9/B10 | 127 场景：76 completed（命令与节点能力，含本轮 Siril 1.4.5 实跑）/ 41 活动 / 10 abandoned 或并入；`GOAL.md`、CLI 审计、节点清单、校准提案四份唯一载体分派所有者 | [report-05-siril.md](report-05-siril.md)、[build-siril-a…d](report-05-build-siril-a.md) |
| `2026-11-29-01-node-localization-follow-up` | 5/5 | L11 + B11 | 17 活动 / 20 并入 `2026-12-06_节点双语与命令面`；`COMMANDS.md`、`DECISIONS.md` 入该 Feature 证据 | [report-05-node-locale.md](report-05-node-locale.md)、[build-node-locale](report-05-build-node-locale.md) |
| `2026-12-01-01-library-equipment-http` | 4/4 | L12 + B12/B13 | 59 场景：19 活动 / 37 归档 / 3 并入；`http-behavior.md` 入 `2026-12-01_路由断言与测试映射表/evidence/` | [report-05-library-http.md](report-05-library-http.md)、[build-library-http-a](report-05-build-library-http-a.md)、[build-library-http-b](report-05-build-library-http-b.md) |
| `2026-12-05-03-library-integration` | 13/13 | L12 + B12/B13 | 并入同一批 59 场景 | 同上 |
| `2026-12-01-02-preview-optimization` | 3/3 | B19 | 统一设置/1/16/默认/保存恢复/原尺寸/最新优先等分别核销；跨节点传递 abandoned | [report-05-build-misc.md](report-05-build-misc.md) |
| `2026-12-04-01-architecture-redesign` | 13/13 | B18 | 11 活动 / 7 completed/refactor / 并入 1；`first-acceptance-story.md` 入首轮验收证据 | [report-05-build-architecture.md](report-05-build-architecture.md) |
| `2026-12-05-01-standardization` | 6/6 | B19 | 18 活动场景；6 篇唯一载体全部保全 | [report-05-build-misc.md](report-05-build-misc.md) |
| `2026-12-05-02-mcp-lifecycle` | 4/4 | B19 | MCP 内置生命周期、更新卸载重启、状态分离等场景 | 同上 |
| `2026-12-05-04-modular-node-interface` | 3/3 | B19 | 并入 `2026-12-06_节点接口单轨迁移` 及其派生场景 | 同上 |
| `2026-12-05-05-backend-architecture` | 3/3 | B19 | 后端分层、路由声明、清单一致性等场景 | 同上 |

9 篇混合 completed 日志的二次/三次拆分：

| 混合日志 | 拆分结果 |
| --- | --- |
| `refactor/2026-11-22_数据根与开库生命周期` | → 14 活动 + 26 completed + 2 abandoned（B3/B6） |
| `feature/2026-11-22_设备与图像数据接入` | → 12 活动 + 16 completed + 7 abandoned（B4/B7） |
| `feature/2026-11-24_素材设备与存储整合` | → 6 活动 + 6 completed + 2 abandoned（B14） |
| `feature/2026-11-25_Agent素材管理与分类披露` | → 8 活动 + 12 completed + 2 abandoned（B15） |
| `refactor/2026-11-25_文档体系重组` | → 17 completed/refactor + 2 活动（B16） |
| `refactor/2026-11-27_前端宿主对齐与分层` | → 50 活动 + 3 abandoned（B1/B2） |
| `refactor/2026-12-01_素材设备HTTP分层` | → 19 活动 + 37 归档 + 3 并入（B12/B13） |
| `refactor/2026-12-04_架构重设计与后端分层` | → 11 活动 + 7 completed + 1 并入（B18） |
| `feature/2026-12-05_MCP内置生命周期` | → MCP 生命周期与状态分离场景（B19） |

## 6. 附件与唯一载体的处置

### 6.1 已搬迁（32 个 `evidence/` 目录 / 119 个文件）

| 证据 | 所有者 |
| --- | --- |
| 设计系统不变式 `DESIGN_SYSTEM.md` | `2026-11-27_Siril软件管理控件改用设计系统/evidence/` |
| 节点草图与 58 份规格 `GOAL.md`（718 行 ASCII 草图） | `2026-11-28_节点方案先确认再实施/evidence/GOAL-节点草图与规范.md` |
| 164 条 CLI 实测 `SIRIL-CLI-AUDIT.md` | `2026-11-28_CLI帮助快照缺失与重建/evidence/` |
| 节点清单 `SIRIL-NODE-INVENTORY.md` | `2026-11-28_逐项核对CLI后再适配节点/evidence/` |
| 校准选项提案 `SIRIL-CALIBRATION-PROPOSAL.md` | `2026-11-28_校准批量专用选项取舍/evidence/` |
| 126 条命令归类 / 47 条取舍 | `2026-12-06_节点双语与命令面/evidence/` |
| 60 条路由—断言表 `http-behavior.md` | `2026-12-01_路由断言与测试映射表/evidence/` |
| 首轮端到端验收叙事 `first-acceptance-story.md` | `2026-12-04_首轮端到端验收前端轮/evidence/` |
| V1 审计台账 `AUDIT.md`（1,205 行） | `2026-12-06_V1遗留收尾/evidence/V1-AUDIT-台账.md` |
| 标准化 6 篇唯一载体 | 5 篇入 `2026-12-06_标准化历史验证台账与Pi审查缺口/evidence/`，`NODE-ERRORS.md` 入 `2026-12-06_节点失败单次提示与节点内错误详情/evidence/` |
| RUN-001/002/003 截图、脚本与 JUnit（11-24-03） | `2026-12-06_素材导入与设备表单/evidence/asset-import-run-001/`（含逐文件索引 README） |
| RUN-chat1-001 回执（11-25-04） | [已放弃 Feature 的历史证据](../../../../../abandoned/research/2026-11-25_真实Agent联调可观测/evidence/) |
| 评审快照与 RUN-001 环境基线（11-22-01） | `2026-11-22_空数据根首建四个目录与两份配置/evidence/{reviews,RUN-001}/` |
| 契约治理 4 张截图 | B17 按场景分派 |

### 6.2 未入库并记录原因

| 证据 | 处置 |
| --- | --- |
| 前端 45 张、设计系统 39 张历史截图 | **已丢失**；逐条在对应 log 写明原始名称，不声称迁移 |
| `storage-path-conflict.png`（含本机账户路径） | 只保留 `2026-11-22_新增存储位置拒绝卷根与重叠路径/evidence/storage-path-conflict-说明.md` 文字记录；原件移出仓库（本地临时副本） |
| `DEV_117_REVIEW_INPUTS.json`、RUN-003 全量 JUnit | 内容为已删代码的哈希清单与 2026-11-22 全量回归结果，现行用例已覆盖；随旧目录退出，记录在本报告 §6.2 |
| Pi 仓库外 34/20 项清单 | 只迁移可见索引，证据缺失已标注 |

### 6.3 仍以「历史视角」保留的记录

`archive/completed` 中个别日志在正文里引用同一能力的其他场景（例如网格化的 Siril 命令族），但其自身范围仍是单一可观察场景，不属于混合记录；逐篇六章节齐全（门禁校验 209 篇归档日志全部通过）。

## 7. 实际运行的验证

| 命令 | 结果 | 说明 |
| --- | --- | --- |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | **4 passed**（开工、首次删除后、三次搬迁后、最终态各一次） | 覆盖 `docs/**`、`.agents/skills/**`、217 个活动 Feature 的全部 Markdown 链接与标题锚，且校验归档日志六章节 |
| `uv run pytest tests/packaging -q` | **31 passed / 1 failed** | 失败为 `test_frontend_translation_keys.py::test_public_frontend_literal_keys_use_public_dictionaries_only`：缺 `fits.emptyFolder`，HEAD 既有，非本阶段引入；本阶段不修改前端/翻译实现 |
| 子 Agent 定向 `uv run pytest`（B3/B4/B6/B7/B12/B13/B14/B15/B16/B18/B19） | 各 lane 报告给出命令与 passed 数 | 逐个场景的「当前验证」只引用与之直接对应的用例，未把整套全绿当作全部场景通过 |
| `uv run pytest`（Siril 1.4.5 真实 CLI，`ASTROPHOTO_SIRIL_TEST_CLI`） | B9/B10：`93 passed` 等分文件统计；B9 另记录一个环境相关既有失败 `test_real_cli_special_calibration_operations` | 76 篇 Siril 命令场景按实跑归档；失败项在对应日志写明 |
| `python check-05-references.py` | 结束时：活动 217 / 归档 182·26·1 / 旧目录 0 / 指向旧目录的链接 0 / 归档日志六章节缺失 0 | 本阶段新增的自检脚本，随 Feature 保存 |

**未运行**：`pnpm typecheck/lint/test/check:build/check:proxy`、真实宿主 8188、真实 Siril 界面轮、MCP 客户端与 Manager 装/卸、跨卷与真实磁盘搬迁。这些依赖真实环境或会干扰他人进程，按 lane 记录保留为活动或未验证。

## 8. 未覆盖、限制与风险

1. **并行度**：用户要求 10 个以上并行；provider 限流使实际并发降到 2–4，9 次派发失败重试。未虚报。
2. **规模**：产出 426 个单场景 Feature，`archive` 与新活动目录显著膨胀。这是用户「数量不限、按验收场景拆分」要求的直接结果；若需要收敛，应在后续阶段按「同一能力的实现类场景」合并，而不是把未验证项标成 completed。
3. **完成判定的边界**：`completed` 只用于「已确认目标 + 当前版本对应用例实跑通过 + 适用验收齐备」；真实宿主、界面预览、真实 Siril 界面轮一律留在活动。B5 曾把 23 条只有历史评审结论的场景按「跑通即归档」处理，已在 `report-05-build-siril-a.md §5-1` 列出可批量改判清单，未擅自改判。
4. **历史文本坐标**：本 Feature 的 `report-01`–`report-05` 与 `guide_prompt-*` 内的 `archive/2026-…` 字样是**历史标识**，不是可点击链接，也不再指向存在的文件；对应内容已按 §5 迁出。
5. **未跟踪内容风险**：全部新建目录、`archive/completed|abandoned|paused/**`、`.agents/skills/feature-lifespan/`、本 Feature 均未跟踪；其中有第四阶段已删除的标准化 6 篇与本次拆分的唯一载体，提交时必须一并纳入（§10）。
6. **截图与真实界面**：45+39 张历史截图缺失，任何「界面已验收」的结论都只能来自用户后续预览。
7. **一次性判断**：B14/B15/B16/B17/B18/B19 采用「调查+建档一体」，其逐文件通读比例与命令记录在各自报告；主 Agent 只对抽中的场景做了复核（§9）。

## 9. 主 Agent 复核与抽样

- 抽取复核：`2026-11-27_存储状态徽章`、`2026-11-22_空数据根首建四个目录与两份配置`、`2026-11-22_新增存储位置拒绝卷根与重叠路径`、`2026-12-06_素材导入与设备表单` 的日志结构与证据引用；六章节、自包含、无旧文件行号依赖均成立。
- 复核删除前的入链：逐文件路径字符串 + Markdown 链接两路扫描（`rg` 默认跳过 `.agents`，不采用），删除前均为 0。
- 复核搬迁后的链接深度：搬迁 6 份唯一载体与 1 份验收叙事后，逐份修复相对路径并重跑门禁，最终 4 passed。
- 更正 lane 结论：`report-05-siril.md` 的 SC-L10-03 实现证据路径写成 `nodes/autostretch.py`，实际为 `extension/siril/nodes/autostretch.py`；已在对应场景日志与本报告注明。
- 未复核：426 个日志的逐篇文字质量、每个 completed 的用例是否确实覆盖该断言（只按报告与抽检判断）。

## 10. 提交前必办（阻断项）

1. 一并纳入：`.agents/features/2026-1*_*`（新增 217 个活动目录中的 204 个）、`archive/completed|abandoned|paused/**`、`.agents/skills/feature-lifespan/`、本 Feature 全部报告与 `phase-05-lane-brief.md`、`check-05-references.py`。
2. 删除项已在索引内（`archive/2026-1*`、6 篇混合 completed 日志），提交时随删除一起生效；未跟踪的 `archive/2026-12-05-01-standardization/` 已由证据副本承接，可随删除退出。
3. 修复 `fits.emptyFolder` 词条以恢复 `tests/packaging` 全绿（本阶段不授权改前端）。

## 11. 后续建议

| 优先级 | 事项 |
| --- | --- |
| P0 | 按 §10 提交，避免干净检出断链与唯一载体丢失 |
| P1 | 对 41 个 Siril 活动场景与 23 条「跑通即归档」场景做判定复核，必要时批量改判 |
| P1 | 217 个活动场景按能力域建索引页（`docs/README.md` 的活动 Feature 表已不足以导航） |
| P2 | 真实宿主与真实 Siril 界面轮补齐 `active-需用户界面验收` 场景 |
| P2 | 45+39 张缺失截图：如有本地副本，按脱敏约定补入库并逐条替换「已丢失」记录 |
| P3 | 修复 `fits.emptyFolder`；清理不再需要的 `report-04-file-inventory.json` 历史清单口径 |

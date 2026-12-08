# report-04-anchors：D18 行锚迁移（`docs` 归档链接改写）

## 0 元信息与边界

| 项 | 值 |
| --- | --- |
| lane 范围 | 第四阶段 D18：把 `docs/` 指向 `.agents/features/archive/2026-11-*`、`archive/2026-12-*`（非 `completed/`）旧文件的 Markdown 链接改写到现有标题锚、`completed/` 完成日志或活动 Feature 需求基线 |
| 可写文件 | 8 个 docs 页（`docs/product/extension/overview.md`、`docs/product/assets/overview.md`、`docs/product/workflow/overview.md`、`docs/product/knowledge/overview.md`、`docs/product/memory/overview.md`、`docs/product/skills/overview.md`、`docs/product/requirements.md`、`docs/architecture/frontend.md`）+ 本报告 |
| 本报告之外额外写入（主 Agent 授权） | `.agents/features/archive/paused/feature/2026-12-06_工作流历史版本/log.md`、`.agents/features/archive/paused/feature/2026-12-06_用户记忆与个性化/log.md`、`.agents/features/archive/paused/feature/2026-12-06_知识检索/log.md` 三处链接前缀与锚点拼写修正，共 15 处（见 §5.2）。授权理由：这 3 个日志由主 Agent 在同一轮新建，写入时把 `../archive/` 写成 `../../archive/`（13 处），并把一个含双空格的标题锚按单空格估算（2 处） |
| 未触碰 | 其他 `docs/` 页、`AGENTS.md`、代码、前端、测试、归档文件；未删除、未移动任何文件；无 git 写操作（`git diff --cached` 为空） |
| 判据来源 | `report-04-node-locale.md` §7.2、`report-04-closeout-agent.md` §3 全表与 §3.7、`report-04-closeout-arch-http.md` §3、`report-04-closeout-contract.md` §4、`report-04-siril.md` §6、`report-04-assets.md` §6、`report-04-standardization.md` §5 |
| 锚点校验口径 | 与 `tests/packaging/test_document_navigation.py:19-21` 同一 slug 规则（小写、去 `<…>` 与反引号/`*_~`、去非 `\w`/`-`/空白字符、每个空白转一个 `-`）；每条新目标都用该函数静态复算后才写入 |
| 基准 | 工作树（含前序 lane 未提交改动）。本报告不依赖 git 版本号 |

## 1 执行摘要

| 指标 | 数量 |
| --- | ---: |
| `docs/` 中指向待清理归档文件的链接实例（实测） | **77** |
| 改写为有效目标（现有 docs 标题锚 / completed 日志 / 活动 Feature / MCP 契约） | **72** |
| 删除（无承接目标，改为普通说明，未制造无关目标） | **5** |
| 其中「多条合并为一条」的处理（2 条 → 1 条链接，语义由合并目标承载） | 4 处（`extension/overview.md:58,60,62`、`assets/overview.md:133`） |
| 改写后写入的新链接数 | **70**（含 2 处 1 条拆为 2 条：`extension/overview.md:52`、`frontend.md:109`） |
| 失败（无法定位、无法验证） | **0** |
| 改写后 `docs/` 内仍指向 `archive/2026-1*`（非 `completed/`）的链接 | **0** |
| `docs/` 内指向 `archive/completed/` 的链接（本次新增 + 既有） | 26 |
| 目标测试 | `.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider` → **4 passed**（0.69s） |

按文件分解（链接实例）：

| 文件 | 实例 | 改写 | 删除 | 映射来源 |
| --- | ---: | ---: | ---: | --- |
| `docs/product/extension/overview.md` | 23 | 22 | 1 | `report-04-node-locale.md` §7.2（13）+ `report-04-siril.md` §6（10） |
| `docs/product/assets/overview.md` | 23 | 22 | 1 | `report-04-closeout-arch-http.md` §3（15）+ `report-04-assets.md` §6（7）+ `report-04-closeout-agent.md` §3.5（1） |
| `docs/product/workflow/overview.md` | 20 | 17 | 3 | `report-04-closeout-agent.md` §3.1（15）+ `report-04-closeout-contract.md` §4（5） |
| `docs/product/skills/overview.md` | 5 | 5 | 0 | `report-04-closeout-agent.md` §3.2 |
| `docs/product/knowledge/overview.md` | 4 | 4 | 0 | `report-04-closeout-agent.md` §3.3 |
| `docs/product/memory/overview.md` | 1 | 1 | 0 | `report-04-closeout-agent.md` §3.4 |
| `docs/architecture/frontend.md` | 1 | 1 | 0 | `report-04-standardization.md` §5 |
| `docs/product/requirements.md` | 0 | 0 | 0 | `report-04-siril.md` §6 #11 记录该处曾指向 `autostretch-node/PRD.md#L91`，前序 lane 已改为 `docs/domains/siril.md#用户流程` + `astrophoto/storage/node_results.py#L116`，本 lane 实测 0 条，故 0 改动 |
| **合计** | **77** | **72** | **5** | |

主 Agent 新建 Feature 日志的链接修正（与本 lane 的 8 个 docs 文件分开统计，§5.2）：3 个文件 / **15 处**（13 处路径前缀 + 2 处锚点拼写）。修正后上述目标测试从 1 failed / 3 passed 变为 4 passed。

## 2 逐条映射表

表中「原链接」「新链接」均为仓库相对路径的**内联代码**（非 Markdown 链接）：原目标是本轮清理对象，复原为可点击链接会与清理目标冲突；新目标的连通性由 §1 的目标测试统一证明。共同前缀缩写：`E` = `docs/product/extension/overview.md`、`A` = `docs/product/assets/overview.md`、`W` = `docs/product/workflow/overview.md`、`S` = `docs/product/skills/overview.md`、`K` = `docs/product/knowledge/overview.md`、`M` = `docs/product/memory/overview.md`、`F` = `docs/architecture/frontend.md`。

### 2.1 `docs/product/extension/overview.md`（23 条）

映射来源：`report-04-node-locale.md` §7.2（#1–#13）与 `report-04-siril.md` §6（#1–#11）。行号为本轮实测，改写后行号未漂移。

| 文件:行 | 原链接 | 新链接或删除 | 依据（映射来源 + 承接章节） |
| --- | --- | --- | --- |
| `E:10` | `archive/2026-11-28-02-autostretch-node/PRD.md#L66`（R8 文件路径端口） | `../../domains/workflow.md#工作流节点与路径语义` | `report-04-siril` §6 #1；承接：`docs/domains/workflow.md:1` 段（`IMAGE_PATH`/`FOLDER_PATH` 语义与逐项适配） |
| `E:27` | 同目录 `PRD.md#L70`（R9 五阶段十五分组，已被 16 组取代） | `../../domains/siril.md#查找命令与节点` | `report-04-siril` §6 #2；承接：`docs/domains/siril.md:7` 六阶段表 + `docs/domains/node-list.md:19-159` |
| `E:28` | `PRD.md#L7`（R1 AutoStretch 内容） | `../../domains/siril.md#用户流程` | `report-04-siril` §6 #3；承接：`docs/domains/siril.md:43` 第 2–3 步（默认初值、参数写回、自动刷新） |
| `E:29` | `PRD.md#L7`（同上，预览与对比） | `../../domains/siril.md#用户流程` | `report-04-siril` §6 #4；承接：`docs/domains/siril.md:43` 第 3 步（工具栏、对比窗口、分割禁用条件） |
| `E:30` | `PRD.md#L20`（R3 节点当前结果） | `../../domains/siril.md#使用路径连接节点` | `report-04-siril` §6 #5；承接：`docs/domains/siril.md:26` 段「AutoStretch 预览与执行共用节点当前 FITS」 |
| `E:31` | `PRD.md#L20`（队列与下游复用当前结果） | `../../domains/siril.md#用户流程` | `report-04-siril` §6 #6；承接：`docs/domains/siril.md:43` 第 4 步（复用条件、版本保留） |
| `E:31` | `PRD.md#L91`（R16 固定结果路径） | **删除**（该行保留原有 `../../domains/siril.md#软件http-与存储`） | `report-04-siril` §6 #7 判定「历史锚可删」：R16 已被 R19（`versions/<版本>`）取代，现行规则由同格 `#软件http-与存储` 与新增的 `#用户流程` 承载；取代关系另在 `docs/product/requirements.md#待核对事项` 末行记录 |
| `E:51` | `archive/2026-11-29-01-node-localization-follow-up/PRD.md#L95`（R15 双语分类） | `../../domains/siril.md#查找命令与节点` | `report-04-node-locale` §7.2 #1；承接：六阶段表 |
| `E:52` | 同目录 `PRD.md#L57`（R2 校准及互斥输入） | `../../domains/node-list.md#01-预处理01-校准与坏像素`、`../../domains/siril.md#用户流程` | `report-04-node-locale` §7.2 #2；承接：节点表 01/01（校准、坏像素、CFA 平场、X-Trans）+ 用户流程的偏置常量/文件互斥段 |
| `E:53` | `archive/2026-11-28-02-autostretch-node/PRD.md#L88`（R15 统一坏像素修复） | `../../domains/siril.md#用户流程` | `report-04-siril` §6 #8；承接：`siril.md:43` 段「坏像素修复」两个阈值与不生成坏像素图 |
| `E:54` | `archive/2026-11-28-02-autostretch-node/PRD.md#L144`（R28 配准）、`archive/2026-11-29-01-node-localization-follow-up/PRD.md#L24`（R10 混合批次） | `../../domains/node-list.md#01-预处理02-对齐与叠加`、`../../domains/workflow.md#节点结果目录` | `report-04-siril` §6 #9 + `report-04-node-locale` §7.2 #3；承接：星点对齐节点行、部分成功发布规则 |
| `E:55` | `archive/2026-11-28-02-autostretch-node/PRD.md#L148`（R29 叠加） | `../../domains/node-list.md#01-预处理02-对齐与叠加` | `report-04-siril` §6 #10；承接：图像叠加节点行（剔除图按模式产生） |
| `E:56` | `archive/2026-11-29-01-node-localization-follow-up/PRD.md#L67`（R4 裁剪预览） | `../../domains/siril.md#使用路径连接节点` | `report-04-node-locale` §7.2 #4；承接：`siril.md:26` 首条（裁剪矩形、序列处理、CFA 网格） |
| `E:57` | 同目录 `PRD.md#L24`（R10 批量部分成功） | `../../domains/workflow.md#节点结果目录` | `report-04-node-locale` §7.2 #5；承接：节点结果目录的部分成功规则 |
| `E:58` | 同目录 `PRD.md#L34`（R8 CFA 重建）、`PRD.md#L78`（R5 CFA 信号提取） | `../../domains/node-list.md#01-预处理03-cfa-信号与通道`（两条合并为一条） | `report-04-node-locale` §7.2 #6–#7；承接：该段 5 行节点（三路提取 + 分解 + 重建） |
| `E:59` | 同目录 `PRD.md#L39`（R7 缩放） | `../../domains/node-list.md#04-跨阶段图像处理01-几何与构图` | `report-04-node-locale` §7.2 #8；承接：缩放/像素合并等几何节点行 |
| `E:60` | 同目录 `PRD.md#L29`（R9 PCC）、`PRD.md#L84`（R14 SPCC 约束） | `../../domains/node-list.md#02-线性处理02-天球解析与色彩校准`（两条合并为一条） | `report-04-node-locale` §7.2 #9–#10；承接：PCC 行与 SPCC 行 |
| `E:61` | 同目录 `PRD.md#L84`（R14 星空解析/Windows 限制） | `../../integrations/siril.md#siril-软件集成` | `report-04-node-locale` §7.2 #11（该报告标注为弱目标）；承接：`docs/integrations/siril.md:17` 的 `ASTROPHOTO_SIRIL_ASTROMETRY` 与受控 CLI 边界 |
| `E:62` | 同目录 `PRD.md#L19`（R11 RGB/LRGB）、`PRD.md#L73`（R6 ICC） | `../../domains/node-list.md#02-线性处理03-通道与色彩管理`（两条合并为一条） | `report-04-node-locale` §7.2 #12–#13；承接：通道合成与 ICC 节点行 |

### 2.2 `docs/product/assets/overview.md`（23 条）

映射来源：`report-04-closeout-arch-http.md` §3（15 条，归档 `2026-12-01-01-library-equipment-http`）、`report-04-assets.md` §6（7 条，归档 `2026-11-24-03-asset-equipment-storage-integration`）、`report-04-closeout-agent.md` §3.5（1 条，归档 `2026-11-25-04-agent-asset-management`）。共同新目标：`completed/refactor/2026-12-01_素材设备HTTP分层/log.md`（下称「HTTP 日志」）与 `completed/feature/2026-11-24_素材设备与存储整合/log.md`（下称「素材日志」）。

| 文件:行 | 原链接 | 新链接或删除 | 依据（映射来源 + 承接章节） |
| --- | --- | --- | --- |
| `A:19` | `archive/2026-12-01-01-library-equipment-http/TEST.md`（无锚） | `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md#验收场景` | `report-04-closeout-arch-http` §3.2 #1；承接：HTTP 日志「验收场景」S1–S9 |
| `A:27` | `archive/2026-11-24-03-asset-equipment-storage-integration/01_PRD.md#L23`（素材结构） | `archive/completed/feature/2026-11-24_素材设备与存储整合/log.md#当前需求` | `report-04-assets` §6 #1；承接：素材日志「当前需求」R1（四类素材、受管路径、详情与列表要求） |
| `A:28` | 同目录 `01_PRD.md#L23` | `archive/completed/feature/2026-11-24_素材设备与存储整合/log.md#当前需求` | `report-04-assets` §6 #2；承接：同上 R1 |
| `A:30` | 同目录 `01_PRD.md#L19`（FR-01 设备关联） | `archive/completed/feature/2026-11-24_素材设备与存储整合/log.md#当前需求` | `report-04-assets` §6 #3；承接：R1 的绑定与快照句 |
| `A:32` | `archive/2026-12-01-01-library-equipment-http/PRD.md#L12`（R2 素材库） | `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md#当前需求` | `report-04-closeout-arch-http` §3.2 #2；承接：HTTP 日志「当前需求」R2 原文 |
| `A:34` | 同目录 `TEST.md#L46`（真实宿主行） | `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md#验收场景` | §3.2 #3；承接：「验收场景」S8 真实宿主 |
| `A:49` | `archive/2026-11-24-03-asset-equipment-storage-integration/01_PRD.md#L125`（FR-06 统一导入） | `archive/completed/feature/2026-11-24_素材设备与存储整合/log.md#当前需求` | `report-04-assets` §6 #4；承接：R6 统一素材导入体验 |
| `A:50` | `archive/2026-12-01-01-library-equipment-http/PRD.md#L12` | `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md#当前需求` | §3.2 #4；承接：R2 |
| `A:51` | `archive/2026-11-25-04-agent-asset-management/01_PRD.md#L41`（Agent 导入历史需求） | **删除**（该行保留 `../../domains/assets.md#导入和文件所有权`） | `report-04-closeout-agent` §3.5 A1 判定 D：`:41` 是「本机直连与操作要求」，全文无宿主路径导入条款，属既有错配锚；不迁移到无关目标 |
| `A:52` | `archive/2026-12-01-01-library-equipment-http/PRD.md#L12` | `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md#当前需求` | §3.2 #5；承接：R2 |
| `A:54` | 同目录 `PRD.md#L12` | 同上 | §3.2 #6；承接：R2 |
| `A:55` | 同目录 `PRD.md#L12` | 同上 | §3.2 #7；承接：R2 |
| `A:66` | 同目录 `TEST.md#L45`（观察器行） | `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md#验收场景` | §3.2 #8；承接：S2 观察器与断言 |
| `A:76` | `archive/2026-11-24-03-asset-equipment-storage-integration/01_PRD.md#L51`（项目组织规则） | `archive/completed/feature/2026-11-24_素材设备与存储整合/log.md#当前需求` | `report-04-assets` §6 #5；承接：R1/R2 段内的项目组织要求 |
| `A:77` | `archive/2026-12-01-01-library-equipment-http/PRD.md#L12` | `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md#当前需求` | §3.2 #9；承接：R2 |
| `A:88` | 同目录 `TEST.md#L14`（R2/R3 验收行） | `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md#验收场景` | §3.2 #10；承接：S4 事务与解引用 |
| `A:98` | `archive/2026-11-24-03-asset-equipment-storage-integration/01_PRD.md#L87`（FR-02 校准场与绑定） | `archive/completed/feature/2026-11-24_素材设备与存储整合/log.md#当前需求` | `report-04-assets` §6 #6；承接：R2 校准场与绑定 |
| `A:100` | 同目录 `01_PRD.md#L87` | 同上 | §6 #7；承接：R2 的比较字段与容差要求 |
| `A:103` | `archive/2026-12-01-01-library-equipment-http/PRD.md#L12` | `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md#当前需求` | §3.2 #11；承接：R2 |
| `A:122` | 同目录 `PRD.md#L13`（R3 设备库） | 同上 | §3.2 #12；承接：R3 原文 |
| `A:124` | 同目录 `PRD.md#L13` | 同上 | §3.2 #13；承接：R3 |
| `A:133` | 同目录 `TEST.md#L13` + `TEST.md#L46`（同一句两处） | `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md#验收场景`（两条合并为一条，后半句改为「另有指定宿主的 HTTP 验证记录」） | §3.2 #14–#15；承接：S3 设备授权与 PATCH、S8 真实宿主 |

### 2.3 `docs/product/workflow/overview.md`（20 条）

映射来源：`report-04-closeout-agent.md` §3.1（W1–W15）与 `report-04-closeout-contract.md` §4（5 条宿主/回执证据）。

| 文件:行 | 原链接 | 新链接或删除 | 依据（映射来源 + 承接章节） |
| --- | --- | --- | --- |
| `W:12` | `archive/2026-11-25-07-agent-knowledge-software/PRD.md#L109` | `../../api/mcp/contracts.md#工作流与执行` | §3.1 W1（B 类）；承接：`docs/api/mcp/contracts.md:179` 段（另存/导入原子发布、无 JSON 导出） |
| `W:13` | `archive/2026-11-27-01-contract-governance/TEST.md#L53`（隔离宿主功能回归） | `../../development/testing.md#测试分层与验证责任` | §4 第 1 行（需改写措辞）；承接：`docs/development/testing.md:1` 的验证责任分层，运行细节由 Feature 承担 |
| `W:14` | `archive/2026-11-25-07-agent-knowledge-software/PRD.md#L109` | `../../api/mcp/contracts.md#工作流与执行` | §3.1 W2（B 类）；承接：同上 |
| `W:16` | `archive/2026-11-27-01-contract-governance/TEST.md#L132`（历史模拟验证） | `../../api/mcp/contracts.md#工作流与执行` | §4 第 2 行（可直接换指向）；承接：`contracts.md:179` 段的 `partial`/`unconfirmed` 规范 |
| `W:22` | `archive/2026-11-25-07-agent-knowledge-software/PRD.md#L64`（FR-chat3-004 节标题） | `../../api/mcp/contracts.md#工作流与执行` | §3.1 W3（B 类）；承接：`workflow_run` 提交、共享请求 ID、`reused` |
| `W:22` | `archive/2026-11-27-01-contract-governance/TEST.md#L218` | `../../api/mcp/contracts.md#工作流与执行` | §4 第 3 行；承接：提交回执身份与状态规范 |
| `W:24` | `archive/2026-11-25-07-agent-knowledge-software/PRD.md#L103`（执行需求修订） | **删除**（该格改为「既有 L1 工作流离线提交条目。」） | §3.1 W4 判定 D：用户已在 `phase-04-decisions.md` 第二批第 6 项决定「不需要该目标」；该锚是相邻节标题，与「离线提交」不同义，且不得改指无关目标 |
| `W:26` | `archive/2026-11-27-01-contract-governance/TEST.md#L455` | `../../api/mcp/contracts.md#工作流与执行` | §4 第 4 行；承接：产物与 `cleanup_pending` 规则 |
| `W:27` | `archive/2026-11-25-07-agent-knowledge-software/PRD.md#fr-chat3-006-修订记忆归属与生命周期`（历史版本管理决定） | `../../../.agents/features/archive/paused/feature/2026-12-06_工作流历史版本/log.md#当前需求` | §3.1 W5（C 类）+ §3.7（该 Feature 承接 `PRD.md:81,93,107`）；承接：该日志 R1–R4 需求基线，其中 R2/R3 即引用同一归档锚 |
| `W:27` | `archive/2026-11-25-07-agent-knowledge-software/PRD.md#L103`（历史范围后置记录） | `../../../.agents/features/archive/paused/feature/2026-12-06_工作流历史版本/log.md#当前状态` | §3.1 W6（C 类）；承接：该日志「当前状态」（候选、待决定、无实现、剩余工作） |
| `W:40` | `archive/2026-11-25-07-agent-knowledge-software/PRD.md#L64` | `../../api/mcp/contracts.md#在线画布` | §3.1 W7（B 类）；承接：`contracts.md:161` 段的页面自动选择与目标歧义码 |
| `W:41` | 同目录 `PRD.md#L64` | `../../api/mcp/contracts.md#在线画布` | §3.1 W8；承接：`canvas_get` 目标、修订、实例与连线 |
| `W:42` | 同目录 `PRD.md#L64` | `../../api/mcp/contracts.md#在线画布` | §3.1 W9；承接：`node_search`/`node_describe` 独立入口 |
| `W:44` | 同目录 `PRD.md#L64` | `../../api/mcp/contracts.md#在线画布` | §3.1 W10；承接：`canvas_apply` 增删改连与替换规则 |
| `W:45` | `archive/2026-11-27-01-contract-governance/TEST.md#L218` | `../../api/mcp/contracts.md#在线画布` | §4 第 5 行（该源行对应两处不同语义，画布侧指「在线画布」）；承接：Broker 回执与同标识冲突规则 |
| `W:56` | `archive/2026-11-25-07-agent-knowledge-software/PRD.md#L103` | `../../api/mcp/contracts.md#单节点调参` | §3.1 W11（B 类）；承接：`contracts.md:214` 段（全图最长边 1024、512 原始像素裁片、输入变更使旧引用失效） |
| `W:57` | 同目录 `PRD.md#L80`（工作流、节点和试验记录方向） | **删除**（该格保留既有 `../requirements.md`） | §3.1 W12 判定 D：该锚讲记忆与历史版本后置，与本行「通用实验」不同义；归档内无预算/停止条件需求句 |
| `W:58` | 同目录 `PRD.md#L103`（逐轮调参与分期验收） | `../requirements.md#路线图` | §3.1 W13 判定 D + 报告给出的替代（`docs/product/requirements.md#路线图` P2 实验工具） |
| `W:58` | 同目录 `PRD.md#L95`（经验留存方向） | `../../../.agents/features/archive/paused/feature/2026-12-06_用户记忆与个性化/log.md#当前需求` | §3.1 W14（C 类）；承接：该日志 R2 节点经验（适用条件、反例、证据、按版本检索） |
| `W:59` | 同目录 `PRD.md#L103` | **删除**（该格保留既有 `../requirements.md`） | §3.1 W15 判定 D：归档内无预算、停止条件、恢复或复跑需求原文 |

### 2.4 `docs/product/skills/overview.md`（5 条）

映射来源：`report-04-closeout-agent.md` §3.2（S1–S5，判定 A：全部迁入完成日志）。新目标：`archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md`。

| 文件:行 | 原链接 | 新链接或删除 | 依据（映射来源 + 承接章节） |
| --- | --- | --- | --- |
| `S:9` | `archive/2026-11-25-04-agent-asset-management/01_PRD.md#L9`（已确认范围） | `archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md#当前需求` | §3.2 S1；承接：该日志「当前需求」R1–R4（含 R4 的 Skill 交付） |
| `S:9` | 同目录 `06_TEST_REPORT.md#L11`（Pi 联调记录） | `archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md#验收场景` | §3.2 S2；承接：S1 真实 Agent 联调可观测（11 次业务调用与断线缺口） |
| `S:10` | 同目录 `03_TECH.md#L11`（Skill 分发设计） | `archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md#方案与决策` | §3.2 S3；承接：决策 D8（包内 Skill 分发、同名不覆盖、CLI 导出已废弃） |
| `S:10` | 同目录 `04_DEV_LOG.md#L37`（隔离安装记录） | `archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md#验收场景` | §3.2 S4；承接：S4 分类披露与 Skill 交付（含资源读取证据） |
| `S:14` | `archive/2026-11-25-07-agent-knowledge-software/PRD.md#L126`（素材删除确认） | `archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md#方案与决策` | §3.2 S5；承接：决策 D6（先说明影响并取得同意，短确认编号不是授权证明） |

### 2.5 `docs/product/knowledge/overview.md`（4 条）

映射来源：`report-04-closeout-agent.md` §3.3（K1–K4，判定 C：需活动 Feature）+ §3.7。新目标：`.agents/features/archive/paused/feature/2026-12-06_知识检索/log.md#当前需求`（该日志 R1–R4 逐条对应该归档节的四段内容）。

| 文件:行 | 原链接 | 新链接或删除 | 依据（映射来源 + 承接章节） |
| --- | --- | --- | --- |
| `K:13` | `archive/2026-11-25-07-agent-knowledge-software/PRD.md#L135-L142`（FR-chat2-001 整节） | `../../../.agents/features/archive/paused/feature/2026-12-06_知识检索/log.md#当前需求` | §3.3 K1；承接：R1（处理知识范围）、R3（来源与许可）、R4（`list_node` 边界） |
| `K:14` | 同目录 `PRD.md#L137-L142` | 同上 | §3.3 K2；承接：R2（不与节点契约重复） |
| `K:15` | 同目录 `PRD.md#L137-L142` | 同上 | §3.3 K3；承接：R3（视频资料的语音/画面/时间位置与许可） |
| `K:17` | 同目录 `PRD.md#L138-L142` | 同上 | §3.3 K4；承接：R1/R3（可追溯来源、适用条件与检索返回字段的规划口径） |

### 2.6 `docs/product/memory/overview.md`（1 条）

| 文件:行 | 原链接 | 新链接或删除 | 依据（映射来源 + 承接章节） |
| --- | --- | --- | --- |
| `M:15` | `archive/2026-11-25-07-agent-knowledge-software/PRD.md#L107`（长期记忆后置记录） | `../../../.agents/features/archive/paused/feature/2026-12-06_用户记忆与个性化/log.md#当前需求` | `report-04-closeout-agent` §3.4 M1（C 类）+ §3.7；承接：该日志 R5「长期记忆、RAG 与向量检索后置」与 R1–R4 偏好/日志/经验基线 |

### 2.7 `docs/architecture/frontend.md`（1 条）

| 文件:行 | 原链接 | 新链接或删除 | 依据（映射来源 + 承接章节） |
| --- | --- | --- | --- |
| `F:109` | `../../.agents/features/archive/2026-12-05-01-standardization/UI.md#2-节点错误与详情`（「UI.md 第 2 节」） | `../../frontend/src/features/nodes/errors/NodeErrorDetails.tsx` + `diagnostics.md#诊断导出`（1 条拆为 2 条，句末改为「以实现中的…和…为准」） | `report-04-standardization` §5 第 1 行：该链接是唯一入链，锚点本身有效但目标目录未跟踪、干净检出会断链；docs 内无 UI.md §2 的等价章节。改写后指向实现组件与 `docs/architecture/diagnostics.md:47`「诊断导出」段 |

## 3 语义变化说明

「需求来源」列在 8 个文件的 7 张表里承担「这条需求出自哪里」。归档行锚被移走后，同一列的目标变成三类现行落点，各文件的变化程度不同：

| 文件 | 改写后该列指向 | 语义变化 | 处理 |
| --- | --- | --- | --- |
| `extension/overview.md` | 全部指向 `docs/domains/{siril,node-list,workflow}.md` 标题段与 `docs/integrations/siril.md`（实测该页 23 条归档链接全部位于「需求来源」列，「证据」列本次未改动） | 由「归档 PRD 的 R 编号」变为「现行规则落点」；FR-03 的需求基线此后就是本页自身 | 列名保持「需求来源」，链接文案改为规则名（如「六阶段分组」「部分成功规则」），不再出现 R 编号；本表说明该列现读作「现行落点」 |
| `assets/overview.md` | `archive/completed/` 下两个完成日志的「当前需求」/「验收场景」段 | 由「归档 PRD/TEST 行号」变为「Feature 需求基线与验收场景」 | 列名与语义一致，文案由「…历史需求」「…Feature R2」改为「…需求基线」「…需求」；证据列的「历史…记录」改为「…场景」 |
| `workflow/overview.md` | 需求列指向 `docs/api/mcp/contracts.md` 三个契约段、`../requirements.md#路线图`、两个活动 Feature；证据列指向契约规范段与 `docs/development/testing.md` | 需求列由「归档节标题/行锚」变为「契约章节 + 路线图 + Feature 需求基线」；证据列由「历史运行行锚」变为「规范条款与验证层级」——**证据强度下降**：历史运行记录不再直接可点 | 列名保持；`W:16`、`W:22`、`W:26`、`W:45` 四条证据链接现与需求列同指一个契约段（见 §6 限制 3） |
| `skills/overview.md` | 完成日志「当前需求」「方案与决策」「验收场景」 | 由「归档 PRD/TECH/DEV_LOG 行锚」变为「Feature 需求基线、决策与验收场景」 | 文案改为「需求基线」「决策」「场景」 |
| `knowledge/overview.md`、`memory/overview.md` | 活动 Feature「当前需求」 | 由「归档 FR 节的行区间」变为「活动 Feature 的需求与待确认项」 | 文案改为需求名（如「视频资料的许可与出处」） |
| `frontend.md` | 实现组件 + `diagnostics.md#诊断导出` | 由「设计记录第 2 节」变为「实现 + 诊断契约」 | 句子改成「以实现中的…为准」，不再声称有独立设计文档 |

未改列名的理由：同一张表里仍有多行以纯文本形式引用 FR 编号（如 `FR-03 受控软件执行`、`FR-08`），把所有表头统一改名会扩大改动面并与这些文本冲突。若后续决定把这类表完全改为「现行落点」，应成批修改表头与纯文本来源，属独立任务。

## 4 未能迁移的链接

### 4.1 已删除且无承接目标的 5 条

| # | 位置 | 原链接 | 原因 | 建议 |
| ---: | --- | --- | --- | --- |
| 1 | `docs/product/workflow/overview.md:24` | `archive/2026-11-25-07-agent-knowledge-software/PRD.md#L103`（「执行需求修订」） | `report-04-closeout-agent` §3.1 W4 判定 D：锚点是「FR-chat3-005 / FR-chat3-006 修订 · 逐轮调参与分期验收」节标题，节内无「浏览器离线直接提交」内容；该目标已由用户决定不再需要（`phase-04-decisions.md` 第二批第 6 项） | 本行「待核对」状态与 `docs/product/requirements.md#待核对事项` 第 2 行的同题条目仍按「是否还需独立提交入口」记录，与该决定不一致。建议由产品页维护者把两处一起收口为「已决定不做」，本 lane 不越权改状态列 |
| 2 | `docs/product/workflow/overview.md:57` | 同目录 `PRD.md#L80`（「工作流、节点和试验记录方向」） | §3.1 W12 判定 D：`:80` 是记忆与历史版本后置声明，与「通用实验的输入、指标、预算」不同义；归档目录内也检索不到预算/停止条件需求句 | 该格保留 `../requirements.md`。建议实验需求成形时在 `docs/product/requirements.md` 增补 P2「实验工具」条目后再挂链接 |
| 3 | `docs/product/workflow/overview.md:59` | 同目录 `PRD.md#L103` | §3.1 W15 判定 D：同上，节内无预算、恢复或复跑内容 | 同上（该格保留 `../requirements.md`） |
| 4 | `docs/product/assets/overview.md:51` | `archive/2026-11-25-04-agent-asset-management/01_PRD.md#L41`（「Agent 导入历史需求」） | `report-04-closeout-agent` §3.5 A1 判定 D：该锚是「本机直连与操作要求」，属既有错配；`01_PRD.md` 全文无宿主路径导入条款 | 该格保留 `../../domains/assets.md#导入和文件所有权`。若需写需求来源，可改指活动 Feature `2026-12-06_素材导入与设备表单` 的「当前需求」（R1 统一导入入口），但该 Feature 的验收方向是入口形态而非宿主路径导入，本次未采用 |
| 5 | `docs/product/extension/overview.md:31` | `archive/2026-11-28-02-autostretch-node/PRD.md#L91`（「历史固定路径 R16」） | `report-04-siril` §6 #7：「历史锚可删」，R16 已被 R19（`versions/<版本>`）取代，取代关系已写在 `docs/product/requirements.md#待核对事项` 末行 | 无需补链接；同格已有 `../../domains/siril.md#软件http-与存储` 与新增的 `#用户流程` |

### 4.2 链接已迁移但内容无 docs 等价承接的 1 处

`docs/architecture/frontend.md:109` 原指向 `archive/2026-12-05-01-standardization/UI.md#2-节点错误与详情`。该节的字段清单与交互细则（位置、时机、折叠、诊断入口文案）在 `docs/` 内没有等价章节，改写后指向实现组件与诊断契约。归档目录清理后，这部分细则只能从 git 历史取得。建议：如仍需长期保留「为什么这样设计」，由 comfy-frontend 主 Agent 决定是否在 `docs/architecture/frontend.md` 补一节，本 lane 不新增设计内容。

## 5 改动文件清单与行数统计

### 5.1 本 lane 的 8 个 docs 文件

命令：`git diff --numstat -- docs/`（输出节选为本 lane 的 8 个文件，完整输出见 5.3）

```text
1	1	docs/architecture/frontend.md
22	22	docs/product/assets/overview.md
25	25	docs/product/extension/overview.md
4	4	docs/product/knowledge/overview.md
1	1	docs/product/memory/overview.md
7	7	docs/product/requirements.md
3	3	docs/product/skills/overview.md
17	17	docs/product/workflow/overview.md
```

其中本 lane 实际改写的行数（按链接所在行计）：

| 文件 | 本次改写行数 | 说明 |
| --- | ---: | --- |
| `docs/product/extension/overview.md` | 18 | 行 `10`、`27`–`31`、`51`–`62`；该文件 numstat 25 行，其余 7 行为本 lane 之前的工作树改动（预览倍率行 8/9、主表 1–3 行、PixInsight 2–3 行的正文重写），与链接迁移无关 |
| `docs/product/assets/overview.md` | 22 | numstat 与本次改写行数一致；其中 `49`、`100` 两行同时含前序 lane 的正文改动 |
| `docs/product/workflow/overview.md` | 17 | 行 `12`–`14`、`16`、`22`、`24`、`26`、`27`、`40`–`42`、`44`、`45`、`56`–`59`；numstat 17 行与之一致 |
| `docs/product/skills/overview.md` | 3 | 行 `9`、`10`、`14` |
| `docs/product/knowledge/overview.md` | 4 | 行 `13`–`15`、`17` |
| `docs/product/memory/overview.md` | 1 | 行 `15` |
| `docs/product/requirements.md` | 0 | 实测该页已无归档链接（前序 lane 已改写），本次未改 |
| `docs/architecture/frontend.md` | 1 | 行 `109` |

### 5.2 主 Agent 新建 Feature 日志的链接修正（15 处）

三个文件在 git 中为**未跟踪新文件**（`git status --porcelain` 显示 `??`），因此没有 `git diff --numstat` 行数；改动均为单行内子串替换：

| 文件 | 处数 | 行 | 改动 |
| --- | ---: | --- | --- |
| `.agents/features/2026-12-06_工作流历史版本/log.md` | 4 前缀 + 1 锚点 | `14`–`17` | `../../archive/2026-11-25-07-agent-knowledge-software/` → `../archive/2026-11-25-07-agent-knowledge-software/`；行 `17` 的 `#fr-chat3-005--fr-chat3-006-修订-逐轮调参与分期验收` → `…修订--逐轮调参与分期验收` |
| `.agents/features/archive/paused/feature/2026-12-06_用户记忆与个性化/log.md` | 5 前缀 + 1 锚点 | `14`–`18` | 同上两类 |
| `.agents/features/archive/paused/feature/2026-12-06_知识检索/log.md` | 4 前缀 | `14`–`17` | 仅路径前缀 |

前缀错误使 `../../archive/` 解析到不存在的 `.agents/archive/`；锚点错误是因标题「FR-chat3-005 / FR-chat3-006 修订 · 逐轮调参与分期验收」含被删字符（`/`、`·`）留下的双空格，slug 规则会生成两个连续 `-`。

### 5.3 `git diff --numstat -- docs/` 完整输出与归属

```text
1	1	docs/README.md
19	3	docs/api/README.md
1	1	docs/api/http/README.md
1	1	docs/api/http/contracts.md
2	0	docs/api/http/examples.md
1	1	docs/api/http/routes.md
3	3	docs/api/mcp/contracts.md
3	3	docs/architecture/diagnostics.md
1	1	docs/architecture/frontend.md
1	1	docs/architecture/overview.md
2	2	docs/architecture/ownership.md
2	2	docs/development/node-interface.md
2	2	docs/development/publishing.md
3	3	docs/development/setup-and-testing.md
2	2	docs/development/standardization.md
4	4	docs/development/testing.md
19	5	docs/domains/assets.md
5	3	docs/domains/equipment.md
2	2	docs/domains/node-list.md
7	5	docs/domains/siril.md
27	2	docs/domains/storage.md
1	1	docs/domains/workflow.md
17	7	docs/integrations/mcp.md
3	1	docs/integrations/siril.md
22	22	docs/product/assets/overview.md
25	25	docs/product/extension/overview.md
4	4	docs/product/knowledge/overview.md
1	1	docs/product/memory/overview.md
7	7	docs/product/requirements.md
3	3	docs/product/skills/overview.md
1	1	docs/product/system/overview.md
17	17	docs/product/workflow/overview.md
2	2	"docs/product/场景/AstroPhoto MCP 生命周期.md"
9	30	"docs/product/场景/AstroPhoto 数据目录 生命周期.md"
25	22	"docs/product/场景/素材设备预设与项目.md"
8	12	"docs/product/场景/项目初期.md"
```

归属：只有 5.1 列出的 8 个文件属于本 lane；其余 25 个文件（`docs/README.md`、`docs/api/**`、`docs/architecture/{overview,ownership,diagnostics}.md`、`docs/development/**`、`docs/domains/**`、`docs/integrations/**`、`docs/product/system/overview.md`、`docs/product/场景/**`）的工作树改动来自前序 lane，本 lane 未写入（其中 `docs/architecture/frontend.md` 的前序改动正是本 lane 改写的那一行，改写后已含在本 lane 计数内）。

### 5.4 无暂存文件

`git diff --cached --name-only` 输出为空；本 lane 未执行 `git add`、提交、删除或移动文件。

## 6 未覆盖与限制

1. **只跑了文档门禁**。除 `tests/packaging/test_document_navigation.py`（4 passed）外，未运行 `ruff`、前端构建或其他测试；本次改动为纯 Markdown 链接与文案，未触及 Python/TS 源码。
2. **条目级精度损失**。归档行锚精确到某一 R 条，而 `completed` 日志与活动 Feature 的「当前需求」把 R1–R4/R6 写在同一节的无编号小标题下，`#当前需求` 只能落到段首。受影响最明显的是 `assets/overview.md` 的 16 条（R2/R3 不再分别可点）。`report-04-closeout-arch-http.md` §3.4 已预告该代价并给出补救（在日志「当前需求」下加 `### R1 …` 小标题），但那要改完成日志正文，超出本 lane 授权。
3. **证据强度下降**。`workflow/overview.md` 的 4 条证据链接（`W:16`、`W:22`、`W:26`、`W:45`）现在与需求列指向同一契约段，仅表示「规范条款在此」，不再指向一次性宿主运行记录。`archive/2026-11-27-01-contract-governance/TEST.md` 目前**没有** `completed/` 归档承接（`report-04-closeout-contract.md` §6.2 列为条件性清单），因此 `W:13` 只落到 `docs/development/testing.md#测试分层与验证责任` 的验证层级。
4. **两处报告建议的弱目标**。`E:61`（星空解析）按 `report-04-node-locale.md` §7.2 #11 指向 `docs/integrations/siril.md#siril-软件集成`，该报告自评「弱目标」，拒绝理由正文（决策 28）尚未进 docs；`A:32`–`A:124` 等 R2/R3 链接只到段首（见限制 2）。
5. **文档内仍以文字提到归档**。`docs/product/requirements.md#待核对事项` 第 2 行（旧工作流离线提交）与末行（历史 R16）仍以纯文本描述归档内容，与本次链接清理无耦合；前者的状态与 `phase-04-decisions.md` 第二批第 6 项不一致，属产品页内容问题（§4.1 #1）。本 lane 未改。
6. **活动 Feature 链接的后续迁移**。8 个文件中共 35 条链接落在 `.agents/features/`，其中本 lane 新增 34 条（3 个活动 Feature 共 8 条、3 个完成日志共 26 条；另 1 条为 `requirements.md` 既有的 `2026-12-06_预览倍率与快速预览` 链接）。活动 Feature 日后归档时，这些链接要随 `feature-lifespan` 一起迁移；本 lane 未建立自动校验。
7. **未在浏览器/宿主里预览文档页**。锚点正确性由 slug 复算和目标测试证明，链接文案的可读性只做了逐行静态复核。

# report-02-a5：文档体系重组（docs 体系权责 / 历史文档树 → 现行 docs 迁移）第二轮调查与归档报告

## 0. 报告头

| 项 | 值 |
| --- | --- |
| 角色 | 第二轮只读调查员兼归档执行者（子 Agent，A5 文档体系） |
| 实际模型 | `PI_PROVIDER=opencode-go`，`PI_MODEL=deepseek-v4.1-flash`，`PI_REASONING_LEVEL=high`。**不是**任务假定的「DeepSeek V4.1 High（非 flash）」；本环境可用模型仍为 `deepseek-v4.1-flash` 与 `deepseek-v4-pro`，本轮实际执行 Flash + high，不冒充 |
| 调查日期 | 2026-12-06 |
| git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（`main`，与第一轮相同） |
| 工作树既有改动（**不归因于本轮**） | `D .agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；`?? .agents/features/2026-12-05-01-standardization/`（archive 侧）；`?? .agents/features/archive/completed/`（本轮期间由其他并行子 Agent 建立的 5 个归档，含本报告对应目录）；`?? .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`；`?? .agents/skills/feature-lifespan/` |
| 本轮实际写入 | ①本报告文件（运行器指定路径，仓库内对应位置应为 `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-02-a5-docs-system.md`，由主 Agent 复制）；②`.agents/features/archive/completed/refactor/2026-11-25_文档体系重组/log.md`（新建，133 行）。**未修改** `docs/`、代码、测试、配置、其他归档与 Feature 文件；未执行 git 写操作；未运行 pytest／生成脚本／构建；未删除任何文件 |
| 源目录 | `.agents/features/archive/2026-11-25-05-docs-reorganization/`（8 篇 / 846 行）、`.agents/features/archive/2026-11-28-01-document-contract-governance/`（3 篇 / 98 行） |
| 判定汇总 | A 3 项 / B 3 项（另有 2 项与第一轮 DEC 交叉引用，不重复计）/ C 3 项 / D 5 项；删除候选 11 个文件：完全覆盖 5、部分覆盖 6、无法处置 0 |

## 1. 覆盖与读取清单

### 1.1 必读前置（全部实读）

| 文件 | 读取范围 | 用途 |
| --- | --- | --- |
| `AGENTS.md`（根） | 全文（项目指令） | 写入边界、文档约束 |
| `.agents/skills/feature-lifespan/SKILL.md` | 全文 | 归档状态/工作性质/log 章节/不覆盖规则 |
| `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/log.md` | 全文 | 第二轮授权与已完成范围 |
| `.../guide_prompt-phase-02.md` | 全文 | 本轮任务与交付要求 |
| `.../report-01.md` | 全文 | 统计口径、CON/SUP/DEC 编号 |
| `.../report-01-archive-early.md` | 全文（重点 `:102-117` F5 段） | 第一轮对 11-25-05 的结论（EARLY-47…EARLY-55） |
| `.../report-01-archive-mid.md` | `:155-260`（§4.3、§5、§6） | 第一轮对 11-28-01 的结论（MID-K08/K14） |

### 1.2 源目录（11/11 篇逐字通读）

| 文件 | 行 | 说明 |
| --- | --- | --- |
| `2026-11-25-05-docs-reorganization/PRD.md` | 64 | 3 个 FR 的 AC、细则 1–8、待确认事项、修订历史 |
| `.../DEV.md` | 140 | 6 个 TASK 状态、V1 处置清单（`:94-107`）、审查结论 |
| `.../DEV_LOG.md` | 293 | 18 条实现/决策记录、逐轮变更文件清单、归档决定（`:283-291`） |
| `.../REVIEW.md` | 91 | 三轮审查 10 项发现与复现证据 |
| `.../TEST_PLAN.md` | 143 | TC→需求→测试选择器映射与范围修订 |
| `.../TEST_REPORT.md` | 54 | RUN-chat1-001（`:23`）、RUN-chat1-002（`:48`） |
| `.../CLOSE.md` | 32 | 阶段结论、3 条知识候选、用户选择、归档决定 |
| `.../CONTENT_AUDIT.md` | 29 | 11 组「文档/章节 → 对照依据 → 余项」矩阵 |
| `2026-11-28-01-document-contract-governance/PRD.md` | 18 | R1/R2、重要决策 |
| `.../DEV.md` | 57 | 迁移表（`:28-37`）、未确定事项、最终文档树（`:39-57`） |
| `.../TEST.md` | 23 | 验证清单与实际命令（`:12-22`） |

### 1.3 代码/文档核对（非运行）

| 范围 | 方法 | 深度 |
| --- | --- | --- |
| `docs/**` 全部 49 文件 | 机器清点（路径、行数、类型）＋ 全文相对链接解析 | 49/49 清点；8 篇正文实读（`README.md`、`product/requirements.md`、`api/README.md`、`api/http/README.md`、`api/mcp/README.md`、`development/publishing.md`、`architecture/frontend.md:100-113`、`api/http/routes.md` 与 `api/mcp/equipment.md` 首段）；其余按首行/尺寸/链接核对，**未逐字通读正文** |
| `AGENTS.md`、根 `README.md`、`mcp/README.md`、`benchmark/README.md` | 门禁入口清点与链接扫描 | 按 `tests/packaging/test_document_navigation.py:16-44` 的入口口径 |
| `tests/packaging/test_document_navigation.py` | 全文（77 行） | 门禁范围、退役路径断言 |
| `scripts/render_api_reference.py` | `:1-60`、`:100-125` | 生成物与生成声明 |
| `tests/packaging/test_api_inventory.py` | 测试函数清单（`:15,20,42,85,114,132,143`） | 7 个用例 |
| `astrophoto/database/manager.py` | `:27` | `SCHEMA_REVISION = 1`；`astrophoto/database/` 无 `migrations/` |
| 链接机器扫描 | ①外部指向两源目录的 Markdown 链接 ②`docs/**` 指向 `features/archive/**` 的链接 ③源目录内部断链 | 结果见 §6 |
| `2026-11-28-02-autostretch-node/{PRD,DEV,TEST}.md` 合并段 | 归一同余比对 11-28-01 原文 | 差异仅 `R1/R2 → R4/R5` 与结尾分隔符 |

**未运行**：pytest、`scripts.api_inventory`、`render_api_reference.py`、前端构建、真实宿主、真实 Siril。本文所有「一致／通过」均为静态阅读或机器清点结论。

## 2. 源 → 功能点 → 处置映射

| # | 功能点 | 源（路径:行） | 现行承载 | 分类 | 依据 |
| --- | --- | --- | --- | --- | --- |
| F1 | 文档按领域重组 + 导航（第一版树） | `2026-11-25-05/PRD.md:12-15`；`DEV_LOG.md:12-25` | `docs/README.md:5-16`（后被知识类型重构）；8 个改名目标全在 | **D**（被 F6 取代） | `2026-11-28-01/PRD.md:4,9`；现行 `docs/` 全部为第二版结构 |
| F2 | 接口文档体系：清单/参考页/漂移检查/隔离示例 | `PRD.md:17-36`；`DEV_LOG.md:160,212,243` | `scripts/api_inventory.py`、`scripts/render_api_reference.py`、`docs/api/inventory.json`、`docs/api/**`、`tests/packaging/test_api_inventory.py` | **D**（完成并成为现行机制）＋ **A2**（生成/手写边界未在现行文档声明清单） | 见 §4 A2、§4 D2 |
| F3 | V1 首次交付兼容边界（退役审批/上传/会话/重复入口） | `PRD.md:38-48`；`DEV.md:94-107` | `2026-11-25-06-v1-legacy-remediation` 的 D1–D5；现行无 `migrations/`、`SCHEMA_REVISION=1` | **D**（取代并落地） | `astrophoto/database/manager.py:27`；`astrophoto/database/` 目录清点 |
| F4 | 知识候选 K-chat1-001–003 | `CLOSE.md:15-28` | 目标页刻意不含（`docs/api/README.md`、`docs/development/setup-and-testing.md`） | **D**（明确放弃） | `CLOSE.md:28`「用户决定不写入」 |
| F5 | 三轮独立审查 + 正式 RUN 证据 | `REVIEW.md`（全文）、`TEST_REPORT.md:7-48`、`TEST_PLAN.md` | 部分模式已进现行测试（空对象删除、WAL 重开、`revision` 冲突） | **非 D**：历史证据，保留 | 见 §7 保留理由 |
| F6 | 按知识类型与模块所有权重构 + 迁移表 + 最终文档树 | `2026-11-28-01/PRD.md:7-18`、`DEV.md:26-57` | 现行 `docs/` 树与 `docs/README.md` 权责表；原文另存在 `2026-11-28-02-autostretch-node` 合并段 | **D**（完成；内容重复承载） | `DEV.md:6-7`、`TEST.md:6-10`、`PRD.md:18` |
| F7 | 未确定事项（MCP 输出 Schema 宽泛、Desktop 端口锁、第二物理卷等） | `2026-11-28-01/DEV.md:21-24` | 合并段 `2026-11-28-02/DEV.md:68-72` 保留 | **C 交叉**（现行是否仍成立未复核，见 report-01 ARCH/API 组） | 本节仅登记，不重复第一轮 |
| F8 | `docs` 导航与门禁的现状偏差 | 现行 `docs/README.md:16,26`；`tests/packaging/test_document_navigation.py:46-52` | 无 | **A1/A3** | 见 §4 |

## 3. 重点一：历史文档树 → 现行 `docs` 树的文件级迁移

### 3.1 第一层（2026-11-25-05 `DEV_LOG.md:12-25`，8 改名 + 2 新增）

| 原路径 | 现行路径 | 状态 |
| --- | --- | --- |
| `docs/requirements.md` | `docs/product/requirements.md` | 存在（82 行，L0 页） |
| `docs/architecture.md` | `docs/architecture/overview.md` | 存在（34 行） |
| `docs/equipment.md` | `docs/domains/equipment.md` | 存在（59 行） |
| `docs/local-storage.md` | `docs/domains/storage.md` | 存在（157 行） |
| `docs/siril.md` | `docs/domains/siril.md` | 存在（132 行） |
| `docs/mcp.md` | `docs/integrations/mcp.md` | 存在（29 行） |
| `docs/development.md` | `docs/development/setup-and-testing.md` | 存在（219 行） |
| `docs/publishing.md` | `docs/development/publishing.md` | 存在（36 行） |
| 无 | `docs/README.md`、`docs/domains/assets.md` | 存在（43 / 75 行） |
| 无 | `docs/api/{README.md,inventory.json}`、`docs/api/http/{README,routes}.md`、`docs/api/mcp/{README,connection,equipment,equipment_groups,library,projects,storage}.md`（`DEV_LOG.md:160`） | 除 `mcp/storage.md` 外全部存在；`storage.md` 由 `2026-11-25-07-agent-knowledge-software/DEV_LOG.md:305` 删除 |
| 无 | `docs/api/http/contracts.md`、`docs/api/mcp/contracts.md`、`docs/api/mcp/examples.md`（`DEV_LOG.md:212,243`） | 存在 |
| `docs/api/http/catalog-contracts.md` | `docs/api/http/examples.md` | 改名（`2026-11-28-01/DEV.md:35`）；旧名由 `test_document_navigation.py:63` 断言不存在 |

### 3.2 第二层（2026-11-28-01 `DEV.md:28-37`，按知识类型重分配）

| 迁移表行 | 目标 | 现状 |
| --- | --- | --- |
| 原 `AGENTS.md`、根 `README.md` | 现行 `AGENTS.md`、`README.md`、`docs/README.md` | 全部存在 |
| 原 `DESIGN_SYSTEM.md` | `docs/architecture/frontend.md`；原文 → `archive/2026-11-27-02-frontend-host-alignment/` | 存在；根 `DESIGN_SYSTEM.md` 不存在（`test_document_navigation.py:62` 断言） |
| 原 `architecture/overview` 的阶段内容 | `docs/integrations/comfyui.md`、`docs/architecture/frontend.md`、`docs/domains/workflow.md`、`docs/api/http/contracts.md` | 全部存在 |
| 四份架构调查 | `archive/2026-11-27-01-contract-governance/assets/architecture-investigations/` | 4 篇全在（`boundaries-contracts-assessment`、`document-architecture-agent-context-investigation`、`ownership-contracts-governance`、`review-2026-11-27`） |
| 产品/存储/素材/设备/Siril | `docs/product/requirements.md`、`docs/domains/*`、`docs/domains/workflow.md`、`docs/integrations/siril.md`、`docs/api/http/contracts.md` | 全部存在 |
| HTTP 与 MCP | `docs/api/http/{contracts,examples}.md`、`docs/api/mcp/{contracts,examples}.md`、`docs/api/inventory.json` | 全部存在 |
| 开发、发布 | `docs/development/{setup-and-testing,testing,publishing}.md` | 全部存在 |
| 两项指定 Feature | `archive/2026-11-27-02-frontend-host-alignment/`、`archive/2026-11-27-01-contract-governance/` | 存在；`docs/architecture/*2026-11-27.md` 由 `test_document_navigation.py:64` 断言不存在 |

### 3.3 现行 `docs/` 48 篇的来源分布（机器清点 49 文件 / 10,557 行）

- **32 篇**在 2026-11-28-01 的「最终文档树」（`DEV.md:39-57`）内：`README.md`、`product/requirements.md`、`architecture/{overview,ownership,frontend}.md`、`domains/{storage,assets,equipment,siril,workflow}.md`、`api/README.md`、`api/http/{README,contracts,routes,examples}.md`、`api/mcp/{README,contracts,examples,connection,equipment,equipment_groups,library,projects,canvas,workflow,node}.md`、`integrations/{comfyui,mcp,siril}.md`、`development/{setup-and-testing,testing,publishing}.md`，以及 `api/inventory.json`（非 Markdown）。
- **16 篇为本组源之后的增量**（不在两个源目录的变更或迁移记录内，本轮不归因）：`architecture/{diagnostics,diagram}.md`、`development/{node-interface,standardization}.md`、`domains/node-list.md`、`product/{assets,extension,knowledge,memory,skills,system,workflow}/overview.md`（7 篇）、`product/场景/`（4 篇）。
- 结论：两源目录对现行 `docs` 的贡献已被完整吸收（32 篇的来源链可追溯），增量 16 篇属 2026-12 系列 Feature，不属本组处置范围。

## 4. 重点二：`docs/README.md` 权责边界、L0/L1 分层、生成 vs 手写边界

### 4.1 权责边界（现状事实）

- `docs/README.md:3` 自述范围：「长期知识的入口、文件职责和加载路径；不定义领域行为」，并声明工程规则以 `AGENTS.md` 为准、一次性证据放 `.agents/features/`、「归档材料不自动成为当前设计」。
- `docs/README.md:5-16` 为「知识所有者」表，8 类各给唯一责任与更新条件：产品（L0+L1，`product/requirements.md`）、架构（`architecture/{overview,ownership}.md`）、诊断（`architecture/diagnostics.md`）、前端（`architecture/frontend.md`）、领域（`:30-36` 六篇）、API（`api/README.md`）、集成（`:38-42` 三篇）、开发（`development/{setup-and-testing,testing,publishing}.md`）。
- 与 2026-11-28-01 的映射一致：`2026-11-28-01/DEV.md:8-11`（R1）要求「每份长期文档注明范围、引用与更新条件」，`docs/api/README.md:3`、`docs/api/http/README.md:3`、`docs/api/mcp/README.md:3`、`docs/development/publishing.md:3` 均在首段给出「本文负责 / 不负责」边界，符合。

### 4.2 L0/L1 分层（现状事实）

- L0 定义在 `docs/product/requirements.md:3`：「本页是 L0，负责产品定位、目标用户、整体范围、共同约束、跨模块验收和路线图」；模块入口表 `:32-40` 指向 L1 页。
- L1 结构约定在同一文件 `:28`：按可独立验收行为维护「序号／需求与适用条件／当前实现与限制／状态／需求来源／证据」，编号每章从 1 起。
- 状态四态（已实现／部分实现／规划／待核对）定义在 `:21-26`——对应 2026-11-25-05 `PRD.md:13`（AC-02「区分历史、规划、未验证」）的现行落地。
- 拆分阈值写在同一页 `docs/README.md:22`：「同一模块需求合计不超过 300 行时写在一份 Markdown 中…超过 300 行再按专题拆页」。
- **偏差**：`docs/product/场景/` 4 篇既非 L0 也非 L1（无状态列、无需求编号），未出现在 `docs/README.md` 任何入口；其中 `AstroPhoto MCP 生命周期.md`、`项目初期.md` 在 `docs/**`、`.agents/skills/**`、`AGENTS.md`、`README.md` 内**零入链**（`docs/product/assets/overview.md:5`、`:58` 与 `docs/product/requirements.md:55` 仅引用另两篇）。这与 `docs/README.md:3` 的「入口」职责不一致，归属属 B（交叉第一轮 DEC-03/DEC-12）。

### 4.3 生成 vs 手写边界（现状事实与缺口）

- 生成物由 `scripts/render_api_reference.py` 写出：`docs/api/http/routes.md`（`:58`）与 `docs/api/mcp/<分类>.md`（`:103-122`，8 篇）；清单源为 `docs/api/inventory.json`，由 `scripts/api_inventory.py` 从实际注册提取（`docs/api/README.md:15`）。
- 每个生成页自带来源声明：`docs/api/http/routes.md:3`「本页从实际宿主路由表生成…接口或模型变化时重新提取并渲染本页」；`docs/api/mcp/equipment.md:3` 同义（由 `render_api_reference.py:106-107` 逐页写入）。
- 手写页（`docs/api/README.md`、`docs/api/http/{README,contracts,examples}.md`、`docs/api/mcp/{README,contracts,examples}.md`）**无任何**「本文手写、勿由脚本覆盖」标记，`docs/api/README.md:20-30` 只给出「重新提取 + 渲染 + 漂移测试」命令，未列出「哪些文件由脚本生成」的文件级清单。
- 漂移守护：`tests/packaging/test_api_inventory.py` 现为 7 个用例（`:15` 注册表、`:20` Bundle 条件注册、`:42` Schema 覆盖与引用、`:85` MCP 工具名与输入 Schema、`:114` 渲染包含全部条目、`:132` 渲染最新、`:143` 每个工具示例符合 Schema）。
- 结论：**生成文件的「是生成」有声明，但「哪些文件是生成、哪些是手写」没有单一权威清单**，读者无法从一份文档判断某页可否手改。这正是 2026-11-28-01 `DEV.md:35`（「分类 Schema 和路由通过清单生成」）已定、现行文档未落的结果 → A2。

## 5. A/B/C/D 分类清单

### 5.1 A：已有决定但 `docs` 未同步（3 项）

| ID | 事项 | 决定与时间 | 现状证据（路径:行） | 影响 | 建议 |
| --- | --- | --- | --- | --- | --- |
| **A1** | 发行形态称谓「双包」残留 | MCP 为 Extension 内置单包、共用版本、不单独发布：`docs/development/publishing.md:3`；`2026-11-28-01/DEV.md:35`（MCP 集成只概述进程/发现/部署） | `docs/README.md:16`「双包发布（目标文件 development/publishing.md）」 | 导航条目与目标页自相矛盾；贡献者按标题会认为存在两个包 | 改为「发行与版本」或「Extension 发行」（1 处，低风险）。属第一轮 CON-02 的一个落点，本报告不重复其余 6 处 |
| **A2** | 「生成 vs 手写」无文件级权威清单 | 路由与分类 Schema 由清单生成：`2026-11-28-01/DEV.md:35`；实现 `scripts/render_api_reference.py:58,103-122` | `docs/api/README.md:15-30` 只述清单来源与命令，未列生成物；生成页各自声明（`docs/api/http/routes.md:3`、`docs/api/mcp/equipment.md:3`），手写页无标记 | 读者无法判断某页能否手改；手改生成页会被漂移测试判红（`test_api_inventory.py:132`）而不知原因 | 在 `docs/api/README.md` 增 3-5 行「生成物清单（routes.md + 8 个 mcp/<分类>.md 由脚本生成，其余手写）」；不改脚本（低） |
| **A3** | 导航与 Feature skill 入口未同步（跨代码范围，仅提示） | `AGENTS.md` 与 `docs/README.md:26` 已使用「全局 `feature-lifespan` skill」；`.agents/skills/feature-lifespan/SKILL.md` 存在（untracked） | `docs/README.md:26` 该 skill 无链接（其余 skill 均有，如 `:18` 的 `mcp-develop`）；`tests/packaging/test_document_navigation.py:46-52` 仍断言 `.agents/skills/feature-pipeline/templates/{PRD,DEV,TEST,REVIEW}.md`，而 `.agents/skills/` 现无 `feature-pipeline`（`ls` 实测 7 个目录） | 门禁可能必然失败；导航少一个入口链接 | 属开发/测试子 Agent 范围（`report-02-a11-library-http.md` C-4 已提示）。本组只登记：导航补链接 1 处；断言是否随 skill 取代更新由主 Agent 决定 |

### 5.2 B：确需用户选择（3 项，另有 2 项与本轮 DEC 交叉）

| ID | 问题 | 证据（路径:行） | 影响 | 选项与建议 |
| --- | --- | --- | --- | --- |
| **B1** | 「历史 → 现行」文档迁移映射的长期落点 | 映射仅存于归档：`2026-11-28-01/DEV.md:26-37`、`2026-11-25-05/DEV_LOG.md:12-25`；现行 `docs/README.md` 全文 43 行无迁移沿革 | 重建文档或新增文档时无法从 `docs` 判断「某个旧页/旧知识现在归哪」；本轮及后续归档整理反复回到归档查表 | A 在 `docs/README.md` 增「迁移沿革与权威页」小节（8-12 行，引用两条归档映射，低）；B 新建 `docs/development/document-governance.md`（含权责、生成边界、迁移表，中）；C 仅保留归档（现状，零成本但每次回查）。**建议 A**，理由：`docs/README.md:3` 已自任入口职责，且与 A2 可合并成一段 |
| **B2** | 生成页是否统一加「生成文件，勿手改」头 | 现仅正文首段自然语言声明（`docs/api/http/routes.md:3`、`render_api_reference.py:106-107`）；手写页无标记 | 生成/手写混放同一目录（16 个文件），误改成本为一次漂移测试红灯与人工回改 | A 由 `render_api_reference.py` 统一写入 `<!-- generated -->` 或首行提示（需改脚本 + 重生成 9 页，中）；B 只改文档说明（同 A2，低）；C 不改。**建议 B**：脚本改动会牵连 `test_api_inventory.py:132` 的「渲染最新」比较，收益低于成本 |
| **B3** | 归档链接与行号锚点的长期策略 | `docs/**` 指向 `features/archive/**` 的链接 78 条，其中 77 条使用 `#L<n>`（分布：`product/assets/overview.md` 23、`product/extension/overview.md` 23、`product/workflow/overview.md` 20、`product/skills/overview.md` 5、`product/knowledge/overview.md` 4、`product/requirements.md` 2、`product/memory/overview.md` 1） | 本轮及其它子 Agent 正在把归档移入 `archive/{completed,abandoned,paused}/...`，**任何移动或行号变化都会让这些链接失效**（第一轮已记录 7 条锚点越界）。门禁 `test_document_navigation.py:16-44` 覆盖 `docs/**`，移动归档即可能变红 | A 保留行号锚点，搬迁后批量重写（每次搬迁都要改，成本随归档增长）；B 改为「Feature 目录 + 标题锚点」（一次性改造 77 条，锚点更稳）；C 改为纯文本路径 + 归档索引页（改 78 条，最稳但失去跳转）。**建议 B**，并把「归档目录不得再次搬迁」写进归档约定 |
| 交叉 | 孤儿场景页归属（`AstroPhoto MCP 生命周期.md`、`项目初期.md` 零入链；另 2 篇仅被产品页引用） | `docs/README.md` 无入口；入链见 `docs/product/assets/overview.md:5,58`、`docs/product/requirements.md:55` | 影响 `docs` 导航完整性 | 见第一轮 DEC-12 / DEC-03，本组不重复决策，仅确认现状未变 |
| 交叉 | 场景页与实现相反的三种口径（数据目录搬迁、拍摄预设、预览倍率） | `docs/product/场景/AstroPhoto 数据目录 生命周期.md`、`素材设备预设与项目.md`、`domains/siril.md:106` | 产品页可信度 | 见 CON-01/CON-03/CON-04 与 DEC-01/02/03，本组不重复 |

### 5.3 C：证据不足需继续调查（3 项）

| ID | 待查事项 | 已知证据 | 为何不足 | 建议下一步 |
| --- | --- | --- | --- | --- |
| **C1** | 文档/清单门禁当前是否全绿 | `test_document_navigation.py` 4 个用例（`:16,46,52,68`）、`test_api_inventory.py` 7 个用例（`:15,20,42,85,114,132,143`）；`2026-11-28-01/TEST.md:13-19` 记「4 项 + 6 项通过」 | 未运行 pytest（本轮禁止）；测试数已从 6 增至 7；`:46-52` 断言的 `feature-pipeline` skill 已不存在 | 由主 Agent 授权后运行两条 pytest；若 `:46` 失败，先判定断言与 skill 取代的优先级 |
| **C2** | 清单覆盖率是否仍等于「全部注册」 | `2026-11-28-01/DEV.md:35`「实际 105 个 HTTP 注册全部纳入文档覆盖检查」；第一轮机器核对为 149 条路由 / 73 个分类工具（`report-01.md` §1） | 历史口径与现行规模不在同一数量级；是否每条新路由都有文档条目只能靠 `test_api_inventory.py:15,114` 的运行结果判定 | 运行 `test_api_inventory.py`，并核对 `inventory.json` 与 `docs/api/http/routes.md` 条目数 |
| **C3** | 「不保留向后兼容」的完整处置是否闭环 | `2026-11-25-05/CLOSE.md:11`（当时未成清单）；现行只对 3 类退役路径有断言（`test_document_navigation.py:60-64`）；`2026-11-28-01/PRD.md:10`「不保留旧文档兼容入口」 | 归档指出的通知 API、Siril 标题等代码分支是否有对应断言，本组未静态核对（属代码范围，与 CON-06/CON-20 交叉） | 归入代码/测试子 Agent；本组只确认文档侧退役路径已由测试固定 |

### 5.4 D：已明确完成或已放弃（5 项）

| ID | 事项 | 完成/放弃依据 | 现行验证 |
| --- | --- | --- | --- |
| **D1** | 按知识类型与模块所有权重构长期文档（11-28-01 R1/R2） | `2026-11-28-01/DEV.md:6-7`（R1/R2「已实现」）；`PRD.md:18`（「用户明确授权直接实施并归档」）；`TEST.md:6-10`（5 条验证全部记「通过」） | 现行 `docs/README.md:5-16` 即该版权责表；迁移表 8 行目标准确存在（§3.2） |
| **D2** | 第一版五类文档树（11-25-05 FR-chat1-001） | 产物被 11-28-01 取代：`2026-11-28-01/PRD.md:4`（按知识类型重构、消除阶段材料占位）、`DEV.md:32-36`（原 `architecture/overview`、产品/领域页重新分配） | 8 个改名目标全部存在（§3.1），但结构与权责以 `docs/README.md:5-16` 为准 |
| **D3** | 接口文档体系与漂移机制（FR-chat1-002） | 用户确认需求并要求实施（`PRD.md:17,26,61`）；实施记录 `DEV_LOG.md:160,212,243`；审查后补齐示例（`DEV_LOG.md:236-243`） | `scripts/api_inventory.py`、`scripts/render_api_reference.py`、`docs/api/inventory.json`、`docs/api/**`、`tests/packaging/test_api_inventory.py` 全部在；生成页自带声明（`routes.md:3`）。**注意**：其「已验收」状态未成立（`TEST_REPORT.md:48`「Feature 待用户验收」），本项只判「机制已完成并被后续沿用」 |
| **D4** | V1 首次交付兼容边界（FR-chat1-003） | 被 `2026-11-25-06-v1-legacy-remediation` 的 D1–D5 取代（`PRD.md:21-25`，见第一轮 EARLY-56） | 现行 `astrophoto/database/` 无 `migrations/`，`manager.py:27` `SCHEMA_REVISION = 1`；`docs/api/http/README.md` 末段「已退役路径由宿主返回 404」与之一致 |
| **D5** | 知识候选 K-chat1-001–003 | `CLOSE.md:19-21`（三条均 `Skipped`）、`:28`（「用户决定不写入」） | 两处目标页确实不含对应内容（`docs/api/README.md` 无枚举顺序说明；`docs/development/setup-and-testing.md` 无 Windows 排错段） |

**不作 D 的部分（必须保留）**：11-25-05 自身「尚未完成最终验收」（`CLOSE.md:7`）、完整正式 RUN 未重做、`TASK-chat1-006` 未独立复审（`CLOSE.md:9`）、`TEST_REPORT.md:23,48` 的通过数字未复跑。本报告的 D 判定针对**功能结论与取代关系**，不表示原 Feature 已验收。

## 6. 断链清单（删除或搬迁后）

### 6.1 外部 → 两源目录

| 方向 | 数量 | 结论 |
| --- | --- | --- |
| Markdown 链接指向 `archive/2026-11-25-05-docs-reorganization/**` 或 `archive/2026-11-28-01-document-contract-governance/**` | **0**（全仓 `*.md` 解析 Markdown 链接语法实算） | **删除两源目录不会产生任何 Markdown 断链**，门禁 `test_document_navigation.py` 也不会因此变红 |
| 纯文本（反引号）提及 | 2 处：`.agents/features/archive/2026-11-27-01-contract-governance/assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md:132`（目录树示意）与 `:314`（`archive/2026-11-25-05-docs-reorganization/CLOSE.md`） | 非链接，删除后成为「指向不存在路径的记述」，需在该篇加一句说明或接受历史文本失效 |
| 活动 Feature 报告中的表格文本 | `report-01-archive-early.md:32,102`、`report-01.md:81,127`、`report-01-archive-mid.md:55,77,155,161,241`、`report-01.md:86,137`（均为纯文本或反引号，非链接） | 同上；本轮新增的本报告亦以反引号引用，不构成链接 |

### 6.2 源目录内部既有断链（删除即消失，不新增）

| 文件 | 断链数 | 例子 |
| --- | --- | --- |
| `2026-11-25-05/REVIEW.md` | 11 | `../../../../astrophoto/api/catalog.py#L126` 等（该文件已重构为 `astrophoto/api/routes.py` 体系） |
| `2026-11-25-05/DEV_LOG.md` | 2 | `../../../../astrophoto/api/catalog.py`、`.../api/library.py` |
| `2026-11-25-05/CLOSE.md` | 1 | `../../../skills/feature-pipeline/references/testing.md`（skill 已改为 `feature-lifespan`） |
| `2026-11-28-01/*` | 0 | — |

### 6.3 本轮必须登记的其他断链（**非**本组源，供主 Agent 统筹）

| 位置 | 目标 | 状态 |
| --- | --- | --- |
| `docs/architecture/frontend.md:109` | `.agents/features/2026-12-05-01-standardization/UI.md#2-节点错误与详情` | **已断**：`git status` 显示该 Feature 的 6 个 md 已删除、`archive/2026-12-05-01-standardization/` 为新增目录。修复时应改为 arch 内的最终路径（若该 Feature 继续归档到 `archive/completed/feature/...`，需再跟随一次）。门禁会因此变红（`test_document_navigation.py:16`） |
| `docs/**` → `features/archive/**` | 78 条（77 条 `#L`） | 现在全部可解析；归档目录一经搬迁即失效，见 B3 |
| `tests/packaging/test_document_navigation.py:46-52` | `.agents/skills/feature-pipeline/templates/{PRD,DEV,TEST,REVIEW}.md` | skill 目录已不存在（`ls` 7 个目录中无 `feature-pipeline`）；该断言是否为必然失败点未运行确认，见 A3/C1 |

## 7. 归档摘要（已创建）

| 项 | 内容 |
| --- | --- |
| 路径 | `.agents/features/archive/completed/refactor/2026-11-25_文档体系重组/log.md`（新建，133 行，20,191 字节） |
| 状态判定 | `completed` / `refactor`；依据为取代关系（第一版树 → 知识类型重构 → 现行 `docs/README.md`）与明确放弃（知识候选 3 条），**不是**「原 Feature 已验收」 |
| 章节 | 归档说明（来源与提取范围）、当前状态（状态/范围/实际结果/5 项未完成事项）、当前需求（R1–R5）、方案与决策（11 条，含决定时间与源行号）、验收场景（S1–S6，含验证方式与实际状态）、影响文件（22 行源→目标映射）、关键变化（历史日期与 2026-12-06 归档日期分开标注） |
| 合并依据 | 两来源功能同一（`docs` 长期文档的结构与权责）：11-25-05 建立第一版树与 API 参考机制，11-28-01 按知识类型重构并定权责；`feature-lifespan` 允许「多个旧文件可合并为一个功能」 |
| 未写入 | 原两份目录的任何文件未被改动；`docs/`、代码、测试未改动 |

## 8. 删除候选逐文件判定（供主 Agent 决定，本报告不删除）

| # | 文件（项目相对路径） | 行 | 判定 | 依据与保留原因 |
| --- | --- | --- | --- | --- |
| 1 | `.agents/features/archive/2026-11-25-05-docs-reorganization/PRD.md` | 64 | **完全覆盖** | 3 个 FR 的全部 AC、细则 1–8、待确认事项、7 行修订历史均已映射进归档 log 的「当前需求」「方案与决策 #1–#7」；仅 v1→v2→v3 的版本更替次数本身未保留 |
| 2 | `.../CLOSE.md` | 32 | **完全覆盖** | 5 条阶段结论（含「尚未完成最终验收」）、3 条知识候选与 `Skipped` 决定、归档决定（`:32`）均已在归档 log「当前状态/未完成事项」「方案与决策 #6–#7」再现；内部 1 条断链（feature-pipeline）随删除消失 |
| 3 | `.../DEV.md` | 140 | **部分覆盖**（保留） | 已提取：V1 处置清单 8 行（`:94-107`）、6 个 TASK 状态、审查轮次。**保留原因**：逐 TASK 的「预计 File Path／Local Verification Plan」、TASK-chat1-004 实施顺序 1–6（`:83-93`）、`TASK-chat1-002` 的调查事实（AssetsPanel 标签、EquipmentService 版本语义，`:56-62`）未被完整转录，且是「为什么退役这四个入口」的唯一成文依据 |
| 4 | `.../DEV_LOG.md` | 293 | **部分覆盖**（保留） | 已提取：`:12-25` 的 8 改名（第一层迁移的唯一逐文件记录）、`:160/212/243` 的 API 文件增改、`:283-291` 的归档决定。**保留原因**：18 段逐轮变更清单与每次修复的验证数字是「何版本改了什么」的唯一流水；两处已断源码路径（`api/catalog.py`、`api/library.py`）需保留原文才能追溯当时的重构目标 |
| 5 | `.../REVIEW.md` | 91 | **部分覆盖**（保留） | 已提取：10 项发现的结论与「已修复/待处理」状态。**保留原因**：每项的复现步骤与「参数被接受但未消费 → 必须拒绝」判据（REVIEW-chat2-001-002、REVIEW-chat2-002-001、REVIEW-chat3-001-001）是现行测试（空对象删除、`revision` 冲突）的设计来源，删除后无法还原判据；另有 11 条已断源码链接作为重构前坐标 |
| 6 | `.../TEST_PLAN.md` | 143 | **部分覆盖**（保留） | 已提取：TC-chat1-001…007 与需求的映射关系。**保留原因**：TC→具体测试选择器（`:101-143`）是「哪条需求由哪条用例守」的最早成表，多处选择器名称仍存在于现行测试，是核对覆盖缺口的历史基准 |
| 7 | `.../TEST_REPORT.md` | 54 | **部分覆盖**（保留） | 已提取：239/2 与 309/2 的合计与范围限定。**保留原因**：分项表（存储/HTTP/MCP/前端/vitest 的逐组数字）、SHA-256 稳定性基线与「跳过不计通过」的口径细节只此一份；归档 log 声明未复跑，需原文支撑 |
| 8 | `.../CONTENT_AUDIT.md` | 29 | **部分覆盖**（保留） | 已提取：结论「章节级核对非穷尽实测」。**保留原因**：11 组「文档/章节 → 对照依据文件 → 余项」矩阵是第一批领域页的核对凭证，现行 docs 已多次改写，需原文才能判断某条旧结论当时依据什么 |
| 9 | `.agents/features/archive/2026-11-28-01-document-contract-governance/PRD.md` | 18 | **完全覆盖** | 与 `2026-11-28-02-autostretch-node/PRD.md:26-48` 合并段归一化比对一致（差异仅 `R1/R2 → R4/R5` 与结尾 `---`），含「重要决策」`:44-46` |
| 10 | `.../DEV.md` | 57 | **完全覆盖** | 同上，对应 `2026-11-28-02-autostretch-node/DEV.md:40-102`；迁移表、未确定事项、最终文档树、知识与迁移核对全在合并段内 |
| 11 | `.../TEST.md` | 23 | **完全覆盖** | 同上，对应 `2026-11-28-02-autostretch-node/TEST.md:76-104`；5 条验证行、命令、边界均逐字保留 |
| — | `.agents/features/archive/completed/refactor/2026-11-25_文档体系重组/log.md` | 133 | **本轮新增，不可删** | 本报告对应归档；删除条件不适用 |

**删除前提（若主 Agent 决定执行）**：① 11-28-01 三份的删除依赖「合并段被视为正式承载」——建议同时在 `2026-11-28-02-autostretch-node/` 的相关段加一句「原文逐字保留于此」，否则删除后原文只剩一份且嵌在另一 Feature 内；② 11-25-05 的 6 篇「部分覆盖」文件不建议删除；③ 删除前确认 §6.1 的 0 条链接结论仍成立（即后续子 Agent 未新增指向这两目录的链接）。

## 9. 未覆盖项

1. **未运行** pytest、`scripts.api_inventory`、`render_api_reference.py`、前端构建、真实宿主、真实 Siril；所有「通过／一致」为静态阅读或机器清点。
2. `docs/**` 正文未逐篇通读：实读 8 篇（其中 3 篇为部分），其余 40 篇仅按路径/行数/首段/链接核对；生成页（`routes.md`、`api/mcp/<分类>.md`）正文语义未读。
3. 未核对 `docs/api/inventory.json`（25,047 行）的约束值，也未重算 149/73 计数；引用第一轮数据。
4. 未逐字比对 11-28-01 与合并段以外的副本（例如 `report-01-archive-mid.md` 的转述）；仅对三份文件做归一化文本比较。
5. `REVIEW.md`/`TEST_PLAN.md` 中的测试选择器是否仍存在只做了抽样（如 `test_copy_preview_snapshot_and_reference_independent_identity`、`test_v1_reopens_with_schema_only_in_committed_wal` 未逐一检索）。
6. `.agents/skills/` 重组（`feature-pipeline` → `feature-lifespan`）的决策归属未查证（属代码/工程范围，`report-02-a11-library-http.md` C-4 已提示）。
7. 未做任何产品判断：场景页归属（DEC-03/DEC-12）、预览倍率（DEC-01）、MCP 称谓其余 6 处（CON-02）仍为并列项。
8. 未验证用户对归档结果的验收；本轮只完成整理与提取。

SELFAUDIT: 实读 11/11 篇源文件 + 7 篇必读前置（含 report-01.md 全文）；报告已落盘 243 行（运行器指定路径，稍后由主 Agent 复制为仓库内 report-02-a5-docs-system.md）；归档目录已创建 `.agents/features/archive/completed/refactor/2026-11-25_文档体系重组/log.md`（133 行）；A=3、B=3（另 2 项交叉引用）、C=3、D=5；删除候选 11 个文件：完全覆盖 5、部分覆盖 6、无法处置 0；未覆盖：未运行测试/生成脚本、docs 40 篇未逐字通读、inventory.json 约束值未核、skill 重组归属未查、无产品裁决。
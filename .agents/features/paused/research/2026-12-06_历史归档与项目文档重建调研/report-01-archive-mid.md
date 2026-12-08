# 历史归档与项目文档重建调研 — 中段 6 个 Feature 报告（report-01-archive-mid）

## 0. 元信息与模型披露

- 实际模型：`PI_PROVIDER=opencode-go`、`PI_MODEL=deepseek-v4.1-flash`、`PI_REASONING_LEVEL=high`。
- **不是 DeepSeek V4.1 High**：本次运行使用 `deepseek-v4.1-flash`（推理等级 high）。按任务要求如实披露，不冒充其他模型。
- 基线：`HEAD = d9807baf1a09e4c316ec3960fd224b04959b9551`（`Update AstroPhoto workspace`），分支 `main`，调查日期 2026-12-06。
- 工作树状态：存在他人改动（`git status` 显示 `2026-12-05-01-standardization` 的 7 个 md 被删除并出现在 `archive/`、新增本 Feature 目录与 `.agents/skills/feature-lifespan/`）。这些改动不属于本次调查，未修改、未归因、未回滚。
- 本报告是只读调查产物。未运行测试、未构建、未执行 git 写操作；所有命令为 `ls/find/grep/rg/cat/sed/wc/python -c`（仅读取本地文件、解析 JSON 计数）。
- 无 `.codegraph/`，全部检索使用 `rg` 与逐文件读取。
- 唯一写入：本报告文件（输出路径由运行环境指定为 `.../subagent-artifacts/outputs/d247dcdb-.../task-2.md`）。任务文本中提到的 `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-01-archive-mid.md` 未创建；该目录当前只有 `guide_prompt.md`、`log.md`（已确认不存在同名报告，若需在仓库内落盘请由主 Agent 迁移本文件，本报告不越权写入仓库）。

## 1. 执行摘要

1. 分工范围共 **30 个 Markdown 文件、约 7453 行**，另有 **4 个 PNG 证据**。30 个 md 已全部通读（含最大者 `2026-11-28-02-autostretch-node/GOAL.md` 2430 行）；4 个 PNG 只清点，未看图（二进制）。
2. 高价值知识集中在三处：契约治理的 4 篇架构调查（合计 1580 行，含 B/D/C/P/G 四套编号体系）、Siril 节点业务化的 `GOAL.md`（S01–S66 候选规格 + 去留评审 + 未成规格命令复核）、节点本地化后续的 `COMMANDS.md`（126 条命令逐条归并结论）与 `DECISIONS.md`（47 条产品取舍）。
3. 归档的**代码路径大面积失效**：`astrophoto/bootstrap.py`、`astrophoto/bundles.py`、`astrophoto/api/{catalog,canvas,node_tuning,library}.py`、`assets/imports.py`(单文件)、`extension/siril/{background,calibration,saturation,…}.py` 等已迁到 `astrophoto/host/`、`astrophoto/app.py`、`astrophoto/workflow/`、`assets/*/` 子包、`extension/siril/nodes/`。归档中的行号引用不可直接复用。
4. 归档中的多项「待治理」结论**已在现行代码中闭合**：Bundle 可选预览与 shutdown 已显式声明（`astrophoto/host/bundles.py:16-35`）；HTTP 通用处理器不再把内部异常归责为 `INVALID_REQUEST`（`astrophoto/api/dispatch.py:203-217`）；业务规则已下沉到领域包的 `routes.py`＋用例（`docs/architecture/ownership.md:9-30`）。
5. 归档中的**绘图板节点（G-04 全部内容）已从代码中消失**（`nodes/` 现仅 `collect_result.py`、`registry.py`、`scientific.py`），但其遗留物仍存在于 README、开发文档、测试 fixture；相关用户确认方案已无实现载体。
6. 计数类结论已变化：归档记「105 个 HTTP 定义 / 66·65·2 个 MCP 工具 / 160 个命令节点」，现行清单为 **149 个 HTTP 定义 / 73 个 MCP 工具（仅 local 模式）/ 66 个 Siril 业务节点 + 201 条命令表**（`docs/api/inventory.json`、`extension/siril/registry.py:87,91-93`、`tests/nodes/test_registration.py:143`）。任何直接引用归档计数的文档都需重算。
7. 发现 9 项具体差异（`MID-C01`–`MID-C09`），其中 2 项为文档与代码不一致（绘图板残留、Siril 预览倍率档位），1 项为文档内部不一致（Siril 预览倍率），其余为「归档结论 vs 现行实现」的历史性偏差。均未裁决产品行为。
8. Siril 节点分类与本地化四条链路（`registry.py` → `command_presentation.PUBLIC_WORKFLOW_GROUPS` → `locales/zh/nodeDefs.json` → `docs/domains/{siril,node-list}.md`）当前**互相一致**：16 个分组、66 个节点、71 条中文定义（66 + 5 个公用节点）、中英 `siril.json` 各 145 键。

## 2. 基线与方法

### 2.1 证据类别（全报告统一使用）

- **【用户已确认需求】**：Feature 文档中以「用户确认 / @chat1 已确认 / 用户决定」记录的方案。
- **【文档主张】**：现行 `docs/`、`AGENTS.md`、`.agents/skills/` 的陈述。
- **【历史决策】**：归档 Feature 中已执行并记录为完成/采用的决定。
- **【代码实际行为】**：当前工作树源码可验证的行为。
- **【测试覆盖】**：现有测试断言所固定的契约。
- **【推断】**：由上述证据推导、未直接验证的结论。
- **待核实**：证据互相矛盾或不足以判定，不裁决产品行为。

### 2.2 不把归档当现行设计

- 归档 Feature 一律按历史材料处理。`2026-11-27-01-contract-governance/DEV.md:560-562`、`2026-11-27-02-frontend-host-alignment/DEV.md:81-83` 自身写明「归档不表示已完成或通过」。
- 代码现状同样不视为目标需求：本报告只在需要判定「归档结论是否仍成立」时引用代码。

### 2.3 覆盖三层次定义

- **清点**：`find` 全量列出、统计行数/文件类型，确认总数与未读项。
- **通读**：逐文件完整读取正文（非抽样跳读）。
- **代码核对**：对指定四类主题，打开现行 `docs/` 与源码，给出路径＋行号。

## 3. 覆盖统计与清单

### 3.1 统计

| Feature | md 文件 | 行数 | 二进制 | 通读 |
| --- | --- | --- | --- | --- |
| 2026-11-27-01-contract-governance | 7 | 2815 | 4 PNG | 全部 |
| 2026-11-27-02-frontend-host-alignment | 4 | 280 | 0 | 全部 |
| 2026-11-28-01-document-contract-governance | 3 | 98 | 0 | 全部 |
| 2026-11-28-02-autostretch-node | 7 | 3619 | 0 | 全部 |
| 2026-11-28-03-asset-node-simplification | 3 | 29 | 0 | 全部 |
| 2026-11-29-01-node-localization-follow-up | 5 | 612 | 0 | 全部 |
| **合计** | **29 个有内容 md**（+1 个 `assets/DESIGN_SYSTEM.md` 计入 F2） | **≈7453** | **4 PNG** | 30/30 |

### 3.2 文件清单（路径相对 `.agents/features/archive/`）

| 文件 | 行数 | 性质 |
| --- | --- | --- |
| `2026-11-27-01-contract-governance/PRD.md` | 33 | 需求 + 8 条用户确认条目 |
| `…-01-contract-governance/DEV.md` | 562 | 逐增量实施记录 + 验收复核表 |
| `…-01-contract-governance/TEST.md` | 640 | 逐轮测试记录 |
| `…-01-contract-governance/assets/architecture-investigations/review-2026-11-27.md` | 423 | 架构现状报告 |
| `…/boundaries-contracts-assessment-2026-11-27.md` | 254 | 边界/契约/防御性编程专项 |
| `…/ownership-contracts-governance-2026-11-27.md` | 564 | 职责/目标契约/治理单元 |
| `…/document-architecture-agent-context-investigation-2026-11-27.md` | 339 | 文档架构与 Agent 加载 |
| `…-01-contract-governance/assets/{task-binding,darwing-…}.png` | 4 个 | 截图证据（未查看） |
| `2026-11-27-02-frontend-host-alignment/PRD.md` | 15 | R1–R29 概要 |
| `…/DEV.md` | 83 | R2–R29 实施记录 + 保留依据 |
| `…/TEST.md` | 93 | 逐 R 的真实宿主验收 |
| `…/assets/DESIGN_SYSTEM.md` | 89 | 迁移前的前端设计规范全文 |
| `2026-11-28-01-document-contract-governance/{PRD,DEV,TEST}.md` | 57/18/23 | 文档重构的迁移映射 |
| `2026-11-28-02-autostretch-node/PRD.md` | 178 | R1–R37（含合并来源） |
| `…/DEV.md` | 251 | 实施记录（含合并来源） |
| `…/GOAL.md` | 2430 | Siril 1.4.5 节点探查与设计（S01–S66） |
| `…/SIRIL-NODE-INVENTORY.md` | 264 | 160 命令节点的注册现状 |
| `…/SIRIL-CLI-AUDIT.md` | 170 | 164 条命令覆盖状态 |
| `…/SIRIL-CALIBRATION-PROPOSAL.md` | 36 | 校准/坏像素节点草案 |
| `…/TEST.md` | 290 | 逐 R 验证记录 |
| `2026-11-28-03-asset-node-simplification/{PRD,DEV,TEST}.md` | 10/11/8 | 素材节点精简（已被合并） |
| `2026-11-29-01-node-localization-follow-up/PRD.md` | 98 | R1–R15 |
| `…/DEV.md` | 160 | 实施 + 代理分工 |
| `…/TEST.md` | 171 | 验证记录 |
| `…/DECISIONS.md` | 51 | 47 条产品取舍 |
| `…/COMMANDS.md` | 132 | 126 条命令归并结论 |

### 3.3 代码核对锚点（本次实际打开）

| 主题 | 现行文件（行号） |
| --- | --- |
| 契约/职责 | `docs/architecture/ownership.md:9-45`、`astrophoto/host/bundles.py:16-35`、`astrophoto/api/dispatch.py:87-104,203-217` |
| 前端宿主 | `docs/architecture/frontend.md:9,17,27-73,83-90,109`、`frontend/src/styles/theme.css:3-7,17,26,37`、`frontend/package.json`（design-system 1.2.0）、`frontend/src/vendor/comfyui/` |
| Siril 节点 | `docs/domains/siril.md:13-20,31,46,51,53,66,106,118-132`、`docs/domains/node-list.md:7-159`、`docs/domains/workflow.md:6-12,16-24,29-35`、`extension/siril/registry.py:87,91-93`、`extension/siril/command_presentation.py:306-359`、`astrophoto/storage/node_results.py:1-60,179-191,291-296`、`tests/nodes/test_registration.py:8-15,134-205` |
| 本地化 | `locales/zh/nodeDefs.json`（71 键）、`locales/{en,zh}/main.json`、`extension/siril/frontend/locales/{en,zh}/siril.json`（各 145 键）、`frontend/src/i18n/nodeDefinitions.ts`、`frontend/src/i18n/locales/{zh,en}/sidebar.json:737-739`、`scripts/siril_locales.py`、`.agents/skills/node-develop/references/node-localization.md:21-23,36,51` |
| 清单计数 | `docs/api/inventory.json`（149 HTTP / 73 MCP local） |
| 已消失能力 | `nodes/`（仅 `collect_result.py`、`registry.py`、`scientific.py`）、`frontend/src/features/`（无 `drawing/`）、`README.md:58`、`docs/development/setup-and-testing.md:11` |

## 4. 逐 Feature 提取

### 4.1 F1 `2026-11-27-01-contract-governance`（契约驱动的架构与代码治理）

**专题**：以 G-01–G-11 治理单元划分的全项目契约治理；4 篇调查分别做架构现状、边界与防御性编程、职责与目标契约、文档与 Agent 知识加载。

**结构与事实**
- 【用户已确认需求】8 条可见行为方案（`PRD.md:12-28`）：任务栏首次读取失败、Siril 参数无效保留画布值并停止预览、未知异常文案、节点定义部分无效、受管删除未确认、清理未完成、预览缺失、存储状态页计数、会话结果清理失败；另有直传/路径导入部分完成（`PRD.md:33`）。
- 【历史决策】范围裁剪：G-09 与 Siril、ComfyUI Node 专属治理暂缓，G-10/G-11 不属默认范围（`PRD.md:4,31`；`DEV.md:146-148`）。
- 【历史决策】验收表最终状态：G-01–G-08 「开发中」、G-09「暂缓」（`DEV.md:192-206`）；`DEV.md:206` 记录真实宿主停止曾因未保存工作流被自动审批拒绝。
- 【测试覆盖】`TEST.md:6-9` 明示「真实 ComfyUI 宿主、Siril 和跨盘恢复尚未验证」；`TEST.md:12-15` 首轮记录为「通过：…」但明确「未在最终工作树完整重跑」。

**长期价值（建议迁移/保留）**
- 职责矩阵与数据所有权矩阵（`boundaries-…:33-62`）：模块职责、非职责、数据权威源、一致性责任；对应 `docs/architecture/ownership.md` 现有 `9-37` 行，但归档版本更细（逐状态写入者/读取者）。
- 信任边界与校验链（`boundaries-…:142-162`）：哪些重复校验是「跨信任边界/跨时间点」而非冗余；这条方法直接支撑 `docs/architecture/ownership.md:39-45` 的现有措辞，但归档给出了逐边界表格。
- 防御性编程清单 D-01–D-14（`boundaries-…:181-198`）与 P-01–P-37（`ownership-…:274-315`）：每条含「保留理由 / 替换方向 / 可信度 / 覆盖」，是判断「该删还是该留」的现成判据。
- 接口契约矩阵 C-01–C-15（`ownership-…:197-213`）与目标能力建议 5.1（`188-193`）：missing/null/opaque cursor/partial/unconfirmed 的跨语言语义清单。
- 治理单元 G-01–G-11 的「目标/保留/接口/测试/前置验收」结构（`ownership-…:397-477`）与阶段优先级（`479-488`）。
- 10 条建议写入长期文档的工程规范（`ownership-…:490-504`）：组合根持有装配与关闭、每项状态记录所有权与失效条件、接口写明 missing/null/default、边界解析＋使用时复验、错误/恢复分层、文件与 DB 不假定共同事务、宿主私有细节限版本、变更影响双向追踪、每条不变量至少一个跨边界测试、治理评审不按计数一刀切。**这是本 Feature 最高密度可迁移内容**，与现行 `AGENTS.md` 的「State Ownership / Interface Contracts」章节高度同源。
- 待决策清单（`ownership-…:537-551`）：10 项产品/技术取舍与「是否阻塞」判定。
- 文档权威映射（`document-architecture-…:198-217`）与加载风险（`277-284`）：与现行 `docs/README.md`「知识所有者 / 按任务加载」一致，可作为其历史依据。

**已完成闭合（归档结论 → 现行代码）**
- B-01/P-04（Bundle 未声明 previews/shutdown）：`astrophoto/host/bundles.py:16-35` 现声明 `PreviewCapability` 协议与 `previews: PreviewCapability | None`、`shutdown()`；`docs/integrations/comfyui.md:9` 同步描述。
- D-01/P-01（内部异常被归责为 INVALID_REQUEST）：`astrophoto/api/dispatch.py:103-104` 仅在 JSON 解码处转 `INVALID_REQUEST`；`203-217` 未知异常记录堆栈后返回 `INTERNAL_STORAGE_ERROR`。
- B-02/G-05（业务规则穿过 HTTP 层）：`docs/architecture/ownership.md:26-30` 与代码结构（`astrophoto/assets/*/routes.py`、`equipment/*`）显示规则已下沉，`astrophoto/api/` 仅 `contract/dispatch/errors/routes/security` 5 个模块。
- B-03（AGENTS 称画布桥接仍规划）：现行 `AGENTS.md`（custom_nodes 级）无此陈述，功能已实现并改写。

**已过期/不再成立**
- 全部指向 `astrophoto/bootstrap.py`、`astrophoto/bundles.py`、`astrophoto/api/catalog.py`、`astrophoto/api/canvas.py`、`astrophoto/api/node_tuning.py`、`astrophoto/api/library.py`、`assets/imports.py`、`storage/runtime.py`（作为跨域定位器）的路径与行号——文件已移动或职责已拆分。
- 计数「105 个 HTTP 注册定义、66/65/2 个 MCP 工具、160+3+1 个节点」（`review-…:201`、`ownership-…:60-66`、`SIRIL-NODE-INVENTORY.md:9`）已被 149/73/66 取代。
- C-01（`external_path`/`relative_path`/`file_path` 回退）与 C-02（equipment `next` 为 UUID）：现行资产位置模型改用紧凑列 `n`（`astrophoto/assets/**`，如 `direct_imports/service.py` 的 `data["n"]`），MCP 分页改用 `next_n`/`n` 短句柄（`mcp/src/astrophoto_mcp/protocol/pagination.py`），旧字段名不存在。

**与现行文档的一致性（核对结果）**
- 契约治理类：`docs/architecture/ownership.md` 保留了归档的「提供方/责任/消费者」结构，但压缩为 8 行模块表；归档的逐项失效条件、异常责任细分未迁移（属可提取缺口）。
- 证据等级：归档全部标注「源码/注入/抽样测试」范围，与 `docs/README.md`「源码描述实际实现，测试验证选定契约」一致。

### 4.2 F2 `2026-11-27-02-frontend-host-alignment`（前端宿主能力对齐）

**专题**：用已安装设计系统组件替换自研外观，保留业务语义；R2–R29 逐界面替换并做真实宿主视觉验收。

**长期价值**
- 【历史决策】复用边界清单（`DEV.md:47-55`）：哪些必须保留原生/自研（资源树行、拖放柄、导入类型卡、折叠触发器、绘图色块与带标签 range、比较擦除手柄、非模态对话框、vendor 单选适配）。这是「不是所有控件都该换」的判据。
- 【历史决策】Tree 不可直接替换的理由（`DEV.md:55`）：设计系统 1.2.0 `TreeItem` 固定生成树结构与折叠按钮，不支持双击进入/右键/拖放/行内编辑/异步分页。此结论在节点目录改 Tree（R29）时被部分推翻：节点目录**改用** Tree（`DEV.md:79`），项目树**保留**自研行。
- 【历史决策】Slider 不可替换（`DEV.md:75`）：设计系统 1.2.0 `Slider` 无公开 thumb 插槽或无障碍名，把 `aria-label` 传给组件后 `role=slider` 的 thumb 未获得名称。
- 【历史决策】Splitter 可替换（`DEV.md:61`）：`SplitterGroup/Panel/ResizeHandle` 替换自研 `PanelDivider`，保留 40–80%/15–75%/键盘步长 3。
- 【历史决策】vendor 单选适配的理由与来源（`DEV.md:51`、`DESIGN_SYSTEM.md:54`）：设计系统 1.2.0 无单项 `disabled`，设备历史值需要，故用 Frontend 1.59.1 适配版并记录许可证与修改。
- 主题变量映射（`DESIGN_SYSTEM.md:59-76`）：`--ap-*` → 宿主语义变量，明确「旧别名」清单。
- 验收方法（`TEST.md:3-91`）：逐 R 记录「typecheck/build/组件测试数 + 真实隔离宿主 + 主题语言画布模式 + 截图名」，并区分「模拟数据」与「真实软件」。这是本项目视觉验收的证据格式范本。

**已过期/不再成立**
- 目标版本组合「ComfyUI 0.46.0 / Frontend 1.59.6 / 设计系统 1.2.0」（`DEV.md:3`、`DESIGN_SYSTEM.md:7`）：设计系统版本仍为 1.2.0（`frontend/package.json` 依赖 `@comfyorg/design-system: 1.2.0`，核对一致）；但 **R7 绘图节点画笔/清除**、**R6 比较面板部分项**中与绘图板相关的内容已无实现。
- `DESIGN_SYSTEM.md` 全文已被 `docs/architecture/frontend.md` 取代（迁移事实见 `2026-11-28-01-document-contract-governance/DEV.md:17,31`）：归档版第 25 行 `features/library/components/equipmentFields.tsx`、第 55 行 `features/library/components/DetailAccordion.tsx` 在现行文档已更新为 `features/equipment/components/equipmentFields.tsx`（`frontend.md:43`）与 `shared/DetailAccordion.tsx`（`frontend.md:73`）。

**与现行文档的一致性**
- `docs/architecture/frontend.md:27-73` 的组件表是 `DESIGN_SYSTEM.md:9-55` 的现行版本，逐行可对应；新增行（数据目录搬迁 `frontend.md:53`、节点错误详情 `frontend.md:69`、节点预览取消 `frontend.md:68`）来自 2026-12 之后的 Feature。
- 归档 `DESIGN_SYSTEM.md:47`（绘图节点工具栏）与 `:52`（节点目录 Tree）中，前者已从现行文档删除，后者保留（`frontend.md:70`）。

### 4.3 F3 `2026-11-28-01-document-contract-governance`（文档体系与契约治理）

**专题**：按知识类型重构 `docs/`，建立唯一权威来源，归档阶段性材料。

**长期价值（唯一且最关键）**
- 迁移映射表（`DEV.md:26-37`）：原 AGENTS/README、原 DESIGN_SYSTEM、原 architecture/overview、4 篇架构调查、产品/存储/素材/设备/Siril、HTTP 与 MCP、开发与发布的**逐项去向**。这是判断「某条历史知识现在应该在哪一页」的权威索引。
- 最终文档树（`DEV.md:39-57`）：与现行 `docs/` 目录基本一致（现行新增 `architecture/{diagnostics,diagram}.md`、`development/{node-interface,standardization}.md`、`product/{assets,extension,knowledge,memory,skills,system,workflow}`、`domains/node-list.md`、`api/http/examples.md`）。
- 未确定事项（`DEV.md:21-24`）：MCP 输出 Schema 多为宽泛 object、Desktop 端口锁/真实第二物理卷/跨平台强杀未验证、原产品待调研项（PixInsight、科学类型、观测地、sqlite-vec、多用户隔离）。
- 【测试覆盖】`TEST.md:6-22`：`test_document_navigation.py` 4 项、`test_api_inventory.py` 6 项、清单重提取、Ruff、包过滤；边界「未运行全量业务/真实宿主」。

**风险提示（对后续文档重建直接相关）**
- 该 Feature 的**权威性依赖当时的工作树**。其「最终文档树」已被后续 2026-12 系列 Feature 扩展，不能作为目标结构照搬；迁移映射仍有效。

### 4.4 F4 `2026-11-28-02-autostretch-node`（AutoStretch 精简 + Siril 节点业务化）

**专题**：AutoStretch 先做「内容精简」，随后扩张为 Siril 1.4.5 全量节点业务化（R8–R37），并把 CLI 能力盘点固化为 GOAL/SIRIL-* 三份文档。

**长期价值**
- 【用户已确认需求】R2 阴影裁剪无数值上下限、R3 节点只维护当前 FITS+PNG、R16/R19 结果目录、R18 子帧组存储规则、R23 结果缓存生命周期、R26 校准合并、R34 结果预览、R36 旋转与双层预览结构（`PRD.md:14-175`）。
- 【用户已确认需求】节点开发流程规则（`PRD.md:105-109`）：从业务能力到节点的流程沉淀为 Skill；新节点先提交「职责/输入输出/参数/界面/内部业务/宿主执行影响/验证方案」并经用户确认；区分「用户配置/内部管理/暂不提供/待确认」；端口按「用途 · 路径类型」命名。
- 【历史决策】`GOAL.md:14-24` 的公用约定（草图为示意、CLI 位置参数与序列由适配器管理、批量必须用原生命令、显示转换只留预览、验证条件未证实不推定为契约）——这是「节点设计规格」的写作模板。
- 【历史决策】`GOAL.md:40-109` 的 S09–S66 去留评审（保留/合入/内用/暂缓 + 首版范围 + 最小专项验收）：四种去留语义＋恢复条件，适用于任何「候选能力清单」决策。
- 【历史决策】`GOAL.md:110-134` 未独立成规格的命令复核（`bg`/`bgnoise` 不可推断等价、`stackall` 依赖多序列目录、`catsearch` 会写用户星表、`mirrorx_single` 原地覆盖等）。
- 【历史决策】`SIRIL-CLI-AUDIT.md`：164 条命令的覆盖状态（已有/待核查），并明确「待核查不表示应独立发布」。
- 【历史决策】`SIRIL-CALIBRATION-PROPOSAL.md`：合并单张与批量的判据、坏像素阈值为 CLI 必填且不得自造上下限。
- 【测试覆盖】真实 Siril 1.4.5 单点验证（`TEST.md:250-290`）：注册/目录/翻译一致性、`scripts.check_node <id>`、8188 重启后核对、真实合成 FITS。

**已过期/被后续决策替代**
- R16「移除结果版本 UUID 目录，直接保存当前 result.fit/preview.png」（`PRD.md:92`）已被 R19「复用通用节点结果目录，按端口组织产物」（`PRD.md:104`）更新；现行实现为 `versions/<版本>/`（`astrophoto/storage/node_results.py:179,191,235`），并与 `docs/domains/siril.md:66`、`docs/domains/workflow.md:35` 一致。**结论：R16 是历史中间态，不可作为现行契约引用。**
- `SIRIL-NODE-INVENTORY.md`（160 命令节点 + 1 业务节点）与 9 节点时期（R31/R32）均已被 66 业务节点取代。
- `DEV.md:122` 等对 `extension/siril/{node,commands}.py` 的引用仍部分有效（`node.py`、`commands.py` 存在），但业务节点实现已全部迁入 `extension/siril/nodes/`（66 个模块）。

**与现行代码/文档的一致性**
- 节点分类：`GOAL.md:25-39`（审核主题导航）→ 现行为 `extension/siril/command_presentation.py:341-359` 的 `PUBLIC_WORKFLOW_GROUPS`（16 组，含 `06 Output`），与 `docs/domains/node-list.md:19-159` 的 16 个小节标题逐字对应。
- 命令表规模：`tests/nodes/test_registration.py:143` 断言 `len(COMMANDS) == 201`，与 F1 调查报告「201 项命令表」（`review-2026-11-27.md:201`）一致。
- 沟槽：`GOAL.md` 中 66 个规格只有 S01–S08 有用户确认（`GOAL.md:16`），而现行已注册 66 个**不同粒度**的业务节点（多对多，不是 S01–S66 的一一落地）。

### 4.5 F5 `2026-11-28-03-asset-node-simplification`（素材节点精简）

**专题**：去掉文件/文件夹/整理节点的手动路径入口与说明。

**长期价值**
- 【用户已确认需求】`PRD.md:8-10`：保留素材选择、路径展示、浏览按钮；选择窗口失败提示重试；整理节点说明精简。
- 【历史决策】`DEV.md:11` 的改动面（`frontend/src/host/fitsSource.tsx`、i18n、`SourceSync.test.ts`、`docs/domains/siril.md`）。

**过期/被替代**
- 整份 Feature 已被合并进 `2026-11-28-02-autostretch-node`（见后者 `PRD.md:50-68` 的「合并来源」段），原文仅 29 行，独立价值低。
- IMPORTANT：本 Feature 中「移除手动路径入口」在后续被反向调整——现行 `docs/domains/siril.md`／`frontend.md` 仍描述来源节点提供「手动路径」与素材双入口（`frontend.md:64`「以项目单选适配、设计系统 Input 和 Button 呈现异步素材及路径」；`TEST.md` 记录 R8 追加「手动路径 Enter 更新 Widget 值」）。**待核实**：功能上是「手动路径仍在」，说明本条历史决策被后续 R8/F2 覆盖或重新引入。

### 4.6 F6 `2026-11-29-01-node-localization-follow-up`（节点双语适配后续 + CLI 范围开发）

**专题**：延续 R37 的双语验收；在此基础上完成 R14「按 CLI 顺序处理 seqccm→seqfind_cosme_cfa 的全部命令」与 R15「按处理阶段分类」。

**长期价值（本次调查中最可直接复用的产品决策源）**
- `DECISIONS.md:5-51`：47 条编号取舍，每条给出「采用项 + 替代项 + 差异后果」。例：
  - `5` Asinh 不暴露 rescale；偏移上界取 float32 不舍入到 1；强度 10 是项目初值。
  - `20` 批量反卷积要求固定 PSF 快照；SB/Wiener 单图可盲估；`-loadpsf` 核尺寸风险。
  - `32`/`38` 导出使用宿主持久 output 目录、唯一文件名、`STRING` 路径、FITS 初始且不自动拉伸；JXL 质量在目标版本不生效故不暴露。
  - `41` 高斯 σ=1、RL 梯度步长 0.0003（源码默认而非帮助文本 0.0005）。
  - `46` synthstar 独立输出星点蒙版；unclipstars 任一通道检测失败即拒绝。
- `COMMANDS.md:5-132`：126 条命令逐条「处理结果」标签（含「暂不公开：理由」），是 `GOAL.md` 去留评审的最终定稿版；两条文档冲突时 `COMMANDS.md` 更新更晚（`DEV.md:123` 明示）。
- 【用户已确认需求】`PRD.md:84-98`（R14/R15）：CLI 范围顺序、已确认的颜色矩阵/通道拆分方案、CFA 身份配对、SPCC 光谱数据库、星空解析离线安全限制、预览失效与清理后才替换、SB 非有限值拒绝发布、66 节点六阶段分类。
- `DEV.md:79` CFA 身份协议（UUID + 分支 + SHA-256 目录清单，按身份而非序号配对）——与 `docs/domains/workflow.md:31-33` 现行描述一致。
- `DEV.md:119,128,132` Windows 本地 Astrometry.net 因固定 Bash 脚本与路径展开风险被显式拒绝——安全决策，建议长期保留。

**内部问题（不裁决，仅记录）**
- `PRD.md` 存在**重复需求编号 R6**：`PRD.md:45`（背景提取）与 `PRD.md:73`（ICC 色彩配置节点）。同一文件内两处 R6 指不同需求。
- `PRD.md:53` 的 R1 写「当前注册的 16 个 AstroPhoto 节点」，与同文件 `:97` R15 的「66 个 Siril 业务节点」矛盾；以 R15 与现行注册表为准，R1 的 16 是当时快照。

## 5. 值得保留并迁移的知识点（按 docs 目标页）

| 编号 | 来源（路径:行） | 建议目标页 | 迁移形态 |
| --- | --- | --- | --- |
| MID-K01 | `ownership-contracts-governance-2026-11-27.md:490-504` | `docs/architecture/ownership.md`（工程规范节或 `AGENTS.md`） | 10 条工程规范；现行 ownership 只有压缩版（`39-45`），缺「接口写明 missing/null/default」「每条不变量至少一个跨边界测试」 |
| MID-K02 | `boundaries-contracts-assessment-2026-11-27.md:142-162` | `docs/architecture/ownership.md` | 信任边界表 + 四条「同一数据的校验链」，解释为何跨边界重复校验不算冗余 |
| MID-K03 | `ownership-…:197-213`（C-01–C-15） | `docs/api/{http,mcp}/contracts.md` | 跨系统字段语义清单（missing/null/opaque cursor/partial/unconfirmed）；剔除已失效字段名，保留语义分类 |
| MID-K04 | `ownership-…:479-488, 537-551` | 相关 Feature 或 `docs/development/standardization.md` | 治理阶段划分 + 「待确认决策是否阻塞」的判定框架 |
| MID-K05 | `document-architecture-…:198-217` | `docs/README.md` | 知识类型 → 首要来源映射（现行导航一致，可补「生成快照 vs 人工契约」边界说明） |
| MID-K06 | `frontend-host-alignment/DEV.md:47-55, 61, 75` | `docs/architecture/frontend.md` | 「可替换/不可替换」判据与理由；现行 frontend.md 只列现状用法（`27-73`），未写为何不换 |
| MID-K07 | `frontend-host-alignment/TEST.md:3-91` | `docs/development/testing.md` | 视觉验收证据格式（主题×语言×画布×缩放 + 模拟/真实标注） |
| MID-K08 | `document-contract-governance/DEV.md:26-37` | `docs/README.md` 或新 `docs` 治理页 | 知识迁移映射表（历史 → 现行权威页） |
| MID-K09 | `GOAL.md:14-24, 40-109, 110-134` | `.agents/skills/node-develop/references/` | 节点规格写作模板 + 四种去留语义 + 命令复核方法 |
| MID-K10 | `DECISIONS.md:5-51` | `docs/domains/siril.md`（参数默认值节）或 `node-develop` 参考 | 47 条取舍；现行 `siril.md` 只保留少量默认值（`46,49,51`），大量「项目初值 vs Siril 默认」区分未落文档 |
| MID-K11 | `COMMANDS.md:5-132` | `docs/domains/siril.md` | 126 条命令归并结论（现 `siril.md` 只有 `node-list.md` 的 66 节点视图，无「命令 → 业务」映射表） |
| MID-K12 | `node-localization-follow-up/DEV.md:119,128,132` | `docs/integrations/siril.md` | 安全限制：Windows 本地 Astrometry.net 拒绝原因、`pyscript` 不公开、`-loadpsf` 核尺寸风险 |
| MID-K13 | `PRD.md:105-109`（F4） | `.agents/skills/node-develop/SKILL.md`、`AGENTS.md` | 节点方案先确认、端口命名「用途 · 路径类型」、参数用户价值四分类 |
| MID-K14 | `F3/DEV.md:21-24` | 对应 Feature 未完成项 | 明确的未验证清单（真实第二物理卷、Desktop 端口锁、MCP 输出 Schema、跨平台强杀） |
| MID-K15 | `ownership-…:516-524`（§17 可执行验证清单） | `docs/development/testing.md` | 按风险选择验证的清单（源/契约、领域与 DB、文件与任务、宿主与外部软件、前端、MCP） |

## 6. 过期或重复内容

| 编号 | 内容 | 证据 | 判定 |
| --- | --- | --- | --- |
| MID-X01 | 全部指向 `astrophoto/bootstrap.py`、`astrophoto/bundles.py`、`astrophoto/api/{catalog,canvas,node_tuning,library}.py`、单文件 `assets/imports.py` 的路径/行号 | 现行 `astrophoto/` 只有 `api/{contract,dispatch,errors,routes,security}.py`、`host/`、`workflow/`、`assets/*/`、`app.py`（`ls` 与 `docs/architecture/ownership.md:9-22`） | 已失效，需重定位 |
| MID-X02 | 绘图板节点相关全部内容：F1 G-04（`ownership-…:421-427`、P-16 `:291`、C-07 `:205`）、F2 R7（`DEV.md:21`）、F4 R37 中「绘图示例节点」（`PRD.md:177`）、F3 迁移映射中对绘图节点的引用 | `nodes/` 无 `ComfyUIFEExampleVueBasic.py`；`find`/`rg` 在全仓无 `VueExampleComponent` | 实现已移除；历史证据保留，勿再作为现行契约 |
| MID-X03 | 「105 个 HTTP 定义 / 66·65·2 MCP 工具 / 160 命令节点 / 9 业务节点 / 16 节点」 | `docs/api/inventory.json`（149/73）、`extension/siril/registry.py:87,91-93`（66）、`tests/nodes/test_registration.py:143`（201 命令） | 计数过期，引用前须重算 |
| MID-X04 | R16「无版本目录」、R31「移除 gauss/neg」 | `node_results.py:179-191`（`versions/`）；`registry.py` 含 `GAUSSIAN_BLUR`、`INVERT`；`docs/domains/siril.md:46` 仍写「自动拉伸、高斯模糊和负片」 | 中间态决策，后续被重新引入/替代 |
| MID-X05 | `DESIGN_SYSTEM.md` 全文与 `features/library/**` 路径 | `docs/architecture/frontend.md:43,73` 用 `features/equipment/**`、`shared/DetailAccordion.tsx` | 已被迁移替代，保留归档 |
| MID-X06 | F5（29 行）独立存在 | F4 `PRD.md:50-68`、`DEV.md:103-115`、`TEST.md:105-118` 已含「合并来源」副本 | 内容重复；以 F4 合并版为准 |
| MID-X07 | F6 PRD R1「16 个节点」 | 同文件 R15「66 个」；`registry.py` | 快照过期（同文件内已被覆盖） |
| MID-X08 | `SIRIL-NODE-INVENTORY.md`（160 命令节点） | 现 66 业务节点 | 历史清单，勿与现行 node-list 混用 |
| MID-X09 | C-01 路径字段回退（`external_path`/`relative_path`） | 全仓无 `external_path`；资产位置列改为 `n` | 实现已重构，语义讨论可保留、字段名作废 |
| MID-X10 | C-02 equipment `next` 为 UUID 且前端无反排序 | `mcp/src/astrophoto_mcp/protocol/pagination.py` 使用 `next_n`；`frontend/src/api/equipment.ts` 已不存在 | 字段名与位置作废 |

## 7. 冲突清单

> 说明：以下均为「双方描述 + 证据 + 影响 + 不确定性 + 可选方案与代价」，不裁决产品行为。建议列仅供规划。

### MID-C01 绘图板上传能力：ARCHIVE 有完整用户确认方案 vs 代码已无该节点
- 双方描述
  - 归档：F1 G-04 认定绘图上传为「唯一消费者＝`vue-basic` 节点自定义控件」，并有多条用户确认（`2026-11-27-01-contract-governance/PRD.md:16-18`，`DEV.md:18,227`），F2 R7 记录画笔/清除换设计系统 Button（`2026-11-27-02-frontend-host-alignment/DEV.md:21`）。
  - 代码：`nodes/` 仅 `collect_result.py`、`registry.py`、`scientific.py`；`rg` 全仓无 `VueExampleComponent`、`ComfyUIFEExampleVueBasic`、`vue-basic`（除 README 致谢与测试 fixture）。
- 影响：文档读者（含 Agent）可能按归档去找 `nodes/ComfyUIFEExampleVueBasic.py` 或「绘图上传错误方案」的实现；相关用户确认行为已无载体，若用户仍期望该能力则属功能回退而非文档问题。
- 证据与不确定性：移除发生在 2026-12（`git log --diff-filter=D -- nodes/ComfyUIFEExampleVueBasic.py` → `55608b0 2026-12-05`）；**未找到记录该移除的 Feature**（2026-12-05 系列仍在变动，其中 `2026-12-05-01-standardization` 处于他人未提交删除状态）。因此「是否有意下线」待核实。
- 可选方案
  - A：在文档重建中把 G-04/R7 整体标注为「能力已移除，方案作废」，并把用户确认条目降级为历史记录。代价：需一处集中声明，避免散落矛盾。
  - B：把绘图板作为新 Feature 重新立项。代价：需重新确认产品意图与上传契约。
  - C：保持沉默。代价：矛盾继续存在，后续检索复现成本高。

### MID-C02 「绘图板」仍出现在现行开发文档与 README
- 双方描述
  - `docs/development/setup-and-testing.md:11`：「`__init__.py`、`nodes/` | V3 扩展入口，**绘图板**与科学数据节点」。
  - `README.md:58`：致谢 Vue 绘图板示例仓库。
  - 代码：无绘图板节点；`tests/backend/test_status.py:11` 断言 `"drawing_node" not in capabilities`。
- 影响：开发文档描述的目录职责与实际不符；README 致谢指向已移除代码。
- 证据与不确定性：属纯事实不一致，不确定性低；是否保留致谢属表达选择。
- 可选方案：A 修正 `setup-and-testing.md:11` 措辞（1 行）；B 同时删/改 README 致谢。代价：均为极小改动，但需确认致谢是否作为来源声明保留。

### MID-C03 Siril 预览倍率档位：文档内部不一致
- 双方描述
  - `docs/domains/siril.md:106`：「在节点预览工具栏选择「原图」「1/2」或「1/4」」。
  - `docs/domains/workflow.md:10`：「显示分辨率（1、1/2、1/4、**1/8**）」。
  - 代码/i18n：`frontend/src/i18n/locales/{zh,en}/sidebar.json:737-739` 有 `halfResolution=1/2`、`quarterResolution=1/4`、`eighthResolution=1/8`。
- 影响：读者无法确定 sirl.md 是否漏写 1/8；Agent 按 sirl.md 实现可能少一档。
- 证据与不确定性：`siril.md` 版本像旧快照（归档 `PRD.md:175` 的 R36 也写「1、1/2、1/4、1/8」），推断为遗漏而非有意限制；**未核对工具栏渲染代码是否真的启用 1/8**（只核对了 i18n 键存在）。
- 可选方案：A 以代码为准补 `siril.md:106`；B 若 1/8 实际被禁用，则以 `siril.md` 为准改 `workflow.md:10` 并删除未用 i18n 键。代价：A 需 1 行；B 需同时清理键与判定「是否可达」。

### MID-C04 Bundle 能力契约：归档「未声明」vs 现行「已显式声明」
- 双方描述
  - 归档 B-01/P-04：`astrophoto/bundles.py:15` Protocol 无 `previews`/`shutdown`，公共层靠 `getattr` 猜测（`boundaries-…:94`、`ownership-…:188-193`）。
  - 代码：`astrophoto/host/bundles.py:16-35` 定义 `PreviewCapability` 与 `previews: PreviewCapability | None`、`shutdown()`；`docs/integrations/comfyui.md:9` 已描述。
- 影响：若文档重建直接搬运归档 B-01，会产出已过时结论。
- 证据与不确定性：闭合明确；但 `AGENTS.md`「State Ownership」章节要求「避免 `getattr(child,…)` 探测」，是否仍有其他动态探测点未核对（**待核实**）。
- 可选方案：A 只迁移「可选能力必须显式声明」这条规范，不迁移具体缺口；B 顺带核查剩余 `getattr` 探测点。代价：B 需全仓搜索。

### MID-C05 HTTP 内部异常归责：归档「误归责」vs 现行「已分层」
- 双方描述
  - 归档 D-01/P-01：非设备 action 内 `ValueError/TypeError/KeyError…` → `422 INVALID_REQUEST`（`boundaries-…:183`、`ownership-…:257-268`）。
  - 代码：`astrophoto/api/dispatch.py:103-104` 只在 JSON 解析处转 `INVALID_REQUEST`；`:207-217` 其他异常 `logger.exception` + `INTERNAL_STORAGE_ERROR`；数据库/OOM/OS 错误另有分类映射（`:196-217`）。
- 影响：同上，避免把已修结论当待办。
- 证据与不确定性：闭合明确（静态阅读；未运行测试）。残余：`equipment` 分支与 `spec.invalid_request_status` 的差异未逐一核对。
- 可选方案：A 迁移规范（输入错误在解析点、内部缺陷 500 + 日志）；B 追加「per-route 4xx 差异」核查任务。代价：B 需逐 route 盘点。

### MID-C06 F5「移除手动路径入口」vs 现行来源节点仍描述手动路径
- 双方描述
  - 归档 F5 `PRD.md:8`：「文件和文件夹节点移除手动路径入口及说明，保留素材选择、路径展示和浏览按钮」。
  - 现行：`docs/architecture/frontend.md:64`「以项目单选适配、设计系统 Input 和 Button 呈现异步素材及**路径**」；F2 `TEST.md:25` 记录 R8 追加验证「手动路径 Enter 更新 Widget 值」；F4 `DEV.md:144`（R14）「外部坏像素图选择」等也依赖路径入口。
- 影响：若按 F5 判断「节点无手动路径」，会与现状相反；影响节点界面描述与测试预期。
- 证据与不确定性：F5 时间早于 F4 R8（同一天内的不同轮次）；推断为后续 R8 重新引入或保留双入口，**未逐行阅读 `frontend/src/features/nodes/sources/fitsSource.tsx` 确认当前是否仍有手动路径输入框**。
- 可选方案：A 以现行 frontend.md 为准，F5 标注为「已被 R8 取代」；B 实读组件后精确描述「素材选择 + 路径显示 + 是否可手输」。代价：B 需读组件与 `SourceSync.test.ts`。

### MID-C07 主题变量：R24 声称移除历史兼容回退 vs 样式仍有回退
- 双方描述
  - 归档 F2 `DEV.md:67`（R24）：「使用目标 Frontend 1.59.6 的语义变量，**移除旧别名优先级及其历史兼容回退**」。
  - 代码：`frontend/src/styles/theme.css:3-7` 已按语义变量映射；但 `:17`、`:26`、`:37`、`:38` 仍写作 `var(--border, var(--ap-border))`、`var(--muted-foreground, var(--ap-muted))` 形式（宿主变量缺失时回退到项目别名）。
- 影响：与 `AGENTS.md`「删除兼容分支」倾向不完全一致；对渲染无可见影响（宿主变量通常存在）。
- 证据与不确定性：静态阅读；不确定这些回退是否为后续 Feature 有意保留（例如非宿主上下文渲染）。
- 可选方案：A 保留（作为单文件内的防御写法）；B 统一改为直接使用宿主变量并删除别名。代价：B 需确认不存在宿主变量缺失场景。

### MID-C08 节点分类映射存在两套并存表
- 双方描述
  - 代码：`extension/siril/command_presentation.py:306-335` 保留旧 `WORKFLOW_GROUPS`（含「Files, Sequences and Metadata」「05 Save and Export/01 Save and Format」等旧分类），`:341-359` 再用 `PUBLIC_WORKFLOW_GROUPS` 覆盖为 16 个新分组；`GROUPS` 同时写入两套类别（`:333-337`、`:360-362`）。
  - 文档：`docs/domains/siril.md:13-20` 与 `docs/domains/node-list.md:19-159` 只描述新 6 阶段 16 分组。
- 影响：若目录/翻译消费 `GROUPS`，旧分类可能出现在宿主目录或翻译资源中（**未验证运行时**）；至少违反「删除废弃代码」的工程倾向。
- 证据与不确定性：仅静态阅读；`tests/nodes/test_registration.py:138-139` 断言 `COMMANDS.keys() == PRESENTATION.keys()` 与 `sync(check=True)`，说明翻译一致，但未断言 `GROUPS` 不含旧类别。
- 可选方案：A 移除旧 `WORKFLOW_GROUPS` 与旧类别键（改动集中在一个模块）；B 保留并在注释中说明旧表仅供命令表覆盖前使用。代价：A 需重跑 `scripts.siril_locales` 与注册/翻译测试。

### MID-C09 MCP 输出契约：归档 P-37/C-15 仍成立
- 双方描述
  - 归档：66 工具中 65 个 `outputSchema` 为无 properties 的 object，`node_compare` 无 outputSchema（`ownership-…:213,313`）；`document-contract-governance/DEV.md:22` 同样列为未确定项。
  - 现行清单：73 个 MCP 工具中 **71 个**为宽泛 object，`node_compare` 仍无 `outputSchema`（本次解析 `docs/api/inventory.json`）。
- 影响：跨语言消费方仍无法从 Schema 得知关键输出字段；契约漂移风险持续。
- 证据与不确定性：数值由本次脚本统计（`mcp.local` 分组聚合）；不确定性在于「是否已有意接受宽泛 object」——未找到明确产品决定。
- 可选方案：A 对任务回执/删除影响/路径/分页/unknown-partial 五类优先补字段级 Schema + 正反 fixture；B 保持现状并在契约文档显式声明「输出字段以行为测试为准」。代价：A 需逐工具设计与测试；B 需诚实标注缺口。

## 8. 未覆盖范围

1. 4 个 PNG（`task-binding-*.png`、`drawing-upload-failure-*.png`）未查看，仅清点。结论不依赖其内容。
2. 归档内的历史测试运行数据（XML/JSON/截图）不在 6 个 Feature 范围内（这 6 个 Feature 除 4 张 PNG 外无其他二进制）。
3. 未运行任何测试/构建；所有「通过」记录均为归档或文档的自述，未经本次复验。
4. 未逐一核实 66 个 Siril 业务节点的参数、默认值与 CLI 映射；只核对了注册数量、分类映射、翻译键与文档小节标题的一致性。
5. 未实读 `frontend/src/features/nodes/sources/fitsSource.tsx`、`SirilNodes.tsx`、`SingleImagePreview.tsx` 的完整实现，因此 MID-C06、MID-C07 的代码侧结论为局部核对。
6. 未核对 `docs/api/http/contracts.md` 与 149 个 HTTP 定义的逐字段一致性。
7. 未审计 `2026-12-*` 系列 Feature（不属分工范围），因此「某能力何时/为何被移除」只能定位到提交日期，不能定位到决策记录。
8. 未读取 `.agents/skills/node-develop/**` 全文，只读了 `node-localization.md` 与 `development-workflow.md` 的相关行。

## 9. 下一轮建议

1. **先建立「能力存在性」索引**：以 `extension/siril/registry.py`、`nodes/`、`frontend/src/features/` 为事实源，逐条比对归档 Feature 声称的能力（尤其绘图板、`gauss/neg`、手动路径、9/16/66 节点），产出「已移除/已重命名/仍存在」三态表。这能一次性消解 MID-C01、MID-C04、MID-C05、MID-X02、MID-X04。
2. **把 MID-K01/K02/K15 作为文档重建的第一批迁移目标**：它们是与 `AGENTS.md` 现有章节最同源、且现行 `ownership.md` 明显压缩掉的方法论内容。
3. **为 `DECISIONS.md`（47 条）与 `COMMANDS.md`（126 条）设计落点**：建议在 `docs/domains/siril.md` 增加「命令 → 业务节点」与「项目初值 vs Siril 默认」两张表；否则这批唯一的「为什么这样定」知识会随归档沉底。
4. **处理 MID-C03 与 MID-C02 这类 1 行级事实错误**：优先修，成本最低、误导读者概率最高。
5. **对 MID-C08 做一次运行时确认**：在隔离宿主检查节点目录是否出现旧分类（`Files, Sequences and Metadata`、`05 Save and Export`）。
6. **对 MID-C09 做决策**：需要产品/技术判断「是否接受宽泛 outputSchema」，再决定是补 Schema 还是在契约中显式声明缺口。
7. **补一条文档规范**：迁移历史知识时，禁止只搬结论而不标注「当时工作树」；归档中的所有行号引用必须视为失效，需重新定位（MID-X01 就是教训）。

## 10. 条目索引

- 知识点：MID-K01…MID-K15（§5）
- 过期/重复：MID-X01…MID-X10（§6）
- 冲突：MID-C01…MID-C09（§7）
- 各 Feature 的专题、长期价值、废弃结论见 §4（F1–F6）

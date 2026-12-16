# 项目文档架构与 Agent 知识加载机制调查报告

> 历史证据（2026-12-07 恢复）：原位于 `archive/2026-11-27-01-contract-governance/assets/architecture-investigations/`，第五阶段删除旧目录时未搬迁，第六阶段从 Git HEAD 恢复至此。文中的旧目录、原文件行号与源码路径均为历史标识，不是可访问位置；现状见 [契约治理索引 log](../../log.md)。


调查日期：2026-11-27。调查依据是当时的工作树，包括已有未提交修改和未跟踪文件。本报告记录只读调查结果，不是新的业务契约，也不代表对业务代码重新开展了架构调查。

## 1. 结论、范围和限制

项目已有长期文档框架、按任务查阅入口和工程 Skills，可以承载契约治理的大部分成果。当前主要缺口是：缺少可按模块或操作定位职责所有者、数据契约、信任边界、错误和生命周期的映射。三份架构调查提供了证据和治理建议，但不是自动生效的长期规范。Technical Design 和 Software Engineering Skills 定义了设计与实现方法，却不拥有各模块的具体业务契约。

调查确认三处重要文档冲突：

1. 根 `AGENTS.md` 称外部 MCP 画布桥接仍属规划，需求与架构文档描述在线桥接已经实现。离线提交工作流是另一项尚未覆盖的需求。
2. `docs/integrations/mcp.md` 同时称工作流执行工具已实现和仍待实现。
3. `mcp/README.md` 称注销素材保留文件，而素材领域、MCP 契约和产品 Skill 描述删除受管副本、保留外部原件。

**覆盖限制：**已盘点项目自有文档、Skills、Feature 文件和证据目录，对文本文件进行批量读取及链接检查，并重点分析长期文档、Skills、活动 Feature 和三份架构报告。归档 Feature 中的大量 XML、截图、JSON、脚本和 patch 只按文件与目录用途归类，未逐项人工分析全部内容；`reference/` 是完整第三方仓库，也未逐文件调查。因此本文对长期文档和 Skills 逐文件列出，对 Feature 证据和第三方仓库按目录或文件类型汇总，**不构成全部文件逐项阅读、逐项标注的完整盘点**。

没有运行构建、自动测试、真实宿主或外部软件。链接检查仅覆盖项目 Markdown 的相对文件路径存在性和归档关闭记录，未完整检查所有历史正文链接、锚点、外部 URL 或链接内容时效。历史测试与调查结论不能自动证明当前工作树已验证。

## 2. 文档目录与用途

### 2.1 项目入口与长期文档

以下路径相对仓库根目录，注释为文件实际用途。

```text
.
├── AGENTS.md                         项目级 Agent 规则、任务路由和工作纪律
├── README.md                         项目介绍、状态、安装和文档入口
├── DESIGN_SYSTEM.md                  前端基线、主题、交互及视觉验收
├── docs/
│   ├── README.md                     文档导航和历史证据边界
│   ├── product/
│   │   └── requirements.md          产品目标、状态、业务需求和验收目标
│   ├── architecture/
│   │   ├── overview.md              模块、系统边界、数据流和生命周期概览
│   │   ├── review-2026-11-27.md     特定时点的架构现状、问题与验证
│   │   ├── boundaries-contracts-assessment-2026-11-27.md
│   │   │                             边界、所有权、校验和异常专项调查
│   │   └── ownership-contracts-governance-2026-11-27.md
│   │                                 职责、目标契约、治理项及证据缺口
│   ├── domains/
│   │   ├── assets.md                素材、文件所有权、项目和校准
│   │   ├── equipment.md             设备、组合、快照、SQLite 和并发规则
│   │   ├── storage.md               数据根、工作区、文件、迁移与恢复
│   │   └── siril.md                 Siril 软件、节点、处理和预览生命周期
│   ├── integrations/
│   │   └── mcp.md                   MCP 连接、发现、信任、Skill 和联调
│   ├── development/
│   │   ├── setup-and-testing.md     环境、构建、测试和宿主验证
│   │   └── publishing.md            Extension/MCP 双包边界与发布
│   └── api/
│       ├── README.md                接口导航、生成与快照边界
│       ├── inventory.json           路由注册和 MCP Schema 机器可读快照
│       ├── http/
│       │   ├── README.md            HTTP 前缀、信任、请求及操作边界
│       │   ├── routes.md            生成的 HTTP 方法与路径清单
│       │   ├── contracts.md         人工维护的 HTTP 操作和错误契约
│       │   └── catalog-contracts.md 隔离调用示例
│       └── mcp/
│           ├── README.md            工具发现、可用性与分类导航
│           ├── contracts.md         人工维护的工具行为、错误及副作用
│           ├── examples.md          隔离工具发现和调用示例
│           ├── connection.md        生成的连接工具 Schema
│           ├── equipment.md        生成的设备工具 Schema
│           ├── equipment_groups.md 生成的设备组合工具 Schema
│           ├── library.md          生成的素材、导入和校准工具 Schema
│           ├── projects.md         生成的项目工具 Schema
│           ├── canvas.md           生成的在线画布工具 Schema
│           ├── workflow.md         生成的工作流和执行工具 Schema
│           └── node.md             生成的节点调参工具 Schema
├── mcp/
│   ├── README.md                    MCP 安装、连接和使用入口
│   └── src/astrophoto_mcp/skills/astrophoto-management/SKILL.md
│                                    随产品发布的业务管理 Skill
├── benchmark/README.md              Pi 和 AstroPhoto 只读链路冒烟检查
└── frontend/src/vendor/comfyui/README.md
                                     Vendored SingleSelect 来源和许可说明
```

### 2.2 工程 Skills

```text
.agents/skills/
├── comfy-frontend/
│   └── SKILL.md                       前端设计、宿主复用和视觉验收流程
├── comfyui/
│   ├── SKILL.md                       按宿主问题选择专题的入口
│   └── references/
│       ├── frontend-api-reference.md  宿主前端脚本 API 参考
│       ├── node-advanced.md           V3 高级节点模式
│       ├── node-basics.md             V3 节点、Schema、执行与注册
│       ├── node-datatypes.md          数据类型及连线语义
│       ├── node-frontend.md           前端扩展、Widget、侧栏及钩子
│       ├── node-inputs.md             输入、控件、可选和隐藏输入
│       ├── node-lifecycle.md          执行、缓存、验证、错误及生命周期
│       ├── node-migration.md          V1 到 V3 的接口对照参考
│       ├── node-outputs.md            NodeOutput、预览和输出
│       └── node-packaging.md          节点扩展、依赖和打包参考
├── feature-pipeline/
│   ├── SKILL.md                       Feature 开发、验证、审查和归档
│   ├── agents/openai.yaml             Skill 展示及调用元数据
│   └── templates/
│       ├── PRD.md                     需求和产品决策模板
│       ├── DEV.md                     实施方案及进度模板
│       ├── TEST.md                    验证、结果和缺口模板
│       └── REVIEW.md                  正式审查与复审模板
├── technical-design/
│   ├── SKILL.md                       职责、所有权、契约和边界设计方法
│   ├── agents/openai.yaml             Skill 展示及调用元数据
│   └── assets/icon.svg                图标，不承载工程规范
└── software-engineering/
    ├── SKILL.md                       契约驱动实现、复用、清理及验证方法
    ├── agents/openai.yaml             Skill 展示及调用元数据
    └── assets/icon.svg                图标，不承载工程规范
```

`frontend-api-reference.md` 由 `node-frontend.md` 间接引用，并未直接列入 `comfyui/SKILL.md` 的专题表。

### 2.3 Feature 文件与证据

```text
.agents/features/
├── 2026-11-27-01-contract-governance/（历史标识）
│   ├── PRD.md   R1 目标和范围：G-01～G-09；G-10、G-11 不在默认范围
│   ├── DEV.md   开发状态和实施策略；列出未完成治理项
│   └── TEST.md  验证清单、未执行状态和真实环境缺口
└── archive/（历史目录，已拆分退出）
    ├── 2026-11-22-01-mcp-storage-init/              宿主启动初始化历史（历史标识）
    ├── 2026-11-22-02-equipment-image-data-integration/ 设备、图像和存储联调（历史标识）
    ├── 2026-11-24-03-asset-equipment-storage-integration/ 素材、设备和多盘闭环（历史标识）
    ├── 2026-11-25-04-agent-asset-management/        Agent 素材和设备管理（历史标识）
    ├── 2026-11-25-05-docs-reorganization/           文档重组及内容审计（历史标识）
    ├── 2026-11-25-06-v1-legacy-remediation/         V1 历史路径清理及审计（历史标识）
    └── 2026-11-25-07-agent-knowledge-software/       Agent、知识库和软件节点工作（历史标识）
```

归档文件常见职责如下，并非每个 Feature 都有全部文件：

| 文件 | 用途 |
| --- | --- |
| `00_FEATURE_INDEX.md` | Feature 入口、任务和历史记录索引。 |
| `01_PRD.md`、`PRD.md` | 当时的需求、范围与产品决定。 |
| `02_UXUI.md` | 当时的界面交互方案与验收交接。 |
| `03_TECH.md`、`TECH.md` | 技术设计、接口或实施交接。 |
| `04_DEV_LOG.md`、`DEV_LOG.md`、`DEV.md` | 开发进度、决策和修复历史。 |
| `05_TEST_PLAN.md`、`TEST_PLAN.md` | 测试范围、场景、环境和计划。 |
| `06_TEST_REPORT.md`、`TEST_REPORT.md` | 当时的实际结果及未覆盖项。 |
| `07_CLOSE.md`、`CLOSE.md` | 关闭决定、交付边界和长期知识候选。 |
| `REVIEW.md`、`assets/reviews/` | 审查、修复和复审证据。 |
| `CONTENT_AUDIT.md`、`AUDIT.md` | 相应 Feature 的文档或旧路径审计。 |
| `assets/test-runs/` | 特定运行的 XML、脚本、JSON、文本、截图和摘要。 |
| `*_INPUTS.json` | 当时的审查或修复输入。 |

四个含 `assets/` 的归档分别有 37、26、64、6 个证据文件；本文未逐项列出或人工分析。它们是历史证据，不代表当前验证状态。

### 2.4 外部参考与其他知识载体

- `reference/ComfyUI_frontend/` 是独立的上游前端 Git 工作树，调查时提交短 ID 为 `83bcc00148`。根 `.gitignore` 忽略 `/reference/`，其他环境不保证具有同一副本或版本。
- 上游 `AGENTS.md`、`docs/guidance/`、`docs/extensions/` 和 `packages/design-system/` 分别提供上游工程、设计、扩展及组件参考。其 `AGENTS.md` 属于参考仓库，不是 AstroPhoto 自有代码目录的局部指令。
- 排除依赖、构建产物及 `reference/` 后，本次在项目自有工作区只发现根 `AGENTS.md`；未发现自有模块级 `AGENTS.md`。参考仓库内部其他局部规则未完整递归盘点。
- `.codex/agents/product-manager.toml` 定义非前端业务需求的只读产品审阅职责，不是产品需求本身。
- `pyproject.toml`、`mcp/pyproject.toml`、前端 `package.json`、CI 和脚本是可执行配置；其实际生效内容需核对当前工作树。
- `scripts/api_inventory.py`、`scripts/render_api_reference.py` 和 packaging 测试负责接口提取、生成及漂移检查，不是完整业务语义规范。

## 3. 文档分类与职责矩阵

| 文件路径 | 实际内容 | 核心职责 | 适用范围 | 关联文档 | 权威性 |
| --- | --- | --- | --- | --- | --- |
| `AGENTS.md` | 全局约束、任务路由、工作纪律 | Agent 规则 | 项目任务 | 文档导航、Skills | 项目规则；画布状态陈述已过期 |
| `README.md` | 项目介绍、安装及入口 | 首屏导航 | 项目整体 | 产品、开发文档 | 概览，不是完整契约 |
| `DESIGN_SYSTEM.md` | 宿主组件、主题、交互和验收 | 前端设计基线 | 用户可见前端 | `comfy-frontend`、Feature | 长期规范；具体批准方案另行核对 |
| `docs/README.md` | 按任务和领域导航 | 定位文档 | 长期文档 | 产品、架构、领域、API | 导航，不替代目标文档 |
| `docs/product/requirements.md` | 目标、行为、状态和验收 | 产品意图和范围 | 全产品，含规划 | 架构、领域、MCP | 产品需求来源；须区分规划和实现 |
| `docs/architecture/overview.md` | 模块、边界、数据流和生命周期 | 系统结构与关系 | 宿主、扩展、前端、MCP | 产品、领域、API | 长期架构概览；部分描述需修订 |
| 三份 `docs/architecture/*2026-11-27.md` | 现状证据、问题、建议和缺口 | 记录调查与治理输入 | 所调查模块和调用链 | overview、领域、源码、测试 | 阶段性报告；建议不自动成为规范 |
| `docs/domains/assets.md` | 导入、文件所有权、项目、校准 | 素材和项目规则 | 资产领域 | storage、HTTP、MCP | 长期领域规则，覆盖并非完整 |
| `docs/domains/equipment.md` | 设备、组合、快照、事务 | 设备领域规则 | 设备及组合 | HTTP、MCP | 长期领域规则 |
| `docs/domains/storage.md` | 数据根、工作区、文件及恢复 | 存储资源与操作语义 | 存储、导入、迁移 | assets、HTTP、架构 | 长期领域规则 |
| `docs/domains/siril.md` | 外部软件、节点、处理和预览 | Siril 能力与资源语义 | Siril Bundle | 架构、HTTP、宿主资料 | 长期领域规则，含历史验证边界 |
| `docs/integrations/mcp.md` | 连接、目标发现、工具发现、Skill | MCP 集成方式 | 独立 MCP 与宿主 | MCP API、发布 | 长期集成说明；存在内部过期描述 |
| `docs/api/http/README.md` | 信任头、请求大小、状态码 | HTTP 协议入口 | HTTP 调用方 | security、contracts | 概览，具体实现需核对 |
| `docs/api/http/contracts.md` | 请求、返回、错误及副作用 | HTTP 业务协议 | 对外 HTTP | 领域、routes | 人工维护的长期契约 |
| `docs/api/http/catalog-contracts.md` | 隔离请求和响应示例 | 说明调用 | 示例场景 | HTTP 契约 | 示例，不证明全部边界 |
| `docs/api/http/routes.md` | 注册方法与路径 | 路由发现 | HTTP 清单 | inventory、生成脚本 | 生成快照，非完整契约 |
| `docs/api/mcp/README.md` | 分类发现及可用性 | MCP 接口入口 | MCP 客户端 | 分类 Schema、contracts | 导航；目标服务实时 Schema 为运行时依据 |
| `docs/api/mcp/contracts.md` | 工具语义、错误和副作用 | MCP 工具行为说明 | 工具调用方 | 领域、HTTP | 人工维护的长期契约 |
| `docs/api/mcp/examples.md` | 发现及操作示例 | 辅助调用 | 隔离场景 | MCP 契约 | 示例，不是全量验收 |
| `docs/api/mcp/` 八个分类页 | 分类工具 Schema | 按工具查询快照 | 自动发现模式 | inventory、MCP 契约 | 生成快照；可用性取决于连接模式 |
| `docs/api/inventory.json` | 路由和 MCP Schema | 生成与漂移比较 | 机器处理 | 提取脚本、API 页 | 生成数据；不是 OpenAPI |
| `docs/development/setup-and-testing.md` | 环境、命令、分层验证 | 开发验证入口 | 开发、集成、宿主 | 发布、benchmark | 长期规范；历史结果有时点限制 |
| `docs/development/publishing.md` | 双包内容、版本及顺序 | 发布规范 | Extension 和 MCP | CI、项目配置 | 长期发布规范 |
| `.agents/skills/*/SKILL.md` | 工作方法与查阅路径 | 指导 Agent | 对应任务 | AGENTS、docs、参考资料 | 流程规范，不拥有具体业务契约 |
| `.agents/features/<活动 Feature>/` | 当前需求、进度与结果 | Feature 事实源 | 指定 Feature | 长期规范、代码、测试 | 对该 Feature 当前状态有权威性 |
| `.agents/features/archive/` | 既往决定、实现和验证 | 历史追溯 | 对应已关闭 Feature | 长期文档、历史代码 | 历史材料，不自动证明当前事实 |
| `reference/ComfyUI_frontend/` | 上游源码及说明 | 宿主能力与版本参考 | 特定上游版本 | comfy-frontend、comfyui | 外部参考，需对齐目标版本 |
| `mcp/.../astrophoto-management/SKILL.md` | 业务工具操作顺序和核对 | 指导使用者 Agent | 已连接 MCP | MCP 契约、运行时 Schema | 产品使用流程，不替代权限和契约 |

## 4. 权威来源与文档关系

### 4.1 知识来源映射

权威性按知识类型区分；实际运行行为仍须核对当前代码、配置和适当测试。

| 知识类型 | 首要来源 | 补充和限制 |
| --- | --- | --- |
| 项目开发规则和 Agent 流程 | `AGENTS.md` | 遵循会话中的明确用户指令；个别状态描述可能过期。 |
| 产品目标和业务行为 | `docs/product/requirements.md`、活动 Feature `PRD.md` | 以最新明确决定及状态标记区分现行需求和规划。 |
| 系统边界、模块关系 | `docs/architecture/overview.md` | 调查报告提供时点证据；具体模块契约尚不完整。 |
| 领域规则和文件所有权 | `docs/domains/*.md` | 涉及公开调用时补读 API 契约。 |
| HTTP 方法、路径和业务语义 | `docs/api/http/README.md`、`contracts.md` | 路由和 inventory 为快照；权限及错误须核对处理器。 |
| MCP 工具行为和可用性 | `docs/api/mcp/contracts.md`、分类 Schema、实时发现 | 目标服务实时注册和连接模式决定实际可见性。 |
| 数据库 Schema 与配置 | 当前模型、配置和初始化实现 | 不从旧测试或旧数据库推断兼容要求。 |
| 前端设计和交互 | `DESIGN_SYSTEM.md`、适用的已批准方案 | 结合目标版本宿主组件及实际渲染。 |
| 宿主 API 和行为 | 目标版本 ComfyUI 官方资料与源码 | 本地专题与 reference 仅用于定位。 |
| 开发、测试及发布 | `docs/development/`、当前配置和 CI | 区分替身、历史宿主和当前真实环境。 |
| Feature 当前状态 | 该活动 Feature 的 PRD、DEV、TEST、REVIEW | 归档为历史；长期结论按流程提取。 |
| 阶段性发现和治理建议 | 三份架构调查 | 证据和建议，不自动成为批准契约。 |

### 4.2 导航和依赖关系

```mermaid
flowchart TD
    A["AGENTS.md：规则和任务路由"] --> N["docs/README.md：导航"]
    A --> S["工程 Skills：工作方法"]
    N --> P["product：产品意图"]
    N --> O["architecture：系统边界"]
    N --> D["domains：业务与资源规则"]
    N --> API["api：协议和接口导航"]
    N --> DEV["development：构建、验证、发布"]
    O --> D
    D --> API
    API --> H["HTTP 人工契约"]
    API --> M["MCP 人工契约"]
    API --> I["inventory 和生成页面"]
    S --> P
    S --> O
    S --> D
    S --> F["活动 Feature：PRD / DEV / TEST / REVIEW"]
    S --> R["ComfyUI 专题与目标版本参考"]
    F -->|"长期知识经确认提取"| O
    F -->|"长期领域行为"| D
    F -->|"历史证据"| AR["Feature archive"]
    Q["三份架构调查报告"] -->|"证据与候选，非自动批准"| O
    Q -->|"治理项与缺口"| F
```

`docs/api/README.md` 给出提取、渲染和漂移测试命令。提取器读取注册与 MCP Schema，生成页面展示快照；请求字段、错误分支和业务行为还需结合处理器、人工契约及隔离测试。清单一致不证明语义一致。

## 5. Agent 上下文加载机制

### 5.1 明确规定

1. 先遵循适用的 `AGENTS.md`。Technical Design 和 Software Engineering 均要求阅读项目规则、现行需求及相关架构/领域文档。
2. 按任务查阅。根任务路由、`docs/README.md` 和 `comfyui` 专题表均支持逐步加载，没有要求每次通读整个 `docs/`。
3. Feature 工作按 feature-pipeline（`skills/feature-pipeline/SKILL.md`） 恢复当前需求、开发状态、代码、测试和规范；测试及审查记录按需读取，默认不读 archive。
4. 技术设计和实现需要追踪真实入口、生产者和消费者、所有权、测试及当前工作树；不能单凭旧实现或测试确定需求。
5. 用户可见前端由主 Agent 使用 `comfy-frontend` 和 `DESIGN_SYSTEM.md`，核对已批准方案、目标宿主和实际渲染。
6. `comfyui` 明确先读最直接专题，跨接口时补读，并核对目标版本官方实现。
7. Feature 的长期架构技术知识进入 Docs，通用约束进入 AGENTS，可重复流程进入 Skills；知识候选经用户确认后落实。

项目文件规定的是应如何查阅，不能证明所有客户端都会自动打开引用文档。自动加载行为取决于具体 Agent 环境，本次未做跨客户端实验。

### 5.2 任务查阅路径

“明确”表示文件直接规定某类来源或路由；“推导”表示结合任务和现有文档职责得到的合理路径，并非仓库规定的固定顺序。

| 任务 | 当前查阅路径 | 性质 |
| --- | --- | --- |
| 后端业务逻辑 | AGENTS → 当前需求/活动 Feature → overview → 对应领域 → 调用链与测试 → Software Engineering | 基础来源明确；领域选择按任务推导 |
| HTTP API | 基础路径 → API 入口 → HTTP README → HTTP 契约及领域 → routes/inventory → 处理器和测试 | 导航明确；逐操作组合按任务选择 |
| MCP Tool | 基础路径 → MCP 集成 → MCP README → 分类 Schema 与契约 → HTTP/领域 → 目标服务 Schema 和测试 | 导航明确；须核对连接模式 |
| ComfyUI Node | 产品/领域 → comfyui Skill → 最相关专题 → 目标版本宿主 → 节点测试及必要宿主验证 | 专题选择和版本核对明确 |
| 前端组件 | AGENTS → comfy-frontend → DESIGN_SYSTEM → 已批准方案与领域 → 目标宿主组件 → 实际渲染验收 | 明确规定 |
| 存储及文件管理 | storage → 涉及素材时 assets → HTTP 契约 → 架构生命周期 → 实现和恢复测试 | 领域路由明确；具体次序为推导 |
| 数据契约或异常 | Technical Design → 需求、架构及领域 → HTTP/MCP 契约 → 生产者/消费者和测试 → 相关调查 | 方法明确；没有逐模块契约索引 |

### 5.3 加载风险

- **遗漏：**导航按领域分类，缺少“模块/操作 → 所有者 → 契约 → 信任边界 → 错误与生命周期”的映射。
- **重复：**产品、架构、领域、API 和 Feature 对同一操作可能均有描述，但没有统一说明哪些仅为摘要。
- **历史误用：**深度调查列有目标矩阵和建议，若忽略其范围声明，可能将调查建议误认为已批准契约。
- **版本错配：**本地上游参考可能与目标宿主不同；Skill 已提醒不能以参考仓库 `main` 代表目标版本或公开接口。
- **无关加载：**全量读取调查报告、API Schema 和归档会增加上下文成本，不保证与当前任务相关。

## 6. 架构治理知识覆盖

| 知识类型 | 当前承载文件 | 已有内容 | 缺失内容 | 重复或冲突 |
| --- | --- | --- | --- | --- |
| 模块职责与非职责 | overview；三份调查 | 主要模块职责及更细的调查矩阵 | 稳定的逐模块非职责、能力提供者与消费者 | 概览和时点报告重复程度不同 |
| 模块依赖方向 | overview；边界调查 §§3–4；深度调查 §4 | 宿主、领域、MCP 的宏观方向 | 逐治理单元允许/禁止依赖和跨域协调责任 | 意图与调查时的实际依赖可能不同 |
| 数据、状态、资源所有权 | overview、storage、equipment、边界调查 §3 | 宿主图、业务库、文件、缓存等部分归属 | 逐状态写入者、读取者、失效和同步责任索引 | 散布多个文档 |
| 前置和后置条件 | HTTP/MCP 契约、领域、深度调查 §5 | 部分操作的确认、版本、返回和副作用 | 内部接口及全部关键操作的完整条件 | 领域与对外协议有重复 |
| 必需与可选能力 | overview 的 ProcessingBundle；Technical Design | Bundle 必需生命周期和可选预览描述 | 其他组合点、初始化阶段及消费者保证 | 旧报告反映调查时点；当前工作树已有后续描述 |
| 领域不变量 | 四份领域文档；边界调查 §5 | 名称、快照、原件保护、工作区和路径等 | 每项不变量的建立者、维护者、入口和失效条件 | overview、领域和 API 有摘要重复 |
| 数据契约及失效 | HTTP/MCP 契约；深度调查 §§5–7 | 部分字段、分页、revision、预览和文件变化语义 | 跨语言 missing/null/default、单位、路径根和消费者保证 | Schema 快照与人工契约不能互相替代 |
| 信任边界 | AGENTS、产品安全、HTTP README、MCP 集成 | 本机部署、请求头、实例身份和受控程序 | 逐入口输入来源、授权、时点和具体责任映射 | 规则分散；不同入口头部不可混同 |
| 校验和规范化 | Technical Design、领域、专项调查 §6 | 边界解析、领域规则及可变资源复验方法 | 每条具体保证的建立者、可依赖时点和失效条件 | 方法已有，项目具体分配不完整 |
| 异常传播、转换、恢复 | Software Engineering、HTTP/MCP、专项调查 §7 | 方法层错误分类及部分对外错误码 | 关键调用链逐层归责、转换、诊断和重试 | 各文档仅有局部描述 |
| 资源生命周期 | overview、storage、siril、深度调查 | on_load、Bundle shutdown、Cache 和临时目录 | 部分初始化失败、取消、关闭顺序及持有者契约 | 同一资源分布多处 |
| 部分成功、未知结果、一致性 | storage、MCP 集成及契约、调查 | 删除部分进度、画布 partial/unconfirmed、提交与回执区分 | 跨文件/DB/通知及所有工具的操作级语义与可重试条件 | 局部规范不能推断全项目一致 |

现有材料足以启动逐调用链治理，但不足以仅通过读取长期文档获得 G-01～G-09 全部模块的完整可依赖契约。应结合当前代码、有效需求及相关测试确定事实，再将确认的长期结论写回现有规范。活动 Feature 的 `TEST.md` 记载真实 ComfyUI、Siril 和跨盘恢复尚未验证。

## 7. 已确认问题、重复与待确认项

### 7.1 明确冲突或失效引用

| 问题 | 内容依据 | 影响 |
| --- | --- | --- |
| 画布桥接状态 | [AGENTS.md](../../../../../../../../../AGENTS.md) 称规划；[需求](../../../../../../../../../docs/README.md)和[现状报告](review-2026-11-27.md)称在线桥接已实现 | 可能误判能力；离线执行仍是不同需求。 |
| 工作流执行状态 | [MCP 集成](../../../../../../../../../docs/modules/mcp.md)工具表称已实现，文末又称仍待实现 | 应区分在线执行、离线快照提交和版本握手。 |
| 素材删除 | [MCP README](../../../../../../../../../mcp/README.md)称注销保留文件；[MCP 契约](../../../../../../../../../docs/api/mcp/contracts.md)、[素材](../../../../../../../../../docs/modules/assets.md)及产品 Skill 称删除受管副本并保留外部原件 | 会影响对文件删除后果的理解，应优先核对。 |
| 数据库迁移措辞 | [需求](../../../../../../../../../docs/README.md)提及数据库迁移测试；[overview](../../../../../../../../../docs/architecture.md)称数据库模块维护迁移；AGENTS 禁止历史 Schema 迁移 | 需区分历史兼容迁移与数据根/工作区搬迁和恢复。 |
| 归档链接 | `archive/2026-11-25-05-docs-reorganization/CLOSE.md` 链向不存在的 `feature-pipeline/references/testing.md` | 历史知识候选追溯受影响，不代表现行导航失效。 |

### 7.2 重复但不必然冲突

- 素材删除及文件所有权出现在素材、存储、HTTP/MCP、产品 Skill 和 MCP README；摘要有价值，但已出现实际冲突。
- `on_load`、数据根和 MCP 不初始化存储分别出现在 AGENTS、overview、storage 和 MCP 集成；原则与详细行为应有明确归属。
- 画布、工作流和回执出现在产品、架构、集成和 MCP 契约；目标与当前实现限制需同时保留且状态一致。
- Technical Design 与 Software Engineering 都讨论校验、错误和生命周期，分别承担设计方法和实现方法；不应将项目具体契约复制进 Skills。

### 7.3 尚不能当作当前确定缺陷

- 报告中关于 Bundle、错误归责、路径多形态和启动清理的发现有调查时间；工作树已有相关未提交修改。本次未重新调查代码，不能断言全部仍存在或已解决。
- 深度报告将工程 Skill 列为未来候选，而当前已有 Technical Design 和 Software Engineering；这是历史时点差异，不应伪造历史结论。
- `[目标]`、`[规划]` 和规划验收目标不是当前实现声明；不能仅因代码未实现就判为过期。

## 8. 适配性与最小改进方向

以下均为建议，不是本次实施结果。

1. **修正已确认冲突。** 优先核对素材删除、在线画布、MCP 工作流及数据库 Schema 迁移措辞，以最新明确需求和当前实现为依据同步摘要。
2. **扩展现有文档。** overview 保留跨模块职责、依赖和所有权；领域文档记录不变量、文件身份、事务与恢复；HTTP/MCP 契约记录对外字段、错误和副作用。按治理单元补充生产者、消费者、保证建立点、失效条件和失败责任。
3. **增强现有导航。** 可在 `docs/README.md` 或 overview 增加“模块/任务 → 领域规则 → 对外契约 → 生命周期与验证”映射，先覆盖实际治理调用链。当前证据不足以要求新目录或大量新文档；只有现有页面因规模难以定位时再评估拆分。
4. **Skills 只持有方法。** Technical Design 负责如何确定职责和契约；Software Engineering 负责如何实施和验证。具体项目规则在相应长期文档维护，Skill 通过导航引用。
5. **明确摘要与主来源。** 产品文档持有用户可观察行为；架构文档持有系统责任；领域文档持有业务规则；API 文档持有对外协议；生成页面提供注册和 Schema 快照。其他文档保留必要摘要并链接主来源。
6. **渐进加载。** 先读根规则、当前需求和活动 Feature，再读受影响领域及接口；按实际边界补架构、宿主专题、测试和调查。需要追溯决定或证据时再读归档。
7. **治理结果与证据一起闭合。** 每个治理单元完成后更新受影响长期规范、活动 Feature 和必要 API 快照，分别记录替身、真实宿主、Siril、跨盘和失败注入的验证范围。

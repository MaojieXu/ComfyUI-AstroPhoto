# AstroPhoto 全项目文件重构执行计划

主 Agent 调用子 Agent 执行各模块的文件重构，并负责依赖排序、写入权、接口协调、合入与全量验证。七个模块的目标文件、函数、限制与迁移证据统一在本计划。用户明确开始实施后，由主 Agent 逐批派发。 [全仓文件组织](repository-structure-plan.md) · [首轮 FITS 验收样例](first-acceptance-story.md)

## 1. 分派、写入权与端口

主 Agent 兼任 `@integration`。各角色是模块工作包，主 Agent 在依赖就绪后创建或复用子 Agent。每个子 Agent 收到实际工作树、基线、允许写入的文件、依赖契约和交付条件。真实宿主联调按需分配表中的候选端口。

| 执行者 | 唯一主责文件与范围 | ComfyUI 联调地址 | 模块章节 |
| --- | --- | --- | --- |
| 主 Agent `@integration` | Feature 总控记录、`scripts/`、`tests/packaging/`、跨模块集成测试、根打包与 CI 配置。最终生成 `js/`、`locales/` 与接口清单。 | `127.0.0.1:8210` | 本页 |
| `@host` | 根 `__init__.py`、宿主装配、Bundle 协议、状态和公共 HTTP 基座。具体的宿主画布、队列与工作流文件适配归 `@workflow`。 | `127.0.0.1:8211` | [宿主与公共 API](#71-宿主装配与公共-api) |
| `@storage` | `astrophoto/storage/`、`database/`、旧 `api/storage.py`，存储与数据库测试。 | `127.0.0.1:8212` | [存储与 SQLite](#72-存储与-sqlite) |
| `@library` | `astrophoto/assets/`、`equipment/`，素材、设备、项目和校准验证。 | `127.0.0.1:8213` | [素材、设备和项目](#73-素材设备与项目) |
| `@workflow` | `astrophoto/workflow/`、`nodes/`、旧画布/调参/科学 API；`host/{canvas_bridge,queue,workflow_files}.py` 及通用节点测试。 | `127.0.0.1:8214` | [工作流与通用节点](#74-工作流与通用节点) |
| `@siril` | `extension/siril/` 的 Python 源和 Siril 专项测试，给出注册、节点及翻译输入。 | `127.0.0.1:8215` | [Siril 与处理节点](#75-siril-与处理节点) |
| `@frontend` | `frontend/`、`extension/frontend-entry.ts`、`extension/siril/frontend/`；管理前端源码、构建配置与浏览器测试。 | `127.0.0.1:8216` | [前端与浏览器宿主](#76-前端与浏览器宿主) |
| `@mcp` | `mcp/`，含 CLI、协议、客户端、会话、发布配置和包内测试。此端口供 MCP 客户端连接该任务的宿主。 | `127.0.0.1:8217` | [独立 MCP](#77-独立-mcp) |

1. 开工时先核对实际工作树和未提交修改，保留用户已有变更，再为各任务确定共同基线。并行写入默认采用隔离工作树。需要共用工作区时，只并行分派互斥路径，共享文件、Git 集成、宿主构建和正式生成物由主 Agent 串行处理。
2. 一个文件同一批只交给一个写入者。旧文件拆往多个模块时，旧所有者交出内容、目标所有者接收，主 Agent 将引用、注册、测试、消费者和旧路径替换同批合入。各能力维护自己的接口。
3. 模块测试随所有者切换。根 `conftest.py`、跨端用例、打包、CI、锁文件和共享快照由主 Agent 合入。子 Agent 可以在各自工作树构建临时文件，主 Agent 在集成版本重新生成正式 `js/`、`locales/` 和接口清单。
4. 前端子 Agent 可负责维持现有体验的内部整理。可见交互、文案和布局的改动由主 Agent 按用户已确认的具体方案设计、实施和复核，真实界面由用户预览验收。 [仓库协作约束](../../../../../AGENTS.md#用户可见前端改动)
5. 主 Agent 建立提供方与消费者的合入依赖。局部通过后核对 diff、路径归属和实际证据，按批次合入。进展与验证统一维护在 Feature 的 DEV 和 TEST。 [Feature Pipeline](../../../../skills/feature-pipeline/SKILL.md)

## 2. 联调环境隔离

1. 主 Agent 为需要真实宿主的任务分配本机 ComfyUI，绑定 `127.0.0.1`，采用单用户、直接回环配置。上述是候选端口，启动前用 `Get-NetTCPConnection -LocalPort <端口> -State Listen` 检查监听者。占用时登记新端口并同步改该任务配置。重启前核对 PID、工作树、端口和测试数据根。
2. 测试工作目录选该任务工作树下的 `.artifact/migration/<模块标签>/`。创建独立 `input/`、`output/`、`temp/`、`user/`、`custom_nodes/` 和日志目录。宿主的 `--base-directory`、`--user-directory` 和扩展链接都指向该任务，链接目标是该任务工作树。开发 uv 环境与宿主运行环境分开。 [现有宿主启动样例](../../../../../docs/development/setup-and-testing.md#本机前端预览)
3. 现行宿主可用进程级 `ASTROPHOTO_HOME` 指向该任务独立测试数据根。测试从适合当前 Schema 的隔离存储创建或准备数据。若后续正式版本收敛为用户目录固定路径，该批宿主测试保留显式注入独立根的入口或使用独立测试 Windows 用户。检查状态返回的实际根及库身份后再写入数据。
4. 浏览器联调指定该任务 `COMFYUI_TEST_URL` 和独立浏览器上下文。浏览器和 MCP 需要一起验证一条业务时，都指向该任务同一个宿主地址、同一个测试库。每次联调登记目标、数据根、库身份和构建版本。
5. MCP 经 stdio，由 Agent 或测试驱动启动，使用 `--comfy-url http://127.0.0.1:<端口>` 显式绑定该任务的宿主。端口属于 ComfyUI。设置 `ASTROPHOTO_MCP_STATE_DIR` 指向该任务 `mcp-state/`，每个 MCP 进程的日志也走自己的联调目录。常规验证使用显式地址，自动发现与多宿主冲突使用受控的独立场景。 [MCP 显式地址](../../../../../mcp/src/astrophoto_mcp/__main__.py#L10) · [任务来源索引](../../../../../mcp/src/astrophoto_mcp/runtime/target.py)
6. 分别核对首页、扩展前端构件及 `/astrophoto/v1/status`，再按接口访问条件在相应测试实例开库。只读查看基线素材可以共享文件来源，受管副本、工作流编辑、导出、缓存和日志各任务独立。需要使用真实 Siril 时共享已安装的程序，处理的临时目录和结果留在该任务。

## 3. 接口交接

同一模块内的常规实现由责任人决定。跨模块接口先在提供方模块章节明确输入、结果、错误和资源寿命，消费者用同一版本的样例验证。下面是可交付的契约切面。具体 Python 函数命名以各模块章节为候选，公开字段及变更在合入前核对。

| 编号 | 提供方 → 消费方 | 要交付的契约和约束 |
| --- | --- | --- |
| C1 | `@host` → 各能力和两个客户端 | `RouteSpec` 与统一注册。路径、方法、授予的调用方、库就绪要求、Pydantic 输入和回执、流/WS 协议、错误与 request_id。能力声明独立，业务响应来自同一后端。 |
| C2 | `@storage` → `@host`、`@frontend`、`@mcp` | 查询、打开与关闭。区分宿主在线、库未打开、打开中、就绪和失败。明确同一次打开的并发、已有库缺件、锁归还及库 ID。前端发起开库，MCP 读取状态。 |
| C3 | `@storage` → `@library`、`@workflow`、`@siril` | 工作区解析、容量与租约、文件暂存、发布、结果缓存以及 SQLite 会话。传已确认的工作区身份，检查源文件修订，事务与文件提交之间的恢复由业务操作协调。 |
| C4 | `@library` → `@frontend`、`@mcp`、`@workflow` | 宿主路径、浏览器直传和受信结果收录的业务入口。导入任务状态、素材 ID、命名和校准/设备规则、设备项目更新修订、文件与登记归属。回执不明查原任务。 |
| C5 | `@workflow` → `@frontend`、`@mcp` | 画布会话、目标、修订、编辑命令、命令 ID 与回执查询。实际画布检查在浏览器，执行由 ComfyUI 队列；宿主和 MCP 都只能回报已知状态。 |
| C6 | `@siril`、`@workflow`、`@storage`、`@library` | Siril 可用状态、处理输入和取消、预览与正式产物的区分、队列结果引用/路径及读取租约。素材库接收核验后的结果，导出读取同一次正式结果。 |
| C7 | `@host`、`@mcp` → `@integration` | 统一日志字段和跨进程关联，保留各自状态与落盘生命周期。stdlib 日志优先用已确认方案，验证宿主未连上时 MCP 仍可定位失败。 [日志设计](logging-design.md) |

每份交接至少有四组内容。

- 一组正常请求、结果和错误样例。写在提供方模块章节或接口 fixture，注明当前、目标以及接入批次。
- 重试和状态规则。谁生成 ID、持有实例/修订、什么时候允许重复，以及哪里查询未确认回执。
- 消费者写入的文件、依赖和验证入口。接口变更时同步两端及合同清单。
- 交接证据。提供方标注验证过的提交，消费者说明用例通过、模拟通过或待真实宿主，主 Agent 决定何时合入同一批。

### 3.1 旧文件拆分交接

| 旧代码由谁交出 | 目标接收方 | 同批处理的切面 |
| --- | --- | --- |
| `@host` 的 `bootstrap.py`、`core/config.py` | `@storage`、`@workflow`、`@siril` 各接所属职责 | 开库进入存储，库配置、软件设置和节点预览配置交各所有者，共用原子文件能力维持一处。 |
| `@storage` 的 `api/storage.py`、`storage/runtime.py`、`operations.py` | `@host` 接收原生选择器、服务装配和调度 | 保持实例、锁和恢复顺序。数据目录入口由存储声明，公共分发器检查可用性。 |
| `@storage` 的 `storage/import_planner.py` | `@library` 接收素材归类和命名 | 物理位置、容量和路径限制留存储。改名、删除与两种导入同批对齐文件键。 |
| `@workflow` 的 `api/scientific.py` | `@library` 接收 FITS 源列表接口 | 节点结果和画布预览归工作流，文件租约和实际清理由存储提供。 |
| `@siril` 的 `extension/siril/routes.py`、`previews.py` | `@workflow` 接收工作流预览契约、状态语义和正式交接 | Siril 保留设置、命令元数据和处理，原入口及消费者同批切换。具体作业状态的唯一所有者在 C6 交接时固定。 |
| `@mcp` 的 `tools/catalog_client.py`、`tools/workflow.py` | `@library` 接收默认和匹配，`@workflow` 接收运行与产物语义 | MCP 负责回执校验和格式映射，业务规则与后台用例一起切换。 |

## 4. 并行实施和合入流程

| 合入批次 | 子 Agent 可并行处理的工作 | 集成时一起切换和验收什么 |
| --- | --- | --- |
| 0. 基线和契约 | 确定共同基线，导出现有注册、公开工具、节点目录和发布边界。主 Agent 按工作包准备独立工作树和测试位置，核对已有验证及本分支缺件。 | 确认写入权、测试端口、样例数据及 C1–C7 交接草案可由对应子 Agent 和消费者核对。 |
| 1. 宿主、开库和日志 | `@host` 做装配/分发，`@storage` 做状态、开库和资源分层。两个客户端按状态样例准备适配，其他能力可先做内部整理。 | 公共注册、库未打开可诊断、前端开库、已有库缺件并重试、关停/重启及实例隔离。基础请求日志与开库/连接关联同批。 |
| 2. 存储管理、素材、设备与项目 | `@storage` 分批完成工作区、缓存、容量和恢复。 `@library` 并行做导入/素材/校准及设备/项目，但按 C3 处理跨文件写入。 | 双入口导入及恢复、分类/校准、改名删除与回查、项目引用、设备组合和历史读取。涉及持久化的关键调用同批换接，不先提交绕开约束的消费者。 |
| 3. 画布、工作流和通用节点 | `@workflow` 整理宿主桥接、命令和通用节点。 `@frontend`、`@mcp` 按 C5 准备调用和联调，`@siril` 准备节点清单。 | 浏览器原生拖拽、工作流文件、新节点搜索和连线、图修订、实际队列和状态；含普通画布、Nodes 2.0、绘图和已有素材来源。 |
| 4. Siril、预览、正式结果和导出 | `@siril` 迁软件、进程、命令和节点族。按 C6 并行准备预览展示、产物交接、素材收录和导出。 | 启用/停用、候选预览并发/取消、全尺寸正式结果及两份输出；单图、统计、序列和后续各公开节点族按实际能力验收。 |
| 5. 完整界面、工具与发布 | 各子 Agent 继续其余在用调用、原名/新名与资料同步。主 Agent 整合接口生成物、前端构建产物、翻译、脚本和 CI。 | 在集成端口跑完整矩阵、独立 MCP stdio 与观察场景、Registry ZIP、wheel/sdist、安装与版本对齐。对未纳入首轮样例的现有能力同样给出证据。 |

第一批由主 Agent 先对齐 C1/C2 的状态、调用方、库身份与错误样例，再并行派发宿主装配和存储生命周期。MCP 可先按样例整理连接与状态回查，前端可先整理保持现有体验的请求边界。新的开库路由、公共就绪检查及前端/MCP 调用同批合入，再验证并发、缺件和重启。 [现行请求分发](../../../../../astrophoto/api/dispatch.py#L76)

这张表描述合并依赖。各模块可先用样例完成局部验证。跨模块行为以同一集成版本验证，开库、导入、画布和结果四条依赖链分别检查。源文件移动时同批更新引用、路由和注册、打包路径、测试及文档，并清理被替换的旧路径。用户允许新节点接线，验收按新接线构建。涉及数据结构或公开端点变化时列出明确消费者和事实差异。

## 5. 子 Agent 交付与主 Agent 合入

1. 主 Agent 使用子 Agent 工具创建或复用负责人，发送模块、批次、实际基线、授权写入路径、依赖契约和局部检查。需要真实宿主时再分配联调端口与测试数据根。
2. 交付时给出提交或 diff、每个旧文件的去向和其公开职责、跨模块交接及消费者更改。标注源码移动与对用户/Agent 可见的行为变化。
3. 明确验证方式与边界。列命令、实测行为、端口/构建/数据根、测试入口与证据路径，标记未执行、待复测和待用户确认。真实宿主、模拟宿主、源码检查分别记录。
4. 主 Agent 核对变更范围、提供方与消费者契约及局部证据，再串行合入完整批次，在 `8210` 或实际登记的集成端口复测。隔离端口只表示进程之间分开，端到端结果须来自同一集成版本。
5. 关闭批次需要可重复验证的调用链。发布阶段按当前发行说明构建两套产物，并在独立安装环境核对。实际发布按单独授权。 [双包发布](../../../../../docs/development/publishing.md)

主 Agent 派发任务采用以下格式。

```text
执行 <模块章节> 的 <批次>，以 <已核实基线> 为起点。
工作树 <路径>，允许写入 <路径清单>，按 C 编号领取提供方契约。
其他子 Agent 正在处理独立范围，保留他们和用户的编辑。涉及共享文件时向主 Agent 交接。
交付旧→新路径、函数与约束、测试证据和同批合入要求。
```

子 Agent 完成后交付以下信息。

```text
负责人和批次
基线与交付提交：
旧位置 → 目标文件 / 函数：
已采用的接口 C 编号与样例：
需要同步合入的消费者、生成物与测试：
验证环境（Host URL、数据根、库 ID）与结果：
未执行 / 待复测 / 待用户确认：
```

## 6. 全量验收边界

| 能力族 | 需要保留或按已确认目标接通的场景 |
| --- | --- |
| 宿主与系统 | 开库前后状态、错误一致性、启动/关闭/重启、同宿主并发和跨宿主拒绝、日志关联、运行中任务归属。 |
| 存储和 SQLite | 配置/身份、缺件、路径与实际权限、位置创建/更新/离线、容量/配额、缓存回收、任务恢复、现有工作区迁移和移除。 |
| 素材与设备项目 | 浏览器上传、宿主路径导入、失败回查和续传，素材/分组/分类/校准、设备类型与组合、项目树与引用，受管文件改名删除及恢复，查询和提交后通知。 |
| 工作流与节点 | 原生拖放和来源、保存及重新打开新工作流、MCP 画布变更与回执、绘图、原生队列、任务查看/取消、文件路径和预览收尾。 |
| Siril | 软件与命令目录、现有全部公开节点族、输入类型和全尺寸处理、预览和比较、批处理与进程退出、结果库收录、宿主目录导出。 |
| 浏览器、MCP、安装 | 前端面板与节点功能、代理/资源路径、两种宿主画布、MCP 工具/Skills/stdout 与目标发现、多实例和重启后任务回查；构建和离线安装验证。 |

知识检索、用户记忆、未实现的相机预设与其他规划产品能力按其需求设计。全量重构的完成校验覆盖现有实现和已确认的改动，明确保留计划中的未实现能力及其所有者。

## 7. 模块执行任务

### 7.1 宿主装配与公共 API

`@host` 管 V3 入口、宿主装配、公共 HTTP 注册与分发、系统状态和宿主日志。按[总控](#1-分派写入权与端口)使用本模块工作树和联调环境。候选函数名用来界定调用方向，接口字段随 C1、C2、C7 交接确认。

#### 1. 写入权与依赖

1. 本模块拥有根 `__init__.py`、`astrophoto/bootstrap.py`、`bundles.py`、`core/`、`system/`、公共 `api/{routes,contract,dispatch,security,errors,status}.py`，以及新 `host/{extension,bootstrap,bundles,events,native_dialog}.py`。
2. 旧 `api/storage.py` 和旧 `storage/operations.py` 归 `@storage`。原生选择器转入 `host/native_dialog.py`，共用任务调度转入 `system/operations.py`，由原文件所有者与接收方同批处理。实际库配置、打开和锁归存储。
3. `@workflow` 拥有 `host/{canvas_bridge,queue,workflow_files}.py` 与旧画布、调参、科学 API。`@siril` 拥有 Siril Bundle 实现和节点声明。`@integration` 根据公共注册与文件变更更新清单、架构测试和发行配置。

#### 2. V3 入口、装配与宿主事件

| 目标文件 | 函数与内部步骤 | 约束与迁移来源 |
| --- | --- | --- |
| `__init__.py` | `comfy_entrypoint()` 创建 V3 扩展对象、选用模块贡献，导出 `WEB_DIRECTORY`。把加载、装配和节点列表交给宿主包。 | ComfyUI 从仓库根发现扩展与前端构件。加载 Python 模块时只加载定义。 [现有入口](../../../../../__init__.py) |
| `astrophoto/__init__.py` | 扩展 Python 包入口。保持可被测试独立导入。 | 模块加载时不连接 PromptServer、数据库或软件。 [现有文件](../../../../../astrophoto/__init__.py) |
| `astrophoto/host/__init__.py` | 宿主装配包的导入入口。 | 保持模块路径明确，避免包级重导出造成循环。 |
| `astrophoto/host/extension.py` | `AstroPhotoExtension.on_load()` 读取 PromptServer、运行参数与宿主目录约定；复用现有 Runtime，或组装并注册。`get_node_list()` 汇总通用节点与 Bundle 清单，`_bind_runtime()` 把同一 Runtime 绑定给节点。 | 重复加载重用注册者，路由冲突显式失败。加载时装配并注册，开库成功后再接上数据库事件。 [V3 加载](../../../../../__init__.py) · [节点清单](../../../../../__init__.py) |
| `astrophoto/host/bootstrap.py` | `bootstrap(...)` 构造 `Runtime`，接收启动配置、宿主能力和可选 Bundle，装配生命周期对象、任务处理者及领域用例。`on_storage_ready(...)` 或等价回调接上开库后的依赖；关闭期间先停止收新工作，再协调模块释放。 | 单宿主一份 Runtime。失败记录原因并释放本次已取得资源。开库和锁的实际操作由 `storage/lifecycle.py` 执行；库锁顺序遵循存储契约。 [Runtime](../../../../../astrophoto/host/bootstrap.py) · [现有开库逻辑](../../../../../astrophoto/host/bootstrap.py) |
| `astrophoto/host/bundles.py` | `ProcessingBundle` 表达节点类型、软件状态、能力装配和关闭动作。`PreviewCapability` 的读取和撤销操作与工作流、Siril 同批对齐。声明路由贡献经总注册器处理。 | 显式表达可选能力是否存在。Siril 接收实际需要的临时目录、文件和处理能力，保持进程及缓存资源的归属。 [现有协议](../../../../../astrophoto/host/bundles.py) |
| `astrophoto/host/events.py` | `bind_library_events(db, host)` 或等价入口，订阅 DB 提交后的素材变化，发送 `astrophoto.library_changed`，在关闭时解绑。 | 每个已开库实例的绑定次数可核对。通知递送失败由宿主记录，数据库提交结果照实返回。 [宿主通知](../../../../../__init__.py) · [数据库提交回调](../../../../../astrophoto/database/manager.py#L173) |
| `astrophoto/host/native_dialog.py` | 迁入 `native_picker()` 的 Windows 原生对话框执行，返回选择、取消或不可用。存储路由绑定已校验参数。 | 本地部署条件与桌面可用性独立确认，取消不会创建目录。实际路径安全、存储归属和可用性由存储用例核对。 [现有选择器](../../../../../astrophoto/storage/routes.py) |

#### 3. 公共 HTTP 文件

| 目标文件 | 函数与内部步骤 | 约束与迁移来源 |
| --- | --- | --- |
| `astrophoto/api/__init__.py` | 公共 HTTP 包入口，能力路由通过具体子模块引用共用机制。 | 保持可安全导入。 [现有文件](../../../../../astrophoto/api/__init__.py) |
| `astrophoto/api/routes.py` | `route_specs(runtime)` 收集能力路由。 `register_routes(route_table, runtime)` 应用 `/astrophoto/v1`、核对方法与路径占用、保留特定路由顺序，再挂载相应适配器。记录声明供清单生成。 | 开库、素材、设备、软件、工作流各自维护契约。确保项目字面量路径先于 catalog 通配路由。JSON、流和 WS 通过适用协议分发。 [现有注册器](../../../../../astrophoto/api/routes.py#L23) |
| `astrophoto/api/contract.py` | `RouteSpec`、`HttpCall`、基础输入和输出模型。`parse()` 独立校验 path/query/body，交付已解析参数。`serialize()` 验证生产端回执。路由显式登记调用方、库就绪要求、访问规则和正文/响应协议。 | 输入结构由模型验证。设备专用字段错误由设备能力表达，通用契约保持可供其他能力复用。实际资源和修订由对应业务层检查。 [契约类](../../../../../astrophoto/api/contract.py#L84) · [设备专用转换现状](../../../../../astrophoto/api/contract.py#L71) |
| `astrophoto/api/dispatch.py` | `handler(runtime, spec)` 建请求编号，依次检查授权、调用方、就绪和实例，再解析请求并执行。JSON 读取有长度限制，直传流以已验证的元数据和流交给能力。阻塞工作移出事件循环。 | 将当前依赖 `snapshot` 和 `init_storage` 函数对象的特例改为明确路由策略。未开库可以查状态并由前端开库，业务读取/写入遵循库身份。204、二进制和 WS 保留各自语义。 [现有分发](../../../../../astrophoto/api/dispatch.py#L36) |
| `astrophoto/api/security.py` | `trusted_deployment()`、`direct_local_request()`、`authorize_*()`、`is_agent()` 判定宿主部署、实际来源、浏览器来源和 MCP 调用类别。 | 按当前单用户、直接回环边界执行访问规则。Origin、转发头、目标实例和浏览器/Agent 的条件继续有测试覆盖。 [现行访问策略](../../../../../astrophoto/api/security.py#L17) |
| `astrophoto/api/errors.py` | `storage_error_response()` 或等价入口，统一状态码、错误体和请求编号。保留有意义的已知错误详情，由能力提供特定错误语义。 | 输入错误、环境故障、数据库/磁盘忙与结果未知可区分。失败恢复由持有业务资源的用例处理。 [现有映射](../../../../../astrophoto/api/errors.py#L19) |

#### 4. 系统状态、任务和低层共用文件

| 目标文件 | 函数与内部步骤 | 约束与迁移来源 |
| --- | --- | --- |
| `astrophoto/system/routes.py` | 状态接口调用只读状态用例，并按统一响应模型返回。 | 未打开数据目录时可识别宿主。 [现有状态入口](../../../../../astrophoto/system/status.py) |
| `astrophoto/system/schemas.py` | 状态响应表达扩展 ID、版本、注册状态、能力、存储阶段及可用时的库 ID。 | C1/C2 统一前端和 MCP 的响应样例。宿主身份、库身份和可写状态分别核对。 |
| `astrophoto/system/status.py` | 迁入 `status_payload()`、`capabilities()`、`storage_capabilities()` 的系统汇总。读取已注册节点、路由、开库快照与软件可用性，形成面板和 MCP 可读状态。 | 查询过程保持只读；处理能力由软件实际状态提供。未打开、失败和已就绪各有明确结果。 [现有状态](../../../../../astrophoto/system/status.py) · [能力汇总](../../../../../astrophoto/system/status.py) |
| `astrophoto/system/operations.py` | 从 `Operations` 抽共用任务接受、调度、状态记录交接和关停。能力注册自己的处理和恢复入口，状态记录仍经相应持久层读取。 | 任务号、成功或失败终态及原任务回查可追踪。迁移与导入的文件/DB 恢复交实际用例。 [现有调度](../../../../../astrophoto/storage/operations.py#L270) |
| `astrophoto/system/runlog.py` | 计划 `start_host_logging()`、`log_step()` 和 `close()` 或等价入口。初始化宿主写入器、关联请求和步骤、处理积压并释放。 | 宿主与 MCP 共用关联规则及字段、各自写入。故障、轮转及 stdout 边界按[日志设计](logging-design.md)验证。 |
| `astrophoto/core/config.py` | `AppConfig`、`load_config(environ)` 解析启动元数据和路径参数。持久库设置转入存储，软件专属设置和预览相关数据由对应所有者接收。 | 配置解析与实际数据目录检查分离。保留独立测试数据根的启动入口。 [现有启动配置](../../../../../astrophoto/core/config.py#L25) |
| `astrophoto/core/paths.py` | `data_home(environ)` 从运行用户默认值或隔离测试路径取得绝对路径，非法配置返回明确错误。 | 只解析路径，磁盘与库状态交存储。 [现有路径解析](../../../../../astrophoto/core/paths.py#L10) |
| `astrophoto/core/fileio.py` | 复用 `read_json()`、`write_json_atomically()`、`sync_directory()` 的共用底层原语。读取已定位的路径，按需原子写入并报告 I/O 结果。 | 调用方持有文件语义、Schema、路径验证和锁。与 `@storage` 同批迁移现有跨层调用。 [现有文件 I/O](../../../../../astrophoto/core/config.py#L43) |
| `astrophoto/core/errors.py` | 保留 `AstroPhotoError`、`ConfigurationError`、`StorageError` 或同等公共类型，容纳错误标识及有界详情。 | HTTP 状态码和发送由 API 层处理。 [现有错误类型](../../../../../astrophoto/core/errors.py#L4) |
| `astrophoto/core/__init__.py` | 共用代码包入口，供任一层独立导入。 | 不导入宿主和业务服务。 [现有文件](../../../../../astrophoto/core/__init__.py) |

#### 5. 迁移批次与验收

| 批次 | 迁移切面 | 完成条件 |
| --- | --- | --- |
| H1 | 根入口和 V3 运行装配，声明边界与状态提供者。 | 首次加载、重复加载、节点注册、路由冲突、失败清理和关停各可核对。 |
| H2 | C1 公共注册、校验、分发及权限。各能力提供具体契约。 | HTTP 清单与实际注册一致，授权、请求大小、错误和不同传输方式验证。与总控一起同步路径变更到构件检查。 |
| H3 | C2 委托存储生命周期。前端和 MCP 消费状态，DB 提交通知随成功开库绑定。 | 开库前识别宿主，缺件及时反馈，开库并发共享，关停或重启后数据归属正确。 |
| H4 | C7 逐批接入操作日志与错误关联。 | HTTP、工具和步骤可追踪，未确认与已知失败保持区分；复核注册和前端/包加载。 |

优先使用 `tests/backend/test_core.py`、`test_status.py`、`test_bundle_contract.py`，以及 `tests/integration/test_http_dispatch.py`、`test_status_api.py`、`test_host_runtime.py`。交付含旧文件去向、公开接口和错误样例、C1/C2/C7 交接、实际局部验证，以及真实宿主待总控核对的范围。 [清单与快照测试](../../../../../tests/packaging/test_api_inventory.py)

### 7.2 存储与 SQLite

负责数据目录生命周期、工作区、实际文件、容量、缓存、持久化作业资源和 SQLite 基座。按[主 Agent 分派安排](#1-分派写入权与端口)安排独立环境和接口交接，可独立核对来源、输出、失败时保留的资源和验收证据。下文函数名为设计候选，沿用现有能满足契约的入口。 [需求 R1–R3](requirements.md) · [存储领域基线](../../../../../docs/domains/storage.md)

#### 1. 写入权与交接

| 范围 | 所有者与交接 |
| --- | --- |
| `astrophoto/storage/`、`astrophoto/database/` 和旧 `astrophoto/api/storage.py` | @storage 写入存储能力、路径与文件原语、数据库连接和持久约束。涉及素材、设备、项目模型的字段与约束，先让 @library 核对业务语义，再由 @storage 合并持久层变更。 |
| 宿主装配、公共分派与系统调度 | @host 持有宿主入口、注册、关闭回调和 `system/operations.py`。@storage 交付开库与关闭服务、存储 RouteSpec、可读取的生命周期状态和存储迁移处理者，双方同批接好调用。窗口选择通过宿主适配，选中的路径仍由存储用例决定能否使用。 |
| 导入和素材登记 | @library 决定导入输入、文件分类和名称、设备及校准规则、入库及删除恢复。@storage 提供工作区、容量预留、来源核对、暂存与发布；SQLite 会话以调用者的一次业务事务为单位。 |
| 节点预览、正式结果与导出 | @workflow 决定何为当前正式结果并核验来源、处理版本和结果用途。@storage 提供版本文件发布与读取租约，导入调用方复制受管副本，导出调用方使用宿主批准的输出位置。 |
| 界面与 Agent | 前端通过共享状态和写接口发起开库与维护。MCP 只通过公开接口查状态及获准的业务，库未打开时提示用户打开面板。@host 与对应客户端窗口同步接口和实例状态。 [当前 MCP 探测](../../../../../mcp/src/astrophoto_mcp/runtime/target.py) |

在自己的窗口写上述所有者负责的文件与对应独占测试。同一文件需要其他窗口更改时先交接返回值、状态、锁顺序和用例入口，由该文件所有者合并；端到端测试由链路承接者写。业务代码、消费者、路由清单、打包路径和权威文档按批同步。 [工程约束](../../../../../AGENTS.md)

#### 2. 磁盘布局与未决边界

| 内容 | 现行事实 | 目标与切换 |
| --- | --- | --- |
| 根定位 | 默认运行用户的 `~/.astrophoto/`，开发和运行可由 `ASTROPHOTO_HOME` 指定。初始根用 `config/roots.json` 和锁协调有效根。 | 产品目标以运行用户的 `%USERPROFILE%\.astrophoto` 为固定数据根，首开请求使用宿主解析的路径。隔离测试数据根继续由开发环境配置。 |
| 主配置与身份 | `config/manifest.json` 记录实例、初始工作区、格式和初始化结果；`settings.json` 记录设置、默认工作区等。SQLite 持久实例标识用于交叉核对。 | `config/config.json` 是目标方案。先完成接口化开库，并以现行布局验证中断恢复。合并配置和实际目录切换按独立批次确认。 |
| 素材位置 | 首建 `storage/Local/`，目录标记绑定库和位置 ID，`objects/`、`outputs/`、`.staging/` 管理文件。数据库登记多个本地工作区和相对文件键。 | 场景页拟改初始位置布局。现有容量、移除、迁移和离线重定位都有现行契约，按能力迁移；位置数量、路径字段和默认策略在物理布局切换时核对。 |
| SQLite、恢复与运行文件 | `database/assets.db` 及 SQLite WAL 伴随文件，`runtime/locks/`、位置身份记录、缓存和搬迁计划。 | 文件操作提供归属证明和恢复记录，持久作业以数据库登记为准。恢复记录归档位置和格式随用例切换，日志格式由[公共日志设计](logging-design.md)维护。 |
| 整库搬迁 | 现有 HTTP 只做预检，`python -m astrophoto.storage.data_root move/rollback` 停机执行。有效根和原入口通过目录登记及目标链接关联。 | 与用户固定根目标冲突的 CLI 能力待明确处置。批 1 保留现行维护契约和恢复证据，正式切换时同步命令、预检及文档。工作区迁移与整库搬迁分别评审。 |

已有库缺主配置、数据库或无法确认原素材位置时，R2 要求报告缺项并保留现场。证据完整的首次未完成初始化可继续原实例。结构改版只在明确隔离的开发或测试根重新初始化，每一批只有一个有效布局和用例入口。数据备份或恢复的产品入口留待另外确认。 [现行布局及离线维护](../../../../../docs/domains/storage.md#就绪检查与位置记录) · [目标数据目录](../../../../../docs/product/场景/AstroPhoto 数据目录 生命周期.md) · [设计与待确认项](storage-design.md)

#### 3. 生命周期与 HTTP

##### `astrophoto/storage/routes.py`

公开 `storage_routes(lifecycle)`，把状态查询、打开、设置、工作区、容量、缓存、目录浏览和迁移声明注册到公共分派。候选 `GET /astrophoto/v1/storage` 读取生命周期状态；就绪后读取 `snapshot()` 的工作区明细。候选 `POST /astrophoto/v1/storage/open` 提交一个由宿主配置定位的打开请求，无路径输入。同一宿主并发返回同一次尝试的状态或回执。公开路由明确是未开库仍可用还是需要已打开的服务。已有 `POST /storage/init` 的活动实例检查和安全补目录是单独维护操作，切换名称和调用方时保留该语义。

保留现有操作的目标归属。位置顺序与额度交给 `config.py`、`capacity.py`，本机目录浏览交给路径能力，原生文件选择由宿主执行后返回结果，素材组路径查询交给 @library。任务列表由公共调度回读各能力投影，迁移和整库预检分别交对应维护用例。 [现存存储路由清单](../../../../../astrophoto/storage/routes.py) · [运行时门槛](../../../../../astrophoto/api/dispatch.py#L76) · [现有 API](../../../../../docs/api/http/contracts.md#状态与存储)

##### `astrophoto/storage/schemas.py`

候选 `StorageStatus`、`OpenStorageRequest`、`OpenStorageReceipt`、`StorageSnapshot` 和各操作的请求、响应模型。校验严格空体或空对象规则、UUID、有限数值、额度以字节为单位及 null 的含义、修订号、缓存清理范围和迁移输入的互斥形式。为失败报告提供阶段、已有错误码、必要的安全提示和关联编号。现有请求中的类型约束移出路由，路径归属及是否可写由实际执行者校验。动作最终状态、授权限制和物理在线状态各自表达，避免从 HTTP 受理推导已开库。 [现有字段检查](../../../../../astrophoto/storage/routes.py) · [类型契约机制](../../../../../astrophoto/api/contract.py#L84) · [技术栈](tech-stack.md)

##### `astrophoto/storage/lifecycle.py`

候选 `status()`、`open()`、`close()`。装配时只有内存状态。查询从生命周期持有者读取未打开、打开中、已打开、失败或关闭阶段。未打开时不创建目录、SQLite 或工作线程。完成磁盘初始化标记只能说明布局已准备；已打开需有效根、配置、SQLite 和必要恢复均通过。

1. 原子登记一次打开尝试。相同宿主并发共享在途结果，已打开时回读原状态。受理后允许独立查询，失败处理完成后用同一入口重试。
2. 将阻塞步骤交工作线程。解析宿主指定根，持有实例与根占用锁，判别首建、旧库、未完成初始化或证据缺失。开库检查与补建严格区分这四类。
3. 调用打开资源、验证元数据和恢复的入口。向宿主交回实际实例 ID、已绑定的运行时和数据库事件接点，随后原子发布可用状态。
4. 失败保留原错误、阶段、诊断编号和已有磁盘内容。已创建的资源按拥有者关停。不能证明后台写入已停止时保留占用锁及可清理对象；先完成清理，再接收新的打开尝试。
5. 关闭先停止接新工作，等待或取消现有任务，再清理已确认空闲的临时资源、关闭 SQLite、释放根与实例锁。只重试未完成的释放步骤。日志用[统一规则](logging-design.md)关联开库与关停。 [现行启动](../../../../../astrophoto/host/bootstrap.py) · [现行关停](../../../../../astrophoto/storage/runtime.py#L292)

##### `astrophoto/storage/runtime.py`

保留已打开实例的资源容器，持有根、实例标识、数据库管理器、工作区、容量、缓存及节点结果资源。候选 `open_resources()` 负责取得物理资源和有序调用准备、恢复接点，`snapshot()` 只读聚合，`ensure_layout()` 检查活动库并只补齐已核实的空子目录，`close_resources()` 负责实际释放。业务服务构造由 @host 注入；素材改名、删除、导入写入意图各由业务所有者通过恢复接点处理。

保持工作区租约与配置锁下重新核对目录身份、启用列表和默认位置。活动锁目录被替换、数据库或已登记文件缺失、存在冲突写入时拒绝修补。状态读取跳过确实不可访问的卷，内部错误继续传播。不能确认任务停止时延迟缓存和数据库清理。 [现有装配和恢复](../../../../../astrophoto/storage/runtime.py#L49) · [活动实例自检](../../../../../astrophoto/storage/runtime.py#L230) · [快照与关闭](../../../../../astrophoto/storage/runtime.py#L268)

#### 4. 路径、配置与工作区

##### `astrophoto/storage/config.py`

承接 `load_storage_settings()`、`write_storage_settings()` 和设置模型。持久 JSON 在读取时验证结构与版本，修改在配置锁内按 `expected_revision` 比较，再写同目录暂存、同步、原子替换。默认位置、优先顺序、容量和 Cache 策略保持事务前的验证条件；写失败报告未提交或需回查。平台环境根和软件设置分别由 @host、软件集成负责。复用 `core` 的通用原子文件辅助函数，科学预览设置若改所属方则同批迁消费者。 [现有配置和原子写入](../../../../../astrophoto/core/config.py#L43) · [位置策略处理器](../../../../../astrophoto/storage/routes.py)

##### `astrophoto/storage/initializer.py`

复用 `check_data_root()`、`ensure_top_level_directories()`、`ensure_data_root()`、`load_or_create_manifest()`、`claim_directory()` 的当前布局能力。首次建立时给根和首个位置固定 ID，核验空目录或可证的未完成空布局，使用排他创建及原子文件替换，不覆盖未知实体。身份标记缺失、错误、不可读分别编码。持久化完成标记在配置、SQLite Schema 和默认位置都确认后写入；作业恢复由生命周期另行确认。暂存清理只识别本实例的确定文件。 [初始化与锁](../../../../../astrophoto/storage/initializer.py#L36) · [身份标记](../../../../../astrophoto/storage/initializer.py#L149)

##### `astrophoto/storage/data_root.py`

保留 `DataRoots.open(root, factory)` 的根登记、活动根辨别和持锁发布，将宿主触发迁到生命周期服务。根目录目录表锁 → 实例占用锁 → 根宿主锁，持有期和释放顺序沿用现行协调。占用返回 `STORAGE_BUSY`；身份或位置不能确认的快照必须保留。工厂失败或登记失败时保留原错误；无法完成清理的资源继承其占用锁。 [当前开库协调](../../../../../astrophoto/storage/data_root.py#L193)

现存 `plan()`、`move()`、`rollback()` 和命令入口按离线维护能力单列。停止宿主，锁内核对已登记对象、活动任务、目标空目录及容量，使用 SQLite 一致性备份，复制校验后持久更新有效根。保留旧快照、根外工作区和用户原件。激活提交前失败使用旧根，提交结果未知先读登记；新根可写打开后不能回滚旧快照来覆盖新写入。仅在固定根产品契约确认后决定退役范围。 [离线计划与搬迁](../../../../../astrophoto/storage/data_root.py#L279) · [回滚](../../../../../astrophoto/storage/data_root.py#L492) · [维护命令](../../../../../astrophoto/storage/data_root.py#L567)

##### `astrophoto/storage/locations.py`

`WorkspaceRegistry` 保留 `get/list/ordered/require`、`register`、`validate`、`update`、`relocate`、`remove/unregister_empty` 和 `rebind_workspace`。位置登记用路径归一化、重叠检查、空目录声明和库/工作区标记，再登记数据库并保存卷与目录证据。活动目录按现场标记及已记载的设备/目录身份核对。展示区分在线、离线、只读、部分缺失、禁用、迁移中和身份错误；使用时再按读或写检查实际资源。

修改名称和启停按位置修订；改默认按配置修订并确认可写。租约内保护最后/默认位置、关联的受管文件和在途作业。离线重定位核对目标身份与已有登记文件，只改路径登记；允许部分缺失需明确选项。空位置注销与带迁移注销分别委托持久化操作，源目录中的未登记文件保留。多位置操作按固定 ID 顺序取租约，再协调配置、容量与短事务。 [登记与校验](../../../../../astrophoto/storage/locations.py#L237) · [位置更新与迁移保护](../../../../../astrophoto/storage/locations.py#L342)

##### `astrophoto/storage/paths.py`

保留 `checked_path()`、`canonicalize_root()`、`ensure_local_volume()`、`safe_join_workspace()`、`volume_identity()` 和 `rename_noreplace()`。在实际 I/O 前确认绝对路径、同一受管根、合法相对键与本地卷；拒绝软链接、结点、网络盘、系统目录、路径重叠和替换已有目的。Windows 卷用挂载标识，不以盘符推断是否为同一卷。目录浏览保留受控的根和普通条目读取，浏览结果由最终业务用例独立验证。保留仅针对已知 Windows 文件占用错误的短重试。 [现有路径原语](../../../../../astrophoto/storage/paths.py)

##### `astrophoto/storage/manager.py` 与 `aggregation.py`

`manager.py` 提供 `source_stat/fingerprint`、`choose_space`、`stage_copy/verify_staged/file_hash`、`publish_object`、`remove_stage` 和 `resolve_managed`。只读打开源文件，复制前后核对身份，独占创建暂存并同步，按需要校验散列。发布前复验目的和租约，跨卷先复制到目标卷暂存，最后同卷排他发布。受管路径由工作区 UUID 与相对键解析，引用源文件只读。写入意图、数据库登记与外部文件的补偿由业务执行者协调，文件原语只清理自己已确认的对象。 [现有复制与发布](../../../../../astrophoto/storage/manager.py#L42)

`aggregation.py` 提供 `collect_files()` 与 `aggregate()`。按输入顺序准备文件集，只展开目录一层，按大小写无关冲突生成不会覆盖原名的临时名称，复制后再核对快照。返回租约和来源到目标的映射，由调用者释放。节点入口与输出语义归 @workflow。 [文件集实现](../../../../../astrophoto/storage/aggregation.py#L14)

##### `astrophoto/storage/capacity.py` 与 `import_planner.py`

`VolumeCapacity` 保留 `snapshot/configure/select_workspace/check/reserve/recheck/materialized/committed`。按物理剩余、卷额度和位置额度分别计算。预留实际待写字节与受管净增长，已物化字节从预留扣除以免双计；业务事务提交后再减少受管预留。失败或取消释放租约，发布和事务提交前重查。相同卷搬迁也占目标位置额度。位置策略整批按预期修订号提交。 [容量管理](../../../../../astrophoto/storage/capacity.py#L103)

`import_planner.py` 保留物理目标分配 `plan_import()`、`PhysicalWriters.claim()` 和目标路径限制核查。普通任务按优先位置寻找能接纳全部文件的目标，明确选定并行目标时按容量和实际设备分配，未知或共享设备收归同一写入队列。素材类别选目录、业务命名与输入分类归 @library；存储校验候选键、卷、路径长度、冲突和实际写入配额。规划结果只作预检，真实写入前重核。 [物理写入计划](../../../../../astrophoto/storage/import_planner.py#L189) · [目录分层决定](repository-structure-plan.md#4-关键旧文件的职责去向)

#### 5. 缓存、作业和结果交接

##### `astrophoto/storage/cache.py`

保留 `CacheManager.status/configure/store/read_entry/scratch/clear_owned_cache/clear_after_session` 及条目租约。区分宿主 session temp、可配置缓存和数据根内的节点结果子树。数据块和归属描述都验证后才可读取；选择缓存路径校验重叠，配额覆盖已确认缓存和在途暂存。清理按归属、文件指纹和租约判断，跳过活跃条目，回执列已清理、跳过或失败。关闭只清理已停止消费者的缓存。 [缓存查验](../../../../../astrophoto/storage/cache.py#L53) · [暂存租约](../../../../../astrophoto/storage/cache.py#L139) · [配置与清理](../../../../../astrophoto/storage/cache.py#L236)

##### `astrophoto/storage/node_results.py`

保留 `NodeResultStore.for_scope/retire/recover`、`NodeResults.prepare/publish/publish_previews/publish_version/discard_version`。按规范 UUID 选作用域，在本作用域暂存并验证完整文件集，再发布版本或替换当前集合。失败时恢复前次已发布结果；过期作用域拒绝新发布。@storage 提供候选 `lease_version(scope, version)`，将已核验版本安全交给入库和导出，退休、清理和关停等待活跃读取释放。现有代码有版本发布和清理，读取租约属于目标接口。 [节点结果实现](../../../../../astrophoto/storage/node_results.py#L18)

正式结果交接从 @workflow 的运行回执取得作用域、版本和产物，存储验实际路径和文件版本。入库由 @library 使用受管发布与登记事务创建独立素材，缓存版本释放后它仍可读；导出由适配器从同一版本读取，输出使用宿主配置。已有 `FormalOutput` 工作区产物仍要支持其登记、读取及迁移，或在完整批次确认替换。 [现有版本发布](../../../../../astrophoto/storage/node_results.py#L116) · [现有正式结果登记](../../../../../astrophoto/assets/library/service.py#L150) · [首轮故事](first-acceptance-story.md)

##### `astrophoto/storage/operations.py` 的职责迁出与接点

目标的公共调度落在 @host 的 `astrophoto/system/operations.py`。保持 `find/create/get/status/recent_receipts/submit/cancel/retry/recover/close` 的职责分布。先持久登记作业与幂等键，再派发；短任务号与原作业对照在同一事务落库，回执未知时查原 ID。使用操作级执行锁防止两个线程或恢复入口运行同一持久作业。登记后调度失败保留可回读原任务；提交位置切换后只完成恢复清理。公共调度按已注册处理者调用素材恢复与工作区迁移，存储提供操作锁和恢复上下文，不直接构造其他业务服务。

素材的重试、逐项回执与直传恢复归 @library，存储迁移的文件状态和可清理性归 @storage。事务内写阶段的入口接收调用者的 Session，状态和登记一并提交。正常关闭设置取消并等待执行者，启动失败清理保持原持久作业；就绪前注册恢复处理者。 [现有作业入口](../../../../../astrophoto/storage/operations.py#L29) · [调度和恢复](../../../../../astrophoto/storage/operations.py#L199) · [关闭和阶段处理](../../../../../astrophoto/storage/operations.py#L244)

##### `astrophoto/storage/migration.py`

保留 `WorkspaceMigrationService.preflight/start/run/remove_location/discard_target` 与按任务 ID 的回读、取消和重试。三条写路径各有提交点。

1. 全量迁移到新空目录，锁内冻结路径、身份、容量和文件快照。校验副本后在一次短事务重绑同一工作区，并记录 `committed`。随后只清理验证过的受管源副本。
2. 部分迁移到已有位置，预检冻结分组、计划、方案及配额。提交重核计划并持久登记任务；逐组验证和转移登记，取消保留已完成组并撤销可证明归属的未提交副本。
3. 带迁移删除位置，获得源和目标租约，迁移受管对象及正式结果回执，再完成源清理和注销。仅当最后默认位置已妥善切换后注销旧记录；进度和清理可按任务恢复。

目标清理先核属并回显清单，确认后移除已验证的暂存或目标文件。计划过期与计划损坏、调度失败与提交失败、复制校验失败与已切换待清理分别报告。重复请求使用原任务及持久计划。整库搬迁的所有者是 `data_root.py`。 [位置维护提交](../../../../../astrophoto/storage/migration.py#L137) · [预检](../../../../../astrophoto/storage/migration.py#L332) · [三种执行](../../../../../astrophoto/storage/migration.py#L460) · [目标清理](../../../../../astrophoto/storage/migration.py#L904)

#### 6. SQLite 文件分工

| 文件 | 入口、约束与所有权 |
| --- | --- |
| `astrophoto/database/manager.py` | `initialize()/health()/session()/backup()`。校验文件归属、SQLite 格式、Schema 版本、外键和伴随文件；验证 WAL，短写事务使用独立 Session，磁盘 I/O 在事务外。只在身份确认的首建时创建业务库。备份用 SQLite Backup API 导出并核验，无覆盖发布。快照只代表 SQLite，素材文件一致性由对应维护用例保障。 [数据库管理器](../../../../../astrophoto/database/manager.py#L112) |
| `astrophoto/database/models.py` | 共用 `Base`、单库身份、位置、物理文件、位置相对键和作业登记。维护位置归一化唯一、同位置同键唯一、外键及任务幂等约束。表示写入结果，写入时机由各用例决定。 [核心持久模型](../../../../../astrophoto/database/models.py#L7) |
| `astrophoto/database/library_models.py` | `AssetAttributes/LibraryRecord/AssetImportFrame/FormalOutput` 与引用查询。区分素材记录和物理位置，保留上传/导入记录、正式产物相对键和来源。@library 确认登记与回收语义，@workflow 核对产物契约。 [素材持久模型](../../../../../astrophoto/database/library_models.py#L9) |
| `astrophoto/database/catalog_models.py` | 分类、采集参数、校准和项目树映射；使用现有名称、所属关系、项目树和唯一约束配合上层业务校验。@library 持有领域规则和查询、写入。 [目录模型](../../../../../astrophoto/database/catalog_models.py#L39) |
| `astrophoto/database/equipment_models.py` | 设备、组合、修订与归档字段，维持类型不变等持久约束。参数和组合合法性由拥有方决定，新增表和触发器同批检查初始化和 Schema 校验。 [设备和组合模型](../../../../../astrophoto/database/equipment_models.py#L9) |

业务写入各自决定事务边界。文件发布后数据库状态不确定时按作业和归属记录回查，数据库结果已提交后不能通过删除文件来撤销。只有 SQLite 所有者管理 WAL 和连接生命周期。 [现有事务入口](../../../../../astrophoto/database/manager.py#L167)

#### 7. 迁移顺序与交付证据

| 批次 | @storage 的变化与同批依赖 | 通过条件 |
| --- | --- | --- |
| 1 装配与开库 | 迁存储 RouteSpec 和契约，抽离生命周期，保留现行磁盘布局。与 @host、前端、MCP 同批切换初始化入口、未开库识别、开库后事件和关停。 | 启动后查询可用。首开创建、既有库打开、缺件与占用可观察。同宿主并发只有一份初始化，失败可用原入口重试。 |
| 2 软件就绪 | 向 @host 与 Siril 提供缓存、配额及可写位置接点；停用和未开库状态稳定传递。 | 软件设置可查询，未就绪不会误开库，重新启用后可取已验证的处理目录。 |
| 3 素材导入 | 与 @library 切分业务命名、物理计划、文件发布和持久任务处理。与 @host 接同一持久调度。 | 两种上传入口登记一次且任务可回查。覆盖多源多路径方式、重复提交、源变化、暂存失败和重启恢复。 |
| 4 画布与来源 | 给 @workflow 提供合规路径解析和临时文件集租约。 | 选择来源和拖拽不会新增登记。源文件不可访问时由节点报告真实原因。 |
| 5 正式处理、入库、导出 | 交付节点结果版本的读取租约及关闭顺序，由 @workflow、@library 同批切换产物与入库。 | 两个验收轮从同一运行版本入库与导出，发布失败后旧结果仍可读，释放缓存后新素材及导出文件仍存在。 |
| 6 其他能力与发布 | 完成位置策略、缓存管理、部分/全量迁移及删除重定位的其余契约。物理布局、固定根及离线维护的改动独立核准后同批更新。 | 既有非 FITS 存储场景、所有权与轮转回归通过，公开路由和构件清单与源码一致。 |

复用隔离库测试。每批记录命令、实际数据根/宿主身份、场景、HTTP/作业回执、前后文件归属与 SQL 记录、源文件保留情况，以及未执行范围。至少覆盖以下用例矩阵，真实宿主体验只在联调实测后报告。 [验证约定](../../../../../docs/development/testing.md)

| 场景 | 验收证据 |
| --- | --- |
| 首次打开、幂等重开、HTTP 授权失败和同宿主并发 | 状态变化、单实例 ID、一个写入序列，未授权和只读查询不写盘。改造入口后补齐现有用例的真实触发。 [HTTP 初始化与失败测试](../../../../../tests/integration/test_storage_init.py#L151) |
| 已有库缺配置或数据库、身份冲突、目录锁冲突、重试关闭 | 失败阶段和错误码，原素材未改，外部宿主持锁时不发起恢复。工作者未停止前不释放锁，恢复条件满足后可继续。 [锁与清理测试](../../../../../tests/backend/test_storage_init.py#L172) · [基库与不兼容测试](../../../../../tests/backend/test_storage.py#L144) |
| 位置状态、重定位、容量、全量与部分迁移、带迁移注销 | 记录 before/after、受管副本摘要、容量与任务终态。源路径变化、目标冲突、取消与重启均以原任务确定实际阶段；清理限于拥有文件。 [位置策略 HTTP](../../../../../tests/integration/test_storage_api.py#L398) · [迁移中断与跨卷测试](../../../../../tests/backend/test_storage.py#L619) · [移除迁移 HTTP](../../../../../tests/integration/test_storage_api.py#L918) |
| Cache 范围、并发读取及正式结果 | 使用租约的缓存保留，停止后按归属清理；作用域退休拒绝发布。正式版本读者和入库副本的有效期分别可查。 [缓存测试](../../../../../tests/backend/test_storage.py#L252) · [节点结果测试](../../../../../tests/backend/test_node_results.py) · [结果交接集成](../../../../../tests/integration/test_siril_api.py#L160) |
| SQLite WAL、唯一键、外键、并发写入、备份及文件发布中断 | 无效 Schema 保留，事务失败前后 SQL 和文件归属一致，重开可回读原作业，备份一致。 [事务与备份测试](../../../../../tests/backend/test_storage.py#L195) · [在线任务中断测试](../../../../../tests/integration/test_direct_import.py) |
| 现行整库维护或其确认后的退役 | 保留时验证转移前后实际有效根、源快照、目标、回执、失败及可回滚状态。正式退役时验证命令、预检及文档同批同步，原库文件保留。 [搬迁基线](../../../../../tests/backend/test_storage.py#L947) · [失败回执](../../../../../tests/backend/test_storage_init.py#L628) |

### 7.3 素材设备与项目

`@library` 负责 `astrophoto/assets/` 和 `astrophoto/equipment/`。前端用户、MCP 工具和 ComfyUI 节点通过同一业务能力查询与写入素材、校准、设备、设备组合及项目。首轮贯通前端直传和 MCP 宿主路径导入一张 FITS，再把正式处理结果复制入库。其余在用操作按下列清单迁移和验证。 [首轮验收故事](first-acceptance-story.md) · [全仓文件组织](repository-structure-plan.md) · [主 Agent 分派安排](#1-分派写入权与端口)

#### 1. 写入权与依赖

| 资源或决策 | 所有者与调用方式 |
| --- | --- |
| 素材身份、分类、校准、导入任务、项目和文件位置登记 | `assets/` 的用例选择写入范围并持有事务。`queries.py` 查询，`writes.py` 使用调用者传入的会话。前端和 MCP 查同一后端状态。 |
| 设备、设备组合、历史绑定 | `equipment/` 验证当前设备及组合成员。素材保存绑定时的快照。删除设备时，设备用例在同一事务中调用素材拥有的解除关联操作，再删除设备。 |
| SQLite 模型、约束、Session 和提交结果 | `@storage` 维护 `database/`。`@library` 维护上述业务变更及 SQL 查询、写入函数。涉及表、索引、约束或通知钩子变化时，先与 `@storage` 对齐事务和恢复语义。 |
| 文件写入、锁、容量、恢复记录和缓存 | `@storage` 提供工作区身份、租约、容量、路径保护、暂存和文件发布原语。素材用例决定文件归属、名字、发布顺序及如何核对本次中断操作。文件路径移动不授权外部原件删除。 |
| HTTP 和客户端 | 各能力定义 `routes.py` 和专属 `schemas.py`。公共 `api/` 提供 `RouteSpec`、公共授权、解析、错误映射和集中注册。MCP 工具声明可继续表达用户输入、会话及回执，业务默认值和成功判断交后端。节点在同进程调用公开用例。 |

下文「保留」表示继续使用该源码位置，入口和内部依赖仍按目标调整。「迁入」表示旧位置及目标。每条引用指向现有来源，新增路径是规划。现有空包的 `__init__.py` 只保留包说明，供注册器导入各自公开路由。

#### 2. 导入和上传

| 目标路径 | 入口与内部责任 | 旧路径、依赖或消费者 |
| --- | --- | --- |
| `assets/imports/__init__.py` | 保留包及共享 `MAX_FILES`。请求、来源扫描和浏览器清单共用文件数量上限。 | [现有导入包](../../../../../astrophoto/assets/imports/__init__.py#L3) |
| `assets/imports/routes.py` | 保留 `routes()`、`submit()`、`preview()`、`status()`、`retry()`、`catalog_import()` 和短任务查询。登记宿主路径、预检、取消、剩余重试与素材路径查询。调用用例，提交返回标识。 | 公共 API 注册，浏览器和 MCP 消费。 [现有路径导入路由](../../../../../astrophoto/assets/imports/routes.py#L44) |
| `assets/imports/schemas.py` | 保留 `SourceSelection`、`ImportPreview`、`ImportSubmission`、`AgentCatalogImport`、`ImportStatus`。定义子帧组、视频、结果、普通主帧及校准主帧的请求变体，解析来源、设置修订、幂等键、任务和文件级回执。 | 共享 `catalog/schemas.py` 和属性模型。 [现有导入模型](../../../../../astrophoto/assets/imports/schemas.py#L19) |
| `assets/imports/service.py` | 保留 `AssetImportService`，负责宿主来源选择和校验、预检、任务提交、工作区选择、追加、复制执行、取消和恢复。两入口共享的素材意图及提交结果在 `intake.py` 对齐。 | 依赖工作区、容量、文件原语、调度器和 `library/`。 [现有路径导入用例](../../../../../astrophoto/assets/imports/service.py#L36) |
| `assets/imports/queries.py` | 保留 `source_key()`、`source_exists()`、`group_owns_directory()`、`preview_data()`、`next_frame_index()` 和 `asset_registered()`。查预检记录、目录占用、追加来源和顺序，恢复时查原资产。 | 使用业务调用者的 DB 会话。 [现有导入查询](../../../../../astrophoto/assets/imports/queries.py#L15) |
| `assets/imports/writes.py` | 保留 `save_preview()`、`register_collection_directory()`、`advance_collection()`、`record_source()`。在预检和发布事务中维护计划、目录、组修订和来源关系。 | DB 模型由 `@storage` 提供，发布用例持有事务。 [现有导入写入](../../../../../astrophoto/assets/imports/writes.py#L10) |
| `assets/imports/intake.py` | 新增目标。封装已准备来源的共享登记规则与回执判定，协调目录选择、分类、拍摄字段、当前设备关系、受管文件发布和 DB 登记。文件来源与追回原任务的接口在本批定义，保留原生传输特性。 | 提取两类用例重复逻辑，复用已有分类与素材写入。 [路径导入登记](../../../../../astrophoto/assets/imports/service.py#L524) · [直传发布](../../../../../astrophoto/assets/direct_imports/service.py#L417) |
| `assets/direct_imports/__init__.py` | 保留上传能力包，由公共聚合器导入注册入口。 | [现有直传包](../../../../../astrophoto/assets/direct_imports/__init__.py) |
| `assets/direct_imports/routes.py` | 保留 `routes()` 和 `put_file()`。浏览器提交清单、打开任务、分文件上传、查状态及取消。`put_file()` 桥接 aiohttp 的流读取、超时和取消，分块交给持有租约的工作线程。 | 浏览器 HTTP 客户端与公共分发器。 [现有直传路由](../../../../../astrophoto/assets/direct_imports/routes.py#L30) |
| `assets/direct_imports/schemas.py` | 保留 `ManifestFile`、`PreviewRequest`、`StartRequest`、`UploadPath`、`UploadQuery`、`JobResponse`、`FileReceipt`。定义浏览器文件名、大小和修改时间、工作区分配、条目与回执，解析原始文件流的路径和查询。 | `imports/schemas.py`、存储文件名约束和公共契约。 [现有直传模型](../../../../../astrophoto/assets/direct_imports/schemas.py#L23) |
| `assets/direct_imports/service.py` | 保留 `DirectImportService`。管理预检、任务开始和幂等、浏览器文件流、暂存身份、每条上传进度、取消和恢复。文件准备完调用共享登记。 | 依赖存储的租约、容量和原子文件操作，DB 持有上传意图。 [现有直传用例](../../../../../astrophoto/assets/direct_imports/service.py#L95) |
| `assets/direct_imports/queries.py` | 保留 `record()`、`entry()`、`job_for_key()`、`recovery_work()`、`receipt_entries()`。按任务限定上传条目，查占用、恢复意图和回执，避免跨任务使用条目。 | `LibraryRecord`、`AssetLocation`、`SubframeCollection`。 [现有直传查询](../../../../../astrophoto/assets/direct_imports/queries.py#L15) |
| `assets/direct_imports/writes.py` | 保留 `start_job()`、`begin_entry_write()`、`set_entry_identity()`、`set_directory_intent()`、`record_copy()` 和取消转换。跟踪预检、每条文件写入意图、发布结果及终态，已复制成果保持可查询。 | 来自直传用例的写事务。 [现有直传写入](../../../../../astrophoto/assets/direct_imports/writes.py#L19) |

##### 2.1 宿主路径导入的函数边界

1. **`validate_selected_source_path()`、`_selection()` 和 `_files()`**。验证来源卷、真实路径与保护区，解析默认工作区和设置修订。子帧可聚合多来源，视频、图像结果及主帧每次一文件。追加沿既有组及目录并检测重复。递归预检可以记录明确的子目录扫描失败，单独 `inspect_folder()` 则传播不完整扫描的错误。文件复制阶段保留字节，FITS 专用解析在使用图像时执行。 [来源选择](../../../../../astrophoto/assets/imports/service.py#L68) · [文件扫描](../../../../../astrophoto/assets/imports/service.py#L123) · [目录检查](../../../../../astrophoto/assets/imports/service.py#L198)
2. **`_preview_manifest()` 与 `_submit_manifest()`**。前者保存来源指纹、目录计划和预检结果。后者复核版本、来源、分类、任务幂等键及空间，持久化操作和短任务别名后再调度。调度失败返回已登记任务标识，调用方查原任务。 [预检](../../../../../astrophoto/assets/imports/service.py#L217) · [提交任务](../../../../../astrophoto/assets/imports/service.py#L244) · [调度失败](../../../../../astrophoto/assets/imports/service.py#L302)
3. **`_process_files()`、`import_copy()` 和 `_asset()`**。逐件读取和复制，保留原件与来源指纹。记录发布检查点，校验目录、名称、文件身份和容量后发布。在同一写事务内登记素材、分类、位置、组关系和文件回执，已复制、跳过、失败各自记录。 [执行](../../../../../astrophoto/assets/imports/service.py#L423) · [发布与事务](../../../../../astrophoto/assets/imports/service.py#L552)
4. **`catalog_status()`、`retry_remaining()` 和 `recover_interrupted()`**。短任务映射后端原操作，按原宿主及库身份回读。重试仅处理可重试的未完成条目并沿用选定目标。重启用操作标记、文件指纹及实际登记核对暂存，明确终止的任务保留回执。`@storage` 或调度所有者触发恢复，素材服务判断如何处置。 [查询](../../../../../astrophoto/assets/imports/service.py#L59) · [重试](../../../../../astrophoto/assets/imports/service.py#L328) · [恢复](../../../../../astrophoto/assets/imports/service.py#L483)

##### 2.2 浏览器直传与恢复的函数边界

1. **`preview()` 与 `start()`**。解析已选文件清单，计算目标和容量，保存有时限的计划。开始任务时同批校验设置修订、当前设备、来源计划和目标空间。以预检标识和幂等键认出原任务。 [直传预检](../../../../../astrophoto/assets/direct_imports/service.py#L156) · [开始任务](../../../../../astrophoto/assets/direct_imports/service.py#L200)
2. **`put()`、`_stage()` 和 `_publish()`**。在工作区租约和磁盘写入额度内逐文件流入暂存，持久保存条目身份及目录创建意图。发布前检查任务、文件身份、目标占用、名称和容量。文件发布、素材登记、条目计数和末项绑定结果以原任务回读。确定相同条目已复制时返回已有结果。 [暂存](../../../../../astrophoto/assets/direct_imports/service.py#L276) · [发布](../../../../../astrophoto/assets/direct_imports/service.py#L417) · [上传命令](../../../../../astrophoto/assets/direct_imports/service.py#L493)
3. **`recover()`、`_recoverable_bytes()` 和 `cancel()`**。根据 DB 意图、暂存身份和文件实际位置决定继续发布、等待重新发送该文件或保留错误。处理断流、暂停、目标丢失、已取消条目和提交结果未知。取消未完成条目时，已成功的素材保持不变。 [恢复](../../../../../astrophoto/assets/direct_imports/service.py#L119) · [续传核对](../../../../../astrophoto/assets/direct_imports/service.py#L264) · [取消](../../../../../astrophoto/assets/direct_imports/service.py#L558)

同一种素材意图的字段默认、分类登记、设备或滤镜规则、绑定失败以及最终成功状态由后端统一。浏览器交付字节，MCP 提供宿主路径。现有 `operation_id`、短任务号、上传 ID 和回执各有使用者。统一契约时逐一对齐调用方、任务原始目标和回读方式。 [浏览器上传客户端](../../../../../frontend/src/features/assets/imports/api.ts) · [MCP 导入工具](../../../../../mcp/src/astrophoto_mcp/tools/catalog.py#L264) · [MCP 宿主调用](../../../../../mcp/src/astrophoto_mcp/clients/catalog.py)

#### 3. 分类、子帧组与校准

| 目标路径 | 入口与内部责任 | 旧路径、依赖或消费者 |
| --- | --- | --- |
| `assets/catalog/__init__.py` | 保留分类、组成员和校准绑定的包入口。 | [现有分类包](../../../../../astrophoto/assets/catalog/__init__.py) |
| `assets/catalog/routes.py` | 保留 `routes()`。负责 `/catalog/{resource}` 列表、详情、改名或属性更新，子帧成员、来源目录检查、成员追加、校准绑定预览、提交、解除及删除影响。 | HTTP 路由调用分类、导入和受管文件用例。 [现有分类路由](../../../../../astrophoto/assets/catalog/routes.py#L76) |
| `assets/catalog/schemas.py` | 保留 `CatalogQuery`、`ResourcePatch`、`CaptureFields`、`CatalogResource`、`BindMasters` 等。按资源类型选择请求模型，明确可空字段、筛选、成员分页、采集属性、设备与滤镜快照、校准对比和分型回执。 | 共用 HTTP 契约，导入请求复用字段。 [现有分类模型](../../../../../astrophoto/assets/catalog/schemas.py#L15) |
| `assets/catalog/planning.py` | 保留 `prepare()`、`preflight()`。按请求区分子帧组、视频、结果及主帧，继承来源组的拍摄记录和历史设备，查询新绑定、名称及校准候选。 | 路径导入和直传共用，预检为读事务。 [现有分类预检](../../../../../astrophoto/assets/catalog/planning.py#L9) |
| `assets/catalog/queries.py` | 保留 `list_resources()`、`view()`、`list_members()`、`linked_masters()`、`optical()` 和 `inherited_camera_binding()`。查询名称、分型字段、日期、文件位置、成员与候选，把损坏的日期、组合成员及快照交错误通道。 | 读分类、素材、设备与工作区模型。 [现有查询](../../../../../astrophoto/assets/catalog/queries.py#L23) |
| `assets/catalog/rules.py` | 保留 `binding_types()`、`comparison()`、`capture_filter()`、`result_type_from_attributes()`、`revision()`、`import_attributes()`。维护允许的帧类型绑定、拍摄差异/未知、主帧用途、历史字段和版本语义。 | 用例、查询和素材登记复用，异常显式传播。 [现有分类规则](../../../../../astrophoto/assets/catalog/rules.py#L41) |
| `assets/catalog/service.py` | 保留 `edit_resource()`、`update_resource()`、`assign()`、`unbind()`、`publish()` 和 `finish_bindings()`。协调分类编辑与改名、切换主帧用途、同步组成员、发布素材，负责校准预检和提交的事务边界。 | 依赖分类读写、设备快照和素材改名协调。 [分类更新](../../../../../astrophoto/assets/catalog/service.py#L118) · [分类发布](../../../../../astrophoto/assets/catalog/service.py#L190) |
| `assets/catalog/writes.py` | 保留 `reserve_name()`、`create_resource()`、`attach_file()`、`change_frame_type()`、`touch_dates()`、`remove_master_role()`、`detach_equipment()`。写规范化唯一名称、日期、成员、属性、绑定和已删除设备的当前关联。 | 调用者事务内写入，现有历史快照保留。 [现有分类写入](../../../../../astrophoto/assets/catalog/writes.py#L14) |
| `assets/groups/queries.py` | 保留 `group_summaries()`，聚合子帧数和按工作区分布，空组有独立登记。 | 素材库组查询，读组、成员、文件位置和工作区。 [现有分组读取](../../../../../astrophoto/assets/groups/queries.py#L9) |
| `assets/groups/writes.py` | 保留 `create_group()`、`link_frame()`。建立导入组身份、组名和帧序，检测历史记录类型冲突。 | 两种导入在发布事务中调用。 [现有分组写入](../../../../../astrophoto/assets/groups/writes.py#L10) |

1. **`update_collection_capture()` 与 `update_resource()`**。先查当前组日期、版本和名称。在同一事务同步子帧用途及校准状态，解绑不再适用的校准主帧、来源关系。改名通过受管目录协调器。`_change_master_type()` 继续维护图像与主帧的同一素材身份。 [更新组属性](../../../../../astrophoto/assets/catalog/service.py#L32) · [切换主帧用途](../../../../../astrophoto/assets/catalog/service.py#L74) · [更新分类](../../../../../astrophoto/assets/catalog/service.py#L118)
2. **`assign_masters()`、`assign()` 和 `finish_bindings()`**。预检通过只读会话读差异，提交时查当前记录和既有绑定，只新增合规且未绑定的条目。帧类型不匹配会拒绝，曝光、增益、相机或滤镜等差异和未知可作为提示。导入完成后的绑定失败独立记录，保留已发布的文件和素材。 [比较规则](../../../../../astrophoto/assets/catalog/rules.py#L69) · [绑定用例](../../../../../astrophoto/assets/catalog/service.py#L170) · [导入后绑定](../../../../../astrophoto/assets/catalog/service.py#L221)
3. **`optical()`、`camera_binding()` 与 `inherited_camera_binding()`**。新绑定读取现有可用设备与组合，核对滤镜属于所选组合，保存冻结快照。继承读取历史快照的相机资料，若已声明的历史成员缺失则报告恢复问题。当前设备修改后已有快照继续可读。 [光路关联查询](../../../../../astrophoto/assets/catalog/queries.py#L52) · [相机快照](../../../../../astrophoto/assets/catalog/queries.py#L78)

#### 4. 素材文件、FITS、结果和受管路径

| 目标路径 | 入口与内部责任 | 旧路径、依赖或消费者 |
| --- | --- | --- |
| `assets/library/__init__.py` | 保留素材登记、位置与结果入库的包入口。 | [现有素材包](../../../../../astrophoto/assets/library/__init__.py) |
| `assets/library/routes.py` | 保留 `routes()`、`list_assets()`、`asset_detail()`、`list_groups()`、`collect_output()` 和属性编辑、删除影响、执行删除。使用具体素材 Schema 和公共注册。 | 前端、MCP 与结果收录调用。 [现有素材路由](../../../../../astrophoto/assets/library/routes.py#L38) |
| `assets/library/schemas.py` | 保留 `AssetProperties`、`StoredProperties`、`EditFile`、`CollectOutput`、`AssetListQuery`、素材及组回执。区分文件类型、用途、角色及处理阶段，验证滤镜、设备、关联 ID、拍摄与质量字段，区分缺省、显式空和未知条件。 | 资产查询、编辑与导入共用；依赖 HTTP 契约基本类型。 [现有素材模型](../../../../../astrophoto/assets/library/schemas.py#L43) |
| `assets/library/service.py` | 保留 `PhotographyLibrary`。列表、详情与可用性，核对设备及来源关系，录入属性，修改角色，查询正式产物、已有 ID 收录和目标节点结果入库。后端提供 FITS 来源列表业务入口。 | DB 会话及素材查询/写入，消费存储校验和工作流结果读取。 [现有素材用例](../../../../../astrophoto/assets/library/service.py#L21) · [现有正式产物](../../../../../astrophoto/assets/library/service.py#L150) |
| `assets/library/queries.py` | 保留 `search_assets()`、`asset_data()`、`registered_ids()`、`formal_output()`、`group_locations()`、`edit_target()`。排序、投影和筛选保持在素材能力，承接 `fits.py` 中按文件扩展名查询 FITS 登记的 SQL。 | 查询 `Asset`、`AssetLocation`、正式产物、分类及设备。 [素材与产物查询](../../../../../astrophoto/assets/library/queries.py#L44) · [FITS 列表现况](../../../../../astrophoto/assets/fits.py#L68) |
| `assets/library/writes.py` | 保留 `insert_asset()`、`insert_location()`、`set_attributes()`、`register_outputs()`、`register_image_result()`、`remove_assets()` 与素材上的设备解除。统一接收写事务，维护关联清理、结果登记和角色更改后的分类修订。 | 使用 SQLAlchemy 模型和调用方会话。 [现有素材写入](../../../../../astrophoto/assets/library/writes.py#L11) |
| `assets/library/locations.py` | 保留 `AssetService.resolve_asset()`、`resolve_collection_folder()`、`resolve_registered_path()`。承担素材和组路径定位、正式产物反查和身份确认，承接 `fits.py` 中按素材/产物 ID 解析的服务接缝。 | 数据库路径登记与存储安全拼接、工作区状态。节点和 FITS 处理消费。 [现有位置服务](../../../../../astrophoto/assets/library/locations.py#L11) · [FITS 来源解析](../../../../../astrophoto/assets/fits.py#L18) |
| `assets/fits.py` | 保留 `FitsInfo`、`inspect_fits()`、`image_hdu()`、`preview_dimensions()`、`render_png()`、`agent_views()`。核对真实 FITS、通道、数值和文件版本，提供科学数据和显示图。移出目录查询和持久身份解析。 | 保留 Astropy、NumPy、Pillow，供处理、预览及 Agent 读图使用。 [现有 FITS 元数据](../../../../../astrophoto/assets/fits.py#L97) · [现有 Agent 视图](../../../../../astrophoto/assets/fits.py) |
| `assets/library_rules.py` | 保留 `identifier()`、`identifiers()`、`label()`。内部边界用规范 UUID、去重 ID 列表和有效名称。让入口已校验的值按用例需求传递。 | 共享的素材内部约束。 [现有标识和名称](../../../../../astrophoto/assets/library_rules.py#L8) |
| `assets/pagination.py` | 保留 `page()`、`filtered_page()`、`PageLimit`。规定分页、名称规范化、日期排序、查询和游标，旧游标不再定位条目时返回冲突。 | 素材列表、分类、项目复用。 [现有分页](../../../../../astrophoto/assets/pagination.py#L19) |
| `assets/library/managed_paths.py` | 新增目标。接管 `storage/import_planner.py` 中 `managed_relative_key()` 的素材类别与目录命名，包括子帧、视频、主帧和图像。存储提供 Windows 文件名、受限路径和磁盘位置核验。 | 路径导入、直传、改名、位置更新和删除归属检查用同一规则。 [现有素材目录名算法](../../../../../astrophoto/storage/import_planner.py#L33) |
| `assets/library/deletion_impact.py` | 从 `assets/deletion_impact.py` 迁入。`inspect_deletion()` 稳定生成文件、项目、校准与来源影响，`check_deletion_approval()` 在删除事务复核影响版本。 | 由删除和影响预览使用，目标对象和确认摘要同行。 [现有删除影响](../../../../../astrophoto/assets/library/deletion_impact.py) |
| `assets/library/managed_delete.py` | 从 `assets/managed_delete.py` 迁入。`ManagedDeletion` 和 `deletion_session()` 拥有删除文件、部分成功、提交未知、失败报告及清理。公开单文件、子帧或组删除和影响查询。 | 查询登记和关系，向存储请求工作区租约、文件与恢复记录。 [现有删除用例](../../../../../astrophoto/assets/library/managed_delete.py) |
| `assets/library/managed_rename.py` | 从 `assets/managed_rename.py` 迁入。`catalog_edit()` 以事务协调目录改名，`recover_managed_renames()` 将中断文件变更与目录登记对账。 | 分类编辑使用，存储提供无覆盖移动、路径和原子记录。 [现有改名](../../../../../astrophoto/assets/library/managed_rename.py) |
| `assets/library/managed_queries.py` | 从 `assets/managed_queries.py` 迁入。`deletion_target()`、`affected_assets()`、`affected_projects()`、`affected_bindings()`、`affected_sources()`、`file_locations()`、`rename_registrations()`。查询受影响记录、目录归属和冲突。 | 同一业务会话内查素材、项目、校准、来源和位置。 [现有受管操作查询](../../../../../astrophoto/assets/library/managed_queries.py) |
| `assets/library/managed_schemas.py` | 从 `assets/managed_schemas.py` 迁入。`DeleteRequest`、`DeletionImpact`、`DeletionReceipt` 定义影响版本、文件状态和部分操作回执。 | 分类路由与素材路由共用。 现有删除契约（原位置 `astrophoto/assets/managed_schemas.py`） |
| `assets/library/managed_writes.py` | 从 `assets/managed_writes.py` 迁入。`remove_collection()`、`update_file_keys()` 和 `move_directory_claim()` 维护组删除后的关联与改名登记，在文件协调器事务内执行。 | 复用素材、分类和项目写入，路径重算用 `managed_paths.py`。 现有受管操作写入（原位置 `astrophoto/assets/managed_writes.py`） |

##### 4.1 查询、FITS 和正式结果

1. **`list_assets()`、`get_asset()` 和 `_check_availability()`**。按已登记属性、扩展名、导入组、工作区或可用性查找素材。离线、找不到文件、不可读取等已知状态返回素材级原因，未知内部错误传播。节点在使用时重新验证文件或组的位置。 [素材查询](../../../../../astrophoto/assets/library/service.py#L30) · [路径解析](../../../../../astrophoto/assets/library/locations.py#L16)
2. **`update_asset()` 与 `finish_import()`**。在写事务中校验真实引用、设备类型和来源关系。子帧共有的采集字段从组编辑，改图像角色时更新相关分类修订。主帧用途未给出时按现有规则保存 `unknown`。 [属性写入](../../../../../astrophoto/assets/library/service.py#L92) · [素材角色修改](../../../../../astrophoto/assets/library/service.py#L127)
3. **格式边界**。一般素材导入复制原始文件，并按已知业务类型登记。当前视频和非 FITS 的登记由素材类型、属性和字节输入承担。科学 FITS 列表按已登记扩展名筛选，读取时 `inspect_fits()` 校验实际 HDU、通道、缩放及来源修订。格式支持由具体消费者负责，导入成功只证明文件和登记可用。 [业务类型](../../../../../astrophoto/assets/imports/schemas.py#L37) · [保留 FITS 字节测试](../../../../../tests/integration/test_photography_library.py#L1881) · [FITS 检验](../../../../../astrophoto/assets/fits.py#L97)
4. **`record_output()`、`resolve_output()` 与 `collect_output()`**。现有 HTTP 收录通过 `formal_outputs` 的 `output_id` 查工作区和相对位置，核验文件并用同一 ID 登记，重复收录返回同一记录。当前 AutoStretch 通过节点结果版本路径交接，未写入该索引。目标入库用例接收工作流交付的可信结果引用，在读取租约内校验并复制到受管工作区，完成素材及位置登记，再通过提交后通知供前端回读。预览产生的文件和用户提交的宿主路径仍按各自入口权限处理。 [现有收录](../../../../../astrophoto/assets/library/service.py#L185) · [正式产物模型](../../../../../astrophoto/database/library_models.py#L34) · [节点队列路径](../../../../../extension/siril/nodes/autostretch.py) · [现有通知](../../../../../astrophoto/database/manager.py#L167)

##### 4.2 删除和改名的函数边界

1. **`inspect_deletion()`、`check_deletion_approval()`、`ManagedDeletion.prepare()`**。预览以当前数据库和文件身份生成影响摘要。实际删除重新读目标版本、关联、组日期和文件身份。跨工作区获取按序租约。缺少有效确认、目标变化、其他所有者文件或共享硬链接均在副作用前报告。 [影响与复核](../../../../../astrophoto/assets/library/deletion_impact.py) · [删除归属和身份](../../../../../astrophoto/assets/library/managed_delete.py)
2. **`remove_file()`、`remove_collection()`、`deletion_session()`**。写恢复标记，再删除已验证受管文件及关联登记，按实际完成的条目返回完整或部分结果。文件已删除而提交失败时返回受影响 ID 和 `catalog_state=unconfirmed`，先回查原登记。完成后 `finish()` 清除标记和可清理的空目录。外部原件保持在来源位置。 [完整及部分结果](../../../../../astrophoto/assets/library/managed_delete.py) · [提交未知](../../../../../astrophoto/assets/library/managed_delete.py) · [清理](../../../../../astrophoto/assets/library/managed_delete.py)
3. **`catalog_edit()`、`rename_directories()` 和 `_reconcile()`**。校验登记、名字和目录实际内容，在已持有租约的工作区记录旧、新和临时名称及目录身份。改名先移经暂存，再更新目标。提交或回滚后读 DB 的归属判断文件应回到旧名还是保留新名，无法证明时保留证据并报告恢复。 [改名用例](../../../../../astrophoto/assets/library/managed_rename.py) · [对账](../../../../../astrophoto/assets/library/managed_rename.py)

#### 5. 设备、设备组合与拍摄属性

| 目标路径 | 入口与内部责任 | 旧路径、依赖或消费者 |
| --- | --- | --- |
| `equipment/devices/__init__.py` | 保留单台设备能力的包入口。 | [现有设备包](../../../../../astrophoto/equipment/devices/__init__.py) |
| `equipment/devices/routes.py` | 保留 `routes()`，声明设备列表、详情、创建、字段更新、归档、恢复和删除。绑定 `/equipment` 操作、字段错误模型和公共设备访问策略。 | 面板、MCP 设备工具经同一声明。 [现有设备路由](../../../../../astrophoto/equipment/devices/routes.py#L35) |
| `equipment/devices/schemas.py` | 保留 `DeviceQuery`、`CreateDevice`、`PatchDevice`、`DeviceDetail`、`DevicePage`。设备类型、名称、产品名和备注为当前字段，PATCH 仅提供用户选择修改的字段，保留明确清空。详情含使用的组合。 | 共用 `equipment/schemas.py`、公共 HTTP Pydantic 机制。 [现有设备契约](../../../../../astrophoto/equipment/devices/schemas.py#L9) |
| `equipment/devices/service.py` | 保留 `EquipmentService`。列表、详情、名称冲突、归档和删除；设备删除在一笔事务核验组合并解除组合与素材的当前引用，最后移除设备。 | 同一会话调用设备、组合和素材拥有的写入入口。 [现有设备用例](../../../../../astrophoto/equipment/devices/service.py#L18) |
| `equipment/devices/queries.py` | 保留 `get()`、`require()`、`members()`、`name_taken()`、`list_devices()`。按类型、名称、归档状态和排序分页查单台或成组设备，区分设备缺失与查询错误。 | 使用 `@storage` 提供的 `Equipment` 模型，组合与快照消费。 [现有设备查询](../../../../../astrophoto/equipment/devices/queries.py#L10) |
| `equipment/devices/writes.py` | 保留 `create()`、`patch()`、`set_archived()`、`remove()`。在调用者会话建立设备、逐字段更新或删除，保持归档时间和版本。 | 设备用例选写事务，复用 `equipment/writes.py`。 [现有设备写入](../../../../../astrophoto/equipment/devices/writes.py#L8) |
| `equipment/trains/__init__.py` | 保留设备组合能力的包入口。 | [现有组合包](../../../../../astrophoto/equipment/trains/__init__.py) |
| `equipment/trains/routes.py` | 保留 `routes()`，声明 `/optical-trains` 列表、详情、创建、修改、归档、恢复和删除。 | 面板、MCP 共用路由。 [现有组合路由](../../../../../astrophoto/equipment/trains/routes.py#L35) |
| `equipment/trains/schemas.py` | 保留 `CreateTrain`、`PatchTrain`、`TrainQuery`、`TrainDetail`。相机、主光学、单附件各一个位置，滤镜和其他设备是去重的列表，明确成员清空、归档和状态字段。 | 共用设备类型、列表契约和传输验证。 [现有组合契约](../../../../../astrophoto/equipment/trains/schemas.py#L13) |
| `equipment/trains/service.py` | 保留 `OpticalTrainService`。创建、更新、归档、恢复和软删除，调用组合校验，检查归档/已删除/重复名称状态，在本事务回读保存结果。 | DB 会话，组合查询写入和历史成员校验。 [现有组合用例](../../../../../astrophoto/equipment/trains/service.py#L10) |
| `equipment/trains/queries.py` | 保留 `require()`、`describe()`、`list_trains()`、`using_device()`。从 ORM 读取历史 ID、过滤删除项、展开有效成员、给设备详情与删除用途统计。 | 复用快照成员检查，悬空成员报告恢复。 [现有组合查询](../../../../../astrophoto/equipment/trains/queries.py#L10) |
| `equipment/trains/writes.py` | 保留 `create()`、`patch()`、`set_archived()`、`remove()`、`detach_device()`。更新组合修订、归档和软删除时间，从对应单成员或多成员槽去除设备。 | 执行设备或组合服务持有的会话。 [现有组合写入](../../../../../astrophoto/equipment/trains/writes.py#L7) |
| `equipment/snapshots.py` | 保留 `ROLES`、`component_ids()`、`train_members()`、`validate_train_components()`。读取设备组合时校验引用存在和角色类型，校验新组合时区分保留旧归档项和新增归档项。 | 组合服务、列表和素材光路快照共用，业务投影留在所属领域。 [现有成员检查](../../../../../astrophoto/equipment/snapshots.py#L7) |
| `equipment/schemas.py` | 保留 `EquipmentKind`、`Name`、`Notes`、`ListQuery`，限制类型、字段范围和游标与排序的组合。 | 设备与组合 HTTP 合同共用。 [现有公共设备模型](../../../../../astrophoto/equipment/schemas.py#L11) |
| `equipment/rules.py` | 保留 `name_key()` 和 `invalid()`。名称比较采用去空白、Unicode NFC 和折叠大小写，生成明确的字段及原因。 | 设备和组合用例、查询、名称约束。 [现有名称规则](../../../../../astrophoto/equipment/rules.py#L8) |
| `equipment/queries.py` | 保留 `columns()`、`archived_condition()`、`search_text()`、`name_in_use()`、`page()`。集中设备域读取投影、归档筛选和名称去重，使用读取会话。 | 两类列表和名称查询复用。 [现有设备查询工具](../../../../../astrophoto/equipment/queries.py#L9) |
| `equipment/pagination.py` | 保留 `sorted_page()`。根据排序、过滤和游标提取同一类查询的下一页，复用域名规范和 ID 解析，回传有序结果。 | 设备、组合的查询层。 [现有设备分页](../../../../../astrophoto/equipment/pagination.py#L16) |
| `equipment/writes.py` | 保留 `now()`、`insert_record()`、`revise_record()`。在调用者事务执行带行版本的条件更新，写时间戳并保留冲突语义。 | 设备和组合 `writes.py` 使用 `@storage` 会话。 [现有设备写入原语](../../../../../astrophoto/equipment/writes.py#L11) |

1. **`create_equipment()`、`update_equipment()`、`set_archived()`**。根据相机、主光学、光学附件、滤镜及其他设备建立记录。相同标准化名称冲突，归档名称继续占用。设备的部分字段更新保留未提交字段。`delete_equipment()` 先查组合成员完整性，解除当前素材和校准引用，现有历史快照继续可读。 [设备写操作](../../../../../astrophoto/equipment/devices/service.py#L30) · [设备删除](../../../../../astrophoto/equipment/devices/service.py#L50)
2. **`create_train()`、`update_train()` 与 `validate_train_components()`**。先看名称和引用角色。更新已有组合时先验证已持有成员，再合并本次变更，允许保留已归档成员，移除后再次添加走新增验证。`delete_train()` 标记软删除，普通列表和新绑定不显示，已保存的历史关联按原 ID 可读取。 [组合写入](../../../../../astrophoto/equipment/trains/service.py#L22) · [角色校验](../../../../../astrophoto/equipment/snapshots.py#L37) · [删除状态](../../../../../astrophoto/equipment/trains/writes.py#L20)
3. **`train_members()` 及素材快照**。针对已持久化成员的重复、类型错误和悬空引用报告 `RECOVERY_REQUIRED`。新素材绑定时生成快照，再编辑设备或组合不会改写旧素材。当前 `CaptureFields` 表达曝光、ISO、Gain、Offset、Binning、读出模式和温度等采集登记。 [组合完整性](../../../../../astrophoto/equipment/snapshots.py#L18) · [采集字段](../../../../../astrophoto/assets/catalog/schemas.py#L96)
4. **规划缺口**。相机绑定的拍摄预设、设备组合和预设形成的拍摄组合，以及完整拍摄会话待设计。建议等字段、引用和归档语义确认后由 `equipment/presets/` 维护预设能力，再与存储所有者对齐模型。项目首轮继续以素材引用为主。 [预设与组合的目标场景](../../../../../docs/product/场景/素材设备预设与项目.md) · [当前设备契约](../../../../../docs/domains/equipment.md#操作入口和数据规则)

#### 6. 项目树与素材引用

| 目标路径 | 入口与内部责任 | 旧路径、依赖或消费者 |
| --- | --- | --- |
| `assets/projects/__init__.py` | 保留项目树和逻辑引用能力入口。 | [现有项目包](../../../../../astrophoto/assets/projects/__init__.py) |
| `assets/projects/routes.py` | 保留 `routes()`，声明 `/catalog/projects` 列表、详情、创建、编辑、删除以及文件夹、节点和批量引用操作。 | 分派到项目用例，注册顺序保持在 `/catalog/{resource}` 通配前。 [项目路由](../../../../../astrophoto/assets/projects/routes.py#L49) · [注册顺序](../../../../../astrophoto/api/routes.py#L38) |
| `assets/projects/schemas.py` | 保留 `ProjectQuery`、`ProjectViewQuery`、`CreateProject`、`UpdateProject`、`CreateNode`、`UpdateNode`、`AddReferences` 和分型视图。逻辑路径以 `/` 为根，父节点 ID 与父路径择一。 | 表单、MCP 的名称路径查询、逻辑树与影响回执。 [现有项目模型](../../../../../astrophoto/assets/projects/schemas.py#L31) |
| `assets/projects/service.py` | 保留 `read_projects()`、`read_project()`、`save_project()`、`save_node()`、`add_folders()`、`add_references()`、`remove()`。每次树修改拥有完整事务，负责归属、版本、路径、重名、引用唯一和影响。 | 消费分类投影、树工具、查询及写入。 [现有项目用例](../../../../../astrophoto/assets/projects/service.py#L16) |
| `assets/projects/tree.py` | 保留 `segments()`、`by_path()`、`validate_parent()`、`existing_path()`、`subtree()`、`descendants_with_paths()`、`impact()`。解析逻辑路径，拒绝环、不可达、非目录父项和非法路径，生成树顺序及影响。 | 项目用例操作内存中的记录视图。 [现有项目树规则](../../../../../astrophoto/assets/projects/tree.py#L18) |
| `assets/projects/queries.py` | 保留 `by_name()`、`project()`、`project_nodes()`、`node()`、`resource()`、`describe()`。核对项目、节点、素材对象存在，生成可读投影。 | `Project`、`ProjectNode` 以及分类资源读取。 [现有项目查询](../../../../../astrophoto/assets/projects/queries.py#L10) |
| `assets/projects/writes.py` | 保留 `save_project()`、`save_node()`、`remove()`、`unlink_resources()`。写项目与树修订，按影响移除后代。素材删除只经此入口清理有关的项目引用。 | 项目用例或素材删除协调器的同一写事务。 [现有项目写入](../../../../../astrophoto/assets/projects/writes.py#L10) |

1. **`_project_view()` 与 `tree.subtree()`**。按名称或 ID 查汇总、根树、子项、后代、节点资源或删除影响。读取时核对逻辑树完整性。既有循环或不可达记录返回恢复错误，分页按稳定的父项及同级顺序。 [项目视图](../../../../../astrophoto/assets/projects/service.py#L31) · [树结构检查](../../../../../astrophoto/assets/projects/tree.py#L62)
2. **`save_project()`、`save_node()`、`_store_node()`**。在提交前核对项目及节点归属、可选修订、父级、重名与同一素材引用。允许改名或移动到有效文件夹，自引用、移到后代和跨项目操作分别拒绝。 [写项目和节点](../../../../../astrophoto/assets/projects/service.py#L68)
3. **`add_folders()`、`add_references()` 与 `remove()`**。批量补建需要的逻辑文件夹，逐条验证引用，任一项失败回滚本批。删除项目或子树只移除逻辑关系。删除素材时调用 `unlink_resources()` 清除相关引用，实际文件处置归素材模块。 [批量项目写入](../../../../../astrophoto/assets/projects/service.py#L123) · [删除项目节点](../../../../../astrophoto/assets/projects/service.py#L161)

MCP 的 `project_list`、`project_get`、`project_create_folders`、`project_add_assets`、移动、删除和影响查询以名称和逻辑路径适配公共 HTTP 的项目和资源 ID。设备工具也按名称解析公共设备记录。MCP 沿绑定实例回查，页面显示已提交结果，素材与项目树拖拽将登记引用交给宿主节点。 [项目工具](../../../../../mcp/src/astrophoto_mcp/tools/projects.py#L122) · [设备工具](../../../../../mcp/src/astrophoto_mcp/tools/equipment.py#L133) · [画布拖入](../../../../../frontend/src/features/assets/AssetsPanel.vue#L227)

#### 7. 实施批次与同批验证

各批在隔离库执行。先记录现有运行结果，再对重构后的对应入口核对 HTTP 回执、DB 状态和实际文件。仅移动实现时须证明接口及业务效果一致。用户批准契约变化后，同一批更新调用方与参考清单。

| 批次 | 交付与依赖 | 验证样例及可复用入口 |
| --- | --- | --- |
| 1. 组装、读取和路径 | 等公共注册、开库就绪和 `@storage` 会话。把能力装配从存储大对象中拆出，更新素材、分组、项目、设备的读接口与位置服务。迁移 `fits.py` 中的持久查询并对齐科学接口。 | 未开库返回明确状态。开库后列表、过滤、分页和节点查找正常。区分工作区离线、缺件、内部异常。核对 FITS 列表、实际读取和来源已变化。 [素材可用性](../../../../../tests/integration/test_photography_library.py#L21) · [FITS API](../../../../../tests/integration/test_siril_api.py#L23) · [依赖检查](../../../../../tests/packaging/test_library_architecture.py#L39) |
| 2. 设备、组合与历史快照 | 保留现有数据库 Schema，接通各能力公开接口，协调同一事务解除素材的当前引用。名称、状态、成员、归档和删除规则后端统一。 | 前端 HTTP 和 MCP CRUD。Unicode 重名、错误角色、历史归档成员、损坏组合、设备删除回滚、旧素材快照保持。 [设备与组合接口](../../../../../tests/integration/test_equipment_api.py#L117) · [跨端设备操作](../../../../../tests/integration/test_equipment_api.py#L217) · [归档成员](../../../../../tests/backend/test_equipment.py#L41) |
| 3. 两入口导入与中断回查 | 协同 `@storage` 的容量、工作区和恢复原语以及任务调度。按源类型准备字节或路径，走共用导入规则和登记。MCP 与浏览器更新契约。 | 前端直传与 MCP 路径分别导入 FITS，结果和主帧引用相同规则。验证视频和另一种非 FITS 登记、子帧组追加、绑定失败保留导入、断流续传、并发、提交后回执未知、原目标查询和原件保留。 [直传挂载](../../../../../tests/integration/test_direct_import.py#L464) · [直传重启](../../../../../tests/integration/test_direct_import.py#L571) · [MCP 入库与追加](../../../../../tests/integration/test_library_mcp.py#L248) · [已登记的任务回查](../../../../../tests/integration/test_photography_library.py#L914) |
| 4. 分类、项目、修改和删除 | 同批移动受管目录规则及调用方，核对 `catalog`、`library`、`projects` 更新。项目职责为逻辑引用，文件恢复由受管操作协调。 | 分类编辑、主帧转类、校准预检或绑定、清理当前引用。改名中断对账、删除确认过期、部分删除与提交结果未知。项目跨项目、循环树和批量失败工具语义，移除引用后原件可读。 [分类与项目验收](../../../../../tests/integration/test_photography_library.py#L1054) · [改名恢复](../../../../../tests/backend/test_managed_rename.py#L15) · [项目损坏](../../../../../tests/integration/test_photography_library.py#L53) |
| 5. 正式节点结果入库 | 工作流拥有正式结果引用及读取有效期，`@storage` 提供缓存读取与受管发布资源。`@library` 入库用例记录新素材和文件归属，ComfyUI 输出目录仍由导出节点处理。 | 真实 AutoStretch 产出全尺寸 FITS，经节点入库后重启或缓存清理仍可找回受管文件，前端和 MCP 查同一素材 ID。本地导出分支独立验收。检查中断后原任务回读和提交后的变更通知。 [既有正式收录接口测试](../../../../../tests/integration/test_siril_api.py#L160) · [提交与通知](../../../../../tests/backend/test_library_notifications.py#L10) · [首轮故事](first-acceptance-story.md) |

复用现有类型化路由检查。每批核对 `routes.py` 无数据库依赖，领域用例无 aiohttp 依赖，写入函数使用调用者事务。重新提取 HTTP 机器可读清单，核对授权、正文类型、状态码、Pydantic 字段与处理器。文件移动时同步发行清单和引用。 [API 清单验证](../../../../../tests/packaging/test_api_inventory.py#L15) · [发行文件要求](../../../../../scripts/release.py#L87)

#### 8. 交接

- **`@storage`** 提供打开的库资源、会话及事务、工作区和锁、容量、暂存与原子文件操作；素材侧给出表读写边界、每种恢复任务的处理者和现有记录格式。成员、关联、位置或正式产物表变化逐项协商。
- **公共 HTTP 与宿主装配** 获得 `routes()` 身份和业务就绪要求、用例装配和恢复注册。宿主收到已提交的素材变化后通知浏览器，回读以 API 为准。HTTP 请求编号和业务任务编号进入已确定的日志流程。 [日志设计](logging-design.md)
- **前端与 MCP** 获得共享路由与字段、类型结果、错误和任务回查样例。前端负责字节上传、进度、表单和刷新。MCP 提供宿主来源、固定目标，按业务回执展示部分成功。删除影响由后端生成，MCP 的用户确认和会话记录留在工具协议层。 [MCP 删除工具](../../../../../mcp/src/astrophoto_mcp/tools/catalog.py#L408)
- **工作流与外部软件** 获得来源登记查询、正式结果读取及素材收录入口。节点入库只使用有明确来源的正式文件。结果引用字段、读取租约和重复入库语义在该批确认。FITS 读取能力供 Siril 和 Agent 的图像查看复用。
- **评审交付** 按批提供变更文件、公开操作、原行为回归、已验证的数据或任务回执及剩余风险。运行期实现、真实宿主、前端验收和发行检查分别记录。更新素材、设备、存储、API 和跨模块的权威文档。 [素材领域](../../../../../docs/domains/assets.md) · [设备领域](../../../../../docs/domains/equipment.md) · [文档权责](../../../../../docs/README.md)

### 7.4 工作流与通用节点

领用标记 `@workflow`。把在线画布、原生工作流文件、队列、预览协调和正式结果拆到明确的文件中。ComfyUI 继续持有图、撤销历史、原生工作流文档和队列。任务范围、分支、端口、数据根和提交方式按[总控](#1-分派写入权与端口)分配。

#### 1. 写入范围与前置输入

| 范围 | 文件与责任 |
| --- | --- |
| 本模块目标文件 | `astrophoto/workflow/`、`astrophoto/host/canvas_bridge.py`、`astrophoto/host/queue.py`、`astrophoto/host/workflow_files.py`、`nodes/`。 |
| 本模块现行迁出文件 | `astrophoto/api/canvas.py`、`node_tuning.py`、`scientific.py`。切换前列出每个路由和符号的所有消费者。FITS 列表入口由 `@library` 承接，公共注册由 `@host` 切换。 |
| 主要测试 | `tests/integration/test_canvas_api.py`、`tests/nodes/test_sources.py`。宿主启动、全局节点注册、Siril 和浏览器用例的共享变更走各文件所有者。 |
| 依赖输入 | `@host` 提供路由、授权、实例就绪与宿主入口。 `@storage` 提供配置修订、受管路径、缓存节点作用域。 `@library` 提供素材和产物登记。 `@siril` 提供计算和正式结果声明。 |

隔离实例只打开本模块工作流夹具。调试请求使用总控分配的回环端口和专用用户目录，浏览器页面、stdio MCP、宿主进程和数据根应指向同一实例。浏览器画布、Widget 和前端测试由 `@frontend` 改，MCP 工具和客户端由 `@mcp` 改，公共构件由总控生成。方案允许新节点类型及端口，实际发布的节点名、槽位、显示名和工作流夹具在同一批切换。

#### 2. 现行链路与目标边界

1. 在线浏览器在同源 WebSocket 注册会话。Agent 通过本机 HTTP 查询会话、发送命令和回查回执。现行 `CanvasBroker` 在单文件保存页面、票据、回执与超时。实际图和修订由浏览器桥接检查，后端不能代表另一页修改图。 现行画布入口（原位置 `astrophoto/api/canvas.py`） · [浏览器桥接](../../../../../frontend/src/host/canvasBridge.ts#L15)
2. 原生文件操作包括列表、读取、新空白标签、打开或聚焦现有标签、另存、重命名、删除和导入。浏览器工作流管理保有关联的草稿和打开状态，宿主文件适配检查限定根并安全发布文件。 现行原子发布（原位置 `astrophoto/api/canvas.py`） · [浏览器文件操作](../../../../../frontend/src/host/workflowActions.ts#L33)
3. 运行请求通过当前主图和浏览器原生队列提交。现行 MCP 另行查询或取消 `api/jobs/{task_id}`，对任务中报告的产物查询可用性。计划把任务状态、定向取消语义和产物投影放到后端执行用例，MCP 保留调用和展示。 [浏览器运行](../../../../../frontend/src/host/canvasRun.ts#L7) · [现行工具](../../../../../mcp/src/astrophoto_mcp/tools/workflow.py) · [原生作业客户端](../../../../../mcp/src/astrophoto_mcp/clients/catalog.py)
4. 节点查看和对比当前借画布回传获取来源，再由 `NodeTuning` 打开源文件、验证指纹、访问 Siril 当前结果。科学路由还混合 FITS 列表、画布显示设置和节点退役。重构时按这三项的所有者交接。 节点查看（原位置 `astrophoto/api/node_tuning.py`） · 科学路由（原位置 `astrophoto/api/scientific.py`）

#### 3. 逐文件与函数职责

下面的函数名是目标接口候选。文件位置、调用者、状态所有权和错误边界用于分工，最终公开方法、路径、状态、端口和签名在对应批次的交接页确认。 `__init__.py` 仅用于包声明和必要的显式导出，导入不打开素材库、不接入事件循环、不启动宿主。

##### 3.1 画布和宿主文件

| 单个目标文件 | 函数及输入输出 | 内部职责与限制 | 现有来源 |
| --- | --- | --- | --- |
| `astrophoto/workflow/canvas/schemas.py` | `CanvasEnvelope`、`CanvasCommand`、`CanvasReceipt` 和动作参数模型。结构化消息转校验过的命令或回执。 | 区分会话、目标、图修订、文件修订和命令 ID。动作限定为已声明能力，分开普通消息与工作流正文限额。动作参数只校验结构，目标和修订最后由当前所有者检查。 | 命令与限额（原位置 `astrophoto/api/canvas.py`） |
| `astrophoto/workflow/canvas/routes.py` | `routes()`、`socket_handler()`、`list_sessions()`、`submit_command()`、`get_receipt()`、`create_workflow()`。请求映射到用例和 HTTP/WS 响应。 | 复用公共授权、解析、错误包装。页面 WS 与 Agent HTTP 保留各自来源检查。Node compare 和正式产物查询分别交预览和执行路由所有者，既有路径由公共注册器只注册一次。 | 现行七条路由（原位置 `astrophoto/api/canvas.py`） |
| `astrophoto/workflow/canvas/service.py` | `list_sessions()`、`submit(session, payload, command_id)`、`receipt(command_id)`、`finish(session, command_id, reply)`、`disconnect(session)`。返回目标快照或命令回执。 | 单个宿主事件循环持有票据。有界保留、同会话同 ID 同载荷重放、ID 冲突拒绝、超时/断线保留 `unconfirmed`。核对回执属于原会话并限制超长响应。待完成票据不能为腾空间而删除。 | 现行票据（原位置 `astrophoto/api/canvas.py`） · 现行回执（原位置 `astrophoto/api/canvas.py`） |
| `astrophoto/workflow/canvas/workflows.py` | `workflow_command(session, action, ...) → receipt`、`create_from_page(path, content) → created`、`validate_listing(query, folder, cursor, limit, reply)`。 | 负责工作流文件动作的条件和回执。列表处理文件夹和游标，另存与导入使用新路径，重命名和删除需要匹配文件修订且文件未被打开。跨页状态不安全时拒绝，保持打开的草稿。原生文件访问归宿主适配。 | 现行文件动作分发（原位置 `astrophoto/api/canvas.py`） · 现行分页回执检查（原位置 `astrophoto/api/canvas.py`） |
| `astrophoto/host/canvas_bridge.py` | `connect(page) → session`、`sessions()`、`send(session, wire_payload, deadline)`、`read_messages(page)`、`disconnect(session)`。 | 持有 WS 连接和页面容量，负责心跳、帧长、并发和清理。当前页面上限 16、命令 256、普通消息 256 KiB、工作流正文上限 4 MiB、等待预算 5 秒作为迁移对照。传输出错交票据用例记原结果未知，不重新发送。 | 现行 WS 生命周期（原位置 `astrophoto/api/canvas.py`） · 现行发送和超时（原位置 `astrophoto/api/canvas.py`） |
| `astrophoto/host/workflow_files.py` | `resolve_workflow_path(root, relative, folder=False) → Path`、`create_workflow_file(root, relative, content)`。 | 仅解析宿主工作流根中的相对路径，拒绝越界、不合法片段，文件要求 `.json`。同目录暂存、刷盘后无替换发布；重名为冲突，清理只处理自身临时文件。使用阶段保留真实路径与文件状态检查。 | 现行路径检查（原位置 `astrophoto/api/canvas.py`） · 现行原子创建（原位置 `astrophoto/api/canvas.py`） |

调用关系是公共路由 → 动作/文件用例 → WS 或宿主文件适配。 `workflow_run` 的回执解释归执行用例，`node_inspect` 的私有字段处理归预览比较用例。画布动作涵盖 `inspect`、`find`、`apply`、`node_search`、`node_describe`、列出与打开子图及节点查看。前端负责判定当前目标、根图/子图、读写能力、用户编辑中状态以及节点和端口是否存在，按浏览器实际操作结果返回 `completed/rejected/partial/unconfirmed`。 [画布协议](../../../../../docs/api/http/contracts.md#在线画布) · [当前编辑入口](../../../../../frontend/src/host/canvasActions.ts#L126)

##### 3.2 正式运行和任务产物

| 单个目标文件 | 函数及输入输出 | 内部职责与限制 | 现有来源 |
| --- | --- | --- | --- |
| `astrophoto/workflow/execution/schemas.py` | `RunRequest`、`SubmissionReceipt`、`JobStatus`、`ArtifactRef`。解析主图目标与修订，返回提交、任务、定向取消或产物结果。 | `command_id/request_id` 与获得确认的 `task_id` 关联。区分提交未知、任务未知和失败。产物引用为任务内稳定条目，正式输出、宿主图片和节点结果有各自类型。 | [现行工具契约](../../../../../docs/api/mcp/workflow.md) · [原生回执验证](../../../../../mcp/src/astrophoto_mcp/clients/catalog.py) |
| `astrophoto/workflow/execution/routes.py` | `routes()`、`run_workflow()`、`job_status()`、`cancel_job()`、`get_artifact()`、`get_registered_output()`。 | 同一后端对两个客户端提供业务语义。保留现行工作流运行通过画布动作提交与回读的关系，新的集中状态/取消入口按交接确认。对已登记产物核对库身份与读取授权。 | 现行产物入口（原位置 `astrophoto/api/canvas.py`） · [现行调用和取消](../../../../../mcp/src/astrophoto_mcp/tools/workflow.py) |
| `astrophoto/workflow/execution/service.py` | `submit_run(target, revision, request_id)`、`status(task_id or request_id)`、`cancel(task_id)`。 | 宿主主图当前修订通过后才提交，浏览器原生队列负责图序列化和实际 `prompt_id`。回执丢失先查原命令和本机任务，拒绝盲重发。取消仅针对选定任务；取消成功而队列移除待执行任务无历史时保存有限回执，终态未明按事实呈现。 | [回执、运行和状态](../../../../../mcp/src/astrophoto_mcp/tools/workflow.py#L17) · [现行定向取消](../../../../../mcp/src/astrophoto_mcp/tools/workflow.py) |
| `astrophoto/workflow/execution/artifacts.py` | `list_artifacts(task_id, outputs)`、`get_artifact(artifact_id)`，按本任务历史解析投影和可用性。 | 只消费任务正式报告的条目。验证 UUID、节点归属、宿主输出子目录或 `output_id`，区分 `available/missing`。原生文件走宿主读取能力，库内已登记输出走素材用例。禁止从用户提供的本地路径拼接出任意产物。 | [现行产物投影](../../../../../mcp/src/astrophoto_mcp/tools/workflow.py#L30) · [现行产物回查](../../../../../mcp/src/astrophoto_mcp/tools/workflow.py) |
| `astrophoto/host/queue.py` | `get_job(task_id)`、`cancel_job(task_id)`、`artifact_head(native_reference)`。返回 ComfyUI 确认的作业或可用性。 | 隔离原生作业与产物接口差异，核对作业 ID、取消响应和输出结构。保留宿主状态 `pending/in_progress/completed/failed/cancelled`。不建立第二个队列；宿主不支持定向取消时明确反馈，不能升级成取消全队列。 | [现行原生请求](../../../../../mcp/src/astrophoto_mcp/clients/catalog.py) |
| `astrophoto/workflow/results.py` | `record_formal_result(context, producer_result) → FormalResultRef`、`acquire_result(ref, consumer) → ResultLease`、`finish_run(run_id)`、`retire(scope)`。 | 工作流确认本次运行、节点、端口及结果版本；存储负责缓存根校验、版本和实体文件租约。预览显示、当前候选、正式结果、已入库素材分别记录身份。已交付的正式结果等队列及读取方释放后才可清理。 | [现行节点结果存储](../../../../../astrophoto/storage/node_results.py#L18) · [AutoStretch 队列结果](../../../../../extension/siril/previews.py#L281) · [当前入库](../../../../../astrophoto/assets/library/service.py#L185) |

`execution/schemas.py` 的现行参考是[工作流公开工具契约](../../../../../docs/api/mcp/workflow.md)与[原生回执格式的当前适配](../../../../../mcp/src/astrophoto_mcp/clients/catalog.py)。队列批次首先保持现有 `runCanvas` 的宿主提交路径，换位的是业务解释与对外接口的责任。UI 与 Agent 均使用宿主原生执行；加入或连接节点不提交作业。

##### 3.3 预览、比较与作用域退役

| 单个目标文件 | 函数及输入输出 | 内部职责与限制 | 现有来源 |
| --- | --- | --- | --- |
| `astrophoto/workflow/preview/schemas.py` | `StartPreview`、`PreviewStatus`、`CompareInput`、`CompareResult`、`PreviewSettings`。 | 解析 `owner`、请求标识、允许的参考来源、显示因子和区域，校验字段组合及版本。结构层保留当前 1、2、4 因子和六个区域，计算参数按声明的 Siril 命令校验。 | [当前预览契约](../../../../../docs/api/http/contracts.md#siril-与科学预览) · 现行比较区域（原位置 `astrophoto/api/node_tuning.py`） |
| `astrophoto/workflow/preview/routes.py` | `routes()`、`start_preview()`、`read_job()`、`read_image()`、`validate_job()`、`cancel_preview()`、`compare_node()`、`get_settings()`、`update_settings()`、`retire_scope()`。 | 现有 AutoStretch、单图/参考图、显示结果、裁剪读图、作业状态/等待/图像/校验/取消均逐项登记。Siril 设置和命令元数据归软件能力；FITS 来源分页由素材能力登记。比较入口保留来源与目标绑定授权。 | [现行预览路由](../../../../../extension/siril/routes.py) · 现行科学路由（原位置 `astrophoto/api/scientific.py`） |
| `astrophoto/workflow/preview/service.py` | `start_preview(owner, source, command, parameters, factor)`、`start_result_view(...)`、`get_job(...)`、`wait_display(...)`、`read_view(...)`、`cancel(...)`、`retire_scope(owner)`。 | 流程协调 owner 最新候选、作业回查、输入版本冲突和取消。裁剪参考图、单图处理和正式文件显示各自沿现有能力委托。Siril 执行器持有工作进程和临时文件，Storage 持有缓存；作业状态与取消权按交接仅由一个对象负责。旧作业、节点退役或来源变化不再发布候选。 | [现行作业执行](../../../../../extension/siril/previews.py#L318) · 现行退役（原位置 `astrophoto/api/scientific.py`） |
| `astrophoto/workflow/preview/inspection.py` | `inspect(session, page_reply) → NodeInspection`、`validate_input(ref, target)`、`compare(request, inspect_live) → CompareResult`。 | 丢弃浏览器私有字段，按 `session/target/node` 和来源版本生成短时 `input_ref`。每次比较回查活图和来源指纹；上游引用所在路径须与指纹映射一致。无可用候选时返回原图，未对齐时只允许整图。当前输入引用上限 256、有效期 900 秒用于回归。依赖素材路径和图像读视图、Siril 当前预览能力。 | 现行调参实现（原位置 `astrophoto/api/node_tuning.py`） |
| `astrophoto/workflow/preview/settings.py` | `get_settings()`、`update_canvas_settings(expected_revision, canvas)`。 | 返回当前画布显示尺寸、范围与配置修订。通过存储公开配置入口读写，冲突沿配置修订报告。画布显示尺寸与节点降采样设置分开，双方名称和持久化位置按现有配置消费方交接。 | 现行预览配置（原位置 `astrophoto/api/scientific.py`） |

Siril 可以从有效的全尺寸候选复用正式执行，复用条件由当前来源、版本、参数和可交付的值验证。降采样或仅显示的 PNG 用于预览。正式回执发布前应能验证输出尺寸与格式，不把 UI 预览路径、`input_ref` 或临时文件名用作入库权威。 [现行正式执行分支](../../../../../extension/siril/previews.py#L281) · [正式路径契约](../../../../../docs/domains/workflow.md)

##### 3.4 通用 V3 节点

| 单个目标文件 | 函数及输入输出 | 内部职责与限制 | 现有来源 |
| --- | --- | --- | --- |
| `nodes/__init__.py` | `node_types()` 或等价显式注册表。 | 只列本模块 V3 节点并供宿主装配调用。Siril 由自己的 Bundle 注册，导入没有业务资源副作用。 | [根节点注册](../../../../../__init__.py) |
| `nodes/scientific.py` | `ScientificNode.storage()`、`fingerprint_inputs()`、`PathSourceNode.define_schema()/execute()`、文件与文件夹节点 `resolve()`、汇集与提取节点 `execute()`。 | 公共 `IMAGE_PATH/FOLDER_PATH` 为绝对路径。来源节点转发已登记素材 ID 或受信本地资源，不产生第二次登记；执行时重新校验。汇集和提取接收路径输入，交给文件用例准备和原子发布，按端口顺序回传 `astrophoto_paths`，多项提取无单文件输出时置空占位。 | [通用科学节点](../../../../../nodes/scientific.py#L19) |
| `astrophoto/workflow/execution/inputs.py` | `resolve_file(ref)`、`resolve_folder(ref)`、`collect_files(inputs, scope, checkpoint)`、`extract_files(folder, selected, scope, checkpoint)`。 | 将素材身份或已通过授权的本地路径解析成可读文件/集合，解析选择项和检查同名或越界。仅聚合文件夹第一层，用现有复制及名称避让，保留原件。取消和拷贝失败保持上次成功结果，输出发布由存储作用域完成。 | [来源与汇集、提取](../../../../../nodes/scientific.py#L61) · [现有文件聚合](../../../../../astrophoto/storage/aggregation.py#L50) |
| `nodes/collect_result.py` | `define_schema()`、`execute(result_input, ...)`。返回本次入库的条目 ID 和宿主执行回执。 | 只接收本次可验证正式节点产物。向工作流取得读租约，再调 `@library` 的受管复制和提交用例；回写成功前等待已提交结果。多个下游从同一结果读取，节点不自行写库。 | [现行资产收录边界](../../../../../astrophoto/assets/library/service.py#L185) · [首轮交接](first-acceptance-story.md#8-收录结果并导出) |
| `nodes/ComfyUIFEExampleVueBasic.py` | `define_schema()`、`execute(custom_vue_component_basic)`。接受绘图 Widget 已上传的宿主路径，返回 `IMAGE`。 | 只校验宿主 Widget 交付值并复用 LoadImage。上传、草稿和失败展示由浏览器管理。若改节点标识或 Widget 序列化字段，与前端登记和端到端夹具同批。 | [现行绘图 V3 入口](../../../../../nodes/ComfyUIFEExampleVueBasic.py#L6) · [浏览器绘图接入](../../../../../frontend/src/host/drawing.ts#L11) |

#### 4. 正式结果交接及资源约束

1. 正式执行后，Siril 交给工作流的是受信产物来源。候选交接字段是任务、节点、输出槽、结果作用域、版本、来源与结果指纹，以及介质类型。以实际的队列、发布回执和文件为证据，接口只从可信运行上下文接受产物声明。 `IMAGE_PATH` 继续作为正常科学连线的值，入库如何取得相同运行的正式引用由本批冻结。
2. 缓存退役和当前显示失效有各自时机。先停止/失效该 owner 的预览，存储标记作用域退役并禁止新发布。已排入队列的有效正式版本在队列和消费者释放前仍可供本次任务读取。两条输出分支均可读取同一版本。出现源替换、丢失、跨实例或无法证明正式身份时返回明确失败。重启后的暂存版本失效按缓存策略处理。
3. 当前 `collect_output(output_id)` 要求先有 `FormalOutput`，将同工作区文件登记为同一 ID 的资产。AutoStretch 队列交出的是版本路径和节点回执，未在上述接口登记。首轮节点收录方案请 @library 提供受管文件发布与新登记事务；证明复制及登记完成后再回报成功。已有其他正式输出登记语义照现行入口继续核对，实际改动由调用方清单决定。 [AutoStretch 回执](../../../../../extension/siril/nodes/autostretch.py) · [收录实现](../../../../../astrophoto/assets/library/service.py#L185)
4. 已提交但回执不明先按原始实例和原任务查询；临时资源由其持有者清理。产物消费阶段重核文件快照及租约，节点不因预览更新而自动选择新来源。ComfyUI 原生磁盘导出由 Siril 对现有宿主输出路径执行，素材登记由素材能力触发。

#### 5. 独立迁移批次与验收

| 批次 | 移动和切换 | 通过条件与证据 |
| --- | --- | --- |
| W1 画布会话、动作和回查 | 从 `canvas.py` 提取命令、WS 和回执职责。 `@host` 同批接公共注册，`@frontend` 核对 WS 和实际图修订，`@mcp` 核对工具。 | 两个页面可区分，错页回执拒收；同命令重放只执行一次，冲突拒绝；断线保留原命令状态；只读子图、批量编辑部分失败能回查。 [现有回执验证](../../../../../tests/integration/test_canvas_api.py#L106) |
| W2 原生文件 | 文件路径和发布进宿主适配，文件动作与分页解释进用例，浏览器继续持有原生标签和草稿。 | 并发创建仅一份完整文件；越界、同名冲突、分页错误明确；新建、另存、导入、打开、读取、关闭后改名删除及旧文件修订用例通过。 [现行创建测试](../../../../../tests/integration/test_canvas_api.py#L20) · [现行前端文件测试](../../../../../frontend/tests/host/workflowActions.test.ts) |
| W3 运行、状态和产物 | 准备任务回执、定向取消和结果元数据接口。在 MCP 读取接口切换时迁出原生业务解释。 | 主图修订改变时拒绝提交，一次命令至多入队一次；已提交未知时可依原 ID 查作业，定向取消只作用该任务；能区分被清理、缺失和实际可读产物。 [当前运行适配](../../../../../frontend/src/host/canvasRun.ts#L7) |
| W4 科学来源、预览和比较 | FITS 列表归素材。迁出预览设定、调参和退役，协调 Siril 作业的分界，核对可见协议和值。 | 已登记或可信本地文件来源、文件夹、重名汇集/提取、全图与分区比较、来源变化、取消、节点删除和显示状态按契约回归。 [节点测试](../../../../../tests/nodes/test_sources.py) · [当前比较测试](../../../../../tests/integration/test_canvas_api.py#L308) |
| W5 正式结果与两类消费者 | 接入 Siril 正式全尺寸结果、入库节点与导出分支，待 @storage/@library/@siril 交接后联调。 | 模拟和独立宿主均验证同次正式版本、降采样候选拒绝入库、两分支消费期间不被清理、重复入库按已确认语义，成功后资产、文件和输入都可查询。走完[首轮验收故事](first-acceptance-story.md)与取消、重启、来源替换用例。 |
| W6 普通节点和全量验收 | 汇集、提取、绘图、来源槽、命令、保存文件、任务、预览、产物各入口核对登记、前端与 MCP。 | 通用节点注册及翻译清单同步；绘图上传失败不入队且草稿可重试；宿主后端重启加载本模块分支，记录实际验证与仍未覆盖场景。 [绘图失败用例](../../../../../frontend/tests/host/drawing-upload-failure.mjs) |

从仓库根用 `uv run pytest tests/integration/test_canvas_api.py tests/nodes/test_sources.py` 做本模块核心回归。其他批次的已有测试选择和真实宿主验证由对应子 Agent提供。真实宿主改后端后，先核对该窗口 PID、分配端口、工作树和数据根，直接重启该隔离实例，再核对状态及路由。使用独立 uv 工作区，宿主仅安装其运行依赖。设计阶段的检查是源码核对，运行验证要在实施批次单独记录。

#### 6. 跨模块交接与交付

| 对方 | 本模块下游依赖或输出 | 合入门槛 |
| --- | --- | --- |
| `@host` | WS 和 HTTP 路由贡献、浏览器同源/Agent 回环权限、状态可读条件、关闭钩子；根入口消费通用节点清单。 | 同一能力只注册一次，接口错误与公共注册一致。根入口禁止在导入和节点执行阶段初始化存储。 |
| `@storage` | 作用域、配置修订、路径读取和缓存租约。确定退役及正式队列已交付结果的清理时机。 | 目录根和实例归属一致，借出期间有明确生存期，失败只清理持有资源。 |
| `@library` | 接收 FITS 来源分页及路径解析消费契约，提供正式结果的受管复制和入库事务。 | 素材/结果引用、登记 ID 和文件可区分；证明文件已安全发布与数据库已提交。 |
| `@siril` | 计算及进程所有者，提供预览能力以及可信正式产物声明。其软件设置、命令表和节点适配保持自己所有权。 | 全尺寸正式输出与候选区分，实际确认来源/参数/维度、缓存退役和取消责任。 |
| `@frontend` | 公开动作、目标和修订、槽位、结果显示字段。浏览器应用真实图操作、工作流草稿、原生入队和绘图上传。 | 真实画布迁入、拖拽、端口联动及重连验证。用户可见变更由主 Agent 按仓库规则处理。 |
| `@mcp` | 会话选择、已知命令和任务字段。工具在同一指定实例调用共用接口和回查原目标。 | 工具分组、请求模型、结果未知和定向取消逐项覆盖，不直接读取库或缓存。 |

交付清单包括逐文件迁出与新路径、路由和内部接口差异、用例测试命令与结果、隔离宿主地址和验证记录、仍未覆盖场景。把新增函数契约交给提供方和消费者核对，保留持久状态及用户能力的依据；已批准替换的路径同批清理。同步[工作流领域](../../../../../docs/domains/workflow.md)、[HTTP 契约](../../../../../docs/api/http/contracts.md#在线画布)、[MCP 画布](../../../../../docs/api/mcp/canvas.md)、[工作流工具契约](../../../../../docs/api/mcp/workflow.md)和相应验证入口，由总控合成最终发布资料。

### 7.5 Siril 与处理节点

`@siril` 拥有 `extension/siril/` 的 Python 源、处理节点和对应测试。 `@frontend` 管理 `extension/siril/frontend/`，`@integration` 持有正式生成物和发行检查。按[主 Agent 分派安排](#1-分派写入权与端口)使用本模块工作树与联调环境。以下路径是[仓库结构方案](repository-structure-plan.md)下的设计候选。

#### 1. 文件迁移清单

下表每行对应一个现有 Python 文件。节点文件的 `load_node` 装配 V3 Schema 与执行，具体业务入口列在该行。目标路径相对仓库根目录。节点经受控 CLI 及参数调用，保存各自的输入约束、结果作用域、取消与错误回执。

| 源文件 | 候选目标 | 入口及内部职责和边界 |
| --- | --- | --- |
| [__init__.py](../../../../../extension/siril/__init__.py) | `extension/siril/__init__.py` | 软件包入口，保持导入无存储初始化。 |
| [_dependencies.py](../../../../../extension/siril/_dependencies.py) | `extension/siril/_dependencies.py` | 核对实际依赖入口。软件模型使用共用 HTTP 契约，工作流和存储按 C3/C6 提供窄接口，替换对 `storage_api.fields()` 等其他能力 HTTP 校验助手的依赖。 |
| [arithmetic.py](../../../../../extension/siril/nodes/arithmetic.py) | `extension/siril/nodes/arithmetic.py` | AstroPhotoSiril_arithmetic 的 `load_node`；对单张 FITS 图像应用 Siril 图像或数值算术运算。业务入口 `arithmetic_command`, `prepare_second`, `calculate_image`。 |
| [asinh.py](../../../../../extension/siril/nodes/asinh.py) | `extension/siril/nodes/asinh.py` | AstroPhotoSiril_asinh 的 `load_node`；对单张单通道或 RGB 图像应用反双曲正弦拉伸。业务入口 `asinh_command`, `stretch_asinh`。 |
| [auto_ghs.py](../../../../../extension/siril/nodes/auto_ghs.py) | `extension/siril/nodes/auto_ghs.py` | AstroPhotoSiril_autoghs 的 `load_node`；根据图像背景自动确定对称点，使用广义双曲曲线拉伸单张图像。业务入口 `autoghs_command`, `check_finite_image`, `stretch`。 |
| [autostretch.py](../../../../../extension/siril/nodes/autostretch.py) | `extension/siril/nodes/autostretch.py` | AstroPhotoSirilAutoStretch 的 `load_node`；根据背景自动计算非线性拉伸，显示暗弱细节。由节点 `execute()` 驱动。 |
| [background.py](../../../../../extension/siril/nodes/background.py) | `extension/siril/nodes/background.py` | AstroPhotoSiril_background 的 `load_node`；拟合并减去单张或一组图像中的背景梯度。CFA 图像建议优先使用一阶多项式。业务入口 `background_command`, `extract_background`。 |
| [background_statistics.py](../../../../../extension/siril/nodes/background_statistics.py) | `extension/siril/nodes/background_statistics.py` | AstroPhotoSiril_background_statistics 的 `load_node`；测量整幅图像各通道的背景亮度和背景噪声近似值。业务入口 `parse_statistics`, `measure`。 |
| [bad_pixels.py](../../../../../extension/siril/nodes/bad_pixels.py) | `extension/siril/nodes/bad_pixels.py` | AstroPhotoSirilBadPixelRepair 的 `load_node`；检测并修复单张或批量图像中的坏像素。业务入口 `repair_pixels`。 |
| [banding.py](../../../../../extension/siril/nodes/banding.py) | `extension/siril/nodes/banding.py` | AstroPhotoSiril_fixbanding 的 `load_node`；修正单张图像或文件夹中图像的水平或垂直条纹。业务入口 `banding_command`, `correct_image`, `correct_batch`。 |
| [batch.py](../../../../../extension/siril/batch.py) | `extension/siril/batch.py` | `convert_frames/process_batch` 暂存与转换序列、逐帧校验和发布；部分成功语义需保留。 |
| [binning.py](../../../../../extension/siril/nodes/binning.py) | `extension/siril/nodes/binning.py` | AstroPhotoSiril_binxy 的 `load_node`；按方形区域合并像素。边缘不足一个完整区域的像素会被舍去；处理会清除 WCS，整数图像求和值可能被截断。CFA 图像请谨慎处理。由节点 `execute()` 驱动。 |
| [bundle.py](../../../../../extension/siril/bundle.py) | `extension/siril/bundle.py` | `SirilBundle` 装配软件服务、预览、注册与关闭；由宿主决定生命周期。 |
| [calibration.py](../../../../../extension/siril/nodes/calibration.py) | `extension/siril/nodes/calibration.py` | AstroPhotoSirilCalibration 的 `load_node`；使用偏置场、暗场和平场校准单张或批量图像。业务入口 `calibrate_images`。 |
| [ccm.py](../../../../../extension/siril/nodes/ccm.py) | `extension/siril/nodes/ccm.py` | AstroPhotoSiril_ccm 的 `load_node`；对 RGB 图像应用指定的 3×3 颜色矩阵；不执行自动颜色校准。业务入口 `ccm_command`, `check_finite`, `check_rgb`, `convert_single`, `convert_batch`。 |
| [center_of_gravity.py](../../../../../extension/siril/nodes/center_of_gravity.py) | `extension/siril/nodes/center_of_gravity.py` | AstroPhotoSiril_cdg 的 `load_node`；测量符合亮度阈值的区域的等权中心；RGB 使用第一通道，CLI 坐标精度为 0.001 像素。业务入口 `parse_center`, `measure_center`。 |
| [cfa_extraction.py](../../../../../extension/siril/cfa_extraction.py) | `extension/siril/cfa_extraction.py` | `extract_channels` 是 Bayer 绿色/Hα 等节点的共享单图和批处理逻辑。 |
| [clahe.py](../../../../../extension/siril/nodes/clahe.py) | `extension/siril/nodes/clahe.py` | AstroPhotoSiril_clahe 的 `load_node`；通过 CLAHE 增强局部对比度。处理中间值会量化，超范围数据可能被截断。业务入口 `clahe_command`, `clahe_image`。 |
| [color_split.py](../../../../../extension/siril/nodes/color_split.py) | `extension/siril/nodes/color_split.py` | AstroPhotoSiril_split 的 `load_node`；将一张 RGB 彩色图像拆分为所选色彩模型的三个分量。业务入口 `split_color`。 |
| [command_presentation.py](../../../../../extension/siril/command_presentation.py) | `extension/siril/command_presentation.py` | 节点目录、显示和搜索元信息，与 @frontend 协同翻译消费。 |
| [command_table.py](../../../../../extension/siril/command_table.py) | `extension/siril/command_table.py` | Siril 目标版本和命令清单。 |
| [commands.py](../../../../../extension/siril/commands.py) | `extension/siril/commands.py` | `Parameter/Command.values/arguments` 拥有参数校验和 Siril 命令构造；`catalogue` 导出可用能力。 |
| [cropping.py](../../../../../extension/siril/nodes/cropping.py) | `extension/siril/nodes/cropping.py` | AstroPhotoSiril_crop 的 `load_node`；保留单张图像的矩形区域，或用同一区域裁剪一组 FITS 图像。业务入口 `crop_frames`, `crop_images`。 |
| [denoise.py](../../../../../extension/siril/nodes/denoise.py) | `extension/siril/nodes/denoise.py` | AstroPhotoSiril_denoise 的 `load_node`；使用 NL-Bayes 对图像降噪；处理和预览可能需要较长时间。业务入口 `denoise_command`, `denoise_image`。 |
| [edge_preserving.py](../../../../../extension/siril/nodes/edge_preserving.py) | `extension/siril/nodes/edge_preserving.py` | AstroPhotoSiril_epf 的 `load_node`；使用双边或引导滤波减少噪声，同时尽可能保留边缘。业务入口 `epf_command`, `inspect_inputs`, `filter_image`。 |
| [entropy.py](../../../../../extension/siril/nodes/entropy.py) | `extension/siril/nodes/entropy.py` | AstroPhotoSiril_entropy 的 `load_node`；测量整幅图像的直方图熵。RGB 各通道的熵相加，Siril CLI 输出三位小数。业务入口 `parse_entropy`, `check_finite_input`, `measure_entropy`。 |
| [extract_green.py](../../../../../extension/siril/nodes/extract_green.py) | `extension/siril/nodes/extract_green.py` | AstroPhotoSiril_extract_Green 的 `load_node`；从未去马赛克的 Bayer CFA 图像提取绿色信号，对绿色滤镜像素求平均。由节点 `execute()` 驱动。 |
| [extract_ha.py](../../../../../extension/siril/nodes/extract_ha.py) | `extension/siril/nodes/extract_ha.py` | AstroPhotoSirilExtractHa 的 `load_node`；从未去马赛克的 Bayer CFA 图像提取红色滤镜信号。输入是否适合 Hα 处理取决于拍摄滤镜。由节点 `execute()` 驱动。 |
| [extract_haoiii.py](../../../../../extension/siril/nodes/extract_haoiii.py) | `extension/siril/nodes/extract_haoiii.py` | AstroPhotoSiril_extract_HaOIII 的 `load_node`；从使用适合滤镜拍摄、尚未去马赛克的 Bayer CFA 图像分别提取 Hα 和 OIII 信号。由节点 `execute()` 驱动。 |
| [flat.py](../../../../../extension/siril/nodes/flat.py) | `extension/siril/nodes/flat.py` | AstroPhotoSiril_grey_flat 的 `load_node`；均衡 CFA 平场各颜色通道的平均亮度，帮助减少校准时的色偏。校准图像节点也提供此选项。由节点 `execute()` 驱动。 |
| [flip.py](../../../../../extension/siril/nodes/flip.py) | `extension/siril/nodes/flip.py` | AstroPhotoSiril_flip 的 `load_node`；上下或左右翻转单张图像。业务入口 `flip_command`, `flip_image`。 |
| [fourier.py](../../../../../extension/siril/nodes/fourier.py) | `extension/siril/nodes/fourier.py` | AstroPhotoSiril_fft 的 `load_node`；将单张图像变换为傅里叶幅值与相位，或从匹配的两者重建图像。业务入口 `inspect_spectrum`, `inspect_pair`, `fourier_image`。 |
| [frame_identity.py](../../../../../extension/siril/frame_identity.py) | `extension/siril/frame_identity.py` | `digest/read_manifest/write_manifest/group_planes` 维持四路 CFA 帧身份与匹配。 |
| [gaussian_blur.py](../../../../../extension/siril/nodes/gaussian_blur.py) | `extension/siril/nodes/gaussian_blur.py` | AstroPhotoSiril_gauss 的 `load_node`；使用高斯滤波平滑单张图像。业务入口 `gaussian_command`, `blur_image`。 |
| [ght.py](../../../../../extension/siril/nodes/ght.py) | `extension/siril/nodes/ght.py` | AstroPhotoSiril_ght 的 `load_node`；对单张图像或文件夹应用广义双曲拉伸或逆变换。业务入口 `ght_command`, `stretch_image`, `stretch_batch`。 |
| [green_reduction.py](../../../../../extension/siril/nodes/green_reduction.py) | `extension/siril/nodes/green_reduction.py` | AstroPhotoSiril_rmgreen 的 `load_node`；使用 SCNR 减弱单张 RGB 图像中的绿色偏色。业务入口 `green_reduction_command`, `green_reduction_image`。 |
| [icc.py](../../../../../extension/siril/nodes/icc.py) | `extension/siril/nodes/icc.py` | AstroPhotoSiril_icc 的 `load_node`；为 RGB FITS 图像指定、转换或移除 ICC 色彩配置。业务入口 `rgb_profile`, `fits_color_state`, `apply_icc`。 |
| [image_export.py](../../../../../extension/siril/nodes/image_export.py) | `extension/siril/nodes/image_export.py` | AstroPhotoSiril_export 的 `load_node`；将一张 FITS 图像导出到 ComfyUI 输出文件夹，不自动拉伸。业务入口 `export_command`, `export_image`。 |
| [invert.py](../../../../../extension/siril/nodes/invert.py) | `extension/siril/nodes/invert.py` | AstroPhotoSiril_neg 的 `load_node`；反转图像像素值，生成反相 FITS，而非仅切换显示模式。业务入口 `invert_image`。 |
| [light_curve.py](../../../../../extension/siril/nodes/light_curve.py) | `extension/siril/nodes/light_curve.py` | AstroPhotoSiril_light_curve 的 `load_node`；对具备观测时间的已对齐 FITS 帧测量目标星与比较星，输出近似差分星等。业务入口 `PhotometryOptions`, `parse_references`, `commands`, `comparison_command`, `validate_star_list`, `frame_information`, `require_reference_wcs`, `parse_curve`, `measure_light_curve`。 |
| [linear_matching.py](../../../../../extension/siril/nodes/linear_matching.py) | `extension/siril/nodes/linear_matching.py` | AstroPhotoSiril_linear_match 的 `load_node`；根据已对齐的参考图拟合线性亮度变换。业务入口 `linear_match_command`, `validate_linear_log`, `match_image`。 |
| [linear_stretch.py](../../../../../extension/siril/nodes/linear_stretch.py) | `extension/siril/nodes/linear_stretch.py` | AstroPhotoSiril_linstretch 的 `load_node`；对单张图像或文件夹中的图像应用线性黑点拉伸。业务入口 `linear_command`, `stretch_image`, `stretch_batch`。 |
| [median_filter.py](../../../../../extension/siril/nodes/median_filter.py) | `extension/siril/nodes/median_filter.py` | AstroPhotoSiril_fmedian 的 `load_node`；将原图与中值滤波结果混合，减弱孤立噪点。业务入口 `median_command`, `median_image`。 |
| [memory_preview.py](../../../../../extension/siril/memory_preview.py) | `extension/siril/memory_preview.py` | `MemoryPreviewService.prepare/available/close` 管理工作进程；`SirilMemoryPreview.display/start_save/finish` 维护共享缓冲与保存回执。 |
| [merge_cfa.py](../../../../../extension/siril/nodes/merge_cfa.py) | `extension/siril/nodes/merge_cfa.py` | AstroPhotoSiril_merge_cfa 的 `load_node`；将四张对应的 CFA 位置子图重建为一张 Bayer 马赛克图像。业务入口 `plane_layout`, `reconstruct`, `reconstruct_folders`。 |
| [midtones.py](../../../../../extension/siril/nodes/midtones.py) | `extension/siril/nodes/midtones.py` | AstroPhotoSiril_mtf 的 `load_node`；对单张图像或支持的图像序列应用中间调传递，也可对单张图像近似逆向处理。业务入口 `mtf_command`, `check_input`, `validate_frame`, `transfer_single`, `transfer_batch`。 |
| [modasinh.py](../../../../../extension/siril/nodes/modasinh.py) | `extension/siril/nodes/modasinh.py` | AstroPhotoSiril_modasinh 的 `load_node`；对单张图像或文件夹应用修改型反双曲正弦拉伸或逆变换。业务入口 `modasinh_command`, `stretch_image`, `stretch_batch`。 |
| [node.py](../../../../../extension/siril/node.py) | `extension/siril/node.py` | `SirilNode` 接 ComfyUI V3 端口、结果作用域和资源约定。 |
| [node_definition.py](../../../../../extension/siril/node_definition.py) | `extension/siril/node_definition.py` | `NodeDefinition.describe` 组合公开节点元数据和延迟加载。 |
| [pcc.py](../../../../../extension/siril/nodes/pcc.py) | `extension/siril/nodes/pcc.py` | AstroPhotoSiril_pcc 的 `load_node`；利用星表中的恒星校准已完成星空解析的 RGB 图像。业务入口 `pcc_arguments`, `calibrate`。 |
| [pixel_limits.py](../../../../../extension/siril/nodes/pixel_limits.py) | `extension/siril/nodes/pixel_limits.py` | AstroPhotoSiril_limit 的 `load_node`；将浮点图像的超范围像素限制在 0–1。业务入口 `limit_command`, `limit_image`。 |
| [pixel_thresholds.py](../../../../../extension/siril/nodes/pixel_thresholds.py) | `extension/siril/nodes/pixel_thresholds.py` | AstroPhotoSiril_thresh 的 `load_node`；将低于下限或高于上限的像素钳制到对应边界。业务入口 `threshold_command`, `threshold_image`。 |
| [platesolving.py](../../../../../extension/siril/nodes/platesolving.py) | `extension/siril/nodes/platesolving.py` | AstroPhotoSiril_platesolve 的 `load_node`；使用本地星表或本地求解器为单张或一组图像解析天球坐标。业务入口 `solve_command`, `verify_solution`, `sequence_evidence`, `solve_image`, `solve_batch`。 |
| [preview_worker.py](../../../../../extension/siril/preview_worker.py) | `extension/siril/preview_worker.py` | `write_display/main` 在 Siril Python 环境调用受限接口，处理量化、共享内存和任务命令。 |
| [previews.py](../../../../../extension/siril/previews.py) | `extension/siril/previews.py` | `PreviewService.start/wait_status/read/validate/cancel` 管理预览；`execute_current` 保证队列使用完整候选；`_preview_input/_process_memory` 管理倍率、缓存和提前显示。 |
| [process_tree.py](../../../../../extension/siril/process_tree.py) | `extension/siril/process_tree.py` | `run_process_tree` 管理子孙进程及取消回收，Windows Job 的宿主退出清理不可丢失。 |
| [processing.py](../../../../../extension/siril/processing.py) | `extension/siril/processing.py` | `run_script/process/stretch` 处理 CLI 命令和来源复验；`prepare_preview_input` 生成预览输入；`formal_run/recover_runs` 管理正式结果提交及恢复。 |
| [psf_generation.py](../../../../../extension/siril/nodes/psf_generation.py) | `extension/siril/nodes/psf_generation.py` | AstroPhotoSiril_makepsf 的 `load_node`；根据参考图像或指定模型生成可复用的反卷积点扩散函数。业务入口 `psf_command`, `validate_psf`, `generate_psf`。 |
| [publication.py](../../../../../extension/siril/publication.py) | `extension/siril/publication.py` | `operation_directory/recover_directories` 管理临时目录与恢复；发布暂存、文件身份和 workspace 原子替换。 |
| [purple_reduction.py](../../../../../extension/siril/nodes/purple_reduction.py) | `extension/siril/nodes/purple_reduction.py` | AstroPhotoSiril_unpurple 的 `load_node`；减弱单张 RGB 图像中高于亮度阈值的紫色像素；真实紫色天体也可能受影响。业务入口 `purple_command`, `check_input`, `reduce_purple`。 |
| [region_fill.py](../../../../../extension/siril/nodes/region_fill.py) | `extension/siril/nodes/region_fill.py` | AstroPhotoSiril_fill 的 `load_node`；将整张图像或选定矩形区域填充为指定数值。业务入口 `fill_command`, `fill_image`。 |
| [registration.py](../../../../../extension/siril/nodes/registration.py) | `extension/siril/nodes/registration.py` | AstroPhotoSiril_register 的 `load_node`；使用星点对齐深空图像；彩色图像使用 Drizzle 时应在去马赛克前处理。业务入口 `RegistrationOptions`, `filter_registered_sequence`, `register_folder`。 |
| [registry.py](../../../../../extension/siril/registry.py) | `extension/siril/registry.py` | `NODE_DEFINITIONS/node_types` 是当前 66 个公开节点的注册入口。 |
| [replace_nonpositive.py](../../../../../extension/siril/nodes/replace_nonpositive.py) | `extension/siril/nodes/replace_nonpositive.py` | AstroPhotoSiril_nozero 的 `load_node`；替换整数图像中的零值，或浮点图像中的非正值。业务入口 `nozero_command`, `replace_pixels`。 |
| [resampling.py](../../../../../extension/siril/nodes/resampling.py) | `extension/siril/nodes/resampling.py` | AstroPhotoSiril_resample 的 `load_node`；缩放单张图像或一组 FITS 帧。缩放会清除 WCS；CFA 图像建议先去马赛克。业务入口 `resample_command`, `resize_batch`, `resize_single`。 |
| [resident_preview.py](../../../../../extension/siril/resident_preview.py) | `extension/siril/resident_preview.py` | `ResidentPreview.run/close` 持有串行 CLI，处理启动、错误、取消和关闭。 |
| [rgb_composition.py](../../../../../extension/siril/nodes/rgb_composition.py) | `extension/siril/nodes/rgb_composition.py` | AstroPhotoSiril_rgbcomp 的 `load_node`；合成已对齐的红、绿、蓝单通道图像，可加入亮度图；也可将已有 RGB 图像与亮度图合成。业务入口 `compose_rgb`。 |
| [rgradient.py](../../../../../extension/siril/nodes/rgradient.py) | `extension/siril/nodes/rgradient.py` | AstroPhotoSiril_rgradient 的 `load_node`；围绕目标中心应用 Larson–Sekanina 滤波以观察径向结构；结果不保留原始光度。业务入口 `gradient_command`, `gradient_operations`, `gradient_image`。 |
| [richardson_lucy.py](../../../../../extension/siril/nodes/richardson_lucy.py) | `extension/siril/nodes/richardson_lucy.py` | AstroPhotoSiril_rl 的 `load_node`；使用指定点扩散函数恢复单张或一组图像。业务入口 `rl_command`, `rl_psf_load_command`, `validate_output`, `batch_runner`, `validate_batch_geometry`, `deconvolve`。 |
| [rotate.py](../../../../../extension/siril/nodes/rotate.py) | `extension/siril/nodes/rotate.py` | AstroPhotoSiril_rotate 的 `load_node`；按指定角度旋转单张图像。业务入口 `rotate_command`, `rotate_image`。 |
| [routes.py](../../../../../extension/siril/routes.py) | `extension/siril/routes.py` | `status/discover/save/clear/set_enabled/commands/spcc_references` 的软件契约在 Siril 声明，由公共注册器挂载。预览作业、结果读取和取消路由转交 `@workflow` 的预览能力，消费者与同批路由一起切换。 |
| [Siril 现有 HTTP 参数解析](../../../../../extension/siril/routes.py#L13) | `extension/siril/schemas.py` | 候选软件状态、路径、启用参数和软件命令元数据模型。身份、路径可执行和版本指纹由 `SoftwareService` 实际核对。 |
| [saturation.py](../../../../../extension/siril/nodes/saturation.py) | `extension/siril/nodes/saturation.py` | AstroPhotoSiril_satu 的 `load_node`；调整单张 RGB FITS 图像的饱和度，可保护暗背景并限定色相范围。业务入口 `saturation_command`, `saturation_input`, `adjust_saturation`。 |
| [session.py](../../../../../extension/siril/session.py) | `extension/siril/session.py` | `Step`、命令参数解析与 session 执行维护受限命令和连续处理，避免任意 shell。 |
| [software.py](../../../../../extension/siril/software.py) | `extension/siril/software.py` | `SoftwareService.discover/save/clear/set_enabled/status/current` 管软件发现、验证、保存和可用性。处理每次请求时核对启用状态和已验证的可执行文件。 |
| [现有 CLI 执行](../../../../../extension/siril/software.py#L38) | `extension/siril/cli.py` | 候选 `executable/cli_environment/run_cli` 保持文件验真、环境准备、受控参数、超时取消和进程树清理。计算模块使用这一个执行入口。 |
| [现行节点注册](../../../../../extension/siril/registry.py) | `extension/siril/nodes/__init__.py` | 节点子包导入入口。有副作用的实例装配由明确的 `registry.py` 决定，保持打包过滤和翻译扫描一致。 |
| [spcc.py](../../../../../extension/siril/nodes/spcc.py) | `extension/siril/nodes/spcc.py` | AstroPhotoSiril_spcc 的 `load_node`；利用恒星光谱及传感器响应校准已解析的 RGB 图像。业务入口 `parse_references`, `list_spcc_references`, `spcc_arguments`, `calibrate`。 |
| [split_bregman.py](../../../../../extension/siril/nodes/split_bregman.py) | `extension/siril/nodes/split_bregman.py` | AstroPhotoSiril_sb 的 `load_node`；使用 Split Bregman 反卷积复原单张图像或文件夹，并拒绝包含无效像素的结果。业务入口 `check_sb_input`, `sb_command`, `sb_operations`, `prepare_psf`, `deconvolve_image`, `deconvolve_batch`。 |
| [split_cfa.py](../../../../../extension/siril/nodes/split_cfa.py) | `extension/siril/nodes/split_cfa.py` | AstroPhotoSiril_split_cfa 的 `load_node`；将 Bayer 图像分解为 CFA0 至 CFA3 四张位置子图。图像宽或高为奇数时会丢弃最后一列或行；由于子图不保留 Bayer 偏移，输入偏移必须为零。业务入口 `split_image`, `split_folder`。 |
| [stacking.py](../../../../../extension/siril/nodes/stacking.py) | `extension/siril/nodes/stacking.py` | AstroPhotoSiril_stack 的 `load_node`；将一组图像叠加成一张图像，可输出剔除图。业务入口 `StackOptions`, `stack_folder`。 |
| [star_psf_measurement.py](../../../../../extension/siril/nodes/star_psf_measurement.py) | `extension/siril/nodes/star_psf_measurement.py` | AstroPhotoSiril_star_psf 的 `load_node`；拟合选定星点并输出近似半高全宽、峰值及信噪比。业务入口 `parse_psf`, `validate_region`, `measure`。 |
| [star_separation.py](../../../../../extension/siril/nodes/star_separation.py) | `extension/siril/nodes/star_separation.py` | AstroPhotoSiril_starnet 的 `load_node`；使用已配置的 StarNet 从单张图像或一组图像中分离星点。业务入口 `starnet_command`, `starnet_settings`, `check_input`, `validate_result`, `separate_single`, `separate_batch`。 |
| [stretch_common.py](../../../../../extension/siril/stretch_common.py) | `extension/siril/stretch_common.py` | `stretch_command/check_input/check_finite/stretch_image/stretch_batch` 统一多种拉伸参数和执行约束。 |
| [synthstar.py](../../../../../extension/siril/nodes/synthstar.py) | `extension/siril/nodes/synthstar.py` | AstroPhotoSiril_synthstar 的 `load_node`；检测单张图像中的星点，生成理想化圆形星点蒙版。业务入口 `synthesize`。 |
| [unclip_stars.py](../../../../../extension/siril/nodes/unclip_stars.py) | `extension/siril/nodes/unclip_stars.py` | AstroPhotoSiril_unclipstars 的 `load_node`；重建单张图像中饱和星点的轮廓；Siril 可能缩放整张图像的亮度。业务入口 `validate_detection`, `repair`。 |
| [unsharp.py](../../../../../extension/siril/nodes/unsharp.py) | `extension/siril/nodes/unsharp.py` | AstroPhotoSiril_unsharp 的 `load_node`；使用高斯非锐化掩模增强局部细节。业务入口 `unsharp_command`, `check_input`, `sharpen`。 |
| [wavelet_adjust.py](../../../../../extension/siril/nodes/wavelet_adjust.py) | `extension/siril/nodes/wavelet_adjust.py` | AstroPhotoSiril_wavelet 的 `load_node`；调整单张图像的小波尺度权重并重建结果。业务入口 `wavelet_commands`, `check_temp_path`, `run_wavelet`, `adjust_image`。 |
| [wavelet_extract.py](../../../../../extension/siril/nodes/wavelet_extract.py) | `extension/siril/nodes/wavelet_extract.py` | AstroPhotoSiril_extract 的 `load_node`；从单张 32 位浮点 FITS 图像提取 B 样条小波层。业务入口 `extract_command`, `extract_layers`。 |
| [wcs_edit.py](../../../../../extension/siril/nodes/wcs_edit.py) | `extension/siril/nodes/wcs_edit.py` | AstroPhotoSiril_addwcs 的 `load_node`；从参考 FITS 图像复制 WCS 解，或清除当前解。业务入口 `verify_result`, `edit_wcs`。 |
| [wiener.py](../../../../../extension/siril/nodes/wiener.py) | `extension/siril/nodes/wiener.py` | AstroPhotoSiril_wiener 的 `load_node`；使用 Wiener 反卷积处理单张图像或图像序列。业务入口 `wiener_command`, `psf_load_command`, `batch_runner`, `validate_psf`, `snapshot_psf`, `deconvolve_image`, `deconvolve_batch`。 |
| [xtrans.py](../../../../../extension/siril/nodes/xtrans.py) | `extension/siril/nodes/xtrans.py` | AstroPhotoSiril_fix_xtrans 的 `load_node`；修正富士 X-Trans 暗场或偏置场中由自动对焦像素造成的区域伪影。由节点 `execute()` 驱动。 |

#### 2. 公开节点逐项核对

以 `registry.py` 的 `NODE_DEFINITIONS` 为准，每个节点保留真实入口和能力。节点 ID、端口及分组调整按已确认架构和受影响工作流核对。

- `AstroPhotoSirilAutoStretch` — 根据背景自动计算非线性拉伸，显示暗弱细节。 [autostretch.py](../../../../../extension/siril/nodes/autostretch.py)
- `AstroPhotoSiril_asinh` — 对单张单通道或 RGB 图像应用反双曲正弦拉伸。 [asinh.py](../../../../../extension/siril/nodes/asinh.py)
- `AstroPhotoSiril_autoghs` — 根据图像背景自动确定对称点，使用广义双曲曲线拉伸单张图像。 [auto_ghs.py](../../../../../extension/siril/nodes/auto_ghs.py)
- `AstroPhotoSiril_clahe` — 通过 CLAHE 增强局部对比度。处理中间值会量化，超范围数据可能被截断。 [clahe.py](../../../../../extension/siril/nodes/clahe.py)
- `AstroPhotoSiril_ght` — 对单张图像或文件夹应用广义双曲拉伸或逆变换。 [ght.py](../../../../../extension/siril/nodes/ght.py)
- `AstroPhotoSiril_mtf` — 对单张图像或支持的图像序列应用中间调传递，也可对单张图像近似逆向处理。 [midtones.py](../../../../../extension/siril/nodes/midtones.py)
- `AstroPhotoSiril_linear_match` — 根据已对齐的参考图拟合线性亮度变换。 [linear_matching.py](../../../../../extension/siril/nodes/linear_matching.py)
- `AstroPhotoSiril_linstretch` — 对单张图像或文件夹中的图像应用线性黑点拉伸。 [linear_stretch.py](../../../../../extension/siril/nodes/linear_stretch.py)
- `AstroPhotoSiril_modasinh` — 对单张图像或文件夹应用修改型反双曲正弦拉伸或逆变换。 [modasinh.py](../../../../../extension/siril/nodes/modasinh.py)
- `AstroPhotoSiril_neg` — 反转图像像素值，生成反相 FITS，而非仅切换显示模式。 [invert.py](../../../../../extension/siril/nodes/invert.py)
- `AstroPhotoSiril_denoise` — 使用 NL-Bayes 对图像降噪；处理和预览可能需要较长时间。 [denoise.py](../../../../../extension/siril/nodes/denoise.py)
- `AstroPhotoSiril_epf` — 使用双边或引导滤波减少噪声，同时尽可能保留边缘。 [edge_preserving.py](../../../../../extension/siril/nodes/edge_preserving.py)
- `AstroPhotoSiril_fixbanding` — 修正单张图像或文件夹中图像的水平或垂直条纹。 [banding.py](../../../../../extension/siril/nodes/banding.py)
- `AstroPhotoSiril_fmedian` — 将原图与中值滤波结果混合，减弱孤立噪点。 [median_filter.py](../../../../../extension/siril/nodes/median_filter.py)
- `AstroPhotoSiril_unpurple` — 减弱单张 RGB 图像中高于亮度阈值的紫色像素；真实紫色天体也可能受影响。 [purple_reduction.py](../../../../../extension/siril/nodes/purple_reduction.py)
- `AstroPhotoSiril_gauss` — 使用高斯滤波平滑单张图像。 [gaussian_blur.py](../../../../../extension/siril/nodes/gaussian_blur.py)
- `AstroPhotoSiril_extract` — 从单张 32 位浮点 FITS 图像提取 B 样条小波层。 [wavelet_extract.py](../../../../../extension/siril/nodes/wavelet_extract.py)
- `AstroPhotoSiril_wavelet` — 调整单张图像的小波尺度权重并重建结果。 [wavelet_adjust.py](../../../../../extension/siril/nodes/wavelet_adjust.py)
- `AstroPhotoSiril_rgradient` — 围绕目标中心应用 Larson–Sekanina 滤波以观察径向结构；结果不保留原始光度。 [rgradient.py](../../../../../extension/siril/nodes/rgradient.py)
- `AstroPhotoSiril_unsharp` — 使用高斯非锐化掩模增强局部细节。 [unsharp.py](../../../../../extension/siril/nodes/unsharp.py)
- `AstroPhotoSiril_wiener` — 使用 Wiener 反卷积处理单张图像或图像序列。 [wiener.py](../../../../../extension/siril/nodes/wiener.py)
- `AstroPhotoSiril_sb` — 使用 Split Bregman 反卷积复原单张图像或文件夹，并拒绝包含无效像素的结果。 [split_bregman.py](../../../../../extension/siril/nodes/split_bregman.py)
- `AstroPhotoSiril_makepsf` — 根据参考图像或指定模型生成可复用的反卷积点扩散函数。 [psf_generation.py](../../../../../extension/siril/nodes/psf_generation.py)
- `AstroPhotoSiril_synthstar` — 检测单张图像中的星点，生成理想化圆形星点蒙版。 [synthstar.py](../../../../../extension/siril/nodes/synthstar.py)
- `AstroPhotoSiril_rl` — 使用指定点扩散函数恢复单张或一组图像。 [richardson_lucy.py](../../../../../extension/siril/nodes/richardson_lucy.py)
- `AstroPhotoSiril_starnet` — 使用已配置的 StarNet 从单张图像或一组图像中分离星点。 [star_separation.py](../../../../../extension/siril/nodes/star_separation.py)
- `AstroPhotoSiril_unclipstars` — 重建单张图像中饱和星点的轮廓；Siril 可能缩放整张图像的亮度。 [unclip_stars.py](../../../../../extension/siril/nodes/unclip_stars.py)
- `AstroPhotoSiril_background_statistics` — 测量整幅图像各通道的背景亮度和背景噪声近似值。 [background_statistics.py](../../../../../extension/siril/nodes/background_statistics.py)
- `AstroPhotoSiril_cdg` — 测量符合亮度阈值的区域的等权中心；RGB 使用第一通道，CLI 坐标精度为 0.001 像素。 [center_of_gravity.py](../../../../../extension/siril/nodes/center_of_gravity.py)
- `AstroPhotoSiril_entropy` — 测量整幅图像的直方图熵。RGB 各通道的熵相加，Siril CLI 输出三位小数。 [entropy.py](../../../../../extension/siril/nodes/entropy.py)
- `AstroPhotoSiril_star_psf` — 拟合选定星点并输出近似半高全宽、峰值及信噪比。 [star_psf_measurement.py](../../../../../extension/siril/nodes/star_psf_measurement.py)
- `AstroPhotoSiril_arithmetic` — 对单张 FITS 图像应用 Siril 图像或数值算术运算。 [arithmetic.py](../../../../../extension/siril/nodes/arithmetic.py)
- `AstroPhotoSiril_addwcs` — 从参考 FITS 图像复制 WCS 解，或清除当前解。 [wcs_edit.py](../../../../../extension/siril/nodes/wcs_edit.py)
- `AstroPhotoSiril_platesolve` — 使用本地星表或本地求解器为单张或一组图像解析天球坐标。 [platesolving.py](../../../../../extension/siril/nodes/platesolving.py)
- `AstroPhotoSiril_light_curve` — 对具备观测时间的已对齐 FITS 帧测量目标星与比较星，输出近似差分星等。 [light_curve.py](../../../../../extension/siril/nodes/light_curve.py)
- `AstroPhotoSiril_fft` — 将单张图像变换为傅里叶幅值与相位，或从匹配的两者重建图像。 [fourier.py](../../../../../extension/siril/nodes/fourier.py)
- `AstroPhotoSiril_fill` — 将整张图像或选定矩形区域填充为指定数值。 [region_fill.py](../../../../../extension/siril/nodes/region_fill.py)
- `AstroPhotoSiril_limit` — 将浮点图像的超范围像素限制在 0–1。 [pixel_limits.py](../../../../../extension/siril/nodes/pixel_limits.py)
- `AstroPhotoSiril_nozero` — 替换整数图像中的零值，或浮点图像中的非正值。 [replace_nonpositive.py](../../../../../extension/siril/nodes/replace_nonpositive.py)
- `AstroPhotoSiril_thresh` — 将低于下限或高于上限的像素钳制到对应边界。 [pixel_thresholds.py](../../../../../extension/siril/nodes/pixel_thresholds.py)
- `AstroPhotoSiril_export` — 将一张 FITS 图像导出到 ComfyUI 输出文件夹，不自动拉伸。 [image_export.py](../../../../../extension/siril/nodes/image_export.py)
- `AstroPhotoSiril_background` — 拟合并减去单张或一组图像中的背景梯度。CFA 图像建议优先使用一阶多项式。 [background.py](../../../../../extension/siril/nodes/background.py)
- `AstroPhotoSiril_binxy` — 按方形区域合并像素。边缘不足一个完整区域的像素会被舍去；处理会清除 WCS，整数图像求和值可能被截断。CFA 图像请谨慎处理。 [binning.py](../../../../../extension/siril/nodes/binning.py)
- `AstroPhotoSiril_crop` — 保留单张图像的矩形区域，或用同一区域裁剪一组 FITS 图像。 [cropping.py](../../../../../extension/siril/nodes/cropping.py)
- `AstroPhotoSiril_fix_xtrans` — 修正富士 X-Trans 暗场或偏置场中由自动对焦像素造成的区域伪影。 [xtrans.py](../../../../../extension/siril/nodes/xtrans.py)
- `AstroPhotoSiril_grey_flat` — 均衡 CFA 平场各颜色通道的平均亮度，帮助减少校准时的色偏。校准图像节点也提供此选项。 [flat.py](../../../../../extension/siril/nodes/flat.py)
- `AstroPhotoSiril_register` — 使用星点对齐深空图像；彩色图像使用 Drizzle 时应在去马赛克前处理。 [registration.py](../../../../../extension/siril/nodes/registration.py)
- `AstroPhotoSiril_stack` — 将一组图像叠加成一张图像，可输出剔除图。 [stacking.py](../../../../../extension/siril/nodes/stacking.py)
- `AstroPhotoSirilBadPixelRepair` — 检测并修复单张或批量图像中的坏像素。 [bad_pixels.py](../../../../../extension/siril/nodes/bad_pixels.py)
- `AstroPhotoSirilCalibration` — 使用偏置场、暗场和平场校准单张或批量图像。 [calibration.py](../../../../../extension/siril/nodes/calibration.py)
- `AstroPhotoSiril_flip` — 上下或左右翻转单张图像。 [flip.py](../../../../../extension/siril/nodes/flip.py)
- `AstroPhotoSiril_rotate` — 按指定角度旋转单张图像。 [rotate.py](../../../../../extension/siril/nodes/rotate.py)
- `AstroPhotoSiril_resample` — 缩放单张图像或一组 FITS 帧。缩放会清除 WCS；CFA 图像建议先去马赛克。 [resampling.py](../../../../../extension/siril/nodes/resampling.py)
- `AstroPhotoSiril_extract_Green` — 从未去马赛克的 Bayer CFA 图像提取绿色信号，对绿色滤镜像素求平均。 [extract_green.py](../../../../../extension/siril/nodes/extract_green.py)
- `AstroPhotoSirilExtractHa` — 从未去马赛克的 Bayer CFA 图像提取红色滤镜信号。输入是否适合 Hα 处理取决于拍摄滤镜。 [extract_ha.py](../../../../../extension/siril/nodes/extract_ha.py)
- `AstroPhotoSiril_extract_HaOIII` — 从使用适合滤镜拍摄、尚未去马赛克的 Bayer CFA 图像分别提取 Hα 和 OIII 信号。 [extract_haoiii.py](../../../../../extension/siril/nodes/extract_haoiii.py)
- `AstroPhotoSiril_icc` — 为 RGB FITS 图像指定、转换或移除 ICC 色彩配置。 [icc.py](../../../../../extension/siril/nodes/icc.py)
- `AstroPhotoSiril_merge_cfa` — 将四张对应的 CFA 位置子图重建为一张 Bayer 马赛克图像。 [merge_cfa.py](../../../../../extension/siril/nodes/merge_cfa.py)
- `AstroPhotoSiril_split_cfa` — 将 Bayer 图像分解为 CFA0 至 CFA3 四张位置子图。图像宽或高为奇数时会丢弃最后一列或行；由于子图不保留 Bayer 偏移，输入偏移必须为零。 [split_cfa.py](../../../../../extension/siril/nodes/split_cfa.py)
- `AstroPhotoSiril_pcc` — 利用星表中的恒星校准已完成星空解析的 RGB 图像。 [pcc.py](../../../../../extension/siril/nodes/pcc.py)
- `AstroPhotoSiril_spcc` — 利用恒星光谱及传感器响应校准已解析的 RGB 图像。 [spcc.py](../../../../../extension/siril/nodes/spcc.py)
- `AstroPhotoSiril_rmgreen` — 使用 SCNR 减弱单张 RGB 图像中的绿色偏色。 [green_reduction.py](../../../../../extension/siril/nodes/green_reduction.py)
- `AstroPhotoSiril_rgbcomp` — 合成已对齐的红、绿、蓝单通道图像，可加入亮度图；也可将已有 RGB 图像与亮度图合成。 [rgb_composition.py](../../../../../extension/siril/nodes/rgb_composition.py)
- `AstroPhotoSiril_satu` — 调整单张 RGB FITS 图像的饱和度，可保护暗背景并限定色相范围。 [saturation.py](../../../../../extension/siril/nodes/saturation.py)
- `AstroPhotoSiril_ccm` — 对 RGB 图像应用指定的 3×3 颜色矩阵；不执行自动颜色校准。 [ccm.py](../../../../../extension/siril/nodes/ccm.py)
- `AstroPhotoSiril_split` — 将一张 RGB 彩色图像拆分为所选色彩模型的三个分量。 [color_split.py](../../../../../extension/siril/nodes/color_split.py)

#### 3. 协调接口与验收

1. **@host** 负责统一生命周期装配、访问策略和 V3/HTTP 注册。Siril 自身负责软件启用/停用、检查及运行。双方在开库/应用关闭时完成各自资源的装配和归还。
2. **@workflow** 维护预览和正式结果的业务语义，Siril 负责处理引擎及工作进程。C6 固定 `start/wait/read/cancel` 和正式结果交接，由双方确认作业状态的唯一持有者。预览倍率仅影响预览，队列结果必须全尺寸，已被消费者租用的正式版本要保留。
3. **@frontend** 负责软件设置、节点 Widget、预览、Inspector、倍率和状态呈现；HTTP 请求/响应与取消、提前显示、最终 FITS 回执同批对齐。Siril 负责后端路径及数据契约。
4. **@storage** 提供缓存预算、输入暂存租约、文件路径、工作区容量与节点版本发布；Siril 维护自身程序处理和临时文件的释放责任。资源跨进程与任务取消时验证清理和恢复。
5. **发行与引用** 同步 [Registry 白名单与打包校验](../../../../../scripts/release.py)、导入路径、节点目录、翻译生成、前端 bundle 与测试。确认重排后的源码、worker 脚本和新增子目录实际进入发行包；同步对应权威文档。

#### 4. 批次

1. **进程与设置** 拆分 `software.py` 的设置和受控 CLI，核验发现、版本指纹、参数、停用、超时、取消、子进程回收及 HTTP 契约。
2. **共用命令与资源** 对齐命令参数、单图、批量、session、publication，核验来源复验、部分失败、恢复和版本发布。
3. **预览与正式结果** 一张 FITS 覆盖原图、1/2、1/4、输入 float32、预览前后尺寸、参数与倍率切换、提前显示、取消、全尺寸队列和下游；对照画面、像素、科学头部、冷/热耗时。
4. **节点分组迁移** 按目录分组迁移 66 个节点，每批运行对应测试与注册清单比对，核验单图、文件夹、辅助外部软件、失败恢复。
5. **导出与交付** `image_export.py` 核对输出目录、格式参数、覆盖和事务边界；真实宿主验证设置、导入、搭图、预览、运行、结果入库和导出；完成前端类型、后端/集成、文档、发行包和用户界面验收。

具体公开路径、错误码及批次交接契约在迁移前由对应所有者落实，源码链接仅证明当前实现。

### 7.6 前端与浏览器宿主

前端模块 `@frontend` 负责 `frontend/`、`extension/frontend-entry.ts` 和 `extension/siril/frontend/` 的源码及该目录内的测试调整。业务规则、宿主 Python、Siril Python、MCP、运行配置和发行范围由对应子 Agent负责。生成的 `js/`、正式发布与分支合入归总控。线程之间以公开契约和交接清单衔接。 [总控任务书](#1-分派写入权与端口) · [目标文件结构](repository-structure-plan.md#23-前端) · [验收故事](first-acceptance-story.md)

#### 1. 接口交接和并行顺序

| 交接事项 | 提供方交给前端的内容 | 前端交付与可并行范围 |
| --- | --- | --- |
| 开库与状态 | 存储和系统后端提供状态、打开、重试的请求和结果字段，明确未打开时的访问范围、失败分类和完成状态。现行读取 `GET /storage`、`GET /status` 只作基线。 | 公共传输、侧栏装配、状态组件和测试夹具可先移动。打开请求和就绪门槛在契约确认后接入，并与宿主开库后注入的库变更事件同批验证。 |
| 素材、项目、设备和任务 | 对应后端提供查询、导入计划及逐文件回执、素材引用、设备关系、任务终态和错误码。浏览器字节上传与 MCP 路径导入共用后续业务规则，各自使用对应传输接口。 | 先移动表单、分页、取消与组件。默认采集值、兼容候选和工作区选择随后端用例交接。MCP 直接消费同一 API。前端和 MCP 分别使用契约夹具，可并行完成界面和工具。 |
| 画布与节点 | 宿主和工作流子 Agent交付 WebSocket 会话、命令 ID、目标、修订、未确认回查及执行回执。节点负责人给出类型、端口、序列化 Widget 字段、结果作用域和事件。MCP 使用同一命令语义回读。 | 提取拖放和 DOM 适配可先做。切换节点及桥接消息前双方确认同一契约。浏览器执行前核验实际画布态并保留宿主撤销，运行交给宿主队列。 |
| Siril 与正式结果 | Siril 子 Agent给出软件探测和启用、命令描述、预览状态和取消、显示资源、正式产物和错误。工作流、节点和素材后端共同明确 PATH 与正式产物 ID 的交接、入库回执及提交后通知。 | 软件页面可先按 Bundle 整理。节点预览响应、可用性、端口和收录接线随对应能力切换，保持倍率只作用于预览。现存预览界面收录和计划的正式入库节点分别验收。 |
| 构建与交接 | 总控确定宿主版本、目标数据根、发行路径和验收实例。 | 在自己的隔离工作树核验构建，提交源码、测试、消费者和产物路径清单。由总控生成并正式合入产物、启动测试宿主，用户确认可见行为。 |

线上请求和响应的早期草案可用模拟响应并行推进。每次迁移的最终交接附实际 HTTP 方法、路径、字段和错误样例，以及命令、节点端口和发布路径差异。现有公开路径随获准的契约批次切换。以下业务 HTTP 路径使用 `/astrophoto/v1` 前缀。 [接口参考](../../../../../docs/api/README.md) · [宿主与前端边界](../../../../../docs/architecture/frontend.md)

#### 2. 源码逐文件清单

表内普通目标路径以 `frontend/src/` 为根。`extension/`、`frontend/`、`js/` 开头的是仓库路径。同一行中省略目录的目标位于已列出的功能目录。现有位置通过文件链接读取。组件输入和回执属于前端契约，数据库、规则和持久任务仍由后端提供。

##### 2.1 入口和 API 绑定

| 现有文件 | 目标位置 | 输入、状态、调用及输出 |
| --- | --- | --- |
| [main.ts](../../../../../frontend/src/main.ts) | `main.ts` | 接收宿主 app、Bundle 清单和初始化回调，装载样式、侧栏、绘图、来源节点及画布桥接，派发执行失败通知和图配置回调。保留装配与生命周期绑定。 |
| [bundles/types.ts](../../../../../frontend/src/bundles/types.ts) | `bundles/types.ts` | 约定软件摘要、设置、翻译、节点可用性和检查/改参动作。输出类型接口，具体软件、预览请求与组件由 Bundle 提供。 |
| [host.d.ts](../../../../../frontend/src/host.d.ts) | `host.d.ts` | 声明 Vite 外部模块 `comfy:app`、`comfy:api` 的类型，支持编译期宿主类型检查。路径变化随构建配置更新。 |
| [types.ts](../../../../../frontend/src/types.ts) | `features/drawing/types.ts` | 声明绘图 Widget 保存的图像路径与 Canvas Data URL。迁入绘图并由宿主绘图适配消费同一类型。 |
| [api/client.ts](../../../../../frontend/src/api/client.ts) | `api/client.ts` | 方法、路径、JSON、超时和取消输入映射为宿主前缀请求。输出数据或含 status/code/details/request ID 的 ApiError。保持序列化、网络、HTTP、响应解析错误的区别。 |
| [api/assets.ts](../../../../../frontend/src/features/assets/api.ts) | `features/assets/api.ts`、`features/assets/projects/api.ts` | 素材/分组/子帧列表、详情、游标页、筛选和更新。`parsePageEnvelope` 校验页壳，`allCatalogRows` / `allDocuments` 控制分页与重复回执。项目相关契约归项目，导入预检类型归导入。 |
| [api/directImport.ts](../../../../../frontend/src/features/assets/imports/api.ts) | `features/assets/imports/api.ts` | `previewDirectImport` 发送文件清单，`start/read/cancelDirectImport` 输出同一任务状态。`writeDirectFile` 发送浏览器 File，校验条目、空间和回执，复用公共错误映射。 |
| [api/equipment.ts](../../../../../frontend/src/features/equipment/api.ts) | `features/equipment/api.ts` | 设备类型、筛选、分页、详情、可选项、缺失/归档信息，设备及光路创建、变更、删除。保留空值与未修改字段语义，转交后端核对版本和组合规则。 |
| [api/fits.ts](../../../../../frontend/src/features/assets/fitsApi.ts) | `features/assets/api.ts` 或随确认清理 | `fitsAssets` 调 `/fits/assets` 校验 UUID 和游标进展，输出所有 FITS ID/名称。当前第一方前端检索只见定义，先确认外部消费者，再决定迁移或移除。 |
| [api/nativePicker.ts](../../../../../frontend/src/features/storage/nativePicker.ts) | `features/storage/nativePicker.ts` | 接收 kind、语言和取消信号，调用存储原生文件选择，输出路径结果或错误。Siril、来源控件和存储页面可共同消费。 |
| [api/nodes.ts](../../../../../frontend/src/features/nodes/api.ts) | `features/nodes/api.ts` | 读取宿主 `/object_info`，按本扩展模块筛选节点并校验端口，输出可用节点及结果是否部分有效。目录使用，宿主继续定义节点。 |
| [api/previewSettings.ts](../../../../../frontend/src/features/nodes/preview/settings.ts) | `features/nodes/preview/settings.ts` | 读取 `/previews/settings` 画布尺寸和修订，避免迟到响应倒退并提供 CSS 默认显示宽度。倍率标签供控件读取，节点的倍率选择由属性模块负责。 |
| [api/status.ts](../../../../../frontend/src/api/status.ts) | `features/sidebar/statusApi.ts` | `parseStatus` 验证宿主状态和能力列表，`fetchStatus` 调 `/status`。设置入口显示可用模块，与存储开库状态联动。 |
| [api/storage.ts](../../../../../frontend/src/api/storage.ts) | `features/storage/api.ts`、`features/tasks/api.ts` | 浏览目录、读工作区快照及修改策略留存储 API。`operationPath`、`fetchReceipt`、`fetchOperations` 封装任务读取，可独立给任务和存储进度使用。透传具体失败码。 |

##### 2.2 宿主适配

| 现有文件 | 目标位置 | 输入、状态、调用及输出 |
| --- | --- | --- |
| [comfy.ts](../../../../../frontend/src/host/comfy.ts) | `host/comfy.ts` | 注入宿主的 app 与类型，是 API 传输和 Vue 挂载的底层入口。保持无功能模块依赖。 |
| [canvas.ts](../../../../../frontend/src/host/canvas.ts) | `host/canvas.ts` | 接收节点类型、坐标和可选 Widget 初始化回调，创建原生节点并加入当前可编辑图。调用者负责业务 ID 映射。 |
| [canvasActions.ts](../../../../../frontend/src/host/canvasActions.ts) | `host/canvasActions.ts` | `parse` 解析图命令，`editableWidgets` 查可写 Widget，`describeNode`、`editFingerprint` 提供回查。`applyEdits` 按序校验和应用连线、节点、参数，保持宿主历史、错误和回滚。 |
| [canvasBridge.ts](../../../../../frontend/src/host/canvasBridge.ts) | `host/canvasBridge.ts`、`host/canvasCommands.ts` | 会话状态、WebSocket 接收/重连/卸载和大小限制留桥接。`current/revision/handle` 负责目标、根图/子图、修订检查及分派，输出命令回执及给侧栏的连接状态。 |
| [canvasRun.ts](../../../../../frontend/src/host/canvasRun.ts) | `host/canvasRun.ts` | 接收 command ID 和当前图检查，先回查原任务，再经宿主序列化、队列和 prompt 提交。按本次队列项绑定 ID，显式返回未确认，恢复临时接管的宿主方法。 |
| [domWidgetMounts.ts](../../../../../frontend/src/host/domWidgetMounts.ts) | `host/domWidgetMounts.ts` | 记录 Widget 所属 DOM 与锚点，在加载工作流后重新挂载属于扩展的元素。保持图和节点作用域隔离。 |
| [dragDrop.ts](../../../../../frontend/src/host/dragDrop.ts) | `host/dragDrop.ts` | 处理 DataTransfer、画布坐标、来源 token 与图切换失效，按允许集合调用原生放置并释放监听。目录、素材提供各自拖放 payload。 |
| [drawing.ts](../../../../../frontend/src/host/drawing.ts) | `host/drawing.ts` | 注册绘图 Widget，持有每图节点上传错误与挂载资源。文件上传状态交给绘图功能，宿主入口维护提示队列前的检查和资源清理。 |
| [fitsSource.tsx](../../../../../frontend/src/host/fitsSource.tsx) | `host/fitsSource.tsx`、`features/assets/SourcePicker.tsx` | `SourcePicker` 的素材/分组列表、路径和错误归素材功能。`registerFitsSource` 保留原生 V3 Widget 创建、来源同步、收集端口本地化、序列化、尺寸和卸载。 |
| [libraryChanges.ts](../../../../../frontend/src/host/libraryChanges.ts) | `host/libraryChanges.ts` | 监听宿主 `astrophoto.library_changed` 和重连，合并事件触发素材、来源及项目回读，卸载时解除监听。输入是通知，列表真值来自后端。 |
| [locale.ts](../../../../../frontend/src/host/locale.ts) | `host/locale.ts` | 监听宿主语言和重新聚焦，把标准语言和元素 lang 更新给 Vue，并返回解除监听函数。 |
| [mountWidget.ts](../../../../../frontend/src/host/mountWidget.ts) | `host/mountWidget.ts` | 输入 DOM、组件、初始参数和 Bundle，创建带语言的 Vue 实例，输出停止监听和卸载回调。 |
| [nodeBookmarks.ts](../../../../../frontend/src/host/nodeBookmarks.ts) | `host/nodeBookmarks.ts` | 适配宿主节点书签设置，读取当前值、合并、保存再回读和提示未知结果。节点目录维护交互投影。 |
| [nodeResultScope.ts](../../../../../frontend/src/host/nodeResultScope.ts) | `host/nodeResultScope.ts`、`features/nodes/resultsApi.ts` | 给可执行节点 Widget 注入私有作用域、保持图序列化边界，节点销毁后调用后端退役。区分 host 绑定与结果 API。 |
| [notify.ts](../../../../../frontend/src/host/notify.ts) | `host/notify.ts` | 将语义等级和消息交给宿主 toast，合并重复消息并返回是否已送达，页面可保留后续错误状态。 |
| [runFileNode.ts](../../../../../frontend/src/host/runFileNode.ts) | `host/runFileNode.ts`、`features/assets/api.ts` | `sourcePath` 读取素材来源 Widget 或上游执行输出槽，素材 ID 到路径经素材 API。`runFileNode` 用宿主已存在的执行入口和类型化输入输出。 |
| [sidebar.ts](../../../../../frontend/src/host/sidebar.ts) | `host/sidebar.ts` | 注册侧栏标签，挂载 Sidebar Vue 根、设备导航会话和语言，释放宿主监听和 Vue 实例。 |
| [workflowActions.ts](../../../../../frontend/src/host/workflowActions.ts) | `host/workflowActions.ts` | 处理列表、新建、读取、打开、保存、导入、重命名和删除，调用宿主工作流文件入口。校验路径、文件修订和当前图，协调文件写入后列表同步及未知回执。 |

##### 2.3 素材、项目和上传

| 现有文件 | 目标位置 | 输入、状态、调用及输出 |
| --- | --- | --- |
| [AssetsPanel.vue](../../../../../frontend/src/features/assets/AssetsPanel.vue) | `features/assets/AssetsPanel.vue`、`bindCanvas.ts` 和 `useAssetList.ts` | 列表分页、筛选、分组、详情、导入和项目标签、任务续传与错误状态。`reload` 回读，`bindCanvas` 把素材 ID 填入文件/目录节点 Widget。拆拖放映射和列表控制，面板组合。 |
| [AssetAttributes.vue](../../../../../frontend/src/features/assets/AssetAttributes.vue) | `features/assets/AssetAttributes.vue` | 接收素材属性 v-model、ID、保存状态，读取设备/光路及历史选项，用素材选择器，输出草稿变更。 |
| [AssetEditor.vue](../../../../../frontend/src/features/assets/AssetEditor.vue) | `features/assets/AssetEditor.vue` | 编辑当前素材属性，发送带修订更新，保留冲突后的草稿和重读动作，链接删除流程，发出 changed/close/notice。 |
| [assetFacets.ts](../../../../../frontend/src/features/assets/assetFacets.ts) | `features/assets/assetFacets.ts` | 校验素材筛选回执条目，把类型、设备、滤镜、校准、后缀、位置转换成选项计数和匹配投影供视图。 |
| [AssetFilterPopover.vue](../../../../../frontend/src/features/assets/AssetFilterPopover.vue) | `features/assets/AssetFilterPopover.vue` | 接收筛选组、选择、加载和错误，发出打开、切换、清空和再次请求。筛选数据由列表控制拥有。 |
| [AssetPicker.vue](../../../../../frontend/src/features/assets/AssetPicker.vue) | `features/assets/AssetPicker.vue` | 按参数查询可选素材，维护搜索、加载及失败复试，发出选中的素材记录。项目、校准等通过组件界面组合。 |
| [assets.css](../../../../../frontend/src/features/assets/assets.css) | `features/assets/assets.css` | 现有素材、项目树和导入区域作用域样式。随实际组件搬动对应样式，混用的令牌由公共主题提供。 |
| [attributes.ts](../../../../../frontend/src/features/assets/attributes.ts) | `features/assets/attributes.ts` | 提供素材属性编辑用选项、数值/明细字段和校准显示字段。业务枚举由 API 契约约束，文案和交互映射留前端。 |
| [CaptureFields.vue](../../../../../frontend/src/features/assets/CaptureFields.vue) | `features/assets/CaptureFields.vue` | 接收采集参数草稿，管理 ISO、增益/偏置、binning 自定义选项和展开状态，输出用户输入。有效值、默认值由素材后端确认。 |
| [CatalogCalibration.vue](../../../../../frontend/src/features/assets/CatalogCalibration.vue) | `features/assets/catalog/CatalogCalibration.vue` | 读取子帧组、候选集和绑定预检/已绑定数据，管理候选选择、解除和重试。后端返回匹配和冲突结果。 |
| [CatalogDetails.vue](../../../../../frontend/src/features/assets/CatalogDetails.vue) | `features/assets/catalog/CatalogDetails.vue` | 按素材或组身份并行读取编目、子帧明细与物理位置，组合编辑器、校准、删除及来源事件。读取路径和响应解释提取到客户端。 |
| [CatalogEditor.vue](../../../../../frontend/src/features/assets/CatalogEditor.vue) | `features/assets/catalog/CatalogEditor.vue` | 接收编目记录维护名称、描述和采集/光路草稿，保留历史设备选择和修订冲突。`save` 提交已编辑字段并发出保存后的名称。 |
| [CatalogOpticalBinding.vue](../../../../../frontend/src/features/assets/CatalogOpticalBinding.vue) | `features/assets/catalog/CatalogOpticalBinding.vue` | 展示采集时设备快照和可选光路/滤镜，`save` 按修订调用编目绑定，发出刷新。后端校验实际归属。 |
| [CatalogProjects.vue](../../../../../frontend/src/features/assets/CatalogProjects.vue) | `features/assets/projects/CatalogProjects.vue`、`api.ts`、`useProjectTree.ts` | `parseProjectData/loadProject` 负责边界与按项目加载。树/搜索/选择及内联编辑留状态，项目/文件夹/引用写入经 API。发出素材来源和拖放动作。 |
| [deleteAsset.ts](../../../../../frontend/src/features/assets/deleteAsset.ts) | `features/assets/deleteAsset.ts` 与 `api.ts` | 先读影响和影响修订，用户确认后带修订删除，返回清理待处理，不重复提交已完成请求。交互确认与 API 绑定分别放置。 |
| [DirectImportProgress.vue](../../../../../frontend/src/features/assets/DirectImportProgress.vue) | `features/assets/imports/DirectImportProgress.vue` | `loadJob/synchronize` 启动或回查票据并处理浏览器上传缺件，`recover` 接受用户重选，`cancel/leave` 释放或保留原任务。发出回读和关闭。 |
| [directTransfer.ts](../../../../../frontend/src/features/assets/directTransfer.ts) | `features/assets/imports/directTransfer.ts` | 保存/读取票据，按条目核对 File 大小和时间，以后端分配的存储位置组织并行传输，输出每条结果。后端定义可写位置及重新计划，浏览器维护取消。 |
| [ImportAssets.vue](../../../../../frontend/src/features/assets/ImportAssets.vue) | `features/assets/imports/ImportAssets.vue`、`useImportDraft.ts` | `appendFiles/chooseKind` 管本地文件和草稿，`importSelected/submit` 提交预检确认和保存票据，`resumeDirect/discardDraft` 还原进度或离开。默认值、继承和校准匹配交给后端。 |
| [LibraryError.vue](../../../../../frontend/src/features/assets/LibraryError.vue) | `features/assets/LibraryError.vue` | 接收服务错误和重试，展示素材、位置、冲突背景，按需宿主通知。 |
| [ProjectSubframes.vue](../../../../../frontend/src/features/assets/ProjectSubframes.vue) | `features/assets/projects/ProjectSubframes.vue` | 接收素材组 ID，分页读取组成员与活动文件详情，发出计数。旧请求取消和部分列表错误由状态层处理。 |
| [RetryCalibrationBinding.vue](../../../../../frontend/src/features/assets/RetryCalibrationBinding.vue) | `features/assets/catalog/RetryCalibrationBinding.vue` | 接收组、原 Master ID 及是否新绑定，触发明确绑定/重试端点并发出 changed。记录服务器送回的错误。 |
| [SourceBrowser.vue](../../../../../frontend/src/features/assets/SourceBrowser.vue) | `features/storage/SourceBrowser.vue` | 接收允许文件/目录参数，经存储浏览 API 维护路径层级、候选和加载取消，发出选择和关闭。素材和存储功能通过组件界面共用。 |

##### 2.4 侧栏、存储、任务和绘图

| 现有文件 | 目标位置 | 输入、状态、调用及输出 |
| --- | --- | --- |
| [sidebar/Sidebar.tsx](../../../../../frontend/src/features/sidebar/Sidebar.tsx) | `features/sidebar/Sidebar.tsx` | 组合节点、素材和设置。`select` 协调草稿离开确认、标签切换和焦点。显示宿主画布状态和任务入口，开库状态交存储功能。 |
| [sidebar/SettingsPage.tsx](../../../../../frontend/src/features/sidebar/SettingsPage.tsx) | `features/sidebar/SettingsPage.tsx` | 接收状态、模块和存储快照，按能力组合设备、存储和软件页。把加载和刷新委托给能力，输出当前选中的设置模块。 |
| [sidebar/moduleRegistry.ts](../../../../../frontend/src/features/sidebar/moduleRegistry.ts) | `features/sidebar/moduleRegistry.ts` | 维护设置模块标识和后端能力键之间的关系。入口在状态未确认或后端未提供能力时依照当前契约展示。 |
| [sidebar/SoftwarePage.tsx](../../../../../frontend/src/features/sidebar/SoftwarePage.tsx) | `features/software/SoftwarePage.tsx` | 接收软件 Bundle 清单和规划项，维护已选软件和返回动作，展示 summary/settings。发现、路径检测和版本规则归具体软件。 |
| [sidebar/software.css](../../../../../frontend/src/features/sidebar/software.css) | `features/software/software.css` | 通用软件列表、状态和详情作用域样式，随软件入口迁移。 |
| [storage/StoragePage.vue](../../../../../frontend/src/features/storage/StoragePage.vue) | `features/storage/StoragePage.vue`、`useStorageLocations.ts` | `browseDirectories/pickNativeDirectory/add` 管目录选择和注册，`saveLocation` 编辑位置，`updatePolicy` 写顺序/限额，`confirmRemoval` 明确迁移目标。抽出请求协调，保留输入、取消、草稿和反馈。 |
| [storage/OperationProgress.vue](../../../../../frontend/src/features/storage/OperationProgress.vue) | `features/storage/OperationProgress.vue` | 输入正在进行的存储操作，回查原任务、反馈取消和重试、发出结束/重试剩余。工作区搬迁和恢复语义以后端现行能力为准。 |
| [storage/StorageError.vue](../../../../../frontend/src/features/storage/StorageError.vue) | `features/storage/StorageError.vue` | 接收存储错误码和通知开关，输出本地化详情及宿主提示。服务返回的失败阶段和状态映射到可用提示。 |
| [storage/useStorageAction.ts](../../../../../frontend/src/features/storage/useStorageAction.ts) | `shared/useOperationAction.ts` | 管理可取消操作、忙状态和统一错误码，当前由存储和 Siril 节点收录复用。公共化只保留无存储规则的部分。 |
| [storage/format.ts](../../../../../frontend/src/features/storage/format.ts) | `features/storage/format.ts` | 输入容量字节、空值和未知，输出可读体积和空间标签，字段真值来自存储快照。 |
| [storage/storage.css](../../../../../frontend/src/features/storage/storage.css) | `features/storage/storage.css` | 位置列表、对话框、存储容量及拖放区域样式，跟随存储组件和主题令牌。 |
| [tasks/TaskPanel.vue](../../../../../frontend/src/features/tasks/TaskPanel.vue) | `features/tasks/TaskPanel.vue` | 投影任务列表、缓存面板开合和已关闭项，发出恢复导入，按原任务调用重试或重试剩余项，展示任务和回查错误。 |
| [tasks/taskState.ts](../../../../../frontend/src/features/tasks/taskState.ts) | `features/tasks/taskState.ts` | `observeTask` 跟踪任务，`startTaskTracking` 轮询后端并管理可见性、离线重连和错误。`reportOutcome` 使用终态/绑定结果显示提示，后端提供业务结果。 |
| [tasks/tasks.css](../../../../../frontend/src/features/tasks/tasks.css) | `features/tasks/tasks.css` | 任务计数、列表、进度、错误和折叠样式，保持组件局部。 |
| [drawing/DrawingApp.vue](../../../../../frontend/src/features/drawing/DrawingApp.vue) | `features/drawing/DrawingApp.vue` | 接收绘图值、工具和事件，组合画板及工具条，同步颜色、大小、清除，向宿主 Widget 发出像素状态。 |
| [drawing/DrawingBoard.vue](../../../../../frontend/src/features/drawing/DrawingBoard.vue) | `features/drawing/DrawingBoard.vue` | `setupCanvas/getCoordinates` 建画面与鼠标/触摸坐标，`startDrawing/draw/stopDrawing` 输出笔划，`restoreCanvas/saveState` 处理保存值及还原。保持像素和尺寸。 |
| [drawing/ToolBar.vue](../../../../../frontend/src/features/drawing/ToolBar.vue) | `features/drawing/ToolBar.vue` | 输入笔/擦除、颜色、笔刷大小和状态，输出工具切换、尺寸、颜色及清空事件。绘图不依赖素材 API。 |
| [drawing/VueExampleComponent.vue](../../../../../frontend/src/features/drawing/VueExampleComponent.vue) | `features/drawing/VueExampleComponent.vue`、`upload.ts` | 绑定 Widget 的 Data URL 和路径，`handleStateSave` 更新绘图草稿，`uploadTempImage` 将图像经宿主 `/upload/image` 发为临时文件。失败保留画布并阻止队列。 |

##### 2.5 设备与光路

| 现有文件 | 目标位置 | 输入、状态、调用及输出 |
| --- | --- | --- |
| [pages/EquipmentPage.tsx](../../../../../frontend/src/features/library/pages/EquipmentPage.tsx) | `features/equipment/pages/EquipmentPage.tsx` | `leave/discardAndLeave/back` 恢复浏览、表单草稿、详情和焦点。`editDevice/startTrain/savedDevice` 协调创建设备、光路中快速补设备与回到原表单。 |
| [pages/EquipmentList.tsx](../../../../../frontend/src/features/library/pages/EquipmentList.tsx) | `features/equipment/pages/EquipmentList.tsx` | 设备及光路分别接收搜索筛选和刷新，读取各自分页，渲染状态和归档信息，发出选择/新建。 |
| [pages/EquipmentDetails.tsx](../../../../../frontend/src/features/library/pages/EquipmentDetails.tsx) | `features/equipment/pages/EquipmentDetails.tsx` | 根据 ID 读详情及使用情况，执行归档、恢复、删除和验证修订，发出编辑、更新及返回。缺失使用摘要显示失败。 |
| [pages/EquipmentForm.tsx](../../../../../frontend/src/features/library/pages/EquipmentForm.tsx) | `features/equipment/pages/EquipmentForm.tsx` | 接收设备类型、原记录和草稿，创建/更新事件调用带修订 API，输出保存记录或字段错误。 |
| [pages/OpticalTrainDetails.tsx](../../../../../frontend/src/features/library/pages/OpticalTrainDetails.tsx) | `features/equipment/pages/OpticalTrainDetails.tsx` | 读取光路详情和当前配置，发出设备跳转、编辑、归档和删除。组合关系由设备后端返回。 |
| [pages/OpticalTrainEditor.tsx](../../../../../frontend/src/features/library/pages/OpticalTrainEditor.tsx) | `features/equipment/pages/OpticalTrainEditor.tsx` | 维护名、相机、主镜、附件、滤镜和说明。`save` 提交变更，冲突回读，`withNewDevice` 将刚创建的设备放回编辑中的相应槽。 |
| [components/DetailAccordion.tsx](../../../../../frontend/src/features/library/components/DetailAccordion.tsx) | `shared/DetailAccordion.tsx` | 接收标题、数量和默认折叠，展示内容插槽。供设备、素材和 Siril 共用。 |
| [components/detail-accordion.css](../../../../../frontend/src/features/library/components/detail-accordion.css) | `shared/detail-accordion.css` | 折叠组件共用样式，保持初始与打开状态呈现。 |
| [components/DetailActions.tsx](../../../../../frontend/src/features/library/components/DetailActions.tsx) | `features/equipment/components/DetailActions.tsx` | 接收设备或组合的动作和可用性，调用所供的编辑、归档和删除操作。 |
| [components/equipment.css](../../../../../frontend/src/features/library/components/equipment.css) | `features/equipment/components/equipment.css` | 设备和光路详情、列表与表单样式随功能移动。 |
| [components/equipmentFields.tsx](../../../../../frontend/src/features/library/components/equipmentFields.tsx) | `features/equipment/components/equipmentFields.tsx` | 设备字段和错误码、重试及字段状态映射，输出输入控件和领域错误呈现。 |
| [components/RecordRows.tsx](../../../../../frontend/src/features/library/components/RecordRows.tsx) | `shared/RecordRows.tsx` | 接收记录、取键和渲染回调，输出列表或空态。没有设备业务规则。 |
| [components/ResourceContent.tsx](../../../../../frontend/src/features/library/components/ResourceContent.tsx) | `shared/ResourceContent.tsx` | 统一读取态、错误和就绪内容的投影，支持每个能力提供重试和渲染函数。 |
| [components/useMutation.ts](../../../../../frontend/src/features/library/components/useMutation.ts) | `shared/useMutation.ts` | `confirmAction` 调宿主对话框，`useMutation` 统一可取消提交、错误与结束。把领域更新留给调用方。 |

##### 2.6 节点目录和公共预览与比较

| 现有文件 | 目标位置 | 输入、状态、调用及输出 |
| --- | --- | --- |
| [NodeCatalogView.tsx](../../../../../frontend/src/features/nodes/NodeCatalogView.tsx) | `features/nodes/NodeCatalogView.tsx` | 同时读取原生节点目录和 Bundle 就绪，`refreshAvailability` 处理取消/局部失败，按软件是否可用输出目录。 |
| [NodesPage.tsx](../../../../../frontend/src/features/nodes/NodesPage.tsx) | `features/nodes/NodesPage.tsx` | 按搜索、分类、书签和排序维护可见树及选中详情。`toggleBookmark` 经宿主回读，拖放经 host。`selectNode/closeDetail` 管焦点和详情。 |
| [NodeTree.tsx](../../../../../frontend/src/features/nodes/NodeTree.tsx) | `features/nodes/NodeTree.tsx` | 接收目录行、展开、书签及拖入回调，发出原生节点被选/拖、悬停与键盘操作。 |
| [NodeHoverPreview.tsx](../../../../../frontend/src/features/nodes/NodeHoverPreview.tsx) | `features/nodes/NodeHoverPreview.tsx` | 接收节点元数据与锚点，计算提示位置，并处理关闭和定位更新。显示端口信息。 |
| [preview/Inspector.tsx](../../../../../frontend/src/features/nodes/preview/Inspector.tsx) | `features/nodes/preview/Inspector.tsx` | 比较输入/结果图、参数区、显示状态和操作回调。按现有 side/wipe/single 模式，`pointerDown/moveDivider/layer` 管平移与分割、缩放、尺寸、焦点和资源释放。保持软件无关。 |
| [preview/NodePreview.tsx](../../../../../frontend/src/features/nodes/preview/NodePreview.tsx) | `features/nodes/preview/NodePreview.tsx` | 接收展开、忙、错误、图像、节点倍率和比较/重置回调，发出用户动作。计算、调度和临时图像所有权留软件适配。 |
| [preview/nodeParameters.ts](../../../../../frontend/src/features/nodes/preview/nodeParameters.ts) | `features/nodes/preview/nodeParameters.ts`、`host/nodeParameters.ts` | `previewFields` 从 V3 节点定义读可比较参数，`updateNodeParameters` 绑定原生 Widget 与脏图状态。后者是宿主写入。 |
| [preview/inspector.css](../../../../../frontend/src/features/nodes/preview/inspector.css) | `features/nodes/preview/inspector.css` | 可调整比较面板、平移/缩放、参数和浮层的作用域样式。 |
| [preview/nodePreview.css](../../../../../frontend/src/features/nodes/preview/nodePreview.css) | `features/nodes/preview/nodePreview.css` | 节点预览行、对比入口、倍率、画面和空态作用域样式。 |

##### 2.7 通用界面、主题与语言

| 现有文件 | 目标位置 | 输入、状态、调用及输出 |
| --- | --- | --- |
| [shared/BackButton.tsx](../../../../../frontend/src/shared/BackButton.tsx) | `shared/BackButton.tsx` | 将返回动作与本地化标签传给宿主设计系统按钮。 |
| [shared/ComfyMultiSelect.tsx](../../../../../frontend/src/shared/ComfyMultiSelect.tsx) | `shared/ComfyMultiSelect.tsx` | 适配设计系统多选、选项可用性与已选模型，输出筛选/选择值。 |
| [shared/ComfySingleSelect.tsx](../../../../../frontend/src/shared/ComfySingleSelect.tsx) | `shared/ComfySingleSelect.tsx` | 适配宿主单选或可搜索单选及启用、空态、历史禁用选项，输出选择模型。底层 vendored 组件另列。 |
| [shared/designSystem.ts](../../../../../frontend/src/shared/designSystem.ts) | `shared/designSystem.ts` | 公开工程实际复用的 Button/Input/Switch 模块入口给 Vue 和 Bundle。 |
| [shared/DisclosureChevron.tsx](../../../../../frontend/src/shared/DisclosureChevron.tsx) | `shared/DisclosureChevron.tsx` | 提供统一展开图标，展开状态由消费组件设置。 |
| [shared/Feedback.tsx](../../../../../frontend/src/shared/Feedback.tsx) | `shared/Feedback.tsx` | 把加载、空态、错误与重试动作映射为统一反馈组件。 |
| [shared/SearchField.tsx](../../../../../frontend/src/shared/SearchField.tsx) | `shared/SearchField.tsx` | 接收查询、提示和清除回调，输出输入事件并提供聚焦。保留 IME 和无障碍行为。 |
| [shared/SearchOptions.tsx](../../../../../frontend/src/shared/SearchOptions.tsx) | `shared/SearchOptions.tsx` | 按提供的选项、已选和值处理菜单，输出筛选、排序和关闭动作。 |
| [shared/SidebarTabs.tsx](../../../../../frontend/src/shared/SidebarTabs.tsx) | `shared/SidebarTabs.tsx` | 生成通用侧栏标签组、当前选择与对应面板的关联，并透传标签和拖放事件。 |
| [shared/useResource.ts](../../../../../frontend/src/shared/useResource.ts) | `shared/useResource.ts` | 输入资源加载函数，管理取消、读取态、错误和就绪值，保护新请求不被过期结果覆盖。 |
| [shared/useStoredChoice.ts](../../../../../frontend/src/shared/useStoredChoice.ts) | `shared/useStoredChoice.ts` | 保存当前支持的界面选项至浏览器存储，恢复有效值，浏览器存储不可用时延续当前会话的选择。 |
| [i18n/index.ts](../../../../../frontend/src/i18n/index.ts) | `i18n/index.ts` | 标准化宿主语言，加载中英文公共消息、绘图节点和提供的 Bundle 词典，创建 Vue I18n 实例。 |
| [i18n/nodeDefinitions.ts](../../../../../frontend/src/i18n/nodeDefinitions.ts) | `i18n/nodeDefinitions.ts` | 将原始节点定义和类别翻译为浏览器标签及提示，保留原始节点类型、端口键。 |
| [i18n/locales/en/assets.json](../../../../../frontend/src/i18n/locales/en/assets.json) | `i18n/locales/en/assets.json` | 素材、分类、校准和项目界面英文消息，随其消费者验证键。 |
| [i18n/locales/zh/assets.json](../../../../../frontend/src/i18n/locales/zh/assets.json) | `i18n/locales/zh/assets.json` | 素材、分类、校准和项目界面中文消息，保持英文键和插值对应。 |
| [i18n/locales/en/sidebar.json](../../../../../frontend/src/i18n/locales/en/sidebar.json) | `i18n/locales/en/sidebar.json` | 侧栏、宿主状态、任务、存储、设备、节点和通用软件英文消息。 |
| [i18n/locales/zh/sidebar.json](../../../../../frontend/src/i18n/locales/zh/sidebar.json) | `i18n/locales/zh/sidebar.json` | 侧栏、宿主状态、任务、存储、设备、节点和通用软件中文消息。 |
| [styles/load.ts](../../../../../frontend/src/styles/load.ts) | `styles/load.ts` | 以构建输出的 URL 注册样式链接，避免重复注入并维持代理路径。 |
| [styles/fits-source.css](../../../../../frontend/src/styles/fits-source.css) | `features/assets/source.css` | 文件、目录来源和文件选择 Widget 样式随来源视图迁移。 |
| [styles/theme.css](../../../../../frontend/src/styles/theme.css) | `styles/theme.css` 及对应功能 CSS | 向 AstroPhoto 作用域映射宿主主题、焦点及通用结构。节点树、侧栏等专属规则可各归一个功能。 |
| [styles/utilities.css](../../../../../frontend/src/styles/utilities.css) | `styles/utilities.css` | 输入消费方引用的类和现有样式依赖，供 Vite 生成局部工具样式，保持宿主样式边界。 |

##### 2.8 Siril 前端 Bundle

| 现有文件 | 目标位置 | 输入、状态、调用及输出 |
| --- | --- | --- |
| [index.ts](../../../../../extension/siril/frontend/index.ts) | `extension/siril/frontend/index.ts` | 提供 Bundle ID、设置/摘要、消息、节点注册、可用性和预览检查回调，由构建入口注入公共前端。保持 API 与界面注册由软件目录承担。 |
| [api.ts](../../../../../extension/siril/frontend/api.ts) | `extension/siril/frontend/settingsApi.ts`、`commandsApi.ts`、`previewApi.ts`，收录转至素材 API | `getCommands` 读取命令元数据，`softwareStatus/get/save/clear/set/discover` 装配设置接线，`renderPreview/image/validatePreview` 管候选任务、取消、图像和失效验证。`collectFormalOutput` 改调用素材客户端。 |
| [SirilNodes.tsx](../../../../../extension/siril/frontend/SirilNodes.tsx) | `extension/siril/frontend/nodes/register.ts`、`controls/` 和 `preview/` | 注册、结果路径与参数派生、AutoStretch 调度、比较和入库混合。拆为节点生命周期、控件组、正式结果回执和预览，会同节点端口负责人切换。 |
| [SingleImagePreview.tsx](../../../../../extension/siril/frontend/SingleImagePreview.tsx) | `extension/siril/frontend/preview/SingleImagePreview.tsx` | 输入节点、参数指纹、倍率和可选参考文件。`refresh` 读上游、请求、检查迟到结果，`release` 释放旧图，watch 管节点展开和比较窗口。抽复用请求生命周期。 |
| [CropRegion.tsx](../../../../../extension/siril/frontend/CropRegion.tsx) | `extension/siril/frontend/preview/CropRegion.tsx`、`previewApi.ts` | `pointInImage/valid` 将指针转换为可用区域，`reload` 加载源帧及参考预览，`cropRegionWidget` 管框选、帧切换、序列化和 DOM。请求移交 Siril 客户端。 |
| [SirilSettings.tsx](../../../../../extension/siril/frontend/SirilSettings.tsx) | `extension/siril/frontend/settings/SirilSettings.tsx` | `SirilSummary/toggle` 显示并保存启用状态，`perform/connect` 管检测、路径草稿、保存/清除、错误和取消。当前启用切换不承诺 CLI 常驻进程启停。 |
| [previewFactor.ts](../../../../../extension/siril/frontend/previewFactor.ts) | `extension/siril/frontend/preview/previewFactor.ts` | 由节点属性恢复倍率，默认 1/2，保存节点选择并通知画布重绘。切换只影响当前节点预览。 |
| [optionLabels.ts](../../../../../extension/siril/frontend/optionLabels.ts) | `extension/siril/frontend/optionLabels.ts` | 软件节点 ID、参数和枚举值映射到当前语言标签，回传原始值用于请求和序列化。 |
| [siril.css](../../../../../extension/siril/frontend/siril.css) | `extension/siril/frontend/siril.css` | 软件设置、节点控件和比较区域作用域样式，随对应组件引用。 |
| [cropRegion.css](../../../../../extension/siril/frontend/cropRegion.css) | `extension/siril/frontend/preview/cropRegion.css` | 裁切画面、框选和遮罩样式，随裁切组件。 |
| [locales/en/siril.json](../../../../../extension/siril/frontend/locales/en/siril.json) | `extension/siril/frontend/locales/en/siril.json` | Siril 英文参数、使用说明、预览状态和错误，Bundle 装入消息树。 |
| [locales/zh/siril.json](../../../../../extension/siril/frontend/locales/zh/siril.json) | `extension/siril/frontend/locales/zh/siril.json` | Siril 中文参数、使用说明、预览状态和错误，与英文键及插值保持对应。 |

##### 2.9 随前端构建的第三方资源

| 现有文件 | 目标位置 | 输入、状态、调用及输出 |
| --- | --- | --- |
| [README.md](../../../../../frontend/src/vendor/comfyui/README.md) | `vendor/comfyui/README.md` | 记录 ComfyUI Frontend v1.59.1 来源、提交、许可证和本地禁用选项及响应式名称修订。 |
| [composables/useAttrsClass.ts](../../../../../frontend/src/vendor/comfyui/composables/useAttrsClass.ts) | 原位置 | 从 Vue attrs 读取并规范 class，为上游控件合并样式。 |
| [composables/usePopoverSizing.ts](../../../../../frontend/src/vendor/comfyui/composables/usePopoverSizing.ts) | 原位置 | 计算浮层和触发器尺寸，供可搜索选择框定位。 |
| [select.variants.ts](../../../../../frontend/src/vendor/comfyui/select.variants.ts) | 原位置 | 选择器按钮、行、浮层、空态样式与 Escape 边界。 |
| [select/types.ts](../../../../../frontend/src/vendor/comfyui/select/types.ts) | 原位置 | 共享选择项值、文本和状态类型。 |
| [select/useSelectSearch.ts](../../../../../frontend/src/vendor/comfyui/select/useSelectSearch.ts) | 原位置 | 上游选择候选检索与查询状态。 |
| [single-select/SearchableSingleSelect.vue](../../../../../frontend/src/vendor/comfyui/single-select/SearchableSingleSelect.vue) | 原位置 | 接收可选项和单选值，提供搜索及键盘可达选择，输出选择模型。 |
| [single-select/SingleSelect.vue](../../../../../frontend/src/vendor/comfyui/single-select/SingleSelect.vue) | 原位置 | 上游非搜索选择器及本地禁用、选中名称更新适配。 |
| [single-select/types.ts](../../../../../frontend/src/vendor/comfyui/single-select/types.ts) | 原位置 | 选择器 props 与触发器类型约定。 |
| [tailwind-utils.ts](../../../../../frontend/src/vendor/comfyui/tailwind-utils.ts) | 原位置 | 合并 Tailwind class 列表，提供可复用样式工具。 |

#### 3. 大文件拆分和切换验收

1. **素材面板和导入。** `AssetsPanel.vue` 的 `loadMore/reload/openFilters` 随素材查询移到列表状态，`open/requestClose/openTaskImport` 留在面板路由与草稿，`sourceNode/bindCanvas/startDrag/cancelDrag` 归来源绑定。`ImportAssets.vue` 的 `candidates` 与监听来源组的继承行为由后端提供响应后再删除本地业务判定。`appendFiles/importSelected/submit/resumeDirect` 负责取文件、预检、确认及恢复。用同一 FITS 核对浏览器和 MCP 的登记、后端默认值及任务终态。浏览器中断时只补同一任务缺失的文件。
2. **项目和设备草稿。** `CatalogProjects.vue` 的 `parseProjectData/loadProject` 移到项目客户端和请求状态，`tree/visibleTree` 输出当前筛选树，`saveInline/addAssets/saveMove/drop` 统一经项目 API。项目中素材作为已有引用交给 `bindCanvas`。`EquipmentPage.tsx` 的导航、离开保护、草稿和快速添设备继续在设备功能，保存与回读由设备客户端。验证项目切换不接纳迟到响应、移动只改引用、光路快选后能回原草稿、归档历史项仍能显示。
3. **存储和任务。** `StoragePage.vue` 的 `add/browseDirectories` 管登记，`saveLocation` 保留一次修改只完成部分时的回读和重试上下文，`confirmRemoval/updatePolicy` 管目标与排序。打开已存在的库和首次创建依照后端响应，缺失关键文件时保留已有内容并显示缺件。后端提交 → 宿主事件 → `subscribeLibraryChanges` → `AssetsPanel.reload`、项目/来源回读。`taskState` 显示回查状态，遇到结果未知先读原任务。
4. **当前工作流和消息。** `canvasBridge` 的 `connect` 聚焦会话、过期/体积、写命令占用和消息收发，`current/revision/handle` 持有真实图身份、已打开的根图或子图和最后时刻的修订检查。`canvasActions.applyEdits` 先计划再写入，维持原生撤销和失败状态。`canvasRun` 用原生队列、节点起始回调及原命令编号，按命令编号核对队列回执。联测多窗口、错目标、过期修订、未确认回查和宿主队列并行。
5. **Siril 设置、节点和预览。** `SirilNodes.tsx` 的 `registerSirilNodes` 负责选择注册。`sourceId/values/parameterKey/inspectSirilInput` 读取节点来源和参数，`trackResultPaths/cliState` 关联执行和输出槽。`mountPreview/SirilPreview` 负责自动拉伸，`singleImagePreviews` 选择通用单图预览。`mountRegistrationStatus`、`mountGuideStatus`、`mountFourierControls`、`mountSpccReferences` 按状态或外部请求拆分，`mountStackControls`、`mountPccControls`、`mountICCControls`、`mountCorrectionControls`、`mountExtractionControls`、`mountBackgroundControls`、`mountRGBCompositionControls`、`mountGreenReductionControls`、`mountParameterConditions`、`mountResizeControls` 按对应节点归并，保留现有控件回调和条件。`updateBadPixelOutputLabels` 保持端口键。对重复的预览生命周期提取调度、取消、图像所有者和判旧，保留 `getCommands`、设置、裁切和预览 API 的边界。
6. **显示、入库、导出。** `renderPreview` 以任务 ID 回查，现有早期 PNG 显示以 Blob URL 传给比较和节点视图，失败或取消清理尚未移交的 URL。新任务等候期间的旧图、倍率生命周期和比较窗口保持已确认行为。验证所有预览倍率均不改变正式 FITS 尺寸，入库读取后端正式产物回执而非预览资源。素材库回读和导出文件分别核验。`Inspector` 持有比较的缩放、分割、焦点并经回调提交参数，绘图 `handleStateSave/uploadTempImage` 保留现有像素序列化、上传错误和队列阻断。

#### 4. 构建、测试和最终交接

源码验证先用 `pnpm -C frontend typecheck`、`pnpm -C frontend lint` 与受影响的已有 Vitest 场景。在个人隔离工作树用 `pnpm -C frontend test` 验证构建和测试，因为它会写出 `js/`。前端子 Agent 交付源码、旧路径移除、消费者更新、实测命令和结果。总控在合并后重新构建正式产物并执行实际宿主场景、Registry 发行过滤和相对 URL 检查。真实界面由用户确认。 [发布内容](../../../../../docs/development/publishing.md) · [WEB_DIRECTORY 与宿主初始化](../../../../../__init__.py#L13) · [打包检查](../../../../../tests/packaging/test_contents.py) 交接顺序依 [总控任务书](#1-分派写入权与端口)。前端交付路径为 `frontend/`、`extension/frontend-entry.ts`、`extension/siril/frontend/`，提交交接时列出变化的 API、Widget 字段和宿主事件。总控使用 [首轮验收故事](first-acceptance-story.md) 汇总浏览器与 MCP 两轮的开库、导入、画布、正式处理、收录和导出证据。

| 现有文件 | 职责与交付 |
| --- | --- |
| [extension/frontend-entry.ts](../../../../../extension/frontend-entry.ts) | 公共 Vue 与 Siril Bundle 装配。唯一 Vite 浏览器入口，和 ComfyUI 宿主 app 连接。 |
| [frontend/vite.config.mts](../../../../../frontend/vite.config.mts) | TypeScript/Vue/Siril 源汇总为 `js/main.js`、`js/assets/main.css`，外置宿主脚本并保留代理前缀。 |
| [frontend/package.json](../../../../../frontend/package.json) | 持有前端运行和开发依赖、构建、静态检查、测试与宿主验证命令。前端变更依赖时同步锁文件。 |
| [frontend/pnpm-lock.yaml](../../../../../frontend/pnpm-lock.yaml) | 锁定构建与测试依赖版本，经过已约定的安装命令生成。 |
| [frontend/pnpm-workspace.yaml](../../../../../frontend/pnpm-workspace.yaml) | 明确前端构建依赖的安装及构建权限。 |
| [frontend/tsconfig.json](../../../../../frontend/tsconfig.json) | 声明 Vue/TS 源、Bundle、宿主类型和别名检查范围。 |
| [frontend/eslint.config.mjs](../../../../../frontend/eslint.config.mjs) | 规范 Vue/TS 的静态检查，覆盖公共前端与 Bundle。 |
| [frontend/vitest.config.mts](../../../../../frontend/vitest.config.mts) | 配置 Vue/TS/JSX、宿主模拟 alias 和 Chromium 组件测试。 |
| [frontend/scripts/check-build.mjs](../../../../../frontend/scripts/check-build.mjs) | 对 JS/CSS 路径、产物格式与运行依赖做构建校验。 |
| [frontend/scripts/check-proxy.mjs](../../../../../frontend/scripts/check-proxy.mjs) | 用带代理前缀的扩展加载路径确认产物及宿主依赖可访问。 |

##### 4.1 测试文件

| 现有入口 | 迁移验证 |
| --- | --- |
| [components/AssetsLibrary.test.ts](../../../../../frontend/tests/components/AssetsLibrary.test.ts) | 素材列表、项目树、筛选、上传、校准及修订错误。 |
| [components/BundleBoundary.test.ts](../../../../../frontend/tests/components/BundleBoundary.test.ts) | 公共装配单次注册，可独立加载和接入多个 Bundle。 |
| [components/CanvasReview.test.ts](../../../../../frontend/tests/components/CanvasReview.test.ts) | 命令批次、队列 ID、原生提交以及图修订在异步提交期间变化。 |
| [components/DirectImportRecovery.test.ts](../../../../../frontend/tests/components/DirectImportRecovery.test.ts) | 已有票据回查，区别原任务不存在和其他 404。 |
| [components/DirectTransfer.test.ts](../../../../../frontend/tests/components/DirectTransfer.test.ts) | 逐磁盘并发、文件完整领用与允许范围内改派失败。 |
| [components/DrawingApp.test.ts](../../../../../frontend/tests/components/DrawingApp.test.ts) | 真实 Canvas 绘制的 PNG、工具条和本地化。 |
| [components/ErrorBoundaries.test.ts](../../../../../frontend/tests/components/ErrorBoundaries.test.ts) | 网络错误、未知异常与资源/操作包装的差异。 |
| [components/InspectorLayout.test.ts](../../../../../frontend/tests/components/InspectorLayout.test.ts) | 比较面板尺寸与键盘操作。 |
| [components/Library.test.ts](../../../../../frontend/tests/components/Library.test.ts) | 设备和光路列表、详情、编辑、归档及会话恢复。 |
| [components/LibraryChanges.test.ts](../../../../../frontend/tests/components/LibraryChanges.test.ts) | 合并事件、重连接回读和卸载清理。 |
| [components/Localization.test.ts](../../../../../frontend/tests/components/Localization.test.ts) | 公共和 Bundle 消息的中英文键及注册。 |
| [components/NodeCatalog.test.ts](../../../../../frontend/tests/components/NodeCatalog.test.ts) | 目录编号排序、搜索、部分有效和回读。 |
| [components/NodeCatalogVisibility.test.ts](../../../../../frontend/tests/components/NodeCatalogVisibility.test.ts) | 软件停用/启用与节点搜索、书签可见性。 |
| [components/RunFileNode.test.ts](../../../../../frontend/tests/components/RunFileNode.test.ts) | 单节点提交、上游路径和空连接失败。 |
| [components/ScientificNodes.test.ts](../../../../../frontend/tests/components/ScientificNodes.test.ts) | 软件节点端口、状态、比较或预览 Widget 接线。 |
| [components/SidebarNavigation.test.ts](../../../../../frontend/tests/components/SidebarNavigation.test.ts) | 侧栏切换、恢复状态、画布报告和 IME 搜索。 |
| [components/SirilSettings.test.ts](../../../../../frontend/tests/components/SirilSettings.test.ts) | 启用、检测、路径恢复，失败保留设置及用户草稿。 |
| [components/SourceLabels.test.ts](../../../../../frontend/tests/components/SourceLabels.test.ts) | 集合端口标签随宿主语言和新增输入更新，端口键保持。 |
| [components/SourceSync.test.ts](../../../../../frontend/tests/components/SourceSync.test.ts) | 来源选择器、目录成员和路径/网络错误差异。 |
| [components/StorageSettings.test.ts](../../../../../frontend/tests/components/StorageSettings.test.ts) | 工作区注册、顺序、容量、路径和明确迁移目标。 |
| [components/TaskPanel.test.ts](../../../../../frontend/tests/components/TaskPanel.test.ts) | 任务轮询、恢复、失败和面板状态。 |
| [host/api.test.ts](../../../../../frontend/tests/host/api.test.ts) | 请求序列化、网络错误和异常 JSON 分类。 |
| [host/assets-host.mjs](../../../../../frontend/tests/host/assets-host.mjs) | 真实宿主素材库和界面读写检查。 |
| [host/canvas-bridge.mjs](../../../../../frontend/tests/host/canvas-bridge.mjs) | 真实浏览器会话、原生图和在线命令。 |
| [host/canvas.test.ts](../../../../../frontend/tests/host/canvas.test.ts) | 宿主拖放坐标、图编辑和只读保护。 |
| [host/catalogPagination.test.ts](../../../../../frontend/tests/host/catalogPagination.test.ts) | 游标推进、重复页和分页读回完整性。 |
| [host/directImportContract.test.ts](../../../../../frontend/tests/host/directImportContract.test.ts) | 同一导入 ID、逐文件及绑定错误契约。 |
| [host/directoryContract.test.ts](../../../../../frontend/tests/host/directoryContract.test.ts) | 目录根、文件列表与异常响应。 |
| [host/domWidgetMounts.test.ts](../../../../../frontend/tests/host/domWidgetMounts.test.ts) | 原生 Widget 回调和加载图后的重新挂载。 |
| [host/drawing-upload-failure.mjs](../../../../../frontend/tests/host/drawing-upload-failure.mjs) | 真实宿主临时上传失败、阻止队列和后续恢复。 |
| [host/equipment-host.mjs](../../../../../frontend/tests/host/equipment-host.mjs) | 真实宿主设备和光路编辑与导航。 |
| [host/facetContract.test.ts](../../../../../frontend/tests/host/facetContract.test.ts) | 筛选字段结构、未知值和计数语义。 |
| [host/fixtures.ts](../../../../../frontend/tests/host/fixtures.ts) | 宿主协议测试使用的样例数据。 |
| [host/host-runtime.mjs](../../../../../frontend/tests/host/host-runtime.mjs) | 真实前端启动、工作流和通用验收证据。 |
| [host/review-fixes.mjs](../../../../../frontend/tests/host/review-fixes.mjs) | 宿主环境下复核关键资源与交互回归。 |
| [host/siril-host.mjs](../../../../../frontend/tests/host/siril-host.mjs) | 真实软件检测、节点注册、CLI 处理接线。 |
| [host/siril-presentation.mjs](../../../../../frontend/tests/host/siril-presentation.mjs) | 真实宿主的语言及工作流节点显示模式。 |
| [host/sirilPreviewApi.test.ts](../../../../../frontend/tests/host/sirilPreviewApi.test.ts) | 取消、已有图复用、早期显示和资源清理。 |
| [host/storage-host.mjs](../../../../../frontend/tests/host/storage-host.mjs) | 真实宿主存储位置、空间和状态。 |
| [host/taskReceiptContract.test.ts](../../../../../frontend/tests/host/taskReceiptContract.test.ts) | 任务状态和错误字段验证。 |
| [host/workflowActions.test.ts](../../../../../frontend/tests/host/workflowActions.test.ts) | 使用宿主文件系统的游标、保存、冲突、未知回执与同步。 |
| [host.ts](../../../../../frontend/tests/host.ts) | Vitest 替换宿主 Vue/Comfy API 的测试实现。 |
| [setup.ts](../../../../../frontend/tests/setup.ts) | 设置宿主模拟对象，重置任务跟踪、计时器与 DOM，自动卸载测试组件。 |
| [widgets/cropRegion.test.ts](../../../../../frontend/tests/widgets/cropRegion.test.ts) | 裁切图坐标转换。 |
| [widgets/registration.test.ts](../../../../../frontend/tests/widgets/registration.test.ts) | 构建后宿主管理 Widget 挂载和跨节点替换失败状态。 |
| [widgets/serialization.test.ts](../../../../../frontend/tests/widgets/serialization.test.ts) | 保留绘图像素、宿主上传协议和错误回显。 |

### 7.7 独立 MCP

#### 1. 窗口职责与联调环境

@mcp 独占 `mcp/`，负责独立 Python 包的 CLI、stdio、工具、HTTP 消费端、目标和会话状态、进程日志、产品 Skill、包内测试及构建。路径、接口样例和开发批次在本页维护。工作树、联调宿主、端口和隔离目录按[迁移总控](#1-分派写入权与端口)分配。

1. 开发联调使用当前工作树的 MCP。给 `astrophoto-mcp` 或 `python -m astrophoto_mcp` 传入 `--comfy-url`，值为总控分配的 ComfyUI 回环基础 URL。由 Agent 客户端启动时，将同一值放到子进程的 `COMFYUI_URL` 也可显式绑定。CLI 参数优先。两处都未设置时才进入本机发现。修改配置后重启相应 MCP 子进程，再用 `connection_status` 验证连接。 [CLI](../../../../../mcp/src/astrophoto_mcp/__main__.py#L10) · [模式选择](../../../../../mcp/src/astrophoto_mcp/server.py#L60)
2. MCP 经 stdin/stdout 传输协议，无 MCP 监听端口。它向分配的 ComfyUI HTTP 地址发请求。使用本机直连根地址才启用业务工具。显式非本机或带代理路径的地址沿用诊断模式，诊断请求保留路径前缀。 本机直连判定（原位置 `mcp/src/astrophoto_mcp/api/__init__.py`） · [原生诊断](../../../../../mcp/src/astrophoto_mcp/clients/comfy.py)
3. 为 MCP 子进程配置独立的 `ASTROPHOTO_MCP_STATE_DIR`，供自动模式的任务来源索引使用。变量指向目录，索引为其下的 `tasks.sqlite3`。显式 URL 模式当前跳过自动发现和任务来源中间件，回查同一地址上的原任务。单测用临时目录模拟自动发现、同库换地址和进程重启。宿主测试数据根与 MCP 的索引目录分别由总控安排。 [索引路径](../../../../../mcp/src/astrophoto_mcp/runtime/target.py) · [启用条件](../../../../../mcp/src/astrophoto_mcp/server.py#L60) · [隔离夹具](../../../../../mcp/tests/test_target_discovery.py#L13)
4. 真实联调写入前核对宿主返回的库身份和可用性。请求固定住已确认的目标。日志按指定测试数据根写入独立的 `runtime/logs/mcp/`，该设置与任务来源索引各有用途。 [公共日志设计](logging-design.md)

#### 2. HTTP 提供方交接

以下方法和路径为现行证据或业务范围。提供方在各批次交付注册清单、授权条件、请求、成功及错误样例。MCP 校验消费字段和回执身份，再转换成 Agent 的工具结果。具体目标路径与条目以同批确认的共用 API 契约为准。

| 提供方 | 交给 @mcp 的契约 | @mcp 的接入与验收 |
| --- | --- | --- |
| @host | 共用前缀、身份请求头、错误信封和关联编号。状态接口能分别说明宿主可达、扩展已注册、库未打开或不可用、已打开的库身份。提供开库前后的样例及同地址换库的拒绝回执。 [现行状态](../../../../../astrophoto/system/status.py) · [现行注册器](../../../../../astrophoto/api/routes.py#L23) | `clients/status.py` 和 `runtime/target.py` 先识别宿主，再判断业务是否就绪。库未打开提示用户打开 AstroPhoto 面板，由前端发起开库。使用 `X-AstroPhoto-Agent` 和约定的实例身份头固定业务请求。 |
| @library | 素材、导入任务、设备、光路和项目公开接口。提供名称解析、默认值、设备滤镜绑定、路径、数量、修订、分页、错误、部分成功和删除影响契约。浏览器上传与宿主路径准备汇入相同的业务规则及结果回查。 [导入入口](../../../../../astrophoto/assets/imports/routes.py#L44) · [设备入口](../../../../../astrophoto/equipment/devices/routes.py#L38) · [光路入口](../../../../../astrophoto/equipment/trains/routes.py#L38) | 切换 `clients/catalog.py`、`clients/equipment.py`、`clients/projects.py` 及对应工具。核对 Agent 输入语义、漏填与明确清空、设备快照、同一素材记录和原任务查询。 |
| @workflow | 在线画布会话、目标、图修订、节点类型与节点实例查询、编辑和回执。工作流文件、节点检查与对比、队列提交、状态、取消和产物。协调该窗拥有的宿主画布、队列适配和前端实际图操作。提供拒绝、未确认、回执身份不符和产物失效的样例。 现行画布入口（原位置 `astrophoto/api/canvas.py`） · [原生任务消费](../../../../../mcp/src/astrophoto_mcp/clients/catalog.py) | `clients/canvas.py` 与 `clients/workflow.py` 对接。按原会话、目标、修订与请求编号操作，失去回执时查原命令或任务。工作流运行、状态和结果规则由后台用例提供，MCP 做协议映射。 |

每次交接同时记录调用方、绑定实例、回执字段、失败分类及归谁验证。工具名、Schema、分类或公开行为有变化时，与提供方核对清单、调用示例和 Skill。超出 `mcp/` 的文件交给总控指派。跨模块回归由提供方与 @mcp 在集成批次共同核验。

#### 3. 每个源码文件的职责与迁移

下表源码路径以 `mcp/src/astrophoto_mcp/` 为根。现行文件链接指向重构前源码。新增文件列的是目标职责，类名和内部函数名随本批实现核对。工具层负责 FastMCP Schema、Agent 命名表达和呈现。HTTP 客户端解析公开回执，复杂结构使用 Pydantic。内部已校验数据保留适当类型注解。领域校验和业务结果由后端用例决定。

##### 3.1 包入口和协议

| 当前文件 | 目标文件 | 内部职责及边界 |
| --- | --- | --- |
| [`__init__.py`](../../../../../mcp/src/astrophoto_mcp/__init__.py) | `__init__.py` | 读取已安装发行包的版本。包导入保持轻量，供 CLI 和版本工具使用。 |
| [`__main__.py`](../../../../../mcp/src/astrophoto_mcp/__main__.py#L10) | `__main__.py` | `main()` 解析 `--version`、`--comfy-url`、`--install-skill`，校验显式 URL，启动 `create_server(...).run(transport="stdio", show_banner=False)`。版本查询和安装产品 Skill 可独立运行。stdio 模式的 stdout 专用于协议。 |
| [`config.py`](../../../../../mcp/src/astrophoto_mcp/config.py#L11) | `config.py` | 保留 `resolve_comfy_url()`。区分显式与发现配置，拒绝无效协议、空值、凭证、非法端口、query 和 fragment，保留反向代理前缀。接收原 `api/__init__.py` 的本机直连判定。 |
| [`server.py`](../../../../../mcp/src/astrophoto_mcp/server.py#L54) | `server.py` | `create_server()` 装配 FastMCP、运行时、共享 HTTP 传输及各能力客户端，直接注册各组 tool 和产品 Skills Provider。单处管理客户端与日志生命周期。保留 `on_duplicate="error"` 和显式连接模式的注册限制。删除素材工具代注册项目、画布注册函数向外返回派发闭包的接线。 |
| [`disclosure.py`](../../../../../mcp/src/astrophoto_mcp/disclosure.py#L25) | `disclosure.py` | `category_for()` 定位分类，`CategoryDisclosure` 控制 `tools/list` 的入口集合。`list_tool_categories`、`list_category_tools` 返回当前实际可用分类和工具 Schema。`call_tool` 调用已注册工具，保留原工具的结果、错误及中间件行为。分类展示和权限检查由各自的机制处理。 |
| [`tools/__init__.py`](../../../../../mcp/src/astrophoto_mcp/tools/__init__.py) | `tools/__init__.py` | 标记工具包。实际注册和运行时资源装配归 `server.py`。 |
| [`skills/astrophoto-management/SKILL.md`](../../../../../mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md) | 同路径 | 随 wheel、sdist 和资源入口交付。描述用户任务、工具发现、提交和回查、删除影响与确认、项目和设备用法。同批更新实际可用工具的示例，验证 `skill://astrophoto-management/SKILL.md` 和 CLI 导出。 |

##### 3.2 MCP 工具

| 当前文件 | 目标文件 | 工具与职责 |
| --- | --- | --- |
| [`tools/status.py`](../../../../../mcp/src/astrophoto_mcp/tools/status.py#L17) | 同路径 | `version` 返回 MCP 包版本。`connection_status` 返回显式诊断或自动候选及可用状态，区分未连接、未开库、需选择与就绪。仅自动模式注册 `connection_select`，校验会话内有期限的选择编号并切换到确认的身份。HTTP 诊断交客户端。 |
| [`tools/catalog_models.py`](../../../../../mcp/src/astrophoto_mcp/tools/catalog_models.py) | 同路径 | 保留 Agent 输入的素材类别、引用、采集筛选与参数、设备绑定及项目素材输入。保持漏填与 `null` 的差异。公开 HTTP 请求和回执在各客户端定义。 |
| [`tools/catalog.py`](../../../../../mcp/src/astrophoto_mcp/tools/catalog.py#L94) | 同路径 | 注册素材列表、详情、目录检查、导入、追加、更新、删除、校准工具，按下表映射。把后端默认值、绑定条件及部分成功推导移到 @library，确认码作用域和向 Agent 呈现保留在 MCP。 |
| [`tools/equipment.py`](../../../../../mcp/src/astrophoto_mcp/tools/equipment.py#L131) | 同路径 | 注册设备和光路查询及写入。保留 Agent 名称输入、筛选和输出摘要。当前 `resolve()` 通过列表分页和详情匹配同一名称，后端负责名称规范、确认类型、组合成员和修订。 [现行名称解析](../../../../../mcp/src/astrophoto_mcp/tools/equipment.py#L71) |
| [`tools/projects.py`](../../../../../mcp/src/astrophoto_mcp/tools/projects.py#L120) | 同路径 | 注册项目和逻辑目录工具。保留面向 Agent 的项目名、逻辑路径、素材引用名和反馈。节点/项目回执验证移到客户端，原子增加引用、名称归属和写入由 @library 决定。 |
| [`tools/canvas.py`](../../../../../mcp/src/astrophoto_mcp/tools/canvas.py#L65) | 同路径 | 注册画布和节点发现，保留 `Command` 等 Agent 编辑模型。会话探测、命令派发和回执校验归 `clients/canvas.py`。歧义选择作为工具反馈。编辑保留明确会话、目标、预期修订和命令 ID。 |
| [`tools/node_tuning.py`](../../../../../mcp/src/astrophoto_mcp/tools/node_tuning.py#L13) | 同路径 | `node_inspect` 使用会话、目标和节点 ID 查参数、输入引用及已核验结果。`node_compare` 提交输入引用和查看区域，映射为两侧 PNG 协议内容和结构化信息。实际图、素材路径与预览状态由原所有者负责。 |
| [`tools/workflow.py`](../../../../../mcp/src/astrophoto_mcp/tools/workflow.py#L81) | 同路径 | 注册文件、运行、任务和产物工具。客户端使用公开回执。`validate_run_receipt()` 的 HTTP 形状核验归客户端。`artifacts()`、待确认工作流回查、目标取消短状态和任务结果识别移给 @workflow 与 @host。 |

##### 3.3 工具输入与回执

下列工具保留面向 Agent 的名称。写入、背景任务和实际状态由提供方执行并报告。迁移时按已验证的公开契约保留工具语义。

| 工具 | 主要输入 | Agent 收到的结果 |
| --- | --- | --- |
| `list_tool_categories` | 当前 MCP 上下文 | 可用分类和分类说明 |
| `list_category_tools` | 分类 | 可用工具名、说明、输入 Schema 和注解 |
| `call_tool` | 已注册工具名、参数对象 | 目标工具的结构化结果、内容或错误 |
| `version` | 无 | 本 MCP 包版本 |
| `connection_status` | 当前 MCP 上下文、进程连接配置 | 显式目标诊断，或自动候选和选择状态。状态包含可用的库就绪信息 |
| `connection_select` | 自动模式当前会话的有效选择编号 | 确认目标的地址及后续请求绑定。无有效编号时报告怎样重新选择 |
| `library_list` | 名称查询、素材类型、采集属性、排序与继续句柄 | 素材摘要页和下页句柄 |
| `library_get` | 唯一素材名 | 当前素材、已记录属性和关联 |
| `library_list_subframes` | 子帧集合名及继续句柄 | 集合的登记文件页，保留后端报告的路径可用性 |
| `library_inspect_folder` | 宿主目录路径及继续句柄 | 宿主返回的可见文件页 |
| `library_import` | 素材名称、类型、宿主路径及显式采集参数 | 导入任务号。回执不明时保留原操作 ID 和查阅指引 |
| `library_import_status` | 任务短编号或原操作 UUID | 阶段、处理数、登记结果和后端确认的失败或部分成功 |
| `library_add_subframes` | 集合名、宿主源目录 | 追加任务号，按原任务查询执行结果。集合沿用既有采集参数 |
| `library_update` | 素材名、明确修改的字段 | 确认的修改结果。保留漏填与明确清空的差别 |
| `library_deletion_impact` | 素材名，可选子帧路径或文件名 | 受管副本、相关引用及删除影响。需要确认时返回会话内凭据 |
| `library_remove` | 素材名和适用的用户确认 | 删除结果和受影响的受管文件。外部原文件保留 |
| `library_remove_subframe` | 集合和目标子帧、适用的确认 | 移除指定登记子帧的结果和受管副本状态 |
| `library_find_calibration` | 采集集合、校准类别及继续句柄 | 候选 master、比较差异和未知参数 |
| `library_bind_calibration` | 集合名与 master 名称列表 | 新增绑定的确认结果，保留已有绑定 |
| `library_unbind_calibration` | 集合名及 master 名 | 解绑结果，保留原素材与文件 |
| `equipment_list` | 设备名称或型号、类型、归档、排序和继续句柄 | 设备列表页 |
| `equipment_get` | 唯一设备名及是否包含归档 | 设备详情和组合引用 |
| `equipment_create` | 设备类型、名称、型号及备注 | 已登记设备 |
| `equipment_update` | 当前设备名、待改字段 | 权威设备详情与实际变更摘要 |
| `equipment_set_archived` | 设备名和归档标志 | 归档或恢复后的状态 |
| `equipment_delete` | 确认的设备名称 | 删除回执。当前组合关联与历史快照按后端契约处理 |
| `optical_train_list` | 组合或成员名、归档、排序和继续句柄 | 设备组合列表页 |
| `optical_train_get` | 组合名及是否包含归档 | 组合详情和成员 |
| `optical_train_create` | 唯一名称、备注及各角色下已登记的设备名 | 新组合及后端核对后的成员 |
| `optical_train_update` | 组合名、待改成员及字段 | 修改后详情和实际改动。保留省略及明确清空语义 |
| `optical_train_set_archived` | 组合名和归档标志 | 归档或恢复后的组合 |
| `optical_train_delete` | 目标组合名 | 删除回执和历史快照保护结果 |
| `project_list` | 筛选、排序和继续句柄 | 项目列表页 |
| `project_get` | 项目名、逻辑路径和继续句柄 | 根目录、子目录或指定素材引用 |
| `project_create` | 唯一项目名称及备注 | 已创建项目回执 |
| `project_update` | 当前项目名及具体字段 | 更新后的项目和实际改动摘要 |
| `project_delete` | 项目名 | 项目及其引用的移除回执，保留素材库数据 |
| `project_create_folders` | 项目名与逻辑目录路径组 | 已创建目录和所需父目录 |
| `project_add_assets` | 项目名、目标逻辑目录、素材名和可选别名 | 整批引用的提交结果，保持目录与原素材映射 |
| `project_update_node` | 项目名、逻辑路径、新名称或父路径 | 目录或引用改名、移动后的结果 |
| `project_remove_node` | 项目名与目标逻辑路径 | 目录及其子项或单个引用的删除回执 |
| `project_impact` | 项目名及目录或引用路径 | 受影响的目录和素材引用数量 |
| `canvas_list_sessions` | 当前选定的宿主 | 在线页面、当前图及可操作状态 |
| `canvas_get` | 可选页面会话与目标 | 当前图的修订、节点、参数、端口和连线 |
| `canvas_find_nodes` | 名称或类型查询、可选节点 ID、会话和目标 | 图内匹配的节点实例 |
| `node_search` | 查询、可选会话和节点来源筛选 | 已注册、可用于建图的节点类型 |
| `node_describe` | 节点类型、可选会话 | 节点描述、参数、输入和输出端口 |
| `canvas_apply` | 页面会话、图目标、预期修订、命令 ID、编辑列表 | 该命令的编辑回执。修订冲突与执行结果未确认分别报告 |
| `canvas_command_status` | 原命令 ID | 宿主记录的命令回执 |
| `canvas_list_subgraphs` | 页面会话和目标 | 主图及子图实例 |
| `canvas_open_subgraph` | 会话、目标、子图编号和请求 ID | 切换后的图目标与回执 |
| `node_inspect` | 会话、目标、节点编号 | 节点参数、输入引用与已核验结果 |
| `node_compare` | 会话、目标、节点编号、输入引用及查看区域 | 输入、结果的图片内容及结构化对比信息 |
| `workflow_list` | 会话、目录、查询、分页控制 | 已保存的工作流文件页 |
| `workflow_get` | 工作流路径、可选会话 | 已保存图与文件修订 |
| `workflow_new` | 已选会话与请求 ID | 新建空白工作流页面的回执 |
| `workflow_open` | 已选会话、工作流路径和请求 ID | 打开的工作流或已有页面 |
| `workflow_save` | 会话、图目标、图修订、输出路径和请求 ID | 核对图版本后的保存回执 |
| `workflow_rename` | 已关闭的工作流原路径、目标路径、文件修订和请求 ID | 改名后的路径和修改回执 |
| `workflow_delete` | 已关闭的工作流路径、文件修订和请求 ID | 指定文件的删除回执 |
| `workflow_import` | 工作流 JSON、目标路径和请求 ID | 新文件的创建回执 |
| `workflow_run` | 会话、在线主图目标、预期修订和请求 ID | 任务或确认拒绝。回执不明时查原请求 |
| `workflow_status` | 任务 ID 或原请求 ID 二选一 | 任务状态、错误、产物及仍可查阅的提交回执 |
| `workflow_cancel` | 指定任务 ID | 目标取消请求和实际可确认的队列状态 |
| `artifact_get` | 对应任务输出的产物 ID | 产物可用性和可查阅的引用 |

##### 3.4 HTTP 消费端

| 当前文件或实现片段 | 目标文件 | 输入、输出和去向 |
| --- | --- | --- |
| `api/__init__.py`（原位置 `mcp/src/astrophoto_mcp/api/__init__.py`） | `clients/__init__.py` 及下列文件 | 新包标记保持轻量。HTTP 前缀归 `transport.py`，直连判断归 `config.py`，UUID 校验放在使用它的边界模型中，`safe_fields()` 归 `errors.py`。 |
| [`api/host.py`](../../../../../mcp/src/astrophoto_mcp/clients/catalog.py) | 下列各客户端 | 拆出通用传输、错误、素材、画布和节点回执。原生 job 读写及产物查看从工具链归 @workflow/@host。原 `HostHTTP` 随消费方切换清理。 |
| [`api/equipment.py`](../../../../../mcp/src/astrophoto_mcp/clients/equipment.py) | `clients/equipment.py`、`clients/transport.py`、`clients/errors.py` | 设备和光路的列表、详情、操作回执保留本能力。通用请求头、连接复用和错误信封进入公共客户端组件。保留删除空回执、归档、版本条件和安全字段。 |
| [`tools/catalog_client.py`](../../../../../mcp/src/astrophoto_mcp/clients/catalog.py) | 各能力客户端、工具和后端用例 | HTTP 路由和回执进入 `clients/catalog.py`、`clients/projects.py`，续页与绑定信息进入 `runtime/continuation.py`，展示留在工具。`optics()` 的滤镜、设备组合与默认推断进入 @library。旧跨工具客户端随同批清理。 |
| [`client.py`](../../../../../mcp/src/astrophoto_mcp/clients/transport.py) | `clients/comfy.py` | `diagnose()` 的显式配置进 `config.py`，原生公开诊断使用共用传输。 |
| [`api/comfy.py`](../../../../../mcp/src/astrophoto_mcp/clients/comfy.py) | `clients/comfy.py` | `fetch_status()` 读取 `system_stats` 与既有节点注册探测。保持相对请求路径、结构检查、原生宿主诊断。 |
| [两套 HTTPX 传输](../../../../../mcp/src/astrophoto_mcp/clients/catalog.py) | `clients/transport.py` | 接收固定目标绑定、方法、相对路径、请求参数和 JSON，返回 HTTP 响应。受 MCP 生命周期管理的 HTTPX 客户端提供超时、身份头、追踪头和连接复用。核对禁用环境代理及重定向的业务调用约束，分开 HTTP 拒绝、网络故障和无法解码的回执。 |
| [现行宿主错误解析](../../../../../mcp/src/astrophoto_mcp/clients/catalog.py) | `clients/errors.py` | 从公开错误信封取状态码、错误码、请求编号和允许展示的字段。保留 HTTP 拒绝与传输错误类型。导入回执不明、删除受管文件后目录状态未确认等语义由对应能力客户端和工具处理。 |
| [现行扩展探测](../../../../../mcp/src/astrophoto_mcp/runtime/target.py) | `clients/status.py` | 解析扩展身份、注册、版本、库和能力。允许库未开时无存储实例 ID。由目标运行时决定选择，业务客户端消费已固定的身份。 |
| [素材传输与回执](../../../../../mcp/src/astrophoto_mcp/clients/catalog.py) | `clients/catalog.py` | 调用素材、目录、导入、任务回查、删除与校准的公开接口。核对素材、操作和任务身份，接收权威计数、状态和后台错误。提交结果不明时携带原操作 ID，继续查原宿主。 |
| [设备 API](../../../../../mcp/src/astrophoto_mcp/clients/equipment.py) | `clients/equipment.py` | 消费设备及光路的读写契约。类型、版本、成员及历史快照的回执依实际消费字段校验。 |
| [现行项目调用](../../../../../mcp/src/astrophoto_mcp/tools/projects.py) | `clients/projects.py` | 消费项目、逻辑目录、素材引用和影响接口，核对父目录、项目和素材身份及批量回执。当前依赖 `CatalogClient`，换成专属客户端。 |
| [现行画布调用](../../../../../mcp/src/astrophoto_mcp/tools/canvas.py#L65) | `clients/canvas.py` | 查在线会话、提交命令、回查、读取节点及图像对比。校验会话、目标与命令编号。保留 `completed`、`rejected`、`unconfirmed` 的区别。 |
| [现行工作流调用](../../../../../mcp/src/astrophoto_mcp/tools/workflow.py) | `clients/workflow.py` | 消费工作流文件、队列和结果 API。按请求或任务编号回查，区分任务拒绝、原宿主失联和产物无法读取。原生队列与原生结果的解释由服务端的工作流和宿主模块负责。 |

##### 3.5 MCP 进程状态与日志

| 当前文件或实现片段 | 目标文件 | 内部职责及边界 |
| --- | --- | --- |
| 新增 | `runtime/__init__.py` | 标记运行时包。导入阶段保持轻量。 |
| [`target.py`](../../../../../mcp/src/astrophoto_mcp/runtime/target.py) | `runtime/target.py` | `owns_listener()`、`desktop_ports()` 核对端口锁和真实监听。保留 `LocalTarget` 发现、选择和同身份重查。探测发送由客户端负责。库未打开与连接失败分别报告。 |
| [任务来源](../../../../../mcp/src/astrophoto_mcp/runtime/target.py) | `runtime/task_origins.py` | 迁 `task_database()`、`TaskOrigins`。用短任务号或操作 ID 查询原地址和库身份。同编号跨库歧义时报错，确认原库后可换地址回查。记录已接收但来源索引写失败的情况并保留任务号。 |
| `tools/session_state.py`（原位置 `mcp/src/astrophoto_mcp/tools/session_state.py`） | `runtime/session.py` | 迁 `get_state()`、`set_state()` 和协议作用域检查。按已协商协议使用会话或单客户端 stdio 进程作用域，处理过期、容量和缺少作用域。保存连接选择、确认和续页所需的短状态。 |
| `tools/continuation.py`（原位置 `mcp/src/astrophoto_mcp/tools/continuation.py`） | `runtime/continuation.py` | 迁 `target_binding()` 使用的调用绑定信息及 `load_page()`、`save_page()`。继续句柄绑定原工具、会话、实例和查询条件。归并旧素材客户端的翻页句柄处理，保留服务端游标语义。 |
| [目标中间件](../../../../../mcp/src/astrophoto_mcp/runtime/target.py) | `runtime/middleware.py` | 工具进入时生成关联编号，确定选择模式、库身份与原任务来源。自动模式保存导入来源。代理调用沿用同一协议语义，记录真实工具一次。把提交或来源索引错误交回工具，必要时提示原任务回查。 |
| [现有少量日志](../../../../../mcp/src/astrophoto_mcp/runtime/target.py) | `runtime/runlog.py` | 按公共日志方案实现独立 MCP 写入。目标探测失败和 HTTP 请求前的失败同样可定位。记录工具、状态、耗时及实际已知的关联编号，经配置位置写 JSONL，关停释放资源。stdout 用于协议，日志故障经 stderr 诊断。写入失败保留原业务结果。 [日志方案](logging-design.md) |

#### 4. 测试和打包文件

| 文件 | 迁移中保留或增加的验证 |
| --- | --- |
| [`mcp/tests/conftest.py`](../../../../../mcp/tests/conftest.py) | 统一创建独立 FastMCP 实例和测试客户端，提供可控 HTTP 传输。 |
| [`mcp/tests/fixtures/status_contract.json`](../../../../../mcp/tests/fixtures/status_contract.json) | 与 @host 的公开状态样例对齐，补宿主已连接但库未打开的样例。 |
| [`mcp/tests/test_config.py`](../../../../../mcp/tests/test_config.py) | 核对 CLI、环境变量、无效地址、回环直连与代理前缀。 |
| [`mcp/tests/test_client.py`](../../../../../mcp/tests/test_client.py) | 迁移诊断引用，验证原生诊断、超时、响应格式。随客户端切换检查共享传输。 |
| [`mcp/tests/test_server.py`](../../../../../mcp/tests/test_server.py) | 保留 Schema、重复注册、Skill、协议握手和 stdout 纯协议检查。加入日志故障和连接失败时的协议验证入口。 |
| [`mcp/tests/test_version.py`](../../../../../mcp/tests/test_version.py) | 保留 CLI 与工具版本检查。 |
| [`mcp/tests/test_disclosure.py`](../../../../../mcp/tests/test_disclosure.py) | 保留自动、显式本机和诊断模式的分类与直接调用、代理写入和回查、工作流状态与取消覆盖。按变化更新模拟回执。 |
| [`mcp/tests/test_target_discovery.py`](../../../../../mcp/tests/test_target_discovery.py) | 核对目标锁、原任务来源、同地址替换、显式地址、同库换地址、重启和索引错误。增加开库前后状态与业务就绪检查。 |
| [`mcp/tests/test_short_continuation.py`](../../../../../mcp/tests/test_short_continuation.py) | 更新会话和客户端路径，核对句柄只对原工具、会话、查询和库身份有效。 |
| [`mcp/tests/test_instance_guard.py`](../../../../../mcp/tests/test_instance_guard.py) | 覆盖全部迁移后的业务客户端，对比同一目标身份的传递和被替换时的拒绝。 |
| [`mcp/tests/test_catalog_tools.py`](../../../../../mcp/tests/test_catalog_tools.py) | 核对素材、回执身份、快照、未知值、删除影响与部分成功。将后端规则断言交接给 @library 的对应测试。 |
| [`mcp/tests/test_equipment.py`](../../../../../mcp/tests/test_equipment.py) | 核对设备和光路回执、归档、错误字段、不可用权限和分页。适配新客户端入口。 |
| [`mcp/tests/test_equipment_names.py`](../../../../../mcp/tests/test_equipment_names.py) | 名称解析迁后端后，保留 MCP 工具名称输入到同一业务结果的验证，版本与实例保护沿现有用例。 |
| [`mcp/tests/test_project_update_summary.py`](../../../../../mcp/tests/test_project_update_summary.py) | 保留实际改动摘要、引用身份、空值、批量写入及结果未确认回查。 |
| [`mcp/tests/test_canvas_selection.py`](../../../../../mcp/tests/test_canvas_selection.py) | 对接新画布客户端，验证歧义、无页面、未确认、畸形会话列表与编辑回执。 |
| [`mcp/pyproject.toml`](../../../../../mcp/pyproject.toml#L14) | 保留 `astrophoto-mcp = "astrophoto_mcp.__main__:main"`、Python 独立运行时及 Hatchling 包根。wheel 包含运行代码及产品 Skill，sdist 另外包含源码测试和元数据。 |
| [`mcp/README.md`](../../../../../mcp/README.md) | 更新 CLI、配置、产品 Skill、启动和诊断的实际用法。 |
| [`mcp/LICENSE`](../../../../../mcp/LICENSE) | 随独立构件交付，纳入现有发布一致性检查。 |

以下是总控协调的跨目录入口，@mcp 提供契约样例、构件内容和测试结果。

| 文件 | 联动事项 |
| --- | --- |
| [`scripts/release.py`](../../../../../scripts/release.py#L166) | `check_wheel()` 硬编码旧客户端、目标和工具路径。发布负责人换成目标路径，核对 wheel 和 sdist 的包边界及 Skill。 |
| [`tests/packaging/test_contents.py`](../../../../../tests/packaging/test_contents.py#L82) | 替换 `api/host.py`、`api/equipment.py` 和新客户端位置的旧断言，保留检测宿主代码误装进 MCP 的测试。 |
| [`scripts/check_install.py`](../../../../../scripts/check_install.py#L10) | 在隔离环境安装实际 wheel，核对已安装版本、`python -I -m astrophoto_mcp` 握手、分类入口和调用。Skill 发现、导出沿包内测试或安装验收补充。 |
| [`scripts/api_inventory.py`](../../../../../scripts/api_inventory.py#L96) | 当前扫描扁平 `tools/*.py` 关联源码，读取实际注册 Schema。保持扁平布局时沿用扫描，检查所有工具源码位置。 |
| [`scripts/render_api_reference.py`](../../../../../scripts/render_api_reference.py) | 重新生成受影响的 `docs/api/inventory.json` 与工具参考页，更新示例和来源链接。 |
| [`tests/packaging/test_api_inventory.py`](../../../../../tests/packaging/test_api_inventory.py#L77) | 核对各连接模式的工具名、Schema、注解、示例和生成结果。 |
| [`.github/workflows/ci.yml`](../../../../../.github/workflows/ci.yml#L55) | 复用 MCP 单测、独立构建、发布内容和隔离安装检查。总控处理流水线或产物清单调整。 |
| [`tests/integration/test_library_mcp.py`](../../../../../tests/integration/test_library_mcp.py#L90) | 由 @integration 合入，和 @library 同批验证跨边界素材导入、追加、设备与校准绑定、项目引用、任务回查及目标固定。 |
| [`tests/integration/test_unified_asset_removal.py`](../../../../../tests/integration/test_unified_asset_removal.py) | 随 @library 核对两端删除影响、确认、文件保护和部分结果。 |
| [`tests/integration/test_catalog_pagination.py`](../../../../../tests/integration/test_catalog_pagination.py) | 核对大清单、光标、筛选和修改后的翻页。 |
| [`tests/integration/test_canvas_api.py`](../../../../../tests/integration/test_canvas_api.py#L106) | 随 @workflow 核对浏览器和宿主桥接、修订、请求 ID、重复命令、断线和节点预览状态。 |

#### 5. 批次、交付和放行条件

批次按总控的提供方交付顺序推进。每次切换同时更新本模块的调用方、测试和产品 Skill。已替换路径在依赖切换并验证后移除。

| 批次 | @mcp 任务和依赖 | 交付验证 |
| --- | --- | --- |
| 1. 协议和客户端装配 | 完成共享传输、错误解析、注册和会话拆分。在既有公开接口上切换，先核对 @host 的身份头和状态。 | CLI、显式 URL、自动发现、配置失败、非本机诊断模式、分类与代理、包内 Skill、stdio 正常运行。 |
| 2. 开库与日志 | 对齐 @host 的宿主存在和库状态。接入目标中间件、任务来源目录、日志和关联编号。 | 开库前提示明确，开库后目标身份有效。同地址换库被拒绝。宿主离线亦可按工具调用号查日志，stdout 保持协议。 |
| 3. 素材导入与查询 | 用 @library 的公开素材和导入契约切换 `library_import`、`library_import_status`、素材列表、详情、目录检查与追加。 | 两种入口登记结果一致。成功、部分成功、显式拒绝、提交后回执丢失、进程重启回查均可观察。 |
| 4. 画布和节点 | 用 @workflow 的契约切换画布、节点类型、子图和对比工具。 | 查会话、选目标、查节点、添加和连线，再回读原图。多页、修订冲突、重复命令和断线得到规定回执。 |
| 5. 工作流、队列和产物 | 切换文件操作、运行、回查、单任务取消、结果引用。把原生 job 和产物规则交接到宿主与用例。 | 文件修订正确。同请求回查、回执淘汰后定位任务、仅取消目标任务、可用和失效产物均可确认。 |
| 6. 设备、光路、项目和素材维护 | 切换查询、名称解析、增删改、归档、项目引用、素材更新、校准及删除。 | 调用实际的共用契约，覆盖空值/省略、引用/修订冲突、分页作用域、权限、原实例回查和写入摘要。 |
| 7. 独立发行和集成 | 运行包内测试，交构件、公开契约清单和联调证据给总控。 | 独立 wheel/sdist 通过内容和安装检查，生成清单与实际注册一致。执行[首轮验收故事](first-acceptance-story.md)的 MCP 协助轮及对应能力验证。 |

从分配的工作树根目录运行 `uv run --project mcp pytest mcp/tests`。构建沿用 `uv build mcp --no-sources`，产物路径按总控要求设置。运行隔离安装联调时显式使用批准的测试目标。

提交时附本模块修改清单、明确依赖的接口版本或变更、已验证模式、已有或待解决差异及测试证据。模拟测试区分于真实宿主联调。记录回环目标、测试库身份和请求/任务/命令编号，按[迁移总控](#1-分派写入权与端口)归档。

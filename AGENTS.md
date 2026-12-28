# AstroPhoto Agent Instructions

单用户本地 ComfyUI 天文摄影工作台。问答只查直接证据。

## 沟通与协作

- 讨论、设计、评审默认只读。获准后仅改指定范围，沿用已答决定和暂停项。指定材料直接读，决定文件含表外补充完整核对，原意优先。历史指令和验收示例不授权。
- 用户决定方向、关键交互、数据归属、不可逆后果和重大成本。只问必要取舍、歧义与权限，说明操作和数据去留。等待时继续独立项，超时不等于批准。
- 先报结果、影响和缺口。方案讲用法、接口与取舍。长任务只补变化和下一步。实际冲突或新经验各简述一条建议，不扩项。
- 真实业务写入、安装或升级依赖、操作用户页面、额外脚本（含临时、内联和间接执行）分别须明确授权。区分长期许可与单次例外。

### 主 Chat 与业务交付

- 默认单人。分工须用户明确授权，实施还须指定模型。核对等级、人数、收益与代价，不可用先问。仅主 Chat [派工](.agents/skills/implementation/SKILL.md#契约与分工)，禁止嵌套，文件单写，统一管理环境，核实交付。跨会话发信另行授权。
- 正式独立评审须明确批准。获准只读委派后默认一名独立 Reviewer，按风险至多三名，默认沿用主模型与等级。主 Chat 负责体验、整合、验证与裁决，不占名额，跳过时说明范围。

## 设计与实现原则

- 默认按完整授权目标连续接通正式入口及调用方，主 Chat 集中检查，最后一次同步文档与记录。除非指定分段，交付到[已初验](docs/development.md#交付流程)，按实际证据报告。
- 优先复用正式实现、宿主、标准库和已装 SDK。外部行为核实版本与官方依据。按[产品原则](docs/product.md)判断新增限制与成本。HTTP、MCP、节点共用服务，外部程序经适配器校验，禁止执行 Agent 提供的任意命令。
- [边界校验](docs/contracts.md#同一事实的复用条件)只复用有效事实，能裁决业务的上层管理[事务](docs/backend/database.md#事务划分)。原件只读，正式成果独立保护。禁止媒体摘要或抽样哈希，保留协议签名。提交未知先核账，[文件归属](docs/backend/storage.md#文件所有权)不明停止删除和回滚。
- 源码和测试英文，界面中英文，文档中文，代码与提交不用表情。按[文案归属](docs/development.md#文案归属)维护翻译。

### 历史兼容与设计替换

首版按当前 ORM 准入，不迁移旧开发库。获准替换时清除旧分支、别名、双读写、回退及[专属测试](docs/testing.md#删除功能时的测试处理)，保留有效宿主、协议与恢复适配。正式入口不回退示例。

## 搜索与渐进式存量治理

- 源码优先。把用户意图转成英文业务词根，已有符号直接追引用。先找可复用职责，按[命名优先级](docs/standards/naming.md#命名优先级)选词。获准开发时先修正范围内误导性的函数、参数和变量名，同步直接消费者。不能用[词表](scripts/standards/vocabulary.json)别名掩盖坏名称。按[搜索反馈](docs/development.md#搜索反馈)处理实际偏差。
- 获准开发默认对前后端同等执行[渐进式治理](docs/development.md#渐进式存量治理)。L1 修正当前对象，L2 同步核对直接调用方的函数名、参数名和局部变量名，修正语义偏差并同步引用及既有测试。合并重复工作须有等价证据。L3 未授权只报告。只读、暂停及专项边界优先。
- 按[源码](docs/standards/naming.md)与[数据库](docs/standards/database-naming.md)标准定向检查。Python 命名和 Docstring 零抵扣，违规即失败。前端基线只减。禁止项目符号豁免、批量脚本改名或借整改改规则。词表与检查器须[独立授权维护](.agents/skills/standards-maintenance/SKILL.md)，与业务改动隔离。
- 压缩后核对最新指令、权限、规则与工作树，先取在途结果。按[增量探查](docs/development.md#增量探查)只补变化和证据缺口，不因压缩重扫、重跑、写日志、重启、提交或联系其他会话。

### CodeGraph

有 .codegraph/ 先查[范围](codegraph.json)，搜代码先用 codegraph_explore 或 codegraph explore。文档和已知文本可直接查。动态注册、排除项和外部契约另核实。无索引不自建。

## 开发环境与操作授权

- 命令工具每次显式指定 `"shell": "powershell"`，不换壳、不绕过拦截、不嵌多行脚本。使用[Windows 命令规范](docs/dev-host.md#windows-开发命令规范)。获准临时文件仅放 `.artifact/temp/`，结束清理本次文件。
- 扩展根使用宿主 Python 3.12 `..\..\.venv\Scripts\python.exe`，不另建环境、不切换解释器，不设置 UV_PROJECT_ENVIRONMENT 指向宿主，不运行项目级 uv run/sync 或 uv pip sync。缺包停止对应验证。前端在 src/frontend 用 pnpm。项目不运行或要求 mypy。
- 日常启动直接用[统一入口](docs/dev-host.md#日常开发启动) `.\scripts\start_astrophoto_dev_host.ps1 -Cpu`，成功即返回。只用原 8188、MCP 8765，不另建日常宿主、不重定向日志或抢端口。Probe、破坏性验证只在独立实例。升级宿主须明确要求。
- [宿主与路径](docs/dev-host.md#宿主验证)归属或锁释放不明停止破坏性操作。删除回滚以此前身份为准，禁止越过链接、删除原件、其他实例数据或未提交源码。
- 可清理本任务核实过的 .artifact 产物。结构替换确需重建时停对应宿主、确认解锁后清旧根，保留当前 .astrophoto/ 和同级锁，不备份或迁移。开库失败不自动删库，禁止自动清空日常库。
- 仅后端、注册或启动配置确需重载时已授权批末重启一次并核实加载，开发临时状态可丢失，测试可中断。仅要求重启不附加验证。纯前端、文档或测试不重启。

### 用户可见前端改动

同类交互先核对[公共组件与复用边界](docs/frontend/components.md#组件选择速查)，横查正式入口和直接调用方。保留原生实现需说明共用组件无法保证的行为。
前端运行源码变更按[监听规则](src/frontend/AGENTS.md#测试与收尾)保持单个 pnpm watch，用户刷新。
界面操作需明确授权，优先内置浏览器，未指定不启动或接管外部浏览器，不用全局桌面替代。暂停后等明确恢复。预览先给地址与路线，区分截图、自动化和实机。

## 命令与验证

- 日常整批做定向静态核对，纯文档只核内容、链接和差异。按[验证范围](docs/testing.md#选择验证范围)判断是否需要行为测试。已有证据足够就不跑，必要时每功能至多选一个现成轻量用例，不默认新建测试。遵守[行为测试预算与停止](docs/testing.md#行为测试预算与停止)，不逐层测试或自动重跑。
- 集成、E2E、实库、浏览器、外部实机、打包测试、模块或全量回归、性能和压力等须明确专项授权。不做节点间连接性、兼容性或组合测试。
- 未获准的专项只报缺口，不主动申请扩测。节点测试归所属软件，公共测试不依赖具体软件。依赖变化核对官方来源、维护、版本及发布说明，按授权同步声明与锁。产品版本仅由 pyproject.toml 维护。

## Git 与协作

- 修改前核对暂存、未暂存和未跟踪项，保护他人工作。共享配置、切分支和重启先核实影响。
- 已改或未跟踪文件优先原位增量修改，禁止先删再建。整体替换须可恢复并复核未涉及部分。只撤本轮可归属改动，存疑先停。
- 默认当前分支，切换须授权。创建本地或远端分支需独立授权，按业务命名，禁用 `codex/` 前缀。
- 只按明确要求提交、推送。核对状态、显式指定路径，提交标题和正文英文，标题用祈使句。前端提交同步 js/。单人可直接推 main，PR 可选。版本标签会触发发布，需明确发布授权。
- 禁止 git reset --hard、checkout .、clean -fd、stash、add -A、add .、commit --no-verify 和强推。rebase 仅解决自己的冲突，其他冲突中止并询问。

## 工作流选择

小改直接处理。按目标选用，不串行加载全部流程。

- 设计用 [feature-design](.agents/skills/feature-design/SKILL.md)（默认 Light），维护需求用 [feature-lifespan](.agents/skills/feature-lifespan/SKILL.md)，复杂实施用 [implementation](.agents/skills/implementation/SKILL.md)。
- 调用关系或 AST 指标用 [code-structure-analysis](.agents/skills/code-structure-analysis/SKILL.md)。仅明确指定专项时使用 [semantic-rename](.agents/skills/semantic-rename/SKILL.md)、[test-design](.agents/skills/test-design/SKILL.md)、[performance-analysis](.agents/skills/performance-analysis/SKILL.md) 或 [code_review](.agents/skills/code_review/SKILL.md)。
- 仅用户本人明确调用 [$project-retrospective](.agents/skills/project-retrospective/SKILL.md) 时复盘，不自动触发、提醒、查历史或派工。

## 项目知识与需求入口

进入对应工程先读[后端](src/astrophoto/AGENTS.md)或[前端](src/frontend/AGENTS.md)规则。按需直达[节点](docs/modules/software.md#节点结构)、[MCP](docs/backend/mcp.md#mcp-tool-设计规范)、[知识索引](docs/README.md)、[需求总览](.agents/notes/README.md)和[排期](.agents/notes/roadmap.md)。notes 仅 Markdown，不主动查历史或归档。按[文档规范](docs/feature-design.md#markdown-行数)合并同主题，运行时 MCP Skill 单独按产品契约核实。

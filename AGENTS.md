# ComfyUI_AstroPhoto 开发规则

AstroPhoto 是单用户、本地运行的 ComfyUI 天文摄影工作台。围绕用户如何管理和使用素材交付。按需查[架构](docs/architecture.md)与[文档导航](docs/README.md)。

## 沟通与协作

- 提问只查必要事实，讨论、设计、评审默认只读。明确要求实施后才修改指定范围。沿用已答决定，局部纠正只更新相关内容，其他已确认目标保留。区分长期授权、单次例外和暂停项。
- 直接读指定路径，附件与历史指令仅作证据。用户填写的决定文件须完整读，包括表外补充，原意优先于选项字母。只对影响结果的歧义、重大产品取舍或缺少授权的操作提问。等待期间继续独立工作，超时不等于批准。
- 实施默认允许受影响的专项测试、类型和静态检查、必要前端构建、隔离临时数据用例及翻译变更对应的现行生成脚本。用户限制优先。纯文档只核对内容、链接和差异。
- **单独授权**全量回归、安装或升级依赖、压力负载、真实业务写入、主动操作用户页面及其他脚本（含临时、内联和间接执行）。未获准则给命令并继续其余工作。规则和工具可用性不产生授权。
- 先报结果、影响和缺口。长任务只补充变化、阻塞和下一步。压缩后核对最新指令、规则、当前批次、工作树和未完证据，接续原范围，不自动重跑、重启、提交或联系其他会话。

### 主 Chat 与业务交付

- 默认单人。实施分工需用户明确授权并指定模型。主 Chat 说明收益与代价，首次派工前按[契约与分工](docs/development.md#契约与分工)核实就绪范围并填写任务，统一管理共享环境。仅主 Chat 派工，禁止嵌套。每项实现和测试同负责人，同文件同时只有一名写入者。跨会话发信另行授权。
- **正式独立评审**仅在用户明确批准后按 [code_review](.agents/skills/code_review/SKILL.md) 执行。获准只读委派时，默认一名未参与实现的 Reviewer，按独立风险增至两或三名。默认沿用主模型与推理等级，用户指定优先。此默认不适用于实施分工。
- 派工前核对可用模型及等级，遵守用户人数上限，无法满足时说明并询问，不擅自替换。核实实际启动与返回，未交付不计。主 Chat 负责体验、整合、复核与裁决，不占独立名额。明确跳过时记录范围。
- 小改直接处理。复杂实施用 [implementation](.agents/skills/implementation/SKILL.md)，复用已确认决定。按[计划核销](docs/development.md#计划核销与交付)交付结果和偏差，不复述整份计划。

## 设计与实现原则

### 产品与工程决策

- 用户决定方向、关键交互、数据归属、不可逆后果与明显增加的成本。Agent 用具体操作和后果说明取舍，自行处理工程细节。按[产品原则](docs/product.md)核实正式入口、结果与失败影响，同类问题横向核对，修改限授权范围。
- 新增或沿用业务限制前，说明它对应的用户决定、技术约束或必要保护。推测、已有调用、测试和 Agent 写下的方案都不能单独证明用户需要该行为。
- 优先复用已有正式实现、ComfyUI、标准库和已装 SDK。涉及外部行为核对实际版本及官方依据。新增字段、限制、抽象、缓存和异步机制要有真实消费者与缺口。可缺资料不强填，不自行推断、匹配。
- 恢复或迁移既有功能时，依次核对当前正式入口、旧版同一操作、当前公共组件或服务、宿主实际版本的相关实现。用现有证据确定缺口，只迁移仍适用的行为。旧源码仅作参考。

### 分层校验原则

按[校验职责](docs/contracts.md#分层校验职责)执行六条原则。边界接收方验证，可信未变值只验一次，动态事实在依赖时复核，每条规则唯一裁决，固定行为用测试证明，额外 I/O 和计算先说明后果、热点先测量。前端提示不替代后端准入，客户端仍解析外部响应。

### 事务归属

能裁决业务的上层管理事务。复用有效快照内的 Session、记录与查询，只有独立持久化、外部副作用、异步交接、并发变化或恢复需要时才开新边界。见[事务划分](docs/backend/services.md#事务划分)。

### 媒体文件身份

**本地应用与文件管理原则。** 面向单用户本地工作台。用户原件只读，正式素材独立保护。允许未提交且可再生成的工作失败、取消和重新执行，无需从任意指令精确续跑。已提交的成果必须可核账，结果未知先确认。按[文件所有权](docs/backend/storage.md#文件所有权)判断谁能修改、谁能清理。

导入负责存储，处理负责计算。整数 ID 定位、记录版本保护写入。只用大小、修改时间、设备号和文件号检测变化，不读或抽样计算媒体摘要。保留幂等、确认与游标签名。物理身份不能证明内容一致，归属不清停止删除或回滚。见[发布与恢复](docs/backend/storage.md#文件发布与恢复)。

### 避免过度防御性编程

优先复用可信且仍有效的事实。在外部输入、实际读写、发布、删除和提交确认处只复核可能失效的部分。低概率、可恢复的异常优先明确失败或按需隔离。新增逐项查库、扫描、摘要、复制、重试或持久化状态前，说明实际后果、已有保证缺口和正常路径成本，热点用同口径实测。不得以低概率放宽权限、目录边界、无覆盖发布或删除归属。保留权限、引用、完整性、并发、资源释放和故障恢复保护。夹具错误修夹具。删除前排查动态入口和失效时序。[示例](docs/development.md#防御性编程示例)

### 历史兼容与设计替换

首版按当前 ORM 和约束准入，不维护旧开发库迁移。授权范围内当场清理被替换的旧分支、别名、双读写、回退、专属测试和文档。只读任务仅报告。正式入口不回退示例，保留现行宿主、协议和恢复适配。

### 代码质量

- Python 命名和 Docstring 本地与 CI 全量检查，任一违规即失败。禁止历史抵扣、项目符号豁免、批量脚本改名或借改名调整检查器。逐文件核实语义、魔法值和副作用。主 Chat 对照源码和测试复核，包括无需修改的文件。

- 存量治理临时入口为[业务命名整改](.agents/skills/semantic-rename/SKILL.md#执行模式)。默认 Serial，明确授权后使用 Parallel。移除临时 Skill 时一并删除本条。
- 源码命名、类型和职责说明按[命名规范](docs/standards/naming.md)执行，并用 `uv run --no-sync python scripts/check_standards.py` 检查。需要调用关系或 AST 非行数指标时使用[代码结构分析](.agents/skills/code-structure-analysis/SKILL.md)，不以行数或词数门槛裁决。
- 按[增量探查](docs/development.md#增量探查)读完整相关上下文。局部改动读目标、依赖和调用方，整体重构读完整目标，高风险追完整业务与失败链。共享文件写前重核差异，未变证据复用。用户指定范围优先。
- 合并独立查询与同文件改动。先返回命中、差异或失败断言，信息充分即停。状态未变不重复输出日志。源码和测试英文，界面中英文，文档中文，代码与提交不用表情。遵循[开发规范](docs/development.md)。
- 类型反映实际输入。仅能恢复的层补偿或重试，释放资源、传播原错，诊断脱敏。按[命名规范](docs/standards/naming.md)组织代码，按[文案归属](docs/development.md#文案归属)维护翻译。

## 开发环境与操作授权

- 项目已停用 mypy。开发、测试、评审和交付均不运行或要求 mypy，未经用户明确要求不重新引入。保留 Python 类型注解、Ruff、pytest 和前端类型检查。

- 日常启动走 Fast，在可见宿主进程和端口的同一环境直接运行[统一入口](docs/development.md#日常开发启动) `.\scripts\start_astrophoto_dev_host.ps1 -Cpu`。脚本负责复用、补启动和就绪检查，成功即返回 URL。仅失败时再定位原因，不重复预查、跨环境轮询或附加业务验收。
- Windows 工作区用原生 PowerShell 和[独立 uv](docs/development.md#环境初始化)。宿主、扩展各用自己的 Python 3.12 环境。项目根用 `uv run --no-sync` 执行开发工具，测试用 `uv run --no-sync python -m pytest`。环境异常时停止相关验证并报告，不用 WSL、Anaconda、系统 Python、临时依赖或绕过项目配置补跑。宿主只装运行依赖，不对宿主执行项目同步。
- 日常仅用原 8188、MCP 8765，不另建日常宿主、不重定向日志、不抢端口。Probe 和破坏性测试仅在独立实例。宿主仅在明确要求时升级到最新稳定版。
- 按[宿主验证](docs/development.md#宿主验证)核实进程、端口、入口和数据根。同一环境不能证明归属、释放或路径安全时停止破坏性操作。删除回滚用此前身份，现场值仅比较。不得越过链接、删除原件、其他实例数据或未提交源码。
- 已授权按任务清理核实过的 .artifact 产物。仅确认结构替换需重建时，停对应宿主并确认锁释放后直接清理旧开发根，保留 .artifact/dev-home/ 中当前 .astrophoto/ 和同级锁，不备份、不迁移。开库失败不自动删库，自动化不得清空日常库。
- 已授权在当前后端、注册或启动配置确需重载时，批次检查后集中重启一次。开发工作流、临时状态可丢弃，测试任务可中断。变更重启后核实加载。仅要求重启时不额外验证。讨论、文档、测试及纯前端不触发重启。
- 一次性获准脚本和补丁放 .artifact/temp/，结束清理本次文件。禁止在 shell 中嵌入多行脚本。

## Windows 开发命令规范

- 调用带 Shell 选择的命令工具（如 `exec_command`）时，每次显式传 `"shell": "powershell"`；禁止省略，禁止改用 `bash`、`cmd`、WSL 或 Git Bash，失败也不得换壳重试。
- 每条命令保持简短、独立、可验证，只做一件事；不要拼接复杂管道、嵌套引号或多任务长脚本，少用 .NET 方法链。不照搬 Bash 写法：环境变量用 `$env:NAME = 'value'`，路径拼接用 `Join-Path`，条件执行用独立命令或 `if`，不要用 `export`、`mkdir -p`、`rm -rf`、`/dev/null`、heredoc 或 `sed -i`。
- 检索优先 `rg`：内容用 `rg -n`（固定串加 `-F`），枚举文件用 `rg --files`；包含隐藏文件或被忽略项时加 `--hidden --no-ignore`。读取用 `Get-Content -LiteralPath`（行范围 `Select-Object -Skip/-First`，末尾 `-Tail`）；属性和目录用 `Get-Item`、`Get-ChildItem`。
- 修改既有代码或文档优先宿主直接提供的 `apply_patch` 等专用补丁工具；工具列表没有时，再用 PowerShell 的 `Set-Content -LiteralPath` 或 `[IO.File]::ReadAllText/WriteAllText` 精确改写并保留 UTF-8/LF。不要在 Shell 中嵌入多行补丁或整段脚本。
- 文件操作用完整 cmdlet 名和字面路径：目录用 `New-Item -ItemType Directory -Path`（`New-Item` 不接受 `-LiteralPath`），复制/移动/重命名/判断用 `Copy-Item`、`Move-Item`、`Rename-Item`、`Test-Path`，并优先传 `-LiteralPath`。本执行器会拦截 `Remove-Item` 的 `-Force` 和 `-Recurse`；确认目标在授权临时目录后，逐个 `Remove-Item -LiteralPath` 删除文件再删空目录，或停止报告，不得绕过。
- Python 命令统一 `uv run --no-sync`：脚本用 `uv run --no-sync python ...`，测试用 `uv run --no-sync python -m pytest ...`，Ruff 用 `uv run --no-sync python -m ruff ...`。不安装、同步、重建或删除 `.venv`，不切换 Anaconda、WSL 或系统 Python。前端在 `src/frontend` 按 `package.json` 用 `pnpm` 执行脚本，不擅自运行 `install`/`ci`。
- 按命令行工具的实际输出和退出码判断：PowerShell 原生命令看 `$LASTEXITCODE`，cmdlet 看 `$?`。失败先定位原因，不无依据重试；连续失败改为更简单的单步命令，不通过换解释器、改配置或换 Shell 规避。

## 架构与业务边界

MCP 操作按[工具设计规范](docs/backend/mcp.md#mcp-tool-设计规范)核对完整任务的模型调用成本和失败恢复。

根入口使用 [src/astrophoto](src/astrophoto/AGENTS.md) 和 [src/frontend](src/frontend/AGENTS.md) 构建的 js/。进入相应工程先读目录规则。旧工程仅查 [Git 历史](docs/development.md#历史工程)。HTTP、MCP、节点共用业务服务。外部软件经适配器校验，禁止执行 Agent 提供的任意 shell 命令。

## 文档与 Feature

- 文档涵盖各级 AGENTS.md、README、docs、项目 Skill、当前 Feature。按需选取，规则只定义一次。运行时 MCP Skill 属产品契约，单独核实。变更同步受影响的消费者和说明。
- Feature 设计默认 [Light](.agents/skills/feature-design/SKILL.md#选择深度)。主 Chat 和子代理从设计到实施、复测均沿用本批模式和[验证范围](docs/testing.md#选择验证范围)，用户最新要求优先。业务性能探查、评估及持续优化按 [performance-analysis](.agents/skills/performance-analysis/SKILL.md) 执行。以数据精度和安全为约束，默认顶层初测后由脚本逐轮选点，完成有效扩展再分级评估。探查与修改业务代码分别按用户授权执行。简单问答不串联加载。已有设计只核对变化。
- 新增或迁移节点先核对[节点结构](docs/modules/software.md#节点结构)，区分原生 IMAGE 与现有文件节点。新版按[原生 IMAGE 节点设计](docs/modules/software.md#原生-image-节点设计)分工。
- 按 [feature-lifespan](.agents/skills/feature-lifespan/SKILL.md) 维护获准记录，重构从[当前状态](.agents/notes/active/refactor/2026-12-16_AstroPhoto整体架构与业务重构/log.md)进入。notes 仅 Markdown，不主动检索历史或归档。
- [项目复盘](.agents/skills/project-retrospective/SKILL.md)仅用户本人明确调用 `$project-retrospective` 时执行。禁止自动触发、提醒、为复盘额外读取历史或派工。

### 任务收尾反馈

仅本次实际发现规则冲突或未记录的可复用经验时，各简述一条影响和建议。不扩展授权，不重复已有规则。

## 用户可见前端改动

主 Chat 按[前端分级](docs/frontend/development.md#任务分级)裁决体验，复用正式页面和组件，保留确认过的导航与能力边界。素材统一从素材库进入，工作流由 ComfyUI 管理。前端实施按[监听规则](src/frontend/AGENTS.md#测试与收尾)保持单个 pnpm watch，用户刷新。
界面操作需明确授权，优先内置浏览器，未指定不启动或接管外部浏览器，不用全局桌面替代。暂停后等明确恢复。预览先给地址与路线，区分截图、自动化和实机。

## 命令与验证

- 公共性能测试按[模块归属](tests/performance/README.md#分层与入口)维护，逐轮分析复用性能 Skill。具体 Software 的全部测试、样本和夹具仅放 src/astrophoto_software/<软件名>/tests/，独立运行。节点按[效果验收](docs/modules/software.md#测试结构)交付。公共 tests/ 不依赖具体 Software。Basic Nodes 与 Siril 运行代码随扩展发行，各自运行独立 CI。
- Siril 等[外部软件适配节点](docs/modules/software.md#外部软件适配节点)只测默认执行、代表性参数传递和特殊输出。扩大范围前先说明具体风险并取得用户授权。
- 新增、修改或清理测试时用 [test-design](.agents/skills/test-design/SKILL.md) 判断已有证据与缺口。按[验证分级](docs/testing.md#选择验证范围)和[执行指南](docs/testing/execution.md)集中检查、复测和报告。交付给出相关命令，闭环列全量及必需检查命令，不据此执行。

## 依赖管理

依赖变化前核对官方来源、维护、版本、发布说明和项目约束。按授权同步声明与锁，不绕过检查。产品版本仅由 pyproject.toml 维护。

## Git 与协作

- 修改前核对暂存、未暂存和未跟踪项，保护他人工作。共享配置、切分支和重启先核实影响。
- 已有未跟踪或含未提交改动的文件优先原位增量修改，禁止分步删除再重建。整体替换前确保原内容可恢复，替换后核对未涉及部分。实验回退只撤销可归属本轮的差异，保留此前已接受的改动。归属不清先停。
- 默认在当前分支开发，不擅自切换分支。
- 未经用户明确授权，禁止创建本地或远端分支。
- 提交或推送授权不包含创建分支的授权。
- 获准创建分支时，按实际业务需求命名。
- 禁止使用 `codex/` 作为分支名前缀。
- 只按明确要求提交、推送。核对状态、显式指定路径，提交标题和正文英文，标题用祈使句。前端提交同步 js/。单人可直接推 main，PR 可选。版本标签会触发发布，需明确发布授权。
- 禁止 git reset --hard、checkout .、clean -fd、stash、add -A、add .、commit --no-verify 和强推。rebase 仅解决自己的冲突，其他冲突中止并询问。

## CodeGraph

存在 .codegraph/ 时先看 [索引范围](codegraph.json)，查代码先用 codegraph_explore 或 codegraph explore。文档和已知文本可直接检索。排除项、动态注册和外部契约另核对源码，未命中不证明未使用。无索引则跳过，不自行建立。

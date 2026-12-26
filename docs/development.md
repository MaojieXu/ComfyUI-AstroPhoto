# 开发指南

从仓库根目录执行下列命令。首次开发先[初始化环境](#环境初始化)，已有环境直接看[日常开发启动](#日常开发启动)或[常用命令](#常用命令)。测试归属见[测试规范](testing.md)，Agent 操作授权见 [AGENTS.md](../AGENTS.md#沟通与协作)。

## 仓库布局

| 路径 | 用途 |
| --- | --- |
| [__init__.py](../__init__.py)、[host/](../src/astrophoto/host/) | ComfyUI 扩展入口、宿主装配、服务启动与关闭 |
| [src/astrophoto_software/](../src/astrophoto_software/) | 各 Software 的实现和独立测试。接入第三方 CLI 时遵守[外部软件适配节点测试边界](modules/software.md#外部软件适配节点) |
| [locales/](../locales/) | 宿主可加载的翻译资源 |
| [src/astrophoto/](../src/astrophoto/)、[tests/](../tests/) | 8188 新版后端及默认公共 Python 测试套件 |
| [src/frontend/](../src/frontend/) | 新版工作台、前端测试及构建配置，常规产物写入 `js/` |
| [tests/performance/](../tests/performance/README.md#分层与入口) | 按被测边界分层的按需性能评估 |
| [scripts/](../scripts/) | [工程脚本](#工程脚本) |
| [docs/](README.md)、[.agents/](../.agents/) | 正式规则与接口写进专题文档。Skill 引用规则并说明执行步骤，Notes 只记任务决定与证据 |
| [.github/workflows/](../.github/workflows/) | 持续集成与发布流程 |
| `reference/`、`.vscode/` | 本地参考工程和个人编辑器配置，均留在工作区 |
| `.artifact/` | [开发库、工具缓存与实验输出](#开发产物管理) |

## 代码语言规范

- 前端、后端、MCP、Software 和工程脚本的源码目录、文件、类、类型、函数和变量用英文命名。代码注释、Python Docstring 和 TypeScript JSDoc 使用英文，说明必要的设计原因、约束或副作用。
- 日志和内部错误消息使用英文。保留错误码、请求编号、用户输入和外部系统返回的原始信息。
- Git 提交标题和正文统一使用英文，文档更新和备份提交也遵循此约定。写法见 [Git 与协作](../AGENTS.md#git-与协作)。
- 用户可见文案按[文案归属](#文案归属)维护。界面根据错误码选择本地化提示，诊断信息保留原文。
- 开发文档和 Feature 记录使用中文，保留代码标识、命令和协议字段的原始拼写。测试命名和多语言样本见[测试语言规范](testing.md#测试语言规范)。

### 命名与辅助函数

按[命名规范](standards/naming.md)组织路径、类、类型、函数和调用关系。Python 按[后端检查](standards/naming.md#后端检查)用 `--path` 指定受影响的受管文件。前端按[前端检查](standards/naming.md#前端检查)区分定向 lint 和无抵扣盘点。两端都要结合调用点核实语义、类型和例外。

设计或修改 PostgreSQL 对象与 ORM 映射时遵循[数据库命名规范](standards/database-naming.md)。按[检查范围](standards/database-naming.md#自动检查与人工核实)区分源码检查、隔离库验证和人工核实。

### 文案归属

新增或修改的用户文案在所属资源内维护英文和简体中文，按稳定键查找，参数用同名占位符。禁止在调用处按语言拼接句子或新增双语字面量。既有内联声明随对应模块改造迁移。

| 所有者 | 资源与消费者 |
| --- | --- |
| Core | [core/i18n](../src/astrophoto/core/i18n/) 下的 `en`、`zh-CN` 按用途存放 JSON。公开错误与系统选择框按请求翻译。错误码、原因标识、配置键保持稳定 |
| 工作台 | [前端词典](../src/frontend/src/i18n/locales/) 的 `en.json` 和 `zh.json` 提供界面文案 |
| Software | 标题、端口、参数说明和详细帮助随[对应软件](modules/software.md#原生-image-节点设计)维护。宿主派生词典走现有生成入口 |

运行 `..\..\.venv\Scripts\python.exe scripts/check_i18n.py` 检查资源和源码。语义、遗漏的英文提示和真实语言切换仍需针对消费者核实。内部日志、开发说明、TOML 英文注释和外部返回值不翻译。

## 结构分析

需要调用路径、影响方向或 AST 非行数指标时，使用[代码结构分析](../.agents/skills/code-structure-analysis/SKILL.md)。结果只用于定位和必要性判断，不设置行数、词数或历史增长门槛，也不自动生成报告。

## 防御性编程示例

按[根规则](../AGENTS.md#避免过度防御性编程)裁决。先说明普通操作或环境故障怎样触发，谁受到影响，能否重新执行。优先复用既有保证、在边界验证、批量处理。出错后先明确失败，确有独立成果才隔离，有持久化副作用才补偿。归属或提交结果未知先核账。

不默认逐层验证、逐文件遍历目录树、逐项开事务、对所有异常重试，或为可丢弃的临时数据维护完整生命周期。为假想需求增加持久化字段、扩展接口或生产兜底前，须有实际消费者及最小反例。热路径比较每文件和每批的 I/O、查询、内存复制及额外状态。仅为避免可恢复的罕见失败而增加普遍成本时，优先保留明确失败。

按[分层校验职责](contracts.md#分层校验职责)判断已有保证。局部修改只重做受影响的工作。复用已有结果前明确归属、有效期、失效条件和释放时机。例如同一草稿补选时可复用原文件的有效上传回执，换库或过期后不可沿用。新增缓存先证明有实际收益。

- **后端**。Pydantic 已验证素材 ID 为正整数，Service 和 Repository 不再将它转为字符串后检查数字。用户确认删除时文件缺失，排队期间原文件可能回到原位。工作线程必须对比确认时的缺失清单，即使文件指纹相同也不能扩大删除范围。
- **前端**。任务列表响应由 Parser 验证后，组件直接遍历必返的 items，不用数组兜底掩盖请求失败。用户在等待时切换了库，新库也可能有同号任务。沿用 Runtime 的目标身份检查，丢弃旧响应，保留原库的待核账记录。
- **错误与测试**。模拟响应缺少必返字段时修正夹具。若正式入口也缺字段，修正契约或提供方，再按[测试准入](testing/design.md#测试准入)判断是否补入口证据。写入超时先按原键核账，不能捕获所有异常后换键重提。

## 文本文件格式

仓库内的文本文件统一使用 UTF-8 编码和 LF 换行。[.editorconfig](../.editorconfig) 规定编辑器保存格式，[.gitattributes](../.gitattributes) 让 Git 自动识别文本与二进制文件，对文本使用 LF。Windows 开发者无需修改全局 `core.autocrlf`。已有工作树可用 `git ls-files --eol` 查看索引、工作区和属性规则。

## 环境初始化

Windows 本地从 `ComfyUI/custom_nodes/<扩展目录>` 开发，运行、调试、测试和静态检查共用 `ComfyUI/.venv` 中的 Python 3.12。以下命令都从扩展根目录用原生 PowerShell 执行。编辑器选用 `..\..\.venv\Scripts\python.exe`。无需激活环境，不在扩展目录创建 `.venv`。

`Get-Command uv.exe` 应指向独立安装的 Windows uv。确认宿主的 `main.py`、`..\..\.venv\pyvenv.cfg` 与解释器属于同一份 ComfyUI。不要设置 `UV_PROJECT_ENVIRONMENT` 指向宿主。项目级 `uv run` 可能创建扩展环境，`uv sync` 或 `uv pip sync` 可能移除宿主或其他插件所需的包，本地均不使用。

仅使用扩展时，按[安装说明](../README.md)安装运行依赖。开发机初次配置或依赖变化时，经授权再按以下步骤增量补齐。`dev` 组包含 pytest、Hypothesis、Ruff 和打包测试调用的 `comfy-cli`，无需发布扩展。

```powershell
$hostPython = '..\..\.venv\Scripts\python.exe'
$installed = uv pip freeze --python $hostPython
if ($LASTEXITCODE -ne 0 -or !$installed) { throw 'Check the ComfyUI environment.' }
$installed | uv pip install --python $hostPython -c - -r requirements.txt --group dev --dry-run
```

先核对预检仅新增需要的包。`-c -` 将已安装版本作为约束，遇到冲突先查清阻塞项，不自动降级或升级。确认后在同一终端执行下列命令，任一步失败即停止。

```powershell
$installed | uv pip install --python $hostPython -c - -r requirements.txt --group dev
uv pip check --python $hostPython
..\..\.venv\Scripts\python.exe -m pytest --version
```

日常按[常用命令](#常用命令)直接调用宿主解释器。缺包或解释器错误时停止相关验证并报告，不切换系统 Python、Anaconda、WSL，不注入其他环境的包。隔离测试使用独立数据根、数据库和端口，保留原有的测试扩展与子进程隔离。

[pyproject.toml](../pyproject.toml) 定义支持范围和依赖，[.python-version](../.python-version) 指定默认开发版本。CI 在独立检出中用 [uv.lock](../uv.lock) 复现依赖，另行验证干净安装、多版本和发行包。锁文件过期先核对声明，不将 CI 环境同步到宿主。

前端使用独立的 pnpm 锁文件，仅获准初始化或更新依赖时运行 `pnpm -C src/frontend install --frozen-lockfile`。版本与排障见[前端工程手册](../src/frontend/README.md)。

宿主目录不带版本号。运行版本查 `/system_stats`，源码版本查宿主 Git 标签及 `comfyui_version.py`。仅在明确要求时升级至官方最新稳定版，先核对本地修改、运行依赖和回退版本，升级后验证宿主、前端及扩展。启动不更新源码或安装依赖。迁移父目录后重新核对宿主解释器和数据根。

### 命名任务的 Windows 入口

在原生 PowerShell、扩展根目录使用 [check_semantic_rename.ps1](../scripts/check_semantic_rename.ps1)。每名执行者首次执行、更换终端或工作目录、环境变化或无法确认时，先运行 `-Check Environment`，核对根目录、独立 uv、解释器及依赖结果。仅恢复上下文且环境可确认未变时沿用本人的成功结果。不要根据工具名或 PATH 首项猜测运行环境。

脚本检查扩展配置、宿主的 `main.py` 与 `.venv`，用 `$HOME\.local\bin\uv.exe` 核对宿主包依赖，直接用宿主 Python 3.12 运行 pytest、Ruff 和命名检查。预检拒绝 WSL、MSYS、外部虚拟环境、解释器覆盖及缺失的环境文件。pytest、Ruff 仍从扩展根读取项目配置。检查参数见[脚本入口](../scripts/check_semantic_rename.ps1)，协作按[契约与分工](#契约与分工)执行。

`ENV_BLOCKED` 时记录失败命令、退出码及缺失项，停止本次环境相关验证，不尝试修复。脚本只约束经它调用的命令，无法保护从其他终端直接执行的命令。依赖恢复仍按[环境初始化](#环境初始化)另行授权。

## CodeGraph 索引

从仓库根目录使用可选的 CodeGraph。[codegraph.json](../codegraph.json) 只额外排除根目录的前端构建产物 `/js/`。已由 Git 忽略的开发产物无需重复列出。

- 首次使用由用户决定是否运行 `codegraph init`。已有索引时用 `codegraph sync` 同步范围变化，`codegraph status` 查看状态。若仍召回排除目录的旧符号，用 `codegraph index` 重新索引后复查。
- 用源码入口及其测试核对索引，确认结果未指向 `js/`。按 [Agent 检索规则](../AGENTS.md#codegraph) 处理索引盲区。
- Git 共享根配置，本机数据库留在 `.codegraph/`。两者均不进入 Registry 包。索引排除不改变 Git 跟踪、运行时注册或测试收集。

查到正式调用路径、字段或方法声明、异常处理和对应测试即可进入实施。只有依赖或文件变化、上下文缺失、动态注册需核实、出现新消费者或实际结果与预期冲突时才补查对应部分。多人协作共用已核实的入口索引，各自核对受影响的最新声明，避免全员重复扫描。

### 增量探查

合并独立只读查询，先取路径、命中行和必要上下文。Windows 上给 `rg` 传目录，用 `-g '*.vue'` 等模式筛文件。需要定位宿主时按端口取 PID，只读归属所需字段。

| 当前问题 | 首选证据 | 何时停止 |
|---|---|---|
| 找实现和调用链 | 按索引范围使用 CodeGraph，排除路径与动态注册再查原文 | 入口、消费者、失败分支、范例、修改范围和验收依据已清楚 |
| 查文案和文档 | 按键、标题、引用检索，直接读取已知文件 | 目标与上下文足够，翻译双语集中处理 |
| 查行为变化 | 对照本轮差异，包括未跟踪文件与暂存区 | 能定位变化及受影响的调用方 |
| 核对运行结果 | 按入口用现有 MCP、HTTP 或工作台 | 能判断结果就停止，不因改样式重复核账数据库 |

局部改动按影响取证。路径或文案查命中位置、上下文与引用。函数读完整函数及必要依赖和调用方。组件状态查完整状态链。公共 API 核对定义、消费者和契约。整文件重构读全文，高风险沿完整业务和失败路径追踪。批量机械迁移先确认映射、范围和反例，之后核对差异及收集结果。用户指定的阅读范围优先。

共享文件写前核对最新内容与差异。格式化、交接或恢复后，复用未变的规则和源码，只补变化段与关联调用方。上次读取中断、证据冲突、基线不明或作用域超出当前片段时，补读到足以判断为止。

长日志保留失败步骤、有效断言和必要上下文，成功时只报分母、耗时与跳过。CI 状态不变时延长查询间隔，只回传变化项。读取网页或附件时保留正文、图表含义和补充决定，过滤生成样式与重复模板。

避免依赖未完成调用的临时变量。失败先核对工作目录、参数、依赖与退出码，区分无匹配、命令错误和环境限制。重复失败先补能区分原因的证据，再定向复测。只有全量或并发才能复现时，按原授权保留该环境。

#### 公共协议替换

划分任务前，从旧契约的标识查到实际消费点，按用途确定迁移、保留或移除。沿调用链核对正式读写方和外部契约（如 MIME、响应头），再用旧字段或选择器补查隐式依赖（如监听字段、DOM）和验证入口（夹具、基准、实机脚本）。例如浏览器改用像素矩阵时，检查监听图片 URL 的叠加层和等待 `<img>` 的验收脚本，保留 MCP 的 PNG 输出及独立对照实验。

## 开发实例

| 用途 | HTTP / MCP | 后端 | 前端 | 数据 |
|---|---|---|---|---|
| 新版正式开发、展示与联调 | [8188](http://127.0.0.1:8188/) / 8765 | src/astrophoto | src/frontend → js | .artifact/dev-home/.astrophoto |
| 自动化验证 | 显式选择空闲测试端口 | 按需注入夹具 | 对应测试构建 | .artifact/tests/e2e/ 下各次独立目录 |

原 ComfyUI 从 custom_nodes 加载[扩展根入口](../__init__.py)。入口调用 `astrophoto.host.extension.load_host_extension`，WEB_DIRECTORY 固定为 ./js。无需 ASTROPHOTO_FRONTEND 或额外扩展副本。未迁移的节点和业务暂不可用。Probe 仅供隔离测试。

[启动脚本](../scripts/start_astrophoto_dev_host.ps1)直接运行原宿主 main.py，沿用宿主自身的工作目录、用户配置及模型路径。脚本只为子进程设置扩展数据根和 MCP 端口，不建立第二个宿主、复制 Python 包或生成额外的宿主重定向日志。

## 日常开发启动

首次运行按[环境初始化](#环境初始化)准备依赖。在能读取 Windows 进程和端口的宿主 PowerShell 中，从仓库根执行一次。GPU 环境可省略 `-Cpu`。

```powershell
.\scripts\start_astrophoto_dev_host.ps1 -Cpu
```

脚本按工作树互斥启动。第二次调用与第一次重叠时会提示正在启动，请等待第一次的结果。脚本只补启动缺少的一端，两端都未运行时并行启动。返回地址、启动或复用状态、监听 PID 和脚本内耗时，不含对话、审批和浏览器加载。性能复测分别记录两端停止后首次执行、就绪后再次执行的结果，复用时两个 PID 应保持不变。不要为日常启动主动停止服务。

- 新启动时按[端口优先级](backend/config.md)读取端口，保留宿主自己的配置加载。复用时按当前运行身份从 `/status` 和 `/mcp` 取得实际地址，分别核对 HTTP 与 MCP 回环监听、同一宿主 PID、解释器、入口及开发库身份。显式 `-McpPort` 必须匹配运行端口。保存后待重启的偏好和新终端的环境变量不改变已运行实例，设备参数也只在新启动时生效。
- 前端匹配本工作树的 Vite `build --watch`，要求 `js/main.js` 和 `js/assets/main.css` 均非空且写入时间不早于该监听进程的创建时间。复用不证明最近一次增量构建成功。仅做前端开发时按[监听规则](../src/frontend/AGENTS.md#测试与收尾)复用监听，缺少时可单独运行 `pnpm -C src/frontend watch`。
- 端口冲突、身份不符、重复监听或监听参数不明时退出，不抢占端口。已知 MCP 启动失败时报告具体原因。等待上限约 90 秒，等待前端后会重新确认后端。失败按[宿主验证](#宿主验证)核对仍在运行的进程，前端失败时先看构建错误。不要在沙箱中重复探测宿主。

用户自行打开 [8188](http://127.0.0.1:8188/)，进入 AstroPhoto 侧栏。获准代为预览时遵循[浏览器边界](../AGENTS.md#用户可见前端改动)。未迁移能力显示不可用，不通过旧后端补齐。

### 修改后如何生效

| 修改内容 | 生效方式 |
| --- | --- |
| Vue、TypeScript、CSS、前端界面翻译 | 复用当前工作树的 `watch`，构建成功后刷新浏览器，不重启 ComfyUI |
| 后端运行时代码、节点注册或宿主启动配置 | 需要重新加载才能生效时，重启对应宿主并刷新页面 |
| 节点或分组翻译 | 当前入口无注册节点，保留工作台使用的静态词条。Software 接入后按其正式声明恢复生成 |
| 宿主运行依赖 | 在宿主环境安装更新后重启宿主 |

## 常用命令

本地按需运行宿主环境中的 Ruff，CI 独立检查。仓库不再维护 pre-commit 钩子配置。

| 目的 | 命令 |
| --- | --- |
| 检查 Python 锁文件 | `uv lock --check` |
| C0 静态检查示例 | `..\..\.venv\Scripts\python.exe -m ruff check tests/unit/host/test_launch.py` |
| C0 命名与说明示例 | `..\..\.venv\Scripts\python.exe scripts/check_standards.py --path tests/unit/host/test_launch.py` |
| 依赖和测试边界 | [架构检查](backend/architecture.md#架构检查) |
| C1 局部测试示例 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py quick --include tests/unit/host/test_launch.py` |
| C2 模块测试示例 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py targeted assets` |
| 预览全面回归范围 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py full --plan` |
| 单个 Software 测试 | `..\..\.venv\Scripts\python.exe scripts/ci_tests.py basic_nodes` |
| 前端监听与单次构建 | `pnpm -C src/frontend watch` 或 `pnpm -C src/frontend build` |
| 前端检查与测试 | 见[新版验证环境](testing/execution.md#新版前端测试环境)及[工程命令速查](../src/frontend/README.md#4-命令速查) |

### 测试分层与验证责任

先按[测试准入](testing/design.md#测试准入)判断需要什么证据，随本批变化[复核已有断言](testing/design.md#维护现有用例)。确需编写时再按[测试所有权](testing.md#测试所有权)选目录。按[本地分级](testing.md#本地测试分级)和[执行入口](testing/execution.md#本地分级入口)合并目标。裸 pytest 会收集全部公共 Python，需获得相应全量授权。

## 宿主验证

**改动后的重载。** 涉及建库、存储布局或宿主启动逻辑时，在停服前按实际变化选择隔离用例。建库与锁可参考[新建、独占和重开](../tests/integration/storage/library/test_runtime.py)，启动参数只验证对应的解析和失败路径。检查失败先在隔离环境定位和复测，通过后按[重启规则](../AGENTS.md#开发环境与操作授权)集中重载。单纯[日常启动](#日常开发启动)或用户只要求重启时不追加这些步骤。

停进程之前先核对[唯一日常启动入口](../scripts/README.md)、原参数、解释器、数据根和恢复条件。自动审批拒绝时不得绕过，报告原实例状态、拒绝原因和恢复所需的最小操作。

**启动失败。** 先按实际错误区分端口占用、进程退出、存储不可用和前端构建失败。CIM 拒绝、沙箱端口列表为空、请求超时或浏览器不可访问只说明本次观察受限。核对宿主的监听 PID、启动入口、状态和数据根身份。证据冲突时先查已有实例，禁止重复启动。

若怀疑初始化或开库逻辑有误，优先在隔离根复现，再根据结果决定下一步。隔离用例通过只证明该环境的行为。开库失败不能单独证明旧库不兼容，也不授权删除或重建。工具排障结合实际返回、官方说明和本机状态，分开报告已证实事实、可能原因及下一项最小检查。

重建开发根时使用失败即停的命令作用域（PowerShell 使用 `$ErrorActionPreference = 'Stop'`）。先确认项目路径、实例、确需重建及无链接越界，再停对应进程，确认退出和锁可取得。任何错误或无法证明归属时立即停止，禁止在失败后继续删除。处理期间防止其他实例重新取得该根，完成后按需核对新实例身份。

### 本机前端预览

核对 8188 进程实际加载 `astrophoto` 及常规 `js/` 产物，比较宿主返回的 JS、CSS 与本次构建。仅端口、页面标题或连接弹窗正常均不足以证明接入。

在同源工作台通过宿主 API 读取 `/astrophoto/v1/status`，携带 `X-AstroPhoto-Local: 1`。核对 `runtime_id`、存储状态、就绪时的 `storage.instance_id` 与独立根身份。按[接口契约](api/README.md)携带当前运行时身份读取 MCP 详情，核对运行时实际地址。根路径由启动环境核实，不要求状态响应公开本地路径。

日常预览无需运行浏览器回归。需要自动化验证时，按[真实宿主验证](testing/host.md#真实宿主验证)选择隔离环境。启动、排空和原生退出限制见[运行时指南](backend/runtime.md)。仅要求重启时遵守[重启规则](../AGENTS.md#开发环境与操作授权)。

### 数据根

新版 [RuntimeAppSettings](../src/astrophoto/core/config/manager.py) 默认从 `~/.astrophoto/` 读取[系统配置和用户偏好](backend/config.md)。`ASTROPHOTO_DATA_HOME` 直接指定最终根，不重复追加 `.astrophoto`。隔离测试不得复用开发根。

## 开发产物管理

仓库根目录的 `.artifact/` 按需创建，排除在 Git 和发行包之外。**只清理工具缓存时选 `.artifact/cache/`**。清空整个目录会一并删除开发库和受管素材。重建与清理按[开发环境与操作授权](../AGENTS.md#开发环境与操作授权)执行。

| 相对路径 | 内容 | 清理时机 |
| --- | --- | --- |
| `dev-home/` | 仅存放扩展数据根 `.astrophoto/` 和同级 `.astrophoto.lock` | 主动重置时先停用对应宿主 |
| `cache/pytest/`、`cache/ruff/` | [项目配置](../pyproject.toml)指定的工具缓存 | 工具退出后可清理，pytest 会丢失上次失败记录 |
| `tests/integration/<运行编号>/`、`tests/e2e/<运行编号>/` | 跨进程使用的隔离数据根、输入与输出 | 测试结束后释放资源，只清理本轮目录 |
| `performance/` | [性能实验](../tests/performance/README.md#实验归属与资源)的报告、数据集及隔离副本。IMAGE Demo 数据根位于副本内部的 `.artifact/image-demo/.astrophoto/` | 停止隔离实例并确认不再复用后按实验清理 |
| `reports/coverage/`、`reports/performance/` | 覆盖率及需要留存的测试套件耗时报告 | 按需覆盖或删除 |
| `reports/host/`、`reports/screenshots/` | 宿主验证报告及配套截图、独立截图 | 核对结果后按需删除 |
| `temp/` | 一次性脚本、补丁、临时响应和验证用 ZIP | 任务结束时清理本次文件 |

正式发行 ZIP 放入 `dist/`。固定测试样本随所属测试维护，外部原始素材保留在原位置。VS Code 可通过本地 `files.exclude` 隐藏 `__pycache__`、`.venv`、`.codegraph`、`node_modules` 和 `.artifact/cache`，保留开发库可见。

## 新增或修改功能

### 交付流程

- 提问只追到能解释行为的证据。修复局部偏差先复现，已有能力接入只做差异，新增业务贯通契约、实现和回读，公共改造先盘点消费者。复杂实施按 [implementation](../.agents/skills/implementation/SKILL.md) 组织。复用已确认方案，不再重走设计流程。用户明确要求实施时，按[根授权](../AGENTS.md#沟通与协作)直接进行专项验证，未覆盖的操作另行确认。
- 默认由[主 Chat](../AGENTS.md#主-chat-与业务交付)按用户能完成的操作组织批次，统一协调设计、实现、验证和交付。用户决定关键业务取舍和最终体验验收。各阶段均遵守[操作授权](../AGENTS.md#沟通与协作)，设计完成不自动授权实施。下表用于说明实际进度，小范围修改可合并步骤。

以设备组合调序为例，沿“保存顺序 → 持久化 → 另一入口回读”核对规则、存储和协议。复用已核实的评审结论和源码定位。跨端契约未定、出现不可逆操作或用户要求分步时，单列需要决定的部分。

长任务按首条可运行路径、扩展能力、故障恢复、联合验收分批，依赖交接见[契约与分工](#契约与分工)。批次结束按[影响范围](testing.md#选择验证范围)汇总检查。分析耗时时分开看实现、等待、测试、构建和宿主启动，有计时才比较耗时，不能把各轮通过数相加当成独立用例数或耗时依据。

| 阶段 | 完成条件 |
|---|---|
| 设计阶段 | 按[统一判据](feature-design.md#设计就绪判定)逐批标记 Draft、Product Ready 或 Technical Ready，保留依据、未决选择和受影响范围 |
| 可开始实施（Implementation Ready） | 对照[最低条件](feature-design.md#最低条件)确认本批可独立交接。明确用户已授权的实施与验证范围，分别标记尚待授权的操作 |
| 已实现（Implemented） | 授权范围内的业务逻辑、消费者和必要的用例调整已完成，已清理被替换的路径，列明尚未运行的检查 |
| 已接入 | 目标消费者实际使用本次实现，用户可见功能已进入 8188 完整工作台。注明尚未提供的能力 |
| 已验证（Verified） | 在声明的范围和环境下有足以支持结论的证据，注明证据来源及未覆盖部分 |
| 已联调 | 在同一真实实例上核对调用链与最终结果，记录身份、操作和证据。单端模拟结果只作为局部证据 |
| 已验收（Accepted） | 需要用户判断的视觉、交互与实际操作已由用户确认，其他验收条件有对应证据 |
| 已接受限制 | 记录未覆盖场景、实际影响、用户决定与需要重新评估的条件。该结论不等于对应技术能力已经实现 |

前后端依据同一份[跨端契约](contracts.md)和样例开发。某端使用模拟依赖时，只记录已验证的局部结果。依赖可用后按[跨阶段验收](testing/integration.md#跨阶段验收)补测。

### 计划核销与交付

交付只列变化、结果、验证缺口与必要命令。已记录的文件表和历史证据直接链接，下列项按实际变化合并，不强制逐项报告。复杂或跨模块任务按[实施计划](feature-design.md#12-实施计划)沿用原编号。Light 简述结果、文件和必要检查，省略清单、核销表和无关项。

1. **用户结果与进度。** 逐项对照授权范围，标明完成、部分完成、未做或按条件无需改动。同结论可合并编号。偏差、延期及未完成项写明原因、影响和下一步，条件项给出判断依据。
2. **实际文件与复用。** 对照开工基线核对暂存、未暂存及未跟踪文件。按模块给出路径链接、实际操作、职责和对应编号，说明计划外必要改动及预计文件未改的原因。区分直接复用、清理和新增依赖或契约，不计入他人差异。
3. **验证与同步。** 关联验收编号，区分本轮通过、复用证据、失败和未测。按[变化范围](#按变化更新文档)核对测试、AGENTS.md、Skill、docs、Feature、翻译和构建产物，列出实际更新和缺口。完整清单已有记录时链接原处，最后汇总待决定事项。

### 按变化更新文档

普通修复恢复已约定的行为且说明仍准确时，只改实现和必要测试。发现说明过时或用户要求留痕时，更新对应位置。多处受影响时，事实只写一次，其余页面引用。

| 发生变化 | 更新位置 |
|---|---|
| 业务规则、阶段决定或验收结果 | 当前 Feature 对应专题或验收页。现行产品行为变化时同步受影响的使用说明 |
| 共享字段、错误语义、接口约定 | [跨端契约](contracts.md)或对应[接口参考](api/README.md) |
| 架构、模块职责或工程操作 | 对应开发指南 |
| 长期协作原则或可复用操作流程 | 原则写入 AGENTS.md，专项流程写入对应 Skill，遵守各自修改授权 |

### 复用技术验证

先核对已有验证的依赖版本、配置、调用入口和失败边界。新增 MCP 领域可复用渐进发现结论，仍须验证该领域的可见性、参数和执行结果。新依赖、重大升级、未覆盖能力或现场不符时说明差异，按授权做最小验证并记录适用条件。技术验证不能替代业务验收，无需按模块重跑整套实验。

### 契约与分工

例如多个性能探针共享聚合器，先让一条真实事件经过采集、关联、汇总与回读，再把这条输入和期望结果交给各负责人。互不依赖的软件调研可直接并行。

先查本批目标、[跨端交接表](contracts.md#跨端交接表)、关键反例、实际文件及[验收依据](testing/design.md#用例设计)。已获实施授权且契约明确时直接推进。若设计与工作树不一致，按影响复核；普通实现差异由负责人处理，改变产品结果的冲突再请用户选择。设计、派工、脚本与验收分别按原授权执行。

1. **确定最小契约。** 从本批用户操作和完成条件倒推，按需明确输入输出样例、共享类型与函数签名、身份与权限、写入归属、失败后保留的状态和回读方式。已有声明、[跨端契约](contracts.md)和验收编号直接引用。缺口可以在会话或现有计划写清，无须另建文档、空接口或占位实现。
2. **稳定公共依赖。** 共享接口新增或改名时，由提供方先落实声明、导出和必要注册，接通一个代表性调用。主 Chat 核对正式入口、调用结果及约定名称后，再向依赖方派发接线工作。例如先让素材预览实际引用 PixelCanvas，再派发节点和检查器接入。已有正式实现且契约未变时复用有效证据。未获执行授权时只报静态核对。
3. **按依赖分批。** 人数是上限。独立工作可并行，依赖未齐时只派可独立交付的部分，写明待接线项和恢复信号。消费者按[协作通信](#协作通信)报告缺口，不自行复制公共实现或增加临时回退。限流时主 Chat 核对已落地改动和原负责人状态，再错开恢复，避免同一任务有两个写入者。
4. **文件唯一写入。** 同一文件的不同函数、导入区、翻译键及整文件格式化均归同一时段的负责人。共享声明、注册、配置、锁文件和夹具明确到路径。其他人提出需求，由负责人合并；交接先确认停止写入，接手人重读最新差异。主 Chat 保留最终体验、整合和验收责任。
5. **集中验证。** 主 Chat 确认实际消费者与装配同步后，在本批[验证范围](testing.md#选择验证范围)内集中执行共享环境检查，按[交付阶段](testing/execution.md#分工交付阶段)说明证据覆盖范围。

性能分工由主 Chat 统一基线、候选顺序和测量环境。若事件来源等未决事实可能改变实现，先派独立验证，依赖方等 `READY` 再接线。比如先核实宿主通知与回执写入的顺序，再决定是否需要重试。

### 协作通信

仅用于已获准的实施分工。沿用当前派工渠道，由主 Chat 协调。首次派工和交付之间，仅在他人需要行动时发消息。以下标签便于识别意图，可合并在普通消息里，无需定时汇报或另建记录。

| 消息 | 时机与动作 |
|---|---|
| ASSIGN | 主 Chat 按[首次派工模板](#实施派工模板)分配工作。子代理先核对正式入口与所引类型。 |
| READY | 提供方给出公共入口、代表调用结果和可接入范围。主 Chat 按上节核实后，只通知等待该依赖的消费者恢复。部分就绪须标明剩余限制。 |
| BLOCKED | 发现契约与反例冲突、用户行为有歧义、所需依赖意外缺失、需要越过写入范围或遇到[共享环境故障](testing/execution.md#共享环境故障)时，向主 Chat 给出事实、最小复现、影响和所需决定。仅暂停受阻部分，局部实现或夹具错误自行解决。 |
| CHANGE | 主 Chat 合并同一契约的关联变化，只通知受影响者。说明新旧名称与行为、各自修改范围、接线时机和复验条件。未变化的约定继续有效。 |
| DONE | 负责人交付后停写，按下表回报结果。主 Chat 核实未完成项，再决定接管或定向返修。 |

### 实施派工模板

主 Chat 根据用户决定、当前工作树和[跨端交接表](contracts.md#跨端交接表)填写首次任务消息。只填适用项，共用事实引用一次，子代理应能仅凭消息和所引文件开始工作。工程细节由主 Chat 补齐，无须用户重述已确认的方案。

| 交接内容 | 必须回答的问题 |
|---|---|
| 目标与范围 | 用户从〔入口〕完成〔操作〕，在〔各消费端〕看到〔结果〕。保留〔行为〕，本批不做〔排除项〕。 |
| 必读依据 | 基线〔分支、修订、相关未提交改动〕。按〔Feature 决定或验收编号〕，参照〔正式实现、对应测试〕，本次差异为〔差异〕。 已核实或排除〔证据〕，只补查〔缺口〕，满足〔开工条件〕即实施。 |
| 所有权 | 仅写〔获准的实现和必要测试路径〕，保护〔已有改动〕。〔负责人〕维护共享文件。交付后停止写入，接手前确认交接。 |
| 契约与就绪信号 | 复用〔路径、签名、字段语义、调用样例〕。〔提供方〕已验证〔证据〕。先做〔独立部分〕，待〔信号〕再做〔接线及联验〕。 |
| 状态与反例 | 给定〔输入及初始状态〕，执行〔操作〕应得到〔可核对的值、单位、状态或回读结果〕，不得〔错误结果或副作用〕。指定公式时附能区分错误实现的算例。多状态、缓存或提交场景按[交接表](contracts.md#跨端交接表)补有差异的路径。 |
| 验证与结束 | 沿用〔设计模式〕和〔验证范围〕。〔执行人〕在〔环境〕执行〔最小验证或指定命令〕。主 Chat 集中执行时，子代理交接已有证据和待验目标。范围外风险报主 Chat 裁决，遇阻按[共享环境故障](testing/execution.md#共享环境故障)处理。回报路径、结果、未测项和阻塞。 |

参见[导入重构](../.agents/skills/implementation/references/integration.md#示例三文件身份切换)和[节点首次派工示例](../.agents/skills/implementation/references/integration.md#节点首次派工示例)。等待期间先整合独立结果。按[执行与复测](testing/execution.md#执行与复测)集中验证、生成产物并按需重载。仅在用户明确批准后按[独立评审规则](../AGENTS.md#主-chat-与业务交付)安排评审。同一风险已评审且源码未变时沿用证据。

### 按范围查阅

- 分层与接入见[后端架构](backend/architecture.md)、[后端开发指南](backend/README.md)和[前端架构](frontend/architecture.md)。
- 页面与交互见[前端开发指南](frontend/README.md)、[视觉与交互](frontend/design.md)和[组件选型](frontend/components.md)。
- 业务与协议见[设备管理](modules/equipment.md)、[Software 开发指南](modules/software.md)、[跨端契约](contracts.md)、[接口参考](api/README.md)和[MCP 模块](modules/mcp.md)。

### 节点接口

节点声明、参数选择、组件绑定和分组顺序见 [Software 开发指南](modules/software.md#节点结构)。旧注册器已停用。

### 工程脚本

`scripts/` 只存放长期复用的工程工具。默认平铺，同一职责下出现多个需要共同维护的工具时再按用途分目录。直接使用 uv、pnpm、pytest 和 Ruff 已有的命令，避免重复封装。

| 脚本 | 职责与使用时机 |
| --- | --- |
| [local_tests.py](../scripts/local_tests.py)、[pytest_worker.py](../scripts/pytest_worker.py) | C1、C2 按指定目标执行，C3 可并行公共测试，统一汇总结果和耗时，见[执行与核对](testing/execution.md#公共回归并行与核对) |
| [ci_tests.py](../scripts/ci_tests.py) | 定义互补的 `core`、`business`、完整公共 `all` 和 Software 组，见[CI 范围](testing/execution.md#ci-与验证结果) |
| [check_architecture.py](../scripts/check_architecture.py)、[check_i18n.py](../scripts/check_i18n.py) | 分别核对[依赖边界](backend/architecture.md)和[文案归属](#文案归属) |
| [check_standards.py](../scripts/check_standards.py) | 按[命名规范](standards/naming.md)检查受管源码的名称、类型和职责说明 |
| [release.py](../scripts/release.py) | 只在 `pyproject.toml` 维护直接依赖。依赖变化后由 uv 更新 `uv.lock`，用 `..\..\.venv\Scripts\python.exe scripts/release.py sync` 生成宿主用的 `requirements.txt`。构建与复核见[发行与安装](#发行与安装) |
| [start_astrophoto_dev_host.ps1](../scripts/start_astrophoto_dev_host.ps1) | 按[日常开发启动](#日常开发启动)启动 ComfyUI 并核对扩展和开发数据根 |

业务实现放在 `src/`，测试与性能实验按[验证目标](testing.md#测试与性能评估)归类。一次性文件见[开发产物管理](#开发产物管理)。

## 发行与安装

用户安装见[项目说明](../README.md)。项目版本在 [pyproject.toml](../pyproject.toml) 的 `project.version` 维护。首版发布前不随开发批次递增，运行时不读取项目元数据。发布前核对依赖、前端产物、节点翻译和[发行过滤规则](../.comfyignore)。

```powershell
..\..\.venv\Scripts\python.exe scripts/release.py check
..\..\.venv\Scripts\python.exe scripts/release.py registry
..\..\.venv\Scripts\python.exe scripts/release.py artifacts --registry dist/registry.zip
```

[发行脚本](../scripts/release.py) 的三个检查入口各有用途。

| 命令 | 当前行为 |
| --- | --- |
| `check` | 核对项目版本格式和运行依赖，传入 `--tag` 时同时核对标签。此步不读取 ZIP。 |
| `registry` | 从 Git 已跟踪文件和未忽略的新文件中按 `.comfyignore` 筛选，在临时目录保留项目与 Comfy 元数据，打包并校验 ZIP。 |
| `artifacts --registry <路径>` | 独立枚举正式运行文件，报告 ZIP 中的缺件和多余文件，独立检查交付边界、必要资源、项目元数据与运行依赖。复核 CI 构件时使用对应提交的干净工作树。 |

[.gitignore](../.gitignore) 管理本地未跟踪文件，[.comfyignore](../.comfyignore) 从发行候选中排除开发内容。修改任一文件后，核对本地数据仍被忽略，并用上面的命令检查 ZIP。前端源码与生成的 JS/CSS 同步提交，CI 构建后核对已跟踪和新增产物。

发行包含正式 Python 运行包、JS/CSS、现行三份 MCP 指南、翻译资源、元数据、许可证和 README。`artifacts --registry dist/registry.zip --verify-install` 在隔离目录用宿主替身加载入口和正式 MCP 目录，以官方工具复打包并比对内容。真实宿主验收另行进行。Basic Nodes、Siril 适配器及双语资源随扩展交付。Siril 可执行程序、开发 Demo、未来接口样板、测试和本地数据不打包。

[发布工作流](../.github/workflows/release.yml) 在推送 `v*` 标签时调用[完整 Windows CI](testing/execution.md#ci-与验证结果)。标签与项目版本匹配且全部检查成功后，发布作业下载同次运行的 `distributions`，复核并解压 `registry.zip`，再从暂存目录调用 Windows 环境中的 `comfy.exe` 发布。手动运行 CI 只验证和打包，不发布。发布失败时先核对 Registry 上的实际状态。

### 历史工程

旧工程仅作行为参考。用 `git ls-tree -r --name-only 67513ea8` 定位旧文件，再用 `git show 67513ea8:<路径>` 阅读，无需切换分支或恢复旧目录。

# 开发指南

从仓库根目录执行下列命令。首次开发先[初始化环境](#环境初始化)，已有环境直接看[日常开发启动](#日常开发启动)或[常用命令](#常用命令)。测试归属见[测试规范](testing.md)，Agent 操作授权见 [AGENTS.md](../AGENTS.md#沟通与协作)。

## 仓库布局

| 路径 | 用途 |
| --- | --- |
| [__init__.py](../__init__.py)、[host/](../src/astrophoto_new/host/) | ComfyUI 扩展入口、宿主装配、服务启动与关闭 |
| [src/astrophoto_software/](../src/astrophoto_software/) | 各 Software 的实现和独立测试 |
| [locales/](../locales/) | 宿主可加载的翻译资源 |
| [src/astrophoto_new/](../src/astrophoto_new/)、[tests_new/](../tests_new/) | 8188 新版后端及默认公共 Python 测试套件 |
| [src/frontend_new/](../src/frontend_new/) | 新版工作台、前端测试及构建配置，常规产物写入 `js_new/` |
| [benchmark/](../benchmark/README.md) | 按需性能评估 |
| [scripts/](../scripts/) | [工程脚本](#工程脚本) |
| [docs/](README.md)、[.github/workflows/](../.github/workflows/) | 开发文档、持续集成与发布流程 |

## 代码语言规范

前端、后端、MCP、Software 和工程脚本遵循同一约定。

- 源码目录、文件、类、类型、函数和变量用英文命名。代码注释、Python Docstring 和 TypeScript JSDoc 使用英文，说明必要的设计原因、约束或副作用。
- 日志和内部错误消息使用英文。保留错误码、请求编号、用户输入和外部系统返回的原始信息。
- Git 提交标题和正文统一使用英文，文档更新和备份提交也遵循此约定。写法见 [Git 与协作](../AGENTS.md#git-与协作)。
- 用户可见文案通过国际化资源或节点翻译声明提供中英文。界面根据错误码选择本地化提示，诊断信息保留原文。
- 开发文档和 Feature 记录使用中文，保留代码标识、命令和协议字段的原始拼写。测试命名和多语言样本见[测试语言规范](testing.md#测试语言规范)。

## 文本文件格式

仓库内的文本文件统一使用 UTF-8 编码和 LF 换行。[.editorconfig](../.editorconfig) 规定编辑器保存格式，[.gitattributes](../.gitattributes) 让 Git 自动识别文本与二进制文件，对文本使用 LF。Windows 开发者无需修改全局 `core.autocrlf`。已有工作树可用 `git ls-files --eol` 查看索引、工作区和属性规则。

## 环境初始化

项目使用 uv 管理独立的 `.venv`。[.python-version](../.python-version) 指定默认解释器，[pyproject.toml](../pyproject.toml) 的 `requires-python` 定义支持范围，[uv.lock](../uv.lock) 锁定开发依赖。前端工具版本见 [package.json](../src/frontend_new/package.json)，操作命令及排障见[前端工程手册](../src/frontend_new/README.md)。

```powershell
uv sync
pnpm -C src/frontend_new install --frozen-lockfile
```

前端依赖变更时同步 pnpm 锁文件。

ComfyUI 使用自己的 Python 环境和计算设备配置。扩展放在宿主的 `custom_nodes/ComfyUI_AstroPhoto/` 下。若宿主使用根目录中的 `.venv`，可从扩展根目录安装运行依赖。

```powershell
uv pip install --python ..\..\.venv\Scripts\python.exe -r requirements.txt
```

宿主解释器在其他位置时替换 `--python` 后的路径。只向宿主安装扩展的运行依赖，开发工具留在项目环境中。隔离测试也复用原 ComfyUI 的 `.venv`，隔离的是数据和测试扩展。不要复制运行依赖到临时 deps/，也不要将项目开发环境的 site-packages 注入宿主。

## CodeGraph 索引

从仓库根目录使用可选的 CodeGraph。[codegraph.json](../codegraph.json) 只排除旧前后端、旧测试、旧构建产物和暂未接入新版的 Basic Nodes。规则锚定仓库根，保留新版源码、相邻测试、`tests_new/`、工程工具及未来新增的 Software。已由 Git 忽略的开发产物无需重复列出。

- 首次使用由用户决定是否运行 `codegraph init`。已有索引时用 `codegraph sync` 同步范围变化，`codegraph status` 查看状态。若仍召回排除目录的旧符号，用 `codegraph index` 重新索引后复查。
- 用新版入口及其测试做正向检查，再用旧工程独有的符号核对返回路径。对照 [Agent 检索规则](../AGENTS.md#codegraph) 处理索引盲区。接入 Basic Nodes 或将新版改回原目录名时，先调整对应排除项。
- Git 共享根配置，本机数据库留在 `.codegraph/`。两者均不进入 Registry 包。索引排除不改变 Git 跟踪、运行时注册或测试收集。

## 开发实例

| 用途 | HTTP / MCP | 后端 | 前端 | 数据 |
|---|---|---|---|---|
| 新版正式开发、展示与联调 | [8188](http://127.0.0.1:8188/) / 8765 | src/astrophoto_new | src/frontend_new → js_new | .artifact/dev-home/.astrophoto |
| 自动化验证 | 显式选择空闲测试端口 | 按需注入夹具 | 对应测试构建 | .artifact/tests/e2e/ 下各次独立目录 |

原 ComfyUI 从 custom_nodes 加载[扩展根入口](../__init__.py)。入口调用 astrophoto_new.host.extension.load_extension，WEB_DIRECTORY 固定为 ./js_new。无需 ASTROPHOTO_FRONTEND 或额外扩展副本。未迁移的节点和业务暂不可用。Probe 仅供隔离测试。

[启动脚本](../scripts/start_astrophoto_dev_host.ps1)直接运行原宿主 main.py，沿用宿主自身的工作目录、用户配置及模型路径。脚本只为子进程设置扩展数据根和 MCP 端口，不建立第二个宿主、复制 Python 包或生成额外的宿主重定向日志。

## 日常开发启动

### 1. 终端一启动前端监听

如果当前工作树已有 `watch` 进程，直接复用。否则在扩展仓库根目录运行以下命令。

```powershell
pnpm -C src/frontend_new watch
```

等待首次构建成功，保持终端运行。Vite 会持续将前端变更写入 `js_new/`，页面由 ComfyUI 宿主提供。

### 2. 终端二启动 ComfyUI 宿主

已有对应实例时直接复用。首次启动或依赖变化时按[环境初始化](#环境初始化)将 requirements.txt 装入宿主解释器。

从仓库根目录启动新版。以下按当前 CPU 环境演示，具备合适 GPU 环境时可以省略 -Cpu。

```powershell
.\scripts\start_astrophoto_dev_host.ps1 -Cpu
```

脚本默认使用宿主 `.venv`，设置子进程的数据根与 MCP 端口。显式 `-McpPort` 优先，其次是已有 `ASTROPHOTO_MCP_PORT`，最后使用 [Python 配置](backend/config.md)的默认值。仅在用户指定其他端口时传入 `-Port` 或 `-McpPort`。脚本仍在启动前拒绝端口冲突，启动后发生的 MCP 绑定失败由监听器独立处理。

### 3. 打开开发页面

打开 [8188](http://127.0.0.1:8188/)，进入 AstroPhoto 侧栏，按[本机前端预览](#本机前端预览)核对。未迁移能力显示不可用，不通过旧后端补齐。

### 4. 修改后如何生效

| 修改内容 | 生效方式 |
| --- | --- |
| Vue、TypeScript、CSS、前端界面翻译 | 复用当前工作树的 `watch`，构建成功后刷新浏览器，不重启 ComfyUI |
| 后端运行时代码、节点注册或宿主启动配置 | 需要重新加载才能生效时，重启对应宿主并刷新页面 |
| 节点或分组翻译 | 运行 `uv run python -m scripts.node_locales`，重启宿主后刷新页面 |
| 宿主运行依赖 | 在宿主环境安装更新后重启宿主 |

## 常用命令

| 目的 | 命令 |
| --- | --- |
| 检查 Python 锁文件 | `uv lock --check` |
| Python 静态检查 | `uv run ruff check src tests_new scripts __init__.py` |
| 公共 Python 测试 | `uv run pytest` |
| 单个 Software 测试 | `uv run pytest src/astrophoto_software/basic_nodes/tests` |
| 前端监听与单次构建 | `pnpm -C src/frontend_new watch` 或 `pnpm -C src/frontend_new build` |
| 前端检查与测试 | 见[新版验证环境](testing.md#新版前端测试环境)及[工程命令速查](../src/frontend_new/README.md#4-命令速查) |

### 测试分层与验证责任

先按[测试所有权](testing.md#测试所有权)选择目录，再按验证目标选择用例。根目录 `uv run pytest` 的收集范围由 `testpaths` 决定，不包含各 Software 的独立测试、前端或真实宿主脚本。完整命令与 CI 范围见[测试规范](testing.md#运行与验证)。

## 宿主验证

### 本机前端预览

核对 8188 进程实际加载 `astrophoto_new` 及常规 `js_new/` 产物，比较宿主返回的 JS、CSS 与本次构建。仅端口、页面标题或连接弹窗正常均不足以证明接入。

在同源工作台通过宿主 API 读取 `/astrophoto/v1/status`，携带 `X-AstroPhoto-Local: 1`。核对 `runtime_id`、存储状态、就绪时的 `storage.instance_id` 与独立根身份。按[接口契约](api/README.md)携带当前运行时身份读取 MCP 详情，核对运行时实际地址。根路径由启动环境核实，不要求状态响应公开本地路径。

日常预览无需运行浏览器回归。需要自动化验证时，按[真实宿主验证](testing.md#真实宿主验证)选择隔离环境。启动、排空和原生退出限制见[运行时指南](backend/runtime.md)。仅要求重启时遵守[重启规则](../AGENTS.md#开发环境与操作授权)。

### 数据根

新版 [AppSettings](../src/astrophoto_new/core/config/app.py) 默认使用 `~/.astrophoto/`。`ASTROPHOTO_DATA_HOME` 直接指定最终根，不重复追加 `.astrophoto`。隔离测试不得复用开发根。

## 开发产物管理

按[首版开发规则](../AGENTS.md#历史兼容与设计替换)，当场清理针对的是旧代码、旧实现及任何历史开发版本的兼容逻辑。获准实施时发现遗漏，无论是显式版本判断，还是通过字段、目录、表结构或失败回退隐式兼容，都在授权范围内当场移除，沿调用链同步清理专属测试和文档。不得借此扩大到无关修改。只读任务只报告。确认开发结构替换且需重建时，核对当前实例及路径，停对应宿主并确认锁已释放，移除旧开发根后启动当前入口。已有可用新根则只移除旧副本，不建立带版本号的根、备份或迁移流程。

仓库根目录的 `.artifact/` 只存可丢弃数据，按需建目录，不提交 Git，不进入发行包。清空它会删除本地开发库、设备、项目和受管素材副本。普通重启保留这些数据。清理前核对实例和路径，不沿链接删除外部内容，详见[开发环境与操作授权](../AGENTS.md#开发环境与操作授权)。

| 相对路径 | 内容 | 清理时机 |
| --- | --- | --- |
| `dev-home/` | 仅存放扩展数据根 `.astrophoto/` 和同级 `.astrophoto.lock` | 主动重置时先停用对应宿主 |
| `tests/integration/<运行编号>/`、`tests/e2e/<运行编号>/` | 跨进程使用的隔离数据根、输入与输出 | 测试结束后释放资源，只清理本轮目录 |
| `benchmark/datasets/`、`benchmark/reports/` | 合成数据集和[产品性能实验](../benchmark/README.md)结果 | 实验结束后按需清理 |
| `reports/coverage/`、`reports/performance/` | 覆盖率及需要留存的测试套件耗时报告 | 按需覆盖或删除 |
| `reports/host/`、`reports/screenshots/` | 宿主验证报告及配套截图、独立截图 | 核对结果后按需删除 |
| `temp/` | 一次性脚本、补丁、临时响应和验证用 ZIP | 任务结束时清理本次文件 |

正式发行 ZIP 放入 `dist/`。固定测试样本随所属测试维护，外部原始素材保留在原位置。无需预建目录或运行定时清理服务。

## 新增或修改功能

### 交付流程

默认由[主 Chat](../AGENTS.md#主-chat-与业务交付)按用户能完成的操作组织批次，统一协调设计、实现、验证和交付。用户决定关键业务取舍和最终体验验收。各阶段均遵守[操作授权](../AGENTS.md#沟通与协作)，设计完成不自动授权实施。下表用于说明实际进度，小范围修改可合并步骤。

以设备组合调序为例，沿“保存顺序 → 持久化 → 另一入口回读”核对规则、存储和协议。复用已核实的评审结论和源码定位。跨端契约未定、出现不可逆操作或用户要求分步时，单列需要决定的部分。

批次结束按[影响范围](testing.md#选择验证范围)汇总检查。当前 Feature 已有证据时引用其位置，补记新增结果与缺口。分析耗时时分开看实现、等待、测试、构建和宿主启动，有计时才比较耗时，不能把各轮通过数相加当成独立用例数或耗时依据。

| 阶段 | 完成条件 |
|---|---|
| 设计就绪（Design Ready） | 按[产品原则](product.md)明确场景、范围、关键选择和可观察结果，说明哪些行为必须保持 |
| 可开始实施（Implementation Ready） | 明确依赖、目标工程、负责人和验证入口。涉及跨端时已对齐[公共契约](contracts.md)，标出尚未接入的依赖 |
| 已实现（Implemented） | 授权范围内的业务逻辑、消费者和相关测试已完成，已清理被替换的路径，列明尚未运行的检查 |
| 已接入 | 目标消费者实际使用本次实现，用户可见功能已进入 8188 完整工作台。注明尚未提供的能力 |
| 已验证（Verified） | 已在声明的环境中验证目标行为，说明用例范围和未覆盖部分 |
| 已联调 | 在同一真实实例上核对调用链与最终结果，记录身份、操作和证据。单端模拟结果只作为局部证据 |
| 已验收（Accepted） | 需要用户判断的视觉、交互与实际操作已由用户确认，其他验收条件有对应证据 |
| 已接受限制 | 记录未覆盖场景、实际影响、用户决定与需要重新评估的条件。该结论不等于对应技术能力已经实现 |

前后端依据同一份[跨端契约](contracts.md)和样例开发。某端使用模拟依赖时，只记录已验证的局部结果。依赖可用后按[跨阶段验收](testing.md#跨阶段验收)补测。

### 按变化更新文档

普通修复恢复已约定的行为且说明仍准确时，只改实现和必要测试。发现说明过时或用户要求留痕时，更新对应位置。多处受影响时，事实只写一次，其余页面引用。

| 发生变化 | 更新位置 |
|---|---|
| 业务规则、阶段决定或验收结果 | 当前 Feature 对应专题或验收页。现行产品行为变化时同步受影响的使用说明 |
| 共享字段、错误语义、接口约定 | [跨端契约](contracts.md)或对应[接口参考](api/README.md) |
| 架构、模块职责或工程操作 | 对应开发指南 |
| 长期协作原则或可复用操作流程 | 原则写入 AGENTS.md，专项流程写入对应 Skill，遵守各自修改授权 |

### 复用技术验证

接入已有能力前，核对原验证覆盖的依赖版本、配置、调用入口和失败边界。例如新增 MCP 领域可沿用已验证的渐进发现机制，重点验证新领域的可见性、参数和执行结果。已有技术结论不能替代本批业务验收。

引入新依赖、重大升级、使用原验证未覆盖的能力或实际行为与结论不符时，针对差异做最小验证。证据不足时标明缺口，获准后补证。记录适用条件与结果，不按模块重跑整套实验。

### 契约与分工

1. **确定最小契约。** 从本批用户操作和完成条件倒推，按需明确输入输出样例、共享类型与函数签名、身份与权限、写入归属、失败后保留的状态和回读方式。已有声明、[跨端契约](contracts.md)和验收编号直接引用。缺口可以在会话或现有计划写清，无须另建文档、空接口或占位实现。
2. **找出先后关系。** 先处理会阻塞其他工作的决定。依赖同一稳定约定且修改范围互不重叠的工作可以并行。依赖仍在变化或频繁共同修改一个文件时，由一人串行处理。上游变化只通知受影响的执行者并更新对应契约，其他独立工作继续。
3. **按需分工。** 默认由主 Chat 执行。获准委派后，局部改动通常无需拆分，中型业务可用 1～2 名助手，大型跨端任务可用 2～3 名，跨领域且确有独立工作时再考虑 3～5 名。人数仅供估算，受用户授权、可独立交付的工作数及协调成本限制。
4. **明确写入边界。** 每项说明目标、依赖、可写及禁止修改的范围、对应测试、完成条件和可执行的检查。实现者同时维护测试。共享 Schema、注册入口、配置、锁文件和夹具各指定一名修改者，其他人提出所需变更。主 Chat 负责用户可见交互、跨端场景、文档和最终装配。
5. **先整合再验证。** 各项交付说明已改文件、契约差异、已有证据和缺口。主 Chat 沿正式入口复核参数、返回值、提交与恢复路径，检查遗漏的消费者和重复测试。解决差异后按[影响范围](testing.md#选择验证范围)集中验证。不能用模块单测代替实际接入。

例如调序的成员顺序和版本规则确定后，持久化与查询测试、HTTP/MCP 映射与契约测试可分别推进。主 Chat 负责编辑及冲突反馈，最后核对保存后另一入口的顺序和过期写入是否保留草稿。

### 按范围查阅

| 变更 | 先查阅 |
| --- | --- |
| 模块职责与依赖方向 | [后端架构](backend/architecture.md) · [前端架构](frontend/architecture.md) |
| 后端装配、存储、错误和日志 | [后端开发指南](backend/README.md) |
| 设备与组合业务 | [设备管理](modules/equipment.md) |
| Software、算法和控件 | [Software 开发指南](modules/software.md) |
| 前端交互与界面 | [前端开发指南](frontend/README.md) · [视觉与交互](frontend/design.md) · [组件选型](frontend/components.md) |
| HTTP 或 MCP 契约 | [跨端契约](contracts.md) · [接口参考](api/README.md) · [MCP 模块](modules/mcp.md) |

### 节点接口

节点声明、参数选择、组件绑定和分组顺序见 [Software 开发指南](modules/software.md#节点结构)。节点或分组文案变化后运行 `uv run python -m scripts.node_locales` 同步翻译。

### 工程脚本

`scripts/` 只存放长期复用的工程工具。默认平铺，同一职责下出现多个需要共同维护的工具时再按用途分目录。直接使用 uv、pnpm、pytest 和 Ruff 已有的命令，避免重复封装。

| 脚本 | 职责与使用时机 |
| --- | --- |
| [node_locales.py](../scripts/node_locales.py) | 节点或分组变化后，按[接入流程](modules/software.md#接入流程)同步宿主翻译 |
| [release.py](../scripts/release.py) | Python 依赖变化后更新 `uv.lock`，用 `uv run python scripts/release.py sync` 同步 `requirements.txt`。构建与复核见[发行与安装](#发行与安装) |
| [start_astrophoto_dev_host.ps1](../scripts/start_astrophoto_dev_host.ps1) | 按[日常开发启动](#日常开发启动)启动 ComfyUI 并核对扩展和开发数据根 |

业务实现放在 `src/`，测试与性能实验按[验证目标](testing.md#测试与性能评估)归类。一次性排查脚本放入 `.artifact/temp/`，用完清理。不保留历史开发数据迁移脚本。

## 发行与安装

用户安装见[项目说明](../README.md)。项目版本在 [pyproject.toml](../pyproject.toml) 的 `project.version` 维护。首版发布前不随开发批次递增，运行时不读取项目元数据。发布前核对依赖、前端产物、节点翻译和[发行过滤规则](../.comfyignore)。

```powershell
uv run python scripts/release.py check
uv run python scripts/release.py registry
uv run python scripts/release.py artifacts --registry dist/registry.zip
```

[发行脚本](../scripts/release.py) 的三个检查入口各有用途。

| 命令 | 当前行为 |
| --- | --- |
| `check` | 核对项目版本格式和运行依赖，传入 `--tag` 时同时核对标签。此步不读取 ZIP。 |
| `registry` | 从 Git 已跟踪文件和未忽略的新文件中按 `.comfyignore` 筛选，在临时目录保留项目与 Comfy 元数据，打包并校验 ZIP。 |
| `artifacts --registry <路径>` | 对照工作树筛选出的文件清单报告 ZIP 中的缺件和多余文件，独立检查交付边界、必要资源、项目元数据与运行依赖。复核 CI 构件时使用对应提交的干净工作树。 |

当前 [发行过滤](../.comfyignore) 排除 `src/astrophoto_new/` 和 `js_new/`，现有构件不能证明当前工作台可独立安装。正式切换时须先对齐根入口、运行源码、前端构建、CI 与发行清单，并在干净环境验收。

目标交付内容包括扩展入口、运行源码、产品 MCP Skill、前端产物、翻译、安装元数据、许可证和 README。Software 通过[发行过滤规则](../.comfyignore)显式纳入。开发工具、测试及本地数据不随包发布。发行测试的归属见[发行验证](testing.md#发行验证)。

[发布工作流](../.github/workflows/release.yml) 在推送 `v*` 标签时调用[完整 Windows CI](testing.md#ci-与验证结果)。标签与项目版本匹配且全部检查成功后，发布作业下载同次运行的 `distributions`，复核并解压 `registry.zip`，再从暂存目录调用 Windows 环境中的 `comfy.exe` 发布。手动运行 CI 只验证和打包，不发布。发布失败时先核对 Registry 上的实际状态。

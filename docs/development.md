# 开发指南

从仓库根目录执行下列命令。首次开发先[初始化环境](#环境初始化)，已有环境直接看[日常开发启动](#日常开发启动)或[常用命令](#常用命令)。测试归属见[测试规范](testing.md)，Agent 操作授权见 [AGENTS.md](../AGENTS.md#沟通与协作)。

## 仓库布局

| 路径 | 用途 |
| --- | --- |
| [__init__.py](../__init__.py)、[host/](../src/astrophoto/host/) | ComfyUI 扩展入口、节点装配、服务启动与关闭 |
| [src/astrophoto/](../src/astrophoto/) | 旧版 Core 节点、工作流、存储、业务服务、HTTP 与 MCP |
| [src/astrophoto_software/](../src/astrophoto_software/) | 各 Software 的实现和独立测试 |
| [src/frontend/](../src/frontend/) | 旧版 Vue 与 TypeScript 源码、前端工具和测试 |
| [js/](../js/)、[locales/](../locales/) | 旧版前端产物与项目翻译资源 |
| [src/astrophoto_new/](../src/astrophoto_new/)、[tests_new/](../tests_new/) | 8188 新版后端及默认公共 Python 测试套件 |
| [src/frontend_new/](../src/frontend_new/) | 新版工作台、前端测试及构建配置，常规产物写入 `js_new/` |
| [benchmark/](../benchmark/README.md) | 按需性能评估 |
| [scripts/](../scripts/) | [工程脚本](#工程脚本) |
| [docs/](README.md)、[.github/workflows/](../.github/workflows/) | 开发文档、持续集成与发布流程 |

## 代码语言规范

前端、后端、MCP、Software 和工程脚本遵循同一约定。

- 源码目录、文件、类、类型、函数和变量用英文命名。代码注释、Python Docstring 和 TypeScript JSDoc 使用英文，说明必要的设计原因、约束或副作用。
- 日志和内部错误消息使用英文。保留错误码、请求编号、用户输入和外部系统返回的原始信息。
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

日常预览无需运行浏览器回归。需要自动化验证时，按[真实宿主验证](testing.md#真实宿主验证)选择隔离环境。 启动、排空和原生退出限制见[运行时指南](backend/runtime.md)；仅要求重启时遵守[重启规则](../AGENTS.md#开发环境与操作授权)。

### 数据根

新版 [AppSettings](../src/astrophoto_new/core/config/app.py) 默认使用 `~/.astrophoto/`。`ASTROPHOTO_DATA_HOME` 直接指定最终根，不重复追加 `.astrophoto`。隔离测试不得复用开发根。

## 开发产物管理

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

按用户能完成的操作组织工作。小范围修改可合并步骤，以下状态用于说明实际进度，无需新增状态系统。各阶段均遵守[操作授权](../AGENTS.md#沟通与协作)，设计完成不自动授权实施。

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

前后端可依据同一组样例并行开发。某端使用模拟依赖时，只记录已验证的局部结果。依赖可用后按[跨阶段验收](testing.md#跨阶段验收)补测。生效的规则和接口同步至所属文档，当前 Feature 保留选择、证据与延期项。归档按用户指令执行。

### 按范围查阅

新工程优先查阅[新版前端](frontend_new.md)和[新版后端](backend_new.md)。下表用于定位旧版宿主行为和公共模块。

| 变更 | 先查阅 |
| --- | --- |
| 模块职责与依赖方向 | [架构总览](architecture.md) |
| Software、算法和控件 | [Software 开发指南](modules/software.md) |
| 节点连线、预览、正式执行 | [工作流](modules/workflow.md) |
| 前端交互与界面 | [新版前端开发指南](frontend_new.md) · [视觉与交互](frontend/design.md) · [组件选型](frontend/components.md) |
| HTTP 或 MCP 契约 | [接口参考](api/README.md)与 [MCP 模块](modules/mcp.md) |
| 数据、错误与日志 | [存储](modules/storage.md)与[诊断](modules/diagnostics.md) |

### 节点接口

从 [astrophoto.workflow](../src/astrophoto/workflow/__init__.py) 导入声明类型。节点结构、参数选择、组件绑定和分组顺序见 [Software 开发指南](modules/software.md#节点结构)。节点或分组文案变化后运行 `uv run python -m scripts.node_locales` 同步翻译。

### 工程脚本

`scripts/` 只存放长期复用的工程工具。默认平铺，同一职责下出现多个需要共同维护的工具时再按用途分目录。直接使用 uv、pnpm、pytest 和 Ruff 已有的命令，避免重复封装。

| 脚本 | 职责与使用时机 |
| --- | --- |
| [node_locales.py](../scripts/node_locales.py) | 节点或分组变化后，按[接入流程](modules/software.md#接入流程)同步宿主翻译 |
| [release.py](../scripts/release.py) | Python 依赖变化后更新 `uv.lock`，用 `uv run python scripts/release.py sync` 同步 `requirements.txt`。构建与复核见[发行与安装](#发行与安装) |
| [start_astrophoto_dev_host.ps1](../scripts/start_astrophoto_dev_host.ps1) | 按[日常开发启动](#日常开发启动)启动 ComfyUI 并核对扩展和开发数据根 |

业务实现放在 `src/`，测试与性能实验按[验证目标](testing.md#测试与性能评估)归类。一次性排查脚本放入 `.artifact/temp/`，用完清理。不保留历史开发数据迁移脚本。

## 发行与安装

用户安装见[项目说明](../README.md)。项目版本在 [pyproject.toml](../pyproject.toml) 的 `project.version` 维护。发布前核对依赖、前端产物、节点翻译和[发行过滤规则](../.comfyignore)。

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

交付内容包括扩展入口、运行源码、产品 MCP Skill、前端产物、翻译、安装元数据、许可证和 README。Software 通过[发行过滤规则](../.comfyignore)显式纳入。开发工具、测试及本地数据不随包发布。发行测试的归属见[发行验证](testing.md#发行验证)。

[发布工作流](../.github/workflows/release.yml) 在推送 `v*` 标签时调用[完整 Windows CI](testing.md#ci-与验证结果)。标签与项目版本匹配且全部检查成功后，发布作业下载同次运行的 `distributions`，复核并解压 `registry.zip`，再从暂存目录调用 Windows 环境中的 `comfy.exe` 发布。手动运行 CI 只验证和打包，不发布。发布失败时先核对 Registry 上的实际状态。

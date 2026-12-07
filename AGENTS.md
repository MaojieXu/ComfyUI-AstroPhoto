# ComfyUI_AstroPhoto

AstroPhoto 是面向天文摄影的本地 ComfyUI 工作台，由 ComfyUI V3 扩展和内置 MCP 服务组成。修改实现前阅读[架构总览](docs/architecture/overview.md)。编辑文档时遵循[文档权责与索引](docs/README.md)。

## 适用范围与证据

以用户最新明确决定和已确认需求为设计依据。源码呈现实际行为，测试只证明覆盖范围。发现冲突时核实依据与实现，记录尚未确认的契约。历史报告、归档 Feature 和旧测试不会自动成为现行设计。

## Repository layout

```text
__init__.py              ComfyUI V3 扩展入口
astrophoto/              宿主装配、业务 API、素材、设备与持久化
nodes/                   节点注册与通用科学数据节点
extension/               前端构建入口和处理 Bundle
  siril/                 Siril 适配、处理节点、路由和预览界面
frontend/                Vue 前端源码、浏览器测试和构建配置
js/                      ComfyUI 加载的前端构建产物
locales/                 随扩展发布的界面和节点翻译
mcp/                     内置 MCP 服务和协议测试
  src/astrophoto_mcp/    CLI、工具与公开 API 客户端
tests/                   节点、后端、集成与打包验证
scripts/                 发行、安装验证与工程脚本
docs/                    产品、架构、领域和开发文档
.agents/                 开发 Skill、Feature 与归档
```

子目录和组件入口见[详细仓库布局](docs/development/setup-and-testing.md#仓库布局)。

## Commands

以下命令从 AstroPhoto 仓库根目录执行。

```sh
uv sync --frozen                                           # 同步独立 Python 开发环境
pnpm -C frontend install --frozen-lockfile                  # 安装前端依赖
pnpm -C frontend build                                     # 构建一次宿主前端产物
pnpm -C frontend watch                                     # 开发时持续构建前端产物
uv run pytest tests/nodes tests/backend                    # 节点与后端单元测试
uv run pytest -c mcp/pyproject.toml mcp/tests                # MCP 测试
uv run pytest tests/integration -m "not host"               # 不依赖真实宿主的集成测试
pnpm -C frontend typecheck                                 # 检查前端类型
pnpm -C frontend lint                                      # 检查前端和扩展代码
uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py  # Python 静态检查
uv run pytest tests/packaging/test_document_navigation.py  # 检查文档链接和入口
```

首次准备和启动 ComfyUI 见[开发宿主初始化与启动](docs/development/setup-and-testing.md#开发宿主初始化与启动)。隔离预览、真实宿主测试和发行检查见[开发与验证](docs/development/setup-and-testing.md)。

## 工程与数据约束

- 开发期按最新获准设计彻底替换旧实现，同步调用方、测试、配置和文档。禁止为历史版本保留兼容层、旧适配器、降级或双轨逻辑及 Schema 迁移。直接更新 Schema 和初始化，只在明确隔离的开发或测试数据根重建数据。[数据根搬迁](docs/domains/storage.md)遵循现行存储契约。
- 实现前核对现有代码、已有依赖、标准库、宿主原生能力和成熟方案。已有方案满足要求时直接复用。新增依赖需查官方文档确认适用性和维护状态，自研需有明确的技术理由。
- 复用 ComfyUI 的工作流、画布、节点注册、执行及模型路径管理。持久化由扩展业务服务管理，V3 `on_load` 注册路由并装配生命周期；用户打开 AstroPhoto 面板后由前端调用开库 API，后端负责初始化存储。模块导入和节点执行不得初始化存储。MCP 仅使用宿主和扩展的公开接口，禁止访问宿主内部实现或扩展业务库。
- 科学处理节点遵循[文件路径契约](docs/domains/workflow.md)。调用外部软件时，由适配器验证路径、操作和参数，禁止执行 Agent 提供的任意 shell 命令。
- 在信任边界解析输入，由领域层维护业务规则，持久层保障一致性。保留独立的安全、并发、算法与可变资源校验。禁止重复校验、无依据兜底、吞异常和无意义包装。只有具备上下文和恢复能力的所有者才补偿或重试。其余层传播错误并清理自己持有的资源。操作已提交但回执不明时，先查原目标的状态。 [架构职责](docs/architecture/ownership.md)

## 协作与授权

Feature 的生命周期按全局 `feature-lifespan` skill 管理。修改前搜索 `.agents/features/` 中相关记录，包括历史归档；历史记录不自动成为现行设计。

### 用户可见前端改动

涉及节点、侧栏、控件、文案、状态反馈或其他可见交互与布局时，由主 Agent 按 [comfy-frontend](.agents/skills/comfy-frontend/SKILL.md) 负责设计、实施及复核。前端设计和 UI/UX 判断不得委派。用户明确确认具体方案后才修改业务代码，获准方案实质变化时重新确认。真实宿主界面由用户自行预览，未获用户确认的界面不得标记为已验收。

## 验证与交付

- 本地开发和预览默认使用 `8188` 端口；除非开发者明确指定其他端口，否则始终使用 `8188`。端口已被占用可能是并行开发，核对并复用或按本节重启目标宿主，不因占用自动切换端口。
- Python 开发和测试使用独立 uv workspace。ComfyUI 使用独立宿主环境，只安装宿主及扩展的运行依赖，禁止向宿主同步整个 workspace。
- 按变化和风险运行相关验证，区分源码检查、模拟环境、真实宿主和用户预览。记录未覆盖范围。
- 修改后端代码后，核对目标本地测试宿主的进程、端口与数据根，随后直接重启。当前工作流属于测试数据，未保存的草稿可直接丢弃，保存工作流和用户确认均无需作为重启前置条件。重启后验证服务已恢复，并确认后端变更已加载。
- 长期契约变化时同步权威文档、实现、调用方和测试。单次执行记录、临时待办和阶段证据留在相应 Feature。

## 按任务读取

从[文档索引](docs/README.md#按任务加载)选取直接相关的权威页。新增或修改功能先按[开发入口与标准化检查](docs/development/standardization.md)定位入口、跨边界规则和验收门禁。接入节点读[节点开发](.agents/skills/node-develop/SKILL.md)，涉及 MCP 工具读 [MCP 开发](.agents/skills/mcp-develop/SKILL.md)，涉及宿主接口时读 [ComfyUI 参考](.agents/skills/comfyui/SKILL.md)。

<!-- CODEGRAPH_START -->
### CodeGraph

存在 `.codegraph/` 时，查代码符号、调用链与依赖优先使用 `codegraph_explore`，也可运行 `codegraph explore "<符号或问题>"`，修改前核对工作树。搜索文档和具体文本可用 `rg`。没有索引时跳过，由用户决定是否建立。
<!-- CODEGRAPH_END -->

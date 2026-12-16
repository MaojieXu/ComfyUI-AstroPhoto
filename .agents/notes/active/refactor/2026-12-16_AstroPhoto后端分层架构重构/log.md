# AstroPhoto 后端分层架构重构

## 当前状态

- 2026-12-16，活动中。已完成工程步骤 01–03，清理旧基准、重构发行校验、统一宿主与翻译的 Software 清单。未发布或提交。
- 重构基线为 `codex/remaining-docs` 的备份提交 `3bd816aa`。基础节点启停、测试规范和 notes 清理已包含在基线中。实施前重新核对差异。
- 工程步骤 06 已提前完成目录规范与本地清理。按用户授权停止 8188、8765 并清空整个 .artifact/，保留空目录。核对 Git 与发行过滤规则，未重启或执行 S10 的隔离重建验证。其余重构待授权。

## 需求背景

用户希望解决 `src/astrophoto/` 中业务、数据访问、通信和运行管理混放的问题，通过真实项目学习 FastAPI 常见的请求处理流程，并为未来记忆系统留出自然接入位置。

当前设备的字段规则位于 `core/equipment_fields.py`，ORM 位于 `database/equipment_models.py`，路由、模型、查询、写入与事务分散在 `equipment/`。HTTP 和 MCP 各有入口。删除设备还涉及光学组合、素材和分类引用，单纯把整个目录移到数据库下会让数据层承担业务编排。

类似问题还有根目录的 `change_log.py`、平铺的存储管理文件、分散在宿主与 MCP 中的服务装配。先查调用关系，再决定移动、合并或保留。

## 当前需求

1. **R1 分层。** 用户选择改良方案 A。按 HTTP、数据契约、业务服务、数据访问和 ORM 组织代码，能从入口追踪到事务和结果。
2. **R2 双入口。** 保留 ComfyUI 的 aiohttp 服务。前端 HTTP 与 MCP 共用业务能力，MCP 通过宿主公开服务访问业务。保持各自的参数、鉴权和错误语义。
3. **R3 数据一致性。** 数据库集中维护模型和查询写入。业务服务定义事务范围。文件、缓存和工作流资源仍有明确的释放及故障恢复责任。
4. **R4 宿主及 Software。** 保持 ComfyUI V3 注册、画布、队列、预览与软件启停行为。具体 Software 的算法、环境、前端和测试归属不变。
5. **R5 简化。** 删除被替代的旧路径、重复转发、过时测试和文档引用。不为开发期结构增加兼容层。保留现行业务校验及真实故障恢复。
6. **R6 扩展性。** 用户计划后续增加 Memory。本轮仅说明接入方式，不建立空目录、表、接口、向量索引或新服务。
7. **R7 测试归属。** 用户确认保留仓库根目录 `tests/`，按模块优先、层级次之组织新增测试。仅更新本计划，未授权迁移已有用例。
8. **R8 工程工具。** 公共性能评估与正确性测试分开。工程工具调用产品入口，业务运行不依赖仓库工程目录。
9. **R9 自动化。** 将常规 CI 和发布流程统一到 Windows，保留 Python 支持矩阵和独立 Software 验证。CD 复用已验证的唯一发行构件。
10. **R10 开发数据。** 隔离日常开发、自动化测试和性能实验。可丢弃数据不进入 Git 或发行包，清空后能从干净仓库重建所需环境。

## 方案与决策

### 选择依据

- 目录候选包括 A 技术分层、B 业务领域集中、C 基础设施与协议分区、D 浅目录分层。用户基于后端学习目标选择 A，接受同一业务改动可能跨越多个技术目录。
- HTTP 候选包括保留 aiohttp、独立启动 FastAPI、增加可选 FastAPI 入口。沿用宿主服务，学习路由、依赖提供、校验、异常映射和生命周期。此方案不直接提供 FastAPI 的 Depends、ASGI 中间件或自动 OpenAPI。
- 以下为目标草图。按实际职责建立文件，小模块可用单文件。只有多个调用方确实需要共享逻辑时才提取公共实现。

### 目标目录

```text
src/astrophoto/
├── __init__.py
├── app.py                         # 业务服务装配与资源所有权
├── core/
│   ├── config.py
│   ├── errors.py
│   ├── error_catalog.py
│   ├── logging/                    # 启动、运行与事务事件日志
│   ├── clock.py
│   └── paths.py
├── api/
│   ├── router.py
│   ├── dependencies.py
│   ├── middleware/                 # 鉴权、请求日志、异常映射
│   └── routes/                     # equipment、assets、projects、storage、software 等
├── schemas/                        # 设备、素材、项目、软件等输入输出模型
├── services/
│   ├── equipment/                  # devices、trains、rules、impact
│   ├── assets/
│   ├── imports/
│   ├── catalog/
│   ├── projects/
│   ├── software/
│   └── diagnostics/
├── database/
│   ├── manager.py
│   ├── session.py                  # 仅在与 manager 可独立划分时提取
│   ├── models/                     # Base、equipment、library、catalog 等
│   └── repositories/               # 按业务组织查询、关联和写入
├── storage/
│   ├── workspace/
│   ├── cache/
│   └── recovery/
├── mcp/
│   ├── server.py
│   ├── tools/
│   ├── protocol/
│   ├── runtime/
│   └── skills/
├── workflow/
│   ├── nodes/                      # Core 节点
│   ├── registry.py
│   ├── components.py
│   ├── execution/
│   ├── preview/
│   └── canvas/
└── host/                           # extension、bootstrap、events、queue、宿主适配
```

### 测试目录与源码对应关系（已确认）

根 `tests/` 复用仓库级 Python 配置，既覆盖 `src/astrophoto/`，也负责公共宿主适配、跨模块流程和发行边界。保留源码与测试分离的布局，避免将项目级测试放进运行包。当前无需把后端拆成带有第二份工程配置的独立子工程。

以下为新增用例的目标落点，按需建目录。现有 `tests/integration/` 保留原位并继续按当前配置运行。

```text
tests/
├── backend/
│   ├── unit/           # services/、database/、storage/、core/
│   ├── integration/    # api/、database/、storage/
│   └── contract/api/
├── mcp/                # unit/、integration/、contract/
├── nodes/              # unit/、integration/，仅公共框架与 Core
├── host/               # 公共宿主适配
├── packaging/          # 独立构件和通用打包流程
├── e2e/                # 不涉及具体 Software 的公共跨模块流程
├── assets/
├── support/
└── conftest.py
```

以设备管理为例，按验证目标选择测试位置，不要求每个源码文件对应一套测试。

| 目标源码（相对 src/astrophoto/） | 测试路径示例 | 验证重点 |
| --- | --- | --- |
| `services/equipment/devices.py` | `tests/backend/unit/services/test_equipment.py` | 设备业务规则 |
| `database/repositories/equipment/` | `tests/backend/integration/database/test_equipment.py` | 真实 SQLite 读写及回滚 |
| `api/routes/equipment.py` | `tests/backend/contract/api/test_equipment.py` | 状态码、响应字段及错误语义 |
| `mcp/tools/equipment.py` | `tests/mcp/integration/test_equipment.py` | 通过客户端调用工具并回读结果 |

公共前端测试留在 `src/frontend/tests/`。凡依赖具体 Software 的用例、夹具和样本，全部归 `src/astrophoto_software/<软件名>/tests/`，包括前端、MCP、宿主、发行及跨模块端到端验证。根目录测试不得直接或间接加载具体 Software。

### 工程目录与依赖方向（已确认，待实施）

工程目录保留在仓库根。工作流负责调度，工程工具调用正式注册入口及业务能力。产品运行代码不得导入工程脚本、基准或测试工具，也不得要求仓库已有开发数据。下列目录按实际用途创建，不预建空目录。

#### 公共性能评估

现有 `benchmark/README.md` 包含仓库中不存在的 Pi 检查命令。`performance/preview_half.py` 导入缺失的 `preview.file_cache.input_frame`，`preview_common.py` 引用当前 `frames.py` 未提供的 `write_linear_fits`。先移除失效入口和说明，不为旧实验恢复业务接口。需要优化时再通过当前生产路径建立基准。

| 目标目录 | 评估对象 |
| --- | --- |
| `benchmark/preview/` | FITS 解码、缩放、拉伸、PNG 编码，分开测量首次预览与缓存命中 |
| `benchmark/storage/` | 批量导入、文件复制及磁盘吞吐 |
| `benchmark/database/` | SQLite 批量写入、分页查询和索引效果 |
| `benchmark/workflow/` | 调度、批处理和线程池并发 |
| `benchmark/mcp/` | 有实际瓶颈时测量工具调用、序列化和并发延迟 |
| `benchmark/support/` | 多个实验共用的数据生成和指标采集 |

正确性断言留在所属测试中。性能比较先核对输出一致性，再记录提交、硬件、依赖、输入规模、缓存状态、重复次数和统计口径。例如固定一批 FITS，分别用单线程和 2、4、8 个工作线程导入，比较总耗时、吞吐、CPU 和峰值内存，记录失败与资源释放情况。并发数是实验变量，不预设最佳值。

公共基准不依赖具体 Software。涉及某个软件的算法、节点或环境时，实验、夹具和压力脚本全部归 `src/astrophoto_software/<软件名>/tests/performance/`，独立按需执行。

#### 工程脚本

`scripts/` 保留扁平结构，只收长期复用的工程工具。直接使用 uv、pnpm、pytest 和 Ruff 的现有命令。一次性排查、业务实现、测试、性能实验及历史迁移不放入此目录。

| 脚本 | 当前依赖与调整目标 |
| --- | --- |
| `release.py` | 保留依赖同步与打包。减少对路由、MCP 和工作流内部文件名的逐项硬编码。按交付范围校验 ZIP 内容、入口、依赖和资源，验证解包后可独立加载，仍须发现漏包和开发文件混入。 |
| `node_locales.py` | 与宿主共用 `software/bundles.py` 的 get_software_bundles()。各软件通过 category_labels 提供有序双语分类，Core 独立合并，翻译不依赖运行时启停。 |
| `start_astrophoto_dev_host.ps1` | 保留宿主路径、解释器和设备选项，仅为宿主子进程设置开发数据根。 |

#### 发行校验重构（工程步骤 02，P0，已实施）

目标是让设备、数据库、路由和工作流内部文件可以移动或改名。只要交付契约不变，发行脚本和通用打包测试就无需同步编辑文件名。

1. **发行范围。** 复用 `registry_files(root)` 和 `.comfyignore` 选择源文件。保留 Software 显式纳入规则，当前仅纳入 Basic Nodes。核对配置即可，无需为本步骤调整软件选择方式。
2. **清单核对。** 在 `scripts/release.py` 中移除业务模块清单、路径拼接和通过 Core 节点实现反推文件名的逻辑。构建时以同一源码根生成预期清单，复核下载的 ZIP 时使用同一提交的干净工作树。分别报告缺失和多余的文件，避免校验传入其他源码根时误读默认仓库。
3. **独立交付检查。** 即使过滤后的清单与 ZIP 相同，也要拒绝缺少必要资源或混入开发数据的构件。保留根入口、项目元数据、依赖文件、许可证、README、`js/main.js`、`js/assets/main.css`、英中文案和中文节点词条。核对运行源码、产品 MCP Skill 与唯一 JS 入口。保留路径、符号链接、测试、缓存、数据库和日志等边界检查。清单相等无法发现过滤规则误排的代码，另用隔离加载验证关键入口。
4. **依赖与版本。** 以源码 `pyproject.toml` 的项目版本和运行依赖为准，分别核对包内项目声明和 `requirements.txt`，删除 `fastmcp==` 字符串判断。暂存时仍裁剪开发配置，无需逐字节比较两份 TOML。保留标签检查以及 sync、check、registry、artifacts 的现有参数和调用方式。
5. **通用测试。** 在 `tests/packaging/test_contents.py` 用独立样本替换对真实 Software 的间接依赖。将逐个删除工作流文件的参数化测试与重复的节点文件清单断言合并为通用缺件验证。保留本地数据排除、非法内容拒绝、公共 HTTP 加载与前端代理前缀验证。具体 Software 的发行验证留在各自测试目录。

验收补充到 S8。移动样本中的业务模块并更新调用方后应能打包。分别删除普通运行文件、误过滤必要资源、混入开发文件、同时篡改包内两份依赖声明，均应失败并指出差异。正常包解压后应能在不借用工作树源码的环境中加载公共入口。本步骤不调整 CI/CD 或产品源码。

#### Windows CI 与发布

工程步骤 07 已完成本地配置。`ci.yml` 和 `release.yml` 所有实际执行作业均使用 `windows-latest` 与 PowerShell。发布前调用同一份 CI。
S9 本地验证通过。Windows、Python 3.13 下公共测试 1579 项、Basic Nodes 141 项通过。Node 26.8.2 下前端 465 项通过，重复构建哈希一致。actionlint、Ruff、类型检查、Lint、代理与构建检查通过，Registry ZIP 复核 303 个文件。未推送或发布，远端矩阵、构件交接和发布环境仍待验证。

CI 由推送 main、拉取请求、手动触发或发布工作流调用。各检查通过后才执行打包。

| 作业 | Python | 责任 |
| --- | --- | --- |
| quality | 3.13 | Ruff、锁文件和工程配置检查 |
| backend | 3.12、3.13、3.14 | 公共框架、Core、数据库、HTTP、MCP 的单元、集成与契约验证。保留运行依赖安装、一致性与科学计算包导入检查，避免开发依赖掩盖漏包。 |
| frontend | 无需 Python | 类型检查、Lint、Vitest、Chromium 组件测试、构建、代理和已提交的 js 产物一致性 |
| software | 3.12、3.13、3.14 | 按目录逐个运行各 Software 的常规 Python 测试，与根测试隔离。前端用例沿用 Vitest 收集，避免重复运行。 |
| packaging | 3.13 | 标签与版本检查，生成、校验并上传唯一的 `dist/registry.zip`。通用发行边界测试使用独立样本，随 backend 矩阵运行。 |

检出前通过 Git 环境配置启用长路径。PowerShell 显式发现 Software 测试目录，逐个检查退出码。pnpm 版本取自前端 package.json。
Vue 生产构建用组件源码计算 scoped 样式标识，换行差异会改变构建产物。用户确认沿用宿主的仓库级 LF 规范，覆盖全部文本文件，取消归档、Skill 和批处理文件的换行例外。保留原缩进规则，未批量改写或暂存已有文件。详见[文本文件格式](../../../../../docs/development.md#文本文件格式)。

真实宿主 E2E、大型 FITS、性能实验、压力负载和外部模型调用按需独立执行。常规 CI 不增加文档管理测试。推送 `v*` 标签时 CD 调用完整 CI，成功后下载同次运行的构件，复核、解压并从暂存目录发布，不重新构建。

#### 本地数据与产物

当前开发宿主使用 `.artifact/dev-home/.astrophoto/`。整个 `.artifact/` 已由 Git 和 Registry 排除。按下表约定落点，不新增数据管理服务、注册表或清理守护进程。

| 相对 `.artifact/` 的路径 | 用途与清理 |
| --- | --- |
| `dev-home/` | 日常开发宿主数据。普通重启保留，核实实例后可按需重建。 |
| `tests/integration/`、`tests/e2e/` | 隔离宿主和多进程共享数据。每次使用独立目录，结束后释放资源并清理本次数据。普通测试优先使用 tmp_path 或 TemporaryDirectory。 |
| `benchmark/datasets/`、`benchmark/reports/` | 可重建的大型样本和实验结果，按需清理。 |
| `reports/` | coverage、performance、host 和 screenshots 按需存放覆盖率、测试耗时、宿主报告和截图。慢测试使用 pytest --durations，已移除独立统计脚本。 |
| `temp/` | 临时脚本和排查文件用完清理。 |

固定小样本留在所属测试目录。外部原始素材不随开发数据清理。发行 ZIP、正式前端产物、翻译和虚拟环境分别位于 `dist/`、`js/`、`locales/`、`.venv/`。Feature 仅保留 Markdown 需求、决策、复现方法和必要结论。

### 请求与资源流转

```text
前端 → aiohttp → 鉴权、请求编号、路由与 Pydantic 校验 ─┐
Agent → MCP 工具 → 协议校验 → 宿主公开服务适配 ───────┤
                                                    ↓
                                         Service 业务判断与事务
                                            ├─ Repository → ORM → SQLite
                                            └─ Storage → 工作区、文件、缓存
提交成功 → 变更事件 → HTTP 响应或 MCP 结果
校验失败 → 入口返回可定位错误
事务失败 → 回滚、释放资源 → 协议错误映射
```

- Host 负责宿主装配和卸载。应用运行时持有业务服务，按请求取得可用存储和会话。复用现有 RouteSpec、dispatch 与上下文管理器，不自建依赖注入框架。
- 请求体大小、鉴权、错误响应及请求日志属于协议边界。只对扩展路由生效，避免影响其他 ComfyUI 插件。HTTP 状态码留在 HTTP 层，MCP 工具参数与结果适配留在 MCP。
- Service 按用例开启读写事务，将同一个 session 传给涉及的 Repository。Repository 不单独提交，不依赖路由、MCP 或宿主。ORM 维护表、索引、触发器和约束。
- 文件写入与数据库提交并非同一原子操作。沿用当前导入和发布的临时文件、失败清理及恢复逻辑。调用方取消时等待实际工作结束再释放其资源。
- 工作流仍由 ComfyUI 校验、排队和执行。共享 PreviewService 负责预览。公共启停检查在执行及预览前生效，保留忙碌拒绝、状态持久化和独立输出分支校验。

### 设备作为首个完整用例

现有入口见 `src/astrophoto/equipment/devices/routes.py`、`src/astrophoto/mcp/tools/equipment.py` 和 `src/astrophoto/host/services/equipment.py`。业务依据为 `src/astrophoto/equipment/devices/service.py`。

1. 创建设备。HTTP 走 `POST /astrophoto/v1/equipment`，MCP 走 `equipment_create`。各入口转换参数后调用同一创建设备操作。写事务内检查名称冲突，创建并回读详情，提交成功后 HTTP 返回 201，MCP 返回可供后续操作使用的记录。
2. 重名或字段不合法时保留字段级错误，不产生重复行。数据库约束冲突与业务校验结果按现有协议映射。
3. 删除设备。先读取删除影响，再校验确认凭据。解除光学组合、分类、素材库引用并删除设备，共用一次事务。凭据失效或任何一步失败时不留下部分解绑，不发送成功事件。
4. 学习示例中的 `EquipmentCreate(name, kind)`、`EquipmentResponse(id, name, kind)`、整数主键、名称长度 1–100、`Depends(get_session)` 仅用于说明分层。实际字段、标识类型和响应以当前契约为准。

### 未来 Memory 接入建议

- 偏好记忆记录色彩、拉伸及降噪倾向。项目记忆记录目标与进度。经验记忆关联算法组合、参数、产物及反馈。设备记忆关联设备特性与处理经验。通过引用关联现有设备和素材记录。
- 示例写入路径为 Agent → `memory_create` → MemoryService 校验内容、作用域、去重及分类 → MemoryRepository → SQLite。例句为“我不喜欢过度降噪，希望保留星云中的细节。”
- 示例检索路径为处理 NGC 7000 前调用 `memory_search`，按用户、项目、设备和相似经验筛选，供 Agent 制定方案。前端可经 HTTP 查看、编辑与删除。
- 建议后续按需增加 `api/routes/memory.py`、`schemas/memory.py`、`services/memory/`、`database/models/memory.py`、`database/repositories/memory.py` 及 `mcp/tools/memory.py`。提取、整合和检索可在服务内分工。
- 先验证 SQLite 结构化检索，再根据实际召回问题评估 FTS5、Embedding 与向量索引、混合排序。采集授权、保存期限、删除联动和检索指标留给独立 Feature 决定。

## 影响文件与实施顺序

### 工程工作与后端阶段的衔接

| 顺序 | 优先级 | 实施内容 |
| --- | --- | --- |
| 01 | P0 | 阶段 0 记录基线后清除失效 Benchmark 和过期说明。 |
| 02 | P0 | 首次移动业务模块前简化发行校验，先验证缺失运行文件仍会失败。 |
| 03 | P1 | 解除翻译生成器对具体 Software 的直接依赖，核对分组与双语产物。 |
| 04 | P0 | 按下表阶段 1–6 逐域调整实现与测试。 |
| 05 | P1 | 各入口移动时同步更新工具、调用方和接口契约，阶段 6 后集中复核。 |
| 06 | P1 | 统一开发、测试、实验和报告的输出及清理范围。 |
| 07 | P0 | 阶段 7 前完成 Windows CI/CD 迁移，核对实际运行记录。 |
| 08 | P2 | 出现具体优化需求时建立可复现基准，不阻塞常规发行。 |

### 后端业务阶段

以下映射以 `src/astrophoto/` 为共同根目录，均为拟议变更。每阶段同步更新调用方和测试，保持可导入、可启动。不保留旧包转发。

| 阶段 | 原路径 → 目标位置 | 交付及验证 |
| --- | --- | --- |
| 0 基线 | `app.py`、`host/bootstrap.py`、`api/routes.py`、`database/manager.py` | 盘点包导入、路由、工具、事务和构件清单，记录当前行为与已有失败。 |
| 1 设备 | `database/equipment_models.py` → `database/models/equipment.py`；`equipment/**/{queries,writes}.py` → `database/repositories/equipment/` | 将模型、触发器和读写操作一起核对。处理 `database/models.py` 与同名包冲突，将 Base 及公共表明确归位。验证 S1、S2。 |
| 1 设备续 | `equipment/{devices,trains}/service.py`、规则、影响分析 → `services/equipment/`；路由 → `api/routes/`；请求响应 → `schemas/equipment/` | 同步 HTTP 和 MCP 调用方。核对 `core/equipment_fields.py`、快照和分页的使用者，再决定共享位置。 |
| 2 公共 HTTP | `api/routes.py` → `api/router.py`；审查 `api/dispatch.py`、`api/security.py`、`api/errors.py`、`api/contract.py` | 提取共用依赖和真正跨路由的中间件，保留原生、流式和 WebSocket 入口差异。验证 S1、S3。 |
| 3 素材 | `assets/{library,imports,direct_imports,catalog,projects,groups}/` → 对应 services、schemas、api/routes 和 repositories；`database/{library,catalog}_models.py` → `database/models/` | 分批处理素材库、导入、分类及项目。保留 FITS 处理、组成员关系及跨记录事务。验证 S2、S4。 |
| 4 存储与诊断 | `storage/` 按工作区、缓存、恢复归组；`change_log.py`、`system/{startup_log,runlog,log_events}.py` → `core/logging/`；状态和诊断 → `services/diagnostics/` | 核对数据库提交后事件、日志脱敏、启动失败和清理顺序。验证 S3、S4。 |
| 5 工作流 | `nodes/` → `workflow/nodes/`；`software/lifecycle.py` → `services/software/`；对应接口和模型分层 | 保持节点 ID、注册顺序、双语、控件及预览。明确 `storage/node_results.py` 与 `workflow/results.py` 的所有权。验证 S5。 |
| 6 宿主与 MCP | 审查 `host/services/`、`host/mcp_runtime.py`、`mcp/{api,operations,runtime,protocol,tools}/` | 宿主保留注册和资源装配。合并已证实重复的转发，保留协议适配、权限与取消语义。验证 S1、S3、S5。 |
| 7 整体验收 | 见下方仓库级文件 | 核对导入、文档、发布包、真实宿主及双入口执行结果。验证 S6。 |

仓库级联动文件包括 `__init__.py`、`scripts/release.py`、`scripts/node_locales.py`、`.comfyignore`、`docs/architecture.md`、`docs/development.md`、`docs/testing.md`、`docs/modules/software.md`、`docs/api/http/contracts.md` 和 `docs/api/mcp/contracts.md`。按受影响范围核对，避免仅因路径重排修改前端协议或 CI。

工程工作另涉及 `benchmark/`、`scripts/` 和 `.github/workflows/{ci,release}.yml`。实施后由架构总览说明依赖边界，开发指南维护工程命令、数据落点和 CI/CD，测试规范说明基准与测试分工，Software 指南说明独立验证，基准 README 仅记录实际可运行的实验方法。沿用 AGENTS.md 的授权和清理边界。

待核实事项包括查询与投影的拆分粒度、两套分页是否语义相同、哪些宿主服务承担真实适配，以及是否值得单独提取 session 和 middleware 文件。以第一阶段调用链及测试结果决定。

## 验收场景

S8 发行部分已验证。Windows 本地运行 tests/packaging 共 44 项通过，两个改动的 Python 文件通过 Ruff。独立样本解压后验证公共 HTTP 注册与 MCP 发现。实际构件 `.artifact/release-check/registry.zip` 通过清单与元数据复核，共 302 个文件。未从该 ZIP 启动宿主。
S8 翻译部分已验证。获准运行的公共注册、翻译及打包测试 47 项、Basic Nodes 注册测试 30 项均通过，Ruff 和翻译 --check 通过。三个资源文件 SHA-256 不变。8188 重启后存储就绪，object_info 返回 7 个 Core 和 43 个基础节点，i18n 返回基础节点中英文分类。

| 场景 | 操作与通过条件 |
| --- | --- |
| S1 双入口，R1–R3 | 在隔离库从 HTTP 创建设备，经 MCP 回读同一 ID。反向验证 MCP 写入。非法字段和重复提交不产生额外记录。 |
| S2 事务，R3 | 建立设备、组合和素材引用。分别验证正常删除、失效凭据和中途写入失败。成功时引用一致解除，失败时原引用完整。 |
| S3 请求与生命周期，R2–R4 | 验证拒绝未授权请求、请求编号与错误映射，重复启动和关闭后无重复路由、残留锁或孤立服务。 |
| S4 文件，R3、R5 | 小型 FITS 导入后核对落盘内容、数据库及归属。取消或模拟发布失败，确认无错误成功回执，当前设计支持的恢复路径有效。 |
| S5 节点，R4 | 在隔离宿主核对 Core 注册、Software 启停、缓存预览、忙碌拒绝和混合工作流。前端与 MCP 可见性一致，独立输出仍可执行。 |
| S6 发行，R1–R6 | 干净环境导入构件、启动宿主、核对 MCP 工具发现、HTTP 路由注册和节点翻译。无旧路径依赖、额外 HTTP 服务或 Memory 占位实现。 |
| S7 测试归属，R7 | 按设备示例核对新增用例的路径和依赖。确认根测试不依赖具体 Software，前端和 Software 能独立验证。核对 pytest、Vitest 和 CI 实际收集范围，特别检查 host 与 e2e 的显式运行入口。 |
| S8 工具与基准，R8 | 调整模块路径后，节点翻译仍对应真实注册结果，HTTP 与 MCP 入口符合现行契约。检查缺件和混入开发文件的构件均被拒绝。旧基准不再被引用，新实验按需记录复现输入、正确性和资源指标。 |
| S9 自动化，R9 | 核对远端 Windows 各矩阵、Software 收集和前端构建。确认任一必要检查失败会阻断打包，成功只上传一份构件。核对发布使用同一份 ZIP，验证不触发实际发布。 |
| S10 数据隔离，R10 | 在无预存产物的工作树初始化，确认隔离测试及清理不影响日常开发库和外部素材，临时数据不进入 Git 或发行包。 |

依据 `docs/testing.md` 按模块和层级补充必要验证。具体 Software 的全部测试仅放在 `src/astrophoto_software/<软件名>/tests/`，根 `tests/` 使用独立声明。拒绝为文档模板增加测试。脚本执行遵循 AGENTS.md，临时产物放入 `.artifact/`。

## 关键变化

2026-12-16：用户确认移除离线参考页和静态接口快照。HTTP 以路由声明和 Pydantic 模型为准，MCP 通过运行时发现查询工具，保留手写契约与调用示例。

2026-12-16：用户确认工程目录管理方案及发行校验重构。随后授权实施发行检查，沿用现有 .comfyignore 和 CLI，更新开发指南与测试规范。

2026-12-16：用户选择方案 A，提出后续 Memory 需求，确认保留根目录 `tests/`，新增用例按模块和层级组织。纳入 R7 与 S7。

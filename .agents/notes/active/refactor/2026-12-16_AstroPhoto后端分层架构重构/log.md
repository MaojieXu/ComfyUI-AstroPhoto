# AstroPhoto 后端分层架构重构

## 当前状态

**2026-12-17 · 活动中。** Phase 0 基线和 Phase 1 Core 公共实现、本地验收已完成。下一步是 [Phase 2 Database 只读评估](#phase-2-database-接续清单)，尚未授权数据库实现。旧宿主仍使用 `src/astrophoto/`。

- [原后端功能基线](baseline.md)固定在 `main` 的 `c2d60bd8`。早期提交 `3bd816aa` 已含基础节点启停、测试规范及 notes 清理。两者都不包含本轮新 Core 工作树成果。
- 2026-12-17，前后端联合备份已推送至 `origin/backend-frontend-backup`，已核对远端快照 [e077274a](https://github.com/MaojieXu/ComfyUI-AstroPhoto/commit/e077274a76e806fa3772ce8f3b9e3f4d2aafc823)。接手时先核实当前工作树、HEAD 和未提交差异，勿将阶段 0 提交当成恢复点。

## 接续开发

1. 先读 [AGENTS.md](../../../../../AGENTS.md) 与本页当前阶段。实现和脚本分开授权，先前测试授权不延续。纯文档、测试及宿主未加载的独立新包不触发自动重启。
2. 读[新后端开发指南](../../../../../docs/backend_new.md)掌握已落地接口，再按本阶段编号查 [B01–B41](baseline.md#功能与调用关系)。旧模块文档和 API 示例用于核对业务与对外契约，不强制复用其内部实现。
3. 按[测试规范](../../../../../docs/testing.md)选择验证层级。环境与命令查[开发指南](../../../../../docs/development.md)，工具、发行和 CI 按需查 [engineering.md](engineering.md)。跨端协作参考[新前端指南](../../../../../docs/frontend_new.md)。
4. 阶段流程：核对源码及调用链 → 比较现有能力与成熟方案 → 提出文件职责、改动与测试清单 → 用户明确授权实现 → 按独立授权验证 → 评审及复核 → 用户明确授权优化后实施与复测 → 同步长期文档和本页。
5. 评审使用 [backend_code_review](../../../../../.agents/skills/backend_code_review/SKILL.md) 的方案 E。用户指定模型，主 Agent 按风险选模式、组织独立取证和裁决。没有依据不制造问题，不为假设风险增加抽象。

### Phase 1 完成摘要

- B02–B05 的 Core 部分已实现。独立加载应用及 MCP 设置，错误使用枚举和结构化证据，Windows 文件发布支持禁止覆盖及读写统一预算，会话日志独立于开库。调用示例以新后端指南为准。
- 最后一次本地验证（Windows、Python 3.13）：`uv run --no-sync pytest -q tests_new --tb=short -rs` **120/120 通过**，新包与测试共 21 个 Python 文件通过 Ruff 扩展检查与格式检查。此前依赖同步、锁文件及发行依赖一致性检查已通过。
- 验证只覆盖已实现的新 Core。未验证新后端宿主集成、完整产品回归或最新远端矩阵。原宿主的运行状态不能作为这些项目的证明。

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
7. **R7 测试归属。** 公共 Python 测试只运行 `tests_new/`，先按测试层级、再按业务模块组织。旧套件只读，不合并。正式替换后沿用最终目录名 `tests/`。前端和 Software 独立验证。
8. **R8 工程工具。** 公共性能评估与正确性测试分开。工程工具调用产品入口，业务运行不依赖仓库工程目录。
9. **R9 自动化。** 将常规 CI 和发布流程统一到 Windows，保留 Python 支持矩阵和独立 Software 验证。CD 复用已验证的唯一发行构件。
   - **R9.1 调度优化（延期）。** 其他模块和测试结构重构完成后，缩短开发者等待反馈的时间，减少无关或重复执行，同时保证必要验证不漏跑、失败能阻止发布。具体分片数、工具与耗时目标待重新测量后决定。
10. **R10 开发数据。** 隔离日常开发、自动化测试和性能实验。可丢弃数据不进入 Git 或发行包，清空后能从干净仓库重建所需环境。

## 方案与决策

### 并行重构与切换边界

1. 前后端共用工作树。根入口和日常宿主继续使用现有 `src/astrophoto/`，保留现行 `tests/`。HTTP、MCP、WebSocket 和节点契约保持稳定，涉及共享文件、接口或宿主安排时提前与前端负责人协调。
2. 下方结构和示例使用最终路径。阶段 1–10 在 `src/astrophoto_new/` 中实现新后端，公共测试在 `tests_new/` 按 R7 分层独立收集。两个临时目录均不得进入正式发行包。具体 Software 的测试始终归软件自身目录。
3. 新包内部采用相对导入，不直接或间接依赖旧包，新测试不借用加载旧包的夹具。禁止增加后端切换开关、接口转发、导入别名、双库同步及历史迁移脚本。
4. 根据源码与调用链逐项选择保留、简化、重写或删除。优先复用正确的算法、事务、资源保护和故障恢复逻辑。每阶段记录现有行为、处理理由、新实现、对应测试及验证结果。
5. 按当前阶段的实际职责建立文件，不预建空目录树。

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
│   ├── files.py                    # JSON 读写、原子写入与目录同步
│   ├── config.py
│   ├── errors.py
│   ├── error_catalog.py
│   ├── logging/                    # 独立会话、结构化事件和关联上下文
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
├── imaging/                       # 跨模块复用的图像读取与显示计算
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

按主要验证目标选层级，再选模块，按需建目录。这样可直接按层级执行 pytest，后续也能按测试成本调度。跨层查找同一业务时使用一致的模块名。目录调整本身不保证提速。

```text
tests/
├── unit/
│   ├── core/
│   ├── services/
│   ├── storage/
│   ├── workflow/
│   ├── nodes/
│   └── mcp/
├── integration/
│   ├── api/
│   ├── database/
│   ├── storage/
│   ├── workflow/
│   └── mcp/
├── contract/
│   ├── http/
│   └── mcp/
├── e2e/                # 公共跨模块端到端流程
├── packaging/          # 独立构件和通用打包流程
├── fixtures/           # 公共夹具与固定样本
├── support/            # 测试辅助工具与替身
└── conftest.py
```

宿主适配按风险放入 `unit/host/` 或 `integration/host/`，真实宿主完整流程放入 `e2e/`。执行机制归对应层级下的 workflow 或 nodes。现有文件在对应业务重构时按行为归类，不要求每个模块都建齐四层。

以设备管理为例，按验证目标选择测试位置，不要求每个源码文件对应一套测试。

| 目标源码（相对 src/astrophoto/） | 测试路径示例 | 验证重点 |
| --- | --- | --- |
| `services/equipment/devices.py` | `tests/unit/services/test_equipment.py` | 设备业务规则 |
| `database/repositories/equipment/` | `tests/integration/database/test_equipment.py` | 真实 SQLite 读写及回滚 |
| `api/routes/equipment.py` | `tests/contract/http/test_equipment.py` | 状态码、响应字段及错误语义 |
| `mcp/tools/equipment.py` | `tests/integration/mcp/test_equipment.py` | 通过客户端调用工具并回读结果 |

公共前端测试由前端工程独立管理。凡依赖具体 Software 的用例、夹具和样本，全部归 `src/astrophoto_software/<软件名>/tests/`，包括前端、MCP、宿主、发行及跨模块端到端验证。根目录测试不得直接或间接加载具体 Software。

### 时间管理（方案 B）

- 持久化记录统一使用 UTC。阶段 2 在 `database/models/base.py` 定义 SQLAlchemy `TimestampMixin`，统一创建与更新时间。届时确定存储类型、精度和序列化格式，核对排序与分页。关联表变更需要更新父记录时，由业务层显式处理。
- 日志使用事件发生时间，统一在输出时格式化为 UTC。异步写入时保留原始事件时间。执行耗时和进程内超时使用单调时钟；跨进程过期时间使用可比较的绝对时间。文件修改时间取 `st_mtime_ns`，拍摄时间取图像元数据。
- 暂不建立 `core/clock.py`、`ClockService` 或 `test_clock.py`。只有多个模块确实共享同一套时间格式与解析规则时，再评估提取公共模块。
- 阶段 2 在 `tests_new/integration/database/test_timestamps.py` 验证创建时两字段一致、更新保留创建时间、UTC 格式与精度，以及实际使用的批量更新路径。使用可控时间，避免假设连续读取系统时钟一定递增。
- 阶段 6 核对 ORM 字段与 `catalog_dates` 记录的语义，确认重复后再清理。分别验证属性变更更新素材时间、添加项目引用不修改素材时间。

### Phase 2 Database 接续清单

**先评估，后实施。** 从 B10、B11 和[数据表清单](baseline.md#数据与节点边界)开始，结合 B04、B05、B14、B16 核实异常、变更事件、关联事务和恢复职责。目标是先确定最小持久化层及测试边界，不批量复制原有 21 张表。

**只读入口**（相对 `src/astrophoto/`）

| 入口 | 核对重点 |
| --- | --- |
| `database/manager.py`、`database/models.py` | 引擎、Session、建库、版本与健康检查、WAL、约束、触发器、备份。公共 5 表及 models.py 和目标 models/ 的命名冲突 |
| `database/{equipment,library,catalog}_models.py` | 设备 2 表、素材 4 表、分类及项目 10 表。逐表查读写方、外键、索引和生命周期，列出保留、简化、删除的依据 |
| `core/clock.py`、`equipment/writes.py`、`assets/catalog/{rules,queries,writes}.py` | 对照上方时间管理方案和排序游标，阶段 6 再判定 catalog_dates 是否重复 |
| `change_log.py`、`host/events.py`、`host/services/__init__.py` | 变更暂存、提交后通知、提交阶段和回执异常。核对服务调用与业务结果，区分事务状态和日志输出 |
| `storage/runtime.py`、`storage/recovery.py`、`core/errors.py` | 区分开库、查询、备份及故障恢复。对照数据库异常映射和旧并发失败 |

**已确认的职责与验收**

1. SQLite + SQLAlchemy 2.x 声明式 ORM。新实现落在 `src/astrophoto_new/database/`。Base 和 TimestampMixin 归 models/base.py。Service 定义事务，Repository 共享同一 Session、不自行提交。MCP 不直连业务数据库。不建立历史开发库迁移或兼容层。
2. 在数据库边界统一映射 SQLAlchemy 与 SQLite 故障。旧 classify_failure 和 _sqlite_failure 对 SQLITE_FULL 等处理不一致。区分忙碌、只读、空间不足、无法打开和数据库损坏，复用 AstroPhotoError、ErrorCode、ErrorCategory、FailureEvidence。Core 不依赖SQLAlchemy 或 SQLite 驱动。
3. 区分未提交、提交结果未知、已提交但回执失败。复用 WriteUnconfirmedError，保留可查询凭据，禁止自动重复写入。提交成功后才发布变更与日志，回滚丢弃成功事件，日志失败不重放事务。不创建 core/logging/changes.py。
4. [旧 Windows CI 故障](engineering.md#windows-ci-与发布)发生在 Python 3.14 并发初始化，assets.db-shm 在 exists 与 stat 间消失。核对 DatabaseManager._check_sidecars 和旧 test_concurrent_init_converges_and_retry_preserves_completed_steps。评估单次 stat，仅容忍允许消失的旁文件缺失，保留权限、硬链接和其他异常检查。切换测试套件没有修复该问题。
5. 用 `tests_new/integration/database/` 下隔离 SQLite 验证建库与重复初始化、事务回滚、提交后事件、回执不确定、并发旁文件变化、时间戳和资源释放。跨业务删除与 HTTP/MCP 双入口分别留给阶段 4、6 联调，不提前宣称 S1、S2 完成。

**待评估，未定案。** 同步或异步 SQLAlchemy、连接池策略、是否需要独立 Unit of Work、是否拆分 session.py / events.py / errors.py、Repository 粒度、时间类型与精度、备份与恢复的职责划分。逐项说明真实触发场景和最简替代方案。

### 会话日志与接入边界

- 公共日志契约见[结构化日志](../../../../../docs/backend_new.md#8-结构化日志)。阶段 3 绑定请求编号，业务入口处理高频轮询降噪。阶段 9 用统一运行实例 UUID 装配日志，验证 MCP 配置独立失败，取消四个 MCP 发现入口的原始参数采集。当前旧宿主仍有旧行为。
- 阶段 10 在隔离宿主验证启动失败、重置、下载、MCP 脱敏和关闭。P2-05 的 Windows 独占打开接口 `_winapi` 按 CI 支持的 Python 版本复核。


### Phase 5 接续清单（Core 评审）

以下为待实施与待验证事项。新后端位于 `src/astrophoto_new/`，测试只用 `tests_new/`。不要因旧后端具备某项能力而判定新实现已经完成。

1. **P2-04 数据根边界，在接入 Storage 和启动日志前确定。** `core/config.py:AppSettings.validate_home` 只展开用户目录并检查绝对路径、空字节。当前 `core/logging/setup.py:configure_logging` 先追加 logs，`SessionLog` 随后检查子目录。若配置为盘符根，实际会检查并操作盘符下的 logs，无法识别原根目录不适合作为应用根的问题。先确定数据根准入规则；若禁止盘符根，复用 `core/paths.py:validate_path` 校验原路径，配置加载保持零目录创建、零卷探测。核对正常绝对目录、盘符根、UNC、设备路径及父目录跳转，拒绝时不得创建或清理日志。用临时目录或替身验证，禁止在真实盘符根试写。
2. **卷与文件身份。** 在实际创建或打开前检查祖先链接、Junction、目录身份和卷类型，避免映射盘冒充本地盘。SQLite、锁及原子发布目标要求满足本地文件系统约束。输入素材单独判断，不统一封禁映射盘或预先实现云端适配。允许开库前存在 logs，工作区重置保留会话文件，核验重置期间仍可写入。
3. **P2-03 日志快照性能，先测量再决定。** `core/logging/session.py:SessionLog.snapshot` 目前持写入锁调用 read_bytes，保证快照完整，但长会话可能影响写入延迟及峰值内存。诊断下载接入时，在隔离数据根对照正常与大文件、有无并发写入的情况，记录文件大小、下载耗时、写入等待、峰值内存和事件循环响应。逐行解析 JSONL，核对并发记录无截断或重复。若有实测瓶颈，再评估锁内确定完整行末端偏移、锁外按长度分块读取，处理关闭、取消和文件句柄释放。无证据不加队列或轮转框架。
4. **集成验证。** 在 Storage 和诊断接口测试中核对日志可用状态、同源下载权限、故障会话不可下载及单次写入回执。真实调度器逐次复制上下文，验证线程复用不串号、取消后释放资源、恢复任务保留必要关联编号。将结果登记到 B05、B15、B16、B21 和 S3、S4、S10。

### Phase 7 接续事项

在真实 ComfyUI 子图核实节点 ID 是否包含冒号。当前日志通用标识过滤会丢弃此类值。若确认使用，单独调整 node_id 并覆盖层级 ID 关联与非法输入，不放宽其他字段。核对节点与预览日志的任务关联。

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

工程步骤与后端阶段的对应关系见[工程进度](engineering.md#工程进度)。

### 后端业务阶段

| 阶段 | 状态 | 实施范围 | 交付与验证 |
| --- | --- | --- | --- |
| 0 基线 | 已完成 | 核对工作树和提交，盘点入口、路由、工具、节点、事件、事务、测试与发行文件 | [功能清单](baseline.md)记录前端依赖、已有失败和切换风险 |
| 1 Core | 已完成 | 启动配置、异常、路径、文件操作与日志。分离预览规则和 JSON 大小策略 | 独立导入，验证配置、原子写入及失败清理 |
| 2 Database | 下一阶段，未开始 | 明确 Base、TimestampMixin、公共表、模型及 Session 归属，解决 models.py 与同名包冲突 | 隔离 SQLite 验证时间戳、事务、回滚、并发初始化及资源释放 |
| 3 HTTP | 未开始 | 路由、依赖、鉴权、请求日志与异常映射 | 验证 S3 请求部分，保留流式与 WebSocket 差异 |
| 4 Equipment | 未开始 | 设备、光学组合、规则、快照、删除影响、Repository 和 Schema，接通最小宿主与 MCP 入口 | 隔离环境实际验证 HTTP 创建、MCP 回读及反向写入（S1），跨模块引用在阶段 6 补齐 |
| 5 Storage 与 Imaging | 未开始 | 工作区、缓存、恢复、诊断、FITS 读取和公共显示计算。按用途核对卷能力，SQLite、锁和原子发布目标限定本地；素材来源单独评估映射盘和云端 | 验证映射盘与本地盘区分、日志脱敏、文件边界、失败恢复与资源清理 |
| 6 素材与项目 | 未开始 | 分批实现素材库、分组、导入、分类与项目，核对素材时间维护规则 | 验证跨记录删除、事务回滚、文件发布及取消（S2、S4） |
| 7 Workflow | 未开始 | Core 节点、画布、执行与统一 Preview，明确节点结果及文件归属 | 核对节点 ID、顺序、双语、控件及预览 |
| 8 Software | 未开始 | 公共注册、启停、状态持久化及忙碌保护 | 按测试归属验证 S5，具体软件独立验证 |
| 9 Host、MCP 与 App | 未开始 | 完成宿主装配、公共服务、协议适配、取消与卸载 | 复核 S1、S3、S5，消除重复转发 |
| 10 隔离验收 | 未开始 | 在独立暂存副本中按最终包名装配新后端，排除旧包，使用独立数据根 | 对照功能清单验证真实宿主、双入口、Software、翻译和构件。未通过前保留原目录 |
| 11 正式替换 | 未开始 | 复核并行改动及公共工程与发行行为覆盖后，移除旧包和旧套件。将新包改名为 `astrophoto`、`tests_new/` 改名为 `tests/`，不合并新旧用例 | 同步入口、Software 导入、pytest 配置及下列文件，复验 S1–S11。S9.1 继续延期 |

仓库级联动文件包括 `__init__.py`、`scripts/release.py`、`scripts/node_locales.py`、`.comfyignore`、`docs/architecture.md`、`docs/development.md`、`docs/testing.md`、`docs/modules/software.md`、`docs/api/http/contracts.md` 和 `docs/api/mcp/contracts.md`。按受影响范围核对，避免仅因路径重排修改前端协议或 CI。

待核实事项包括查询与投影的拆分粒度、两套分页是否语义相同、哪些宿主服务承担真实适配，以及是否值得单独提取 session 和 middleware 文件。按各模块所在阶段的调用链及测试结果决定。

## 验收场景

S8、S9、S10 和延期的 S9.1 详见[工程验收](engineering.md#工程验收)。

| 场景 | 操作与通过条件 |
| --- | --- |
| S1 双入口，R1–R3 | 在隔离库从 HTTP 创建设备，经 MCP 回读同一 ID。反向验证 MCP 写入。非法字段和重复提交不产生额外记录。 |
| S2 事务，R3 | 建立设备、组合和素材引用。分别验证正常删除、失效凭据和中途写入失败。成功时引用一致解除，失败时原引用完整。 |
| S3 请求与生命周期，R2–R4 | 验证拒绝未授权请求、请求编号与错误映射，重复启动和关闭后无重复路由、残留锁或孤立服务。 |
| S4 文件，R3、R5 | 小型 FITS 导入后核对落盘内容、数据库及归属。取消或模拟发布失败，确认无错误成功回执，当前设计支持的恢复路径有效。 |
| S5 节点，R4 | 在隔离宿主核对 Core 注册、Software 启停、缓存预览、忙碌拒绝和混合工作流。前端与 MCP 可见性一致，独立输出仍可执行。 |
| S6 发行，R1–R6 | 干净环境导入构件、启动宿主、核对 MCP 工具发现、HTTP 路由注册和节点翻译。无旧路径依赖、额外 HTTP 服务或 Memory 占位实现。 |
| S7 测试归属，R7 | 核对设备示例和根测试隔离。迁移时同步 pytest 收集配置、CI 路径和测试文档。按层级执行并对照迁移前后的用例，确认无意外漏跑或重复，真实宿主 E2E 仍显式运行。前端和 Software 独立验证。 |
| S11 整体替换 | 功能清单逐项核对，无遗漏或未处理的并行变更。切换后仅保留正式目录，源码、测试、工具、配置和构件均无临时包名或路径依赖。 |

公共 Python 用例按 R7 的目标层级组织。具体 Software 的全部测试仅放在 `src/astrophoto_software/<软件名>/tests/`，根 `tests/` 使用独立声明。拒绝为文档模板增加测试。脚本执行遵循 AGENTS.md，临时产物放入 `.artifact/`。

## 关键变化

2026-12-17：Core 评审 P1-01 至 P1-03、P2-01 至 P2-02 已处理。日志选择会话后直接调用该 Handler，旧流已关闭时仅回退一次，替换成功并关闭前一会话后再清理历史。新增并发交错和历史计数测试，补充故障当条日志、文件发布胜者及退避断言。P2-03 和 P2-04 见 Phase 5 接续清单，P2-05 的 Windows 私有接口跨版本实测留到 CI 或阶段 10。

2026-12-17：后端采用技术分层方案 A，独立重建替代原地迁移。公共测试改为层级优先，只收集 tests_new。已建立 backend_new.md 并同步 AGENTS.md 与文档导航。阶段 4 提前联调，阶段 10 隔离验收，阶段 11 再正式切换。Memory 和 CI 调度优化继续延期。

2026-12-16：用户确认移除离线参考页和静态接口快照。HTTP 以路由声明和 Pydantic 模型为准，MCP 通过运行时发现查询工具，保留手写契约与调用示例。

# AstroPhoto 后端分层架构重构

## 当前状态

**跨端 Phase 0 已验收归档，后端整体重构仍在进行。** 下一项业务由用户直接指定。Equipment 暂缓，不自行开工、重复跑 Phase 0 或切换发行范围。

- [跨端结论](../../../completed/refactor/2026-12-18_AstroPhoto应用运行时与公共基础设施建设/log.md) · [验证记录与范围](verification.md) · [原实现基线](baseline.md) · [工程进度](engineering.md)
- 用户确认 A21 通过，接受 A03 部分 Windows 分支为模拟验证及 A04 原生退出不保证排空。受控关闭已验证。跨端归档时全量 372/372 在关闭修复前，修复后 MCP 关闭专项 6/6 通过。
- 原后端 Phase 0 指功能盘点，跨端 Phase 0 指公共基础设施。后者已覆盖原阶段 5、9、10、11 的部分目标。具体剩余工作见[后端业务阶段](#后端业务阶段)。

### 归档后的 MCP 更新

短调用结束后仍需让用户看见最近使用情况。当前按[最近活动契约](../../../../../docs/api/README.md#新版-mcp-最近活动)维护内存记录，工具调用开始和结束更新活动，同名合并并统计并发。只向宿主发送运行时失效提示，不保存身份历史或业务参数。详见[验证记录](verification.md#最近活动)。

### 后端配置管理 01～08

方案 B 已完成。六个领域的参数统一由 [core/config/](../../../../../src/astrophoto_new/core/config/) 管理，MCP 独立加载与降级。启动脚本显式端口优先于环境变量和默认值。见[配置指南](../../../../../docs/backend/config.md)及[配置管理验收](verification.md#后端配置管理验收)。

### 公共能力与后端组织 01～15

应用运行身份与线程排空已从 HTTP 层独立，HTTP 和 MCP 共用提交回执及安全回读引用。回归、双实例隔离和正式入口验证通过。后续业务按[架构](../../../../../docs/backend/architecture.md)及[接入流程](../../../../../docs/backend/development.md)扩展。见[公共基础设施验收](verification.md#公共基础设施验收)。

### MCP 方案 C 实施与验收 01～15

- 用户确认方案 C。保留 FastMCP 四入口和 Pydantic 业务模型，由 Operation 与 Catalog 按领域渐进披露。仅过滤列表无法阻止直调，提交回执和线程排空仍需项目保护。见 [MCP V01～V12 对照实验](verification.md#mcp-渐进发现技术验证-v01-v12)。
- 正式领域由 [registry.build_catalog](../../../../../src/astrophoto_new/mcp/registry.py) 显式装配，当前为空。装配失败只影响 MCP，重试时重建目录。新增操作遵循[领域接入规范](../../../../../docs/backend/mcp.md#领域操作接入)。
- 回归、双宿主隔离和正式入口验证通过，正式环境未暴露 Probe。见[实施验收记录](verification.md#mcp-方案-c-实施验收)。

### 六模块基础设施整理 01～12

- 用户确认按 V01～V14 调整六个后端模块。详见[对照结论](verification.md#六模块技术验证-v01-v14)和[实施验收](verification.md#六模块实施验收-0112)。与前面的 MCP 实验独立。
- SQLite 按方言存储类型检查 Enum、Uuid 等映射。ORM 在 models 入口显式导入，HTTP 在 api/registry.py 组装。共享模型与协议适配见[Schema 规范](../../../../../docs/backend/schemas.md)。
- Core 统一严格 JSON 对象解析。V02 资源补证后保留有界分块读取，修复上游缓存正文被当成空输入。保留事务回执、日志隔离及关闭失败停留与重试语义。
- 全量首轮 394 通过，修正测试观察范围后 3 个失败项复测通过。Ruff、双宿主隔离和正式 8188 / 8765 验证通过。未接入新业务，下一阶段由用户指定。

### 全量评审后前三批修复

- 用户确认 P1-02 采用方案 A。读写事务在同一连接上先核对绑定身份。无类型列按结构错误降级。宿主 HTTP 端口优先，备份零等待立即拒绝首次繁忙。
- P2-08 修改前已用真实 MCP 客户端复现 HTTP 重试 trace_id 串用，监听任务改为独立 Context。隔离嵌入式 SDK 全局日志及隐式配置，失败日志移出事件循环，保留降级会话和必要的句柄关闭重试。
- 保护实际 V3 入口、MCP 工具取消和两类事件分流，隔离测试配置。详见[验收证据](verification.md#全量评审后前三批验收)。P2-05 的配置错误提示留给前端负责人，后端继续返回 INVALID_CONFIG，不新增响应字段。

### 上下文压缩交接点

1. 按 [AGENTS.md](../../../../../AGENTS.md) 恢复用户当前任务。核对工作树、暂存区和未跟踪文件，保留并行改动。整理时为 `backend-frontend-backup`、HEAD `4fa5acc7`，大量实现尚在工作树，HEAD 及早期备份不能代表最新成果。
2. 原 ComfyUI 的 8188 / 8765 通过根入口加载 `src/astrophoto_new/` 和 `js_new/`。前端源码在 `src/frontend_new/`，公共后端测试在 `tests_new/`，开发根为 `.artifact/dev-home/.astrophoto/`。依赖和启动见[开发实例](../../../../../docs/development.md#开发实例)。
3. 已有 Core、Database、HTTP、应用与宿主、最小存储、共享服务绑定、MCP 监听和发现、指南、活动快照、提交后通知。按[后端导航](../../../../../docs/backend_new.md)查实际接口，不重新搭建。正式业务分类为空，Probe 仅测试注入。
4. 需要核对阶段实测时查[验证记录](verification.md)。不要从旧节点、路由、表或测试反推新业务需求。正式宿主接入和发行包切换分别核对。

## 接续开发

3. 按[测试规范](../../../../../docs/testing.md)选择验证层级。环境与命令查[开发指南](../../../../../docs/development.md)，工具、发行和 CI 按需查 [engineering.md](engineering.md)。跨端协作参考[新前端指南](../../../../../docs/frontend_new.md)。
5. 评审使用 [backend_code_review](../../../../../.agents/skills/backend_code_review/SKILL.md) 的方案 E。用户指定模型，主 Agent 按风险选模式、组织独立取证和裁决。没有依据不制造问题，不为假设风险增加抽象。

### 资源领域前置决定

先读[资源领域模型与素材管理重构](../2026-12-17_AstroPhoto资源领域模型与素材管理重构/log.md)中的已确认决策和待定项，再对照[新后端指南](../../../../../docs/backend_new.md)、[新前端指南](../../../../../docs/frontend_new.md)与[HTTP 错误契约](../../../../../docs/api/README.md#新后端-http-错误契约)。

1. **已确认**　媒体为 Image、Sequence、Video。主帧和处理结果保留校准、用途与来源语义。Calibration 独立管理并复用 Asset 和受管文件。Capture Session 区分实际拍摄、导入批次和项目。项目通过多对多引用组织素材，移除项目引用不删除素材。设备与组合是当前档案，拍摄时的设备、组合和实际滤镜快照须保留。
2. **后续按资源领域已确认决定核对实现**　实体与成员身份、拍摄会话基数及可选性、用途与来源字段、校准条件、档案删除与当前引用解绑、历史快照保留。不重新开放已完成的产品复核。旧四类素材表及旧测试仅供核对行为，不据此确定新表或做历史数据迁移。
3. **建议讨论产出**　选取导入、绑定设备与实际滤镜、修改档案、删除及查看历史素材等场景，明确每一步的事实归属和事务范围。对照前端操作、HTTP 请求与结果、MCP 工具输入输出，逐项确认 ID、字段、可空性、版本冲突、删除确认和刷新事件。先给出跨端契约与分阶段方案，等用户决定后再恢复实施。

## 需求背景

用户希望解决 `src/astrophoto/` 中业务、数据访问、通信和运行管理混放的问题，通过真实项目学习 FastAPI 常见的请求处理流程，并为未来记忆系统留出自然接入位置。

旧版设备的字段规则位于 `core/equipment_fields.py`，ORM 位于 `database/equipment_models.py`，路由、模型、查询、写入与事务分散在 `equipment/`。HTTP 和 MCP 各有入口。删除设备还涉及光学组合、素材和分类引用，单纯把整个目录移到数据库下会让数据层承担业务编排。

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

1. 根入口和日常宿主使用 `src/astrophoto_new/` 与 `js_new/`。保留旧源码与测试作迁移对照。未接入业务暂不可用，不恢复旧包转发。
2. 下方结构是规划示例，现行路径以开发指南为准。阶段 1–10 在 `src/astrophoto_new/` 中实现新后端，公共测试在 `tests_new/` 按 R7 分层独立收集。测试目录不进入发行包，发布前按根入口实际依赖调整发行清单。具体 Software 的测试始终归软件自身目录。
3. 新包内部采用相对导入，不直接或间接依赖旧包，新测试不借用加载旧包的夹具。禁止增加后端切换开关、接口转发、导入别名、双库同步及历史迁移脚本。
4. 根据源码与调用链逐项选择保留、简化、重写或删除。优先复用正确的算法、事务、资源保护和故障恢复逻辑。每阶段记录现有行为、处理理由、新实现、对应测试及验证结果。
5. 按当前阶段的实际职责建立文件，不预建空目录树。

### 选择依据

- 目录候选包括 A 技术分层、B 业务领域集中、C 基础设施与协议分区、D 浅目录分层。用户基于后端学习目标选择 A，接受同一业务改动可能跨越多个技术目录。
- HTTP 候选包括保留 aiohttp、独立启动 FastAPI、增加可选 FastAPI 入口。沿用宿主服务，学习路由、依赖提供、校验、异常映射和生命周期。此方案不直接提供 FastAPI 的 Depends、ASGI 中间件或自动 OpenAPI。
- 以下为目标草图。按实际职责建立文件，小模块可用单文件。只有多个调用方确实需要共享逻辑时才提取公共实现。


### 目标目录

当前文件职责见[新后端指南](../../../../../docs/backend_new.md#3-目录与职责)。原设计按下列职责扩展，按实际业务增设文件。

```text
src/astrophoto_new/
├── __init__.py
├── app.py                         # 业务服务装配与资源所有权
├── runtime.py                     # 运行身份与依赖视图
├── core/
│   ├── files.py                    # 文件预算、原子写入与短暂占用重试
│   ├── json_codec.py               # HTTP 与文件共用严格 JSON 解码
│   ├── concurrency.py              # 工作线程执行与排空
│   ├── receipts.py、error_details.py # 写入回执与公开引用
│   ├── config/                     # app、database、logging、http、mcp、storage
│   ├── errors.py
│   ├── error_catalog.py
│   ├── logging/                    # 独立会话、结构化事件和关联上下文
│   └── paths.py
├── api/
│   ├── registry.py                 # 正式路由组合
│   ├── router.py
│   ├── dependencies.py             # HTTP 作用域与租约绑定
│   ├── request.py                  # 输入与字节预算
│   ├── response.py                 # 结果投影与写入回执
│   ├── errors.py                   # HTTP 状态和公开错误
│   ├── middleware/                 # 鉴权与请求日志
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
│   ├── engine.py                   # SQLite 连接、独占创建与 WAL
│   ├── schema.py                   # 身份、结构与健康检查
│   ├── session.py                  # 事务、写入凭据及提交后通知
│   ├── errors.py                   # 数据库异常映射
│   ├── backup.py                   # 生成和验证暂存快照
│   ├── models/                     # Base、equipment、library、catalog 等
│   └── repositories/               # 按业务组织查询、关联和写入
├── storage/
│   ├── layout.py、initialization.py、runtime.py
│   ├── workspace/
│   ├── cache/
│   └── recovery/
├── imaging/                       # 跨模块复用的图像读取与显示计算
├── mcp/
│   ├── server.py
│   ├── entrypoints.py、discovery.py、registry.py
│   ├── operations/                 # 业务操作声明，按领域接入
│   ├── lifecycle.py、activity.py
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

现行布局和命令见[测试规范](../../../../../docs/testing.md#测试所有权)。下表仅为未来设备业务的分层示例，具体文件名随实现确认。

| 目标源码（相对 src/astrophoto_new/） | 测试路径示例 | 验证重点 |
| --- | --- | --- |
| `services/equipment/devices.py` | `tests_new/unit/services/test_equipment.py` | 设备业务规则 |
| `database/repositories/equipment/` | `tests_new/integration/database/test_equipment.py` | 真实 SQLite 读写及回滚 |
| `api/routes/equipment.py` | `tests_new/contract/http/test_equipment.py` | 状态码、响应字段及错误语义 |
| `mcp/operations/equipment.py` | `tests_new/integration/mcp/test_equipment.py` | 通过客户端调用工具并回读结果 |

公共前端测试由前端工程独立管理。凡依赖具体 Software 的用例、夹具和样本，全部归 `src/astrophoto_software/<软件名>/tests/`，包括前端、MCP、宿主、发行及跨模块端到端验证。根目录测试不得直接或间接加载具体 Software。

### 时间管理（方案 B）

- 持久化时间由 `database/models/base.py` 的 `TimestampMixin` 维护，使用固定六位小数、Z 后缀的 UTC 文本。业务层决定关联变化是否更新父记录。接入列表时验证相同时间的稳定排序和分页。
- 日志使用事件发生时间，统一在输出时格式化为 UTC。异步写入时保留原始事件时间。执行耗时和进程内超时使用单调时钟；跨进程过期时间使用可比较的绝对时间。文件修改时间取 `st_mtime_ns`，拍摄时间取图像元数据。
- 暂不建立 `core/clock.py`、`ClockService` 或 `test_clock.py`。只有多个模块确实共享同一套时间格式与解析规则时，再评估提取公共模块。
- 阶段 2 在 `tests_new/integration/database/test_timestamps.py` 验证创建时两字段一致、更新保留创建时间、UTC 格式与精度，以及实际使用的批量更新路径。使用可控时间，避免假设连续读取系统时钟一定递增。
- 阶段 6 核对 ORM 字段与 `catalog_dates` 记录的语义，确认重复后再清理。分别验证属性变更更新素材时间、添加项目引用不修改素材时间。

### Phase 2 Database 接续清单

已完成数据库基础层和备份原语，详见[数据库](../../../../../docs/backend/database.md)和[阶段结果](verification.md#phase-2-database-实施记录)。增加业务表时继续使用同一事务及身份校验，快照发布和恢复编排仍归存储。

### Phase 3 HTTP 接续清单

公共路由、错误投影、双目标身份和取消排空已完成。使用[HTTP 接入](../../../../../docs/backend/http.md)创建具体领域入口。P2-07 已修复并验证。后续新增协议按实际消费者核对。

- 阶段 10 在隔离宿主验证启动失败、重置、下载、MCP 脱敏和关闭。P2-05 的 Windows 独占打开接口 `_winapi` 按 CI 支持的 Python 版本复核。

### Phase 5 接续清单（Core 与 Database 评审）

1. **已完成的准入。** 数据根非卷根、卷类型、链接、同级锁、库身份与启动日志顺序见[存储运行时](../../../../../docs/backend/storage.md)。不恢复先写日志再验证数据根的路径。
2. **剩余边界。** 素材输入单独判断映射盘与云端需求。后续工作区重置需设计活动日志保护。

3. **P2-03 日志快照性能，先测量再决定。** `core/logging/session.py:SessionLog.snapshot` 目前持写入锁调用 read_bytes，保证快照完整，但长会话可能影响写入延迟及峰值内存。诊断下载接入时，在隔离数据根对照正常与大文件、有无并发写入的情况，记录文件大小、下载耗时、写入等待、峰值内存和事件循环响应。逐行解析 JSONL，核对并发记录无截断或重复。若有实测瓶颈，再评估锁内确定完整行末端偏移、锁外按长度分块读取，处理关闭、取消和文件句柄释放。无证据不加队列或轮转框架。
4. **集成验证。** 在 Storage 和诊断接口测试中核对日志可用状态、同源下载权限、故障会话不可下载及单次写入回执。真实调度器逐次复制上下文，验证线程复用不串号、取消后释放资源、恢复任务保留必要关联编号。将结果登记到 B05、B15、B16、B21 和 S3、S4、S10。

5. **数据库发布与恢复。** Storage 持有根锁，创建同卷暂存目录，校验实例、工作区和默认绑定，关闭连接后复查主文件身份、旁文件和目标冲突，禁止覆盖发布。验证外部文件介入、中断恢复、重开及失败清理。仅移动主文件前也要检查新建库的 WAL。快照不包含天文素材。
6. **重置租约。** `Scope.OPTIONAL` 仍会持有可用存储。重置入口由生命周期管理器核实实例、停止接纳新请求并等其他租约退出，不能持有自身租约等待归零。

### Phase 7 接续事项

在真实 ComfyUI 子图核实节点 ID 是否包含冒号。当前日志通用标识过滤会丢弃此类值。若确认使用，单独调整 node_id 并覆盖层级 ID 关联与非法输入，不放宽其他字段。核对节点与预览日志的任务关联。

Preview 需验证客户端断开后停止渲染及资源释放。TestServer 开启断连取消，当前宿主 AppRunner 使用默认配置，不能假设浏览器中止一定会取消服务端任务。


### Phase 9 Host 接续事项

复用[运行时](../../../../../docs/backend/runtime.md)及[MCP](../../../../../docs/backend/mcp.md)。待具体业务接入时验证其权限、取消、资源与卸载，不修改宿主信号处理。A04 限制已接受。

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

- Host 负责宿主装配和卸载。应用运行时持有业务服务，按请求取得可用存储和会话。使用 JsonRoute、NativeRoute 和显式依赖获取，不自建依赖注入框架。
- 请求体大小、鉴权、错误响应及请求日志属于协议边界。只对扩展路由生效，避免影响其他 ComfyUI 插件。HTTP 状态码留在 HTTP 层，MCP 工具参数与结果适配留在 MCP。
- Service 按用例开启读写事务，将同一个 session 传给涉及的 Repository。Repository 不单独提交，不依赖路由、MCP 或宿主。ORM 维护表、索引、触发器和约束。
- 文件写入与数据库提交并非同一原子操作。沿用当前导入和发布的临时文件、失败清理及恢复逻辑。调用方取消时等待实际工作结束再释放其资源。
- 工作流仍由 ComfyUI 校验、排队和执行。共享 PreviewService 负责预览。公共启停检查在执行及预览前生效，保留忙碌拒绝、状态持久化和独立输出分支校验。

### 设备作为首个完整用例


**Phase 4 类型收紧。** 当前 StorageBinding 已采用泛型，HTTP 的 RequestContext 仍以 object 接收服务。首个正式服务落地时再评估具体类型和 JsonRoute.action 签名。下列旧入口和示例只用于讨论，路由、删除语义和角色以最新产品决定为准。

**暂停前的只读发现，供讨论。** 旧包 `src/astrophoto/equipment/` 的设备与组合删除后仍占用名称。组合引用判断（`trains/queries.py`）包含文件级属性，删除影响（`impact.py`）未覆盖同一范围。实际快照组装还在 `src/astrophoto/assets/catalog/queries.py`。是否保留名称、如何区分当前引用和快照，均待新版整体设计确认。

旧入口见 `src/astrophoto/equipment/devices/routes.py`、`src/astrophoto/mcp/tools/equipment.py` 和 `src/astrophoto/host/services/equipment.py`，前端消费见 `src/frontend_new/src/features/equipment/services/`。以下是原计划的验收示例，不能直接视为新版接口定稿。

1. 创建设备。HTTP 走 `POST /astrophoto/v1/equipment`，MCP 走 `equipment_create`。各入口转换参数后调用同一创建设备操作。写事务内检查名称冲突，创建并回读详情，提交成功后 HTTP 返回 201，MCP 返回可供后续操作使用的记录。
2. 重名或字段不合法时保留字段级错误，不产生重复行。数据库约束冲突与业务校验结果按现有协议映射。
3. 删除设备。先读取删除影响，再校验确认凭据。解除光学组合、分类、素材库引用并删除设备，共用一次事务。凭据失效或任何一步失败时不留下部分解绑，不发送成功事件。
4. 学习示例中的 `EquipmentCreate(name, kind)`、`EquipmentResponse(id, name, kind)`、整数主键、名称长度 1–100、`Depends(get_session)` 仅用于说明分层。实际字段、标识类型和响应以当前契约为准。

### 未来 Memory 接入建议

- 偏好记忆记录色彩、拉伸及降噪倾向。项目记忆记录目标与进度。经验记忆关联算法组合、参数、产物及反馈。设备记忆关联设备特性与处理经验。通过引用关联现有设备和素材记录。
- 示例写入路径为 Agent → `memory_create` → MemoryService 校验内容、作用域、去重及分类 → MemoryRepository → SQLite。例句为“我不喜欢过度降噪，希望保留星云中的细节。”
- 示例检索路径为处理 NGC 7000 前调用 `memory_search`，按用户、项目、设备和相似经验筛选，供 Agent 制定方案。前端可经 HTTP 查看、编辑与删除。
- 建议后续按需增加 `api/routes/memory.py`、`schemas/memory.py`、`services/memory/`、`database/models/memory.py`、`database/repositories/memory.py` 及 `mcp/operations/memory.py`。提取、整合和检索可在服务内分工。
- 先验证 SQLite 结构化检索，再根据实际召回问题评估 FTS5、Embedding 与向量索引、混合排序。采集授权、保存期限、删除联动和检索指标留给独立 Feature 决定。

## 影响文件与实施顺序

工程步骤与后端阶段的对应关系见[工程进度](engineering.md#工程进度)。

### 后端业务阶段

| 阶段 | 状态 | 实施范围 | 交付与验证 |
| --- | --- | --- | --- |
| 0 基线 | 已完成 | 核对工作树和提交，盘点入口、路由、工具、节点、事件、事务、测试与发行文件 | [功能清单](baseline.md)记录前端依赖、已有失败和切换风险 |
| 1 Core | 已完成 | 启动配置、异常、路径、文件操作与日志。分离预览规则和 JSON 大小策略 | 独立导入，验证配置、原子写入及失败清理 |
| 2 Database | 已完成 | 错误映射、ORM、建库与校验、事务、提交后通知及快照 | 隔离 SQLite 测试、全量新后端验证及定向复核通过 |

| 3 HTTP | 公共层已完成 | 路由、依赖、鉴权、请求日志与异常映射 | S3 请求部分通过，公共生命周期证据见 verification.md |
| 4 Equipment | 暂缓，已做部分只读核对 | 先对齐新版领域模型及前端、HTTP、MCP 契约，再确定档案、组合、快照及删除边界 | S1 双入口与 S2 跨模块事务均未验收，跨端 Phase 0 已归档，资源 Phase 1 待用户安排 |
| 5 Storage 与 Imaging | 最小存储已完成，其余待实施 | 工作区、缓存、恢复、诊断、FITS 读取和公共显示计算。按用途核对卷能力，SQLite、锁和原子发布目标限定本地；素材来源单独评估映射盘和云端 | 验证映射盘与本地盘区分、日志脱敏、文件边界、失败恢复与资源清理 |
| 6 素材与项目 | 未开始 | 分批实现素材库、分组、导入、分类与项目，核对素材时间维护规则 | 验证跨记录删除、事务回滚、文件发布及取消（S2、S4） |
| 7 Workflow | 未开始 | Core 节点、画布、执行与统一 Preview，明确节点结果及文件归属 | 核对节点 ID、顺序、双语、控件及预览 |
| 8 Software | 未开始 | 公共注册、启停、状态持久化及忙碌保护 | 按测试归属验证 S5，具体软件独立验证 |
| 9 Host、MCP 与 App | 公共装配已随跨端 Phase 0 归档 | 接入具体业务服务，验证权限与资源释放 | 复核 S1、S3、S5，消除重复转发 |
| 10 隔离验收 | 公共设施已验，完整业务与发行待验 | 在独立暂存副本中按最终包名装配新后端，排除旧包，使用独立数据根 | 对照功能清单验证真实宿主、双入口、Software、翻译和构件。未通过前保留原目录 |
| 11 正式替换 | 开发入口已切换，最终目录与发行待授权 | 复核并行改动及公共工程与发行行为覆盖后，移除旧包和旧套件。将新包改名为 `astrophoto`、`tests_new/` 改名为 `tests/`，不合并新旧用例 | 同步入口、Software 导入、pytest 配置及下列文件，复验 S1–S11。S9.1 继续延期 |

仓库级联动文件包括 `__init__.py`、`scripts/release.py`、`scripts/node_locales.py`、`.comfyignore`、`docs/architecture.md`、`docs/development.md`、`docs/testing.md`、`docs/modules/software.md`、`docs/api/http/contracts.md` 和 `docs/api/mcp/contracts.md`。按受影响范围核对，避免仅因路径重排修改前端协议或 CI。

待核实事项包括查询与投影的拆分粒度、两套分页是否语义相同、哪些宿主服务承担真实适配，以及 HTTP 中间件的划分。按各模块所在阶段的调用链及测试结果决定。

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

跨端公共设施已接入原宿主，开发入口不再等待重构结束。阶段历史、修复和回归范围见[验证记录](verification.md)。CI 调度与 Memory 仍延期。

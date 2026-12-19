# 后端功能接入流程

[架构与所有权](architecture.md) · [模块导航](README.md) · [测试归属](../testing.md)

## 开发顺序

按用户能完成的操作划分批次。下列步骤用于定位职责，可在同一批次连续完成。已有机制能覆盖时直接复用，无须为每个步骤建立目录或创建基类。

1. 明确用户入口、目标、验收场景和失败语义。沿源码核对真实调用方、现有公共能力和宿主接口，列出必须始终成立的业务条件。
2. 按[跨端契约变更](architecture.md#跨端契约变更)核对消费者，按[模型选择](schemas.md#何时新增模型)判断需要改变的输入、输出和持久化结构。涉及写入时确定约束与事务范围。新增 ORM 映射时在 [models 入口](../../src/astrophoto_new/database/models/__init__.py) 显式导入。
3. 获准后实现 Repository 的查询与写入，再由 [Service](services.md) 编排业务、事务、资源释放及提交后通知。按需接入 HTTP、MCP 或节点入口。
4. 按独立风险同步测试。按[选择验证范围](../testing.md#选择验证范围)汇总受影响的入口和已有证据，遵守[操作授权](../../AGENTS.md#沟通与协作)。区分静态检查、自动化测试和真实宿主结果。
5. 同步长期技术文档、接口契约及示例，阶段进度和验收证据留在当前 Feature。用户要求评审时使用 [code_review](../../.agents/skills/code_review/SKILL.md)，沿业务链核对后端、协议与测试。评审不自动授权修复。

### 一次业务操作如何组批

以 MCP 按名称创建组合为例，先沿工具声明、输入模型、组合服务和设备查询核对一次调用链。随后在同一批次完成角色互斥、名称批查、事务内成员校验及相关测试。HTTP 仍只接收成员 ID，因此补一条拒绝名称字段的契约用例即可验证这一差异。删除凭据和备份逻辑未变化时复用原有证据。

连续修改同一模块时按[增量探查](../../AGENTS.md#代码质量)核对变化。先用临时 SQLite、进程内 HTTP 或 FastMCP 客户端验证相应行为，再按[重启条件](../../AGENTS.md#开发环境与操作授权)集中加载本批变更。跨端契约未定时单列争议，继续完成不依赖该决定的已授权部分。

## 后端职责划分

按[源码规模与职责](../development.md#源码规模与职责)横向比较业务相近的模块。Service 关注业务操作、事务和任务生命周期，Repository 按查询与写入所需的数据分组，Schema 按契约语义和变化原因组织。同一操作的提交、补偿与释放要能从一个入口追踪。避免用多个 Mixin 共享隐式状态，也无需给每个方法配一层转发类。

以素材导入为例，按实际依赖区分三个落点。

| 位置 | 职责 | 边界 |
|---|---|---|
| [services/media/](../../src/astrophoto_new/services/media/) | 媒体操作、任务和失败恢复编排 | 决定何时调用文件操作、提交或补偿 |
| [services/media/decoding/](../../src/astrophoto_new/services/media/decoding/) | 格式探测与解码 | 按格式处理输入，遵循[媒体保真](media.md)要求，不决定入库 |
| [storage/media/](../../src/astrophoto_new/storage/media/) | 受管路径、文件身份、暂存、发布与清理 | 按[文件所有权](storage.md#文件所有权)操作，不裁决业务状态 |

[存储运行时](../../src/astrophoto_new/storage/runtime.py)验证存储后，将同一根的 `Database` 和 `StorageLayout` 传给服务工厂。正式装配由 [Application](../../src/astrophoto_new/app.py) 为 [build_services](../../src/astrophoto_new/services/__init__.py) 预绑定运行时身份和任务执行器。测试替换工厂时保留这两个位置参数 `(database, layout)`，不要另推数据根。

## 接入一个同时支持 HTTP 和 MCP 的写操作

1. 从[实际装配](../../src/astrophoto_new/host/extension.py)核对 `services`、`routes`、`catalog` 三个入口。正式业务按需接入，测试 Probe 的建表 SQL、权限开关和测试路由只允许在隔离环境中使用。
2. 共享业务输入和输出用 [schemas/common.py](../../src/astrophoto_new/schemas/common.py) 提供的基类。查询字符串由 QueryModel 转换。MCP 外层调用参数、HTTP 请求头、ORM 实体各归所属层。只有共享语义才复用同一模型。
3. HTTP 设备处理器用 [require_services(ctx)](../../src/astrophoto_new/api/dependencies.py) 取得已绑定的服务，不重复借库。MCP 操作在 `with app.storage.acquire() as binding` 内访问 `binding.services`。不要在构造 Catalog 时持有存储。
4. 服务用 `with database.write() as tx` 划定事务，Repository 使用 `tx.session`。按[差量更新](services.md#5-创建与差量更新)在可能提前返回的分支之前登记回读依据。真实变更调用 `tx.changed(scope)`，无变化不通知。
5. 需要回读的写操作显式返回 `Committed(result, reference)`。声明的 HTTP 响应模型及 MCP Operation.output 都指向公开结果，不能暴露包装对象。普通读取直接返回结果。只有已确认提交后的投影失败才转换为 `serialize_response / receipt_invalid`，未知提交由事务层报告。两者都禁止自动重放。
6. MCP 业务按[领域操作接入](mcp.md#领域操作接入)经 registry 装配到 Catalog，分别设置 visible、allowed 和 read_only。公开四入口由 PublicTool 定义。read_only 用于提示，不能代替实际权限检查。HTTP 用 JsonRoute 或 NativeRoute 声明权限、目标和作用域，在 [build_routes](../../src/astrophoto_new/api/registry.py) 组合正式领域。

## 验证重点

- 新领域至少从干净的临时数据根走正式装配，确认路由可达、建表成功并实际读写和重开。不要在验证入口提前导入目标业务模型或补建表，以免掩盖漏注册。

- 公共执行机制在 [Core 集成测试](../../tests_new/integration/core/test_concurrency.py) 验证。取消时仍需等待工作线程并归还租约。调用方分别验证 HTTP 请求编号、MCP 错误和宿主退出等独有行为。
- 事务、回滚和提交后通知在数据库层验证。协议层分别检查[HTTP 契约](../../tests_new/contract/http/)与[MCP 契约](../../tests_new/contract/mcp/)，用提交后输出失败证明不会二次执行。
- 只有跨端行为需要真实共享状态时才联合验证。隔离 Probe 可验证框架，业务交付仍需接入正式开发宿主。用户界面验收由用户完成。

## 测试设计

公共 Python 测试按层级优先、模块次之组织。测试选择取决于要证明的行为。完整归属、命令与 CI 范围见[测试规范](../testing.md#测试所有权)。

| 验证目标 | 实际测试入口 |
| --- | --- |
| 配置、异常、路径、JSON 预算与日志字段筛选 | [Core 单元测试](../../tests_new/unit/core/) |
| 真实文件发布、链接、并发、日志会话与失败清理 | [Core 集成测试](../../tests_new/integration/core/) |
| SQLite 错误分类、建库、事务、时间、通知和快照 | [数据库单元测试](../../tests_new/unit/database/) · [数据库集成测试](../../tests_new/integration/database/) |
| 单件与组合规则、并发裁决、删除保护和提交故障 | [业务规则](../../tests_new/unit/services/equipment/) · [服务集成](../../tests_new/integration/services/equipment/) |
| HTTP 输入、权限、资源释放、并发与跨端响应 | [单元测试](../../tests_new/unit/api/) · [集成测试](../../tests_new/integration/api/) · [契约测试](../../tests_new/contract/http/) |
| MCP 发现、权限和写入结果 | [MCP 契约测试](../../tests_new/contract/mcp/) |
| 应用装配、根保护、MCP 及跨端事务 | [Host](../../tests_new/integration/host/) · [Storage](../../tests_new/integration/storage/) · [MCP](../../tests_new/integration/mcp/) · [Probe](../../tests_new/integration/runtime/test_probe.py) |

协议字段与错误语义归契约测试，真实宿主完整流程归端到端测试。具体 Software 的全部场景由软件独立维护。避免逐个测试私有函数、重复验证框架行为或在不同层重复相同断言。

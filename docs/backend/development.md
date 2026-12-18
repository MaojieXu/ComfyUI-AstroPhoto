# 后端功能接入流程

[架构与所有权](architecture.md) · [模块导航](../backend_new.md) · [测试归属](../testing.md)

## 开发顺序

按当前需求选用步骤。已有机制能覆盖时直接复用，无须为每个步骤建立目录或创建基类。

1. 明确用户入口、目标、验收场景和失败语义。沿源码核对真实调用方、现有公共能力和宿主接口，列出必须始终成立的业务条件。
2. 涉及持久化时先确定 ORM 模型、约束及事务范围，在 [models 入口](../../src/astrophoto_new/database/models/__init__.py) 显式导入，再定义[输入输出 Schema](schemas.md)。按[跨端契约变更](../backend_new.md#跨端契约变更)核对消费者。
3. 获准后实现 Repository 的查询与写入，再由 Service 编排业务、事务、资源释放及提交后通知。按需接入 HTTP、MCP 或节点入口。
4. 按独立风险同步测试。按[开发命令](../development.md#常用命令)和[测试规范](../testing.md#运行与验证)选择验证范围，遵守[操作授权](../../AGENTS.md#沟通与协作)。区分静态检查、自动化测试和真实宿主结果。
5. 独立评审使用 [backend_code_review](../../.agents/skills/backend_code_review/SKILL.md)，复核已授权修复。同步长期技术文档、接口契约及示例，阶段进度和验收证据留在当前 Feature。

## 接入一个同时支持 HTTP 和 MCP 的写操作

1. 从[实际装配](../../src/astrophoto_new/host/extension.py)核对 `services`、`routes`、`catalog` 三个入口。正式业务按需接入，测试 Probe 的建表 SQL、权限开关和测试路由只允许在隔离环境中使用。
2. 共享业务输入和输出用 [schemas/common.py](../../src/astrophoto_new/schemas/common.py) 提供的基类。查询字符串由 QueryModel 转换。MCP 外层调用参数、HTTP 请求头、ORM 实体各归所属层。只有共享语义才复用同一模型。
3. 服务工厂接收 Database。HTTP 存储请求通过 `ctx.storage.services` 调用，MCP 操作在 `with app.storage.acquire() as binding` 内访问 `binding.services`。在执行时重新检查使用权。不要在构造 Catalog 时持有存储。
4. 服务用 `with database.write() as tx` 划定事务，Repository 使用 `tx.session`。需要核账时登记 `tx.reference`。真实变更调用 `tx.changed(scope)`，无变化不通知。退出事务后才可声明已提交，不能在回滚路径发布事件。
5. 需要回读的写操作显式返回 `Committed(result, reference)`。声明的 HTTP 响应模型及 MCP Operation.output 都指向公开结果，不能暴露包装对象。普通读取直接返回结果。只有已确认提交后的投影失败才转换为 `serialize_response / receipt_invalid`，未知提交由事务层报告。两者都禁止自动重放。
6. MCP 业务按[领域操作接入](mcp.md#领域操作接入)经 registry 装配到 Catalog，分别设置 visible、allowed 和 read_only。公开四入口由 PublicTool 定义。read_only 用于提示，不能代替实际权限检查。HTTP 用 JsonRoute 或 NativeRoute 声明权限、目标和作用域，在 [build_routes](../../src/astrophoto_new/api/registry.py) 组合正式领域。

## 验证重点

- 新领域至少从干净的临时数据根走正式装配，确认路由可达、建表成功并实际读写和重开。不要在验证入口提前导入目标业务模型或补建表，以免掩盖漏注册。

- 公共执行机制在 [Core 集成测试](../../tests_new/integration/core/test_concurrency.py) 验证。取消时仍需等待工作线程并归还租约。调用方分别验证 HTTP 请求编号、MCP 错误和宿主退出等独有行为。
- 事务、回滚和提交后通知在数据库层验证。协议层分别检查[HTTP 契约](../../tests_new/contract/http/)与[MCP 契约](../../tests_new/contract/mcp/)，用提交后输出失败证明不会二次执行。
- 只有跨端行为需要真实共享状态时才联合验证。隔离 Probe 可验证框架，业务交付仍需接入正式开发宿主。用户界面验收由用户完成。

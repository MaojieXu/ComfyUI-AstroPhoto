# 测试分层与验证责任

本文定义按风险选择验证层及证据边界；环境准备与具体命令见[开发与验证](setup-and-testing.md)，发布门禁见[双包发布](publishing.md)。测试结构、宿主或外部进程边界变化时同步更新。

| 层次 | 入口 | 可以证明 | 不能单独证明 |
| --- | --- | --- | --- |
| 单元 | `tests/nodes/`、`tests/backend/`、`mcp/tests/` | 节点 Schema、领域规则、失败和资源责任；MCP 使用内存 Client 和 HTTPX 替身 | 实际宿主、网络及外部软件行为 |
| HTTP 集成 | `tests/integration/` 非 host | aiohttp 路由、真实请求解析、状态与数据库/文件副作用 | ComfyUI 实际加载或真实跨进程部署 |
| 浏览器组件 | `frontend/tests/` | Vue 交互、请求失败、组件状态及部分真实构建加载 | 不同宿主版本或真实处理结果 |
| 真实宿主 / 外部软件 | `tests/integration/` 的 host 标记、`frontend/tests/host/` 及对应隔离测试 | 指定版本和环境中的注册、工作流、UI 或 CLI 行为 | 其他版本、平台和未执行场景 |
| 打包和契约 | `tests/packaging/`、`scripts/api_inventory.py` | 双包边界、文档链接、HTTP 注册与 MCP 声明 Schema 的快照 | 全字段业务语义或实际目标环境运行 |

契约变更应验证生产者和真实消费者，以及适用的无效输入、冲突、状态变化、副作用、清理和恢复；不要为过时测试保留废弃行为。标明环境、测试替身、执行范围和实际结果。宿主、Siril、Desktop 或物理卷未实际参与时不得声称相应实机通过。Feature 的测试方案与一次性证据保存在其 `TEST.md` 和资源目录，不放入长期规范。

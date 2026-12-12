---
name: mcp-develop
description: 开发和审查 AstroPhoto 内置 MCP 工具；通过宿主和扩展公开 HTTP 接口接入能力，维护协议、发现、日志、错误和文档契约。
---

# MCP 工具开发

仅用于新增或修改 AstroPhoto MCP 工具。先确认业务能力已有稳定的扩展 HTTP API 或已迁入宿主注入的公开业务服务；MCP 不导入业务实现模块，不访问业务数据库或文件系统内部状态。 [MCP 集成](../../../docs/modules/mcp.md) · [工具契约](../../../docs/api/README.md) · [架构职责](../../../docs/architecture.md)

## 流程

1. **确认契约。** 在[HTTP 参考](../../../docs/api/README.md#按需生成)找到现有接口，核对认证、输入、输出、错误码、任务和文件副作用。没有公开接口时先按 [http-develop](../http-develop/SKILL.md) 增加并验证；不要在 MCP 中复制业务实现。
2. **接入工具。** 工具注册位于 `src/astrophoto/mcp/tools/`，通过 `api/http.py` 的 `HTTPSession`/公开客户端调用。已迁入共享业务服务的工具只调用宿主注入的 `HostServices`，未迁移工具仍走公开 HTTP；不要为同一能力保留两条路径。保持渐进式发现：分类、工具 Schema、`call_tool`。工具说明要描述真实副作用和危险操作，不伪造成功或持续在线状态。
3. **处理状态。** 长任务返回操作 ID、真实阶段/计数和取消/重试能力；提交回执不明时先查原任务，不重复执行。分页、确认句柄和结果引用按现有协议处理。
4. **诊断与错误。** 使用 `astrophoto.mcp.runtime.runlog` 记录 `call_id`、工具名、结果和错误码；不记录请求正文、凭据、素材内容或完整路径。Agent 协议错误使用 `CODE: English`，不要求前端翻译。
5. **连接与身份。** 服务说明要求 Agent 在首次 AstroPhoto 工具调用前调用一次 `connect(role)`；角色是自报、可辨认的名称，不是认证，不代表持续在线。不得按地址猜测身份。
6. **验证与文档。** 运行 MCP 测试、工具 Schema/示例生成、错误/分页/取消/恢复路径；修改工具或 Schema 后重新生成 `docs/api/mcp` 和 API 清单。真实客户端连接和断开必须在对应客户端上单独验证，不能用内存 Client 代替。

## 边界

- MCP 位于 `src/astrophoto/mcp/`，与业务核心同包。默认只使用宿主/扩展的公开 HTTP 和自身协议数据；不得直接读写业务库或自建 SQLite/SQLAlchemy 索引（`tests/packaging/test_library_architecture.py` 对整个 MCP 层做否定式断言），也不得导入业务实现模块（`tests/packaging/test_mcp_service_boundary.py` 会阻断）。当前获准的进程内入口是 `2026-12-12_后端架构精简与MCP深度整合` Feature 中按 Step 迁入 `HostServices` 的工具（含 Step 01 的 `equipment_get`）。这些工具绑定实例身份、每次调用取当前就绪服务、失败不转查其他实例；缺注入时返回 `HOST_NOT_BOUND`。迁入后的工具不回退 HTTP。Step 01–06 已迁移 `equipment` 域 10 个工具（经 `HostServices.equipment` 的 `page`/`resolve`/`create`/`impact`/`delete`）、`library` 域 16 个工具（经 `HostServices.library`、`HostServices.imports`，导入类工具以实例凭据回查任务）与 `projects` 域 10 个工具（经 `HostServices.projects`，创建先绑定实例，删除缺少确认句柄时拒绝），其余 23 个工具仍走公开 HTTP。管理类 HTTP 客户端已全部退出。新增类似能力前先取得用户许可并更新契约文档，不要自行扩大。
- 不在 MCP 中实现一套独立的业务规则；校验在 HTTP 边界和领域层，MCP 只做协议适配和编排。
- 用户可撤销/危险的画布、素材或项目操作必须提供真实确认和回查，不在 MCP 中直接提交不可逆动作。
- 当前真实客户端兼容性需记录版本和实际结果；未验证的客户端保留“未验证”，不写成已支持。

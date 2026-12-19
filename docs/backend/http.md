# HTTP 接入与目标身份

设备和组合路径使用 `/equipment/12`、`/equipment-setups/7` 形式的正十进制整数，不允许前导零。成员 ID 和写入回执中的业务 ID 均为 JSON 整数。目标按名称读取仅用于 MCP，HTTP 按名称查列表使用 `exact_name`。

[后端导航](README.md) · [开发环境](../development.md#开发实例) · [测试规范](../testing.md#运行与验证)

## 已注册接口

[根入口](../../__init__.py)通过[宿主装配](../../src/astrophoto_new/host/extension.py)调用 [build_routes](../../src/astrophoto_new/api/registry.py)。下表省略 `/astrophoto/v1`。响应字段见[状态模型](../../src/astrophoto_new/schemas/status.py)。

| 操作 | 身份要求 | 结果 |
|---|---|---|
| GET /status | Local，首次或重连不附旧目标 | 总体状态、runtime_id、storage、mcp 摘要和 capabilities。能报告时即使降级也返回 200 |
| GET /mcp | Local、Runtime | 同一控制器的监听状态、transport、url、recent_clients、error，不要求开库 |
| POST /mcp/retry | Local、Runtime、同源浏览器，正文 `{}` | 返回完整状态。200 表示取得尝试结果，检查 mcp.status，重读详情后才能使用 URL |
| 已声明的存储读写 | Local、Runtime、Instance | 在取得实际租约时核对库身份。当前 Probe 只在[隔离测试](../testing.md#真实宿主验证)注册 |
| [素材和媒体路由组](../../src/astrophoto_new/api/registry.py) | 可信回环、同源浏览器、Local、Runtime、Instance；上传使用原始字节流 | 按正式分组及状态能力调用；长任务按[原操作核账](../contracts.md#长任务核账) |

Local 为 `X-AstroPhoto-Local: 1`，Runtime 和 Instance 分别为 `X-AstroPhoto-Runtime-ID` 和 `X-AstroPhoto-Instance-ID`。不要把这些头附加到宿主原生请求。浏览器目标用 BrowserTarget 显式声明。MCP 协议调用不模拟这些头。

1. 先检查可信部署、回环、来源、调用者及 Local。无权限返回 403，不泄漏目标。
2. 缺失必需身份头返回 422 INVALID_REQUEST。重复、空值、运行时或库不匹配返回 409 TARGET_INSTANCE_MISMATCH。必需存储未打开返回 503 STORAGE_NOT_OPEN。
3. 写操作使用发起时的身份，不能把旧草稿重新绑定到另一个库。重连先读状态，同库也要重新核对记录版本。结果未知先在原目标回读。
4. 按业务路径传入父子身份、调用范围及允许的任务种类。导入取消不得命中导出任务。用真实路由提交请求并核对状态变化，仅检查路径集合无法发现漏参。

只有 storage.status 为 ready 时才提供非空 instance_id。GET /status 和 POST /mcp/retry 从同一组已安装路由生成 capabilities。缺失的键表示未装配。存储不可用或关闭中时，已装配能力返回 available=false 和 storage_in_use 或 storage_unavailable。单独的 MCP 监听失败不禁用设备 HTTP。响应禁用缓存，JSON 的 request_id 与 X-Request-ID 对应。

## 设备与组合

[单件](../../src/astrophoto_new/api/routes/equipment.py)路径为 `/equipment`，能力键为 equipment。[组合](../../src/astrophoto_new/api/routes/equipment_setups.py)路径为 `/equipment-setups`，能力键为 equipment_setups。以下以 R 代表任一路径。每组七项一起装配，均要求 Local、Runtime 和 Instance，拒绝 Agent 头。ComfyUI 实例上的查询示例为 `GET /api/astrophoto/v1/equipment?type=camera&status=active&limit=20`。

| 请求 | 输入与成功结果 |
|---|---|
| GET R | q、status、sort、after、limit。单件另有 type。200 返回 items、total 和 next_cursor |
| POST R | [创建模型](schemas.md#设备与组合的共享契约)。201 返回新详情，组合另存也走创建 |
| GET R/{id} | 200 返回详情。停用后仍可按 ID 读取 |
| PATCH R/{id} | expected_version 与变更字段。200 返回最新详情，启停修改 status |
| GET R/{id}/usage | 200 返回 counts、items、next_cursor。单件可按 equipment_setup 筛选 relation。组合省略 relation，按 after 翻阅关联素材；单件默认先列组合再列素材 |
| GET R/{id}/deletion-impact | 200 返回版本、计数和阻止项，仅允许删除时返回 confirmation |
| DELETE R/{id} | JSON 正文提交 expected_version 和 confirmation，204 无正文，保留 X-Request-ID |

GET 禁止请求体，写操作必传 JSON 对象。公开冲突及回读语义见[错误契约](../api/README.md#新后端-http-错误契约)。接口不暴露 ORM 内部字段。

## 10. HTTP 接入

在 `api/routes/<领域>.py` 声明路由，由 [build_routes](../../src/astrophoto_new/api/registry.py) 显式汇总。额外注入的路由和正式路由一起预检。宿主不负责维护领域清单，不通过扫描自动注册。权限与请求日志只作用于本扩展的处理器，不向宿主安装拦截其他路由的全局中间件。

用 [register_routes](../../src/astrophoto_new/api/router.py) 将完整路由批次注册到宿主的 `web.RouteTableDef`。前缀为 `/astrophoto/v1`，由宿主添加 `/api` 别名。固定路径优先，注册前检查冲突。同一路由表重复注册相同路径集合会复用原 Runtime。

| 环节 | 使用方式 |
| --- | --- |
| [权限](../../src/astrophoto_new/api/middleware/security.py) | 先校验可信部署、环回来源与业务域，再用可选 `caller=CallerKind.AGENT` 或 `BROWSER` 限制调用者。调用者标记不授予权限。需要浏览器同源证据时使用 `SAME_ORIGIN`。 |
| [依赖](../../src/astrophoto_new/api/dependencies.py) | `Scope.RUNTIME` 不取得存储租约，`OPTIONAL` 在库已打开时持有租约，`STORAGE` 必须取得租约。Runtime ID 约束运行实例，Instance ID 与租约内的实际库核对。 |
| [输入](../../src/astrophoto_new/api/request.py) | `JsonRoute` 声明路径、查询和正文模型。使用 [公共 Schema](../../src/astrophoto_new/schemas/common.py)，拒绝重复查询参数。JSON 以路由和宿主有效字节上限中较小者为准，宿主上限为零时只用路由预算。 |
| [输出](../../src/astrophoto_new/api/response.py) | JSON 按声明模型投影，204 无正文。路由在业务确认提交后可返回 [Committed(result, reference)](../../src/astrophoto_new/core/receipts.py)。同步处理器不能返回协程。原生上传、二进制与 WebSocket 使用 `NativeRoute`，发送前调用 `await reply.prepare(request, stream)`。 |
| [错误](../../src/astrophoto_new/api/errors.py) | 按 [HTTP 公共契约](../api/README.md#新后端-http-错误契约)映射状态与响应头。输入模型校验统一为 422 `INVALID_REQUEST`，领域校验由 Service 裁决。保留宿主正文上限等原生 4xx 状态。 |
| [日志](../../src/astrophoto_new/api/middleware/logging.py) | 请求编号关联工作线程及响应。`action` 由方法和路径模板生成，例如 `get_equipment_id`。事件循环筛选轮询，实际日志写入交给工作线程。 |

同步业务在线程内获取和释放存储。异步处理器需要执行同步工作时使用 [公共执行器](../../src/astrophoto_new/core/concurrency.py) 的 `await run_blocking(work, source="http")`。取消后跳过尚未开始的工作，已开始的工作结束后再释放外层资源，迟发错误关联原请求编号。客户端断开与服务端任务取消需分别验证。

### 正文读取边界

- 先授权再读取。路由预算为 0 禁止非空正文，宿主限制为 0 则表示宿主不另设上限。宿主更严格或与路由相同且超限时返回 413，路由超限使用声明的输入错误状态，默认 422。
- 已知长度超限时尽早拒绝。未知长度按预算分块，不把完整正文复制到应用缓冲区后再判断。上游通过 Request.read() 缓存后，仍要复核实际长度、内容类型和路由限制。直接消费底层流且未缓存的上游无法由此恢复。
- [公共 JSON 解码](../../src/astrophoto_new/core/json_codec.py) 负责严格对象解析。缺省正文、顶层非对象、非法 JSON 和字段错误由请求适配层分别映射。参见[模型契约](schemas.md)。

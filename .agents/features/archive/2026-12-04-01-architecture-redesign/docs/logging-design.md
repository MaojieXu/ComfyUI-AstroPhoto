# AstroPhoto 公共日志写入设计

本文是架构重设计的技术方案。宿主和独立 MCP 分别在自己的进程内记录事件，使用统一字段和关联规则。浏览器与 MCP 继续通过共用 HTTP API 执行业务。诊断查询和导出可以通过受信本机接口读取已有日志。

## 为什么在执行点记录

| 写入方式 | 对 AstroPhoto 的影响 |
| --- | --- |
| 每次通过 HTTP 提交日志 | 写入依赖日志服务能访问。MCP 查找宿主失败时，仍需要独立的本地记录。 |
| `print()` 到标准输出，由其他进程接收 | 依赖接收方持续捕获并解析输出。MCP 的 `stdout` 传输协议消息，诊断文本可走 `stderr`。 |
| 在执行点调用公共 logger，进程自行写文件 | 各进程都可以记录成功、失败与耗时。写入器统一处理编码、排队、轮转和错误。 |

采用第三种。宿主和 MCP 各配置一个进程内日志写入器，避免并发追加同一个文件。Python 3.12 的 `QueueHandler` 和 `QueueListener` 可把 I/O 移到后台线程。Siril 的进程输出由适配器捕获并提取受控诊断字段。 [Python 多进程与日志](https://docs.python.org/3.12/howto/logging-cookbook.html#logging-to-a-single-file-from-multiple-processes) · [Python 队列处理器](https://docs.python.org/3.12/library/logging.handlers.html#queuehandler) · [MCP stdio 传输](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports#stdio)

## 写入流程

```mermaid
flowchart LR
    Calls["HTTP、MCP 调用与执行步骤"] --> Event["创建结构化事件"]
    Event --> Fields["附上关联编号<br/>选择允许记录的字段"]
    Fields --> Queue["各进程的有界队列"]
    Queue --> Writer["后台写入器<br/>批量追加与轮转"]
    Writer --> Files["runtime/logs/<br/>宿主和 MCP 的独立文件"]
    Writer -. 无法落盘 .-> Diagnostic["宿主日志或 MCP stderr"]
```

1. **入口建立上下文。** 宿主启动和关闭、每次 AstroPhoto HTTP 请求、每次 MCP 工具调用都记录开始和结束，包括权限拒绝、参数校验、目标不可达和取消。HTTP 请求在公共入口捕获一次，工具调用在 MCP 分派边界捕获一次。
2. **执行者记录自己负责的步骤。** 导入用例记录预检、复制、登记和结果，节点和软件适配器记录处理及发布。按业务步骤记录，批处理可用计数表示重复项，识别到的单项失败带可查的条目编号和错误码。
3. **在入队前固定事件内容。** 读取当前调用上下文，取事件发生时间，完成字段筛选。异步任务提交时把关联编号随任务传递。当前 HTTP 分派使用的 `asyncio.to_thread()` 可传播调用上下文，独立线程池或重启后恢复的任务需从任务参数或回执恢复关联。 [宿主 HTTP 分派](../../../../../astrophoto/api/dispatch.py#L76) · [Python 线程上下文传播](https://docs.python.org/3.12/library/asyncio-task.html#asyncio.to_thread)
4. **后台按批落盘。** 写入器按队列顺序将事件追加到本进程的 UTF-8 JSON Lines 文件，一行一条记录。正常关闭时先停止接收新业务，再记录已知终态、排空并刷新日志。异常退出时可能缺少在队列里或尚未写完的记录，读取时识别不完整的末行。 [JSON Lines 格式](https://jsonlines.org/)
5. **故障可查。** 队列满时业务调用无需等待磁盘，写入器记录丢弃计数，并尽力将关键失败通过限频的宿主日志或 MCP `stderr` 报告。目录未就绪、无权限、磁盘满或写入失败时也走这条诊断路径。保留原始业务结果，日志恢复后报告缺失记录和中断原因。 [Python 队列满时的默认行为](https://docs.python.org/3.12/library/logging.handlers.html#logging.handlers.QueueHandler.emit) · [OWASP 事件收集与故障验证](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html#event-collection)

## 事件与关联编号

| 字段 | 用途 |
| --- | --- |
| `timestamp`、`source`、`level` | 记录事件发生时的 UTC 时间、来源模块和级别。 |
| `event`、`phase`、`outcome` | 记录操作或步骤、开始或结束阶段、结束时已知的结果。结果区分成功、拒绝、失败、取消、部分成功和待确认。 |
| `duration_ms`、`error_code` | 在结束事件中记录耗时，失败时附安全错误码。耗时使用单调时钟。 |
| `trace_id` | 关联一次用户动作或一次 MCP 工具调用涉及的多条请求。 |
| `call_id`、`request_id`、`operation_id` | 分别定位 MCP 调用、宿主请求和后台业务操作。节点或处理任务沿用已有的运行编号。按事件实际已知的编号填写。 |

MCP 在目标探测前生成调用编号和关联编号。进入宿主的业务请求建议用 W3C `traceparent` 传播关联编号。宿主仍为每个请求生成自己的 `request_id`，并在任务接收或提交事件中关联 `operation_id`。收到无效追踪头时生成新的关联编号。关联编号只用于诊断。即使 HTTP 回执丢失，只要宿主已收到请求并成功写入，仍可按关联编号查询。任务终态以原任务接口为准。 [W3C Trace Context](https://www.w3.org/TR/trace-context/#traceparent-header) · [OpenTelemetry 日志数据模型](https://opentelemetry.io/docs/specs/otel/logs/data-model/)

记录字段采用允许清单，诊断摘要经过筛选和限长。凭据、完整请求与响应、素材内容和外部进程原始输出留在各自的受控边界。公开诊断使用错误码、操作阶段、计数和相关编号。 [OWASP 应排除的日志数据](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html#data-to-exclude)

下面是素材登记完成时的一条日志示例。

```jsonl
{"timestamp":"2026-12-04T20:00:01.230Z","source":"host.assets","level":"INFO","event":"import.register","phase":"finished","outcome":"succeeded","duration_ms":23,"trace_id":"3f572c06f7524a59a8537124a4dca916","operation_id":"722c81a5-c03e-4c9b-ac52-62c81bd713fb"}
```

下表展示一次导入在不同阶段留下的记录。

| 所在进程 | 最后可以查到的记录 | 判断依据 |
| --- | --- | --- |
| MCP | 连接失败，并带有 `call_id` | 在未连上宿主时也能查到错误，记录里尚无宿主请求编号。 |
| 宿主 | 请求已受理并返回 `operation_id` | 可以回查原导入任务，文件复制和数据库登记可能仍在运行。 |
| 宿主后台任务 | 复制、登记和任务终态 | 用公开素材接口独立验证登记和文件可用性。缺少结束事件时保留待确认状态。 |

## 文件轮转与保留

- 宿主写入有效数据根的 `runtime/logs/host/`，MCP 写入其明确配置的数据根下的 `runtime/logs/mcp/`。每个进程使用独有的运行标识和文件名。MCP 无需连接宿主即可使用已准备且可写的日志位置。
- 建议按写入大小和 UTC 日期轮转，单文件起始上限可取 5 MiB，再按实际日志量核对。长期保留按数据目录生命周期要求执行。**同一数据根的宿主与 MCP 日志合计最多 100 MiB，最多保留 7 天。** 单进程轮转处理器只能控制自己的文件，合计上限由该日志目录的共同清理规则执行。 [数据目录的运行与恢复要求](../../../../../docs/product/场景/AstroPhoto 数据目录 生命周期.md#13-运行与恢复) · [Python 文件大小轮转](https://docs.python.org/3.12/library/logging.handlers.html#rotatingfilehandler)
- 后台写入器按批在日志目录的协调锁内核算空间、清理后再追加，避免两个进程分别通过容量检查后一起超限。先清理过期文件，仍缺空间时按时间清理最旧的已关闭文件。每个写入器负责轮转自己的活动文件，清理器只处理能确认写入已经结束的文件。无法释放足够空间时报告日志写入受限。
- 过期检查在启动和运行期间执行。所有进程停止时，待下次启动继续清理。日志写入器只使用已确认的路径，数据目录的创建和打开仍由存储用例负责。

## 验收场景

| 场景 | 预期 |
| --- | --- |
| Pi 经 MCP 导入照片 | 按 `trace_id` 查到工具调用、HTTP 请求和导入步骤，按 `operation_id` 通过独立 API 确认结果。 |
| MCP 在宿主离线时调用 | 指定数据根可写时，MCP 文件记录连接失败。stdio 工具仍能返回有效协议消息。 |
| 回执丢失或重启 | 已知的关联编号能定位最后一个确认完成的步骤，原任务查询给出实际状态。 |
| 多进程同时写和轮转 | 各写各自文件，同一数据根合计符合保留规则，活动文件和正在写入的记录受到保护。 |
| 队列满、磁盘满或无权限 | 有可见的诊断或缺失计数，业务结果仍可查询，恢复写入后能定位中断。 |
| 清理和诊断导出 | 清理仅覆盖符合条件的日志。导出范围限定到用户选定的联调，并核对日志字段没有凭据、正文和素材内容。 |

首轮实施可沿 HTTP、MCP、素材导入验证一次完整链路，再接入宿主生命周期、节点与外部软件步骤。具体队列容量、写入批次、轮转大小与两套发行构件中的共享代码位置，按联调和性能结果确定。

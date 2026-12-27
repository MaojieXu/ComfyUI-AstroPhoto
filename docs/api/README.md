# 接口参考

## 查询接口

`GET /software` 返回 `revision` 和软件列表 `items`。`enabled` 表示用户选择，`available` 决定节点可用性，`groups[].titles` 包含实际派生标题。内置包 `external` 为 null，外部包提供 status、path、source、version 和 download_url。同源运行时 `POST /software/{id}/detect` 提交空对象，`POST /software/{id}/validate` 提交 path，均只返回探测结果。

每个软件的 `settings` 按 Bundle 声明顺序返回控件，未声明时为空数组。每项包含 id、control、双语 title 和 description、default、value、choices、min、max、unit 和 advanced。控件类型为 `toggle`、`select` 或 `integer`。

`PUT /software/{id}/program` 必填 `expected_revision`，另提交 `path`、非空 `settings` 或两者。提交路径时重新验证程序，null 恢复自动检测。省略路径会保留当前选择。例子 `{"expected_revision":3,"settings":{"idle_timeout_seconds":120}}` 仅修改空闲时长。未声明的选项、错误类型和越界值返回 422。整次修改一起保存，成功返回完整目录。版本冲突返回 409，重读后保留本页修改供用户复核。

`astrophoto.software` 通知携带 `runtime_id` 和 `program_changed`。当前运行时的客户端重读目录，有效程序改变时同时使节点预览失效。同路径替换可执行文件后重新验证并保存，也可能在配置版本不变时触发失效。

工作台通过 ComfyUI 同源 HTTP 访问扩展。下表省略前缀 `/astrophoto/v1`，宿主同时提供 `/api/astrophoto/v1`。实际范围由[正式路由注册](../../src/astrophoto/api/registry.py)决定。请求头和准入条件见[身份矩阵](../backend/http.md#已注册接口)。

| 任务 | 调用与结果 |
| --- | --- |
| 首次连接或重连 | 带 `X-AstroPhoto-Local: 1` 调用 `GET /status`，取得运行时身份、存储状态、MCP 摘要和能力。缺失的能力未装配，已装配时检查 `available` |
| 软件管理 | 运行时身份访问 `GET /software`。同源浏览器携相同身份向 `PUT /software/{id}/enabled` 提交布尔值 `enabled` 和整数 `expected_revision`。两者均返回 `revision` 和完整 `items`，包括双语名称与说明、状态、实际类型列表和基础节点分组数量。与环境设置共用版本，冲突或结果不明时重读。停用后 MCP 在分页前过滤，并对指定类型的定义、添加和工作流写入返回 `SOFTWARE_DISABLED` |
| 查看 Agent 连接信息 | 加当前运行时身份调用 `GET /mcp`，读取实际监听 URL 和最近活动 |
| 重试监听 | 同源浏览器携运行时身份向 `POST /mcp/retry` 提交 `{}`。检查返回状态中的 `mcp.status`，成功后重读详情 |
| 管理[设备与组合](../modules/equipment.md) | 带本机标记及当前运行时、存储双身份访问 `/equipment` 和 `/equipment-setups`。见[方法与参数](../backend/http.md#设备与组合) |
| 管理素材及查看任务 | 从 [HTTP 组和来源](../backend/http.md#已注册接口)或 [MCP 素材操作](../backend/mcp.md#素材操作)进入。先查运行时能力或可见目录，回执未知按[原动作核账](../contracts.md#长任务核账) |

## 节点图像显示

基础节点用 `POST /nodes/members` 读取现有代次的成员名称。请求使用与节点渲染相同的引用对象。响应只包含有序成员名称及公共请求编号，预览不提交素材任务。`POST /nodes/pick-source` 仅供软件设置选择程序。`POST /cache/sync` 的来源节点可附带素材库定位符 `asset_locator`，同步时创建独立快照。

`POST /nodes/render` 属于 canvas_cache，使用同源浏览器、本机标记、运行时和存储身份。仅按当前已发布的引用渲染，不接收文件路径，不调度节点。

```json
{
  "source": {"canvas_id": 2, "node_id": "4", "generation": 16, "port": "result.1"},
  "mode": "normal",
  "linked": true
}
```

1. `source` 为回执指定的精确引用，序列端口的成员后缀从 0 起。可选 `baseline` 同形且必须同画布。检查器默认各用自身曲线，选择统一拉伸时才传入基准，通道兼容时共用基准曲线。MCP 的 `compare_preview` 默认 `stretch_scope="independent"`，用 `"shared"` 显式选择前图曲线。引用过期或不存在返回 404，前端提示刷新。
2. `mode` 取 none、normal 或 strong，分别为线性、常规和可能裁切高光的背景诊断拉伸。`linked` 控制通道联动。`viewport` 可用于 NPY、原生矩阵和 FITS 的显示。省略时返回整图，`[宽, 高]` 表示等比缩小到指定边界，不放大。`[x, y, 宽, 高]` 表示从左上角零起点按所在层像素取矩形，宽高为正且不得越界。矩形可传 `level` 0～6，默认 0 为原图，各边除以 2 的 level 次方后向上取整。后端沿用全图显示曲线，按原图坐标分块映射和 BOX 重采样。第 0 层单像素请求也只返回显示字节。
3. 响应为 `application/octet-stream`，从左上角逐行紧密排列灰度或交错 RGB。`X-AstroPhoto-` 前缀下的 `Width`、`Height` 是本次返回尺寸，`Original-Width`、`Original-Height` 是原图尺寸。`Channels` 为 1 或 3，`Pixel-Format` 固定为 `uint8`。`Independent` 为 1 表示通道不匹配而独立拉伸，`Placement` 为相对输入原图的放置区域，与请求视口分开。
4. `astrophoto_result` 由 V3 节点交付，包含当前画布、节点、类型、代次、种类、试算标记、端口、参数与直接上游引用。[宿主节点回执](../../src/astrophoto/host/nodes/views.py)中的 `node_id` 保留 ComfyUI 执行节点 ID（子图路径可含冒号）；节点结果存储与 HTTP 缓存引用使用点号分隔的 ID。每个序列端口记录成员总数，单帧试算另记原始帧号；目录或序列的首成员为 `.ser` 时，对应端口不可预览。临时预览目标仅回传代次，取图不依赖 History 内嵌图片。

## 画布缓存目录

能力 `canvas_cache` 由前端扩展使用，侧栏关闭时也会工作。以下接口要求同源浏览器、本机标记、运行时和存储身份。无需保存或执行工作流。

仅为已打开且包含至少一个 AstroPhoto 节点的工作流创建缓存。前端通过宿主节点目录识别类型，后端按本次扩展注册的类型核对。子图内的节点也参与判断，修改显示标题不影响归属。混合画布为全部节点建目录。删除最后一个 AstroPhoto 节点时清理整个画布缓存，其他节点仍在画布上。

| 操作 | 调用与结果 |
| --- | --- |
| 创建、更新 | `POST /cache/sync` 提交完整快照，如 `{"canvas":"M31","nodes":[{"type":"AstroPhotoFileSource","name":"导入文件","id":"1"}]}`。按原生编号创建、改名或移除节点目录，成功返回 200 和 `canvas_id`（当前宿主会话内的整数，未建目录时为 `null`）。无 AstroPhoto 节点的完整快照会清理该目录，传 `null` 表示尚未加载，不创建或删除目录 |
| 画布改名 | 同一请求附带原名 `previous`。重命名目录保留内部文件，目标已存在且与原目录冲突时返回 409 |
| 关闭或删除画布 | `POST /cache/close` 提交 `{"canvas":"M31"}`，移除对应缓存树，成功返回 204 |
| 查询磁盘 | `GET /cache` 返回画布名及编号到标题的映射，例如 `{"canvases":{"M31":{"1":"测试"}}}`，另带请求编号 |

上例在开发数据根下创建 `cache/M31/测试 #1/`。各来源节点都使用标题和宿主数字编号，子图内使用父编号和子编号（如 `#3.1`）。画布名保留工作流相对目录，去掉末尾扩展名，路径分隔符和 Windows 非法字符转义为可读文本。仅恢复标签时等待宿主加载画布内容再判断。

节点执行时隐藏控件将同步返回的 `canvas_id` 作为 `astrophoto_canvas_id` 传入 Prompt，不写入工作流。节点目录下按需创建 `temp/<批次>/`、`output/<批次>/` 和 `preview/<批次>/`。一次运行的文件整体发布，读取方通过引用取得路径。改名保留编号，删除后重开分配新编号。失效文件会使宿主重新计算。文件引用仅在当前会话有效。

切换画布、刷新页面和浏览器断开均保留缓存。应用在取得数据根锁后清空上次残留，关闭时在请求排空后移除缓存，宿主直接退出 Python 时也尝试清理。强制终止或文件被占用时可能留到下次启动。仅在 `cache/` 存放可丢弃数据。同名画布共享同一路径，目录存在不能证明计算结果可复用。

启动清理或建目录失败时，宿主和其他业务继续运行。`GET /status` 中的 `canvas_cache` 返回 `available=false` 和 `reason_code=cache_unavailable`，缓存接口返回 503 `CACHE_UNAVAILABLE`。解除文件占用等故障后重启，清理成功才恢复读写。

刷新后直接关闭尚未加载的后台标签，也会按名称清理其缓存。单个画布请求失败时保留原同步状态，继续处理其他画布，在下一次变更或重连时重新同步。

## MCP 调用方式

Agent 连接[内置 MCP](../modules/mcp.md)，先调用 `usage_guide` 和 `list_tool_categories`。分类为空时报告暂无可用业务，不通过写入检查连接。向 `list_category_tools` 传入 `{"category":"equipment","names":["equipment_list"]}` 读取查询参数定义，再用 `call_tool` 调用授权操作。以下为查询设备的参数。

```json
{"name":"equipment_list","arguments":{"limit":10}}
```

[业务注册](../../src/astrophoto/mcp/registry.py)决定发现范围。协议失败与工具执行错误分别处理，见[发现与调用](../backend/mcp.md#发现与调用)。工具错误与 HTTP 共用受控业务详情，不套用 HTTP 状态码。

## 新版 MCP 最近活动

`GET /mcp` 的 `recent_clients` 按最近活动排序。每项包含客户端声明的 `name`（未提供时为 null）、UTC 时间 `last_seen` 和是否仍有工具调用的 `active`。同名合并仅用于展示，不能证明身份、持续在线或执行成功。并发调用全部结束后才撤销“调用中”。

监听器在内存中保留最多 10 个名称，空闲 30 分钟后过期，监听器关闭即清空。浮层展示最近 3 条，打开期间接收 `astrophoto.mcp.activity` 事件，核对 `runtime_id` 后重读详情。相对时间在本地更新，不轮询或持久化。

## 新后端 HTTP 错误契约

扩展 JSON 响应中的 `request_id` 与 `X-Request-ID` 相同。失败时 `error` 含 `code`、`message`，可附 `stage`、`reason_code` 和筛选后的 `details`。原生响应发送前发生错误时，`X-AstroPhoto-Error-Code` 与 JSON 错误码一致。见[状态映射](../../src/astrophoto/api/errors.py)和[公开详情](../../src/astrophoto/core/errors/details.py)。

`code` 和经筛选的详情用于程序判断。`message` 是受控英文说明，MCP 可以补充具体恢复步骤。前端按稳定事实本地化，跨端测试对比共同事实，不要求提示逐字一致。参数错误可返回 `details.validation_type`、单个 `field` 或声明字段对 `related_fields`，HTTP 可附 `location`。服务层的 `details.fields` 仍为字段与原因的映射。

`GET /mcp` 的监听器状态与 HTTP 请求失败分开。监听器 `INVALID_CONFIG` 可附 `error.fields` 数组，只含 `port` 和 `graceful_shutdown_seconds` 中失败的字段名。未知时省略，不返回配置值。`PORT_IN_USE` 单独表示端口占用。

| 场景 | HTTP 与公开信息 |
| --- | --- |
| 权限不足、记录不存在 | 403、404 |
| 协议输入错误 | 422 `INVALID_REQUEST`，包括缺失字段、非法类型、未知键和重复查询参数。超过宿主有效上限返回 413 |
| 设备业务字段校验失败 | 422 `EQUIPMENT_VALIDATION_FAILED`，`details.fields` 只含声明字段与允许的原因，如 `{"after":"invalid_cursor"}` |
| 设备冲突 | 409 `EQUIPMENT_CONFLICT`，`details.reason` 限于 `name_taken`、`type_locked`、`inactive_member`、`in_use` 和 `confirmation_invalid` |
| 版本冲突 | 409 `REVISION_CONFLICT`，需要另存时保留 `details.reason = save_as_required` |
| 提交结果未知 | 409 `WRITE_UNCONFIRMED`，`commit_database / commit_outcome_unknown` |
| 已确认提交但响应投影失败 | 409 `WRITE_UNCONFIRMED`，`serialize_response / receipt_invalid` |
| PostgreSQL 忙碌、数据库不可用、磁盘不足 | 423 `DATABASE_BUSY`、503（如 `DATABASE_INVALID`）、507 `INSUFFICIENT_DISK_SPACE` |
| 未预期异常 | 500 `INTERNAL_ERROR`，不公开 SQL、原始输入、路径或堆栈 |

两种 `WRITE_UNCONFIRMED` 都先核对结果。按返回的 `operation_id`、`record_id` 或 `resource_id` 查证，保留请求编号，不自动重放写入。

## 图像素材与原生 IMAGE

外部图像预检使用 `action=to_zarr`、`internal_format=zarr`，素材概要可返回 `source_node_type=AstroPhotoFileSource`。节点预览按上文的字节协议读取，MCP 的 node_preview 操作沿用原参数，矩阵返回 PNG8。

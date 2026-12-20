# 前端 HTTP 通信与错误处理

设备和组合的 ID、成员引用及写入回执 resource_id 使用正安全整数。前端模型保留 number，仅 URL、DOM 属性和树节点键使用文本。组合与单件可能拥有相同编号，缓存和导航必须区分资源类型。运行时、库及请求标识保留字符串。

[前端导航](README.md) · [运行时](runtime.md) · [后端 HTTP](../backend/http.md) · [错误契约](../api/README.md#新后端-http-错误契约)

## 请求与错误

- AstroPhoto 业务服务只传扩展内相对路径。公共通信层维护扩展 API 前缀和本地请求头，宿主处理代理路径、用户上下文和认证。宿主原生接口通过 `host/` 调用。
- `client.json` 处理 JSON，`client.upload` 直接发送文件，`client.binary` 返回 Blob 和响应头。调用方负责释放自己创建的对象 URL。
- 未校验的响应保持 `unknown`。Service 提供同步或异步解析函数，校验业务实际消费的字段。TypeScript 类型断言不能替代运行时校验。
- 按[分层校验职责](../contracts.md#分层校验职责)分开响应结构和响应归属。Parser 成功后组件不重验列表或猜测旧字段；请求返回前若已切换素材库，由 Runtime 的目标检查阻止旧结果覆盖当前页面。后端即使拒绝了前端允许提交的请求，也按[反馈规范](feedback.md)呈现实际结果。
- 任务栏按列表类型选择专用回执。校验操作编号、类型和原目标，使用同一份状态、统计和重试权限。丢失写回执时仍按原键核账。取消草稿先撤销计划，再批量释放上传，失败只重试尚未确认释放的批次。
- 导入状态按 allowed 和草稿是否变更控制。替换失败来源先展示新清单和顺序。补回文件 POST 首次返回 200 预检，用户确认后沿用原键和凭据提交，202 才进入任务跟踪。

业务 Service → [Client](../../src/frontend_new/src/api/client.ts) → [Transport](../../src/frontend_new/src/api/transport.ts) → [宿主适配](../../src/frontend_new/src/host/comfyApi.ts)。按[身份契约](../backend/http.md#已注册接口)选择作用域。状态查询不绑定旧目标，MCP 详情和重试绑定运行时，存储请求绑定运行时和实例。宿主原生请求不附带业务身份。

## 取消与超时

翻页把库、父 ID 和版本、筛选、排序方向与游标一起核对。切换条件时取消旧读并拒收迟到结果。候选列表未读完不能报告无匹配。重复游标或续页失败保留已有行并暂停自动触发，用户重试后才继续。

- Client 管理发送和正文读取的超时。正文读取完成后结束网络计时，业务解析耗时不计入网络超时。超时与主动取消竞争时，按最先发生的原因分类。只有确实需要长时间等待且有退出方式的操作才关闭计时。
- 通过 `signal` 取消等待。异步解析可能在后台继续完成，迟到结果不得更新失效视图。同步抛错与异步拒绝都应保留解析失败类别、原始原因、响应状态和可用的请求编号。

## 写入与错误分类

- [ApiError](../../src/frontend_new/src/api/errors.ts) 保留错误类别、错误码、HTTP 状态、请求编号及可用的阶段和字段信息。Client 不控制弹窗、通知或表单。
- 字段错误就近显示，失败后保留输入。写入超时或断线时可能已经提交，先核对结果，禁止盲目重发。主动取消等待不代表后端任务已取消。

同为 409，`REVISION_CONFLICT` 要核对最新版本，`WRITE_UNCONFIRMED` 要保留提交快照并在原目标核对。不要只按 HTTP 状态码判断是否能重新提交。恢复流程见[草稿保护](runtime.md#资源变更与草稿恢复)。

## 诊断与脱敏

当前客户端不发送诊断上报。只按现行错误头或 JSON 的 `error.code` 解析错误码。业务原因读取 `error.details.reason`。未知格式保留 HTTP 状态和可用请求编号，不读取顶层 reason。错误提示不得暴露路径、查询参数、凭据或原始输入。

## 测试入口

从[客户端测试](../../src/frontend_new/src/api/client.test.ts)检查响应和异常路径，从[身份集成测试](../../src/frontend_new/tests/integration/runtimeIdentity.test.ts)检查目标失效与迟到响应，从[草稿集成测试](../../src/frontend_new/tests/integration/runtimeDraft.test.ts)检查未知回执不重放。

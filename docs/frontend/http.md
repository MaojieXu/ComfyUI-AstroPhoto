# 前端 HTTP 通信与错误处理

[前端导航](../frontend_new.md) · [运行时](runtime.md) · [后端 HTTP](../backend/http.md) · [错误契约](../api/README.md#新后端-http-错误契约)

## 请求与错误

- AstroPhoto 业务服务只传扩展内相对路径。公共通信层维护扩展 API 前缀和本地请求头，宿主处理代理路径、用户上下文和认证。宿主原生接口通过 `host/` 调用。
- `client.json` 处理 JSON，`client.upload` 直接发送文件，`client.binary` 返回 Blob 和响应头。调用方负责释放自己创建的对象 URL。
- 未校验的响应保持 `unknown`。Service 提供同步或异步解析函数，校验业务实际消费的字段。TypeScript 类型断言不能替代运行时校验。

业务 Service → [Client](../../src/frontend_new/src/api/client.ts) → [Transport](../../src/frontend_new/src/api/transport.ts) → [宿主适配](../../src/frontend_new/src/host/comfyApi.ts)。按[身份契约](../backend/http.md#已注册接口)选择作用域。状态查询不绑定旧目标，MCP 详情和重试绑定运行时，存储请求绑定运行时和实例。宿主原生请求不附带业务身份。

## 取消与超时

- Client 管理发送和正文读取的超时。正文读取完成后结束网络计时，业务解析耗时不计入网络超时。超时与主动取消竞争时，按最先发生的原因分类。只有确实需要长时间等待且有退出方式的操作才关闭计时。
- 通过 `signal` 取消等待。异步解析可能在后台继续完成，迟到结果不得更新失效视图。同步抛错与异步拒绝都应保留解析失败类别、原始原因、响应状态和可用的请求编号。

## 写入与错误分类

- [ApiError](../../src/frontend_new/src/api/errors.ts) 保留错误类别、错误码、HTTP 状态、请求编号及可用的阶段和字段信息。Client 不控制弹窗、通知或表单。
- 字段错误就近显示，失败后保留输入。写入超时或断线时可能已经提交，先核对结果，禁止盲目重发。主动取消等待不代表后端任务已取消。

同为 409，`REVISION_CONFLICT` 要核对最新版本，`WRITE_UNCONFIRMED` 要保留提交快照并在原目标核对。不要只按 HTTP 状态码判断是否能重新提交。恢复流程见[草稿保护](runtime.md#资源变更与草稿恢复)。

## 诊断与脱敏

新版入口尚未启用旧诊断接收接口。以下约束适用于诊断回调，旧版契约仅供对照。

- 诊断仅上报白名单中的操作名、格式合法的请求编号及允许的结构化字段。未知路径和非法编号直接省略，不发送完整 URL、查询参数、文件内容或用户输入。限频时区分不同故障。上报失败不得覆盖原错误。详见[诊断契约](../modules/diagnostics.md#错误契约)。

## 测试入口

从[客户端测试](../../src/frontend_new/src/api/client.test.ts)检查响应和异常路径，从[身份集成测试](../../src/frontend_new/tests/integration/runtimeIdentity.test.ts)检查目标失效与迟到响应，从[草稿集成测试](../../src/frontend_new/tests/integration/runtimeDraft.test.ts)检查未知回执不重放。

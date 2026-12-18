# 请求目标与身份保护

[状态](status.md) · [同步恢复](../04_Frontend/synchronization.md)

runtime_id 区分宿主运行周期，instance_id 区分持久化数据实例，request_id 关联单次请求。三者都不能代替鉴权、资源 ID 或业务修订号。

以下矩阵限定本期新版浏览器请求。Local 为 X-AstroPhoto-Local: 1，Runtime 为 X-AstroPhoto-Runtime-ID，Instance 为 X-AstroPhoto-Instance-ID。按路由显式声明，客户端只向目标扩展发送。见[样例](examples.md)。

| 请求 | Local | Runtime | Instance |
|---|---|---|---|
| GET /status 首次及重连 | 必须 | 不发送 | 不发送 |
| GET /mcp | 必须 | 必须 | 不发送 |
| POST /mcp/retry | 必须 | 必须 | 不发送 |
| 存储读取及写入，含隔离 Probe | 必须 | 必须 | 必须 |
| ComfyUI 原生请求 | 不附加 | 不附加 | 不附加 |

MCP 业务调用走本宿主内部公开服务，取得同一存储上下文，不模拟浏览器头。跨调用确认不得跨目标续用。浏览器写入绑定操作开始时身份，严禁在发送时用另一库的当前值替换。

## 校验顺序

1. 复用 api/middleware/security.py 的可信部署、回环、Origin 和调用方检查。身份头只缩小允许范围。权限失败先返回 403，不泄露实例。
2. 已有公共逻辑校验传入的头，未全局强制必填。按矩阵补齐读写身份要求。Local 缺失按授权失败返回 403。必需的 Runtime 或 Instance 缺失按 INVALID_REQUEST 返回 422；重复、空值或身份不符沿用 TARGET_INSTANCE_MISMATCH（409）。不得为了方便影响无关公共路由。
3. 在取得实际存储绑定时复核库身份。需要存储而未打开时返回 STORAGE_NOT_OPEN（503）。不进入业务写入。请求进入后不得更换绑定。
4. 前端从状态正文取得身份，不假设所有响应都回显两种头。响应回到旧页面或旧代次时不得覆盖当前界面。提交结果不明必须按原目标回读；原目标已不可达时保留未确认结论。

同库重启也要重新取得当前版本后才能继续编辑。换库即使同名、同资源 ID，也不能沿用原草稿提交。测试同时校验拒绝结果及两库内容没有变化。

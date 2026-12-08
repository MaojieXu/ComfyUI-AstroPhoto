# 公共 HTTP 分派统一授权与错误响应

## 当前状态

- 状态：已完成并归档（2026-12-06 判定）。
- 目标：所有 `/astrophoto/v1` 请求经同一分派器依次执行调用方策略、库就绪检查、请求体解析与执行；越权、超限、编码错误与生产端错误的响应形态一致。
- 判定依据：本轮实跑分派集成用例 6 项通过，覆盖调用方策略先于字段校验、分块 JSON 限额、错误分类与未开库时的状态接口可用。
- 剩余工作：无（本场景范围内）。
- 未覆盖：WebSocket 与二进制直传只在同一文件内做定向断言，未做真实客户端联调。

## 当前需求

- R1（已确认方向，2026-12-04 R1/R3）：HTTP 入口统一解析、授权和封装响应，业务用例决定默认值、写入与状态。
- R2（已确认，2026-12-04 技术栈）：外部 JSON 请求经 Pydantic 校验，响应不匹配属生产端错误；无效结构在边界被拒。

## 方案与决策

- `astrophoto/api/dispatch.py` 的 `handler(runtime, spec)` 建请求编号，再依次检查授权、调用方、就绪与实例，最后解析并执行，阻塞工作移出事件循环。
- 调用方策略先于请求体校验，避免未授权调用方通过错误信息探测字段；分块上传同样先查调用方与限额再消费字节。
- 状态查询与开库接口在存储未解析时仍可用，其他业务接口要求已开库实例。
- 以上来自 2026-12-04 历史设计，本轮按现行用例复核。

## 验收场景

### S1：分派顺序与错误形态（关联 R1、R2）

- 前置条件：测试内构建 aiohttp 应用并注册公共路由；准备未开库与已开库两种运行时。
- 操作与输入：以不同调用方身份提交字段非法、超限、编码错误与二进制直传请求；在未开库时请求状态与开库接口。
- 预期结果：调用方策略先于字段校验；超限请求在解析前被拒；字段、查询、路径与编码错误可区分；状态与开库接口在未开库时可用；生产端响应不匹配归一为内部错误。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_http_dispatch.py tests/nodes/test_registration.py` → **12 passed**；本场景由 `test_caller_policy_precedes_typed_body_validation`、`test_chunked_json_is_limited_before_dispatch_and_output_errors_are_internal`、`test_equipment_request_errors_distinguish_wire_encoding_query_path_and_fields`、`test_direct_upload_checks_caller_before_binding_or_consuming_raw_body`、`test_storage_status_and_open_are_available_before_storage_resolves` 覆盖。
- 2026-12-07 复核：同一命令重跑 → 12 passed，exit 0；单跑 `tests/integration/test_http_dispatch.py` 为 6 passed。分派顺序仍在 `astrophoto/api/dispatch.py:108-125`（调用方策略先于请求体解析）。
- 未覆盖项：真实宿主下的代理前缀与浏览器来源判定；WebSocket 帧大小限制未在本轮断言。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-12-04_公共HTTP分派统一授权与错误响应/log.md`｜单场景归档记录。
- 2026-12-04（历史）｜新增｜`astrophoto/api/dispatch.py`、`astrophoto/api/security.py`、`astrophoto/api/errors.py`｜分派、访问策略与错误映射集中。

## 关键变化

- 2026-12-04：确认公共分派统一处理授权、就绪、解析与错误（历史决定）。
- 2026-12-06：拆出本单场景，本轮实跑 6 项分派用例通过，判为已完成。
- 2026-12-07：第七阶段复核保留 completed，重跑 12 passed（分派 6 + 节点注册 6）。

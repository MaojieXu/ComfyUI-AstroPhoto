# 本机直连不要求业务令牌

## 当前状态

- 状态：已完成（2026-12-06 本阶段实测通过）。删除影响确认等后续规则另属其他场景，不并入本特征。
- 目标：本机单用户部署下，Agent 经公开 HTTP/MCP 执行业务操作不需要业务令牌、认证或聊天审批；携带 Authorization 的本机直连请求被拒绝。
- 范围：直连身份边界与调用者策略。不含各对象的删除结果语义。
- 当前进度：实现存在且通过分发层与规则层测试。
- 剩余工作：无（本场景范围内）。
- 待决定事项：无。

## 当前需求

- R1（已确认 2026-11-25）：业务操作不要求业务 token、认证或聊天审批；Authorization 不作为 Agent 身份判据。来源：历史记录 2026-11-25-04 的 01_PRD.md 第 45-47 行、03_TECH.md 第 5 行。
- R2（已确认）：范围为回环、单用户；不因本需求开放局域网或公网。
- R3（已确认边界）：数据约束、事务与路径所有权仍是实现机制，但不是人工审批门槛。
- R4（已被部分取代）：原「删除不设影响预览门槛」一条已由 2026-11-27 的统一删除确认取代，不再是本场景的需求。

## 方案与决策

- 直连判定在 astrophoto/api/security.py：回环地址、同源 Origin、拒绝转发头；trusted_deployment 排除多用户与 CORS 开放。
- 调用者策略在 astrophoto/api/dispatch.py 第 113-119 行：direct 路由遇到 Authorization 头即按未授权处理。
- 历史取舍：对话式审批与引用保护门槛被取消，改用数据约束与文件保护；文档侧长期规则见 `docs/api/http/contracts.md:192`（单用户回环直连）与 `docs/modules/mcp.md:13`（监听只接受本机回环请求）。

## 验收场景

### S1：不配令牌即可本机调用（关联 R1、R2）
- 前置条件：宿主以回环单用户方式启动，未配置任何业务令牌。
- 操作与输入：以 Agent 标识发起设备、素材、项目读写；再对 direct 路由附带 Authorization 头重试一次。
- 预期结果：不带令牌的调用正常执行并可回读；携带 Authorization 的 direct 请求被拒；跨源与转发头请求被拒。
- 当前验证：已执行。`pytest tests/backend/test_agent_direct_rules.py -q` 31 passed；`pytest tests/integration/test_http_dispatch.py -q` 6 passed，含 test_direct_upload_checks_caller_before_binding_or_consuming_raw_body（断言带 Authorization 的直连上传被拒）与 test_caller_policy_precedes_typed_body_validation。
- 2026-12-07 复核：`uv run pytest -q tests/backend/test_agent_direct_rules.py tests/integration/test_http_dispatch.py -p no:cacheprovider` → 37 passed（31 + 6），exit 0。直连判定仍在 `astrophoto/api/security.py`（回环、同源、拒绝转发头），`astrophoto/api/dispatch.py:114-119` 仍对 direct 路由的 `Authorization` 头报未授权。
- 未覆盖项：真实第三方客户端在真实宿主上的完整业务链；多用户或非回环部署（不在范围内）。

## 影响文件

- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-11-25_本机直连不要求业务令牌/log.md｜单一场景完成归档。
- 未改动：astrophoto/api/security.py、astrophoto/api/dispatch.py、tests/**、docs/。

## 关键变化

- 2026-12-06：从旧 Feature 2026-11-25-04-agent-asset-management 拆出（原混合日志的 S2 中「无 token/无审批直连」部分）。判为完成：需求已确认，当前版本有对应该场景的实测通过的规则与分发测试；删除影响确认部分被后续决定取代，不并入。
- 2026-12-07：第七阶段复核保留 completed，重跑 37 passed；文档入口由已退出的 `docs/domains/assets.md`、`docs/integrations/mcp.md` 改为现行的 `docs/api/http/contracts.md` 与 `docs/modules/mcp.md`。

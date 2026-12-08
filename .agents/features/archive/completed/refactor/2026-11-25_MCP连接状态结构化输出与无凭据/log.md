# MCP 连接状态结构化输出与无凭据

## 当前状态

- 状态：已完成（completed／refactor）。手动与自动模式的连接状态都返回结构化内容与输出 Schema，业务凭据概念已移除。
- 目标：同一工具在不同模式下不要求客户端双轨处理；错误信息不携带凭据过滤逻辑。
- 剩余工作：无。
- 待决定事项：无。

## 当前需求

- R1（已确认，D2／D4，来源 2026-11-25-06-v1-legacy-remediation 的 F-chat1-013）：手动模式也返回结构化诊断结果并声明输出 Schema，删除旧文本契约与文本断言。
- R2（已确认，F-chat1-014）：删除业务 token 构造参数、过滤分支与死校验，单用户回环模型不要求业务凭据。

## 方案与决策

- 复用 FastMCP 的结构化输出与 Schema 声明，测试夹具的 `outputSchema` 由 null 改为实际 Schema。
- 敏感信息处理改为字段长度与字符白名单清理，不再以 token 为过滤依据。
- 删除无调用方的 draft／revision_detail 校验分支，工具只用设备与组合两个对象。

## 验收场景

### S1：状态输出结构化且无凭据参数

- 前置条件：MCP 测试环境可启动（独立 pyproject）。
- 操作与输入：运行 `uv run pytest -c mcp/pyproject.toml mcp/tests -q -k "status or credential or contract"`。
- 预期结果：手动与自动模式的状态结果都含结构化内容与输出 Schema；工具签名不再出现 token；校验错误不回显伪凭据。
- 当前验证：本轮实际运行，65 passed、319 deselected。未覆盖项：真实 MCP 客户端与 Desktop 端口锁、真实宿主发现流程。
- 2026-12-07 复核：`uv run pytest -c mcp/pyproject.toml mcp/tests -q -k "status or credential or contract" -p no:cacheprovider` → 65 passed、319 deselected，exit 0（与 384 全量口径一致）。工具签名中仍无业务 token 参数，删除确认用的是 `confirmation` 句柄而非凭据。

## 影响文件

- 2026-11-25｜修改｜`mcp/src/astrophoto_mcp/tools/status.py`、`mcp/src/astrophoto_mcp/{server.py,api/equipment.py,api/library.py}`、`mcp/tests/{test_server,test_disclosure,test_catalog_tools,test_equipment}.py`、`mcp/tests/fixtures/status_contract.json`｜结构化输出与凭据清理。
- 2026-11-25｜修改｜`docs/integrations/mcp.md`、`docs/api/mcp/{connection,contracts}.md`、`docs/api/inventory.json`｜契约与生成页同步。
- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-11-25_MCP连接状态结构化输出与无凭据/log.md`｜承接 F-chat1-013／014 与 TC-chat1-005。

## 关键变化

- 2026-11-25：审计认定手动文本响应是旧格式适配，改为结构化输出。
- 2026-11-25：凭据模型已在单用户回环设计下取消，测试中的 token 设置与泄露断言一并删除。
- 2026-12-06：拆出本场景，判定 completed 依据是本轮 MCP 套件定向通过。
- 2026-12-07：第七阶段复核保留 completed，定向 65 passed / 319 deselected 复现；当前实现已从平铺测试文件迁到 `mcp/tests/{domains,protocol,runtime}/`，`影响文件` 中的 2026-11-25 平铺路径为历史记录。

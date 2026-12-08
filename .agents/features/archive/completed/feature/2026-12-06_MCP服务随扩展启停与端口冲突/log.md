# MCP 服务随扩展启停与端口冲突

## 当前状态

- 状态：**归档 / 已完成**（2026-12-06 归档）。服务生命周期与冲突处理由本轮实测用例证明，无待办。
- 目标与范围：扩展加载时在固定回环端口启动 MCP HTTP 服务，随宿主关闭释放；端口被占用时报明确状态且不阻塞其他功能，可从面板重试。
- 当前进度：实现位于 `astrophoto/host/mcp_runtime.py` 与 `astrophoto/host/extension.py`；本轮运行生命周期用例通过。

## 当前需求

- R1（已确认）：固定默认端口 8765，占用时不自动切换，返回 `PORT_IN_USE`；一次只支持一个 ComfyUI 实例的 MCP 服务。
- R2（已确认）：启动失败时 AstroPhoto 其他功能继续加载，面板显示已知原因与处理指引，可重试启动而无需重启 ComfyUI。
- R3（已确认）：宿主关闭时释放端口与监听；MCP 固定操作启动它的实例，不提供跨实例发现与切换。

## 方案与决策

- `MCP_PORT = 8765`、`MCP_URL = 127.0.0.1`（`astrophoto/host/mcp_runtime.py:18-19`），`start()` 绑定回环并设置 `SO_EXCLUSIVEADDRUSE` 保证单实例（`:84-110`），占用时抛 `PORT_IN_USE`（`:111`）。
- 启动与关闭由 `astrophoto/host/extension.py:77-78,91,116` 编排；启动异常被捕获后只记录状态，不阻断其他能力（`:84-93`）。
- 增加随机实例路由前缀与运行身份确认（`astrophoto/host/bootstrap.py:28-29`），用于避免普通实例误接；该机制不构成对恶意本机进程的认证（原记录已声明）。

## 验收场景

### S1：启动、端口冲突、重试与关闭（关联 R1、R2、R3）
- 前置条件：回环端口分别空闲与被另一进程占用。
- 操作与输入：加载扩展；占用后再次加载；调用重试接口；关闭宿主。
- 预期结果：空闲时状态为 running；占用时 `PORT_IN_USE` 且其他功能可用；重试可恢复；关闭后端口释放、状态为停止。
- 当前验证：**本次实际运行** `.venv/Scripts/python.exe -m pytest -q tests/integration/test_mcp_runtime.py` → **6 passed**（监听冲突与重试边界、启动中关闭保持 stopping、取消监督者在关 socket 前停服、运行身份校验、私有宿主路由双令牌、依赖修复命令引号）。未在真实宿主上重复关闭触发。
- 2026-12-07 复核：`uv run pytest -q tests/integration/test_mcp_runtime.py -p no:cacheprovider` → 6 passed，exit 0，含 `test_listener_conflict_retry_boundary_and_shutdown`（`:11`）与 `test_runtime_identity_confirmation_requires_matching_local_request`（`:133`）。实现仍在 `astrophoto/host/mcp_runtime.py:18-19,98-111` 与 `astrophoto/host/extension.py:77-78,91,116`。未在真实宿主上重复关闭触发（未变）。

### S2：运行身份与私有路由（关联 R3）
- 前置条件：已知实例令牌与运行身份。
- 操作与输入：分别用缺失或错误身份、正确身份访问私有宿主路由。
- 预期结果：缺失或不匹配被拒绝，匹配时通过；随机路径不作为认证承诺。
- 当前验证：**本次实际运行**（同上 6 passed 覆盖）。
- 2026-12-07 复核：同一文件重跑 6 passed，`test_private_host_route_requires_both_instance_token_and_runtime_identity`（`:169`）覆盖缺失/错误身份被拒与匹配时通过。S2 是 R3「MCP 固定操作启动它的实例」的机制断言，与 S1 共用同一组 6 项用例与同一实现文件，按同一操作上下文不拆分为独立 Feature。面板展示与真实宿主界面验收由 `2026-12-06_MCP状态点与连接详情` 承接。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-06_MCP服务随扩展启停与端口冲突/log.md`｜按单场景归档。
- 2026-12-06｜核对未改｜`astrophoto/host/mcp_runtime.py:18-19,84-111`、`astrophoto/host/extension.py:77-93`、`astrophoto/host/bootstrap.py:28-29`｜核对端口、单实例、失败不阻断与身份校验。

## 关键变化

- 2026-12-06：从 `archive/2026-12-05-02-mcp-lifecycle/`（原 TEST R1/R4）与混合 completed 日志拆出本场景；本轮复跑 6 项用例通过后归档为 completed。
- 2026-12-07：第七阶段复核保留 completed，重跑 6 passed；确认 S1/S2 共用一组用例，不拆分为两 Feature；面板与真实宿主注册/卸载验收由活动 Feature 承接。
- 2026-12-05：用户确认固定端口、单实例、占用不切换、失败不阻塞与面板重试。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

# MCP 未开库时报告状态并引导开面板

## 当前状态

- 状态：已完成（2026-12-07 第二轮验收后保持归档）。
- 目标：MCP 能区分「宿主不可达」「宿主已连但库未打开」「库已就绪」，库未就绪时按实际状态返回下一步动作，开库后依赖素材库的工具可正常调用。
- 当前进度：第一轮完成分状态提示、两条 `connection_status` 路径合并、素材工具错误提示与文档；第二轮修正素材工具在宿主不可达、状态未知和扩展未注册时的回退提示，新增真实工具入口测试，并在隔离真实宿主与真实 HTTP MCP 客户端上用可核验会话复验完整链路。报告见[report-01.md](report-01.md)、[report-02.md](report-02.md)。
- 剩余工作：无。
- 待决定：无。
- 执行指南：[guide_prompt.md](guide_prompt.md)。

## 当前需求

- R1（已确认方向，2026-12-04 架构重设计 R2）：MCP 在库尚未打开时报告状态并提示用户打开 AstroPhoto 面板，依赖素材库的工具在库就绪后可用。
- R2（已确认，2026-12-04 R3）：MCP 与前端调用同一套后端业务 API，状态语义一致。
- R3（已确认，2026-12-04 R4 草案范围外的实现现状）：MCP 只做协议、目标与会话，业务权威状态来自宿主。
- R4（2026-12-07 用户确认）：MCP 按实际未就绪状态分别给出可执行的下一步提示；未开库提示打开面板，开库或自动重试提示等待，需要用户处理时引导查看面板错误与恢复操作。

## 方案与决策

- 存储状态以宿主 `/astrophoto/v1/status` 的 `storage.status` 为准。当前可解析值为 8 个生命周期状态（`not_open`、`opening`、`waiting_retry`、`waiting_user`、`ready`、`resetting`、`closing`、`closed`）加 `degraded` 健康值；宿主不返回存储快照时 `library_status` 报 `unknown`，不作为未开库。
- `NEXT_ACTION` 与 `next_action(status)` 位于 `mcp/src/astrophoto_mcp/api/status.py`：`not_open` 打开面板；`opening`、`waiting_retry`、`resetting` 提示等待；`waiting_user`、`degraded` 引导查看面板中的存储错误与恢复操作；`closing`、`closed` 说明宿主关闭并提示重启后重试；`ready` 不返回 `next_action`。
- `connection_status` 的已绑定会话路径与回环探测路径共用 `_add_storage`，同时输出 `storage_status`、`storage_error` 与分状态 `next_action`。宿主不可达、扩展未注册或缺少存储快照时不补造状态。
- 依赖素材库的工具在实例未就绪时返回 `INSTANCE_UNAVAILABLE`，其后附同一分状态提示，自动重试不再被描述为需要手动开库。
- 第二轮：`target_binding` 保留 `inspect_host` 的可达性结果，区分宿主不可达、可达但无有效状态、扩展未注册和 `library_status=unknown`，已知未就绪阶段复用 `next_action`；错误码和实例身份绑定不变，不根据不可知信息猜测业务状态。
- 产品 Skill 指示 Agent 按 `next_action` 行动，不自行假设开库动作。

## 验收场景

### S1：未开库时报告并引导，开库后工具可用（关联 R1、R2）

- 前置条件：ComfyUI 宿主已加载扩展但未开库；MCP 以显式地址或自动发现绑定该宿主。
- 操作与输入：调用 `connection_status`；再在面板完成开库；随后调用一个依赖素材库的工具。
- 预期结果：未开库时报告 `storage_status=not_open` 与下一步动作；协议通道正常；开库后同一会话的状态转为 `ready`，素材工具返回真实结果。
- 当前验证：已执行真实宿主链路（2026-12-07）。重启 ComfyUI 0.46.0 开发宿主后，真实 FastMCP Streamable HTTP 客户端经 `http://127.0.0.1:8765/mcp` 查询得到 `not_open` 与 `Open the AstroPhoto panel in ComfyUI.`；面板同款 `POST /storage/open` 返回 202 `opening`，轮询到 `ready`；同一会话再查询为 `ready` 且无 `next_action`，`library_list` 返回空库真实结果。协议通道、绑定实例和身份头均正常。证据见[evidence/mcp-open-flow.json](evidence/mcp-open-flow.json)。
- 第二轮复验（2026-12-07）：开发宿主重启后会被已打开的面板自动开库，无法稳定保持 `not_open`；改在无前端连接的隔离实例（`127.0.0.1:8190`，隔离 `USERPROFILE=.artifact/verify-home-round2`）上用真实 HTTP MCP 客户端（`fastmcp 4.2.0`，legacy 模式，协议 `2025-11-25`）复验。同一会话内依次得到 `not_open`、`library_list` 的 `INSTANCE_UNAVAILABLE`（面板提示）、`POST /storage/open` 202、`ready`、`library_list` 空库结果；传输记录显示所有请求使用同一会话标识（证据仅保存哈希）。证据：[evidence/mcp-open-flow-round2.json](evidence/mcp-open-flow-round2.json)。验证后已恢复 8188 开发宿主。
- 未覆盖项：未点击真实浏览器面板（开库经面板调用的同一 HTTP 路由）；未验证第三方 Agent 客户端的配置与连接。

### S2：按未就绪状态提示下一步（关联 R4）

- 前置条件：宿主返回已知存储生命周期状态。
- 操作与输入：MCP 客户端调用 `connection_status`，分别查询未开库、开库中、自动重试、等待用户处理及其他状态。
- 预期结果：返回与状态相符的操作提示；就绪时不返回未就绪提示，不可达或未知状态不伪装为未开库。
- 当前验证：已执行自动化覆盖（2026-12-07）。`mcp/tests/runtime/status/test_connection_status.py` 对 9 个可解析状态在两条路径上比较存储字段，断言 `not_open` 原文案、`waiting_retry` 含自动重试且不含面板、`ready` 无 `next_action`，并覆盖 `storage_error`、扩展未注册、无存储快照与绑定宿主不可达；`mcp/tests/runtime/host_binding/test_target_discovery.py` 断言 `waiting_retry` 的素材工具错误不提面板、`waiting_user` 提面板。`uv run pytest -c mcp/pyproject.toml mcp/tests -q` → 410 passed。
- 未覆盖项：未在真实宿主人为制造 `opening`、`waiting_retry`、`waiting_user`、`resetting`、`degraded`、`closing`、`closed` 故障状态；真实宿主只观察到 `not_open` 与 `ready`。

### S3：素材工具区分不可达、未知与未开库（关联 R1、R4）
- 前置条件：分别构造宿主不可达、宿主可达但无有效状态、扩展未注册和宿主明确报告 not_open 的情况。
- 操作与输入：调用需要绑定素材库的 MCP 工具。
- 预期结果：提示反映实际可知状态；不可达或未知不被误称为未开库；保留实例身份保护。
- 当前验证：已执行（2026-12-07）。新增 `mcp/tests/runtime/host_binding/test_library_unavailable.py`，经真实工具入口 `library_list` 断言：宿主不可达、状态无效、扩展未注册均不出现面板提示；`not_open`、`waiting_retry`、`waiting_user` 保留分状态文案；`ready` 继续调用 `GET /catalog/assets` 并携带实例头。`uv run pytest -c mcp/pyproject.toml mcp/tests -q` → 417 passed。
- 未覆盖项：不可达、状态无效和扩展未注册仅在 MockTransport 中构造，未在真实宿主复现；真实宿主只观察到 `not_open` 与 `ready`。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-12-04_MCP未开库时报告状态并引导开面板/log.md`｜本场景建档。
- 2026-12-07｜新增｜`.agents/features/2026-12-04_MCP未开库时报告状态并引导开面板/guide_prompt.md`｜记录分状态提示和验收交接。
- 2026-12-07｜修改｜`.agents/features/2026-12-04_MCP未开库时报告状态并引导开面板/log.md`｜记录用户决定与待验收场景。
- 2026-12-04（历史）｜新增｜`mcp/src/astrophoto_mcp/api/status.py`、`mcp/src/astrophoto_mcp/tools/status.py`、`mcp/src/astrophoto_mcp/runtime/target.py`｜状态探测与目标绑定（`clients/`、`runtime/` 布局后续被 2026-12-05 的 `api/ + operations/ + protocol/` 取代）。
- 2026-12-07｜修改｜`mcp/src/astrophoto_mcp/api/status.py`｜新增分状态动作映射与 `next_action`，`target_binding` 复用同一提示。
- 2026-12-07｜修改｜`mcp/src/astrophoto_mcp/tools/status.py`｜合并两条 `connection_status` 路径的存储字段填充并输出分状态 `next_action`。
- 2026-12-07｜修改｜`mcp/tests/runtime/status/test_connection_status.py`｜覆盖 9 个状态、两条路径、错误字段、就绪无提示、未注册、未知与不可达。
- 2026-12-07｜修改｜`mcp/tests/runtime/host_binding/test_target_discovery.py`｜断言素材工具错误按 `waiting_retry`/`waiting_user` 区分提示。
- 2026-12-07｜修改｜`mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md`｜产品 Skill 改为按 `next_action` 行动。
- 2026-12-07｜修改｜`docs/api/mcp/contracts.md`｜`connection_status` 契约记录分状态 `next_action`。
- 2026-12-07｜修改｜`docs/modules/storage.md`｜说明 MCP 按生命周期阶段返回下一步提示。
- 2026-12-07｜新增｜`.agents/features/2026-12-04_MCP未开库时报告状态并引导开面板/report-01.md`｜交付报告。
- 2026-12-07｜新增｜`.agents/features/2026-12-04_MCP未开库时报告状态并引导开面板/evidence/mcp-open-flow.json`｜真实宿主与真实 HTTP MCP 客户端链路证据。
- 2026-12-07｜移动｜`.agents/features/2026-12-04_MCP未开库时报告状态并引导开面板/` → `.agents/features/archive/completed/feature/2026-12-04_MCP未开库时报告状态并引导开面板/`｜验收通过归档（归档前各条目按活动目录路径记录）。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-12-04_MCP未开库时报告状态并引导开面板/guide_prompt.md`、`.agents/features/archive/completed/feature/2026-12-04_MCP未开库时报告状态并引导开面板/log.md`｜记录复核边界和第二轮任务。
- 2026-12-07｜修改｜`mcp/src/astrophoto_mcp/api/status.py`｜`target_binding` 区分宿主不可达、状态无效、扩展未注册与未知状态，保留实例绑定。
- 2026-12-07｜新增｜`mcp/tests/runtime/host_binding/test_library_unavailable.py`｜真实工具入口的不可达、未知、未注册、未就绪与就绪测试。
- 2026-12-07｜修改｜`docs/api/mcp/contracts.md`｜记录素材库绑定失败按实际状态分别说明。
- 2026-12-07｜新增｜`.agents/features/archive/completed/feature/2026-12-04_MCP未开库时报告状态并引导开面板/report-02.md`｜第二轮交付报告。
- 2026-12-07｜新增｜`.agents/features/archive/completed/feature/2026-12-04_MCP未开库时报告状态并引导开面板/evidence/mcp-open-flow-round2.json`、`.agents/features/archive/completed/feature/2026-12-04_MCP未开库时报告状态并引导开面板/evidence/verify_mcp_open_flow_round2.py`｜第二轮真实链路证据与复现脚本。

## 关键变化

- 2026-12-07：补充已注册扩展无存储快照与实例信息时的 `unknown` 工具入口断言；定向测试 8 passed，Ruff 通过。使用 MockTransport，未执行真实故障注入。
- 2026-12-04：确认 MCP 在未开库时报状态并提示打开面板（历史决定）。
- 2026-12-05：MCP 改为宿主内置 HTTP 服务，状态探测入口随之调整（历史实施）。
- 2026-12-06：拆出本单场景；探测与提示有用例，开库后恢复仍待真实联调，判为活动未验证。
- 2026-12-07：用户确认按不同未就绪状态分别提示；交接实施与验收见指南。
- 2026-12-07：实施分状态提示并合并两条状态路径；修正原「十档」描述为 8 个生命周期状态、`degraded` 健康值和 `unknown` 回落。
- 2026-12-07：真实宿主与真实 HTTP MCP 客户端完成未开库 → 开库 → 就绪 → 素材工具链路；S1 通过。S2 由参数化测试覆盖，真实故障状态未注入。
- 2026-12-07：满足验收，归档为 `completed/feature`。外部引用检查仅命中 `.agents/features/2026-12-06_历史归档与项目文档重建调研/report-05-build-architecture.md` 的调研快照行，保留原活动路径和当时状态作为历史记录；归档后文档导航检查通过。
- 2026-12-07：复核发现素材工具可能将不可达或状态未知回退为打开面板；用户选择补测并修正。第一轮 JSON 未记录会话标识或客户端版本，同一会话和客户端类型依赖报告陈述。
- 2026-12-07：第二轮修正素材工具回退提示并新增真实工具入口测试；开发宿主的自动开库使 `not_open` 无法稳定复现，改用隔离实例和真实 HTTP MCP 客户端完成带会话记录的复验；S1、S3 通过。
- 2026-12-07：第二轮证据补充协议版本、客户端版本、哈希会话标识和调用顺序；第一轮证据原样保留，其会话证明限制已在 report-02 说明。

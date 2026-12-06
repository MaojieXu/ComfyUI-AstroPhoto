# MCP 生命周期 — DEV

## 开发进度
| 需求 | 状态 | 下一步 |
| --- | --- | --- |
| R1 — 检测与安装 | 已实现 | 用户预览界面，验证真实 Manager 安装。 |
| R2 — 版本与配置 | 开发中 | 验证其余目标客户端及升级流程。 |
| R3 — 连接、使用与诊断 | 开发中 | 完成五种客户端 role/断线验证及 Pi 自然语言导入联调。 |
| R4 — 停止与卸载 | 已实现 | 验证真实 Manager 卸载及用户预览。 |

## 实施方案
### R1 — 检测与安装
- 数据目录首次初始化方案由面板发起异步开库，另一 Chat 正在实施；集成前重新核对最终契约和代码。并行协调方式尚未设计。
- `mcp/pyproject.toml` 声明独立包 `astrophoto-mcp`、Python 3.12 及 CLI；安装自动化、目标环境和发布来源尚需调查。
- 修改记录：创建 `.agents/features/2026-12-05-02-mcp-lifecycle/PRD.md`、`DEV.md`、`TEST.md`。

### R2 — 版本与配置
- 核对实际实现与发行机制后设计。

### R3 — 连接、使用与诊断
- 对照 `docs/integrations/mcp.md`、`docs/api/mcp/` 与现有实现梳理差异。

### R4 — 停止与卸载
- 明确用户操作入口及停止、保留和清理的责任边界。

## 技术决策与重要反馈
- 集成文档注明跨包运行时版本握手尚未实现；自动检测与安装是产品目标，不能视作已有实现。
- 数据目录相关工作正在其他 Chat 并行进行，集成前重新读取其 Feature 和实际代码。

- 用户决定版本共同发布，卸载 Extension 时一并卸载配套 MCP；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md`、`docs/product/requirements.md`、本 Feature `PRD.md` 和 `TEST.md`。卸载触发及运行中进程处理待设计；当时环境方案仍在比较。

- 用户决定 MCP 共用 ComfyUI 宿主 Python 环境，替代独立环境要求；同步 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。共享依赖与卸载边界待设计。

- 用户决定 MCP 作为 Extension 内置组件一起交付，不单独发布或安装 MCP 包；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md`、`docs/product/requirements.md` 和本 Feature `PRD.md`。现有双包发布、依赖管理和 Agent 启动需重新设计，尚未修改实现。

- 用户决定依赖缺失时使用宿主 Python 自动尝试安装，失败提供用户或 Agent 修复指引；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。

- 用户选择本机 HTTP，MCP 服务随 AstroPhoto 启停，替代客户端启动 stdio；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md`、`docs/product/requirements.md` 和本 Feature `PRD.md`。端口、宿主集成、多实例与兼容性待设计。

- 用户决定 ComfyUI 加载 Extension 时启动 MCP HTTP 服务；数据目录未就绪时返回明确状态。更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。

- 用户澄清 FastMCP 等依赖列入 Extension 依赖，随 Extension 正常安装；替代此前缺失依赖时运行时自动安装的方案。更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`；异常时修复方式待定。

- 用户决定 MCP 使用独立本机端口；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md`、`docs/product/requirements.md` 和本 Feature `PRD.md`。端口分配、占用处理和地址展示待设计。

- 用户决定固定默认端口；占用时不自动切换，面板提示冲突及处理指引。更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。具体端口和多实例处理待确定。

- 用户决定一次只支持一个 ComfyUI 实例的 MCP 服务；其他实例遇到端口占用时提示冲突。更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。

- 用户决定 Agent 先连接而数据目录未就绪时提示用户打开 AstroPhoto 面板，Agent 不触发初始化；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。

- 用户决定 MCP 启动失败时 AstroPhoto 其他功能继续加载，面板显示原因和处理指引；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。

- 用户决定 MCP 启动失败后由面板提供重试，无需重启 ComfyUI；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。

- 用户指定首批客户端 Codex、Pi、DHS、OpenCode、WorkBuddyd；其中 DHS 和 WorkBuddyd 产品名称待确认。更新本 Feature `PRD.md`。

- 用户确认 DHS 为 DeepSeek Harness、WorkBuddyd 为腾讯 WorkBuddy；更新本 Feature `PRD.md`、`TEST.md`。

- 用户决定面板提供可复制的 Agent 客户端配置指引，由用户自行配置或让 Agent 协助；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。

- 用户决定 Agent 首次调用 MCP 时可提供 role name 供用户辨认，缺省不限制调用；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。名称传递和状态展示待设计。

- 用户澄清 role 在首次连接的 connect() 中可选提供一次，后续操作沿用该连接的 role，无需重复提供；修正此前首次调用描述，更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`、`TEST.md`。

- 用户决定允许多个 Agent 同时连接，各连接单独保存 role；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`、`TEST.md`。

- 用户决定面板逐个显示 Agent 连接；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`、`TEST.md`。连接状态可观察性和具体设计待验证。

- 用户选择 Agent 在 MCP 协议连接后调用一次 `connect(role)` 工具提供可选 role；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。会话绑定与客户端兼容待验证。

- 用户决定尚未调用 `connect()` 的 Agent 仍可执行操作，显示“未知 Agent”；之后可设置当前连接名称。更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`、`TEST.md`。

- 用户决定 Agent 断开后从当前连接列表移除；仅在可靠确认断开时移除，未知状态不作推断。更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`、`TEST.md`。

- 用户决定面板暂不提供主动断开 Agent 的入口；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。

- 用户决定无法可靠关联 HTTP 会话的客户端仍可使用，显示“未知 Agent”，不得错误归属到其他连接；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`、`TEST.md`。FastMCP 不同协议的会话语义及客户端表现待实际验证。

- 用户决定主页面顶部显示 MCP 状态点，绿色可用、红色不可用，悬停查看具体情况；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`、`TEST.md`。具体布局与交互方案须用户确认。

- 用户决定悬停展开可操作详情，鼠标进入详情区域保持展开，提供连接查看、配置复制及重试；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`、`TEST.md`。

- 用户决定 MCP 状态点以灰色表示查询中或状态未知；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`、`TEST.md`。

- 用户决定 MCP 服务可连接而数据目录尚未就绪时状态点仍为绿色，详情单独说明数据目录状态；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`、`TEST.md`。

- 用户决定 MCP 依赖沿用 Extension 安装流程，不单独提供离线安装材料；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。

- 用户决定 MCP 固定操作启动它的 ComfyUI 实例，不提供跨实例发现和切换；更新 `docs/product/场景/AstroPhoto MCP 生命周期.md` 和本 Feature `PRD.md`。

- 用户接受整体实施与验证方案 `PLAN.md`；具体前端设计仍需用户确认，HTTP 服务及客户端尚未实施或验证。

## 本轮实施进展

- 用户确认侧栏状态点、可操作悬停详情及键盘交互方案；实现 `frontend/src/features/sidebar/McpIndicator.tsx`、`frontend/src/api/mcp.ts`，接入 `frontend/src/features/sidebar/Sidebar.tsx`、主题、翻译和组件测试。
- 内置发行及直接依赖已更新 `pyproject.toml`、`requirements.txt`、`uv.lock`、`.comfyignore`、`scripts/release.py`、`.github/workflows/` 和 `tests/packaging/`。
- 服务生命周期及状态重试位于 `astrophoto/host/mcp_runtime.py`、`astrophoto/host/extension.py`、`astrophoto/host/bootstrap.py` 与 `astrophoto/api/`，相关回归在 `tests/integration/test_mcp_runtime.py`。
- MCP HTTP、会话与固定宿主实现及回归位于 `mcp/src/astrophoto_mcp/`、`mcp/tests/`；旧 stdio 与目标发现路径已移除。长期架构、发行、集成、API 和开发文档已同步。
- API 清单、真实宿主重启、客户端实测及 UI 用户预览待完成；正在补宿主身份正向确认。

- 最终增加固定宿主随机实例路由和运行身份确认，清理旧发现与 stdio 入口，完善导入来源、协议无会话句柄和日志；涉及 `astrophoto/api/`、`astrophoto/host/`、`mcp/src/astrophoto_mcp/`、`mcp/tests/`。随机路径用于防普通误接，不作为恶意本机进程认证。
- 迁移宿主/删除测试入口与 Pi 导入脚本，更新 `frontend/tests/host/canvas-bridge.mjs`、`frontend/tests/host/review-fixes.mjs`、`tests/integration/test_unified_asset_removal.py`、`benchmark/checks/pi_astrophoto.py`、`benchmark/checks/test_pi_astrophoto.py` 和 `benchmark/README.md`。Pi 不确定清理时保留源文件并报告。
- 更新 `scripts/api_inventory.py`、`scripts/render_api_reference.py`、`docs/api/inventory.json`、`docs/api/http/`、`docs/api/mcp/`、`docs/architecture/`、`docs/integrations/mcp.md`、`docs/development/` 及相关产品文档；删除 `scripts/check_install.py` 与旧 MCP 入口。
- 真实测试宿主已重启并加载当前实质后端，已验证 HTTP MCP 状态和只读业务调用；Pi、OpenCode 已验证连接发现，其他客户端及用户界面验收未完成。

- 用户反馈并确认 MCP 状态点和画布详情入口的悬停预览、离开关闭、点击固定及外部点击关闭行为；共用逻辑见 `frontend/src/shared/useStatusPopover.ts`，接入 `frontend/src/features/sidebar/McpIndicator.tsx`、`frontend/src/features/sidebar/Sidebar.tsx`，更新相应浏览器测试、`docs/architecture/frontend.md` 和 `docs/product/场景/AstroPhoto MCP 生命周期.md`。

## 归档交接（2026-12-05）

归档时 R2、R3 仍记录为开发中；真实 Manager 安装卸载、目标客户端与重连场景、界面预览等尚需按 TEST.md 核验。 用户已确认保留未完成事项并归档；本次未重新执行完整 Feature 测试或将未验收项目标为通过。

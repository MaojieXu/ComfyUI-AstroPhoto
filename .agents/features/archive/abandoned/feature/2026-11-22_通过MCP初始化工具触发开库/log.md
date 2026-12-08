# 通过MCP初始化工具触发开库

## 当前状态
- 状态：归档 / 已放弃（2026-12-06 归档）。
- 目标（历史）：MCP 客户端用一次 `init` 工具调用触发存储初始化，回执列出五组检查与本次补齐项。
- 进度：目标已被两次取代并删除实现——先改为扩展加载时初始化，再改为由前端面板请求开库且「MCP 不主动开库」。当前 MCP 没有初始化工具。
- 剩余工作：无（不再实现）。
- 待决定：无。

## 当前需求
- R1（已失效）：MCP 提供 `init` 工具，一次调用完成首建补齐与对账回执（原决定 D-01，被 D-08 取代）。
- R2（现行）：存储初始化由前端打开面板后调用开库 API 触发，MCP 只读取宿主公开状态（已确认，2026-12-05 开库入口决定）。
- R3（现行）：`POST /storage/init` 只作为已开库后的布局复核入口，不再负责首建（已确认，同一决定）。

## 方案与决策
- D-08 把首建责任移到扩展加载阶段，取消 MCP 侧的初始化工具；随后 2026-12-05 的决定再把开库改成面板请求触发，两次都直接删除了旧入口，没有保留兼容层。
- 现状核对：`mcp/src/astrophoto_mcp/tools/` 下无 `init.py`；`grep -rn "storage/open|storage/init" mcp/src` 零命中；MCP 只通过状态接口读取 `storage.status`（`mcp/src/astrophoto_mcp/api/status.py:44-60`）。
- 布局复核职责留在 `POST /storage/init`，由「已开库后的布局复核与安全补建」记录承接。
- 以上为历史决定与现行实现核对，本轮未新增取舍。

## 验收场景
### S1：MCP 不再提供初始化工具（关联 R2–R3）
- 前置条件：MCP 客户端已连接宿主。
- 操作与输入：查看 MCP 工具清单；尝试调用初始化工具；对比 `POST /storage/init` 的现行职责。
- 预期结果：工具清单没有初始化工具；开库只由面板请求触发；`/storage/init` 只在已开库后做布局复核。
- 当前验证：通过（静态核对）。本轮只做只读检查：工具目录无 `init.py`，`grep -rn "storage/open|storage/init" mcp/src` 零命中，状态读取仍在 `api/status.py`。
- 未覆盖项：真实 MCP 客户端的工具清单快照（未启动客户端）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/abandoned/feature/2026-11-22_通过MCP初始化工具触发开库/log.md｜单一场景归档记录。
- 2026-12-06｜迁入｜.agents/features/archive/abandoned/feature/2026-11-22_通过MCP初始化工具触发开库/evidence/host-init.json｜真实宿主 10 条 `init` 回执（wheel_tools、first、repair、repeat、identity_missing_online、identity_missing_startup、corrupt_settings、recovered、no_extension、no_host）。
- 2026-12-06｜迁入｜.agents/features/archive/abandoned/feature/2026-11-22_通过MCP初始化工具触发开库/evidence/REVIEW-001_report.txt｜MCP 闭环独立审查（0 阻断 + F-01…F-06）。

## 关键变化
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init` 迁出。判为已放弃：两次用户决定取代该能力并已删除实现，保留两份真实宿主与审查证据供追溯。

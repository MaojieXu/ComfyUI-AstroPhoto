# Step 09 · 清理内部传输与阶段验收

日期 2026-12-12，main，BEFORE `4c11ddbcf7bd79eb66308039028e08e1fa542537`。范围与历史提交见[总报告](../../implementation-report.md)。随本步提交，未发布。

## 1. 代码和消费者

| 原机制 | 核实与处理 |
| --- | --- |
| `api/routes.py` 镜像、拒绝节流、私有标记 | 原消费者为旧 MCP HTTP 适配器。只保留一次公开注册、重复装配复用和冲突检查。原镜像路径返回 404，带旧 Agent 标记也无法读取浏览器专用日志 |
| `api/security.py` 的 RUNTIME_VERIFIED | 唯一读取方是无路由的 diagnostics_read。删除私有放行，现有 diagnostics_write 直接使用同源开库授权规则。公开 Agent 标记、可选实例头、可信部署和同源检查保留 |
| `host/bootstrap.py` → extension → mcp_runtime → server | 去掉随机前缀、主机身份传递、出站会话及测试传输注入。保留宿主 URL 的本地注册判断、连接管理、入站监听和事件 sink |
| `mcp/api/http.py`、`status.py` | PublicAPI、HTTPSession、私有日志过滤器、探测和 target_binding 没有业务消费者。原生诊断改用仅在 diagnose 内创建的 HTTPX 客户端，保留代理前缀、超时、响应形状和 HTTP 错误测试 |
| MCP 回执、分页、日志 | 去掉旧 HTTP 异常解析和 mcp.http 事件。保留 safe_fields、canonical_id、ImportTaskError、OpaquePage、续页与确认、mcp.tool、mcp.server。公开 HTTP 的 runtime_binding_rejected 仍有消费者 |
| 发行与发现 | 必需集覆盖宿主服务包和监听器。隔离解释器从实际解压包导入模块、构造监听应用、离线发现 4+59。无独立开库。保留 diagnostics 输入选项，仍为六个有工具的分类 |

## 2. 自动化和审查

证据根目录 `.artifact/mcp-integration/09/codex/`。运行 `uv run --frozen pytest -q --tb=short -rs -p tests.library_http_report`，附带各轮的 `--library-http-report` 和 `--junitxml`。

- 第一轮 1800 通过、59 跳过。Step 08 的 1873 项中退役 14 项旧客户端、探测、私有路由及日志用例。保留公开身份和未开库分支，替换镜像测试。后加 2 项嵌套 HTTP 调用反例，共 1861 项。
- 迁移 I-011 夹具时漏改 5 个测试文件，导致 42 项 AttributeError。原始输出在 `final/` 和 `extended/`。改为使用 library_host 显式提供宿主，不再写 storage.host_runtime。后续已无这类失败。
- `verified/` 启用真实宿主、D 盘复制及备份、Siril 1.4.5 CLI。1846 通过、15 失败、0 跳过，退出码 1。失败全部在 Siril 测试树，见第 4 节。
- `closure/` 保留真实宿主和跨盘，按用户决定暂缓可选 Siril CLI。1806 通过、55 跳过、0 失败，退出码 0。JUnit 去重共 63 个工具名，覆盖 59/59 业务工具和 4 个发现入口。
- 全部工具的调用记录取自 JUnit 的 mcp_returned。只表示工具在协议层返回，可能包含未确认回执。实际结果看对应断言。运行时在工具上下文检查 HTTPX 异步请求和 aiohttp 请求路径，公共前缀与旧镜像均拦截。测试和业务共用的原生队列及浏览器通信不计入自调用。另核对公开路由五组 68/68，未降低观察器门槛。未对真实宿主抓包。
- Ruff、前端类型和 lint、Vitest 51 文件 424 项、构建产物、代理和设计检查通过。最初 PowerShell 日志名含冒号使三条 check 命令未执行，随后单独重跑通过。
- 清单重新生成无差异，HTTP 127 项，业务工具 59 项。release.py check、registry、artifacts 通过，本地 0.0.1 构件 356 文件。未执行 Manager 安装、远程 CI、发布。
- 独立审查 final09 从 49e3b5ba 复核至本步工作树，未发现新增 P0/P1。两项 P2 为模型指引误称绑定存储实例、JUnit 把正常协议返回称作成功。修正文案、补握手和管理 Skill 断言、改用 mcp_returned。复核确认两项及 I-011 已修正。

## 3. 真实宿主

8188 与 8765 使用同一 CPU 宿主，数据根为仓库下 `.artifact/dev-home/.astrophoto`。客户端断开再连两次逐项比对工具名、输入输出 Schema 与元数据，排除离线清单附加的源码位置。四个发现入口均执行。本步实调 32 个业务名，其余仅发现，前序步骤实机证据另计。

| 分类 | 数量 | 本步实调 | 本步仅发现 |
| --- | ---: | --- | --- |
| equipment | 10 | equipment_list、equipment_get、equipment_deletion_impact、equipment_create、equipment_delete | equipment_group_list、equipment_group_get、equipment_group_deletion_impact、equipment_group_create、equipment_group_delete |
| library | 16 | library_list、library_get、library_inspect_folder、library_import、library_import_status | library_update、library_list_subframes、library_add_subframes、library_deletion_impact、library_remove、library_remove_subframe、library_find_calibration、library_find_import_calibration、library_bind_calibration、library_unbind_calibration、library_batch_calibration |
| projects | 10 | project_list、project_get、project_create、project_delete、project_create_folders、project_add_assets、project_impact | project_update、project_update_node、project_remove_node |
| canvas | 9 | canvas_list_sessions、canvas_get、node_search、node_describe、canvas_apply、canvas_command_status | canvas_find_nodes、canvas_list_subgraphs、canvas_open_subgraph |
| workflow | 12 | workflow_list、workflow_get、workflow_open、workflow_delete、workflow_import、workflow_run、workflow_status、artifact_get | workflow_new、workflow_save、workflow_rename、workflow_cancel |
| node | 2 | node_inspect | node_compare |

1. HTTP status、catalog/assets 和 workflow/status 为 200。equipment/resolve 对不存在的名称返回 404，对本轮临时相机返回与 MCP 一致的名称、产品名和类型。跨源素材查询及 Agent 读取会话日志均为 403。
2. 经用户授权，按文件头确认 NGC 7000 的 5 张 FITS 都是 DrizzleIntegration 结果，按 image_result 各提交一次。5 个操作号均在重启后回查为 completed。逐文件 SHA-256 与原件相同，侧栏显示 5 张图像。原件与受管副本保留。
3. S09-4c11dd-24362 项目创建 1 个逻辑目录并引用 5 张图像。按用户授权清理临时项目和无引用同名相机，回查两张列表为空，5 个素材仍可逐项读取。项目更新、移动、移除单一节点未在本轮实机重做。
4. 空白画布添加文件节点，设置 L 通道图像并连接自动拉伸节点，参数变更及 input_ref 可回读。Siril 预览失败，未取得 node_compare 实机图像。已移除临时节点，撤销临时软件配置，重启后状态恢复。
5. 独立测试图 EmptyImage → PreviewImage，经导入、回读修订、打开、提交和按请求号回查，任务 `97a946a5-bbff-4bc2-8d1c-b0001fa9c2b0` 完成。artifact_get 返回 available，宿主读取 200，PNG 签名、128 × 128 尺寸及页面预览一致。经授权关闭标签、复核修订、删除测试工作流，回查列表为空，保留原空白画布，0 节点、0 连线。宿主保留任务记录和临时预览。运行中取消见[Step 08](step-08.md)。

## 4. 延期与验证边界

I-020 由用户明确延期到 Siril 流程重设计。真实自动拉伸日志显示 processing.py 的 stretch 缺少 choose_space 要求的 stage。previews.py 另两处调用也没有传该参数。CLI 扩展组还出现测试替身缺少 cache_provider，未将 15 项失败归为单一原因。历史尝试中的三处参数修正及配套测试均已撤回，Siril 目录无交付差异。独立原生 PNG 验证不等于 Siril 图像对比通过。

## 5. 影响文件

M 为修改，D 为删除，A 为新增。AGENTS.md 仅同步 MCP 范围，保留已有并行改动。

```text
M  AGENTS.md
M  .agents/skills/mcp-develop/SKILL.md
M  docs/api/README.md
M  docs/architecture.md
M  docs/development.md
M  docs/modules/diagnostics.md
M  docs/modules/mcp.md
M  docs/modules/storage.md
M  scripts/release.py
M  src/astrophoto/api/routes.py
M  src/astrophoto/api/security.py
M  src/astrophoto/host/bootstrap.py
M  src/astrophoto/host/extension.py
M  src/astrophoto/host/mcp_runtime.py
M  src/astrophoto/mcp/api/comfy.py
M  src/astrophoto/mcp/api/errors.py
D  src/astrophoto/mcp/api/http.py
D  src/astrophoto/mcp/api/status.py
M  src/astrophoto/mcp/discovery.py
M  src/astrophoto/mcp/runtime/runlog.py
M  src/astrophoto/mcp/server.py
M  src/astrophoto/mcp/skills/astrophoto-management/SKILL.md
M  src/astrophoto/system/log_events.py
M  src/astrophoto/system/runlog.py
M  tests/conftest.py
M  tests/integration/test_canvas_direct.py
M  tests/integration/test_canvas_receipts.py
M  tests/integration/test_catalog_pagination.py
M  tests/integration/test_diagnostics.py
M  tests/integration/test_equipment_api.py
M  tests/integration/test_equipment_direct.py
M  tests/integration/test_import_direct.py
M  tests/integration/test_library_direct.py
M  tests/integration/test_library_mcp.py
M  tests/integration/test_mcp_runtime.py
M  tests/integration/test_photography_library.py
M  tests/integration/test_unified_asset_removal.py
M  tests/integration/test_workflow_direct.py
M  tests/mcp/domains/library/test_catalog.py
M  tests/mcp/domains/library/test_contracts.py
M  tests/mcp/domains/library/test_imports.py
M  tests/mcp/domains/pagination/test_short_continuation.py
M  tests/mcp/domains/projects/test_reads.py
M  tests/mcp/domains/projects/test_writes.py
M  tests/mcp/protocol/connection/test_entry_handshake.py
M  tests/mcp/protocol/connection/test_http_sessions.py
M  tests/mcp/protocol/skills/test_management_skill.py
D  tests/mcp/runtime/host_binding/test_http_identity.py
M  tests/mcp/runtime/host_binding/test_instance_guard.py
D  tests/mcp/runtime/host_binding/test_target_discovery.py
M  tests/mcp/runtime/logging/test_http_logging.py
M  tests/mcp/runtime/logging/test_log_handover.py
M  tests/mcp/runtime/logging/test_runlog.py
M  tests/packaging/test_contents.py
M  tests/packaging/test_mcp_service_boundary.py
M  .agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/log.md
M  .agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/issues.md
M  .agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/implementation-report.md
A  .agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/evidence/implementation/step-09.md
```

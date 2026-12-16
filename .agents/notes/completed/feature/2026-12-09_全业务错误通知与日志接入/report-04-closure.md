# 收尾实施与验收

## 实施范围

- 画布和执行原生 HTTP 路由由捕获失败的分支传递证据，保留原状态码、响应信封。分发层用实际状态记录主故障，并通过响应头附阶段、原因、请求号及可用事件号。浏览器和 MCP 读取这些响应头。
- Core 五节点把结构化阶段和原因随宿主执行错误送到前端，诊断 SQLite 暂不可用时仍可展示和复制。提取文件保留缺失项计数。
- 通知由浏览器按诊断代次暂存和自动补报。复用原通知编号和呈现时间。服务端比较关联与原因字段并去重，重置后拒绝旧代次。持久诊断库身份用于跨同一数据根的宿主重启回查。页面须已取得可验证代次，待补报队列随页面关闭释放。
- 批量素材、校准和项目关联及宿主导入逐项回执保留阶段、原因和可用事件编号。部分完成和保留运行检查点的失败均记录事实和关联；用户取消保留取消终态。
- 开库和重置沿用下层诊断证据，保留给业务回执。自动开库重试、通知读取、任务历史和画布缓存对账接入重复故障归并，恢复另记。内置 MCP 监听器承担启动、退出和停止事件，区分端口冲突、配置不适用、宿主地址缺失及异常退出。

## 真实宿主

ComfyUI 0.46.0、Frontend 1.59.6，HTTP 8188、内置 MCP 8765。隔离数据根为 `.artifact/diagnostics-closure-host/.astrophoto`。

| 场景 | 可重复观察的结果 |
| --- | --- |
| 诊断库锁阻塞 | 业务库存储仍 ready，诊断状态为 store_lock_held。真实提取文件执行故障的宿主编号为 `ae1e3611-b207-45c2-93f6-d8c2c9ae2526`，详情使用中文和英文，剪贴板包含 `selected_files_missing`。 |
| 恢复补报与去重 | 浏览器收到 HTTP 503 后自动重试。HTTP 与 MCP 回查通知 `d707156d-c18c-4fbc-987d-61e52de04c8f`。同一请求重放返回 duplicate。 |
| 产品重置 | 在隔离数据根执行重置并等待库重新就绪。原通知代次再次提交返回 409。 |
| 导入中途失败 | 第二个源文件的字节锁阻止读取，第一个已入库。MCP `library_import_status` 返回 partial、复制 1 项及失败 1 项，失败项事件为 `02b1866a-22cf-4285-98de-28f59ad6cad5`。 |
| 导入取消 | 请求取消后解除测试持有的任务锁，MCP 回执 `IMP-AF8245C2` 为 cancelled，入库 0 项。 |
| 真实预览锁争用 | 隔离宿主在活动页签上持有正式结果锁，预览等待约 30 秒后返回 423、preview_lock、result_cache_busy。事件 `aa581290-9bd6-442e-b6fa-9d2d106e4475`。 |
| 宿主测试标记 | 恢复原开发宿主后运行 `tests/integration -m host`，1 passed，340 deselected。 |

## 验证与剩余项

- Python 全量非宿主回归 1,228 通过、58 跳过、2 未选中。未选中项为真实宿主测试和用户已暂缓的打包断言。前端浏览器组件测试 51 文件、437 项通过。前端类型检查、lint、build 及 Python Ruff 通过。MCP 385 项通过。API 清单和文档导航 11 项通过。
- 该轮针对 Feature 报告和已确认的收尾场景完成实现和复测。原详表 201 组尚未逐项标注与核销，未将上述场景外的入口宣布为逐项验收通过。
- 设置页的状态读取失败、节点创建或拖放的已知失败，均使用共享详情与复制入口。上述两个入口已做组件回归，仍需真实宿主逐项复现。直传恢复遇到 I/O 错误时如何保留回执仍需核对。
- 真实宿主界面已由浏览器自动化覆盖中英文详情和复制。按项目规则，用户界面预览仍待用户确认。
- 独立复核确认通知临时代次去重、迟到状态响应和 Uvicorn 启动退出隔离的修复。启动退出、正常停止、端口占用在测试中分别验证。
- 开发宿主的提取文件对话框在打开期间切换语言时，标题、内容和操作按钮同步更新，使用实际浏览器验证。暗色主题、1260×940 下验证详情、复制和切换语言，浅色主题、窄栏和键盘全流程未作为本轮验收证据。
- 已恢复 `.artifact/dev-home/.astrophoto` 的 8188 开发宿主，业务存储 ready、诊断可用、内置 MCP running。验收期间的产品重置只作用于隔离数据根。
- 打包检查中的 Siril 公共词表断言按用户决定暂缓。

## 影响文件

- HTTP 与工作流：`astrophoto/api/dispatch.py`、`astrophoto/workflow/{canvas/routes,execution/routes,node_definition,preview/inspection,preview/stretch}.py`。
- 生命周期、诊断与存储：`astrophoto/host/{bootstrap,mcp_runtime}.py`、`astrophoto/core/error_catalog.py`、`astrophoto/storage/{capacity,history,lifecycle,locations,manager,node_results,operations,schemas,workspace_state}.py`、`astrophoto/system/{diagnostics,log_events,log_store,runlog,schemas,status}.py`。
- 导入、素材与校准：`astrophoto/assets/{catalog/schemas,catalog/service,direct_imports/schemas,imports/intake,imports/schemas,imports/service,library/batch,library/service}.py`。
- Core 和客户端：`extension/core/_dependencies.py`、`extension/core/nodes/{aggregate,collect_result,file_source,folder_source}.py`、`frontend/src/{api/client,api/notificationReporting,api/status,host/canvasBridge,host/notify,host/workflowActions,host/workflowCache,main}.ts`、`frontend/src/features/nodes/errors/{NodeErrorDialog.tsx,open.ts,register.tsx,state.ts}`、`frontend/src/i18n/locales/{en,zh}/{mcp,sidebar}.json`、`mcp/src/astrophoto_mcp/{api/errors,api/library/models,operations/library/imports}.py`。
- 契约和产物：`docs/api/{http/contracts.md,inventory.json}`、`docs/modules/diagnostics.md`、`js/main.js`。
- 设置与画布反馈：`frontend/src/features/{nodes/NodesPage.tsx,sidebar/SettingsPage.tsx}`、`frontend/src/shared/Feedback.tsx`。
- 测试：`tests/backend/{test_calibration_batch_names,test_library_availability,test_preview_display,test_runlog,test_source_scan,test_storage}.py`、`tests/integration/{test_diagnostics,test_http_dispatch,test_library_mcp,test_mcp_runtime,test_photography_library}.py`、`frontend/tests/components/{NodeCatalog,NotificationReporting}.test.ts`。

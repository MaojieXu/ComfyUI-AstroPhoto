# 第三轮错误事件补充审查

本页保留用户提供的静态核对全文，共 47 项陈述（P0 3、P1 13、P2 21、P3 10）。这些是补充证据和待验收候选，部分已由 [U01–U23](events-09-uncovered-branches.md) 覆盖。P0–P3 是原审查口径。本轮未修改生产代码、未执行测试，也不将本文计入原 201 组或改变 129 条非 Siril HTTP 路由分母。

## 本轮复核和适配说明

| 证据 | 适配判断与验收 |
| --- | --- |
| MCP 工具日志默认成功，仅识别部分 `state` 值。见 `mcp/src/astrophoto_mcp/runtime/runlog.py:171-197`。 | 补 MCP-12。按各工具公开回执语义区分已受理、部分完成、读取失败和读取成功但目标任务失败。覆盖 `state`、`status`、逐项结果与缺失回执，并核对主事件归属。 |
| 导入在清理暂存及集合核对之后才写终态。见 `astrophoto/assets/imports/service.py:466-487`。 | 补 I06/I07。分别保留已提交文件的完成数量、收尾错误及需要恢复的工作。注入清理和集合核对失败，验证回执与 SQLite 事件能说明已发生的副作用。 |
| 本地缓存预览循环等待正式结果锁，检查存储关闭和作用域，没有锁等待期限。见 `astrophoto/workflow/preview/file_chain.py:24-46`。 | 补 events-05 的锁等待阶段。注入长时间持锁和客户端断开，核对可退出条件、请求终态和前端可复制的原因。 |
| 修订号类型校验直接抛 `REVISION_CONFLICT`。见 `astrophoto/api/contract.py:65-68`。 | 补 H07。非法输入与真正过期的修订号应有可区分的回执和日志，前端提示分别对应改输入与刷新。 |

与第二轮重叠的主题包括集合缺位置行（U05）、私有镜像拒绝（U06）、能力探测（U07/U13）、节点结果清理（U10）、任务压缩与恢复扫描（U11）、批量和改名补偿（U14）、重试调度（U15）、诊断面板与浏览器降级（U19/U20）。实施时复用原条目并追加具体触发事实。原文关于已登记码词条数量及旧导出契约等历史状态须按实施基线复核。

## 用户提供的原始审查记录


 下面结论来自逐项对照 8 份清单 + 当前工作树源码（HEAD 021b175a 加在途修改），并额外并行核对了 HTTP/存储、素材/导入、设备、节点/工作流、MCP/扩展、前端
 六组。只列清单未描述的具体触发/所有者/失败事实；同一触发已在 D/L/P/C/I/EQ/events/MCP/LOG/H/F 行出现的未重复。静态审计，未运行测试或真实宿主。

 分级口径：P0 账实不符、卡死或整类入口无证据；P1 原因/阶段/编号丢失或错误码张冠李戴；P2 清理、补偿、二次失败缺证据；P3 文案、罕见边界、开发期噪声。

 P0

 1. MCP 账本把失败和部分完成记成成功 — mcp/src/astrophoto_mcp/runtime/runlog.py:183 只识别 structured_content["state"] 的
    unconfirmed/rejected/cancelled/failed。画布回执的合法 partial（api/canvas.py:21）、library_import_status 的
    status=failed（operations/library/imports.py:58）、批量工具的 items[].status=failed（operations/library/assets.py:115）都会写 outcome=succeeded、
    无错误码。MCP-12 只把“已识别但 generic”列为缺口，没有覆盖“根本没识别”；这会直接污染诊断账本，使部分失败可被查询成成功。

 2. 导入全部复制成功后，收尾清理失败把任务改成 failed — astrophoto/assets/imports/service.py:466 在 advance(completed) 之前执行
    _clear_staging；staging.iterdir()、owner.unlink()、rmdir() 任一抛 OSError，storage/operations.py:341-354 会把任务记为 failed，而每次 _record 已持
    久化 processed==total、copied==total。收尾期发现集合缺失（:478-480）也同样抛错。I06 只覆盖逐项复制失败，I07 的清理失败限定在取消/会话结束，未描述
    “已全部复制却报失败”的终态矛盾。

 3. 缓存预览在正式结果锁上无上限等待 — astrophoto/workflow/preview/file_chain.py:24 以 while not acquire(timeout=0.1) 自旋；锁由节点执行
    astrophoto/workflow/execution/inputs.py:225 在复制和发布全程持有。预览请求无超时（fitsPreview.ts:17 传 timeoutMs=null），不感知客户端断开，等待期
    间占用一个 asyncio.to_thread 线程。events-05 第 18 行未描述“与节点执行争用正式结果锁”的挂起阶段。

 P1

 1. 发布/编辑时静默改写相机与滤镜归属 — astrophoto/assets/catalog/service.py:312-314 + assets/catalog/queries.py:89-92,64-65：设备已删除或改成非
    camera 时 current_camera_id 静默写 None；归档相机仍被保留；滤镜已删除则静默清成 filter_id=None/filter_state="unknown"，已归档或类型不符的滤镜仍被
    保留。EQ-16 只描述规划期抛错，未覆盖发布期静默改写。

 2. “重试剩余”调度失败无处理 — astrophoto/assets/imports/service.py:357 新建重试操作后直接 self.ops.submit，没有 :316-330 的 RuntimeError 包装；执行
    器关闭时操作留在 queued，HTTP 返回通用 500。I05 只描述首次提交的调度失败，未描述 retry_remaining 同因不同出口。

 3. 批量操作遇非 StorageError 时中断整批 — astrophoto/assets/library/batch.py:158 只捕获 StorageError；批量子项中的 SQLAlchemyError、OSError、损坏
    marker 的 JSONDecodeError 会让整个请求 500，而前几项已提交且无逐项结果。L05/L06 只覆盖业务错误子项，未描述“部分已提交、整批无回执”。

 4. 改名提交后的 finally 覆盖主错误 — astrophoto/assets/library/managed_rename.py:128-133 在事务结束后 _reconcile；read_json 失败或 journal 身份不符
    会覆盖原始业务错误，甚至把已提交的改名变成 RECOVERY_REQUIRED。L10 只覆盖改名前的校验与目录核验。

 5. assets_by_ids 实际抛 KeyError 而非清单写的 ASSET_NOT_FOUND — astrophoto/assets/library/service.py:92 的 records[ident]，来源 queries.py:159-167
    内连接 AssetLocation；子帧成员缺行时 catalog/service.py:199 的成员页整页变成 INTERNAL_STORAGE_ERROR。L01 明确点名该函数并计划 asset_missing，当前
    分支实际不会产生该原因。

 6. 请求体类型错误被当成 409 修订冲突 — astrophoto/api/contract.py:61-68 的 _expected_revision 和 :53-56 的 _host_path 在 pydantic BeforeValidator 中
    抛 StorageError，而 RouteSpec._input（:128-133）只捕获 ValidationError，异常原样外泄。PATCH /storage/settings 等收到字符串 expected_revision 时返
    回 409 REVISION_CONFLICT，_evidence_for 还记成 apply_change/handler_exception；用户按提示刷新后仍会 409。

 7. 内置 MCP 私有路由拒绝绕过观测层 — astrophoto/api/routes.py:109-148 的 private_action 在 _private_allowed 不通过时直接返回，跳过
    dispatch.observe，因此没有 http.request 事件；响应里的 request_id 是新生成的 uuid4()，与任何事件无关；authorize_private_route 事件还被
    _PRIVATE_REJECTION_INTERVAL=60s 全局限频。H01/H03 只覆盖 dispatch.py 内的特殊拒绝和 native 路径。

 8. MCP 设备/素材错误重映射丢弃真实编号 — mcp/src/astrophoto_mcp/api/library/errors.py:43、api/equipment/client.py:43-44 重建 HostResponseError 时只
    带 fields，丢掉 api/errors.py:108-113 已解析的 request_id/event_id；且 HostResponseError.request_id/event_id 全仓无读取者。MCP-08 要求保留已验证
    编号，这里的域客户端是另一所有者且明确丢弃。

 9. /mcp、/mcp/retry 的 403 被记成内部存储错误 — astrophoto/host/mcp_runtime.py:180,186 返回 {"error":"UNAUTHORIZED"}，两个路由是 native=True，不走
    typed respond()；dispatch.observe 把无结构原生错误记为 INTERNAL_STORAGE_ERROR/handler_exception，响应也没有 request_id。MCP-02 只覆盖启动/监听，
    未覆盖重试入口被拒。

 10. 画布未就绪时 Core 节点以“输入非法”失败 — frontend/src/host/nodeResultScope.ts:22-25 在 workflowCache.tabId() 未就绪时返回
     ''；extension/core/nodes/aggregate.py:26 的 _hidden() 只声明 unique_id，node.hidden.extra_pnginfo 恒为 None，于是
     astrophoto/workflow/execution/inputs.py:128-130 走 node_scope(None, node_id)，抛出 INVALID_REQUEST "A node result scope needs a workflow id"。
     events-05 第 5 行只把“范围无效”当用户输入错误，未描述宿主握手缺失。

 11. 输入目录列举失败被报成通用后端异常 — astrophoto/storage/aggregation.py:21 的 path.iterdir() 未捕获 OSError；_publish_collection 只把 aggregate
     包进 StorageError 转换，节点包装最终记 execute_backend/backend_exception + INTERNAL_STORAGE_ERROR。events-05 第 6 行只覆盖“展开后无文件/复制时消
     失”，未覆盖“目录本身不可列举”。

 12. 诊断对话框自身失败不可复制编号 — frontend/src/features/diagnostics/DiagnosticsDialog.vue:62-69（查询失败）、:73-88（导出失败）只把 errorText 写
     进自绘 <p role="alert">，不显示 code/requestId，也没有复制入口；DiagnosticsDialog 不在 IssueNotice/共用详情的覆盖范围内。LOG-05/LOG-08 覆盖后端
     查询/导出，未覆盖该前端出口。

 13. 侧栏隐藏宿主兼容性告警 — frontend/src/features/sidebar/Sidebar.tsx:26-27 把 useResource(fetchStatus) 的 error 吞成 compatibility=null，:83-90 的
     “不支持/未验证”告警因此直接消失；顶部刷新 :104 的 void refreshStatus() 失败也无提示。F01 只定义传输层原因，未指定 /status 读取失败的用户出口。

 P2

 1. 任务历史压缩失败只写 warning — astrophoto/storage/history.py:126-139 失败时 logger.exception 后重抛，app.py:83-85 仅 logger.warning，开库继续成功
    ；_import_retryable（:97-105）把任何异常吞成“可重试→保留”。events-04 与 events-01 D07 均未命名 history.compact 的失败分支。
 2. /storage 快照被附属清理扫描拖垮 — astrophoto/storage/recovery.py:170-189 的 os.scandir/lstat 只捕获 ValueError/FileNotFoundError，runtime.py:327
    的 db.session 也无降级；runtime 目录不可读或库读失败会让整个状态快照报 STORAGE_PATH_UNWRITABLE/INTERNAL_STORAGE_ERROR，坏 marker 还被静默
    continue。D24/D26 只覆盖位置与容量快照。
 3. 畸形产物条目被静默丢弃 — astrophoto/workflow/execution/artifacts.py:22-53 对非 astrophoto_* 的畸形图片条目 continue，整体仍 2xx；events-06 第 18
    行只描述历史结构异常时抛 INVALID_RESPONSE。
 4. 节点结果清理失败仍占缓存额度 — astrophoto/storage/node_results.py:285,318,491 与 preview/file_cache.py:109 的延迟清理、恢复清理、退役清理只写
    logger，失败目录仍被 node_cache_bytes 计入额度，后续以 CACHE_LIMIT_EXCEEDED 出现在下一次预览/节点。events-01 D30/D31 是另一套 storage/cache.py。
 5. MCP 监听层拒绝无事件 — astrophoto/host/mcp_runtime.py:63-73 的 LocalOnly 对 Host/Origin/Forwarded/Sec-Fetch-Site/非回环对端直接 403 空头 +
    Forbidden，无 logger、无事件、无请求号；MCP-02/MCP-05 均未覆盖这个 ASGI 入口。
 6. MCP 删除对账自身失败被吞 — mcp/src/astrophoto_mcp/operations/equipment/deletion.py:44-50 的 except ToolError 把回查失败统一成一句 'the original
    target could not be verified'，网络/超时/4xx/实例不符全部丢失。MCP-11 只覆盖主删除结果未确认。
 7. MCP 会话作用域与容量 — mcp/src/astrophoto_mcp/protocol/session.py:13,39 的 SESSION_SCOPE_UNAVAILABLE、SESSION_STATE_FULL 不在
    MCP-10；confirmations.preview 直接失败，账上只有 generic 工具失败。
 8. MCP 事件适配器静默丢弃 — astrophoto/host/mcp_runtime.py:23-27 对非 dict、缺 event_name/phase 的记录直接 return，不计数不告警；MCP-14 的“有界计数”
    只覆盖 sink 异常。
 9. 非直连/无实例模式下 MCP 工具面为空 — mcp/src/astrophoto_mcp/server.py:103-113 在非本机直连或无 host_instance_id 时不注册业务/诊断工具，调用回
    UNKNOWN_TOOL 并被记 tool_not_registered；MCP-04 只描述“未知工具名”，未描述部署模式导致的整类缺失。
 10. 设置写入失败的补偿可能覆盖原错误 — astrophoto/host/integration.py:71-75 在 write_storage_settings 失败后调 self.close()；close 再抛错会顶替写入
     错误，was_active 为真时还可能配置未落盘而运行态已变。events-06 宿主行只写到“清理/外部动作失败”。
 11. 宿主对话框不可用时操作静默无反应 — frontend/src/host/dialog.ts:29-44 在 showExtensionDialog() 返回 undefined 时让“详情/诊断”按钮点了没反应
     ；:48-58 的 confirmAction 只有 finally 没有 catch，dialog.confirm 抛错时删除、取消任务、离开未保存页都直接终止。F08 只覆盖共用通知/详情打开后的
     内容。
 12. 直传票据持久化失败静默 — frontend/src/features/assets/directTransfer.ts:5-17 的 savedTicket/saveTicket 在隐私模式或存储禁用时静默失效；刷新后
     DirectImportProgress 无法续传，用户可能重选文件重复上传。events-04 的 sessionStorage 行只限 TaskPanel 的 dismissed/expanded。
 13. 节点错误详情复制失败无反馈 — frontend/src/features/nodes/errors/NodeErrorDialog.tsx:44-52 的 promptId 复制在 !navigator.clipboard 时直接
     return，catch 只把 copied=false，不设 copyFailed；同文件 copyEvidence 有提示。F08 的剪贴板项只落在共用通知/详情。
 14. MCP 重试失败与轮询失败合并 — frontend/src/features/sidebar/McpIndicator.tsx:80-83 的 retry() catch 只置 failed=true，渲染成与轮询失败相同的
     mcp.statusFailed，没有错误码/请求号；events-08 MCP-02 是服务端启动，未描述前端重试动作。
 15. 设备 409 重试丢弃刚取回的数据 — frontend/src/features/equipment/pages/OpticalTrainEditor.tsx:116-122 先 fetchTrain 取最新组合，再 change({
     ...edit }) 丢掉 current、edit.saved 也不更新；EQ-10 只说明死分支不可触发，EQ-22 只覆盖重载失败。
 16. 空 patch 显示“已保存”但没发请求 — frontend/src/features/equipment/api.ts:97,130 在 patch 为空时直接返回本地对象
     /undefined，EquipmentForm.tsx:25-27 与 OpticalTrainEditor.tsx:38-39 仍调用 saved(...) 跳转详情。
 17. 设备成员上限静默吞选择 — frontend/src/features/equipment/pages/OpticalTrainEditor.tsx:97,108 的 if (filter_ids.length <= 50) 直接丢弃整次更改，
     快速新增后的 slice(0,50) 也不提示；EQ-02/EQ-08 只覆盖服务端校验。
 18. 相机名过滤静默返回空集 — astrophoto/assets/catalog/queries.py:339-343 在 device_queries.by_name 取不到或不是 camera 时 rows=[]，不报错；EQ-16 只
     覆盖写入期绑定失败。
 19. 批量 asset_ids 缺失静默缩短列表 — astrophoto/assets/library/queries.py:159-167 的 Asset.id.in_(ids) 不产生缺失行，响应只是更短的列表；L01 把“批
     量 ID 查不到”写成 ASSET_NOT_FOUND，实际是静默部分结果。
 20. 损坏设备快照在列表投影中被静默忽略 — astrophoto/assets/catalog/queries.py:262-279 用 (row.get("equipment_snapshot") or {}).get("name") 回退
     None，坏快照被当成“未记录设备”，还会从 equipment=/unknown= 过滤中消失；EQ-17 只在写入/编辑读取时抛 RECOVERY_REQUIRED。
 21. 请求体传输中断记成服务端内部错误 — astrophoto/api/dispatch.py:137-147 的 iter_chunked 在客户端断开时抛 ConnectionResetError/ClientPayloadError，
     落入 :286-298 的通用分支：INTERNAL_STORAGE_ERROR、stage=dispatch_handler、handler_exception，处理器并未执行。H05 只列媒体类型、长度、累计超限
     ，H12 只覆盖 CancelledError。

 P3

 1. FITS 非有限定标关键字被静默改写 — astrophoto/assets/fits.py:44-48 把非有限 BSCALE 变 0.0，render_png（:115-132）乘 0 后整幅预览全黑；L12 未覆盖“
    合法但非有限的定标值”。
 2. 原子写清理失败覆盖真正原因 — astrophoto/core/config.py:60-77 的 finally: unlink(missing_ok=True) 在写入已失败后再抛清理错误，调用方只看到第二个异
    常。
 3. 诊断写线程无顶层保护 — astrophoto/system/runlog.py:436-475 的 _run 没有顶层 try/except，未捕获异常会让守护线程退出，而 capabilities() 仍报
    available，队列满后开始丢事件；LOG-01/LOG-03/LOG-04/LOG-10 均未覆盖“线程已死、状态仍可用”。
 4. 保留运行时的退出重试无事件 — astrophoto/storage/runtime.py:167-198 在启动失败且清理失败时 atexit 重试 close()，再次失败只有 stderr，无事件、无可
    用性字段。
 5. 汇集节点槽位键名解析失败 — extension/core/nodes/aggregate.py:35 的 int(''.join(filter(str.isdigit, item[0]))) 对不含数字的连线键抛 ValueError，落
    INTERNAL_STORAGE_ERROR；events-05 第 5 行只覆盖槽位值无效。
 6. 工作流产物路由把全部错误映射 404 — astrophoto/workflow/canvas/routes.py:149-158 对任何 StorageError（含工作区不可用、SOURCE_NOT_FOUND、数据库错）
    统一 fail(exc.code, 404)；events-06 第 10 行只写“有回执”，未描述状态码不可区分。
 7. 节点书签/本地偏好读取失败静默 — frontend/src/features/nodes/NodesPage.tsx:56-64 的 getSetting 失败保留旧内存值且无提示
    ；shared/useStoredChoice.ts:5-16 的 localStorage 读写失败也静默回默认。
 8. 节点定义翻译拉取失败静默 — frontend/src/i18n/nodeDefinitions.ts:20-32 的 /api/i18n 失败后清空重试标记，中文界面回退英文/后端文案，无记录。
 9. MCP 把状态读取记成受理 — mcp/src/astrophoto_mcp/api/library/client.py:87 的 import_request(result='operation_status') 与 validate_import_receipt
    都调用 record_operation，一次查询被写成 mcp.http/operation.receipt observed accepted。
 10. MCP 对 GET 也提示“写入可能未确认” — mcp/src/astrophoto_mcp/api/http.py:105-108 的 verify_runtime 不区分方法，只读工具身份头不符时也建议按写操作
     回查。

 对现有清单的影响

 - 上述分支中，至少 5 处与清单现有结论直接冲突，不只是“没写”：I06/I07 未覆盖导入收尾清理导致的终态矛盾；L01 点名 assets_by_ids 但实现是 KeyError；L10
   未覆盖改名 finally 回滚；H07 未覆盖请求体校验器抛领域码；MCP-12 未覆盖 partial/status/items 的账本识别。
 - 通知呈现没有持久化、直传未写 operation.*、前端仍丢 event_id/X-Request-ID、诊断对话框 selector/导出旧契约、5 个登记码缺词条，这些已在 log.md、
   report-01 和 notification-plan 中登记，本次未重复计入。
 - 建议先补 P0 三项和 P1 的 6/7/8/9 四条共享边界，再按业务线补分支；闭环时用注入用例分别验证 SQLite 可用/不可用与 MCP 回查。如需，我可以把这份结果整
   理成 events-*.md 的新增行或单独审计附页。

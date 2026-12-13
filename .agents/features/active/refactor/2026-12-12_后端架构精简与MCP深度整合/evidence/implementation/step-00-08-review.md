# Step 00–08 综合代码审查

基线为 Step 00 之前的 `49e3b5ba`，终点为 `cbabb1d1` 加 Step 08 未提交工作树，包括新增的 `src/astrophoto/host/services/workflow.py`。按[最新 D3](../../log.md)采用单用户、单 Agent、单宿主。主审与一名独立 Agent 核对。短路径相对 `src/astrophoto/`。各问题实际发生频率未知。

## P0

未发现达到 P0 的问题。

## P1

### 旧路径已失效，重命名或删除仍会执行

Step 06，基线已有。`mcp/operations/projects/tree.py:249–275`、`mcp/operations/projects/deletion.py:29–44`、`assets/projects/service.py:84–89,128–154,248–262`。读取和写入分属不同事务。独立审查用内存 SQLite 及真实服务复现，在最后一次路径查询后将父目录 /A 改名为 /B，再执行 /A/X 的改名，实际写到 /B/Y，回执声称 /A/Y。删除探针也能删除 /B/X 并回报删除 /A/X。节点 ID 未变化，用户确认的逻辑路径已失效。影响令牌只含目标及后代，祖先变化未被检测。

建议在写事务中重解源路径和目标父路径，核对节点 ID。删除同时复核预检路径。变化时返回修订冲突。回归需覆盖同一用户通过界面移动父目录的情形，断言原节点仍在。

### 未分类后端异常会把本机路径暴露给 MCP

Step 01 引入，影响共用直连入口。`host/services/__init__.py:68–78` 遇到未被 `classify_failure` 覆盖的异常直接抛出。独立审查经 FastMCP、`equipment_get` 及真实 HostServices 注入带合成路径的 FileNotFoundError，调用者收到了原始异常和完整模拟路径。旧 HTTP 边界有安全映射，见 `api/dispatch.py:450–460`。

建议在直连边界将未分类内部异常映射为可诊断的安全错误，保留原始异常链和阶段。分别验证带路径和 SQL 参数的异常、已提交未确认、模型校验与取消。


### D3 的运行实例和存储实例验证仍在生产路径中

- `mcp/server.py:41–44`、`host/services/canvas.py:15–22`、`host/services/workflow.py:16–22` 仍校验运行实例。`host/services/__init__.py:37–62` 仍要求业务操作传入存储实例号。
- `mcp/operations/library/imports.py:22–41,58–81` 仍发出并强制解析 `v1.<存储 UUID>.<操作 UUID>`。导入返回的完整操作 UUID 单独用于回查会触发 `INVALID_TASK`。`mcp/protocol/pagination.py:26–46` 和 `confirmations.py:14–34` 仍比较带实例号的 target。
- 这是用户改选 C 后的交付缺口。按操作号回查当前库，保留业务目标、确认令牌、请求归属和租约。移除实例透传时同步更新工具说明、测试与文档。

## P2

### 直连后的业务事件丢失 MCP 调用关联

Step 01–06。`mcp/runtime/runlog.py:180–186` 的调用上下文没有传入 `system/runlog.py:46–54,95–106,388–403`。独立探针在 MCP 层看到 trace 和调用 ID，工作线程内 `origin_fields()` 返回空字典。变更事件可能归属 system，任务无法保存原始调用链。导入业务字段 `origin="agent"` 仍然有效。建议通过宿主装配把调用 ID、追踪号和发起方传给业务上下文，核对操作入队及完成日志。

### 画布已修改却可能收到拒绝回执

Step 07，基线已有。静态核对 `src/frontend/src/host/canvasBridge.ts:203–213,265–268`、`workflow/canvas/service.py:71,233–243`。请求上限 256 KiB，浏览器在执行编辑后才检查 240 KiB 的回执上限。一次约 245 KiB 的可编辑文本可能写入成功，因回显文本过大而返回 rejected，且修改记录缺失。建议发送紧凑成功回执，证据不足时返回 unconfirmed。测试应核对实际控件值、回查与修改记录。


### 同一宿主开库后丢失排队任务取消记录

`host/services/workflow.py:65–73`、`workflow/execution/service.py:83,103–111`。在未开库时取消排队任务，ComfyUI 删除该任务且无历史。以相同执行对象、同一任务号和队列替身复现，查询先返回 `cancelled`，打开库后变成 `unknown`。原因是缓存键从 `(None, task_id)` 变为含存储号的键。建议按当前执行服务内的任务号查找，测试开库前后及取消回查。基线已存在。

### 名称大小写改变会让同一查询的续页失败

`mcp/operations/library/subframes.py:17–22`、`library/calibration.py:30–37` 和 `projects/tree.py:63–70,170–175`（后两处同属 `mcp/operations/`）。句柄核验采用规范化名称，内部游标摘要采用原始拼写。用真实分页函数和模拟会话复现首查 `Lights`、续查 `lights`，句柄通过后报 `INVALID_CURSOR`。建议保存并复用首查参数，覆盖大小写、空白及其他对象。子帧逻辑在基线已存在。

### 登记产物读取会与存储关闭或重置竞争

`host/services/workflow.py:50,77–78`、`workflow/execution/service.py:113–124`、`workflow/canvas/service.py:81–89`、`workflow/preview/inspection.py:43–48,84–85,148–153`。获取存储后等候队列或线程，再解析登记输出。该读操作未计入 `storage/lifecycle.py:299,328–340,668` 等待的请求数。静态确认存在使用已关闭存储的窗口。建议在实际读取登记输出的工作线程持有租约，覆盖等待取消及重置。原生图片查询仍可独立运行。

### 导入超限时两入口返回不同错误

`workflow/canvas/routes.py:200–217` 在正文超过 4 MiB 时以空信封处理，返回 400 和 `INVALID_CANVAS_REQUEST`。直连 `workflow/canvas/service.py:65–72` 返回 `CANVAS_REQUEST_TOO_LARGE`。前轮离线复现。需明确统一契约并测试上限及多一字节，保持零派发。

### 队列故障在 MCP 日志中被误记为输入拒绝

`mcp/api/workflow.py:87–89,111–113,125–127`、`mcp/runtime/runlog.py:230–236`、`core/error_catalog.py:73–84`。前轮探针验证 `HOST_JOB_UNAVAILABLE` 被记录为 `rejected`。同类还包括取消不可用及宿主响应损坏。应按宿主故障记录 `failed`，保留失败阶段和操作号。详见 [Step 08 首审](step-08-review.md)。

## 测试与门禁

### P1 · Workflow 迁移后 29 项测试失败

主审两组定向 pytest 共 658 项，629 通过，29 失败。失败集中在 `tests/mcp/domains/workflow/test_workflow_tools.py` 27 项、`tests/integration/test_canvas_direct.py` 旧 HTTP 选页 1 项、`tests/mcp/runtime/logging/test_log_handover.py` 传输日志 1 项。测试依赖旧传输和装配方式，不能据此推断 29 个运行时缺陷。需改为注入服务、页面和原生队列替身，保留错配回执、取消、产物归属及日志断言。补充 12 个工具成功和失败路径零扩展内部 HTTP 的证据。

### P2 · 迁移门禁未覆盖最后 12 个工具

`tests/packaging/test_mcp_service_boundary.py:33,76,155–194` 仍按 07 检查 47 项。实际调用门禁函数，07 得 0 项，08 得 12 项，全为模块别名 api 的误报。规则仅追踪同文件 helper，未识别 WorkflowClient。建议改为检查实际导入和绑定，配合动态 HTTP 拦截及反例。

### P2 · 数据库依赖门禁可漏检

`tests/packaging/test_library_architecture.py:30–32,46–53,69–90` 相对导入从仓库根解析成 src.astrophoto，匹配时使用 astrophoto.database 前缀。写入事务检查还依赖文件名后缀。建议统一按 src 为导入根，补充相对导入与写模块更名反例。

## 验证边界

- Step 00 核对门禁。Step 01–02 检查设备直连及删除。Step 03 检查调度、变更通知及任务历史。Step 04–06 检查素材、导入、项目和确认。Step 07–08 检查画布、预览、队列和任务产物。
- 第一组覆盖 tests/mcp、tests/packaging 和 integration 下的 test_import_direct、test_direct_services、test_library_direct、test_equipment_direct、test_canvas_direct、test_workflow_execution_api、test_canvas_receipts，514 通过、29 失败。
- 第二组覆盖 backend 下的 test_operation_scheduler、test_library_notifications、test_task_history 和 integration 下的 test_library_mcp、test_canvas_api、test_canvas_binding、test_canvas_broker_edges、test_canvas_comparison、test_mcp_runtime，115 通过。
- Step 08 首审中的多宿主端口竞争已按最新 D3 排除。没有运行全量测试、操作真实浏览器或真实宿主。本轮未修复、提交或归档。

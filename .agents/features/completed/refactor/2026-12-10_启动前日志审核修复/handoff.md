# 交接：AstroPhoto 启动前会话日志最终验证

## 你的任务

接手 AstroPhoto「启动到首次导入之前」的会话日志修复，完成真实宿主验证、收尾未完成项，并更新修复记录。不要重做已完成的实现。

- 项目根：`C:\Users\Administrator\Desktop\WorkSpace\ComfyUI-0.46.0\custom_nodes\ComfyUI_AstroPhoto`
- 修复记录：`.agents/features/active/refactor/2026-12-10_启动前日志审核修复/log.md`（先读它）
- 权威文档：`docs/modules/diagnostics.md`（结构化日志、日志写入标准）、`docs/development.md`（dev-home 启动）、`docs/support/astrophoto-bug-report/SKILL.md`（无源码读者视角）

## 判定标准（逐行自检，全部满足才算合格）

1. `event_name` + `source` + `attributes.stage` 唯一指向功能和生产代码位置。
2. `attributes.phase`/`outcome` 表达实际状态；只有 started 没有终态不合格。
3. 失败记录同时有 `error_code`、`reason_code`、`stage`、`failure_role`；根因未定时写明缺失证据。
4. 同一业务操作能用真实 `request_id`/`trace_id`/`operation_id` 串联。
5. `attributes` 写阶段、计数、耗时等可核对事实；不写路径、异常原文、堆栈、凭据；≤2048 字节。
6. `body` 一句话说明操作与结果，供无源码读者使用。

字段位置：顶层只有 `timestamp`/`severity_text`/`source`/`event_name`/`body`/`attributes`；`phase`、`outcome`、`stage`、`error_code`、`reason_code`、`duration_ms`、`trace_id`、`request_id` 都在 `attributes` 内。

## 已完成，不要重做

- 基础设施：`astrophoto/system/runlog.py`（progress body、body 首字母大写、写入丢失补记 `logging.records_lost`、`record_background` 透传属性到恢复记录）、`log_events.py`（新增 `http.poll`；`background.recovered` 增加 `route`/`step`/`http_status`；`storage.log_migration` 增加 `step`/`records`；`backend.started` 增加版本；删除无生产者的 `tasks.poll`）、`startup_log.py`（`move_to` 返回记录数）、`host/bootstrap.py`（迁移记录 `records`）。
- 宿主：`host/extension.py`（`host.startup` 终态与复用分支、版本事实）、`host/mcp_runtime.py`（MCP 失败阶段）。
- 开库：`storage/lifecycle.py`（自动重试归并、耗时）、`storage/notices.py`（发布锁超时的 stage/reason）。
- HTTP：`api/dispatch.py`（只读 GET 的 `STORAGE_NOT_OPEN` 用 `http.poll` 归并 + `background.recovered`；其他失败的具体 stage/reason；删除死常量）。
- 前端：`frontend/src/api/{failureReporting,notificationReporting}.ts`、`features/storage/useStorageLifecycle.ts` 及 9 处通知上报；`js/main.js` 已用 `pnpm -C frontend build` 重建（旧产物曾发送已退役的 `body.event_id`，导致 14 条 422）。
- MCP：`mcp/src/astrophoto_mcp/runtime/runlog.py`（未注册工具、参数校验、传输失败、unconfirmed 的 outcome 与四要素）。
- 测试：`tests/backend/test_runlog.py` 已同步并新增 `storage.log_migration`、`logging.records_lost`、progress body 用例；`tests/backend/test_storage_failure_evidence.py`、`tests/integration/test_diagnostics.py` 已同步。

基线（离开时）：`uv run pytest tests/backend/test_runlog.py tests/backend/test_storage_failure_evidence.py tests/integration/test_diagnostics.py -q` → 18 passed；`tests/backend tests/nodes` → 846 passed（3 failed 已处理）；`mcp/tests` → 383 passed；`frontend typecheck`、`lint`、`build` 通过；全部改动文件 Ruff 通过。

## 工作树约束

- 工作树有大量未提交的 JSONL 重构改动，属于在途工作。禁止 `git reset --hard`、`git checkout .`、`git clean -fd`、`git stash`、`git add -A`。
- 可能仍有子代理在写测试（run `8755816d-d07d-4cce-ab47-a2165c1cea85`）。改测试前先确认它已结束，避免覆盖。
- 前端没有 `watch` 进程。改 `frontend/src` 后必须 `pnpm -C frontend build`，否则浏览器仍加载旧产物。
- 不改日志格式、事件名、API 契约，除非确有缺口；新增事件/属性/原因码必须同时改 `log_events.py`、`docs/modules/diagnostics.md`、相关测试。
- 不新增依赖，不加网络请求，不在日志里写路径、异常原文、堆栈、凭据。
- 节点和界面的用户预览由用户操作，不代点。

## 你必须完成的最终阶段

### 1. 复核基线

```sh
uv run pytest tests/backend tests/nodes -q
uv run pytest mcp/tests -q
uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py
pnpm -C frontend typecheck
pnpm -C frontend lint
```

任何失败先判断是本次改动引入还是测试滞后；测试滞后按当前实现更新断言，源码缺陷按判据修复。

### 2. 真实宿主验证

1. 核对监听 `8188` 的进程与其数据根指向 `.artifact\dev-home`，停止该宿主。
2. 清空 `C:\Users\Administrator\Desktop\WorkSpace\ComfyUI-0.46.0\custom_nodes\ComfyUI_AstroPhoto\.artifact\dev-home`（含 `.astrophoto` 全部内容）。这是开发数据根，清空前确认实例正确。
3. 从宿主根按 `docs/development.md` 启动：

```powershell
Set-Location <宿主根>
$devHome = Join-Path $PWD 'custom_nodes\ComfyUI_AstroPhoto\.artifact\dev-home'
New-Item -ItemType Directory -Force -Path $devHome | Out-Null
$env:USERPROFILE = $devHome
$env:HOME = $devHome
uv run --no-project --python .venv main.py --cpu --listen 127.0.0.1 --port 8188
```

4. 打开 AstroPhoto 面板，走到素材库、设备库、项目列表出现、尚未导入。
5. 读取本次会话 JSONL：开库前在 `$devHome/.astrophoto/../../__astrophoto/logs/pending/`（宿主用户目录下 `__astrophoto/logs/pending/`），开库后在 `.artifact\dev-home\.astrophoto\runtime\logs\`。两个位置都要看，确认迁移前后记录连续。
6. 按六条判据逐行判定，列出不合格行及其缺口。

重点核对：

| 期望 | 检查点 |
| --- | --- |
| 迁移有记录 | `storage.log_migration` 带 `step=moved`、`records` |
| 启动有终态 | `host.startup` started → finished（`step=registered`） |
| 版本事实 | `backend.started` 带 `comfyui_version`、`frontend_version` |
| 开库耗时 | `storage.ready` 带 `duration_ms` |
| 探测不误导 | 开库前只读 GET 只出现一条 `http.poll`，开库后出现 `background.recovered`（带 `route`），不再有孤立 503 ERROR |
| 前端上报可用 | 不再出现 `retired_diagnostics_field` 422 |
| 通知不重复 | `notification.presented` 每个通知一次，`/storage/notices/acknowledge` 不再短时间连续多条相同调用 |

### 3. 失败场景（至少 2 个）

- 数据根不可写或根校验失败；
- schema、锁或工作区恢复冲突；
- 前端上报被拒（可临时构造）。

确认 `storage.failed` 或 `http.request` 带具体 `stage`、`error_code`、`reason_code`、`failure_role`，并能按 `request_id`/`trace_id` 关联到前一步骤。

### 4. 修复与重跑

只修判定不合格的日志生产点，重复第 2、3 步，直到正常路径与失败路径都合格。每轮记录改动与证据。

### 5. 更新记录

在修复记录 `log.md` 追加：

- 本次会话 JSONL 的文件名与逐行判定表（合格/不合格及理由）；
- 真实宿主验证的实际结果，区分「真实宿主验证」「模拟」「未执行」；
- 新增或修改的文件、注册表项与文档；
- 仍未覆盖的项与原因，不得把未执行标为通过。

## 交付格式

1. 真实会话日志路径与逐行判定结论（不合格行必须有明确缺口）。
2. 本轮改动文件清单，每项对应哪条判据。
3. 全部检查与测试的完整结果。
4. 未完成项：原因、缺失证据、建议承接方式。
5. 明确说明哪些结论来自真实宿主，哪些来自模拟或推断。

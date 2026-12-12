# report-07：system/ 与全仓横切重复模式

范围：`src/astrophoto/system/` 全部文件（8 个实现文件 + `__init__.py`，合计 1465 行），以及 `assets/`、`equipment/`、`api/`、`core/`、`mcp/` 中与日志、分页、变更记录、路由声明、错误映射相关的横切骨架。只读分析，未修改任何源码、测试、文档。

标注约定：**【事实】** 均带 `path:line`；**【推断】** 为基于事实的判断；**【建议】** 为可执行方向。

---

## 0. 结论摘要

1. **`system/` 不是一个同质层。** 8 个文件实际分属四类职责：事件登记（`log_events.py` 552 行）、会话写入器（`runlog.py` 403 + `startup_log.py` 117）、浏览器上报入口（`diagnostics.py` 97 + `routes.py` 82 + `schemas.py` 94）、宿主状态组装（`status.py` 82）。第 9 个模块 `operations.py`（37 行）是任务调度器，与诊断无关，只被 `storage/operations.py` 使用。**【事实】** `system/__init__.py:1` 自述为 “Host status, scheduling, and diagnostics”，把三件不相关的事压在一个包名下。
2. **ZIP 导出链路已不存在。** 现行下载是 `GET /diagnostics/session-log` 原样返回当前会话 `.jsonl`（`src/astrophoto/system/routes.py:23-37`），前端只做二进制下载（`src/frontend/src/api/diagnostics.ts:13`）。文档已声明移除（`docs/modules/diagnostics.md:120`）。残留在错误码与原因码表里的导出相关条目已无生产者（见 §2.2 末）。
3. **两份 `RunLog` 不是重复实现，但是同一职责的两段。** `system/runlog.py` 负责“校验 + 投影 + 落盘”，`mcp/runtime/runlog.py` 负责“在 MCP 进程侧构造事件并交给宿主的 sink”。两者共享同一套事件字段词汇（`source/event_name/phase/outcome/stage/reason_code/error_code/failure_role/duration_ms/attrs/ids`）和同一份丢失计数/降级语义，字段形状与级别判定各写一遍。逐函数对比见 §2.3。
4. **“五件套”骨架是本仓最大的横切重复。** `assets/` 与 `equipment/` 共 7 套 `queries.py + writes.py + service.py + routes.py + schemas.py`，合计 5822 行，占两个业务域 8484 行的 69%。其中 `equipment/devices` 与 `equipment/trains` 的 `service.py`、`routes.py` 是**结构完全同构**的（归一化 diff 后仅剩名词差异）。
5. **同名不同实的 `pagination.py` 有 3 份。** `assets/`（内存 offset 游标）、`equipment/`（SQL keyset + 指纹游标）、`mcp/protocol/`（会话句柄包装后端游标）实现三种不同协议，没有一条代码可共享，但都对外承担 `limit + after` 语义，默认值 50/100 不一致。
6. **错误处理有 7 层，其中 1 层是纯字符串铸造器，1 层几乎纯拼装。** `mcp/protocol/errors.py`（19 行）与 `mcp/api/library/errors.py`（58 行）没有独立职责，前者的 4 个函数都是 `ToolError('CODE: ' + detail)`。
7. **同一概念 3 处以上重复定义的有 6 类**：UUID/CanonicalId 校验（5 处）、排序枚举（3 处）、分页参数（6 处 schema + 3 处实现）、错误码（3 张表：后端 1 张 + 前端 2 张）、HTTP 错误信封（4 种形状）、素材/设备引用字段（跨 20+ 文件）。

---

## 1. system/ 职责

### 1.1 逐文件职责（行数为 `wc -l` 实测）

| 文件 | 行数 | 真实职责 | 主要入口 / 调用方 |
| --- | ---: | --- | --- |
| `system/__init__.py` | 1 | 仅一行 docstring，无导出 | —（`system/__init__.py:1`） |
| `system/log_events.py` | 552 | 事件登记表与校验器：37 个事件名（`:38`）、每事件属性白名单与类型（`:79`）、130 个原因码（`:152`）、字段预算（`:214` `MAX_ATTRS_BYTES`、`:254` `MAX_ATTACHMENT_BYTES`）、设备/业务日志字段白名单（`:215`、`:246`、`:229`）、级别判定（`:428`）、附件校验（`:451`）、`build_event` 总校验入口（`:468`） | `runlog.py`；`assets/change_log.py:4`；`equipment/change_log.py:6`；`api/dispatch.py:20`；`host/extension.py:14` |
| `system/runlog.py` | 403 | 会话写入器与门面：ContextVar 绑定 writer/correlation（`:23-25`、`:47`、`:76`）、模块级 `record` 门面（`:117`）、`RunLog`（`:169`）含丢失计数（`:209` `_note_lost`）、补记 `logging.records_lost`（`:227` `_flush_lost`）、连续失败归并（`:240` `record_background` + `:150` `_ContinuousFailure`）、`LogEvent` → 6 字段 JSONL 行（`:297` `_entry`，含 body 文案拼装 `:337-366`）、默认来源推断（`:370`）、correlation 合并（`:388`） | 全仓 21 个模块导入（见 §3.1） |
| `system/startup_log.py` | 117 | 当前会话 JSONL 文件所有权：文件名（`:22-24`）、重置前 `park`（`:29`）、开库后 `move_to`（`:33`，含跨卷复制回退 `:44-58`）、下载快照 `snapshot`（`:67`）、串行追加 `append_event`（`:76`）、首行写入探测（`:98`） | `host/extension.py:62`；`host/bootstrap.py:74-85`；`system/routes.py:30`；`system/runlog.py:181` |
| `system/diagnostics.py` | 97 | 浏览器上报入口：4 类前端错误 → (stage, reason, code, kind) 映射（`:17`）、进程级限流窗口（`:32-33`）、`report`（`:36`）、`report_notification`（`:58`）、令牌桶 `_check_rate`（`:77`）、writer 取用（`:92`） | `system/routes.py:39`、`:57` |
| `system/routes.py` | 82 | 6 条路由：`GET /status`（`:69`）、`GET /diagnostics/session-log`（`:71`）、`POST /diagnostics/{frontend-errors,frontend-started,sidebar-refresh,notifications}`（`:73-77`，统一由私有 `_diagnostic`（`:60`）构造） | `api/routes.py:12`、`:51` |
| `system/schemas.py` | 94 | 状态与上报契约：`FrontendArea`/`FrontendKind` 枚举（`:11`、`:14`）、`FrontendErrorReport`（`:44`，`operation` 为 11 条路由的硬编码 Literal `:57-60`）、`NotificationReport`（`:62`）、`SystemStatus`（`:81`） | `api/contract.py` 校验；`docs/api/inventory.json` 生成 |
| `system/status.py` | 82 | 能力与状态组装：静态能力表（`:11`，含 7 个恒 `not_implemented` 的占位能力 `:18-19`）、`storage_capabilities`（`:23`，就地探测 `storage.db.health()` `:30`）、诊断能力取自 writer（`:52`）、`status_payload`（`:59`） | `system/routes.py:20`；`mcp/api/library/client.py:93` 读同一路由 |
| `system/operations.py` | 37 | `OperationScheduler`：线程池提交 + `copy_context` 传递 correlation（`:17-30`）、完成回调与重试（`:32-37`）。**与日志/诊断无关** | `storage/operations.py:17` |

### 1.2 事实性观察

- **`system/operations.py` 归属错位。** 它只服务 `storage/operations.py:17` 的导入，概念上属于“执行调度”，与 `system/__init__.py:1` 声明的三件事中的 “scheduling” 对得上，但与诊断包混放使 `system/` 无法被理解为“诊断层”。**【事实】**
- **`system/log_events.py` 承担了业务字段知识。** 设备类型字段白名单（`:215-227`）、业务字段白名单（`:246-253`）属于 equipment/assets 领域词汇，却由诊断登记表持有，并被 `equipment/change_log.py:6`、`assets/change_log.py:4` 反向 import。**【事实】**
- **死声明**：`system/runlog.py:62` `operation_context` 在全仓（含 tests）无调用方；`system/routes.py:14` 的 `logger` 声明后从未使用；`system/routes.py:25` 在函数体内 `from aiohttp import web`（违反模块级 import 的项目规则）。**【事实】**
- **模块级可变状态**：`system/diagnostics.py:32-33` 的两个限流窗口以 `f"{runtime_instance_id}|{peer}"` 为键（`:39`、`:60`），随 runtime/peer 组合增长且无淘汰逻辑。**【事实】**；与项目“避免跨执行持久缓存”的取向相悖。**【推断】**

---

## 2. 日志链路

### 2.1 六条写入链（全部汇入同一个 JSONL）

| 链 | 起点 | 经过 | 落盘 |
| --- | --- | --- | --- |
| A 浏览器上报 | `src/frontend/src/api/failureReporting.ts:37`、`notificationReporting.ts:43` | `POST /astrophoto/v1/diagnostics/*`（`system/routes.py:60-77`，`auth="diagnostics_write"`、`instance_scope="runtime"`）→ `diagnostics.report`（`system/diagnostics.py:36`）/ `report_notification`（`:58`） | `RunLog.record`（`system/runlog.py:186`） |
| B 业务 HTTP | `api/routes.py:90` 注册 → `api/dispatch.py:127` `observe` 包装 | 建 correlation（`api/dispatch.py:146-156`）→ `context(log, correlation)`（`system/runlog.py:47`）→ 终态记录 `http.request`（`api/dispatch.py:181`/`:187`/`:193`）；静默轮询用 `record_background`（`:161`、`:312`）；私有路由拒绝单独记一条（`api/routes.py:146-149`） | 同上 |
| C 业务层自记 | `assets/publish` / `equipment` 变更、storage 生命周期、任务 | `change_log.stage` 写 `session.info`（`assets/change_log.py:28-30`、`equipment/change_log.py:37`）→ 提交后 `publish`（`assets/change_log.py:33-36`、`equipment/change_log.py:40-44`），由 `database/manager.py:214-215` 在提交后双调用；`storage.ready`/`storage.failed`/`storage.reset` 在 `storage/lifecycle.py:644`/`:620`/`:349`·`:384`·`:595`；任务事件在 `storage/operations.py:97`、`:237`、`:258`、`:271`、`:374` | 同上 |
| D ComfyUI 节点 | `workflow/node_definition.py:215` `execute` | 读宿主执行身份 `host/node_diagnostics.py:19-41` → 组装 `Correlation`（`:224-231`）→ `runlog.context`（`:234`）→ `node.execute` started（`:235`）/ finished（`:341`）/ 回执缺失（`:326-330`） | 同上 |
| E 内置 MCP | `mcp/server.py:48` `RunLog(event_sink)`、`:57` `ToolRunLog` 中间件 | 事件由 `mcp/runtime/runlog.py:47` 构造（`:64` `event()`、`:80` `record`）→ sink `host/mcp_runtime.py:25-43` `make_event_sink` 转调宿主 writer（`initiator="agent"`、`user_visible=True`）→ `RunLog.record`；MCP 监听器自身事件走 `host/mcp_runtime.py:129-141`，应用事件走 `:147-151` | 同上（同一文件） |
| F 启动 | `host/extension.py:62-66` | `StartupLog(…/logs/pending)`（`:62`）→ `runlog.start(startup_log)`（`:66`，内部 `bind`，`system/runlog.py:181-184`）→ 开库成功 `move_to(data_root/runtime/logs)`（`host/bootstrap.py:74-80`）；重置时 `park`（`host/bootstrap.py:83-85`）→ 迁入失败只写宿主 logger（`host/bootstrap.py:77-82`） | `StartupLog.append_event`（`system/startup_log.py:76`） |

写盘细节：`RunLog._append`（`system/runlog.py:213`）用 `RLock` 串行化 → `StartupLog.append_event`（`system/startup_log.py:76`）用文件锁 + `open("ab")` 追加 → 失败时 `_note_lost`（`system/runlog.py:209`），下一次成功写入补一条 `logging.records_lost`（`:227-238`）。

### 2.2 下载与 ZIP 导出

- **【事实】** 现行下载：`GET /diagnostics/session-log`（`src/astrophoto/system/routes.py:71`）→ `runtime.startup_log.snapshot()`（`src/astrophoto/system/startup_log.py:67`）→ `web.Response` 带 `application/x-ndjson` 与 `Content-Disposition: attachment`（`src/astrophoto/system/routes.py:30-36`）。前端只有一处调用（`src/frontend/src/api/diagnostics.ts:13`）。
- **【事实】** 全仓 `src/` 无任何 zip 归档代码（`rg -i "zip"` 仅命中 Python `zip()` 迭代）。文档明确写“诊断搜索、详情查询和 ZIP 导出接口已移除”（`docs/modules/diagnostics.md:120`）。
- **【事实】** 文档漂移：`docs/architecture.md:81` 仍称“统一诊断由宿主 `src/astrophoto/system/` 持有诊断 SQLite 和独立的诊断线程，事件登记、存储、查询投影与 ZIP 导出分层实现”，与现行 JSONL 实现（`system/startup_log.py`）、已移除的 ZIP 和已不存在的诊断 SQLite/线程矛盾。**【建议】** 由文档 Owner 按现行实现改写该段，避免下一轮探查重复踩坑。
- **【事实】** 导出遗留物未清理：`core/error_catalog.py:56` 仍有 `DIAGNOSTICS_EXPORT_FAILED`（全仓仅此一处引用）、`:44` `TOO_LARGE = frozenset()` 空类别、`:18` `DIAGNOSTICS_NOT_FOUND`（仅声明）、`log_events.py:161-162` 保留 `request_queue_full`、`request_deadline_exceeded`、`checkpoint_blocked`、`report_queue_full`、`store_changed`、`legacy_diagnostics_root` 等无生产者原因码。

### 2.3 `system/runlog.py` 与 `mcp/runtime/runlog.py` 逐函数对比

两者同名 `RunLog`，同为“事件入口 + 丢失计数 + 生命周期”，但职责边界不同：系统侧**校验并落盘**，MCP 侧**构造并交给宿主 sink**。**【事实】**

| system/runlog.py | mcp/runtime/runlog.py | 判定 |
| --- | --- | --- |
| `new_trace_id`（`:38`，解析 traceparent） | `trace_headers`（`:106`，生成 traceparent） | 同概念、反向操作，两处各自维护 32/16 位十六进制格式 |
| `context`（`:47`）/ `current_correlation`（`:57`） | `_active_call` ContextVar + `_call_ids`（`:31`、`:111`） | 同职责（把 correlation 挂在 ContextVar），实现两份 |
| `operation_context`（`:62`） | `record_operation`（`:145`） | 目的相同（把 operation_id 关联到当前上下文），`operation_context` 无调用方 |
| `origin_context`（`:76`）/ `origin_fields`（`:95`） | — | 系统侧独有（持久任务回放） |
| `bind` / `_writer_for`（`:108`、`:113`） | `RunLog.__init__(sink)`（`:50`） | 绑定方式不同：进程级全局 vs 构造注入 |
| 模块级 `record`（`:117`） | `RunLog.record`（`:80`） | 同签名族；系统侧 `**ids`，MCP 侧 `ids=dict` |
| `store_attachment`（`:133`） | — | 系统侧独有 |
| `record_item_failure`（`:138`） | — | 系统侧独有 |
| `RunLog.record`（`:186`，`build_event` 校验） | `RunLog.event` + `emit`（`:64`、`:83`） | **同一职责的两个阶段**：构造 / 校验 |
| `RunLog._note_lost` + `_flush_lost`（`:209`、`:227`，补记 `logging.records_lost`） | `RunLog.losses` + `emit` 内 `logger.warning`（`:83-95`） | 丢失计数两套；MCP 侧丢失不会进 JSONL |
| `RunLog.record_background`（`:240`，连续失败归并） | — | 系统侧独有 |
| `RunLog.capabilities`（`:282`） | — | 系统侧独有 |
| `RunLog.close`（`:289`） | `lifespan`（`:96-104`） | 生命周期各一套 |
| `_entry`（`:297`，事件 → 6 字段行 + body 文案） | — | 系统侧独有 |
| `_level`（在 `log_events.py:428`，按错误码类别 + 慢阈值） | `RunLog.level`（`:55-61`，仅按 outcome） | **同一概念两套规则**；且 MCP 的 `level` 全仓无调用方（死代码） |
| `_default_source`（`:370`） | `record` 的 `source` 必传 | 系统侧有推断逻辑，MCP 侧要求显式 |
| `_correlate`（`:388`） | `valid_id` / `error_code`（`:38`、`:42`） | 字段白名单/码格式校验分散在两侧 |

**【推断】** 重复点集中在四处，而不是整体：①事件字段形状（`event()` 的键集合 ≈ `LogEvent` 子集）；②级别判定；③丢失计数与降级；④上下文绑定。校验、投影、JSONL 文案、连续失败归并都是系统侧独有，MCP 侧不承担。因此“删除其中之一”不成立，可行方向是**收敛共享词汇与级别规则**（见 §6）。

---

## 3. 横切重复清单

### 3.1 日志接入点的分布（`rg` 计数）

**【事实】** 导入 `system.runlog` / `system.log_events` 的模块共 21 处（`rg "from .*system"`，不含 `system/` 内部）：`api/dispatch.py:20-21`、`api/routes.py:12-13`、`assets/change_log.py:3-4`、`equipment/change_log.py:5-6`、`host/canvas_bridge.py:7`、`host/extension.py:14-15`、`host/bootstrap.py:16-17`、`workflow/canvas/routes.py:19`、`workflow/preview/inspection.py:16`、`workflow/node_definition.py:219-220`、`assets/catalog/service.py:9`、`assets/imports/{service.py:23,intake.py:6}`、`assets/direct_imports/service.py:26`、`assets/projects/service.py:9`、`assets/library/managed_delete.py:14`、`storage/{history.py:12,lifecycle.py:20,operations.py:16}`、`astrophoto_software/siril/{_dependencies.py:4,processing.py:32}`。

### 3.2 “五件套”重复骨架

| 集合 | queries | writes | service | routes | schemas | 小计 | 该目录其他文件数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `assets/catalog` | 446 | 191 | 317 | 119 | 426 | 1499 | 5（planning/rules/selections/`__init__`/…） |
| `assets/direct_imports` | 77 | 117 | 659 | 68 | 131 | 1052 | 2 |
| `assets/imports` | 51 | 35 | 705 | 67 | 223 | 1081 | 3（intake/`__init__`/…） |
| `assets/library` | 215 | 139 | 245 | 91 | 179 | 869 | 15 |
| `assets/projects` | 41 | 43 | 275 | 76 | 248 | 683 | 3（tree/`__init__`/…） |
| `equipment/devices` | 60 | 18 | 64 | 43 | 152 | 337 | 2 |
| `equipment/trains` | 72 | 32 | 55 | 43 | 99 | 301 | 3（selections/`__init__`/…） |
| **合计** | 962 | 575 | 2320 | 507 | 1458 | **5822** | — |

`assets/` + `equipment/` 全部 `.py` 为 8484 行，五件套占 **69%**。**【事实】**（`wc -l` 逐文件实测）

**同构证据（最强的一对）**

- `equipment/devices/service.py:18-64` 与 `equipment/trains/service.py:10-55`：7 个方法一一对应，顺序一致，方法体形状一致（`with self.db.session(transaction=...)` → `queries.*`），差异只有模型名与错误码（`EQUIPMENT_NOT_FOUND` `:58` vs `TRAIN_NOT_FOUND` `:49`）。
- `equipment/devices/routes.py:9-43` 与 `equipment/trains/routes.py:9-43`：把名词归一后 `diff` 只剩 12 处差异，全是模型名、路径字面量与 `service.equipment`/`service.optical_trains` 属性名。
- `equipment/devices/queries.py:48-60` 与 `equipment/trains/queries.py:54-72`：同签名的 `list_*`，都委托 `equipment/queries.py:55` 的通用 `page()`。
- 已有一处成功的共享先例：`equipment/trains/schemas.py:25` `class TrainQuery(ListQuery): pass`，直接复用 `equipment/schemas.py:36` 的列表查询模型。**【事实】**

**纯转发型路由处理器**：13 个 `routes.py` 共 116 个公开处理器，其中 **92 个**（79%）是单条 `return service.X(...)`（AST 统计：`assets/catalog/routes.py` 18/18、`assets/library/routes.py` 13/13、`assets/projects/routes.py` 10/10、`storage/routes.py` 19/23、`equipment/{devices,trains}/routes.py` 各 5/6）。**【事实】**

### 3.3 `pagination.py` 三份：同名不同协议

| 文件 | 行数 | 协议 | 关键实现 |
| --- | ---: | --- | --- |
| `assets/pagination.py` | 39 | 内存列表 + `after` 位置游标，附 `q`/`exact_name` 过滤与 4 种排序（`:22-39`）；`PageLimit`（`:15`）、`SortOrder`（`:16`）在此定义 | `page()` 用 `next(...)` 线性定位，找不到抛 `REVISION_CONFLICT`（`:27-28`） |
| `equipment/pagination.py` | 44 | SQL keyset 游标：`base64` + `sha256` 指纹绑定 `(表名, sort, filters)`（`:19-44`），注册 `ap_name_key` 自定义函数（`:20`） | 游标非法 → `invalid("after", "invalid_cursor", …)`（`:31`） |
| `mcp/protocol/pagination.py` | 86 | 会话句柄：`continue_with` 句柄 10 分钟过期（`:13`、`:35-52`），另有 `cursor_token`/`cursor_position`/`prepare_query`/`page_with_cursor`（`:64-86`）把后端 `next` 包成 MCP 游标 | `load_page`/`save_page`（`:25`、`:35`）校验 `tool`/`target`/`identity` |

**【事实】** 三者代码零重叠（`md5sum` 全部不同，`diff` 无公共函数），仅在“对外暴露 `limit` + `after`”这一语义上重合。**【推断】** 不能简单合并成一个模块；可共享的只有参数校验、默认值、排序枚举与游标编码的**约定**，实现必须按数据位置（内存 / SQL / 会话）分开。**【建议】** 见 §6.1。

### 3.4 `change_log.py` 两份：骨架重复

| 维度 | `assets/change_log.py`（36 行） | `equipment/change_log.py`（44 行） |
| --- | --- | --- |
| 暂存 | `session.info["asset_events"]`（`:30`） | `session.info["equipment_changes"]`（`:37`） |
| 字段白名单 | `BUSINESS_LOG_FIELDS`（`:4`、`:11`） | `EQUIPMENT_LOG_FIELDS[entity_type]`（`:6`、`:13`） |
| 差异计算 | `before/after` 取键差（`:12`） | `before/after` 取值差（`:14-15`） |
| 脱敏 | `safe_equipment_value` + `redacted_fields`（`:13-15`、`:21-22`） | 同函数 + `redacted_fields`（`:28-34`） |
| 空变更降级 | `action="unchanged"`（`:23-24`） | 同（`:35-36`） |
| 提交后写出 | `publish`：`runlog.record(event, "finished", stage=…, source="host.storage")`（`:33-36`） | `publish`：`runlog.record("equipment.change", …)`（`:40-44`） |
| 调用方 | `assets/{catalog,library,projects}/service.py`、`assets/direct_imports/writes.py:7` | `equipment/{devices,trains}/writes.py` |
| 提交点 | `database/manager.py:215` | `database/manager.py:214` |

**【事实】** 两份实现承担完全相同的机制（暂存 → 差集 → 脱敏 → 提交后发事件），差异只在字段白名单来源与 `entity_type` 语义。**【建议】** 可合并为一个 `stage_change(session, key, event, stage_name, before, after, fields)` + 单 `publish(session)`。

### 3.5 `routes.py` 的声明写法（6 种并存）

| # | 写法 | 证据 |
| --- | --- | --- |
| 1 | 逐项 `RouteSpec(...)`，状态码作**位置参数** | `equipment/devices/routes.py:40`（`create, 201`）、`assets/catalog/routes.py:110`（`append_subframes, 202`） |
| 2 | 先建 `policy = {...}` 字典再 `**policy` 展开 | `equipment/devices/routes.py:34`、`equipment/trains/routes.py:34`（还并入 `INPUT_POLICY`）、`workflow/preview/routes.py:154`、`assets/library/routes.py:66` |
| 3 | `partial(RouteSpec, group=…, auth=…)` 造局部构造器 | `assets/catalog/routes.py:94`、`assets/projects/routes.py:50` |
| 4 | 域内自定义 `route()` 闭包，参数顺序固定为 `(method, path, action, response, body)` | `astrophoto_software/siril/routes.py:102-106` |
| 5 | 私有 helper `_diagnostic()` 封装 type/limit/quiet/instance_scope | `system/routes.py:60-64` |
| 6 | 原生 4-tuple `(method, path, handler, status)`，由 `contributed_routes` 适配 | `host/bundles.py:14`、`api/routes.py:30-40`、`astrophoto_software/siril/routes.py:115` |

处理器签名也有 5 种：`(runtime, call)`（`assets/catalog/routes.py:12`）、`(service, call)`（`equipment/devices/routes.py:9`）、`(bundle, service, call)`（`siril/routes.py:96`）、`(runtime, _lifecycle, _call)`（`system/routes.py:19`）、`(_service, call)`（`storage/routes.py:14`）。**【事实】**

**【推断】** 前 5 种可以统一为“一次 `RouteSpec` 构造 + 一个 `Routes` 辅助函数”，第 6 种原生 tuple 是为宿主原生 handler（websocket/native dialog）保留的必要例外，不宜消除。

### 3.6 其他横切重复

| 项 | 份数 | 证据 |
| --- | ---: | --- |
| UUID/规范 ID 校验 | 5 | `api/contract.py:33` `CanonicalId`（Pydantic）、`workflow/canvas/schemas.py:10-20`、`mcp/api/errors.py:9` `canonical_id`、`mcp/api/library/errors.py:52` `_valid_id`、`mcp/runtime/runlog.py:38` `valid_id` |
| UUID 正则字面量 | 4 | 同上 4 处 + `storage/node_results.py:30`、`storage/initializer.py:25`（会话日志文件名） |
| 排序枚举 `["name_asc","name_desc","created_desc","updated_desc"]` | 3 | `assets/pagination.py:16`、`equipment/schemas.py:12`、`mcp/tools/schemas/shared.py:7`（`DatedSort`） |
| 分页参数 `limit` 定义 | 6 处 schema + 3 处实现 | `assets/pagination.py:15`、`assets/catalog/schemas.py:50`、`assets/library/schemas.py:86`、`equipment/schemas.py:43`、`mcp/tools/schemas/shared.py:10`、`workflow/canvas/schemas.py:61`；默认值 100 / 50 不一致 |
| `after` 游标类型 | 5 种 | `str \| None`（`equipment/schemas.py:42`）、`CanonicalId \| Literal[""] \| None`（`assets/library/schemas.py:87`）、`CursorFilter`（`assets/catalog/schemas.py:51`）、`CanonicalId \| None`（`assets/library/named.py:22`）、`CanonicalId \| Literal[""]`（`assets/library/fits_routes.py:10`） |
| `q`/`exact_name` 过滤语义 | 3 套 | `assets/pagination.py:32-38`（Python 过滤）、`equipment/queries.py:14-51`（SQL `search_text`）、`assets/catalog/queries.py` |
| 错误码表 | 3 | `core/error_catalog.py`（145 码）、`src/frontend/src/i18n/locales/en/sidebar.json` `errors`（157 键）、`zh/sidebar.json`（157 键，键集合完全相同）；后端与前端的差集见 §4.4 |

---

## 4. 错误类型分层

### 4.1 逐层职责

| 层 | 文件:行 | 负责什么 | 是否纯转发 |
| --- | --- | --- | --- |
| 领域异常 | `core/errors.py:21-29` `StorageError`（`code` + `details` + `diagnostic`）、`:9-18` `FailureEvidence(stage, reason_code, observed)`、`:6` `ConfigurationError` | 唯一业务异常类型；证据随异常传播 | 否 |
| 错误码目录 | `core/error_catalog.py:11-96`（145 码 → `ErrorSpec(http_status, category, level, public)`，`:104-109`；`ERRORS` `:117-130`）、`:133` `spec_for`（未知码回落 422/input/非 public） | 码 → HTTP 状态、类别、日志级别 | 否（唯一真相源） |
| HTTP 信封 | `api/errors.py:8-18` `storage_error_response` | `{"error": {code, message, details?, stage?, reason_code?}, "request_id"}` + `X-Request-ID`/`Cache-Control` | 否（唯一信封生成器） |
| 分发层错误策略 | `api/dispatch.py:80-96` `_evidence_for`（按 category **反推** stage/reason）、`:118-126` `_outcome_for`（category → outcome）、`:203-284` 原生失败头（`X-AstroPhoto-Failure-Stage/Reason`）、`:307-340` `respond` | 把缺少证据的异常补成可记录证据 | 否（但 `_evidence_for` 与 `backend/*` 提供的 `diagnostic` 语义重复，见 4.2） |
| 域校验映射 | `equipment/http_errors.py:6-16` `validation_error`（Pydantic → `EQUIPMENT_VALIDATION_FAILED` + `fields`）、`:19-23` `INPUT_POLICY`（`single_query_values`、`invalid_request_status=400`） | 只覆盖 equipment 的输入校验；以 `**policy` 注入 `devices/routes.py:34`、`trains/routes.py:34` | 否（是真映射），但只服务 1 个域 |
| MCP 出站错误 | `mcp/api/errors.py:31-58` `HostResponseError`/`HostTransportError`/`ImportTaskError`/`ImportOutcomeUnknown`；`:66-129` `write_result_unconfirmed`/`error_details`(`:73`)/`error_evidence`(`:90`)/`error_request_id`(`:104`)/`http_error`(`:117`) | 反向解析宿主信封，重建 `CODE: … request_id=…` 消息 | 否（解析 + 组装） |
| MCP library 错误 | `mcp/api/library/errors.py:6-48` `catalog_error` | 在 `http_error` 之上再投影 library 专有字段（`catalog_state`、`remaining_asset_ids`、`task`…）并重拼 message | **近似纯转发**：`:38-44` 又把 `error_evidence`/`error_request_id`/`safe_fields` 调一遍并重拼同一格式字符串 |
| MCP 协议错误 | `mcp/protocol/errors.py:1-19`（4 个函数） | `ToolError('CODE: ' + detail)` | **纯字符串铸造器** |
| MCP 码提取 | `mcp/runtime/runlog.py:28-42` `CODE` 正则 + `error_code()` | 从 `str(error)` 前段提取码，非法回落 `INTERNAL_ERROR` | 否（但为第 6 处码格式校验） |

### 4.2 层数与纯转发判定

**【事实】** 一个业务失败从产生到用户可见，最多穿过 6 层映射：`StorageError` → `spec_for`（状态/级别）→ `_evidence_for`（补证据）→ `storage_error_response`（信封）→ `mcp/api/errors.py`（解析）→ `mcp/api/library/errors.py`（再投影）→ `mcp/runtime/runlog.py`（记录）。

- **纯转发层 1 处**：`mcp/protocol/errors.py` 全部 4 个函数（`:8`、`:11`、`:15`、`:18`），无校验、无状态、无分支。
- **近似纯转发 1 处**：`mcp/api/library/errors.py:6-48`，`:38-44` 与 `mcp/api/errors.py:121-129` 重复做同一件事（拼 `suffix` + `request_id`）。
- **重复的“补证据”两处**：`api/dispatch.py:80-96` 按 category 猜测 stage/reason，而真正的证据来源是 `StorageError.diagnostic`（`core/errors.py:25`、`api/dispatch.py:81-82`）；domain 层已在 `equipment/devices/service.py:34`、`trains/service.py:26`、`storage/lifecycle.py:617` 等处提供精确 `FailureEvidence`。**【推断】** `_evidence_for` 是给“忘记带证据”的异常兜底，属于兜底分支而非主路径。

### 4.3 信封形状不一致（同一概念多种表示）

**【事实】** 至少 4 种错误响应形状并存：

1. 标准信封 `{"error": {"code", "message", …}, "request_id"}`：`api/errors.py:14-17`
2. 自建信封（无 `request_id`）：`workflow/execution/routes.py:34`、`:82`
3. 裸字符串：`host/mcp_runtime.py:268`、`:275`（`{"error": "UNAUTHORIZED"}`）
4. websocket 消息形态：`workflow/canvas/routes.py:151`、`:156`（`{"cache_result": {"error": "CODE"}}`）

MCP 侧解析器只认第 1 种（`mcp/api/errors.py:73-88` 读 `X-AstroPhoto-Error-Code` 或 `error.code`），因此第 2–4 种在 MCP 视角退化为 `HTTP_ERROR`。**【推断】** 这是 MCP 侧错误信息质量的实际上限来源之一。

### 4.4 错误码表的分歧

**【事实】**（脚本比对）

- 后端目录 145 码；前端 `en`/`zh` 各 157 键且键集合完全相同。
- 后端有、前端无：21 个，全部是 Siril 域码（`SIRIL_*`）——由 `docs/modules/diagnostics.md` 声明 Siril 走 `siril.states` 而非 `errors.<CODE>`，属**有意分离**。
- 前端有、后端无：`ASSET_OFFLINE`、`CANVAS_UNAVAILABLE`、`CANVAS_UNSUPPORTED`、`COLLECTION_EMPTY`、`DRAFT_VERSION_CONFLICT`、`EQUIPMENT_VERSION_CONFLICT`、`FITS_SIZE_LIMIT`、`FITS_UNSUPPORTED_PRECISION`、`GRAPH_ADD_FAILED`、`IMPORT_SESSION_ENDED`、`INVALID_DRAG`、`INVALID_POSITION`、`NODE_NOT_REGISTERED`、`NO_MIGRATION_GROUPS`、`OPERATION_UNCONFIRMED`、`PREVIEW_FAILED`、`PREVIEW_SIZE_LIMIT`、`SETTINGS_CHANGED`、`SOURCE_NOT_ALLOWED`，外加 12 个非码键（`bookmark`、`canvas`、`http`、`json`、`network`、`timeout` 等）。
- 其中 `OPERATION_UNCONFIRMED` 已在后端被**当作码使用**（`system/log_events.py` 校验通过、`mcp/runtime/runlog.py:168` 作为 `error_code` 写入、`storage/operations.py:229` 用于判定），但未登记在 `error_catalog.py`，因此 `spec_for` 回落为 `input/422` —— 而前端词条把它标为 `uncertain/409`。**【事实】** 这是一处真实的**语义漂移**，不是单纯文档问题。
- MCP 自有协议码未进任何表：`MCP_TOOL_NOT_REGISTERED`、`MCP_TOOL_EXECUTION_FAILED`、`MCP_HOST_TRANSPORT_FAILED`（`mcp/runtime/runlog.py:203`、`:219`、`:244`）、`CONFIRMATION_REQUIRED`/`USER_CONFIRMATION_REQUIRED`/`CONFIRMATION_EXPIRED`（`mcp/protocol/errors.py`）、`INVALID_CURSOR`/`CONTINUATION_MISMATCH`/`CONTINUATION_EXPIRED`（`mcp/protocol/pagination.py:22`、`:32`、`:70`）。**【事实】** 文档说明这是有意分离（`docs/modules/diagnostics.md` 首版诊断错误码段）。

---

## 5. 同一业务概念 ≥3 处重复定义（清单）

| 概念 | 处数 | 位置 | 一致性 |
| --- | ---: | --- | --- |
| 规范 ID（UUID）校验 | 5 | `api/contract.py:33`、`workflow/canvas/schemas.py:10`/`:17`、`mcp/api/errors.py:9`、`mcp/api/library/errors.py:52`、`mcp/runtime/runlog.py:38` | 语义一致（36 位小写带连字符），实现 5 份；`mcp/api/errors.py:9` 用 `str(UUID(v))==v`，其余用正则 |
| 排序枚举 | 3 | `assets/pagination.py:16`、`equipment/schemas.py:12`、`mcp/tools/schemas/shared.py:7` | 4 值完全相同，`mcp` 侧改名 `DatedSort` |
| 分页 `limit` | 6 处 schema + 3 处实现 | 见 §3.6 | 上限一致 1–100；**默认值 100 vs 50 不一致**，且 `equipment/schemas.py:45-50`、`assets/pagination.py:11-12` 各自实现“字符串转整数”前处理 |
| 分页 `after` 游标 | 5 种类型 + 3 套实现 | 见 §3.6 与 §3.3 | 三种游标语义（位置 / keyset / 会话句柄）对外都叫 `after` |
| 素材引用（`asset_id`） | ≥20 文件 | `assets/library/queries.py`（25 次）、`assets/library/writes.py`（15）、`assets/library/service.py`（13）、`assets/library/managed_queries.py`（12）、`assets/catalog/writes.py`（12）、`assets/catalog/queries.py`、`storage/locations.py`、`workflow/execution/inputs.py`、`mcp/api/library/views.py`、`mcp/operations/projects/references.py:26` | 字段名一致，但“素材引用”的合法性校验分散（`core/error_catalog.py` 的 `INVALID_LIBRARY_REFERENCE`、`assets/catalog/schemas.py`、MCP `views.py`） |
| 设备引用（`camera_id`/`equipment_id`/`*_ids`） | ≥15 文件 | `equipment/devices/service.py`（10）、`equipment/trains/writes.py`(4)、`equipment/{snapshots.py,impact.py}`、`assets/library/writes.py`（5）、`assets/catalog/writes.py`（4）、`assets/library/schemas.py`（3）、`system/log_events.py:215-227`、`mcp/api/library/views.py`（3）、`database/catalog_models.py` | 同一组字段在“数据库模型 / Pydantic 契约 / 日志白名单 / MCP 视图”四处各写一遍 |
| 错误码 | 3 张表 + 4 处散落 | `core/error_catalog.py`、`en/sidebar.json`、`zh/sidebar.json`；散落：`mcp/runtime/runlog.py:168`、`:203`、`:244`，`mcp/protocol/{errors,pagination}.py`，`workflow/execution/routes.py:82` | 见 §4.4：`OPERATION_UNCONFIRMED` 未登记但被当码使用；19 个前端码后端无 |
| HTTP 错误信封 | 4 种形状 | 见 §4.3 | 不一致，MCP 只解析标准信封 |
| 变更事件字段白名单 | 2 + 1 | `system/log_events.py:215`（设备）、`:246`（业务）、两处 `change_log.py` 使用 | 同一批字段在登记表与业务侧各维护 |

---

## 6. 可收敛清单

原则：合并后**不改变分层方向**——`core/` 只放与传输无关的值类型与码表，`api/` 只放 HTTP 边界，`mcp/` 只放协议侧，业务域保留各自语义。判定依据是“合并后依赖方向是否反向或跨层”。

### 6.1 建议收敛（低风险、无分层争议）

| # | 收敛项 | 现状 | 目标位置与形态 | 为什么不破坏分层 |
| --- | --- | --- | --- | --- |
| C1 | **ID 与枚举值类型单点化** | 5 处 UUID 校验、3 处排序枚举 | 以 `api/contract.py:33` 的 `CanonicalId` 为唯一来源；`SortOrder` 移入 `core/`（无 pydantic 依赖也可用 `Literal`），`assets/pagination.py:16`、`equipment/schemas.py:12`、`mcp/tools/schemas/shared.py:7` 改为 import | `core/` 目前已有 `errors.py`/`clock.py` 这类零依赖值类型；MCP 侧 import `core` 已是既成事实（`mcp/runtime/runlog.py:24` import `core.error_catalog`） |
| C2 | **分页约定单点化（只收敛约定，不收敛实现）** | 3 套实现、6 处 `limit`、5 种 `after` 类型 | 在 `core/`（或 `api/contract.py`）定义 `PageLimit`/`Cursor`/`SortOrder` 与默认值；`assets/pagination.py`、`equipment/pagination.py`、`mcp/protocol/pagination.py` 只保留各自游标协议 | 三种游标协议分别属于“内存集合 / SQL 行集 / MCP 会话”，物理上不能合并；收敛参数与默认值不动任何实现 |
| C3 | **变更日志机制合并** | `assets/change_log.py` + `equipment/change_log.py` | 合并为一个 `_change_log`（可放 `storage/` 或 `assets/` 之上的公共位置）：`stage(session, key, event, stage_name, before, after, fields)` + 单次 `publish(session)` | 两者当前都依赖 `system.runlog` 与 `database.manager` 的提交时序（`database/manager.py:214-215` 双调用），合并后依赖方向不变、调用点少一处 |
| C4 | **MCP 错误构造器合并** | `mcp/protocol/errors.py`（19 行）+ `mcp/api/library/errors.py:38-44` 重复拼装 | 删除 `protocol/errors.py` 的 4 个薄函数，改由一处 `ToolError` 构造（或直接内联）；`library/errors.py` 复用 `mcp/api/errors.py` 的 message 组装函数 | 纯删除/内联，协议码字符串仍是 MCP 自有 |
| C5 | **删除确认死代码** | `system/runlog.py:62` `operation_context`（无调用方）、`mcp/runtime/runlog.py:55-61` `RunLog.level`（无调用方）、`system/routes.py:14` 未使用 `logger` | 直接删除 | 删除无引用代码，不影响分层 |
| C6 | **导出遗留物清理** | `core/error_catalog.py:56` `DIAGNOSTICS_EXPORT_FAILED`、`:44` 空 `TOO_LARGE`、`:18` `DIAGNOSTICS_NOT_FOUND`、`log_events.py:161-162` 的 6 个无生产者原因码 | 删除码与原因码，或与 `docs/modules/diagnostics.md` 同步 | 码表只删不增，前端不引用（§4.4 已核对前端无对应键） |
| C7 | **错误信封统一** | 4 种形状（§4.3） | 由 `api/errors.py:8` 作为唯一信封；`workflow/execution/routes.py:34`、`host/mcp_runtime.py:268`、`workflow/canvas/routes.py:151` 改为同一函数/同一结构 | 信封属于 `api/` 边界职责，业务层不感知 |

### 6.2 建议收敛但需用户决策（涉及职责边界取舍）

| # | 收敛项 | 冲突点 | 可选方向 |
| --- | --- | --- | --- |
| D1 | **`equipment/devices` 与 `equipment/trains` 的 `service.py`/`routes.py` 泛型化** | 结构同构（7 方法一一对应），但泛型化会让“设备”“光路”这两个业务名词从代码里消失，路由表也需要按 `entity` 驱动 | A：只合并 `routes.py` 的 6 个转发处理器为一张声明表；B：A + 合并 `service.py` 为 `_NamedEntityService`；C：保持现状 |
| D2 | **92 个纯转发路由处理器（§3.2）** | 删掉后 `routes.py` 变成纯声明表，调试时少一层调用栈；但会改变“每个端点可见一个函数名”的现状 | A：改为 `RouteSpec(..., action=service.method)` 直连；B：保留（作为 `call.body/query/path` 的参数投影点） |
| D3 | **两份 `RunLog` 的共享词汇与级别规则** | 合并窗口很小（§2.3 只有 4 处重复），但字段形状是两边都能改的唯一杠杆 | A：在 `core/` 定义事件字段常量与 `level_for(outcome, error_code, …)`，两侧引用；B：不动，接受两份 |
| D4 | **`system/operations.py` 迁出** | 与诊断无关，但迁移会动 `storage/operations.py:17` 的 import | A：移到 `storage/scheduler.py`；B：保留 |
| D5 | **`system/log_events.py` 中的业务字段白名单迁出** | 设备/业务字段知识在诊断登记表（§1.2） | A：字段白名单移到 `equipment/`、`assets/` 各自 `change_log`，登记表只做“已登记字段名”的弱校验；B：保留集中（好处是脱敏策略单点） |
| D6 | **`system/diagnostics.py` 限流窗口** | 模块级可变状态、键无上限（§1.2） | A：挂到 runtime 对象；B：保留（量级为计数，非大对象） |

### 6.3 不建议合并

- **`assets/pagination.py` 与 `equipment/pagination.py` 的实现**：一个操作内存列表（`assets/pagination.py:22-39`），一个生成 SQL keyset 条件（`equipment/pagination.py:19-44`）。合并会造出一个“既懂 list 又懂 SQLAlchemy”的函数。**【推断】**
- **`core/error_catalog.py` 与前端 `errors.<CODE>` 词条**：前者是 HTTP/日志策略，后者是用户文案，且 Siril 域有意不进前端表（§4.4）。**【事实】**
- **`api/errors.py` 与 `mcp/api/errors.py`**：一个是出站信封，一个是入站解析，方向相反。
- **`mcp/protocol/pagination.py` 的会话句柄层**：它把后端游标藏起来（`:35-52`），是 MCP 协议要求，不属于后端分页能力。

---

## 7. 建议（按优先级）

1. **先删除无争议的死代码与遗留物（C5、C6）。** 收益确定、风险为零：`system/runlog.py:62`、`mcp/runtime/runlog.py:55-61`、`system/routes.py:14` 与 6 个无生产者原因码 + 4 个导出遗留码。
2. **修一处真实语义漂移：`OPERATION_UNCONFIRMED` 入表。** 后端把它当 `error_code` 写入并参与状态判定（`mcp/runtime/runlog.py:168`、`storage/operations.py:229`），但 `spec_for` 回落成 `input/422`，而前端词条是 `uncertain/409`。**【建议】** 在 `core/error_catalog.py` 的 `UNCERTAIN` 集合登记该码。
3. **收敛值类型与分页约定（C1、C2），不动实现。** 这是全仓重复度最高、改动最机械的一块，且能让“默认值 50/100”这类隐性不一致暴露出来。
4. **合并变更日志机制（C3）。** 两份 `change_log.py` 逻辑等价，合并后 `database/manager.py:214-215` 的双 publish 变单次，机制更可验证。
5. **统一错误信封（C7）。** 直接决定 MCP 侧错误质量上限（§4.3 推断）；`workflow/execution/routes.py:34`、`host/mcp_runtime.py:268`、`workflow/canvas/routes.py:151` 三处改为标准结构即可。
6. **把 D1/D2/D5 交用户决策。** 它们都涉及“业务名词是否必须在代码里各占一个函数”，属于 C2/C3 约束（认知成本 vs 业务边界）的取舍，不宜由实现侧单方决定。
7. **顺带修文档漂移（§2.2）。** `docs/architecture.md:81` 与现行实现矛盾，会持续误导后续探查。

---

## 8. 残余风险与未验证项

- **【事实】** 本报告未运行任何测试，未做真实宿主验证；“无调用方”的判断基于全仓（含 `tests/`）文本检索，动态导入（如 `workflow/node_definition.py:219` 的函数内 import）已单独核对，但无法排除运行时拼接的调用。
- **【推断】** `system/log_events.py` 中 130 个原因码里 13 个无外部生产者：`checkpoint_blocked`、`database_open_failed`、`finalize_receipt`、`legacy_diagnostics_root`、`legacy_files_present`、`preset_camera_mismatch`、`reconcile_receipt`、`report_queue_full`、`request_queue_full`、`staged_log_removal_failed`、`store_changed`、`unsupported_filesystem`、`unsupported_sqlite`。其中 `unsupported_*`、`legacy_files_present` 可能由启动路径的字符串拼装产生，删除前应逐个复核（本报告只做到文本级检索）。
- **【事实】** 37 个事件名中 `siril.publish` 在 `src/` 无生产者（`rg` 仅命中登记表 `system/log_events.py:38` 段落）。
- **【推断】** `system/diagnostics.py:32-33` 的模块级窗口在测试与宿主重载场景下可能跨 runtime 复用；本次未构造复现。
- **【事实】** 未覆盖：`mcp/api/*/client.py`、`mcp/api/*/views.py`、`mcp/tools/**` 的重复度只做了入口抽样（`mcp/api/errors.py`、`mcp/api/library/errors.py`、`mcp/protocol/*`），完整 MCP 侧横切盘点应归 report-0x（MCP 专题）。

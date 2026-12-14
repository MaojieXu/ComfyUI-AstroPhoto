# 重构建议报告：目标架构、职责划分与调用链

- 关联需求：R1、R2、C1–C6。本报告给方向与目标形态，不含分步迁移工程计划（用户明确要求下一阶段再编）。
- 详细 `PATH From → To` 见 [proposal-02-file-consolidation.md](proposal-02-file-consolidation.md)；需用户拍板的项见 [decision-list.md](decision-list.md)。
- 标注：【事实】带 `path:line`；【推断】；【建议】。

---

## 1. 判据

设计判据按优先级排列，冲突时上位胜出。

| # | 判据 | 含义 |
| --- | --- | --- |
| P1 | **业务规则只有一个所有者** | 协议层只做投影翻译，不做判定；判定一旦出现两处，就是缺陷而不是分层 |
| P2 | **分层 = 职责边界，文件 = 一项完整业务** | 一个文件可以承载 500 行同一业务；两个文件只应因职责不同而存在 |
| P3 | **每层抽象必须说明移除影响** | 说不出移除后丢失什么，就删掉 |
| P4 | **新增要素需有已确认需求** | 不为未确认的未来需求建抽象、工厂、注册框架、依赖注入 |
| P5 | **契约单一来源** | 同一字段约束只声明一次，其余处 import |
| P6 | **依赖方向可机械检查** | 新增边界必须能写成一条 `rg` 或 pytest 断言，否则只是口号 |

### 不可推翻的上位约束（沿用历史 Feature，`report-10` H1–H10）

- 业务层是唯一边界；HTTP 与 MCP 都是适配器，删掉任一通道业务层不需要改。
- 处理器不触库；业务域不 import `aiohttp`；SQL 变更只在 `*writes.py`；写入用调用方事务。
- MCP 不得直接使用 `sqlite3`/SQLAlchemy（唯一例外见决策 Q6）。
- 唯一组合根 `app.py`；`storage/` 不构造业务服务。
- 唯一数据根；事务由业务用例拥有；冲突显式失败。
- `src/` 单一源码根；跨包绝对导入；单一模块身份。
- 宿主加载链（根 `__init__.py`、`WEB_DIRECTORY`）与发行白名单不可破。
- 节点 ID/端口/参数与既有工作流兼容。

【事实】其中真正有自动门禁的只有 H2（`tests/packaging/test_library_architecture.py:36,60,69,84`）与 H3（`:93`），其余靠评审（`report-10` §2.1）。

---

## 2. 目标分层

```
┌─ 通道层（协议与传输，可替换）
│   browser ── HTTP ──▶ api/            MCP client ── HTTP ──▶ mcp/ 监听器 ──▶ bridge ──┐
│                        │                                                              │
│                        └──────────────────▶ invoke(runtime, spec, payload) ◀───────────┘
├─ 宿主适配层（V3 / ComfyUI / 浏览器桥）
│   host/（装配、事件、画布桥、队列、工作流文件）
├─ 业务能力层（规则、事务、文件、状态）
│   assets/  equipment/  storage/  workflow/  nodes/  diagnostics/
├─ 基础层
│   core/（值类型、错误码、路径、时钟）  database/（Schema、连接、提交边界）
└─ 组合根 app.py
```

【建议】四个变化点：

1. **新增 `api/invoke.py`**：把 `api/dispatch.py` 中与 aiohttp 无关的内核抽出（租约、库就绪、实例绑定、`spec.action`、`spec.serialize`、`OperationalError/OSError/filelock` 归一），成为 HTTP 与 MCP 共用的**唯一业务调用入口**。
2. **MCP 只保留一个出站口** `mcp/bridge.py`，删除 `mcp/api/**`、`mcp/operations/**`。
3. **`assets/library/` 减少协调模块**，两条导入传输共用一份编排；`storage/` 按状态机相位重新划分。
4. **横切能力单点化**：分页参数、枚举、`CanonicalId`、变更日志、错误信封各留一处。

【推断】`invoke` 是本次唯一新增的抽象，它满足 P3：移除它，HTTP 与 MCP 必须各自重写租约、就绪判定、实例校验与错误归一四类逻辑，而 `report-02` §3.1 已证明这四类恰是直连的全部风险点。

---

## 3. MCP 目标形态

### 3.1 目录树（69 → 20 个 `.py`）

```
src/astrophoto/mcp/
├── __init__.py                    版本号（复用 core.config）
├── server.py                      FastMCP 唯一装配点、instructions、skills provider
├── discovery.py                   4 个入口 + CategoryDisclosure（前景：删除 diagnostics 分类）
├── config.py                      宿主地址/端口/前缀校验
├── bridge.py          【新增】   唯一业务出站口：spec key + payload → api.invoke()
├── protocol/
│   ├── __init__.py
│   ├── session.py                 会话状态（ctx.get_state / 短状态字典）
│   ├── confirmations.py           确认句柄（600s、target/identity 比对）
│   ├── pagination.py              续页句柄（删掉二次游标指纹）
│   └── annotations.py             tool annotations 常量
├── tools/
│   ├── __init__.py                显式注册表（5 个 register_*）
│   ├── equipment.py               10 个工具
│   ├── library.py                 16 个工具（合并原 assets/calibration/deletion/imports/subframes 5 文件）
│   ├── projects.py                10 个工具
│   ├── canvas.py                  9 + 2（node_* 并入）工具
│   └── workflow.py                12 个工具
├── runtime/
│   ├── __init__.py
│   ├── connections.py             连接登记、画布变更归属（只读暴露给状态页）
│   ├── events.py                  原 runlog.py：只构造事件、交宿主 sink
│   └── task_origins.py            任务归属索引（见决策 Q6）
└── skills/astrophoto-management/SKILL.md
```

删除：`api/**`（20）、`operations/**`（16）、`tools/schemas/**`（5）、`tools/library/**`（6）、`protocol/{naming,payloads,errors}.py`（3）、12 个一行 `__init__.py` 中的 8 个。

### 3.2 最小必要职责（六项）

| # | 职责 | 为什么只能由 MCP 拥有 | 现状载体 |
| --- | --- | --- | --- |
| R1 | 监听器入口准入（`Host` 固定回环、拒绝浏览器来源头） | 这是 MCP 自己的 socket | `host/mcp_runtime.py:68-90`（代码留在 host，语义归 MCP） |
| R2 | 工具面与渐进发现 | MCP 服务契约，决定 Agent 看到什么 | `discovery.py:67-94`、`server.py:61-62` |
| R3 | 会话级能力句柄（确认、续页、无会话时降级） | 状态必须跟 MCP 会话走，后端没有会话概念 | `protocol/{session,confirmations,pagination}.py` |
| R4 | 目标实例绑定（协议侧记忆） | 绑定由后端校验，记忆是跨调用协议状态 | `protocol` + 一次 `instance_id` 读取 |
| R5 | 回执到工具错误的语义映射（含 `request_id`、先查原任务的指引） | Agent 可执行性只在这一层定义 | `api/errors.py` 收敛为 `bridge.py` 内的一个函数 |
| R6 | 画布变更与连接的只读归属 | "MCP 会话改了哪个页面"是 MCP 侧事实 | `runtime/connections.py:23-87` |

【事实】这六项对应 `report-08` 的判定表结论，且每项都能指出「后端没有等价实现」。

### 3.3 契约来源

| 需要的东西 | 目标来源 | 替代现状 |
| --- | --- | --- |
| 入参字段约束 | `api/contract.py` 的别名（`CanonicalId`、`NonNegative`、`Name` 类）与各域 `schemas.py` 的 `Annotated` 类型，MCP 直接 import | `tools/schemas/**`（86 行）+ `api/*/models.py`（197 行）重复声明 |
| 出参字段 | 后端 `response_model`（`RouteSpec.serialize` 已按 `by_alias/exclude_unset` 投影），MCP 只做 Agent 视角裁剪 | `api/*/views.py`（229 行） |
| 错误码 | 后端 `StorageError.code` 与 `core/error_catalog.py`，MCP 不再二次编码 | `equipment_error_code` 6 种映射、`catalog_error` 白名单 |
| 分页 | 后端游标原样透传 + MCP 会话句柄 | 二次指纹包装（`protocol/pagination.py:58-70`） |

【建议】保留 MCP 独有的 4 个约束别名：`Limit`（1..100 的 Agent 上限）、`LogicalPath`（`^/`）、`Notes` 的 null 语义、`continue_with`。其余全部从后端 import。

### 3.4 唯一出站口

```python
# mcp/bridge.py（约 120 行，示意）
class Bridge:
    """在自己的线程里持租约调用后端能力，只把 ToolError 语义留给调用方。"""

    def __init__(self, runtime_getter, specs):   # specs: {(method, path): RouteSpec}
        ...

    async def call(self, route: tuple[str, str], payload: dict, *, instance: str | None) -> dict:
        """按 RouteSpec 解析并在 worker 线程内调用 api.invoke。"""
```

【建议】三点约束：

- `mcp/bridge.py` 是 `mcp/` 内**唯一**调用后端的模块，工具模块不得直接 `from astrophoto.assets import ...`。
- `Bridge` 不解析业务语义：不做名称归一、不做字段改名、不做部分失败合并。
- 错误只映射一次：`StorageError` → `ToolError(f"{code}: ...")`，并把 `details.stage`/`reason_code`/`request_id` 拼进文本（保持现有 Agent 可读性）。

### 3.5 两个迁移里程碑（目标相同，风险不同）

| 里程碑 | 范围 | 结束状态 |
| --- | --- | --- |
| M-A | 36 个业务工具改 `bridge.call`，删除 `mcp/api/{equipment,library,projects}`、`mcp/operations/{equipment,library,projects}`、`tools/schemas/**` | 业务工具零 HTTP；`api/routes.py` 镜像路由保留给 canvas/workflow |
| M-B | canvas/workflow 的 12+9 个工具改 `bridge.call_native`，删除镜像路由、`route_prefix`、`Instance/Runtime` 头、`mcp/protocol/naming.py` | MCP 零 HTTP 出站；`api/routes.py` 回到单前缀 |

【事实】M-B 需要先做一件事：`canvas/commands` 等原生处理器当前签名是 `(request)`（`workflow/canvas/routes.py:253-268` 用 `partial` 绑 `runtime/broker/tuning`），必须把请求体读取与响应封装从处理器里剥出，才能被进程内调用。这是 M-B 的主要成本，不是「MCP 拿不到浏览器连接」。

---

## 4. 后端目标形态

### 4.1 目录树（252 → 179 个 `.py`，行数约 −600）

```
src/astrophoto/                                    252 → 179 files
├── __init__.py / app.py / change_log.py  ← 合并 assets+equipment 两份变更日志
├── core/                                         6 → 5
│   ├── errors.py / error_catalog.py / paths.py
│   └── config.py                                  （并入 clock.py；拆分见 Q9）
├── database/                                     6 → 6
│   ├── models.py / equipment_models.py / library_models.py / catalog_models.py
│   └── manager.py                                 （不再依赖 assets/equipment）
├── api/                                          6 → 7
│   ├── contract.py / security.py / errors.py / routes.py
│   ├── dispatch.py                                （只剩 aiohttp 边界：解析、限额、头、日志）
│   └── invoke.py                      【新增】   传输无关的业务调用内核
├── host/                                         15 → 13
│   ├── extension.py / bundles.py / bootstrap.py / integration.py
│   ├── canvas_bridge.py / queue.py / workflow_files.py / native_dialog.py / node_diagnostics.py
│   └── mcp_runtime.py
├── storage/                                      24 → 18
│   ├── root.py                                    （data_root + root_rebuild）
│   ├── locks.py                       【新增】    5 处锁文件检查 + 4 类锁命名
│   ├── bootstrap.py                               （layout + initializer）
│   ├── db_bootstrap.py                            （recovery + 建库发布/校验，只留一套）
│   ├── lifecycle.py                               （相位机 + 租约交接 + 重试）
│   ├── reset.py                                   （只留整根改名一套状态机）
│   ├── locations.py                               （+ capacity）
│   ├── cache.py                                   （+ node_results，保留 NodeResultStore 导出名）
│   ├── fs.py                                      （manager + paths，删除 storage/paths 重导出）
│   ├── jobs.py                                    （operations + history；含 system/operations.py）
│   ├── runtime.py / config.py / notices.py / aggregation.py / import_planner.py
│   ├── routes.py / schemas.py / __init__.py
├── assets/                                       56 → 47
│   ├── imports/                                   （宿主导入与直传共用 planning）
│   ├── direct_imports/
│   ├── library/                                   （19 → 15：去 fits_routes/managed_schemas/deletion_impact/named）
│   ├── catalog/                                   （9 → 8：selections 并入 planning）
│   ├── projects/                                  （7）
│   ├── fits.py / library_rules.py / pagination.py
│   └── （groups/ 3 文件并入 imports.intake 与 library.queries）
├── equipment/                                    23 → 21
│   ├── devices/ / trains/                          （保留两个子包边界，参数化共 11 组重复）
│   ├── errors.py                                  （rules + http_errors）
│   ├── queries.py / writes.py / schemas.py / pagination.py / impact.py / snapshots.py
├── workflow/                                     27 → 22
│   ├── canvas/ / execution/                        （保留，去 request 依赖）
│   └── preview/                                   （11 → 8：settings→routes、cache_sync→routes、frames→file_cache）
├── nodes/                                        9 → 9
│   ├── definition.py                              （原 workflow/node_definition.py）
│   ├── results.py                                 （原 workflow/results.py）
│   ├── registry.py                                （+ bundle.py 的基类组合）
│   └── aggregate.py / collect_result.py / extract_files.py / file_source.py / folder_source.py
└── system/                                       9 → 8   （见决策 Q7 是否改名为 diagnostics/）
    ├── log_events.py / runlog.py / startup_log.py
    ├── diagnostics.py / routes.py / schemas.py / status.py
```

### 4.2 逐域要点

| 域 | 主要动作 | 依据 |
| --- | --- | --- |
| `storage/` | 按状态机相位重划为 18 个文件；删旧重置状态机的逐文件搬移实现（约 490 行），旧日志只保留「检测→`RECOVERY_REQUIRED`」的最小拒绝路径 | `report-05` §5.2、§5.3 |
| `storage/` | 26 处 `st_nlink` 校验与 4 类锁命名收敛到 `locks.py` / `fs.py` | `report-05` §4.2 |
| `assets/library/` | 4 个纯拆分文件并入（`fits_routes`/`managed_schemas`/`deletion_impact`/`named`），名称解析统一到 `resolution.py`，保留事务与两阶段协调边界 | `report-03` §6.1 M1–M9 |
| `assets/imports` | 两条传输共用一个 `planning` 级编排函数，各自只保留数据来源 | `report-03` §6.4 第 5 项 |
| `equipment/` | 参数化 11 组同构实现，`list/get/resolve_name/_by_name` 提到 `NamedRecordService`；**不合并** `devices/` 与 `trains/` 两个包 | `report-04` §5.2、§5.3 |
| `api/dispatch.py` | `_configuration_fields`/`_equipment_action`/`dispatch_json` 的域知识改为 `RouteSpec` 上的声明 | `report-06` §3 |
| `system/` | `operations.py` → `storage/jobs.py`；`log_events.py` 的业务字段白名单下沉到各域 `change_log` | `report-07` §6.2 D4/D5 |
| `host/` | `node_import.py` 的业务入库校验移入 `assets/imports`；`compatibility.py` 归属见 Q8 | `report-06` §1.3 |

---

## 5. 依赖规则（可机械检查）

【建议】六条规则，每条都能写成一条 pytest 断言，替换当前「靠评审」的口头边界。

| # | 规则 | 检查方式 | 目的 |
| --- | --- | --- | --- |
| L1 | `mcp/` 只允许一个模块 `bridge.py` 导入 `astrophoto` 的其他包（`core`/`api`/业务域） | AST 扫描 `src/astrophoto/mcp/**` 的 ImportFrom 来源集合 | 保证出站口唯一 |
| L2 | `mcp/` 不得导入 `host/`、`database/`、`sqlalchemy`、`sqlite3`（`runtime/task_origins.py` 按 Q6 结论例外或删除） | 现有 `test_library_architecture.py:93` 扩展 | 保证 MCP 不摸宿主与业务库 |
| L3 | 业务域（`assets`/`equipment`/`storage`/`workflow`/`diagnostics`）不得导入 `host`、`api`、`mcp`、`nodes` | 现有 H2 扩展为四方向 | 消除 `system→host` 等反向边 |
| L4 | `database/` 不得导入业务域；提交后事件由 `changes.py` 自持 | AST 扫描 `src/astrophoto/database/**` | 消除 `database → assets/equipment` |
| L5 | 同一域内 `queries`/`writes`/`service`/`routes` 的既有四门禁保持，判据从「文件名」改为「`RouteSpec.action` 可达模块」 | 改造 `test_library_architecture.py:36,60,69,84` | 允许合并文件而不失去门禁 |
| L6 | `api/` 之外不得出现 HTTP 状态码、aiohttp 类型；`api/invoke.py` 不得导入 `aiohttp` | 现有 `test_business_modules_are_independent_of_aiohttp:60` 扩展到 `invoke.py` | 保证 invoke 可被 MCP 复用 |

【事实】L5 是必须前置的：当前四条门禁的判据是文件名（`*writes.py`、`routes.py`，`report-10` §4），一旦合并 `writes` 进 `service`，门禁会**静默空转**。历史上 `test_error_catalog.py` 已因目录改名空转过一次（`report-10` §4 末行）。

---

## 6. 调用链对比

### 6.1 MCP 设备读取

```
现状（2～3 次 HTTP + 1 条注入回调）
tools.equipment.equipment_get
→ operations.equipment.records.get_equipment
→ api.status.target_binding ─── HTTP GET /status ─┐
→ host.mcp_runtime.equipment_lookup（注入）       │
→ api.equipment.client.resolve ─── HTTP POST ─────┤ 镜像前缀 + Instance/Runtime 头
→ api.dispatch（租约/就绪/实例）                   │
→ devices.service.resolve_name                    ▼
→ api.equipment.views.device_view（第二次投影）

目标（0 次 HTTP）
tools.equipment.equipment_get
→ bridge.call(("POST","/equipment/resolve"), {"name": ...}, instance=…)
   → 读一次 runtime.storage.workspaces.instance_id（无网络）
   → asyncio.to_thread(api.invoke, runtime, spec, payload)
      → storage_request() 租约 → 库就绪 → 实例比对
      → spec.action(service, call) = devices.service.resolve_name
      → spec.serialize(result)（唯一投影）
   → ToolError 映射一次
```

【事实】现状链路里 7 个环节有 4 个只为跨越进程内 HTTP 而存在（`report-02` L2）。

### 6.2 素材删除

```
现状
tools.library.library_remove
→ operations.library.deletion.delete_confirmed
→ protocol.confirmations.confirm（MCP 句柄）
→ api.library.client.named_request ─── HTTP ──→ library.routes → named.delete
→ library.managed_delete.remove_collection（marker → 删文件 → 提交）
→ 失败时 api.errors.write_result_unconfirmed（按 message 前缀判定）

目标
tools.library.library_remove
→ bridge.call(("POST","/library/named/delete"), …)
   → invoke → named.delete → managed_delete（不变）
   → StorageError(code=OPERATION_UNCONFIRMED|MANAGED_FILE_DELETE_FAILED, details={operation_id,…})
→ bridge 把 code + details 转成 ToolError 文本（不再靠字符串前缀）
```

【建议】关键变化不是删层，而是**把「可能已生效」从 HTTP 5xx 表达改为结构化 `StorageError`**。移除后 `report-08` 风险 1/2 由 `details.operation_id` + code 承载。

### 6.3 导入

```
现状
MCP: operations.library.imports.import_asset
  → runtime.task_origins.record（写 tasks.sqlite3，提交前）
  → api.library.client.submit（202 语义 + 回执校验）
  → 后端 imports.service.import_catalog（生成 IMP- 别名）
  → 状态查询：task_origins.resolve（MCP 库）→ 无记录才走后端

目标
MCP: bridge.call(("POST","/library/catalog-import"), …)
  → 后端返回 operation_id（IMP- 别名的唯一所有者）
状态查询：bridge.call(("GET","/library/catalog-import/{id}"), …)
  → 后端 resolve_catalog_task 直接解析 IMP-
（tasks.sqlite3 按 Q6 处置）
```

【事实】后端已拥有 `IMP-` 别名与解析（`storage/operations.py:73-132`、`imports/service.py:95-97`），MCP 的 `tasks.sqlite3` 只增量记录「哪个实例接受了它」（`report-08` §2）。

### 6.4 打开数据根（保持 HTTP，理由明确）

```
browser → POST /astrophoto/v1/storage/open
→ api.dispatch（requires_storage=False，不加租约）
→ storage.routes.open → lifecycle.open（起线程）→ _finish_open
   → root.py 根租约 → bootstrap → db_bootstrap → runtime 装配（app.py）
→ 202 + 后续状态轮询
```

【建议】这条链保持 HTTP，且 MCP 不参与：开库由用户面板触发（`docs/modules/mcp.md:15`），MCP 只读状态。它是「MCP 必须保留 HTTP 消费者身份」的唯一场景，也是 Q4（是否允许 MCP 触发开库）的对象。

---

## 7. 抽象价值审计

对每个候选抽象给出「移除后的影响」，作为保留/删除依据。

| 抽象 | 现状载体 | 移除后的影响 | 结论 |
| --- | --- | --- | --- |
| `RouteSpec` 声明 | `api/contract.py:90-163` | 参数校验、错误转换、出参投影各写一遍；127 条路由失去单一来源 | **保留并扩权**（承担 `invoke` 的入口声明） |
| `invoke`（新） | — | HTTP 与 MCP 各写租约/就绪/实例/错误归一四套 | **新增**（本次唯一新抽象） |
| `mcp/operations/` | 16 文件 999 行 | 56 个纯转发函数消失；确认/分页/回执交叉校验并入 `tools` 与 `bridge` | **删除** |
| `mcp/api/` | 20 文件 1 502 行 | 三套 HTTP 客户端形态、4 份错误拼装、3 种投影统一为 `bridge` + 后端 model | **删除** |
| MCP 镜像路由 + 私有准入 | `api/routes.py:92-131` | 无消费者；删除后 MCP 与浏览器共用单前缀 | **删除**（M-B 后） |
| `protocol/confirmations` | 36 行 | 失去「Agent 必须先给用户看影响再确认」的协议约束，后端没有等价概念 | **保留** |
| `protocol` 二次游标指纹 | `protocol/pagination.py:58-70` | 后端游标已含 `table+sort+filters` 指纹；只是弱化「换实例复用游标」的拦截 | **删除**（记入风险） |
| `protocol/naming` | 7 行 | 与后端两份同构，删后统一从后端取 | **删除** |
| `protocol/payloads` | 19 行 | 字段改名/默认值属接口契约，归后端 | **删除** |
| `assets` 五件套 | `queries/writes/service/routes/schemas` | 事务所有权散落、SQL 门禁失效 | **保留**（改判据而非删层） |
| `storage/paths.py` 重导出 | 54 行 | 同一符号两个导入源，改一处漏一处 | **删除重导出**，统一 `core.paths` |
| `equipment/devices` + `trains` 两个包 | 6 + 7 文件 | 合并会改 HTTP 契约、inventory、文档与前端 | **保留包，参数化内部** |
| `assets/groups/` 包 | 3 文件 52 行 | 无独立路由；并入后组生命周期只服务导入 | **并入** |
| `nodes/_dependencies.py` | 13 行 | 五处节点声明改为直接 import；失去「节点可用符号」的单一清单 | **删除**（清单价值可由 `registry.py` 承担） |
| `system/operations.py` | 37 行 | 只是任务调度器，放诊断包里误导 | **移到 `storage/jobs.py`** |
| `assets/change_log` + `equipment/change_log` | 36 + 44 行 | 合并为一处后 `database` 不再依赖业务域 | **合并为 `astrophoto/change_log.py`** |
| `workflow/results.py` `publications` | `results.py:34,91` | 无读者；删除不改变行为 | **删除该字段** |
| `workflow/execution/artifacts.py` 两个媒体类型分支 | `artifacts.py:24-43` | 无生产者 | **删除分支**（保留 `outputs` 通用路径） |
| `workflow/preview/settings.py` | 17 行 | 并入 `preview/routes.py`，调用点 1 处 | **合并** |
| `workflow/preview/cache_sync.py` | 30 行 | 并入 `preview/routes.py`，调用点 1 处 | **合并** |
| `workflow/preview/frames.py` | 68 行 | 唯一调用方 `file_cache` | **合并** |
| `core/clock.py` | 8 行 | 并入 `core/config.py`；同时消除与 `equipment/writes.py:12` 的格式冲突 | **合并** |
| `api/comfy.py` | 31 行 | 生产 0 入边 | **删除** |
| `mcp/protocol/errors.py` | 19 行 | 4 个 `ToolError('CODE: …')` 铸造器 | **删除** |
| `mcp/tools/schemas/` | 86 行 | 约束从后端 import 后失去独立价值 | **删除** |

---

## 8. 影响面

### 8.1 测试

【事实】`report-10`：`tests/` 中 `astrophoto*` import 712 条、107/113 个测试文件触达；以「模块路径字符串」为 monkeypatch 目标 36 处，其中 `astrophoto.mcp.api.status.target_binding` 20 处、`astrophoto.mcp.api.status.inspect_host` 1 处。

| 动作 | 受影响的测试 | 处置方向 |
| --- | --- | --- |
| 删除 `mcp/api/**` | `tests/mcp/domains/**`（17 文件）、`tests/integration/test_library_mcp.py`、`test_equipment_api.py`、`tests/packaging/test_api_inventory.py` | 20 处 `target_binding` monkeypatch 改为注入 `Bridge` 替身；`test_library_architecture.py:93` 的 SQLite 白名单按 Q6 改 |
| 合并 `storage/` 文件 | `tests/backend/test_storage_init.py` 等 19 个直接 import `storage` 的文件 | 保留 `storage/__init__.py` 的导出面，import 改为包级 |
| 合并 `assets/library/` | `tests/backend/test_library_*.py`（8 文件） | 以包级导出兼容 |
| 合并 `equipment/{rules,http_errors}` | 6 文件 | 同上 |
| 节点基础设施迁移 | `tests/nodes/*`（4 文件）、Siril `_dependencies` | 直接改 import |
| 门禁判据从文件名改为可达性 | `tests/packaging/test_library_architecture.py` 5 条 | 必须先改门禁，否则空转 |
| `docs/api/inventory.json` | 189 个 `source` 字段 | 每次路由文件变动后重跑 `scripts/api_inventory.py` |

【建议】`report-10` §5 的成本排序：A 档（域内同层合并）冲击 ≤1 个测试文件；E 档（MCP 重排）一次性 39 个测试文件 + 81 处字符串引用，必须同批完成。

### 8.2 文档

【事实】`docs/**` 对 `src/astrophoto*` 引用 215 处 / 17 文件；`docs/modules/nodes.md` 占 78 处（几乎全是 Siril 逐节点路径，本次不动）；`docs/architecture.md` 27 处、`docs/development.md` 26 处、`docs/modules/mcp.md` 7 处。

| 文档 | 需要的改动 |
| --- | --- |
| `docs/architecture.md` | 组成表、模块职责表、数据流第 5 条（MCP 绑定方式）、架构图；同时修掉 `:81` 的诊断 SQLite/ZIP 漂移 |
| `docs/modules/mcp.md` | 四层描述（`:25`）改为「协议层 + 一个调用器」；同实例例外一节升级为通用规则；SQLite 门禁描述 |
| `.agents/skills/mcp-develop/SKILL.md` | `:8,21` 的「不导入 astrophoto」与现状相反，需按 Q1 结论重写；并写明「不要在 MCP 复制后端模型」 |
| `docs/api/mcp/contracts.md` + `test_api_inventory.py:84,163` | 工具名不变则无改；若合并 `tools/library/*` 而工具名不变，则契约不变 |
| `docs/modules/assets.md`、`storage.md`、`equipment.md`、`diagnostics.md` | 文件落点与职责变化 |

【建议】文档改动集中在 MCP 与 arch 两处即可，其余是路径替换；`docs/modules/nodes.md` 不受影响（不碰 Siril 节点）。

### 8.3 前端

【事实】前端对后端 Python 零引用（`report-10` §3.4）；唯一跨目录源码引用是 `../astrophoto_software/siril/frontend`（14 个文件）。

| 变化 | 前端影响 |
| --- | --- |
| MCP 内部重构 | 无（前端只读 `/astrophoto/v1/mcp` 的 `connections`/`canvas_changes` 快照，`src/frontend/src/api/mcp.ts:4`） |
| 删除镜像路由 | 无（浏览器走无前缀入口） |
| 错误码变化（`OPERATION_UNCONFIRMED` 等结构化） | 需要前端错误码表同步（`report-07` 指出 `OPERATION_UNCONFIRMED` 当前被当码使用但未在后端登记） |
| `open`/`reset` 契约不变 | 无 |

【建议】本次不碰前端；但若采纳 Q5（结构化未确认错误），需要在前端错误词表补键，属单独一步。

### 8.4 宿主

| 变化 | 宿主影响 |
| --- | --- |
| MCP 出站从 HTTP 改为进程内 | 监听器启动方式不变（`host/mcp_runtime.py:180-190`）；仍由 `on_load` 起 uvicorn 子任务 |
| 删除镜像路由 | `api/routes.py` 注册数从 ~90 降到 ~25；宿主侧无感知 |
| `host/node_import.py` 业务下沉 | `host/` 变纯适配；`nodes/collect_result.py` 改调用点 |
| 开库仍由面板触发 | 不变 |

### 8.5 发行

【事实】`pyproject.toml:46-52` 的 `[tool.comfy] includes` 只有 `["js","locales"]`，源码移动不影响包元数据；但 `scripts/release.py:82-111` 是 60+ 条逐文件白名单，`:114-115` 按 `src/astrophoto/{module}/routes.py` 与 `definition.backend.__module__` 推导，`:120-133` 校验 `allowed_roots`/`shipped_sources`。

| 动作 | 发行影响 |
| --- | --- |
| 任何被白名单点名的文件改名/移动 | `release.py check` 立刻 `Missing Registry files` |
| 新增顶层模块 `src/astrophoto/change_log.py` | 需确认 `shipped_sources` 与三段路径校验放行（当前只允许两个包根 + 包内文件） |
| 删除 `mcp/api/**` | 白名单中 `src/astrophoto/mcp/server.py` 保留即可；`tests/packaging/test_contents.py:113-153` 的必含清单需同步 |
| 合并 `storage`/`assets` 文件 | 白名单逐条更新 |

【建议】发行链的「点名文件」方式本身不必改（它提供过度收录保护），但迁移必须与白名单同批修改，且 `release.py check` 作为每批的结束条件。

---

## 9. 建议的分批（不是工程计划）

| 批次 | 内容 | 结束判据 | 档位 |
| --- | --- | --- | --- |
| B0 | 门禁改造：L1–L6 六条断言 + `inventory.json` 基线，确认「重生成即无差异」 | 新门禁在**未改动代码**的基线上全绿 | 前置 |
| B1 | 死代码与漂移清理：A9/A10 清单 + 文档三处漂移 | `rg` 复核为空；`pytest tests/packaging` 通过 | A |
| B2 | 后端域内合并：`assets/library`、`equipment`、`storage`、`system`、`workflow/preview`、`nodes` | 每个域合并后跑该域测试与 `release.py check` | A/B |
| B3 | 横切单点化：分页参数/枚举/`CanonicalId`/`change_log`/错误信封 | 只剩一处定义；门禁 L4 生效 | B |
| B4 | MCP M-A：业务工具走 `bridge`，删除 `mcp/api/{equipment,library,projects}` 与 `operations/**` | 36 个工具零 HTTP；`tests/mcp` 全绿 | E |
| B5 | MCP M-B：canvas/workflow 走 `bridge.call_native`，删除镜像路由与身份头 | `rg 'astrophoto-instance'` 为空；真实宿主握手通过 | E |
| B6 | 文档与 Skill 收口 | `test_document_navigation.py` 通过 | C |

【推断】B4 与 B5 必须各在自己的批次内完成「源码 + `tests/mcp` + `inventory.json` + `docs/modules/mcp.md`」四处同步，否则中间态会同时触发 H1（分层口径）与 H9（文档落点）。

---

## 10. 风险

| # | 风险 | 触发条件 | 缓解 |
| --- | --- | --- | --- |
| R1 | 门禁空转 | 合并 `writes`/`routes` 后判据仍按文件名 | B0 先改判据；以「注入一条违规代码应红」验证 |
| R2 | 未确认写语义丢失 | 删除 HTTP 5xx 表达 | 用 `StorageError.code + details.operation_id` 承载；MCP 文本保留「先查原任务」 |
| R3 | 实例隔离弱化 | 删除镜像路由与身份头后，MCP 不再校验「我连的是哪个实例」 | 进程内调用时以 `runtime` 对象身份为准；跨实例本就不支持（`docs/modules/mcp.md:9`） |
| R4 | 续页游标跨筛选复用 | 删除 MCP 二次指纹 | 后端游标已含 `table+sort+filters` 指纹（`equipment/pagination.py:22-33`），并在 Q5 中确认 |
| R5 | `request_id` 断裂 | 错误映射下沉但忘了带 `request_id` | `bridge` 单点拼装，加一条断言测试 |
| R6 | `cache`+`node_results` 合并破坏 import 名 | 45 个测试文件导入 `NodeResultStore` | 保留 `NodeResultStore` 导出名 |
| R7 | 旧重置删除后无法恢复旧数据根 | 用户仍持有旧 v2 日志 | 保留「检测旧日志 → `RECOVERY_REQUIRED` + 人工处置」路径（Q10） |
| R8 | 一次改动过大导致无法二分定位 | 跨域同批 | 每域独立提交，批次内不混域 |

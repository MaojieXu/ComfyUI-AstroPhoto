# 文件整合清单：保留 / 合并 / 移动 / 删除

> 首轮估算，不能直接执行。按[当前决策](log.md)复核下表。以 HTTP 路由为键的 bridge/invoke、独立任务库和指定文件数均不作为目标。§5–6 的具体归属交由 Workflow 与 Core 分别复核。

- 口径：`src/astrophoto/` 全部 `.py`；每行一条动作。行数为 `wc -l` 实测。
- 动作取值：**保留**（不动）、**合并**（内容并入目标文件后本文件消失）、**移动**（改路径/改名）、**删除**（无内容迁出）。
- 「档」列沿用 `report-10` §5 的成本档：A 域内同层、B 域内升降层、C 高耦合模块、D 路由文件、E MCP 重排、F 顶层布局。
- 依赖决策的项标 `[Qn]`，见 [decision-list.md](decision-list.md)。
- 结论：**252 → 179 个文件（−73）**，行数约 −600（主要是死代码与旧重置状态机）。

---

## 0. 汇总

| 域 | 现状 | 目标 | 净变化 | 主要动作 |
| --- | ---: | ---: | ---: | --- |
| 根（`__init__`/`app`/`change_log`） | 2 | 3 | +1 | 新增合并后的变更日志 |
| `api/` | 6 | 7 | +1 | 新增 `invoke.py`；`dispatch.py` 瘦身 |
| `core/` | 6 | 5 | −1 | `clock.py` 并入 `config.py` |
| `database/` | 6 | 6 | 0 | 去掉对业务域的依赖 |
| `host/` | 15 | 13 | −2 | `events.py` 并入 bootstrap；`node_import.py` 下沉 assets |
| `storage/` | 24 | 18 | −6 | 按状态机相位重划 + `locks.py` |
| `assets/` | 56 | 47 | −9 | 4 个纯拆分文件合并、`groups/` 解散、`change_log` 上移、接收 `node_import` |
| `equipment/` | 23 | 21 | −2 | `change_log` 上移、`http_errors` 并入 `errors` |
| `workflow/` | 27 | 22 | −5 | 节点基础设施移出、3 个 preview 薄文件合并 |
| `nodes/` | 9 | 9 | 0 | 去重导出桶、接收节点基础设施 |
| `system/` | 9 | 8 | −1 | `operations.py` 移入 storage |
| `mcp/` | 69 | 20 | −49 | 删 `api/`+`operations/`+`tools/schemas/`，新增 `bridge.py` |
| **合计** | **252** | **179** | **−73** | |

---

## 1. `mcp/`（69 → 20，档 E）

### 1.1 保留

| 动作 | 路径 | 行 | 理由 |
| --- | --- | ---: | --- |
| 保留 | `mcp/__init__.py` | 5 | 版本号复用 `core.config` |
| 保留 | `mcp/server.py` | 87 | FastMCP 唯一装配点、instructions、skills provider |
| 保留 | `mcp/discovery.py` | 94 | 渐进发现；删除 `diagnostics` 分类声明（见 1.4） |
| 保留 | `mcp/config.py` | 39 | 宿主地址/端口校验 |
| 保留 | `mcp/protocol/session.py` | 40 | 会话状态是 MCP 独有概念 |
| 保留 | `mcp/protocol/confirmations.py` | 36 | 「先看影响再确认」的协议约束，后端无等价 |
| 保留 | `mcp/protocol/pagination.py` | 86 | 只保留续页句柄，删二次指纹（66–70） |
| 保留 | `mcp/protocol/annotations.py` | 10 | 纯 MCP 协议字段 |
| 保留 | `mcp/runtime/connections.py` | 141 | 连接与画布变更归属 |
| 保留 | `mcp/runtime/task_origins.py` | 76 | `[Q6]` 若移交后端则删除 |

### 1.2 新增

| 动作 | 路径 | 约计 | 理由 |
| --- | --- | ---: | --- |
| 新增 | `mcp/bridge.py` | ~120 | 唯一业务出站口；承载 `RouteSpec` 查找、`api.invoke` 调用、`StorageError → ToolError` 单次映射、`request_id` 透传 |

### 1.3 合并与移动

| 动作 | From | To | 依据 |
| --- | --- | --- | --- |
| 合并 | `mcp/operations/library/assets.py`（93） | `mcp/tools/library.py` | 函数体为参数整理与投影，无分支（`report-01`） |
| 合并 | `mcp/operations/library/calibration.py`（213） | `mcp/tools/library.py` | 同上；确认状态机留 `protocol/confirmations` |
| 合并 | `mcp/operations/library/deletion.py`（65） | `mcp/tools/library.py` | 同上 |
| 合并 | `mcp/operations/library/imports.py`（77） | `mcp/tools/library.py` | 同上；任务来源改 `bridge` 调用 |
| 合并 | `mcp/operations/library/subframes.py`（56） | `mcp/tools/library.py` | 同上 |
| 合并 | `mcp/operations/library/payloads.py`（11） | `mcp/tools/library.py` | 字段整形属工具入参 |
| 合并 | `mcp/tools/library/assets.py`（81） | `mcp/tools/library.py` | 与上表同域合并 |
| 合并 | `mcp/tools/library/calibration.py`（68） | `mcp/tools/library.py` | 同上 |
| 合并 | `mcp/tools/library/deletion.py`（31） | `mcp/tools/library.py` | 同上 |
| 合并 | `mcp/tools/library/imports.py`（62） | `mcp/tools/library.py` | 同上 |
| 合并 | `mcp/tools/library/subframes.py`（35） | `mcp/tools/library.py` | 同上 |
| 合并 | `mcp/tools/library/__init__.py`（17） | `mcp/tools/__init__.py` | 5 个 `register_*` 扇出并入单一注册表 |
| 合并 | `mcp/operations/equipment/records.py`（53） | `mcp/tools/equipment.py` | 纯委托 |
| 合并 | `mcp/operations/equipment/deletion.py`（49） | `mcp/tools/equipment.py` | 确认链路调用 `protocol.confirmations` |
| 合并 | `mcp/operations/equipment/groups.py`（35） | `mcp/tools/equipment.py` | 纯委托 |
| 合并 | `mcp/operations/projects/tree.py`（228） | `mcp/tools/projects.py` | 有真实分支（路径校验、乐观并发），随工具同文件 |
| 合并 | `mcp/operations/projects/deletion.py`（74） | `mcp/tools/projects.py` | 同上 |
| 合并 | `mcp/operations/projects/references.py`（41） | `mcp/tools/projects.py` | 同上 |
| 合并 | `mcp/tools/node_tuning.py`（29） | `mcp/tools/canvas.py` | 与 canvas 共用 `NodeId` 与画布命令通道 |
| 合并 | `mcp/tools/schemas/shared.py`（11） | `mcp/tools/__init__.py` 或后端 `api/contract.py` | `[Q2]` 约束别名归后端即删除 |
| 合并 | `mcp/tools/schemas/library.py`（45） | 同上 | 同上 |
| 合并 | `mcp/tools/schemas/equipment.py`（18） | 同上 | 同上；`TechnicalFields` 已是重导出 |
| 合并 | `mcp/tools/schemas/projects.py`（11） | 同上 | 同上 |
| 合并 | `mcp/protocol/payloads.py`（19） | 后端 schema | 字段名/默认值属接口契约 |
| 合并 | `mcp/protocol/naming.py`（7） | 后端 `equipment/rules` 或 `catalog/rules` | 三份同构，保留后端一份 |
| 移动 | `mcp/runtime/runlog.py`（308） | `mcp/runtime/events.py` | 改名反映实际职责（只构造事件） |
| 移动 | `mcp/api/errors.py:66-70` 的 `write_result_unconfirmed` | `mcp/bridge.py` | 依赖 message 前缀判定重试安全，必须随错误映射单点化 `[Q5]` |

### 1.4 删除

| 动作 | 路径 | 行 | 理由 |
| --- | --- | ---: | --- |
| 删除 | `mcp/api/http.py` | 203 | MCP 不再发起业务 HTTP；实例绑定改读 `runtime` |
| 删除 | `mcp/api/status.py` | 119 | 目标绑定改读 `runtime.storage.workspaces.instance_id` |
| 删除 | `mcp/api/canvas.py` | 145 | `[Q1]` 若保留 M-B 则此文件改为宿主 HTTP 客户端 |
| 删除 | `mcp/api/workflow.py` | 116 | 同上 |
| 删除 | `mcp/api/comfy.py` | 31 | 生产 0 入边，仅 1 个测试引用 |
| 删除 | `mcp/api/contracts.py` | 25 | 回执校验后移到后端（后端是回执生成者） |
| 删除 | `mcp/api/errors.py` | 129 | 错误解析不再需要（不再有 HTTP 响应）；映射逻辑入 `bridge.py` |
| 删除 | `mcp/api/equipment/client.py` | 98 | 见 1.1 `bridge` |
| 删除 | `mcp/api/equipment/models.py` | 128 | 出参由后端 `response_model` 提供 `[Q2]` |
| 删除 | `mcp/api/equipment/views.py` | 24 | 投影唯一化（后端 `spec.serialize`） |
| 删除 | `mcp/api/library/client.py` | 140 | 见 `bridge` |
| 删除 | `mcp/api/library/errors.py` | 58 | 错误码映射回后端 |
| 删除 | `mcp/api/library/models.py` | 69 | 出参由后端提供 |
| 删除 | `mcp/api/library/views.py` | 151 | 投影唯一化 |
| 删除 | `mcp/api/projects/client.py` | 8 | 8 行纯配置子类 |
| 删除 | `mcp/api/projects/views.py` | 54 | 投影唯一化 |
| 删除 | `mcp/protocol/errors.py` | 19 | 4 个 `ToolError('CODE: …')` 铸造器 |
| 删除 | `mcp/api/{__init__,equipment/__init__,library/__init__,projects/__init__}.py` | 4 | 目录消失 |
| 删除 | `mcp/operations/{__init__,equipment/__init__,library/__init__,projects/__init__}.py` | 4 | 目录消失 |
| 删除 | `mcp/tools/schemas/__init__.py` | 1 | 目录消失 |
| 删除 | `mcp/runtime/__init__.py`、`mcp/protocol/__init__.py`、`mcp/tools/__init__.py` 之外的一行 `__init__` | — | 保留有注册逻辑的那个 |
| 删除 | `mcp/discovery.py:11,19,55-56` 的 `diagnostics` 分类 | — | 无对应工具，历史残留 |
| 删除 | `mcp/protocol/pagination.py:58-70` 二次游标指纹 | — | 后端游标已含指纹 `[Q5]` |
| 删除 | `mcp/protocol/errors.py`、`api/status.py:82` `management_available`、`api/equipment/client.py:73,79-80` `exact_name` 参数 | — | 无调用方 |

> `[Q1]` 若选择只做 M-A（业务工具进程内、canvas/workflow 保留 HTTP），则删除清单中的 `api/canvas.py`、`api/workflow.py`、`api/http.py`、`api/errors.py`、`api/status.py`、`api/contracts.py` 保留，`bridge.py` 只服务 36 个业务工具，目标文件数为 **25**。

---

## 2. `storage/`（24 → 18，档 B/C）

| 动作 | From | To | 行 | 理由 |
| --- | --- | --- | ---: | --- |
| 保留 | `storage/__init__.py` | — | 5 | 导出 `StorageRuntime` |
| 保留 | `storage/lifecycle.py` | — | 670 | 相位机 + 租约交接；错误映射移出（见下） |
| 保留 | `storage/runtime.py` | — | 393 | 运行时组合与关闭；`ensure_layout` 交 bootstrap |
| 保留 | `storage/config.py` | — | 123 | settings 唯一 schema |
| 保留 | `storage/locations.py` | — | 447 | 工作区登记与租约 |
| 保留 | `storage/cache.py` | — | 343 | 缓存身份、预算、租约 |
| 保留 | `storage/reset.py` | — | 778 → ~290 | 只留整根改名一套；删 v1/v2 逐文件搬移实现 `[Q10]` |
| 保留 | `storage/notices.py` | — | 118 | 持久可确认通知 |
| 保留 | `storage/aggregation.py` | — | 82 | 节点输入聚合快照 |
| 保留 | `storage/import_planner.py` | — | 297 | 导入目标选择（7 个 assets 入边） |
| 保留 | `storage/routes.py` | — | 166 | 传输层 |
| 保留 | `storage/schemas.py` | — | 261 | 传输模型 |
| 合并 | `storage/data_root.py`（292） | `storage/root.py` | | 根在哪、被谁锁、能否接管是同一职责 |
| 合并 | `storage/root_rebuild.py`（122） | `storage/root.py` | ~380 | 根租约与根改名同域 |
| 合并 | `storage/layout.py`（141） | `storage/bootstrap.py` | | 固定目录声明 |
| 合并 | `storage/initializer.py`（208） | `storage/bootstrap.py` | ~330 | 目录/清单/marker 是同一「首建身份」 |
| 移动 | `storage/recovery.py`（192） | `storage/db_bootstrap.py` | ~280 | 建库/发布/guard 只留一套 |
| 合并 | `storage/capacity.py`（215） | `storage/locations.py` | ~600 | 位置登记与配额同属「位置」；`_balance` 升为公开接口 |
| 合并 | `storage/node_results.py`（509） | `storage/cache.py` | ~800 | 两者共享 `runtime/cache` 与预算，拆开造成双向依赖；**保留 `NodeResultStore` 导出名**（45 个测试文件依赖） |
| 合并 | `storage/manager.py`（117） | `storage/fs.py` | | 文件原语 |
| 合并 | `storage/paths.py`（151） | `storage/fs.py` | ~300 | 删 3 个 `core.paths` 重导出，同一符号不再有两个导入源 |
| 合并 | `storage/operations.py`（395） | `storage/jobs.py` | | 持久作业 |
| 合并 | `storage/history.py`（144） | `storage/jobs.py` | ~520 | 作业与其保留策略同域 |
| 新增 | — | `storage/locks.py` | ~120 | 26 处 `st_nlink` 校验、5 处锁文件检查、4 类锁命名单点 |
| 移动 | `storage/workspace_state.py`（33） | `core/errors.py` | — | 33 行纯常量 + 单行判定，属值层 |
| 删除 | `storage/lifecycle.py:34-51,89-133` 的 HTTP 错误映射 | `api/errors.py` | ~110 | 传输语义不属相位机 |

> `[Q11]` 若用户认为 storage 仍应按「文件」而不是「相位」组织，可只做其中的 `locks.py` 与 `workspace_state` 两项（24 → 23），其余保留。

---

## 3. `assets/`（56 → 47，档 A/B）

| 动作 | From | To | 行 | 理由 |
| --- | --- | --- | ---: | --- |
| 保留 | `assets/fits.py` | — | 208 | FITS 只读检查与渲染，独立 |
| 保留 | `assets/library_rules.py` | — | 29 | 素材标识规范化，catalog 也依赖 |
| 保留 | `assets/pagination.py` | — | 39 | 内存分页实现（与 equipment 的 SQL 版不可合并） |
| 保留 | `assets/catalog/{queries,writes,rules,schemas,service,routes,planning}.py` | — | — | 事务所有权与 SQL 门禁的要求 |
| 保留 | `assets/library/{service,queries,writes,managed_delete,managed_rename,managed_queries,managed_writes,managed_paths,workspace_delete,result_intake,locations,schemas,routes}.py` | — | — | 两阶段文件协调、租约、审批是正确性边界 |
| 保留 | `assets/imports/{service,schemas,queries,intake,routes}.py` | — | — | 导入主流程 |
| 保留 | `assets/direct_imports/*`（6） | — | — | 直传有独立流式入口与并发闸 |
| 保留 | `assets/projects/*`（7） | — | — | 项目树业务 |
| 移动 | `assets/change_log.py`（36） | `src/astrophoto/change_log.py` | — | 与 equipment 版合并；`database` 不再依赖业务域 |
| 合并 | `assets/catalog/selections.py`（31） | `assets/catalog/planning.py` | ~107 | `resolve` 是 `prepare` 的第一步 |
| 合并 | `assets/library/fits_routes.py`（29） | `assets/library/routes.py` | +30 | 仅 1 条路由 + 3 个模型 |
| 合并 | `assets/library/managed_schemas.py`（83） | `assets/library/schemas.py` | +83 | 删除契约与素材契约同属一个 HTTP 面 |
| 合并 | `assets/library/deletion_impact.py`（43） | `assets/library/managed_delete.py` | ~341 | 单调用方，同属「受管删除」 |
| 合并 | `assets/library/named.py`（100） | `assets/library/schemas.py`（模型）+ `assets/library/resolution.py`（用例） | — | 消除包内两份名称解析 |
| 合并 | `assets/imports/writes.py`（35） | `assets/imports/intake.py` | ~98 | 3 个函数都是注册期簿记 |
| 移动 | `assets/library/locations.py:56-85` 的 `resolve_input/resolve_result/resolve_fits_path` | `assets/library/resolution.py` | — | 名称解析与路径解析同属「输入定位」 |
| 移动 | `assets/imports/__init__.py:3` 的 `MAX_FILES` | `assets/imports/schemas.py` | — | 常量不放 package `__init__` |
| 合并 | `assets/groups/writes.py`（24） | `assets/imports/intake.py` | — | 组生命周期只服务导入 |
| 合并 | `assets/groups/queries.py`（27） | `assets/library/queries.py` | — | 组统计只服务 library 列表 |
| 删除 | `assets/groups/__init__.py` | — | 1 | 包解散 |
| 移动 | `host/node_import.py`（86） | `assets/imports/host_source.py` | — | 含完整入库校验与 4 个业务错误文案，属业务而非宿主适配 |
| 删除 | `assets/catalog/queries.py:43-44` `name_in_use` | — | — | 无调用方 |
| 合并（配套） | `imports/service.py:115-293` 与 `direct_imports/service.py:158-211` 的共用流水线 | 目标待核对 | — | 现有 `assets/catalog/planning.py` 已共享目录预检，另核对两条导入流程可共用的编排 |

---

## 4. `equipment/`（23 → 21，档 B）

| 动作 | From | To | 行 | 理由 |
| --- | --- | --- | ---: | --- |
| 保留 | `equipment/{impact,pagination,queries,writes,schemas,snapshots,change_log→移动}.py` | — | — | 令牌、游标指纹、时间戳、快照是独立契约 |
| 保留 | `equipment/devices/*`（6）、`equipment/trains/*`（7） | — | — | `[Q13]` HTTP 契约与成员语义不同，不合并包 |
| 移动 | `equipment/change_log.py`（44） | `src/astrophoto/change_log.py` | — | 与 assets 版合并为一处 |
| 合并 | `equipment/http_errors.py`（23） | `equipment/errors.py`（原 `rules.py` 改名） | ~42 | 都是「设备/组合的字段级错误」 |
| 删除 | `equipment/devices/schemas.py:43-68,113-152` 的 11 个无调用方类 | — | ≈80 | `report-04` §3 已逐个核对 |
| 删除 | `equipment/rules.py` `update_result` | — | 6 | 无调用方 |
| 参数化（不增删文件） | `devices/{queries,writes}.py` 与 `trains/{queries,writes}.py` 的 11 组同构函数 | 上移到 `equipment/queries.py`、`equipment/writes.py` | −60 | 逐字相同的路由策略与 handler 骨架 |
| 参数化（不增删文件） | `devices/service.py` 与 `trains/service.py` 的 `list/get/resolve_name/_by_name` | `NamedRecordService` 基类 | −60 | 只保留业务差异 |
| 修正 | `equipment/writes.py:11-12` 的 `now()` | 复用 `core/clock` | — | 同一数据库出现两种时间戳格式 |

---

## 5. `workflow/`（27 → 22，档 B）

| 动作 | From | To | 行 | 理由 |
| --- | --- | --- | ---: | --- |
| 保留 | `workflow/canvas/{routes,schemas,service,workflows}.py` | — | — | 画布票据与文件白名单是正确性边界；需去 `request` 依赖（见 §9） |
| 保留 | `workflow/execution/{routes,service,schemas,inputs,extract_failures}.py` | — | — | 宿主队列投影与输入发布 |
| 保留 | `workflow/preview/{definition,display,file_cache,file_chain,inspection,routes,schemas,stretch}.py` | — | — | 有实质逻辑 |
| 移动 | `workflow/node_definition.py`（343） | `nodes/definition.py` | — | 节点基础设施，被 `nodes/` 与 Siril 共用，与 canvas/execution/preview 零导入关系 `[Q14]` |
| 移动 | `workflow/results.py`（96） | `nodes/results.py` | — | 同上；同时删 `publications` 字段与 `_Publication` |
| 合并 | `workflow/preview/settings.py`（17） | `workflow/preview/routes.py` | +17 | 单调用方 |
| 合并 | `workflow/preview/cache_sync.py`（30） | `workflow/preview/routes.py` | +30 | 唯一的入口是 `canvas/routes.py:22` |
| 合并 | `workflow/preview/frames.py`（68） | `workflow/preview/file_cache.py` | ~179 | 唯一调用方是 `file_cache` |
| 删除 | `workflow/execution/artifacts.py:24-43` 的 `astrophoto_output`/`astrophoto_artifacts` 分支 | — | ~20 | `src/` 内无生产者 |

---

## 6. `nodes/`（9 → 9，档 B）

| 动作 | From | To | 行 | 理由 |
| --- | --- | --- | ---: | --- |
| 保留 | `nodes/{aggregate,collect_result,extract_files,file_source,folder_source}.py` | — | — | 五个内置节点 |
| 移动 | `workflow/node_definition.py` | `nodes/definition.py` | 343 | 见 §5 |
| 移动 | `workflow/results.py` | `nodes/results.py` | 96 | 见 §5 |
| 合并 | `nodes/bundle.py`（15） | `nodes/registry.py` | 24 | 唯一实质信息是基类组合 |
| 删除 | `nodes/_dependencies.py`（13） | — | 13 | 15 个名字 0 逻辑的重导出桶；五处节点声明改直接 import |

---

## 7. `host/`（15 → 13，档 B）

| 动作 | From | To | 行 | 理由 |
| --- | --- | --- | ---: | --- |
| 保留 | `host/{extension,bundles,bootstrap,integration,canvas_bridge,queue,workflow_files,native_dialog,node_diagnostics,scientific_node,mcp_runtime}.py` | — | — | 装配与宿主适配 |
| 合并 | `host/events.py`（8） | `host/bootstrap.py` | +8 | 8 行事件名常量 |
| 移动 | `host/node_import.py`（86） | `assets/imports/host_source.py` | — | 业务入库校验 |
| 移动 | `host/compatibility.py`（87） | `[Q8]` `src/astrophoto_software/siril/compatibility.py` 或保留 | — | 内容是 Siril 状态码解释，属处理 Bundle |

---

## 8. `system/`（9 → 8，档 A）

| 动作 | From | To | 行 | 理由 |
| --- | --- | --- | ---: | --- |
| 保留 | `system/{log_events,runlog,startup_log,diagnostics,routes,schemas,status}.py` | — | — | 诊断契约、会话写入、上报、状态 |
| 移动 | `system/operations.py`（37） | `storage/jobs.py` | — | 任务调度器，与诊断无关 |
| 删除 | `system/runlog.py:62` `operation_context` | — | — | 无调用方 |
| 删除 | `system/routes.py:14` 未用 `logger`、`:25` 函数内 `from aiohttp import web` | — | — | 死代码与违反模块级 import |
| 下沉（不增删文件） | `system/log_events.py:215-253` 的设备/业务字段白名单 | `change_log.py` 与各域 | — | 诊断登记表不应持有业务字段知识 `[Q7]` |

---

## 9. `api/`、`core/`、`database/`、根（档 C）

| 动作 | From | To | 行 | 理由 |
| --- | --- | --- | ---: | --- |
| 新增 | — | `api/invoke.py` | ~180 | 传输无关的业务调用内核（租约、就绪、实例、`spec.action`、`spec.serialize`、异常归一） |
| 保留 | `api/{contract,security,errors,routes,dispatch}.py` | — | — | `dispatch.py` 只留 aiohttp 边界（498 → ~300） |
| 移动（不增删文件） | `api/dispatch.py:45-77` `_configuration_fields`、`:391-413` 的 group 分支 | `RouteSpec` 声明（各域 `routes.py`） | — | 消除 dispatch 对域路由语义的硬编码 |
| 新增 | — | `change_log.py`（根） | ~70 | 合并 `assets/change_log.py` + `equipment/change_log.py`；`database/manager.py` 不再依赖业务域 |
| 合并 | `core/clock.py`（8） | `core/config.py` | +8 | 8 行 1 函数；同时统一时间戳格式 |
| 保留 | `core/{errors,error_catalog,paths}.py` | — | — | 值类型、码表、安全路径 |
| 修正 | `core/error_catalog.py:49` 与 `:88` 的 `EQUIPMENT_UNAVAILABLE` 双重登记 | — | — | 实测解析为 503，`INPUT` 那条是无效登记 |
| 删除 | `core/error_catalog.py:44` 空集 `TOO_LARGE`、`:56` `DIAGNOSTICS_EXPORT_FAILED`、`:18` `DIAGNOSTICS_NOT_FOUND` | — | — | 无生产者（导出功能已移除） |
| 保留 | `database/*`（6） | — | — | Schema 与连接；`manager.py:23-24` 改指向根 `change_log.py` |
| 删除 | `database/library_models.py:45-52` `asset_metadata_references` | — | 8 | 0 调用方 |
| 保留 | `app.py`、`__init__.py` | — | — | 组合根与包标记 |

---

## 10. 不进入本次范围

| 范围 | 原因 |
| --- | --- |
| `src/astrophoto_software/siril/` 内部结构 | 旧节点记录（[合并后设计](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md#节点注册与发现)）已恢复，由 Core 声明式节点与 Preview 重构（[合并后设计](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md#节点声明与-scope-接口示例)） 统一承接 |
| `src/frontend/` | 用户本次范围是后端与 MCP；前端对后端 Python 零耦合 |
| `tests/`、`scripts/` 目录结构 | 由并行 Feature tests与scripts目录整理（`../2026-12-12_tests与scripts目录整理/log.md`） 负责，本清单只列波及点 |
| `pyproject.toml [tool.comfy] includes` | 只有 `js`/`locales`，源码移动不影响 |
| `scripts/release.py` 的「点名文件」机制 | 保留（提供过度收录保护）；只同步白名单条目 |

---

## 11. 必须保留的边界（不得为减少文件而合并）

| 边界 | 载体 | 依据 |
| --- | --- | --- |
| 事务所有权 | `runtime.db.session(transaction=…)` 只在 service/协调器内开启 | `test_library_architecture.py:84` |
| SQL 变更收敛 | `*writes.py` | `test_library_architecture.py:69` |
| 文件操作与意图日志两阶段 | `managed_delete.deletion_session`、`managed_rename.catalog_edit`、`result_intake`、`direct_imports` | `report-03` §6.1 |
| 并发与租约 | `storage/locations` 租约、`PhysicalWriters.claim`、`capacity.reserve` | `report-03` §6.1 |
| 锁与失败清理链 | `locks.py`、`_astrophoto_unclosed_runtime` 传递 | `report-05` §5.1 |
| 纯树规则 | `projects/tree.py` | 无 DB 的独立算法 |
| MCP 会话句柄 | `protocol/{session,confirmations,pagination}` | 后端无等价概念 |
| 宿主加载与发行 | 根 `__init__.py`、`WEB_DIRECTORY`、release 白名单 | `report-10` H7/H8 |

# 架构分析报告：当前形态、主要问题与根因

- 关联需求：R1（MCP 与后端整合）、R2（`src/astrophoto/` 结构精简）、R3（重审历史决策）、R4（证据）。
- 证据来源：`evidence/report-01..10`（10 份独立探查报告，共 3 064 行），主 Agent 补充实测见「交叉核验与裁决」。
- 标注：**【事实】**可由 `path:line` 或命令输出复核；**【推断】**由事实推导但未运行验证；**【建议】**方向性意见。
- 统计口径：`find src/astrophoto -name '*.py'` + `wc -l`，统计时点 2026-12-12，工作树 `main` @ `9ec3ec40`。

---

## 1. 规模基线

【事实】当前 `src/astrophoto/` 共 **252 个 `.py`、26 461 行**。

| 域 | 文件 | 行数 | 每文件均行 | 承担的业务概念数（按文档与路由分组） |
| --- | ---: | ---: | ---: | --- |
| `assets/` | 56 | 7 394 | 132 | 5（导入、素材库、目录与校准、项目、导入组） |
| `mcp/` | 69 | 4 276 | 62 | 4（工具、操作、HTTP 适配、协议）+ 运行时 |
| `storage/` | 24 | 6 202 | 258 | 3（开库生命周期、文件与容量、作业） |
| `workflow/` | 27 | 2 640 | 98 | 4（画布、执行、预览、节点基础设施） |
| `system/` | 9 | 1 465 | 163 | 4（日志、诊断上报、状态、调度） |
| `host/` | 15 | 1 147 | 76 | 2（V3 装配、宿主适配） |
| `equipment/` | 23 | 1 090 | 47 | 2（设备、设备组合） |
| `api/` | 6 | 929 | 155 | 1（HTTP 边界） |
| `database/` | 6 | 609 | 102 | 1（Schema 与连接） |
| `core/` | 6 | 333 | 56 | 3（错误码、配置与 IO、路径、时钟） |
| `nodes/` | 9 | 290 | 32 | 1（内置节点） |
| 根（`app.py`、`__init__.py`） | 2 | 86 | 43 | 1（组合根） |

文件粒度分布【事实】：中位 81 行；`<40` 行 49 个（22.7%）；`<30` 行 36 个（其中 40 个 `__init__.py` 有 30 个只含一行 docstring）。

【事实】参考基线（`report-09`）：`comfy-cli` 中位 322 行、`<40` 行占 3.8%；`comfy-mcp` 最小模块 94 行；TS 参考中位 74–87 行但配套「一源文件一测试 + 包边界」。本项目落在 TS 参考的粒度区间，却缺少那两个配套机制。

---

## 2. 当前结构

### 2.1 目录树（含问题标记）

```
src/astrophoto/                                       252 files / 26 461 lines
├── __init__.py                                       1
├── app.py                                           85   唯一组合根（成立）
├── core/                                             6   错误码 / 配置 / 路径 / 时钟
│   ├── clock.py                                      8   ← 与 equipment/writes.py:12 时间戳格式冲突
│   ├── config.py                                   123   ← 混合 4 职责：身份、JSON IO、预览策略、fsync
│   ├── error_catalog.py                            133   ← EQUIPMENT_UNAVAILABLE 双重登记
│   ├── errors.py                                    29
│   └── paths.py                                     38   ← 与 storage/paths.py 双入口
├── database/                                         6   Schema 与连接
│   ├── models.py                                    66   ← 实为 base + 存储表，命名与内容不符
│   ├── manager.py                                  289   ← 反向依赖 assets/equipment 的 change_log
│   ├── equipment_models.py                          69   ← 装了 4 条 catalog 触发器
│   └── library_models.py                            54   ← 混入 0 调用方查询函数
├── api/                                              6   HTTP 边界（基本干净）
│   ├── dispatch.py                                 498   ← 硬编码域路由语义 + 宿主耦合
│   ├── contract.py                                 163   ← 应成为唯一契约来源
│   └── security.py / errors.py / routes.py               ← 镜像路由机制在此
├── host/                                            15   V3 装配与宿主适配
│   ├── node_import.py                               86   ← 含业务入库规则
│   ├── integration.py / compatibility.py                 ← 含业务开关与状态码解释
│   └── mcp_runtime.py                              284   ← MCP 生命周期 + equipment_lookup
├── storage/                                         24   6 202 行，最大域
│   ├── reset.py                                    778   ← 旧重置状态机（仅旧日志续跑可达）
│   ├── root_rebuild.py                             122   ← 现行重置
│   ├── lifecycle.py                                670   ← 相位机 + HTTP 错误映射 + 通知投影
│   ├── runtime.py                                  393   ← 组合根 + 初始化器 + 自检 + 设置 + 快照 + 关闭
│   ├── cache.py / node_results.py             343 / 509   ← 双向依赖（node_budget / node_cache_bytes）
│   └── paths.py                                     54   ← 3 个符号重导出自 core.paths
├── assets/                                          56   7 394 行
│   ├── library/                                     19   ← 12 个业务模块共存，catalog↔library 循环
│   │   ├── managed_delete.py / managed_rename.py          ← 文件+意图两阶段（必须保留）
│   │   ├── managed_schemas.py / fits_routes.py            ← 纯拆分，无独立价值
│   │   └── named.py / resolution.py / locations.py        ← 名称/路径解析三处分散
│   ├── imports/ + direct_imports/           7 + 6  1 147 + 1 053   ← 两条传输各实现一遍导入流水线
│   ├── catalog/                                     9
│   ├── projects/                                    7
│   └── groups/                                      3   52 行，无独立路由
├── equipment/                                       23
│   ├── devices/                                     6   ← 与 trains/ 逐层同构
│   └── trains/                                      7   ← 唯一独有：selections.py、detach_device
├── workflow/                                        27   实为 4 个包共用名字
│   ├── canvas/ + execution/                          画布与执行（互依，服务本扩展 HTTP/WS）
│   ├── preview/                                    11   ← 4 个薄适配文件
│   ├── results.py                                   96   ← 节点基础设施，_Publication 无读者
│   └── node_definition.py                          343   ← 节点基础设施，与 siril 侧同名不同类型
├── nodes/                                            9
│   ├── _dependencies.py                             13   ← 纯重导出桶（15 个名字）
│   └── bundle.py + registry.py                  15 + 9   ← 可合一
├── system/                                           9
│   ├── log_events.py                               552   ← 持有设备/业务字段白名单
│   ├── runlog.py                                   403
│   ├── startup_log.py                              117
│   └── operations.py                                37   ← 任务调度器，与诊断无关
└── mcp/                                             69   4 276 行 / 59 业务工具
    ├── server.py                                    87
    ├── discovery.py                                 94
    ├── config.py                                    39
    ├── tools/                                       17   720 行，56/59 函数为单 return 转发
    ├── operations/                                  16   999 行
    ├── api/                                         20   1 502 行（3 个域三种形态）
    ├── protocol/                                     8   218 行
    └── runtime/                                      4   526 行（task_origins.py 自建 SQLite）
```

### 2.2 依赖关系（实测）

【事实】`mcp/` 对业务域的导入只有 2 处，其余全部经 HTTP：

- `src/astrophoto/mcp/runtime/runlog.py:24-25` → `core.error_catalog`、`core.errors`
- `src/astrophoto/mcp/operations/equipment/records.py:5` → `core.errors`
- `src/astrophoto/mcp/tools/schemas/equipment.py:7` → `api.equipment.models.TechnicalFields`（重导出）

【事实】存在以下双向依赖与包循环：

| 形态 | 证据 |
| --- | --- |
| `nodes ← host` 且 `host ← nodes` | `nodes/_dependencies.py:3` → `host.node_import`；`host/extension.py:13` → `nodes.bundle` |
| `workflow ← host` 且 `host ← workflow` | `workflow/canvas/routes.py:17-18`、`workflow/preview/cache_sync.py:20`；`host/bootstrap.py:22`、`host/node_import.py:7` |
| `system ← host` 且 `system → host` | `host/extension.py:14` → `system.log_events`；`system/status.py:6` → `host.compatibility` |
| `catalog ↔ library` | `catalog/service.py:13` → `library.managed_rename`；`library/managed_delete.py:16-18`、`library/named.py:7-9`、`library/resolution.py:8` → `catalog.*` |
| `cache ↔ node_results` | `cache.py:118` 用 `node_cache_bytes`；`node_results.py:337,376,387` 用 `node_budget` |
| `database → assets/equipment` | `database/manager.py:23-24,214-215` 调两个域的 `change_log.publish` |
| `storage → app` | `storage/lifecycle.py:26,57` 函数内 `from ..app import AstroPhotoRuntime` |

【推断】这些双向边的共同点是「宿主/基础设施被动地知道了业务语义」，而不是业务互相调用。它们是本轮可以收敛的主要目标。

---

## 3. 典型业务调用链（现状）

### 3.1 浏览器直传导入

```
POST /astrophoto/v1/library/direct-import
→ api/routes.py:43 route_specs
→ api/dispatch.py:127 observe → :369 storage_scope（租约）→ :419 spec.action
→ assets/direct_imports/routes.py
→ assets/direct_imports/service.py:158-211
   → planning.preflight → catalog.rules.import_attributes → catalog.planning.require_classified_capture
   → library.validate_import → library.managed_paths → storage.capacity.reserve
   → storage.import_planner 选目标 → storage.manager.stage_copy / publish_object
   → imports/intake.py:register（asset/location/组归属/catalog.publish/属性）
```

【事实】宿主路径导入 `assets/imports/service.py:115-293` 是另一条几乎同构的实现，两条共用 8 个步骤、各自写一遍（`report-03` 列出 15 组重复，其中 3 组有行为漂移风险）。

### 3.2 MCP 设备读取（当前唯一进程内试点 + HTTP 回退）

```
mcp/tools/equipment.py:22 equipment_get
→ mcp/operations/equipment/records.py:29 get_equipment
   → mcp/api/status.py:103 target_binding          一次 HTTP：GET /status 取 storage_instance_id
   → host/mcp_runtime.py:92-108 equipment_lookup   进程内：租约 + 实例比对 + resolve_name
   → 已注入则返回；未注入或实例不符 → mcp/api/equipment/client.py:86 resolve → HTTP
```

【事实】这是当前唯一"两条通路并存"的工具；其存在同时证明了两件事：进程内调用可行（`report-02` L1 链），以及 HTTP 通路为它保留了 3 层额外机制（实例探测、镜像前缀、写前探针）。

### 3.3 画布命令

```
mcp/tools/canvas.py:110 canvas_apply
→ mcp/api/canvas.py:47 dispatch → :85 validate_receipt → api/http.py:120 _response（经镜像前缀）
→ workflow/canvas/routes.py:234 → service.py:30 CanvasBroker.dispatch（等浏览器回执，超时降级）
→ host/canvas_bridge.py:11 页面 WebSocket
```

【事实】同一条链在 MCP 与后端各校验一次回执结构（`mcp/api/canvas.py:85-93` vs `workflow/canvas/routes.py:82-85`）；`report-08` 已指出后端是回执生成者，MCP 侧重复校验不带来新保护。

### 3.4 设备删除确认

```
mcp/tools/equipment.py:43 equipment_delete
→ operations/equipment/deletion.py:27 delete_confirmed
   → protocol/confirmations.py:22 confirm（600s 会话句柄 + target/identity 比对）
   → HTTP DELETE，body 带后端 impact token
   → equipment/impact.py:59-62 重算内容哈希比对
   → 失败时 api/errors.py:66 write_result_unconfirmed（按 message 前缀判定可重试）
```

【事实】"先看影响、再确认"的业务规则实现了两遍：后端令牌（`equipment/impact.py:19-22`、`assets/catalog/service.py:179-212`）与 MCP 句柄（`protocol/confirmations.py:11-36`）。两者职责不同（前者判数据一致性，后者判用户批准），但当前语义边界未在任何文档中写清。

---

## 4. 主要问题

### A1 MCP 内部是四层机械委托，同一契约被抄三遍

- 【事实】59 个业务工具中 56 个函数体只有一条 `return await 下一层(...)`；`tools/` 12 文件 720 行主要提供签名与 docstring（`report-01` AST 统计）。
- 【事实】设备技术字段在仓库内存在 3 份声明：`equipment/devices/schemas.py:25-40`（权威，带 `Positive`/`DeviceText` 约束）→ `mcp/api/equipment/models.py:16-31`（裸 `float/int/str`）→ `mcp/tools/schemas/equipment.py:7`（重导出）。MCP 的 `pixel_size_um=-1` 能通过工具签名，必然在后端 422。
- 【事实】捕获参数 7 字段组全仓 5 处；`ImportReceipt`/`ImportStatus` 与 `assets/imports/schemas.py:182-217` 重复；4 份错误字符串拼装（`api/errors.py:117-129`、`api/library/errors.py:36-49`、`api/equipment/client.py:41-50`、`operations/equipment/records.py:35-41`）。
- 【推断】根因：MCP 把「HTTP 客户端的响应类型」当成了「面向模型的契约」的唯一样板，于是每加一个域就复制一套 model/view/client，而真正的权威在后端 Pydantic。
- 影响：改一个后端字段要同步 3 处；约束更松的一侧会让 Agent 用非法值反复失败。

### A2 36 个业务工具是进程内 HTTP self-call，付出 2 次额外往返

- 【事实】`report-02`：36 个业务工具全部经 loopback httpx 回到同一 aiohttp 应用；每次调用先 `GET /status`（`mcp/api/status.py:103-106`）探实例，写操作前再探一次（`mcp/api/http.py:136-139`）。
- 【事实】镜像路由（`api/routes.py:92-97`）+ 私有准入（`:127-131`）+ 路径脱敏（`mcp/api/http.py:25-33`）整条机制的唯一消费者就是 MCP 自己（`report-08`）。
- 【推断】根因：2026-12-11 放开「MCP 不得导入 astrophoto」后，「放开后用什么机制替代」从未定案（`report-10` D9），试点只做了 `equipment_get` 一处注入，机制停在半途。
- 影响：多一层不可调试的进程内网络、多一套身份协议、少一处能直接断点的调用栈。

### A3 领域校验与错误判定散落在协议层

- 【事实】`mcp/api/equipment/client.py:14-28` 把后端 `EQUIPMENT_VALIDATION_FAILED` 再映射成 6 种 MCP 码；`mcp/api/errors.py:66-70` 用 `str.startswith("NETWORK_ERROR:")` 判定「写操作是否可重试」——错误码不是结构化字段而是 message 前缀。
- 【事实】名称身份归一有 3 份同构实现：`equipment/rules.py:8-9`、`assets/catalog/rules.py:50`、`mcp/protocol/naming.py:6-7`。
- 【推断】根因：错误语义没有「一个所有者」。后端产 code，MCP 再产一次 code，中间靠字符串。
- 影响：任何文案调整都会静默改变删除/导入的幂等判定；这是本 Feature 风险最高的一类问题。

### A4 `assets/library/` 与两条导入实现是真正被切碎的地方

- 【事实】`assets/` 56 文件中 32 个 ≤100 行（57%）；`library/` 一个包内 12 个业务/协调/查询模块（`report-03` §1）。
- 【事实】宿主路径导入与浏览器直传各实现一遍完整流水线（`imports/service.py:115-293` vs `direct_imports/service.py:158-211`），共 15 组重复，其中受管分类字面量 3 处、删除影响 token 3 套 sha256、文件指纹 4 种写法。
- 【事实】`catalog ↔ library` 已成包循环（`report-03` 结论 5）。
- 【推断】五件套（`queries/writes/service/routes/schemas`）本身不是问题——files 的事务所有权由 `service` 持有、`writes` 强制 caller-owned session，这个切分有门禁保护；问题是五件套**之上**又叠了 12 个协调模块，且两条传输各写一遍编排。
- 影响：导入是本项目最常用、最高风险的路径（复制大文件、删失败要补偿），当前要理解它必须同时读 2 个 service 共 1 364 行。

### A5 `storage/` 存在两代重置状态机与混合职责文件

- 【事实】现行 `POST /storage/reset` 走 `lifecycle.py:273-318` → `root_rebuild.py:58-122`（整根改名 + `<root>.reset.json`）；`reset.py` 778 行是逐文件搬移/复制 + `runtime/reset.json`，只在开库时发现旧 v2 日志才续跑（`lifecycle.py:59-64`），另有 `require_idle`/`recovery_hints`/`reset_backup_status` 被现行路径复用。
- 【事实】`runtime.py` 393 行同时是组合根、初始化器、布局自检、设置写入口、快照聚合与关闭器（`report-05` §1）；`lifecycle.py` 除相位机外还持有 HTTP 错误映射（`:34-51`、`89-133`）与通知投影（`:198-225`）。
- 【事实】"单链接普通文件"校验 `st_nlink` 分布在 26 处 / 14 文件；默认 settings 3 份；数据库发布 2 套；空闲空间 3 处口径。
- 【推断】根因：storage 的边界是按「文件」而不是按「状态机相位」划的，于是同一状态机被切成 `lifecycle/runtime/data_root/initializer/recovery/root_rebuild/reset` 七段。
- 影响：改重置或开库必须先确认哪一代代码在跑；这是 `report-10` 判定的「B/C 档成本」。

### A6 `system/` 不是同质层，且日志有两段实现

- 【事实】`system/` 8 个实现文件分属 4 类职责（事件登记 552、会话写入 403+117、浏览器上报 97+82+94、状态组装 82）；`system/operations.py`（37）是任务调度器，只被 `storage/operations.py:17` 使用。
- 【事实】`system/runlog.py`（403）与 `mcp/runtime/runlog.py`（308）是同一职责的两段：共享事件字段词汇与丢失计数语义，字段形状与级别判定各写一遍；`mcp/runtime/runlog.py:55-61` 的 `RunLog.level` 无调用方。
- 【事实】`system/log_events.py:215-253` 持有设备与业务字段白名单，被 `equipment/change_log.py:6`、`assets/change_log.py:4` 反向 import。
- 影响：`system/` 这个包名无法预测内容；诊断契约与业务字段知识耦合在同一个 552 行文件里。

### A7 横切概念多点定义

- 【事实】同名不同实的 `pagination.py` 3 份（内存 offset / SQL keyset / MCP 会话句柄），三者代码零重叠但都对外承担 `limit + after`，默认值 50/100 不一致。
- 【事实】UUID 规范校验 5 处、排序枚举 3 处、HTTP 错误信封 4 种形状、`change_log.py` 2 份（`assets/`、`equipment/`）。
- 【事实】`core/error_catalog.py` 中 `EQUIPMENT_UNAVAILABLE` 同时列入 `INPUT`（`:88`）与 `UNAVAILABLE`（`:49`）。主 Agent 实测 `spec_for('EQUIPMENT_UNAVAILABLE')` → `503/unavailable`，即 `INPUT` 那条是无效登记；`TOO_LARGE` 为空集（`:44`）但 `CATEGORY_STATUS` 仍保留 `413`。
- 影响：新增一个域时必须重新决定「分页怎么写、信封怎么发、变更日志怎么触发」，而不是复用。

### A8 `workflow/` 是 4 个包的容器，`host/`、`api/` 里有业务

- 【事实】`canvas`/`execution`（互依，只服务本扩展）、`preview`（单向依赖 execution.inputs）、`results.py`+`node_definition.py`（节点基础设施，被 `nodes/` 与 Siril 共用，与前三者零导入关系）只是共享了 `workflow` 这个名字（`report-06` 结论 1）。
- 【事实】`host/node_import.py:64-86` 含完整入库校验与 4 个业务错误文案；`host/integration.py:53-77` 读写 storage settings；`host/compatibility.py:57-87` 解释 Siril 状态码。
- 【事实】`api/dispatch.py:45-77` 硬编码 `/storage/*`、`/previews/settings` 等域路由语义，`:391-413` 按 group 硬编码业务动作，`:176,223,379,444` 直接读 `runtime.lifecycle`/`runtime.runtime_instance_id`。
- 【事实】`workflow/execution/artifacts.py:24-43` 处理的 `astrophoto_output`/`astrophoto_artifacts` 媒体类型在 `src/` 内无生产者；`workflow/results.py:34,91` 的 `publications` 无读者。
- 影响：任一新通道（例如未来的 CLI 或批处理）都要绕过 `api/dispatch.py` 的硬编码；`host/` 无法被理解为纯适配层。

### A9 无调用方与死代码未清理

- 【事实】`report-01`/`report-04`/`report-06`/`report-07` 合并确认：`mcp/api/comfy.py` 整文件（31 行，仅 1 个测试引用）、`mcp/protocol/errors.py:6`、`api/status.py:82`、`api/equipment/client.py:73,79-80`、`system/runlog.py:62`、`system/routes.py:14,25`、`equipment` 11 个 schema 类、`rules.update_result`、`database/library_models.py:45-52`、`api/dispatch.py:407-413` 的 `/presets` 分支、`workflow/results.py` 的 `_Publication` 读者、`web/execution/artifacts.py` 两个媒体类型分支。
- 【事实】`mcp/discovery.py:11,19,55-56` 仍声明 `diagnostics` 分类，但工具已移除；`api/security.py:77-79,93` 的 `diagnostics_read` 策略无路由使用。
- 【推断】这些是「功能下线后只删了入口」的残留，与 AGENTS「Delete obsolete code aggressively」直接冲突。

### A10 文档与实现漂移

- 【事实】`docs/architecture.md:81` 仍称「诊断 SQLite + 独立诊断线程 + ZIP 导出」，而现行实现是 `system/startup_log.py` 的 JSONL，`docs/modules/diagnostics.md:120` 已写明 ZIP 导出已移除（主 Agent 已 grep 确认）。
- 【事实】`docs/modules/mcp.md:25` 称「唯一自动门禁是 `test_library_architecture.py` 对 MCP 直接使用 SQLite/SQLAlchemy 的限制」，而 `mcp/runtime/task_origins.py:5,12-13` 自建 SQLite 表，门禁 `:36-57` 只扫 assets/equipment 路由函数。
- 【事实】`.agents/skills/mcp-develop/SKILL.md:8,21` 仍写「MCP 不导入 `astrophoto`」，与 2026-12-11 用户决定及 `equipment_get` 现状相反。
- 影响：每一轮新探查都会重复踩这些坑（本 Feature 的 10 份报告中有 3 份独立记录了同一处漂移）。

### A11 能力无调用方不等于无价值：需要单独甄别

- 【事实】`groups/`（3 文件 52 行）无独立路由，但被导入事务与 library 列表使用；`equipment/selections.py` 只有 1 个消费者但是名称→ID 解析的唯一实现；`nodes/_dependencies.py` 是纯重导出但承担「节点声明可用符号」的约定。
- 【推断】不能按「入边 0/1」机械删除；见 `report-03` §5 与 `report-06` 的 runtime 属性调用统计——`runtime.library/assets/imports` 的属性调用不产生 import 边，共 12 处。

### A12 重构成本结构不对称

- 【事实】`report-10`：测试对 `astrophoto*` 的 import 712 条、107 个测试文件；`docs/` 对 `src/astrophoto*` 引用 215 处 / 17 文件；`docs/api/inventory.json` 189 个 `source` 字段；`scripts/release.py:82-111` 逐文件白名单 60+ 条；前端对后端 Python **零耦合**（唯一跨目录引用是 `siril/frontend` 14 个文件）。
- 【事实】仅有的两个「改了一定红」的自动门禁是 `test_library_architecture.py` 的 H2/H3 五条断言与 `scripts/release.py` 白名单。
- 【推断】所以「同层合并」便宜（外部只 import 域门面），「升降层」与「改路由文件位置」昂贵（要重生成 inventory 并改白名单）。

---

## 5. 根因归纳

| # | 根因 | 支撑问题 | 说明 |
| --- | --- | --- | --- |
| G1 | **MCP 与后端之间的边界从未定案**，只做了单点试点 | A1 A2 A3 A9 | 放开导入禁令后没有替代机制，于是 MCP 用 HTTP 自调用模拟「调用后端」，并为此自建了一套契约副本与身份协议。 |
| G2 | **契约所有权倒置**：后端 Pydantic 是权威，但 MCP 复制出第二份更松的声明 | A1 A7 | 每加一个域就复制 model/view/client/error 四件套。 |
| G3 | **按文件划边界，而不是按状态机/职责划边界** | A4 A5 A6 A8 | `storage` 的重置被切成 7 段、`assets/library` 一个职责分 12 个文件、`system` 把 4 类职责压在一个包名。 |
| G4 | **历史兼容与下线残留没有回收** | A9 A10 | 旧重置日志续跑、固定 `user` 目录、诊断 ZIP、`/presets`、`diagnostics` 分类都留了壳。 |
| G5 | **横切能力没有单点**：分页、枚举、UUID、变更日志、错误信封各写几份 | A7 | 新增域需重新发明约定。 |
| G6 | **宿主/基础设施被动持有业务语义** | A8 A6 | `dispatch.py` 硬编码域路由语义、`log_events.py` 持有设备字段白名单、`database/manager.py` 调业务 change_log。 |

---

## 6. 交叉核验与裁决

10 份报告互相引用后有 6 处需要主 Agent 裁决，逐条给出结论。

| # | 争议或需裁决点 | 各方主张 | 裁决 | 依据 |
| --- | --- | --- | --- | --- |
| X1 | 我给出的文件数与实测不符 | 任务书：mcp 66 / assets ~43 / equipment 19 / storage 22；`report-01/03/04/05`：69 / 56 / 23 / 24 | **以实测为准**，任务书为估算 | 主 Agent `find ... | wc -l` 复算一致：`mcp` 69、`assets` 56、`equipment` 23、`storage` 24（含 `__init__.py`） |
| X2 | `equipment_get` 直连是否要回退 HTTP | `report-08` 建议删回退；`report-02` 保留回退以保语义 | **目标态删回退，过渡态保留**：过渡期实例不符时仍走 HTTP（当前实现），目标态进程内调用不再有「另一个实例」，回退失去意义 | `report-08` 判定表「实例身份头＝拆分」；`report-02` §5.2 认为跨实例只能走 HTTP，但那是过渡态结论 |
| X3 | 23 个 canvas/workflow 工具能否进程内 | `report-02`：不可行（需浏览器回包与宿主队列）；`report-08`：可移交后端，D4 已拥有 | **可进程内**，需 async 通道；「不可行」的准确含义是「不能直连浏览器」，不是「不能直连后端」 | 后端已拥有页面桥与票据（`host/canvas_bridge.py:11-22`、`workflow/canvas/service.py:25-86`）；MCP 与后端同在宿主事件循环内（`host/mcp_runtime.py:180-190` 用 `create_task` 起 uvicorn） |
| X4 | `EQUIPMENT_UNAVAILABLE` 实际被判成什么 | `report-04`：双重登记导致静默改判 503 | **确认**：实际 503/unavailable，`INPUT` 那条为无效登记 | 主 Agent 实测 `spec_for('EQUIPMENT_UNAVAILABLE')` → `ErrorSpec(503, 'unavailable', 'ERROR', True)` |
| X5 | `reset.py` 是否死代码 | `report-05`：330+ 行不在现链路 | **部分可达**：`reset_storage` 仅旧 v2 日志续跑；但 `require_idle`/`recovery_hints`/`reset_backup_status`/`committed_reset`/`complete_pending_reset` 被现行路径复用 | `rg 'from .reset import'`：`lifecycle.py:59,200,275,477,490,508,576` 七处 |
| X6 | `api/comfy.py` 是否为死代码 | `report-01`：生产 0 入边 | **确认** | `rg 'api.comfy'` 仅命中 `tests/mcp/runtime/host_binding/test_client.py:6` |
| X7 | ZIP 导出是否已移除 | `report-07`：已移除，文档漂移 | **确认** | `rg -i zip src/` 只命中 Python `zip()`；`docs/modules/diagnostics.md:120` 已声明移除；`docs/architecture.md:81` 仍称存在 |
| X8 | 路由处理器「92/116 为单返回转发」 | `report-07` | **口径差异，结论方向一致**：`RouteSpec(` 在 `src/` 出现 82 处（含多行构造与循环注册），inventory 记录 127 条 HTTP 路由。转发占比高这一结论不受影响 | 主 Agent `rg -c 'RouteSpec\('` 合计 82；`docs/api/inventory.json` = 127 条 |

【事实】三份报告（`report-01`/`report-07`/`report-10`）独立记录了同一处文档矛盾（`docs/modules/mcp.md:25` 的 SQLite 门禁描述），可确认不是单点误读。

---

## 7. 未覆盖与本次未验证

- 【事实】全部结论来自静态阅读与命令统计，未运行 `pytest`、未启动真实宿主、未做性能测量。`report-10` 统计时点存在并行工作（Siril 测试迁入 `src/astrophoto_software/siril/tests/`），`tests/` 数字可能继续变化。
- 【事实】未评估 `src/astrophoto_software/siril/`（74 文件级规模）内部结构，用户已明确其重设计延后。
- 【事实】未评估 `src/frontend/` 内部结构；仅确认它对后端 Python 零耦合。
- 【推断】`report-02` 对 canvas/workflow 直连的「不可行」判断基于静态读码，未在真实浏览器会话中复现；本报告在 X3 已按后端所有权改判，但真实可行性仍需实施阶段验证。
- 【事实】`report-01` 指出 `tests/mcp/domains/**` 直接 import 内部模块与私有行为（如 `tests/mcp/domains/equipment/test_equipment.py:235,265,295` monkeypatch `astrophoto.mcp.api.status.target_binding` 共 20 处），删除 `mcp/api/` 会连带改测试；具体数量见 `report-10` §5 E 档（39 个测试文件、81 处 `astrophoto.mcp.api` 字符串引用）。

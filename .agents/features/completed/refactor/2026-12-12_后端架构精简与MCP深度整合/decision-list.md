# 决策清单：需要用户确定的方向与取舍

> 首轮候选清单，推荐与阻塞标记保留供追溯。以[当前决策](log.md)为准。D2 采用公开服务直连，D3 采用实例凭据并移除独立任务库，未接受 Q5 的能力降级。
- 「阻塞」= 不决定就无法编排第一批工作；「可推迟」= 可在实施中按推荐值先走。
- 依据文件：[analysis-01](analysis-01-current-architecture.md)、[proposal-01](proposal-01-target-architecture.md)、[proposal-02](proposal-02-file-consolidation.md)、`evidence/report-01..10`。

## 0. 索引

| # | 决策 | 影响 | 是否阻塞 | 推荐 |
| --- | --- | --- | --- | --- |
| Q1 | MCP 出站范围：只整合业务工具，还是连画布/工作流一起 | 最高 | 阻塞 | B（两步走，目标全进程内） |
| Q2 | MCP 入参 schema 来源：import 后端契约 / 自持 / 双轨 | 高 | 阻塞 | A（import 后端） |
| Q3 | 错误与「写结果未确认」语义如何承载 | 高 | 阻塞 | A（结构化 `StorageError` 直传） |
| Q4 | 删除 MCP 镜像路由与实例身份头 | 高 | 阻塞（随 Q1） | A（删除） |
| Q5 | `tasks.sqlite3`（任务归属索引）归属 | 中 | 阻塞（随 Q1） | B（移交后端，能力降级可接受） |
| Q6 | canvas/workflow 路由处理器是否去 `request` 依赖 | 中 | 随 Q1 | A（改为纯函数 + HTTP 适配壳） |
| Q7 | `system/` 是否改名 `diagnostics/` 并迁出 `operations.py` 与业务字段白名单 | 中 | 可推迟 | A（改名 + 迁出） |
| Q8 | `host/compatibility.py`（Siril 状态码解释）归属 | 低 | 可推迟 | A（移入 Siril Bundle） |
| Q9 | `core/config.py` 是否拆分 | 低 | 可推迟 | B（只改名为 `io.py` 并把预览策略移出） |
| Q10 | 旧重置状态机（`storage/reset.py` 逐文件搬移）删除范围 | 中 | 可推迟 | A（删实现，留拒绝路径） |
| Q11 | `storage/` 重划粒度：18 文件方案 vs 保守 3 项 | 中 | 阻塞（后端批次范围） | A（18 文件方案） |
| Q12 | 门禁判据从「文件名」改为「可达性」 | 中 | 阻塞（前置） | A（先改门禁） |
| Q13 | `equipment/devices` 与 `trains` 是否进一步压平 | 低 | 可推迟 | B（保留包，参数化内部） |
| Q14 | 是否为 MCP 建独立的工具契约页 | 低 | 可推迟 | B（沿用 inventory + 生成参考） |

---

## Q1 MCP 出站范围

**背景**：【事实】36 个管理工具的 HTTP 往返次数因路径而异，设备按名查询已有本地分支（`report-02` §0）；23 个 canvas/workflow 工具经后端 `/canvas/commands`、`/workflow/*`，最终需浏览器回包与宿主队列，但**这些状态由后端拥有**（`host/canvas_bridge.py:11-22`、`workflow/canvas/service.py:25-86`、`host/queue.py:26-33`），MCP 与后端在同一宿主事件循环内（`host/mcp_runtime.py:180-190` 用 `create_task` 起 uvicorn）。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | 只整合 36 个业务工具（M-A） | 改动小；canvas 回执校验保留现网形态；镜像路由仍服务 23 个工具 | 目标态未达成；镜像路由、实例头、`mcp/api/http.py` 都要继续存在；两套出站并存 |
| B | M-A → M-B 两步，最终 59 个工具全进程内 | 出站口唯一；可删除镜像路由/私有准入/实例头/`protocol/naming`；`api/routes.py` 从 ~90 条降到 ~25 条 | 需先把 canvas/workflow 原生处理器去 `request` 依赖（Q6）；真实宿主需重测画布与队列 |
| C | 一次性做 M-A + M-B | 少一次中间态 | 39 个测试文件与 81 处 `astrophoto.mcp.api` 引用同批失效，无法二分定位 |

**推荐：B**。两步各自可验收；B 的第二步在 Q6 完成后才启动。
**影响面**：MCP 69 → 20（A 项则为 25）；`docs/modules/mcp.md` 全节重写；`test_library_architecture.py:93` 按 Q5 调整；真实宿主需重验画布命令、工作流提交、取消与产物读取。

---

## Q2 MCP 入参 schema 来源

**背景**：【事实】设备技术字段在仓库内有 3 份声明，MCP 那份约束更松（`pixel_size_um=-1` 能过工具签名、必在后端 422）；捕获参数 7 字段全仓 5 处；`ImportReceipt` 与后端 `imports/schemas.py:182-217` 重复（`report-01` §重复实现、`report-02` §2.1）。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | 工具签名直接 import 后端契约别名与模型字段 | 约束单点；非法值在签名层就被拒；删除 `tools/schemas/**`（86 行）与 `api/*/models.py`（197 行） | MCP 与后端 schema 版本完全绑定（同仓同版本，无实际代价）；工具 docstring 仍需手写 |
| B | MCP 自持一份更严格的 Agent 视角 schema | Agent 看到的是裁剪后的面 | 每加字段要同步两处，正是当前问题 |
| C | 双轨校验（MCP 松校验 + 后端严校验） | 兼容性最好 | 现状即此，Agent 会反复撞 422 |

**推荐：A**。保留 4 个 MCP 独有别名：`Limit`（1..100 的 Agent 上限）、`LogicalPath`（`^/`）、`Notes` 的 null 语义、`continue_with`。
**影响面**：`docs/api/mcp/contracts.md` 的输入 Schema 会随后端别名变化，需重生成 `inventory.json`；`test_api_inventory.py:84` 会校验一致性。

---

## Q3 错误与「写结果未确认」语义

**背景**：【事实】当前一次领域失败穿 7 层：领域 `StorageError` → code→status（`core/error_catalog.py`）→ HTTP 信封 → MCP 解析 → **把 code 拼进 message 字符串** → 域特定重映射（`equipment_error_code` 6 种）→ `str.startswith` 判定写操作是否可重试（`mcp/api/errors.py:66-70`）。`OPERATION_UNCONFIRMED` 被当码使用但未在 `core/error_catalog.py` 登记（`report-07`）。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | 进程内直传 `StorageError`；新增/登记 `*_UNCONFIRMED` 类码；`details` 携带 `operation_id`/`stage`/`request_id` | 错误码是结构化字段；文案改动不再改变幂等判定；`request_id` 单点透传 | 需在前端错误词表补键；`report-08` 风险 1/2 要靠 code + details 重建 |
| B | 保留 HTTP 状态码表达「可能已生效」（现状） | 不用改前端 | 幂等判定依赖字符串；测试只能覆盖已知文案 |
| C | 同时保留 code 与 message 前缀判定 | 过渡平滑 | 两套判据长期并存 |

**推荐：A**，并在 `bridge.py` 单点拼装工具错误文本（保留 `CODE: 英文` 形式与 `request_id`，Agent 侧无需改习惯）。
**影响面**：`core/error_catalog.py` 增码；前端错误词表；`docs/api/http/contracts.md`（未确认码的语义）；设备删除、素材删除、导入三组测试。

---

## Q4 镜像路由与实例身份头

**背景**：【事实】随机实例前缀在 `host/bootstrap.py:33` 生成，镜像注册 `api/routes.py:92-97`，私有准入 `:127-131`；**唯一消费者是 MCP**（`mcp/api/http.py:101-102`），路径脱敏 `:25-33` 也只为它存在。浏览器走无前缀入口。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | M-B 完成后删除前缀、镜像路由、私有准入、`Instance/Runtime` 头与脱敏过滤器 | 少一套协议与一份安全假象；`api/routes.py` 注册数从 ~90 降到 ~25 | 若将来要"外部进程直连某实例"需重建；当前不支持跨实例（`docs/modules/mcp.md:9`） |
| B | 保留机制，仅业务工具不再使用 | 改动最小 | 留下无消费者的安全设施（`report-08` 已指出 `diagnostics_read` + `RUNTIME_VERIFIED` 是死路径） |

**推荐：A**（随 Q1 的 M-B）。
**影响面**：`api/routes.py`、`api/security.py`、`host/bootstrap.py`、`mcp/api/http.py`（删除）、`docs/modules/mcp.md`、`tests/mcp/runtime/host_binding/**`。

---

## Q5 `tasks.sqlite3` 归属

**背景**：【事实】MCP 在数据根 `runtime/mcp/tasks.sqlite3` 记录 `tasks(task, identity, operation)`，提交前写入，用于「短任务号 → 接受它的实例」反查（`mcp/runtime/task_origins.py:12-77`）；后端已拥有 `IMP-` 别名与 `resolve_catalog_task`（`storage/operations.py:73-132`）。该文件是 `test_library_architecture.py:93-108` 唯一豁免的 SQLite 使用者，且是 `docs/modules/mcp.md:25` 与实际不符的根源。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | 保留在 MCP | 不动测试与门禁 | 门禁与文档继续矛盾；归属信息在数据根被清空/替换时一并消失 |
| B | 移交后端（由业务库或后端 runtime 目录持有时序），MCP 只消费 | 归属与数据根生命周期对齐；删除 MCP 唯一的 SQLite 写盘；`mcp/` 可加"零 SQLite"硬门禁 | 实例变更后的语义从「原存储不可用」退化为「无法判断」（`report-08` 风险 6） |
| C | 删除该能力，`library_import_status` 只按后端解析 | 最简单 | 失去「任务由哪个实例接受」的证据 |

**推荐：B**，并在文档写明降级语义。
**影响面**：`mcp/runtime/task_origins.py`、`storage/operations.py`、`test_library_architecture.py:93`、`docs/modules/mcp.md:25`、`.agents/skills/mcp-develop/SKILL.md`。

---

## Q6 canvas/workflow 处理器去 `request` 依赖

**背景**：【事实】`workflow/canvas/routes.py:253-268` 用 `partial` 绑定 `runtime/broker/tuning`，处理器首参是 `web.Request`，`typed=False native=True`，没有 Pydantic 模型；`workflow/execution/routes.py:38` 同样。进程内调用（Q1-B）必须先有"不依赖 request"的入口。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | 把处理器拆为「纯函数（payload → 结果）」+「HTTP 适配壳（读 body、体积限制、响应）」 | 两个入口共用同一实现；顺带让 `dispatch.py` 的硬编码域语义可下移 | 触碰 4 个路由文件 + 画布/工作流测试 |
| B | 构造合成 request 对象供进程内调用 | 不改结构 | 伪造宿主对象，违反"只用公开接口"；体积限制/授权语义会被绕过 |

**推荐：A**。
**影响面**：`workflow/canvas/routes.py`、`workflow/execution/routes.py`、`tests/integration/test_canvas*.py`、`docs/modules/workflow.md`。

---

## Q7 `system/` 组织

**背景**：【事实】8 个实现文件分属 4 类职责；`system/operations.py`（37）是任务调度器且只被 `storage/operations.py:17` 使用；`system/log_events.py:215-253` 持有设备/业务字段白名单，被两个域的 `change_log` 反向 import。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | 改名 `diagnostics/`；`operations.py` → `storage/jobs.py`；业务字段白名单下沉到各域 `change_log` | 包名可预测；诊断契约不再持有业务词汇 | 目录改名波及 `docs/modules/diagnostics.md`、`tests/backend/test_runlog.py` 等 11 个测试文件 |
| B | 只迁 `operations.py`，保留包名与白名单 | 改动小 | 包名仍误导；`log_events` 继续持业务知识 |

**推荐：A**（可与 B3 批次一起做，风险可控）。
**影响面**：`system/` → `diagnostics/`；`diagnostics.py` 与诊断契约重名 → 建议改名 `reporting.py`。

---

## Q8 `host/compatibility.py` 归属

**背景**：【事实】`host/compatibility.py:57-87` 的内容是解释 Siril 状态码，`:1-30` 是宿主版本判定。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | Siril 状态码解释移入 `src/astrophoto_software/siril/`；宿主版本判定留在 `host/` | `host/` 变纯适配；Siril 知识随 Bundle | 需改 `system/status.py:6` 的引用方向（当前是 `system → host`，属反向边） |
| B | 整体留在 `host/` | 零改动 | 继续存在 `system → host` 反向依赖 |

**推荐：A**。同时消除 `report-06` 记录的 `system/status.py:6 → host.compatibility` 反向边。

---

## Q9 `core/config.py`

**背景**：【事实】89 行内混合 4 职责（身份读取、JSON 原子读写、预览参数策略、目录 fsync），23 个入边文件里多数只用 `read_json`/`write_json_atomically`。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | 拆为 `core/identity.py` + `core/jsonio.py` + 预览策略移入 `workflow/preview` | 文件名与用途一致 | 新增一个文件；23 个入边要分批改 |
| B | 只把预览策略移出，文件改名 `io.py` | 一次改动，命名准确 | `identity` 与 JSON IO 仍混 |
| C | 不动 | 零成本 | 名实不符持续 |

**推荐：B**（`core/config.py` → `core/io.py`，预览策略移出）。

---

## Q10 旧重置状态机删除范围

**背景**：【事实】现行重置是整根改名（`root_rebuild.py`）；`reset.py` 778 行是逐文件搬移/复制 + `runtime/reset.json`，`reset_storage` 只在开库时发现旧 v2 日志才续跑（`lifecycle.py:59-64`），但 `require_idle`/`recovery_hints`/`reset_backup_status`/`committed_reset`/`complete_pending_reset` 仍被现行路径复用（主 Agent `rg` 确认 7 处 import）。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | 删除逐文件搬移/恢复实现（约 490 行），保留「检测旧日志 → `RECOVERY_REQUIRED` + 人工处置」 | 少一套状态机；符合"删除过时兼容"规则 | 旧数据根无法自动迁移（项目处于 v0.01，用户已声明数据可丢弃） |
| B | 全部保留 | 不丢能力 | 两代状态机长期并存，是 `report-05` 判定的最大认知成本 |
| C | 全删（含检测） | 最简 | 旧日志会被当作正常数据根，可能静默丢数据 |

**推荐：A**，前提是确认用户不再需要 v1/v2 数据根的自动迁移。

---

## Q11 `storage/` 重划粒度

**背景**：【事实】24 文件 6 202 行；开库被切成 5 段流水线、重置被切成 4 段（相位/持久状态/兼容续跑/对外字段）；26 处 `st_nlink` 校验分布在 14 个文件。

| 选项 | 内容 | 结果 | 风险 |
| --- | --- | --- | --- |
| A | 按相位重划（`root`/`locks`/`bootstrap`/`db_bootstrap`/`lifecycle`/`reset`/`locations`/`cache`/`fs`/`jobs` + 现状保留项） | 24 → 18 | 19 个测试文件直接 import `storage.*`；`cache + node_results` 合并需保留 `NodeResultStore` 导出名（45 个测试文件） |
| B | 保守：只加 `locks.py`、移出 `workspace_state.py`、删旧重置实现 | 24 → 22 | 状态机仍被切成 7 段 |
| C | 不动结构，只做去重 | 24 | 认知成本不减 |

**推荐：A**，但 `cache + node_results` 的合并可单独作为可选（两者共享预算，拆开造成双向依赖）。

---

## Q12 门禁判据改造

**背景**：【事实】四条门禁的判据是文件名（`*writes.py`、`routes.py`）与 `DOMAINS` 常量（`test_library_architecture.py:11,46-49,62,71-80`）。一旦合并 `writes` 进 `service`，门禁会静默空转；历史上 `test_error_catalog.py` 已因目录改名空转过一次。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | 先改判据：从「文件名」改为「`RouteSpec.action` 可达模块」+ 装饰器/函数名标记；并新增 L1–L6 六条方向断言 | 允许后续自由合并；边界可机械验证 | 改门禁本身需要一轮工作与评审 |
| B | 保持文件名判据，合并时保留薄 `writes.py` 壳 | 门禁不动 | 留下"只为门禁存在"的文件，违背本次目标 |
| C | 删除门禁 | 无成本 | 失去唯一硬约束（H2/H3） |

**推荐：A**，作为第一批（B0）。

---

## Q13 `equipment/devices` 与 `trains`

**背景**：【事实】两包逐层同构（路由策略逐字相同，6 对 handler、6 对 RouteSpec、11 组可消重代码）；但 HTTP 契约（`/equipment` vs `/optical-trains`）、成员语义（单值 vs 集合）、写路径（是否有解绑）是真实业务差异。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | 合并为 `equipment/records.py` 一套参数化实现 | 文件最少 | HTTP `$ref`、`inventory.json`、前端契约、文档要同批改；两个业务名词从代码消失 |
| B | 保留两个子包，参数化共用函数与 `NamedRecordService` 基类 | 边界与契约不动；约 −120 行 | 仍有 21 个文件 |
| C | 完全不动 | 零风险 | 11 组重复继续存在 |

**推荐：B**。

---

## Q14 MCP 工具契约页

**背景**：【事实】当前 MCP 契约由 `docs/api/inventory.json`（59 条，含 `input_schema` 与 `source`）+ `docs/api/mcp/contracts.md`（手写）+ `scripts/render_api_reference.py` 生成页三者共同表达。删除 `mcp/api/**` 后 `source` 字段指向的模块会变化。

| 选项 | 内容 | 优点 | 缺点 |
| --- | --- | --- | --- |
| A | 新建一份逐工具契约页 | 可读性好 | 与 inventory 双源，容易漂移（历史已发生过） |
| B | 沿用 inventory + 生成页，`contracts.md` 只写跨工具规则 | 单源 | 需要每批重生成 |

**推荐：B**。

---

## 需要用户一并确认的边界

以下不是选择题，但影响实施范围，需要明确同意或否决：

1. **删除无调用方代码**：清单见 [proposal-02](proposal-02-file-consolidation.md) 的删除行与 `analysis-01` §A9。按项目规则应删除，但涉及「看起来有意保留」的 `api/comfy.py`、11 个设备 schema 类、`artifacts.py` 两个媒体类型分支。
2. **前端错误词表**：Q3-A 需要前端补码键，属前端可见改动，需按 `comfy-frontend` Skill 单独确认。
3. **真实宿主验收**：Q1 的 M-B、Q9、Q10 均需真实宿主与真实数据根验证，自动化测试不能替代。
4. **与并行 Feature 的边界**：`tests/` 目录结构由 tests与scripts目录整理（`../2026-12-12_tests与scripts目录整理/log.md`） 负责；本 Feature 只列波及点，不修改 `tests/` 布局。
5. **节点双轨**：`workflow/node_definition.py` 与 `src/astrophoto_software/siril/node_definition.py` 的双轨仍存在（`report-06` 结论 7）。节点接口与扩展注册层重设计（[合并后设计](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md#节点注册与发现)）已恢复，声明、注册和相关文件归属由 Core 声明式节点与 Preview 重构（[合并后设计](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md#节点声明与-scope-接口示例)） 统一评估。

## 本阶段新增裁决（2026-12-12，详细开发计划）

首轮选项和推荐仅供追溯。用户决定见 [Feature 日志](log.md#方案与决策)。下表为审计后工程方案，已确认的恢复规则见 [计划 §8](plan-02-development-index.md#8-已确认范围与恢复规则)。

| # | 议题 | 裁决 | 与首轮的关系 |
| --- | --- | --- | --- |
| R-1 | 共享入口 | 宿主只注入一个 `HostServices`。同步存储调用共享 `_invoke`，原生画布和队列走异步能力。HTTP 与直连按职责复用领域服务、模型与异常分类 | 禁止按路由键分发 |
| R-2 | 回退 | 已迁移工具不回退。未绑定返回 `HOST_NOT_BOUND` | 客户端在最后消费者迁走后删除 |
| R-3 | 实例校验 | `binding()` 进程内取状态；实例不符一律 `TARGET_INSTANCE_MISMATCH`，不转查其他实例 | 取代 Q4；镜像路由与实例头在 Step 09 删除，公开入口的头校验保留 |
| R-4 | 输入契约 | 按 P-10 复用后端契约和上下文。保留 MCP 独有约束与字段投影 | 不能以导入业务实现代替建模 |
| R-5 | 写结果 | P-9 按阶段和证据判别，保留项目未确认分支和相应测试 | 写后转换仍可能失败 |
| R-6 | 任务凭据 | 持久存储实例 ID 与操作 UUID 一起回查，拒绝仅有短号或裸 UUID 的 MCP 查询。保留已有别名，移除 MCP 独立库，无需改表 | D3 补充决定 A：一次提交，有凭据只读回查，无凭据人工核对，禁止自动重提 |
| R-7 | 画布与工作流 | 所有者提升到 runtime（`runtime.canvas`/`node_tuning`/`workflow_execution`），进程内直接调用；仍依赖浏览器页面，不引入新编辑方案 | 新增（Q6 的延伸） |
| R-8 | `system/` 与 `storage/` 双向依赖 | 本阶段保留并写入归属表；不注入 sink、不拆包 | 推迟 Q7 |
| R-9 | `equipment/devices` 与 `trains` | 保留两个子包，参数化内部重复 | 同 Q13-B |
| R-10 | 门禁 | Step 00 建工具全表、迁移差集与反例，写入边界须覆盖改名和合并。05 删除唯一 SQLite 例外 | 见索引 P-7 |
| R-11 | 旧重置状态机 | 本阶段不删；归属与可达路径写入 Step 03 | 推迟 Q10 |

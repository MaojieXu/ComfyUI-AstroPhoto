# report-10：历史决策考古与重构影响面统计

- 关联需求：R3（重新审视历史架构决策）、R4（结论带 path:line 证据）、C5（从最终形态出发）。
- 只读范围：`.agents/features/{completed,paused}/**`、`tests/`、`docs/`、`scripts/`、`src/frontend/`、`src/`、`pyproject.toml`、`.comfyignore`。未修改任何源码、测试、文档，未执行 git 写操作。
- 统计时点：2026-12-11 23:48（工作树 `6c7bdd33 Extract shared host fixtures` + 78 项未提交改动）。
- 工作树状态说明：统计期间观察到并行工作正在把 Siril 测试从 `tests/` 移入 `src/astrophoto_software/siril/tests/`（`git status` 中 60 个 `R`）。本文所有数字取**统计时点的现行工作树**，并在涉及该批次的地方注明移动前后的差异；对该改动本身不作评判。

---

## 结论摘要

1. 【事实】**业务层是唯一边界**是本次重构唯一不可推翻的上位约束（来源 `completed/refactor/2026-12-11_源码收归src与MCP直连后端/overview.md:22-27`，下称 `overview.md`）。所有具体目录、层数、文件名取舍都是它的下级推论，可以改。
2. 【事实】`MCP 不导入 astrophoto` 这条硬边界已在 2026-12-11 被用户明确放开（`completed/refactor/2026-12-11_源码收归src与MCP直连后端/log.md:38`），但"放开后用什么机制替代"从未定案；当前只有 `equipment_get` 一处经注入回调实现（`src/astrophoto/host/mcp_runtime.py:92,182`）。
3. 【事实】`MCP 四层目录 tools→operations→api→protocol` 这条约束本身**没有任何自动化门禁**，原始记录自己就写明"方向本身没有用例或门禁"（`completed/refactor/2026-12-05_MCP分层依赖方向/log.md:9,23,33`），且 `runtime → api` 反向依赖未决（同 `:22,51`）。它是最容易被推翻的一条。
4. 【事实】真正卡住改动的是**四条 HTTP/事务门禁 + 一条 MCP-SQLite 门禁**（`tests/packaging/test_library_architecture.py:36,60,69,84,93`）与**发行白名单**（`scripts/release.py:80-111`，60+ 个逐文件路径），而不是文档。
5. 【事实】前端与后端 Python 模块路径**零耦合**：`src/frontend/` 中匹配 `astrophoto.{assets,equipment,...}` 的引用全部是 HTTP 路径与 session key，没有一处 import Python 模块。唯一的跨目录源码耦合是 `src/frontend` 相对引用 `../astrophoto_software/siril/frontend`（14 个文件）。
6. 【推断】成本结构是"文件搬动本身便宜，动了名字/位置之后的四个下游重新对齐很贵"：测试 import（712 条语句、137 个模块、107/113 个测试文件）、`docs/api/inventory.json` 的 189 个 `source` 字段、`scripts/release.py` 的 required 清单、`docs/` 的 215 处路径引用。
7. 【建议】先做"不跨文件边界"的动作（域内合并、删除无引用模块），再做"域内改名"，最后才动顶层目录与 MCP 层；MCP 层收归必须与 test/mcp 一并迁移，否则 31 个测试文件与 62 处 `astrophoto.mcp.api` 引用会同时失效。

---

## 1. 历史决策表

判定口径：「仍约束」= 有自动化门禁，或用户已明确表述且未撤回；「可重议」= 原始记录自述无门禁/未验证，或已由后续用户决定放开。

| # | 决策 | 原始出处 path:line | 当初解决的问题 | 是否仍约束 | 重新审视的理由 |
| --- | --- | --- | --- | --- | --- |
| D1 | HTTP 处理器只做边界工作，业务模块不依赖 aiohttp | `completed/refactor/2026-12-01_HTTP分层与事务门禁/log.md:13,18` | 处理器里写业务导致两通道各自演化 | **仍约束**（门禁 `tests/packaging/test_library_architecture.py:60`） | 无。仅需保证重构后 `routes.py` 仍是唯一允许 aiohttp 的域内文件 |
| D2 | 业务操作持有事务；写入函数接收既有会话，不自开事务 | 同上 `:12,20`；`completed/refactor/2026-12-04_业务能力不反向依赖宿主与HTTP/log.md:18` | 嵌套事务、处理器持有连接 | **仍约束**（门禁 `test_library_architecture.py:36,84`） | 合并 `queries/writes` 文件时必须同时改门禁用例的筛选表达式，否则门禁空转 |
| D3 | 领域 SQL 变更只出现在 `*writes.py` | 同上 `:18,19` | SQL 散落导致事务与一致性问题 | **仍约束**（`test_library_architecture.py:69`） | 若把 `writes` 并入 `service`，这条门禁失去判据，需要改成"按函数名/装饰器标记"才能保留 |
| D4 | 业务能力目录不反向依赖宿主与 HTTP；共享层只依赖下层原语 | `completed/refactor/2026-12-04_业务能力不反向依赖宿主与HTTP/log.md:6,13-20` | 依赖方向倒挂 | **仍约束**，且原记录点名的向上边仍在：`src/astrophoto/storage/lifecycle.py:26,57` 仍 `from ..app import AstroPhotoRuntime`（函数内导入），`src/astrophoto/storage/routes.py:6` 导入 `..host.native_dialog` | 这两处是 storage 向上跳的真正例外；收编 `storage` 时必须一并处理，否则架构口径与实现继续不符 |
| D4b | （原记录同节）`storage/schemas.py` 引用公共契约属既有向上边 | `completed/refactor/2026-12-04_业务能力不反向依赖宿主与HTTP/log.md:20` | 同上 | **已被允许**，仍在门禁扫描范围外 | 与 D4 合并处理即可，不单列动作 |
| D5 | 业务路由随能力目录，注册/授权/错误集中，清单与注册一致 | `completed/refactor/2026-12-04_业务路由随能力且清单与注册一致/log.md:13,18-20` | 路由分散、文档与实现漂移 | **仍约束**（`tests/packaging/test_api_inventory.py:15`） | 路由文件位置变更会直接改 `inventory.json` 的 `source` 字段，属"移动即需重生成" |
| D6 | `src/astrophoto/app.py` 是唯一组合根；存储包不构造业务服务 | `completed/refactor/2026-12-06_业务装配与应用组合根/log.md:6,11,17-19` | 存储包反向依赖业务域 | **仍约束**（同 `:27,28` 的导入探针） | 该文件 85 行内 10 条导入，其中 8 条是业务服务（`src/astrophoto/app.py:10-19`）；若合并领域目录，这里是唯一装配点，改动集中 |
| D7 | 存储生命周期状态/调度/通知在前端只有一个所有者 | `completed/refactor/2026-12-05_存储生命周期单一所有者/log.md:12-21` | 侧栏与设置页各轮询一套 | 不约束后端重构（前端专属） | 仅当后端改生命周期 HTTP 契约时受影响 |
| D8 | MCP 四层 `tools → operations → api → protocol`，`runtime` 为叶子 | `completed/refactor/2026-12-05_MCP分层依赖方向/log.md:8,14-16`；`docs/architecture.md:48`；`docs/modules/mcp.md:25` | MCP 层职责混杂 | **不构成硬约束**（原始记录 `:9,:23,:33` 明言无门禁、结论来自一次性扫描） | 本次重构的核心目标就是重划该边界；`runtime → api.status` 反向依赖至今未决（`:22,51`） |
| D9 | MCP 不导入 `astrophoto`/`extension`，不读业务库 | `completed/refactor/2026-12-11_源码收归src与MCP直连后端/log.md:38`；`.agents/skills/mcp-develop/SKILL.md:8,21` | 防止 MCP 复制一套业务规则 | **一半已被推翻**：导入禁令已放开；读库禁令仍由 `test_library_architecture.py:93-108` 强制 | 放开方式"直接 import / 复用运行时对象 / 只复用数据模型"始终未定（同 `:38`）。现状：MCP 对业务域导入数为 **0**，全部经注入回调 |
| D10 | 业务核心与通道无关；HTTP 与 MCP 都是适配器；删除任一通道业务层不需改 | `overview.md:22-27` | 两通道规则漂移 | **仍约束（上位）** | 这是所有目录决策的判据，不是可选项 |
| D11 | MCP 直连不是放宽边界，而是把边界从 HTTP 层下移到业务层；保护性检查要么上移要么由 MCP 显式复述 | `overview.md:77` | 直连后鉴权/库就绪/限额/错误信封无人负责 | **仍约束** | 决定了"删 `mcp/api/`"不是纯删除，而是要把校验搬去业务层或明确复述 |
| D12 | 错误码、结构化日志、变更事件、任务回执由业务层产生，通道只是搬运者 | `overview.md:29-34` | Agent 做的事用户看不见 | **仍约束** | MCP 收归后 `astrophoto.mcp.runtime.runlog`（`SKILL.md:15`）是否算"通道自己写日志"需明确 |
| D13 | 唯一数据根、事务由业务用例拥有、`REVISION_CONFLICT` 显式失败 | `overview.md:36-41` | 人与 Agent 并发写 | **仍约束** | 无 |
| D14 | 软件适配器一软件一目录，新增软件不改已有软件 | `overview.md:43-47`；`completed/refactor/2026-12-11_.../log.md:39` | 新增软件要改通用代码 | **契约成立、实现未验证**（`overview.md:88` 自述未验证；`src/astrophoto/host/extension.py:29-30` 只允许一个 Bundle） | siril 重设计已明确延后（`log.md:32,39`），本轮不动 |
| D15 | 节点声明必须是数据（ID/分组/双语/端口/预览/参数） | `overview.md:49-54`；`completed/research/2026-12-08_core节点整体优化评估/log.md:19,30` | Agent 无法发现节点能力 | **仍约束** | 重构 node 包位置会改 `inventory` 与 `release.py:114-115` 的 `__module__` 推导 |
| D16 | `src/` 是唯一源码根；根 `__init__.py` 注入 `sys.path`，跨包一律绝对导入 | `completed/refactor/2026-12-11_.../log.md:41,112-113` | 同一文件两份模块身份 | **仍约束**（`pyproject.toml:66`、`tests/conftest.py` 的单一身份前提） | 任何新增包都必须落在 `src/` 下且被 `release.py` 的白名单识别 |
| D17 | 宿主加载与发行边界不可破：`__init__.py` 入口、`WEB_DIRECTORY="./js"`、`[tool.comfy] includes`、`.comfyignore` | `completed/refactor/2026-12-11_.../log.md:33` | 移动后宿主装不上 | **仍约束**（`pyproject.toml:46-52`、`.comfyignore:1-49`） | `pyproject.toml:52` 只有 `["js","locales"]`，源码移动不影响发布元数据，但影响 `release.py` 白名单 |
| D18 | 不整体重做结构，只做局部改名/合并 + 防回归门禁 | `completed/research/2026-12-11_参考项目代码管理与结构组织调研/log.md:88`；`report-00-对比与治理建议.md:21,122` | "感觉复杂"就重写 | **已被用户 R3 实质推翻** | 用户 2026-12-12 明确要求"不预设既有设计仍然合理"、从最终形态出发（当前 `log.md:18,26`） |
| D19 | 合并碎片文件按"同职责"而非按目录合并 | `report-00-对比与治理建议.md:86` | 制造新的混合文件 | 建议性，仍成立 | 同 `:57`：没有任何参考项目按"一个函数一个文件" |
| D20 | `storage/lifecycle.py`(670)、`system/log_events.py`(552)、`api/dispatch.py`(498) 属单职责编排，不要拆 | `report-00-对比与治理建议.md:87` | 误把长编排文件当混合文件 | 建议性，仍成立 | 与当前 C6（文件长度不作依据）一致 |
| D21 | 不引入 barrel、单行别名 helper | `report-00-对比与治理建议.md:37,71` | 假抽象 | 建议性，仍成立 | `__init__.py` 现状 38/40 只做 docstring + 2 个门面 re-export（同 `:71`） |
| D22 | 历史例外只剩 `equipment_get` 一处进程内调用 | `completed/refactor/2026-12-11_.../log.md:119,120`；`migration-plan.md:52,53` | 试点验证"直连可行" | **本轮要推翻/扩大** | 用户 R1 直接要求"识别可替换为进程内服务调用的 HTTP 请求" |

---

## 2. 硬约束 vs 可推翻的历史取舍

### 2.1 必须遵守的硬约束（有门禁、有用户明确决定、或破坏即装不上）

| 编号 | 硬约束 | 证据 |
| --- | --- | --- |
| H1 | 业务层是唯一边界，HTTP 与 MCP 都是适配器；删掉任一通道业务层不改 | `overview.md:22-27` |
| H2 | 处理器不触库、业务域不 import aiohttp、SQL 变更只在 `*writes.py`、writes 用调用方事务 | `tests/packaging/test_library_architecture.py:36,60,69,84`；`completed/refactor/2026-12-01_HTTP分层与事务门禁/log.md:12-20` |
| H3 | MCP 不得直接使用 sqlite3/SQLAlchemy，唯一例外 `src/astrophoto/mcp/runtime/task_origins.py` | `test_library_architecture.py:93-108`（`:96` 硬编码该路径） |
| H4 | 唯一组合根 `app.py`；存储包不构造、不导入业务服务 | `completed/refactor/2026-12-06_业务装配与应用组合根/log.md:6,27,28` |
| H5 | 唯一数据根、事务由业务用例拥有、冲突显式失败 | `overview.md:36-41` |
| H6 | 错误码单点登记、结构化日志单一入口 | `overview.md:29-34`；`docs/development.md:200,202` |
| H7 | `src/` 单一源码根 + 跨包绝对导入 + 单一模块身份 | `completed/refactor/2026-12-11_.../log.md:41,112-113`；`pyproject.toml:66` |
| H8 | 宿主加载链（根 `__init__.py`、`WEB_DIRECTORY`）与发行白名单（`.comfyignore` + `release.py` required） | `completed/refactor/2026-12-11_.../log.md:33`；`scripts/release.py:80-111,120-133`；`.comfyignore:14-21` |
| H9 | 结构/责任变化必须同步 `docs/architecture.md` 与 `development.md` 的落点表 | `docs/README.md:26,27`（知识所有者表）；`docs/development.md:9-19,188-194` |
| H10 | 节点 ID/端口/参数与既有工作流兼容性不得改变 | `completed/research/2026-12-08_core节点整体优化评估/log.md:19` |

【事实】H2/H3 是仅有的"改了一定红"的机制。其余是纪律性约束，靠评审。

### 2.2 可以推翻的历史取舍

| 编号 | 可推翻项 | 为什么不硬 | 推翻时的前置条件 |
| --- | --- | --- | --- |
| R1 | MCP 四层目录划分（`tools/operations/api/protocol` + `runtime` 叶子） | 原始记录自述无门禁、`runtime→api` 未决（`2026-12-05_MCP分层依赖方向/log.md:9,22,23,33,51`）；当前 `log.md:36` 已把它列入待重审 | 必须同时保住 H1、H3、H5；`docs/architecture.md:48` 与 `docs/modules/mcp.md:25` 需重写 |
| R2 | "MCP 不得导入 `astrophoto`" | 用户 2026-12-11 已明确放开（`log.md:38`） | 需明确替代机制（直连/注入/只复用数据模型），并把 `overview.md:77` 的保护性检查归属写清；`mcp-develop/SKILL.md:8` 与本条现状矛盾，须同步 |
| R3 | 角色式文件名（`schemas`×14、`routes`×14、`queries`/`writes`×9） | `report-00:39` 明确"取舍点是角色名要不要带领域限定"，属可议项，且 P1-2 从未实施（`log.md:13,14`） | 改名会改 712 条测试 import 中的一部分；须一次全量替换 + 跑 packaging |
| R4 | 碎片文件合并的具体范围（P1-3：20–30 个文件） | `report-00:130` 自述"未逐文件核对职责"，候选清单未经核实 | 需按 `:86` 的判据逐个核对后再定 |
| R5 | `storage/` 24 文件 6202 行是否按前缀分组（P2-5） | `report-00:93` 标为"需用户决策"，未定 | 用户决策 |
| R6 | `assets/groups/` 并入 `library/`、`equipment/` 压平（P2-6/7） | `report-00:94-95` 未决策 | 用户决策 + 同步 `docs/architecture.md:52` |
| R7 | P1-1 删除 `astrophoto/software/` 空目录 | `report-00:79` 建议，未实施 | 已核对 `src/astrophoto/` 下当前无该目录，此项已自然消失 |
| R8 | P3 门禁（结构清单快照、ruff 复杂度 ratchet、docstring 边界句、落点规则） | `report-00:99-103` 均为建议，未纳入 | 与本次 C3（不提前引入复杂架构）冲突需先与用户确认 |
| R9 | "不整体重做结构"（D18） | 用户 R3 明确要求重新审视 | 已被 R3 推翻；但 `report-00:21` 的事实（机械化门禁不比参考项目弱）仍应作为"别把门禁一起删掉"的约束保留 |

---

## 3. 影响面统计

统计方法：`pathlib.rglob("*.py")` 枚举；模块引用用正则在测试文件全文匹配后，**折叠到实际存在的模块/包路径**（因此统计的是"该模块被多少测试文件触达"，不是字符串出现次数）。

### 3.1 `tests/` 与 `src/` 的对应关系

【事实】当前测试规模（统计时点，含并行迁移后的状态）：

| 测试目录 | py 文件数 | 覆盖的源码域（按引用计数） | 与 `src/` 的关系 |
| --- | --- | --- | --- |
| `tests/backend/` | 42 | `core`(32)、`app`(27)、`storage`(19)、`assets`(19)、`database`(17)、`host`(7)、`equipment`(6)、`workflow`(5)、`system`(4) | 扁平集合，按业务主题命名，**不镜像** `src/` 子目录 |
| `tests/integration/` | 23 | `core`(19)、`api`(18)、`host`(16)、`assets`(8)、`database`(7)、`system`(7)、`mcp`(6)、`storage`(6)、`app`(6)、`equipment`(4)、`workflow`(4) | 按 HTTP/宿主/跨模块场景组织 |
| `tests/mcp/` | 31 | 全部 `astrophoto.mcp`(31)，另有 `core`(2)、`host`(1)、`api`(1) | **镜像 MCP 四层**：`domains/`(17)、`protocol/`(6)、`runtime/`(8)。`domains/<域>` 对应 `mcp/{api,operations,tools}` 的域切片 |
| `tests/nodes/` | 4 | `workflow`(2)、`nodes`(2)、`storage`(2)、`core`(2) | 迁出 Siril 节点测试后只剩内置节点声明/注册 |
| `tests/packaging/` | 8 | 横向：`api`(3)、`mcp`(2)、`workflow`/`storage`/`nodes`/`database`/`core` 各 1 | 架构与发行门禁，非域测试 |
| `tests/host/` | 1 | `workflow`(1) | 真实宿主冒烟脚本 |
| `tests/support/` | 2 | — | 宿主替身 fixture（`tests/conftest.py:3` 引入） |
| `src/astrophoto_software/siril/tests/` | 65 | `siril` | 并行工作迁入（`git status` 63 条 rename：`tests/backend` 57、`tests/nodes` 5、`tests/integration` 1） |

【事实】移动波及面（"某个源码模块被多少测试文件直接触达"，前 20）：

| 模块 | 触达测试文件数 | 模块 | 触达测试文件数 |
| --- | --- | --- | --- |
| `astrophoto/core/errors` | 44 | `astrophoto/database/catalog_models` | 11 |
| `astrophoto/app` | 33 | `astrophoto/mcp/api/status` | 11 |
| `astrophoto/mcp/server` | 23 | `astrophoto/equipment/devices/schemas` | 9 |
| `astrophoto/core/config` | 22 | `astrophoto/database/library_models` | 9 |
| `astrophoto/database/models` | 19 | `astrophoto/storage/initializer` | 9 |
| `astrophoto/api/routes` | 18 | `astrophoto/assets/library` | 8 |
| `astrophoto/host/bootstrap` | 18 | `astrophoto/storage/lifecycle` | 8 |
| `astrophoto/storage`（包面） | 16 | `astrophoto/system/startup_log` | 8 |
| `astrophoto/assets/catalog/queries` | 5 | `astrophoto/storage/config` | 7 |
| `astrophoto/host/mcp_runtime` | 2 | `astrophoto/mcp/api/library/client` | 7 |

【事实】总量指标：

- 测试中对 `astrophoto*` 的 import 语句：**712 条**。
- 测试文件总数 113（含 `conftest.py`、`library_http_report.py`）；其中 **107 个**至少引用一个 `astrophoto*` 模块。
- 被测试引用的**具体源码模块数 137**，其中 **58 个只被 1 个测试文件引用**（`src/astrophoto/*/*.py` 与 `siril/*.py` 共 345 个生产文件）。
- 以“模块路径字符串”为 monkeypatch/patch 目标的调用 **36 处**，集中度极高：`astrophoto.mcp.api.status.target_binding`(20)、`astrophoto.storage.cache.TemporaryDirectory`(3)、`astrophoto.assets.imports.service.{remove_stage,managed_destination,stage_copy,runlog.record}`(5)、`astrophoto.assets.library.service.source_stat`(2)、`astrophoto.storage.aggregation.{TemporaryDirectory,stage_copy}`(2)、`astrophoto.mcp.api.status.inspect_host`(1)、`astrophoto.storage.{runtime.atexit.register,notices.publish_notices,cache.write_json_atomically}`(3)。
  代表：`tests/mcp/domains/equipment/test_equipment.py:235,265,295`、`tests/backend/test_aggregation.py:83,84,104`、`tests/integration/test_photography_library.py:47`。
  另有 `monkeypatch.setattr(<模块对象>, "成员")` 形式的目标（如 `astrophoto.workflow.node_definition` 6 处、`astrophoto.api.routes` 5 处、`astrophoto.host.bootstrap` 4 处），改文件名/位置不影响。
- 域级 blast radius（顶层包 → 触达测试文件数）：`core` 55、`mcp` 39、`app` 33、`storage` 28、`assets` 27、`database` 25、`host` 24、`api` 23、`workflow` 13、`system` 11、`equipment` 10、`siril` 6、`nodes` 3。

【事实】src 内部耦合（决定"域内移动"是否便宜）：

- 源码跨模块几乎全用相对导入：`siril` 633 条、`assets` 272 条、`mcp` 170 条、`storage` 134 条、`workflow` 94 条、`equipment` 71 条、`host` 39 条、`api` 29 条、`system` 19 条、`nodes` 17 条、`database` 15 条、`core` 3 条。
- 使用跨域**绝对**导入的非 MCP 文件只有 47 个。

【推断】相对导入在这个项目里是双刃剑：域内合并文件时不用改外部（外部只 import 域门面），但**改变文件层级深度**会一次性打断该文件内的全部相对导入（`from ..` 的级数）。所以"同层移动/合并"≈ 只改调用点，"升降层"≈ 改整个文件。

### 3.2 `docs/` 对具体源码路径的引用

【事实】`docs/**/*.md` 中 `src/astrophoto*` 出现 **215 次**，分布于 **17 个文件**；`docs/api/inventory.json` 另有 **189 个 `source` 字段**（186 处 `src/astrophoto`）。

| docs 文件 | 出现次数 | 去重路径数 |
| --- | --- | --- |
| `docs/modules/nodes.md` | 78 | 77 |
| `docs/architecture.md` | 27 | 16 |
| `docs/development.md` | 26 | 21 |
| `docs/modules/siril.md` | 20 | 17 |
| `docs/README.md` | 15 | 12 |
| `docs/modules/diagnostics.md` | 10 | 7 |
| `docs/modules/storage.md` | 8 | 7 |
| `docs/modules/mcp.md` | 7 | 4 |
| `docs/modules/workflow.md` | 6 | 6 |
| `docs/modules/equipment.md` | 5 | 3 |
| `docs/api/http/contracts.md` | 4 | 3 |
| `docs/api/README.md` | 3 | 3 |
| `docs/modules/assets.md` | 2 | 1 |
| `docs/api/mcp/contracts.md` | 1 | 1 |
| `docs/modules/frontend.md` / `frontend-design.md` / `frontend-components.md` | 各 1 | 各 1 |

【事实】`docs/api/inventory.json` 不是手写文档而是 `scripts/api_inventory.py` 的产物（`scripts/api_inventory.py:73` 用 `inspect.getfile(action).relative_to(ROOT)` 写 `source`），由 `tests/packaging/test_api_inventory.py:15-17` 与进程内注册表对比。当前快照：HTTP 127 条（`docs/api/inventory.json` → `http` 13 个分组）、MCP 工具 59 条。

【事实】`docs/modules/nodes.md` 的 78 处几乎全是 `src/astrophoto_software/siril/nodes/<命令>.py` 的逐节点路径表 —— 这是文档里唯一"逐文件"级别的引用集合。

【推断】文档成本不对称：改 `src/astrophoto/{assets,equipment,storage,...}` 的位置只需改 `architecture.md`/`development.md`/对应模块页里十几次描述；改 `siril/nodes/` 的文件名或位置要改 `nodes.md` 77 行。

### 3.3 `scripts/`、发行链与硬编码路径

| 位置 | 硬编码内容 | 数量/行号 |
| --- | --- | --- |
| `scripts/release.py` | `required` 逐文件白名单（`src/astrophoto/**` 与 `src/astrophoto_software/siril/**`） | `:82-111`，60+ 条 |
| `scripts/release.py` | 动态推导：`f"src/astrophoto/{module}/routes.py"` 与 `"src/" + definition.backend.__module__.replace(".", "/") + ".py"` | `:114,115` |
| `scripts/release.py` | `allowed_roots = {"src","js","locales"}`、`shipped_sources = {"astrophoto","astrophoto_software"}`、三段路径校验与 `parts[:3] == ("src","astrophoto","mcp")` 特例 | `:120,121,128-133` |
| `scripts/api_inventory.py` | `ROOT/"src"` 注入、`from astrophoto.api.routes / astrophoto.mcp.server / astrophoto_software.siril.bundle`、`(ROOT/'src/astrophoto/mcp/tools').rglob('*.py')` | `:18-24,100,103` |
| `scripts/check_node.py` | `from astrophoto_software.siril.registry`、vitest 目标 `src/frontend` | `:14,90` |
| `scripts/node_locales.py` | `from astrophoto.nodes.registry`、两个 siril 模块、`LOCALES = ROOT/"locales/zh"` | `:12-16` |
| `scripts/render_api_reference.py` | 消费 `inventory.json` 的 `source` 字段生成链接 | `:98,127` |
| `scripts/seed_equipment_fixture.py` | 6 个 `astrophoto.equipment/database` 导入 | `:13-19` |
| `pyproject.toml [tool.comfy]` | `includes = ["js", "locales"]` —— **不含任何 `src/` 路径** | `:46-52` |
| `pyproject.toml [tool.pytest]` | `testpaths` 6 项、`pythonpath = ["src","."]`、`addopts ... -p mcp` | `:56-67` |
| `.comfyignore` | `src/frontend/`、`src/astrophoto_software/siril/frontend/`、`tests/`、`docs/`、`scripts/`、`benchmark/` | `:14-21` |
| `tests/packaging/test_contents.py` | 41 处 `src/` 字面量（泄漏样例 7 个 + 期望清单 30+ 条） | `:29-32,35,39-40,113-153` |
| `tests/packaging/test_error_catalog_translations.py` | 6 处（含 `src/astrophoto/host/mcp_runtime.py` 原文扫描） | `:11,17,23,28,33` |
| `tests/packaging/test_frontend_translation_keys.py` | 4 处前端/i18n 目录 | `:29,37,60,68` |
| `tests/packaging/test_node_inspector_contract.py` | `src/frontend/src/node_components/preview` | `:9` |
| `tests/backend/test_error_catalog.py` | 扫描根 `("src/astrophoto","src/astrophoto_software")` | `:9-13` |

【事实】发行链的硬编码方式是"点名文件"而不是"按包目录扫描"。`release.py:82-111` 的 60+ 条路径里，只要有一个文件被改名或移动，`check_registry` 会以 `Missing Registry files` 失败（`:117-118`）。反向的过度收录由 `:120-133` 拒绝。

【事实】工作树中已有与该机制互动的未提交改动：`pyproject.toml` 增加 `testpaths` 第 6 项与 mypy override，`scripts/release.py:133` 新增 `shipped and "tests" in parts` 拒绝规则，`.github/workflows/ci.yml` 改了两处 pytest 目标。`.comfyignore` 未同步（其 `tests/` 只匹配根级，`:17`）。

【推断】把测试放到 `src/` 下需要同时改 4 处（`pyproject.testpaths`、`release.py` 过滤、`.comfyignore` 或过滤规则、CI 命令），这条成本与"把测试留在 `tests/`"不在一个量级。但这不是本轮工作的判断对象，仅记录机制事实。

### 3.4 前端是否引用后端模块路径

【事实】**不引用**。`src/frontend/` 中对 `astrophoto.<域>.` 形态的全部命中都是 HTTP 路径与浏览器 session key：

- `src/frontend/src/features/tasks/TaskPanel.vue:58,69,75,172,182`（`sessionStorage` 键 `astrophoto.tasks.*`）
- `src/frontend/src/host/dialog.ts:34,91`（宿主 dialog key 前缀）

【事实】前端唯一的跨目录源码引用是 `../astrophoto_software/siril/frontend`，共 **14 个文件**：

- 构建/配置：`src/frontend/tsconfig.json:26`、`vite.config.mts:44-46,64,77`、`eslint.config.mjs:7`、`package.json:28`
- 入口：`frontend-entry.ts:3`
- 设计检查：`scripts/check-design-tokens.mjs:5`、`scripts/design-tokens-baseline.json:2-4`
- 测试：`tests/widgets/cropRegion.test.ts:2`、`tests/host/sirilPreviewApi.test.ts:2`、`tests/components/{Localization,NodeErrorDetails,ScientificNodes,SirilChainedPreview,SirilSettings}.test.ts`

【事实】前端测试还反向引用根目录 `locales/` 与 `tests/nodes/siril_schema.json`（后者已随并行迁移挪走）：

- `tests/components/Localization.test.ts:8-11`（`../../../../locales/*`）
- `tests/host/siril-host.mjs:11`、`tests/host/siril-presentation.mjs:8`（`../../../../tests/nodes/siril_schema.json`）

【推断】后端 Python 目录怎么重排，前端零成本；但**任何挪动 `siril/frontend` 或 `tests/nodes/siril_schema.json` 的动作都要改前端 14+2 个文件**，且这些失效只在 `pnpm typecheck`/`vitest` 阶段暴露，不在 `pytest` 阶段暴露。

---

## 4. 门禁测试清单

| 门禁 | 断言内容 | 重构后需要改什么 |
| --- | --- | --- |
| `tests/packaging/test_library_architecture.py:36` `test_registered_library_handlers_have_no_database_dependency` | 遍历 `route_specs()` 的已注册 handler，禁止 import `astrophoto.database.*`/`sqlalchemy`/`sqlite3` 或任何 `queries`/`writes` 模块（`:46-49` 由 `DOMAINS` 推导），并禁止调用 `.session()`（`:55-56`） | 改 `DOMAINS`（`:11` = `src/astrophoto/assets`、`src/astrophoto/equipment`）即可跟随目录；若 `queries`/`writes` 文件名消失，`:46-49` 的 `path.stem.rsplit("_",1)[-1]` 判据失效 |
| `:60` `test_business_modules_are_independent_of_aiohttp` | `DOMAINS` 下除 `routes.py` 外不得 import `aiohttp.` | 若把 aiohttp 引入非 `routes.py` 文件必须改名或放行；`routes.py` 这个文件名本身是判据（`:62`） |
| `:69` `test_domain_sql_mutations_are_in_writers` | 非 `*writes` 文件禁止 import `sqlalchemy.insert/update/delete`，禁止 `session.add/add_all/delete/merge/flush`（`:71-80`） | 合并 writes 到 service 会直接破门禁；需同时改判据 |
| `:84` `test_writes_use_the_callers_transaction` | `*writes.py` 内禁止调用 `.session()/.begin()/.begin_nested()/.commit()/.rollback()` | 同上，文件名是唯一判据 |
| `:93` `test_only_the_mcp_owned_task_index_uses_sqlite` | `src/astrophoto/mcp/**` 内只有 `runtime/task_origins.py` 可 import `sqlite3`/`sqlalchemy`（`:95,96` 硬编码） | MCP 收归后若该文件移动/删除，必须同步 `:96`；若 MCP 改为经业务层取任务来源，这条门禁的语义要重写 |
| `tests/packaging/test_api_inventory.py:15` `test_registered_http_definitions_match_inventory` | `http_inventory()` 与 `docs/api/inventory.json` 逐字段相等（含 `source` 路径） | **任何路由文件的路径变化都必须重跑 `scripts/api_inventory.py`**；否则 `source` 字段失配 |
| `:20` `test_siril_bundle_routes_are_listed_only_when_registered` | 注册前后路由集合与 inventory 的 `siril` 分组一致 | 不动 siril 则不涉及 |
| `:41` `test_http_schema_coverage_and_references` | 5 个业务分组的 127 条路由的 path/body/response 模型引用必须都落在 `http_schemas` 里 | 模型类改名/移动会改 `$ref` 的模块路径 |
| `:113` / `:137`（`test_rendered_reference_contains_every_inventory_entry`、`test_rendered_reference_is_stable_and_stays_out_of_docs`） | 渲染参考页覆盖全部 inventory 条目且不落进 `docs/` | 与 inventory 同源，随重生成 |
| `tests/packaging/test_api_inventory.py:84` `test_mcp_tool_names_and_input_schemas_match_inventory` | MCP 工具名与输入 Schema 必须与 inventory 的 `mcp.local`（59 条）一致 | **MCP 收归时直接受影响**：工具名、参数模型、`source` 路径三者任一变化都会红 |
| `tests/packaging/test_api_inventory.py:163` `test_every_mcp_tool_has_an_example_validated_against_its_schema` | 每个 MCP 工具都要有 `docs/api/mcp/examples.md` 示例并通过 schema 校验 | 删除/新增工具需同步示例页 |
| `tests/packaging/test_contents.py:20,29,33,48,113` | `.comfyignore`/`.gitignore` 生效；registry 不得含 `src/frontend/`、`tests/`、`.db`、`__pycache__`；必含 `src/__init__.py`、`src/astrophoto/mcp/server.py`、`mcp/skills/.../SKILL.md`；siril 只随包发 `.py`；安装后冒烟导入必须落在归档的 `src/` | 逐条对应 `release.py` 的白名单；改名即红 |
| `scripts/release.py:80-133`（被 `test_contents.py` 与 `release.py check` 共用） | 60+ 个 required 文件必须存在；`src/` 下只允许 `shipped_sources`；MCP 子树额外允许 `skills/*.md` | 移动任何被点名文件都要改这里 |
| `tests/packaging/test_document_navigation.py:19,49` | `docs/**`、`.agents/skills/**`、`active/**` 的 Markdown 链接与 `L<line>` 锚点必须可解析；feature log 必须含 6 个固定章节 | 文档内的 `src/...` 相对链接与 `docs/development.md#锚点` 改动都会红 |
| `tests/backend/test_error_catalog.py:9-13` | 扫描 `src/astrophoto`、`src/astrophoto_software` 下所有 `.py` 的 `StorageError("...")` 字面码必须已登记 | 目录改名会让 `rglob` 为空、检查永久通过（历史已发生过一次，见 `completed/refactor/2026-12-11_.../log.md:135`） |
| `tests/packaging/test_frontend_translation_keys.py`、`test_error_catalog_translations.py`、`test_node_inspector_contract.py` | 前端 i18n 目录、`src/astrophoto/host/mcp_runtime.py` 原文、`src/frontend/src/node_components/preview` | 动前端目录或 `mcp_runtime.py` 时红 |
| `tests/library_http_report.py:14,25`（`-p tests.library_http_report`） | 统计实际命中的路由数，声明路由未被覆盖即返回非 0 | 新增/改名路由会改分母；当前已知缺 1 条（`completed/refactor/2026-12-11_.../log.md:110`，`POST /catalog/calibration-candidates`） |
| `tests/conftest.py:3` + `tests/support/host_doubles.py` | 宿主替身与 `src` 路径注入；单一模块身份是 `isinstance(RouteSpec)` 与 monkeypatch 生效的前提 | 新增/移动包需要同步 `sys.path` 与替身清单 |

【事实】没有门禁保护的三条，恰好是本次最想改的三条：MCP 四层方向、`runtime → api` 反向依赖、MCP 是否直接调用业务层。原始记录已确认这一点（`2026-12-05_MCP分层依赖方向/log.md:23,33`；`docs/modules/mcp.md:25` 明写"唯一自动门禁是 SQLite 限制，其余导入边界靠评审"）。

---

## 5. 成本排序

排序口径：一次动作需要同步修改的文件数（源码 / 测试 / 文档 / 发行），取统计时点的实测数。

| 档 | 动作类型 | 波及面（实测依据） | 代表动作 |
| --- | --- | --- | --- |
| **A 最低** | 域内**同层**合并/删除无引用模块 | 该模块被 ≤1 个测试文件引用（137 个模块里 58 个属此类）；域内相对导入不改，外部只 import 域门面 | `assets/library/managed_paths.py`(25 行)、`equipment/rules.py`(19 行)、`host/events.py`(8 行)（`report-00:47-53` 已有清单） |
| **B 低** | 域内**升降层**移动或域内改名 | 打断该文件内全部相对导入；`equipment` 71 条、`assets` 272 条相对导入；触达测试文件 10–27 个 | `equipment/devices|trains` 压平（`report-00:95`）、`assets/groups` 并入 `library`（`:94`） |
| **C 中** | 改高耦合模块的位置或名字 | `core/errors` 44 个测试文件、`app` 33、`core/config` 22、`database/models` 19 | 合并 `core/errors.py` + `error_catalog.py`；改 `app.py` |
| **D 中高** | 改 HTTP 路由文件位置 | 18 个测试文件 + `docs/api/inventory.json` 189 个 `source` + `api_inventory.py` 重生成 + `test_api_inventory` | 合并 `assets/*/routes.py`、把 13 个 `routes.py` 收进更少的文件 |
| **E 高** | 改 `src/astrophoto/mcp/` 结构（本轮方向一） | 69 个源文件 4276 行（`api/` 20 文件 1502 行、`operations/` 16 文件 999 行、`tools/` 17 文件 806 行、`runtime/` 4 文件 526 行、`protocol/` 8 文件 218 行、`server.py` 87 行）；39 个测试文件（`tests/mcp` 31 + `integration` 6 + `packaging` 2）；81 处 `astrophoto.mcp.api` 字符串引用（其中 62 处在 `tests/mcp/domains`）；59 条 MCP 工具条目与 `docs/api/mcp/contracts.md`；`docs/architecture.md:48`、`docs/modules/mcp.md:25,68`、`SKILL.md:8,21` | 删除 `api/`+`operations/` 改为进程内服务调用 |
| **F 最高** | 改 `tests/` 归属、`src/` 顶层布局或 `siril/` 目录 | `release.py:82-133` 白名单 + `.comfyignore:14-21` + `pyproject.toml:56-67` + CI + `tests/packaging/*`（8 个）+ `docs/`(215 处) + 前端 14 个文件（若动 `siril/frontend`） | 测试进 `src/`、拆 `astrophoto_software`、移动 `siril/nodes` |

【推断】A/B 档可以一次做完且回归面小；E 档（MCP 深度整合）是本次目标里唯一"改一处、四处同时失效"的动作，必须在同一批里改 `src/astrophoto/mcp/**` + `tests/mcp/**` + `inventory.json` + `docs/modules/mcp.md` + `docs/architecture.md:48`，否则任何中间状态都会撞 H1/H3/H9。

【建议】把 E 拆成"先给 `runtime → api` 与 MCP→业务层调用建立最小接口（注入式，与 `equipment_get` 同形），再逐个域把 `mcp/api/<域>` + `mcp/operations/<域>` 的内容下沉到对应业务域的公开方法"，每下沉一个域就重跑一次 `tests/mcp/domains/<域>` 与 `tests/integration`，避免 31 个测试文件同时失效。

【建议】对于 D 档，先跑一次 `scripts/api_inventory.py` 建立"重生成即无差异"的基线，再动路由文件；否则无法区分是移动引起的失配还是原本就有的漂移。

---

## 6. 未覆盖

- 未统计 `benchmark/`、`.agents/skills/**` 中的源码路径引用（本任务范围为 `docs/`、`scripts/`、`tests/`、`src/frontend/`）。
- 未逐个打开 `tests/backend/` 的 42 个文件核对业务域归属，3.1 的域分布来自 import 折叠统计，不等于"该测试只测该域"。
- 未运行任何 pytest/ruff/前端检查，因此门禁清单的"断言内容"来自读代码，不是实测失败。
- 未评估 `siril` 内部结构（用户 2026-12-11 已明确只移动、重设计延后，`log.md:32`）。
- 统计时点有并行迁移，`tests/` 与 `src/astrophoto_software/siril/tests/` 的文件分布可能在报告交付后继续变化。

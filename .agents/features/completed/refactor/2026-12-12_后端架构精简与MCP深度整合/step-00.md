# Step 00 · 建立基线和迁移保护

- 依赖：无。工具：0（基线步）。
- 目标：在动手前把「现状」变成可核对的证据，并给后面九步装上不会空转的门禁。本步不改业务代码。
- 审计参照 `49e3b5ba`。实施时记录实际 HEAD 和工作树，含未跟踪计划文件、并行任务移动的记录和本步允许提交的路径。

## 1. 业务行为

本步对用户不可见：不新增、不修改、不删除任何工具或 HTTP 路由，不改变任何成功或失败结果。可观察的产物是维护者执行的命令输出与新增的门禁测试。

### 1.1 谁做什么

| 角色 | 操作 | 输入 | 期望结果 |
| --- | --- | --- | --- |
| 维护者 | 记录改动前真实基线 | 实施起始 HEAD | 与 §4.1 的历史观测核对差异 |
| 维护者 | 采集三条业务链及分页样本 | 见 §1.2 | 记录入口、参数、响应结构、错误码 |
| 维护者 | 运行边界检查及反例 | `tests/packaging/test_mcp_service_boundary.py` | 正例通过，反例测试断言检查器能精确指出违规位置，pytest 总体返回 0 |
| CI | 全量收集 | 六条 testpaths | 保留所有旧 nodeid 的行为，新增项与本次门禁清单一致 |

### 1.2 现状样本（必须记录）

在隔离实例用合成数据采集三条业务链和分页样本，保留脱敏样本、版本与复现方式，写入 `evidence/step-00-baseline.md`。不落真实路径、令牌或完整诊断包。

**样本 A · 设备按名（Step 01 的对照物）**

1. `POST /astrophoto/v1/equipment/resolve` body `{"name":"Camera"}`，记录状态、字段、嵌套形状与 `X-Request-ID`。先建立同名唯一的相机。
2. MCP `equipment_get(name="Camera")`（真实宿主，绑定同一实例）：结构化结果、与 A1 的字段差异。
3. 失败样本：`name="Missing"`、`name="   "`、`name="Camera\0"` 的错误码与文案前缀；库未打开时的 `INSTANCE_UNAVAILABLE` 文案。
4. 在 MCP 出站及 aiohttp 收件处计数，窗口只含本次工具调用。已绑定且命中本地服务时预计一次 `/status`、零次 `/equipment/resolve`。将本地不可用时旧的 HTTP 分支、实例不符和显式 HTTP 对照分开记录。日志可能省略安静请求，不能单独证明零调用。

**样本 B · 列表分页（Step 04 的对照物）**

1. `library_list` 首页与 `continue_with` 续页的结果形状、`next` 句柄语义、过期与跨实例拒绝的错误码。
2. 记录句柄绑定值的形式（`target = [base_url, instance_id]`），供 Step 01 核对 `binding()` 返回形状一致。

**样本 C、D · 导入与项目移动**

用隔离样本分别追踪 `library_import` 到 `StorageOperation` 持久化、`project_update_node` 到节点修订变更。记录逐文件调用次序、参数约束的声明处、事务与错误所有者。对照提交成功与提交前拒绝，保留原件和目标回读结果。未获写入真实库的授权时只用隔离集成环境，实机结果分开记录。

### 1.3 失败与恢复

| 场景 | 处理 |
| --- | --- |
| 基线数字与本文档不一致 | 先解释差异（并行 Feature 改动、平台差异、依赖版本），修订工具归属与本文档，再进入 Step 01 |
| 工作树有并行未提交改动 | 记录 `git status --short` 全量输出，标注归属；本步只暂存自己新增的文件 |
| 真实宿主不可用 | 先核对实例与环境，保留 BASE 和隔离集成样本。仅因外部条件无法采集真实样本且用户已授权延期时，按[验收分工](guide_prompt-implementation.md#当前分工)记录补验条件，用 BASE 对照补测。不得声称已完成真实等价验证 |
| 门禁反例未失败 | 门禁无效，停在本步修正判据，不允许进入 Step 01 |

## 2. 文件变化

### 2.1 新增

| 文件 | 内容 |
| --- | --- |
| `tests/packaging/test_mcp_service_boundary.py` | 工具全表、当前进度、静态边界及反例。按业务工具名核对，避免依赖本地未跟踪的 Markdown |
| `.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/evidence/step-00-baseline.md` | 基线实测值、样本 A–D、工作树状态、跳过原因、偏差说明 |

### 2.2 修改

| 文件 | From → To |
| --- | --- |
| `AGENTS.md` | 写清仅本 Feature 的 R7、R8。当前只有 `equipment_get` 存在直连试点，后续按已完成 Step 逐步放开。不得访问宿主私有实现或业务库。持久导航指向 `docs/modules/mcp.md` |
| `.agents/skills/mcp-develop/SKILL.md:8,12,21` | `:8` 的「MCP 不直接导入 `astrophoto`」改为「MCP 不导入业务实现模块，只消费宿主注入的共享入口」；`:12` 的接入步骤补注入路径；`:21` 的唯一条目改为适用范围与已迁移清单 |
| `.agents/skills/feature-lifespan/SKILL.md:72-73` | 在「实施与测试阶段」补一条 Feature 级例外：本 Feature 经用户确认（R7、R8）按 Step 独立闭环，每步完成实现、测试、独立审查与本地提交，仍以 Feature 末尾的整体复核收口 |
| `docs/modules/mcp.md` | 记录当前试点、允许范围、保留现有章节锚点。Step 01 切换时改名并检查 `docs/development.md` 等全部入链 |
| `.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/log.md` | 记录基线、门禁、规则同步与偏差 |

### 2.3 删除

无。

### 2.4 不修改

保持现有业务源码、配置和既有用例不动。若发现旧事务检查已空转，本步在新增边界测试中补齐等效保护。

## 3. 函数设计

本步唯一新增代码是门禁测试文件。以下函数均为**提案**，名称在实施时可微调，判据不可放宽。

### 3.1 `tests/packaging/test_mcp_service_boundary.py`

| 函数 | 签名 | 用途与内部顺序 |
| --- | --- | --- |
| `_python_files` | `() -> list[Path]` | 返回 `src/astrophoto/mcp` 下全部 `*.py`，跳过 `__pycache__` |
| `_imported_modules` | `(path: Path) -> set[str]` | AST 解析别名、相对导入和 `from astrophoto import assets` 等形式。跟踪包内再导出，动态路径以真实调用时的传输拦截补证 |
| `BUSINESS_PACKAGES` | 常量 | `{"astrophoto.assets", "astrophoto.equipment", "astrophoto.database", "astrophoto.storage", "astrophoto.workflow", "astrophoto.nodes", "astrophoto.host.bootstrap", "astrophoto.storage.runtime"}` |
| `ALLOWED_MCP_IMPORTS` | 常量 | MCP 自身包与明确使用的公共错误值类型。复用纯输入别名必须逐符号说明边界且模块导入无副作用。禁止引入宿主装配和服务实现 |
| `TOOL_STEP` / `MIGRATED` | 常量与派生集合 | 59 个业务名逐个登记负责步骤，当前进度由最后交付 Step 决定。00 为空，01 起累加，不能按实际命中反推期望值 |
| `_tool_source` | `(name: str)` | 从 `scripts/api_inventory.py` 同源的真实本地注册和 `source` 定位工具，含嵌套注册闭包。未定位和重复注册都失败 |
| `test_mcp_does_not_import_business_implementations` | `()` | 检查 1：任一 MCP 文件的导入不得命中 `BUSINESS_PACKAGES` 前缀；命中 `ALLOWED_MCP_IMPORTS` 以外的新增 `astrophoto.*` 导入时报错并打印文件与行号 |
| `test_migrated_tools_do_not_hold_http_clients` | `()` | 从已迁移工具的入口追踪客户端构造与传参，禁止持有旧 HTTP 客户端。对共用模块按具体调用者区分。每步另在运行时拦截对本扩展的 HTTP 自调用，含失败、分页和重试 |
| `test_mcp_does_not_manage_leases_or_threads` | `()` | 检查存储租约、数据库访问及线程池调用，识别别名和 `loop.run_in_executor`。00–04 仅允许 `mcp/runtime/task_origins.py` 现有 SQLite 和两次 `to_thread`，05 连同原门禁豁免一起删除 |
| `test_migrated_registry_matches_tool_count` | `()` | 真实注册业务名集合 = `inventory.mcp.local` 展平集合 = `TOOL_STEP` 全表。单独比较发现入口 4 个、累计迁移集合与未迁移差集，禁止以数量或子集代替集合相等 |
| `test_the_gates_reject_a_violation` | 参数组 | 检查器接收测试源或临时路径。失败须命中预期规则，不能靠语法错误或文件缺失通过 |

判据原则：从**实际源码与频道**取证，不硬编码行号；行号只用于报错信息。

## 4. 测试脚本与业务目标

### 4.1 基线命令与预期

| 项目 | 命令 | 预期（规划值） |
| --- | --- | --- |
| 后端文件 | `(git ls-files -- "src/astrophoto/*.py" \| Measure-Object).Count` | 252，另查未跟踪新增文件 |
| 工具及路由 | `uv run python -m scripts.api_inventory --output .artifact/mcp-integration/inventory.json` | 先创建输出目录。逐组对照受控快照，59 个业务工具、4 个入口、127 条公开路由 |
| 测试范围 | `uv run pytest --collect-only -q` | [矩阵](test-matrix.md)列六棵收集树。审计参照为 170 文件、1078 个定义、1643 个收集项 |
| 工厂引用 | `rg -o 'create_server\(' tests -g '*.py'`，再查 `create_http_app\(` | 文本 69 / 4，逐处区分嵌入脚本、间接调用和真实构造 |
| 旧 API 消费者 | `rg -l 'astrophoto\.mcp\.api' tests -g '*.py'` | 22 个文件，另查相对导入、补丁路径和装配 |
| 全量运行 | `uv run pytest -v -rs --junitxml=.artifact/mcp-integration/before.xml` | 先采基线再加门禁，保留收集、跳过和回执。历史 1584 通过、59 跳过，不作为硬编码目标 |

未执行不得填「通过」。执行结果与上表不一致时按 §1.3 处理。

### 4.2 门禁测试

| 用例 | 业务目标 | 断言 |
| --- | --- | --- |
| `test_mcp_does_not_import_business_implementations` | MCP 不越过注入边界 | 违规时给出 `文件:行 → 模块`；当前实现应为 0 违规（`mcp/operations/equipment/records.py:5` 已导入 `core.errors`，在允许清单内） |
| `test_migrated_tools_do_not_hold_http_clients` | 识别隐式回退 | 00 用合成的已迁移工具走嵌套 HTTP 客户端作反例。01 起对真实迁移入口断流，并验证无服务拒绝与旧域仍能工作 |
| `test_mcp_does_not_manage_leases_or_threads` | 租约与线程单点 | 00–04 明示原索引例外，新增无关调用必须失败。另验实际写模块非空、事务由服务持有 |
| `test_migrated_registry_matches_tool_count` | 工具集合完整 | 漏一增一、只改工具名、重复归属均失败 |
| `test_the_gates_reject_a_violation::imports` | 反例：合成一个导入 `astrophoto.storage.runtime` 的临时模块 → 检查 1 报错 | 用 `tmp_path` 写临时文件，检查函数接受路径参数以便注入；不得因为扫描空目录而通过 |
| `…::empty_package` | 反例：把扫描根指向空目录 → 必须失败（防止「模块为空」空转） | 断言扫描到的文件数 > 0 |
| `…::missing_tool` | 反例：`MIGRATED` 中加入不存在的工具名 → 检查 4 报错 | 断言报错文案含该名字 |
| `…::session_commit` | 反例：合成一个在工具体内 `with db.session(transaction="write")` 的片段 → 检查 3 报错 | 断言命中 `db.session(` |

补反例组：漏掉真实工具、间接重导出、改名后写模块漏扫、写函数自行 `session.commit()`、迁移链经间接客户端回退。反例函数捕获检查器错误并断言原因。四类检查都要覆盖空扫描，禁止把失败的 pytest 命令当验收成功。

## 5. 独立交付

### 5.1 实施顺序

1. `git rev-parse HEAD`、`git status --short` 留档。
2. 按 §4.1 采集基线（含真实宿主可用的部分），写入 `evidence/step-00-baseline.md`。
3. 写门禁与反例，分别验证“现状允许”和“违规能被发现”，记录新 nodeid。
4. 同步 `AGENTS.md`、`mcp-develop/SKILL.md`、`feature-lifespan/SKILL.md`、`docs/modules/mcp.md` 的最小改动。
5. 更新 `log.md` 的当前状态、影响文件、关键变化。
6. 按 5.2 验证，按 5.3 审查，按 5.5 提交。

### 5.2 验证命令

同时遵循[统一闭环](plan-01-delivery-steps.md#每个-step-的交付条件)，完成独立审查、复核后再提交。

```sh
uv run pytest tests/packaging/test_mcp_service_boundary.py -q
uv run ruff check src tests scripts __init__.py
uv run pytest -q
```

先对照同一环境的 before/after，新增门禁会增加文件数和收集数。不得拿文件总数与用例总数比较。执行[矩阵完整命令](test-matrix.md#1-全量收集范围)。

### 5.3 独立审查重点

- 逐项检查空扫描、别名、改名、间接客户端、提交越权和工具增删，确认检测到了具体违规。
- `AGENTS.md` 的改写是否把许可写成了「已完成迁移」，或扩大了 R8 的范围（只允许公开业务服务，不允许访问业务库/宿主私有实现）。
- `feature-lifespan/SKILL.md` 的例外是否被写成全局规则（必须限定在本 Feature）。
- 基线数字是否来自实测而非本文档抄写。

### 5.4 停止条件与回退

- 停止：门禁反例未失败；基线数字无法解释；`AGENTS.md` 改写引入与 R8 不一致的许可。
- 回退：本步不改业务代码，回退只需还原文档与删除新增测试文件。

### 5.5 提交

- 消息：`Add the MCP direct-service baseline and gates`
- 提交前检查 Git 索引快照可独立解析 Feature 链接。当前计划目录及其他 Feature 尚有未跟踪文件，不能把本机可见视为已入库。按明确授权逐文件纳入本计划及必要证据。若引用未归属的并行文档，改为文字路径或等待对应提交，禁止代交。只暂存 §2 列出的本步文件，不批量暂存目录。
- 不夹带：`tests/support/`、`src/astrophoto_software/**`、`docs/README.md` 等并行改动。

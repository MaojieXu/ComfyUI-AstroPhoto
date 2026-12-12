# 报告 02：comfy-mcp 薄壳靠什么不偏离后端

- 探查方式：只读命令（`ls`、`find`、`wc`、`rg`、`sed`、`git log`）。未修改任何文件。
- 路径约定：`R/` = `reference/comfy-mcp/`（仓库内参考实现）；其余路径相对 AstroPhoto 仓库根。
- 结论依据：`R/` 为 comfy-mcp 上游源码，AstroPhoto 现状为同仓代码；两者都在本机磁盘上可直接核对。

## 1) 事实与证据

### 1.1 薄壳的骨架：能力全部收敛到一个 spawn 点

| 层 | 机制 | 证据 |
|---|---|---|
| 唯一出口 | 所有工具最终走 `_run_comfy_raw` → `subprocess.Popen([COMFY_BIN, "--json", "--where", "local", *args])` | `R/src/comfy_mcp/server.py:1505-1618` |
| 结果解包 | `_run_comfy` 取 envelope 的 `data` 原样返回；`plain_ok` 只对三个无 envelope 的动词放宽 | `R/src/comfy_mcp/server.py:1619-1662` |
| 需要 envelope 本身的两个例外 | `server_info`（读 `schema`）、`_run_comfy_with_changed`（读 `changed`） | `R/src/comfy_mcp/server.py:1663-1698` |
| 流式第二路径 | `_run_comfy_streaming`（`--json-stream` NDJSON）共用同一 `_unwrap_envelope` | `R/src/comfy_mcp/server.py:2968`, `R/src/comfy_mcp/server.py:2009-2036` |
| 传输禁令 | 核心代码不导入 `httpx`/`requests`/`aiohttp`；唯一的 `urllib` 用法是 `urllib.parse` | `R/src/comfy_mcp/server.py:87`, `R/src/comfy_mcp/target.py:28` |
| 规模 | `server.py` 14810 行 / 42 个工具；11 个 leaf 模块合计 5652 行 | `wc -l R/src/comfy_mcp/*.py`；42 来自 `R/tests/test_tool_annotations.py:25-68` |

关键事实：**"薄"指每个工具不实现业务，不指代码少。** 42 个工具共用 14810 行 wrapper 核心与 5652 行 leaf 模块，其中没有任何行在做 comfy-cli 的业务判断。

### 1.2 错误映射：三段式降级 + 一个 ToolError 基类

| 段 | 触发条件 | 产出 | 证据 |
|---|---|---|---|
| 1. 无 envelope | CLI 未输出 `type==envelope` | 先判 TCC 拒权、detached HEAD 两个可识别原因，否则 `stdout`/`stderr` 双流尾部拼接；`no_envelope=True` | `R/src/comfy_mcp/server.py:2037-2146` |
| 2. schema 不兼容 | 声明了 `schema` 但 major ≠ 1，或声明了无法解析的 `schema` | 直接拒绝，不采信其 `error` 内容 | `R/src/comfy_mcp/server.py:2147-2160` |
| 3. error envelope | `ok=false` | 取 `error.code`/`message`/`hint`/`details`，逐字段 scrub 后 cap 500 字符 | `R/src/comfy_mcp/server.py:2161-2220`, `R/src/comfy_mcp/errors.py:229-257` |

| 错误对象契约 | 说明 | 证据 |
|---|---|---|
| `ComfyCliError(ToolError, RuntimeError)` | 继承 SDK 的 `ToolError` 是**唯一**让错误文本到达客户端的机制；SDK 2.x 把非 ToolError 当崩溃，文本留在服务端 | `R/src/comfy_mcp/errors.py:31-95`（该 docstring 记录了一次真实故障：整片错误面在两个版本间全部变暗） |
| `code` | envelope 的结构化错误码，供调用方按码分支而不是匹配字符串 | `R/src/comfy_mcp/errors.py:56-62` |
| `no_envelope` | 强于 `code is None` 的"CLI 没报告"信号 | `R/src/comfy_mcp/errors.py:63-68` |
| `returncode` / `timed_out` / `data` | 区分"参数被拒"与"执行中失败"、"我们的超时"与"CLI 出错"、以及"负判定但带结构化答案"（`comfy validate`） | `R/src/comfy_mcp/errors.py:70-94` |
| 输出侧统一包装 | `_object_payload` 保证 `-> dict` 工具的返回值满足自身 `outputSchema`，避免"已花钱的调用"因返回值校验失败变成可重试错误 | `R/src/comfy_mcp/server.py:225-254` |

### 1.3 参数校验：只拒绝"物理上到不了后端"的输入

| 关注点 | 处理方式 | 证据 |
|---|---|---|
| 校验归属 | 工具签名的 pydantic 模型由 SDK 校验；wrapper 不重复做业务校验 | `R/src/comfy_mcp/params.py:224-279` |
| NUL | argv 无法承载，直接拒绝（`Popen` 会抛裸 `ValueError`） | `R/src/comfy_mcp/argv.py:63-79` |
| 前导 `-` | 会被 CLI 读成选项，拒绝 | `R/src/comfy_mcp/argv.py:80-206` |
| 参数名含 `=`/空白 | `comfy generate` 在首个 `=` 处切分，会被偷换层级为运行级 flag | `R/src/comfy_mcp/params.py:80-110` |
| 长度上限 | 单 argv 项 128 KiB（`MAX_ARG_STRLEN`）等内核/OS 限制，不是口味判断 | `R/src/comfy_mcp/argv.py:207-251`, `R/src/comfy_mcp/params.py:386` |
| 路径/ID/端口/版本/节点名 | 每种入参一个专属守卫，而不是通用校验器 | `R/src/comfy_mcp/argv.py:292,356,395,490,584,688,819,918,1179` |
| 超时 | `NaN`/非正数拒绝、`inf` 截到上限 | `R/src/comfy_mcp/argv.py:36-61` |
| 明确不校验的部分 | `comfy generate` 的模型参数名与类型完全交给后端 schema；`params.py` 只做拼写转换 | `R/src/comfy_mcp/params.py:111-140` |
| 预检的克制 | `vary_workflow` 的 slot 预检用**与 CLI 完全相同的解析**（`json.loads` + 必须是 list），且对"解析器自身限制"（递归深度、整数位数、超长）主动弃权，只拒绝 CLI 也会拒绝的输入 | `R/src/comfy_mcp/params.py:389-505` |

### 1.4 版本协商：两层，只有一层是强制的

| 层 | 是否强制 | 行为 | 证据 |
|---|---|---|---|
| envelope major | **强制** | `ENVELOPE_SCHEMA_MAJOR = 1`；无 `schema` 视为兼容（旧版 CLI），声明但不可解析或 major 不同一律拒绝 | `R/src/comfy_mcp/server.py:269`, `R/src/comfy_mcp/server.py:2147-2160` |
| CLI 版本 floor | 可选（`COMFY_CLI_MIN_VERSION`） | 默认不设：因为 envelope major 才是承载契约的闸门，CLI 版本号不是 pip 可钉的依赖 | `R/src/comfy_mcp/server.py:271-278` |
| 探测 | 一次 `comfy --version`，加锁 + 记忆化 + 失败不 latch | `R/src/comfy_mcp/server.py:518-633` |
| 报告 | `server_info` 返回 `compatibility` 块（`comfy_cli_version` / `min_comfy_cli_version` / `envelope_schema_major` / `warnings`） | `R/src/comfy_mcp/server.py:3447-3480` |
| 失败方向 | 版本不可读一律 fail OPEN（"无法判定"而非"版本过旧"）；仅当**已探测到**低于配置下限才 raise | `R/src/comfy_mcp/server.py:145-200`, `R/src/comfy_mcp/server.py:3447-3462` |
| 逐动词 floor | 内置 floor 1.14.0，另有 5 个逐动词常量（watch/billing/slot-filter/runnable/models-host） | `R/src/comfy_mcp/server.py:487-488`, `R/tests/test_compat.py:1009-1063` |

### 1.5 契约测试：两轨，且只有一轨能发现上游漂移

| 轨 | 覆盖 | 频率 | 证据 |
|---|---|---|---|
| 单测（mock 全部 spawn） | argv 字节、env、timeout、envelope 解析、错误文本 | 每次 PR，py3.10 + py3.14 | `R/tests/conftest.py:1-60`, `R/.github/workflows/ci.yml:1-60` |
| 真实二进制契约 | `comfy env` / `templates ls` / `project init+status` / `cloud status --help` / 两个 `--help` flag 存在性 | **每周 cron，不是 PR 门禁**（失败意味着 CLI 变了，本仓 PR 无法造成也无法修） | `R/tests/contract/test_cli_contract.py:1-156`, `R/.github/workflows/cli-contract.yml:1-44` |
| envelope 契约单测 | 匹配 major 通过、无 schema 通过、`envelope/2` 拒绝、声明但不可解析拒绝、错误 envelope 的坏 schema 仍按 schema 报错 | 每次 PR | `R/tests/test_compat.py:27-94` |
| SDK 面盲区 | 手写 fake 与真实 SDK 签名对拍，防止 SDK 升版后假的对象一直绿 | 每次 PR | `R/tests/test_sdk_conformance.py:1-16` |
| 规模 | 1740 个 `def test_`；`conftest.py` 1039 行 | — | `rg -c "^def test_" R/tests` |

### 1.6 tool 描述与 annotations 的维护方式

| 机制 | 做法 | 证据 |
|---|---|---|
| annotations | 每个 `@mcp.tool()` 手写四个 hint + 可选 `title`；无 `annotations` 即测试失败 | `R/src/comfy_mcp/server.py:3555-3561`, `R/tests/test_tool_annotations.py:79-87` |
| 分类表 | 42 行 name→四元组表，与已注册工具集**强制一致**；另有"readOnly 必不 destructive"的不变式 | `R/tests/test_tool_annotations.py:25-68, 89-131` |
| 描述 | docstring 即工具描述（无独立描述字段），因此有**token 预算测试**（`download` ≤255、`nodes` ≤500） | `R/tests/test_downloads.py:2651-2686`, `R/tests/test_discovery.py:1471-1508` |
| 描述一致性 | 单测把 docstring 里的事实（覆盖边界、别名数量、升级命令）钉住，改实现不改文档会红 | `R/tests/test_emit_partner_workflow.py:468-500`, `R/tests/test_routing_instructions.py:384-392` |
| 版本散文漂移 | 扫 `server.py`/`target.py`/`README.md` 的原文与渲染字符串，禁止"某个版本之前不支持"式对冲表述，只许点名"从哪个版本开始有" | `R/tests/test_compat.py:1009-1063` |

### 1.7 AstroPhoto 侧现状对照（决定了成本）

| 要素 | comfy-mcp | AstroPhoto MCP 现状 | 证据 |
|---|---|---|---|
| 传输 | 子进程 argv/stdout | HTTP 客户端（`HTTPSession` + 各域 `API` 类） | `mcp/src/astrophoto_mcp/api/http.py`（203 行）, `mcp/src/astrophoto_mcp/server.py:62-72` |
| 后端契约 | envelope/1 + `data` 自由形状 | aiohttp route + 每路由 typed `RouteSpec`（pydantic 输入/输出模型）；URL 前缀 `/astrophoto/v1` | `astrophoto/api/contract.py:1-45`, `astrophoto/api/routes.py:19-21` |
| 错误类型 | `ComfyCliError(ToolError)` + 5 个结构字段 | `HostResponseError(ToolError)` + `status`/`code`/`fields`/`request_id`/`evidence`；域级映射在 `api/library/errors.py` | `mcp/src/astrophoto_mcp/api/errors.py:35-46`, `mcp/src/astrophoto_mcp/api/library/errors.py:1-58` |
| 字段边界 | scrub + 500 cap | `safe_fields` 限 12 项、键值各 ≤40 字符、字符白名单 | `mcp/src/astrophoto_mcp/api/errors.py:18-32` |
| 版本协商 | envelope major 强制 | **缺失**：只有 URL 前缀 `v1`，无 per-response schema 标记，无兼容性报告 | `astrophoto/api/routes.py:21`；`rg "api_version\|schema_version" mcp/src` 无匹配 |
| 契约测试 | 真实二进制 cron + 单测 mock spawn | 3595 行 MCP 测试，按域/协议/runtime 组织；未见对真实宿主 HTTP 的契约轨 | `mcp/tests/**`（`find` 结果） |
| 边界约束 | 无 HTTP 客户端（架构规则） | `test_mcp_sources_do_not_import_extension_or_business_modules` 强制 MCP 不导入 `astrophoto`/`extension` | `tests/packaging/test_mcp_boundary.py:22-33` |
| 规模 | wrapper 20465 行 / 42 工具 | `mcp/src` 4244 行 + `mcp/tests` 3595 行 | `wc -l` |

## 2) 对本需求的直接含义

### 2.1 薄壳的正确性不来自"少写代码"，来自五层边界

comfy-mcp 的薄壳可拆成五层，每层都能在 AstroPhoto 找到对应物或缺口：

| 层 | 作用 | comfy-mcp 实现量 | AstroPhoto 对应物 | 缺口 |
|---|---|---|---|---|
| L0 唯一调用点 | 所有能力经同一函数进出，行为可集中修改 | `_run_comfy_raw`+`_run_comfy` ≈ 190 行 | `api/http.py` + 各域 client（≈1500 行） | 无缺口 |
| L1 错误映射 | 把下游失败变成带结构字段的 `ToolError` | `errors.py` 257 行 + `_unwrap_envelope` 220 行 | `api/errors.py` 129 行 + `api/library/errors.py` 58 行 | 无 `no_envelope`/`timed_out`/`returncode` 等价字段；超时与网络失败只靠消息前缀判定（`api/errors.py:66-70`） |
| L2 参数边界 | 只拒绝物理不可达的输入 | `argv.py` 1293 行 + `params.py` 505 行 | pydantic 模型（`api/contracts.py` 25 行 + 各域 models） | **弱**：无 NUL/前导 `-`/`=`/长度上限的入参守卫；`argv.py` 的 1293 行是为 argv 形态付的税，AstroPhoto 走 JSON 时可以大幅缩减，但"缩减到什么程度仍需逐项判定" |
| L3 版本协商 | 拒绝形状不兼容的下游 | `ENVELOPE_SCHEMA_MAJOR` + floor + `compatibility` 块 ≈ 200 行 | 仅 URL 前缀 `v1` | **无**。响应形状漂移会静默misread，这正是 comfy-mcp 用强制闸门挡住的失败模式（`server.py:2147-2160`） |
| L4 契约测试 | 区分"本仓坏了"与"上游变了" | `tests/contract` 156 行 + 每周 cron | 无对应轨 | **无**。单测全 mock 时无法发现后端形状漂移 |
| L5 元数据 | annotations 表 + docstring 预算 + 描述一致性 | 表 44 行 + 5 类测试 | 部分：`discovery.py` 分类披露 + skills | **弱**：无 annotations 强制测试，无描述预算测试 |

### 2.2 直连与薄包装是两件独立的事

- "薄包装"约束的是**每个工具不写业务**，与传输方式无关。comfy-mcp 是薄包装但走子进程；AstroPhoto MCP 现在也是薄包装（工具只调 HTTP client），只是传输是 HTTP。
- "直连"改变的是 L0 的实现（`HTTPSession` → 进程内函数调用），**不减少** L1/L2/L3/L5 的必要性，并新增一条约束：HTTP 边界天然强制序列化，进程内直连会让异常类型、ORM 对象、事务状态直接抵达 MCP 层，需要在 L1 补"只允许 `ToolError` + 结构字段越过边界"的等价约束。
- 因此 R2 的两个选项成本不同但都成立；真正的分水岭是 **L3/L4 是否补齐**，而不是直连与否。

### 2.3 若只做薄包装，最少需要四层才能"保证不偏离"

按 comfy-mcp 的实际实现折算（不含 mock 测试体量）：

| 序号 | 层 | 最小实现 | 估算量级 | 为什么不能省 |
|---|---|---|---|---|
| 1 | L0 唯一调用点 | 一个 `_call(operation, params)` + 一处异常收敛 | 50-150 行 | 否则每个工具各自处理失败，错误面无法统一 |
| 2 | L1 错误映射 | `ToolError` 派生 + 结构化字段（code/status/retriable/provenance）+ scrub/cap | 100-250 行 | SDK 只转发 `ToolError` 文本，其他异常对模型不可见（`R/src/comfy_mcp/errors.py:35-44` 的故障记录） |
| 3 | L3 版本协商 | 后端响应带 schema major、MCP 侧声明所支持的 major、不兼容即拒绝、`status` 工具报告兼容性 | 50-150 行（后端 + MCP 两侧） | 没有它，后端改字段 = 静默错值，而非清晰报错 |
| 4 | L4 契约测试 | 一条对真实后端的契约轨（每周或手动），覆盖每类响应的关键字段 | 100-200 行 + CI 配置 | 单测全 mock 时，唯一能发现"后端变了"的手段 |
| 5 | L5 元数据 | annotations 表 + "新工具必须有 annotations"测试 + 描述预算 | 50-120 行 | 无 annotations 时宿主按规范默认值反复确认只读工具 |

L2 的规模取决于传输：走 HTTP/JSON 时不需要 `argv.py` 那 1293 行（NUL、前导 `-`、单 argv 长度上限都不再适用），但需要替代品——路径穿越、ID 形状、分页上限、结构化值大小上限。`argv.py` 逐条对照即可，不必照搬。

## 3) 代价、风险与前置条件

| 项 | 代价 | 风险 | 前置条件 |
|---|---|---|---|
| 补 L3 | 需改后端：响应加 schema major（或复用 `RouteSpec` 的 typed output 加显式版本号） | 版本号一旦发出就不能随意改；`/astrophoto/v1` 前缀是"传输版本"，不是"响应形状版本" | 先确认后端是否已有等价物（见 4） |
| 补 L4 | 需要可启动的真实宿主或可复现的响应快照；CI 需一条独立轨 | 真实宿主轨若进 PR 门禁，会把"后端变了"变成阻塞 PR 的红灯（comfy-mcp 明确把它移出 PR 门禁，`R/.github/workflows/cli-contract.yml:5-8`） | 决定契约轨的触发方式与责任人 |
| 直连 | 需在 L1 补"边界只允许 ToolError"的约束；需处理事务/会话生命周期归属 | HTTP 边界消失后，未提交事务、懒加载对象、连接对象可能越过 MCP 边界；`test_mcp_boundary.py` 的授权范围要写清 | 用户明确授权推翻 `tests/packaging/test_mcp_boundary.py:22-33`（Feature log 已记为"待定"） |
| 两套并存 | R2 允许"直连 + 保留 HTTP"，但同一能力两条路径会产生两份错误映射与两份契约断言 | comfy-mcp 的教训：`search_models` 的版本回退分支是它最复杂的路径之一（`server.py:1518-1548`, `_MIN_MODELS_HOST_COMFY_CLI_STR`）；双轨并存等于长期维护两套失败面 | 明确哪些能力走哪条路径，并禁止同一能力双写 |
| 元数据 | annotations 与描述预算需要人工判断，测试只能防"漏"不能防"错" | 分类错误的 annotations 会让宿主对只读工具反复确认（MCP 规范默认 destructive/open-world） | 与 `docs/modules` 现有工具清单对齐 |
| 成本对比 | comfy-mcp 为 42 个透传工具付了 20465 行 wrapper + 1740 个测试 | 其中大部分是 `argv.py`（1293 行 CLI 形态税）与 `clitext.py`（1020 行人类输出解析），AstroPhoto 走结构化 JSON 时**不应照搬** | 逐项对照后再估，不能按行数比例套用 |

## 4) 未核实事项

1. 后端是否已存在响应形状版本标记：`astrophoto/api/contract.py` 的 `RouteSpec` 是否携带 schema 版本字段，本次只读到前 45 行与 `routes.py` 的 `/astrophoto/v1` 前缀，**未逐个 RouteSpec 核实**。
2. AstroPhoto MCP 现有 4244 行中，"业务判断"与"协议适配"的占比未逐文件审计，因此 L2/L5 的实际缺口大小是估算。
3. 是否存在对真实宿主 HTTP 的契约测试轨：`find mcp/tests` 只看到域/协议/runtime 目录，未打开每个文件确认是否有真实宿主用例（`tests/integration` 的运行范围未核实）。
4. `mcp/src/astrophoto_mcp/api/status.py`（119 行）是否已承担"兼容性报告"角色，未读全文。
5. comfy-mcp 的 annotations 表是否与 42 个工具一一对应已由 `test_expected_table_matches_registered_tools` 保证，但该测试本次未执行（避免安装依赖）。
6. 1740 个 `def test_` 为文本计数，含参数化函数的单个定义，实际用例数更高；comfy-mcp 测试套件的真实运行耗时未测。
7. AstroPhoto 若新增 `src/` 布局，`R/` 参考仓库与本仓的相对路径（`reference/comfy-mcp`）是否保留，未在 Feature 记录中找到结论。
8. `astrophoto/api/dispatch.py`（498 行）是否已经承担部分"错误 → 响应"映射（等价于 `_unwrap_envelope`），未读。

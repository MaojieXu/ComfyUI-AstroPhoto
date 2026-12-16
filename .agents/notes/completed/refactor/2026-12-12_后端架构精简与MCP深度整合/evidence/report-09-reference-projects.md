# report-09：reference/ 成熟项目组织方式调研

- 状态：只读调研，未修改 `reference/`、`src/`、`tests/`、`docs/` 任何文件。
- 范围：`reference/` 下 5 个项目（`comfy-cli`、`comfy-mcp`、`ComfyUI_frontend`、`deepseek-harness`、`pi`），约 944MB，已被 `.gitignore:103` 忽略。
- 标注：【事实】= 可直接由 path:line 或命令输出复现；【推断】= 由事实推出的判断；【建议】= 对本项目（AstroPhoto）的处置意见。
- 统计口径：`find <pkg> -name '*.py' -o -name '*.ts'` 排除测试文件（`*.test.ts`/`*.spec.ts`/`test_*.py`）、`node_modules/`、`dist/`，用 `wc -l` 取行数分布。行数只作为规模线索，不作为拆分依据（与 log.md 约束 C6 一致）。

---

## 0. 结论摘要

1. 【事实】`comfy-mcp` 被称为「薄协议层」不是因为它文件多，而是因为它**零业务判定**：13 个模块承载 42 个工具，其中 `server.py` 单文件 14810 行，11 个叶子模块全部是"为透传服务的机制"（argv 守卫、文本解析、信封解包、目标解析）。【事实】见 `reference/comfy-mcp/AGENTS.md:128-134`、`reference/comfy-mcp/src/comfy_mcp/server.py:14810` 行总长。
2. 【事实】四个参考项目共同点：**目录/包 = 职责边界，文件 = 一个机制**。`comfy-cli`「一个命令组一个子包」（`comfy_cli/command/deploy_*.py` 19 个文件承载一个 deploy 能力），`ComfyUI_frontend`「一个 service 一个文件」（`src/services/README.md` 列 18 个 service，全部 `xxxService.ts`），`deepseek-harness`「一个能力一个包，包内 4 个文件」（435 个叶子包，中位 4 个源文件），`pi`「一个机制一个文件」（`packages/mcp/src` 的 `transport`/`protocol`/`oauth` 分目录）。
3. 【事实】Python 参考的模块中位行数远高于本项目：`comfy-cli` 322 行（184 个非 init 模块），`comfy-mcp` 360 行（12 个）。本项目 `src/astrophoto` 非 init 模块中位 81 行（216 个）。【事实】<40 行的模块占比：本项目 49/216 = 22.7%，`comfy-cli` 7/184 = 3.8%。【推断】本项目的模块被切得比两个 Python 参考细一个量级，且细粒度没有换来对应收益（见第 4.2 节）。
4. 【事实】「一个业务一个包」只在需要独立版本/依赖/构建/发布时出现：`deepseek-harness` 走 pnpm workspace 435 个叶子包 + Cordis 插件容器，`pi` 12 个包各自 `package.json` + `CHANGELOG.md`（`reference/pi/AGENTS.md:141`），`ComfyUI_frontend` 13 个包各自 `package.json`。本项目单进程、单发布物（ComfyUI 扩展），不具备包的独立发布诉求。【建议】不引入多包结构，只在 `src/astrophoto/` 内用"目录 = 职责、文件 = 完整业务"的粒度收敛。

---

## 1. comfy-mcp 剖析

### 1.1 目录与文件规模【事实】

源码 13 个文件、20465 行（含 `__init__.py` 3 行）；测试 47 个扁平 `tests/test_*.py` + 2 个分层目录。

| 文件 | 行数 | 角色 |
|---|---|---|
| `src/comfy_mcp/server.py` | 14810 | MCP 协议面 + 全部 42 个 `@mcp.tool()` + `_run_comfy` 唯一出站口 |
| `src/comfy_mcp/argv.py` | 1293 | 参数注入 / OS 限制守卫 |
| `src/comfy_mcp/target.py` | 1040 | 远程目标解析与来源标注 |
| `src/comfy_mcp/clitext.py` | 1020 | 无信封命令的人类可读输出解析 |
| `src/comfy_mcp/params.py` | 505 | params/slots 到 argv 的编组 |
| `src/comfy_mcp/failure_log.py` | 478 | 可选失败日志 + URL 脱敏 |
| `src/comfy_mcp/output_viewer.py` | 360 | MCP Apps 内联输出视图（唯一额外协议面） |
| `src/comfy_mcp/instructions.py` | 267 | 握手 instructions 文本 |
| `src/comfy_mcp/errors.py` | 257 | `ComfyCliError` + 错误细节渲染 |
| `src/comfy_mcp/cli.py` | 191 | 人用 `comfy-mcp --help/--version` |
| `src/comfy_mcp/tcc.py` | 147 | macOS 受保护目录检测 |
| `src/comfy_mcp/textutil.py` | 94 | 纯文本工具 |
| `src/comfy_mcp/__init__.py` | 3 | — |

非 init 模块行数分布：n=12，中位 360，最小 94，最大 14810（`wc -l src/comfy_mcp/*.py`）。**没有任何模块小于 90 行。**

### 1.2 四层职责如何划分【事实】

| 层 | 归属 | 证据 |
|---|---|---|
| **MCP 协议** | `server.py` 的 `mcp = MCPServer(...)`、42 个 `@mcp.tool(...)` 装饰器（annotations/title）、elicitation 确认门、`subprocess` 生命周期与流式进度 | `server.py:165`（`MCPServer(` 装配）、`server.py:3555`（首个 `@mcp.tool(`）、`server.py:174`（`_ElicitationInputRequired`）、`server.py:2359`（`_StreamProgress`） |
| **目标发现** | 只做「读环境变量 + 唯一一处同机 Desktop 端口锁兜底」；真正的目标发现交给引擎的 `comfy discover` / `comfy which` | `target.py:369` `_comfy_target`、`target.py:528` `_forward_target`、`target.py:557` `_with_target`、`target.py:214/304`（Desktop port-lock 兜底）、`server.py:10646`（`discover` 工具直接转发 `comfy discover`）、`server.py:10736`（`which` 转发 `comfy which`） |
| **业务调用** | **不存在**。所有工具都是 `comfy --json --where local <args>` 透传，返回信封的 `data`；组合调用（如 `fetch_template` = fetch + validate）明确限定"只组合、不派生判定" | `server.py:1505` `_run_comfy_raw`、`server.py:1535`（`cmd = [COMFY_BIN, "--json", "--where", "local", *args]`）、`server.py:1619` `_run_comfy`、`server.py:2009` `_unwrap_envelope`、`AGENTS.md:25-38`（组合规则与越界示例） |
| **CLI 复用** | 复用两处：① 人用 `comfy-mcp` 自有 argv 面（`--help`/`--version`），② 版本号单一来源 `cli.py` 被 `server._server_version` 复用 | `cli.py:45` `_version`、`cli.py:114` `_usage`、`cli.py:155` `_handle_argv`、`server.py:112` `_server_version`、`server.py:14713` `main` |

机制辅助模块（agent 侧，全部单向依赖、无回边）：`argv.py:1-19`（守卫总纲）、`params.py:1-20`（编组总纲）、`clitext.py:1-12`（文本通道总纲）、`errors.py:31`（`ComfyCliError(ToolError, RuntimeError)` 直接继承 SDK 的 `ToolError`）。

【事实】依赖方向被写进规范并被执行：11 个叶子模块没有一个 import `server`（`grep -rn "import server\|from comfy_mcp import server" src/comfy_mcp/*.py` 无输出），`server` 以 `failure_log._log_failure(...)` 形式模块限定访问，且不回导行为（`AGENTS.md:136-142`）。

### 1.3 与业务后端（ComfyUI）的耦合点【事实】

只有三处，全部是**契约**级别的，没有一处是代码级共享：

1. **进程边界**：唯一出站口是 `subprocess` 调用 `comfy` 二进制（`server.py:1535`）。`grep` 全仓无 `httpx`/`requests`/`aiohttp`/`urllib` 对 ComfyUI 的调用（`AGENTS.md:21-23` 明文禁止）。
2. **结果契约**：`envelope/1` 主版本严格校验，不匹配就报错而不是猜测（`server.py:269` `ENVELOPE_SCHEMA_MAJOR = 1`、`server.py:2009` `_unwrap_envelope`、`server.py:1715-1721` 主版本提取）。信封本身是 comfy-cli 的公开设计（`reference/comfy-cli/docs/adr/AUTOMATION-0003-one-versioned-machine-output-dialect.md:24-26`、`reference/comfy-cli/comfy_cli/output/renderer.py:33` `ENVELOPE_SCHEMA = "envelope/1"`）。
3. **argv 契约**：全局 flag 必须在子命令前（`server.py:1533-1535`），并由 `argv.py` 对每个透传字符串做注入/长度守卫。

【事实】comfy-cli 故意不是 comfy-mcp 的安装依赖（`reference/comfy-mcp/pyproject.toml:54` 起的注释），兼容性改为运行期对实际二进制断言（`server.py:1205` `_check_comfy_version`）。【推断】这把"业务实现"和"协议适配"的版本耦合降到了可发布的运行时边界，而不是代码依赖。

### 1.4 值得借鉴

- 【建议】**唯一出站口**：本项目 MCP 侧对应物应是"唯一一个进程内服务调用入口"，而不是 `tools/`、`operations/`、`api/` 三层各自发请求。当前 `src/astrophoto/mcp/api/http.py` 之外还有 `api/*/client.py`（如 `src/astrophoto/mcp/api/equipment/client.py:1-98`），出站口不唯一。
- 【建议】**协议面允许集中在一个模块**：规范明确 `server.py` 承载"core + 每个 `@mcp.tool()`"（`AGENTS.md:130-132`）。本项目 61 个工具散在 11 个 `tools/*.py` 再转发 `operations/`（12 文件）再转发 `api/`（16 文件），同一能力最多跨 4 层。【推断】把 42 个工具放进一个 14810 行文件并不可取（那是该项目的失败面），但"工具与其唯一调用目标之间不留零价值的中间层"是可取的。
- 【建议】**叶子模块单向依赖**：本项目 `mcp/operations` 同时依赖 `api`、`protocol`、`core`（`src/astrophoto/mcp/operations/equipment/records.py:5-11`），依赖不单向。【事实】其中 `records.py:5` 是 `from ....core.errors import StorageError`，用 4 个点从 `mcp/operations/equipment/` 回退到 `src/astrophoto/core/`。
- 【建议】**契约版本化 + 主版本断言**：comfy-cli 的 `envelope/1` 与 `event/1` 是全项目唯一机器输出方言。本项目后端 HTTP 已经按 `docs/modules/storage.md` 有契约，MCP 侧应只做"契约 → tool schema"的投影，而不是重建一套领域错误码（对比 `src/astrophoto/mcp/api/equipment/client.py:14-32` 的 `equipment_error_code`，把后端 `EQUIPMENT_VALIDATION_FAILED` 映射成 MCP 侧 6 种码，属于在协议层做业务判定）。

### 1.5 不适用于本项目

| comfy-mcp 做法 | 为何不适用 |
|---|---|
| 整个业务后端是**另一个进程/另一个发布物**（`comfy` 二进制） | 本项目 MCP 与后端同仓同进程（`src/astrophoto/mcp/server.py` 与 `src/astrophoto/api/` 同包）。同进程意味着"进程边界"不能当职责边界，必须用模块边界代替。 |
| 用 **argv 字符串** 作为唯一交互面，因此需要 1293 行的 `argv.py` 守卫 | 本项目是进程内 Python 调用，无 shell 转义面；把 argv 守卫类逻辑搬过来只会制造无消费者代码。 |
| 用**人类可读文本解析**兜底无信封命令（`clitext.py` 1020 行） | 本项目后端是自己的代码，应让后端返回结构化错误，而不是解析文本。 |
| `comfy-cli` 不作为 pip 依赖、运行期探测版本 | 本项目同仓发布，无需运行期版本发现；`equipment_get` 的实例身份绑定已由宿主注入承担。 |
| 42 个工具塞进单文件 14810 行 | 【建议】不复制该规模；`comfy-mcp` 的 `server.py` 已接近不可维护（单个 `_run_comfy_streaming` 逾 440 行，`server.py:2968`→`server.py:3411`）。 |

---

## 2. 其他项目结构数据

### 2.1 comfy-cli（Python / Typer CLI，单包）

- 【事实】顶层 `comfy_cli/` **平铺 70 个 `.py`**，外加 4 个功能子包：`command/`（63）、`cql/`（10）、`output/`（9）、`cloud/`（5）、`registry/`（4）、`auth/`（3）。
- 【事实】`comfy_cli/command/` 再按命令组平铺：`deploy_*.py` 19 个文件承载一个 deploy 能力（`deploy_up.py` 939 → `deploy_run_watch.py` 35，合计 6028 行）；`build*.py` 11 个文件（`build.py` 4193 + 10 个子模块）。**这是「一个业务一个目录、目录内按操作/关注点分文件」的直接证据。** `wc -l comfy_cli/command/deploy_*.py` 与 `build*.py`。
- 【事实】模块规模：非 init 模块 n=184，中位 322，p25 170，p75 583，p90 1392，max 7014（`comfy_cli/workflow_ops.py`）。<20 行 3 个（1.6%），<40 行 7 个（3.8%）。
- 【事实】注册方式：**显式中央表**，不是扫描/动态发现——每个子命令组写在 `cmdline.py` 末尾的 `LazySubcommand(...)` 字典里（`cmdline.py` 末尾 60 行，如 `"deploy": LazySubcommand("comfy_cli.command.deploy", ...)`）。规范条目在 `reference/comfy-cli/AGENTS.md:61`："New commands are registered in `comfy_cli/cmdline.py`; subcommands live under `comfy_cli/command/<name>/`"。
- 【事实】工厂/单例：有一个进程级模式对象 `Renderer`（`comfy_cli/output/__init__.py:1-24` 说明"mode decided once at command entry, stored as a process-wide singleton"；`output/renderer.py:532` `set_renderer` / `:538` `get_renderer`）。**没有 DI 容器、没有注册表抽象、没有工厂层**；唯一"工厂"是 `Renderer.resolve(...)`，且它决定的是输出格式而非业务实现。
- 【事实】包边界而非文件边界承载抽象：`registry/` 只有 4 个文件（`api.py` 378 + `config_parser.py` + `types.py` + `__init__.py` 8 行 re-export）。`__init__.py` 只做公共名导出（`registry/__init__.py:1-13`）。
- 【推断】comfy-cli 的经验是：**业务实现按"命令组"成目录，组内按操作拆文件，每个文件 100–600 行；跨组共享能力上提为单文件模块（`http.py` 579、`credentials.py` 825）；不引入抽象层，只在确有多种模式时用单例模式对象。**

### 2.2 ComfyUI_frontend（TS/Vue，pnpm monorepo）

- 【事实】`src/` 24 个顶层目录：`platform/` 837 文件、`components/` 553、`renderer/` 295、`workbench/` 270、`lib/` 179、`composables/` 143、`services/` 31、`core/` 40…；顶层目录文件数中位 31、p75 110、max 837。
- 【事实】非测试 TS/Vue 文件 2759 个，中位 **74** 行，p25 34，p75 163，p90 330，p99 1152，max 9381。
- 【事实】「一个业务一个文件」有明文取舍：`src/services/README.md` 用表格列出**全部** service（audioService / autoQueueService / … / workflowService 共 18 个）并说明分层（UI → composables → services → stores/external API）。同一目录 `src/services/` 内 **33 个 service 源文件 + 每文件一个同名 `.test.ts`**（如 `nodeSearchService.ts` / `nodeSearchService.test.ts`）。
- 【事实】只有出现"同一能力的多实现"时才开子目录：`src/services/gateway/registrySearchGateway.ts`、`src/services/providers/algoliaSearchProvider.ts` + `registrySearchProvider.ts`（`src/services/README.md` 的 Gateway/Provider 两张表）。
- 【事实】"一个业务一个包"只用于**可独立复用的能力**：`packages/` 13 个包，`layer-editor`(40 文件)、`viewport3d`(65)、`mask-editor`(26)、`account-core`(101)、`registry-types`(1)、`tailwind-utils`(1)。类型/契约类包只有 1–5 个文件。
- 【事实】显式注册：核心侧边栏用集中列表 `registerCoreSidebarTabs()`（`src/composables/sidebarTabs/registerCoreSidebarTabs.ts:13`），扩展用钩子调用 `invokeExtensions('getCanvasMenuItems', ...)`。**无 DI 容器**；状态用 Pinia store（`src/stores/`，一 store 一文件 + 同名测试）。
- 【推断】经验：**前端每文件 30–160 行是常态，靠"同名测试 + 目录即职责 + 每目录 README 索引"控制认知成本**。若本项目要对齐这个粒度，必须先具备"同名测试"与"每目录索引"两个配套机制，否则细粒度只剩跳转成本。

### 2.3 deepseek-harness（TS 全插件 monorepo，Cordis 依赖注入）

- 【事实】两级布局 `packages/<group>/<pkg>/`（`reference/deepseek-harness/AGENTS.md:25`），group 覆盖 50+ 领域（core/api/llm/shell/session/mcp/…）。
- 【事实】叶子包 **435 个**，每包 `src/` 源文件数中位 **4**，p25 2，p75 8，max 154。
- 【事实】非测试 TS 源文件 3850 个，中位 **85** 行，p25 31，p75 185，p90 380，max 13866。
- 【事实】「一个包一个能力，包内一文件一机制」：`packages/core/tools/src/` 15 个文件，按机制命名——`contracts.ts`/`entries.ts`/`registry.ts`/`native-registry.ts`/`pipeline.ts`/`batch.ts`/`schema.ts`/`json-schema.ts`/`error-codes.ts`/`events.ts`/`step.ts`/`presentation.ts`；`packages/core/tool-registry-native/src/` 只有 `index.ts` 一个文件。
- 【事实】「一个业务=一组包」：`packages/goal/` 下 4 个包 `goal`(domain/`fold.ts`/`runtime`/`types`)、`goal-round-driver`、`tool-goal`、`command-goal`，每包一个 `tsdown.config.ts` 构建配置。
- 【事实】**有显式 DI/插件容器**：全部包依赖 `@deepseek-ai/cordis`（`packages/core/agent/package.json:49`），服务通过 `class ToolsService extends Service` + 模块增强注入（`packages/core/tools/src/index.ts:2`（`import { Service }`）、`:113`（`class ToolsService extends Service`）、`:34-35` 的 `declare module '@deepseek-ai/cordis' { interface Context { tools: ToolsService } }`）。同时存在显式注册表包（`tool-registry-native`、`tool-registry-ptc`）。
- 【事实】MCP 侧同样按包切：`packages/mcp/` 4 个包（`mcp-client`/`mcp-manager`/`mcp-account`/`mcp-resources`），共 5285 行；`mcp-client/src` 按机制拆 15 个文件（`connection.ts` 556、`oauth.ts` 337、`tools.ts` 725、`probe.ts` 123、`transport.ts` 50…）。
- 【推断】Cordis DI 是 435 包能被装配起来的前提；**没有 DI 容器而复制这种切分只会得到 435 个互相 import 的文件**。本项目无插件体系诉求（log.md 约束 C3），故只借鉴"包内一文件一机制、业务不拆"。

### 2.4 pi（TS monorepo，12 个包）

- 【事实】12 个包，源文件数：`chord` 371、`coding-agent` 270、`ai` 228、`durable` 113、`tui` 47、`schema` 43、`mcp` 33、`codemode` 19、`env` 11、`telemetry` 8、`agent` 6、`evals` 5。
- 【事实】非测试 TS 源文件 1871，中位 **87** 行，p25 33，p75 197，p90 442，max 7494。
- 【事实】`packages/mcp` 声明了分层原则：`README.md:30` "An MCP transport owns framing and I/O. It delivers individual JSON-RPC messages to `McpClient`; the client owns request correlation, initialization, timeouts, cancellation, server requests, and protocol-level helpers." 目录 `src/transports/`（stdio/streamable-http/pipe/in-memory/lines）、`src/protocol/`（jsonrpc/content/types/http-headers/stateless）、`src/oauth/`（8 文件）、根级 `client.ts` 983 / `config.ts` 190 / `input-schema.ts` 40。**每个文件 = 一个协议机制，最大 983 行，最小 20 行，没有 1–10 行的文件。**
- 【事实】「一个实现一个文件 + 显式聚合表」：`packages/ai/src/providers/` 55 个 provider 文件（`anthropic.ts` + `anthropic.models.ts` 成对），`all.ts` 用 55 行 import + 数组显式聚合，不用动态扫描。
- 【事实】无 DI 容器；注册通过显式常量（`TUI_KEYBINDINGS`/`APP_KEYBINDINGS`，`reference/pi/AGENTS.md:31`）。测试配套规则是"一源文件一测试文件"（`reference/pi/AGENTS.md:43`）。
- 【推断】pi 的经验与 `ComfyUI_frontend` 一致：**细粒度文件靠"一文件一测试"和"显式聚合表"赎回认知成本**，且文件下限约 20 行。

### 2.5 汇总数据表【事实】

| 项目 | 语言 | 源文件(非测试) | 总行数 | 中位 | p25 | p75 | p90 | max |
|---|---|---|---|---|---|---|---|---|
| comfy-mcp | Python | 12 | 20462 | 360 | — | — | — | 14810 |
| comfy-cli | Python | 184 | 119056 | 322 | 170 | 583 | 1392 | 7014 |
| ComfyUI_frontend | TS/Vue | 2759 | 410131 | 74 | 34 | 163 | 330 | 9381 |
| deepseek-harness | TS | 3850 | 635326 | 85 | 31 | 185 | 380 | 13866 |
| pi | TS | 1871 | 358342 | 87 | 33 | 197 | 442 | 7494 |
| **本项目 `src/astrophoto`** | Python | **216** | **26395** | **81** | **41** | **144** | **275** | **778** |

每容器文件数：

| 项目 | 容器类型 | 容器数 | 每容器源文件（中位 / p75 / max） |
|---|---|---|---|
| comfy-cli | 顶层包 + `command/` 子包 | 6 | — （`command/` 63；`deploy` 一族 19） |
| ComfyUI_frontend | 顶层目录 | 24 | 31 / 110 / 837 |
| ComfyUI_frontend | workspace 包 | 13 | 28 / 40 / 101 |
| deepseek-harness | 叶子包 | 435 | 4 / 8 / 154 |
| pi | workspace 包 | 12 | 33 / 47 / 371 |
| **本项目** | 后端子目录 | 11 | **9 / 23 / 56**（`mcp` 56） |

---

## 3. 可借鉴原则（不超过 8 条）

| # | 原则 | 来源 path:line | 对本项目适用性 |
|---|---|---|---|
| P1 | **一项业务判定只能有一个所有者；协议层只做投影翻译，不做判定** | `reference/comfy-mcp/AGENTS.md:18-38`（越界示例：「deriving the answer here … instead of asking the engine」）；`reference/comfy-cli/docs/adr/AUTOMATION-0003-one-versioned-machine-output-dialect.md:24-26` | **适用**。本项目 `src/astrophoto/mcp/api/equipment/client.py:14-32` 的 `equipment_error_code` 就是协议层做领域判定，应回到后端业务层。 |
| P2 | **薄协议层=零业务判定，不等于零大文件；机制可以为透传集中** | `reference/comfy-mcp/AGENTS.md:128-134`（server.py 承载 core + 全部 tool，11 个叶子模块无回边） | **部分适用**。可借鉴"集中 + 单一出站口"，不可借鉴 14810 行规模；本项目应对齐"工具与其唯一目标之间无零价值中间层"。 |
| P3 | **依赖单向：叶子模块不反向 import 上层** | `reference/comfy-mcp/AGENTS.md:136-142`；`reference/comfy-mcp/src/comfy_mcp/target.py:17`（"Nothing here imports server"） | **适用**。本项目 `mcp/operations/equipment/records.py:5-11` 同时依赖 `api`、`protocol`、`core`，方向需要收紧到"operations 只依赖 api/protocol，不依赖 core"。 |
| P4 | **注册用显式中央列表，不用扫描/动态发现** | `reference/comfy-cli/AGENTS.md:61` + `cmdline.py` 末尾 `LazySubcommand` 字典；`reference/pi/packages/ai/src/providers/all.ts:4-55`；`reference/ComfyUI_frontend/src/composables/sidebarTabs/registerCoreSidebarTabs.ts:13` | **适用**。本项目已有 `mcp/tools/__init__.py` 17 行聚合，保持显式列表即可；**不需要新增通用注册表框架**。 |
| P5 | **业务成目录、目录内按操作分文件；业务本身不拆成"参数/校验/转换"三件套** | `reference/comfy-cli/comfy_cli/command/deploy_*.py`（19 文件/6028 行，每文件 35–939 行）；`reference/comfy-cli/AGENTS.md:61` | **适用**。当前 `src/astrophoto/mcp/tools/schemas/*`（11/11/18/45 行）+ `operations/*` + `api/*/models|views|client` 是典型三件套拆分。 |
| P6 | **只有需要独立版本/依赖/构建时才分包；否则目录即边界** | `reference/deepseek-harness/AGENTS.md:25`（435 包，中位 4 文件）；`reference/pi/AGENTS.md:141`（每包一个 CHANGELOG）；`reference/ComfyUI_frontend/packages/*/package.json`（13 包） | **部分适用**。本项目是单发布物 ComfyUI 扩展，**不引入多包**；但"目录即边界 + 目录内一文件一机制"可直接用。 |
| P7 | **小文件必须有独立测试与独立消费者，否则合并** | `reference/pi/AGENTS.md:43`（"one test file per source file"）；`reference/ComfyUI_frontend/src/services/`（每 service 同名 `.test.ts`）；`reference/comfy-mcp/AGENTS.md:163-165`（"each tool group has its own file"） | **适用**。本项目 216 源模块仅 107 个测试文件，且 49 个模块 <40 行——这些小模块既无同名测试也无第二个消费者。 |
| P8 | **跨进程边界用版本化机器方言 + 主版本断言；契约由业务端定义** | `reference/comfy-mcp/src/comfy_mcp/server.py:269`、`:2009`；`reference/comfy-cli/comfy_cli/output/renderer.py:33`（`ENVELOPE_SCHEMA = "envelope/1"`） | **部分适用**。同进程调用不需要信封；但"后端定义契约、MCP 只投影"的权责划分适用，可映射为本项目 HTTP 数据模型作为唯一契约源。 |

---

## 4. 对本次重构的结论

### 4.1 (a) MCP 层应薄到什么程度

【事实】参考基准：`comfy-mcp` 42 个工具 / 12 个非 init 模块（0.29 模块/工具），全部模块 ≥94 行，且没有一层"业务操作"包；`pi/packages/mcp` 33 文件全部是协议机制（transport/protocol/oauth/client），零业务；`deepseek-harness/mcp` 4 个包按"连接/管理/账户/资源"切，每包一机制一文件。

【事实】本项目现状：61 个 `@server.tool(`（`grep -rc` 见 §1.4 数据）、55 个非 init 模块（0.90 模块/工具，是 comfy-mcp 的 3 倍），且四层转发链路 `tools/`(17 文件) → `operations/`(12) → `api/`(16) → HTTP，最深处同一能力跨 4 个文件；`mcp/` 中位 45 行，9/55 个模块 <20 行。

【推断】"薄"的正确度量不是文件数或行数，而是：**该层能否被删除其中任何一条业务规则后仍可透传**。按此度量，本项目 MCP 层目前不薄，因为它在协议包里持有：
- 领域错误码映射（`src/astrophoto/mcp/api/equipment/client.py:14-32`）；
- 响应视图投影（`src/astrophoto/mcp/api/equipment/views.py`，24 行，仅做字段筛选）；
- 分页游标状态（`src/astrophoto/mcp/protocol/pagination.py` 86 行 + `operations` 里的 `load_page`/`save_page`）；
- 参数默认值与校验（`src/astrophoto/mcp/tools/schemas/*`）。

【建议】MCP 层保留 4 类职责，删除其余：
1. **工具声明**：name / docstring / annotations / 参数类型投影，一个业务一组、集中在 `tools/` 内（对齐 `ComfyUI_frontend` 一 service 一文件、comfy-mcp 一工具一装饰器）。
2. **单一进程内调用入口**：一个 `client`/`service` 门面，把工具参数变成后端调用（对应 comfy-mcp 的 `_run_comfy` 唯一出站口）。
3. **协议专有状态**：会话绑定、确认/审批、分页游标生命周期（`protocol/` 保留，但对齐 comfy-mcp 的 `target.py` 写法：一个关注点一个模块，且每模块 ≥90 行）。
4. **Skill/instructions 文本**：`mcp/skills/`、`instructions`。

【建议】删除的中间层：`operations/` 中纯转发的函数应并回 `tools/`；`api/*/views.py`（24 行）与 `api/*/models.py` 的筛选可回后端或并入 `client.py`；领域错误码映射移回后端业务层（P1）。
【建议】量化目标（供决策参考，非硬指标）：MCP 层模块数从 55 收敛到 15–25，模块中位行数从 45 提到 90–200，**不设单文件上限**（comfy-mcp 单文件 14810 行是反面例子；`comfy-cli` 的 p90 是 1392 行，本项目 max 778 行，无需刻意拆大文件）。

### 4.2 (b) 后端业务模块的合理文件粒度

【事实】参考区间：Python 参考 `comfy-cli` 中位 322 行、p25 170；`comfy-mcp` 中位 360、最小 94；TS 参考中位 74–87 但配套"一文件一测试 + 包边界"。本项目 `src/astrophoto` 中位 81、p25 41、<40 行占 22.7%。

【推断】本项目的粒度已经落在 TS 参考的区间，却缺少 TS 参考的两个配套机制（同名测试、包边界），因此细粒度只剩成本；同时作为一个 Python 单包项目，它比两个 Python 参考细 3–4 倍。

【建议】按以下三条落地：
1. **一个业务一个文件，文件承载完整流程**（P5）。参考 `comfy-cli` 的 `deploy_*.py`：一个操作一个文件（35–939 行），而不是"一个操作拆成参数/模型/视图/客户端 4 个文件"。本项目 `src/astrophoto/assets/imports/service.py`（705 行）、`storage/reset.py`（778 行）这类文件是**合理**的，不应因为长而拆（与 C6 一致）。
2. **合并判据（可机械执行）**：模块满足任一条即合并到其唯一消费者——① <40 行且无同名测试；② 只有 1 个 import 方；③ 全部导出都是纯转发。按此判据，当前 49 个 <40 行模块中大部分满足条件。
3. **每目录文件数目标**：参考同规模业务包（`ComfyUI_frontend` 一 service 目录 33 文件承载 18 业务；`comfy-cli` `command/` 63 文件承载约 30 命令组；`pi` 一包中位 33 文件）。本项目 11 个后端子目录中位 9 文件、`mcp/` 56、`assets/` 47，**`mcp/` 明显超配**（56 文件承载 61 工具的四层转发），`assets/`+`storage/` 尚在区间内。【建议】合并后每个业务目录 8–25 文件是合理区间，`mcp/` 应向 20 附近收敛。

【推断】反向风险：`deepseek-harness` 的 4 文件/包与 `pi` 的 20 行下限说明"极细"在**有 DI 容器和每文件测试**时可以成立。本项目若无 DI（log.md R2 明确要审视"不必要的工厂、注册机制、依赖注入"），细粒度会退化为纯跳转成本。

### 4.3 证据边界与风险

- 【事实】`reference/` 已被 `.gitignore:103` 忽略，本次全部为只读调研，未执行任何写操作、未新增依赖。
- 【推断】统计口径差异：TS 项目把类型、常量、re-export 拆成独立小文件（如 `pi/packages/mcp/src/naming.ts` 45 行、`auth-provider.ts` 20 行），Python 项目倾向合并在同一模块。因此**跨语言比较中位行数只能作为量级参考**，真正的判据是 P1、P5、P7 三条结构性判据。
- 【事实】未覆盖：`comfy-cli` 的 `cloud/`、`cql/`、`skills/`，`deepseek-harness` 的 `apps/`、`python/`、`native/`，`ComfyUI_frontend` 的 `apps/`、`browser_tests/`，`pi` 的 `apps/`。这些目录与本报告结论方向一致（组内再分组），未改变任何量化结论。
- 【建议】本报告给出的模块数/行数区间是**决策参考**，不构成验收阈值；具体合并清单应由文件级审查报告（本 Feature 其他 evidence）逐项裁决，避免"为了达标而合并"。

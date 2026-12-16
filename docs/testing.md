# 测试开发规范

新增测试时先判断它依赖哪个模块，再决定测试层级和运行方式。开发环境与宿主启动见[开发指南](development.md)，脚本执行权限见 [AGENTS.md](../AGENTS.md#沟通与协作)。

## 测试所有权

**凡涉及具体 Software 的测试，一律放在 `src/astrophoto_software/<软件名>/tests/`，独立维护、独立运行。** 注册、发行、真实宿主、跨模块集成、前端控件、性能和压力场景均无例外。测试工具、执行进程和调用链长度不改变归属。

按以下顺序确定落点，命中后无需继续判断。

1. 用例需要某个 Software 的节点、参数、配置、依赖、夹具、样本或发行文件，归该 Software。一次涉及多个 Software 时，由发起并验证该场景的 Software 维护。
2. 与具体 Software 无关的公共前端行为放在 [src/frontend/tests/](../src/frontend/tests/)。组件用例使用 `*.test.ts`，新增公共前端端到端用例放在 `e2e/`。
3. 与具体 Software 无关的公共框架和 Core 行为放在根 [tests/](../tests/)，按下表选择目录。

| 根目录 | 验证对象 |
| --- | --- |
| `tests/backend/` | 公共服务、数据一致性、缓存、并发和资源释放 |
| `tests/nodes/` | Core 节点、通用声明、注册与执行机制 |
| `tests/e2e/` | 从真实入口验证跨公共模块的完整流程，且不依赖任何具体 Software |
| `tests/mcp/` | MCP 协议、工具发现、会话和公共业务契约 |
| `tests/packaging/` | 通用发行流程、元数据、导入和包边界 |
| `tests/host/` | 独立于具体 Software 的 ComfyUI 宿主适配 |
| `tests/support/`、`tests/assets/` | 公共测试替身、共享夹具与可重建的数据工具 |

### 新增测试的目录结构

采用模块优先、层级次之的顺序。下表列出可选路径，按实际风险创建有用例的目录。现有文件保持原位，扩展已有场景可在原文件中补充断言。

| 归属 | 测试根目录 | 按需创建的子目录 |
| --- | --- | --- |
| 公共 Python 模块 | `tests/<backend、mcp、nodes、host 或 packaging>/` | `unit/`、`integration/`、`contract/` |
| 公共前端 | `src/frontend/tests/` | `unit/`、`integration/`、`contract/`、`e2e/` |
| 具体 Software | `src/astrophoto_software/<软件名>/tests/` | `unit/`、`integration/`、`contract/`、`frontend/`、`e2e/`、`performance/` |

按主要断言选目录。例如 HTTP 写入 SQLite 后回读记录放在 `tests/backend/integration/`，验证客户端依赖的响应结构放在 `tests/backend/contract/`。已有 `tests/integration/` 继续收集原有公共集成用例。Python 用例命名为 `test_<行为>.py`，Vitest 用例命名为 `<行为>.test.ts`。

### 根目录的依赖限制

- 不直接导入具体 Software，也不通过默认入口、共享夹具、脚本或打包器间接依赖其实现。检查测试实际加载的模块和文件。
- 不硬编码具体 Software 的名称、路径、节点 ID、参数、节点数量或发行文件清单。
- 验证通用机制需要节点时，优先使用 Core 或最小独立声明。只提供该场景需要的输入、输出和行为，避免复刻一套软件。
- 评审时检查新增、移除或重命名某个 Software 是否迫使根 `tests/` 跟着修改。如果会，先调整测试归属或隔离依赖。

### 归属示例

| 需要证明的行为 | 测试位置 |
| --- | --- |
| 公共注册器拒绝两个同 ID 的最小声明 | `tests/nodes/unit/` |
| 高斯降噪在不同预览倍率下正确换算半径 | `basic_nodes/tests/unit/nodes/` |
| 裁剪节点在宿主注册后能通过 MCP 预览 | `basic_nodes/tests/integration/` |
| 入库接口收到无效字段时返回对应错误 | `tests/backend/contract/` |
| 通用打包器拒绝包含测试数据的构件 | `tests/packaging/unit/`，使用独立构件样本 |
| 发行包能导入指定 Software 并注册预期节点 | 该 Software 的 `tests/integration/` |

上表给出归属规则。判断现有用例时还需沿调用链检查间接依赖，不能仅凭目录或导入语句断定已完成隔离。

### 发行验证

按[发行与安装](development.md#发行与安装)区分元数据检查、构建和已有 ZIP 复核。通用用例使用独立源码与构件样本，避免在测试中复制产品内部模块清单。

- **正常打包**。核对交付资源，解压后从隔离目录加载公共入口，避免工作树中的同名模块掩盖漏包。
- **缺件和越界**。分别验证打包遗漏、过滤规则误排必要资源、混入测试或本地数据。检查错误能定位到问题文件。
- **依赖一致性**。以样本项目的运行依赖为依据。覆盖包内两份声明彼此一致、却同时偏离源声明的情况。
- **具体软件**。如需加载真实软件、验证节点注册或检查其发行文件，连同构件夹具一起放到该 Software 的 [独立测试目录](modules/software.md#测试结构)。

## 测试分层

每格给出测试入口和通过条件。选择能直接证明预期结果的层级，只有新增独立风险时才补充其他层级。

| 层级 | 前端 | 后端 | MCP |
| --- | --- | --- | --- |
| 单元 `unit` | 输入非法参数，表单校验返回对应字段错误 | 给定任务状态，拒绝非法转换 | 传入工具参数，转换后的服务调用参数正确 |
| 集成 `integration` | 点击开关，模拟请求失败，界面保持原状态并提示原因 | 发起 HTTP 请求，核对 SQLite 记录和文件归属 | 用 MCP 客户端发现并调用工具，通过服务回读实际变更 |
| 契约 `contract` | 用接口样本验证字段、事件及错误解析 | 请求真实路由，核对状态码、字段类型和错误码 | 从客户端核对工具名称、参数 Schema、结果结构和错误语义 |
| 端到端 `e2e` | 从界面导入素材并查看结果 | 追踪同一任务直至终态，回读记录和产物 | 由真实客户端发起任务，查询进度并读取最终结果 |

### 跨模块端到端测试

按用户入口组织关键流程。前端和 MCP 入口分别验证操作可达，后端结果可作为同一用例的最终断言。收到任务 ID 仅表示已受理。记录实际使用的宿主、客户端和最终可读取的产物。依赖具体 Software 时，整条流程归对应 Software，见 [Software 测试结构](modules/software.md#测试结构)。

### 专项测试

专项风险可跨层验证。回归时复用已有用例，避免另建重复套件。

- **权限与隔离**。尝试跨工作区访问受限文件，核对拒绝结果及原文件未被修改。
- **并发与恢复**。在任务运行时取消、重试或中断，核对终态、锁释放和已有结果的完整性。
- **资源释放**。检查批量任务部分失败或取消后，文件、锁和工作线程是否按预期释放。
- **运行环境兼容性**。在项目支持的解释器、操作系统和实际接入的外部工具环境中验证关键路径，记录实测组合。

### 测试与性能评估

| 验证目标 | 示例 | 执行与结果 |
| --- | --- | --- |
| 正确性测试 | 批量导入后，成功记录与落盘文件逐一对应 | 常规用例进入 CI，按业务断言判定通过或失败 |
| 性能评估 | 同一批 FITS 使用不同线程数时，吞吐量和峰值内存如何变化 | 按需独立运行，核对结果一致后比较指标，不进入常规 CI |

公共性能实验按业务模块放入 [benchmark/](../benchmark/README.md)，复现方法和指标口径见该目录说明。依赖具体 Software 的实验、压力脚本、夹具和样本全部放入该软件的 `tests/performance/`，独立运行。定位测试套件自身的慢用例时使用下方的 `pytest --durations`。

## 编写与清理

- 先说明一个可观察的预期结果。算法用数值和容差，文件操作用内容和归属，异步任务区分受理与完成。
- 同一规则优先在最直接的一层验证。上层只补充跨边界风险，避免把全部参数组合在每一层重复执行。
- 使用参数化覆盖同类输入。只有具备独立验证价值的场景才新增测试文件。
- 删除功能或替换设计时同步删除专属用例、夹具和失效调用。混合用例保留仍有独立价值的断言。
- 不建立 Markdown 导航、固定文档模板、历史记录格式或 API 文档快照管理测试。实际 HTTP、MCP、翻译资源和发行构件的行为仍按契约验证。
- 仅对本项目承担的行为做断言，避免用源码字符串、内部调用次数或第三方组件自身的实现细节替代结果验证。

### 夹具与数据

夹具放在使用它的测试范围内，公共夹具不反向导入 Software。优先使用 `tmp_path` 和固定随机种子创建小样本。测试退出时释放自己创建的线程、数据库连接、文件和进程。

单进程测试优先使用 `tmp_path` 或 `TemporaryDirectory`。跨进程共享数据时，在 `.artifact/tests/integration/` 或 `.artifact/tests/e2e/` 下为本轮创建独立目录。测试不能依赖上次运行遗留的工作流、日志或唯一输入。

真实宿主测试启动前，将隔离宿主的 `ASTROPHOTO_DATA_HOME` 指向本轮专用数据根，按脚本要求设置目录名。通过状态接口核对实际数据根，禁止清空日常 `dev-home/`。结束时先关闭本轮进程，再清理本轮目录。需要保留的报告与截图按[开发产物管理](development.md#开发产物管理)写入 `.artifact/reports/`。

## 运行与验证

以下命令从扩展仓库根执行。根据改动选择相关范围，命令表不授予 Agent 运行权限。

| 目的 | 命令 |
| --- | --- |
| 根 pytest 默认收集范围 | `uv run pytest -rs` |
| 定位最慢的 20 个测试阶段（准备、执行、清理） | `uv run pytest --durations=20` |
| 单个测试函数 | `uv run pytest tests/nodes/test_registration.py::test_v3_registration_and_definition` |
| 公共节点和后端 | `uv run pytest tests/nodes tests/backend` |
| 公共集成 | `uv run pytest tests/integration` |
| MCP | `uv run pytest tests/mcp` |
| 发行边界 | `uv run pytest tests/packaging` |
| Basic Nodes 常规测试 | `uv run pytest src/astrophoto_software/basic_nodes/tests` |
| 公共及 Software 前端构建与测试 | `pnpm -C src/frontend test` |
| 单个前端文件 | `pnpm -C src/frontend exec vitest run tests/components/NodeCatalog.test.ts` |

[pytest 配置](../pyproject.toml) 的 `testpaths` 只选择根目录下的节点、打包、后端、集成和 MCP 测试。各 Software 目录单独指定。`tests/host/` 和 `tests/e2e/` 不在默认收集范围。新增入口时核对实际运行命令和 CI，目录存在不代表自动执行。性能与压力脚本按需显式运行，避免进入常规收集范围。

前端 `test` 先构建再运行 Vitest，浏览器提供者为 Playwright Chromium。[Vitest 配置](../src/frontend/vitest.config.mts) 同时收集公共前端和各 Software 的 `tests/frontend/**/*.test.ts`。按 Software 单独验证可用 `pnpm -C src/frontend exec vitest run ../astrophoto_software/basic_nodes/tests/frontend`。单独运行 Vitest 时不会自动重建发行产物。依赖准备见[常用命令](development.md#常用命令)。

### 真实宿主验证

先确认目标为隔离开发实例。以下命令会使用浏览器操作真实画布与工作流，按需执行。

```powershell
$env:COMFYUI_TEST_URL = 'http://127.0.0.1:8188'
pnpm -C src/frontend test:host
```

[宿主脚本](../src/frontend/tests/host/host-runtime.mjs) 使用空工作流，可通过 `ASTROPHOTO_HOST_REPORT_DIR` 指定报告目录。其他脚本的环境变量、写入范围及清理条件见[前端测试说明](../src/frontend/tests/README.md#真实宿主脚本)。

### CI 与验证结果

[CI](../.github/workflows/ci.yml) 在推送 main、拉取请求、手动触发或发布工作流调用时运行。所有作业均使用 Windows 和 PowerShell。版本矩阵以工作流为准。

| 作业 | 验证范围 |
| --- | --- |
| quality | 锁文件、Ruff、项目版本和依赖声明 |
| backend | 先独立安装运行依赖并检查科学计算包导入，再同步开发环境，执行公共节点、后端、HTTP 集成、MCP 及隔离样本打包测试。按 Python 版本上传 [HTTP 观察报告](../tests/library_http_report.py) |
| software | 各支持的 Python 版本逐个运行 Software 测试目录，任一目录失败即终止该作业 |
| frontend | 冻结安装 pnpm 依赖，执行类型检查、Lint、构建、Chromium 组件测试、产物一致性和代理路径检查 |
| packaging | 前四项全部成功后，使用主开发版本生成、复核并上传一份 Registry ZIP |

常规 CI 不启动真实 ComfyUI 宿主或操作画布。

报告实际运行的范围、通过和失败情况、跳过原因及未验证项。仅收集用例不能证明用例通过。宿主替身、浏览器组件测试、真实宿主执行和用户界面验收分别记录。

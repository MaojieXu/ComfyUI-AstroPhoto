# 执行与证据

[选择验证范围](../testing.md#选择验证范围) · [真实宿主验证](host.md) · [跨阶段验收](integration.md#跨阶段验收)

## 执行与复测

命名整改复用已有业务测试，核对关键字调用、失败分支、协议键及断言含义。新增检查规则用检查器自身的正反例验证。执行者环境受阻与验收者后续复测分开记载，保留各自的范围、退出码和实际通过数。pytest 未启动或没有收集到测试均不能计为通过。

1. **合并范围。** 按[派工约定](../development.md#实施派工模板)确认执行人和实际依赖。共用声明未齐时暂停受影响的集成检查，记录缺失项，不重复启动失败的收集。依赖落地后由主 Chat 合并同修订、配置、夹具和环境下等价的验证，保留不同入口的独立断言。
2. **集中执行。** 先修复静态错误，完成格式化和最小装配，再跑相关业务与跨端专项。互不竞争资源的检查可并行。生产与测试类型检查按各自覆盖判断，同一输入不按人数重跑。共享配置失败先查归属和变更来源，由唯一负责人修正，不为通过检查放宽无关项目规则。
   - 组合命令逐项核对输出与退出状态。PowerShell 用分号串行执行时，末项成功可能掩盖前项失败。可分开调用，或用 `&&` 在失败时停止，后续项记为未执行。例如 Vitest 通过仍须单独确认类型检查结果。
   - 按[前端监听规则](../../src/frontend/AGENTS.md#测试与收尾)复用产物，按[重启规则](../../AGENTS.md#开发环境与操作授权)安排联调。测试授权不包含[独立评审](../../AGENTS.md#主-chat-与业务交付)。
3. **失败与复测。** 区分依赖未齐、业务缺陷、夹具或定位器失真、环境或权限限制。先证明失败到达了预期分支。收集失败不计用例失败，环境受阻不计通过。修正后在本批范围内复测失败项与直接受影响的消费者。按[结果口径](#ci-与验证结果)交付。

## 分工交付阶段

按已有验证范围和授权报告实际达到的阶段，不增加必跑项。仍有失败或阻塞时列出缺口。

| 阶段 | 可支持结论的证据 |
|---|---|
| 局部完成 | 负责人核对本人实现和约定的专项反例，列明待接线项。 |
| 集成完成 | 主 Chat 核对正式装配、受影响消费者、集中检查和跨模块回读。 |
| 产品验收 | 主 Chat 或用户在约定的真实入口完成操作并核对结果。只验证注册或静态资源时，页面交互仍待验。 |

## 共享环境故障

分工时主 Chat 在首次消息里给出工作目录、Shell、解释器和获准命令。仓库 Python 专项按[本地分级入口](#本地分级入口)选择，单例可用宿主解释器直接运行 pytest。发现缺包、解释器不符或共享环境损坏时，执行者只回报首个有效错误、命令、环境和受阻范围，暂停依赖该环境的检查，继续独立工作。不要自行切换解释器或使用 WSL、安装或同步依赖、循环探测，也不要用内联脚本代替检查。

主 Chat 合并同因报告，区分项目导入错误和环境故障。在[授权范围](../../AGENTS.md#沟通与协作)内统一处理。恢复时以原环境最小受阻检查能实际收集并执行为依据，通知受影响者或集中补测。依赖清单一致仅能证明版本关系。没有直接证据时不推定故障责任人。

## 本地分级入口

从扩展根使用 ComfyUI 宿主的 Python。先按[本地测试分级](../testing.md#本地测试分级)确认范围。[local_tests.py](../../scripts/local_tests.py) 要求显式选择档位，任何档位末尾加 `--plan` 只打印任务，不收集、不执行、不写报告。

| 目的 | PowerShell 命令 |
|---|---|
| C1 快速验证 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py quick` |
| C2 素材查询及跨协议回读 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py targeted assets --include tests/integration/protocols/test_asset_exchange.py` |
| C2 设备与素材同时变更 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py targeted equipment assets` |
| C2 软件与前端联动 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py targeted basic_nodes --frontend src/api/software.test.ts` |
| 仅预览 C3 全面计划 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py full --plan` |
| C3 仅公共 Python，需单独授权 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py public` |
| C3 全面测试，需单独授权 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py full` |

**C2 范围由开发者指定。** 模块名见 `--help`，路径以脚本的 `SCOPES` 和 `--plan` 为准。选择可组合，目录与子文件去重，同一批次只运行一次 C1。不要先独立跑 C1 再跑包含同一范围的 C2。

- `assets`、`equipment`、`media`、`environment` 按业务包含相应服务、存储或仓储以及契约。导入同时改变素材查询时选 `media assets`。协议或宿主装配也有改动时增加相应选择。
- `core`、`database`、`storage`、`zarr`、`nodes`、`host`、`runtime`、`http`、`mcp`、`protocols` 选择对应集成或契约范围。这里的 `targeted core` 是核心模块专项，与下方 CI 的 Core 分组含义不同。
- `basic_nodes`、`siril` 使用各自独立的 Software 入口。只复测一个函数或单个软件用例时可以用下方单项命令。
- `--include` 可重复补充 `tests/integration` 或 `tests/contract` 内的目录或测试文件。`--frontend` 可重复指定相对于 `src/frontend` 的前端用例文件。没有范围、未知模块或无效路径时报错，不回退到全量。未覆盖的消费者须另行核对。

**C3 全面范围。** `full` 先执行公共双进程回归，再各执行一次 Basic Nodes、Siril、锁文件、Ruff、架构、翻译、命名、策略、发行元数据、前端两套类型检查、ESLint、Node、组件、无头 Chromium 与隔离构建。构建产物与 `js/` 逐文件核对，不覆盖开发产物。独立检查失败后继续汇总其余结果。多版本、干净安装和 Registry 实包校验仍归 CI。C4 从[专项入口](../testing.md#测试与性能评估)另行选择。

### 公共回归并行与核对

方案 B 首先复用 [ci_tests.py](../../scripts/ci_tests.py) 的互补路径。公共清单通过一次 `--collect-only` 获取，随后两个独立的宿主 Python 进程同时执行 `core` 与 `business`。不再执行一次 `all`。每个工作进程使用独立 pytest 会话、临时目录、缓存与结果文件，沿用[数据库和数据根隔离](integration.md#postgresql-专项隔离)及现有的回环端口分配。禁止共用可写测试库或抢占日常端口。不要传入额外的 `PYTEST_ADDOPTS`，也不要在外层叠加并行插件。

[计时与收集](../../scripts/pytest_worker.py)按完整参数化用例 ID 核对收集和执行。清单收集失败时阻止两个公共分组启动。两组不得为空、重复或漏项，合并清单必须等于完整公共清单。收集、准备、执行、清理、覆盖核对或任一任务失败均返回非零。定位失败时优先单项复测。确需串行对照时在获准的 `public` 或 `full` 命令加 `--serial`，只执行一次公共 `all`，不自动重跑。

每次在 `.artifact/reports/tests/<时间及随机编号>/` 生成 `summary.json`、`timings.csv` 和各任务的 `output.log`、pytest 或 Vitest 结果。汇总的 `seconds` 为整轮经过时间，`public_seconds` 单列公共组经过时间（并行时含清单收集和覆盖核对），`public_partition` 记录已核对的 ID 数量。用例表按文件记录阶段秒数，单项时间不能相加当作总等待。清单不计入通过数。失败时查看各任务退出码、被阻断的任务和日志。后续有同口径实测再决定是否按历史耗时调平，公共组 20 分钟是评估目标，不设通过门槛。

## 验证命令

以下命令从扩展仓库根执行。命令表不授予 Agent 运行权限。日常专项选择不改变 CI 默认收集范围。

| 目的 | 命令 |
| --- | --- |
| 定位单文件最慢阶段 | `..\..\.venv\Scripts\python.exe -m pytest tests/integration/database/test_schema.py --durations=20` |
| 单个测试函数 | `..\..\.venv\Scripts\python.exe -m pytest tests/unit/core/filesystem/test_paths.py::test_absolute_path_checks_every_component` |
| 公共单元测试 | `..\..\.venv\Scripts\python.exe -m pytest tests/unit` |
| 公共集成测试 | `..\..\.venv\Scripts\python.exe -m pytest tests/integration` |
| 数据库单元与集成测试 | `..\..\.venv\Scripts\python.exe -m pytest tests/unit/database tests/integration/database` |
| MCP 单元、契约与集成 | `..\..\.venv\Scripts\python.exe -m pytest tests/unit/mcp tests/contract/mcp tests/integration/mcp` |
| HTTP 单元、集成与契约测试 | `..\..\.venv\Scripts\python.exe -m pytest tests/unit/api tests/integration/api tests/contract/http` |
| 公共后端串行诊断，需全量授权 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py public --serial` |
| 后端扩展静态检查 | `..\..\.venv\Scripts\python.exe -m ruff check --extend-select E4,E7,E9,I,UP,B src/astrophoto src/astrophoto_software tests` |
| 后端格式检查 | `..\..\.venv\Scripts\python.exe -m ruff format --check src/astrophoto src/astrophoto_software tests` |
| 架构及测试归属 | `..\..\.venv\Scripts\python.exe scripts/check_architecture.py` |
| Siril 独立专项 | `..\..\.venv\Scripts\python.exe scripts/ci_tests.py siril` |
| Basic Nodes 独立专项 | [专项命令](../../src/astrophoto_software/basic_nodes/tests/README.md) |
| 新版前端常规测试 | `pnpm -C src/frontend test` |
| 前端单模块或单文件 | `pnpm -C src/frontend test EquipmentPage` 或 `pnpm -C src/frontend test src/api/client.test.ts` |
| 前端类型检查 | `pnpm -C src/frontend typecheck` 和 `pnpm -C src/frontend typecheck:test` |
| 前端静态检查 | `pnpm -C src/frontend lint` |

[pytest 配置](../../pyproject.toml) 的 `testpaths` 只选择 `tests/`。各 Software 目录单独指定。真实宿主 E2E、性能与压力测试只按需运行，新增时须隔离默认收集。

## 新版前端测试环境

`pnpm test` 执行 `vitest run`，不构建产物、不启动宿主，也不收集独立 Software 测试。文件匹配以 [Vitest 配置](../../src/frontend/vitest.config.mts)为准，工程分层见[前端开发指南](../frontend/README.md)。

| 环境 | 主要验证内容 | 入口（仓库根目录） |
| --- | --- | --- |
| Node | 纯计算、HTTP 契约及状态变化 | `pnpm -C src/frontend test --project node` |
| happy-dom | Vue 组件、表单反馈及页面交互 | `pnpm -C src/frontend test --project component` |
| Chromium | 浏览器布局、焦点、指针和键盘操作 | `pnpm -C src/frontend test --project browser` |
| 隔离 ComfyUI | 需要专用数据的写入、重连、故障和 Probe 双向回读 | [真实宿主验证](host.md) |
| 8188 工作台 | 核对已接入的真实功能和用户交互 | [本机前端预览](../development.md#本机前端预览) |

以组合附件调序为例，Model 验证顺序差量，Service 核对请求体，Composable 验证并发提交和冲突保留，组件验证按钮状态，Chromium 验证键盘调序和焦点。跨模块测试验证收到通知后草稿仍在，真实联调验证另一入口能读回新顺序。

常规用例不导入宿主测试装配，独立 Chromium 不能证明宿主加载。优先复用相邻用例、`tests/support/` 夹具和已有宿主入口。模拟只补难以稳定制造的时序或故障。Chromium 失败时结合断言、定位器、可访问性树和截图，区分弹层遮挡、匹配歧义、渲染时序与交互缺陷。

## 环境配置专项

环境配置使用仓库根的 `..\..\.venv\Scripts\python.exe -m pytest -q tests/contract/http/test_environment.py tests/integration/services/environment/test_environment.py tests/contract/http/test_status.py tests/contract/http/test_asset_preview.py`。临时目录覆盖 A→B→A、锁冲突、故障写入、旧计划与已入队任务。使用生成的 FITS 核对 UInt8 预览矩阵尺寸。在 src/frontend 执行 `pnpm test EnvironmentPage runtimeStatus AssetImagePreview AssetPreviewCard AssetImport`，含中英文 320、420、760 px Chromium。日常 8188 仅核对实际配置、实例与构建产物，不为验收切换日常库。

## CI 与验证结果

[CI](../../.github/workflows/ci.yml) 使用 Windows。下表的运行档位与开发影响级别各自独立。允许直接推送 main，PR 可选。普通分支备份不触发 push CI。相同 PR 或 main 上的新运行取消旧运行，手动和标签任务单独保留。

| 范围 | 触发与执行 |
| --- | --- |
| L1 开发 | 按影响运行专项，前端保持一个 watch。仅在获准时执行本地全量 |
| L2 Standard | main、PR 或手动默认。Quality 含架构检查，Python 3.13 分 Core、Business、Basic Nodes、Siril，各自运行，另有 Frontend。前端在同一作业内安装锁定依赖，执行两套类型检查、ESLint、Node、Component、无头 Chromium 和构建，检查 Git 中的 js 产物 |
| L3 Full | 手动选择 full 或由标签调用。增加 Python 3.12、3.14 全量，各版本先在独立运行环境验证依赖。复用前端产物，校验 Registry ZIP、解压入口及正式 MCP 目录。手动运行不发布 |
| L4 实机 | 独立选择宿主、真实相机、性能和压力测试，不由云端自动运行。Software CI 排除各自的 tests/performance，实机依赖缺失的用例按实际跳过原因报告 |

[后端分组](../../scripts/ci_tests.py)中 Business 运行 integration 下的 services、host、mcp、runtime，Core 运行 tests 的补集。新增公共目录默认归 Core。两个软件作业分别选择 `basic_nodes` 和 `siril`，不会随公共 `all` 重跑。更改分组时比较 `all`、`core`、`business` 的 `--collect-only` 用例 ID，要求两组无交集且并集等于 all。无头 Chromium 不连接本机 ComfyUI。恢复实机测试仍使用独立入口。

以下命令只在 CI 独立检出中执行。获准在本机复测同一组时，从扩展根使用 `..\..\.venv\Scripts\python.exe scripts/ci_tests.py all`。可把 `all` 换为 `core`、`business`、`basic_nodes` 或 `siril`。本地不临时安装并行插件。

```powershell
uv run --frozen python scripts/ci_tests.py all
uv run --frozen --with pytest-xdist==3.9.0 python scripts/ci_tests.py core -n 2 --dist loadfile
uv run --frozen --with pytest-xdist==3.9.0 python scripts/ci_tests.py business -n 2 --dist loadfile
```

报告分列收集、执行、通过、失败、跳过、复测、复用及未测范围。仅收集 254 项应写“收集 254 项”。分批验证分别写各批结果，只有同一有效修订下有稳定用例 ID 且覆盖可核对时才去重汇总。修复后仅复测相关项须说明其余证据来自哪轮。宿主替身、浏览器组件、实机和用户验收分别记录。

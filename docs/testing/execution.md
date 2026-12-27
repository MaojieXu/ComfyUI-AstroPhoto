# 执行与证据

[选择验证范围](../testing.md#选择验证范围) · [真实宿主验证](host.md) · [跨阶段验收](integration.md#跨阶段验收)

## 执行与复测

内部改名先核对关键字调用、协议键和动态引用。确认行为不变时用 C0。若存在具体的运行时绑定风险或获准的行为变化，按[验证范围](../testing.md#选择验证范围)选受影响目标。检查器规则变化时核对其自身的误放与误拒，避免借业务改名重复执行规则专项。

1. **合并范围。** 按[派工约定](../development.md#实施派工模板)确认执行人和实际依赖。共用声明未齐时暂停受影响的集成检查，记录缺失项，不重复启动失败的收集。依赖落地后由主 Chat 合并同修订、配置、夹具和环境下等价的验证，保留不同入口的独立断言。
2. **集中执行。** 按选定范围执行。有静态检查和行为测试时，先修复相关静态错误，再跑已选用例。互不竞争资源的检查可并行。生产与测试类型检查按各自覆盖判断，同一输入不按人数重跑。共享配置失败先查归属和变更来源，由唯一负责人修正，不为通过检查放宽无关项目规则。
   - 组合命令逐项核对输出与退出状态。PowerShell 用分号串行执行时，末项成功可能掩盖前项失败。可分开调用，或用 `&&` 在失败时停止，后续项记为未执行。例如 Vitest 通过仍须单独确认类型检查结果。
   - 按[前端监听规则](../../src/frontend/AGENTS.md#测试与收尾)复用产物，按[重启规则](../../AGENTS.md#开发环境与操作授权)安排联调。测试授权不包含[独立评审](../../AGENTS.md#主-chat-与业务交付)。
3. **失败与复测**。区分依赖未齐、业务缺陷、夹具或定位器失真、环境或权限限制。先证明失败到达预期分支。收集失败不计用例失败，环境受阻不计通过。修正后仅在本批范围内复测失败项与直接受影响的消费者。
4. **收尾。** 按[测试生命周期](design.md#测试生命周期)清理本次临时验证及专属资源，核对最终差异。按[结果口径](#ci-与验证结果)区分一次性实测结果和交付后仍可执行的回归用例。未通过或受阻的验证仍须如实说明。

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

从扩展根使用 ComfyUI 宿主的 Python。先按[本地测试分级](../testing.md#本地测试分级)确定最小范围。C0 直接用检查工具，纯文档只核对内容、链接和差异。[local_tests.py](../../scripts/local_tests.py) 要求显式选择档位，任何档位末尾加 `--plan` 只打印任务，不收集、不执行、不写报告。

| 目的 | PowerShell 命令 |
|---|---|
| C0 只检查指定文件 | `..\..\.venv\Scripts\python.exe -m ruff check scripts/local_tests.py` |
| C1 单个函数 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py quick --include tests/integration/host/test_launch_config.py::test_mcp_port_priority` |
| C1 单个文件 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py quick --include tests/unit/host/test_launch.py` |
| C1 仅前端 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py quick --frontend src/api/client.test.ts` |
| C2 配置模块与一个直接消费者 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py targeted --include tests/unit/core/config --include tests/integration/core/config/test_invalid_documents.py` |
| C2 素材查询及跨协议回读 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py targeted assets --include tests/integration/protocols/test_asset_exchange.py` |
| C2 设备与素材同时变更 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py targeted equipment assets` |
| C2 软件与前端联动 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py targeted basic_nodes --frontend src/api/software.test.ts` |
| 仅预览 C3 全面计划 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py full --plan` |
| C3 仅公共 Python，需单独授权 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py public` |
| C3 全面测试，需单独授权 | `..\..\.venv\Scripts\python.exe scripts/local_tests.py full` |

**C1、C2 只执行显式选择。** 两者都不默认添加 `tests/unit` 或 `tests/packaging`，也不先执行另一级。仅选前端或独立软件时不创建公共 pytest 任务。命令没有目标、模块未知或路径越界时直接报错。用例是否存在由 pytest 收集时确认，失败或未收集到用例不扩大范围。

- C1 用 `quick`，C2 用 `targeted`。均可重复传入 `--include` 指定测试文件或 pytest ID，如 `文件.py::类名::方法名[参数ID]`。参数含特殊字符时用单引号包住整个 ID。允许的公共路径在 `tests/unit/`、`tests/packaging/`、`tests/integration/`、`tests/contract/` 下。独立软件可指定 `src/astrophoto_software/<软件名>/tests/` 下的目标。
- 两者都可重复传入 `--frontend` 指定相对 `src/frontend/` 的 `src/` 或 `tests/integration/` 下的 `*.test.ts` 文件。公共 Python、各独立软件与前端分别执行。
- 只有 C2 可用 `--include` 选上述 Python 根目录下的子目录，或直接给出模块名。根目录本身不能作为 `--include` 目标。重复选择只保留一次，目录、文件、类和函数已覆盖的子项不再重复执行。
- 模块名见 `--help`，实际路径以脚本的 `SCOPES` 和 `--plan` 为准。例如 `assets` 选择素材相关单元、集成和契约，`host` 和 `runtime` 分开选择，`targeted core` 与 CI 的 Core 分组不同。`basic_nodes`、`siril`、`core_nodes`、`pixinsight` 各选一个独立软件的常规测试。若模块范围过大，改选具体路径，按实际影响补充直接消费者。

调度器选择逻辑变化时，可用隔离样例核对最终执行的 ID、未选项与空目标拒绝。例如让未选文件被收集时失败。分组变化另查漏项、重叠和失败传播。验证调度逻辑无需启动实际全量回归。

**C3 全面范围。** `full` 先执行公共双进程回归，再各执行一次 Basic Nodes、Siril、Core Nodes、PixInsight、锁文件、Ruff、架构、翻译、命名、策略、发行元数据、前端两套类型检查、ESLint、Node、组件、无头 Chromium 与隔离构建。构建产物与 `js/` 逐文件核对，不覆盖开发产物。独立检查失败后继续汇总其余结果。多版本、干净安装和 Registry 实包校验仍归 CI。C4 从[专项入口](../testing.md#测试与性能评估)另行选择。

### 公共回归并行与核对

方案 B 首先复用 [ci_tests.py](../../scripts/ci_tests.py) 的互补路径。公共清单通过一次 `--collect-only` 获取，随后两个独立的宿主 Python 进程同时执行 `core` 与 `business`。不再执行一次 `all`。每个工作进程使用独立 pytest 会话、临时目录、缓存与结果文件，沿用[数据库和数据根隔离](integration.md#postgresql-专项隔离)及现有的回环端口分配。禁止共用可写测试库或抢占日常端口。不要传入额外的 `PYTEST_ADDOPTS`，也不要在外层叠加并行插件。

[计时与收集](../../scripts/pytest_worker.py)按完整参数化用例 ID 核对收集和执行。清单收集失败时阻止两个公共分组启动。两组不得为空、重复或漏项，合并清单必须等于完整公共清单。收集、准备、执行、清理、覆盖核对或任一任务失败均返回非零。定位失败时优先单项复测。确需串行对照时在获准的 `public` 或 `full` 命令加 `--serial`，只执行一次公共 `all`，不自动重跑。

每次在 `.artifact/reports/tests/<时间及随机编号>/` 生成 `summary.json`、`timings.csv` 和各任务的 `output.log`、pytest 或 Vitest 结果。汇总的 `seconds` 为整轮经过时间，`public_seconds` 单列公共组经过时间（并行时含清单收集和覆盖核对），`public_partition` 记录已核对的 ID 数量。用例表按文件记录阶段秒数，单项时间不能相加当作总等待。清单不计入通过数。失败时查看各任务退出码、被阻断的任务和日志。后续有同口径实测再决定是否按历史耗时调平，公共组 20 分钟是评估目标，不设通过门槛。

## 验证命令

以下命令从扩展仓库根执行。命令表不授予 Agent 运行权限。日常专项选择不改变 CI 默认收集范围。

| 目的 | 命令 |
| --- | --- |
| 定位单文件最慢阶段 | `..\..\.venv\Scripts\python.exe -m pytest tests/integration/database/test_schema.py --durations=20` |
| 单个测试函数 | `..\..\.venv\Scripts\python.exe -m pytest tests/unit/core/filesystem/test_paths.py::test_validate_storage_path_checks_every_component` |
| 全部公共单元测试，仅在明确要求该范围时 | `..\..\.venv\Scripts\python.exe -m pytest tests/unit` |
| 全部公共集成测试，仅在明确要求该范围时 | `..\..\.venv\Scripts\python.exe -m pytest tests/integration` |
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

常规用例不导入宿主测试装配。典型环境选择、复用和浏览器故障定位见[前端分层断言示例](../frontend/development.md#分层断言示例)。独立 Chromium 不能证明宿主加载。

## 环境配置专项

按变化选择相关入口，避免每次配置改动同时验证预览、导入和页面布局。

| 需要核对的结果 | 可选目标 |
|---|---|
| 库切换、锁冲突、写入失败、旧计划与排队任务 | `tests/integration/services/environment/test_environment.py` 中的对应场景 |
| 环境接口、状态或预览矩阵 | 按实际响应选择 `tests/contract/http/` 下的 `test_environment.py`、`test_status.py` 或 `test_asset_preview.py` |
| 页面保存、运行状态、预览或导入 | 在 `src/frontend` 选择对应的 EnvironmentPage、runtimeStatus、AssetImagePreview、AssetPreviewCard 或 AssetImport 用例 |

库切换使用隔离临时目录。日常 8188 仅核对实际配置、实例与构建产物，不为验收切换日常库。

## CI 与验证结果

[CI](../../.github/workflows/ci.yml) 使用 Windows。下表的运行档位与开发影响级别各自独立。允许直接推送 main，PR 可选。普通分支备份不触发 push CI。相同 PR 或 main 上的新运行取消旧运行，手动和标签任务单独保留。

| 范围 | 触发与执行 |
| --- | --- |
| L1 开发 | 按影响运行专项，前端保持一个 watch。仅在获准时执行本地全量 |
| L2 Standard | main、PR 或手动默认。Quality 含架构检查，Python 3.13 分 Core、Business 和各独立软件套件，分别运行，另有 Frontend。前端在同一作业内安装锁定依赖，执行两套类型检查、ESLint、Node、Component、无头 Chromium 和构建，检查 Git 中的 js 产物 |
| L3 Full | 手动选择 full 或由标签调用。增加 Python 3.12、3.14 全量，各版本先在独立运行环境验证依赖。复用前端产物，校验 Registry ZIP、解压入口及正式 MCP 目录。手动运行不发布 |
| L4 实机 | 独立选择宿主、真实相机、性能和压力测试，不由云端自动运行。Software CI 排除各自的 tests/performance，实机依赖缺失的用例按实际跳过原因报告 |

[后端分组](../../scripts/ci_tests.py)中 Business 运行 integration 下的 services、host、mcp、runtime，Core 运行 tests 的补集。新增公共目录默认归 Core。软件作业分别选择 `basic_nodes`、`siril`、`core_nodes` 和 `pixinsight`，不会随公共 `all` 重跑。更改分组时比较 `all`、`core`、`business` 的 `--collect-only` 用例 ID，要求两组无交集且并集等于 all。无头 Chromium 不连接本机 ComfyUI。恢复实机测试仍使用独立入口。

以下命令只在 CI 独立检出中执行。获准在本机复测同一组时，从扩展根使用 `..\..\.venv\Scripts\python.exe scripts/ci_tests.py all`。可把 `all` 换为 `core`、`business`、`basic_nodes`、`siril`、`core_nodes` 或 `pixinsight`。本地不临时安装并行插件。

```powershell
uv run --frozen python scripts/ci_tests.py all
uv run --frozen --with pytest-xdist==3.9.0 python scripts/ci_tests.py core -n 2 --dist loadfile
uv run --frozen --with pytest-xdist==3.9.0 python scripts/ci_tests.py business -n 2 --dist loadfile
```

报告分列收集、执行、通过、失败、跳过、复测、复用及未测范围。仅收集 254 项应写“收集 254 项”。分批验证分别写各批结果，只有同一有效修订下有稳定用例 ID 且覆盖可核对时才去重汇总。修复后仅复测相关项须说明其余证据来自哪轮。宿主替身、浏览器组件、实机和用户验收分别记录。

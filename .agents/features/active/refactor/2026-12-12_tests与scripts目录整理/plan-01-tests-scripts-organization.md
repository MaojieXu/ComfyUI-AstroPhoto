# 测试、测试文档与脚本组织方案

依据：2026-12-12 的 9 路只读探查（当前 `tests/`、`scripts/`、前端、引用面、测试文档）+ 4 个参考项目（`reference/` 下实际 5 个克隆，其中 4 个与本题相关）的源码与配置核对。本文件只给方案，未移动或修改任何业务代码、测试和脚本。

用户已确定的三条方向：

1. 各 software 的测试独立存放——每个 software（各自的 extension 部分）在自己的目录内拥有 `tests/` 和测试文档，不进入根 `tests/`。
2. 前端可以独立组织文档——不同语言与工具链，按需维护自己的测试与文档。
3. `scripts/` 存放常用工程脚本——测试、测试数据、验收类脚本需要判定归属。

---

## 1. 当前结构与问题

### 1.1 规模与职责现状

| 位置 | 规模 | 实际职责 |
| --- | --- | --- |
| `tests/nodes/` | 8 py / 658 行 | V3 节点 Schema 与注册。**混装**：`test_node_definition.py`、`test_sources.py`、`test_extract_failures.py`、`test_cfa_extraction.py`、`test_resampling_registration.py` 测项目节点层；`test_background.py`、`test_rgb_composition.py`、`test_registration.py:147-176` 主测 Siril |
| `tests/backend/` | 99 py / 14 462 行 | 扁平后端单元与契约。其中 `test_siril*.py` 57 个属 software |
| `tests/integration/` | 24 py / 9 869 行 | aiohttp 真路由 + 临时 Data Root 的跨组件测试；含唯一 `-m host` 用例 |
| `tests/packaging/` | 8 py / 710 行 | 发行边界、文档导航、API 清单 |
| `tests/mcp/` | 31 py / 3 685 行 | MCP 工具与运行时，按 `domains/`、`protocol/`、`runtime/` 分 |
| `tests/host/` | 1 py | `node_components_smoke.py`，不在 `testpaths`，需手工运行 |
| `tests/` 根 | 2 py | `conftest.py`（宿主替身 + `PYTHONPATH`）、`library_http_report.py`（opt-in 插件） |
| `tests/nodes/siril_schema.json` | 4 874 行 | 66 节点 Schema 快照，**无生成器**，手工维护 |
| `src/frontend/tests/` | 63 文件 | 39 components + 11 host 契约 + 1 widget + 8 `.mjs` 真宿主脚本 + 4 共享替身 |
| `scripts/` | 11 脚本 / 1 466 行 | 发行、派生生成、测试资产、开发环境、调查证据五类混装 |

### 1.2 具体问题与依据

**P1-1 `tests/backend/test_siril.py`（1 966 行）把两层断言焊在同一文件。** 同一文件内既有项目层断言（`test_direct_local_fits_path:804` 测 `astrophoto.assets.library.locations.resolve_input`、`test_fits_inspection_validates_precision_metadata_and_truncation:1083`、`test_config_rejects_incompatible_version:1587` 测 `astrophoto.storage.config`），又有 software 层（`test_discover_windows_program_files_case:764`、`test_windows_runner_isolates_siril_from_msys_environment:1692`、`test_siril_session_reports_cleanup_failure:1934`）。这是"software 测试独立"最硬的一处阻断。

**P1-2 software 测试的归属在目录上完全不可见。** 57 个 `test_siril*.py` 与 42 个项目测试混在同一扁平目录；其中 16 个是纯 software（不 import 任何 `astrophoto.*`，如 `test_siril_session_cleanup.py` 只 import `astrophoto_software.siril.session`），41 个仅借 `astrophoto.storage.node_results.NodeResultStore`（37 处）与 `astrophoto.core.errors.StorageError`（4 处）作为替身载体。按用户方向 1，后 41 个的归属仍是 software，不是项目。

**P1-3 共享 fixture 让 software 测试离不开根 conftest。** `tests/conftest.py:27-132` 的 `extension` fixture 负责注入六套宿主替身并加载根 `__init__.py`；`tests/nodes/test_background.py:24`、`test_registration.py`、`test_rgb_composition.py` 都依赖它。software 测试移走时若不先解耦，会连带把根 conftest 拖进 `src/`。

**P1-4 快照被两棵树以相对路径直读。** `tests/nodes/siril_schema.json` 被 `tests/nodes/test_background.py:32`、`test_registration.py:173`、`test_rgb_composition.py:23`（`extension.root / "tests/nodes/siril_schema.json"`）与 `src/frontend/tests/host/siril-host.mjs:11`、`siril-presentation.mjs:8`（`new URL('../../../../tests/nodes/siril_schema.json')`）读取。移动快照会静默 ENOENT，且前端侧不受 pytest 覆盖。

**P2-1 项目级测试反向伸手进 software，但它们是接缝不是 software 测试。** `tests/backend/test_fits_png.py:10`（`astrophoto_software.siril.processing.prepare_fits`）、`tests/backend/test_storage_init.py:429`（`SirilBundle`）、`tests/integration/test_canvas_api.py:17-18`、`tests/integration/test_preview_result_routes.py:16`。这四处应保留在根，但需要一条显式规则把它们与 software 自己的测试区分开。

**P2-2 `tests/host/` 无归属。** 只在 `tests/host/node_components_smoke.py`，不在 `testpaths`，文档中零处提及（`docs/` 里 5 处 `tests/host` 全部指 `src/frontend/tests/host/`）。它与 `src/frontend/tests/host/` 只是目录名撞名，无代码关系（前者是 Python 节点执行冒烟，后者是浏览器脚本）。

**P2-3 前端测试与文档已基本自治，但缺一处声明。** `src/frontend/vitest.config.mts:25-32` 已自管 `include`、`setupFiles`、browser mode；`package.json:26-36` 有 7 条测试相关命令。问题是 `tsconfig.json:27` 的 `exclude` 含 `tests`，测试文件不做类型检查；`pnpm test` 隐含一次 `vite build`，与 `docs/development.md:84` 建议的 `exec vitest run` 并存，未说明关系。

**P2-4 测试文档重复与矛盾。** 门禁命令有 4 份（`AGENTS.md:96-105`、`docs/development.md:69-82`、`:98-103`、`:216-227`），其中同一文件内两处近乎逐行重复；业务测试入口有 3 份（`docs/README.md:9-17`、各 `docs/modules/*.md` 测试行、`docs/development.md:113-122`）。矛盾：`AGENTS.md:96-105` 的前端命令**没有** `test`，而 `docs/development.md:222-226` 要求 `test`/`check:build`/`check:proxy`；`docs/development.md:105` 只提 `tests/conftest.py`，但实际有第二个 autouse conftest `tests/mcp/conftest.py:6-9`。

**P2-5 测试环境门控与 fixture 无文档。** 实际存在 `ASTROPHOTO_SIRIL_TEST_CLI`（10 文件 58 处）、`ASTROPHOTO_TEST_SECOND_VOLUME`、`ASTROPHOTO_MIGRATION_EVIDENCE`、`ASTROPHOTO_BASELINE_WORKFLOW`、`COMFYUI_TEST_URL`，文档只覆盖后两个；`tests/nodes/siril_schema.json`、`scripts/seed_equipment_fixture.py`、`src/frontend/tests/host/fixtures.ts` 等夹具零处说明。

**P2-6 `scripts/` 五类混装，三个零调用方。** 发行（`release.py`）、派生（`api_inventory`/`render_api_reference`/`node_locales`）、测试资产（`generate`/`verify`/`import` + `seed_equipment_fixture`）、开发环境（`start_astrophoto_dev_host.ps1`）、调查证据（`pi_shell_probe/`）。零调用方：`check_node.py`（94 行，纯 tests 路径拼装的单节点跑测入口）、`test_performance_report.py`（130 行，文件名以 `test_` 开头，只因 `testpaths` 限定才未被收集）、`pi_shell_probe/`。

**P2-7 `scripts/` 已是测试的被测面。** 5 处 pytest 直接 import：`tests/packaging/test_api_inventory.py:12`（`from scripts.api_inventory import ...`）、`:116/:141`（`from scripts import render_api_reference`）、`tests/packaging/test_contents.py:12`、`tests/packaging/test_versions.py:5`（`from scripts.release import ...`）、`tests/nodes/test_registration.py:150`（`from scripts.node_locales import sync`）、`tests/integration/test_photography_library.py:1478`（`from scripts.import_library_test_assets import make_tasks`）。移动任何脚本都要同步这批 import 与 `pythonpath=["."]` 的命名空间包形态。

**P2-8 `scripts/` 内部裸导入约束。** `scripts/import_library_test_assets.py:22` 用 `from seed_equipment_fixture import ...`，隐含要求两者同目录且该目录在 `sys.path`（测试里靠 `monkeypatch.syspath_prepend`）。这两个文件必须成对移动。

---

## 2. 参考项目对比

`reference/` 下实际有 5 个克隆，与"组件独立测试"直接相关的是 4 个（`deepseek-harness` 与 `pi` 合并为同一维度）。

| 维度 | comfy-cli | comfy-mcp | ComfyUI_frontend | deepseek-harness / pi |
| --- | --- | --- | --- | --- |
| 测试目录 | `tests/comfy_cli/**` 逐模块镜像被测包（120 文件） | `tests/` 扁平 47 文件 + `contract/` + `e2e/` | 源旁同名 `.test.ts`（1 893 个）+ 独立 `browser_tests/`（Playwright） | 每包自带 `tests/`（deepseek）/ `test/`（pi） |
| 配置 | **零 pytest 配置**（无 ini、无 marker、无 addopts） | 唯一 ini：`addopts = "-m 'not e2e and not cli_contract'"` + 2 个 marker | 根 `vite.config.mts:937-1056` 的 3 个 projects + 13 份包级 `vitest.config.ts` | deepseek：单一根配置 glob 收编；pi：根 `projects` 列包配置 + 每包 `test` 脚本 |
| 共享 fixture | 三层 conftest，全 autouse，按**作用域**切（进程环境 / 单例与磁盘 / 子包策略） | **单一** `tests/conftest.py`（1 039 行）承载全部替身，硬规则"禁止手写 stub" | setup 按**关注点**拆 4 个文件（console/timer/network/app），每个 project 按需引用 | deepseek：`packages/test-support/*` 9 个包；pi：各包 `src/testing` 子路径导出 + `test/harness.ts` |
| 测试数据 | 就近 `fixtures/`，**不建集中 data 根**，用 `Path(__file__)` 定位 | 只有 1 个 `workflow_smoke.json`，其余 inline | `browser_tests/fixtures/{data,components,helpers,utils}` 四层 | 包内 `tests/fixtures` / `test/data` |
| 辅助脚本 | `scripts/check_*.py` 校验器 + `tests/scripts/test_*.py` 一一配对，CI 先脚本后测试 | 仅 `scripts/smoke.sh`（17 行，转发到 pytest） | `tools/repo-checks/vitestGuards.test.ts` **用测试守护测试基建** | deepseek：`scripts/run-gates.ts` 等；pi：`scripts/test-all.mjs`、`scripts/test-suite.sh` |
| CI 切分 | 按验证目的拆 job（pytest / build-and-test / gpu / litegraph） | PR 跑单元层；contract 每周定时跑，**明确不作 PR 门禁** | 单元 8 分片 + 包级 job + 合并阈值；E2E 16 分片 | deepseek：全量 + 2 shard + 覆盖率合并；pi：套件组矩阵 + `other` 自动发现兜底 |
| 测试文档 | `CONTRIBUTING.md` + 唯一的 `docs/TESTING-e2e.md` | `docs/agents/testing.md`（44 行）+ `AGENTS.md` 硬规则 | `docs/testing/*` + `docs/guidance/*` + `.agents/checks/*` | `docs/testing.md`（跨包集成位置一句话规定） |

**适用条件与可迁移经验**

1. **comfy-cli 的"镜像被测包"只在被测包本身扁平、模块数 70+ 时划算。** AstroPhoto 的 `src/astrophoto/` 有 9 个子包，镜像会得到与 `tests/mcp/` 现在同样的形状；真正可抄的是"就近 `fixtures/` + `Path(__file__)` 定位、不建集中 data 根"。
2. **comfy-mcp 的 marker 分层最贴合 AstroPhoto 的现状**：一条 `addopts` 就保证默认不触网，`-m e2e` 显式点开，比在目录约定之外再维护 `-m "not host"` 更省。它的"文档里的版本声明必须有真命令去证伪"（`test_cli_contract.py:71-96`）可直接用于 AstroPhoto 对宿主版本与 Siril CLI 的断言。
3. **ComfyUI_frontend 的 setup 按关注点拆 + guard test 守护基建**是最值得抄的两条。AstroPhoto 前端已是 Vitest browser mode，DOM 兼容层不需要抄，但 `vitest.network.setup.ts` 式的网络禁令与 `vitestGuards.test.ts` 式的"用测试保证 setup 没被漏挂"成本极低。
4. **deepseek-harness 与 pi 证明"每组件自带 tests/"必须配一个集中收编点**：deepseek 用根配置 glob（新增包零成本，但配置集中易冲突），pi 用根 `projects` 清单（新增包要加一行，但配置可自治）。AstroPhoto 当前只有一个 software，取 deepseek 侧——**目录自治、配置与 CI 集中在根**——风险最小。
5. **两个 monorepo 都没有根级 `tests/`**：跨包集成下沉到消费者（`apps/cli/tests/profiles/`、`packages/coding-agent/test/suite/`）。这提示 AstroPhoto 的根 `tests/` 必须只放"没有任何单一组件能容纳"的东西，否则会重新变成默认落点。

---

## 3. 目标目录结构

```
ComfyUI_AstroPhoto/
├── tests/                                  # 只放项目级与跨 software
│   ├── conftest.py                         # 保留：import 转发到 support/
│   ├── support/                            # 新增：共享 fixture 与替身（可被 software tests import）
│   │   ├── host_doubles.py                 # 从 tests/conftest.py 抽出 extension fixture
│   │   └── __init__.py
│   ├── library_http_report.py              # 保留（-p tests.library_http_report）
│   ├── nodes/                              # 项目节点声明与 Schema（移出 Siril 专属用例）
│   ├── backend/                            # 项目后端；Siril 用例已迁出
│   ├── integration/                        # 跨组件、真实路由、接缝测试（含 -m host）
│   ├── mcp/                                # 保留
│   ├── packaging/                          # 保留
│   └── host/                               # node_components_smoke.py（补进文档，不入 testpaths）
├── src/
│   ├── astrophoto/                         # 业务核心与 MCP（不变）
│   ├── astrophoto_software/
│   │   └── siril/
│   │       ├── tests/                      # 新增：Siril 自己的测试
│   │       │   ├── README.md               # Siril 测试文档（如何跑、环境变量、覆盖范围）
│   │       │   ├── conftest.py             # 通过 import 复用 tests/support
│   │       │   ├── fixtures/               # 就近夹具（含 siril_schema.json）
│   │       │   ├── nodes/                  # 节点契约（原 tests/nodes 的 Siril 部分）
│   │       │   ├── units/                  # 原 tests/backend/test_siril*.py
│   │       │   └── integration/            # 原 tests/integration/test_siril_api.py
│   │       └── ...（其余不变）
│   └── frontend/
│       ├── tests/                          # 已有；补 README.md 作为前端测试文档
│       │   └── README.md                   # 新增
│       ├── vitest.config.mts               # 已有
│       └── scripts/                        # 前端自己的 check:build/proxy/design
├── scripts/                                # 只放常用工程脚本
│   ├── release.py
│   ├── api_inventory.py
│   ├── render_api_reference.py
│   ├── node_locales.py
│   └── start_astrophoto_dev_host.ps1
├── tests/assets/                           # 新增：测试数据生产与校验（从 scripts/ 迁入）
│   ├── generate_library_test_assets.py
│   ├── verify_library_test_assets.py
│   ├── import_library_test_assets.py
│   └── seed_equipment_fixture.py
└── tests/tools/                            # 新增：测试执行工具
    └── test_performance_report.py
```

说明：

- `src/astrophoto_software/siril/tests/` 在 `src/` 内，因此**必须**加入发行排除（`.comfyignore`）与 `testpaths`，并确认 `release.py::check_registry` 的 `suffix != ".py"` 规则不会因目录内的 `README.md` 而失败（排除后不进 zip，规则不触发）。
- 前端测试文档放在包内（`src/frontend/tests/README.md`），`docs/modules/frontend.md:73-80` 只保留入口索引并链接过去，避免两处维护。
- `tests/support/` 是共享 fixture 的落点：两棵树的 `conftest.py` 各写一行 `from tests.support.host_doubles import extension  # noqa: F401` 即可。**不要用 `pytest_plugins`**——它只允许在 rootdir 的顶层 conftest 声明，在 `tests/conftest.py` 或 `src/**/tests/conftest.py` 里会被 pytest 拒绝。此写法已用探针实测：`src/**/tests/conftest.py` 里 import 的 fixture 能正常注册，且 `--confcutdir=tests` 不阻止同目录 conftest 加载；但 `src/**/tests/` 必须带 `__init__.py`，否则报 `ImportPathMismatchError: ('tests.conftest', ...)`。

---

## 4. 职责边界

| 测试类型 | 位置 | 判据 | 共享设施 |
| --- | --- | --- | --- |
| 单个 software 的行为 | `src/astrophoto_software/<name>/tests/` | 文件在删除该 software 后应当一起消失 | 自己的 `conftest.py`（从 `tests/support` import fixture）+ 自己的 `fixtures/` |
| 单个 software 的节点契约 | 同上，`tests/nodes/` 子目录 | 断言对象是该 software 的 `NODE_DEFINITIONS` / Schema | 同上 + 该 software 的 `fixtures/siril_schema.json` |
| 跨 software 集成 | 根 `tests/integration/` | 同时加载 ≥2 个 bundle，或断言"新增软件不改动已有软件" | 根 `tests/support/` |
| 宿主集成（真实 ComfyUI） | 根 `tests/integration/`（`-m host`）+ `tests/host/`（手工脚本） | 需要真实宿主进程或 ComfyUI API | 环境变量门控 |
| 项目级契约与打包 | 根 `tests/packaging/` | 发行内容、文档导航、API 清单、错误码登记 | `scripts/release.py`、`docs/api/inventory.json` |
| 业务核心（非 software） | 根 `tests/backend/`、`tests/nodes/`、`tests/mcp/` | 只测 `src/astrophoto/**` | 根 `tests/support/` |
| 前端组件与契约 | `src/frontend/tests/`（`.test.ts`，Vitest browser mode） | 组件渲染、请求失败、Widget 行为 | `tests/setup.ts`、`tests/host.ts`、`tests/host/fixtures.ts` |
| 前端真宿主 | `src/frontend/tests/host/*.mjs`（Playwright） | 需要真实宿主与浏览器 | 环境变量（`COMFYUI_TEST_URL` 等） |
| 测试数据生产 | `tests/assets/` | 生成、校验、导入合成素材与设备夹具 | 无（纯 argv 驱动） |
| 测试执行工具 | `tests/tools/` | 测量、跑批、报告 | 无 |

**共享 fixture 的组织规则**

1. 只有被 **≥2 个 software** 或 **software + 项目级** 同时使用的才进 `tests/support/`；单 software 专用的一律放该 software 的 `tests/conftest.py`。
2. `tests/support/` 内的模块不得 import 任何具体 software，只 import `src/astrophoto/**` 与标准库——否则共享层会反向依赖组件。
3. 夹具数据就近放置（`Path(__file__).parent / "fixtures"`），**不建集中 data 根**；唯一的例外是 `docs/api/inventory.json`，它是产品产物不是测试夹具。
4. 每个 fixture 的 docstring 写"不这么做会出现什么真实故障"，这是 comfy-cli 那套三层 autouse conftest 唯一能维护下来的原因。

---

## 5. 迁移清单

### 5.1 software 测试（Siril → `src/astrophoto_software/siril/tests/`）

| From | To | 原因 |
| --- | --- | --- |
| `tests/backend/test_siril_background_statistics.py`、`test_siril_edge_preserving.py`、`test_siril_gaussian_blur.py`、`test_siril_green_reduction.py`、`test_siril_linear_match.py`、`test_siril_median_filter.py`、`test_siril_memory_preview.py`、`test_siril_pcc.py`、`test_siril_pixel_limits.py`、`test_siril_pixel_thresholds.py`、`test_siril_preview_references.py`、`test_siril_process_tree.py`、`test_siril_replace_nonpositive.py`、`test_siril_session_cleanup.py`、`test_siril_spcc.py`、`test_siril_wavelet_adjust.py`（16 个纯 software） | `src/astrophoto_software/siril/tests/units/` | 不 import 任何 `astrophoto.*`，归属清楚 |
| `tests/backend/` 其余 `test_siril_*.py`（约 41 个，含 `test_siril.py` 的 software 部分） | 同上 | 仅借 `NodeResultStore`/`StorageError` 作替身载体，断言对象是 software 行为 |
| `tests/backend/test_siril.py` | **拆分**：software 断言 → `.../tests/units/`；项目层断言（`resolve_input`、`inspect_fits`、`storage.config` 相关）→ 新建 `tests/backend/test_siril_integration_points.py` | 单文件 1 966 行混两层，是本次唯一需要人工判断边界的地方 |
| `tests/integration/test_siril_api.py` | `src/astrophoto_software/siril/tests/integration/` | 测 `SirilBundle` 的 HTTP 路由，属 software 自己的用例；若判定为"路由表接缝"则留根（见 Q3） |
| `tests/nodes/test_background.py`、`test_rgb_composition.py`、`test_registration.py:147-176` 的 Siril 段 | `src/astrophoto_software/siril/tests/nodes/` | 断言对象是 Siril 节点声明 |
| `tests/nodes/siril_schema.json` | `src/astrophoto_software/siril/tests/fixtures/siril_schema.json` | 是 Siril 的 Schema 快照；必须同步改 5 处读取点（见 5.4） |

**保留在根 `tests/` 的接缝测试**（不改位置）：`tests/backend/test_fits_png.py`、`tests/backend/test_storage_init.py`、`tests/integration/test_canvas_api.py`、`tests/integration/test_preview_result_routes.py`。它们从项目侧验证"业务核心如何调用 software"，属跨层契约。

### 5.2 共享 fixture

| From | To | 原因 |
| --- | --- | --- |
| `tests/conftest.py:27-132` 的 `extension` fixture 实现 | `tests/support/host_doubles.py` | 让 software tests 可复用而不把根 conftest 拖进 `src/` |
| `tests/conftest.py` | 保留，改为 `from tests.support.host_doubles import extension  # noqa: F401` + `source_path` fixture | 根路径仍是项目级默认 |
| `tests/mcp/conftest.py:6-9` | 保留 | MCP 专属，文档补一句即可 |
| 新增 `src/astrophoto_software/siril/tests/conftest.py` | — | `from tests.support.host_doubles import extension`；Siril 专属 fixture 放这里；目录需带 `__init__.py` |

### 5.3 脚本与测试工具

| From | To | 原因 |
| --- | --- | --- |
| `scripts/generate_library_test_assets.py` | `tests/assets/` | 纯测试数据生成，无 `src`/`tests` 依赖 |
| `scripts/verify_library_test_assets.py` | `tests/assets/` | 同上 |
| `scripts/import_library_test_assets.py` | `tests/assets/` | 测试数据导入；与 `seed_equipment_fixture.py` 成对 |
| `scripts/seed_equipment_fixture.py` | `tests/assets/` | 被上一个文件裸 import，必须同目录 |
| `scripts/test_performance_report.py` | `tests/tools/` | 测试执行工具；同时改名去掉 `test_` 前缀（当前是收集陷阱） |
| `scripts/check_node.py` | **删除** | 零调用方；功能已被 pytest 选择器覆盖（`-k`/节点文件） |
| `scripts/pi_shell_probe/` | `.agents/evidence/pi-mcp-probe/` | 一次性调查证据，不属于可执行脚本 |
| `scripts/release.py`、`api_inventory.py`、`render_api_reference.py`、`node_locales.py`、`start_astrophoto_dev_host.ps1` | 保留 | 有活跃入口（CI、docs、pytest import） |

### 5.4 引用同步（移动的连带改动）

| 位置 | 改动 |
| --- | --- |
| `pyproject.toml:56-62` `testpaths` | 增加 `src/astrophoto_software/siril/tests` |
| `pyproject.toml:64` `addopts` | `--confcutdir=tests` 需核对对 `src/**/tests/` 的 conftest 发现行为；必要时去掉该参数或改为 rootdir |
| `pyproject.toml:66` `norecursedirs` | `frontend` → `src/frontend`（陈旧项），并确认不误伤 software tests |
| `pyproject.toml:85` `[tool.ruff] src` | 保持 `["src", "tests"]` 即可（software tests 已在 `src` 下） |
| `.comfyignore` | 新增 `src/astrophoto_software/*/tests/`；同步 `tests/assets/`、`tests/tools/` 已被 `tests/` 规则覆盖 |
| `scripts/release.py::check_registry` | 排除生效后无需改规则；补一条断言确认 `.../tests/` 不进 zip |
| `tests/packaging/test_contents.py:29,35` | 泄漏样本与 `"tests/"` 前缀断言补 software tests 路径 |
| `tests/nodes/test_background.py:32`、`test_registration.py:173`、`test_rgb_composition.py:23` | 快照路径改为 software tests 内的新位置（或改为相对 `conftest` 提供的常量） |
| `src/frontend/tests/host/siril-host.mjs:11`、`siril-presentation.mjs:8` | `../../../../tests/nodes/siril_schema.json` → 新位置 |
| `tests/packaging/test_api_inventory.py:12,116,141`、`test_contents.py:12`、`test_versions.py:5`、`tests/nodes/test_registration.py:150`、`tests/integration/test_photography_library.py:1478` | `from scripts.X` → `from tests.assets.X`（或 `tests.tools.X`） |
| `scripts/import_library_test_assets.py:22` | `from seed_equipment_fixture import` 随同目录移动后保持裸导入，或改为 `from tests.assets.seed_equipment_fixture import` 并去掉 `syspath_prepend` |
| `.github/workflows/ci.yml:36,38,42-44,53,55,56,58,61,62` | `scripts/release.py` 路径不变；`pytest` 目录参数改为包含 software tests 的新入口；`-p tests.library_http_report` 不变 |
| `docs/development.md:99-102,129,175,218-221` | 命令改为新入口；补 software tests 命令 |
| `docs/development.md:162-164` | 三条测试资产命令改为 `tests/assets/*` |
| `docs/development.md:61`、`docs/api/README.md:14,31-33`、`docs/README.md:77,84` | 脚本路径与相对链接同步 |
| `docs/` 16 条 + `.agents/skills/http-develop/` 4 条测试相对链接 | 改为新路径（`test_document_navigation.py` 会校验） |
| `AGENTS.md:96-105` | 与 `docs/development.md` 合并为单一命令块，或改为指向该节 |

### 5.5 测试文档的合并与保留

| 文档 | 处理 | 内容 |
| --- | --- | --- |
| `docs/development.md#测试分层与验证责任`（86-107） | **保留 + 精简** | 只留分层表、门控开关（marker 与环境变量清单）、fixture 位置三件事；命令统一到「常用命令」 |
| `docs/development.md:98-103` 与 `:216-227` | **合并为一处** | 现两处近乎逐行重复 |
| `docs/development.md:111-122` 业务入口表 | **降级** | 改为"案例索引"，不再复述层级语义 |
| `docs/README.md:9-17` 第三列的测试文件名 | **删除文件名** | 改为链接到对应模块页的测试行 |
| `docs/modules/siril.md:114` | **删除** | 与 `:174` 重复 |
| `docs/modules/*.md` 的"与下方测试入口"套话（`assets:99`、`equipment:59`、`storage:172`、`workflow:72`） | **统一为一句规则** 写在 `docs/development.md` | 消除 4 份变体 |
| `src/astrophoto_software/siril/tests/README.md` | **新增** | Siril 测试如何跑、`ASTROPHOTO_SIRIL_TEST_CLI` 等环境变量、覆盖范围与未覆盖项、与项目级测试的边界 |
| `src/frontend/tests/README.md` | **新增** | Vitest browser mode 与 8 个 `.mjs` 真宿主脚本的命令、前置、环境变量；与根 `tests/host/` 的消歧 |
| `docs/modules/frontend.md:73-80` | **保留索引** | 只留目录与 script 名，细节链接到包内 README |
| `docs/modules/siril.md` 测试行 | **改为指向包内 README** | 保留一行入口即可 |

---

## 6. 运行与验证

### 6.1 迁移后的测试入口

```sh
# 项目级（不含 software）
uv run pytest tests/nodes tests/backend tests/mcp tests/packaging
# 跨组件与宿主
uv run pytest tests/integration -m "not host"
uv run pytest tests/integration -m host            # 需要 COMFYUI_TEST_URL
# 单个 software
uv run pytest src/astrophoto_software/siril/tests
# 单个 software 的节点契约
uv run pytest src/astrophoto_software/siril/tests/nodes
# 全量（等价于现在的 uv run pytest）
uv run pytest
# 前端
pnpm -C src/frontend typecheck && pnpm -C src/frontend lint
pnpm -C src/frontend exec vitest run              # 只跑用例，不重复构建
pnpm -C src/frontend check:build && pnpm -C src/frontend check:proxy
# 测试数据
uv run python tests/assets/generate_library_test_assets.py .artifact/test-assets
uv run python tests/assets/verify_library_test_assets.py .artifact/test-assets
```

### 6.2 配置与 CI 调整

1. `pyproject.toml`：`testpaths` 增加 software tests；核对 `--confcutdir`；`norecursedirs` 修 `frontend`。
2. `.comfyignore`：排除 `src/astrophoto_software/*/tests/`。
3. `ci.yml`：岗位划分保持不变（单元 / 集成 / packaging / mcp / 前端），只在单元岗位加一条 software tests 命令；新增断言"归档不含 `tests/` 与 `src/**/tests/`"。
4. `docs/development.md`：命令块改为新入口；补 fixture 与环境变量清单。
5. `AGENTS.md`：命令改为引用 `docs/development.md`，消除与它的范围分歧。

### 6.3 如何确认没有遗漏、重复收集或改变验证范围

1. **收集清单比对**（迁移前后各跑一次）：
   ```sh
   uv run pytest --collect-only -q | sort > .artifact/collect-before.txt
   uv run pytest --collect-only -q | sort > .artifact/collect-after.txt
   diff .artifact/collect-before.txt .artifact/collect-after.txt
   ```
   允许的差异只有**路径前缀变化**（`tests/backend/test_siril_x.py` → `src/astrophoto_software/siril/tests/units/test_siril_x.py`）。任何行数增减都必须能逐条解释。
2. **用例数与跳过数**：迁移前基线 `1581 passed / 59 skipped`；迁移后应完全一致，除非有明确记录的删除项（`check_node.py` 无对应用例，不影响）。
3. **重复收集检测**：`uv run pytest --collect-only -q | sort | uniq -d` 必须为空（software tests 与根 tests 若同名同路径会在此暴露）。
4. **范围未缩小**：对每个 `-m`/环境变量门控跑一次，确认 skip 原因与迁移前一致（`ASTROPHOTO_SIRIL_TEST_CLI` 缺失时仍是 skip 而非 fail）。
5. **发行未混入**：`uv run python scripts/release.py registry` + 解压检查不含 `tests/`、`src/**/tests/`；`tests/packaging/test_contents.py` 补对应断言。
6. **文档导航**：`uv run pytest tests/packaging/test_document_navigation.py`。
7. **Ruff**：`uv run ruff check src tests scripts __init__.py`。

---

## 7. 待你决定的方向

以下影响长期结构或产品架构，需要你拍板；常规文件归属与实现细节我已在上面自行判断。

**D1 software tests 放在 `src/` 内还是根 `tests/` 下。**

- 选项 A：`src/astrophoto_software/siril/tests/`（本方案采用）。字面满足"每个 software 内部拥有自己的 tests/"；代价是测试进入源码树，需要发行排除，且 `src/` 的语义从"运行时源码"变成"组件包（含测试）"。
- 选项 B：`tests/software/siril/`。仍满足"不纳入项目根 tests/ 的默认收集"（通过独立 `testpaths` 与目录隔离），但不进发行包，`src/` 语义不变；代价是"独立存放"体现在根测试树的子树而不是组件内部。
- 建议：**A**，因为用户方向 1 明确写的是"每个 software 在内部拥有自己的 tests/"，B 会让"组件自治"打折扣。若你更看重 `src/` 纯净，选 B，迁移量相同。

**D2 根 `tests/` 的目录命名是否改造。**

- 选项 A：保持不变（`nodes/backend/integration/mcp/packaging`），只把 software 用例移走。
- 选项 B：改为按被测对象（`tests/astrophoto/{assets,equipment,storage,...}`），与 `src/astrophoto` 镜像。
- 建议：**A 先做、B 暂缓**。本次的核心是"组件自治"，根 `tests/` 的命名与 software 迁移正交；一次动两件事会让收集清单无法逐条解释。B 可作为后续独立 Feature。

**D3 `tests/integration/test_siril_api.py` 的归属。**

- 选项 A：随 software 走（测 `SirilBundle` 的路由）。
- 选项 B：留根（它是"业务核心路由表 × software bundle"的接缝）。
- 建议：**B**。它加载 `astrophoto.api.routes` 并断言整张路由表，删掉 software 后这个文件仍有意义（断言"没有 software 时不注册 Siril 路由"）。若你希望 software 完全自洽，选 A 并把接缝断言拆出一条留在根。

**D4 `tests/backend/test_siril.py` 的拆分方式。**

- 选项 A：按断言对象拆成两个文件（software 一份、项目层一份）。
- 选项 B：整个文件随 software 走，项目层断言另写新文件。
- 建议：**A**。B 会丢失"项目层如何调用 software"的成对证据。

**D5 共享 fixture 的实现方式。**

- 选项 A：`tests/support/` 模块 + 两处 conftest 各写一行 import（本方案采用）。
- 选项 B：software tests 复制一份精简 fixture。
- 建议：**A**。B 会在新增第二个 software 时立刻复制第三份。

**D6 `check_node.py`、`test_performance_report.py`、`pi_shell_probe/` 的处置。**

- 选项 A：按本方案——删除 `check_node.py`、`test_performance_report.py` 移入 `tests/tools/`、`pi_shell_probe/` 移入 `.agents/evidence/`。
- 选项 B：全部保留在 `scripts/`，只补文档入口。
- 建议：**A**。三者当前都无调用方，保留只会让"scripts/ 存放常用工程脚本"这条方向继续被稀释。若你想保留 `check_node.py` 的单节点快跑能力，可以改为 `tests/tools/check_node.py` 并补一条 docs 入口。

**D7 测试文档是否允许放在包内（`src/**/tests/README.md`）。**

- 选项 A：允许，项目 `docs/` 只留索引与边界规则（本方案采用）。
- 选项 B：全部集中在 `docs/`，包内不放文档。
- 建议：**A**。用户方向 1 与 2 都要求组件拥有自己的测试文档；集中式会让 `docs/` 继续承担它已经在承担的重复（第 1.2 节 P2-4）。

---

## 附：本次探查的未覆盖项

- 未实际运行任何参考项目的测试或 CI（结论来自配置与脚本文本）。
- 9 路探查中的 `scripts/` 盘点在接近结束时出现一次 bash 调用超时告警，其结论已用独立 `find`/`grep` 复核，未发现与报告冲突。
- `tests/backend/test_siril.py` 1966 行的逐用例归类只做了抽样（项目层 3 处、software 层 3 处已核实），拆分时需逐用例确认。
- `--confcutdir=tests` 对 `src/**/tests/conftest.py` 的实际发现行为未实测，属实现阶段第一件要验证的事。

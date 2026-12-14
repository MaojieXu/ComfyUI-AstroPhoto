# Code Context

只读盘点 `custom_nodes/ComfyUI_AstroPhoto/tests`（2026-12-12 当前工作树，未运行任何测试）。所有结论来自静态阅读与 `grep`/`find`。

## Files Retrieved
1. `pyproject.toml` (lines 54-66) - pytest 配置：`testpaths`、`markers`、`addopts`、`pythonpath`
2. `tests/conftest.py` (lines 1-132) - 唯一项目级共享设施：`PYTHONPATH` 注入 + `extension` 宿主替身 fixture
3. `tests/mcp/conftest.py` (lines 1-25) - MCP 专属三件套（日志根隔离、`server`、`business_tools`）
4. `tests/library_http_report.py` (lines 1-81) - opt-in pytest 插件，读 `docs/api/inventory.json` 出覆盖率报告
5. `tests/host/node_components_smoke.py` (lines 1-62) - 非 pytest 的真实宿主冒烟脚本（不在 `testpaths`）
6. `tests/nodes/test_background.py` (lines 11, 32) / `tests/nodes/test_registration.py` (lines 147-176) / `tests/nodes/test_rgb_composition.py` (lines 23, 39) - `siril_schema.json` 的三个读取点
7. `tests/backend/test_siril.py` (lines 1-33, 819-845, 1966 行) - 最大的混合体：项目运行时 + software 处理
8. `tests/integration/test_library_http_contracts.py` (lines 1-17) - 唯一的跨目录 pytest 导入
9. `tests/integration/test_unified_asset_removal.py` (line 13) - 第二处跨目录导入
10. `tests/packaging/test_contents.py` (lines 15-70, 118-164) - 发行边界测试，硬编码 `tests/` 前缀
11. `tests/integration/test_host_runtime.py` (lines 1-23) - 唯一 `@pytest.mark.host` + `COMFYUI_TEST_URL`
12. `.agents/features/completed/refactor/2026-12-12_tests与scripts目录整理/log.md` (lines 20-60) - 同主题的在办 Feature，含现状基线（与本报告一致）

## 1) 各子目录职责与实际内容

| 目录 | pytest 文件数 | 职责（实际内容） |
| --- | --- | --- |
| `tests/nodes/` | 8 | V3 节点 Schema/注册/预览。**混装**：`test_node_definition.py`、`test_sources.py`、`test_extract_failures.py`、`test_cfa_extraction.py`、`test_resampling_registration.py` 测项目节点层；`test_background.py`、`test_rgb_composition.py`、`test_registration.py` 主体测 Siril |
| `tests/backend/` | 99（其中 `test_siril*.py` 57 个） | 扁平的后端单元/契约。**大头是 software**；见下面判定表 |
| `tests/integration/` | 24 | aiohttp 真路由 + 临时 Data Root 的跨组件测试；含唯一 host 用例 |
| `tests/packaging/` | 8 | 发行/文档/清单边界，按设计同时触达两个层 |
| `tests/mcp/` | 30（按 `domains/`、`protocol/`、`runtime/` 三层） | MCP 工具与运行时，全部项目级 |
| `tests/host/` | 0（1 个非 pytest 脚本） | `node_components_smoke.py`，不在 `testpaths`，需手工运行 |

### software 专属（测 `src/astrophoto_software/siril`）而非项目级

- **纯 software（不 import 任何 `astrophoto.*`）**，16 个：`tests/backend/test_siril_background_statistics.py`、`test_siril_edge_preserving.py`、`test_siril_gaussian_blur.py`、`test_siril_green_reduction.py`、`test_siril_linear_match.py`、`test_siril_median_filter.py`、`test_siril_memory_preview.py`、`test_siril_pcc.py`、`test_siril_pixel_limits.py`、`test_siril_pixel_thresholds.py`、`test_siril_preview_references.py`、`test_siril_process_tree.py`、`test_siril_replace_nonpositive.py`、`test_siril_session_cleanup.py`、`test_siril_spcc.py`、`test_siril_wavelet_adjust.py`。
  证据：`grep -cE "^from astrophoto\." tests/backend/test_siril*.py` 全为 0，例如 `tests/backend/test_siril_session_cleanup.py:1` 只 import `astrophoto_software.siril.session`。
- **software 主导，但依赖项目运行时契约**（约 41 个 `test_siril_*.py`）：共同点是从项目 `astrophoto.storage.node_results` 取 `NodeResultStore`（37 处）与 `astrophoto.core.errors.StorageError`（4 处）。例：`tests/backend/test_siril_asinh.py:10-12`、`tests/backend/test_siril_pixel_failure.py:1-8`。这些文件测的行为（命令拼装、失败后保留旧结果、scope 归属）属于 software 节点实现，项目模块只是替身载体。
- **software 集成**：`tests/integration/test_siril_api.py:1-19`（`SirilBundle` + `astrophoto.api.routes`，411 行）。它是项目 route 表与 software bundle 的接缝测试，跨两层。
- **software 节点契约**：`tests/nodes/test_background.py`、`tests/nodes/test_rgb_composition.py`、以及 `tests/nodes/test_registration.py:147-176` 的 Siril 段落。

### 项目级（不应随 software 走）

`tests/backend/` 其余 42 个文件全部无 `astrophoto_software` 引用（`test_storage*`、`test_projects.py`、`test_source_scan.py`、`test_node_results.py`、`test_preview_stretch.py`、`test_runlog.py` 等），以及 `tests/mcp/` 全部、`tests/integration/` 除 `test_siril_api.py` 外全部、`tests/packaging/` 全部、`tests/nodes/` 中的 `test_node_definition.py` / `test_sources.py` / `test_extract_failures.py`。

两处「项目级文件里伸手进 software」的少数派，属于接缝而非 software 测试：
- `tests/backend/test_fits_png.py:10`（`from astrophoto_software.siril.processing import prepare_fits`）
- `tests/backend/test_storage_init.py:429`（`from astrophoto_software.siril.bundle import SirilBundle`）
- `tests/integration/test_canvas_api.py:17-18`、`tests/integration/test_preview_result_routes.py:16`（`SirilBundle` / `previews`）

## 2) 共享设施

**`tests/conftest.py`（132 行，被 `--confcutdir=tests` 罩住全部 5 个 testpaths 目录）**
- `source_path`（`tests/conftest.py:12-24`）：session 级 `autouse`，把 `<root>/src` 前置进 `os.environ["PYTHONPATH"]`，供子进程用例继承。
- `extension`（`tests/conftest.py:27-132`）：函数级，`HOME`/`USERPROFILE` 重定向到 `tmp_path`，然后往 `sys.modules` 里塞 `comfy_api` / `comfy_api.latest` / `comfy_execution` / `folder_paths` / `nodes` / `server` 六套替身，再用 `importlib.util.spec_from_file_location` 加载仓库根 `__init__.py`，yield `SimpleNamespace(module, host, root, routes, registry, home)`，finally 关掉每条 route 上的 `astrophoto_runtime` 生命周期并清掉 `astrophoto_extension_test.*` 子模块。
- 依赖方（`grep -rn "extension"` 使用点）：`tests/nodes/*`（全部 8 个）、`tests/integration/test_node_components.py:22,66,126,227,286`、`tests/packaging/test_api_inventory.py:23`、`tests/packaging/test_frontend_translation_keys.py`、`tests/backend/test_node_cache_identity.py` 等。**software 节点测试（`test_background.py:24`、`test_registration.py`、`test_rgb_composition.py`）也依赖它**——这是把 software 测试外移时最硬的一根线。

**`tests/mcp/conftest.py`（25 行）**
- `isolated_log_root`（`:7-9`，autouse）：`ASTROPHOTO_MCP_LOG_DATA_ROOT` → `tmp_path`。
- `server`（`:12-15`）：`create_server("http://127.0.0.1:1")`，不建连接。
- `business_tools`（`:18-25`）：经 `list_tool_categories` + `list_category_tools` 聚合出工具清单。
- 仅作用于 `tests/mcp/**`；`tests/integration/test_library_mcp.py:27` 与 `tests/mcp/runtime/logging/test_http_logging.py:14`、`test_log_handover.py:60` 自己再设一次同名环境变量（重复）。

**`tests/library_http_report.py`（81 行）**
- opt-in pytest 插件，**不在** `addopts` 里；靠 `-p tests.library_http_report --library-http-report PATH` 加载（`:1-5` docstring、`:31-36` `pytest_addoption`）。
- 机制：`monkeypatch.setattr(TestServer, "__init__")` 给每个 app 挂 `on_response_prepare`（`:47-56`），用 handler 上的 `astrophoto_route` spec 匹配 `LIBRARY_GROUPS = ("assets", "direct-import", "library", "catalog", "equipment")`（`:17`、`:20-28`）。
- 会话结束读 `docs/api/inventory.json` 求 `http` 段做覆盖对账，缺路由则把 exitstatus 改判失败（`:62-81`）。
- 依赖方：`tests/integration/test_library_http_contracts.py:16`（直接 import 其 `observe_library_response` 并自测）、`docs/development.md:129`（命令入口）。

## 3) 测试数据与快照

| 文件 | 位置 | 读者 |
| --- | --- | --- |
| `siril_schema.json`（4874 行，66 节点 Schema 快照） | `tests/nodes/siril_schema.json` | `tests/nodes/test_background.py:32`、`tests/nodes/test_registration.py:173`、`tests/nodes/test_rgb_composition.py:23`（均经 `extension.root / "tests/nodes/siril_schema.json"` 硬编码字符串路径）；**外部读者**：`src/frontend/tests/host/siril-host.mjs:11`、`src/frontend/tests/host/siril-presentation.mjs:8`（`new URL('../../../../tests/nodes/siril_schema.json', import.meta.url)`） |
| `docs/api/inventory.json` | `docs/api/` | `tests/packaging/test_api_inventory.py:11`、`tests/library_http_report.py:63` |
| 无生成器 | — | `grep siril_schema` 全仓库仅见读者与历史 Feature 记录；`.agents/features/abandoned/research/.../plan-01-quick-registration.md:31` 明确「应生成，现为手工维护」 |
| 其他夹具 | 无独立目录 | `tests/packaging/test_contents.py:15-17` 用 `tmp_path_factory` 现建 `shared_registry`；`tests/backend/test_siril.py:819-845` 现建 `sample`/`bundle`/`storage`；无二进制测试资产入库 |

## 4) marker 与环境变量

- 唯一自定义 marker：`host`（`pyproject.toml:63`），仅 `tests/integration/test_host_runtime.py:10` 使用；`grep -rn "mark.host"` 只此一处。`docs/development.md:175` 给出 `uv run pytest tests/integration -m host`。
- `host` 用例靠 `COMFYUI_TEST_URL` 自跳过（`tests/integration/test_host_runtime.py:11-13`），marker 本身不做筛选以外的任何事。
- 其余 env：`ASTROPHOTO_SIRIL_TEST_CLI`（10 个文件，58 处，无 CLI 即 skip：`tests/backend/test_siril.py:63` 等）；`ASTROPHOTO_TEST_SECOND_VOLUME`（`tests/backend/test_storage.py:912`）、`ASTROPHOTO_TEST_BACKUP_VOLUME`（`tests/backend/test_storage_reset.py:332,356`）；`ASTROPHOTO_MCP_LOG_DATA_ROOT`（见 §2）；`ASTROPHOTO_HOME`（`tests/backend/test_core.py:38,46`）；`XDG_DATA_HOME`（`tests/backend/test_siril.py:873,1415,1450,1500`）；`COMFYUI_URL`（`tests/packaging/test_api_inventory.py:86`）。
- 硬编码机器路径而非 env：`tests/backend/test_siril_pixel_limits.py:16`、`tests/backend/test_siril_gaussian_blur.py:48` 之外还有数个 `Path("C:/Program Files/Siril/bin/siril-cli.exe")` 直接判断存在性。
- `pyproject.toml:64` 的 `addopts = "... -p mcp"`：当前环境 `pytest11` entry points 只有 `anyio`、`platformdirs`，**没有名为 `mcp` 的 pytest 插件**，`-p mcp` 实际只是把 `mcp` 包当无钩子模块导入。

## 5) 导入依赖与跨目录引用

- pytest 配置侧：`pythonpath = ["src", "."]`（`pyproject.toml:65`）使 `tests.*` 可被 import（`.` 在 path 上），`--import-mode=importlib` 避免了同名模块冲突。
- 仅两处真正的跨目录 pytest 导入，都在 integration：
  - `tests/integration/test_library_http_contracts.py:13-16` → `tests.integration.test_photography_library`（借 `AGENT, BASE, BROWSER, import_items, library_client, request, wait_import`）+ `tests.library_http_report`
  - `tests/integration/test_unified_asset_removal.py:13` → `tests.integration.test_photography_library`（借 `capture_equipment, import_items, library_client, request`）
  即 `tests/integration/test_photography_library.py`（2255 行）事实上是 integration 层的私有 helper 库。
- fixture 层面的隐式依赖：`sample`/`bundle`/`storage` 只定义在 `tests/backend/test_siril.py:819-845`，被同文件 60+ 个用例共用，**不跨文件**；`tests/backend/test_storage*.py` 各自定义同名 `storage`/`service` fixture（`test_storage.py:25`、`test_storage_failure_evidence.py:15`、`test_storage_init.py:30`、`test_storage_reset.py:25`、`tests/integration/test_storage_init.py:37,65`、`tests/nodes/test_extract_failures.py:13`），同名不同义。
- 源码侧都是绝对 import（`from astrophoto_software.siril...`），无相对 import、无 `sys.path` 手改（除 `tests/host/node_components_smoke.py:19` 自己 `sys.path.insert`）。
- 文档反向引用（移动测试要同步）：`docs/api/http/contracts.md:42,73,110,175`、`docs/api/mcp/contracts.md:18,54,116,152`、`docs/development.md:93-122,218-229`、`docs/modules/assets.md:107`。

## 6) 明显的重复与职责混杂

1. **`tests/backend/test_siril.py`（1966 行）单体混杂**：同一文件里既有项目层断言（`test_direct_local_fits_path:804` 测 `astrophoto.assets.library.locations.resolve_input` + `astrophoto.assets.fits.inspect_fits`；`test_fits_inspection_validates_precision_metadata_and_truncation:1083`；`test_config_rejects_incompatible_version:1587` 测 `astrophoto.storage.config`），又有 software 层的窗口探测/进程树/会话清理（`test_discover_windows_program_files_case:764`、`test_windows_runner_isolates_siril_from_msys_environment:1692`、`test_siril_session_reports_cleanup_failure:1934`）。它是「软件测试 + 项目运行时」两根轴的最大纠缠点。
2. **`tests/backend/test_siril_pixel_failure.py:13-35`** 用 parametrize 把 `region_fill`/`pixel_limits`/`replace_nonpositive`/`pixel_thresholds` 四个模块的「失败保留旧结果」行为压成一个用例，而 `tests/backend/test_siril_region_fill.py`、`test_siril_pixel_limits.py`、`test_siril_replace_nonpositive.py`、`test_siril_pixel_thresholds.py` 又各自单测同一批模块——同一模块的用例分居两处。
3. **`tests/nodes/test_registration.py`** 一个文件同时承担：项目节点双语词条（`:11-28`）、项目文档覆盖（`:31-36`）、Siril 命令表数量与 66 节点集合（`:150-170`）、`siril_schema.json` 全量快照（`:173-176`）、`scripts.node_locales.sync`（`:152`）。`tests/nodes/test_cfa_extraction.py` / `test_resampling_registration.py` / `test_background.py` / `test_rgb_composition.py` 是它按节点拆出的碎片，两套 Schema 断言方式（快照 vs 字段列表）并存。
4. **`tests/integration/test_canvas_api.py:17-18` 与 `tests/integration/test_preview_result_routes.py:16`**：两者都拿 `SirilBundle` 造 runtime，前者 458 行覆盖画布+预览，后者 101 行覆盖预览路由，预览发布职责重叠。
5. **MCP 日志根隔离三处并存**：`tests/mcp/conftest.py:7-9`（autouse）、`tests/integration/test_library_mcp.py:27`、`tests/mcp/runtime/logging/test_http_logging.py:14`、`test_log_handover.py:60` 各写一遍 `monkeypatch.setenv("ASTROPHOTO_MCP_LOG_DATA_ROOT", ...)`。
6. **`storage` fixture 六份同名实现**（见 §5），语义各不相同（项目 storage vs Siril storage）。
7. **`tests/packaging/test_contents.py:29`** 的 leak 参数硬编码了将被移动的路径：`"tests/mcp/leaked.py"`，且 `:37` 断言 `not any(name.startswith(("reference/", "src/frontend/", "tests/", ...)))` —— 移动 `tests/` 结构时必须同改。

## Architecture

```
pyproject [tool.pytest.ini_options]
  testpaths: nodes, packaging, backend, integration, mcp     (tests/host 不在其中)
  addopts: --import-mode=importlib --confcutdir=tests -p mcp
  pythonpath: src, .
        │
        ├─ tests/conftest.py         ← 对全部 5 个目录生效（confcutdir=tests）
        │     source_path (session,autouse) + extension (宿主替身)
        │
        ├─ tests/mcp/conftest.py     ← 只在 tests/mcp/**
        └─ tests/library_http_report.py  ← 仅 -p 显式加载

被测量对象:
  src/astrophoto/**          → backend(42) + integration(23) + mcp(30) + nodes(5) + packaging
  src/astrophoto_software/siril/** → backend(57, 其中16纯) + integration/test_siril_api.py + nodes(3)
  两层接缝                 → fits_png / storage_init / canvas_api / preview_result_routes
```

数据流：`extension` fixture 加载根 `__init__.py` → `comfy_entrypoint()` → V3 节点列表 → 与 `tests/nodes/siril_schema.json` 比对；software 用例多数绕过 extension，直接用 `SimpleNamespace` 造 runtime + `NodeResultStore` 调 `astrophoto_software.siril.nodes.*` 的 `*_command` / `*_image` 函数。

## Start Here

`tests/backend/test_siril.py` —— 开头 33 行 import 就展示了两层纠缠，819-845 行的 fixture 决定了 software 测试与项目运行时的耦合方式；先读它再读 `tests/backend/test_siril_session_cleanup.py`（18 行纯 software 的反例），即可看清「哪些能干净地跟着 software 走」。

---

## 结论：若按「software 自己的 tests/」搬迁

**属于 software（可动）**：`tests/backend/test_siril*.py` 57 个（16 个纯 software + 41 个仅借 `NodeResultStore`/`StorageError`）、`tests/integration/test_siril_api.py`、`tests/nodes/{test_background,test_rgb_composition}.py`、`test_registration.py:147-176` 的 Siril 段、`tests/nodes/siril_schema.json`。

**属于项目级（留）**：`tests/backend` 其余 42 个、`tests/mcp/**` 30 个、`tests/integration` 其余 23 个、`tests/packaging/**` 8 个、`tests/nodes/{test_node_definition,test_sources,test_extract_failures,test_cfa_extraction}.py`、`tests/conftest.py`、`tests/library_http_report.py`、`tests/host/`。

**必须先解决的三根线**：① `extension` fixture 在 `tests/conftest.py`，software 节点用例依赖它；② `test_siril.py` 里项目层断言（`resolve_input`/`inspect_fits`/`storage.config`）要留在项目侧；③ `src/frontend/tests/host/*.mjs:11,8` 相对路径读 `tests/nodes/siril_schema.json`，移动快照会静默 ENOENT。

**残留风险**：`pyproject.toml:64` 的 `-p mcp` 疑似失效残留；`.agents/features/completed/refactor/2026-12-12_tests与scripts目录整理/log.md:31` 称 `tests/host/` 有 15 个 `.mjs`/`.ts`，实际只剩 1 个 `.py`（该基线已过期）。

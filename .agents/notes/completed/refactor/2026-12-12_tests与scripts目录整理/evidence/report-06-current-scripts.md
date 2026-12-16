# scripts/ 现状盘点（只读，未修改任何文件）

仓库根：`C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0/custom_nodes/ComfyUI_AstroPhoto`
共 10 个 `.py`（1466 行）+ 1 个 `.ps1` + 1 个目录；全部被 git 跟踪（`git ls-files scripts`）。`scripts/` 无 `__init__.py`（靠命名空间包 + `pyproject.toml:65 pythonpath = ["src", "."]` 支持 `python -m scripts.*`），`.comfyignore` 整体排除 `scripts/`（不进入 Registry 包）。

## 逐条目表

| 条目 | 1) 做什么（关键入口） | 2) 实际调用方（文件:行） | 3) 类别 | 4) 对 tests/ 、src/ 的依赖与 ROOT/sys.path 计算 |
| --- | --- | --- | --- | --- |
| `api_inventory.py` (133) | 在进程内注册宿主 HTTP 路由并连本机 MCP 枚举工具目录，导出 JSON 清单。入口 `main()` :119；`http_inventory()` :65、`async schemas()` :97、`registered_routes()` :27 | `docs/api/README.md:14`（说明来源）、`:33`（`uv run python -m scripts.api_inventory --output docs/api/inventory.json`）；`tests/packaging/test_api_inventory.py:12`（`from scripts.api_inventory import BASE, ROOT, http_inventory, registered_routes, schemas`，:16/:32/:42/:85 用其对照 `docs/api/inventory.json`）；`docs/development.md:96`（登记为打包与契约测试的一部分） | 派生生成（并作为测试的被测模块） | 依赖 `src/`：`ROOT = parents[1]` :18，`sys.path.insert(0, ROOT/"src")` :20，导入 `astrophoto.api.routes`、`astrophoto.mcp.server`、`astrophoto_software.siril.bundle` :22-24；:87 `rglob` 扫 `ROOT/"src/astrophoto/mcp/tools"`。不依赖 `tests/`。 |
| `check_node.py` (94) | 对一个节点跑「契约测试 + 定向测试 + 可选前端 Vitest」。入口 `main()` :56；映射表 `BACKEND` :19、`NODE_TESTS` :34、`FRONTEND` :28 | **无外部调用方**（`docs/`、`tests/`、`src/`、CI、`pyproject.toml` 全部零命中，仅 `.agents/features/` 历史日志提及）。内部反向依赖：它自己调 `python -m scripts.node_locales --check` :60 | 测试执行（单节点手动检查入口） | 依赖 `src/`：`ROOT = parents[1]` :10，`sys.path.insert(ROOT/"src")` :12，导入 `astrophoto_software.siril.registry` :14。强依赖 `tests/`：硬编码 `tests/nodes/test_registration.py`、`tests/integration/test_siril_api.py` :66，`tests/backend/test_siril_*.py` :68-84，`tests/nodes/*` :70/:76/:80；另硬编码前端 `src/frontend` + `tests/components|widgets/*.test.ts` :29-31、:90。`run()` 用 `cwd=ROOT` :53，产物写 `ROOT/.artifact` :61。 |
| `generate_library_test_assets.py` (180) | 生成合成素材库夹具（14 组 FITS + 视频 + `manifest.json`）。入口 `main()` :46；数据表 `GROUPS` :18、`GROUP_EQUIPMENT` :34 | `docs/development.md:162`（`scripts/generate_library_test_assets.py .artifact/test-assets`） | 测试资产（生成器） | **不依赖** `src/`、`tests/`：无 `ROOT`、无 `sys.path` 注入，只用 `numpy`/`astropy.io.fits`/`imageio_ffmpeg`；输出目录由 argv 决定。 |
| `import_library_test_assets.py` (266) | 按 manifest 通过本地 HTTP API 导入夹具（`--execute` 前只打印计划）。入口 `main()` :165；`make_tasks()` :77、`seed_equipment()` :129、`safe_path()` :55 | `docs/development.md:164`；`tests/integration/test_photography_library.py:1476-1478`（`monkeypatch.syspath_prepend(.../"scripts")` 后 `from scripts.import_library_test_assets import make_tasks`） | 测试资产（导入执行）+ 集成夹具逻辑 | **不依赖** `src/`、`tests/` 路径：无 `ROOT`、无 `sys.path` 注入。但 :22 `from seed_equipment_fixture import ...` 是**裸同级导入**，隐含要求「脚本所在目录在 `sys.path` 上」（即 `python scripts/import_library_test_assets.py` 或测试里的 `syspath_prepend`），`python -m scripts.import_library_test_assets` 会失败。仅经 HTTP 访问 `127.0.0.1:8188/astrophoto/v1` :26。 |
| `node_locales.py` (56) | 由节点声明同步中文 `locales/zh/nodeDefs.json` 与 `locales/{en,zh}/main.json` 的 `nodeCategories`；`--check` 只校验。入口 `sync(check=False)` :24、`localized_definitions()` :19 | `tests/nodes/test_registration.py:150`（`from scripts.node_locales import sync`，pytest 门禁）；`docs/modules/frontend.md:48`（说明由该脚本生成并由 pytest 校验）；`check_node.py:60`（`-m scripts.node_locales --check`）；`.agents/skills/comfy-frontend/references/host-routes.md:50`（文档引用，且路径已过期写作 `siril_locales.py`） | 派生生成（+ 测试门禁依赖） | 依赖 `src/`：`ROOT = parents[1]` :8，`sys.path.insert(ROOT/"src")` :10，导入 `astrophoto.nodes.registry`、`astrophoto_software.siril.*` :12-14。写 `ROOT/"locales"` :16、`LOCALES.parent` :36。不依赖 `tests/`。 |
| `release.py` (197) | 版本同步/校验、按 `.comfyignore` 收集文件、构建并检查 Registry ZIP。`main()` :178（子命令 `sync/check/registry/artifacts`）；`check_versions()` :41、`registry_files()` :64、`check_registry()` :77、`build_registry()` :139 | CI：`.github/workflows/ci.yml:56`（`check`）、`:58`（`check --tag`）、`:60-62`（`registry` + `artifacts`）；`.github/workflows/release.yml:34-35`（`artifacts`）。pytest：`tests/packaging/test_contents.py:12`、`tests/packaging/test_versions.py:5`（`from scripts.release import ...`）。文档：`docs/development.md:248-253`、`docs/README.md:19` | 发行 | 依赖 `src/`：`ROOT = parents[1]` :19，`sys.path.insert(ROOT/"src")` :21；`check_registry()` 内联 `from astrophoto.nodes.registry import NODE_DEFINITIONS` :79，并硬编码 `src/**` 必需文件白名单 :81-118。读 `ROOT/pyproject.toml` :37、`ROOT/.comfyignore` :67，`git ls-files` cwd=root :68。不依赖 `tests/`。 |
| `render_api_reference.py` (150) | 从已检入的 `docs/api/inventory.json` 渲染 HTTP 路由页与 MCP 分类 Schema 页。`main()` :138；`render_http()` :68、`render_mcp()` :112 | `tests/packaging/test_api_inventory.py:116`、`:141`（`from scripts import render_api_reference` + monkeypatch argv 调 `main()`）；`docs/api/README.md:32`、`docs/README.md:77`；`docs/api/README.md:14`（说明） | 派生生成（文档渲染） | 不依赖 `src/`（无 `sys.path` 注入）：`ROOT = parents[1]` :9，输入 `ROOT/'docs/api/inventory.json'` :10 与 `docs/api/**/contracts.md|examples.md` :11-13。不依赖 `tests/`；输出目录由 `--output` 决定。 |
| `seed_equipment_fixture.py` (127) | 向已存在的 assets.db 幂等种入设备/设备组合夹具（不初始化、不迁移、不覆盖）。`main()` :66；`DEVICES` :19、`SECOND_DEVICES` :28、`MORE` :44 | 被同目录脚本导入：`scripts/import_library_test_assets.py:22`（`from seed_equipment_fixture import DEVICES, MORE, SECOND_DEVICES`）；文档命令仅出现在自身 docstring :4；`docs/`、`tests/`、CI 零命中 | 测试资产（DB 夹具种子） | 依赖 `src/`：**无 `ROOT` 变量**，直接 `sys.path.insert(0, Path(__file__).resolve().parents[1]/"src")` :13，导入 `astrophoto.database.manager`、`astrophoto.equipment.*` :14-18。数据库路径由 `--database` 决定（:69），不依赖 `tests/`。 |
| `test_performance_report.py` (130) | 逐文件跑 pytest 并采样墙钟/CPU/峰值内存，输出排名表与 JSON。`main()` :101；`test_files()` :21、`run_file()` :41、`describe()` :83 | **无任何调用方**（`docs/`、`tests/`、CI、`pyproject.toml` 零命中，仅 `.agents/features/` 历史日志） | 测试执行（性能测量工具） | 依赖 `tests/`：`ROOT = parents[1]` :16，`(ROOT/"tests").rglob("test_*.py")` :22；`subprocess` 以 `cwd=ROOT` :46 跑 pytest（隐含 `pyproject.toml` 的 `pythonpath`/`testpaths`）；报告默认写 `ROOT/.artifact/test-performance` :118。无 `sys.path` 注入，不 import `src/`。注意文件名是 `test_*.py`，当前仅因 `pyproject.toml:53-59 testpaths` 限定在 `tests/` 才没被收集。 |
| `verify_library_test_assets.py` (81) | 校验合成数据集：计数/清单一致、FITS 像素与头、逐帧解码视频、可对比两份数据集哈希。`main()` :59；`verify()` :22、`EXPECTED` :13 | `docs/development.md:163`（`scripts/verify_library_test_assets.py .artifact/test-assets`） | 测试资产（校验器） | **不依赖** `src/`、`tests/`：无 `ROOT`、无 `sys.path`；路径全来自 argv，只用 `numpy`/`astropy`/`imageio_ffmpeg`/`hashlib`。 |
| `start_astrophoto_dev_host.ps1` (52) | 后台起真实 ComfyUI 宿主：先查 8188 占用（占用则报告监听进程并退出），空闲则 `Start-Process` 启动并轮询 `/system_stats` 最多 120s。 | `docs/development.md:61`（唯一入口，日常开发说明） | 开发环境 | 路径全部由脚本位置推导：`$projectRoot = $PSScriptRoot/..` :2，`$hostRoot = $projectRoot/../..` :3（即 `ComfyUI-0.46.0` 宿主根），解释器 `$hostRoot/.venv/Scripts/python.exe` :4，隔离 HOME `$projectRoot/.artifact/dev-home` :5。不依赖 `tests/`、`src/`。 |
| `pi_shell_probe/`（`requirement.md` 222B、`test_pi_mcp.ps1` 1174B） | Pi CLI 端到端探测：把 `requirement.md`（「能连 MCP 则只输出`看到`」）喂给 `pi --print`，按回答输出 `看到`/`未检测`。入口 `test_pi_mcp.ps1`（`$requirementPath` :6、`pi --print` :18、判定 :30-38） | **无任何调用方**（`docs/`、`tests/`、`src/`、CI、`.comfyignore`、`.agents/skills/` 零命中，仅 `.agents/features/completed/refactor/2026-12-12_tests与scripts目录整理/log.md` 提到） | 调查证据（一次性 Pi 客户端探测记录） | 无仓库路径依赖：只用 `$PSScriptRoot` :6，其余依赖外部 `pi` 可执行文件存在（:18）；不触及 `src/`、`tests/`。 |

## 交叉事实（供整理决策）

- 全部脚本共 6 处各写一遍 `ROOT = Path(__file__).resolve().parents[1]` + `sys.path.insert(str(ROOT/"src"))`：`api_inventory.py:18-20`、`check_node.py:10-12`、`node_locales.py:8-10`、`release.py:19-21`、`render_api_reference.py:9`（只算 ROOT）、`seed_equipment_fixture.py:13`（无 ROOT 变量）、`test_performance_report.py:16`（只算 ROOT）。
- Ruff 对 `scripts/` 的覆盖仅在 CI 显式路径里：`.github/workflows/ci.yml:36` `uv run ruff check src tests scripts __init__.py`；`ruff.src = ["src","tests"]`（`pyproject.toml:79`）不含 `scripts`，`test_performance_report.py` 这类文件靠显式路径纳入。
- `scripts/` 内三个脚本被 pytest 直接 import（含 `check_node.py` 之外）：`tests/packaging/test_api_inventory.py:12`、`tests/packaging/test_contents.py:12`、`tests/packaging/test_versions.py:5`、`tests/nodes/test_registration.py:150`、`tests/integration/test_photography_library.py:1478`。即 `scripts/` 已是测试的被测面，移动路径必须同步这 5 处 + 3 处文档命令 + CI 6 行。
- 现存组织议题已由 `.agents/features/completed/refactor/2026-12-12_tests与scripts目录整理/log.md`「现状基线」登记，其零引用结论（`check_node.py`、`seed_equipment_fixture.py`、`test_performance_report.py`）与本次核对一致，唯一偏差：`seed_equipment_fixture.py` **有**调用方（被 `import_library_test_assets.py:22` 导入），且该 Feature 未记录 `render_api_reference.py` 被 `test_api_inventory.py` 导入这一 pytest 调用方。

## 总结（分类建议，均未执行）

**应留在 `scripts/`（有活跃工程入口）**：`release.py`（CI+测试）、`api_inventory.py`/`render_api_reference.py`（文档生成命令+漂移测试）、`node_locales.py`（pytest 门禁+派生资源）、`start_astrophoto_dev_host.ps1`（docs/development.md:61 日常开发）。
**属于测试/测试数据、宜跟随测试移动**：`generate_library_test_assets.py`、`verify_library_test_assets.py`（纯夹具生产/校验，无 `src`/`tests` 依赖）、`import_library_test_assets.py`+`seed_equipment_fixture.py`（成对、已被 `tests/integration/test_photography_library.py:1478` 导入，且 `:22` 裸导入暗示两者须同目录）。
**无调用方的候选清理项**：`check_node.py`（纯 `tests/` 路径拼装的单节点跑测入口，功能已被 pytest 选择器覆盖）、`test_performance_report.py`（性能测量，`test_*.py` 命名本身是收集陷阱）、`pi_shell_probe/`（一次性调查证据，无仓库路径依赖）。
**风险**：移动这些文件需同步 5 处测试 import、3 处文档命令、CI 6 行以及 `import_library_test_assets.py:22` 的同目录裸导入约定；`docs/modules/frontend.md:48` 与 `.agents/skills/comfy-frontend/references/host-routes.md:50`（后者路径已过期）也提及 `node_locales`。

```acceptance-report
{
  "criteriaSatisfied": [
    {
      "id": "criterion-1",
      "status": "satisfied",
      "evidence": "13 个条目（11 项 + pi_shell_probe 目录）全部给出职责/关键函数行、仓库内调用方 file:line、类别、tests//src/ 依赖与 ROOT/sys.path 计算；末尾 5 行总结区分留存、随测试移动、候选清理项，并列出移动风险。未修改任何文件。"
    }
  ],
  "changedFiles": [],
  "testsAddedOrUpdated": [],
  "commandsRun": [
    {
      "command": "git ls-files scripts",
      "result": "passed",
      "summary": "确认 13 个脚本条目均被 git 跟踪，scripts 无 __init__.py"
    },
    {
      "command": "grep -rn '<script名>' docs/ tests/ src/ .github/ pyproject.toml .agents/skills/",
      "result": "passed",
      "summary": "逐脚本核实调用方；确认 check_node.py / test_performance_report.py / pi_shell_probe 零引用，seed_equipment_fixture.py 仅被 import_library_test_assets.py:22 导入"
    }
  ],
  "validationOutput": [
    "CI 调用：.github/workflows/ci.yml:56/58/60-62、.github/workflows/release.yml:34-35（仅 release.py）",
    "pytest 调用：tests/packaging/test_api_inventory.py:12,116,141；test_contents.py:12；test_versions.py:5；tests/nodes/test_registration.py:150；tests/integration/test_photography_library.py:1476-1478",
    "docs 命令：docs/development.md:61,96,162,163,164,248,250,252,253；docs/api/README.md:14,33；docs/README.md:19,77"
  ],
  "residualRisks": [
    "静态核对未运行任何脚本：docs/development.md:162-164 的三条命令、CI 的 release 流程均未实际执行，调用关系仅由文本引用确认。",
    "既有 Feature log（.agents/features/completed/refactor/2026-12-12_tests与scripts目录整理/log.md）把 seed_equipment_fixture.py 记为『零引用』，与本次核对不符（被 import_library_test_assets.py:22 导入）；若整理按该表执行会误删。",
    "import_library_test_assets.py 的裸同级导入（:22）使『同目录约束』未写入任何文档，移动/拆分时容易漏改。"
  ],
  "noStagedFiles": true,
  "diffSummary": "只读探查，无代码改动；新增一份分析报告到指定 subagent-artifacts 路径。",
  "reviewFindings": [
    "no blockers",
    "注意：tests/integration/test_photography_library.py:1477 依赖 scripts 目录位于 sys.path，移动 import_library_test_assets.py 需同步该 monkeypatch 路径。",
    "注意：test_performance_report.py 命名为 test_*.py，当前仅靠 pyproject.toml testpaths 免于被收集。"
  ],
  "manualNotes": "报告已写入指定输出路径；所有结论均为静态文本核对，未运行脚本或测试。"
}
```

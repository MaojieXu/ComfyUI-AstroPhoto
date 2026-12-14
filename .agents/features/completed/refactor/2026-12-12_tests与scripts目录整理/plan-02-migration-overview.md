# 测试组织迁移总览

按 [方案 §5](plan-01-tests-scripts-organization.md) 与 [D1–D7](log.md) 执行，行号以 `dabc71a6` 为准。本轮只修订文档。收到实施指令后，S1–S5 作为测试基础设施闭环工作按序开展，不穿插业务开发。提交须另有授权。

## 1. 起点与验收方法

以下命令从仓库根运行，使用独立 uv 环境。每条检查退出码，失败先定位，不用管道末端的成功掩盖上游失败。先记 HEAD、工作树已有改动、平台、Python/pytest 版本、前端依赖和下列环境开关是否开启。保持前后相同，避免记录敏感值。先以当前 HEAD 实测，历史 1581 passed / 59 skipped 只作参考。

### 迁移前和每阶段末的共同检查

在 `.artifact/tests-layout/<阶段>/` 分别留证，阶段依次为 before、s1、s2、s3、s4、final。先建目录，下面以 before 为例。若基线存在失败，记录原因和影响，不能用历史数字代替，也不能把同样失败标成通过。

```sh
uv run pytest --collect-only -q > .artifact/tests-layout/before/collect.txt
uv run pytest -v -rs --junitxml=.artifact/tests-layout/before/results.xml > .artifact/tests-layout/before/run.txt
uv run ruff check src tests scripts __init__.py
```

1. 从收集输出提取以测试路径起始且含 `::` 的完整 nodeid，保留参数 ID、原始次数和汇总。按 §5.1 的 From → To 把新路径反映射回原路径，拆分按函数映射。用多重集合比较 before、上一阶段和本阶段，分别列缺失、新增、重复。原始相同 nodeid、同用例两地残留都要核对。不能直接 diff 含耗时的控制台文本。
2. 用逐项执行日志与 XML 交叉核对，检查每个收集项都有终态，逐项比对 passed、failed、skip 原因、xfail、xpass、deselected 和 setup/teardown 错误。排除环境漂移，任何无法解释的新增跳过、缺跑或重复执行均阻断。真实宿主、Siril CLI、第二磁盘、备份盘分别记录。缺环境写未验证。
3. 对照基线提交检查文件内容。纯移动比 Git blob，改路径的文件逐个审 diff，拆分逐断言核对输入、参数化、fixture、mock、异常、清理和断言值。保留旧→新 nodeid 映射与有意变化的理由。用例数相同不能代替此检查。
4. 当前收集实测 1640 项。按下述拆分新增 1 项、泄漏参数新增 1 项，预期 1642 项。其余项只能换路径。基线或实施细节有变化时先按映射解释，不能直接替换目标数。

## 2. 五个阶段

### S1 共享宿主替身和子进程路径

- 新增 `tests/support/__init__.py` 与 `tests/support/host_doubles.py`。从 `tests/conftest.py` 移入 `source_path`、`extension` 的完整定义及必要导入，保留 session/autouse、环境恢复、运行时关闭与模块清理。统一从新文件的 `Path(__file__).resolve().parents[2]` 定位仓库，再找 `src` 和根 `__init__.py`。
- 新增 `src/astrophoto_software/siril/tests/__init__.py`、`conftest.py`。两棵树的 conftest 均显式写 `from tests.support.host_doubles import extension, source_path  # noqa: F401`。保留 MCP 局部 fixture 和根 pytest 参数。空子目录等 S2 一起落盘。
- 执行共同检查，收集和运行无差异。另跑 `uv run pytest tests/nodes -q`（基线 39 项），用 `uv run pytest --fixtures src/astrophoto_software/siril/tests` 核对两项来源。空目录若无用例，明确记录，S2 必须用真实用例独立验证。

### S2 移动 Siril 测试，同步收集、CI 和发行边界

以下 T 表示 `src/astrophoto_software/siril/tests/`，命令使用完整路径。

1. 按方案 §5.1 移 57 个 backend 文件到 T/units、1 个 API 文件到 T/integration、4 个节点文件到 T/nodes。保留 D3、D4 的全部断言。修正 `test_siril_process_tree.py:69-73`，子进程显式加入从新位置推导的 `src`（`parents[4]`），勿依赖先跑根测试。
2. 拆 `tests/nodes/test_registration.py`。根保留 8–32 的全节点中英文本和目录、136–146 的装配与唯一性、240–250 的 Core 与 JS，以及 150、152 的全局词条同步。新 `T/nodes/test_siril_registration.py` 接收 35–135 三个函数共 4 项，含参数化，保留原名。另建 `test_siril_registration_and_definition`，通过 extension 和入口创建独立的 by_id，接收 147–239 除上述 sync 外的命令、快照、翻译、类别、搜索词和端口断言。按使用位置分配导入。旧 V3 用例映射为两项，逐断言核对。
3. `tests/nodes/siril_schema.json` 原样移到 T/fixtures。三处 Python 读取改从各自 `Path(__file__).resolve().parents[1] / "fixtures" / "siril_schema.json"` 读取。两处 `src/frontend/tests/host/{siril-host,siril-presentation}.mjs` 相对 import.meta.url 改为 `../../../astrophoto_software/siril/tests/fixtures/siril_schema.json`。逐个从脚本读取实际 URL 字面量并解析文件、比较内容哈希及 66 个键。Vitest 不执行这两个脚本。
4. `pyproject.toml` 在原 testpaths 追加 T，保留 pythonpath、addopts、norecursedirs 与 Ruff 范围。按 §5.4 核对 mypy。修改 `tests/backend/test_error_catalog.py`，生产扫描仅剔除新 software tests 子树。比较前后扫描的生产文件集合。
5. `.github/workflows/ci.yml:38,42-44` 分别按下列单元、集成命令加目录，CI 沿用 runner.temp 报告位置、上传及失败处理。不能同时把整个 T 加入单元任务。保留 packaging、MCP、前端及发行步骤。before 在未移动目录上先跑同一 HTTP 观察器，保存报告。迁移后比较方法、模板、状态、缺失项和映射后的命中用例。
6. `.comfyignore:17` 已排除任意层 tests。核实实际候选与 ZIP 成员。修改 `scripts/release.py::check_registry` 按路径段拒绝 software 下的 tests，保留 required。给 `tests/packaging/test_contents.py:29-45` 增加 `src/astrophoto_software/siril/tests/units/test_leak.py` 篡改样本，检查候选文件中无测试目录，验证正常包通过、被插入 Python 测试的包被拒绝。
7. 避免中间提交留下失效入口，将 D6 的 `scripts/check_node.py` 删除提前到本阶段，与其引用失效同时发生。记录组合运行替代方式，S3 复查。同步 `docs/README.md:13`、`docs/modules/{siril,nodes,workflow}.md` 和开发指南中已失效的路径与分组，S4 再合并文档。

```sh
uv run pytest tests/nodes tests/backend src/astrophoto_software/siril/tests/units src/astrophoto_software/siril/tests/nodes
uv run python -m pytest tests/integration src/astrophoto_software/siril/tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/tests-layout/s2/http.json
uv run pytest src/astrophoto_software/siril/tests -v -rs
uv run pytest src/astrophoto_software/siril/tests/units/test_siril_process_tree.py -v -rs
uv run pytest tests/packaging
uv run pytest tests/mcp
uv run python scripts/release.py check
uv run python scripts/release.py registry
uv run python scripts/release.py artifacts --registry dist/registry.zip
```

执行共同检查及上列命令。各 CI 组另加 `--collect-only -q` 核对并集和交集，收集时去掉 HTTP 输出选项。预期根 nodes 27、backend 559、integration 326（含 1 host）、MCP 380、packaging 36，T 下 units 295、nodes 13、integration 6。CI 非 host 集成两边共 331，独立 T 共 314。Windows 子进程用例须在无预置项目 PYTHONPATH 的新进程确认。真实宿主条件具备时分别运行 `pnpm -C src/frontend test:siril-host` 与 `node src/frontend/tests/host/siril-presentation.mjs`，使用隔离数据根，缺条件单列。

### S3 移动测试工具与数据

- 按 §5.3 移动四个资产脚本到 `tests/assets/`，原名不变。更新用法字符串和 `docs/development.md:162-164`。seed 脚本从 `parents[2] / "src"` 导入。保留同级裸导入。只改 `tests/integration/test_photography_library.py:1477-1478` 的路径注入和 make_tasks 导入。其余 6 处继续引用 scripts。
- `scripts/test_performance_report.py` → `tests/tools/performance_report.py`。ROOT 改为 `parents[2]`，从 pytest 的 testpaths 覆盖两棵测试树，保持原 --only、执行目录、相对路径和输出语义，逐文件与收集清单核对。
- `scripts/pi_shell_probe/` 整体移至 `.agents/evidence/pi-mcp-probe/`，保持脚本和 requirement.md 同目录，只核对内容。确认 check_node 已退役，根 scripts 仅留 §5.3 五个工程脚本，路径与入口不变。

```sh
uv run pytest tests/integration/test_photography_library.py
uv run python tests/assets/generate_library_test_assets.py .artifact/tests-layout/s3/assets
uv run python tests/assets/verify_library_test_assets.py .artifact/tests-layout/s3/assets
uv run python tests/assets/import_library_test_assets.py --help
uv run python tests/assets/seed_equipment_fixture.py --help
uv run python tests/tools/performance_report.py --only test_siril_session_cleanup.py
uv run python tests/tools/performance_report.py --only test_document_navigation.py
```

执行共同检查和上述命令，核对两份报告各命中目标文件且状态成功。帮助只验证启动与导入，未验证真实写库。导入预演也会请求宿主，仅在已核实的隔离实例与数据根上按文档运行，勿对用户库执行写入。

### S4 合并测试文档

执行方案 §5.5 全部十行，保留业务案例入口和模块特有说明。另按下列方式核对。

- `docs/development.md` 集中维护完整命令、边界表、案例索引、共享 fixture、五个工程脚本与迁出工具入口。补 `tests/host/node_components_smoke.py` 的宿主环境、运行目录与调用方式。列出 COMFYUI_TEST_URL、ASTROPHOTO_TEST_SECOND_VOLUME、ASTROPHOTO_TEST_BACKUP_VOLUME 和包内门控索引。AGENTS 只收敛重复命令，保留开发、闭环及人工预览规则。
- Siril tests/README.md 说明独立运行、接缝、CLI 和快照维护。前端 tests/README.md 区分 build、Vitest、类型检查与八个 mjs，列出实际 npm 入口或 node 命令，区分必需、可选、默认和副作用。逐文件核对 process.env，包括工作流、证据目录、设备、存储、素材、MCP、FITS 与 Siril CLI。
- 修改 `tests/packaging/test_document_navigation.py:19-24`，将两份新 README 显式纳入出链检查。复查 docs/api、skills、CI 及现行文档中的行内代码路径、标题锚点和命令，不批量改写历史证据。执行共同检查、`uv run pytest tests/packaging/test_document_navigation.py` 与 `uv run pytest tests/packaging`。按日志验收场景 1、2 各走一遍。

### S5 端到端验收

执行共同检查，复跑 S2 的分组与发行命令，HTTP 输出改到 final。前端按 CI 先安装锁定依赖和 Chromium，跑 `pnpm -C src/frontend` 后分别接 `typecheck`、`lint`、`test`、`check:build`、`check:proxy`、`check:design`。发行检查使用当次前端构建。逐项记录实际结果，51 文件 / 424 项只作历史参照。真实宿主和用户预览单独报告。

按日志验收场景 3 汇总映射、跳过、断言、CI、发行和未验证项。全量通过后按 Feature 生命周期独立审查实际变更，交用户决定审查发现，复测后再按授权归档。本次方案审计不能替代实施后的审查。

## 3. 提交和回退

每阶段记录完整 From → To、修改文件、命令、结果和未验证项。有提交授权时，检查工作树与暂存差异，仅暂存本阶段路径，验证通过后按序各提交一次。S5 提交验收记录，不提交临时报告。失败停在本阶段，未提交时仅撤销自己的对应改动，已提交时按依赖逆序用反向提交恢复，保留并行工作。

1. S1 — Extract shared host fixtures
2. S2 — Move Siril tests and update collection and distribution checks
3. S3 — Move test assets and performance tools
4. S4 — Consolidate testing documentation
5. S5 — Record end-to-end test layout verification

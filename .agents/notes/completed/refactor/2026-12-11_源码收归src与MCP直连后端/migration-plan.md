# AstroPhoto 迁移工程文档

交付范围为统一 src 布局，并用同实例的 `equipment_get(name)` 验证 MCP 进程内设备查询。该工具按设备唯一名称取详情，含设备组合引用。分页列表、组合查询及写操作沿用原调用路径。用户已选择方案 B。以下 Step 0–4 为原迁移实施顺序，已提交。复核后补充修复了设备查询的存储租约与名称校验；内置节点最终落在 `src/astrophoto/nodes/`。实际结果见 [Feature 日志](log.md)。

路径相对仓库根。逐文件清单见 [Python 映射](evidence/migration/report-04-move-python.md) 和 [前端映射](evidence/migration/report-05-move-web.md)，历史清单中的目标前缀以本文为准。每个 Step 完成后检查实际 diff、运行指定验证、记录环境、用例数、失败和未覆盖项，只提交该步文件。验证失败先修正本步。真实宿主、模拟宿主和用户界面验收分别记录。

## Step 0　固定基线并创建迁移分支

实施时核对 Git 根、main 的提交和工作树差异，基于确认的 main 在独立工作树创建 `feature/rebuild`。原探查记录为 `105ae959`，不据此假定实施当天的 HEAD。单独核对未提交的 README、开发文档、js 产物、宿主启动脚本及并行节点重构，保护原工作树。把审定计划和所引用的 Feature 资料带入新工作树。文件迁移：无。

按 .github/workflows/ci.yml 安装锁定依赖和 Chromium，运行现行 Ruff、Python 各组、前端 typecheck/lint/test/check:build/check:proxy、发行检查。记录 pytest 收集清单、API 清单、测试退出码和归档内容。基线失败应先定位，再区分既有问题和迁移引入的问题。提交计划和基线记录：`Record rebuild baseline`。

## Step 1　Python 和前端同迁

| From | To | 职责 |
| --- | --- | --- |
| astrophoto/ | src/astrophoto/ | 业务核心、HTTP 与宿主装配 |
| extension/core/ | src/astrophoto_plugin/ | 内置节点与注册 |
| extension/siril/ | src/astrophoto_software/siril/ | Siril 适配器、节点及配套前端，保留内部结构 |
| frontend/ 的受控文件 | src/frontend/ | Vue 包、锁文件、脚本及前端测试 |
| extension/frontend-entry.ts | src/frontend/frontend-entry.ts | 公共前端和 Siril bundle 入口 |

先移动前端包，再移入入口。清理退役 extension 包标记，核对新包标记和 Registry 所需文件。根 __init__.py 保留 ComfyUI 加载和 WEB_DIRECTORY="./js"，把 src 加入导入路径。根 js/、locales/ 和 scripts/ 保持原位置。按以下清单同步修改：

- Python：src/astrophoto/host/extension.py、两个迁后 _dependencies.py、astrophoto_plugin/bundle.py、Siril node.py 与 nodes/autostretch.py 改规范顶层包导入。src/astrophoto/core/config.py 的项目元数据和 host/mcp_runtime.py 的旧 mcp/src、requirements.txt 从 parents[3] 找仓库根。pyproject.toml 在本步保留仓库根、src 及旧 mcp/src 的测试导入能力。
- 测试及脚本：tests/conftest.py 隔离和恢复持有宿主替身的规范模块。修改 tests/nodes/test_sources.py、tests/integration/test_node_components.py、tests/packaging/test_api_inventory.py 等动态导入、monkeypatch 字符串及其余旧包引用。更新 scripts/api_inventory.py、check_node.py、node_locales.py、release.py、seed_equipment_fixture.py 和 benchmark/performance/preview_common.py 的导入或子进程路径。
- 前端：改 src/frontend 下 vite.config.mts 的入口、Siril locales、依赖解析、outDir=../../js；tsconfig.json、eslint.config.mjs、package.json 同步入口、扫描目录和 vendor 例外。核查 vitest.config.mts 的访问范围。修正 scripts/check-build.mjs、check-proxy.mjs 的 js 路径；check-design-tokens.mjs 的 root、roots、baselinePath 和 design-tokens-baseline.json 键同步。包内锁文件相对路径不变。
- 测试/文档移动与合并：frontend/tests 整体随包移动，修正 Siril 导入和 tests/host/{siril-host,siril-presentation}.mjs 的 schema 地址。FORM_DESIGN.md 中根 reference 链接多上一层。Python 测试留在现有分层。更新 .github/workflows/ci.yml 的 -C 和 --dir、.comfyignore、scripts/release.py、tests/packaging 的路径/归档断言，以及 README.md、AGENTS.md、docs、项目 Skill 和活动 Feature 中本步会失效的入口。详细路径见[发行清单](evidence/migration/report-07-packaging-ci.md)与[导航清单](evidence/migration/report-09-agents-nav.md)。

验证：运行 `uv run pytest tests/nodes tests/backend tests/packaging mcp/tests`、`uv run pytest tests/integration -m "not host"`、`uv run ruff check src mcp/src mcp/tests scripts tests __init__.py`。在 src/frontend 执行冻结安装、typecheck、lint、test、check:build、check:proxy、check:design；核对产物在根 js/。独立于 pytest 验证脚本导入、Registry 构建和安装件加载；连续装配两次宿主替身以检查隔离。按项目流程核对目标宿主、重启并验证节点和后端加载。提交以上文件：`Move Python and frontend sources under src`。

## Step 2　合并 MCP 源码、测试与文档

| From | To | 合并方式 |
| --- | --- | --- |
| mcp/src/astrophoto_mcp/ | src/astrophoto/mcp/ | 保留工具、协议、运行时和产品 Skill |
| mcp/tests/ | tests/mcp/ | 保留 fixtures、conftest、测试身份和覆盖；同名领域测试仍按不同职责保留 |
| mcp/README.md | docs/modules/mcp.md | 合并安装、连接、测试入口和真实客户端说明后删除旧页 |
| tests/packaging/test_mcp_boundary.py | 删除；SQLite 所有权断言迁入 tests/packaging/test_library_architecture.py | 取消原整包禁导规则；保留对直接使用业务数据库的约束 |

修改 src/astrophoto/host/mcp_runtime.py 的延迟导入和错误分类，移除旧包根注入。src/astrophoto/mcp/__init__.py 复用核心 load_config().version。更新 tests/mcp/conftest.py、MCP 测试和集成测试的导入/补丁目标、scripts/api_inventory.py；外部 SDK 仍名为 mcp。pyproject.toml 更新 testpaths、norecursedirs、pythonpath、Ruff；核对 -p mcp 的插件解析。scripts/test_performance_report.py 只扫描 tests 一遍。更新 CI、发行 allowlist、安装件冒烟测试、开发文档、Skill 和 tests/packaging/test_document_navigation.py 的入口。领域和 MCP 版本之外的行为应与 Step 0 基线一致。

验证：对比 `uv run pytest --collect-only -q` 与基线，逐项解释目录前缀以外的变化。运行 `uv run pytest tests/mcp tests/packaging`、`uv run pytest tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/library-http.json`，校验归档包含管理 Skill、SDK 与业务包正确解析、真实宿主握手和工具发现。提交上述移动及消费者：`Consolidate MCP sources and tests`。

## Step 3　用 equipment_get 验证同实例业务直连

本步依赖 Step 2，只修改迁后文件，无文件移动。现行路径是 tools/equipment.py → operations/equipment/records.py::get_equipment → status.target_binding → api/equipment/client.py::resolve → POST /equipment/resolve → service.equipment.resolve_name。返回时 device_view 把 usage_summary 投影为 equipment_groups。HTTP resolve 虽用 POST，其业务语义为按名称只读查询。

| 修改或核对的迁后文件 | 本步操作 |
| --- | --- |
| src/astrophoto/host/extension.py、host/mcp_runtime.py（后者同属 src/astrophoto） | 在组装 McpRuntime 时注入绑定当前宿主的窄查询能力，并传到 create_http_app。每次调用取当前就绪业务服务，避免关闭、重开库后仍引用旧服务。同步数据库读取按现行调度方式离开事件循环。 |
| src/astrophoto/mcp/server.py、tools/equipment.py（后者同属该 mcp 包） | create_http_app → create_server → register_equipment 显式传递查询依赖。只将它交给 equipment_get，保留已有外部工具名、参数、发现流程、会话和日志。独立客户端工厂无本地能力时使用既有 HTTP 路径。 |
| src/astrophoto/mcp/operations/equipment/records.py | get_equipment 根据实例绑定选择读取途径。同实例经注入能力调用现有 EquipmentService.resolve_name；其他目标走既有受实例校验的 HTTP 解析。失败按原语义返回，不能转查另一个实例。 |
| src/astrophoto/equipment/devices/{routes,service}.py、src/astrophoto/api/{security,dispatch}.py、src/astrophoto/mcp/api/{status,http}.py、src/astrophoto/mcp/api/equipment/{client,views}.py | 作为行为对照，复用 NameLookup 的输入契约、名称规则、领域读事务与 device_view。核对设备权限、实例身份、库状态、错误证据与关联编号。设备写入、分页和任务来源绑定继续使用原路径。 |
| AGENTS.md、docs/architecture.md、docs/development.md、docs/modules/mcp.md、docs/api/mcp/contracts.md、.agents/skills/mcp-develop/SKILL.md | 将既有“只经公开 HTTP”规则精确更新为此次只读服务例外，写明身份、生命周期、权限和对外错误契约。 |

**测试与验收条件**

1. 扩展 tests/mcp/domains/equipment/test_equipment.py 与 test_equipment_public_api.py。通过真实工具发现和调用入口执行 equipment_get。用调用计数验证同实例只调用一次领域查询，设备详情 HTTP 请求为零；区分实例/状态探测和设备数据请求。无注入或其他实例时命中正确 HTTP 目标，本地读取次数为零。
2. 扩展 tests/integration/test_equipment_api.py。在隔离库建立一个设备及其设备组合，比较同一名称经直接 MCP 和原 HTTP 适配后得到的公开字段、技术参数、时间戳与 equipment_groups；两者的原始协议封装不同，按现有 device_view 比较。检查不存在、已删除、非法名称、库未就绪及无权访问时的公开错误语义、诊断和关联信息。查询后设备修订、绑定关系和变更事件均无写入。
3. 扩展 tests/integration/test_mcp_runtime.py。用两个不同实例中的同名设备证明实例隔离；模拟关闭并重开库，确认旧服务不能继续响应，实例不匹配不会返回本地数据。回归 equipment_list 分页、组合和已有写操作的 HTTP 路径。运行 `uv run pytest tests/mcp/domains/equipment tests/integration/test_equipment_api.py tests/integration/test_mcp_runtime.py`，再运行全组 MCP 测试与 Ruff。
4. 真实宿主验收：核对目标 8188 实例、数据根和设备记录，经 MCP 查询该设备，与同实例 HTTP 查询投影核对；记录实例标识、工具名、观察到的调用路径和实际结果。自动化证明零设备详情 HTTP 请求；真实宿主若只能验证返回值，分别记录证据。满足上述条件后将 S2 记为通过并提交：`Read equipment by name through the bound host service`。

## Step 4　发行与文档收口

无目录移动。复核 .comfyignore、scripts/release.py、tests/packaging/test_contents.py 的最终白名单、从模块名反推的 src 路径和 runtime 例外。向测试归档注入 src/leaked.py、src/frontend/src/leaked.py、tests/mcp/leaked.py，验证拒绝；同时验证 MCP 管理 Skill 和合法运行时代码齐全。复查 docs/architecture.md、docs/development.md、docs/README.md、docs/modules、docs/api、项目 Skill 和活动 Feature 导航。运行 `uv run python -m scripts.api_inventory --output docs/api/inventory.json` 并核对公开工具和 HTTP 契约。对最终 src 中的宿主、MCP、Siril 模块验证来自同一安装件。Siril 内部重设计、测试镜像重组仍由后续工作承接。

运行 `uv run pytest`、CI 的集成报告、Ruff 与 Step 1 的前端检查，以及 `uv run python scripts/release.py check`、`uv run python scripts/release.py registry`、`uv run python scripts/release.py artifacts --registry dist/registry.zip`。文档导航、归档内加载、运行时依赖和真实宿主分别记录。提交实际修订的发行清单、测试、文档和验证记录：`Verify distribution and document the src layout`。

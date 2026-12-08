# report-03：开发与发行文档迁移

## 0. 元信息

| 项 | 值 |
| --- | --- |
| 车道 | 开发与发行文档（`docs/development/` 5 篇） |
| 可写范围 | `docs/development/{setup-and-testing,testing,publishing,standardization,node-interface}.md` + 本报告 |
| 未触碰 | 代码、测试、归档、其他 `docs`、`AGENTS.md`；无 git 写操作；无删除 |
| 依据 | `AGENTS.md`、`docs/README.md`、`report-02.md` §4/§5.2/§12、`report-02-a5-docs-system.md`（A1/A3/C1）、`report-02-a6-v1-cleanup.md`（A-04/A-06/B-01）、`report-02-a14-standardization.md`（A3/A4/A5）、`report-02-a15-mcp-lifecycle.md`（§4 R6/R7、A-1） |

## 1. 迁移条目表（源 → 目标）

| # | 来源（报告:条目/行） | 改动前（现状事实） | 目标章节 | 处理 |
| --- | --- | --- | --- | --- |
| 1 | a6 A-04（`setup-and-testing.md:11`） | 仓库布局写「V3 扩展入口，绘图板与科学数据节点」；`nodes/` 现为 `__init__.py`/`collect_result.py`/`registry.py`/`scientific.py`，全仓无 `VueExampleComponent`、`ComfyUIFEExampleVueBasic` | setup-and-testing.md › 仓库布局 › `__init__.py`、`nodes/` 行 | 改为「V3 扩展入口；`nodes/` 声明科学数据节点的 V3 Schema 并交给宿主执行」，与 `docs/architecture/ownership.md` 的 `nodes/` 职责一致 |
| 2 | 同上（Unit Tests 段） | 「输入校验和 LoadImage 委托/NodeOutput，使用按 0.45.0 源码签名编写的窄 test double」；`LoadImage` 只作为未使用的替身定义留在 `tests/conftest.py`，全仓无 LoadImage 委托断言；宿主基准为 0.46.0 | setup-and-testing.md › Unit Tests | 改为「NodeOutput，使用覆盖本套件所用宿主 API 的窄 test double（`tests/conftest.py`）」 |
| 3 | a15 §4 R6/R7、A-1 | `testing.md:3`「发布门禁见[双包发布]」、`:11`「双包边界」 | testing.md › 首段、验证分层表「打包和契约」行 | 改为指向 `publishing.md`（标题「Extension 发行」）的链接，并把「双包边界」改为「发行构件内容与版本、MCP 与 Extension 的导入边界、文档入口与归档日志…」 |
| 4 | a15 A-1 中 `publishing.md:30` 的历史否定句 | 「不再发布独立 MCP wheel/sdist 或要求先发布 PyPI 包，也不创建 GitHub Release」 | publishing.md › CI 与发布 | 删去已废弃的对照表述，只保留「不创建 GitHub Release」；`release.yml` 实际只做 verify + `comfy node publish` |
| 5 | 发行脚本核对（`scripts/release.py`、`.comfyignore`） | 「在临时 Git index 使用 comfy-cli 的 `zip_files`」与实际不符：脚本把筛选后的文件复制到临时目录，在其内 `git init`/`git add` 后调用 `zip_files` | publishing.md › 安装与构件边界 | 改为「复制到临时目录后调用 comfy-cli 的 `zip_files` 打包，不修改用户的 Git index」 |
| 6 | feature-lifespan 现行做法（`SKILL.md` 文件架构与 log.md 格式） | `testing.md:13`「测试方案与一次性证据保存在其 `TEST.md` 和资源目录」 | testing.md › 验证分层表后说明段 | 改为保存在 `log.md` 的「验收场景」「关键变化」；归档日志按 `completed`/`abandoned`/`paused` 分层保存同样六个章节；归档内容不自动成为现行设计 |
| 7 | `tests/packaging/test_document_navigation.py` 现状 | 「链接导航由…检查」未说明范围；现行 4 个用例：链接与锚点、`feature-lifespan` skill + `archive/{completed,abandoned,paused}/**/log.md` 六章节、`test_document_ownership_entrypoints_and_retired_paths`、退役契约字符串 | testing.md › 素材库与设备库 › 路由与参考文档行 | 补全为「入口链接与锚点、必需文档入口、退役路径与契约、归档日志六章节」 |
| 8 | a14 A5 | `standardization.md:17` 以裸名引用已搬到 `archive/2026-12-05-01-standardization/` 的 `UI.md`，无路径无链接 | standardization.md › 1. 选择入口 后段 | 改为链接 `comfy-frontend` Skill 与 `AGENTS.md#用户可见前端改动`，不再把流程权威挂在某个 Feature 文件上 |
| 9 | a6 A-06、report-02 §5.2（D16 未决）、a16 | `node-interface.md` 只给两个 Siril 示例，未说明其余节点仍走旧声明模块 | node-interface.md › 首段 | 补一句事实：Siril 目前只有 AutoStretch 与 Asinh 使用公共声明，其余节点仍按 `extension/siril/node_definition.py` 的 `NodeDefinition` 声明，由注册表统一成同一元数据类型；不裁决是否继续迁移 |

## 2. 改动与行数

| 文件 | 改动处 | 行数变化 |
| --- | --- | --- |
| `docs/development/setup-and-testing.md` | 2 处（仓库布局 1 行、Unit Tests 段 1 行） | 219 → 219 |
| `docs/development/testing.md` | 4 处（首段、验证分层表 1 行、说明段 1 行、素材库表 1 行） | 38 → 38 |
| `docs/development/publishing.md` | 2 处（构件边界段、CI 段） | 36 → 36 |
| `docs/development/standardization.md` | 1 处（入口段落） | 158 → 158 |
| `docs/development/node-interface.md` | 1 处（首段句尾） | 11 → 11 |

合计 `git diff --numstat`：11 行新增 / 11 行删除，0 行净增。

## 3. 核对结论（未改动但也需记录）

| 核对项 | 结论 |
| --- | --- |
| `setup-and-testing.md` 命令 | 与 `frontend/package.json`（`build`/`watch`/`test`/`typecheck`/`lint`/`check:build`/`check:proxy`/`test:host`）、`scripts/`（`api_inventory.py`、`release.py`、`start_astrophoto_dev_host.ps1`、三个 library 素材脚本）、`pytest -c mcp/pyproject.toml mcp/tests`、`tests/library_http_report.py` 全部一致；无残留的绘图板示例步骤（该页只有布局表 1 行提到绘图板，没有 `VueExampleComponent` 段落） |
| `publishing.md` 命令 | `release.py sync/check/registry/artifacts` 子命令与参数（`--tag`、`--registry`、默认 `dist/registry.zip`）一致；构件必需文件清单与 `check_registry` 的 `required` 集合一致，含 `mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md` 与 `mcp/src/astrophoto_mcp/__init__.py` |
| `standardization.md` 门禁 | 11 条命令与 `.github/workflows/ci.yml` 的步骤逐条对应（ruff、nodes/backend、非 host 集成 + 观测器、packaging、mcp、typecheck/lint/test/check:build/check:proxy）；「新增的可靠门禁」点名的 5 个测试文件全部存在 |
| `tests/packaging` 文件数 | 现为 8 个：`test_api_inventory.py`、`test_contents.py`、`test_document_navigation.py`、`test_error_catalog_translations.py`、`test_frontend_translation_keys.py`、`test_library_architecture.py`、`test_mcp_boundary.py`、`test_versions.py`；`standardization.md` 只按整目录引用 `uv run pytest tests/packaging`，无逐文件清单需要同步 |
| `node-interface.md` 其余表述 | `astrophoto/workflow/node_definition.py`（`NodeDefinition`/`PreviewConfig`/`with_node_context`）、`nodes/registry.py`、`extension/siril/registry.py`，以及 `scripts/siril_locales.py` 从 `extension.siril.registry` 取 `NODE_DEFINITIONS` 的消费关系，均与代码一致 |
| a14 A3/A4（`SIRIL_GUI_ONLY` 未登记、`StorageError.message` 措辞） | 未处理。`standardization.md:23` 只说明构造参数用途，不涉及代码改动；两处的主落点是 `docs/architecture/diagnostics.md`（不在本车道可写范围），且 A3 需要改实现 |

## 4. 保留待决项

| 项 | 状态 |
| --- | --- |
| D15 绘图板最终态度 | 只做事实修正（删除 `nodes/` 行描述）。`README.md:58` 致谢、`sidebar.json` 的「画板节点注册」死键、`types.ts` 的 `DrawingValue`/`DrawingWidget` 均未改动，待用户决定 |
| D16 节点迁移双轨 | 只记录现状，未裁决「完成迁移」或「正式保留双轨」，未删除 `extension/siril/node_definition.py` |
| 归档搬迁后的行锚链接（D18） | 未处理；`docs/development/` 5 篇不含 `#L<n>` 归档链接 |
| 归档迁移沿革落点（a5 B1） | 未在本车道新增「迁移沿革」小节；`docs/README.md` 不在可写范围 |
| MCP 五客户端验收 | 保持未验收。`testing.md`/`publishing.md` 未新增任何「已兼容」或「已安装验证」表述；`docs/integrations/mcp.md` 的未验证声明未改 |
| `docs/product/requirements.md`、`docs/README.md` 的「双包」残句 | 不在本车道可写范围（a15 A-1 其余 5 处），仍需由对应车道处理 |

## 5. 验证

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | 最终 4 passed。中间一次失败由本报告自身造成：§1 表格里写了 docs 相对链接语法 `(publishing.md)`，而门禁也扫描活动 Feature 目录，已改为纯文本。另一次失败来自其他车道当时的 `report-03-*.md` 链接，与本车道无关 |
| `uv run pytest tests/packaging -q` | 1 failed / 31 passed；失败为 `test_frontend_translation_keys.py::test_public_frontend_literal_keys_use_public_dictionaries_only`（`fits.emptyFolder` 在 `frontend/src/features/nodes/sources/fitsSource.tsx:269` 使用、词条落在 `frontend/src/i18n/locales/*/assets.json:127` 而不是公共 `fits` 字典），属前端代码/词条问题，与 `docs/` 改动无关，未修改 |
| 只读链接脚本（复现门禁规则，仅扫 `docs/development/*.md` + `AGENTS.md`） | 0 断链、0 越界锚点，含新增的 `AGENTS.md#用户可见前端改动` 与 `comfy-frontend` Skill 链接 |
| 事实核对命令 | `git diff --numstat docs/development`（11/11）、`wc -l`（5 篇行数未变）、`frontend/package.json`、`.github/workflows/{ci,release}.yml`、`scripts/release.py`、`.comfyignore`、`tests/packaging/*`、`tests/conftest.py`、`extension/siril/{registry,node_definition}.py`、`mcp/src/astrophoto_mcp/__init__.py` |

未运行：`pnpm` 构建与前端的 `typecheck/lint`、`ruff`、`tests/nodes`、`tests/backend`、`tests/integration`、`mcp/tests`、真实宿主 8188、真实 Registry 发布/Manager 安装。文档改动不影响这些结果，但不能据此声称上述层级通过。

## 6. 未覆盖

1. `docs/development/` 之外的同主题残句（`docs/README.md:16`、`docs/product/requirements.md:46,48,60,76`、`docs/product/场景/*`、`docs/api/README.md:5,10`、`docs/architecture/ownership.md:22,37`）未改。
2. `setup-and-testing.md` 的宿主版本字段（Python 3.12.16、Torch 2.15.0+cpu、Frontend 1.59.6）与 `.artifact/frontend-preview/`、系统临时目录等本机环境说明未逐项复核，属环境记录而非本次迁移条目。
3. 隔离预览与宿主回归章节的 PowerShell 片段未执行；只核对了引用的脚本与测试文件存在。
4. `tests/packaging` 的 `test_frontend_translation_keys` 失败原因此次只做静态定位，未修改前端词条，也未确认该失败是否在其他车道修复计划内。

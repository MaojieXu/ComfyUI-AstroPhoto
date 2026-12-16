# report-01：docs / architecture / development 只读核对

**模型披露**：本次调查由 `PI_PROVIDER=opencode-go`、`PI_MODEL=deepseek-v4.1-flash`、`PI_REASONING_LEVEL=high` 的子代理执行。

**基线**：`HEAD=d9807baf1a09e4c316ec3960fd224b04959b9551`，分支 `main`，无 `.codegraph`，全部使用 `rg` / `read` / 只读 `bash`（未运行测试、未执行 git 写操作、未修改仓库内任何文件）。

**写入说明**（需知晓的偏差）：
1. 任务正文要求写入 `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-01-docs-arch-dev.md`，但本次运行的系统输出路径为权威路径，且任务同时硬性禁止修改仓库文件。因此**只写入本产物路径，未在仓库内落盘**。如需要仓库内副本，请由主 Agent 复制。已 `ls` 确认 turn 开始时该目录只有 `guide_prompt.md`、`log.md`，`report-01-docs-arch-dev.md` 不存在（`report-01b` 未被启用）。
2. 任务正文写「这 12 个文件」，实际列出 **14 个**。本报告按列表全量核对 14 个。

**证据标签**：【文档主张】= 文档文字；【代码实际】= 当前工作树源码；【测试覆盖】= 现有测试能证明的部分；【推断】= 未经执行验证的判断（本报告不运行测试）；**待核实** = 无法只读判定，需产品/作者决定。

---

## 1. 执行摘要

1. **架构与集成主线高度吻合**。`on_load` 装配 → 注册路由 → 状态可查但数据目录未打开 → 浏览器 `POST /astrophoto/v1/storage/open` → 清理回调关闭存储与运行日志，这条链路在 `astrophoto/host/extension.py:40-113`、`astrophoto/storage/routes.py:156-172`、`astrophoto/storage/lifecycle.py:48-73`、`astrophoto/app.py:20-70` 中逐项对得上。14 个文档引用的 ~120 个源码/测试/前端路径中，除 1 条 Feature 路径外**全部存在**。
2. **诊断章节是本次唯一发现实质契约偏差的领域**（3 条）：`SIRIL_GUI_ONLY` 未登记进错误目录；`source`/`outcome` 枚举漏项；`StorageError` 没有文档所述的 `message` 属性。
3. **最高优先级缺陷是 1 条断链**：`docs/architecture/frontend.md:109` 指向已搬迁的 Feature 路径。HEAD 中该文件仍在旧路径，**当前工作树已完成搬迁（旧路径 deleted、新路径 untracked）**，因此这是迁移进行中的直接回归，且会使 `tests/packaging/test_document_navigation.py::test_maintained_markdown_links_resolve` 失败【推断，链接存在性已直接验证】。
4. **命名与口径过期**：`双包发布` 这一页面称谓在 `docs/README.md:16`、`docs/development/testing.md:3,11` 仍在使用，而 `docs/development/publishing.md:3,30` 已明确「不单独发布或安装 MCP 包」；版本兼容「精确范围」的表述比实现窄（实现接受 `0.46.1` / `1.59.7`）。
5. **内容重复是最普遍的维护风险**（非错误）：诊断/版本/通知/日志白名单规则同时出现在 `diagnostics.md`、`frontend.md`、`standardization.md`，开库时机同时出现在 `overview.md`、`comfyui.md`、`frontend.md`、`setup-and-testing.md`、`domains/storage.md`。建议按「唯一所有者 + 其余只链接」收敛。
6. **与 AGENTS.md 未发现语义冲突**，只有重复（命令块、错误/日志/双语规则、按任务加载）。

---

## 2. 覆盖统计

| 项目 | 数量 |
| --- | --- |
| 通读文档 | 14 个文件，894 行（`docs/README.md` 43、`architecture/*` 322、`development/*` 462、`integrations/*` 67） |
| 文档内相对链接 | 188 条（14 文件内），全部解析存在性 + 锚点 |
| 仓库级链接扫描 | `docs/**`、`.agents/skills/**`、`AGENTS.md`、`README.md`、`mcp/README.md`：1 条断链 |
| 核对的实现文件 | 约 30 个（`__init__.py`、`astrophoto/{app,host/extension,host/bundles,host/compatibility,host/mcp_runtime,api/{routes,dispatch,security},core/{errors,error_catalog,paths},storage/{routes,lifecycle,data_root,runlog?},system/{diagnostics,routes,runlog},workflow/node_definition}`、`extension/{frontend-entry.ts,siril/{cli,command_table,session,process_tree,memory_preview,resident_preview,previews,processing},siril/nodes/*}`、`mcp/src/astrophoto_mcp/{server,protocol/session,runtime/{connections,runlog,task_origins},tools/*}`、`scripts/{release,start_astrophoto_dev_host.ps1}`、`pyproject.toml`、`mcp/pyproject.toml`、`frontend/{package.json,vite.config.mts,vitest.config.mts}`、`.github/workflows/ci.yml`、`.comfyignore`、`tests/{packaging,backend,integration}` 清单） |
| 逐条核对文档主张 | 架构 31 条、诊断 24 条、开发 22 条、集成 18 条 |
| 差异条目 | 18 条（ARCH-01…ARCH-18），其中需立即修 1 条、需更新 8 条、需提取/收敛 3 条、待决定 6 条 |
| 已验证一致 | 5 组（见 §3.1、§4.1、§5.1） |

**覆盖的 14 个文件**：`docs/README.md`、`docs/architecture/{overview,ownership,diagnostics,frontend,diagram}.md`、`docs/development/{setup-and-testing,standardization,testing,publishing,node-interface}.md`、`docs/integrations/{comfyui,mcp,siril}.md`。

---

## 3. 架构核对

### 3.1 已核对一致（建议保留）

| 文档位置 | 主张 | 代码实际 |
| --- | --- | --- |
| `architecture/overview.md:12-20` | V3 入口 + `on_load` 注册 aiohttp、`get_node_list()` 提供 V3 节点；领域划分 | `__init__.py:5-14`、`astrophoto/host/extension.py:26-97`；`astrophoto/{api,assets,equipment,storage,system,workflow,database,core,host}` 均存在 |
| `architecture/overview.md:22-27` | 开库时机、`~/.astrophoto/`、`ASTROPHOTO_HOME` | `astrophoto/core/paths.py:16-23`、`astrophoto/storage/routes.py:160` |
| `architecture/overview.md:29-33` | `IMAGE_PATH` 绝对路径、候选 Cache / 正式结果 Workspace | `astrophoto/workflow/{node_definition.py:150-190, results.py}`、`extension/siril/{previews.py:196-206, processing.py:32-67}` |
| `architecture/ownership.md:10-22` | 各包责任、`app.py` 为唯一组合根、`mcp/` 四层分工 | `astrophoto/app.py:20-70`；`mcp/src/astrophoto_mcp/{api,operations,protocol,tools,runtime,skills}` 与描述一致 |
| `architecture/ownership.md:26-28` | `assets/{imports,direct_imports,library,catalog,projects}`、`equipment/{devices,trains}`、`routes.py` 绑定 Pydantic | 目录均存在；`astrophoto/api/routes.py:36-60` 汇总各领域 `routes.py` |
| `architecture/diagram.md:5-46` | 组件与调用方向（runtime→mcp/extapi/nodes/bundle，extapi→lifecycle/services） | `astrophoto/host/extension.py:40-95`（`McpRuntime` 启动 76-95、路由注册 80）、`astrophoto/api/routes.py:60-80` |
| `architecture/frontend.md:27-64` | 27 处前端组件/复用点 | 全部 27 个路径存在（`frontend/src/{host/sidebar.ts,features/**,shared/**,vendor/comfyui/README.md,styles/theme.css,i18n/errorText.ts}` 逐条 `test -e` 通过） |
| `integrations/comfyui.md:5-13` | `comfy_entrypoint()`、重复加载复用运行时、清理回调、`WEB_DIRECTORY` | `__init__.py:5,8`、`astrophoto/host/extension.py:41-45,99-115`、`astrophoto/host/bundles.py:23-33` |
| `integrations/siril.md:5-20` | 命令表 1.4.5、模块清单、受控 CLI、作业对象、D-Bus、共享内存、环境变量 | `extension/siril/command_table.py:1-7`、`process_tree.py:16-36`、`memory_preview.py:11,161`、`resident_preview.py:44`、`session.py:109-137` |
| `integrations/mcp.md:7-25` | 8765/`/mcp`、`GET /mcp` + `POST /mcp/retry`、2026-07-28 之后不关联会话、`SkillsDirectoryProvider`、`runtime/logs/mcp/` | `astrophoto/host/mcp_runtime.py:18-19,170-172`、`mcp/src/astrophoto_mcp/{protocol/session.py:8-16, runtime/connections.py:117-119, server.py:26,88-94, runtime/runlog.py:92-157}` |
| `development/node-interface.md:1-11` | `NodeDefinition`/`PreviewConfig(trigger="parameter_change", candidate=...)`、`with_node_context` | `astrophoto/workflow/node_definition.py:23-34,91-107`、`workflow/preview/candidates.py:54-64` |

### 3.2 差异

**ARCH-01｜「双包发布」称谓与现行单包发行冲突**（更新）
- 【文档主张】`docs/README.md:16`「双包发布」（链接目标 `development/publishing.md`）；`docs/development/testing.md:3`「发布门禁见双包发布」、`:11`「双包边界」。
- 【文档主张】`docs/development/publishing.md:3`「MCP 是 Extension 的内置组件…不单独发布或安装 MCP 包」；`:30`「不再发布独立 MCP wheel/sdist」。
- 影响：同一仓库对发行形态给两种名称；`docs/product/requirements.md:46,48,60,76` 仍把双包当作「现有/待调整」状态，进一步放大歧义。
- 建议：`docs/README.md:16`、`docs/development/testing.md:3,11` 改为「Extension 发行 / 单包发行」；`docs/product/requirements.md` 由产品所有者确认后更新（待决定项）。

**ARCH-02｜版本兼容「精确范围」比实现窄**（待决定）
- 【文档主张】`docs/architecture/diagnostics.md:59`「状态接口返回精确范围 `=0.46.0`、`=1.59.6`」，且「本期实际验证 ComfyUI 0.46.0 和 Frontend 1.59.6」。
- 【代码实际】`astrophoto/host/compatibility.py:8-9`：`BACKEND=((0,46,0),(0,46,1))`、`FRONTEND=((1,59,6),(1,59,7))`；`:36` 上报 `range="=0.46.0"`；`:30-35` 判定 `0.46.1/1.59.7` 为 `supported`。
- 【测试覆盖】`tests/backend/test_compatibility.py:12-31` 只覆盖 `0.46.0/0.47.0/None`，未覆盖补丁窗口。
- 影响：状态页对 `0.46.1` 显示 `supported`，但 `range` 文案是 `=0.46.0`；文档「精确」二字与行为不一致，属用户可见的兼容提示口径。
- 可选方案：(a) 文档改为「接受 `0.46.x`/`1.59.x` 补丁窗口，上报基线版本」（改动 1 行，风险低）；(b) 实现改成精确匹配并补测试（改 `compatibility.py` + 1 个单测，风险中：可能把可用补丁版本标成不兼容）；(c) 让 `range` 反映真实窗口（需前端文案配合，改动最大）。

**ARCH-03｜「storage 不依赖业务类型」与 `storage/lifecycle.py` 的实现分工不符**（待决定）
- 【文档主张】`docs/architecture/ownership.md:12`「`astrophoto/storage/` … 不构造或恢复业务服务，也不依赖业务类型」。
- 【代码实际】`astrophoto/storage/lifecycle.py:25,51-61` 在 `open_storage_resources()` 中导入并构造 `..app.AstroPhotoRuntime`；`astrophoto/app.py:31-62` 在该对象上装配 `assets/library/equipment/optical_trains/imports/direct_imports/migrations` 并执行 `recover_managed_renames`、`library.recover_node_results()`、`direct_imports.recover()`、`operations.recover()`、`compact_tasks`。
- 【代码实际】`astrophoto/app.py:23-27` 的注释自称「`StorageRuntime` alone stays usable for storage tests and never imports a business domain」——即分层意图在 `storage/runtime.py` 成立，在 `storage/lifecycle.py` 被打破（延迟导入）。
- 影响：读者按 ownership.md 会以为业务装配只发生在 `app.py`；实际入口在 `storage/lifecycle.py`，排查启动顺序/恢复责任时会走错文件。
- 可选方案：(a) 文档改写为「`storage/runtime.py` 不依赖业务类型；开库装配由 `storage/lifecycle.py` 调用 `app.py` 完成」（1 行，推荐）；(b) 把 `open_storage_resources` 移到宿主装配层（改 2-3 文件，风险中）。

**ARCH-04｜断链：前端文档指向已搬迁 Feature**（更新，最高优先）
- 【文档主张】`docs/architecture/frontend.md:109` → `../../.agents/features/2026-12-05-01-standardization/UI.md#2-节点错误与详情`。
- 【事实】HEAD 中该文件存在（`git cat-file -e HEAD:.agents/features/2026-12-05-01-standardization/UI.md` 通过）；**当前工作树**该目录全部条目为 `D`（已删除，未提交），内容已移动到 `.agents/features/archive/2026-12-05-01-standardization/UI.md`（untracked），且该文件确有标题 `## 2. 节点错误与详情`（可作 `#2-节点错误与详情` 锚点）。
- 【测试覆盖】`tests/packaging/test_document_navigation.py:15-41` 遍历 `docs/**/*.md` 并对每个相对链接断言 `path.exists()`；按该逻辑本链接在工作树状态下失败【推断，未运行测试】。
- 影响：文档断链 + 文档门禁红；且 `docs/development/standardization.md:17` 用未链接的「Feature `UI.md`」指同一份材料，读者无法定位。
- 建议：链接改成 `../../.agents/features/archive/2026-12-05-01-standardization/UI.md#2-节点错误与详情`（若归档目录随后被 Git 跟踪）；同时确认搬迁提交包含 `archive/` 目录，否则链接仍指向 untracked 路径。

**ARCH-05｜宿主基准版本号漂移**（更新）
- 【文档主张】`docs/development/setup-and-testing.md:33`「隔离 .venv：Python 3.12.16、Torch 2.15.0+cpu、Backend 0.46.0、Frontend 1.59.6」。
- 【事实】实际 `ComfyUI-0.46.0/.venv` 与扩展 `.venv` 均为 `Python 3.12.15`；`comfyui_version.__version__="0.46.0"`、`comfyui_frontend_package-1.59.6`、`torch-2.15.0` 一致（`+cpu` 变体未单独验证）。
- 影响：仅为基准表数字，但本表被用作「本期实际验证」依据，应准确。
- 建议：改为 `3.12.15`，或把该列降级为「3.12.x」。

**ARCH-06｜测试替身仍标注 0.45.0 源码签名**（待核实 / 更新）
- 【文档主张】`docs/development/setup-and-testing.md:102`「使用按 0.45.0 源码签名编写的窄 test double」。
- 【代码实际】`tests/conftest.py:15-16` 仅写「Narrow V3 test double for the host APIs used by this test suite」，未声明版本；宿主基准是 0.46.0（同文件 `:33`）。
- 影响：读者无法判断替身是否已按 0.46.0 复核，与「集成时优先复用目标版本的原生机制」形成落差。
- 建议：核对替身涉及的 V3 签名后改为 0.46.0，或明确写「替身不需要随宿主补丁升级」。

**ARCH-07｜`locales/` 职责描述偏大**（更新）
- 【文档主张】`docs/development/setup-and-testing.md:20`「`js/`、`locales/`：宿主加载的 JS/CSS 产物和随扩展发布的界面与节点翻译」。
- 【代码实际】`locales/en/main.json`、`locales/zh/main.json` 只有 `nodeCategories`；`locales/zh/nodeDefs.json` 为 71 个节点的中文定义；**界面文案**在 `frontend/src/i18n/locales/{en,zh}/{sidebar,assets,mcp}.json`（打进 `js/main.js`）与 `extension/siril/frontend/locales/{en,zh}/siril.json`（`tests/packaging/test_frontend_translation_keys.py:26-40` 印证）。
- 建议：改为「宿主侧节点分类/节点名翻译；界面文案随 `frontend/src/i18n/` 与 Bundle 词典打包进 `js/`」。

**ARCH-08｜`StorageError` 没有 `message` 属性**（更新）
- 【文档主张】`docs/architecture/diagnostics.md:7`「`StorageError` 保留稳定 `code`、可选短 `message` 和结构化 `details`」。
- 【代码实际】`astrophoto/core/errors.py:9-15`：只有 `self.code`、`self.details`，消息经 `super().__init__(message or code)` 进入 `args`；仓库内无 `.message` 读取（`rg '\.message\b'` 仅命中 `context.message.name` 与前端 `Error.message`）。
- 影响：按文档写 `err.message` 会 `AttributeError`；正确写法是 `str(err)`（`astrophoto/workflow/node_definition.py:166` 即如此）。
- 建议：文档改为「`code` + 异常文本（`str()`）+ `details`」，或给 `StorageError` 补 `message` 属性（改动小但会新增未使用属性，违背 AGENTS.md「不要存而不用」）。

**ARCH-09｜`storage/` 之外：`assets/groups` 未在所有权表出现**（更新 / 低）
- 【文档主张】`docs/architecture/ownership.md:26` 枚举 `assets/{imports,direct_imports,library,catalog,projects}`。
- 【代码实际】`astrophoto/assets/` 还有 `groups/`（`registry` 打包强制要求 `astrophoto/assets/groups/queries.py`、`writes.py`，见 `scripts/release.py:85-86`）。
- 建议：在 ownership.md:26 补 `groups/`（素材分组），否则按文档找不到该模块的规则所有者。

---

## 4. 诊断核对

### 4.1 已核对一致

- 错误类别/HTTP/日志级别 11 行表（`diagnostics.md:9-21`）与 `astrophoto/core/error_catalog.py:79-93` 的 `CATEGORY_STATUS`/`CATEGORY_LEVEL` **逐项完全相同**；未知码回落 `422/input/WARNING/非公开`（`:118-119`）与 `diagnostics.md:7`「保持 422 默认」一致。
- JSONL 目录与保留（`diagnostics.md:30`）与 `astrophoto/system/runlog.py:30-35,319-323` 一致：`5 MiB`/文件、`100 MiB` 总量、`7 天`、`runtime/logs/{host,siril}`；MCP 侧 `runtime/logs/mcp`（`mcp/src/astrophoto_mcp/runtime/runlog.py:74,138,157`）。
- 高频轮询静默（`diagnostics.md:44`）与 `astrophoto/api/dispatch.py:28-60` 一致：`quiet` 路由为 `/storage/lifecycle`、`/storage/operations`、`/mcp`（`storage/routes.py:158,172`、`host/mcp_runtime.py:170`），仅记录失败/拒绝/≥1000 ms。
- 导出接口与产物（`diagnostics.md:49-53`）与 `astrophoto/system/diagnostics.py:15-16,76-84,180-236`、`astrophoto/system/routes.py:59` 一致：7 个固定成员 + 可选 `siril/<run_id>.log`、默认 30 分钟/任务前推 5 分钟/上限 1 天、`25 MiB`、`413 DIAGNOSTICS_TOO_LARGE`、`404 DIAGNOSTICS_NOT_FOUND`、`include_raw_output` 需 `raw_acknowledged`、`auth="storage_open"`（本机同源、非 Agent）。
- 节点错误包装（`diagnostics.md:23`、`standardization.md:24`）与 `astrophoto/workflow/node_definition.py:164-170` 一致：`AstroPhoto/<CODE>: ` 前缀、`>200` 截断为 `199 + "…"`、保留 `details`。
- 写入丢失证据（`diagnostics.md:45`）：`astrophoto/system/runlog.py:220-221` `logging.records_lost`、`mcp/.../runlog.py:224-225` `events.dropped`。
- 版本来源（`diagnostics.md:57`）与 `compatibility.py:39-53` 一致：优先 `comfyui_version.__version__` 与 `comfyui_frontend_package` 元数据，读取失败 → `unverified`，Siril 由 Bundle `software.status()` 派生。
- 前端呈现（`frontend.md:105`、`frontend.md:107`）与 `frontend/src/features/sidebar/Sidebar.tsx:95-103`（`state !== 'supported'` 才显示提示点，与后端整体状态只在 `unsupported/unverified` 中取值一致，`compatibility.py:84`）、`features/diagnostics/DiagnosticsDialog.vue`、`i18n/errorText.ts` 一致。

### 4.2 差异

**ARCH-10｜`SIRIL_GUI_ONLY` 未登记进错误目录**（更新 / 需补登记）
- 【文档主张】`docs/architecture/diagnostics.md:7`「按生产码登记类别、HTTP 状态和日志级别」；`docs/development/standardization.md:23`「生产码登记在 `astrophoto/core/error_catalog.py`；未知码不能伪装成已知业务错误」。
- 【代码实际】`extension/siril/cli.py:41` 抛出 `StorageError("SIRIL_GUI_ONLY" if path.is_file() else "SIRIL_NOT_FOUND")`；`astrophoto/core/error_catalog.py:11-77` 无此码 → `spec_for()` 回落 `422 input WARNING public=False`（语义上应属 `external`）。
- 【覆盖缺口】`tests/backend/test_error_catalog.py:12-34` 用 AST 只取 `args[0]` 为 `ast.Constant` 的调用；此处首参是 `IfExp`，**静默漏检**；`docs/development/standardization.md:132` 已声明「动态码不在证明范围」，所以文档自身一致，但代码违反了规则。
- 【其他证据】该码在前端有词典（`extension/siril/frontend/locales/{en,zh}/siril.json`）、有行为测试（`tests/backend/test_siril.py`），只缺后端分类。
- 建议：在 `error_catalog.py` 的 `EXTERNAL` 或 `INPUT` 中登记（按产品语义择一），并考虑让门禁识别 `IfExp` 常量分支；文档侧在 `diagnostics.md` 增一句「条件表达式产生的码需逐个登记」。

**ARCH-11｜`source` 枚举不完整**（更新 / 低）
- 【文档主张】`docs/architecture/diagnostics.md:35` 列出 8 个 `source`。
- 【代码实际】`astrophoto/system/runlog.py:149` 非法/缺失时回落 `"host"`；`mcp/src/astrophoto_mcp/runtime/runlog.py:224` 写 `"mcp.log"`（`events.dropped`）。`_SOURCE` 正则（`runlog.py:27`）不做白名单，任意 `[a-z][a-z0-9_.]{1,63}` 都会落盘。
- 建议：文档补 `host`（回落值）与 `mcp.log`，并说明「未登记值不会被拒绝，只会原样写入」。

**ARCH-12｜`outcome` 枚举漏 `rejected`**（更新 / 低）
- 【文档主张】`docs/architecture/diagnostics.md:39`「`succeeded`、`failed`、`denied`、`cancelled`、`partial` 等」。
- 【代码实际】`mcp/src/astrophoto_mcp/runtime/runlog.py:312-314` 记录 `outcome="rejected"`（`call_tool` 被拒绝）。
- 建议：枚举补 `rejected`；「等」字保留但枚举项应覆盖真实取值。

**ARCH-13｜诊断规则三处重复**（提取 / 收敛）
- `25 MiB` + 「Show report 是另一项功能」：`diagnostics.md:51-53`、`frontend.md:105`、`standardization.md:64-65`。
- 通知时长 4s/8s：`frontend.md:17`、`standardization.md:46`（另有 `:92` 复述）。
- 日志字段白名单：`diagnostics.md:32-45`、`standardization.md:42-47`。
- 影响：任一处改动都要同步 3 个文件，历史上已出现口径差异（ARCH-11/12 即白名单抄写不全的一种表现）。
- 建议：`diagnostics.md` 为唯一所有者；`frontend.md`/`standardization.md` 改为「见诊断契约 <link>」保留 1 句可执行摘要。

---

## 5. 开发 / 集成核对

### 5.1 已核对一致（命令与路径全部存在/可解析）

| 文档位置 | 主张 | 验证 |
| --- | --- | --- |
| `setup-and-testing.md:60-80` | 8 条 pnpm/uv 日常命令 | `frontend/package.json` 有 `build/test/typecheck/lint/watch/check:build/check:proxy`；`test:host` 存在；`pnpm -C frontend test` = `vite build && vitest run`（与 `:90` 描述一致） |
| `setup-and-testing.md:96-99,196-201` | pytest/ruff/release 命令 | `pyproject.toml:52-65` testpaths/markers/norecursedirs 一致；`scripts/release.py:163-172` 有 `sync/check/registry/artifacts` 四个子命令及 `--tag/--registry` |
| `setup-and-testing.md:36,40-56` | `requires-python`、`.python-version`、宿主 clone/启动 | `pyproject.toml:12` `>=3.12,<3.13`；`.python-version`=`3.12`；`ASTROPHOTO_HOME`+`8188` 与 `scripts/start_astrophoto_dev_host.ps1:1-18` 一致 |
| `setup-and-testing.md:86-89` | CI 固定 uv 0.13.8 / Node 26.13.1 / pnpm 11.13.1、Playwright `--with-deps` | `.github/workflows/ci.yml:19,22,25-31` 完全一致 |
| `setup-and-testing.md:117-155` | 隔离预览宿主命令（`main.py --cpu --base-directory …`） | 语法与宿主 CLI 一致；`$TEMP/astrophoto-http-host-v046-{src,env}` 实际存在 |
| `setup-and-testing.md:157-166` | 宿主回归 `-m host`、`test:host --nodes-2` | `pyproject.toml:59` marker、`frontend/tests/host/*.mjs`、`package.json` 的 `test:host` 一致 |
| `setup-and-testing.md:213-218` | `ASTROPHOTO_HOME`、`config/`、`database/assets.db`、`storage/Local/`、`runtime/locks/` | `astrophoto/core/paths.py:16-23`、`astrophoto/storage/data_root.py:33,41,197-204`、`astrophoto/storage/lifecycle.py:24-25` |
| `testing.md:9-13,15-24` | 分层表与逐项测试入口 | `tests/{nodes,backend,integration,packaging}`、`tests/library_http_report.py`、`tests/packaging/test_api_inventory.py`、`test_document_navigation.py` 均存在；`test_photography_library.py:1371` 节点存在 |
| `testing.md:37-40` | `-p tests.library_http_report --library-http-report` + CI 上传 `library-http-coverage-py<版本>` | `ci.yml:40-48`（artifact 名 `library-http-coverage-py3.12`） |
| `standardization.md:110-125` | 阻断门禁 10 条 | 与 `ci.yml:26-50` 对应（CI 另含 `release.py check/registry/artifacts`，已在 `publishing.md:30` 说明） |
| `standardization.md:127-133` | 5 个可靠门禁及其局限 | 5 个测试文件全部存在，局限描述与实现一致（`test_error_catalog.py` 的 AST 限制见 ARCH-10） |
| `publishing.md:5-12` | 版本唯一来源、MCP 读取根 `pyproject.toml` | `mcp/src/astrophoto_mcp/__init__.py:4-6` 读 `parents[3]/pyproject.toml` |
| `publishing.md:22` | 构件包含内容 | `scripts/release.py:78-115` 的 `required` 集合与之一致（`mcp/src`、Skill、`js/main.js`、`locales/*`、LICENSE/README） |
| `publishing.md:24` | `.comfyignore` 排除 + Git 跟踪筛选 | `scripts/release.py:59-72` 读取 `.comfyignore` 并对 `git ls-files --cached --others` 过滤；`.comfyignore:1-40` 覆盖 MCP 测试/前端源码/测试/数据库/日志 |
| `integrations/comfyui.md:9-11` | `ProcessingBundle` 五契约 + 可选 `previews` | `astrophoto/host/bundles.py:20-33`（`previews/initialize_storage/routes/node_types/processing_state/shutdown`） |
| `integrations/siril.md:9-19` | 受控命令、隔离工作副本、缓存/工作区租约 | `extension/siril/previews.py:196-206`（`preview.job`，`source="host.siril"`）、`processing.py:32-67`（`siril.run`）与 `diagnostics.md:37` 事件名一致 |
| `integrations/mcp.md:25` | 数据根未就绪时写宿主 stderr、不创建数据目录 | `mcp/.../runlog.py:31-33,92,138` + `astrophoto/host/mcp_runtime.py` `root_provider=ready_root`（`extension.py:73-76`） |

### 5.2 差异

**ARCH-14｜`publishing.md:24` 对打包机制的描述与脚本不符**（更新 / 低）
- 【文档主张】「构建从 Git 跟踪文件及未忽略的新文件中筛选，在**临时 Git index** 使用 comfy-cli 的 `zip_files`，不修改用户的 Git index」。
- 【代码实际】`scripts/release.py:59-72` 才做「Git 跟踪 + `.comfyignore` 过滤」；`build_registry()`（`:137-160`）把白名单文件**复制到临时目录**，在该目录 `git init && git add .`，再调用 `comfy_cli.file_utils.zip_files(includes=...)`。仓库自身的 Git index 全程未触碰（结论一致），但机制是「临时仓库」而非「临时 index」。
- 建议：改成「先在仓库内按 Git 跟踪 + `.comfyignore` 筛出白名单，复制到临时目录并新建一次性 Git 仓库交给 comfy-cli 打包」。

**ARCH-15｜门禁命令缺少 PYTHONPATH 说明**（更新 / 低）
- 【文档主张】`standardization.md:119` `uv run pytest -c mcp/pyproject.toml mcp/tests`（无附加说明）；`setup-and-testing.md:98` 同命令但注明「需将 mcp/src 加入 PYTHONPATH」；`ci.yml:47-49` 显式 `PYTHONPATH: mcp/src`。
- 【代码实际】`mcp/pyproject.toml:4` `pythonpath=[".."]`（指向仓库根，不含 `mcp/src`），`mcp/tests/conftest.py:3` 直接 `from astrophoto_mcp.server import …`。
- 影响：从 `standardization.md` 复制命令的执行者会遇 `ModuleNotFoundError`【推断，未执行】。
- 建议：`standardization.md` 的代码块统一写成 `PYTHONPATH=mcp/src uv run pytest -c mcp/pyproject.toml mcp/tests`（或在 `pyproject.toml` 侧修好 `pythonpath`）。

**ARCH-16｜预览工作区路径在当前工作树不存在**（保留 / 标注时态）
- 【文档主张】`setup-and-testing.md:122,126`、`:157-166` 依赖 `.artifact/frontend-preview/`、`.artifact/frontend-migration/`。
- 【事实】`.artifact/` 当前只有 `mcp-test-*` 4 个文件，无 `frontend-preview/`、`frontend-migration/`（属 gitignore 的开发工件）。
- 建议：不删；在段首补「首次执行时按下列命令创建」，避免读者误以为是仓库既有目录。

**ARCH-17｜孤儿页与入口缺口（导航一致性）**（更新）
- 【事实】`docs/product/场景/AstroPhoto MCP 生命周期.md`、`docs/product/场景/项目初期.md` 在 `docs/**`、`.agents/skills/**`、`AGENTS.md`、`README.md`、`mcp/README.md` 内**无任何入链**（链接口径含 URL 编码）；另两篇 `场景` 页只被 `docs/product/assets/overview.md`/`requirements.md` 引用。
- 【文档主张】`docs/README.md:4-16` 自称长期知识入口；`:24-28` 规定「按任务加载」路径，但未提 `docs/product/场景/`。
- 另外 `docs/README.md:26` 提到「全局 `feature-lifespan` skill」但**不给链接**（其它 skill 均给链接，如 `:18`、`:28`），而该 skill 位于 `.agents/skills/feature-lifespan/SKILL.md`（当前 untracked，属本次归档/重组改动的一部分）。
- 建议：`docs/README.md` 增一行「场景与目标体验 → `product/场景/`」；`feature-lifespan` 补 `../.agents/skills/feature-lifespan/SKILL.md` 链接；两篇孤儿页由产品所有者决定挂到 `requirements.md` 还是归档（待决定）。

**ARCH-18｜与 AGENTS.md 的重复与一致性**（提取 / 保留）
- 无**语义冲突**：命令集（`AGENTS.md#Commands` vs `setup-and-testing.md:60-80`）、8188 端口、uv 独立工作区、MCP 只走公开接口、前端需用户确认，两处一致。
- 重复项（建议保留 AGENTS.md 为治理口径、docs 为操作细节，互相链接而非复述）：
  - 命令块：`AGENTS.md`「Commands」≈ `setup-and-testing.md:60-80`（逐条含注释的版本更详尽）与 `standardization.md:113-125`（门禁子集）。
  - 错误码/双语/日志/通知规则：`AGENTS.md`「工程与数据约束」+「Nodes and User-Facing Behavior」≈ `standardization.md:21-71`（同为清单式，措辞高度重叠）。
  - 任务入口：`AGENTS.md`「按任务读取」≈ `docs/README.md:24-28`。
- 建议：`standardization.md` 的 §2 保留「可执行检查项」，把理由句改为回链 `AGENTS.md`；`setup-and-testing.md` 命令块保留（AGENTS.md 只留 6 条最常用），避免两处同时扩写。

---

## 6. 导航、断链与重复清单

| 类别 | 结论 | 证据 |
| --- | --- | --- |
| 断链 | 1 条（ARCH-04） | `docs/architecture/frontend.md:109`；仓库级扫描 `docs/**` + `.agents/skills/**` + `AGENTS.md` + `README.md` + `mcp/README.md` 仅此一条 |
| 失效锚点 | 0 条 | 188 条相对链接的 `#anchor` 全部可在目标文件标题 slug 中命中 |
| 未索引页 | 2 个孤儿页 + `architecture/diagram.md` 仅经 overview 可达 | ARCH-17 |
| 无链接的 skill 提及 | 1 处 | `docs/README.md:26`（`feature-lifespan`） |
| 三处以上重复 | 3 组 | `25 MiB`/Show report、通知时长、日志白名单（ARCH-13）；另一组是开库生命周期（`overview.md:25`、`comfyui.md:7`、`frontend.md:11`、`setup-and-testing.md:217`、`domains/storage.md:17`，其中 `domains/storage.md` 为所有者，其余应只摘要+链接） |
| 文档间口径冲突 | 2 组 | `双包`（ARCH-01）、兼容范围（ARCH-02） |
| 文档↔代码口径偏差 | 8 条 | ARCH-02/03/05/06/07/08/09/10/11/12/14/15 |

---

## 7. 冲突清单（含不确定性）

| 编号 | 文档（路径:行） | 实现/事实（路径:行） | 影响 | 证据类型与不确定性 | 可选方案与代价 |
| --- | --- | --- | --- | --- | --- |
| ARCH-01 | `docs/README.md:16`、`docs/development/testing.md:3,11` | `docs/development/publishing.md:3,30`（单包） | 发行形态表述不一致，误导贡献者与用户 | 【文档主张】双方文字；不确定：`docs/product/requirements.md:46,60` 是否仍以双包为目标 | 改 3 处称谓语（低成本）；产品或需同步 requirements（中） |
| ARCH-02 | `docs/architecture/diagnostics.md:59` | `astrophoto/host/compatibility.py:8-9,30-36`；`tests/backend/test_compatibility.py:12-31` | 状态页把补丁版本标 `supported`，但文案 `=0.46.0` | 【代码实际】+【测试覆盖】；待核实：补丁窗口是否产品决定 | 改文案（低）/ 改实现+补测（中）/ 改上报窗口（高） |
| ARCH-03 | `docs/architecture/ownership.md:12` | `astrophoto/storage/lifecycle.py:25,51-61`；`astrophoto/app.py:31-62` | 启动/恢复责任定位错误 | 【代码实际】；无不确定性 | 改文档（低，推荐）/ 移层（中） |
| ARCH-04 | `docs/architecture/frontend.md:109` | 旧路径已 `D`、新路径 `.agents/features/archive/2026-12-05-01-standardization/UI.md`（untracked） | 断链 + 文档门禁红 | 【事实】+【推断：测试会红】；不确定：归档目录是否随同提交 | 改链接（极低）；若归档未提交需先提交（低） |
| ARCH-05 | `docs/development/setup-and-testing.md:33` | `.venv` `python -V` = 3.12.15；`comfyui_version.py`=0.46.0；`comfyui_frontend_package`=1.59.6 | 基准表数字不准 | 【事实】；`+cpu` 未验证 | 改 1 个数字（极低） |
| ARCH-06 | `docs/development/setup-and-testing.md:102` | `tests/conftest.py:15-16`（未标版本），宿主 0.46.0 | 替身是否过期不可判定 | 【文档主张】；待核实 | 核对后改版本号（低）或加一句说明（极低） |
| ARCH-07 | `docs/development/setup-and-testing.md:20` | `locales/{en,zh}/main.json`=nodeCategories、`locales/zh/nodeDefs.json`；界面文案在 `frontend/src/i18n/locales/**`、`extension/siril/frontend/locales/**` | 新人按错位置找文案 | 【代码实际】 | 改 1 行（极低） |
| ARCH-08 | `docs/architecture/diagnostics.md:7` | `astrophoto/core/errors.py:9-15`（无 `message` 属性） | 按文档写 `err.message` 会崩 | 【代码实际】；`tests/nodes/test_sources.py:100` 的 `.message` 属其它类型 | 改文档（极低，推荐）/ 加属性（低，但引入未用字段） |
| ARCH-09 | `docs/architecture/ownership.md:26` | `astrophoto/assets/groups/`；`scripts/release.py:85-86` | 找不到素材分组规则所有者 | 【代码实际】 | 补 5 字（极低） |
| ARCH-10 | `docs/architecture/diagnostics.md:7`、`docs/development/standardization.md:23` | `extension/siril/cli.py:41`；`astrophoto/core/error_catalog.py:11-77`；门禁 `tests/backend/test_error_catalog.py:12-34` | 该码按 `input/422/WARNING` 处理且不公开，语义应为外部软件限制 | 【代码实际】；待核实：应归 `external` 还是 `input` | 登记码（低）+ 可选强化门禁（中） |
| ARCH-11 | `docs/architecture/diagnostics.md:35` | `astrophoto/system/runlog.py:27,149`；`mcp/.../runlog.py:224` | 日志字段文档不及实现 | 【代码实际】 | 补 `host`、`mcp.log`（极低） |
| ARCH-12 | `docs/architecture/diagnostics.md:39` | `mcp/.../runlog.py:312-314`（`rejected`） | 同上 | 【代码实际】 | 补枚举（极低） |
| ARCH-13 | 三文件重复（见 §4.2） | — | 三处同步成本、已出现抄写遗漏 | 【文档主张】 | 收敛到 `diagnostics.md`（中：需重写 2 段） |
| ARCH-14 | `docs/development/publishing.md:24` | `scripts/release.py:59-72,137-160` | 复现打包机制的理解偏差 | 【代码实际】 | 改 1 句（极低） |
| ARCH-15 | `docs/development/standardization.md:119` | `mcp/pyproject.toml:4`、`mcp/tests/conftest.py:3`、`ci.yml:47-49` | 复制命令会失败 | 【推断】未执行 | 命令补 `PYTHONPATH`（极低）或改 `pyproject`（低） |
| ARCH-16 | `docs/development/setup-and-testing.md:122,126,157` | `.artifact/` 仅 4 个 `mcp-test-*` 文件 | 读者找不到既有预览工作区 | 【事实】（gitignore 工件） | 补「首次创建」说明（极低） |
| ARCH-17 | `docs/README.md:4-16,24-28` | 2 个孤儿 `场景` 页；`feature-lifespan` 无链接 | 入口不完整 | 【事实】 | 补索引行+链接（低）；孤儿页去留待产品决定 |
| ARCH-18 | `AGENTS.md` vs `setup-and-testing.md`/`standardization.md`/`docs/README.md` | 无冲突，仅重复 | 双维护成本 | 【文档主张】 | 保留分工+回链（中） |

---

## 8. 未覆盖范围

1. **未运行任何测试/脚本**（硬约束）：ARCH-04 的「文档门禁变红」、ARCH-15 的「命令失败」均为逻辑推断；未验证 `scripts/release.py registry` 端到端、`frontend check:*`、`mcp/tests`。
2. **真实宿主/浏览器未参与**：`frontend.md` 中交互细节（悬停/点击/Esc、任务面板、节点错误 DOM Widget）只做源码级核对，未做 UI 验收；状态页兼容提示只核对条件表达式。
3. **未验证的外部事实**：真实 Siril 1.4.5 CLI 行为、`ASTROPHOTO_SIRIL_*` 实际生效、Windows 作业对象强杀、D-Bus 分支、共享内存限制；`torch …+cpu` 变体。
4. **未覆盖的同批文档**：`docs/api/**`、`docs/domains/**`、`docs/product/**`（仅作为引用目标抽查），因此 MCP 工具页与 `tools/` 的逐条对应、领域不变量、生成页与 `inventory.json` 一致性未核。
5. **未评估**：`.agents/skills/**` 内容与 docs 的规则重叠（只检查了链接存在性）；`docs/reference`/`benchmark` 等目录不涉及。
6. **未核对内嵌链接文本与目标是否同义**（如「双包发布」指向「Extension 发行」），仅列为一处命名问题。

## 9. 下一轮建议（按性价比排序）

1. **先修 ARCH-04 断链**并把 `.agents/features/archive/` 纳入提交；这是唯一会直接让文档门禁失败的点，改动 1 行。
2. **一次性清理 4 条「低风险高确定性」口径偏差**：ARCH-05（3.12.15）、ARCH-07（locales 职责）、ARCH-11/12（source/outcome 枚举）、ARCH-14（打包机制措辞）。均为单行修改，可合并到一次 docs 提交。
3. **把 ARCH-01 + ARCH-17 交给产品所有者**：统一「Extension 单包发行」称谓、决定两篇 `场景` 孤儿页的归属；期间可先在 `docs/README.md` 补索引以消除不可达页。
4. **ARCH-10 走实现侧修复**：登记 `SIRIL_GUI_ONLY` 到正确类别，并评估是否让 `test_error_catalog.py` 也解析 `IfExp` 常量分支；同时在 `standardization.md` 补一句「条件表达式码需人工登记」。
5. **ARCH-02/03/08 需决策而非编辑**：兼容窗口语义、存储分层表述（文档 or 代码）、`StorageError.message`（文档 or 属性）。建议在文档重建 Feature 中作为「待核对事项」立项，避免各文档各自修改。
6. **文档结构层面**：按 ARCH-13/ARCH-18 做一次收敛——`diagnostics.md` 独占诊断/日志/导出/版本；`frontend.md` 独占交互规范；`standardization.md` 只留检查清单并回链；`setup-and-testing.md` 保留命令但删除与 AGENTS.md 逐字重复的解释句。此项改动面较大，建议在所有事实性修正落地后单独提交。

---

### 附：本次核对使用的只读命令（摘要）

`git rev-parse HEAD`、`git status --porcelain`、`git cat-file -e`、`git log`、`rg`（含 `--glob '!*.pyc'` 与目录限定）、`find`/`ls`、`read`（指定行区间）、`python - <<EOF`（仅进程内解析 Markdown 链接、JSON 键与 `error_catalog` 常量，未写仓库文件）。

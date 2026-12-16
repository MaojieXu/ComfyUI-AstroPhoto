# AstroPhoto 旧版实现与测试文档清理

## 当前状态

- **Phase 1–8 已完成，用户验收通过。** 独立只读审查未发现阻碍推送的实质回归。已按用户要求归档至 `completed/refactor/`。
- 建档日期为 2026-12-16。工作区位于 `main`，HEAD 为 `44b04ed3`。已有未提交改动，不能仅凭 HEAD 判断哪些步骤已完成。
- 用户要求完成剩余阶段，明确在 Phase 8 统一测试，允许隔离画布、MCP 与正式队列验证。保留[原始清理方案](original-plan.txt)供核对，以本日志的决定和实测结果为准。
- 开发宿主为 http://127.0.0.1:8188/ 。刷新后从文件来源连接「基础节点 → 几何变换 → 裁剪」，核对 Inspector、原像素选区和参数同步。再用背景组的点集控件核对采样。
- 用户已授权提交当前项目并推送到 `origin/main`。未要求发布或调整分支。隔离测试的队列历史、已入库素材和 `.artifact/cleanup-phase8-input/` 仅保留在本地。

## 需求背景

项目未上线，没有历史用户版本需要维护。此前节点声明、预览挂载和诊断接口存在多条路径。即使宿主只注册声明式节点，旧测试、打包清单和开发说明仍可能要求保留失效代码。开发者新增处理软件时，也会被迫修改项目根测试。

目标是让开发者只需维护当前节点声明及所属 Software。用户在画布与 MCP 中应继续使用相同的节点、参数和预览结果。清理不能损害文件安全、并发控制、取消处理、当前故障恢复和正式结果管理。

## 当前需求

| 编号 | 要求 | 状态 |
| --- | --- | --- |
| R1 | 统一后端节点声明、注册和宿主适配，保留执行诊断、取消与回执。 | 已确认，Phase 1 已完成 |
| R2 | 保留 `SoftwareBundle`、`PreviewService` 和 `NodeResults`，核对并清理旧预览接口、响应模型、前端挂载和专属测试。 | 已完成，见 S2、S3 |
| R3 | 具体 Software 的所有测试、夹具和样本由该软件独立维护，注册、发行、真实宿主与跨模块集成都无例外。 | 已完成，见 S4 |
| R4 | 移除仅为历史格式存在的分支。尚有现行业务职责的实现先核实，再决定保留或提取。 | 已按调用方清理，见 S5 |
| R5 | 现行文档描述实际项目，清理失效引用、过时节点清单和文档测试指令，保留有效排障方法。 | 已完成，见 S6 |
| R6 | 以源码、产物、真实宿主与用户预览分别验证最终结果，不将阶段验证当作整体验收。 | 自动化与隔离实机通过，用户验收通过 |

### 范围限制

不合并或删除基础算法，不移动 Core，不重命名 `SoftwareBundle`，不实现软件开关，不重构整套 SQLite、Storage 或统一预览生命周期。不改变现行 UI 设计，不清空项目 Skill 或历史笔记，不调整分支或发布版本。

## 方案与决策

### 目标架构与业务流程

```text
ComfyUI → AstroPhotoExtension
          ├── Core 注册表
          └── BasicNodesBundle
                   ↓
          register_nodes → Registration
          ├── V3 节点定义与正式执行 → NodeResults → 下游读取或显式入库
          └── 组件与预览声明
              ├── 画布 → 声明式预览 → Inspector / 选区编辑
              └── MCP → HostServices → 预览、比较与决策
                        两个入口共用 PreviewService
```

- 节点定义来自 `astrophoto.workflow`。Core 与 Basic Nodes 分别登记，重复 ID 在装配时拒绝。`Registration` 生成宿主类型和预览描述。
- 画布读取 `GET /astrophoto/v1/node-components/widgets`。当前节点通过 `mode="declared"` 返回 `node_type`、`definition`、`zh`。节点和参数值由宿主保存，预览按来源、端口和帧选择图像。
- `POST /astrophoto/v1/node-components/preview` 服务于声明式预览。保留目录选帧、缩放、矩形和点集坐标、输入输出对照、缓存失效及资源释放。
- MCP 的 `node_preview`、`node_compare` 和 `node_decide` 共用当前与最佳版本。无基准时先建立基准，过期选择须拒绝，不能覆盖新的最佳结果。
- 正式执行按节点声明分配输出位置。只在全部启用输出通过核验后发布，失败或取消时不覆盖已发布结果。执行日志保留关联 ID，宿主中断原样传播，入库受理与任务完成分别记录。
- 测试所有权先于测试类型。根 `tests/` 仅覆盖独立于具体 Software 的公共框架和 Core。涉及某个软件的场景只进入 `src/astrophoto_software/<软件名>/tests/`。不为文档结构、历史模板和归档形式建立测试。

### 实施计划

以下阶段按原方案编号记录。同一交付批次统一切换预览前后端。

| 阶段 | 优先级与进度 | 计划及完成条件 |
| --- | --- | --- |
| Phase 1 后端声明 | P0 · **已完成** | 诊断提取、旧声明删除、统一注册、旧声明专属测试和打包要求处理完毕。见 S1。 |
| Phase 2 预览后端 | P0 · 已完成 | 删除旧模型、FITS 专用 HTTP 入口、文件缓存链与专用显示转换。保留共享像素、拉伸和区域读取。 |
| Phase 3 预览前端 | P0 · 已完成 | 仅挂载声明式控件。删除旧预览组件、来源推断和工具副本，保留入库控件、选择器、Inspector 与共享样式。 |
| Phase 4 测试 | P0 · 已完成 | 删除旧组件专属用例，保留重连、控件释放、选集和当前图解析验证。软件实机用例及样本生成移入软件内。 |
| Phase 5 生命周期与兼容 | P1 · 已完成 | 删除无调用的生命周期、专属配置、退休字段提示和无生产者的预览错误码，保留当前诊断和资源保护。 |
| Phase 6 文档 | P1 · 已完成 | 合并排障方法，清理过时文档和导航，重新生成 API 清单。 |
| Phase 7 Agent 规则 | P1 · 已完成 | 补充任务索引、修正测试规范和前端参考路径，产品 MCP Skill 保留。 |
| Phase 8 整体验收 | 已完成 | 自动化、隔离宿主、用户验收和独立审查已完成。 |

### 实施决定与边界

1. **预览。** 旧 FITS 接口仅有旧挂载和测试调用。声明式预览使用 `render_pixels`，画布检查仍用 `render_view`。入库设置仍使用 `runFileNode.ts`，保留它与现行控件。
2. **软件生命周期。** 用户选择在确认没有消费者后删除 `ExtensionLifecycle` 及专属配置。没有提取通用开关或迁移旧字段。具体软件开关仍另行讨论。
3. **资源与诊断。** `formal_processing` 在文件预览链删除后只剩关闭方加锁，没有并发参与者。移除该锁，保留 `_close_lock`、节点读者保护和 `processing` 中的聚合恢复。`NodeResults` 独立发布和租约 API 未重设计。非法字段按通用校验拒绝，不回显任意键名或值。
4. **执行。** 同一参数重复执行可分配不同的 `execution/data/run-*` 目录。按每次请求的回执和像素验证结果，不能要求路径相等。草稿切回时显式加载原标签的 `activeState`，再等桥接层确认目标。

## 验收场景

| 场景 | 操作和预期 | 已有证据与未覆盖项 |
| --- | --- | --- |
| S1 · R1 | 比较重启前后 `/object_info` 与 `/astrophoto/v1/node-components/widgets`，核对 ID、顺序、分类、端口、参数及双语声明。检查诊断、取消、回执和发行文件。 | Phase 1 完成时两份接口逐项一致。7 个 Core、43 个基础节点共 50 个，均为 declared。Ruff 通过，292 项项目测试和 75 项软件测试通过，包含打包检查。数字只作当时对照。 |
| S2 · R2 | 在隔离画布加载单图和目录，切换帧、倍率、输入输出，编辑裁剪与采样，撤销并重新打开工作流。检查 Inspector、缓存及取消。 | Vitest 覆盖 Inspector、坐标、来源和选集。隔离页面验证旁路、静音、切换草稿、重新加载参数和取帧。用户确认通过。未单独记录手动撤销与文件保存重开的操作证据。 |
| S3 · R2、R6 | 通过 MCP 预览、比较、保留或恢复最佳参数。执行单张和批量任务，验证正式文件、回执和入库。人为触发取消与无效输入，核对旧结果仍可用。 | 隔离 MCP 完成比较、接受与恢复、重复执行、17/12/100 帧选集、RGB、裁剪和点集。最终一轮 6 次正式执行，末次 `4a474224-1c25-45ac-848e-68a5206f4b61`。入库另测两次，各复制 1 张，末次任务 `d1c04f17-010e-4d0d-aee2-4a6903577aff`。取消与失败由自动化覆盖，未在实机强制中断。 |
| S4 · R3 | 检查根测试文件、夹具、默认入口和发行工具。确认具体软件变更无需修改根测试，软件测试独立收集。 | 具体 Bundle 在生产入口调用时加载，公共测试显式使用 Core 扩展。发行检查按过滤后的软件源码集合核对，根测试与软件测试分开收集。 |
| S5 · R4 | 核对受影响调用方，检查非法字段、错误关联、并发读写、任务取消、资源释放和当前故障恢复。 | 公共测试通过，覆盖额外字段脱敏、日志、缓存和资源释放。实机入库首次轮询 jobs 出现过 HTTP 404，同号随后为 completed，已核对实际导入回执。 |
| S6 · R5 | 按现行文档查找节点、测试边界和启动排障方法，人工核对失效链接及 API 清单。 | 核对现行引用，生成 115 条 HTTP 定义、69 个 MCP 分类工具。未恢复文档管理测试。 |
| S7 · R6 | 核对宿主、MCP、存储、前端产物、发行构件及客户可见行为。 | 重启前后 50 个节点的 object_info 与 widgets 逐项相等，全部 declared。8188 与 8765 同进程监听，存储 ready。最终构件 298 个文件。 |

## 影响文件

以下路径相对仓库根目录。建档前的变更与本轮新增文件分开记录。

### 建档前已实施

- `src/astrophoto/workflow/node_definition.py` 中有效的执行诊断移至 `src/astrophoto/host/node_diagnostics.py`。旧文件与 `src/astrophoto/workflow/preview/definition.py` 已删除。
- `src/astrophoto/workflow/comfy.py`、`src/astrophoto/host/bootstrap.py`、`src/astrophoto/host/extension.py` 已切换到统一注册。`scripts/release.py` 和 `tests/packaging/test_contents.py` 已解除旧声明文件要求。
- 旧声明专属测试 `tests/nodes/test_node_definition.py`、`tests/packaging/test_node_inspector_contract.py` 和 `tests/host/node_components_smoke.py` 已删除。`tests/nodes/test_node_diagnostics.py` 保留有效诊断覆盖。
- 后续移除了 `scripts/stress/` 和根测试中直接依赖基础算法的用例。整份删除的文件包括 `tests/nodes/test_declarative_registration.py`、`tests/backend/test_workflow_batch.py`、`tests/host/declarative_execution.py`、`tests/integration/test_canvas_tuning_workflows.py`、`tests/integration/test_canvas_preview_sequences.py`、`tests/integration/test_canvas_preview_direct.py`、`tests/integration/test_workflow_declared_artifacts.py`。
- 混合测试清理涉及 `tests/backend/test_declarative_preview.py`、`tests/backend/test_error_catalog.py`、`tests/nodes/test_registration.py`、`tests/integration/test_core_node_imports.py`、`tests/integration/test_node_components.py`、`tests/integration/test_canvas_drafts.py`。`src/frontend/tests/host/effective-graph.mjs` 已取消对已删脚本的调用。
- `AGENTS.md`、`docs/modules/software.md` 已明确测试隔离。`docs/development.md` 已重写并补充前端监听启动步骤，`docs/testing.md` 已新增。`tests/packaging/test_document_navigation.py`、`tests/packaging/test_api_inventory.py` 已删除，不恢复。

### Phase 2–8 实施文件

- `src/astrophoto/workflow/preview/{routes,service,display,frames}.py` 简化预览，删除同目录 `file_chain.py`、`file_cache.py`。
- `src/frontend/src/node_components/{index.ts,bindings.ts,fileWidgets.tsx,selectionWidget.tsx}` 及 `preview/{DeclaredPreview.tsx,graph.ts,readiness.ts,nodePreview.css}` 统一声明式挂载，修复未挂图读取。同步 `src/frontend/src/host/{onlineCanvas,canvasBridge}.ts`、`src/frontend/src/bundles/types.ts`。
- 删除 `src/frontend/src/node_components/preview/` 下 `{FileNodePreview,NodePreview,ImagePreview,PointSelect,RectangleSelect,mountNodeWidgets,previewParameters}.tsx`、`{coordinates,fitsPreview,inputFiles,inspectorSections,nodeParameters,previewFactor,sessionSettings}.ts` 和 `{fileNodePreview,imagePreview}.css`。更新 `src/frontend/scripts/design-tokens-baseline.json`。
- `__init__.py` 延迟加载软件，`scripts/release.py` 消除软件硬编码。公共测试调整 `tests/integration/test_{node_components,preview_result_routes,status_api,storage_api,diagnostics}.py`、`tests/backend/test_preview_{display,stretch}.py`、`tests/nodes/test_extract_failures.py`。
- `src/frontend/tests/components/{DeclaredPreview,NodeComponents,SourceSync,NodeErrorDetails}.test.ts` 和 `src/frontend/tests/host/EffectiveGraph.test.ts` 更新有效断言。移除 `src/frontend/tests/preview.ts` 与 `src/frontend/tests/components/{CommonNodePreview,CoreFilePreview,NodePreviewCancel,PreviewRequest}.test.ts`。
- `src/frontend/tests/host/{canvas-client,canvas-drafts,canvas-e2e,canvas-tuning,effective-graph}.mjs` 与 `tests/host/canvas_samples.py` → `src/astrophoto_software/basic_nodes/tests/host/`。新增同目录 `canvas-import.mjs`。更新 `src/frontend/tests/README.md`、`src/astrophoto_software/basic_nodes/tests/{README.md,conftest.py,integration/test_registration.py}`。
- 删除 `src/astrophoto/host/integration.py`，调整 `src/astrophoto/storage/{config,runtime}.py`、`src/astrophoto/api/contract.py`、`src/astrophoto/system/{runlog,log_events}.py`、`src/astrophoto/core/error_catalog.py` 和 `src/frontend/src/i18n/locales/{en,zh}/sidebar.json`。
- 删除 `docs/support/astrophoto-bug-report/SKILL.md`、`docs/modules/{siril,nodes}.md`。更新 `AGENTS.md`、`README.md`、`docs/{README,architecture}.md`、`docs/modules/{workflow,diagnostics,storage,assets,equipment,mcp,frontend,frontend-components,frontend-design}.md`、`docs/api/{README,http/contracts,mcp/contracts}.md` 以及 `.agents/skills/comfy-frontend/references/{components,host-routes}.md`。
- 运行节点翻译生成器，更新 `docs/api/inventory.json`、`js/main.js`、`js/assets/main.css`，构建并校验 `dist/registry.zip`。

### 最终自动化验证

- 项目 uv 环境下 Ruff 通过。公共 pytest 1,584 项、Basic Nodes pytest 136 项全部通过。未运行独立压力负载。
- 前端 typecheck、lint、test（含 Vite 构建，56 个文件 463 项）、check:build、check:proxy、check:design 均通过。设计检查提示设备样式现有间距计数低于上限。
- 发行 check、registry 和 artifacts 通过。隔离页面执行 effective-graph、canvas-drafts（不保存）、canvas-e2e、canvas-import。未操作用户原有页面，未执行远端 CI 或发布。

### 本次建档

- `.agents/notes/completed/refactor/2026-12-16_AstroPhoto旧版实现与测试文档清理/log.md` 记录当前决定、分阶段范围和验收。
- `.agents/notes/completed/refactor/2026-12-16_AstroPhoto旧版实现与测试文档清理/original-plan.txt` 保存用户提供的计划原文，供核对原始细节。涉及进度和范围变化时以正文为准。

## 关键变化

- 2026-12-16 · 用户确认 Phase 1 已完成。原方案中“尚未实施”的表述仅反映提案时点，后续从 Phase 2 开始。
- 2026-12-16 · 用户取消了具体 Software 可在根目录做集成验证的例外，原因是每新增软件都会扩大根测试维护成本。已按要求直接清除相关脚本，没有按旧提案新增一套替身软件。后续验证需遵守新边界。
- 2026-12-16 · 用户要求完成剩余阶段，授权 Phase 8 测试和隔离画布验证。实机暴露入库控件挂载早于图初始化的问题。修复后补充未挂图回归用例，重新完成前端全量验证与实机入库。
- 2026-12-16 · 用户确认验收通过，要求推送当前项目。独立只读审查以 `44b04ed3` 为基线，核对预览、软件测试归属和打包边界，未发现阻碍推送的问题。
- 2026-12-16 · 项目实现已通过 `b68c43ae` 推送至 `origin/main`。用户随后要求归档并提交，日志和原始附件一并移入完成目录。

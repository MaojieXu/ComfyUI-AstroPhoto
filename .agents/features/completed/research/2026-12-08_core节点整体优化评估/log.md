# Core 节点整体优化评估

## 当前状态

- 状态：**已完成并归档**（2026-12-08）。实施、全量检查与独立审查已完成；审查的 P0/P1 与选定的 P2 已修复复测，3 项 P2 经用户确认延期（见「闭环记录」）。
- 目标与范围：对 `extension/core/nodes/` 的 5 个节点做整体评估（导入文件、导入文件夹、汇集文件、提取文件、结果入库），覆盖声明、后端执行、前端模块、界面观感、性能与可维护性；Siril 不在范围。
- 当前进度：S1/S2 首轮完成（[report-01-assessment.md](report-01-assessment.md)）；导入文件夹的多图预览与按图缓存已实施（plan-01）；详情窗口声明化与窗口可调整已实施（plan-02）。
- 剩余工作：真实宿主界面目视验收（详情窗口与导入文件夹）；其余 F1–F10 项的优先级待定。
- 待决定事项：F1–F10 的处理顺序与范围；F6（路径截断）、F7（预览留边）属用户可见改动，需先确认目标形态。
- Pi-01a25878（并行）：结果入库节点的路径输入、入库表单与 File/Folder 改造**已实施**（2026-12-08），D1–D4 均由用户确认；记录见 [plan-03-collect-result-import.md](plan-03-collect-result-import.md)。真实宿主界面观感待用户预览。
- 输入材料：界面截图 `C:\Users\Administrator\Desktop\WorkSpace\ComfyUI-0.46.0\custom_nodes\ComfyUI_AstroPhoto\.artifact\screenshot\image.png`、`image copy.png`。

## 当前需求

- R8（2026-12-08 用户提出）：结果入库节点仅接受文件地址，替代 R7 中的文件夹输入要求。
- R1（2026-12-08 用户提出）：对 Core 的 5 个节点做整体优化评估，而不是单点修补。
- R2（本 Feature 自定，待用户确认）：评估必须给出可执行清单，按影响与成本分级（P0 必修 / P1 建议 / P2 可选），每项附证据。
- R3（待用户确认）：评估区分"已验证"（代码行号、截图、实测）与"推断"，未验证项不得写成结论。
- R4（沿用既有约定）：任何实施不得改变节点 ID、端口、参数与既有工作流兼容性。
- R5（沿用既有约定）：Siril 完全不在范围，`extension/siril/` 不读不改。
- R6（2026-12-08 用户提出，Pi-01a25878 负责）：结果入库节点的输入改为注入的路径，拿到路径后提供入库表单，形态与素材导入模块一致。
- R7（2026-12-08 用户提出，Pi-01a25878 负责）：同一节点输入支持 File 与 Folder，移除 `asset_id` 输出。

## 方案与决策

### 评估维度

| 维度 | 检查内容 | 证据来源 |
| --- | --- | --- |
| 声明一致性 | 端口、类型、文案、分类、预览绑定与 `docs/modules/nodes.md` 一致 | 节点声明、`/object_info`、文档表 |
| 实现边界 | `_execute` 是否只做解析与校验；业务是否被错误地上移或下沉 | 节点模块行数、调用链深度 |
| 界面模块 | 路径行、预览、详情、动作按钮是否都由声明驱动 | `/node-components/widgets`、`frontend/src/node_components/` |
| 观感与交互 | 截断、留边、可折叠、只读画布保护、错误态 | 真实宿主截图 |
| 性能 | 首屏取数、展开取数、大图尺寸下的耗时与内存 | 本机实测（同一帧对比） |
| 测试覆盖 | 声明矩阵、界面挂载、错误路径是否都有用例 | `tests/nodes/`、`tests/backend/`、`frontend/tests/` |

### 首轮界面观察（来自 `image.png`、`image copy.png`，2026-12-08 已与代码对照，结论见 report-01 F6–F9）

1. 路径行：绝对路径在 320 px 节点宽度下被截断，且路径与"浏览文件…"按钮同行竞争宽度。
2. 预览区：`6652 × 5008` 的竖长图在宽卡片内呈现左右黑边，预览框高度固定而非按图像宽高比自适应。
3. 展开后的卡片高度约占画布 2/3，`expanded` 状态不持久化，重开工作流后回到折叠态。
4. 素材来源与本地文件来源在界面上都只显示路径，素材名不可见（与已归档记录中的"展示层注入"方案相关）。
5. 尺寸 badge `6652 × 5008` 与状态文案共用同一角标区域，信息优先级未区分。

其中第 1、2、4 条已在代码中定位（`fileWidgets.tsx:105`、`NodePreview.tsx`、`fileWidgets.tsx:60-73`）；第 5 条与性能仍未验证。

### 与既有记录的关系

- [节点快速注册规划](../../../abandoned/research/2026-12-08_节点快速注册规划/log.md)（已放弃）：其中的 `design-01-core-import-node.md`（七层结构、同族复用矩阵）与 `impl-01-module-declaration.md`（声明驱动模块化、M1–M5）是本评估的输入材料，但**不自动生效**；本 Feature 重新评估后决定取舍，不继承其未决策项（D8–D10、D14–D16）作为结论。
- [节点接口单轨迁移](../../../paused/refactor/2026-12-06_节点接口单轨迁移/log.md)（暂缓）：涉及 Siril 声明层，不在本次范围；若评估结论需要改公共声明层，再核对是否与其重叠。

### 结果入库改造（Pi-01a25878，方案待确认，关联 R6、R7）

- 目标：`AstroPhotoCollectResult` 输入改为注入路径（File/Folder），路径到达后提供与素材导入模块同构的入库表单，移除 `asset_id` 输出。
- 现状证据：声明为 `formal_result: ASTROPHOTO_FORMAL_RESULT` → `asset_id: String`；执行经 `collect_formal_result` 复制正式结果，元数据只来自 provenance，没有用户表单；服务端路径入库已存在于 `astrophoto/assets/imports/service.py::import_catalog`，并把 `AgentImportCatalog` 作为可复用的运行时校验模型。
- 拟采用的端口与执行：`source` 用宿主 `io.MultiType` 接受 `IMAGE_PATH`/`FOLDER_PATH`；`catalog` 为自定义控件 `ASTRO_IMPORT_CATALOG`（JSON，随工作流保存）；执行时按路径类型校验并调用 `import_catalog`，等待操作终态后返回只用于预览的 UI 载荷；预览改为 `Preview.files("inputs", port="source")`。
- 未验证：`io.MultiType` 与自定义 socket 类型的组合只在核心类型上有先例，实施前需在真实宿主做最小 spike；失败则退回两个可选输入 `file`/`folder`。
- 连带影响：移除后 `AutoStretch` 的 `ASTROPHOTO_FORMAL_RESULT` 输出没有消费者；按 R5 本轮不改 Siril，记为后续项。
- 已确认（2026-12-08）：D1 表单 1:1 复制导入模块，只去掉打开/选择文件与文件夹；D2 四个导入类型都可选（与导入模块一致）；D3 提交后交给 AstroPhoto 任务面板处理，节点不阻塞；D4 直接删除 `formal_result` 端口。
- 实施（Pi-01a25878）：`source` 声明为 `IMAGE_PATH,FOLDER_PATH` 的 MultiType 输入，`catalog` 为 `ASTRO_IMPORT_CATALOG` 控件，无输出端口；执行经 `astrophoto/host/node_import.py` 校验 `{catalog, project}` 后调用 `import_catalog` 提交导入任务，返回 `astrophoto_import_task` UI 载荷；预览改为 `Preview.files("inputs", port="source")`。前端新增 `frontend/src/node_components/importSettings.tsx`（路径行、摘要、入库设置对话框）并在 `fileWidgets` 注册；`connectedFiles` 改为按链接来源端口类型解析，修复 MultiType 预览。
- 验证（Pi-01a25878）：`tests/nodes` 20 passed；`tests/backend` 780 passed / 57 skipped，另加 `tests/backend/test_node_import.py` 6 passed；`tests/integration -m "not host"` 312 passed / 1 skipped；前端 51 文件 433 用例通过，typecheck、lint、ruff 通过；`scripts.node_locales --check` 通过。8188 开发宿主已重启（PID 65176，数据根 `.artifact/dev-home`），`/object_info/AstroPhotoCollectResult` 返回 `source: IMAGE_PATH,FOLDER_PATH`、`catalog: ASTRO_IMPORT_CATALOG`、无输出，`/node-components/widgets` 返回 `origin: inputs / port: source`。
- 未验证（Pi-01a25878）：真实画布中的连线、表单交互与导入结果（需用户预览）；`tests/packaging` 仍有 2 项失败，均属并行工作未完成内容（`http_schemas` 缺 `InspectorBinding`、`i18n/check.ts` 含 `siril` 字样），与本节点无关。

## 验收场景

### S1：逐节点评估表（关联 R1）
- 前置条件：5 个节点在真实宿主可加载。
- 操作与输入：按评估维度逐节点检查，记录代码位置、截图与实测数据。
- 预期结果：5 行 × 6 维度的完整表格，每格有证据或标注"未覆盖"。
- 当前验证：**首轮完成**，见 report-01 第 1、2 节；F5 的界面表现与大图性能未验证。

### S2：分级优化清单（关联 R2）
- 前置条件：S1 完成。
- 操作与输入：把问题归并为可执行条目。
- 预期结果：每条含现象、位置、影响、成本、分级（P0/P1/P2）与验收方式。
- 当前验证：**首轮完成**，见 report-01 第 3、6 节（F1–F10 已分级）。

### S3：界面结论经用户确认（关联 R1、R3）
- 前置条件：清单中出现用户可见改动。
- 操作与输入：提供现状截图与目标形态说明。
- 预期结果：用户明确确认具体方案后才改业务代码；未确认项留在清单里不实施。
- 当前验证：**未执行**。

### S4：文档与声明一致（关联 R4）
- 前置条件：S1 完成。
- 操作与输入：核对 `docs/modules/nodes.md`、`docs/modules/workflow.md`、`locales/zh/nodeDefs.json` 与节点声明。
- 预期结果：节点数、端口、文案、分类逐项一致；不一致项列入清单。
- 当前验证：**未执行**，等用户对 F6/F7 等可见改动给出目标形态。

### S5：结果入库的路径输入与入库表单（关联 R6、R7，Pi-01a25878）
- 前置条件：D1–D4 已确认，端口与表单按 plan-03 实施。
- 操作与输入：分别连接 `IMAGE_PATH` 与 `FOLDER_PATH`，填写入库设置并执行；核对生成的素材/子帧组、字段落库、预览与错误路径。
- 预期结果：文件生成图像结果（或所选类型），文件夹生成子帧组；无 `asset_id` 输出；类型不匹配、名称为空与源丢失都报明确错误码且不产生素材。
- 当前验证：**未执行**，仅完成静态设计与代码位置核对。

## 影响文件

- 2026-12-08｜修改｜`frontend/src/node_components/importSettings.tsx`、`frontend/src/node_components/importSettings.css`｜结果入库弹窗先选类型再填表，已保存时直接编辑，修正主帧类型与已保存字段恢复。
- 2026-12-08｜修改｜`frontend/src/features/assets/ImportForm.vue`｜共享表单专注字段编辑，恢复已保存设备组合时保留滤镜值。
- 2026-12-08｜修改｜`docs/modules/nodes.md`｜补充结果入库节点的两步设置流程。
- 2026-12-08｜生成｜`js/main.js`、`js/assets/main.css`｜监听构建更新宿主前端产物。
- 2026-12-08｜新增｜`.agents/features/active/research/2026-12-08_core节点整体优化评估/（历史路径，已归档至 completed/）log.md`｜建立评估记录，尚未改动业务代码。
- 2026-12-08｜只读核对（未改动）｜`.artifact/screenshot/image.png`、`.artifact/screenshot/image copy.png`｜首轮界面观察的证据来源。
- 2026-12-08｜修改｜`astrophoto/workflow/preview/file_cache.py`｜预览缓存改为按被查看文件分条（`preview/input/<port>/<摘要>/image.fit`），新增 `meta.json`、LRU 逐端口 8 条上限，`forget` 增加 source 参数。
- 2026-12-08｜修改｜`astrophoto/workflow/preview/file_chain.py`｜`forget` 调用传入源路径。
- 2026-12-08｜修改｜`extension/core/nodes/folder_source.py`｜预览声明增加 `cache_input="source"`；说明文案去掉子帧组。
- 2026-12-08｜修改｜`frontend/src/node_components/preview/NodePreview.tsx`｜新增 `files/fileValue/filesId/onFileChange`，多图选择器进入预览模块。
- 2026-12-08｜修改｜`frontend/src/node_components/preview/FileNodePreview.tsx`｜删除自带选择器，改为向预览模块传参。
- 2026-12-08｜修改｜`frontend/src/node_components/fileWidgets.tsx`｜移除子帧组下拉框与组列表取数；集合值改用 `/storage/collection-folder/{id}` 显示路径。
- 2026-12-08｜修改｜`frontend/src/i18n/locales/{zh,en}/sidebar.json`｜删除 `fits.groupAsset`、`fits.noGroups`。
- 2026-12-08｜修改｜`locales/zh/nodeDefs.json`｜由 `scripts/node_locales.py` 重新生成导入文件夹说明。
- 2026-12-08｜修改｜`docs/modules/nodes.md`、`docs/modules/workflow.md`｜导入文件夹行更新为选择本地文件夹并逐张预览。
- 2026-12-08｜修改｜`frontend/tests/components/SourceSync.test.ts`、`CommonNodePreview.test.ts`、`tests/integration/test_node_components.py`｜适配新目录布局与选择器位置，新增按图缓存与 8 条上限用例。
- 2026-12-08｜修改｜`astrophoto/workflow/preview/definition.py`｜`INSPECTOR_PARAMETERS` 增加 `factor`；移除 `Preview.action`；新增 `Inspector` 声明、`INSPECTOR_ANALYSIS`/`INSPECTOR_PARAMETERS` 白名单与构造期校验；`Preview.files` 增加 `inspector` 参数。
- 2026-12-08｜修改｜`astrophoto/workflow/preview/routes.py`｜`FileNodeWidget.inspector` 绑定字段；移除 `action`；`fits-preview` 增加 `X-Preview-Bitpix` 响应头。
- 2026-12-08｜修改｜`extension/core/nodes/{aggregate,extract_files}.py`｜去掉 `action="copy"`；提取文件预览改为复用文件夹预览（`origin=inputs, port=folder_path, cache_input=folder_path`，不再按选择过滤）。
- 2026-12-08｜修改｜`astrophoto/storage/aggregation.py`｜`collect_files` 按解析后路径去重，同一文件重复出现只复制一次。
- 2026-12-08｜修改｜`frontend/src/node_components/{index.ts,nodeActions.tsx,bindings.ts}`｜删除"开始复制"按钮与 `action` 分支；`mountCopyAction` 收敛为 `mountCollectLabels`（只维护聚合端口标签）。
- 2026-12-08｜修改｜`frontend/src/i18n/locales/{zh,en}/sidebar.json`｜删除 `nodeComponents.startCopying`/`copyFailed`/`copyUnavailable`。
- 2026-12-08｜修改｜`astrophoto/workflow/preview/file_chain.py`｜缓存路径同步返回位深。
- 2026-12-08｜修改｜`extension/core/_dependencies.py` 与 5 个 Core 节点｜导出并声明 `Inspector(analysis=(source,size,channels,bitpix,stretch,factor), parameters=(stretch_mode,linked))`。
- 2026-12-08｜新增｜`frontend/src/node_components/preview/previewParameters.tsx`｜卡片与详情窗口共用的参数控件。
- 2026-12-08｜新增｜`frontend/src/node_components/preview/inspectorSections.ts`｜分析项渲染表。
- 2026-12-08｜修改｜`frontend/src/node_components/preview/Inspector.tsx`、`inspector.css`｜缩放控件移入图像右下角 HUD；工具栏按钮统一 26px 高度；Core 详情窗口启用并排/拉幕/单图三种视角。
- 2026-12-08｜修改｜`frontend/src/node_components/preview/Inspector.tsx`、`inspector.css`｜`analysis` 插槽；可拖拽尺寸（右/下/右下）、最大化/还原、尺寸与分栏比例记忆、双击复位、窄屏禁用。
- 2026-12-08｜修改｜`frontend/src/node_components/preview/FileNodePreview.tsx`｜按声明渲染分析与参数、共享同一状态、1:1 尺寸、刷新入口、无声明时隐藏详情按钮。
- 2026-12-08｜修改｜`frontend/src/node_components/preview/{NodePreview.tsx,fitsPreview.ts}`、`frontend/src/node_components/bindings.ts`｜`onCompare` 可选、位深与源尺寸解析、`inspector` 绑定校验。
- 2026-12-08｜修改｜`frontend/src/i18n/locales/{zh,en}/sidebar.json`｜新增 size/channels/bitpix/stretch/factor/source/float/integer/maximize/restore 等 key。
- 2026-12-08｜修改｜`docs/api/http/contracts.md`、`docs/modules/workflow.md`｜契约与路径语义改为"无复制动作、运行使用宿主入口"，并说明按文件分条的预览缓存与聚合去重。
- 2026-12-08｜修改｜`frontend/tests/components/{InspectorLayout,CoreFilePreview,CommonNodePreview,NodeComponents}.test.ts`、`frontend/tests/preview.ts`、`tests/backend/test_preview_display.py`｜新增声明校验、绑定字段、拖拽与记忆、分析区渲染、参数同步用例。
- 2026-12-08｜新增｜`.agents/features/active/research/2026-12-08_core节点整体优化评估/（历史路径，已归档至 completed/）plan-02-inspector-parity.md`｜借鉴 Siril 的 `Inspector` 用法，给 Core 详情窗口补齐图像分析、节点参数、1:1 像素、刷新与明细（S1–S5、测试与风险）。
- 2026-12-08｜新增｜`.agents/features/active/research/2026-12-08_core节点整体优化评估/（历史路径，已归档至 completed/）plan-01-folder-preview-cache.md`｜导入文件夹的多图预览选择器与按文件缓存策略（后端分条缓存、逐端口上限、前端选择器入预览模块、分步实施）。
- 2026-12-08｜新增｜`.agents/features/active/research/2026-12-08_core节点整体优化评估/（历史路径，已归档至 completed/）report-01-assessment.md`｜5 节点 × 6 维度评估表、F1–F10 问题清单、处理顺序与未覆盖项。
- 2026-12-08｜只读核对（未改动）｜`extension/core/nodes/*.py`、`astrophoto/workflow/execution/inputs.py`、`astrophoto/storage/aggregation.py`、`astrophoto/workflow/preview/definition.py`、`frontend/src/node_components/{index.ts,fileWidgets.tsx,nodeActions.tsx}`、`frontend/src/node_components/preview/{FileNodePreview.tsx,NodePreview.tsx}`、`docs/modules/nodes.md`、`locales/zh/nodeDefs.json`｜采集声明、调用链与界面驱动证据。
- 2026-12-08｜只读核对（未改动）｜宿主接口 `/astrophoto/v1/node-components/widgets`、`/object_info`｜核对绑定字段与宿主 schema（8188 实例）。
- 2026-12-08｜新增｜`.agents/features/active/research/2026-12-08_core节点整体优化评估/（历史路径，已归档至 completed/）plan-03-collect-result-import.md`｜Pi-01a25878｜结果入库的路径输入、入库表单、File/Folder 支持、执行与风险（S1–S5、D1–D4）。
- 2026-12-08｜修改｜`astrophoto/workflow/node_definition.py`｜Pi-01a25878｜`Input` 接受类型元组并构建 `io.MultiType.Input`。
- 2026-12-08｜新增｜`astrophoto/host/node_import.py`｜Pi-01a25878｜节点侧入库入口：路径解析、`{catalog, project}` 校验、提交导入任务。
- 2026-12-08｜修改｜`extension/core/nodes/collect_result.py`、`extension/core/_dependencies.py`｜Pi-01a25878｜改为 File/Folder 输入与入库设置控件，移除 `asset_id` 输出与 `collect_formal_result` 导出。
- 2026-12-08｜新增｜`frontend/src/node_components/{importSettings.tsx,importSettings.css}`｜Pi-01a25878｜路径行、入库摘要与 1:1 复制导入模块的入库设置对话框。
- 2026-12-08｜修改｜`frontend/src/node_components/fileWidgets.tsx`、`frontend/src/node_components/preview/inputFiles.ts`、`frontend/src/i18n/locales/{zh,en}/sidebar.json`｜Pi-01a25878｜注册 `ASTRO_IMPORT_CATALOG`，按链接来源类型解析预览，补 `nodeImport` 词条。
- 2026-12-08｜修改｜`tests/conftest.py`、`tests/nodes`、`locales/zh/nodeDefs.json`、`docs/modules/{nodes,workflow,siril}.md`｜Pi-01a25878｜V3 替身补 `MultiType`，重新生成节点翻译，更新端口与语义文档。
- 2026-12-08｜新增｜`tests/backend/test_node_import.py`、`frontend/tests/components/ImportSettings.test.ts`｜Pi-01a25878｜覆盖文件/文件夹提交、类型不匹配、设置校验、控件摘要与对话框渲染。
- 2026-12-08｜只读核对（未改动）｜`extension/core/nodes/collect_result.py`、`astrophoto/workflow/results.py`、`astrophoto/assets/library/result_intake.py`、`astrophoto/assets/imports/{service.py,schemas.py}`、`frontend/src/features/assets/ImportAssets.vue`、`frontend/src/node_components/{fileWidgets.tsx,preview/FileNodePreview.tsx,preview/inputFiles.ts}`、`comfy_api/latest/_io.py`（`MultiType`）｜Pi-01a25878｜采集现状声明、导入服务与表单复用点，未改业务代码。

## 关键变化

- 2026-12-08：按用户要求统一五个公用节点路径端口为「描述 · 文件路径／文件夹路径」。已有输出及提取输入符合该格式；结果入库输入改为「待入库 · 文件路径」，汇集动态端口改为「待汇集 N · 文件路径／文件夹路径」，同步中英文文案及节点翻译。闭环需更新受影响的端口文案断言。
- 2026-12-08：用户指定结果入库只提供主帧和图像结果；节点类型选择与后端输入校验同步收窄，素材页的导入类型保持不变。已有其他类型设置进入选择页面；闭环阶段更新受影响用例，用户预览待执行。
- 2026-12-08：按用户反馈给结果入库弹窗底部操作区增加左右和底部 16px 留白，修改 `frontend/src/node_components/importSettings.css`；监听构建和设计检查通过，待用户预览。
- 2026-12-08：用户要求移除导入来源与 AstroPhoto 数据根、缓存及受管工作区重叠时的拒绝；素材导入服务统一允许这些来源，系统目录与本地路径检查保留。涉及 `astrophoto/assets/imports/service.py`、`docs/modules/storage.md`。闭环需更新旧拒绝用例，并覆盖受管文件、缓存、目标冲突和复制结果；真实宿主验证待执行。
- 2026-12-08：结果入库输入改为 `IMAGE_PATH`，后端只解析文件，子帧组设置会拒绝；同步节点翻译与节点、工作流文档。Ruff 通过。业务实施阶段未运行测试，闭环需更新文件夹输入相关测试；类型选择页仍显示子帧组，须明确后续处理。当前环境无法查询 8188 监听进程，未重启宿主，运行界面尚未加载此次后端变更。
- 2026-12-08：按用户截图反馈，移除入库设置弹窗内的完整路径，将左右 16px 留白应用到弹窗内容区，使类型卡片和表单均留白；节点上的来源摘要保留。监听构建、typecheck、lint、check:design 通过，真实宿主界面待用户复核。
- 2026-12-08：按用户反馈仅给结果入库弹窗的表单增加左右各 16px 内边距，改动位于 `frontend/src/node_components/importSettings.css`。设计检查和监听构建通过，`js/assets/main.css` 已包含新样式，真实界面待用户预览。
- 2026-12-08：按用户确认实现结果入库两步表单。首次打开先选类型，已保存时直接进入原表单，可返回选择其他类型；应用保存到节点，取消保留原设置。验收时从空设置进入主帧表单，保存再重开应恢复类型与字段；返回并切换为图像结果，取消再开应仍为主帧。Vite 监听构建、typecheck、lint、check:design 通过；真实宿主界面待用户验收。闭环阶段需更新 `frontend/tests/components/ImportSettings.test.ts` 里同屏校验类型卡片与「应用」按钮的旧断言，并覆盖上述往返行为。
- 2026-12-08：按用户要求建立本 Feature，范围锁定 Core 的 5 个节点，Siril 不在范围。
- 2026-12-08：确认评估维度（声明一致性、实现边界、界面模块、观感交互、性能、测试覆盖）与"有证据才写结论"的口径。
- 2026-12-08：取消窗口最大化按钮，详情窗口默认近全屏打开（96vw × 94vh），移除 `nodePreview.maximize`/`restore` 两个词条；按用户要求取消尺寸与分栏比例的持久化，拖拽只在本次打开期间生效。
- 2026-12-08：闭环验证与独立审查。修复审查发现：P0（`test_aggregation` 的大小写变体依赖 Windows，改为同一路径重复输入）、P1（节点倍率改为"属性覆盖优先，否则跟随默认设置"的 computed）、P2（`analysis` 空声明回退占位、文档两条列表项与旧"启动按钮"描述、`nodes.md` 的 AutoStretch 旧说法、前端夹具残留的 `action` 字段与提取节点 `cached` 值、入库设置错误改为按分支点名、补提取节点缓存命中/新增的集成用例）。
- 2026-12-08：第二轮复测——`tests/nodes`+`tests/backend` 802 passed / 57 skipped（3 个外部失败 deselect）、`tests/integration -m "not host"` 312 passed / 1 skipped（1 个外部失败 deselect）、前端 428 passed / 1 失败（并行工作的 `ImportSettings.test.ts`）、`tests/packaging` 中途复测含新增的 `test_node_inspector_contract.py` 通过；首轮记录为 804/312/433、`mcp/tests` 388 passed、`ruff`、`typecheck`、`lint`、`check:design`、文档导航通过。外部失败：`tests/backend/test_node_import.py` 2 项与 `tests/backend/test_storage.py`、`tests/integration/test_storage_api.py` 各 1 项，均由并行工作 21:59–22:06 对 `astrophoto/assets/imports/service.py`（移除受保护根校验）与 `node_import.py` 的未完成改动引起；`tests/packaging` 2 项失败同源（`inventory.json` 未重新生成、`i18n/check.ts` 含 siril 字样）。
- 2026-12-08：结果入库报 `INVALID_REQUEST: Fill in the import settings` 的原因是节点设置里 `name` 为空（从未编辑）。后端错误改为点名缺失字段（`Fill in the import settings: name` + `details.fields`），节点摘要行在未填写时显示提示；未放宽校验。
- 2026-12-08：结果入库与素材库导入共用一套表单——抽出 `features/assets/ImportForm.vue` 与 `importForm.ts`（类型、字段、校准候选、校验），素材库导入页与节点弹窗同时使用；`ImportAssets.vue` 587→328 行，`importSettings.tsx` 484→193 行，删除重复的 `SettingsDialog`。
- 2026-12-08：修复提取文件 `SOURCE_NOT_FOUND`——选择框在目录变化后仍保存旧文件名。选择控件改为独立模块 `selectionWidget.tsx`（`mountSelectionWidget`），在初始化、`onConfigure` 与上游 `executed` 时与当前目录对齐，丢弃已不存在的名字；后端错误详情列出缺失文件名。
- 2026-12-08：修正工具栏控件尺寸来源——删除针对 `button` 的 CSS 尺寸覆写（它把设计系统的 Switch 压成方块），改用 Button 的 `size` 属性（`md`/`icon`）与 `compact` 下拉；横排布局仅保留 flex 与间距；缩放浮层改用语义 token，`check:design` 回到基线内。
- 2026-12-08：详情窗口的预览参数（拉伸档位、联动、倍率）从右栏"节点参数"移到工具栏刷新按钮旁，右栏无参数时标题改为"状态"；窗口在用户未拖动时跟随浏览器视口重新适配，拖动后只做边界收敛。
- 2026-12-08：详情窗口新增节点级预览倍率（原图/1/2/1/4/1/8/1/16，写入 `astrophoto_preview_factor`，回退全局设置）与文件切换下拉；5 个 Core 节点的 `analysis` 去掉 `factor`、`parameters` 增加 `factor`。
- 2026-12-08：移除汇集/提取节点的"开始复制"按钮，改用宿主自身的执行入口；聚合按解析路径去重；提取文件的预览复用文件夹预览（含按图缓存）。
- 2026-12-08：按用户反馈调整窗口布局——放大控件移到图像右下角浮层，顶部按钮高度统一；Core 详情窗口加入并排/拉幕/单图三种视角，"处理前"使用同源未拉伸渲染（按源文件与倍率各取一次，切回不重复请求）。
- 2026-12-08：实施 plan-02。详情窗口改为声明驱动（`Inspector` 白名单 + 绑定下发），窗口支持拖拽尺寸、最大化/还原、尺寸与分栏比例记忆、窄屏禁用；参数控件与卡片共享同一状态；顺带修复 100% 非 1:1、补位深与刷新入口。
- 2026-12-08：验证——后端/节点/集成 1111 passed / 58 skipped；前端 428 passed，typecheck、lint、ruff 通过；宿主重启（PID 3220）后 `/node-components/widgets` 的 5 个 Core 节点均返回 `inspector`，`fits-preview` 返回 `X-Preview-Bitpix: -32`。界面观感待用户验收。
- 2026-12-08：核对 Core 与 Siril 的详情窗口调用差异：Core 未传 `width/height`（1:1 失效）、未传 `parameters`/`details`/`onRefresh`，分析区为硬编码占位。
- 2026-12-08：补充约定：参数只有一份状态、一份渲染（`ParameterControls`），卡片工具栏与详情窗口共用，声明里的 `parameters` 同时决定两处显示。
- 2026-12-08：按用户要求把详情窗口归入节点声明：`Preview.files(inspector=Inspector(analysis=..., parameters=...))`，白名单加构造期校验，绑定接口下发 `inspector`，前端按声明渲染、未声明则无详情按钮。策略更新为 `plan-02-inspector-parity.md`（S1–S6），未实施。
- 2026-12-08：实施导入文件夹改造。后端缓存按被查看文件分条（`preview/input/<port>/<12 位摘要>/image.fit` + `meta.json`），LRU 保留最近 8 张；`folder_source` 打开 `cache_input`。前端多图选择器移入 `NodePreview`，删除子帧组下拉与组列表请求，集合值改用 `/storage/collection-folder/{id}` 显示。说明文案与文档同步；`locales/zh/nodeDefs.json` 重新生成。
- 2026-12-08：验证——`tests/backend`+`tests/nodes` 797 passed / 57 skipped；`tests/integration -m "not host"` 312 passed / 1 skipped；前端 427 passed，typecheck 与 lint 通过；`ruff` 通过；新增集成用例证明同一文件复用、切换新增条目、单端口保留 8 条。真实宿主已重启（53112），`/node-components/widgets` 对导入文件夹返回 `cached: true`。界面观感仅少了下拉框，未由用户验收。
- 2026-12-08：完成首轮评估并写入 report-01：确认 5 节点声明与宿主 schema 一致、文档与翻译齐备；识别 10 项问题，其中 P1 为 F1（Autogrow 端口类型不可见）、F2（`action` 一字段两职责）、F3（注入模块不在绑定里）、F7（预览留边）。
- 2026-12-08：检索到已放弃的 `节点快速注册规划` 与暂缓的 `节点接口单轨迁移`，前者作为输入材料引用，不继承其未决策项。
- 2026-12-08（Pi-01a25878）：用户确认 D2 四个导入类型都可选、D3 提交后交给 AstroPhoto 任务面板、D4 直接删除 `formal_result`；按 1:1 复制导入模块表单实施，节点改为路径输入 + 入库设置控件、无输出端口。
- 2026-12-08（Pi-01a25878）：用户确认表单形态——导入模块的入库表单 1:1 复制，仅去掉打开/选择文件与文件夹；入库动作仍由节点执行。离线验证 `io.MultiType` 接受自定义 `IMAGE_PATH`/`FOLDER_PATH`，后端 `validate_node_input` 按逗号拆类型求交集，真实宿主前端连线仍待实施时验证。


## 闭环记录（2026-12-08）

- 验收场景状态：S1/S2 首轮完成；S3 的界面结论经用户逐项确认（预览参数移到工具栏、窗口默认大窗口、去掉最大化按钮、去掉持久化、提取文件复用文件夹预览、入库复用导入表单）；S4 已通过。
- 全量检查（末次）：`uv run pytest tests/nodes tests/backend` 802 passed / 57 skipped（3 项外部失败 deselect）；`uv run pytest tests/integration -m "not host"` 312 passed / 1 skipped（1 项外部失败 deselect）；`uv run pytest -c mcp/pyproject.toml mcp/tests` 388 passed；`uv run ruff check` 通过；`pnpm -C frontend typecheck`、`lint`、`check:design`、`vitest` 428 passed（1 项并行工作用例失败）；`tests/packaging/test_node_inspector_contract.py` 与文档导航通过。
- 独立审查：1 个 P0、1 个 P1、11 个 P2。P0（跨平台测试构造）、P1（倍率不再跟随默认设置）与 6 个低成本 P2 已修复并复测；其余 3 项记录为延期（下方）。
- 延期项与原因：`Inspector` 东/东南把手方向（需改窗口锚定方式，属交互观感，待用户确认）；`file_cache` 发布失败孤儿文件与淘汰并发竞争（需 I/O 失败或 ≥9 文件快速切换，概率低）；入库业务位于 `astrophoto/host/` 与 `architecture.md` 分层说明不一致（涉及并行工作文件，另开清理记录）。承接路径待确定。
- 未覆盖：真实宿主界面目视（窗口拖拽手感、深浅主题、窄栏、键盘焦点）由用户自行确认；Linux 环境未执行测试（P0 修复后构造已跨平台，但未在 ubuntu 上实跑）。

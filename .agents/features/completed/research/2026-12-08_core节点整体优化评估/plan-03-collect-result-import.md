# Plan 03 — 结果入库：路径输入、入库表单与 File/Folder 支持

负责人：`Pi-01a25878`（并行 agent；本文件只由本会话修改，其他会话在同 Feature 的改动以各自署名为准）

状态：**已实施并验证**（2026-12-08，Pi-01a25878）。D1–D4 均已由用户确认，业务代码已按要求修改；真实宿主界面观感待用户预览。

已本地验证（离线，未在真实宿主连线）：`io.MultiType.Input("source", [io.Custom("IMAGE_PATH"), io.Custom("FOLDER_PATH")])` 输出 `io_type = "IMAGE_PATH,FOLDER_PATH"`，`comfy_execution/validation.py::validate_node_input` 按逗号拆分类型集合求交集，因此核心侧接受任一来源类型；真实宿主的前端连线与端口显示仍待实施时确认。

## 1 目标（用户 2026-12-08 指派，关联 log R6、R7）

1. 输入改为注入的路径；拿到路径后提供入库表单，形态与素材导入模块一致。
2. 输入支持 File 与 Folder；移除 `asset_id` 输出。

## 2 现状（只读核对）

| 项 | 现状 | 位置 |
| --- | --- | --- |
| 声明 | 输入 `formal_result: ASTROPHOTO_FORMAL_RESULT`；输出 `asset_id: String`；`Preview.files("result", result_key="astrophoto_asset_id")` | `extension/core/nodes/collect_result.py` |
| 执行 | `collect_formal_result` → `library.collect_node_result` → `result_intake.collect`：复制到工作区，元数据只来自 provenance，**没有用户表单** | `astrophoto/workflow/results.py`、`astrophoto/assets/library/result_intake.py` |
| 素材导入模块 | 4 类导入（子帧组/视频/主帧/图像结果）、字段分区、`CaptureFields`、`CameraPresetSelect`、项目/设备组合/滤镜/校准主帧 | `frontend/src/features/assets/ImportAssets.vue` |
| 服务端路径入库 | `import_catalog(sources, catalog, project=...)` 已存在，走异步操作队列，回执含 `catalog_id` / `collection_id` | `astrophoto/assets/imports/service.py:45` |
| 运行时校验 | `AgentImportCatalog`（`SubframeSource | 单文件类型`）可直接复用 | `astrophoto/assets/imports/schemas.py` |
| 预览驱动 | `origin="result"` + UI 载荷 `astrophoto_asset_id` | `frontend/src/node_components/preview/FileNodePreview.tsx` |

## 3 设计

### 3.1 端口与声明

- 输入 `source`：`MultiType(IMAGE_PATH, FOLDER_PATH)`，一个端口同时接受文件与文件夹（宿主已有 `io.MultiType`，`comfy_extras/nodes_math.py` 在用）。
- 输入 `catalog`：自定义控件类型 `ASTRO_IMPORT_CATALOG`，值为 JSON 字符串，随工作流保存（与 `ASTRO_FILE_SELECTION` 同一机制）。
- 输出：无。node_id `AstroPhotoCollectResult` 不变，`is_output_node=True` 保留（终端节点）。
- 预览：`Preview.files("inputs", port="source", inspector=...)`，运行前后都显示注入路径的文件或文件夹内容；不再依赖 asset id 载荷。

### 3.2 表单字段（按模式）

| 分区 | File 模式 | Folder 模式 |
| --- | --- | --- |
| 类型 | 图像结果（默认）/ 主帧 / 视频，三选一 | 子帧组，固定 |
| 基本信息 | 名称*、项目 | 名称*、项目、帧类型*、校准状态 |
| 主帧 | 主帧用途*、来源子帧组、偏差校准状态 | — |
| 设备与滤镜 | 设备组合、滤镜；未选设备组合时可用相机 | 同左 |
| 拍摄参数 | `CaptureFields` + 相机预设（子帧组/主帧/图像结果可见） | 同左 |
| 校准 | — | Bias/Dark/Flat 主帧（候选来自 `/catalog/calibration-candidates`） |
| 备注 | 有 | 有 |

字段集合、必填规则与后端 `AgentImportCatalog` 一致；节点不新增字段，也不做预检快照（预检在运行时由导入服务完成）。

### 3.3 UI 形态

统一部分（两种形态共用）：输入 socket 下方一行只读路径行；路径行下是"入库设置"摘要；再下是现有预览卡片。

**File 模式**

```text
┌ Collect Result ──────────────────────────┐
│ ● File or folder                         │  ← MultiType socket
│ ┌──────────────────────────────────────┐ │
│ │ 🖼 M42_Ha_120s.fit                   │ │  只读 Input，h=32，路径在 title
│ └──────────────────────────────────────┘ │
│ ┌ 入库设置 ────────────────────────────┐ │
│ │ 图像结果                             │ │  text-xs / muted
│ │ M42_Ha_120s                          │ │  text-sm
│ │ 设备：ASI2600MC + RedCat 51          │ │  text-2xs / muted
│ │ 项目：未指定                         │ │
│ └──────────────────────────────────────┘ │
│ [编辑入库设置…]                          │  Button secondary md
│ ┌ 预览 ────────────────────────────────┐ │
│ │ (缩略图)                             │ │
│ │ 预览  不拉伸 [拉伸] 强拉伸      ⤢    │ │
│ └──────────────────────────────────────┘ │
└──────────────────────────────────────────┘
```

**Folder 模式**

```text
┌ Collect Result ──────────────────────────┐
│ ● File or folder                         │
│ ┌──────────────────────────────────────┐ │
│ │ 🗀 M42                                │ │
│ │ 24 个文件 · 312 MB                   │ │  text-2xs / muted
│ └──────────────────────────────────────┘ │
│ ┌ 入库设置 ────────────────────────────┐ │
│ │ 子帧组 · Light · 未校准              │ │
│ │ M42_Light_120s                       │ │
│ │ 设备：ASI2600MC + RedCat 51          │ │
│ └──────────────────────────────────────┘ │
│ [编辑入库设置…]                          │
│ ┌ 预览 ────────────────────────────────┐ │
│ │ 文件列表 / 第一张图（沿用文件夹预览）│ │
│ └──────────────────────────────────────┘ │
└──────────────────────────────────────────┘
```

**备选形态（内联表单，不推荐）**

```text
┌ Collect Result ──────────────────────────┐
│ ● File or folder                         │
│ 🖼 M42_Ha_120s.fit                       │
│ ── 入库设置 ───────────────────────────── │
│ 类型  [图像结果 ▾]                        │
│ 名称  [M42_Ha_120s              ]        │
│ 项目  [未指定 ▾]                          │
│ 设备  [ASI2600MC + RedCat 51 ▾]          │
│ 滤镜  [L-eXtreme ▾]                      │
│ ▸ 拍摄参数        ▸ 相机与备注            │
│ ── 预览 ───────────────────────────────── │
```

内联形态在 320 px 宽度下需要堆叠 12 个以上字段，节点高度会超过画布可视区，且与"字段行两列（控件 176 / 数值 128）、窄于 288 px 转单列"的基线冲突。推荐摘要 + 对话框。

**设置对话框（用户 2026-12-08 确认：按素材导入模块 1:1 复制，只去掉打开文件夹）**

对话框就是 `ImportAssets.vue` 的表单本身，逐项对齐：

| 导入模块内容 | 节点内 |
| --- | --- |
| 导入类型按钮（子帧组 / 视频 / 主帧 / 图像结果，含描述） | 保留；Folder 入链接时只留子帧组，File 入链接时留视频/主帧/图像结果 |
| 选择文件 / 选择文件夹 / 添加文件按钮（打开文件夹） | **去掉**（路径已由输入注入） |
| 已选来源（单文件名，或子帧组展开的文件列表与分页） | 保留，只读；来源是注入路径 |
| 基本信息、主帧、设备与滤镜、拍摄参数、校准、备注分区 | 1:1 保留，字段、顺序、必填与错误提示不变 |
| 预检结果、进度、导入回执 | 表单本身不跑预检与导入（由节点执行）；执行后在节点内显示同一份回执摘要（已导入 N 个 / 失败 N 个 / 大小） |
| 底部按钮 | “取消 / 应用”，不提供“立即导入”（入库由节点执行） |

```text
╔═ 入库设置 ══════════════════════════════ ✕ ╗
║ [子帧组] [视频] [主帧] [图像结果]           ║  File 模式隐藏子帧组
║ D:/Astro/2026-12-08/M42                    ║  注入路径，只读
║ ▸ 24 个文件                                  ║  子帧组时展开文件列表
║ ── 基本信息 ────────────────────────────── ║
║ 名称     [M42_Light_120s                 ] ║
║ 项目     [未指定                       ▾ ] ║
║ 帧类型   [Light                        ▾ ] ║
║ 校准状态 [未校准                       ▾ ] ║
║ ── 设备与滤镜 ──────────────────────────── ║
║ 设备组合 [ASI2600MC + RedCat 51        ▾ ] ║
║   相机 ASI2600MC · 主镜 RedCat 51           ║
║ 滤镜     [L-eXtreme                    ▾ ] ║
║ ── 拍摄参数 ────────────────────────────── ║
║ 曝光 [120] 增益 [100] 偏移 [50] 温度 [-10]  ║
║ ISO [ ] 读出 [ ] 合并 [1 ▾]   [相机预设]    ║
║ ── 校准 ────────────────────────────────── ║
║ Bias [无可用主帧 ▾] Dark [ ] Flat [ ]       ║
║ ── 备注 ────────────────────────────────── ║
║ [                                          ]║
║                          [取消]  [应用]     ║
╚═══════════════════════════════════════════╝
```

“立即导入”和进度面板留在素材页；节点侧用宿主自己的执行进度与节点错误反馈，不重复一套任务面板。

### 3.4 执行流程

1. `_execute(node, source, catalog)`：按 `Path(source).is_dir()` 决定 File / Folder；File 用 `resolve_file`，Folder 用 `resolve_folder`（两者都保留现有的来源授权与不可读检查）。
2. 用 `AgentImportCatalog` 校验 `catalog` JSON；类型与路径不匹配（文件给了子帧组、文件夹给了单文件类型）按 `INVALID_REQUEST` 拒绝并说明。
3. `storage.imports.import_catalog([str(path)], catalog, project=...)` → `operation_id`（复制到受管工作区，与素材页一致）。
4. 等待操作终态：新增 `operations.wait(operation_id, "import", checkpoint=..., progress=...)`，用回执 `processed / total` 上报 `ComfyAPISync().execution.set_progress`；取消时先请求取消再抛错，避免留下半完成的复制。
5. 终态 `failed` 按回执 `error` 抛 `StorageError`；成功返回 `io.NodeOutput(ui={"astrophoto_asset_id": [catalog_id 或 collection_id]})`，只用于预览/任务记录，不新增输出端口。

### 3.5 影响文件（预计）

后端

- `extension/core/nodes/collect_result.py`：新声明（source + catalog、无输出、新预览绑定）。
- `astrophoto/workflow/node_definition.py`：让 `Input` 支持 `("IMAGE_PATH", "FOLDER_PATH")` 声明为 `io.MultiType.Input`；`Port.type_name` 保持字符串形式供校验。
- `astrophoto/host/node_import.py`（新）：节点侧入口 —— 路径解析、catalog 校验、调用导入服务、等待与进度。
- `astrophoto/storage/operations.py`：`wait()`。
- `extension/core/_dependencies.py`：导出新入口，移除 `collect_formal_result`（若无其他调用方）。
- `astrophoto/workflow/preview/definition.py`：不需要新字段；`origin="inputs"` 已支持。

前端

- `frontend/src/node_components/importForm.tsx`（新）：`ASTRO_IMPORT_CATALOG` 控件 —— 路径行、设置摘要、设置对话框、JSON 读写、只读画布保护、按上游输出类型切换 File/Folder 模式。
- `frontend/src/node_components/fileWidgets.tsx`：注册新控件；`connectedFiles` 改为按链接来源端口类型判断（`inputs[i].type` 在 MultiType 下是 `COMFY_MULTITYPED_V3`）。
- `frontend/src/features/assets/ImportAssets.vue`：把字段分区抽成共享表单组件（`ImportFields`），素材页与节点对话框共用一份布局与校验；素材页的取文件、预检、进度逻辑不动。
- `frontend/src/i18n/locales/{zh,en}/*.json`：复用 `assetLibrary.*`；只补节点新词条（模式提示、路径行、摘要）。

文档与测试

- `docs/modules/nodes.md`、`docs/modules/workflow.md`、`locales/zh/nodeDefs.json`（`scripts/node_locales.py` 生成）。
- `tests/nodes/test_registration.py`（端口矩阵）、`tests/backend`（路径入库、类型不匹配、取消、失败码）、`frontend/tests`（控件挂载、模式切换、只读、JSON 往返）。

## 4 风险与待验证

- 未验证：真实宿主上的前端连线表现（离线已验证 `MultiType` schema 与后端校验，前端端口渲染未验证）；失败则退回两个可选输入 `file`/`folder`。
- **移除 `formal_result` 的连带影响**：`AutoStretch` 仍输出 `ASTROPHOTO_FORMAL_RESULT`（`extension/siril/nodes/autostretch.py:192`），改造后该类型没有消费者。Siril 按 R5 不在本 Feature 范围，本轮不改，记为后续项。
- **阻塞语义**：节点在导入操作完成前占用执行线程；大文件夹复制可能持续数分钟，取消与进程退出的行为需要实测。
- **磁盘占用**：导入是复制，不登记原件；与现有 `collect_node_result` 的复制语义一致，但用户可能期待"只登记"。当前素材导入模块只有复制。
- **兼容性**：现有工作流中 Collect Result 的连线与输出会失效（用户已明确要求，R4 的"不改端口"在本次按用户指示豁免）。

## 5 验收草案

- S1 File：连接 `IMAGE_PATH`，填图像结果表单并执行，素材页出现同名素材，字段与表单一致，含设备组合与拍摄参数。
- S2 Folder：连接 `FOLDER_PATH`，执行后生成子帧组，文件数与预览一致；表单类型固定为子帧组。
- S3 校验：类型与路径不匹配、名称为空、名称冲突、源文件消失分别报出明确错误码，节点失败不产生素材。
- S4 生命周期：只读画布下不能改表单；执行中取消会终止导入且不留下半成品；重开工作流表单值仍在。
- S5 文档与翻译：`docs/modules/nodes.md`、`nodeDefs.json`、中英文案一致，`scripts/node_locales.py --check`、`ruff`、`pnpm typecheck/lint`、相关 pytest 与前端用例通过。

## 6 已确认与待决定

- D1 表单形态：**已确认**（2026-12-08）——素材导入表单 1:1 复制，去掉打开/选择文件与文件夹，底部改为取消/应用。
- D2：**已确认**——四个导入类型都可选，与导入模块一致。
- D3：**已确认**——提交导入任务后交给 AstroPhoto 任务面板，节点不阻塞。
- D4：**已确认**——直接删除 `formal_result` 端口；Siril 的正式结果输出失去消费者，按 R5 记后续项。

## 7 实施结果（Pi-01a25878，2026-12-08）

- 后端：`astrophoto/workflow/node_definition.py` 的 `Input` 支持类型元组（`io.MultiType`）；`astrophoto/host/node_import.py` 校验 `{catalog, project}` 并提交 `import_catalog`；`collect_result.py` 改为 `source`（IMAGE_PATH|FOLDER_PATH）+ `catalog`（ASTRO_IMPORT_CATALOG），无输出；预览为 `Preview.files("inputs", port="source")`。
- 前端：`node_components/importSettings.tsx` 提供路径行、入库摘要与入库设置对话框（导入类型四选一、基本信息、主帧、设备与滤镜、拍摄参数、校准、备注），写入控件 JSON 并由 `fileWidgets` 注册；`inputFiles.connectedFiles` 改为读取链接来源端口类型。
- 验证：`tests/nodes` 20 passed；`tests/backend` 780 passed / 57 skipped（含新增 `test_node_import.py` 6 passed）；`tests/integration -m "not host"` 312 passed / 1 skipped；前端 433 passed、typecheck 与 lint 通过；ruff 通过；`node_locales --check` 通过。
- 真实宿主（8188，PID 65176，数据根 `.artifact/dev-home`）：`/object_info/AstroPhotoCollectResult` 为 `source: IMAGE_PATH,FOLDER_PATH`、`catalog: ASTRO_IMPORT_CATALOG`、无输出；`/node-components/widgets` 为 `origin: inputs / port: source`。
- 未验证：真实画布连线与表单交互、导入落库结果（用户预览）；`tests/packaging` 的 2 项失败属并行工作（`InspectorBinding` 未重建 inventory、`i18n/check.ts` 含 `siril` 字样），与本节点无关。
- 后续项：`AutoStretch` 的 `ASTROPHOTO_FORMAL_RESULT` 输出已无消费者，Siril 侧去留按 R5 另开。

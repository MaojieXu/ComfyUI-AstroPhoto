# 领域文档、节点清单与产品需求核对报告（report-01-docs-domains-product）

> 说明：本文件与运行时权威产物 `.pi/.../subagent-artifacts/outputs/d247dcdb-db3b-495f-8737-eed3576637fe/task-6.md` 内容一致。开工时已 `ls` 确认 `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/` 内仅有 `guide_prompt.md`、`log.md`，`report-01-docs-domains-product.md` 不存在，故未使用 `report-01b` 备名。

## 0. 元信息与模型披露

- 模型披露：`PI_PROVIDER=opencode-go` / `PI_MODEL=deepseek-v4.1-flash` / `PI_REASONING_LEVEL=high`
- 仓库：`ComfyUI_AstroPhoto`（cwd），基线 HEAD `d9807baf1a09e4c316ec3960fd224b04959b9551`，分支 `main`，工作树只读核对
- 索引：无 `.codegraph/`，全部使用 `rg` / `read` / 只读 shell
- 任务性质：只读调查。未修改 docs/代码/测试/配置，未执行 git 写操作，未运行测试（含 `pytest`、`pnpm`、`ruff`）

分类标记约定：`[需求]`=用户已确认需求/产品声明目标；`[文档]`=文档主张；`[代码]`=代码实际行为；`[测试]`=测试覆盖（本轮仅做存在性/锚点核对）；`[推断]`=推断。

---

## 1. 执行摘要

1. **节点清单的高度可信部分**：`docs/domains/node-list.md` 的 71 行（5 个公用节点 + 66 个 Siril 节点）与实现 1:1 完全一致——节点 ID 集合完全相同（无缺失、无多余），中文节点名与 `locales/zh/nodeDefs.json` 的 `display_name` 逐条 100% 一致，源码路径全部存在。抽样 12 个节点的端口顺序/数量与 V3 Schema 相符。
2. **最大的成体系偏差是“分类树”**：文档用 6 个处理阶段 / 17 个分组（`01 预处理/01 校准与坏像素` … `06 输出`），实现用完全不同的分组键（`01 Calibration and Stacking`、`02 Basic Processing/03 Color and Channels`、`04 Analysis and Advanced Tools/02 Coordinates and Catalogs`、`05 Save and Export/01 Save and Format` 等，见 `extension/siril/command_presentation.py:306-332`）。这使 `node-list.md` 全部 17 个三级标题、`siril.md` 的阶段表、`extension/overview.md` 的节点需求第 1 条同时失真（DOM-01）。
3. **一处“仅文档主张”的直述错误**：`docs/domains/siril.md:88` 引用 `astrophoto/api/scientific.py`，该文件不存在（DOM-02）。
4. **跨文档语义冲突 3 处**（均给双方行号）：校准温度是否参与比较（DOM-06）、预览倍率是否写入工作流（DOM-08）、预览是否降低 FITS 处理分辨率（DOM-11）。
5. **场景文档整体滞后于实现**：`项目初期.md` 仍描述“MCP 通过 pip 独立安装 + 自动升级”（DOM-13）；`素材设备预设与项目.md` 称“未发现独立的预设记录/预设页面/MCP 预设工具”，而相机预设早已端到端落地（DOM-14）；`数据目录 生命周期.md` 的目录树与“暂不提供搬迁/多存储位置”与现行实现相反，且被 `requirements.md:55` 当作依据引用（DOM-15）。三篇里两篇无任何入链（DOM-17）。
6. **`requirements.md` 的“双包发行”表述已过期**：`publishing.md:3`、`astrophoto/host/mcp_runtime.py` 与 FastMCP 依赖声明都已是“内置单包”（DOM-10）。
7. **行号锚点是系统性弱点**：19 篇目标文档共 670 条相对链接全部可解析，但 359 条 `#Lnnn` 锚点中 7 条越界、50 条落在空行；越界集中在 `extension/overview.md`（`__init__.py#L85/#L90`，而该文件只有 14 行）与 `workflow/overview.md`（`tools/workflow.py#L147/#L198`，该文件只有 82 行）（DOM-12）。
8. 未裁决任何产品行为；`assets/overview.md`、`domains/storage.md`、`domains/equipment.md` 与实现的其余规则（状态机、恢复、事务、不变量）抽查均相符，详见第 3 节。

---

## 2. 覆盖统计

| 项目 | 数量 / 范围 |
| --- | --- |
| 通读文档 | 19 篇：`docs/domains/{storage,assets,equipment,siril,workflow,node-list}.md`（674 行）、`docs/product/requirements.md`（82 行）、`docs/product/{assets,extension,knowledge,memory,skills,system,workflow}/overview.md`（503 行）、`docs/product/场景/*.md` 4 篇（431 行）、`docs/README.md`（43 行） |
| 相对链接核对 | 670 条，全部可解析（`urllib.parse.unquote` 后 `os.path.exists`）→ **0 处死链** |
| `#Lnnn` 行锚点核对 | 359 条；越界 7 条；落在空行 50 条（13.9%） |
| 节点条目核对 | 71 条（5 公用 + 66 Siril）；ID 集合差异 0；中文名差异 0 |
| 端口抽样核对 | 12 个节点（`background`、`calibration`、`stacking`、`registration`、`merge_cfa`、`split_cfa`、`color_split`、`fourier`、`star_psf_measurement`、`image_export`、`background_statistics`、`light_curve`）+ 公用节点 5 个 + `autostretch` 声明 |
| 阅读的源码文件 | 约 40 个（`astrophoto/{database,storage,assets,equipment,system,workflow,host,core}`、`nodes/`、`extension/siril/{,*nodes}`、`mcp/src/astrophoto_mcp` 局部、`frontend/src` 局部、`locales/zh/*.json`） |
| 未执行 | 所有测试、类型检查、lint、真实宿主与前端预览 |

---

## 3. 领域文档核对（分文件）

### 3.1 `docs/domains/storage.md`（157 行）

| # | 文档主张 | 实现证据 | 结论 |
| --- | --- | --- | --- |
| 1 | 首建目录 `config/`(manifest.json, settings.json)、`database/assets.db`、`storage/Local/`、`runtime/locks/` (L119-124) | `astrophoto/storage/initializer.py:14-20,117-127`；`data_root.py` | 相符 |
| 2 | 初始配置根默认 `~/.astrophoto/`、可用 `ASTROPHOTO_HOME` (L101) | `astrophoto/core/paths.py:14-23`；`astrophoto/host/bootstrap.py:69-70` | 相符 |
| 3 | `config/roots.json`、`root-catalog.lock`、`config/<实例 ID>.lock`、`runtime/locks/host.lock`、`config/root-link.json` (L101) | `data_root.py:33,55,226-227`；`initializer.py:50` | 相符 |
| 4 | 离线命令 `python -m astrophoto.storage.data_root plan/move/rollback` (L141-143,150) | `data_root.py:623-641` | 相符 |
| 5 | `POST /storage/data-root/preflight`、`/storage/data-root/move`、`/storage/lifecycle`、`/storage/open`、`/storage/native-picker`、`GET /storage/directories`、`GET /storage/operations`、`POST /diagnostics/export` | `astrophoto/storage/routes.py:156-219`；`astrophoto/system/routes.py:57-59` | 相符 |
| 6 | 生命周期轮询节奏（初始化中快、就绪/等待用户慢）与失败后每 30 秒重试 (L26-31) | `astrophoto/storage/lifecycle.py:118 RETRY_SECONDS=30`；`frontend/src/features/storage/useStorageLifecycle.ts:19-41`（1s/5s/10s） | 相符 |
| 7 | 存储概览见最近 16 条已结束任务，任务面板返回全部摘要 (L40) | `storage/operations.py:144`（`limit(16)`）；`operations.py:148-200 recent_receipts` | 相符 |
| 8 | 任务详情保留 30 天 / 90 天，摘要不自动删除；`committed`/`paused` 与 `RECOVERY_REQUIRED` 等永不精简 (L130-134) | `storage/history.py:18-19,28-40` | 相符 |
| 9 | 原生文件选择窗口最多一个、最多等待 3 分钟 (L92) | `astrophoto/host/native_dialog.py:12,21,60`（`timeout=180`） | 相符 |
| 10 | 删除标记遗留统计（`pending_deletion_cleanup`）与设置页提示 (L86-87) | `storage/recovery.py:170-192`；`storage/runtime.py:326`；`frontend/src/features/storage/StoragePage.vue:279` | 相符 |
| 11 | `runtime/migrations/` 由搬迁首次写入时创建 (L127) | `storage/migration.py:268` | 相符 |
| 12 | **“素材以引用方式导入…登记后的引用指向原始文件绝对路径” (L81)** | `astrophoto/database/models.py:41-50`：`AssetLocation` 只有 `workspace_id + relative_key`，无引用型列；导入流程 `assets/imports/service.py`、`assets/direct_imports/service.py` 均复制 | **冲突**（DOM-05） |

其他：`storage.md` 的绝大多数句子以“错误分类/传播边界”为主，属于设计级描述，未逐句做故障注入验证（见第 8 节）。

### 3.2 `docs/domains/assets.md`（75 行）

| # | 文档主张 | 实现证据 | 结论 |
| --- | --- | --- | --- |
| 1 | `created_at_utc`/`updated_at_utc` 由服务端在同一写事务赋值、UTC 微秒 `+00:00`；改动集合（改名、属性、受管目录移动） (L22-27) | `assets/catalog/writes.py:18-37,125,186`；`assets/library/writes.py:18` | 相符（未逐字段回归） |
| 2 | 分类日期记录校验：字段只能含创建/更新时间，非法即 `RECOVERY_REQUIRED` (L43) | `assets/catalog/rules.py:19-24` | 相符 |
| 3 | 绑定可适用主帧由分类领域执行；预检只读、提交重核令牌 (L47-49) | `assets/catalog/service.py:109,170`；`assets/library/deletion_impact.py` | 相符 |
| 4 | 温差 ≤1°C 视为匹配；尺寸/通道报未知 (L33) | `assets/catalog/rules.py:105,120` | 相符 |
| 5 | “Dark 和 Dark Flat 比较曝光，Flat 比较组合成员与滤镜，**Bias 展示曝光以供判断**” (L35) | `rules.py:105`（`temperature_c`）、`rules.py:109-112`（仅 dark/dark_flat 追加 `exposure_seconds`） | **Bias 的 exposure 未进入比较结果**（DOM-07 之一） |
| 6 | 省略 `binning` 存 `"1"`、主帧继承来源组采集字段 (L12) | `assets/catalog/rules.py:130+`（`import_attributes`） | 相符（抽样） |
| 7 | 项目树无环、可达、仅文件夹有子节点、环报 `RECOVERY_REQUIRED` (L55-57) | `assets/projects/tree.py`、`backend/test_projects.py` | 相符（阅读性核对） |
| 8 | 素材/子帧删除由受管删除协调器持有事务与恢复记录 (L51) | `assets/library/managed_delete.py:145-243` | 相符 |

### 3.3 `docs/domains/equipment.md`（59 行）

| # | 文档主张 | 实现证据 | 结论 |
| --- | --- | --- | --- |
| 1 | 五类设备枚举、名称/产品名必填、类型不可改 (L13-14) | `database/equipment_models.py:10-40`（`CheckConstraint equipment_type IN (...)`、`TRIGGERS immutable_equipment_type`）；`equipment/devices/schemas.py:21-43` | 相符 |
| 2 | 名称规范化 NFC + casefold + trim；设备与组合分开校验，归档占名 (L21-24) | `equipment/rules.py:8 name_key`；`equipment/devices/service.py`、`trains/service.py` | 相符 |
| 3 | 组合成员角色/类型校验、损坏报 `RECOVERY_REQUIRED` (L45-53) | `equipment/snapshots.py:18-45`（`validate_train_components`） | 相符 |
| 4 | SQLite：WAL、每连接 3 秒忙等、`user_version` 标识 Schema、`DEV_SCHEMA_RESET_REQUIRED` (L28-30) | `database/manager.py:101-102,136-190` | 相符 |
| 5 | 表清单 `storage_identity, storage_locations, assets, asset_locations, storage_operations, equipment, camera_presets, optical_trains` (L34-42) | 上述均存在；但实际另有 14 张表（`subframe_collections, collection_directories, subframes, videos, image_results, calibration_masters, calibration_bindings, asset_names, projects, project_nodes, asset_attributes, library_records, asset_import_frames, formal_outputs`，见 `database/catalog_models.py`、`library_models.py`） | 部分：`asset_locations` 描述为“受管/引用位置”（DOM-05 同源）；表清单不完整（DOM-20） |
| 6 | 相机预设：无名、字段集合、≤1°C 匹配、未知只与未知相等、自动收录与去重在写事务 (L40-46) | `equipment/devices/presets.py:15-50`；`database/equipment_models.py:45-57`；`assets/library/batch.py:194` | 相符（与场景文档冲突见 DOM-14） |
| 7 | 删除相机级联删除预设、保留历史快照 (L46) | `equipment_models.py:47`（`ondelete="CASCADE"`）；`devices/writes.py:28` | 相符 |

### 3.4 `docs/domains/siril.md`（132 行）

| # | 文档主张 | 实现证据 | 结论 |
| --- | --- | --- | --- |
| 1 | 目标 CLI 版本 1.4.5，命令表拥有版本并共用 (L5,L32) | `extension/siril/command_table.py:2,8` | 相符 |
| 2 | **处理阶段表（01 预处理 … 06 输出）** (L13-20) | `command_presentation.py:306-332`：分组键完全不同 | **冲突**（DOM-01） |
| 3 | 表头“功能分组与节点数”，正文无任何数字 (L13-20) | — | 表头承诺与内容不符（DOM-16） |
| 4 | “通用文件和文件夹入口位于**「数据输入」分类**” (L51) | `nodes/scientific.py:38`（`AstroPhoto/Common Nodes`）；`locales/zh/main.json:46`（`"Common Nodes": "公用节点"`） | **冲突**（DOM-03） |
| 5 | 实现与复用表中列出 `astrophoto/api/scientific.py` (L88) | 该路径不存在；同类职责分散在 `astrophoto/assets/fits.py`、`astrophoto/workflow/preview/{routes,settings,stretch}.py`、`astrophoto/workflow/execution/inputs.py`、`nodes/scientific.py` | **引用不存在文件**（DOM-02） |
| 6 | AutoStretch 常驻预览 ≤8 逻辑处理器并保留半数 (L70) | `extension/siril/resident_preview.py:29`（`min(8, max(1, cpu//2))`） | 相符 |
| 7 | 内存预览 ≤12 逻辑处理器；单个工作进程复用 32–128 MiB 显示缓冲 (L71-72) | `memory_preview.py:217,226-228,25-26`（`MIN/MAX_REUSABLE_DISPLAY_BYTES`） | 相符 |
| 8 | AutoStretch 与反双曲正弦在所选倍率下处理 float32 FITS，其他处理保留原图尺寸 (L109-110) | `previews.py:678`（仅 `asinh` 建 proxy）；`previews.py:770-800`（其他操作按原图 path 执行，仅 PNG 缩放） | 相符（与其他文档冲突见 DOM-11） |
| 9 | 倍率「原图/1/2/1/4」、默认 1/2、倍率随节点保存 (L106) | `frontend/src/features/nodes/preview/NodePreview.tsx:78-96`（`allowEighth` 仅共用单图预览传入，见 `extension/siril/frontend/CommonNodePreview.tsx:244`）；`extension/siril/frontend/previewFactor.ts:6,12` | 相符（与 workflow.md 冲突见 DOM-08） |
| 10 | 正式收录记录来源、参数、命令、版本、校验时间、节点/工作流、输出 SHA-256；外部来源不留绝对路径 (L64) | `extension/siril/nodes/autostretch.py:52-80`（`source={"kind":"external","sha256":...}` 或 `asset_id`）；`astrophoto/workflow/results.py:116`（`output_sha256`） | 相符 |
| 11 | Windows 子进程环境剔除 `MSYSTEM`/`MSYS` (L117) | 未逐项核对（见第 8 节） | 待核实 |
| 12 | 候选失败区分为领域错误码与 `PREVIEW_FAILED` (L100-101) | `previews.py` 异常分支 | 相符（抽样） |

### 3.5 `docs/domains/workflow.md`（34 行）

| # | 文档主张 | 实现证据 | 结论 |
| --- | --- | --- | --- |
| 1 | 公用节点语义表（导入文件/文件夹、汇集、提取） (L13-18) | `nodes/scientific.py:43-135`（含 `Autogrow` min=1、提取单选时 `IMAGE_PATH` 否则 `ExecutionBlocker`） | 相符 |
| 2 | 聚合命名冲突加 `_2/_3`、不展开子目录 (L20) | `astrophoto/storage/aggregation.py:21,32-41` | 相符 |
| 3 | 结果目录 `runtime/cache/nodes/<作用域 UUID>/outputs/<端口>/`、`previews/`、`working-*`、`versions/` (L24-32) | `storage/node_results.py:20,152,161-191` | 相符 |
| 4 | 逐帧批量部分成功只发布可验证帧；四个 CFA 目录带 `.astrophoto-frames.json`；身份传递范围清单 (L28-30) | `extension/siril/frame_identity.py:11`（`MANIFEST`）；`nodes/{background,bad_pixels,banding,linear_stretch,midtones}` 的 `propagate_cfa_identity`，`stretch_common.py:97-100`（ght/modasinh） | 相符 |
| 5 | **“显示分辨率（1、1/2、1/4、1/8）… 不写入工作流” (L10)** | `SirilNodes.tsx:449-455`（未传 `allowEighth`）；`previewFactor.ts:6`（写入节点属性 `astrophoto_preview_factor`） | **冲突**（DOM-08） |
| 6 | 文件结果节点执行回执以 `astrophoto_paths` 按 V3 输出顺序提供，未发布输出用 `null` (L9) | `nodes/scientific.py:88-118`；`autostretch.py:89-90` | 相符 |
| 7 | “节点缓存随存储运行时重启清理” (L21) | `node_results.py:78-118`（`close`/`recover`） | 相符 |

### 3.6 `docs/domains/node-list.md`（163 行）

| 项 | 结论 |
| --- | --- |
| 节点 ID 集合（71 条） | 与 `nodes/scientific.py:135`、`nodes/collect_result.py:15`、`extension/siril/registry.py:87`（66 条 Siril 定义）完全一致，无缺失/多余 |
| 中文节点名 | 与 `locales/zh/nodeDefs.json` 全 71 条一致（脚本比对 0 差异） |
| 源码路径列 | 全部存在 |
| 端口列 | 抽样 12 个节点 + 5 个公用节点 + `autostretch` 全部相符；`star_psf` 文档写“FWHM、单位、峰值及信噪比”，实现为 5 个输出（FWHM X/FWHM Y/单位/峰值/SNR）——文档把两轴合并描述（DOM-18，轻微） |
| 章节结构 | 17 个分组标题与实现分组键不一致（DOM-01） |
| 页首声明“登记范围以 `__init__.py` 为准” (L3) | `__init__.py` 仅 14 行，只暴露 `comfy_entrypoint`；实际登记链为 `nodes/scientific.py:135` + `nodes/collect_result.py` + `extension/siril/registry.py:87` + `astrophoto/host/extension.py:96`（DOM-04） |

---

## 4. 节点清单核对表（结构化结论）

| 分组（文档） | 行数 | ID/名称一致 | 端口抽样一致 | 分组键与代码一致 |
| --- | ---: | --- | --- | --- |
| 公用节点 `## 公用节点` (L7-15) | 5 | 是 | 是（5/5） | 代码分类 `AstroPhoto/Common Nodes`；zh 为「公用节点」→ 名称一致 |
| 01 预处理/01 校准与坏像素 (L19) | 4 | 是 | 是（calibration） | 否：代码为 `01 Calibration and Stacking` 等 |
| 01 预处理/02 对齐与叠加 (L28) | 2 | 是 | 是（registration, stacking） | 否 |
| 01 预处理/03 CFA 信号与通道 (L35) | 5 | 是 | 是（split_cfa, merge_cfa） | 否 |
| 02 线性处理/01 背景与参考匹配 (L45) | 2 | 是 | 是（background） | 否 |
| 02 线性处理/02 天球解析与色彩校准 (L52) | 4 | 是 | 未抽样 | 否（代码将 platesolve/wcs 归 `04 Analysis…/02 Coordinates and Catalogs`，pcc/spcc 归 `02 Basic Processing/03 Color and Channels`） |
| 02 线性处理/03 通道与色彩管理 (L61) | 3 | 是 | 未抽样 | 否 |
| 03 拉伸与非线性处理/01 图像拉伸 (L69) | 6 | 是 | 是（autostretch） | 否（代码 `02 Basic Processing/04 Stretch and Contrast`） |
| 03 拉伸与非线性处理/02 色彩与对比度调整 (L80) | 4 | 是 | 未抽样 | 否 |
| 04 跨阶段图像处理/01 几何与构图 (L89) | 5 | 是 | 未抽样 | 否（代码 `02 Basic Processing/01 Geometry and Composition`） |
| 04 跨阶段图像处理/02 降噪与条纹 (L99) | 4 | 是 | 未抽样 | 否（代码 `03 Image Enhancement/01 Noise and Artifacts`） |
| 04 跨阶段图像处理/03 细节与反卷积 (L108) | 9 | 是 | 未抽样 | 否 |
| 04 跨阶段图像处理/04 星点处理 (L122) | 3 | 是 | 是（star_psf 属 05 组，已核） | 否 |
| 05 分析与高级运算/01 图像测量 (L130) | 5 | 是 | 是（background_statistics, light_curve） | 否 |
| 05 分析与高级运算/02 像素与频域 (L140) | 6 | 是 | 是（fourier） | 否 |
| 05 分析与高级运算/03 通用图像运算 (L151) | 3 | 是 | 是（color_split） | 否 |
| 06 输出 (L159) | 1 | 是 | 是（image_export） | 否（代码 `05 Save and Export/01 Save and Format`） |

> 代码最终分组键（来自 `command_presentation.py:306-332` + `EXPORT_GROUP`）：`01 Preparation and Stacking/01 Files and Sequences`、`01 Calibration and Stacking`、`02 Basic Processing/01 Geometry and Composition`、`02 Basic Processing/02 Background and Gradients`、`02 Basic Processing/03 Color and Channels`、`02 Basic Processing/04 Stretch and Contrast`、`03 Image Enhancement/01 Noise and Artifacts`、`03 Image Enhancement/02 Sharpening and Detail`、`03 Image Enhancement/03 Star Processing`、`04 Analysis and Advanced Tools/01 Image Measurement`、`.../02 Coordinates and Catalogs`、`.../03 Pixel and Frequency`、`.../04 Runtime and Session`、`05 Save and Export/01 Save and Format`。分组节点数不能来自命令表（201 条命令）；公开节点为 `NODE_DEFINITIONS` 的 66 条。

---

## 5. 产品需求状态核对（`docs/product/requirements.md`）

### 5.1 模块状态表（L36-44）

| 模块行 | 文档状态 | L1 文档状态 | 代码/证据 | 结论 |
| --- | --- | --- | --- | --- |
| 系统状态 FR-01 (L36) | “已有运行状态和连接诊断。按任务就绪检查、**统一中断回查、运行日志与本地诊断导出属规划**” | `system/overview.md:2`（FR-01 部分实现）、`:61-62`（运行日志 FR-01 **部分实现**，第 8/9 条已实现、第 10 条诊断导出部分实现） | `astrophoto/system/{runlog,diagnostics,routes}.py`、`mcp/src/astrophoto_mcp/runtime/runlog.py` | **冲突**（DOM-09）：L0 把运行日志/诊断导出整体降级为规划 |
| 素材 FR-02 (L37) | 拍摄会话、自动校准推荐规划 | `assets/overview.md:4,52,116` | `camera_presets`、`assets/catalog/rules.py` | 相符 |
| 外部软件 FR-03 (L38) | Siril 已接入 | `extension/overview.md:3` | `__init__.py:8-10`、`extension/siril/*` | 相符 |
| 工作流 FR-04/07 (L39) | 通用参数实验规划 | `workflow/overview.md:2,51` | `astrophoto/workflow/{canvas,preview}` | 相符 |
| 知识 FR-05 (L40) | 规划 | `knowledge/overview.md:2-8` | `astrophoto/system/status.py:17-18`（`knowledge: not_implemented`） | 相符 |
| 记忆 FR-06 (L41) | 规划 | `memory/overview.md:2-8` | 同上（`memory: not_implemented`） | 相符 |
| Skills FR-08 (L42) | 已有素材与设备管理 Skill | `skills/overview.md:3,9-11` | `mcp/src/astrophoto_mcp/skills/astrophoto-management/`、`server.py` FastMCP Provider | 相符 |

### 5.2 安装、升级与兼容性（L46-48）

- `[文档]` “现有双包发行与目标的差异及实现方案待本 Feature 完成”（L46）、双包发布页（L48，链接目标 `../development/publishing.md`）、跨模块验收第 2 条“现有双包发布流程尚待按此目标调整”（L60）、路线图 P0“双包发行检查”（L76）。
- `[代码]`/`[文档]` 现实：`docs/development/publishing.md:3` “MCP 是 Extension 的内置组件…不单独发布或安装 MCP 包”；FastMCP 已列入扩展依赖（`requirements.txt:1`、`pyproject.toml:13`）；宿主进程内启动 `astrophoto/host/mcp_runtime.py:18`（`MCP_PORT=8765`）；无独立 MCP CLI/包入口；`docs/integrations/mcp.md:15` 与 `docs/product/场景/AstroPhoto MCP 生命周期.md:7-9` 亦为内置单包。
- 结论：**需求已达成，文档仍以“待调整的双包”描述当前状态**（DOM-10）。

### 5.3 安全、隐私与可靠性第 2 条（L53）

`[文档]` “素材导入统一复制到受管工作区并保留来源原文件，**不支持引用导入**。”
- 与 `docs/domains/storage.md:81`（“素材以引用方式导入…登记后的引用指向原始文件绝对路径”）直接相反；
- 与 `docs/product/assets/overview.md:44`（同样写“不支持引用导入”）与 `:58`（第 10 条“部分实现：所有入口…仍需核对”）部分相反；
- `[代码]` `database/models.py:41-50` 的 `asset_locations` 无引用型列，导入服务全部复制 → 现行实现与 L53 一致，`storage.md:81` 为陈旧句（DOM-05）。

### 5.4 待核对事项（L64-72）逐条对照

| 行 | 待核对项 | 现行依据是否可回溯 | 备注 |
| --- | --- | --- | --- |
| L68 | 是否有独立跨版本迁移目标 | 链接 `manager.py#L164` 落在 `PRAGMA journal_mode=WAL` 行；`DEV_SCHEMA_RESET_REQUIRED` 实际在 `database/manager.py:122,190` | 内容成立，锚点漂移（DOM-12） |
| L69 | 是否需浏览器离线时独立提交入口 | `mcp/src/astrophoto_mcp/tools/workflow.py:65`（`workflow_run` 只接收 session/target/revision/request）；与 `workflow/overview.md:24`（第 3 条 待核对）一致 | 一致；所引 `workflow.py#L139` 越界（文件 82 行） |
| L70 | 预览优化（低分辨率输入 + 跨节点传递） | 与 `extension/overview.md:33`（第 9 条 已实现：预览使用按倍率缩小的 FITS）**互斥**；`[代码]` 仅 `asinh` 建 proxy（`previews.py:678`），AutoStretch 走 `input_factor`，其他操作按原图 | **冲突**（DOM-11） |
| L71 | 侧栏是否显示不可用节点 | `frontend/src/features/nodes/NodeCatalogView.tsx:24`（可用性刷新）；与 `extension/overview.md:8` 一致 | 一致 |
| L72 | AutoStretch 固定路径 vs 版本目录 | 链接 `node_results.py#L116` 落在 `recover()` 内；`publish_version` 在 `:172-191` | 内容成立，锚点漂移（DOM-12）；`siril.md#L66` 锚点在文档内有效 |

### 5.5 L2 文档内部一致性抽查

- `[文档]` `assets/overview.md:100` “温度保存但不参与当前比较” vs `domains/assets.md:33` “温差不超过 1°C 视为匹配” + `rules.py:105,120` → **冲突**（DOM-06）。
- `[文档]` `assets/overview.md:35` 只列 light/flat 两类可绑定，`rules.py:66-68` 还允许 dark/dark_flat → Bias 绑定（DOM-07）。
- `[文档]` `skills/overview.md:13-16` 与 `mcp/src/astrophoto_mcp/skills/astrophoto-management/`、`server.py` Provider、`docs/development/publishing.md:20` 相符。
- `[文档]` `knowledge/overview.md:8`、`memory/overview.md:8` 的“available:false / not_implemented”与 `system/status.py:17-18` 完全相符（本次质量最高的“仅文档主张”自证）。

---

## 6. 场景文档一致性

| 文件 | 与实现/其他文档的关系 | 结论 |
| --- | --- | --- |
| `docs/product/场景/AstroPhoto MCP 生命周期.md`（54 行） | 明确写“MCP 代码作为 Extension 的内置组件…不单独发布或安装 MCP 包”(L7)、固定端口、`connect(role)`、多 Agent 同连、面板状态点 | 与 `astrophoto/host/mcp_runtime.py`、`mcp/src/astrophoto_mcp/server.py`（`connect` 工具）、`frontend/src/features/sidebar/McpIndicator.tsx` 一致；但**无任何入链**（DOM-17） |
| `docs/product/场景/项目初期.md`（39 行） | 大量“MCP 通过 pip 管理版本 / 版本不一致时自动安装 / 面板显示已安装状态 / 安装命令”（L16-22、L34-35、L39） | **冲突**（DOM-13）：与 MCP 生命周期文档、publishing.md、代码全部相反；唯一残留的 `repair_command`（`mcp_runtime.py:22-29`）是“用 pip 装扩展依赖”，不是安装 MCP 包 |
| `docs/product/场景/素材设备预设与项目.md`（138 行） | L27“尚未提供按设备类型维护的参数键值对；相机像元尺寸、传感器尺寸等属于待确认需求”；L59“保存**预设名称**”；L71“当前未发现独立的预设记录、预设页面或 MCP 预设工具” | **冲突**（DOM-14）：`equipment_models.py:10-40` 有 `sensor_model/pixel_size_um/sensor_width_mm/...` 类型化参数（虽无键值表）；相机预设后端+MCP+前端齐全；`domains/equipment.md:40` 明确“预设没有名称”，与 L59 相反 |
| `docs/product/场景/AstroPhoto 数据目录 生命周期.md`（200 行） | 自述“以下为重新设计的目标结构…当前代码仍使用分开的配置文件和不同字段层级”(L5,L83)；单一 `config.json` + `storage.path`(L71-77)；`state/recovery/`、`extension/<software>/`；L184“是否支持同时使用多个存储目录待确定”；L186“**暂不提供整个数据目录或素材存储目录的搬迁功能**” | 与实现（`config/manifest.json` + `settings.json`、`storage/Local/`、多工作区、`data_root.py` plan/move/rollback、`/storage/data-root/move`）与 `domains/storage.md` 全面相反；却被 `requirements.md:55` 与 `assets/overview.md:58` 当作现行依据引用（DOM-15） |

---

## 7. 冲突清单

### DOM-01 `[文档]` vs `[代码]` — 节点分类树与实现分组键不一致
- 文档侧：`docs/domains/node-list.md:19,28,35,45,52,61,69,80,89,99,108,122,130,140,151,159`（17 个三级标题）；`docs/domains/siril.md:13-20`（6 阶段表）；`docs/product/extension/overview.md:66`（“目录包含预处理、线性处理、拉伸与非线性处理、跨阶段图像处理、分析与高级运算、输出”）。
- 实现侧：`extension/siril/command_presentation.py:306-332`（`WORKFLOW_GROUPS` 与 `EXPORT_GROUP` 最终键）；`extension/siril/commands.py:48`（`AstroPhoto/Siril/<group>`）；`locales/zh/main.json`。
- 影响：用户在宿主节点库/搜索中看到的分类与文档完全不同；`platesolve/wcs_edit`（文档 02 线性处理/02）实际在 `04 Analysis and Advanced Tools/02 Coordinates and Catalogs`，`pcc/spcc`（同组）实际在 `02 Basic Processing/03 Color and Channels`——按文档找节点会落空。
- 证据与不确定性：分组键是代码计算值，证据强；是否刻意保留“文档旧命名便于阅读”的产品决定——**待核实**。
- 建议动作：以代码分组键为准重写 `node-list.md` 章节（或明确“文档分组为阅读顺序 + 宿主分类映射表”）；`siril.md:13-20`、`extension/overview.md:66` 同步。
- 可选方案：A) 文档跟随代码（3 文件、低风险，代价是阅读顺序被代码的阶段名打散）；B) 代码跟随文档（改 `WORKFLOW_GROUPS`，牵动宿主节点库分类、翻译、前端目录与已保存收藏/搜索，代价高且需用户验收）。

### DOM-02 `[文档]` — 引用不存在的模块
- 文档侧：`docs/domains/siril.md:88`（反引号写法，死链检查未捕获）。
- 实现侧：`astrophoto/api/` 只有 `__init__.py, contract.py, dispatch.py, errors.py, routes.py, security.py`；相关职责在 `astrophoto/assets/fits.py`、`astrophoto/workflow/preview/*`、`astrophoto/workflow/execution/inputs.py`、`nodes/scientific.py`。
- 影响：无法定位“通用 FITS/预览配置/`IMAGE_PATH`”真实所有者。
- 建议动作：改写为上述真实路径；代价为单行修改。

### DOM-03 `[文档]` — 公用节点分类名错误
- 文档侧：`docs/domains/siril.md:51`（“「数据输入」分类”）；`node-list.md:7` 用「公用节点」（文档内亦不一致）。
- 实现侧：`nodes/scientific.py:38`、`nodes/collect_result.py:16`（`AstroPhoto/Common Nodes`）；`locales/zh/main.json:46`（`公用节点`）。
- 建议动作：`siril.md:51` 改为「公用节点」/`AstroPhoto/Common Nodes`。

### DOM-04 `[文档]` — 节点登记范围声明指向错误入口
- 文档侧：`docs/domains/node-list.md:3`（“登记范围以 `__init__.py` 为准”）。
- 实现侧：`__init__.py` 仅 14 行；真实登记为 `nodes/scientific.py:135`、`nodes/collect_result.py`、`extension/siril/registry.py:87`、`astrophoto/host/extension.py:96`、`extension/siril/bundle.py`。
- 建议动作：改写指向并说明 `__init__.py` 只做装配。

### DOM-05 `[文档]` × `[文档]` × `[代码]` — “引用导入”是否存在
- 文档 A（存在）：`storage.md:81`；`equipment.md:36`（`asset_locations` = “受管/引用位置”）。
- 文档 B（不存在）：`requirements.md:53`；`assets/overview.md:44,58`。
- 实现侧：`database/models.py:41-50`（无绝对路径列）；导入服务全部复制；`workflow/execution/inputs.py:20-38` 的“宿主文件路径”是节点来源输入，不是素材登记。
- 影响：安全边界叙述自相矛盾；按 storage.md 施工会破坏受管复制承诺。
- 证据与不确定性：代码结构证据强；`storage.md:81` 段落中窗口/浏览/预检部分确实成立（`storage/routes.py:78,181,185`；`host/native_dialog.py`），疑为“引用导入”时期残留框架。是否恢复引用导入：**待核实**。
- 建议动作：改 `storage.md:81` 首句语境、`equipment.md:36` 改“受管文件位置”，并让 `assets/overview.md:58` 与 `requirements.md:53` 二者对齐 + 交叉链接。纯文档代价低；若确要支持引用导入则为数据模型/迁移/删除语义大改。

### DOM-06 `[文档]` × `[文档]` × `[代码]` — 校准温度是否参与比较
- A：`assets/overview.md:100`（“温度保存但不参与当前比较”）；B：`domains/assets.md:33`（“温差不超过 1°C 视为匹配”）。
- 实现：`assets/catalog/rules.py:105,120`（温度参与，≤1°C 判 match）。
- 建议动作：以 B + 代码为准更新 A；若产品决定不参与则改 `rules.py`（**待核实**）。

### DOM-07 `[文档]` — 可绑定类型与 Bias 曝光描述不全/不符
- 文档：`assets/overview.md:35`；`domains/assets.md:35`（“Bias 展示曝光以供判断”）。
- 实现：`rules.py:66-68`（含 dark/dark_flat→bias）；`rules.py:109-112`（曝光仅 dark/dark_flat 参与）。
- 建议动作：补全四类映射；“Bias 展示曝光”改为“不参与比较，界面另显”。

### DOM-08 `[文档]` × `[文档]` × `[代码]` — 倍率是否写入工作流 / 是否支持 1/8
- A：`domains/workflow.md:10`（1、1/2、1/4、1/8；不写入工作流）；B：`domains/siril.md:106`、`extension/overview.md:31`（随节点保存；原图/1/2/1/4）。
- 实现：`extension/siril/frontend/previewFactor.ts:6,12`（节点属性，默认 2）；`SirilNodes.tsx:449-455`（无 `allowEighth`）；`NodePreview.tsx:92`；`CommonNodePreview.tsx:244`。
- 建议动作：`workflow.md:10` 改为“写入工作流；AutoStretch 1/2/4，共用单图预览含 1/8”。

### DOM-09 `[文档]` × `[文档]` — L0 系统状态行把已实现能力列为规划
- A：`requirements.md:36`；B：`system/overview.md:2,61-62,79-81`；实现：`system/runlog.py`、`system/diagnostics.py`、`system/routes.py:59`、`mcp/.../runtime/runlog.py`。
- 建议动作：`requirements.md:36` 与 L1 对齐。

### DOM-10 `[文档]` — “双包发行”表述过期
- 文档：`requirements.md:46,48,60,76`；现实：`docs/development/publishing.md:3,22`、`requirements.txt:1`、`pyproject.toml:13`、`astrophoto/host/mcp_runtime.py:18`、`场景/MCP 生命周期.md:7-9`。
- 建议动作：改为“已内置交付；剩余为 Registry/Manager 与客户端兼容性验证”。

### DOM-11 `[文档]` × `[文档]` × `[代码]` — 预览是否降低 FITS 处理分辨率
- A：`extension/overview.md:33`（全部节点缩 FITS，已实现）；B：`requirements.md:70`（显示与处理分开）；C：`siril.md:109-110`（仅 AutoStretch/asinh）。
- 实现：`previews.py:678`（仅 asinh proxy）、`:770-800`（其他按原图）、AutoStretch `input_factor`（`:305-390`）、`resident_preview.py`/`memory_preview.py`。
- 建议动作：以 C 为准重写 A；B 的“当前依据”改为“AutoStretch/asinh 已按倍率处理，其他仅缩放显示；跨节点传递未做”。**待核实**（首批适用节点仍待定）。

### DOM-12 `[文档]` — 行号锚点越界与空行命中
- 越界 7 条：`extension/overview.md:7,75`（`__init__.py#L90`，文件 14 行）、`extension/overview.md:8,76`（`#L85`）、`extension/overview.md:9`（`tools/canvas.py#L142`，文件 134 行）、`workflow/overview.md:23,26`（`tools/workflow.py#L147/#L198`，文件 82 行）、`requirements.md:69`（`workflow.py#L139`）。
- 空行命中 50/359，示例：`assets/library/service.py#L185`、`assets/catalog/rules.py#L69`、`assets/catalog/service.py#L32,221`、`equipment/devices/schemas.py#L13`、`equipment/trains/queries.py#L13`、`nodes/scientific.py#L43`、`extension/siril/registry.py#L76`、`tests/backend/test_siril.py#L964,1337`。
- 建议动作：先修 7 条越界；产品 L1 证据改为文件级锚点或统一重算；新增锚点守护检查。

### DOM-13 `[场景]` — `项目初期.md` 描述已废止的“独立 pip MCP”
- 文档：`场景/项目初期.md:16-22,34-35,39`；现实：`host/mcp_runtime.py:18,66+`、`requirements.txt:1`、`pyproject.toml:13`、`development/publishing.md:3,22`、`场景/MCP 生命周期.md:7-9`、`frontend/src/features/sidebar/McpIndicator.tsx:70-82`。
- 建议动作：重写“日常启动”第 2 步，或标为历史并加替代链接。

### DOM-14 `[场景]` — `素材设备预设与项目.md` 与已实现能力相反
- 文档：`:27,59,71,88`；实现：`equipment_models.py:10-40,45-57`、`devices/presets.py:15,27-50`、`devices/writes.py:28`、`mcp/.../tools/equipment.py:30,40,45,50`、`frontend/src/features/equipment/{CameraPresets.vue,EquipmentDetails.tsx}`、`domains/equipment.md:40-46`。
- 建议动作：更新 `:27,71,59`；保留 §5 拍摄组合为规划。**待核实**“预设是否需要名称”。

### DOM-15 `[场景]` — `数据目录 生命周期.md` 目标结构与现状相反却被当作依据
- 文档：`:5-8,83,184,186`；现实：`storage/initializer.py:14-20,117-127`、`storage/config.py`、`storage/routes.py:179,194,205-207`、`storage/data_root.py:623-641`、`domains/storage.md:32-40,101,129-143`；引用方：`requirements.md:55`、`assets/overview.md:58`。
- 建议动作（需产品定调）：A) 保留为目标设计并加“非现行实现”标签，依据改指 `domains/storage.md`；B) 按现行实现重写（9 个小节）。

### DOM-16 `[文档]` — 阶段表表头承诺“节点数”但无内容
- `siril.md:13` vs `:15-20`；建议删“与节点数”或按 `NODE_DEFINITIONS` 66 条补数。

### DOM-17 `[文档]` — 场景文档无索引入口
- `docs/README.md:32-43` 未列 `docs/product/场景/`；`项目初期.md`、`MCP 生命周期.md` 在 `docs/` 内无入链。
- 建议：README 增“产品场景（目标体验，非现行契约）”一行并标注各篇状态。

### DOM-18 `[文档]` — 端口描述压缩过度（轻微）
- `node-list.md:133` vs `extension/siril/nodes/star_psf_measurement.py:75-79`（5 个输出）。

### DOM-19 `[推断]` — knowledge/memory/skills 三篇与其他文档无冲突
- `knowledge/overview.md:2-8`、`memory/overview.md:2-8` 由 `system/status.py:17-18` 证实；无路由/工具实现；`skills/overview.md` 由 `mcp/.../skills/astrophoto-management/` 与 FastMCP Provider 证实。无需修订。

### DOM-20 `[文档]` — 设备文档表清单不完整（轻微）
- `equipment.md:34-42` 列 8 张表，实际 ≥22 张；建议补指向 `catalog_models.py`/`library_models.py`。

---

## 8. 未覆盖范围

1. **未运行任何测试**：`[测试]` 结论仅为文件/锚点存在性核对。
2. 未在真实宿主（8188）或前端预览核对任何界面事实。
3. 未核对 `docs/api/**`、`docs/architecture/**`、`docs/integrations/**`、`docs/development/**`（不在分工范围）。
4. `storage.md` 的故障传播/恢复边界句子（占其篇幅约 80%）只做结构性阅读，未逐条故障注入核对。
5. 端口仅抽样 18 个节点；其余 53 个 Siril 节点未逐条比对。
6. 未核对 `locales/en`、`js/` 构建产物与前端目录过滤的真实运行行为。
7. 未评估 `AGENTS.md` 工程约束在相关代码中的合规性（超出本任务）。

---

## 9. 下一轮建议

1. 先修 7 条越界锚点 + DOM-02/03/04（纯文档、零风险）。
2. 统一分类树（DOM-01）：需先确认“文档跟随代码”还是“代码跟随文档”（后者牵动宿主分类、翻译、收藏）。
3. 产品定调批次（建议 supervisor 决策）：DOM-05、DOM-11、DOM-13/14/15。
4. 机械修复批次：DOM-06/07/08/09/10/16/18/20。
5. 建立锚点守护：在 `tests/packaging/test_document_navigation.py` 增加 `#Lnnn` 越界与空行检查（本轮只读脚本已验证可行）。
6. 场景文档治理：加索引与状态标签，`requirements.md:55`、`assets/overview.md:58` 的依据改指 `domains/storage.md`。
7. 后续深度核对优先补 `docs/api/**` 与剩余 53 个节点端口。

# 迁移取证报告 02：extension 拆分与跨目录耦合

> **基准声明**：本报告以**当前工作树**为准，`HEAD = 105ae959 Return to asset library after import`。工作树存在未提交修改：`README.md`、`docs/development.md`、`js/assets/main.css`、`js/main.js`、`scripts/start_astrophoto_dev_host.ps1`；另有未跟踪目录 `.agents/features/active/`。本次未修改、移动、新建任何文件（仅本报告），未执行任何写操作命令。
>
> 目标布局（方案 B，已定）：`extension/core/ → src/plugin/`、`extension/siril/ → src/software/siril/`（内部零改动）、`extension/frontend-entry.ts → src/web/frontend-entry.ts`、`frontend/ → src/web/`、`mcp/src/astrophoto_mcp/ → src/astrophoto/mcp/`、`mcp/tests/ → tests/mcp/`、`astrophoto/ → src/astrophoto/`，`tests/`、`js/`、`locales/` 不动；`pythonpath = ["src"]`，ruff `src = ["src","tests"]`。

---

## (a) 两个目录的完整文件清单、模块 docstring 首行、行数

### extension/core/（10 个 .py，非 py 文件 0 个）

| 文件 | 行数 | docstring 首行 |
|---|---|---|
| `extension/core/__init__.py` | 1 | Built-in AstroPhoto extension. |
| `extension/core/_dependencies.py` | 25 | Shared AstroPhoto modules used by the built-in node declarations. |
| `extension/core/bundle.py` | 15 | Expose the built-in AstroPhoto nodes to the host. |
| `extension/core/nodes/__init__.py` | 1 | Built-in AstroPhoto node declarations. |
| `extension/core/nodes/aggregate.py` | 68 | Collect inputs into a single workflow-scoped folder. |
| `extension/core/nodes/collect_result.py` | 41 | Collect a connected file in the asset library. |
| `extension/core/nodes/extract_files.py` | 73 | Copy selected files into a workflow-scoped result folder. |
| `extension/core/nodes/file_source.py` | 35 | Resolve a file source into a path for downstream nodes. |
| `extension/core/nodes/folder_source.py` | 35 | Resolve a folder source into a path for downstream nodes. |
| `extension/core/nodes/registry.py` | 9 | Register the five Core node declarations in display order. |

`extension/__init__.py`（1 行，docstring：`AstroPhoto product bundles assembled by the extension entry point.`）位于**被拆分的父目录**，迁移方案 B 未给 `extension/__init__.py` 指定归宿，属**未核实项**（见第 7 节）。

### extension/siril/（93 个 .py + 12 个前端资源文件）

根层（24 个 .py）：

| 文件 | 行数 | docstring 首行 |
|---|---|---|
| `__init__.py` | 1 | Siril software and native processing bundle. |
| `_dependencies.py` | 40 | Shared AstroPhoto modules used by the bundled Siril capability. |
| `batch.py` | 162 | Execute native Siril sequences and publish verified per-frame results. |
| `bundle.py` | 82 | Siril's contributions to AstroPhoto's native host extension. |
| `cfa_extraction.py` | 65 | Run Siril CFA extraction and publish complete signal sets for successful frames. |
| `cli.py` | 132 | Verify and execute the configured Siril CLI with bounded process ownership. |
| `command_presentation.py` | 366 | Bilingual command names and introductions, grouped by their primary Siril operation. |
| `command_table.py` | 212 | Public Siril CLI command metadata from the official 1.4.5 command table. |
| `commands.py` | 163 | AstroPhoto node and execution contracts for the versioned Siril command table. |
| `frame_identity.py` | 110 | Verified identities for CFA position planes carried between folder nodes. |
| `memory_preview.py` | 332 | Run AutoStretch and obtain display pixels before saving the candidate FITS. |
| `node.py` | 28 | Shared AstroPhoto V3 adapter for Siril business nodes. |
| `node_definition.py` | 19 | Business node metadata used by the host, catalogue and locale generator. |
| `preview_routes.py` | 208 | Transport for Siril preview preparation, status and image reads. |
| `preview_worker.py` | 136 | Internal AutoStretch worker launched inside Siril's Python environment. |
| `previews.py` | 1060 | Cancellable previews over the active cache. |
| `process_tree.py` | 199 | Run a CLI in an isolated process tree and reap it on interruption. |
| `processing.py` | 557 | Shared Siril script runner and single-frame FITS processing. |
| `publication.py` | 52 | Siril operation directories and verified, workspace-local output staging. |
| `registry.py` | 93 | Explicit allowlist of AstroPhoto's public Siril business nodes. |
| `resident_preview.py` | 150 | Own the native Siril command stream used by Windows AutoStretch previews. |
| `routes.py` | 117 | Siril capability HTTP routes with shared request authorization. |
| `schemas.py` | 170 | Wire contracts for Siril software and preview requests. |
| `session.py` | 367 | Run the official scriptable command nodes over staged local paths. |
| `software.py` | 155 | Discover, validate and persist the configured Siril executable. |
| `stretch_common.py` | 102 | Shared Siril GHT-family command validation and native execution. |

`nodes/`（1 + 61 = 62 个 .py）。格式：`文件 | 行数 | docstring 首行`。

| 文件 | 行 | docstring 首行 |
|---|---|---|
| `nodes/__init__.py` | 1 | Siril ComfyUI node implementations registered by the bundle. |
| `nodes/arithmetic.py` | 145 | Apply Siril's image and scalar arithmetic to one FITS image. |
| `nodes/asinh.py` | 109 | Apply Siril's arcsinh stretch to a single image. |
| `nodes/auto_ghs.py` | 133 | Siril automatic generalized hyperbolic stretch for a single image. |
| `nodes/autostretch.py` | 204 | Siril business node for autostretch. |
| `nodes/background.py` | 110 | Remove background gradients from one image or a native Siril sequence. |
| `nodes/background_statistics.py` | 93 | Measure Siril's per-channel background level and noise. |
| `nodes/bad_pixels.py` | 181 | Siril business node for bad pixel repair. |
| `nodes/banding.py` | 114 | Remove horizontal or vertical banding from one image or a native sequence. |
| `nodes/binning.py` | 83 | Siril business node for binxy. |
| `nodes/calibration.py` | 263 | Siril business node for calibration. |
| `nodes/ccm.py` | 154 | Apply a user-supplied colour conversion matrix to RGB FITS images. |
| `nodes/center_of_gravity.py` | 82 | Measure the thresholded bright-region center using Siril's cdg command. |
| `nodes/clahe.py` | 78 | Enhance local image contrast using Siril's CLAHE operation. |
| `nodes/color_split.py` | 117 | Split one RGB image into three color-model components. |
| `nodes/cropping.py` | 140 | Execute Siril geometry against the same FITS inputs used by the crop editor. |
| `nodes/denoise.py` | 113 | Siril NL-Bayes denoising of a single FITS image. |
| `nodes/edge_preserving.py` | 131 | Siril edge-preserving bilateral and guided filters. |
| `nodes/entropy.py` | 85 | Measure full-image entropy using Siril's histogram calculation. |
| `nodes/extract_green.py` | 77 | Extract green signal from a Bayer CFA image or native sequence. |
| `nodes/extract_ha.py` | 102 | Extract H-alpha signal from Bayer CFA frames. |
| `nodes/extract_haoiii.py` | 92 | Extract paired H-alpha and O III signals from Bayer images. |
| `nodes/flat.py` | 58 | Equalize CFA channels in a single flat. |
| `nodes/flip.py` | 84 | Flip one image using Siril without changing the source file. |
| `nodes/fourier.py` | 173 | Forward and inverse Siril Fourier transforms for a single image. |
| `nodes/gaussian_blur.py` | 70 | Apply Siril's Gaussian blur to a single image. |
| `nodes/ght.py` | 117 | Generalized hyperbolic stretch for a single image or native sequence. |
| `nodes/green_reduction.py` | 103 | Reduce green cast in an RGB image using Siril SCNR. |
| `nodes/icc.py` | 181 | Apply ICC profile operations to one RGB FITS image. |
| `nodes/image_export.py` | 203 | Export one FITS image to a durable ComfyUI output file. |
| `nodes/invert.py` | 61 | Invert pixel values of a single FITS image using Siril. |
| `nodes/light_curve.py` | 392 | Differential light curves from timestamped, registered image frames. |
| `nodes/linear_matching.py` | 95 | Match a single image to an aligned reference using Siril linear regression. |
| `nodes/linear_stretch.py` | 138 | Siril linear black-point stretch for one image or a native sequence. |
| `nodes/median_filter.py` | 78 | Apply Siril's single-image median filter. |
| `nodes/merge_cfa.py` | 248 | Reconstruct one Bayer mosaic from four position planes. |
| `nodes/midtones.py` | 160 | Siril midtones transfer for an image or a native sequence. |
| `nodes/modasinh.py` | 108 | Modified inverse-hyperbolic-sine stretch for one image or a sequence. |
| `nodes/pcc.py` | 92 | Photometric color calibration of a plate-solved RGB image. |
| `nodes/pixel_limits.py` | 65 | Limit overrange float pixels using Siril's clipping or rescaling modes. |
| `nodes/pixel_thresholds.py` | 78 | Clamp one or both pixel thresholds using Siril's ADU-based commands. |
| `nodes/platesolving.py` | 352 | Offline Siril plate solving with per-frame success evidence. |
| `nodes/psf_generation.py` | 191 | Generate a reusable Siril deconvolution point-spread function. |
| `nodes/purple_reduction.py` | 123 | Reduce purple pixels in a single RGB image using Siril's global mode. |
| `nodes/region_fill.py` | 82 | Fill an entire image or a selected rectangular region with an ADU value. |
| `nodes/registration.py` | 372 | Register a folder with Siril and publish the verified frames. |
| `nodes/replace_nonpositive.py` | 63 | Replace Siril zero or nonpositive pixels with an explicit ADU value. |
| `nodes/resampling.py` | 145 | Resize one FITS image or a folder using Siril's native sequence command. |
| `nodes/rgb_composition.py` | 100 | Compose aligned RGB and LRGB FITS images with Siril. |
| `nodes/rgradient.py` | 103 | Larson-Sekanina radial gradient around an image-space center. |
| `nodes/richardson_lucy.py` | 178 | Richardson-Lucy deconvolution with a stable, explicit PSF. |
| `nodes/rotate.py` | 99 | Rotate one image with the Siril 1.4.5 rotate command. |
| `nodes/saturation.py` | 135 | Adjust the HSL saturation of one RGB FITS image with Siril. |
| `nodes/spcc.py` | 189 | Spectrophotometric calibration using explicit Siril spectral references. |
| `nodes/split_bregman.py` | 211 | Split Bregman deconvolution for a single image or native sequence. |
| `nodes/split_cfa.py` | 142 | Split a Bayer image into four position planes. |
| `nodes/stacking.py` | 349 | Siril image stacking and publication of its optional rejection maps. |
| `nodes/star_psf_measurement.py` | 109 | Measure a selected star's fitted PSF in a single FITS image. |
| `nodes/star_separation.py` | 189 | Run configured StarNet via Siril for one image or a native sequence. |
| `nodes/synthstar.py` | 76 | Generate a synthetic star mask using Siril's automatic detection. |
| `nodes/unclip_stars.py` | 83 | Re-profile saturated stars in one image using Siril. |
| `nodes/unsharp.py` | 102 | Apply Siril's unsharp mask to one image. |
| `nodes/wavelet_adjust.py` | 125 | Adjust wavelet layers within one isolated Siril process. |
| `nodes/wavelet_extract.py` | 98 | Extract B-spline wavelet planes from a single floating-point FITS image. |
| `nodes/wcs_edit.py` | 145 | Copy or clear an existing WCS solution without modifying image pixels. |
| `nodes/wiener.py` | 172 | Wiener deconvolution using a stable PSF for native sequences. |
| `nodes/xtrans.py` | 71 | Siril business node for fix xtrans. |

前端资源（12 个，非 .py）：`siril/frontend/{api.ts, nodeLabels.ts, optionLabels.ts, index.ts, CropRegion.tsx, SingleImagePreview.tsx, SirilNodes.tsx, SirilSettings.tsx, siril.css, cropRegion.css, locales/en/siril.json, locales/zh/siril.json}`（`find extension/siril -type f -not -name "*.py" -not -path "*__pycache__*"`）。按方案 B「内部零改动」，`src/software/siril/frontend/` 原样随行。

---

## (b) 两个 `_dependencies.py` 的完整内容

### `extension/core/_dependencies.py`（25 行，全文）

```python
"""Shared AstroPhoto modules used by the built-in node declarations.

The package is loaded either as ``<host package>.extension.core`` inside ComfyUI
or as top-level ``extension.core`` by scripts and registration tests. This module
is the only place that resolves the two package roots.
"""

if __package__ == "extension.core":
    from astrophoto.host.node_import import import_source
    from astrophoto.workflow.execution.extract_failures import extract_failure_for_host, extract_stage
    from astrophoto.workflow.execution.inputs import collect_files, extract_files, resolve_file, resolve_folder, result_scope
    from astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output, Port, core_failure_for_host
    from astrophoto.workflow.preview.definition import Inspector, Preview
else:
    from ...astrophoto.host.node_import import import_source
    from ...astrophoto.workflow.execution.extract_failures import extract_failure_for_host, extract_stage
    from ...astrophoto.workflow.execution.inputs import collect_files, extract_files, resolve_file, resolve_folder, result_scope
    from ...astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output, Port, core_failure_for_host
    from ...astrophoto.workflow.preview.definition import Inspector, Preview

__all__ = [
    "Input", "Inspector", "LocalizedText", "NodeDefinition", "Output", "Port", "Preview",
    "collect_files", "extract_files", "import_source", "resolve_file", "resolve_folder", "result_scope",
    "core_failure_for_host", "extract_failure_for_host", "extract_stage",
]
```

### `extension/siril/_dependencies.py`（40 行，全文）

```python
"""Shared AstroPhoto modules used by the bundled Siril capability.

The bundle is loaded either as ``<host package>.extension.siril`` inside
ComfyUI or as top-level ``extension.siril`` by the isolated bundle tests.
This module is the only place that resolves the two package roots, and it
never supports publishing Siril as a separate package.
"""

if __package__ == "extension.siril":
    from astrophoto.api import contract
    from astrophoto.system import runlog
    from astrophoto.assets import fits
    from astrophoto.assets.library import locations
    from astrophoto.core import config, errors
    from astrophoto.core.errors import FailureEvidence
    from astrophoto.host.bundles import StorageHooks
    from astrophoto.host.integration import ExtensionLifecycle
    from astrophoto.storage import config as storage_config
    from astrophoto.storage import manager, paths
    from astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output
    from astrophoto.workflow.preview.stretch import DisplayStretch, render_preview_png
else:
    from ...astrophoto.api import contract
    from ...astrophoto.system import runlog
    from ...astrophoto.assets import fits
    from ...astrophoto.assets.library import locations
    from ...astrophoto.core import config, errors
    from ...astrophoto.core.errors import FailureEvidence
    from ...astrophoto.host.bundles import StorageHooks
    from ...astrophoto.host.integration import ExtensionLifecycle
    from ...astrophoto.storage import config as storage_config
    from ...astrophoto.storage import manager, paths
    from ...astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output
    from ...astrophoto.workflow.preview.stretch import DisplayStretch, render_preview_png
```

`__all__` 为 `extension/siril/_dependencies.py:36-40`：

```python
__all__ = [
    "DisplayStretch", "FailureEvidence", "ExtensionLifecycle", "Input", "LocalizedText", "NodeDefinition", "Output", "StorageHooks",
    "config", "contract", "errors", "fits", "locations", "manager", "paths", "render_preview_png",
    "runlog", "storage_config",
]
```

- `core/_dependencies.py` 位于包 `extension.core`，`else` 分支的 `...astrophoto` = `extension.core` 上跳 3 层回到**仓库根**（`extension/core/_dependencies.py:15-19`）。
- `siril/_dependencies.py` 位于包 `extension.siril`，`else` 分支的 `...astrophoto` = 上跳 3 层，即 `.`=siril、`..`=extension、`...`=仓库根（`extension/siril/_dependencies.py:22-34`）。
- 迁移后 `src/plugin/_dependencies.py` 若以 `plugin` 为顶层包名导入，`...` 已超出顶层包；只有以 `src.plugin` / `src.software.siril` 形式导入时才成立。**这一点与「根 `__init__.py` 注入 `src/` 后使用绝对导入」直接冲突**，见第 7 节风险 R1。

---

## (c) 两个目录之间是否存在导入（零耦合验证）

命令与结果（均在仓库根执行）：

```console
$ rg -n "siril|Siril" extension/core -g '!__pycache__/**'
exit=1        # 无任何匹配
$ rg -n "from \.{1,4}extension|extension\.core|_CoreNode|core\.nodes|core\.bundle|from \.\. import core" extension/siril -g '!__pycache__/**'
exit=1        # 无任何匹配
$ rg -n "NODE_DEFINITIONS" extension/siril -g '!__pycache__/**' | head -3
extension/siril/commands.py:161:    from .registry import NODE_DEFINITIONS
extension/siril/commands.py:163:    return {"version": VERSION, "commands": [definition.describe() for definition in NODE_DEFINITIONS]}
extension/siril/registry.py:87:NODE_DEFINITIONS = (...)
```
补充核对（排除同名误判）：`siril` 内出现的 `astrophoto.core` 属于 **`astrophoto/` 领域包**，与 `extension/core/` 无关，出处为 `extension/siril/_dependencies.py:14-15`、`:27-28`，以及 `extension/siril/processing.py:13`、`extension/siril/previews.py:16`（均为 `from ._dependencies import config as core_config, ...`）。

**结论：`extension/core/` 与 `extension/siril/` 之间零导入，可独立拆分。** 唯一的跨目录联系在**反向的调用方侧**，不在两个目录内部：

- `extension/core/bundle.py:5` → `from ...astrophoto.host.scientific_node import ScientificNode`（依赖 `astrophoto`，非 siril）。
- `astrophoto/host/extension.py:11` → `from ...extension.core.bundle import node_types as core_node_types`（**host 直接依赖 core**，迁移时必须改）。
- `__init__.py:9` → `from .extension.siril.bundle import SirilBundle`（**入口依赖 siril**，迁移时必须改）。

`siril` 内部唯一「越界」相对导入（仍属 `astrophoto`，非 `extension.core`）：`extension/siril/nodes/autostretch.py:79` `from ....astrophoto.core.errors import StorageError`（4 层，`:79` 位于函数内懒导入）。这是「siril 内部零改动」的第二个约束点：`src.software.siril.nodes` 下 4 层相对导入可解析到 `src.astrophoto`，若顶层包名变为 `software.siril.nodes` 则越界。见 R1。

---

## (d) `astrophoto/host/extension.py` 与 `bundles.py` 的装配方式

### `astrophoto/host/bundles.py`（44 行）：只声明契约，不做装配

- `StorageHooks`（`bundles.py:17-23`）：`initialize` / `close` / `recover` 三个存储生命周期回调，`recover` 可选。
- `PreviewCapability` Protocol（`:26-30`）、`ProcessingBundle` Protocol（`:33-44`）：bundle 必须提供 `storage_hooks` 属性、`routes()`、`node_types()`、`processing_state()`，`previews` 属性「存在或缺失都必须显式」（`:34-35` 注释）。
- 全程 `TYPE_CHECKING` 导入（`:9-12`），运行时零依赖，因此 `extension/siril/_dependencies.py:16` 从 `astrophoto.host.bundles` 取 `StorageHooks` 是**纯类型依赖**。

### `astrophoto/host/extension.py`（149 行）：唯一装配点

| 环节 | 位置 | 行为 |
|---|---|---|
| 单 bundle 限制 | `extension.py:29-30` | `if len(extensions) > 1: raise ValueError("Only one processing extension is supported")`，构造函数内**立即**触发 |
| 保存 bundle | `extension.py:31-32` | `self.extensions = extensions`；`self.processing_bundle = extensions[0] if extensions else None` |
| 二次绑定 | `extension.py:34-42` | `_bind_runtime()` 用 `runtime.processing_bundle` **覆盖**构造参数，并把 `runtime` 注入所有节点类：`:38-39` 注入 core 节点（`core_node_types()`），`:40-42` 遍历 `self.extensions` 注入 bundle 节点 |
| 注入 Core 节点的时机 | `extension.py:38-39` | 每次 `_bind_runtime` 都调用 `core_node_types()`（新类实例），故 core 节点被实例化 ≥2 次（另一次在 `:56`） |
| 传入运行时 | `extension.py:59` | `bootstrap(registered, processing_bundle=self.processing_bundle, ...)` → `astrophoto/host/bootstrap.py:60-89` 写入 `Runtime.processing_bundle`（`bootstrap.py:37`） |
| 启动顺序 | `extension.py:44-120` | `on_load()`：先探测 `existing_runtime(host.routes)`（`:50-53` 为热重载短路分支），再 `bootstrap`（`:59`），再 `get_node_list()` 收集带 `preview` 的声明（`:67-71`），再注册 MCP/缓存/路由（`:87-95`、`:97`），成功后才 `runtime.mcp.start()`（`:113`） |
| 预览声明登记 | `extension.py:67-71` | 遍历 `await self.get_node_list()`，把 `astrophoto_definition.preview is not None` 的节点写入 `runtime.previews` |

**为什么 `len(extensions) > 1` 只出现在 `:29-30`**：`ProcessingBundle` 是单槽位设计——`processing_bundle`（单数）、`runtime.previews` 是扁平 dict、`extension_id` 由 bundle 自身声明（`extension/siril/bundle.py:12`）。`extension/siril/routes.py` 的路由前缀与 `astrophoto/api/routes.py:61-62` 的 `contributed_routes(..., "siril")` 也硬编码单 bundle 名。**拆分 `extension/core/` 时该限制不受影响**：core 节点走独立通道 `core_node_types()`（`extension.py:11, 38, 56, 122`），从不进入 `extensions` 元组；`__init__.py:11` 只传 `(SirilBundle(),)`。

---

## (e) 节点注册链：registry → bundle → host → 宿主 `NODE_CLASS_MAPPINGS`

**Core 五节点链路**

1. `extension/core/nodes/registry.py:3-7` 导入 5 个声明对象，`:9` `NODE_DEFINITIONS = (FILE_SOURCE, FOLDER_SOURCE, AGGREGATE, EXTRACT_FILES, COLLECT_RESULT)`。
2. `extension/core/bundle.py:9-10` `class _CoreNode(ScientificNode, io.ComfyNode)`（多继承：存储上下文 + V3 契约）；`:13-15` `node_types()` → `tuple(definition.load(base=_CoreNode) for definition in NODE_DEFINITIONS)`。
3. `astrophoto/host/extension.py:11` `from ...extension.core.bundle import node_types as core_node_types`；`:122-123` `get_node_list()` 返回 `[*core_node_types(), *(n for ext in self.extensions for n in ext.node_types())]`。
4. `__init__.py:8-11` `async def comfy_entrypoint() -> AstroPhotoExtension` → `AstroPhotoExtension(extensions=(SirilBundle(),))`；`__init__.py:5` 另有 `WEB_DIRECTORY = "./js"`。
5. 宿主侧（`C:/.../ComfyUI-0.46.0/nodes.py`）：`:2316-2320` 探测 `comfy_entrypoint` → `await entrypoint()` → `:2328` `await extension.on_load()` → `:2329` `await extension.get_node_list()` → `:2333-2339` `schema = node_cls.GET_SCHEMA()`，`NODE_CLASS_MAPPINGS[schema.node_id] = node_cls`，并写 `NODE_DISPLAY_NAME_MAPPINGS[schema.node_id]`。V1 分支在 `:2304-2314`，本项目走 V3 分支。
6. `node_id` 来源：`astrophoto/workflow/node_definition.py:195-212` 的 `load()` 动态生成 `DeclaredNode`，`define_schema()` 用 `declaration.node_id` 作为 `io.Schema.node_id`（`:202`），`:196-197` 挂 `astrophoto_preview` / `astrophoto_definition` 类属性——这是 `extension.py:69` 与 `host/extension.py:56-57` 的依据。

**Siril 节点链路（对照，结构一致但多一层 registry 包装）**

`extension/siril/bundle.py:78-82` `SirilBundle.node_types()`（静态方法，函数内 `from .registry import node_types`，`:80`）→ `extension/siril/registry.py:90-93` `@cache node_types()` → 每项 `definition.load()`（registry 直接使用默认 base）→ `extension/siril/node.py:SirilNode`。其中 `registry.py:73-84` 的 `_registered_declaration(command, declaration)` 会**重新包装**成 `NodeDefinition` 以注入 `title/description/search_aliases`（`:79-84`）。→ 汇入 `astrophoto/host/extension.py:123` 的同一个列表 → 宿主 `nodes.py:2333-2339`。

**迁移影响点（链路里唯一硬编码 `extension` 包路径的地方）**

- `astrophoto/host/extension.py:11`（core → `src.plugin.bundle` 或等价绝对导入）
- `__init__.py:9`（siril → `src.software.siril.bundle`）
- 各文件内相对导入深度：`extension/core/bundle.py:5`（`...astrophoto`）、`extension/siril/nodes/autostretch.py:79`（`....astrophoto`）、两个 `_dependencies.py`。

---

## (f) `extension/` 下 ts/vue 文件清单与被引用方

`extension/` 下**无 `.vue` 文件**（`find . -name "*.vue" -not -path "*/node_modules/*"` 的 20+ 结果全部在 `frontend/src/features/`）。`extension/` 下 TS/TSX 共 11 个（含 2 个 `.css` 合计 12 个前端资源）：

| 文件 | 行数/大小 | 被谁引用 |
|---|---|---|
| `extension/frontend-entry.ts` | Vite `build.lib.entry` | `frontend/vite.config.mts:91`（唯一入口）；文档 `docs/architecture.md:15,83`、`docs/modules/frontend.md:7,78`、`docs/development.md:15` |
| `extension/siril/frontend/index.ts` | 被 `frontend-entry.ts:3` `import { sirilBundle } from './siril/frontend'` | 另被 `frontend/tests/components/` 4 个测试以 `../../../extension/siril/frontend` 引用 |
| `extension/siril/frontend/api.ts` | — | `frontend/tests/host/sirilPreviewApi.test.ts:2`、`SirilSettings.test.ts:10`（`vi.mock`）、`ScientificNodes.test.ts:6`、`SirilChainedPreview.test.ts:4` |
| `extension/siril/frontend/CropRegion.tsx` | — | `frontend/tests/widgets/cropRegion.test.ts:2` |
| `extension/siril/frontend/SirilNodes.tsx` | — | `frontend/tests/components/ScientificNodes.test.ts:5`、`SirilChainedPreview.test.ts:3` |
| `extension/siril/frontend/SirilSettings.tsx` | — | `frontend/tests/components/SirilSettings.test.ts:5` |
| `extension/siril/frontend/SingleImagePreview.tsx` | — | 仅经 `frontend/index.ts` 间接引用（无测试直引） |
| `extension/siril/frontend/nodeLabels.ts` / `optionLabels.ts` | — | 仅经 `SirilNodes.tsx` / `index.ts` 间接引用（**未逐一核实**具体导入行） |
| `extension/siril/frontend/siril.css` / `cropRegion.css` | — | 由 `index.ts` / 组件样式导入（**未核实**具体行） |
| `extension/siril/frontend/locales/{en,zh}/siril.json` | — | `frontend/vite.config.mts:44-46,64`（i18n 构建期校验）、`frontend/tests/components/Localization.test.ts:10-11`、`SirilSettings.test.ts:6` |

构建与检查配置中的 `extension` 路径硬编码（迁移需同步的行）：

- `frontend/vite.config.mts:91` `entry: fileURLToPath(new URL('../extension/frontend-entry.ts', import.meta.url))`
- `frontend/vite.config.mts:44-46` 读取 `'../extension/siril/frontend/locales/{en,zh}'`；`:64` 错误提示文案含 `extension/siril/frontend/locales`
- `frontend/vite.config.mts:74-81` 插件 `resolve-extension-dependencies`：`importer?.includes('/extension/')` 时把 `@comfyorg/design-system/*`、`@vueuse/core`、`reka-ui` 解析到 `frontend/node_modules`——**目录改名后该判断失效**，会导致 Siril bundle UI 的依赖解析回落到宿主/重复实例
- `frontend/vite.config.mts:107-108` `outDir: '../js'`、`emptyOutDir: false`（`js/` 不动，此二行不受影响）
- `frontend/tsconfig.json:26` `include` 含 `../extension/**/*.{ts,tsx,vue}`；`:27` `exclude` 含 `../js`
- `frontend/eslint.config.mjs:7` `files: ['frontend/src/**/*.{ts,tsx,vue}', 'extension/**/*.{ts,tsx,vue}']`
- `frontend/package.json:28` `"lint": "cd .. && eslint --config frontend/eslint.config.mjs frontend/src extension --max-warnings 0"`（命令行参数里也有 `extension`）
- `frontend/scripts/check-design-tokens.mjs:5` `const roots = ['frontend/src', 'extension/siril/frontend']`
- **Playwright**：项目内**没有** `playwright.config.*`（`find . -name "playwright*"` 只命中 `reference/ComfyUI_frontend/` 与 `reference/.../playwright-e2e.md`）。Playwright 仅作为 **Vitest browser provider** 使用：`frontend/vitest.config.mts:4` `import { playwright } from '@vitest/browser-playwright'`、`:27-32` `browser.provider: playwright()`；`frontend/package.json` devDependency `playwright: 1.65.1`。**因此 Playwright 不直接引用 `extension/` 路径**，但 `frontend/vitest.config.mts:23` `server.fs.allow = [<repo root>]` 与 `:25` `include: ['tests/**/*.test.ts']` 允许测试跨目录导入 `extension/siril/frontend/*`（见上表测试行）。

Python 侧对 `extension.*` 的引用规模（迁移必改，`rg -c "extension\.(siril|core)"` 统计）：

- 生产代码 3 处：`__init__.py:9`、`astrophoto/host/extension.py:11`、两个 `_dependencies.py` 自身（各 3 行注释/导入）。
- 脚本 5 个文件：`scripts/check_node.py:10`、`scripts/api_inventory.py:20`、`scripts/node_locales.py:7-9`、`scripts/release.py:77`。
- 测试 **50 个文件**：`tests/backend/test_siril.py` 59 处为最高，其余 `tests/backend/test_siril_*.py` 各 1-7 处，另有 `tests/integration/{test_canvas_api.py:17-18, test_node_components.py:132,233,292, test_preview_result_routes.py:16, test_siril_api.py:15-17, test_api_inventory.py:27}`、`tests/nodes/{test_sources.py:16,65, test_registration.py, test_background.py, test_rgb_composition.py:39}`、`tests/packaging/{test_contents.py:111-112, test_api_inventory.py:27}`。
- `tests/packaging/test_contents.py:110-130` 断言 Registry 归档**必须包含 `extension/__init__.py`、`extension/core/**`、`extension/siril/**` 的精确文件集**；`.comfyignore:15-27` 用 `!extension/core/*.py`、`!extension/siril/*.py` 白名单控制归档内容。两处都必须随迁移重写，否则发布包与测试同时失败。
- `tests/conftest.py:100-104` 以 `astrophoto_extension_test` 为名加载**仓库根 `__init__.py`**、`submodule_search_locations=[root]`，测试里大量出现 `f"{package}.extension.core.nodes.xxx"`（`tests/integration/test_node_components.py:132` 等）——根 `__init__.py` 改为注入 `src/` 后，这些以包内相对名拼接的用例需要同步调整。

---

## 7. 风险与未核实项

**R1（阻塞级，需决策）：`extension/siril/` 的「内部零改动」与「根 `__init__.py` 注入 `src/` 后使用绝对导入」互斥。**

- 证据：`extension/siril/_dependencies.py:22-34` 的 `else` 分支依赖 3 层相对导入回到仓库根；`extension/siril/nodes/autostretch.py:79` 依赖 4 层相对导入。二者当前唯一成立的前提是模块名带 `extension.` 前缀（上跳 3/4 层正好落在仓库根）。
- 移到 `src/software/siril/` 后：若按方案 B 以 `software.siril.*` 绝对名导入，`.else` 分支的 `...astrophoto` 上跳 3 层**超出顶层包**，`autostretch.py:79` 的 `....astrophoto` 同样越界 → 导入期崩溃；若改为 `src.software.siril.*`（`src/__init__.py` 作为包根）则可零改动，但这与「注入 `src/` 后使用绝对导入」的方案描述不一致。
- 同一问题同样命中 `extension/core/_dependencies.py:15-19`（迁移到 `src/plugin/` 后上跳层数需从 3 降为 2，或改用 `src.plugin` 名）。**待确认**：`src` 是否作为真正的包根（模块名 `src.*`），还是仅作为 `sys.path` 条目（模块名 `plugin.*` / `software.*` / `astrophoto.*`）。方案 B 的「零改动」承诺取决于此，未见文档给出结论。

**R2：`extension/__init__.py` 无归宿。** 文件 docstring 为 `AstroPhoto product bundles assembled by the extension entry point.`（1 行），`tests/packaging/test_contents.py:115` 与 `.comfyignore:16` 都要求它存在；方案 B 目录表未列出其去向，也未说明拆成两份 `__init__.py` 后的语义。

**R3：`astrophoto/host/extension.py:11` 的跨层依赖方向。** `astrophoto/`（领域/宿主层）反向导入 `extension/core/`（插件层）——`host/extension.py` 是唯一 import 点。迁移后 `astrophoto` 位于 `src/astrophoto/`、core 位于 `src/plugin/`，两者同级，都是「顶层 src 子包」，导入关系本身不变，但按 `AGENTS.md` 的分层约束，这条 host→plugin 的硬依赖仍是架构债，可在同一迁移里改为由 `__init__.py` 注入 core bundle（`processing_bundle` 已有槽位，见 (d)），**但这会改变 `get_node_list()` 的构成，属超出「只迁移」的范围，需确认是否纳入本 Feature**。
**未核实**
- `extension/siril/frontend/` 中 `nodeLabels.ts`、`optionLabels.ts`、`siril.css`、`cropRegion.css`、`SingleImagePreview.tsx` 的具体被导入行未逐文件核实（未读全 `index.ts`/`SirilNodes.tsx`）；`mcp/tests → tests/mcp` 后的 pytest 收集方式（现为 `pyproject.toml:63-64` 的 `-p mcp` + `pythonpath`）不在本次取证范围。
- `docs/` 中引用 `extension/` 路径的文件共 12 个（`docs/architecture.md`、`docs/development.md`、`docs/README.md`、`docs/modules/{frontend,frontend-components,frontend-design,siril,nodes,workflow}.md`、`docs/api/inventory.json` 等），具体行号未逐一列举，`rg -n "extension/(core|siril)" docs` 可复现。
- 宿主侧 `nodes.py` 的 V3 加载行为基于 `C:/.../ComfyUI-0.46.0/nodes.py:2304-2347` 的当前副本；实际运行宿主版本未验证与库副本一致。

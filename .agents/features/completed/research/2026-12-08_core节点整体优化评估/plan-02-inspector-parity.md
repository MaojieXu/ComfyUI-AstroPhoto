# Core 节点详情窗口声明化实现策略

详情窗口不是每个节点自己拼，而是**节点声明的一环**：`Preview.files(...)` 声明里有 `inspector`，窗口就出现；声明了哪些分析项与参数项，右栏就只显示这些。借鉴 Siril 的 `Inspector` 用法，但把"填什么"从 `FileNodePreview` 挪到声明层。范围限 Core。

## 0 实施状态（2026-12-08）

窗口布局第三轮（2026-12-08）：取消最大化按钮，窗口默认以近全屏（96vw × 94vh，inset 2vh）打开；随后按用户要求**取消尺寸与分栏比例的持久化**，每次打开都是大窗口，拖拽调整仅在本次打开期间有效。窗口布局第二轮（2026-12-08）：缩放控件移入图像右下角 HUD、工具栏按钮统一为 `sm` 高度、Core 详情窗口加入并排/拉幕/单图三种视角（"处理前"取同源未拉伸渲染，按源+倍率缓存一次）。S1–S4 已实施并验证：`Inspector` 数据类与白名单校验、绑定字段 `inspector`、`X-Preview-Bitpix`、前端 `analysisRows`/`ParameterControls` 渲染表、窗口可拖拽调整与最大化/还原、尺寸与分栏比例记忆、`preview.width/height`（1:1）、刷新按钮。S5 已完成（位深响应头）。S6 的自动化部分已通过，真机目视待用户确认。

## 1 目标与不变量

- 目标：详情窗口的内容由声明决定（分析项、参数项、是否出现），前端只提供已知组件的渲染表。
- 不变量：`Inspector` 的布局、样式、快捷键、窄屏行为不变；Siril 与裁剪节点的调用方式不变；节点执行与缓存语义不变。
- 不做：前后对比（Core 已取消线性对比）、自由表单引擎、编辑画布（`imageEditor` 仍只给裁剪节点）。

## 2 现状

- `Inspector`（`frontend/src/node_components/preview/Inspector.tsx`）已具备完整能力：对比模式、缩放/平移、1:1 像素（`preview.width/height` → `--ap-native-width/height`）、右栏"图像分析"（硬编码占位）、右栏"节点参数"（`parameters` 插槽）、`details`、`status`、`onRefresh`、`onReset`。
- Siril 通过 `parameters` 传入参数表单；Core 在 `FileNodePreview.tsx:231` 硬编码调用，只传 `title/singleImage/preview.after/status/onClose`。
- 结论：能力齐备，缺的是**声明与绑定**，以及把硬编码的调用改成按声明渲染。

## 3 声明形态

```python
# extension/core/nodes/file_source.py
preview=Preview.files(
    "source", port="file_path", cache_input="source",
    inspector=Inspector(
        analysis=("size", "channels", "bitpix", "stretch", "factor"),
        parameters=("stretch_mode", "linked"),
    ),
),
```

- `inspector=None`（默认）→ 卡片上**没有**详情按钮，也就没有详情窗口。
- `analysis` / `parameters` 是**关闭的白名单**，不是自由 schema：

| 分析项 | 值来源 |
| --- | --- |
| `source` | 当前选中文件的名称/短路径 |
| `size` | 预览响应头 `X-Preview-Width/Height` |
| `channels` | 响应头 `X-Preview-Channels` |
| `bitpix` | 新增响应头 `X-Preview-Bitpix` |
| `stretch` | 节点的 `astrophoto_preview_stretch_mode` |
| `factor` | 节点属性 `astrophoto_preview_factor`，未设置时回退全局设置 `defaultPreviewFactor` |

| 参数项 | 绑定 | 控件 |
| --- | --- | --- |
| `stretch_mode` | `node.properties.astrophoto_preview_stretch_mode` | 三个互斥按钮（复用现有档位） |
| `linked` | `node.properties.astrophoto_preview_linked` | 开关（仅三通道图可用） |
| `factor` | `node.properties.astrophoto_preview_factor` | 下拉：原图 / 1/2 / 1/4 / 1/8 / 1/16；未设置时用全局设置 |

### 3.1 参数与卡片共享

参数只有一份状态、一份渲染：

- **状态**：卡片与详情窗口都由 `FileNodePreview` 的同一个 setup 闭包渲染，`stretchMode` / `linked` 两个 `ref` 就是唯一状态，写回 `node.properties` 交给工作流保存。不新增第二份状态，也不为弹窗单独做快照。
- **渲染**：抽出 `frontend/src/node_components/preview/previewParameters.tsx` 的 `ParameterControls({ kinds, state, readonly })`，按声明里的 `parameters` 列表渲染。卡片工具栏与详情窗口右栏都渲染它，改任一处另一处立即同步（同一 `ref`）。
- **声明**：`parameters` 列表同时决定"卡片上显示哪些控件"和"弹窗里显示哪些控件"，只写一次；不再各写一套。

`NodePreview` 现有 `stretchMode` / `displayLinked` 等 props 保留给 Siril 使用；`mode: "files"` 的卡片改为渲染 `ParameterControls`，避免同一控件有两套实现。外观不变（同一行、同样的三档按钮与开关）。

## 4 声明校验

在 `astrophoto/workflow/preview/definition.py` 定义两个常量集合与 `Inspector` 数据类，`__post_init__` 校验未知项直接抛错：

```python
INSPECTOR_ANALYSIS = frozenset({"source", "size", "channels", "bitpix", "stretch", "factor"})
INSPECTOR_PARAMETERS = frozenset({"stretch_mode", "linked"})
```

好处：拼错在导入期失败（与现有 `NodeDefinition.__post_init__` 校验 `Preview.port` 存在同一层），而不是界面上静默少一块。

## 5 绑定契约

`GET /node-components/widgets` 的 `FileNodeWidget` 增加字段：

```python
class InspectorBinding(OutputModel):
    analysis: list[str]
    parameters: list[str]

class FileNodeWidget(OutputModel):
    ...                      # 现有字段不变
    inspector: InspectorBinding | None
```

`get_node_widgets` 直接把声明的元组序列化。旧工作流不含该字段，前端按"无 inspector → 不显示按钮"处理。

## 6 前端

### 6.1 渲染表

`frontend/src/node_components/preview/inspectorSections.tsx`（新，只放分析项）：

```ts
export function analysisRows(kinds, context): { label: string; value: string }[]
```

`frontend/src/node_components/preview/previewParameters.tsx`（新，卡片与弹窗共用）：

```ts
export type ParametersState = {
    stretchMode: Ref<StretchMode>; linked: Ref<boolean>;
    setStretchMode: (mode: StretchMode) => void; setLinked: (linked: boolean) => void;
    readonly: boolean;
};
export const ParameterControls: Component<{ kinds: string[]; state: ParametersState }>;
```

- `context` = `{ metadata, sourceLabel, stretchMode, linked, factor }`，只读；
- 未知 kind 直接 `throw`（声明已在后端校验，前端抛错说明两端表不一致）；
- 每个 kind 对应一个固定渲染，不做通用表单。

### 6.2 `FileNodePreview`

- 构造一次 `state`（`stretchMode` / `linked` / 两个 setter / `readonly`），卡片工具栏与详情窗口共用同一个对象；
- 卡片：用 `ParameterControls` 渲染 `config.parameters`，替代原来交给 `NodePreview` 的 `stretchMode` / `displayLinked`；
- 弹窗：`config.inspector === null` → 不渲染详情按钮，`openInspector` 不可达；有声明时用 `analysisRows` 构造 `analysis`、用同一个 `ParameterControls` 构造 `parameters`，并把 `preview.width/height` 一并传入（修复 1:1）；
- `refreshLabel` / `refreshDisabled` / `onRefresh` 一并接上（属于窗口能力，不受声明影响）。

### 6.3 `Inspector`

只加一个可选插槽：

```ts
analysis?: VNodeChild;   // 不传时仍显示 t('nodePreview.analysisEmpty')
```

不传就是今天的表现，Siril 零改动。

## 7 后端（可选步骤）

`X-Preview-Bitpix`：`display_cached` 已有 `frame.info.bitpix`，在 `_png_response` 加一个响应头；同步 `docs/api/http/contracts.md` 与 `fitsPreview.ts` 的解析与校验。没有它时分析区不显示"位深"一项（声明里去掉该 kind 即可，不需要改前端）。

## 8 文案

新增：`nodePreview.size`、`nodePreview.channels`、`nodePreview.bitpix`、`nodePreview.factor`、`nodePreview.source`。
已有可直接复用：`analysis`、`parameters`、`readonly`、`status`、`stretchModes.*`、`linkChannels`、`previewResolution`。

## 9 测试

| 层 | 用例 |
| --- | --- |
| 声明 | 未知 `analysis`/`parameters` 项在构造时抛 `ValueError` |
| 绑定 | `/node-components/widgets` 返回 `inspector` 结构；未声明时为 `null` |
| 组件 | 无 `inspector` → 无详情按钮；有声明 → 按钮存在，右栏按声明项渲染 |
| 组件 | 改参数档位 → 写 `node.properties` 并触发一次带新 `display_stretch_mode` 的请求 |
| 组件 | 卡片改档位 → 弹窗内按钮立即呈现选中；弹窗改档位 → 卡片按钮立即同步，且只发一次请求 |
| 只读 | 画布只读时参数控件禁用且不写属性 |
| 回归 | `ScientificNodes.test.ts`（Siril 窗口不变）、`InspectorLayout.test.ts`、前端全量、typecheck、lint |
| 真机 | 打开大图 → 右栏按声明显示 → 改拉伸主视图更新 → 100% 为 1:1 → Esc 关闭焦点回按钮 |

## 10 分步实施

| 步骤 | 内容 | 验收 |
| --- | --- | --- |
| S1 | `Inspector` 数据类 + 白名单校验 + `Preview.files(inspector=...)` | 声明校验用例通过；现有节点不传时行为不变 |
| S2 | 绑定字段 `inspector` + `get_node_widgets` 输出 | 接口返回结构正确；`tests/backend` 与接口用例通过 |
| S3 | 前端 `analysisRows` + `ParameterControls` + `Inspector.analysis` 插槽 + `FileNodePreview` 按声明渲染 | 无声明无按钮；有声明右栏正确；1:1 修复 |
| S4 | 卡片工具栏改用 `ParameterControls`，与弹窗共享同一状态；只读保护 | 两处双向同步，同一时刻只有一个请求 |
| S5 | （可选）`X-Preview-Bitpix` + 契约文档 + 解析 | 分析区出现位深 |
| S6 | 测试与真机验收 | 第 9 节全部通过，用户目视确认 |

## 11 与其它声明化工作的关系

同一族的工作还有两项（见 report-01 的 F2、F3）：`action="copy"` 隐式决定运行按钮、注入模块靠输入类型挂载。三者共用同一条原则——**节点声明决定界面上有什么**。本策略只做详情窗口这一块，`action` 与注入模块的声明化仍待单独确认，避免一次改动横跨三个机制。

## 12 风险

| 风险 | 对策 |
| --- | --- |
| 白名单僵化，新节点需要新分析项 | 新增一项 = 后端白名单 + 前端渲染表各加一处，属于有意成本，避免任意表单 |
| 两端的 kind 表不一致 | 后端构造期校验 + 前端未知 kind 抛错 + 一条跨端一致性测试（解析后端常量与前端表对比） |
| 弹窗内改参数触发连续请求 | 复用 `renderedKey` 去抖与 `AbortController`，刷新按钮取数中禁用 |
| 未声明导致旧工作流节点"少了一个按钮" | 现有 5 个 Core 节点在 S1 一次性补上声明，行为与今天一致 |
| 卡片工具栏改渲染路径导致外观偏差 | 复用同一按钮组件与同一行布局；用现有 `CoreFilePreview.test.ts` 的 DOM 断言与真机截图对照 |

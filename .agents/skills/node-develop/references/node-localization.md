# 节点双语开发

## 1. 先盘点用户能看到的文字

从实际注册的节点和它拥有的界面出发。新增节点时逐项核对，修改节点时找齐变更涉及的显示位置。用下表标出已覆盖、缺翻译、无专用文案或需要真实宿主确认的项目。

| 显示位置 | 核对内容 |
| --- | --- |
| 节点目录、收藏、搜索及详情 | 分类、标题、描述、搜索别名、输入输出名称。目录详情和节点标题悬停都要能读到描述。节点改名时检查现用名称是否可搜。 |
| 画布端口 | 静态和动态输入输出的名称、独立 tooltip、不可用或互斥状态。检查初次创建、连线变化、保存后重开及切换语言。 |
| 参数控件 | 参数名称、单位、helper、占位、当前选项和候选项、开关及禁用原因。已有英文 helper 要配相应中文。写法见[参数 helper 规范与示例](node-plan.md#参数-helper-规范与示例)。 |
| 自定义控件、缩略图与大图 | 按钮、控件名称、无障碍标签、预览工具、参数区域、加载、空状态、无输入、重置及错误。画布和大图复用同一组参数说明和选项文案。 |
| 执行反馈 | 验证失败、执行失败、进度、部分成功和警告。分别检查控件提示、项目通知和宿主诊断。 |

节点 ID、端口键、类型标识、命令参数和序列化值保持稳定。用户文件名、软件名及必要的专业缩写按原值显示。中英文文案应表达同一用途、操作条件和结果。

## 2. 按渲染入口写入现有资源

| 文案归属 | 源文件与写法 |
| --- | --- |
| ComfyUI 静态节点定义 | V3 Schema 提供英文名称、描述及 `tooltip`。中文按节点 ID 写入 [nodeDefs.json](../../../../locales/zh/nodeDefs.json)，输入按输入 ID，输出按槽索引。分类按[分组管理](development-workflow.md#节点分组管理)登记。 |
| Siril 节点定义 | 英文仍来自 Schema。中文维护在业务模块的 `DEFINITION.locale`，用 `uv run python -m scripts.siril_locales` 同步生成资源。直接维护的非 Siril 条目保留在节点翻译文件。 |
| AstroPhoto 节点目录和自定义控件 | 目录通过 [nodeDefinitions.ts](../../../../frontend/src/i18n/nodeDefinitions.ts) 复用节点翻译。控件、通知和空状态复用[前端 i18n 入口](../../../../frontend/src/i18n/index.ts)及对应业务包的中英文资源。新增和修改文案时同时维护两个语言版本。 |
| 参数选项和预览 | 宿主下拉使用选项显示标签，实际提交值仍取 Schema。Siril 的原生下拉 `getOptionLabel` 与大图参数区使用同一[选项文案入口](../../../../extension/siril/frontend/optionLabels.ts)。预览参数名和 helper 从 Schema 及节点翻译读取。 |
| 执行失败 | 项目使用已有错误码的译文或当前语言的失败摘要。缺译时显示本地化通用提示。宿主异常详情及 Siril 原始日志保留用于诊断。 |

**端口显示名和 tooltip 分别处理。** 公开输出在 Schema 提供英文 `tooltip`，并为对应输出槽提供中文 `tooltip`。当前宿主缺少输出提示时会生成英文 `Output: ...`。静态输入在无专用说明时可用宿主默认悬停。新增动态端口时先核对实际槽键和渲染字段。以[汇集文件](../../../../frontend/src/features/nodes/sources/fitsSource.tsx)为例，Autogrow 实际键是 `files.file0` 和 `folders.folder0`，画布名称和默认悬停分别依赖 `label` 和 `localized_name`。应覆盖新增、恢复及语言更新，保持键和索引稳定。

## 3. 两个完整节点示例

### 导入文件 `AstroPhotoFileSource`

普通宿主节点加自定义控件。照此路径可从节点目录追到画布、控件和执行反馈。

1. **节点定义。** [scientific.py](../../../../nodes/scientific.py) 的 `AstroPhotoFileSource` 声明英文名称、描述、输入名称和输出文案。共用 `PathSourceNode.define_schema()` 将端口提示传给宿主。
2. **节点翻译。** [nodeDefs.json](../../../../locales/zh/nodeDefs.json) 的同名条目直接维护中文标题、描述、`inputs.source.name` 及 `outputs["0"].name/tooltip`。中文目录详情从同一资源取得描述，分类使用 `Data Input` 对应的中文标签。
3. **自定义控件。** [fitsSource.tsx](../../../../frontend/src/features/nodes/sources/fitsSource.tsx) 将 `ASTRO_FILE_SOURCE` 绑定到文件选择器。沿用 [英文资源](../../../../frontend/src/i18n/locales/en/sidebar.json)和[中文资源](../../../../frontend/src/i18n/locales/zh/sidebar.json)中的 `fits.fileAsset`、`fits.filePath`、`fits.browseFile`，同时检查加载、素材不可用、浏览失败和重试。
4. **反馈与验收。** 用同一节点分别核对两种语言下的目录描述、按钮、输出名称与悬停。文件不存在及不可读时检查控件可见反馈或项目失败通知，并确认输出仍为所选文件的路径。

### 旋转图像 `AstroPhotoSiril_rotate`

Siril 业务节点加画布原生参数与大图调参。照此路径可检查两处参数文案是否一致。

1. **节点定义与生成。** [rotate.py](../../../../extension/siril/nodes/rotate.py) 的 V3 Schema 提供英文标题、描述、输入输出、角度、画布扩展、插值和范围限制及其说明。相同业务模块的 `DEFINITION.locale` 提供中文标题、描述、端口及参数 helper，运行生成脚本同步。
2. **选项显示。** [SirilNodes.tsx](../../../../extension/siril/frontend/SirilNodes.tsx) 在原生下拉设置 `getOptionLabel`。[optionLabels.ts](../../../../extension/siril/frontend/optionLabels.ts) 从 Siril 两种语言资源读取选项文案。比如实际值 `nearest` 在英文显示 `Nearest neighbor`，中文显示“最近邻”。
3. **大图参数和反馈。** [SingleImagePreview.tsx](../../../../extension/siril/frontend/SingleImagePreview.tsx) 复用该选项文案，并通过 `nodeInputLabel()` 和 `nodeInputTooltip()` 读取标签与 helper。检查画布和大图显示是否一致、重置后选项是否仍匹配，以及无输入、生成中和预览失败时的语言。
4. **验收。** 在两种语言下用同一份工作流核对目录、静态端口和输出 tooltip。分别从画布与大图选择“最近邻”，切换语言和恢复工作流后验证仍提交 `nearest`。核对范围限制的提示及失败通知。

## 4. 最小验证与交付

- Siril 文案变更运行 `uv run python -m scripts.siril_locales --check`。节点定义变更可用 `uv run pytest tests/nodes/test_registration.py -k bilingual` 核对描述和输出提示。前端改动运行 `pnpm -C frontend typecheck`，再选择受影响的现有组件测试。
- 核对实际宿主加载内容。Python Schema 改动按[开发与验证](../../../../docs/development/setup-and-testing.md)重启目标实例后，分别确认 `/object_info` 的元数据和 `/api/i18n` 的中文资源。前端文案同时确认监听产物更新和页面刷新条件。
- 在 Feature 中分别记录源码或模拟测试、真实宿主接口检查、用户界面验收。接口能返回翻译时，画布悬停、语言切换、动态端口恢复和禁用提示仍按本轮实际覆盖范围记录。

# 前端组件选择与官方源码复用

[组件选型](#组件复用顺序) · [实现索引](#标准实现索引) · [节点组件](#节点组件开发指南)

[文件归属](architecture.md#feature-内部结构) · [交互标准](design.md) · [共享状态](runtime.md#工作台与共享状态)

## 设置导航

SettingsPage 提供性能管理、图像预览、存储管理、软件管理与 AI 连接五个入口。EnvironmentPage 按当前分区组合 ResourceDetailHeader、FormLayout、SettingGroup、FormItem 和 FormActions。修改后显示保存与取消，恢复默认只重置本页可编辑草稿。返回或关闭时由 Sidebar 确认未保存修改。外部管理的启动项锁定。正文独立滚动。

性能页用 UsageMeter 展示当前内存与 CPU，内存统一按 GiB 与生效上限对照，未保存草稿不影响读数。系统预留及导入参数放在高级设置。图像预览按素材库和工作流分组，关闭悬停时隐藏延迟。启动库在存储管理的高级设置中，当前目录支持复制和打开，切换前确认。AI 连接复用 McpConnectionPanel，高级设置管理 MCP 端口。

预览偏好随 runtimeStatus 到达，保存后按 revision 更新当前实例。关闭悬停仍允许素材详情预览。设备和分组卡片不沿用此开关。

## 表单字段说明

- 需要解释含义、单位、生效时机或禁用原因时，给公共 `FormItem` 传可选的本地化 `tooltip`。沿用 ComfyUI 的 `SettingItem → FormItem` 方式，在名称后紧邻显示 `pi pi-info-circle`，不传时不占位。分组标题的 actions 插槽只放实际操作。
- 普通字段直接使用 [FormItem](../../src/frontend/src/shared/components/FormItem.vue)。原生 legend、文件清单等无法套用表单行的地方，在文字旁放同一个 [FieldHelp](../../src/frontend/src/shared/components/FieldHelp.vue)，传入本地化 label、text。按钮放在 label 外面，避免点击帮助切换选项。名称与控件区分，例如「Gain 说明」。
- FieldHelp 使用 shared/ui 导出的官方 Tooltip、TooltipTrigger、TooltipContent 和侧栏已有的 TooltipProvider。按钮不提交，支持悬停、键盘聚焦和点击。提示打开时先用 Esc 关闭说明，保留当前页面和草稿。
- 拍摄数值由 AssetCaptureNumber 统一处理。录入直接输入并在数值旁显示单位，筛选保留帮助说明。校正状态由 AssetCalibrationField 说明，只有导入提供默认选项。历史设备使用 AssetHistorySwitch，停用设备的判定仍归现有业务流程。
- 只对容易误解的字段增加说明。名称、备注等自解释项保持简洁。文件取舍、批量影响、数据丢失、不可逆操作与错误继续直接展示。长格式清单保留展开入口。
- 每条提示只解释当前字段。校验错误和必须立即看到的反馈保留在字段下方。获准浏览器专项时再按多宽度检查名称至图标间距、控件对齐和实际提示内容。

## 组件复用顺序

1. 先从下表选用户认可的正式页面。复用其公共控件与交互，明确不能照搬的业务差异。用户要求官方一致时以指定基准为准。
   - **控件与组合**：核对按钮、输入、选择器、表单组、文件行、操作菜单及公共状态的消费者。可直接使用时不包一层同义组件。
   - **页面布局**：核对标题、主次区域、唯一正文滚动、操作栏、密度与窄栏换行。同一按钮库不能证明页面已对齐。
   - **操作路径**：从进入到完成、失败、返回，逐个对照默认动作、焦点、草稿、复核和确认。设备表单可作为资料编辑参照，导入仍须保留清单、部分失败及原键核账。例外按[产品原则](../product.md#默认展示与确认)说明原因。
2. 缺口先核对 ComfyUI 同类源码、实际布局和公开能力，再查看[统一导出](../../src/frontend/src/shared/ui/index.ts)与[组合组件](../../src/frontend/src/shared/components/)。避免把预览页的示例数据带入正式模块。
3. 缺少控件时核对 Design System 包的公开导出、属性、事件和插槽。需要时从 `@/shared/ui` 统一导出，避免为每个基础控件增加一层转发组件。
4. 宿主只有内部实现且需要一致的界面与交互时，按下方规范直接复用相应源码，解除私有 Store、路由和内部别名依赖。不得在运行或构建时导入本地参考仓库。
5. 官方组件的公开参数和插槽无法满足可访问性、键盘操作或业务要求时，可用已有 Reka UI 原语做最小组合。保留宿主交互与视觉，不通过修改第三方私有 DOM 补属性。只有业务差异明确时才自行实现，并说明要保留的行为和验证方式。

核对参考仓同类实现、当前安装包的公开导出及类型声明，再以目标宿主实际行为验证。版本差异只作为排查线索。选型时同时核对键盘操作、焦点、禁用、空值、异步更新和中英文显示。例如单选框支持整体禁用，不代表可以禁用某个选项。不要用仅改变外观的样式代替行为限制。

## 页面复用矩阵

统一多个页面时，在现有方案里按消费者对照以下维度。只列有差异的结论、实际入口及最小反例，不为每个页面复制本表。局部改动只核对受影响项。

| 维度 | 先查什么 | 不能遗漏的差异 |
| --- | --- | --- |
| 容器 | FormLayout、正文宽度和滚动归属 | 内嵌快速创建保留父草稿与滚动位置 |
| 标题 | ResourceDetailHeader、返回、初始焦点 | 忙碌时是否允许离开 |
| 分组 | SettingGroup、分隔与 DisclosureRow | 只读详情与可编辑表单的分列条件 |
| 字段 | FormItem、控件和输入事件 | 清空、0、禁用、标签与错误关联 |
| 操作栏 | FormActions、主次动作与吸底 | 向导返回、取消和原生提交分别验证 |
| 响应式 | [分组宽度](design.md#侧栏响应式表单)、换行、长文本 | 窄栏与宽栏都看实际边界和焦点 |
| 业务控件 | 同一业务已有数值、校正或设备选择器 | 仅导入有默认态，历史设备可能需逐项禁用 |
| 操作反馈 | [反馈渠道](design.md#工作台通知与操作反馈)、失败恢复、保存后回读 | 请求未确认不得直接重发 |

共同缺口先在最小共享范围解决，再迁移实际消费者。仅素材使用的控件留在素材模块。业务动作与数据归属各自保留。没有当前消费者或已有组合足够时不增加公共接口。

## 标准实现索引

| 用户动作 | 先看哪条正式路径 | 复用边界 |
|---|---|---|
| 浏览与排序 | [设备目录](../../src/frontend/src/features/equipment/components/EquipmentTree.vue)、[素材入口](../../src/frontend/src/features/assets/components/AssetLibrary.vue) | ResourceToolbar、ResourceSortMenu、TreeExplorerV2。业务负责数据、顺序与能力 |
| 多条件筛选 | [素材筛选](../../src/frontend/src/features/assets/components/AssetFilterMenu.vue)、[设备筛选](../../src/frontend/src/features/equipment/components/EquipmentFilterMenu.vue) | ResourceFilterMenu、ResourceFilterTags；日期与设备搜索放业务插槽 |
| 悬停与键盘摘要 | [设备卡](../../src/frontend/src/features/equipment/components/EquipmentPreviewCard.vue)、[素材卡](../../src/frontend/src/features/assets/components/AssetPreviewCard.vue) | ResourcePreview 管定位，卡片消费已加载数据 |
| 读详情、查看关联 | [设备详情](../../src/frontend/src/features/equipment/components/DeviceDetails.vue)、[素材详情](../../src/frontend/src/features/assets/components/AssetDetails.vue) | 公共标题、字段、分组。导航历史归页面 |
| 编辑与冲突 | [素材状态](../../src/frontend/src/features/assets/composables/useAssetLibrary.ts) | useDraftGuard、useRuntimeSync；保留起点身份和版本 |
| 导入与任务 | [导入页面](../../src/frontend/src/features/assets/components/AssetImportPage.vue)、[任务栏](../../src/frontend/src/features/tasks/TaskBar.vue) | 复用检查和回读流程，复制与追加的业务条件分开 |
| 单帧与未知结果 | [文件清单](../../src/frontend/src/features/assets/components/AssetFileList.vue)、[文件回执](../../src/frontend/src/features/assets/composables/useAssetFileReceipts.ts) | 区分行、父资源、文件身份与操作键 |

## 官方源码复用与适配

1. **限定范围。** 优先使用宿主公开能力和 Design System。需要复制源码时，定位实际使用的官方组件及其依赖，只引入业务所需部分。模块专属文件放在 `features/<模块>/components/comfyui/`，保留上游文件名和相邻样式。出现跨模块复用后再评估提升到 `shared/`。
2. **可追溯。** 记录上游仓库、提交、原始路径、许可证和本地修改范围。保留原有许可声明。官方包已公开导出等价实现时，优先从统一入口复用，例如树行样式及缩进。原样文件可集中记录来源，适配文件注明修改日期与用途。升级时对照记录的提交查看差异，保留必要的本地改动。
3. **最小适配。** 保留官方模板、图标、缩进、焦点和事件语义。公共控件通过 `@/shared/ui` 导入，宿主 API 通过 `host/` 接入。移除与当前业务无关的宿主专属分支，不模拟私有 Store，不为迁就上游签名保留空回调或同义类型。
4. **接入与证据。** 对照已有页面和实现，保留默认、悬停、聚焦、展开、空状态及中英文窄栏的交互语义。按[前端验证矩阵](architecture.md#前端验证矩阵)区分初验、浏览器布局、实际宿主 CSS 和真实数据写入。

## 资源详情

[ResourceDetailHeader](../../src/frontend/src/shared/components/ResourceDetailHeader.vue) 负责标题、返回、吸顶和初始焦点，actions 插槽接收业务编辑与更多操作。[SettingGroup](../../src/frontend/src/shared/components/SettingGroup.vue) 提供分组与可选标题动作。[ResourceDetailFields](../../src/frontend/src/shared/components/ResourceDetailFields.vue) 渲染标签和值，省略缺失字段，保留 0。业务页负责翻译、单位、快照、授权和删除确认。

## 资源工具栏

[ResourceToolbar](../../src/frontend/src/shared/components/ResourceToolbar.vue) 组合 SidebarTopArea、SearchInput 与 filter、sort、add 三个插槽。保留搜索框的 focus 和 search 事件。多操作新增用官方 Menu，单操作直接触发。未交付的业务不提供虚假操作。

- [ResourceSortMenu](../../src/frontend/src/shared/components/ResourceSortMenu.vue) 接收可选字段 fields、当前 sort 与 direction。原始顺序无方向，名称默认 A → Z，时间默认最新在前。曝光、增益和温度用数值方向，默认从大到小，未知值双向置后。数值筛选复用 AssetCaptureNumber，空值清除，0 是有效的增益和温度。分页列表由查询端按排序值和 ID 排序，切换条件丢弃旧游标。
- 单维度用 [FilterDropdown](../../src/frontend/src/shared/components/comfyui/FilterDropdown.vue)，少于两个选项时隐藏。多维度使用 [ResourceFilterMenu](../../src/frontend/src/shared/components/ResourceFilterMenu.vue)，传入分组、选项、勾选和清除动作。业务通过默认插槽处理设备搜索与日期输入。
- [ResourceFilterTags](../../src/frontend/src/shared/components/ResourceFilterTags.vue) 接收 key、label、remove。前两项常显，余项按需展开。仅多维筛选使用。

素材库加号提供导入、从单图组合序列、批量修改资料。按能力开放操作。悬停参数来自列表摘要和设备快照，避免逐行读取详情。

## 资源悬停卡片

[TreeExplorerV2](../../src/frontend/src/shared/components/comfyui/TreeExplorerV2.vue) 提供树项与当前行元素。业务页选择可预览的叶子并持有临时目标。[ResourcePreview](../../src/frontend/src/shared/components/comfyui/ResourcePreview.vue) 负责挂载、定位和清理，内容通过默认插槽交给业务组件。设备和组合字段归 [EquipmentPreviewCard](../../src/frontend/src/features/equipment/components/EquipmentPreviewCard.vue)，使用已有列表或已展开的成员数据，定位依赖当前行元素。素材字段归 [AssetPreviewCard](../../src/frontend/src/features/assets/components/AssetPreviewCard.vue)。

参考 Comfy-Org/ComfyUI_frontend c62d747（GPL-3.0）的 TreeExplorerV2Node.vue 与 useNodePreviewAndDrag.ts。保留行中心定位、左右避让与指针穿透。按实际面板边界定位，增加键盘支持和尺寸观察，不依赖节点 Store 或画布拖拽。

## 节点图像检查器

1. 节点始终按输入的实际尺寸试算。检查器以当前返回的显示矩阵为准，`1:1` 表示一个显示像素对应一个 CSS 像素。滚轮和加减按钮按整数比例缩放，点击倍率回到 `1:1`，放大后显示像素块。缩放、平移不触发计算或图像请求。
2. 适应窗口时按视口重新选择能容纳全图的最大整数档位。手动倍率在调整窗口、切换对比模式和换帧时保持。换帧或重新试算期间保留观察位置，实际尺寸改变时按新边界限制平移。主动切换来源恢复适应窗口。
3. 已对齐的图像和带放置区域的裁剪结果共用输入坐标系。未对齐的图像并排时共享拖动目标，各自按视口限位，小图居中。单图切换时按当前图像重新限位。

## Nodes 分层示例

| 从哪里读 | 职责与边界 |
| --- | --- |
| [NodesPage.vue](../../src/frontend/src/features/nodes/NodesPage.vue) | 组合工具栏、收藏区与节点树，呈现加载、失败和空状态。 |
| [shared/components/comfyui/](../../src/frontend/src/shared/components/comfyui/) | 节点页与素材库复用工具栏、树、缩进、虚拟滚动与键盘交互。通过图标、标签和操作插槽接收业务内容，不导入业务模块。 |
| [节点专属组件](../../src/frontend/src/features/nodes/components/comfyui/) 与 [NodeTree.vue](../../src/frontend/src/features/nodes/components/NodeTree.vue) | 节点来源筛选使用共享 FilterDropdown。NodeTree 提供书签按钮和右键菜单，其他目录不读取或修改节点收藏。 |
| [useNodeCatalog.ts](../../src/frontend/src/features/nodes/composables/useNodeCatalog.ts) | 管理请求取消、搜索、来源筛选、排序偏好和展开状态。搜索临时展开匹配路径，清空后恢复手动展开状态。 |
| [nodeTree.ts](../../src/frontend/src/features/nodes/model/nodeTree.ts) 与 [types.ts](../../src/frontend/src/features/nodes/model/types.ts) | 纯函数建树和同级排序。用原始分类路径标识目录，翻译只影响显示。保留来源一级文件夹和注册顺序。 |
| [useNodeBookmarks.ts](../../src/frontend/src/features/nodes/composables/useNodeBookmarks.ts) | 将宿主收藏路径与可见节点取交集。不可用节点暂时隐藏，恢复后重新显示。写入失败时显示错误并重新读取宿主内存状态。 |
| [host/nodeCatalog.ts](../../src/frontend/src/host/nodeCatalog.ts) 与 [host/nodeBookmarks.ts](../../src/frontend/src/host/nodeBookmarks.ts) | 按实际扩展身份过滤宿主节点。写入前读取最新收藏列表，仅切换目标完整路径，保留其他扩展、文件夹和同名路径。订阅变化并提供取消订阅方法。 |

按[前端验证矩阵](architecture.md#前端验证矩阵)只选一个建树、排序或独立组件行为。真实菜单、悬停、焦点与布局由用户确认或获准的浏览器专项核对。节点用独立声明，不改用户收藏。

## 组件选择速查

| 场景 | 默认选择 | 使用条件 |
| --- | --- | --- |
| 侧栏 | [SidebarLayout](../../src/frontend/src/features/sidebar/SidebarLayout.vue) | 标题与操作、导航、滚动正文、可选底部 |
| 表单内容、操作栏 | [FormLayout](../../src/frontend/src/shared/components/FormLayout.vue)、[FormActions](../../src/frontend/src/shared/components/FormActions.vue) | [响应式表单](design.md#侧栏响应式表单)统一宽度、间距、吸底、取消键和窄栏换行，页面保留提交及滚动归属 |
| 设置分组、字段 | `SettingGroup`、`FormItem` | 将插槽的 `control` 绑定到实际可交互控件 |
| 折叠标题 | [DisclosureRow](../../src/frontend/src/shared/components/DisclosureRow.vue) | 置于 details 首位，默认插槽放标题，count 或 extra 放摘要。按需加载与默认开合由页面负责。带独立重置操作的 ParameterGroup 保留专用交互 |
| 目录显示与复制 | StorageDirectoryPath | 缩略显示、完整路径提示和复制反馈共用。打开文件夹由调用页处理 |
| 操作按钮 | `Button` | 按主要、次要、危险操作选变体，图标按钮提供可访问名称 |
| 单行、多行文本 | `Input`、`Textarea` | 名称、路径、备注等文本 |
| 精确数值 | `NumberField` 及输入、增减子组件 | 明确范围、步长和单位 |
| 矩形、控制点与区域坐标 | [GeometryNumberField](../../src/frontend/src/features/nodeEditor/components/GeometryNumberField.vue) | 用 Input 保留编辑中间态，Esc 撤销，Enter 或失焦提交。父编辑器校验整组边界，拒绝时恢复原值 |
| 连续调节并精确输入 | [InputSlider](../../src/frontend/src/shared/components/InputSlider.vue) | 有明确范围与步长。用 Reka UI 的 `SliderThumb` 承载字段名，拖动、键盘和官方数值框同步 |
| 数值范围、旋转调节 | `Slider` 双滑块、`Knob` | 范围手柄要能区分上下限和参数含义，旋钮旁提供明确数值反馈 |
| 即时开关、集合勾选 | Switch、Checkbox | 素材树和文件选择按选中值更新，忽略半选。子操作隔离父行事件，搜索保留隐藏项的选择 |
| 单选、多选 | `SingleSelect`、`MultiSelect` | 核对搜索、空值、单项禁用以及异步加载、改名后的选中项身份和显示 |
| 少量互斥选项、通道切换 | `RadioGroup`、`ToggleGroup` | 选项需要同时可见 |
| 页签导航 | `TabList`、`Tab` | 关联对应面板，支持键盘切换与独占激活 |
| 搜索、目录、标签 | `SearchInput`、`Tree`、`TagsInput` | 搜索提供 accessibleLabel 与 clearLabel，保留键盘操作和原有选择 |
| 数据列表、分页 | `Table`、`Pagination` | 筛选改变时处理失效页码 |
| 操作菜单、补充说明 | `Menu`、`TextTooltip` | 必要信息不能只在悬停时显示 |
| 按钮旁的辅助操作 | 官方 `PopoverContent` 配合 Reka UI 触发器 | 参考连接 AI，按需折叠正文，点击外部或 Esc 收起，保留画布交互 |
| 确认与编辑 | 宿主 Confirm、[ResourceDialog](../../src/frontend/src/shared/components/ResourceDialog.vue) 或页内详情 | 简单确认走宿主。需要展示影响、阻塞项或选择目标时用公共弹窗，按内容定高，持续编辑留在业务页 |
| 局部反馈 | InlineFeedback、RuntimeFeedback | 页面失败用前者，错误引用与重试放插槽。能力不可用用后者。字段校验和阻塞清单就地展示，同一错误只播报一次 |
| 全局临时反馈 | [宿主 Toast](../../src/frontend/src/host/notifications.ts) · [宿主 Dialog](../../src/frontend/src/app/registerExtension.ts) | [操作反馈](design.md#工作台通知与操作反馈)区分短暂消息、确认与持续恢复 |
| 加载与任务进度 | `Spinner`、`Skeleton`、[ProgressBar](../../src/frontend/src/shared/components/ProgressBar.vue) | 运行中按已处理量和总量展示，未知总量使用不定进度。排队、暂停和最终结果分别显示实际状态。检查器用 isCompact 显示 2px 进度条，资源等待时停止动画。CPU 和内存读数使用 UsageMeter |
| 磁盘与缓存用量 | [CapacityBar](../../src/frontend/src/shared/components/CapacityBar.vue) | 按已用比例填色，磁盘显示剩余量，缓存显示上限。未知总量不画比例条。预留空间不计入已用量 |
| 图像缩放与对比 | `ZoomPane`、`SplitterGroup` | 核对分栏最小宽度、窄屏布局、拖动捕获、缩放与侧栏滚动的事件边界 |

## 素材与任务的状态归属

- AssetLibrary 协调列表、详情与导入页，切换时保留来源视图。useAssetBrowse 维护查询、展开与续页，useAssetDetail 管理详情回读，useAssetEdit 与 useAssetEquipmentEdit 管理草稿，useAssetSelection 管理选择及建序列。折叠组保留首屏计数，不在后台逐页加载。搜索结束恢复手动展开状态。
- AssetImportPage 复用 ResourceDetailHeader，在同一侧栏内显示步骤、正文和操作区。AssetImportSource 只处理来源选择与进度；AssetImportReview 展示影响和异常；AssetImportFiles 在选择和整理两步复用 TreeExplorerV2、ResourceToolbar 和 Menu；AssetImportDetails 与 AssetEditForm 与节点入库共用 AssetMetadataPages 和 ResourceNavigationRow。使用 [AssetCalibrationField](../../src/frontend/src/features/assets/components/AssetCalibrationField.vue) 和 [AssetCaptureNumber](../../src/frontend/src/features/assets/components/AssetCaptureNumber.vue)。仅入库提供“默认”并显示用途对应的状态，编辑保留三态。数值清空需核对实际提交，区分 0、未填和清除原值。设备选择需要逐项禁用时保留原生 select。详见[导入页](design.md#侧栏导入页)。
- useAssetImportPlan 维护清单，useAssetImportDetails 维护资料，useAssetImportReceipt 保留同库未确认提交的原键和来源动作。关闭界面不等于取消已提交任务。
- TaskBar 通过 useTaskList、useTaskDetail、useImportRetry 分别管理轮询、回执分页与重试。按调用方能力开放操作，切库后不得使用新目标核对旧请求。重启选源使用原任务的失败单元，不能重放成功单元。

编辑遇到冲突或保存结果未知时，保留草稿并允许按原库、原 ID 查看最新资料。用户明确继续后以新版本为依据，只保留本地改过的字段，另行保存。返回或取消时确认是否放弃未保存修改。组合仍然选中时省略独立相机与主镜字段。

任务列表的续页与任务详情的单元续页分别使用各自的游标。打开历史任务时重新读取详情。重新选择追加来源时锁定原序列 ID 和原版本，禁止降为新建。

## 资源树行对齐

[TreeExplorerV2Node](../../src/frontend/src/shared/components/comfyui/TreeExplorerV2Node.vue) 统一提供固定 20px 展开区，内置 16px Lucide Chevron。沿用 treeItemIndent 的 24px 层级缩进及 36px 虚拟行高。无子项时保留空白区，不绘制箭头、不增加焦点和按钮，不挤动图标、名称与尾部操作。

- 目录行按原有交互切换。序列箭头仅展开帧，名称仍开详情。备注、添加和移除等独立操作不得连带折叠。
- 由实际子项决定展开能力。已知直属成员为零时跳过该成员查询，仍保留子目录和可用操作。未知成员允许按需读取，失败时保留重试。不要为对齐伪造业务行。
- [公共几何测试](../../src/frontend/src/shared/components/comfyui/TreeExplorerV2.browser.test.ts)对比同级坐标、空与非空转换、键盘和行高。已有证据优先复用，浏览器专项须单独授权。

## 共享目录的滚动视口

[TreeExplorerV2](../../src/frontend/src/shared/components/comfyui/TreeExplorerV2.vue) 继续使用 Reka TreeVirtualizer。它测量直接父元素，若父元素随整棵树增长，虚拟器会把全部展开行当作可见内容。节点与设备页在页签面板、素材及组织页在实际列表容器标记 `data-tree-scroll`，沿用该容器作为唯一用户滚动区。收藏和全部节点分别保留树语义，共用页面滚动条。

素材页的 .asset-view 只分配可用高度。详情由 .detail-view 滚动，目录由实际树视口滚动。不要为调整外观再包一层滚动节点。样式和间距见[公共滚动区域](design.md#公共滚动区域)。

- 外层按展开行数占位，内部粘性窗口按面板可用高度限制渲染。页面滚动按每棵树自己的起点换算偏移，键盘导航也能反向带动面板。实际行高与当前 36px 估值的差异留待获准的视觉验收核实，不以独立测试页的缺省样式代替宿主。
- Home、End 在目标行实际挂载后聚焦，避免焦点停在旧窗口边缘。页面停用时解除滚动与尺寸监听，恢复后重新测量。详情返回同时核对来源位置和焦点。
- [大目录测试](../../src/frontend/src/shared/components/comfyui/TreeExplorerV2.browser.test.ts)检查不同数据量下的挂载数量和首末行可达性。专项中按需核对收藏、筛选、窄栏、切页返回与[设备详情返回](../../src/frontend/src/features/equipment/EquipmentPage.browser.test.ts)。挂载行数随视口和缓冲区变化，不固定为某一次测量值。

## 宿主实现定位

以下路径相对可选的本地参考工程 `reference/ComfyUI_frontend/`，只用于查找行为和对应测试。使用前核实当前宿主版本和已安装包的公开导出。遇到多根组件，先检查样式和属性实际落在哪个元素，优先用公开参数或插槽，必要时在扩展作用域内用 `:deep()`。不要注入全局设计系统样式。

| 任务 | 宿主源码或指南 |
| --- | --- |
| 侧栏注册、页头与标题 | `docs/extensions/README.md`、`src/components/sidebar/tabs/SidebarTabTemplate.vue` |
| 顶部搜索行与操作按钮 | `src/components/sidebar/tabs/SidebarTopArea.vue` |
| 宿主 toast 与事件反馈 | `docs/extensions/README.md` 的 API Events |
| 对话框、危险操作与未保存确认 | `docs/extensions/README.md` 的 Dialogs、`src/components/dialog/content/ConfirmationDialogContent.vue` |
| 设置页左侧导航与字段行 | `src/platform/settings/components/SettingDialog.vue`、`SettingGroup.vue`、`SettingItem.vue`、`src/components/common/FormItem.vue` |
| 扩展设置、类型与默认值 | `src/extensions/core/load3d/load3dSettings.ts`、`src/platform/settings/settingStore.ts` |
| 浮层层级、视口溢出与焦点 | `src/components/ui/popover/PopoverContent.vue`、`src/composables/usePopoverSizing.ts` |
| 菜单、对话框与树的焦点键盘 | `src/components/ui/dialog/DialogContent.test.ts`、`src/components/ui/menu/Menu.test.ts`、`src/components/common/TreeExplorerV2.test.ts` |
| 单选禁用项与帮助可访问性 | `src/components/ui/single-select/SingleSelect.test.ts`、`src/components/ui/tooltip/Tooltip.test.ts` |
| 深浅主题、颜色 token 与样式隔离 | `packages/design-system/src/css/style.css`、`_palette.css`、`src/constants/coreColorPalettes.ts` |
| 图标与可访问名称 | `packages/design-system/src/icons/README.md`、`src/components/button/IconGroup.vue` |
| 国际化与宿主语言切换 | `src/locales/README.md`、`src/i18n.ts` |
| 列表排序、拖放与键盘 | `src/components/common/DraggableList.vue`、`src/composables/usePragmaticDragAndDrop.ts` |
| 分页与大量条目 | `src/components/common/AppPagination.vue`、`src/components/common/VirtualGrid.vue` |
| 文件上传与本地目录浏览 | `src/components/common/FormImageUpload.vue`、`src/extensions/core/uploadImage.ts` |
| 存储离线与路径失效提示 | `src/platform/workflowErrors/missingMedia/components/MissingMediaCard.vue` |
| 同名冲突与并发修改 | `src/workbench/extensions/manager/components/manager/NodeConflictDialogContent.vue` 仅作交互参考 |

节点、执行和画布的定位见[宿主扩展与节点](architecture.md#宿主扩展与节点)。

## 节点组件开发指南

从[节点声明](../modules/software.md#节点结构)找到参数与预览来源，再决定是否需要前端改动。参数摘要、完整说明和建议共用[所属软件的参数帮助](../modules/software.md#每个-software-独立维护参数帮助)。前端只消费宿主投影后的 `help`，不读取 Software 源文件。

### 组件选择

Slider、NumberField、Toggle、Select 可声明 `advanced=True`，画布复用宿主高级控件开关，检查器独立折叠。用 `visible_when=(METHOD, ("sigma_clipped_mean",))` 关联同一节点的选择字段。显示条件只影响界面，参数保留原生序列化和重置行为，算法只读取当前模式生效的值。参见[图像叠加](../../src/astrophoto_software/basic_nodes/nodes/stacking/image_stack.py)。

| 用户操作 | 优先复用 | 示例与边界 |
|---|---|---|
| 调整数值、开关或选项 | Slider、NumberField、Toggle、Select | [反双曲正弦](../../src/astrophoto_software/basic_nodes/nodes/stretch/asinh_stretch.py)用 Slider，[线性拉伸](../../src/astrophoto_software/basic_nodes/nodes/stretch/linear_stretch.py)用 NumberField。画布使用宿主控件，检查器用 [ParameterControl](../../src/frontend/src/features/nodeEditor/components/ParameterControl.vue) 编辑同一值。 |
| 观察输入、结果或序列帧 | Preview | [NodeView](../../src/frontend/src/features/nodeEditor/NodeView.vue) 组合工具栏、[图像区域](../../src/frontend/src/features/nodeEditor/components/ImagePreview.vue)和[检查器](../../src/frontend/src/features/nodeEditor/components/NodeInspector.vue)。只读图层优先用现有视图或插槽。 |
| 多框采样 | Parameter.regions + RegionsSelector | [多框编辑器](../../src/frontend/src/features/nodeEditor/components/RegionsEditor.vue)在输入图绘制、移动、缩放。Ctrl + 左键平移。新建尺寸仅用于后续点选，应用全部才改变已有框。载入输入后点刷新可直接查看该帧的拟合报告，改参后旧统计失效。 |
| 框选区域 | Parameter.rect + RectSelector | [矩形样例](../../tests/support/nodes/geometry.py)将参数、预览和相对输入关联。仅有对应裁切输出时指定 crop_output。 |
| 选取多个采样点 | Parameter.points + PointsSelector | [多点样例](../../tests/support/nodes/geometry.py)与框选共用 [GeometryEditor](../../src/frontend/src/features/nodeEditor/components/GeometryEditor.vue)。若要选择带额外属性的星点，先确认坐标集合是否足够。 |
| 选择文件或目录来源 | Parameter 的 resource 与 [NodeResourceControls](../../src/frontend/src/features/nodeEditor/components/NodeResourceControls.vue) | [图像来源](../../src/astrophoto_software/core_nodes/nodes/assets/image_source.py)经注入的 [NodeSourcePicker](../../src/frontend/src/features/assets/components/NodeSourcePicker.vue) 写回来源引用。 |
| 选择序列成员 | member 或 members | [筛选序列](../../src/astrophoto_software/core_nodes/nodes/sequence/filter_sequence.py)通过 relative_to 关联上游，[NodeFileSelection](../../src/frontend/src/features/nodeEditor/components/NodeFileSelection.vue) 写回所选成员，保留顺序。 |

如需新交互，先按[公共组件复用顺序](#组件复用顺序)选型。预览旁的直方图、编辑曲线的面板都可以先评估嵌入现有容器。只有需要宿主独立布局或独立值绑定且现有机制无法承载时，才评估单独注册 Widget。以上两例是选型示例，尚未提供对应的 SDK 声明。

### 检查器参数

保留参数分组折叠。每个有帮助内容的参数在名称旁显示一个信息按钮，复用 [FormItem 和 FieldHelp](#表单字段说明)。只在按钮上悬停、聚焦或点击时展示本语言的说明和建议。摘要与正文开头相同时只展示正文。移开鼠标或按 Esc 可收起提示，滑块拖动不触发提示。

[ParameterPanel](../../src/frontend/src/features/nodeEditor/components/ParameterPanel.vue) 按声明顺序展示可见字段。未分组的普通字段默认展开，高级字段默认折叠。用 `group=Text("Pixel rejection", "像素排异")` 合并同组字段，保留 `advanced` 对画布原生控件的作用。条件可引用布尔值或选项原值。双击标签恢复单项，分组重置仅作用于该组可见的可编辑字段。

`Select` 的选项标签来自参数声明按机器选项值映射的双语资源，独立测试声明仍可直接提供 `labels`；短选项可设置 `segmented=True`。只影响检查器显示，工作流和算法使用原值。见[校准节点](../../src/astrophoto_software/basic_nodes/nodes/calibration/image_calibration.py)。使用同一预览区域和参数插槽承载几何编辑，分组折叠不影响图上直接框选。

### 声明与绑定

按变化选取以下位置，普通节点只使用已有声明。

1. **节点作者需要新语义**。检查 [Parameter](../../src/astrophoto/nodes/declarations/parameters.py) 能否承载数据。新增绑定时同步[组件类型](../../src/astrophoto/nodes/declarations/components.py)、[声明约束](../../src/astrophoto/nodes/declarations/definition.py)及 [SDK 导出](../../src/astrophoto/nodes/__init__.py)。绑定复用同一字段对象。
2. **前端需要新信息**。[views.py](../../src/astrophoto/host/nodes/views.py) 将组件投影为 viewers、controls 和双语 `help`。[factory.py](../../src/astrophoto/host/nodes/factory.py) 经 astrophoto_preview 的 astrophoto_components 传递布局。仅改变显示方式时保留底层参数类型与顺序。前端对应修改[契约](../../src/frontend/src/contracts/nodeEditor.ts)和 [nodeDefinition](../../src/frontend/src/host/widgets/bindings.ts)。
3. **需要写回值**。以原生 Widget 为参数来源。组件通过 actions.write 或注入的 write 提交，[参数适配](../../src/frontend/src/host/widgets/parameters.ts)处理值转换、回调与重置。MCP 编辑沿用 writeParameter 和已有工作流历史边界。缩放、显示拉伸等临时状态由[预览会话](../../src/frontend/src/host/nodePreviewSession.ts)或检查器持有。

以框选为例，控件按预览 ID 和输入端口定位。只有对应输入图可编辑时才展示编辑层。[坐标转换](../../src/frontend/src/features/nodeEditor/geometry/coordinates.ts)使用原图尺寸，编辑器提交矩形数组，参数适配写入原有字符串 Widget。重新打开时由同一字段还原，检查器和画布无需各存一份。

### 挂载与释放

1. [扩展入口](../../src/frontend/src/app/registerExtension.ts) 用 getCustomWidgets 注册 ASTROPHOTO_VIEW。beforeRegisterNodeDef 仅为有预览或资源编辑器的定义追加 astrophoto_view。普通算法不按节点名添加分支。
2. [Widget 构造器](../../src/frontend/src/host/widgets/registration.ts) 用 addDOMWidget 创建容器。纯展示项通过 socketless 禁止新增端口，分别关闭 widget.serialize 和 widget.options.serialize，避免进入工作流与执行 Prompt。[MCP 定义读取](../../src/frontend/src/host/workflow/graph.ts)另行排除展示项。内部试算字段保留原有执行语义。
3. nodeCreated 时原生参数已创建，[绑定层](../../src/frontend/src/host/widgets/bindings.ts)优先使用 comfyClass。[挂载层](../../src/frontend/src/host/widgets/mount.ts)按实例接管容器、挂载 Vue、创建预览会话，移除时释放并恢复原回调。一个容器可承载多个视图。刷新期间避免把临时占位高度当作用户调整。

官方 ImageCropV2 可参考其声明与交互。可选参考工程的扩展注册示例见 `reference/ComfyUI_frontend/src/extensions/core/uploadAudio.ts`。核对方式见[宿主扩展与节点](architecture.md#宿主扩展与节点)。整批收尾时按[最小连通规则](../testing.md#选择验证范围)核对单个节点，不做节点间组合测试。

### 原生 IMAGE 实验节点

实验库素材按 `source_node_type` 拖出图像来源，选择器限定矩阵素材。来源和自动拉伸都复用既有预览控件。结果由画布、节点、端口及代次定位。展开预览、手动刷新和自动试算继续有效。

### 节点预览与检查器

检查器标题栏和画布小预览共用当前请求的状态。自动预览关闭时提示手动刷新。试算提交后根据当前任务的 `/jobs/{id}` 状态区分排队与计算，读取结果时提示正在更新图像。计算期间保留上次预览，可继续缩放、平移和调参。标题栏显示不定进度条，耗时从发起请求计到新概览绘制完成，包括排队和加载时间。只有当前画面的绘制回执可以触发短暂的「已更新」。更新失败可重试。状态提示不占参数区的空间。

预览卡片按显示尺寸请求概览。检查器先显示已有概览，再根据可见区域和设备像素比选择分辨率层，按光标或中心优先请求 256 × 256 的 Uint8 瓦片。并排、滑动对比和单图共用 32 MiB 瓦片预算，每个查看器最多同时请求两份图像。未到达的区域保留底图，失败后可以仅重试缺失区域。关闭检查器时中止请求并释放瓦片。

点击比例回到 1:1，继续滚轮放大至 64:1。8 倍起可开启像素网格。1:1 起停留可读原图坐标和当前显示的 Uint8 值。暴力拉伸用于检查弱背景和噪点，可能截断显示高光。切换显示拉伸只请求重新渲染，计算结果和素材保留原有精度。

检查器在输入与输出对照时默认独立计算显示曲线，避免将暗输入的曲线再次套到已经拉伸的输出上。要比较亮度变化，在显示设置里选择「统一（以输入为准）」。不拉伸时对照选项停用。RGB 通道联动独立设置。

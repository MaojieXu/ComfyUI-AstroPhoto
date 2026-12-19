# 前端组件选择与官方源码复用

[前端导航](README.md) · [视觉规范](design.md) · [文件归属](architecture.md) · [功能接入](development.md)

## 组件复用顺序

1. 先从下表选用户认可的正式页面。复用其公共控件与交互，明确不能照搬的业务差异。用户要求官方一致时以指定基准为准。
2. 缺口先核对 ComfyUI 同类源码、实际布局和公开能力，再查看[统一导出](../../src/frontend_new/src/shared/ui/index.ts)与[组合组件](../../src/frontend_new/src/shared/components/)。避免把预览页的示例数据带入正式模块。
3. 缺少控件时核对 Design System 包的公开导出、属性、事件和插槽。需要时从 `@/shared/ui` 统一导出，避免为每个基础控件增加一层转发组件。
4. 宿主只有内部实现且需要一致的界面与交互时，按下方规范直接复用相应源码，解除私有 Store、路由和内部别名依赖。不得在运行或构建时导入本地参考仓库。
5. 官方组件的公开参数和插槽无法满足可访问性、键盘操作或业务要求时，可用已有 Reka UI 原语做最小组合。保留宿主交互与视觉，不通过修改第三方私有 DOM 补属性。只有业务差异明确时才自行实现，并说明要保留的行为和验证方式。

核对参考仓同类实现、当前安装包的公开导出及类型声明，再以目标宿主实际行为验证。版本差异只作为排查线索。选型时同时核对键盘操作、焦点、禁用、空值、异步更新和中英文显示。例如单选框支持整体禁用，不代表可以禁用某个选项。不要用仅改变外观的样式代替行为限制。

## 标准实现索引

| 用户动作 | 先看哪条正式路径 | 复用边界 |
|---|---|---|
| 浏览与排序 | [设备目录](../../src/frontend_new/src/features/equipment/components/EquipmentTree.vue)、[素材入口](../../src/frontend_new/src/features/assets/components/AssetLibrary.vue) | ResourceToolbar、ResourceSortMenu、TreeExplorerV2。业务负责数据、顺序与能力 |
| 多条件筛选 | [素材筛选](../../src/frontend_new/src/features/assets/components/AssetFilterMenu.vue)、[设备筛选](../../src/frontend_new/src/features/equipment/components/EquipmentFilterMenu.vue) | ResourceFilterMenu、ResourceFilterTags；日期与设备搜索放业务插槽 |
| 悬停与键盘摘要 | [设备卡](../../src/frontend_new/src/features/equipment/components/EquipmentPreviewCard.vue)、[素材卡](../../src/frontend_new/src/features/assets/components/AssetPreviewCard.vue) | ResourcePreview 管定位，卡片消费已加载数据 |
| 读详情、查看关联 | [设备详情](../../src/frontend_new/src/features/equipment/components/DeviceDetails.vue)、[素材详情](../../src/frontend_new/src/features/assets/components/AssetDetails.vue) | 公共标题、字段、分组。导航历史归页面 |
| 编辑与冲突 | [素材状态](../../src/frontend_new/src/features/assets/composables/useAssetLibrary.ts) | useDraftGuard、useRuntimeSync；保留起点身份和版本 |
| 导入与任务 | [导入弹窗](../../src/frontend_new/src/features/assets/components/AssetImportDialog.vue)、[任务栏](../../src/frontend_new/src/features/tasks/TaskBar.vue) | 复用检查和回读流程，复制与追加的业务条件分开 |
| 单帧与未知结果 | [文件清单](../../src/frontend_new/src/features/assets/components/AssetFileList.vue)、[文件回执](../../src/frontend_new/src/features/assets/composables/useAssetFileReceipts.ts) | 区分行、父资源、文件身份与操作键 |

## 官方源码复用与适配

1. **限定范围。** 优先使用宿主公开能力和 Design System。需要复制源码时，定位实际使用的官方组件及其依赖，只引入业务所需部分。模块专属文件放在 `features/<模块>/components/comfyui/`，保留上游文件名和相邻样式。出现跨模块复用后再评估提升到 `shared/`。
2. **可追溯。** 记录上游仓库、提交、原始路径、许可证和本地修改范围。保留原有许可声明。官方包已公开导出等价实现时，优先从统一入口复用，例如树行样式及缩进。原样文件可集中记录来源，适配文件注明修改日期与用途。升级时对照记录的提交查看差异，保留必要的本地改动。
3. **最小适配。** 保留官方模板、图标、缩进、焦点和事件语义。公共控件通过 `@/shared/ui` 导入，宿主 API 通过 `host/` 接入。移除与当前业务无关的宿主专属分支，不模拟私有 Store，不为迁就上游签名保留空回调或同义类型。
4. **验证结果。** 对照原界面核对默认、悬停、聚焦、展开、空状态和中英文窄栏表现。区分宿主模板复用、实际宿主 CSS 验证与真实数据写入验证。检查依赖预构建是否引发浏览器测试重载。

## 资源详情

[ResourceDetailHeader](../../src/frontend_new/src/shared/components/ResourceDetailHeader.vue) 负责标题、返回、吸顶和初始焦点，actions 插槽接收业务编辑与更多操作。[SettingGroup](../../src/frontend_new/src/shared/components/SettingGroup.vue) 提供分组与可选标题动作。[ResourceDetailFields](../../src/frontend_new/src/shared/components/ResourceDetailFields.vue) 渲染标签和值，省略缺失字段，保留 0。业务页负责翻译、单位、快照、授权和删除确认。

## 资源工具栏

[ResourceToolbar](../../src/frontend_new/src/shared/components/ResourceToolbar.vue) 组合 SidebarTopArea、SearchInput 与 filter、sort、add 三个插槽。保留搜索框的 focus 和 search 事件。多操作新增用官方 Menu，单操作直接触发。未交付的业务不提供虚假操作。

- [ResourceSortMenu](../../src/frontend_new/src/shared/components/ResourceSortMenu.vue) 接收可选字段 fields、当前 sort 与 direction。原始顺序无方向，名称默认 A → Z，时间默认最新在前。
- 单维度用 [FilterDropdown](../../src/frontend_new/src/shared/components/comfyui/FilterDropdown.vue)，少于两个选项时隐藏。多维度使用 [ResourceFilterMenu](../../src/frontend_new/src/shared/components/ResourceFilterMenu.vue)，传入分组、选项、勾选和清除动作。业务通过默认插槽处理设备搜索与日期输入。
- [ResourceFilterTags](../../src/frontend_new/src/shared/components/ResourceFilterTags.vue) 接收 key、label、remove。前两项常显，余项按需展开。仅多维筛选使用。

## 资源悬停卡片

[TreeExplorerV2](../../src/frontend_new/src/shared/components/comfyui/TreeExplorerV2.vue) 提供树项与当前行元素。业务页选择可预览的叶子并持有临时目标。[ResourcePreview](../../src/frontend_new/src/shared/components/comfyui/ResourcePreview.vue) 负责挂载、定位和清理，内容通过默认插槽交给业务组件。设备和组合字段归 [EquipmentPreviewCard](../../src/frontend_new/src/features/equipment/components/EquipmentPreviewCard.vue)，使用已有列表或已展开的成员数据，定位依赖当前行元素。素材字段归 [AssetPreviewCard](../../src/frontend_new/src/features/assets/components/AssetPreviewCard.vue)。

参考 Comfy-Org/ComfyUI_frontend c62d747（GPL-3.0）的 TreeExplorerV2Node.vue 与 useNodePreviewAndDrag.ts。保留行中心定位、左右避让与指针穿透。按实际面板边界定位，增加键盘支持和尺寸观察，不依赖节点 Store 或画布拖拽。

## Nodes 分层示例

| 从哪里读 | 职责与边界 |
| --- | --- |
| [NodesPage.vue](../../src/frontend_new/src/features/nodes/NodesPage.vue) | 组合工具栏、收藏区与节点树，呈现加载、失败和空状态。 |
| [shared/components/comfyui/](../../src/frontend_new/src/shared/components/comfyui/) | 节点页与[项目预览](../../src/frontend_new/src/features/projects/ProjectsPage.vue)共用工具栏、树、缩进、虚拟滚动与键盘交互。通过图标、标签和操作插槽接收业务内容，不导入业务模块。 |
| [节点专属组件](../../src/frontend_new/src/features/nodes/components/comfyui/) 与 [NodeTree.vue](../../src/frontend_new/src/features/nodes/components/NodeTree.vue) | 节点来源筛选使用共享 FilterDropdown。NodeTree 提供书签按钮和右键菜单，其他目录不读取或修改节点收藏。 |
| [useNodeCatalog.ts](../../src/frontend_new/src/features/nodes/composables/useNodeCatalog.ts) | 管理请求取消、搜索、来源筛选、排序偏好和展开状态。搜索临时展开匹配路径，清空后恢复手动展开状态。 |
| [nodeTree.ts](../../src/frontend_new/src/features/nodes/model/nodeTree.ts) 与 [types.ts](../../src/frontend_new/src/features/nodes/model/types.ts) | 纯函数建树和同级排序。用原始分类路径标识目录，翻译只影响显示。保留来源一级文件夹和注册顺序。 |
| [useNodeBookmarks.ts](../../src/frontend_new/src/features/nodes/composables/useNodeBookmarks.ts) | 将宿主收藏路径与可见节点取交集。不可用节点暂时隐藏，恢复后重新显示。写入失败时显示错误并重新读取宿主内存状态。 |
| [host/nodeCatalog.ts](../../src/frontend_new/src/host/nodeCatalog.ts) 与 [host/nodeBookmarks.ts](../../src/frontend_new/src/host/nodeBookmarks.ts) | 按实际扩展身份过滤宿主节点。写入前读取最新收藏列表，仅切换目标完整路径，保留其他扩展、文件夹和同名路径。订阅变化并提供取消订阅方法。 |

测试按风险就近放置。Node 环境验证建树、排序与宿主设置契约，happy-dom 验证组合逻辑、语言切换、异步竞争及失败恢复，Chromium 验证真实菜单、文件夹点击、悬停、焦点和布局。隔离测试使用独立节点声明与模拟收藏，不改用户配置。

## 组件选择速查

| 场景 | 默认选择 | 使用条件 |
| --- | --- | --- |
| 侧栏 | [SidebarLayout](../../src/frontend_new/src/features/sidebar/SidebarLayout.vue) | 标题与操作、导航、滚动正文、可选底部 |
| 设置分组、字段 | `SettingGroup`、`FormItem` | 将插槽的 `control` 绑定到实际可交互控件 |
| 操作按钮 | `Button` | 按主要、次要、危险操作选变体，图标按钮提供可访问名称 |
| 单行、多行文本 | `Input`、`Textarea` | 名称、路径、备注等文本 |
| 精确数值 | `NumberField` 及输入、增减子组件 | 明确范围、步长和单位 |
| 连续调节并精确输入 | [InputSlider](../../src/frontend_new/src/shared/components/InputSlider.vue) | 有明确范围与步长。用 Reka UI 的 `SliderThumb` 承载字段名，拖动、键盘和官方数值框同步 |
| 数值范围、旋转调节 | `Slider` 双滑块、`Knob` | 范围手柄要能区分上下限和参数含义，旋钮旁提供明确数值反馈 |
| 即时开关、待提交勾选 | `Switch`、`Checkbox` | 区分即时生效和随表单提交 |
| 单选、多选 | `SingleSelect`、`MultiSelect` | 核对搜索、空值、单项禁用以及异步加载、改名后的选中项身份和显示 |
| 少量互斥选项、通道切换 | `RadioGroup`、`ToggleGroup` | 选项需要同时可见 |
| 页签导航 | `TabList`、`Tab` | 关联对应面板，支持键盘切换与独占激活 |
| 搜索、目录、标签 | `SearchInput`、`Tree`、`TagsInput` | 支持清空、展开、选择或编辑 |
| 数据列表、分页 | `Table`、`Pagination` | 筛选改变时处理失效页码 |
| 操作菜单、补充说明 | `Menu`、`TextTooltip` | 必要信息不能只在悬停时显示 |
| 按钮旁的辅助操作 | 官方 `PopoverContent` 配合 Reka UI 触发器 | 参考连接 AI，按需折叠正文，点击外部或 Esc 收起，保留画布交互 |
| 确认与编辑 | 宿主 Confirm、Design System Dialog 或页内详情 | 高影响操作说明后果。独立复杂操作可用 Dialog，持续编辑优先留在业务页 |
| 局部反馈 | `InlineFeedback`、`Message` | 持续错误放在受影响区域，避免打断其他功能 |
| 全局反馈 | 宿主通知能力 | 跨页面结果或需要全局关注的事件，避免重复提示 |
| 加载与进度 | `Spinner`、`Skeleton`、原生 `progress` | 有真实进度才显示确定比例 |
| 图像缩放与对比 | `ZoomPane`、`SplitterGroup` | 核对分栏最小宽度、窄屏布局、拖动捕获、缩放与侧栏滚动的事件边界 |

## 素材与任务的状态归属

- AssetLibrary 协调导航和弹窗。useAssetBrowse 维护查询、展开与续页，useAssetDetail 管理详情回读，useAssetEdit 与 useAssetEquipmentEdit 管理草稿，useAssetSelection 管理选择及建序列。折叠组保留首屏计数，不在后台逐页加载。搜索结束恢复手动展开状态。
- AssetImportDialog 协调预检、清单和资料步骤。useAssetImportPlan 维护清单，useAssetImportDetails 维护资料，useAssetImportReceipt 保留同库未确认提交的原键和来源动作。关闭界面不等于取消已提交任务。
- TaskBar 通过 useTaskList、useTaskDetail、useImportRetry 分别管理轮询、回执分页与重试。按调用方能力开放操作，切库后不得使用新目标核对旧请求。重启选源使用原任务的失败单元，不能重放成功单元。

编辑遇到冲突或保存结果未知时，保留草稿并允许按原库、原 ID 查看最新资料。用户明确继续后以新版本为依据，只保留本地改过的字段，另行保存。返回或取消时确认是否放弃未保存修改。组合仍然选中时省略独立相机与主镜字段。

任务列表的续页与任务详情的单元续页分别使用各自的游标。打开历史任务时重新读取详情。重新选择追加来源时锁定原序列 ID 和原版本，禁止降为新建。

## 共享目录的滚动视口

[TreeExplorerV2](../../src/frontend_new/src/shared/components/comfyui/TreeExplorerV2.vue) 继续使用 Reka TreeVirtualizer。它测量直接父元素，若父元素随整棵树增长，虚拟器会把全部展开行当作可见内容。实际页面在页签面板或素材子视图标记 `data-tree-scroll`，沿用该容器作为唯一用户滚动区。收藏和全部节点分别保留树语义，共用页面滚动条。

- 外层按展开行数占位，内部粘性窗口按面板可用高度限制渲染。页面滚动按每棵树自己的起点换算偏移，键盘导航也能反向带动面板。变更行样式时核对真实行高与当前 36px 估值，不以独立测试页的缺省样式代替宿主。
- Home、End 在目标行实际挂载后聚焦，避免焦点停在旧窗口边缘。页面停用时解除滚动与尺寸监听，恢复后重新测量。详情返回同时核对来源位置和焦点。
- [大目录测试](../../src/frontend_new/src/shared/components/comfyui/TreeExplorerV2.browser.test.ts)检查不同数据量下的挂载数量和首末行可达性。另核对收藏、筛选、窄栏、切页返回与[设备详情返回](../../src/frontend_new/src/features/equipment/EquipmentPage.browser.test.ts)。挂载行数随视口和缓冲区变化，不固定为某一次测量值。

## 宿主实现定位

以下路径相对本地 `reference/ComfyUI_frontend/`，只用于查找行为和对应测试。使用前核实当前宿主版本和已安装包的公开导出。遇到多根组件，先检查样式和属性实际落在哪个元素，优先用公开参数或插槽，必要时在扩展作用域内用 `:deep()`。不要注入全局设计系统样式。

| 任务 | 宿主源码或指南 |
| --- | --- |
| 侧栏注册、页头与标题 | [官方扩展文档](../../reference/ComfyUI_frontend/docs/extensions/README.md)；`src/components/sidebar/tabs/SidebarTabTemplate.vue` |
| 顶部搜索行与操作按钮 | `src/components/sidebar/tabs/SidebarTopArea.vue` |
| 宿主 toast 与事件反馈 | [官方扩展文档](../../reference/ComfyUI_frontend/docs/extensions/README.md) 的 API Events |
| 对话框、危险操作与未保存确认 | [官方扩展文档](../../reference/ComfyUI_frontend/docs/extensions/README.md) 的 Dialogs；`src/components/dialog/content/ConfirmationDialogContent.vue` |
| 设置页左侧导航与字段行 | `src/platform/settings/components/SettingDialog.vue`、`SettingGroup.vue`、`SettingItem.vue`、`src/components/common/FormItem.vue` |
| 扩展设置、类型与默认值 | `src/extensions/core/load3d/load3dSettings.ts`、`src/platform/settings/settingStore.ts` |
| 浮层层级、视口溢出与焦点 | `src/components/ui/popover/PopoverContent.vue`、`src/composables/usePopoverSizing.ts` |
| 菜单、对话框与树的焦点键盘 | `src/components/ui/dialog/DialogContent.test.ts`、`src/components/ui/menu/Menu.test.ts`、`src/components/common/TreeExplorerV2.test.ts` |
| 单选禁用项与帮助可访问性 | `src/components/ui/single-select/SingleSelect.test.ts`、`src/components/ui/tooltip/Tooltip.test.ts` |
| 深浅主题、颜色 token 与样式隔离 | `packages/design-system/src/css/style.css`、`_palette.css`、`src/constants/coreColorPalettes.ts` |
| 图标与可访问名称 | `packages/design-system/src/icons/README.md`、`src/components/button/IconGroup.vue` |
| 国际化与宿主语言切换 | [src/locales/README.md](../../reference/ComfyUI_frontend/src/locales/README.md)、`src/i18n.ts` |
| 列表排序、拖放与键盘 | `src/components/common/DraggableList.vue`、`src/composables/usePragmaticDragAndDrop.ts` |
| 分页与大量条目 | `src/components/common/AppPagination.vue`、`src/components/common/VirtualGrid.vue` |
| 文件上传与本地目录浏览 | `src/components/common/FormImageUpload.vue`、`src/extensions/core/uploadImage.ts` |
| 存储离线与路径失效提示 | `src/platform/workflowErrors/missingMedia/components/MissingMediaCard.vue` |
| 同名冲突与并发修改 | `src/workbench/extensions/manager/components/manager/NodeConflictDialogContent.vue` 仅作交互参考 |

节点、执行和画布的定位见[宿主扩展与节点](development.md#宿主扩展与节点)。

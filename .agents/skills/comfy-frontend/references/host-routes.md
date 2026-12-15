# 宿主路由

按具体问题定位目标宿主（ComfyUI 0.46.0、Frontend 1.59.6）的源码与文档。官方路径相对 `reference/ComfyUI_frontend` 的 `v1.59.6`；宿主内部实现只作行为参考，能否使用由公开扩展接口和已安装组件包决定。视觉取值见[宿主视觉基线](../../../../docs/modules/frontend-design.md)，组件定位见[组件路由](components.md)。

官方扩展文档：[docs/extensions/README.md](https://github.com/Comfy-Org/ComfyUI_frontend/blob/c62d747f378e0fa277cbb5137bffaf282598c64c/docs/extensions/README.md)、[docs/extensions/core.md](https://github.com/Comfy-Org/ComfyUI_frontend/blob/c62d747f378e0fa277cbb5137bffaf282598c64c/docs/extensions/core.md)。

## 页面、侧栏与通用交互

| 需求 | 目标版本官方路径 | 项目入口与边界 |
| --- | --- | --- |
| 侧栏注册、页头与标题 | [官方扩展文档](https://github.com/Comfy-Org/ComfyUI_frontend/blob/c62d747f378e0fa277cbb5137bffaf282598c64c/docs/extensions/README.md)；`src/components/sidebar/tabs/SidebarTabTemplate.vue` | [sidebar.ts](../../../../src/frontend/src/host/sidebar.ts)、[Sidebar.tsx](../../../../src/frontend/src/features/sidebar/Sidebar.tsx)；页头高 64、`px-4`、下边框 |
| 顶部搜索行与操作按钮 | `src/components/common/SidebarTopArea.vue` | [SearchField.tsx](../../../../src/frontend/src/shared/SearchField.tsx)；保留输入法组合与防抖 |
| 宿主 toast 与事件反馈 | [官方扩展文档](https://github.com/Comfy-Org/ComfyUI_frontend/blob/c62d747f378e0fa277cbb5137bffaf282598c64c/docs/extensions/README.md) 的 API Events | [notify.ts](../../../../src/frontend/src/host/notify.ts)；页面级错误用宿主通知 |
| 对话框、危险操作与未保存确认 | [官方扩展文档](https://github.com/Comfy-Org/ComfyUI_frontend/blob/c62d747f378e0fa277cbb5137bffaf282598c64c/docs/extensions/README.md) 的 Dialogs；`src/components/dialog/content/ConfirmationDialogContent.vue` | [dialog.ts](../../../../src/frontend/src/host/dialog.ts)、[Sidebar.tsx](../../../../src/frontend/src/features/sidebar/Sidebar.tsx) |
| 设置页左侧导航与字段行 | `src/platform/settings/components/SettingDialog.vue`、`SettingGroup.vue`、`SettingItem.vue`、`src/components/common/FormItem.vue` | 设备设置页按此布局；字段行最小值见基线页 |
| 扩展设置、类型与默认值 | `src/extensions/core/load3d/load3dSettings.ts`、`src/platform/settings/settingStore.ts` | [preview/settings.ts](../../../../src/frontend/src/node_components/preview/settings.ts)；区分宿主偏好与业务设置 |
| 浮层层级、视口溢出与焦点 | `src/components/ui/popover/PopoverContent.vue`、`src/composables/usePopoverSizing.ts` | [StoragePage.vue](../../../../src/frontend/src/features/storage/StoragePage.vue)；组件包公开 `lib/composables/usePopoverSizing` |
| 菜单、对话框与树的焦点键盘 | `src/components/ui/dialog/DialogContent.test.ts`、`src/components/ui/menu/Menu.test.ts`、`src/components/common/TreeExplorerV2.test.ts` | [Inspector.tsx](../../../../src/frontend/src/node_components/preview/Inspector.tsx)、[NodeTree.tsx](../../../../src/frontend/src/features/nodes/NodeTree.tsx) |
| 单选禁用项与帮助可访问性 | `src/components/ui/single-select/SingleSelect.test.ts`、`src/components/ui/tooltip/Tooltip.test.ts` | [ComfySingleSelect.tsx](../../../../src/frontend/src/shared/ComfySingleSelect.tsx)；不从组件名推断无障碍已通过 |
| 深浅主题、颜色 token 与样式隔离 | `packages/design-system/src/css/style.css`、`_palette.css`、`src/constants/coreColorPalettes.ts` | [theme.css](../../../../src/frontend/src/styles/theme.css)；不注入设计系统全局样式 |
| 图标与可访问名称 | `packages/design-system/src/icons/README.md`、`src/components/button/IconGroup.vue` | [BackButton.tsx](../../../../src/frontend/src/shared/BackButton.tsx)；图标按钮必须带名称 |
| 国际化与宿主语言切换 | [src/locales/README.md](https://github.com/Comfy-Org/ComfyUI_frontend/blob/c62d747f378e0fa277cbb5137bffaf282598c64c/src/locales/README.md)、`src/i18n.ts` | [locale.ts](../../../../src/frontend/src/host/locale.ts)、[nodeDefinitions.ts](../../../../src/frontend/src/i18n/nodeDefinitions.ts) |
| 列表排序、拖放与键盘 | `src/components/common/DraggableList.vue`、`src/composables/usePragmaticDragAndDrop.ts` | [StoragePage.vue](../../../../src/frontend/src/features/storage/StoragePage.vue)；跨窗口拖放不假设可用 |
| 分页与大量条目 | `src/components/common/AppPagination.vue`、`src/components/common/VirtualGrid.vue` | [AssetsPanel.vue](../../../../src/frontend/src/features/assets/AssetsPanel.vue)；分页状态与取消由业务管理 |
| 文件上传与本地目录浏览 | `src/components/common/FormImageUpload.vue`、`src/extensions/core/uploadImage.ts` | [nativePicker.ts](../../../../src/frontend/src/features/storage/nativePicker.ts)、[SourceBrowser.vue](../../../../src/frontend/src/features/assets/SourceBrowser.vue)；区分浏览器文件与服务端路径 |
| 存储离线与路径失效提示 | `src/platform/workflowErrors/missingMedia/components/MissingMediaCard.vue` | [StorageError.vue](../../../../src/frontend/src/features/storage/StorageError.vue)、[LibraryError.vue](../../../../src/frontend/src/features/assets/LibraryError.vue)；保留业务错误码 |
| 同名冲突与并发修改 | `src/workbench/extensions/manager/components/manager/NodeConflictDialogContent.vue` 仅作交互参考 | [CatalogProjects.vue](../../../../src/frontend/src/features/assets/CatalogProjects.vue)；宿主节点冲突不等于文件冲突 |

## 节点、画布与执行

| 需求 | 目标版本官方路径 | 项目入口与边界 |
| --- | --- | --- |
| 节点普通参数、输入与输出端口 | [节点接口](../../../../docs/development.md#节点接口)；`src/renderer/extensions/vueNodes/components/NodeSlots.vue` | [extract_file.py](../../../../src/astrophoto/nodes/extract_file.py) |
| 节点 Widget 与前端扩展钩子 | [官方扩展文档](https://github.com/Comfy-Org/ComfyUI_frontend/blob/c62d747f378e0fa277cbb5137bffaf282598c64c/docs/extensions/README.md)、[core.md](https://github.com/Comfy-Org/ComfyUI_frontend/blob/c62d747f378e0fa277cbb5137bffaf282598c64c/docs/extensions/core.md) | [fileWidgets.tsx](../../../../src/frontend/src/node_components/fileWidgets.tsx) |
| 自定义 DOM Widget 挂载、释放与几何 | [development.md](https://github.com/Comfy-Org/ComfyUI_frontend/blob/c62d747f378e0fa277cbb5137bffaf282598c64c/docs/extensions/development.md)、`src/scripts/domWidget.ts`、`docs/extensions/node-geometry-migration.md` | [mountWidget.ts](../../../../src/frontend/src/host/mountWidget.ts)、[domWidgetMounts.ts](../../../../src/frontend/src/host/domWidgetMounts.ts)；区分请求尺寸与实际边界，卸载时清理 observer |
| 节点缩放、折叠下的 DOM Widget | `src/renderer/extensions/vueNodes/widgets/components/WidgetDOM.vue`、`WidgetGrid.vue` | [NodePreview.tsx](../../../../src/frontend/src/node_components/preview/NodePreview.tsx) |
| 参数随选项显示、禁用或恢复 | `docs/extensions/widgets-migration.md`、`docs/extensions/widget-value-recipe-book.md` | Widget 隐藏不等于端口隐藏 |
| 连线拖动、替换、断开与回调 | `docs/extensions/connection-callbacks-migration.md`、`src/lib/litegraph/src/LGraphNode.ts` | [canvasActions.ts](../../../../src/frontend/src/host/canvasActions.ts)；使用宿主图接口，不直接改连线镜像 |
| 节点帮助、换行与禁用提示 | `docs/extensions/tooltip-migration.md`、`src/renderer/extensions/vueNodes/composables/useNodeTooltips.ts` | 节点参数 helper 规范；禁用控件是否可触发提示须单独确认 |
| 上游执行、进度、取消与重连 | `src/scripts/api.ts`、`src/stores/executionStore.ts`、`src/components/queue/QueueInlineProgress.vue` | [runFileNode.ts](../../../../src/frontend/src/host/runFileNode.ts)、[TaskPanel.vue](../../../../src/frontend/src/features/tasks/TaskPanel.vue)；宿主队列与业务任务分别取消 |
| 节点执行错误与端口错误 | `src/stores/executionErrorStore.ts`、`src/components/rightSidePanel/errors/executionItemList.ts` | [NodeErrorDetails.tsx](../../../../src/frontend/src/features/nodes/errors/NodeErrorDetails.tsx)、[notify.ts](../../../../src/frontend/src/host/notify.ts) |
| 图像预览、加载与多图 | `src/renderer/extensions/vueNodes/components/ImagePreview.vue` 及对应测试 | [NodePreview.tsx](../../../../src/frontend/src/node_components/preview/NodePreview.tsx) |
| 大图、视频与音频预览 | `src/components/common/ImageLightbox.vue`、`src/renderer/extensions/vueNodes/VideoPreview.vue` | 组件包 `media/ZoomPane`、`media/VideoPreview`；通用媒体控件不代表支持 FITS 转换 |
| 图像平移缩放与裁剪坐标 | `src/components/ui/ZoomPane.vue`、`src/composables/element/useCanvasPositionConversion.ts` | [Inspector.tsx](../../../../src/frontend/src/node_components/preview/Inspector.tsx)；图像像素与画布坐标分开处理 |
| 图像比较、分割与同步缩放 | `src/renderer/extensions/vueNodes/widgets/components/WidgetImageCompare.vue`、`src/lib/litegraph/src/widgets/ImageCompareWidget.ts` | [Inspector.tsx](../../../../src/frontend/src/node_components/preview/Inspector.tsx)；FITS 与通道对齐由业务负责 |
| 从素材或节点目录拖入画布 | `src/platform/assets/utils/assetDragUtil.ts`、`src/components/graph/NodeDragPreview.vue`、`src/lib/litegraph/src/LGraphCanvas.ts` | [dragDrop.ts](../../../../src/frontend/src/host/dragDrop.ts)、[NodesPage.tsx](../../../../src/frontend/src/features/nodes/NodesPage.tsx)；核对所用坐标方法的公开类型 |
| 节点目录树、书签与键盘 | `src/components/common/TreeExplorerV2.vue`、`src/components/sidebar/tabs/nodeLibrary/NodeBookmarkTreeExplorer.vue` | [NodeTree.tsx](../../../../src/frontend/src/features/nodes/NodeTree.tsx) |
| 自动补全、异步搜索与输入法 | `src/components/searchbox/v2/NodeSearchInput.vue`、`src/components/ui/select/useSelectSearch.ts` | [SearchField.tsx](../../../../src/frontend/src/shared/SearchField.tsx)；虚拟呈现不等于服务端分页 |
| 工作流保存、未保存状态与撤销 | 宿主内部 `src/components/widgetHistory/WidgetHistoryButtons.vue` 仅作行为参考 | [workflowActions.ts](../../../../src/frontend/src/host/workflowActions.ts)、[canvasBridge.ts](../../../../src/frontend/src/host/canvasBridge.ts)；不直接导入内部 store |
| 静态节点翻译与语言切换 | [src/locales/README.md](https://github.com/Comfy-Org/ComfyUI_frontend/blob/c62d747f378e0fa277cbb5137bffaf282598c64c/src/locales/README.md)、`src/core/graph/nodeDef/ComfyNodeDefImpl.ts` | [nodeDefinitions.ts](../../../../src/frontend/src/i18n/nodeDefinitions.ts)、[node_locales.py](../../../../scripts/node_locales.py) |

查看目标宿主版本源码：

```powershell
git -C reference/ComfyUI_frontend show v1.59.6:src/components/common/FormItem.vue
git -C reference/ComfyUI_frontend show v1.59.6:src/components/sidebar/tabs/SidebarTabTemplate.vue
git -C reference/ComfyUI_frontend show v1.59.6:docs/extensions/core.md
```

# ComfyUI 宿主界面路由

宿主版本为 ComfyUI 0.46.0、Frontend 1.59.6。官方参考仓库默认分支可能不同；以下官方源码路径使用 `v1.59.6` tag 查看。

需要进一步定位连线、Widget、画布、工作流、媒体、任务、键盘或扩展生命周期的具体问题时，继续查阅[宿主交互详细路由](host-interactions.md)。

| 需求 | 官方引导或目标版本源码 | 项目实例 |
|---|---|---|
| 节点普通参数、输入和输出端口 | [节点输入专题](../../comfyui/references/node-inputs.md)、[节点输出专题](../../comfyui/references/node-outputs.md)；`src/renderer/extensions/vueNodes/components/NodeSlots.vue` | [bad_pixels.py](../../../../extension/siril/nodes/bad_pixels.py) |
| 节点 Widget、前端扩展钩子 | [官方扩展文档](../../../../reference/ComfyUI_frontend/docs/extensions/README.md)、[前端扩展专题](../../comfyui/references/node-frontend.md) | [fitsSource.tsx](../../../../frontend/src/features/nodes/sources/fitsSource.tsx) |
| 自定义 DOM Widget 挂载、释放 | [官方扩展开发指南](../../../../reference/ComfyUI_frontend/docs/extensions/development.md)、[前端扩展专题](../../comfyui/references/node-frontend.md) | [mountWidget.ts](../../../../frontend/src/host/mountWidget.ts)、[domWidgetMounts.ts](../../../../frontend/src/host/domWidgetMounts.ts) |
| 侧栏注册 | [前端扩展专题：Sidebar Tabs](../../comfyui/references/node-frontend.md) | [sidebar.ts](../../../../frontend/src/host/sidebar.ts) |
| 宿主 toast 和事件反馈 | [前端扩展专题：Toast Notifications](../../comfyui/references/node-frontend.md) | [notify.ts](../../../../frontend/src/host/notify.ts) |
| 上游连接、节点执行和输出 | [执行生命周期](../../comfyui/references/node-lifecycle.md)、[节点输出](../../comfyui/references/node-outputs.md) | [runFileNode.ts](../../../../frontend/src/host/runFileNode.ts) |
| 显示预览、前后对比 | 宿主源码 `src/renderer/extensions/vueNodes/components/ImagePreview.vue`；按钮及面板组件见[组件路由](components.md) | [NodePreview.tsx](../../../../frontend/src/features/nodes/preview/NodePreview.tsx)、[Inspector.tsx](../../../../frontend/src/features/nodes/preview/Inspector.tsx) |
| 图像区域拖动、裁剪 | 宿主指针事件与 DOM Widget，见[前端扩展专题](../../comfyui/references/node-frontend.md) | [CropRegion.tsx](../../../../extension/siril/frontend/CropRegion.tsx) |
| 节点参数帮助 | 宿主源码 `src/renderer/extensions/vueNodes/composables/useNodeTooltips.ts`；项目内容见 [参数 helper 规范](../../node-develop/references/node-plan.md#参数-helper-规范与示例) | [bad_pixels.py](../../../../extension/siril/nodes/bad_pixels.py) |
| 长任务进度、取消、失败与重试 | 宿主源码 `src/components/queue/QueueInlineProgress.vue`、`src/renderer/extensions/vueNodes/execution/useNodeExecutionState.ts`；扩展事件见[前端扩展专题](../../comfyui/references/node-frontend.md) 的 API Events | [TaskPanel.vue](../../../../frontend/src/features/tasks/TaskPanel.vue)、[OperationProgress.vue](../../../../frontend/src/features/storage/OperationProgress.vue)；项目使用原生 `progress`，不假定组件包有 Progress |
| 节点执行错误和端口错误 | 宿主源码 `src/stores/executionErrorStore.ts`、`src/components/rightSidePanel/errors/executionItemList.ts`；公开错误状态查[前端扩展专题](../../comfyui/references/node-frontend.md) | [runFileNode.ts](../../../../frontend/src/host/runFileNode.ts)、[notify.ts](../../../../frontend/src/host/notify.ts) |
| 从素材或节点目录拖入画布 | 宿主源码 `src/platform/assets/utils/assetDragUtil.ts`、`src/components/graph/NodeDragPreview.vue` | [dragDrop.ts](../../../../frontend/src/host/dragDrop.ts)、[NodesPage.tsx](../../../../frontend/src/features/nodes/NodesPage.tsx) |
| 列表排序与键盘操作 | 宿主源码 `src/components/common/DraggableList.vue` | [StoragePage.vue](../../../../frontend/src/features/storage/StoragePage.vue) |
| 分页、虚拟列表、大量条目 | 组件包分页见[组件路由](components.md)；宿主源码 `src/components/common/VirtualGrid.vue`、`src/components/common/AppPagination.vue` | [素材面板](../../../../frontend/src/features/assets/AssetsPanel.vue)、[节点目录](../../../../frontend/src/features/nodes/NodesPage.tsx)；分页状态和取消请求由业务管理 |
| 文件上传与本地文件夹浏览 | 宿主源码 `src/components/common/FormImageUpload.vue`、`src/extensions/core/uploadImage.ts` | [nativePicker.ts](../../../../frontend/src/features/storage/nativePicker.ts)、[fitsSource.tsx](../../../../frontend/src/features/nodes/sources/fitsSource.tsx)、[SourceBrowser.vue](../../../../frontend/src/features/assets/SourceBrowser.vue)；区分浏览器文件与服务端路径 |
| 对话框、危险操作及未保存确认 | [前端扩展专题](../../comfyui/references/node-frontend.md) 的 Dialogs；宿主源码 `src/components/dialog/content/ConfirmationDialogContent.vue` | [useMutation.ts](../../../../frontend/src/host/dialog.ts)、[Sidebar.tsx](../../../../frontend/src/features/sidebar/Sidebar.tsx) |
| 命令、快捷键和菜单扩展 | [官方扩展文档](../../../../reference/ComfyUI_frontend/docs/extensions/core.md)、[前端扩展专题](../../comfyui/references/node-frontend.md) 的 Commands / Keybindings；内部源码 `src/platform/keybindings/keybindingService.ts`、`src/stores/commandStore.ts` | 查找现有项目命令注册；使用公开扩展接口 |
| 画布坐标、指针、触控与旧版画布 | [官方 Canvas Pointer API](https://docs.comfy.org/custom-nodes/js/canvas-pointer-api)；宿主源码 `src/lib/litegraph/src/LGraphCanvas.ts`、`src/renderer/core/canvas/interaction/canvasPointerEvent.ts` | [dragDrop.ts](../../../../frontend/src/host/dragDrop.ts)、[CropRegion.tsx](../../../../extension/siril/frontend/CropRegion.tsx) |
| 深浅主题、颜色 token 和样式隔离 | 宿主源码 `src/constants/coreColorPalettes.ts`、`src/services/colorPaletteService.ts`、`packages/design-system/src/css/` | [theme.css](../../../../frontend/src/styles/theme.css)、[前端架构](../../../../docs/architecture/frontend.md) |
| 图标与可访问名称 | 宿主源码 `packages/design-system/src/icons/README.md`、`src/components/button/IconGroup.vue` | [BackButton.tsx](../../../../frontend/src/shared/BackButton.tsx) |
| 国际化、宿主语言切换 | 宿主源码 `src/locales/README.md`、`src/i18n.ts` | [locale.ts](../../../../frontend/src/host/locale.ts)、[nodeDefinitions.ts](../../../../frontend/src/i18n/nodeDefinitions.ts) |
| 工作流保存、未保存状态与撤销 | [前端扩展专题](../../comfyui/references/node-frontend.md)；宿主内部 `src/components/widgetHistory/WidgetHistoryButtons.vue` 仅作行为参考 | [workflowActions.ts](../../../../frontend/src/host/workflowActions.ts)、[canvasActions.ts](../../../../frontend/src/host/canvasActions.ts) |
| 浮层层级、焦点与键盘导航 | 对应组件的官方源码及测试；宿主源码 `src/components/ui/tooltip/README.md` | [Inspector.tsx](../../../../frontend/src/features/nodes/preview/Inspector.tsx)、[StoragePage.vue](../../../../frontend/src/features/storage/StoragePage.vue) |

查看目标宿主版本源码：

```powershell
git -C reference/ComfyUI_frontend show v1.59.6:src/renderer/extensions/vueNodes/components/NodeSlots.vue
git -C reference/ComfyUI_frontend show v1.59.6:src/renderer/extensions/vueNodes/components/ImagePreview.vue
git -C reference/ComfyUI_frontend show v1.59.6:docs/extensions/core.md
```

按需求替换源码路径。宿主内部 Vue 组件仅作行为和设计参考；是否能直接使用由公开扩展接口和已发布组件包决定。节点图像预览和裁剪选区的业务行为由现有项目代码负责。

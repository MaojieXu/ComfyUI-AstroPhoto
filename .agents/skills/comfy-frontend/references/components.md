# 官方组件路由

先按场景查本表，再看项目实例。组件包为项目安装的 `@comfyorg/design-system 1.2.0`；使用前查看对应 `frontend/node_modules/@comfyorg/design-system/dist/<目录>/*.vue.d.ts` 和 `frontend/node_modules/@comfyorg/design-system/package.json` 的导出。官方参考源码的默认分支可能比宿主更新，不等同于当前安装包。

官方组件总入口：[ComfyUI Frontend 官方仓库](https://github.com/Comfy-Org/ComfyUI_frontend) 的 `packages/design-system`。源码用于理解 API 和行为；组件是否可导入以已安装包的导出和类型为准。

| 需求 | 官方组件目录 | 项目实例 |
|---|---|---|
| 操作按钮、图标按钮 | `button` | [AssetsPanel.vue](../../../../frontend/src/features/assets/AssetsPanel.vue) |
| 文本、数值、多行输入 | `input`、`number-field`、`textarea` | [equipmentFields.tsx](../../../../frontend/src/features/library/components/equipmentFields.tsx) |
| 开关、复选、单选按钮 | `switch`、`checkbox`、`radio-group` | [ImportAssets.vue](../../../../frontend/src/features/assets/ImportAssets.vue)、[StoragePage.vue](../../../../frontend/src/features/storage/StoragePage.vue) |
| 下拉单选 | `single-select` | [ComfySingleSelect.tsx](../../../../frontend/src/shared/ComfySingleSelect.tsx)；当前项目适配支持禁用单个选项 |
| 下拉多选 | `multi-select` | [ComfyMultiSelect.tsx](../../../../frontend/src/shared/ComfyMultiSelect.tsx) |
| 搜索框 | `search-input` | [SearchField.tsx](../../../../frontend/src/shared/SearchField.tsx) |
| 菜单、右键菜单、筛选和排序 | `menu` | [SearchOptions.tsx](../../../../frontend/src/shared/SearchOptions.tsx) |
| 树、分类目录 | `tree` | [NodeTree.tsx](../../../../frontend/src/features/nodes/NodeTree.tsx) |
| 导航标签 | `tab` | [SidebarTabs.tsx](../../../../frontend/src/shared/SidebarTabs.tsx) |
| 对话框、确认操作 | `dialog` | [StoragePage.vue](../../../../frontend/src/features/storage/StoragePage.vue) |
| 弹出面板 | `popover` | [AssetFilterPopover.vue](../../../../frontend/src/features/assets/AssetFilterPopover.vue) |
| 悬停帮助 | `tooltip` | [Inspector.tsx](../../../../frontend/src/features/nodes/preview/Inspector.tsx) |
| 页面错误与重试 | `message` | [Feedback.tsx](../../../../frontend/src/shared/Feedback.tsx) |
| 状态标识、加载中 | `badge`、`spinner`、`skeleton` | [TaskPanel.vue](../../../../frontend/src/features/tasks/TaskPanel.vue)、[StoragePage.vue](../../../../frontend/src/features/storage/StoragePage.vue) |
| 可调整大小的面板 | `splitter` | [Inspector.tsx](../../../../frontend/src/features/nodes/preview/Inspector.tsx) |
| 可展开分区 | `accordion` | [DetailAccordion.tsx](../../../../frontend/src/features/library/components/DetailAccordion.tsx) |
| 表格、分页、滑块、图表 | `table`、`pagination`、`slider`、`chart` | 按需求搜索项目调用 |
| 图标操作组、互斥工具和视图切换 | `button-group`、`toggle-group` | [绘图工具栏](../../../../frontend/src/features/drawing/ToolBar.vue)、[图像比较器](../../../../frontend/src/features/nodes/preview/Inspector.tsx) |
| 数字步进、旋钮、带单位的输入组 | `number-field`、`knob`、`input-group` | [设备表单](../../../../frontend/src/features/library/components/equipmentFields.tsx)；节点普通数值优先宿主 Widget |
| 标签、帮助与错误关联 | `field`、`label` | [设备表单](../../../../frontend/src/features/library/components/equipmentFields.tsx)；保留输入与错误描述关联 |
| 异步搜索、自动补全 | `search-input` 中 `AsyncSearchInput`、`SearchAutocomplete` | [SearchField.tsx](../../../../frontend/src/shared/SearchField.tsx)；按需处理请求取消、空值与输入法 |
| 筛选标签、自由标签输入 | `chip`、`tags-input` | 按需求搜索素材筛选与项目标签 |
| 信息卡片、媒体标题 | `card`、`content-card`、`media` | 按素材列表、详情场景搜索项目调用 |
| 鼠标悬停的补充内容 | `hover-card` | 参数文字提示优先 tooltip；复杂详情再查 hover-card |
| 操作确认内容 | `confirm`、`dialog` | [useMutation.ts](../../../../frontend/src/features/library/components/useMutation.ts)；宿主对话框参见[宿主路由](host-ui.md) |
| 折叠内容的动画 | `transition` | [DetailAccordion.tsx](../../../../frontend/src/features/library/components/DetailAccordion.tsx) |
| 颜色选择 | 官方宿主内部 `src/components/ui/color-picker/ColorPicker.vue`；当前已安装组件包 `dist` 中无独立 `color-picker` 导出 | [绘图工具栏](../../../../frontend/src/features/drawing/ToolBar.vue)；内部源码仅作行为参考 |
| 名称行内编辑 | `EditableText` | [CatalogProjects.vue](../../../../frontend/src/features/assets/CatalogProjects.vue)；核对 Enter、Escape、输入法和失焦行为 |
| 整块内容加载遮罩 | `LoadingOverlay` | 导入或存储场景仍保留状态文字及取消能力 |
| 节点或画布中的状态横幅 | `CanvasBanner` | [NodePreview.tsx](../../../../frontend/src/features/nodes/preview/NodePreview.tsx)；区分页面错误和事件通知 |
| 单图平移缩放 | `ZoomPane` | [Inspector.tsx](../../../../frontend/src/features/nodes/preview/Inspector.tsx)；前后图同步和对比仍由现有业务实现 |
| Markdown 说明内容 | `MarkdownText` | 先核对内容来源、链接及净化，不把任意 HTML 当作安全内容 |

具体组件的键盘、焦点恢复、禁用项和输入法行为，查看对应组件测试与项目调用；跨筛选保留多选等业务状态由调用方管理。

搜索官方使用示例及已安装包：

```powershell
rg -n '@comfyorg/design-system/(button|dialog|tooltip)' frontend/src extension
Get-ChildItem frontend/node_modules/@comfyorg/design-system/dist/tooltip
rg -n 'TooltipContent|TooltipTrigger' reference/ComfyUI_frontend/src
```

不要因为源码存在就直接从宿主内部导入；优先使用包的公开导出或现有项目适配。

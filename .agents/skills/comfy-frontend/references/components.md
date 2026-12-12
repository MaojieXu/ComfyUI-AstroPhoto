# 组件路由

按需求查宿主组件包目录、宿主源码和项目实例。选型规则（何时用哪个、能否自建）见[前端组件选型](../../../../docs/modules/frontend-components.md)；本页只负责定位。

已安装包为 `@comfyorg/design-system` 1.2.0，组件目录在 `src/frontend/node_modules/@comfyorg/design-system/dist/`。是否可导入以该包的 `package.json` 的 `exports` 和 `dist/*.vue.d.ts` 为准；参考仓库默认分支可能比宿主新，只用于理解行为。

官方组件总入口：[ComfyUI Frontend 官方仓库](https://github.com/Comfy-Org/ComfyUI_frontend) 的 `packages/design-system`，以及 `reference/ComfyUI_frontend/src/components/ui/`。

## 按需求定位

| 需求 | 包目录 | 宿主源码 | 项目实例 |
| --- | --- | --- | --- |
| 操作按钮、图标按钮 | `button` | `src/components/ui/button/` | [AssetsPanel.vue](../../../../src/frontend/src/features/assets/AssetsPanel.vue) |
| 按钮组、互斥工具、视图切换 | `button-group`、`toggle-group` | `src/components/ui/button-group/` | [Inspector.tsx](../../../../src/frontend/src/node_components/preview/Inspector.tsx) |
| 文本输入 | `input` | `src/components/ui/input/` | [equipmentFields.tsx](../../../../src/frontend/src/features/equipment/components/equipmentFields.tsx) |
| 数值输入与步进 | `number-field` | `src/components/ui/number-field/`、`src/components/common/FormNumberField.vue` | [equipmentFields.tsx](../../../../src/frontend/src/features/equipment/components/equipmentFields.tsx) |
| 多行输入 | `textarea` | `src/components/ui/textarea/` | [CatalogEditor.vue](../../../../src/frontend/src/features/assets/CatalogEditor.vue) |
| 开关 | `switch` | `src/components/ui/switch/`、`src/components/common/FormItem.vue` | [StoragePage.vue](../../../../src/frontend/src/features/storage/StoragePage.vue) |
| 复选框 | `checkbox` | `src/components/ui/checkbox/` | [ImportAssets.vue](../../../../src/frontend/src/features/assets/ImportAssets.vue) |
| 单选按钮组 | `radio-group` | `src/components/ui/radio-group/`、`src/components/common/FormRadioGroup.vue` | 按素材筛选场景查找 |
| 下拉单选 | `single-select` | `src/components/ui/single-select/`、`src/components/common/AppSingleSelect.vue` | [ComfySingleSelect.tsx](../../../../src/frontend/src/shared/ComfySingleSelect.tsx)；本项目支持单项禁用，见[例外](../../../../docs/modules/frontend-components.md#允许的自建与适配例外) |
| 下拉多选 | `multi-select` | `src/components/ui/multi-select/` | [ComfyMultiSelect.tsx](../../../../src/frontend/src/shared/ComfyMultiSelect.tsx) |
| 搜索框 | `search-input` | `src/components/ui/search-input/` | [SearchField.tsx](../../../../src/frontend/src/shared/SearchField.tsx) |
| 菜单、右键菜单、筛选排序 | `menu` | `src/components/ui/menu/`、`src/components/common/FormItem.vue` | [SearchOptions.tsx](../../../../src/frontend/src/shared/SearchOptions.tsx) |
| 树与分类目录 | `tree` | `src/components/ui/tree/`、`src/components/common/TreeExplorerV2.vue` | [NodeTree.tsx](../../../../src/frontend/src/features/nodes/NodeTree.tsx) |
| 导航标签 | `tab` | `src/components/ui/tabs/` | [SidebarTabs.tsx](../../../../src/frontend/src/shared/SidebarTabs.tsx) |
| 对话框与确认 | `dialog`、`confirm` | `src/components/ui/dialog/`、`src/components/dialog/content/ConfirmationDialogContent.vue` | [StoragePage.vue](../../../../src/frontend/src/features/storage/StoragePage.vue)、[dialog.ts](../../../../src/frontend/src/host/dialog.ts) |
| 弹出面板 | `popover` | `src/components/ui/popover/`、`src/components/common/SidebarTopArea.vue` | [AssetFilterPopover.vue](../../../../src/frontend/src/features/assets/AssetFilterPopover.vue) |
| 悬停说明 | `tooltip`、`hover-card` | `src/components/ui/tooltip/` | [Inspector.tsx](../../../../src/frontend/src/node_components/preview/Inspector.tsx) |
| 页面错误与空态 | `message` | `src/components/common/NoResultsPlaceholder.vue` | [Feedback.tsx](../../../../src/frontend/src/shared/Feedback.tsx) |
| 状态标识、加载 | `badge`、`spinner`、`skeleton` | `src/components/ui/badge/`、`src/components/sidebar/tabs/NodeLibrarySidebarTab.vue` | [TaskPanel.vue](../../../../src/frontend/src/features/tasks/TaskPanel.vue) |
| 可调整分区 | `splitter` | `src/components/ui/splitter/` | [Inspector.tsx](../../../../src/frontend/src/node_components/preview/Inspector.tsx) |
| 滑块 | `slider` | `src/components/common/InputSlider.vue` | [preview/settings.ts](../../../../src/frontend/src/node_components/preview/settings.ts) |
| 可展开分区 | 无（用 Reka Collapsible） | `src/components/ui/transition/` 仅作动画参考 | [DetailAccordion.tsx](../../../../src/frontend/src/shared/DetailAccordion.tsx) |
| 表格与分页 | `table`、`pagination` | `src/components/common/AppPagination.vue` | [AssetsPanel.vue](../../../../src/frontend/src/features/assets/AssetsPanel.vue) |
| 标签与 chip | `chip`、`tags-input` | `src/components/searchbox/SearchFilterChip.vue` | 按素材筛选场景查找 |
| 内容卡片与媒体 | `card`、`content-card`、`media` | `src/components/common/ImageLightbox.vue` | 按素材详情场景查找 |
| 设置页字段行与分组 | 无独立组件 | `src/components/common/FormItem.vue`、`src/platform/settings/components/SettingGroup.vue` | 设备与 Siril 设置页按此布局 |
| 名称行内编辑 | 无独立包导出 | 宿主内部 `EditableText` | [CatalogProjects.vue](../../../../src/frontend/src/features/assets/CatalogProjects.vue) |
| Markdown 内容 | 无独立包导出 | `packages/design-system/src/css/_markdown.css` | 先核对内容来源与净化 |

## 核对命令

```powershell
Get-ChildItem src/frontend/node_modules/@comfyorg/design-system/dist/<目录>
rg -n "@comfyorg/design-system/(button|dialog|tooltip)" frontend/src src/astrophoto_software/siril/frontend
git -C reference/ComfyUI_frontend show v1.59.6:src/components/ui/menu/menuStyles.ts
```

宿主内部组件只作行为与布局参考，不直接从宿主内部路径导入。项目已用到的导入见 `src/frontend/src/shared/designSystem.ts` 与各组件文件。

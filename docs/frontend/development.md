# 前端功能接入与 Vue 开发

[前端导航](../frontend_new.md) · [架构](architecture.md) · [组件选型](components.md) · [交付流程](../frontend_new.md#6-标准开发流程)

## 沿一次操作阅读代码

以保存设备为例，先从页面模板找到保存按钮，再沿事件处理函数查看请求和结果。

[完整请求链](../frontend_new.md#4-分层与数据流)可沿以下设备代码阅读。示例用于说明前端实现，新版设备写入仍需按实际能力接入。

| 用户动作 | 追踪位置 | 核对结果 |
| --- | --- | --- |
| 进入编辑 | [EquipmentPage](../../src/frontend_new/src/features/equipment/EquipmentPage.vue) → [DeviceForm](../../src/frontend_new/src/features/equipment/components/DeviceForm.vue) | 页面传入原记录，表单承接输入和提交 |
| 点击保存 | [useEquipmentEditor](../../src/frontend_new/src/features/equipment/composables/useEquipmentEditor.ts) → [equipmentService](../../src/frontend_new/src/features/equipment/services/equipmentService.ts) | 校验后选择创建或更新，核对提交期间的重复操作 |
| 更新记录 | [变更计算](../../src/frontend_new/src/features/equipment/model/equipmentChanges.ts) · [共享校验](../../src/frontend_new/src/features/equipment/schemas/equipmentSchema.ts) | 检查清空字段、记录版本及返回结构 |
| 处理结果 | [编辑器测试](../../src/frontend_new/src/features/equipment/composables/useEquipmentEditor.test.ts) · [页面测试](../../src/frontend_new/src/features/equipment/EquipmentPage.test.ts) | 保存成功后展示返回记录，失败保留输入，未知回执先核对 |

简单交互可以留在组件内。服务只做原样转发时，无需额外创建 Service 或 Composable。

## 接入顺序

1. 从现有页面找到输入、操作和失败时应保留的状态，按[架构](architecture.md)确定归属。
2. 对照[请求与错误](http.md)确定 Service 消费的字段及解析方式。纯计算放在 model，简单校验可与调用者相邻。
3. 在组件或 Composable 中接入[运行时](runtime.md)，明确订阅、请求和可编辑草稿分别由谁持有。
4. 按[设计规范](design.md)装配页面，结合[测试设计](../frontend_new.md#5-测试设计)验证关键行为。

## Vue 代码规范

- 单文件组件按 `<script setup lang="ts">`、`<template>`、必要的 `<style scoped>` 组织。组件用 PascalCase，Composable 用 `use` 前缀。
- 使用两个空格缩进、单引号和无分号风格。长属性列表分行，复杂分支、数据转换和多步事件处理移到脚本中。
- Props 传入数据，Emit 传出事件，双向编辑使用 `v-model`。插槽用于复用结构，同时让调用方选择内容。
- `ref`、`reactive` 保存状态，`computed` 表达派生值，`watch` 用于副作用。避免为同一个值维护多个可写副本。
- 优化前测量实际请求次数、调用频率和渲染条目数。依据瓶颈选择缓存、防抖或虚拟滚动，新增状态管理前说明现有机制的不足。用相同数据和操作复测性能及交互。
- 类型反映真实可选值。未知外部数据先缩小类型，避免使用 `any` 和无依据的类型断言。

## 国际化与字段示例

- 源码、测试、注释和 Docstring 使用英文。用户文案维护中英文资源，保留多语言测试数据。见[代码语言规范](../development.md#代码语言规范)。

下例展示字段标签和错误描述如何与输入框关联。业务模块负责提供校验结果。

```vue
<FormItem
  id="equipment-name"
  v-slot="{ control }"
  :label="t('name')"
  :error="nameError"
  required
>
  <Input v-model="name" v-bind="control" />
</FormItem>
```

## 宿主扩展与节点

先区分宿主公开扩展钩子和内部渲染实现。以下路径相对 `reference/ComfyUI_frontend/`，用于查找源码，不表示新版已交付这些功能。

挂载 DOM Widget 时明确 Vue 实例、监听器和请求的所有者。节点移除时卸载视图、解绑、取消失效读取，并保留宿主原有清理。检查缩放、折叠和重新挂载，核对控件值与工作流序列化结果。定位执行错误时区分原始执行节点 ID、当前画布节点 ID 和运行的 `prompt_id`，不要只按显示名称匹配。

| 任务 | 宿主源码或指南 |
| --- | --- |
| 节点普通参数、输入与输出端口 | [节点接口](../modules/software.md#节点结构)；`src/renderer/extensions/vueNodes/components/NodeSlots.vue` |
| 节点 Widget 与前端扩展钩子 | [官方扩展文档](../../reference/ComfyUI_frontend/docs/extensions/README.md)、[core.md](../../reference/ComfyUI_frontend/docs/extensions/core.md) |
| 自定义 DOM Widget 挂载、释放与几何 | [development.md](../../reference/ComfyUI_frontend/docs/extensions/development.md)、`src/scripts/domWidget.ts`、`docs/extensions/node-geometry-migration.md` |
| 节点缩放、折叠下的 DOM Widget | `src/renderer/extensions/vueNodes/widgets/components/WidgetDOM.vue`、`WidgetGrid.vue` |
| 参数随选项显示、禁用或恢复 | `docs/extensions/widgets-migration.md`、`docs/extensions/widget-value-recipe-book.md` |
| 连线拖动、替换、断开与回调 | `docs/extensions/connection-callbacks-migration.md`、`src/lib/litegraph/src/LGraphNode.ts` |
| 节点帮助、换行与禁用提示 | `docs/extensions/tooltip-migration.md`、`src/renderer/extensions/vueNodes/composables/useNodeTooltips.ts` |
| 上游执行、进度、取消与重连 | `src/scripts/api.ts`、`src/stores/executionStore.ts`、`src/components/queue/QueueInlineProgress.vue` |
| 节点执行错误与端口错误 | `src/stores/executionErrorStore.ts`、`src/components/rightSidePanel/errors/executionItemList.ts` |
| 图像预览、加载与多图 | `src/renderer/extensions/vueNodes/components/ImagePreview.vue` 及对应测试 |
| 大图、视频与音频预览 | `src/components/common/ImageLightbox.vue`、`src/renderer/extensions/vueNodes/VideoPreview.vue` |
| 图像平移缩放与裁剪坐标 | `src/components/ui/ZoomPane.vue`、`src/composables/element/useCanvasPositionConversion.ts` |
| 图像比较、分割与同步缩放 | `src/renderer/extensions/vueNodes/widgets/components/WidgetImageCompare.vue`、`src/lib/litegraph/src/widgets/ImageCompareWidget.ts` |
| 从素材或节点目录拖入画布 | `src/platform/assets/utils/assetDragUtil.ts`、`src/components/graph/NodeDragPreview.vue`、`src/lib/litegraph/src/LGraphCanvas.ts` |
| 节点目录树、书签与键盘 | `src/components/common/TreeExplorerV2.vue`、`src/components/sidebar/tabs/nodeLibrary/NodeBookmarkTreeExplorer.vue` |
| 自动补全、异步搜索与输入法 | `src/components/searchbox/v2/NodeSearchInput.vue`、`src/components/ui/select/useSelectSearch.ts` |
| 工作流保存、未保存状态与撤销 | 宿主内部 `src/components/widgetHistory/WidgetHistoryButtons.vue` 仅作行为参考 |
| 静态节点翻译与语言切换 | [src/locales/README.md](../../reference/ComfyUI_frontend/src/locales/README.md)、`src/core/graph/nodeDef/ComfyNodeDefImpl.ts` |

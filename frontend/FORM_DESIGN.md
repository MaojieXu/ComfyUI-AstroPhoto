# AstroPhoto 表单开发指南

本指南记录 ComfyUI 官方设置组、开关、数字框和滑块的实现，供 AstroPhoto 表单开发参考。

## 参考版本

- ComfyUI Frontend：项目本地参考源码版本 1.59.6，见 [package.json](../reference/ComfyUI_frontend/package.json)。
- 官方内部源码用于理解实现；实际复用前应核对已安装的 `@comfyorg/design-system` 公开导出和项目现有适配，不直接从宿主内部路径导入。

## 设置组：开发模式

官方实现链路：设置声明 → 分组容器 → 单个设置 → 按类型选择控件 → 开关。

1. [coreSettings.ts](../reference/ComfyUI_frontend/src/platform/settings/constants/coreSettings.ts)：`Comfy.DevMode` 声明为布尔类型，默认值为 `false`；中文说明在 [settings.json](../reference/ComfyUI_frontend/src/locales/zh/settings.json)。
2. [SettingsPanel.vue](../reference/ComfyUI_frontend/src/platform/settings/components/SettingsPanel.vue) 渲染设置组；[SettingGroup.vue](../reference/ComfyUI_frontend/src/platform/settings/components/SettingGroup.vue) 用 `h3.text-base` 表示组标题，分隔线使用 `my-8 border-t`，每项使用 `mb-3`。
3. [SettingItem.vue](../reference/ComfyUI_frontend/src/platform/settings/components/SettingItem.vue) 将声明传入 `FormItem`；[FormItem.vue](../reference/ComfyUI_frontend/src/components/common/FormItem.vue) 用 `flex min-h-8 items-center gap-2` 排列，标签使用 `text-sm text-muted-foreground`，布尔类型选择 `Switch`。
4. [Switch.vue](../reference/ComfyUI_frontend/src/components/ui/switch/Switch.vue) 使用 Reka 的 `SwitchRoot` / `SwitchThumb`；轨道、滑块、选中、禁用和焦点样式由组件声明。实际复用优先核对设计系统公开的 Switch。

## 字体：已核查与待核查

- [style.css](../reference/ComfyUI_frontend/packages/design-system/src/css/style.css) 在 `body` 声明 `font-family: Inter, Arial, sans-serif`。
- [fonts.css](../reference/ComfyUI_frontend/packages/design-system/src/css/fonts.css) 声明 Inter 拉丁字符字体文件及 `100 900` 字重范围；中文的实际回退字体取决于系统和浏览器。
- 标题的 `text-base`、标签的 `text-sm` 是源码类名；最终字号、字重和行高还需核对构建后的 CSS、继承以及实际宿主渲染。不能仅凭截图将某个具体字重或中文字体当作官方固定值。

## 数值设置：缓存限额

官方 [FormNumberField.vue](../reference/ComfyUI_frontend/src/components/common/FormNumberField.vue) 组合数字输入及加减按钮，默认宽度为 `w-32`。AstroPhoto 缓存限额使用已安装设计系统公开的 `NumberField` 及其输入、加减组件，保留输入完成后的自动保存。缓存设置的标题、标签和间距按官方设置组及表单行的源码调整；宿主中的实际字号、字重和布局仍需用户预览核对。

## 滑块与数字框：编辑令牌权重

[editAttention.ts](../reference/ComfyUI_frontend/src/extensions/core/editAttention.ts) 将「Ctrl+上/下 精度」声明为 `Comfy.EditAttention.Delta`，类型为 `slider`，范围为 0.01 至 0.5，步长 0.01，此版本源码的默认值为 0.05。

[FormItem.vue](../reference/ComfyUI_frontend/src/components/common/FormItem.vue) 将 `slider` 类型交给 [InputSlider.vue](../reference/ComfyUI_frontend/src/components/common/InputSlider.vue)。后者用 `flex items-center gap-2` 排列左侧 `w-20` 的滑块和右侧 `w-32` 的数字框。两者共用同一个值和范围，数字框按步长对齐，最多显示三位小数。

[Slider.vue](../reference/ComfyUI_frontend/src/components/ui/slider/Slider.vue) 定义轨道、填充和滑块。[FormNumberField.vue](../reference/ComfyUI_frontend/src/components/common/FormNumberField.vue) 排列减号、输入框和加号。数字框外壳为 `h-10 rounded-lg bg-secondary`，输入值使用 `text-center text-base`。这些类来自 [NumberField.vue](../reference/ComfyUI_frontend/src/components/ui/number-field/NumberField.vue) 和 [NumberFieldInput.vue](../reference/ComfyUI_frontend/src/components/ui/number-field/NumberFieldInput.vue)。

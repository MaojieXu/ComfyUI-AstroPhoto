# 前端组件选型

本页拥有「用哪个组件」和「什么情况才允许自建」的判定规则。字体、字号、间距、尺寸与颜色取值见[宿主视觉基线](frontend-design.md)，宿主能力定位与项目实例见 [comfy-frontend 组件路由](../../.agents/skills/comfy-frontend/references/components.md)。

## 选型顺序

按以下顺序取第一个可行项，不得跳级：

1. **宿主原生能力**。节点参数优先原生 Widget，界面优先宿主已有交互（侧栏、对话框、通知、设置页布局）。
2. **已安装设计系统公开组件**。`@comfyorg/design-system` 1.2.0 的公开导出；可用性以包内 `dist` 与 `package.json` 的 `exports` 为准。
3. **项目适配包装**。宿主组件缺一项必要能力时，在 `src/frontend/src/shared/` 或 `src/frontend/src/vendor/comfyui/` 包装或复制，并登记来源版本与差异。
4. **自建实现**。仅限下文例外清单；新增例外需在本文登记成立条件。

## 按控件的判定要点

| 需求 | 使用 | 判定要点 |
| --- | --- | --- |
| 操作 | `Button` 的 `variant` 与 `size` | 只按角色选变体：主操作 `primary`、其余 `secondary`、纯文字 `textonly`/`muted-textonly`、不可逆操作用 `destructive`。不新增按钮样式 |
| 图标按钮 | `Button` 的 `icon`、`icon-sm`、`icon-lg` | 必须提供可访问名称；图标用宿主 Lucide 类名，不新增 SVG 资源 |
| 文本与数值输入 | `Input`、`NumberField` | 单行表单用 `Input` 默认高度；紧凑行内输入用作用域类降高，不加新组件 |
| 多行文本 | `Textarea` | 保留最小高度与错误描述关联 |
| 布尔开关 | `Switch` | 立即生效的开关；需要显式提交的选项改用 `Checkbox` |
| 多项勾选 | `Checkbox` | 整行可选时把行绑定到同一 label，不放大点击区域到相邻控件 |
| 互斥选项（少量） | `RadioGroup` | 仅当选项不超过 4 个且需要同时可见时使用；宿主设置页的 combo 类型用 `SingleSelect`，需求写明「下拉」时以下拉为先 |
| 下拉单选 | `SingleSelect` | 选项多、需要搜索或需要保持触发器宽度；不得用原生 `select` 另造样式 |
| 下拉多选 | `MultiSelect` | 选中项需要以 chip 或计数呈现时 |
| 搜索 | `SearchInput` | 保留输入法组合保护、清除与防抖；不把虚拟呈现当服务端分页 |
| 菜单与右键菜单 | `Menu`、`MenuRadioGroup` | 选项选择后关闭；需要连续筛选时才保持打开 |
| 目录与分类 | `Tree`、`TreeItem` | 缩进、选中与键盘按组件实现；行内额外交互用插槽 |
| 分页切换 | `TabList`、`Tab` | 顶层视图切换；同一页面只用一组 Tab |
| 对话框 | `Dialog` | 需要用户确认或阻断流程；普通补充信息用 `Popover` |
| 弹出面板 | `Popover` | 点击触发，需处理外部点击与视口溢出 |
| 悬停说明 | `Tooltip` | 单行补充；带交互内容的说明用 `HoverCard` |
| 错误与空态 | `Message`、项目 `Feedback` | 页面级错误带重试；字段校验留在输入旁 |
| 状态标识 | `Badge` | 状态用文字表达，颜色只做强化 |
| 加载 | `Spinner`、`Skeleton` | 列表用骨架，页面级用居中 spinner |
| 可调整分区 | `Splitter` | 可拖动分隔；非拖动分区用固定布局 |
| 可展开分区 | 项目 `DetailAccordion` | 折叠后内容保持挂载 |
| 进度 | 原生 `progress` | 已安装包无 `Progress` 组件 |

## 尺寸与变体的选择

- 设置字段行里的控件高 40（`Input` 默认、`NumberField`、`SingleSelect` 的 `lg`）；字段行最小高 32 是下限，不是控件高度。
- Tab、菜单项、行内按钮用 32 高（`Button` 与 `Tab` 的 `md`）；行内图标按钮用 `icon-sm` 或 `icon`。
- 同一表单内不混用 32 与 40 两种输入高度；同行只有开关、复选等小控件时按基线取 24 与 16。
- 需要强调层级时改字号档位或位置，不改字重和颜色族。

## 隐性约束

- 设计系统部分组件的根节点是 fragment（如 `SingleSelect` 的触发器），项目 scoped 样式必须用 `:deep()` 才能命中，否则宽度、间距规则会静默失效。
- 需要单项禁用时用项目 `ComfySingleSelect`，它补的是已安装包缺失的 `disabled` 与内容类能力；其余情况直接用设计系统 `SingleSelect`。

## 允许的自建与适配例外

| 例外 | 原因 | 成立条件 |
| --- | --- | --- |
| `src/frontend/src/vendor/comfyui/single-select`、`select` | 已安装包 1.2.0 的 `SelectOption` 只有 `name`/`value`，缺少单项 `disabled` 与内容类覆写，设备历史数据需要禁用不可选设备 | 上游导出该能力后删除复制的实现 |
| `src/frontend/src/shared/DetailAccordion.tsx` | 用 Reka Collapsible 管理展开与 ARIA，并保持折叠后内容挂载 | 设计系统 Accordion 支持保持挂载后可替换 |
| 项目树行交互 | 行同时承载拖放、书签、拖入画布，设计系统 `TreeItem` 无对应插槽与键盘语义 | 宿主提供等效能力后复核 |
| 图标 | 语义在 Lucide 集中无等价物 | 新图标先找等价物，保留项登记在图标检查中 |

例外之外出现自绘按钮、输入框、下拉或第二套控件样式，按缺陷处理。

## 禁止

- 在 `src/frontend/src/`、`src/astrophoto_software/siril/frontend/` 内自行实现与宿主重复的按钮、输入、下拉、菜单、对话框。
- 从宿主内部路径导入组件；只能使用设计系统包的公开导出，或用 vendored 副本并登记来源。
- 把设计系统的全局样式注入宿主，或覆盖宿主全局 token。
- 为单个组件新增颜色 token、字号档位或圆角值。
- 用工具类改组件尺寸却不在宿主构建 CSS 中确认该类存在。
- 再引入 `ap-native-button`、`ap-native-input` 这类豁免类，或给 `button`、`input` 加全局默认样式；需要宿主形态时用[项目作用域控件类](frontend-design.md#项目作用域控件类)。

## 组件包可用性核对

已安装包为准，参考源码只用于理解行为；参考仓库默认分支可能比宿主更新。

```powershell
Get-ChildItem src/frontend/node_modules/@comfyorg/design-system/dist/<目录>
Select-String -Path src/frontend/node_modules/@comfyorg/design-system/package.json -Pattern 'exports'
git -C reference/ComfyUI_frontend show v1.59.6:packages/design-system/src/button.variants.ts
```

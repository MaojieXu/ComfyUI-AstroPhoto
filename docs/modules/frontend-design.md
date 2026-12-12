# 宿主视觉基线

本页拥有 AstroPhoto 界面在目标宿主下的字体、字号、字重、行高、间距、控件尺寸、圆角与颜色取值。宿主边界与交互契约见[前端模块](frontend.md)，组件选型见[组件选型](frontend-components.md)。

## 基线与核对方式

- 目标依据：ComfyUI 0.46.0、ComfyUI Frontend 1.59.6、`@comfyorg/design-system` 1.2.0。`reference/ComfyUI_frontend` 取 `v1.59.6`（提交 `c62d747`），与宿主版本对应。
- 取值来源分三层：`packages/design-system/src/css/`（字体、token、调色板）、宿主组件类名（布局与控件尺寸）、真实宿主截图（可见层级与密度）。三者冲突时以宿主实现在当前版本的渲染为准。
- 本页记录静态映射。深浅主题对比度、窄尺寸折行和控件实际渲染由用户预览确认，不作为本页已验收的结论。
- 宿主升级后重新核对本页取值并更新来源路径。

## 字体

| 用途 | 取值 | 来源 |
| --- | --- | --- |
| 界面正文与控件 | `Inter, Arial, sans-serif` | `packages/design-system/src/css/style.css` 的 `body` |
| 字体文件 | 宿主自托管 `Inter` 可变字重 woff2（100–900） | `packages/design-system/src/css/fonts.css` |
| 等宽文本 | `--font-mono` | `style.css` |
| 品牌与营销按钮 | `--font-formula`（`PP Formula`） | `_palette.css`、`button.variants.ts` 的 `brand` 尺寸 |

根字号为浏览器默认 16px，宿主不覆盖。不引入其他字体族，不用 `system-ui` 替代 Inter，不回退到自定义字体栈。

## 字号阶梯

| 档位 | 字号 | 行高 | 宿主用途 |
| --- | --- | --- | --- |
| `text-3xs` | 9px | 16px | 徽标数字等极小标注 |
| `text-2xs` | 10px | 16px | 节点内紧凑标注 |
| `text-xs` | 12px | 16px | 搜索输入文字、`sm`/`md` 按钮、分区小标题、下拉 `md` 触发器的选中值 |
| `text-sm` | 14px | 20px | 字段标签、菜单项、树行、导航项、Tab、输入框、对话框正文、`lg` 按钮 |
| `text-base` | 16px | 24px | 设置分组标题与页头标题，字重 700 |
| `text-lg` | 18px | 28px | 面向消费者的营销页；AstroPhoto 不使用 |

不加自定义档位。同一角色的文字共用一档，不为单个元素新造字号。

## 字重与行高

- 正文、字段标签、菜单项、树行为 400。
- 按钮用 `font-medium`（500）；侧栏分区小标题用 500 加 `uppercase`。
- 侧栏标题、页头标题、设置分组标题与左导航分区标题用 `font-bold`（700）。宿主构建 CSS 不包含 Tailwind preflight，标题元素走浏览器默认的粗体，因此 700 是与宿主对齐的值，不要写成 500 或 600。
- 层级靠字号档位与位置表达，不靠 500/600 这类中间字重。
- 不使用 600、800 等自定义字重；强调优先靠层级、位置和颜色，不靠加粗。
- 行高随字号档位走，不写 `1.3`、`1.5` 之类任意值覆盖。

## 间距节奏

间距基数为 4px，常用 4 / 8 / 12 / 16 / 24 / 32。宿主既定组合：

| 位置 | 取值 | 来源 |
| --- | --- | --- |
| 设置字段行 | 最小高 32，标签与控件间距 8 | `src/components/common/FormItem.vue` |
| 设置项之间 | 下外边距 12 | `src/platform/settings/components/SettingGroup.vue` |
| 设置分组之间 | 上下外边距 32，中间 1px 上边框 | 同上 |
| 侧栏页头 | 最小高 64，左右内距 16，下边框 1px | `src/components/sidebar/tabs/SidebarTabTemplate.vue` |
| 侧栏搜索行 | 左右 16、上下 8，元素间距 8 | `src/components/common/SidebarTopArea.vue` |
| 树行 | 上下 8、图标与文字间距 12、右侧 8；缩进 `8 + (层级 - 1) * 24` | `src/components/ui/tree/treeStyles.ts` |
| 菜单面板 | 内边距 4，最小宽度 192 | `src/components/ui/menu/menuStyles.ts` |
| 菜单项 | 上下 6、左右 12，最小高 32 | 同上 |
| 图标按钮组 | 元素间距 8 | `Button` 基础类的 `gap-2` |

组内间距不得大于组间间距。不新增 3、5、6 之类非阶梯值，也不为单个页面微调全局节奏。

## 控件尺寸与圆角

圆角阶梯取 Tailwind 默认值：`sm` 4、`md` 6、`lg` 8、`xl` 12、`2xl` 16，圆形用 `rounded-full`。

| 控件 | 尺寸 | 圆角 | 文字 | 来源 |
| --- | --- | --- | --- | --- |
| 按钮 `sm` | 高 24，左右 8 | 4 | 12px | `packages/design-system/src/button.variants.ts` |
| 按钮 `md`（默认） | 高 32，内距 8 | 8 | 12px | 同上 |
| 按钮 `lg` | 高 40，左右 16、上下 8 | 8 | 14px | 同上 |
| 图标按钮 `icon-sm` / `icon` / `icon-lg` | 20 / 32 / 40 见方 | 4 / 8 / 8 | 图标随按钮，缺省 16 见方 | 同上 |
| 输入框 | 高 40，左右 16、上下 8 | 8 | 14px | `src/components/ui/input/Input.vue` |
| 数值输入 | 高 40，数字居中 | 8 | 16px | `src/components/ui/number-field/NumberField.vue`、`NumberFieldInput.vue` |
| 文本域 | 最小高 64，左右 12、上下 8 | 8 | 14px | `src/components/ui/textarea/Textarea.vue` |
| 下拉触发器 | 高 32（`md`）/ 40（`lg`），边框 2.5px 透明 | 8 | `md` 12px / `lg` 14px | `packages/design-system/src/select.variants.ts` |
| 搜索框 | 高 24 / 32 / 40 / 48（`sm`/`md`/`lg`/`xl`） | 8 | 均为 12px | `src/components/ui/search-input/searchInput.variants.ts` |
| 复选 | 16 见方 | 4 | — | `src/components/ui/checkbox/Checkbox.vue` |
| 开关 | 24 高、40 宽，滑块 16 见方 | 全圆 | — | `src/components/ui/switch/Switch.vue` |
| Tab | 高 32，左右 10 | 8 | 14px | `src/components/ui/tabs/tabs.variants.ts` |
| 树行 | 高 36（文字行高 20 加 8+8） | 4 | 14px | `treeStyles.ts` |
| 设置字段行控件列 | 文本与下拉 176 宽、数值 128 宽，右对齐 | 随控件 | 随控件 | `FormItem.vue`、`FormNumberField.vue` |
| 对话框面板 | 宽 384 / 576 / 768 / 1024（`sm`/`md`/`lg`/`xl`），边框 1px、阴影 `lg` | 16 | 正文 14px | `src/components/ui/dialog/dialog.variants.ts` |

控件高度只在以上档位内取值。传入 `Input`、`Button` 的尺寸类（如 `h-8 px-2`）只有在宿主构建 CSS 里存在同名工具类时才生效，因此优先使用组件的 `size` 与 `variant` 属性。

## 颜色与主题

| 角色 | Token | 说明 |
| --- | --- | --- |
| 页面与面板背景 | `--background`、`--card`、`--popover` | 面板浮层用 `popover` 或 `background` |
| 正文 | `--foreground` | 不使用纯黑或纯白自定值 |
| 次级文字 | `--muted-foreground` | 字段标签、说明、分区小标题、`ring` 缺省值 |
| 控件表面 | `--secondary` | 输入框、下拉、Tab 选中态 |
| 悬停 | `--accent` | 行、菜单项、按钮的 hover 底色 |
| 选中 | `--muted` | Tab、树、选项的选中态 |
| 边框与分隔 | `--border` | 1px，不叠加第二层分隔色 |
| 主操作 | `--primary` | 仅用于主按钮、开关开启态、复选选中态 |
| 危险操作 | `--destructive` | 删除等不可逆操作 |
| 警告 | `--warning` | 需要用户注意的提示 |
| 焦点环 | `--ring` | 1px，无外偏移 |

宿主深浅主题由调色板切换，组件只引用语义 token。不写死色值，不引入第二套调色板，不为单个组件新建颜色族。

AstroPhoto 的作用域映射把 `--ap-bg`、`--ap-fg`、`--ap-muted`、`--ap-surface`、`--ap-border` 指向上述宿主 token，见[主题作用域](../../src/frontend/src/styles/theme.css)。映射关系变化时同步本节。

## 状态与焦点

| 状态 | 表现 |
| --- | --- |
| 悬停 | 背景切到 `--accent`，不改变尺寸与边框宽度 |
| 选中 | 背景切到 `--muted`，文字仍为 `--foreground` |
| 禁用 | 不透明度 50%，指针事件禁用，不弹提示 |
| 键盘焦点 | `ring-1 ring-ring`；侧栏作用域允许 2px 轮廓替代，但同一页面只用一种 |
| 输入无效 | `aria-invalid` 触发 `ring-destructive`，错误文字就近显示 |
| 加载 | 组件内置 spinner 或骨架，不新造第三方加载样式 |

## 项目作用域控件类

宿主设计系统没有对应组件、又必须保留原生元素语义的控件，用下列五个项目类。它们只在 [theme.css](../../src/frontend/src/styles/theme.css) 定义，feature CSS 只能引用，不得重复定义。

| 类 | 用途 | 关键取值 |
| --- | --- | --- |
| `ap-button` | 单行按钮容器（需保留按钮形态处，如折叠触发器） | 高 32、内距 6/12、圆角 6、hover `--accent`、禁用 50% |
| `ap-row` | 整行可点区域（模块行、任务折叠行、列表行） | 高 44、内距 8/12、元素间距 8、圆角 6、hover `--accent` |
| `ap-row-stack` | 与 `ap-row` 连用，纵向排列标题、说明与状态 | 纵向、间距 2 |
| `ap-input` | 尚未迁移到设计系统的原生 `input`、`select`、`textarea` | 高 40、内距 8/12、圆角 8、背景 `--secondary` |
| `ap-page-heading` | 页头（返回箭头加标题），含下边框 | 内部 `h2` 为 16/24、字重 600 |

- 设计系统组件不用这些类；它们保留自身的 `variant`、`size` 与焦点环。
- `ap-button`、`ap-row`、`ap-input` 各自带 `:focus-visible` 的 2px `--ring` 轮廓与禁用态，不需要页面再写一份。
- 原生控件迁到设计系统组件后，连同 `ap-input` 一起删除，不留空壳类名。

## 结构与语义判定

下列六条是委派实现时最容易各自解释的地方，按可判定口径写死：

- **字段行**：每个字段必须有可见 `<label for>` 指向控件；`aria-label` 只用于没有可见文字的控件（图标按钮、仅图标操作）。宿主设置页是「左标签、右控件」，容器变窄时标签移到控件上方，不隐藏。
- **窄容器断点**：内容宽度小于 288px 转单列，标签在上、控件 100% 宽；大于等于 288px 保持两列，控件列 176 宽（数值 128）。288 等于宿主最小侧栏 312 减去页面内距 24。
- **分组容器**：分组之间 1px 分隔线与 32 外距由页面或列表容器负责，分组自身不加边框；第一个分组不带分隔线。
- **只读摘要**：随数据变化但用户不操作的只读摘要用 `role="status"`；静态说明用普通段落。
- **受控组件默认值**：默认值由父级初始状态提供；与业务相关的默认值不在组件内用兜底默认值写，以免掩盖父级漏传。仅与业务无关的展示默认值可写在组件内。
- **数值步进**：`step` 取字段的最小有效步长或接口契约给定值，不按「好看」取整。

## 使用规则

- 字体、字号、字重、间距、尺寸、圆角、颜色只从本页取值；需要新值先确认宿主存在同类角色。
- 样式覆写写在项目作用域类（`ap-*`）里，取本页数值，不散落到内联样式。
- 全局元素选择器（`button`、`input`、`select`）不再默认套样式；需要宿主形态时用上一节的五个类或设计系统组件。
- 节点标题、端口和画布内控件保留宿主样式，不套用侧栏与页面规则。
- 用户可见方案先确认再实现；真实界面由用户预览，不以本页静态取值代替验收。

## 与宿主基线的现状差距

第四轮整改（[前端界面按宿主基线整改](../../.agents/features/completed/feature/2026-12-08_前端界面按宿主基线整改/log.md)）已统一控件、页头、间距与圆角取值，并删除豁免类与死样式。下列项仍在，由 `pnpm -C src/frontend check:design` 的基线记录，数字不得上升：

| 项 | 现状 | 影响 |
| --- | --- | --- |
| 基础字体 | `src/frontend/src/styles/theme.css` 仍为 `13px/1.5 system-ui, sans-serif` | 与 Inter、14px 正文档不一致，字形与宿主不同 |
| 阶位外间距 | `equipment.css`、`theme.css` 的节点预览区与 `assets.css` 尚有 5/6/7/10/14px 间距，共 72 处、19 组基线 | 局部密度靠目测 |
| 硬编码色值 | `assets.css`、`nodeErrors.css`、`inspector.css`、`nodePreview.css`、`cropRegion.css` 仍有字面量颜色（基线内） | 主题派生值不统一 |

## 代码与参考入口

| 范围 | 入口 |
| --- | --- |
| 项目主题作用域 | `src/frontend/src/styles/theme.css` |
| 项目作用域样式 | `src/frontend/src/shared/`、`src/frontend/src/features/*/`、`src/astrophoto_software/siril/frontend/*.css` |
| 宿主 token 与字体 | `reference/ComfyUI_frontend/packages/design-system/src/css/style.css`、`_palette.css`、`fonts.css` |
| 宿主控件类名 | `reference/ComfyUI_frontend/src/components/ui/`、`src/components/common/FormItem.vue`、`src/platform/settings/components/` |

```powershell
git -C reference/ComfyUI_frontend show v1.59.6:packages/design-system/src/css/style.css
git -C reference/ComfyUI_frontend show v1.59.6:src/components/common/FormItem.vue
```

# 表单与布局对齐 ComfyUI 宿主

## 当前状态

- 状态：已完成归档。用户确认真实宿主界面符合预期，闭环自动化回归和独立复核通过。
- 目标：让使用者在 AstroPhoto 中填写表单、浏览设置与操作面板时，看到与当前 ComfyUI 宿主一致的排版、控件和布局习惯。
- 进度：已定位宿主 1.59.6 的设置分组、字段行、滑块组合和全局字体。缓存设置是现有对照实例。Siril 已按定稿完成单返回入口、连接配置行与获取区。设备列表已移除重复标题和数量。其余界面尚未逐项盘点。
- 剩余工作：本轮已确认范围无待办。未提出具体改动的页面可在后续按需盘点。

## 当前需求

1. **R1（已确认）** AstroPhoto 现有表单、视觉格式和 UI 布局向项目目标 ComfyUI 宿主版本对齐，统一字段标签与说明、字体和字号层级、行高、间距、对齐、分组、分隔与主题配色。
2. **R2（实施原则）** 优先使用宿主公开能力、已安装设计系统公开组件及项目已有适配。输入框、数值步进、滑块、开关、选择框等按目标宿主对应场景选用；仅有内部实现时参考其布局和交互，按 AstroPhoto 容器空间适配。
3. **R3（范围约束）** 保留现有业务流程、字段含义、校验和保存时机，以及加载、禁用、错误反馈、键盘与焦点行为。实质改变界面入口或交互流程时，先确认具体方案。

4. **R4（已确认）** 「设置 → 软件管理 → Siril」按 ComfyUI 设置页的分组和字段行组织。详情页仅保留一个返回箭头，回到软件管理列表；从列表再返回设置首页。

5. **R5（已确认）** 设备页保留页头和「我的设备」「设备组合」标签。列表去掉重复标题，两处标签与列表均不显示数量。搜索、筛选或选项和新增入口集中在工具栏，窄栏允许新增按钮换行。

6. **R6（已确认）** 设备与设备组合的详情页使用平铺的宿主设置式分组，取消折叠。标题显示名称，草稿、已归档或已删除等状态另起一行，常态不显示「已配置」「类型 · 在用」。标签和值分列，窄栏可纵排。分组和字段不附加数量，保留选择设备等实际编辑控件。

7. **R7（已确认）** 设备和设备组合的创建、编辑表单统一为宿主设置项布局。普通宽度左标签右控件，窄栏将标签堆叠到控件上方。专业规格直接平铺，名称提示和字段错误就近显示，保留保存、取消、草稿、设备选择和快速新增。此决定取代[早期折叠方案](../../../paused/feature/2026-12-06_素材导入与设备表单/log.md)。

8. **R8（已确认）** 修复「素材 → 项目」搜索框遮挡，搜索栏与项目树分开布局，并与「全部素材」使用同一工具栏样式。

9. **R9（已确认）** 子帧组、视频、校准主帧和图像结果共用宿主风格的导入入口、来源区、字段行和操作栏。素材详情及编辑平铺所有适用属性分组，子帧成员列表独立展开。素材详情菜单移除「创建源节点」。导入文件选择、预检、任务恢复、编辑校验和拖入画布按原契约执行。

10. **R10（已确认）** 素材详情和子帧组导入将校准主帧候选改为按类型排列的单选下拉。详情直接显示已有绑定，选中候选后仅在本行展示差异，确认后绑定或替换。导入中各类型最多一张，选择随导入提交。

## 方案与决策

- 基线为 ComfyUI 0.46.0 和 ComfyUI Frontend 1.59.6。对照 `reference/ComfyUI_frontend` 中的 `SettingGroup.vue`、`FormItem.vue`、`InputSlider.vue` 及设计系统全局样式，组件调用另核对项目安装版本和公开导出。
- 建议从「AstroPhoto → 设置 → 配置」的缓存限额建立对照，再盘点其他设置、素材导入与筛选、设备与预设等现有表单和界面。Siril 详情页方案已确认。其他页面的推进顺序和布局例外待确认。
- [设计系统控件迁移](../../../paused/refactor/2026-12-05_设计系统控件迁移/log.md) 已维护控件替换及对应验收，[主题语义变量映射](../../../paused/refactor/2026-11-27_主题语义变量映射/log.md) 已维护主题适配。本 Feature 记录跨页面的排版与布局差异，复用上述记录中的适用证据。
- 前端长期规范以[前端模块](../../../../../docs/modules/frontend.md)和[开发指南](../../../../../docs/development.md#新增或修改功能)为准。后续确认新的长期契约时更新对应文档。

### Siril 详情页（已定稿）

- 页头显示返回箭头、Siril 标题和简短说明。连接配置采用左标签右值的设置项布局，展示连接状态、检测版本、目标版本和最近验证时间。生效的 CLI 路径独占一行，窄侧栏允许完整换行。
- 在连接配置下方放置「更改程序」和「清除配置」。更改程序在原处编辑，沿用自动检测、候选选择、手动浏览、保存、取消及错误反馈。
- 「获取 Siril」独立成组，保留官方下载、发行说明和可折叠的安装指引。排版、间距、分隔和控件样式按目标宿主设置页适配侧栏宽度。

## 验收场景

### S1 缓存设置及其他设置项的视觉对照（R1、R2）

- 前置条件：目标宿主加载 AstroPhoto 前端构建产物。
- 操作：打开「AstroPhoto → 设置 → 配置」，将缓存限额及本批变更项与宿主设置中同类型的控件并排对照。
- 预期：标题、标签层级、行高、间距和控件对齐符合已确认方案。控件随宿主主题变化。
- 验证：仅核对缓存区现有源码与宿主参考。新需求的真实宿主视觉验收未执行。

### S2 表单正常操作与失败反馈（R2、R3）

- 前置条件：可操作本批变更的表单，并可构造无效输入和保存失败。
- 操作：通过鼠标和键盘填写、选择、提交或自动保存，检查禁用态、错误反馈和重新打开后的值。缓存限额覆盖 Enter、失焦和滑块提交。
- 预期：输入、校验、保存时机和失败恢复符合各界面当前契约，焦点可见，禁用项无法触发操作。
- 验证：未执行。实施后运行相关组件测试、类型检查和 lint，并按变更范围验证实际入口。

### S3 窄侧栏、双语和主题（R1、R2、R3）

- 前置条件：使用目标宿主，在正常和较窄的侧栏宽度下切换浅色与暗色主题及中英文。
- 操作：打开本批页面，用长标签或长选项操作输入、选择和弹层，观察换行、对比度和焦点。
- 预期：字段与控件无重叠，必要内容可读，操作可达，布局随可用宽度调整。由用户在真实宿主预览并确认视觉效果。
- 验证：未执行。

### S4 Siril 逐级返回与配置交互（R1–R4）

- 前置条件：目标宿主打开 AstroPhoto 软件管理，可进入 Siril 已配置和未配置状态。
- 操作：进入详情后逐级返回；在窄侧栏查看长 CLI 路径；更改程序并验证成功、检测失败及取消编辑。
- 预期：详情仅有一个返回箭头并回到软件列表；列表返回设置首页；长路径完整可读；配置按原有流程保存，失败时有反馈，取消不提交更改。
- 验证：Chromium 组件测试覆盖逐级返回、检测与连接、失败保留配置和取消编辑，三个相关测试文件共 13 个用例通过。类型检查、lint 和监听构建通过，8188 返回的 JS/CSS 与本次构建逐字节相同。真实宿主视觉、窄侧栏实测和真实 Siril 运行待验。

### S5 设备列表版面与切换（R5）

- 前置条件：从「设置 → 设备」打开有记录的设备页。
- 操作：切换两个标签，操作搜索、筛选和归档列表，检查各自的新增按钮和窄栏换行。
- 预期：列表无重复标题和数量，工具栏可用，归档态仍有标识。
- 验证：一个相关 Chromium 冒烟用例通过，覆盖两个标签、列表标题不存在及筛选与归档切换。监听构建已更新。窄侧栏换行待宿主视觉预览。

### S6 两类设备详情直接展示（R6）

- 前置条件：具有在用、已配置或非正常状态的设备与设备组合记录。
- 操作：分别打开详情，查看基础信息、适用规格、组合引用、相机预设及组合当前配置。
- 预期：已存在的分组打开即显示；正常记录标题仅显示名称，草稿等状态另起一行；空配置可辨认，长值可换行；编辑、归档、删除等操作可用。
- 验证：两项 Chromium 冒烟通过，覆盖直接显示、设备归档和组合删除。监听构建已更新，窄栏视觉仍需目标宿主预览。

### S7 设备与组合创建、编辑表单（R7）

- 前置条件：设备页可打开新增与编辑，有可选设备和已保存的组合。
- 操作：检查创建初始值和编辑回填，浏览专业规格，校验名称，操作组合单选、多选及快速新增，再保存或取消。
- 预期：字段平铺，提示和错误贴近对应字段；窄栏控件垂直重排，快速新增按钮与选择器同组；原有保存与草稿行为可用。
- 验证：两项 Chromium 冒烟通过，覆盖设备创建与错误反馈、组合窄栏键盘选择和快速新增。类型检查和监听构建通过。四个入口的完整交互覆盖及真实宿主视觉预览待验。

### S8 项目搜索框完整显示（R8）

- 在窄侧栏打开「素材 → 项目」，首条项目行留在搜索框下方，搜索框占满工具栏且保有顶部内边距。输入时仍按原规则匹配素材和祖先，输入法组合期间不触发错误搜索。
- 验证：两项现有 Chromium 用例通过，覆盖 245px 侧栏布局和项目树键盘、输入法与搜索匹配。监听构建已更新，真实宿主视觉待预览。

### S9 素材导入、详情与编辑布局（R9）

- 分别从四类入口选文件，检查适用字段和预检；进入素材详情与编辑，检查平铺组、名称错误、删除菜单及成员列表。
- 预期：素材类型各自的字段与导入行为可用，拍摄参数打开即见，名称冲突提示关联名称输入，更多菜单没有创建源节点，详情和表单在窄侧栏可纵排。
- 验证：定向 Chromium 9 项通过，覆盖四类文件选择入口、主帧与图像结果请求数据、子帧组详情/编辑、设备信息、菜单、拍摄参数、校准候选和名称冲突。类型检查及监听构建通过。真实宿主窄栏视觉和完整导入恢复流程待验。

### S10 校准主帧下拉（R10）

- 打开亮场子帧组详情，选择暗场候选，验证显示所选差异且选择本身没有写入，再确认绑定。进入子帧组导入，选偏置和暗场，再更换暗场，核对提交仅含两种类型的当前选择。
- 验证：Chromium 3 项定向测试通过，覆盖详情差异和显式绑定、导入同类型替换和提交、候选响应异常。类型检查及监听构建通过。真实宿主视觉和现有绑定替换对话框待预览。

### 闭环回归证据

- 审查基线为当前工作树的 HEAD `09a3d59a0d12dc33cbd233c6183a49a1bfd9789f`。本轮检查已确认的 Siril、设备、项目搜索、素材界面及校准选择范围（R4–R10），缓存设置作为宿主风格及行为对照。
- Chromium 最终回归 7 个文件、154 项全通过，涵盖 Siril 导航/配置、设备列表和编辑、素材导入/详情/编辑、项目搜索、缓存限额、导入恢复和本地化。类型检查、lint、前端构建产物检查及相关差异空白检查通过。
- 补验：校准主帧替换时取消确认无写入，确认后提交同一候选及令牌；在 245px 侧栏验证校准栏标签与控件分行，控件未越过边界。S1 缓存限额的 Enter、失焦、步进及非法值由组件测试覆盖。S3 的真实宿主视觉、宽度与主题仍需用户确认；真实 Siril 和生产文件导入任务未运行。

### 独立只读代码审查

- 审查已完成，基线与闭环回归相同。两项发现由用户批准修复，最终独立复核通过。
- P2 导入校准主帧选择与提交可能不一致。`frontend/src/features/assets/ImportAssets.vue:125` 的候选刷新错误会清空显示所用候选，保留提交所用 `masterIds`。选主帧后修改拍摄参数且候选请求失败时，下拉显示空并被禁用，旧绑定仍可提交。建议保留旧选项并明确等待重试，或阻止未确认的绑定随导入提交。
- P2 项目树键盘焦点可能被吸顶搜索栏遮住。`frontend/src/features/assets/CatalogProjects.vue:418` 的逐行聚焦不处理吸顶搜索栏覆盖区域。长列表向下滚动后使用方向键向上时，焦点可能落在搜索栏背后。建议复用共享滚动偏移，或让项目工具栏随滚动离开以消除覆盖。
- 处理结果：候选刷新失败时保留所选主帧显示，阻止新的导入预检，提供重试。项目树在获取焦点时按吸顶搜索栏实际位置滚动避让，覆盖方向键和 Tab／Shift+Tab。
- 回归结果：最终 7 组 Chromium 测试共 156 项通过，类型检查、lint 和构件检查通过。独立复核未发现新增问题。用户已确认真实宿主界面符合预期，本 Feature 已归档。

## 影响文件

- 2026-12-07｜新增｜.agents/features/2026-12-07_表单与布局对齐ComfyUI宿主/log.md｜记录新需求、宿主参考、关联 Feature 与初始验收场景。

- 2026-12-07｜修改｜.agents/features/2026-12-07_表单与布局对齐ComfyUI宿主/log.md｜记录 Siril 详情页定稿方案及验收场景。

- 2026-12-07｜修改｜frontend/src/features/sidebar/SettingsPage.tsx｜软件管理页自行处理各层返回。
- 2026-12-07｜修改｜frontend/src/features/sidebar/SoftwarePage.tsx｜软件列表与详情分别渲染单一页头和返回入口。
- 2026-12-07｜修改｜frontend/src/features/sidebar/software.css｜调整详情页头并移除已替换的版本徽章和状态点样式。
- 2026-12-07｜修改｜frontend/src/bundles/types.ts｜声明软件详情页头所需的 Bundle 名称。
- 2026-12-07｜修改｜extension/siril/frontend/index.ts｜登记 Siril 的 Bundle 名称。
- 2026-12-07｜修改｜extension/siril/frontend/SirilSettings.tsx｜按连接配置与获取 Siril 分组，组织短字段、长路径和操作。
- 2026-12-07｜修改｜extension/siril/frontend/siril.css｜应用宿主设置行的字号、间距、对齐与主题颜色。
- 2026-12-07｜修改｜extension/siril/frontend/locales/en/siril.json｜更新英文连接配置及目标版本标签。
- 2026-12-07｜修改｜extension/siril/frontend/locales/zh/siril.json｜更新中文连接配置及目标版本标签。
- 2026-12-07｜修改｜frontend/tests/components/BundleBoundary.test.ts｜覆盖单返回入口和逐级返回。
- 2026-12-07｜修改｜frontend/tests/components/SirilSettings.test.ts｜验证替换失败后取消可保留原配置。
- 2026-12-07｜修改｜js/main.js｜更新宿主加载的 JavaScript 产物。
- 2026-12-07｜修改｜js/assets/main.css｜更新宿主加载的 CSS 产物。

- 2026-12-07｜修改｜frontend/src/features/equipment/pages/EquipmentList.tsx｜去掉列表标题与数量，搜索和新增合为工具栏，保留归档态提示。
- 2026-12-07｜修改｜frontend/src/features/equipment/components/equipment.css｜支持工具栏窄栏换行。
- 2026-12-07｜修改｜frontend/tests/components/Library.test.ts｜在现有切换用例检查重复标题消失。
- 2026-12-07｜修改｜js/main.js、js/assets/main.css｜更新设备界面前端产物。
- 2026-12-07｜修改｜.agents/features/2026-12-07_表单与布局对齐ComfyUI宿主/log.md｜登记设备列表精简方案和验证。

- 2026-12-07｜修改｜frontend/src/features/equipment/pages/EquipmentDetails.tsx｜平铺设备资料、规格及组合引用。
- 2026-12-07｜修改｜frontend/src/features/equipment/pages/OpticalTrainDetails.tsx｜平铺组合配置并移除字段附带数量。
- 2026-12-07｜修改｜frontend/src/features/equipment/CameraPresets.vue｜相机预设改为直显分组。
- 2026-12-07｜修改｜frontend/src/features/equipment/components/equipment.css｜统一详情页头、分组、标签和操作布局。
- 2026-12-07｜修改｜frontend/tests/components/Library.test.ts｜确认两类详情打开即显示关键分组和字段。
- 2026-12-07｜修改｜js/main.js、js/assets/main.css｜更新详情前端产物。
- 2026-12-07｜修改｜.agents/features/2026-12-07_表单与布局对齐ComfyUI宿主/log.md｜登记详情页布局和冒烟结果。

- 2026-12-07｜修改｜frontend/src/features/equipment/pages/EquipmentDetails.tsx｜移除在用设备的标题附文。
- 2026-12-07｜修改｜frontend/src/features/equipment/pages/OpticalTrainDetails.tsx｜移除已配置组合的标题附文。
- 2026-12-07｜修改｜frontend/src/features/equipment/components/equipment.css｜状态另起一行，紧贴名称的样式已移除。
- 2026-12-07｜修改｜js/main.js、js/assets/main.css｜更新标题前端产物。
- 2026-12-07｜修改｜.agents/features/2026-12-07_表单与布局对齐ComfyUI宿主/log.md｜登记标题精简要求和复测结果。

- 2026-12-07｜修改｜frontend/src/features/equipment/pages/EquipmentForm.tsx｜设备创建与编辑采用平铺字段行。
- 2026-12-07｜修改｜frontend/src/features/equipment/pages/OpticalTrainEditor.tsx｜统一组合基础信息和选择器布局。
- 2026-12-07｜修改｜frontend/src/features/equipment/components/equipmentFields.tsx｜名称提示、字段错误与控件同组呈现。
- 2026-12-07｜修改｜frontend/src/features/equipment/components/equipment.css｜统一表单分组、响应式布局与底部操作。
- 2026-12-07｜修改｜js/main.js、js/assets/main.css｜更新表单前端产物。
- 2026-12-07｜修改｜.agents/features/paused/feature/2026-12-06_素材导入与设备表单/log.md｜标记折叠方案已被取代。
- 2026-12-07｜修改｜.agents/features/2026-12-07_表单与布局对齐ComfyUI宿主/log.md｜记录表单方案、影响与验收证据。

- 2026-12-07｜修改｜frontend/src/features/assets/CatalogProjects.vue｜复用素材搜索行样式并隔离编辑输入样式。
- 2026-12-07｜修改｜frontend/tests/components/AssetsLibrary.test.ts｜验证搜索宽度、上边距及首行位置。
- 2026-12-07｜修改｜js/main.js、js/assets/main.css｜更新项目搜索修复构件。
- 2026-12-07｜修改｜.agents/features/2026-12-07_表单与布局对齐ComfyUI宿主/log.md｜登记验收和结果。

- 2026-12-07｜修改｜frontend/src/features/assets/ImportAssets.vue｜四种导入采用同一来源区、宿主按钮和表单分组。
- 2026-12-07｜修改｜frontend/src/features/assets/CatalogDetails.vue｜平铺适用属性、保留单项删除入口，移除创建源节点。
- 2026-12-07｜修改｜frontend/src/features/assets/CatalogEditor.vue｜平铺编辑分组，名称冲突反馈就近显示。
- 2026-12-07｜修改｜frontend/src/features/assets/CatalogCalibration.vue｜平铺校准主帧属性和操作。
- 2026-12-07｜修改｜frontend/src/features/assets/CaptureFields.vue｜拍摄参数和采样字段平铺。
- 2026-12-07｜修改｜frontend/src/features/assets/CameraPresetSelect.vue｜预设选择沿用统一字段行。
- 2026-12-07｜修改｜frontend/src/features/assets/AssetEditor.vue｜非分类素材编辑使用相同展示布局。
- 2026-12-07｜修改｜frontend/src/features/assets/AssetAttributes.vue｜非分类属性编辑使用字段行布局。
- 2026-12-07｜修改｜frontend/src/features/assets/AssetsPanel.vue｜清理详情菜单创建源节点的事件，保留拖入画布。
- 2026-12-07｜修改｜frontend/src/features/assets/CatalogProjects.vue｜移除对应项目素材详情的同一菜单事件链。
- 2026-12-07｜修改｜frontend/src/features/assets/assets.css｜新增统一分组、宽窄栏字段样式及操作对齐。
- 2026-12-07｜修改｜frontend/src/i18n/locales/en/assets.json、frontend/src/i18n/locales/zh/assets.json｜移除已取消的菜单文案。
- 2026-12-07｜修改｜frontend/tests/components/AssetsLibrary.test.ts｜更新平铺分组和菜单断言。
- 2026-12-07｜修改｜js/main.js、js/assets/main.css｜更新素材界面构建产物。
- 2026-12-07｜修改｜.agents/features/2026-12-07_表单与布局对齐ComfyUI宿主/log.md｜登记定稿和定向验证。

- 2026-12-07｜新增｜frontend/src/features/assets/calibrationTypes.ts｜按子帧类型提供详情和导入共用的主帧类型顺序。
- 2026-12-07｜修改｜frontend/src/features/assets/CatalogCalibration.vue｜按类型显示下拉、当前绑定和所选候选的比较。
- 2026-12-07｜修改｜frontend/src/features/assets/ImportAssets.vue｜导入按类型单选，每种类型提交一个候选。
- 2026-12-07｜修改｜frontend/src/features/assets/RetryCalibrationBinding.vue｜选择控件在确认期间禁用，绑定请求使用同一批候选。
- 2026-12-07｜修改｜frontend/src/features/assets/assets.css｜对齐解绑操作。
- 2026-12-07｜修改｜frontend/src/i18n/locales/en/assets.json、frontend/src/i18n/locales/zh/assets.json｜更新下拉占位文案。
- 2026-12-07｜修改｜frontend/tests/components/AssetsLibrary.test.ts｜核对下拉预览、显式绑定、同类替换和导入提交。
- 2026-12-07｜修改｜js/main.js、js/assets/main.css｜更新下拉界面构建产物。
- 2026-12-07｜修改｜.agents/features/2026-12-07_表单与布局对齐ComfyUI宿主/log.md｜登记下拉方案和定向验证。

- 2026-12-07｜修改｜frontend/tests/components/AssetsLibrary.test.ts｜补校准替换取消、确认和窄栏控件边界。
- 2026-12-07｜修改｜.agents/features/2026-12-07_表单与布局对齐ComfyUI宿主/log.md｜登记闭环回归证据、范围及待确认项。

- 2026-12-07｜修改｜frontend/src/features/assets/ImportAssets.vue｜候选失败保留选择，重试核验前阻止新导入预检。
- 2026-12-07｜修改｜frontend/src/features/assets/CatalogProjects.vue｜项目树焦点统一避让吸顶搜索栏。
- 2026-12-07｜修改｜frontend/src/i18n/locales/en/assets.json、frontend/src/i18n/locales/zh/assets.json｜说明校准候选重试条件。
- 2026-12-07｜修改｜frontend/tests/components/AssetsLibrary.test.ts｜补失败后重试与方向键、Shift+Tab 的可见焦点用例。
- 2026-12-07｜修改｜js/main.js、js/assets/main.css｜更新本轮构件。
- 2026-12-07｜修改｜.agents/features/2026-12-07_表单与布局对齐ComfyUI宿主/log.md｜记录批准的修复、回归及独立复核结果。

## 关键变化

- 2026-12-07：用户要求新建 Feature，将项目现有表单、格式和 UI 布局向当前 ComfyUI 宿主版本对齐。
- 2026-12-07：用户确认 Siril 详情只留一个返回箭头，并批准整版布局方案。
- 2026-12-07：完成 Siril 详情页实施和前端回归，确认本地宿主已提供新版产物，等待用户视觉预览。
- 2026-12-07：用户确认精简设备和设备组合列表，并取消数量展示。已实施并通过定向冒烟。
- 2026-12-07：用户确认两类设备详情均改用平铺布局，取消折叠。已实施并完成两项定向冒烟。
- 2026-12-07：按用户反馈精简两类详情标题，移除常态附文，其他状态另起一行。两项相关 Chromium 冒烟复测通过；新版视觉效果待用户预览。
- 2026-12-07：用户确认创建和编辑四个页面的布局并要求实施。规格直接平铺，两个现有核心 Chromium 用例通过。
- 2026-12-07：修复用户报告的项目搜索框遮挡，两项相关 Chromium 用例通过。
- 2026-12-07：按用户定稿统一素材导入、详情与编辑布局并移除创建源节点菜单项。9 项定向测试通过，待视觉预览。
- 2026-12-07：改用按主帧类型排列的下拉选择，3 项定向测试通过。
- 2026-12-07：用户要求闭环。补齐校准替换和窄栏边界，相关 Chromium 154 项通过，已发起独立只读代码审查。
- 2026-12-07：独立只读审查完成，登记两项问题，保持 Feature 活动。
- 2026-12-07：用户批准两项都修。自动化复测及独立复核通过，留待真实宿主视觉确认后归档。
- 2026-12-07：用户确认真实宿主界面符合预期并要求归档。该确认覆盖本轮界面整体效果，未单独记录所有侧栏宽度和主题组合。

## 归档记录

- 2026-12-07｜移动｜.agents/features/2026-12-07_表单与布局对齐ComfyUI宿主/ → .agents/features/completed/feature/2026-12-07_表单与布局对齐ComfyUI宿主/｜闭环测试、独立复核和用户视觉确认已完成。
- 原活动目录为历史路径，影响文件清单保留当时记录。相关 Feature 的承接链接已更新。
- 2026-12-08：归档后核对入链、出链和文档锚点，未发现仍指向原活动目录的链接。项目文档导航检查 4 项通过。

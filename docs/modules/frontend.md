# 前端架构与设计规范

本文负责前端宿主边界、状态归属、组件复用、主题、布局及交互规范；产品行为由[产品需求](../README.md)定义，领域规则由[领域文档](../README.md)定义。宿主 API、前端状态归属、组件复用或长期交互规范变化时同步更新本文；单次方案和验收证据保留在相应 Feature。

## 宿主与状态边界

`extension/frontend-entry.ts` 装配公共 Vue 前端和 Siril Bundle，宿主注册侧栏并通过 DOM Widget 挂载节点界面；扩展负责移除时释放自己的资源。工作流、画布及宿主设置归 ComfyUI；素材、设备和任务的持久状态归扩展服务，浏览器维护当前交互、草稿和可重建视图。共享资源刷新取消旧请求并避免迟到结果覆盖新状态；项目树按项目管理请求。服务端通知提交后触发刷新，重连时重新读取。详细业务规则见对应领域。

前端 JSON 与文件流共享错误封装；已知 API 错误保留状态、错误码、详情及请求 ID，意外异常记录诊断并显示通用错误。用户文案统一通过 `errors.<CODE>` 解析，中英文键保持对称；后端 `message` 只作短诊断，不作为前端主文案。错误摘要只按错误码取词条，`errors.http` 使用同一封装保留的 HTTP 状态；原始异常、系统错误与 Siril 原文只出现在诊断详情。页面级错误和警告使用宿主通知，字段校验仍关联到对应输入。节点书签使用宿主设置：合并服务器当前列表并回读，回读失败保留最后确认值并提示结果未知。

打开 AstroPhoto 侧栏时，前端先查询宿主状态，需要时发起开库。依赖存储的页面在开库就绪后请求业务数据。打开失败时，宿主通知提供诊断详情与恢复入口；诊断对话在等待用户处理且后端确认数据库可恢复时提供选择原数据库入口。自动重试同一失败不重复提示。生命周期查询在页面隐藏时暂停，重新显示或用户操作时立即刷新；就绪和等待用户处理时采用低频检查。前端和 MCP 使用同一套扩展业务 API。业务客户端随能力组织，基础请求、系统状态和存储调用位于 `frontend/src/api/`。

侧栏顶部提供“连接 AI”和刷新入口。“连接 AI”复用宿主弹层，显示客户端配置和已登记名称；悬停时显示，点击后保持打开，点击外部或按 Esc 关闭。MCP 故障继续使用宿主通知；画布连接在后台自动重连。

侧栏底部始终提供任务入口，默认收起并显示任务数量/状态；展开后显示进行中、等待继续和已完成任务，已完成项保留到用户主动清除。开库进行中、数据目录重置与普通导入使用同一面板；开库按生命周期实际步骤更新，未报告步骤时显示通用开库状态，不显示虚构百分比，开库结束后该项消失。业务页面的局部进度仍保留，两处都读服务端回执。清除面板只影响当前浏览器会话显示，不删除持久摘要。取消、重试、继续和导出诊断只在服务端或当前状态真实支持时出现；窄侧栏把次要操作放入“更多”菜单。

任务列表首次读取失败时显示失败摘要并自动重试；已有列表刷新失败时保留旧结果并提示可能过期。成功任务通知 4 秒，警告 8 秒，需要用户处理的错误持续到关闭；同一任务/状态不重复，成功会清除同任务旧错误。后台任务、跨页面操作和重要不可逆操作完成时通知；普通表单保存留在原处。Agent 经 MCP 发起的导入只在任务面板已打开并观察到状态变化时通知成功，重开页面不补发。节点目录从宿主 `/object_info` 筛选本扩展，确认属于本扩展的定义或端口无效时保留可识别部分并提示刷新；完整刷新后清除提示，其他扩展不参与该判断。含两位数字前缀的同级分类按编号排序，独立于语言及节点列表排序偏好。

项目树在进入前端缓存前检查项目身份、必需字段、类型和重复 ID；后端拥有父子关系不变量。目录分页消费者检查游标和重复记录，校准候选还核对绑定引用和比较回执，不把不完整响应当作完整结果。请求序列化在网络调用前进行，序列化异常不能伪装成网络故障。

AstroPhoto 的节点和扩展界面沿用目标 ComfyUI 版本的交互习惯。界面的布局和反馈应帮助用户识别图像、输入、输出和下一步操作。单次功能的方案和验收记录放在对应的 Feature 或专题文档中。

## 宿主基线与组件复用

设计应按目标实例核对 ComfyUI 和 Frontend 版本、主题与画布模式。以下记录当前实现中的宿主能力与组件使用；实际可用性需按目标版本验证。

| 范围 | 仓库入口与复用方式 |
| --- | --- |
| 扩展入口 | [Bundle 入口](../../extension/frontend-entry.ts) 调用 [公共初始化](../../frontend/src/main.ts)，加载 `js/main.js` 对应的 `js/assets/main.css` 并注册节点与侧栏。 |
| 侧栏 | [宿主侧栏接入](../../frontend/src/host/sidebar.ts) 使用 `registerSidebarTab`，将 AstroPhoto 的 Vue 界面挂载到宿主侧栏。 |
| 侧栏标题与连接详情 | [侧栏](../../frontend/src/features/sidebar/Sidebar.tsx) 使用 `@comfyorg/design-system` 的 Button 与 PopoverContent；弹层在 portal 渲染，样式单独限定至该弹层，主题继承宿主语义变量。 |
| 侧栏导航 | 一级、素材和设备标签使用设计系统 TabList 与 Tab；[返回按钮](../../frontend/src/shared/BackButton.tsx)使用设计系统 Button 和宿主左箭头图标，具体页面保留自己的返回与未保存确认逻辑。 |
| 搜索输入 | [SearchField](../../frontend/src/shared/SearchField.tsx) 使用设计系统 SearchInput，并保留输入法组合保护、受控值和 180ms 搜索防抖；搜索输入及清除按钮的样式由设计系统提供。 |
| 筛选与排序菜单 | [SearchOptions](../../frontend/src/shared/SearchOptions.tsx) 使用设计系统 Menu、MenuItems、MenuRadioGroup 和 Button；多选与单选保持打开以支持连续筛选，设备组合归档动作选择后关闭。 |
| 素材筛选 | [素材筛选面板](../../frontend/src/features/assets/AssetFilterPopover.vue) 使用设计系统 Button 和 PopoverContent，包括选项及清除操作；分区、计数及外部点击防穿透保留项目业务行为。 |
| 子帧操作 | [素材侧栏](../../frontend/src/features/assets/AssetsPanel.vue)的子帧行操作使用设计系统 Menu 与 Button；鼠标右键和更多操作按钮均可打开菜单。 |
| 素材详情操作 | [素材详情](../../frontend/src/features/assets/CatalogDetails.vue)使用设计系统 Menu 与 Button，删除项使用危险操作样式，保留原有确认流程。 |
| 主要操作 | 素材导入与设备新增、编辑、保存使用设计系统 Button 的 primary 变体；设备的取消、归档、删除及快捷新增使用相应 Button 变体与宿主图标。表单提交类型与加载禁用条件由各业务页面维护。 |
| 展开指示 | [DisclosureChevron](../../frontend/src/shared/DisclosureChevron.tsx) 使用宿主 Lucide chevron-down 图标；具体展开状态和内容保留由页面管理。 |
| 任务操作 | [任务面板](../../frontend/src/features/tasks/TaskPanel.vue)的清除、取消、重试、继续、清理和诊断使用设计系统 Button；次要操作在窄侧栏进入“更多”菜单，清除图标使用宿主 Lucide x。 |
| 错误反馈 | 页面级错误和警告使用宿主通知。需要处理的错误持续显示，同一失败不因轮询重复出现，恢复后移除。切换界面语言时，仍显示的持续通知、已打开的诊断与节点错误对话框内容按新语言重建，不因换语言新增条目；宿主对话框标题栏与宿主确认弹窗由宿主维护。多个节点或控件报告同一种失败时共用一条通知，最后一个报告者清除后才移除。通知的主操作优先使用真实可执行的重试；带关联编号或阻塞详情的错误先打开宿主详情，在详情中提供重试和导出诊断。字段校验仍关联到具体输入，任务回执和进度同时留在业务页面与侧栏任务面板。 |
| 直传恢复 | [DirectImportProgress](../../frontend/src/features/assets/DirectImportProgress.vue)的重新选择、重试、取消和返回使用设计系统 Button，待处理及失败列表使用项目统一折叠控件；保留文件重选和恢复语义。 |
| 设备表单输入 | [Field](../../frontend/src/features/equipment/components/equipmentFields.tsx) 的文本、数值及多行字段使用设计系统 Input 和 Textarea，保留必填、范围、长度及错误描述关联。 |
| 素材属性输入 | [AssetAttributes](../../frontend/src/features/assets/AssetAttributes.vue) 的文本与数值字段使用设计系统 Input，保留数值解析及空值处理。 |
| 素材详情编辑 | [CatalogEditor](../../frontend/src/features/assets/CatalogEditor.vue)的名称与备注使用设计系统 Input 和 Textarea，主帧用途、相机、来源、设备组合及滤镜使用项目单选适配；已绑定但不在当前列表中的相机、来源与设备组合继续显示快照名称或标识。 |
| 素材恢复与校准 | 素材重定位输入使用设计系统 Input；校准主帧的选择、移除及补绑动作使用 Button，比较结果、失败反馈和保存规则由素材业务管理。 |
| 拍摄参数 | [CaptureFields](../../frontend/src/features/assets/CaptureFields.vue)使用设计系统 Input 和项目单选适配，保留数值类型、感光度切换、自定义分箱及现有折叠行为。 |
| 素材导入表单 | [ImportAssets](../../frontend/src/features/assets/ImportAssets.vue)的名称、备注和分类选择使用设计系统输入与项目单选适配，导入策略和预检仍由业务流程处理。 |
| 素材导入多选 | 校准主帧、并行导入和目标位置采用设计系统 Checkbox；选中、任务期间禁用与位置选择规则由导入流程管理。 |
| 来源浏览 | [SourceBrowser](../../frontend/src/features/assets/SourceBrowser.vue)的目录、文件及关闭操作使用设计系统 Button 与宿主 Lucide 图标，路径遍历及选择由业务服务处理。 |
| 存储位置输入 | 存储位置名称、路径和容量限制使用设计系统 Input，保留原有必填、禁用及容量校验行为。 |
| 存储位置操作 | 新增、编辑、保存、刷新及操作进度使用设计系统 Button；新增位置使用 Lucide 加减图标。 |
| 数据目录与缓存 | [存储设置](../../frontend/src/features/storage/StoragePage.vue) 显示数据根、缓存用量并保存 GiB 限额。外部素材位置通过同页的工作区列表管理。 |
| 存储状态 | 存储位置与操作阶段使用设计系统 Badge，在线、离线及完成状态的圆点保留业务语义，文字继续表达状态。 |
| 存储位置编辑 | 每个位置的操作入口使用设计系统 Button 和 PopoverContent；浮层保留保存中阻止关闭、部分保存提示、重试及移除目标流程，并在受限高度内滚动。 |
| 存储位置排序 | 排序手柄使用设计系统 Button 和宿主 Lucide 图标，保留鼠标拖放与方向键调整。 |
| 软件管理 | 软件列表启用控件使用设计系统 Switch，PixInsight 的规划状态保持禁用；Siril 连接详情的操作和路径输入使用 Button、Input，检测、错误和安装指引行为由业务页面管理。 |
| 存储位置移除 | 使用设计系统 Dialog 展示路径、离线状态和删除影响，由用户确认。 |
| 目录浏览 | 存储位置和素材来源的目录选择使用设计系统 Dialog 和 Button，包括路径导航；长目录名换行，路径浏览与确认逻辑仍由存储服务处理。 |
| 项目编辑操作 | [CatalogProjects](../../frontend/src/features/assets/CatalogProjects.vue)的编辑与素材选择操作使用设计系统 Button，名称和备注使用 Input，移动目标使用项目单选适配；关闭图标提供可访问名称。 |
| 项目素材选择 | 项目中添加已有素材的列表使用设计系统 Checkbox；保留整行选择、已添加项禁用、跨筛选保留选择和最多 100 项的业务规则。 |
| 项目树菜单 | 项目、文件夹、素材及空白区域操作使用设计系统 Menu 与 usePointMenu，保留右键、键盘触发和 Escape 焦点恢复。 |
| 项目树行内编辑 | 新建和重命名输入使用设计系统 Input，并保留 Enter、Escape、输入法及失焦保存行为。 |
| 节点控件 | 先检查原生 Widget。[文件和文件夹来源控件](../../extension/core/frontend/fileWidgets.tsx)通过 `getCustomWidgets` 和 `addDOMWidget` 挂载 Vue，以项目单选适配、设计系统 Input 和 Button 呈现异步素材及路径，并处理控件尺寸与释放。 |
| Siril 比较参数 | 比较面板的数值、布尔参数和结果收录操作分别使用设计系统 Input、Switch 和 Button；参数边界、单色禁用和画布变更仍由节点业务逻辑管理。 |
| 图像比较操作 | 比较模式、缩放、重置和关闭使用设计系统 Button，可调整面板使用设计系统 Splitter；非模态比较、图像平移及擦除分割保留业务实现。 |
| 比较帮助 | 标题及参数帮助使用设计系统 Tooltip 和宿主 Lucide 图标，portal 层级限定在比较面板之上，保留键盘可达和说明文字。 |
| 节点预览操作 | [NodePreview](../../extension/node_components/frontend/preview/NodePreview.tsx)使用设计系统 Button 承载展开、比较、刷新、重置及排队/运行中的取消；窄节点隐藏取消文字但保留图标、tooltip 和可访问名称。 |
| 节点执行错误 | 宿主错误面板保留短原因；[节点错误详情](../../frontend/src/features/nodes/errors/NodeErrorDetails.tsx)在 AstroPhoto 节点底部挂载可隐藏 DOM Widget，使用当前工作流 `lastExecutionError` 关联，窄节点保留图标、tooltip 和可访问名称。 |
| 节点目录 | 分类和节点行使用设计系统 Tree / TreeItem。点击节点行直接在当前画布创建节点，也可以拖放到指定位置。书签使用 Button 和目标宿主节点库的空心/实心书签图标。 |
| Siril 命令用法 | 节点内的命令用法沿用项目统一的线条箭头折叠控件，命令文本及前置条件由 Siril Bundle 提供。 |
| 通用选择框 | [ComfyMultiSelect](../../frontend/src/shared/ComfyMultiSelect.tsx) 使用设计系统 MultiSelect。[ComfySingleSelect](../../frontend/src/shared/ComfySingleSelect.tsx) 暂使用 [Frontend 1.59.1 适配版本](../../frontend/src/vendor/comfyui/README.md)：已安装的设计系统单选组件不支持禁用单个选项，而设备历史数据需要此行为。 |
| 可展开分区 | [DetailAccordion](../../frontend/src/shared/DetailAccordion.tsx)使用 Reka Collapsible，保留内容挂载、默认展开状态及项目统一的线条箭头。 |

已确认的项目决定约束用户行为，目标宿主的运行表现、源码和接口确定工程边界。同版本官方资料用于核对，上游 `main` 和 Comfy Design Standards 用于补充设计依据。引用上游时记录版本、提交或访问日期。 [Comfy Design Standards 入口](https://github.com/Comfy-Org/ComfyUI_frontend/blob/main/AGENTS.md#design-standards) · [官方主题说明](https://docs.comfy.org/interface/appearance) · [官方扩展开发文档](https://docs.comfy.org/custom-nodes/js/javascript_overview)

## 主题与图标

优先沿用 [AstroPhoto 的作用域样式](../../frontend/src/styles/theme.css)。下列宿主变量均在本地 Frontend 1.59.6 的构建 CSS 中找到定义，表中只记录静态映射。深浅主题的对比度和控件状态以实际渲染为准。

以下映射使用目标宿主的语义变量。[Frontend v1.59.1 迁移说明](https://github.com/Comfy-Org/ComfyUI_frontend/blob/v1.59.1/docs/extensions/primevue-removal-migration.md)将 `--base-background`、`--base-foreground`、`--secondary-background`、`--border-default` 和 `--primary-background` 标为旧别名；设计时以目标宿主版本和当前主题的实际表现为准。

| 用途 | AstroPhoto 当前用法 | 宿主变量 |
| --- | --- | --- |
| 背景 | `--ap-bg` | `--background` |
| 正文 | `--ap-fg` | `--foreground` |
| 次级文字 | `--ap-muted` | `--muted-foreground` |
| 控件表面 | `--ap-surface` | `--secondary` |
| 边框 | `--ap-border` | `--border` |
| 焦点 | `.astrophoto-ui :focus-visible` 的轮廓 | `--ring` |

节点标题、表面和端口保留宿主样式。自定义控件随宿主主题变化。颜色用于强调有语义的状态，重要信息同时用文字或图标表达。截图只用于分析可见布局和内容。

优先复用当前构建可渲染的宿主图标，按动作或对象选择，并统一线条、尺寸和对齐。新增 `icon-[lucide--*]` 类时先核对宿主生成的 CSS，再确认实际渲染。图标按钮提供可理解的无障碍名称。

## 布局、交互与文案

- **节点**。让标题、端口、控件和文件摘要各有清楚的层级。在画布缩放、窄节点和折叠状态下检查关键识别信息与端口布局。
- **侧栏与弹窗**。默认使用适合 ComfyUI 侧栏的紧凑布局。收紧控件、选项和间距，同时保证文字清晰、焦点可见和点击区域易操作。按任务顺序组织内容，使主操作、取消与关闭易于定位。
- **长内容与多语言**。复用 [前端 i18n](../../frontend/src/i18n) 写中英文文案。用用户能理解的任务语言描述动作和错误。文件名作为摘要时，提供适合场景的完整查看和路径复制方式，并检查超长名称、路径和窄尺寸。
- **交互状态**。按功能实际可到达的状态设计空态、加载、就绪、运行、成功、失败、禁用和数据缺失。关键错误要有文字反馈。检查键盘操作、焦点顺序与焦点提示。

## 诊断、版本与节点错误边界

任务项与错误详情提供诊断入口。诊断对话框默认脱敏、默认不包含原始 Siril 输出，原始输出需单独勾选并二次确认；导出先由服务端完成整个 zip，再触发下载，失败不产生半文件。

侧栏只在 `unsupported` 或 `unverified` 时显示兼容性提示点。设置中的详情列出检测版本、已验证范围和三态；无法识别显示“未验证”，不写成“不兼容”，不阻断使用。当前验证矩阵仅覆盖实际验证过的版本，Siril 目标版本不因测试夹具成功而视为真实 Siril 验收。

当前宿主公开 API 不能向错误面板注入 AstroPhoto 详情入口；节点失败保留宿主面板的短原因，不发送重复 AstroPhoto toast。扩展通过宿主公开的 `executionIdToCurrentId` 和当前工作流 `lastExecutionError` 关联事件，在 AstroPhoto 节点底部挂载可隐藏的 DOM Widget；详情对话框只展示可靠字段、可折叠技术类型和诊断导出，诊断默认取错误前后 5 分钟或最近 30 分钟。具体字段和交互以实现中的[节点错误详情组件](../../frontend/src/features/nodes/errors/NodeErrorDetails.tsx)和[诊断导出契约](diagnostics.md#诊断导出)为准。

## 设计确认与视觉验收

按[仓库的前端改动流程](../../AGENTS.md#用户可见前端改动)审阅方案。真实宿主界面由用户自行预览；Agent 按风险执行必要验证，提供需要观察的操作与状态，并根据用户反馈修正。按改动范围关注主题、画布模式、缩放、窄尺寸、长内容、中英文、键盘和可到达的状态；构建、源码、模拟环境与用户实际预览的证据分别记录。预览和测试方式见[开发与验证](../development.md#本机前端预览)。

## 状态与未完成项

| 项 | 状态 | 承接 |
| --- | --- | --- |
| 真实宿主界面预览：主题、窄侧栏、中英文、键盘与可到达状态 | 未验收，由用户预览 | 按 [comfy-frontend](../../.agents/skills/comfy-frontend/SKILL.md) 与 [用户可见前端改动流程](../../AGENTS.md#用户可见前端改动) |
| 节点错误详情、任务面板与诊断入口 | 已实现，真实宿主未预览 | 见下方测试入口 |
| 设备表单与非子帧多文件导入交互 | 已确认未实现 | [素材导入与设备表单](../../.agents/features/paused/feature/2026-12-06_素材导入与设备表单/log.md) |

## 代码与测试入口

| 范围 | 入口 |
| --- | --- |
| 业务界面 | `frontend/src/features/`、`extension/siril/frontend/` |
| 宿主适配 | `frontend/src/host/`、`extension/frontend-entry.ts` |
| 主题与共用组件 | `frontend/src/styles/theme.css`、`frontend/src/shared/`、`frontend/src/vendor/comfyui/` |
| 测试 | `frontend/tests/components/`、`frontend/tests/host/`、`pnpm -C frontend typecheck`、`lint`、`test`、`check:build`、`check:proxy` |

# 环境配置 · 技术设计与实施计划

[产品决定 Q01～Q08](plan.md) · 2026-12-20 · A～F 已实施。以下保留设计和计划，实际交付及验证范围见[实施核销](#6-实施核销)。G 暂缓。

## 1. 交互与组件

入口按 SettingsPage 现有行样式增加同级按钮。Sidebar 的 settings 联合类型增加 environment，返回判断覆盖两个子页，避免把 software 布尔值继续扩成多组布尔量。设置首页、软件页、环境页仍由现有侧栏切换，不引入路由库。页面顺序如下。

| 位置 | 内容与行为 |
| --- | --- |
| 顶部 | ResourceDetailHeader 返回、环境配置、恢复默认。恢复仅影响当前可编辑字段，F 涉及目录变化时保存前确认。 |
| 存储 | 当前目录可换行、打开按钮、所在卷可用量/总量、已登记素材大小。F 增加下次启动目录与变更按钮。 |
| 导入性能 | 三行数值，显示单位与实际单图上限。预算是估算，不承诺进程内存上限。 |
| 图像预览 | 悬停开关关闭时禁用延迟并保留值。尺寸和缓存仍作用于详情预览。 |
| AI 连接 | F 显示当前端口、可编辑的下次启动端口。连接详情沿用 McpConnectionPopover。 |
| 说明 | 存储操作靠右成组。公共 FormItem 的 tooltip 紧邻字段名，复用官方 Tooltip；移除分组级专用弹层。正文独立滚动，底栏不覆盖字段。 |
| 底部 | FormActions 固定取消和保存。页面正文单独滚动，沿用设备表单宽窄布局。 |

参照 EquipmentSetupForm 组合 FormLayout、SettingGroup、FormItem、FormActions、ResourceDetailHeader、共享 UI 输入/选择/按钮和 RequestReference。只为长路径和容量显示补必要样式。使用现有 i18n，按钮有可访问名称。首屏不显示无关技术提示。

进入时读配置，保留基线和草稿；未变化、加载或保存期间禁用保存。取消直接丢弃草稿返回设置，返回键、齿轮关闭及其他页面出口在脏状态下复用 confirmKey 确认丢弃。保存失败保留输入并定位字段，成功留页以服务端回包替换基线，显示生效反馈。保存中阻止重复提交和误离开。加载失败可重试，不能拿默认值覆盖未知配置。

## 2. 配置归属与持久化

- 当前 load_config 只解析数据根，Listener 在自己的启动边界读取 load_mcp_config。AppSettings 和 MediaSettings 已冻结，PreviewSettings 独立构造。保留这些模型，不做全局可变配置或通用配置中心。
- 建议由 host/extension.py 使用当前 ComfyUI 的 folder_paths.get_system_user_directory("astrophoto")，在该宿主系统目录下保存 environment.json。位置独立于 AstroPhoto 数据根，随宿主用户目录隔离。通过构造参数传给 Application，测试传临时目录，核心层不导入 ComfyUI。仅首次保存创建，启动不建空文件。
- 一个文件保存七项偏好及 F 的两项启动覆盖。悬停仍由前端执行，与其余字段一起提交，避免浏览器和服务端分两次保存。作用域为本机该宿主，切库保留设置。仅存用户覆盖值及 revision，不复制默认值、系统信息、实例 ID 或环境变量。无新增表、迁移、依赖或后台轮询。
- 配置服务由 Application 持有，使用现有配置模型的默认值、单位与约束。合并草稿后一次验证并构造不可变候选，针对多标签同时保存，在实例内串行比较 revision、同目录临时写入并原子替换，再发布内存快照。磁盘失败原配置不变，清理本次临时文件。读取时复用当前快照，不为每次导入读取 JSON。文件由本宿主单进程维护。
- 缺文件用默认值。文件不可读或损坏时报告配置故障，不静默覆盖或回落到其他数据根；保留宿主、提供明确的修复路径。端口字段单独解析，端口错误不影响素材库。重启后按实际加载结果判定是否仍待生效。

### 字段与建议控件

| 字段 | 默认 | 选择与映射 |
| --- | --- | --- |
| conversion_workers | 4 | 整数 1～8，沿用 MediaSettings |
| conversion_memory_bytes | 2 GiB | 建议 1、2、4、8、16 GiB |
| max_decoded_bytes | 512 MiB | 建议 256、512、1024、2048 MiB |
| hover_enabled | true | 仅素材悬停 |
| hover_delay_ms | 120 | 0、120、300、500 毫秒 |
| max_edge | 512 | 256、512、1024 像素 |
| cache_bytes | 32 MiB | 32、64、128、256 MiB |
| data_home | 用户主目录下 .astrophoto | F，绝对目录，遵守现有路径与存储准入 |
| mcp_port | 8765 | F，1～65535，沿用 ListenerPort，禁止与宿主本机 HTTP 端口冲突 |

档位为首版 UI 建议。服务端下发选项与默认值，前端仅格式化单位，字节用 1024 进制。只允许白名单值。导入性能弹层说明当前有效限制。

## 3. HTTP 与读取边界

沿用 /astrophoto/v1、JsonRoute、现有响应封装、错误码、请求编号和 ApiClient。通过 api/registry.py 在正式宿主安装，环境配置需在存储不可用时仍能修正启动项，不挂到统一依赖 storage ready 的业务能力组。参照 routes/status.py 的运行时路由。仅可信本机浏览器，使用 BrowserTarget.RUNTIME、现有本机请求头和 runtime 身份，写操作强制同源，拒绝 Agent。打开目录额外绑定当前库。无新增 MCP 工具。

| 路径 | 语义 |
| --- | --- |
| GET /settings/environment | Scope.OPTIONAL，返回 revision、values、defaults、choices、effective、sources、restart_required、storage。存储未就绪时容量为空，仍返回可用配置。 |
| PATCH /settings/environment | Scope.OPTIONAL，仅需 runtime 身份，存在绑定时可调整预览缓存。提交 expected_revision 与 changes。一次保存全部变更，返回新的配置部分，保留页面已有只读信息。 |
| POST /settings/environment/open-folder | Scope.STORAGE、BrowserTarget.STORAGE，空对象，仅打开服务端已验证的当前数据根。独立于保存，不接收路径。 |

示例仅展示业务字段，省略外层封装。

```json
{"expected_revision":3,"changes":{"conversion_workers":2,"hover_enabled":false,"max_edge":1024}}
```

- values 是表单可见的下次配置，effective 是实际使用的值，sources 标明来源，restart_required 仅列启动值有差异的字段。PATCH 只更新出现的键，null 表示清除对应用户覆盖，空路径、未知字段、错误类型和被锁定字段拒绝整次修改。恢复默认对发生变化的可编辑字段发 null。版本冲突返回 REVISION_CONFLICT，保留草稿并提示重新读取，不自动覆盖。
- 保存响应丢失时先 GET 对比目标值，不盲目重试。只读空间统计失败不改变保存结果。路径只在授权本机界面展示，错误详情与日志不回显原始输入。
- 前端需要在从未打开设置页时也获得悬停偏好。复用现有 /status 快照添加轻量的 hover_enabled、hover_delay_ms、max_edge，读取内存，不添加请求或在轮询里查磁盘。同步 Status schema 与 parseRuntimeStatus；当前页保存成功立即刷新对应偏好，其他标签沿用原状态刷新。防止旧响应覆盖新值，复用运行实例绑定与请求序号，必要时按 revision 忽略旧偏好。

## 4. 实际消费者与边界

### 存储

按 storage binding 的 layout.root 用 shutil.disk_usage 取所在卷容量。对 ManagedFile.size_bytes 做一次只读 SUM，空库为 0，标「已登记素材」，不把文件逻辑大小等同磁盘实际分配量。未就绪显示不可用。只在进入页面或主动重试读取，不递归遍历素材、不执行导入预检。复用 media/access.py 内 os.startfile 调用及错误映射，抽出最小共用打开动作，保留原素材归属检查。平台无能力时禁用并允许复制当前路径。

根据页面反馈取消 Q05 原方案，16～17 项已被替代。前端不再请求 /system_stats，环境接口不采集或返回 system，取消环境摘要复制。以下初版交付表和验证记录为变更前历史。

### 导入

当前 app.py 用 settings.media 创建 AssetOperationRunner，services/__init__.py 把 runner.settings 传入 MediaRuntime，imports/preview.py 做预算准入，commit.py 提交闭包，prepare.py 在工作线程读 runtime.settings。仅替换 AppSettings 无法更新这些消费者。

1. 固定任务池、排队上限、检查点和缓冲系数。MediaRuntime 从同一配置服务获取当前不可变 MediaSettings；预检开始只取一次，_Plan 记录三项导入参数或对应不可变快照。沿用 import_pixel_budget、conversion_slots 和原有单图限制。不得复制运行实例、计划字典或工作线程池。
2. 新提交先保留已有回执的幂等返回。未提交计划若三项已变化，返回配置变化冲突，引导重新检查文件，保留选择及资料。只改悬停或端口不使导入失效。以提交时取快照为界，已接受及排队任务沿用原值，将参数显式传至 conversion_window 和解码调用，禁止工作线程逐帧读最新配置。
3. 新建、追加和失败重试共用准入逻辑。重试按新设置重新预检，既有操作查询不重复入队。HTTP 与 MCP 共用导入服务。库内原样复制和视频流不因图像转换并发发生变化。设置保存不占用素材写事务，不改业务回执。

### 预览

- useAssetPreview.ts 现有 120 ms 常量改读响应式偏好，关闭时在素材悬停入口阻止弹层和请求。保留详情预览、序列成员、取消旧计时器、AbortController 和 Blob URL 释放。尺寸变化重载当前可见图，缓存额度变化不强制重取。
- AssetPreviewService 已有 _slot、OrderedDict、_size。每次取得现有生成锁后读取最新预览配置，尺寸改变时在下一次查缓存前清空旧尺寸，缩容时按原 LRU 驱逐；保存后对已绑定服务复用同一锁及时执行一次调整，未绑定时下次构造使用新值。旧请求结束后不得把旧尺寸作为新尺寸命中。保持原有文件身份、权限和版本检查。锁外不直接改缓存，不新增第二套缓存。

### F 启动配置

1. 显式启动参数优先于非空环境变量，其次用户保存值、程序默认值。开发脚本当前固定注入开发根和解析后的端口，明确显示为外部管理并锁定。沿用原脚本快速复用与端口核对，不让开发数据指向正式库。正常宿主无覆盖时才可改。保存新端口不修改当前 Listener，重试仍用当前设置；新进程由 load_mcp_config 取值。端口实际占用以启动绑定为准，失败仍可改回。
2. 目录使用绝对路径输入，展示当前与目标，确认「切换整套数据，原库保留，不复制文件，重启后生效」。保存前仅只读核对目录类型、权限、已知库身份及非空无关目录，沿用现有准入，拒绝相互嵌套。允许新目录或可识别的现有库。保存不初始化、不迁移、不接管锁。
3. 重启时沿用 StorageRuntime 锁和开库验证。目标不可用则显示原因，允许从设置改回并重启，不悄悄打开别的库。恢复默认同样受确认约束。验证在隔离宿主和临时数据根完成，不切换日常库。

## 5. 实施计划与验收

路径简记 B = src/astrophoto，F = src/frontend/src。下表中的「新增」为预计文件，其余沿用或修改。共享配置、契约、侧栏与翻译按批次由同一负责人整合。没有计划删除或迁移旧业务数据。

| 批次与编号 | 可交付操作及预计文件 | 验收 |
| --- | --- | --- |
| A 01～04 | 01 建立默认与持久化，新增 B/core/config/environment.py、B/services/environment.py。02 B/host/extension.py、app.py 装配。03 新增 B/schemas/environment.py、api/routes/environment.py，接入 api/registry.py。04 修改 F/features/sidebar/Sidebar.vue、settings/SettingsPage.vue（同属 features），新增 F/features/settings/EnvironmentPage.vue、environment.ts，贯通读取、草稿和保存。 | V01 默认读取不落盘，修改、取消、恢复、重启回读。V02 双标签冲突、磁盘写失败、非本机与错误 runtime 拒绝。 |
| B 05～07 | 05 B/database/repositories/assets/queries.py 沿用现有 SUM 统计口径，直接汇总全库登记大小。06 复用 B/services/media/access.py 打开动作及当前绑定。07 页面展示目录与容量。 | V03 空库、缺库、卷失败、长路径；打开动作拒绝外部路径和过期实例。 |
| C 08～11 | 08 B/services/__init__.py、media/runtime.py（services 下）接入快照。09 B/services/media/imports/models.py、preview.py 对齐预检。10 commit.py、prepare.py 传入任务。11 核对 retry.py、append.py 和 HTTP/MCP。 | V04 运行和排队期间改预算，旧批不变，新批按新预算。V05 未提交计划变化、已提交重复请求、追加和重试。 |
| D 12～15 | 12 B/schemas/status.py、api/routes/status.py 与 F/runtime/services/runtimeStatus.ts 同步偏好。13 F/features/assets/composables/useAssetPreview.ts 和素材弹层接线。14 B/services/assets/preview.py 接入尺寸与缩容。15 联合回读。 | V06 从未打开设置也遵循偏好，关闭不影响详情。V07 生成中调整尺寸、缓存缩容、切换成员和释放。 |
| E 16～19 | 16 接入系统摘要。17 脱敏复制。18 F/i18n/locales/{zh,en}.json、共享表单与多宽度联验。19 同步 docs/backend/config.md、docs/frontend/components.md、docs/testing.md、本 Feature 和 js/ 构建产物。各批翻译与测试随实现交付。 | V08 CPU 模式、缺项、剪贴板失败、复制无隐私信息。V09 320/420/760 CSS px 下无溢出，键盘与离开确认正常，软件管理返回路径不变。 |
| F 20～24 | 20 B/core/config/app.py、mcp.py 和 B/mcp/lifecycle.py 接入启动优先级。21 环境页外部锁定与待重启反馈。22 目录确认与只读准入。23 MCP 冲突及恢复。24 隔离重启联验并同步文档、翻译和产物。直接复用 scripts/start_astrophoto_dev_host.ps1 的显式覆盖。 | V10 切 A→B→A，原库内容不变，失败可改回。V11 显式端口、环境覆盖、占用、重启前后实际地址。V12 开发脚本仍复用原实例。 |
| G 暂缓 | 临时文件统计与清理、数据库占用及日志目录便利操作留待另行评估。 | 本轮无清理入口。 |

测试预计新增 tests/unit/core/test_environment.py、tests/contract/http/test_environment.py、tests/integration/services/test_environment.py、F/features/settings/EnvironmentPage.test.ts、src/frontend/tests/e2e/environment.spec.ts。扩充 tests/integration/host/test_launch_config.py、tests/contract/http/test_asset_preview.py、src/frontend/tests/integration/runtimeStatus.test.ts 及相关导入测试。复用临时目录、生成图像和现有宿主夹具。

首版出口为 A→B/C/D→E，F 独立验证重启。各批检查实际响应与消费者，不能以表单回显代替任务、JPEG 尺寸或真实开库证据。实施时合并受影响 pytest、Ruff、前端专项、类型检查、ESLint、多宽度 Chromium 和构建。按项目规则在联合验收前安排授权范围内的独立评审与宿主验证。本轮用户明确跳过独立评审。

## 6. 实施核销

后续界面修订采用[表单字段说明](../../../../../docs/frontend/components.md#表单字段说明)。目录、三个导入参数、悬停延迟、预览边长和缓存、MCP 端口共八处按需说明。保留当前目录复制和打开操作。

2026-12-20 · 工作树联调，未提交。沿用上表 B/F 路径缩写。

| 批次 | 实施与差异 | 证据与范围 |
| --- | --- | --- |
| A 01～04 | 配置文件沿用 core/files 原子写入与严格 JSON 读取，Application 持有 Environment。SettingsPage 组合环境页，Sidebar 统一返回，运行时请求守卫增加读写白名单。 | V01～02 临时文件、故障写入、版本冲突、非法请求及失效实例通过。首次实机发现 HTTP 排除了默认字段，已在响应模型显式序列化完整九项并补 GET、PATCH 回归。 |
| B 05～07 | 使用资产查询聚合与当前库绑定。将 F/features/assets/model/formatSize.ts 移至 F/shared/formatSize.ts，原详情、清单和卡片同步引用。 | V03 空库与登记大小、不可用库、拒绝传入任意路径已验证。未真实打开用户文件管理器。 |
| C 08～11 | 额外接通 generated.py、publish.py 的整组窗口。core/error_details.py 放行配置冲突原因，useAssetImport 与 AssetImportPage 重新检查并等待用户确认。整合期间工作树另有导入性能修改，追加路径保留暂存层创建父目录的行为，其他并行改动不归本 Feature。 | V04～05 预检后参数变化、已入队快照、重复提交与二次确认有专项反例。运行媒体、追加、恢复、HTTP/MCP 回归。未执行大规模压力负载。 |
| D 12～15 | 接通 AssetBrowser 和 OrganizationTree，保留分组卡片。状态快照驱动悬停偏好，沿用预览生成锁。 | V06～07 HTTP 写入后重读状态，生成 FITS 的预览从 512 变为 256。已有取消、文件身份及并发命中用例通过；未单独模拟生成途中缩容的竞态。 |
| E 16～19 | 翻译、构建及三份指南已更新。采用 F/features/settings/EnvironmentPage.browser.test.ts 和现有组件专项，未新增重复的 E2E 工程。 | V08～09 中英文 320、420、760 px Chromium 布局、保存、非法端口、恢复草稿及摘要白名单通过。未操作用户剪贴板。 |
| F 20～24 | 复用 load_config，host/extension.py 在装配层合并启动覆盖；storage/initialization.py 提取已有库只读校验；MCP 在启动时接收已选端口。开发脚本保持外部管理。 | V10～12 临时 Application 实例 A→B→A 保持原身份、目录被锁时可修改下次目标、无关目录拒绝、真实 socket 占用及端口冲突通过。原宿主保持开发根及 8765，未在日常库执行切换。 |

### 验证记录

- 主测试位于 tests/contract/http/test_environment.py、tests/integration/services/test_environment.py。配置单元与运行时场景合并复用临时实例，无独立 test_launch_config 修改。后端专项 193 通过，9 个需外部相机样本的可选用例跳过。Ruff check 和 format --check 通过。
- 前端专项 15 个文件 141 通过。pnpm typecheck、pnpm typecheck:test、pnpm lint 通过。复用当前工作树 pnpm watch 构建，保留监听。
- 原宿主 8188 重载后 HTTP ready、MCP running，原开发库实例 ID 不变。环境接口及 /status 返回完整默认配置和预览，系统信息读取成功，服务的 main.js、assets/main.css 与工作树字节一致。真实宿主只读，写入及重启切换使用临时目录与实例。未接管用户页面。
- 本轮不包含 Batch G、全量 CI、发布或用户体验签收。专项命令见 [测试指南](../../../../../docs/testing.md#专项测试)。

## 7. 跨页面字段说明

本轮仅前端。组件接口和取舍见[前端规范](../../../../../docs/frontend/components.md#表单字段说明)。以下为本轮完成范围。

| 批次 | 实际接入与核对 |
| --- | --- |
| A | shared/components/FieldHelp.vue 承接 FormItem 的官方 Tooltip 实现。可访问名称与字段区分，悬停、聚焦、点击均可查看。提示开启时在当前界面优先处理 Escape，避免导入页面同时返回。 |
| B | DeviceForm 解释型号、设备名称及相机原生阵列。EquipmentSetupForm 说明主光学设备、附件、滤镜和其他设备。锁定原因及成员异常保留。 |
| C | AssetImportDetails、AssetEditForm、AssetBatchEdit 共用帧类型及角色文案。AssetEquipmentFields 和导入页共用组合说明。 |
| D | AssetCaptureNumber 贯通导入、编辑与筛选。AssetCalibrationField 保留分段选择，说明根据默认项是否可用区分。AssetHistorySwitch 统一导入和编辑的历史设备开关，未改变业务提交条件。 |
| E | AssetImportSource、AssetImportReview、AssetImportFiles 提供导入方式、路径、重复选择和帧序说明。ProjectAction 说明添加引用与目录用途。目录删除、引用移除影响仍可见。 |
| F | 中英文资源、前端 AGENTS、组件和开发指南已更新。独立挂载补齐 TooltipProvider，公共宽度测试检查字段名与图标间距，校正选项与说明按钮分别断言。 |

验证采用 src/frontend 目录的 `pnpm test FormItem EnvironmentPage Equipment DeviceForm AssetImport AssetEdit AssetDetails AssetBatchEdit AssetFilterMenu AssetLibrary AssetManagementActions ProjectsPage ProjectAction AssetsPage OrganizationTree architecture i18n`，33 个文件共 233 项通过。Chromium 覆盖中英文、环境配置 280～760 px 和公共表单 240～960 px 的多个宽度，含导入步骤、筛选、项目引用与设备选择。pnpm typecheck、pnpm typecheck:test、pnpm lint 均通过。复用本工作树 pnpm watch，8188 提供的 main.js 与 assets/main.css 和本地字节一致。未操作用户页面，待体验验收。

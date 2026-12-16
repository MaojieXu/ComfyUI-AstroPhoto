# 双语适配缺口审计

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：**活动**（research → 修复，2026-12-08）。用户已确认在本 Feature 内就地修复确认的问题（R3）。
- 目标与范围：用户可见标题、正文、操作按钮、状态说明跟随 ComfyUI 当前语言；范围含侧栏、素材、设备、项目、存储、Siril、节点、MCP、任务面板、诊断与确认弹窗。第三方宿主自身文案不属本扩展。
- 当前进度：完成 4 路只读分区审查与两轮独立复审；已修复 15 项用户可见问题，并按复审修正 3 个 P1（兼容性组件名静默回退、客户端任务错误换语言后丢失、数据目录常驻通知不重建）与 8 个 P2（含复审发现的轮询失败通知丢失回归）；复审结论 OK with notes，无 P0/P1 遗留。
- 剩余工作：真实宿主中英预览（用户执行）；`localized_name` 端口标签需宿主确认；诊断 zip 说明双语、MCP 工具说明与 docs 单语、剩余无调用方词条与 `OperationProgress.vue`、节点内联 aria 文案一致性维持现状，等待决定。
- 待决定事项：C1 端口 `localized_name` 是否随标签一起写入；C2 诊断导出 `README.txt` 是否补中文；C3 其余无调用方词条、`OperationProgress.vue` 与 `attributes.ts` 未使用导出是否清理；C4 宿主对话框标题栏与 `showDetails` 标题是打开时的快照，是否需要同步更新（受宿主 API 限制）；C5 公共词条不能新增 `siril` 键（受 `tests/packaging/test_contents.py` 公共前端边界门禁约束），Siril 组件名继续用后端标签回退。

## 当前需求

- **R1（已确认）**：建立 Feature 专门负责盘点双语未适配位置。
- **R2（已确认）**：边界为前端用户可见面与 MCP 通知；MCP 工具说明、`docs/`、CLI 输出保持现有语言安排，不在本轮范围。
- **R3（已确认）**：确认的问题就地修复，保持既有交互与业务语义；需要改变错误契约、交互方案或宿主行为的事项先列影响再决定。
- **R4（已确认）**：错误摘要按稳定错误码翻译，未知错误用通用本地化文案；错误码、诊断编号、路径、命令、URL、工具名、Windows/Siril 原文与用户输入保留原样，原始错误放进诊断详情。
- **R5（已确认）**：通知标题、正文、按钮同语言；切换语言后持续通知更新且不堆叠，同一失败仍只保留一条，重试与诊断动作仍可用。
- **R6（已确认）**：先跑 typecheck、lint、翻译键检查与受影响组件测试；静态扫描无法覆盖的回归补运行时用例，至少覆盖语言切换、已显示的持续通知与未知错误回退。

## 方案与决策

共因修复（优先在共享路径解决）：

- **错误摘要单一入口**：`i18n/errorText.ts` 接受 `{code, status}`，`errors.http` 因此带上 HTTP 状态；`LibraryError`、`DiagnosticsDialog` 传完整 `ApiError`。原始异常、后端 `message`、系统原文只留在诊断/详情行。
- **持续通知重建**：`shared/IssueNotice.ts` 既有 `watch(locale)`；新增 `taskState.refreshTaskNotifications()`（`TaskPanel.vue` 监听 locale）与 `useStorageLifecycle` 的 `refreshNotifications()`（失效、重置进度、成功通知），都是 dismiss 旧 toast 后重建，不新增长期条目。
- **语言同步统一**：`diagnostics/open.ts` 与 `nodes/errors/open.ts` 由一次性 `normalizeLocale` 改为 `host/locale.ts` 的 `watchLocale`，打开中的对话框随语言重译，卸载时解除监听。
- **不再把译文存进状态**：`StoragePage.vue`（限额错误）、`CatalogProjects.vue`（重名/非法名提示）、`CameraPresets.vue`（预设提示）、`CommonNodePreview.tsx`（预览状态）改为保存词条键或状态枚举，渲染时 `t()`/`errorText()`。
- **缺失词条**：MCP `HOST_NOT_LOCAL`/`CODE_MISSING`/`SERVER_STOPPED` 与 `mcp.statusFailed`；`errors.IMPORT_SESSION_ENDED`；`nodePreview.readingFiles/noFits/unreadable/generating/checking/chooseFile`；`assetLibrary.catalogFields.{dimensions,channels,optical_members}`；`storage.locationLimitUnit`；`equipment.fields.accessory_id`；`assetLibrary.missingSelection`。
- **复审补充**：`compatibility.component` 改为真正嵌套对象以命中路径解析；客户端任务错误在换语言时优先于同 id 回执重建，并复用 `failedHint`；数据目录常驻通知（含 acknowledge 动作）一并重建，已确认条目不复活；轮询失败通知记住标题键与错误码，换语言后重建（修复重建逻辑带来的回归）；`submissionError` 与诊断导出错误改存错误码/错误对象后渲染；`errorText` 在取消、设备错误与 Siril 取消提示等遗漏点改传完整错误对象；`stopLocale` 声明上移避开 TDZ；MCP 码门禁同时覆盖 `"code": "X"` 与 `code = "A" if … else "B"`；删除 `pendingCount`、`equipment.fields.accessory_ids` 两个无引用键。
- **公共边界**：`compatibility.component` 不能补 `siril` 键，`tests/packaging/test_contents.py` 禁止公共前端源码出现 `siril`；Siril 名称继续由后端标签回退（C5）。
- **文案修正**：`compatibility.unsupported` 中英区分「超出已验证范围」；`compatibility.component.*` 本地化组件名（Siril 名称由后端标签回退）；`storage.path` 中文改「本地绝对路径」；英文 `MasterFrame` → `Master Frame`；中文 `managed` 统一「受管副本」；FFT 中文端口名对齐 `nodeDefs`；设备/设备组合删除确认改用既有专用确认词条。

已核对非问题：

- en/zh 键集合对称、无空值，同值条目仅为技术缩写（`L/R/G/B/Hα/OIII/SII`、`ISO`、`FWHM`、`1/2`、`ComfyUI`、`NOMAD/APASS/Gaia/sRGB/Rec. 2020/Lanczos2-4/CFA/Drizzle/Turbo/k-MAD/RBF`、`Siril`、`{scope} · {name}`）。
- `locales/en/nodeDefs.json` 不存在且非缺失：英文节点名与描述来自 `NodeDefinition` 的 `LocalizedText`；生成脚本只写中文 `nodeDefs.json` 与两侧 `nodeCategories`。
- Bundle 词条合并不覆盖空表（`createFrontendI18n` 只在 `undefined` 时跳过，`errors` 深合并），`Localization.test.ts` 已覆盖。
- 选项标签、预览倍率、兼容性状态、任务状态、存储阶段等动态键的取值域与词典闭合；MCP 客户端名、URL、修复命令按原文保留。
- 节点画布标题、端口、tooltip 弹层、通知外观、宿主错误面板短原因由 ComfyUI 宿主渲染，归属宿主。
- `astrophoto/` 后端除 `host/native_dialog.py` 外无用户可见硬编码译文，`native_dialog` 本身已双语取值。

本轮未改（记录为剩余或待决定）：

- 节点端口 `localized_name` 只在 `fitsSource.tsx` 写入，Siril 连接状态端口只写 `label`（C1，需真实宿主确认显示优先级）。
- 诊断 zip 内 `README.txt` 仅英文（C2）。
- 无调用方词条、`OperationProgress.vue`、`attributes.ts` 未使用导出（C3，避免与并行改动冲突）。
- 诊断弹窗不回显 `operationId`/`runId`（与语言无关，记录备用）。
- MCP 工具说明与 `docs/` 保持单语（R2 边界）。

## 验收场景

### S1：词条键对称与占位符（关联 R1、R6）
- 前置条件：5 组 en/zh 词条可读。
- 操作与输入：`pnpm -C frontend exec vitest run tests/components/Localization.test.ts`。
- 预期结果：键集合、空值、占位符集合一致；同值条目只能是技术缩写白名单。
- 当前验证：**已执行并通过**（5 passed）。`parity()` 新增英文空值与 `{placeholder}` 比对，新增同值白名单用例与 `errorText` HTTP 状态/未知回退用例。

### S2：字面量键与错误码门禁（关联 R1、R4）
- 操作与输入：`uv run pytest tests/packaging/test_frontend_translation_keys.py tests/packaging/test_error_catalog_translations.py -q`。
- 预期结果：公共/Bundle 词条键可解析；后端错误码与 MCP 运行时码在 en/zh 均有非空文案。
- 当前验证：**已执行并通过**（5 passed）。新增 `test_every_mcp_runtime_failure_code_has_english_and_chinese_text`。

### S3：未知错误码回退（关联 R4）
- 操作与输入：任务回执错误码设为 `SOMETHING_NEW`，观察任务通知。
- 预期结果：正文为 `errors.unknown`，不出现 `errors.SOMETHING_NEW` 之类的裸键。
- 当前验证：**已执行并通过**（`TaskPanel.test.ts` 新增用例）。

### S4：持续通知随语言切换（关联 R5）
- 前置条件：任务失败通知、存储等待用户处理通知常驻。
- 操作与输入：切换 `Comfy.Locale` 中英。
- 预期结果：旧 toast 被关闭，按新语言重建一条；标题、正文、按钮同语言；不堆叠。
- 当前验证：**已执行并通过**（`TaskPanel.test.ts`、`StorageLifecycle.test.ts` 新增用例断言 dismiss 旧 id、标题与描述切换为新语言；`McpIndicator.test.ts` 既有 PORT_IN_USE 用例继续覆盖详情动作）。

### S5：重建失败弹窗只显示本地化原因（关联 R4）
- 前置条件：重建请求已受理，后台步骤失败并带英文 `message`。
- 操作与输入：打开重建对话框等待失败。
- 预期结果：`role="alert"` 显示 `errors.<CODE>`，后端英文句子只出现在诊断详情。
- 当前验证：**已执行并通过**（`StorageLifecycle.test.ts` 新增用例，断言弹窗正文等于词典文案且不含英文原文）。

### S6：MCP 失败码与状态查询失败（关联 R4、R5）
- 操作与输入：`HOST_NOT_LOCAL` 失败与 `GET /mcp` 查询异常各一次。
- 预期结果：正文为对应中英文案，标题不再是「状态未知」，原始 message 仍在详情。
- 当前验证：**已执行并通过**（`McpIndicator.test.ts` 两个新用例）。

### S7：节点中文显示名与输入名（关联 R1）
- 操作与输入：`uv run pytest tests/nodes/test_registration.py -q`。
- 预期结果：每个节点有中文 `display_name`；已翻译输入有非空 `name`，英文有 tooltip 时中文也有。
- 当前验证：**已执行并通过**（6 passed）。

### S8：真实宿主中英切换（关联 R1–R5）
- 前置条件：本地宿主已开库，画布含 AstroPhoto 节点。
- 操作与输入：设置 → 通用 → 语言中英切换；依次查看一条成功通知、一条失败通知、一个已打开的诊断窗口、Siril 软件候选与验证时间、素材校准比较、设备组合删除确认、任务面板。
- 预期结果：各处文案随语言；常驻通知只有一条；重试与诊断仍可点；原始错误可在详情查到。
- 当前验证：**未执行**，需用户操作真实宿主（组件模拟与构建产物已通过，不等同界面验收）。

### S10：复审修复项回归（关联 R3、R5）
- 操作与输入：`pnpm -C frontend exec vitest run tests/components/{Compatibility,TaskPanel,StorageLifecycle,McpIndicator}.test.ts`。
- 预期结果：兼容性组件名随语言；客户端任务错误换语言后仍只有一条且保留 hint；数据目录常驻通知换语言重建；MCP 换语言关闭旧 toast。
- 当前验证：**已执行并通过**（随全量 420 passed，含轮询失败换语言、客户端错误与常驻 notice 三类）；复审复核结论见关键变化。

### S9：前端静态检查（关联 R6）
- 操作与输入：`pnpm -C frontend typecheck`、`pnpm -C frontend lint`、`pnpm -C frontend test`。
- 预期结果：全部通过（`test` 含构建产物与 47 个测试文件）。
- 当前验证：**已执行并通过**（typecheck、lint 无输出；416 passed / 47 files，构建更新 `js/main.js`）。

## 影响文件

- 2026-12-08｜新增｜`.agents/features/paused/research/2026-12-08_双语适配缺口审计/log.md`｜建立审计 Feature。
- 2026-12-08｜修改｜`frontend/src/i18n/errorText.ts`｜错误摘要接受 `{code,status}`，HTTP 状态进入 `errors.http`。
- 2026-12-08｜修改｜`frontend/src/i18n/locales/en/{sidebar,assets,mcp}.json`、`frontend/src/i18n/locales/zh/{sidebar,assets,mcp}.json`｜补 MCP/导入/节点预览/校准/存储/设备词条，修正 unsupported、路径、Master Frame、受管副本、FFT 端口名。
- 2026-12-08｜修改｜`frontend/src/features/storage/useStorageLifecycle.ts`｜重建失败正文改用错误码文案；语言切换重建常驻通知。
- 2026-12-08｜修改｜`frontend/src/features/storage/StoragePage.vue`｜限额错误改存键、容量上限单位并入词条。
- 2026-12-08｜修改｜`frontend/src/features/tasks/taskState.ts`、`frontend/src/features/tasks/TaskPanel.vue`｜新增 `refreshTaskNotifications()` 并在语言切换时调用。
- 2026-12-08｜修改｜`frontend/src/features/diagnostics/open.ts`、`frontend/src/features/nodes/errors/open.ts`｜诊断与节点错误对话框改用 `watchLocale`，卸载时解除。
- 2026-12-08｜修改｜`frontend/src/features/diagnostics/DiagnosticsDialog.vue`｜错误摘要传完整 `ApiError`。
- 2026-12-08｜修改｜`frontend/src/features/nodes/NodesPage.tsx`｜书签失败通知走 `errorText`，不再直出错误码。
- 2026-12-08｜修改｜`frontend/src/features/sidebar/McpIndicator.tsx`｜状态查询失败使用专用标题。
- 2026-12-08｜修改｜`frontend/src/features/sidebar/CompatibilitySection.tsx`｜组件名按词条回退，补齐前端中文。
- 2026-12-08｜修改｜`frontend/src/features/assets/{DirectImportProgress.vue,LibraryError.vue,ImportAssets.vue,SourceBrowser.vue,CatalogProjects.vue}`｜项目关联失败与书签失败改错误码文案、导入存储失败内联说明、空目录提示、项目加载态、提示改存键。
- 2026-12-08｜修改｜`frontend/src/features/equipment/{CameraPresets.vue,pages/EquipmentDetails.tsx,pages/OpticalTrainDetails.tsx,pages/OpticalTrainEditor.tsx}`｜提示改存键、删除确认改用专用词条、附件单选改单数键。
- 2026-12-08｜修改｜`extension/siril/frontend/CommonNodePreview.tsx`｜预览状态改为枚举 + 渲染时解析，随语言切换。
- 2026-12-08｜修改｜`extension/siril/frontend/SingleImagePreview.tsx`｜统一 `tr(zh, en)` 参数顺序，避免复制到其他文件时语言互换。
- 2026-12-08｜修改｜`extension/siril/frontend/SirilNodes.tsx`｜FFT 中文端口名对齐节点声明。
- 2026-12-08｜修改｜`extension/siril/frontend/SirilSettings.tsx`｜验证时间按界面语言格式化。
- 2026-12-08｜修改｜`docs/modules/frontend.md`｜补充错误摘要按码取值、原始错误只进诊断、持续通知随语言重建的契约。
- 2026-12-08｜修改｜`frontend/tests/components/{Localization,McpIndicator,StorageLifecycle,TaskPanel,Library,Compatibility}.test.ts`｜新增语言切换、未知码回退、重建失败、MCP 失败码、词条对称与占位符、兼容性组件名与 unsupported/unverified 区分用例；修正附件单选标签选择器。
- 2026-12-08｜修改｜`frontend/tests/host/equipment-host.mjs`｜设备组合附件控件选择器改为单数标签。
- 2026-12-08｜修改｜`tests/nodes/test_registration.py`｜补中文 `display_name` 与输入名断言（tooltip 仅在英文有时要求）。
- 2026-12-08｜修改｜`tests/packaging/test_error_catalog_translations.py`｜新增 MCP 运行时错误码双语门禁。
- 2026-12-08｜修改｜`js/main.js`、`js/assets/main.css`｜`pnpm -C frontend test` 构建产物。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-08：建立 Feature，只登记范围与初筛事实（未修改实现），见初筛 G1–G5。
- 2026-12-08：用户确认就地修复并指定四个分区。4 路只读审查返回：2 个 P1（MCP 三个失败码缺词条、重建失败弹窗直出英文 message）与主要 P2（任务通知不随语言、诊断/节点错误对话框不随语言、预览状态冻结、camera/校准/项目静默英文键名、设备删除确认复用泛化文案、词条缺失与 `errors.http` 缺状态值）。
- 2026-12-08：完成共因修复（错误入口、通知重建、语言同步、状态改存键、词条补齐与文案修正），并补 S1–S7 的自动化覆盖。
- 2026-12-08：验证结果：`pnpm -C frontend typecheck`、`lint` 无输出；`pnpm -C frontend test` 416 passed / 47 files（构建产物已更新）；`uv run pytest tests/packaging tests/nodes -q` 除既有 `test_library_architecture.py::test_domain_sql_mutations_are_in_writers`（`astrophoto/assets/library/workspace_delete.py`，非本 Feature 改动）外通过；`uv run python -m scripts.siril_locales --check` 退出码 0。
- 2026-12-08：独立复审返回 OK with notes：3 个 P1（`compatibility.component.*` 为扁平行导致 vue-i18n 路径解析失败、`refreshTaskNotifications` 先取 receipt 导致客户端错误通知丢失、数据目录常驻 notice 未重建）与 14 条 P2。已修复 3 个 P1 与 P2 的 4/7/8/9/10/11/12/14 项；其余（宿主标题栏快照、节点内联 aria 一致性、动态键前缀门禁）记录为 C4 与后续项。
- 2026-12-08：复审复核确认 3 个 P1 均已修复，另发现并已修正“轮询失败通知换语言后消失”回归（记住标题键与错误码重建，并补用例）；兼容性测试改为按 `dd` 行断言，MCP 码门禁覆盖三元赋值；`component.siril` 因公共前端边界门禁不新增（记入 C5）。
- 2026-12-08：最终复测：`pnpm -C frontend test` 420 passed / 47 files；`typecheck`、`lint` 无输出；`uv run pytest tests/packaging tests/nodes -q` 仅既有 `test_library_architecture` 失败；`scripts.siril_locales --check` 退出码 0。

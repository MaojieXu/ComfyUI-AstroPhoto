# 前端界面按宿主基线整改

## 当前状态

- 状态：活动 / 业务实现与自动化检查已完成，待用户在真实宿主预览。
- 目标：把前端 UI 代码里与宿主基线不符的结构、控件与样式收敛到[宿主视觉基线](../../../../../docs/modules/frontend-design.md)与[组件选型](../../../../../docs/modules/frontend-components.md)，去掉第二套控件体系与死代码。
- 当前进度：A–F 全部落地，涉及 `frontend/src`、`extension/siril/frontend`、`js/` 共 90 个文件，含 3 条并行车道的改动。自动化检查全部通过。
- 剩余工作：用户预览；两项与本轮无关的既有失败待归属方修复。
- 待决定事项：无。

## 当前需求

- **R1 机制换向（A）** 撤销 `theme.css` 对 `button`、`input`、`select` 的全局默认样式，改为显式类 `.ap-button`、`.ap-row`、`.ap-row-stack`、`.ap-input`、`.ap-page-heading`；删除 `ap-native-button`（156）、`ap-native-input`（31）、`ap-native-search` 全部使用点，修复 16 处漏加豁免类导致的样式破损。
- **R2 死代码清理（B）** 删除代码中已无引用的 CSS 选择器（探查确认 38 个）与随之失效的规则。
- **R3 页头归一（C）** 四套「返回 + 标题」类合并为 `.ap-page-heading`，去掉跨 feature 借类与 `SourceBrowser` 引入 `storage.css`。
- **R4 原生控件归位（D）** 诊断工作的单选组改用设计系统 `RadioGroup`、脱敏勾选改用 `Checkbox`；`CatalogOpticalBinding` 的原生下拉改用 `ComfySingleSelect`；自绘复选框尺寸收敛；裸 `<button>` 按行或按钮语义使用项目类或设计系统 `Button`。
- **R5 文案进词条（E）** `SirilNodes.tsx` 内 32 处内联中英文字面量移入 `locales/*/siril.json` 并通过 `nodeLabels.ts` 读取；SPCC 条目改走 `t()`；节点预览的输入/输出标签进 `nodeComponents` 词条。
- **R6 状态与尺寸归口（F）** 补齐 hover、focus、disabled；阶梯外间距与圆角归到 4/8/12/16 与 4/6/8/16；字号只收敛档位外标题值；rem/em 换算为 px；硬编码色值改用语义 token。
- **范围约束** 不改字体族与根字号（`theme.css` 仍为 13px system-ui，属另一项）；不改业务行为、接口契约与 i18n 键名风格。

## 方案与决策

- **按文件所有权切车道，不按批次切**：六个批次共用 `theme.css`、feature CSS 与少数混合组件，同文件多写者必然冲突。全局层由主 Agent 独占；三条并行车道按目录隔离（素材；侧栏存储任务诊断；节点设备共用），批次在车道内顺序执行。
- **先换向再清理**：`theme.css` 先撤掉全局元素规则，`ap-native-*` 立即变成惰性类，其他车道删它才是安全的。16 处漏加的豁免类随之不再需要修复——它们本来就是机制缺陷的产物。
- **契约由主 Agent 定义**：五个项目类的取值写入长期文档，车道只消费不定义，避免出现第二个 `theme.css`。
- **文案落点**：模块级函数拿不到 `useI18n()` 的 `t`，沿用项目已有的 `optionLabels.ts` 模式，新增 `nodeLabels.ts` 直接读两份 JSON；组件作用域内仍用 `t()`。所有文案进入 bundle messages，构建期对称检查生效。
- **诊断单选不改语义**：探查记录曾把 3 个 `type="radio"` 误记为复选框；按用户确认的组件选型规则改用 `RadioGroup` 保留三选一语义。
- 探查基线为 `reference/ComfyUI_frontend` tag `v1.59.6` 与 `@comfyorg/design-system` 1.2.0。
- **三条并行车道的结果**：素材面（21 文件 + `assets.css`）重写样式、原生 select 改 `ComfySingleSelect`、`SourceBrowser` 去掉 `storage.css` 依赖并把 `ap-storage-*`/`ap-directory-*` 改名为自有的 `ap-source-*`，避免与存储车道重复定义；侧栏存储任务诊断面把模块行、任务折叠行、软件行改用 `.ap-row`，诊断 scope 改 `RadioGroup`；节点设备共用面删 19 个文件里的豁免类、删自绘复选框死规则、`siril.css` 的 rem 全部换算为 px。
- **`.ap-row` 的宽度语义**：`width: 100%` 会让 flex 行内的尾部操作被挤到下一行，素材面用更高特异度覆盖了 `.ap-assets-row > .ap-asset-main` 与 `.ap-project-row-name`；后续改 `.ap-row` 宽度时需同步这两处。
- **测试跟随控件替换**：`AssetsLibrary.test.ts` 的原生 `select` 断言改为 `combobox` + `option` 交互，标签取实际词条 `Equipment Train`。
- **`.ap-input` 补禁用态**：文档声称五类自带禁用态，实现漏了 `:disabled`，已补在 `theme.css`。
- **`CropRegion` 与节点预览文案**：裁剪控件的 14 处 `tr(zh, en)` 改为 `cropMessage()` 读词条，节点预览的输入/输出/文件预览/预览文件与复制按钮文案改走 `nodeComponents.*`；`siril.json` 与 `sidebar.json` 同步补键。
- **保留的既有选择器**：`.ap-module`、`.ap-task-toggle`、`.ap-workspace-row`、`.ap-software-open` 被组件测试与 `tests/host/*.mjs` 直接查询，只加 `.ap-row` 不改名。

## 验收场景

### S1：机制换向后设计系统控件不被全局规则污染（关联 R1）
- 前置条件：`theme.css` 已换向，各车道已删除豁免类。
- 操作与输入：`rg "ap-native-(button|input|search)" frontend/src extension/siril/frontend`；打开设置、素材、存储页对照按钮与输入外观。
- 预期结果：检索为 0；设计系统 Button/Input 保持自身背景、内距与焦点环；裸行与裸按钮使用项目类后形态与宿主行一致。
- 当前验证：`theme.css` 已换向；全仓 `rg "ap-native-(button|input|search)"` 在 `*.tsx`/`*.vue`/`*.css` 中为 0（含本轮补删的 `fits-source.css`、`SirilNodes.tsx`、`SingleImagePreview.tsx`）。
- 未覆盖项：真实宿主逐页外观与密度。

### S2：死选择器为 0（关联 R2）
- 前置条件：各车道 CSS 清理完成。
- 操作与输入：按本次探查口径复跑扫描——CSS 中的 `.ap-*` 类名在 `*.tsx`、`*.vue`、`*.ts` 中无引用即死类（排除 `ap-crop-${}`、`ap-tab-${}`、`ap-panel-${}`、`ap-inspector-layer-${}` 动态族）。
- 预期结果：死类为 0。
- 当前验证：脚本复扫 16 份 CSS、279 个类名，死类为 0。
- 未覆盖项：无。

### S3：页头单一定义（关联 R3）
- 前置条件：车道整改完成。
- 操作与输入：`rg "ap-detail-heading|ap-equipment-heading|ap-software-heading|ap-settings-heading"`。
- 预期结果：无残留；四个页面统一使用 `.ap-page-heading`；`frontend/src/features/assets` 不再引入 `storage.css`。
- 当前验证：`rg "ap-detail-heading|ap-equipment-heading|ap-software-heading|ap-settings-heading"` 为 0；四个页面统一使用 `.ap-page-heading`；`frontend/src/features/assets` 不再引入 `storage.css`。
- 未覆盖项：无。

### S4：原生控件归位（关联 R4）
- 前置条件：车道整改完成。
- 操作与输入：`rg "<button|<input|<select"` 逐处核对；打开诊断对话框、素材光学绑定、存储列表。
- 预期结果：剩余原生元素都有明确理由（文件选择、拖动手柄、行容器）并使用项目类或设计系统组件；诊断 scope 保持三选一语义；自绘复选框样式删除。
- 当前验证：诊断工作的 3 个 `type="radio"` 改 `RadioGroup`、脱敏勾选改 `Checkbox`；`CatalogOpticalBinding` 的 2 个原生下拉改 `ComfySingleSelect`；自绘复选框规则已删（设备表单实际不存在自绘复选框，只有死 CSS）；剩余原生元素均为行容器、拖动手柄与文件选择。测试同步后全量 427 项通过。
- 未覆盖项：`RadioGroupItem` 在 `<label>` 内的整行点击转发需真实宿主确认。

### S5：文案进词条且对称（关联 R5）
- 前置条件：Siril 文案改造完成。
- 操作与输入：`rg "locale(\.value)? === 'zh'"`；检查 `locales/{zh,en}/siril.json` 键集合一致；切换语言查看节点端口标签与状态提示。
- 预期结果：仅剩 Intl locale 选择与数据字段选择这类非文案用法；中英文键完全对称；端口标签与提示在中英文下与改造前文案一致。
- 当前验证：`SirilNodes.tsx`、`CropRegion.tsx`、`nodeActions.tsx`、`FileNodePreview.tsx` 已无文案字面量；`siril.json` 与 `sidebar.json` 中英键一致；`tests/components/Localization.test.ts` 4 项、`tests/packaging/test_frontend_translation_keys.py` 2 项通过。全仓剩余的 `locale === 'zh'` 仅 5 处语言/数据选择（`Intl` 日期、数值索引、`description_zh`、词典选择）。
- 未覆盖项：真实宿主中英文界面预览。

### S6：状态与尺寸归口（关联 R6）
- 前置条件：车道整改完成。
- 操作与输入：检查各 CSS 的 hover/focus/disabled 覆盖；抽查间距与圆角取值是否落在档位内。
- 预期结果：交互元素都有三种状态；不出现 3/5/6/7/9/10px 间距与 5/7px 圆角；rem/em 尺寸已换算为 px。
- 当前验证：`theme.css` 无 rem/em 尺寸，控件圆角 6/8，`h2` 16/24、`h3` 16/24；各 feature CSS 的间距与圆角已归 4/8/12/16 与 4/6/8/16，`siril.css` rem 全部转 px，硬编码状态色改语义 token；`inspector.css` 补回被删除的焦点环。
- 未覆盖项：`equipment.css` 的 `1.125rem` h2 与容器查询内 5px 内距、`.ap-compatibility-icon` 11px 字号、诊断头体 20px 内距仍为阶位外值（不属本轮清单）。

## 影响文件

- 2026-12-08｜新增｜.agents/features/active/feature/2026-12-08_前端界面按宿主基线整改/log.md｜按 feature-lifespan 建档。
- 2026-12-08｜修改｜frontend/src/styles/theme.css｜撤销全局 button/input/select 规则，新增五个项目类，页头合并，间距与字号归口，删除死类与空白规则。
- 2026-12-08｜新增｜extension/siril/frontend/nodeLabels.ts｜按语言读取端口标签、后缀与状态消息。
- 2026-12-08｜修改｜extension/siril/frontend/SirilNodes.tsx｜32 处内联双语文案改为词条与 `t()`，删除本地 `tr` 辅助函数。
- 2026-12-08｜修改｜extension/siril/frontend/locales/zh/siril.json、locales/en/siril.json｜新增 `portLabels`、`suffixes`、`messages`、`spectralSensors` 四组词条。
- 2026-12-08｜修改｜frontend/src/i18n/locales/zh/sidebar.json、locales/en/sidebar.json｜新增 `nodeComponents.input`、`nodeComponents.output`。
- 2026-12-08｜修改｜docs/modules/frontend-design.md｜新增项目作用域控件类契约与使用规则。
- 2026-12-08｜修改｜docs/modules/frontend-components.md｜禁止项补充：不再引入豁免类或全局元素默认样式。
- 2026-12-08｜修改｜frontend/src/features/{assets,sidebar,storage,tasks,diagnostics,equipment,nodes}/**、frontend/src/{shared,node_components}/**｜按宿主基线与项目类整改控件、页头、死类与尺寸（3 条并行车道的改动）。
- 2026-12-08｜修改｜frontend/src/styles/fits-source.css｜去掉 `:not(.ap-native-button)` 选择器。
- 2026-12-08｜修改｜extension/siril/frontend/{SingleImagePreview.tsx,siril.css,cropRegion.css,SirilSettings.tsx,CropRegion.tsx}｜删除豁免类、rem 转 px、删除死类。
- 2026-12-08｜修改｜frontend/tests/components/AssetsLibrary.test.ts｜原生 `select` 断言改为 combobox 交互。
- 2026-12-08｜修改｜extension/siril/frontend/{CropRegion.tsx,nodeLabels.ts}｜裁剪控件 14 处文案改走 `cropMessage()`。
- 2026-12-08｜修改｜frontend/src/node_components/{nodeActions.tsx,preview/FileNodePreview.tsx}｜复制按钮与预览标签文案改走 `nodeComponents.*`。
- 2026-12-08｜修改｜frontend/src/styles/theme.css｜标题字重按宿主实测修正：`h3` 500 → 700、`.ap-page-heading h2` 600 → 700（宿主构建 CSS 不含 Tailwind preflight，标题走浏览器默认粗体）。
- 2026-12-08｜新增｜frontend/scripts/check-design-tokens.mjs、frontend/scripts/design-tokens-baseline.json｜项目作用域样式扫描与基线。
- 2026-12-08｜修改｜frontend/package.json｜新增 `check:design` 脚本。
- 2026-12-08｜修改｜js/main.js、js/assets/main.css｜重新生成前端构建产物。

## 关键变化

- 2026-12-08：用户要求完成探查报告中的 A–F 全部整改，允许在方案明确时调用 3 个以上 subagent 并行。按文件所有权切成 1 条全局车道（主 Agent）、1 条 Siril 文案车道（主 Agent）与 3 条并行目录车道。
- 2026-12-08：`theme.css` 换向完成，全局元素规则删除后 `ap-native-*` 变惰性，16 处漏加豁免类的破损随之消失。
- 2026-12-08：Siril 节点端口标签与状态消息改为词条驱动；模块级函数沿用 `optionLabels.ts` 的 JSON 读取模式，新增 `nodeLabels.ts`。
- 2026-12-08：诊断页 scope 控件经确认用 `RadioGroup` 而非 `Checkbox`，探查记录中的「复选框」为笔误。
- 2026-12-08：三条并行车道完成并集成。`pnpm -C frontend typecheck`、`lint` 通过，`vitest run` 50 文件 / 427 项通过，`vite build` 成功，`check:build` 通过；死类脚本复扫 16 份 CSS / 279 个类名为 0，`ap-native-*` 残留为 0。
- 2026-12-08：`AssetsLibrary.test.ts` 的「空项目区域可用鼠标与键盘创建项目」曾单次失败（菜单项焦点），单文件重跑两次与全量重跑三次均通过，记为时序抖动，未改用例。
- 2026-12-08：`_eval` 委派评测（`.artifact/eval-skill/report.md`）发现三份实现的标题字重分别为 700/400/500。实测宿主构建 CSS 无 Tailwind preflight，标题走浏览器默认粗体，正确值为 700；`theme.css` 的 500/600 已修正，产物重建，全量检查重跑通过。
- 2026-12-08：新增 `pnpm -C frontend check:design`：扫描 43 个样式文件，现有 72 处阶位外值写入 `design-tokens-baseline.json` 基线（19 组，主要集中在 `equipment.css`、`theme.css` 的节点预览区与 `assets.css` 色值），基线内允许存在，新增超标即失败。未接入构建。
- 2026-12-08：两项与本 Feature 无关的既有失败：`check:proxy` 仍断言已不存在的 `AstroPhoto.DeclaredPreviews`（`frontend/scripts/check-proxy.mjs` 未随主线更新）；`tests/packaging/test_contents.py::test_public_sources_stay_independent_of_the_processing_bundle` 因未跟踪的 `frontend/src/i18n/check.ts` 含 `'siril'` 字面量失败。两项均未修改，归各自车道处理。

## 归档记录

- 2026-12-08｜移动｜.agents/features/active/feature/2026-12-08_前端界面按宿主基线整改/ → .agents/features/completed/feature/2026-12-08_前端界面按宿主基线整改/｜功能开发已完成闭环检查与文档同步。
- 自动化检查全部通过：typecheck、lint、vitest 50 文件 / 427 项、vite build、check:build、check:design、文档导航与翻译键测试。
- 真实宿主视觉与交互未逐项预览，用户已确认本轮界面效果合理。
- 按用户指示直接归档，未执行独立只读审查；自检范围为上述自动化检查与死类/豁免类/文案字面量复扫。
- 已知既有失败不属于本 Feature：`check:proxy` 的 `AstroPhoto.DeclaredPreviews` 断言已过期；`tests/packaging/test_contents.py::test_public_sources_stay_independent_of_the_processing_bundle` 因未跟踪的 `frontend/src/i18n/check.ts` 含 `siril` 字面量失败。
- 原活动目录为历史路径，影响文件清单保留当时记录。

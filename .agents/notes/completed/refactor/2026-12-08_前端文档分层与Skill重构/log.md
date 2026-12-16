# 前端文档分层与 Skill 重构

## 当前状态

- 状态：活动 / 文档与 Skill 已落地，待界面整改承接。
- 目标：把宿主目标版本（ComfyUI 0.46.0、Frontend 1.59.6、设计系统 1.2.0）里字体、字号、字重、行高、间距、控件尺寸与下拉等常规控件的定义做成可查的长期规则，并按职责拆分前端文档与 `comfy-frontend` Skill，使每类前端问题只有一个所有者。
- 当前进度：已按截图定位宿主实现并提取视觉基线；`docs/modules/frontend.md` 已拆分，新增视觉基线与组件选型两页；Skill 入口与三份 references 已重写。
- 剩余工作：界面按基线整改（字体、字号、间距、圆角、工具类依赖）已转由[前端界面按宿主基线整改](../../feature/2026-12-08_前端界面按宿主基线整改/log.md)承接，本轮不再跟。
- 待决定事项：无。

## 当前需求

- **R1（已确认）** 从 `reference/ComfyUI_frontend` 定位 `.artifact/screenshot` 三张图对应实现：设置对话框的左侧导航、分组标题、字段行与右侧控件；节点库侧栏的 Tab、搜索行与树行。
- **R2（已确认）** 提取常规 UI 定义：字体族、字号阶梯、字重、行高、间距节奏、控件高度与圆角、状态色用法，以及下拉、输入、开关、复选、按钮、菜单、树、Tab 的具体取值和来源路径。
- **R3（已确认）** 把上述内容作为开发规则写入 `docs/` 与 `comfy-frontend` Skill。
- **R4（已确认）** 整体设计与组件实现都跟宿主走：能用宿主设计系统公开组件就不自建，自建只用于宿主缺能力处，并登记成立条件。
- **R5（已确认）** 文档分层：宿主边界与交互契约、视觉基线、组件选型各自独立成页，同一规则只在一处维护。
- **R6（已确认）** Skill 按 `reference/deepseek-harness/.agents/skills/dsh-client-ui-ux` 的结构重写：入口负责工作流、规则所有者路由和最小检查，细节放 references，不复述 docs 台账。
- **R7（已确认）** Feature 目录名为 `2026-12-08_前端文档分层与Skill重构`。
- **范围约束** 本轮只改文档与 Skill；现有界面按基线整改列入差距清单，另起承接，不在本轮改前端代码。

## 方案与决策

- **目标宿主与参考版本一致**：`reference/ComfyUI_frontend` 当前 checkout 为 tag `v1.59.6`（提交 `c62d747`），与宿主 Frontend 1.59.6 对应；项目安装的设计系统包为 `@comfyorg/design-system 1.2.0`，其 `src/button.variants.ts` 与参考仓库同名文件逐字节一致，因此按钮与选择框的尺寸变体可直接按参考源码记录。
- **数值只由 docs 拥有**：字号、间距、控件尺寸等取值写在 `docs/modules/frontend-design.md`；Skill 只拥有流程、选型判定与检查清单，并链接该页，避免同一事实两份台账（对应 `docs/README.md` 的单一所有者约定）。
- **文档三分**：`frontend.md` 保留宿主边界、状态归属与交互契约；新增 `frontend-design.md` 承载视觉基线；新增 `frontend-components.md` 承载组件选型规则与适配例外。原 40 行组件实现台账并入组件选型页的规则形式，不再逐组件记录"用了什么"。
- **Skill 三分 references**：`components.md`（需求到宿主组件的路由）、`host-routes.md`（原 `host-ui.md` 与 `host-interactions.md` 合并，宿主能力定位）、`visual-checks.md`（视觉与交互检查清单）。拆成两份"宿主路由"没有清晰的所有者边界，是原结构混乱的来源之一。
- **工具类不可假设存在**：项目不自带 Tailwind 构建，传给设计系统组件的工具类只有在宿主构建 CSS 里实际生成时才生效。规则定为优先用组件 size/variant 属性，需要覆写时写项目作用域类（`ap-*`）并把取值取自基线页，新增工具类前先核对目标宿主构建 CSS。
- **暂缓记录不动**：`设计系统控件迁移`、`主题语义变量映射`、`宿主图标替换`、`统一折叠控件接入`、`视觉验收证据格式写入长期文档` 等暂缓记录保留原状。新 Feature 只承接长期规则的所有权，各页面的真实宿主验收仍留在原记录；恢复与否待后续决定。
- **现有差距如实记录**：`frontend/src/styles/theme.css` 现为 `font: 13px/1.5 system-ui, sans-serif`，与宿主 `Inter` 基线不一致；作用域 CSS 中字号字面量混用 px 与 rem（9–18px），间距 3/4/5/6/8px 无统一节奏；圆角 5px 等取值不在宿主阶梯内。这些是现状事实，写入差距清单，不写成已对齐。

## 验收场景

### S1：宿主实现可定位（关联 R1）
- 前置条件：`reference/ComfyUI_frontend` 为 `v1.59.6`。
- 操作与输入：按文档给出的路径打开 `SettingDialog.vue`、`SettingGroup.vue`、`SettingItem.vue`、`FormItem.vue`、`SidebarTabTemplate.vue`、`AllNodesPanel.vue`、`treeStyles.ts`、`packages/design-system/src/css/style.css`。
- 预期结果：三张截图中的左导航、分组标题、字段行、搜索行、Tab 与树行都能在列出的文件里找到对应类名与取值。
- 当前验证：已执行静态核对，路径与类名逐一读到；未在真实宿主中按截图复现像素对照。
- 未覆盖项：真实宿主渲染尺寸（缩放、字体回退）对照；下拉、数值框字号为读类名得出，未量取渲染值。

### S2：基线取值可查且唯一（关联 R2、R5）
- 前置条件：文档落地。
- 操作与输入：查字号、行高、间距、控件高度、圆角任一项。
- 预期结果：只在 `frontend-design.md` 定义，其他页面与 Skill 链接到该处；每项给出宿主任一来源路径。
- 当前验证：已执行：基线数值集中在 `docs/modules/frontend-design.md`，组件规则在 `docs/modules/frontend-components.md`，宿主交互在 `docs/modules/frontend.md`；Skill 与组件路由只链接，不重定义。
- 未覆盖项：宿主升级后的漂移检测（无自动化门禁）。

### S3：组件选型可判定（关联 R4）
- 前置条件：需要新增或修改一个控件。
- 操作与输入：按 `frontend-components.md` 判断应使用的宿主组件；需要自建时按例外条件核对。
- 预期结果：每个常规控件需求都能落到一个宿主组件或已登记例外；未登记的自建实现即为违规。
- 当前验证：规则已落地；按 `frontend-components.md` 核对现有实现，共 4 项例外（vendored single-select/select、`DetailAccordion`、项目树行、无等价图标），其余常规控件均为设计系统导入。
- 未覆盖项：例外之外的隐藏自绘控件未逐处清点；本轮未改界面代码，按新规则判定出的缺陷留待整改。

### S4：导航与链接有效（关联 R3、R6）
- 前置条件：文档与 Skill 改动完成。
- 操作与输入：运行 `uv run pytest tests/packaging/test_document_navigation.py`。
- 预期结果：全部通过，`docs/README.md` 索引与知识所有者表包含新页，Skill 与 docs 互相链接可达。
- 当前验证：已执行 `uv run pytest -q tests/packaging/test_document_navigation.py` → 4 passed（2026-12-08）。
- 未覆盖项：无。

## 影响文件

- 2026-12-08｜新增｜.agents/features/active/refactor/2026-12-08_前端文档分层与Skill重构/log.md｜按 feature-lifespan 建档。
- 2026-12-08｜新增｜docs/modules/frontend-design.md｜宿主视觉基线：字体、字号阶梯、字重行高、间距节奏、控件尺寸圆角、颜色与状态、使用规则、现状差距。
- 2026-12-08｜新增｜docs/modules/frontend-components.md｜组件选型顺序、按控件判定要点、尺寸变体选择、自建与适配例外、禁止项、包可用性核对。
- 2026-12-08｜修改｜docs/modules/frontend.md｜移除 40 行组件实现台账与主题映射表，改为宿主边界、状态归属、错误文案、开库刷新、反馈任务、节点目录、与基线页的链接；状态表补记基线整改承接项。
- 2026-12-08｜修改｜docs/README.md｜任务索引与知识所有者表加入视觉基线与组件选型两页。
- 2026-12-08｜修改｜docs/development.md｜新增或修改功能的入口行指向基线页并说明取值来源。
- 2026-12-08｜修改｜.agents/skills/comfy-frontend/SKILL.md｜按工作流、规则所有者路由、最小检查、实现约束、构建与验证重写；保留文案校验与用户预览要求。
- 2026-12-08｜修改｜.agents/skills/comfy-frontend/references/components.md｜收敛为需求到包目录、宿主源码、项目实例的路由，移除泛化条目。
- 2026-12-08｜新增｜.agents/skills/comfy-frontend/references/host-routes.md｜合并原宿主界面与宿主交互两份路由，按页面侧栏、节点画布分组。
- 2026-12-08｜新增｜.agents/skills/comfy-frontend/references/visual-checks.md｜排版尺寸、对齐、间距、主题、窄容器、状态、键盘与证据记录的判定方法。
- 2026-12-08｜删除｜.agents/skills/comfy-frontend/references/host-ui.md → references/host-routes.md｜并入选型与交互路由，原文件无独立所有者职责。
- 2026-12-08｜删除｜.agents/skills/comfy-frontend/references/host-interactions.md → references/host-routes.md｜同上。

- 2026-12-08｜修改｜docs/modules/frontend-design.md｜新增「项目作用域控件类」契约（`.ap-button`、`.ap-row`、`.ap-row-stack`、`.ap-input`、`.ap-page-heading`）及全局元素选择器不再默认套样式的规则。后续界面整改在同一天写入并跟进了该契约。

- 2026-12-08｜修改｜docs/modules/frontend-design.md｜新增「结构与语义判定」六条可判定规则（字段行可见标签、288px 窄断点、分组容器归属、只读摘要 `role="status"`、受控组件默认值归属、数值步进）；字重节补 700 与宿主无 preflight 的依据。
- 2026-12-08｜修改｜docs/modules/frontend-components.md｜新增「隐性约束」（fragment 根组件需 `:deep()`、单项禁用才用 `ComfySingleSelect`）；`RadioGroup` 判定改为「选项 ≤ 4 且需同时可见，宿主 combo 用 `SingleSelect`」。
- 2026-12-08｜修改｜.agents/skills/comfy-frontend/SKILL.md｜最小检查新增字段行可见标签、标题字重 700、窄断点 288、只读摘要四条；新增「交付必答四问」与 `check:design` 入口。
- 2026-12-08｜新增｜frontend/scripts/check-design-tokens.mjs、frontend/scripts/design-tokens-baseline.json｜把可机械判定的口径固化为带基线的检查。

## 关键变化

- 2026-12-08：用户要求新建 Feature，目标是优化前端文档管理并重构 Skill；提供三张宿主界面截图、`reference/ComfyUI_frontend`、现有 `docs/` 前端页与 `comfy-frontend` Skill 作为依据。用户确认提取字体、字号、下拉等常规 UI 定义后写入 docs 与 Skill，目录名定为 `2026-12-08_前端文档分层与Skill重构`。
- 2026-12-08：完成宿主定位与基线提取。截图分别对应 `SettingDialog.vue` 与左导航（`NavItem.vue`、`NavTitle.vue`）、设置分组与字段行（`SettingGroup.vue`、`FormItem.vue`）、节点库侧栏（`SidebarTabTemplate.vue`、`SidebarTopArea.vue`、`AllNodesPanel.vue`、`treeStyles.ts`）以及 `packages/design-system/src/css/` 的字体与 token。
- 2026-12-08：核对中修正两处初判：设置字段行控件高为 40（`Input`、`NumberField`、`SingleSelect` 的 `lg`），行最小高 32 只是下限；数值输入框文字为 16px 居中。
- 2026-12-08：发现项目无 Tailwind 构建，传入组件的尺寸工具类依赖宿主 CSS 恰好生成同名类，故写入“优先组件属性、覆写用作用域类”的约束。
- 2026-12-08：导航检查通过，文档与 Skill 链接和锚点有效。
- 2026-12-08：用 `_eval` 委派评测（`.artifact/eval-skill/report.md`）检验 skill 的跟随度：三份实现在数值型规则上全合规，在判断型规则上分歧。据此把六条判断型规则改写为可判定口径，修掉 `RadioGroup` 与下拉单选的冲突，并把可机械判定的口径固化为 `check:design`。

## 归档记录

- 2026-12-08｜移动｜.agents/features/active/refactor/2026-12-08_前端文档分层与Skill重构/ → .agents/features/completed/refactor/2026-12-08_前端文档分层与Skill重构/｜文档与 Skill 重构已完成闭环检查与文档同步。
- 自动化检查全部通过：文档导航测试 4 项、`check:design` PASS、typecheck、lint、vitest 427 项。
- Skill 跟随度由 `_eval` 委派评测验证（`.artifact/eval-skill/report.md`），并据此补齐六条可判定规则。
- 按用户指示直接归档，未执行独立只读审查。
- 原活动目录为历史路径，影响文件清单保留当时记录。

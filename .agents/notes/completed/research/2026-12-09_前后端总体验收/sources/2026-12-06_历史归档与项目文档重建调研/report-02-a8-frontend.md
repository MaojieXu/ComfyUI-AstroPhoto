# 第二轮只读调查与归档：前端宿主对齐与分层（A8）

## 报告头

| 项 | 内容 |
| --- | --- |
| 报告 | `report-02-a8-frontend.md`（第二轮子报告 A8，按运行器指定路径写入） |
| 实际模型 | **无法自证**。本子 Agent 不能读取运行器模型标识；第一轮日志披露运行时为 `opencode-go/deepseek-v4.1-flash` + `high`（`log.md`「关键变化」），本轮未获得任何不同标识，**不能确认**等于指南假定的「DeepSeek V4.1 High」。请主 Agent 以其运行时记录最终披露。 |
| 调查日期 | 2026-12-06 |
| git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551` |
| 工作树已有改动（**非本轮**） | 删除：`.agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；未跟踪：`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`、`.agents/features/archive/2026-12-05-01-standardization/`、`.agents/features/archive/completed/`（含其他子 Agent 本轮新建的归档）、`.agents/skills/feature-lifespan/` |
| 本轮实际写入 | ①`.agents/features/archive/completed/refactor/2026-11-27_前端宿主对齐与分层/log.md`（新建，186 行；目标路径此前不存在，未覆盖任何文件）；②`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-02-a8-frontend.md`（本报告）。**未改** `docs/`、代码、其他归档、其他 Feature；无 `git` 写；**未运行** pytest/typecheck/lint/Vitest/build/文档门禁/真实宿主 |
| 源目录（仅限） | `.agents/features/archive/2026-11-27-02-frontend-host-alignment/`（4 md + `assets/DESIGN_SYSTEM.md`，280 行）、`.agents/features/archive/2026-12-05-06-frontend-architecture/`（4 md，337 行） |
| 证据分级 | 【读】= 逐行通读源文件；【码】= 静态阅读源码/文档；【计】= 命令计数。**无运行验证，静态阅读不等于运行或验收**。 |

## 1. 覆盖清单

### 1.1 源文件（8/8 通读，617 行）

| 文件 | 行数 | 读取 |
| --- | --- | --- |
| `2026-11-27-02-frontend-host-alignment/PRD.md` | 15 | 全文【读】 |
| `…/DEV.md` | 83 | 全文【读】 |
| `…/TEST.md` | 93 | 全文【读】 |
| `…/assets/DESIGN_SYSTEM.md` | 89 | 全文【读】 |
| `2026-12-05-06-frontend-architecture/PRD.md` | 85 | 全文【读】 |
| `…/DEV.md` | 156 | 全文【读】 |
| `…/TEST.md` | 75 | 全文【读】 |
| `…/REVIEW.md` | 21 | 全文【读】 |

来源 A 的 `assets/` 下无二进制附件（`find` 确认仅 `DESIGN_SYSTEM.md`）。第一轮输入 `report-01-archive-mid.md`（F2 段，`:140-176` 起）与 `report-01-archive-late.md`（M-46/47/48 及取代链段）已对照复核。

### 1.2 代码与文档核对范围（限定范围内逐点打开）

| 范围 | 实际打开 | 结论摘要 |
| --- | --- | --- |
| `frontend/package.json`、`frontend/src/styles/theme.css`（184 行） | `:37`（design-system 1.2.0）、`:6`（frontend-types 1.59.1）、`theme.css:2-7,20,28` | 版本与主题映射与 `docs/architecture/frontend.md:77-90` 一致；无 pinia/vuex（`grep -rin` 无命中） |
| `frontend/src/features/storage/useStorageLifecycle.ts`（438 行） | `:20-32`（节奏常量）、`:45-79`（签名去重与通知动作）、`:83-142`（搬迁/重建/通知同步）、`:186-210`（`schedule`）、`:216-240`（`selectDatabase`）、`:334-386`（可见性/`pagehide`/`pageshow`） | 8 条体验决定中的 R1–R5、R8 全部有实现；R8 位置与 PRD 措辞不同（§5 B-02） |
| `frontend/src/features/storage/StorageLifecyclePanel.vue`（37 行）、`StoragePage.vue`（438 行）、`DataRootSection.vue`（存在） | 全文 / 结构 | 生命周期 UI 已从 `Sidebar` 移出（`SettingsPage.tsx:11,119` 挂载）；`StoragePage` 现为工作区 + 容量配额，**无导入模式 RadioGroup** |
| `frontend/src/features/sidebar/{Sidebar.tsx(210),SettingsPage.tsx,McpIndicator.tsx(122)}` | `Sidebar.tsx:12,29,87,157,199`；`McpIndicator.tsx:50-67`；`SettingsPage.tsx:95-125` | 目录归属与「Sidebar 只消费」成立；MCP 轮询随可见性暂停 |
| `frontend/src/features/tasks/taskState.ts`、`frontend/src/host/canvasBridge.ts` | `taskState.ts:12-17,118-135,140-201`；`canvasBridge.ts:236-251` | 模块级单例保留；只在 `pagehide`/`pageshow` 处理，不使用 `visibilitychange`，与 R4「不暂停任务回执轮询」不冲突 |
| `frontend/src/shared/{IssueNotice.ts, useStatusPopover.ts, DetailAccordion.tsx, ComfySingleSelect.tsx}`；`frontend/src/host/{notify.ts, dialog.ts, mountWidget.ts, sidebar.ts, comfy.ts}` | 目录与关键片段 | 通知统一出口与共享通知成立；暂缓项 `StatusPopover`/`mountWidget`/`ErrorNotice` 后续均已落地 |
| `frontend/src/features/nodes/{NodeTree.tsx(120), preview/NodePreview.tsx(160), preview/Inspector.tsx(436), preview/settings.ts, preview/sessionSettings.ts, sources/fitsSource.tsx, errors/NodeErrorDetails.tsx}` | `NodeTree.tsx:3-4,108,120`；`NodePreview.tsx:14-19,75-100,157-159`；`Inspector.tsx:15-17,219,383-393,234`；`sessionSettings.ts:1-14`；`settings.ts:12` | 节点目录用设计系统 Tree；倍率选择器档位与 `allowEighth` 逻辑；显示倍率会话级不序列化；比较面板用 Splitter + 原生非模态 `<dialog>` |
| `frontend/src/features/assets/{CatalogProjects.vue(599), ImportAssets.vue(533), projects/ProjectAssetPicker.vue, CatalogOpticalBinding.vue}` | 结构与关键行 | 项目树仍为自研行（`TreeItem` 为自有类型，`:28,103,117`）；`CatalogOpticalBinding.vue` 仅测试引用（`:71,79` 为原生 `<select>`，非生产界面） |
| `frontend/src/vendor/comfyui/**`（10 文件）+ `README.md` | 全量列目录 + `README.md:1-13` | 单选适配保留理由可追溯；**未使用的 `searchable` 分支仍在**（`SingleSelect.vue:3,144`、`SearchableSingleSelect.vue`、`select/useSelectSearch.ts`），无调用方传 `searchable`（`grep` 无命中） |
| `extension/siril/frontend/{previewFactor.ts(30), SirilNodes.tsx(1255), CommonNodePreview.tsx, SingleImagePreview.tsx, CropRegion.tsx}` | `previewFactor.ts` 全文；`SirilNodes.tsx:425-470,1185-1235`；`CommonNodePreview.tsx:17,45,161-175,244-247`；`SingleImagePreview.tsx:45,127-153,250-252`；`CropRegion.tsx:13,58` | 倍率持久化、默认值、`allowEighth` 的启用面（§7） |
| `frontend/tests/components/**`（现 37 文件清单）、`StorageLifecycle.test.ts`、`SidebarNavigation.test.ts` | 清单 + 关键断言 `StorageLifecycle.test.ts:57,96,109-180` | 归档所述用例仍存在；R8 断言已改为「通知详情对话框内选择原数据库」 |
| `docs/architecture/frontend.md`（113 行） | 全文 | 组件表 `:23-73`、主题表 `:77-90`、诊断 `:103-109`、验收 `:111-113` 已承载两个来源的长期结论 |
| `docs/product/extension/overview.md`（76 行，该目录唯一文件） | 全文 | `:32-33`（预览倍率两行）与代码不符（§7）；`:34-40` 验收段 |
| 交叉核对（超出 A8 代码范围，仅作 CON-04 判据） | `docs/domains/workflow.md:1-20`、`docs/domains/siril.md:100-115`、`docs/product/requirements.md:68-72` | 倍率口径三处差异的原文位置 |

## 2. 源 → 功能点 → 处置映射

| 源（文件:行） | 功能点 | 处置 | 现行证据（路径:行） |
| --- | --- | --- | --- |
| `11-27-02/PRD.md:3`；`:13` | 用宿主公开能力 + 设计系统替换同等业务能力的自研外观；方案决定权交回 Agent | **D（已固化）** | `docs/architecture/frontend.md:23-73` 组件表；`frontend/package.json:37` |
| `PRD.md:4,7`；`DEV.md:7,11` | Siril / PixInsight 软件管理控件 | **D** | `frontend/src/features/sidebar/SoftwarePage.tsx`、`extension/siril/frontend/SirilSettings.tsx`；`frontend.md:57` |
| `PRD.md:9,11`；`DEV.md:15-21` | 项目素材复选（100 上限）、导入复选 | **D** | `features/assets/projects/ProjectAssetPicker.vue`、`ImportAssets.vue`；`frontend.md:49,61` |
| `PRD.md:15`；`DEV.md:79` | 节点目录改用设计系统 Tree | **D** | `features/nodes/NodeTree.tsx:3-4,108,120`；`frontend.md:70` |
| `DEV.md:47-53` | 「不是所有控件都该换」的保留判据（树行、拖放柄、导入类型卡、折叠触发器、比较擦除手柄、非模态对话框） | **D（判据有效）** | `CatalogProjects.vue:28,103,117`；`Inspector.tsx:188-190,435`；`frontend.md:62-63,66` |
| `DEV.md:55` | 设计系统 `TreeItem` 不可替换项目树行；R29 部分推翻（节点目录改用） | **D（边界已固定）** | 同上；`frontend.md:70` 与 `:62` 并存 |
| `DEV.md:61`（R22） | Splitter 替换 `PanelDivider`，保留 40–80/15–75/键盘步长 3 | **D** | `Inspector.tsx:219,383-393`（`keyboardResizeBy={3}`） |
| `DEV.md:75` | `Slider` 不替换带标签原生 range | **D 就判据本身；消费者已消失 → C/B** | `frontend/src`、`extension/siril/frontend` 无 `type="range"`；无 `features/drawing/` |
| `DEV.md:51`；`DESIGN_SYSTEM.md:54` | Frontend 1.59.1 单选适配（无单项 `disabled`） | **D** | `shared/ComfySingleSelect.tsx`、`vendor/comfyui/README.md:1-13`；`frontend.md:72` |
| `DESIGN_SYSTEM.md:9-55,59-89` | 前端设计规范全文（组件、主题、布局、验收） | **D（有效内容完全覆盖）**；2 行失效 | `docs/architecture/frontend.md:23-113`（2026-11-28 迁移，`2026-11-28-01-document-contract-governance/DEV.md:17,31`） |
| `DESIGN_SYSTEM.md:33` | 导入模式 StoragePage RadioGroup | **失效（无载体、无取代行）→ A/C** | `StoragePage.vue:287-436` 现为工作区/容量；`frontend.md` 无该行 |
| `DESIGN_SYSTEM.md:47`；A-R7 条目 | 绘图节点画笔/清除/色块/带标签 range | **失效且未决 → B（DEC-05）** | 无 `features/drawing/`、无 range；第一轮 `CON-06` |
| `TEST.md:3-91` | 逐 R 真实宿主渲染验收与证据格式（主题×语言×画布×缩放 + 模拟/真实区分） | **部分处置：验收记录保留在源文件；格式未进长期文档 → A** | `docs/development/testing.md` 无该格式；截图目录已不存在（§9） |
| `DEV.md:81-83` | 「归档不表示已完成或通过」的自身声明 | **保留声明，已在新日志状态段承接** | 新日志「归档说明」「当前状态」 |
| `12-05-06/PRD.md:11-58`；`DEV.md:90-101,121-130` | 8 条开库体验决定（通知去重、就绪低频、`waiting_user` 低频、隐藏暂停、通知文字、宿主图标、设计系统控件、恢复入口） | **D（R1–R7 实现一致；R8 位置有出入 → B）** | `useStorageLifecycle.ts:20-32,45-79,216-240,334-386`；`McpIndicator.tsx:50-67`；`IssueNotice.ts:6-16`；`frontend.md:11-17,41` |
| `PRD.md:60-72` | 20 条行为与契约保护不变式 | **部分处置**（其中 `:69` 绘图上传不变式失效） | 新日志「当前需求」B 组摘要；`PRD.md:69` 无载体 |
| `DEV.md:49-56` | 目录归属、`host/` 边界、`features/storage` 拥有生命周期、无 Pinia、`vendor` 保留理由 | **D** | `frontend/src` 目录实况；`taskState.ts:12-17`；无 pinia/vuex |
| `DEV.md:69-73` | 暂缓清单（大文件不拆；`StatusPopover`/挂载 helper/`ErrorNotice`/项目树拆分） | **D（状态已迁移）**：前三项后续落地，拆分仍未做 | `shared/useStatusPopover.ts`、`host/mountWidget.ts`、`shared/IssueNotice.ts`；`ImportAssets.vue` 533 / `CatalogProjects.vue` 599 / `StoragePage.vue` 438 / `SirilNodes.tsx` 1255 行 |
| `DEV.md:98,128` | 移除无产出的 Tailwind 管线；自绘图标换 Lucide | **D** | `frontend/package.json` 无 `tailwindcss`；`frontend/src/styles/` 仅 `theme.css`/`fits-source.css`/`load.ts`；现存自绘 SVG 仅 `Inspector.tsx:234`（保留项） |
| `DEV.md:73,56` | `vendor` 未使用 `searchable` 分支未删除 | **未完成（D 的残留）→ B（需授权改代码）** | `vendor/comfyui/single-select/SingleSelect.vue:3,144` 等仍在 |
| `DEV.md:129`（契约加固）、`:123`（验证基线同步 5 个扩展） | `AstroStatus`/`lifecycle`/MCP 结构校验；测试与 `check:proxy` 同步 | **D** | `api/status.ts`、`preview/settings.ts:20-40` 的 `schema` 分支；`frontend/tests/components/*` 与 `scripts/check-proxy.mjs` 存在 |
| `TEST.md:3-75`；`REVIEW.md:5-19` | 历史验证数字与 6 项自审修复 | **部分处置**：`REVIEW.md` 完全覆盖；`TEST.md` 的历史数字与逐场景表仅存源文件 | 新日志 S-B1…S-B7；数字未复跑（§10） |
| `DEV.md:32-36`（目标结构） | `shared/usePageVisibility` 计划项 | **未落地（计划项，非承诺行为）→ C** | 全仓无 `usePageVisibility`；可见性逻辑内联（`useStorageLifecycle.ts:351-386`、`McpIndicator.tsx:50-67`） |
| `DEV.md:105`（删除区） | 删除 `features/library/`、`utilities.css`、vendor 未用分支 | **D（前两项已删，第三项未删）** | `features/library` 不存在；`utilities.css` 不存在；vendor 分支仍在 |

## 3. D 判定与依据（本轮建归档的两项）

| 判定 | 对象 | 依据（决定记录或代码事实 + 取代关系） |
| --- | --- | --- |
| **D-01 `completed/refactor`** | `2026-11-27-02-frontend-host-alignment` | ①代码事实：R2–R29 的每个控件替换在现行代码可逐条定位（§2），且设计规范的有效内容已由 `docs/architecture/frontend.md:23-90`（2026-11-28 迁移决定，`2026-11-28-01/DEV.md:17,31`）取代原 `assets/DESIGN_SYSTEM.md`；②完整度：`TEST.md` 逐 R 记录并标注未覆盖项，无「待实现」条目；③残余仅 2 项且均已分类：绘图控件方案失效待 `DEC-05`（B-03）、`Slider` 判据无消费者（C-02）。源 `DEV.md:83` 的「归档不表示已完成或通过」按原意保留在新日志状态段。 |
| **D-02 `completed/refactor`** | `2026-12-05-06-frontend-architecture` | ①决定记录：2026-12-05 用户「已确认保留未完成事项并归档」（`DEV.md:156`）；②代码事实：目录归属、生命周期 owner、通知出口、无 Pinia、搬迁界面全部在现行代码与 `docs/architecture/frontend.md`、`docs/domains/storage.md` 一致（§2）；③取代关系：暂缓的 `StatusPopover`/`mountWidget`/`ErrorNotice` 已由后续实现落地，`features/drawing/` 随能力移除消失，`StorageLifecyclePanel` 改由设置页挂载；④残余如实记录：R6–R7「部分实现」、真实宿主用户预览未执行、`shared/usePageVisibility` 未落地、vendor `searchable` 未删。 |

两者合并为同一归档（`.agents/features/archive/completed/refactor/2026-11-27_前端宿主对齐与分层/`）的理由：主题连续（外观替换 → 结构/边界整理），组件表、主题表与开库体验决定在同一条现行文档线（`docs/architecture/frontend.md`）上收口，且第二个来源的目录归属直接消费第一个来源的组件决策。合并未丢失任何一侧的可追溯性（新日志「影响文件」逐文件列源→目标）。

## 4. A 清单（已有决定但文档未同步）

| # | 事项 | 决定及其时间 | 文档缺口（路径:行） | 建议 |
| --- | --- | --- | --- | --- |
| A-01 | 视觉验收证据格式未进长期文档 | 2026-11-27 起按「typecheck/build/组件测试数 + 真实隔离宿主 + 主题×语言×画布模式×缩放 + 截图名 + 模拟/真实区分」执行（`11-27-02/TEST.md:3-91`） | `docs/development/testing.md` 无此格式；`docs/architecture/frontend.md:111-113` 只写「按改动范围关注…」并回链 Feature | 在 `docs/development/testing.md` 视觉/宿主验收段补 5–8 行格式要求（与第一轮 MID-K07 同结论） |
| A-02 | 迁移遗留断链 | 2026-11-28 前端规范迁入 `docs/architecture/frontend.md`；2026-12-05/06 把 `UI.md` 搬入 `archive/` | `docs/architecture/frontend.md:109` 仍指向 `.agents/features/2026-12-05-01-standardization/UI.md#2-节点错误与详情`（该文件已移至 `.agents/features/archive/2026-12-05-01-standardization/UI.md`） | 改 1 处链接目标（属第一轮 `CON-21`/`DEC-10`；本轮未改 `docs/`） |
| A-03 | 设计系统控件结论已固化，但「导入模式 RadioGroup」行无承接 | `DESIGN_SYSTEM.md:33` 记录的选择控件随存储模型改为工作区/容量配额而消失（`StoragePage.vue:287-436`） | `docs/architecture/frontend.md` 无对应行，也没有「为何移除」的记录 | 由存储线（A1 子报告）确认变更依据后，在 `docs/domains/storage.md` 加 1 句或明确不回填 |

## 5. B 清单（需用户选择）

### B-01 预览倍率语义的权威口径（第一轮 `CON-04`/`DEC-01`，本轮细化）
- **证据（代码，本轮静态核对）**：
  - 处理倍率：`extension/siril/frontend/previewFactor.ts:5-6`（属性名 `astrophoto_preview_factor`）、`:10-14`（值 `1|4|8` 合法，其余回落 2 → 默认 1/2）、`:25-29`（写 `node.properties` 后 `graph.change()`）。档位集合由调用处的 `allowEighth` 决定：`CommonNodePreview.tsx:244` 启用（该组件只挂 `AstroPhotoFileSource`/`FolderSource`/`Aggregate`/`ExtractFiles`/`CollectResult`，`SirilNodes.tsx:1200-1203`），`SingleImagePreview.tsx:250` 与 `SirilNodes.tsx:449-455` 未启用 → Siril 预览节点仅 1/2/4。
  - 显示倍率：`frontend/src/features/nodes/preview/sessionSettings.ts:1-14`（`1|2|4|8`、默认 2、注释「never serialized」），`NodePreview.tsx:78-84` 始终给 `1/2/4/8`。
- **文档三处现状**：`docs/domains/workflow.md:10`（显示分辨率 1、1/2、1/4、1/8，按节点会话生效，不写入工作流 = 描述的是**显示倍率**，与代码一致）；`docs/domains/siril.md:106`（原图/1/2/1/4，倍率随节点保存 = 描述**处理倍率**，对 Siril 节点正确，未覆盖通用节点的 1/8）；`docs/product/extension/overview.md:32-33`（「每个图像预览节点可选择原图、1/2 或 1/4」「选择 1/2 或 1/4 后预览使用缩小的 FITS」= 两处均与代码冲突：确有 1/8 档，且按 `siril.md:108-110` 只有 AutoStretch/反双曲正弦按倍率处理 FITS）。
- **对第一轮结论的更正**：`CON-04` 称「按 `workflow.md` 会认为倍率不持久化」不准确——`workflow.md:10` 说的是**另一项设置**（显示倍率确实不持久化）。真实缺陷是**同名前缀的两套设置未被区分命名**，以及 `overview.md` 两行写错。
- **选项**：A 以代码为准统一三处，并在三处分别命名「处理倍率（持久化）」与「显示倍率（会话级）」，同时改 `overview.md` 两行；B 只改 `overview.md` 两行，`workflow.md`/`siril.md` 保持现状并各加一句区别说明；C 改代码取消持久化（与用户已确认的 R8 行为冲突，不推荐）。
- **建议**：B（1 段 + 2 行），或在重建文档时按 A 统一。
- **影响面**：`docs/product/extension/overview.md:32-33`、`docs/domains/siril.md:106`、`docs/domains/workflow.md:10`；用户可见行为不变。

### B-02 开库失败「选择原数据库」入口的层级（来源 B R8）
- **证据**：`12-05-06/PRD.md:57` 要求「直接在开库失败提示附近显示」；归档 `DEV.md:125`、`TEST.md:26` 记为「失败面板直接显示」；现实现只在**失败通知的详情对话框**内提供（`useStorageLifecycle.ts:75` 组装 `showDetails` 动作，`:216-240` `selectDatabase`），侧栏与设置页无入口（`Sidebar.tsx`、`SettingsPage.tsx:95-125` 无引用；`grep selectDatabase frontend/src` 仅命中 `useStorageLifecycle.ts`），组件用例已按对话框路径改写（`StorageLifecycle.test.ts:157-180`）。
- **选项**：A 接受现状，把 `PRD.md:57` 的措辞与归档陈述标为已变更（`docs/architecture/frontend.md:11` 已是现状描述）；B 在设置 → 存储或侧栏失败态恢复一个次要入口（需前端改动与用户预览）。
- **建议**：A（成本 0，行为已由文档承载），除非用户认为「通知→对话框」多一层点击不可接受。
- **影响面**：无代码改动时仅 1 句措辞；选项 B 涉及 `Sidebar.tsx`/`StorageLifecyclePanel.vue` 与真实宿主预览。

### B-03 绘图节点控件方案的最终态度（第一轮 `DEC-05`，来源 A R7）
- **证据**：`DESIGN_SYSTEM.md:47`（画笔/清除用设计系统 Button、色块与带标签 range 保留）与 `12-05-06/PRD.md:69`（绘图上传失败保留内容）均无载体：`frontend/src/features/` 无 `drawing/`，两处前端目录无 `<svg>`（除 `Inspector.tsx:234`）、无 `type="range"`。
- **选项**：A 确认下线并清理 2 处文字（`README.md:58`、`docs/development/setup-and-testing.md:11`，属第一轮 `CON-06`）；B 恢复能力（需重新立项）。
- **建议**：A。若不选，`DESIGN_SYSTEM.md` 不能判「完全覆盖」（§9）。
- **影响面**：2 处文档文字 + 文档重建时的历史说明。

### B-04 清理 `vendor` 未使用的 `searchable` 分支（来源 B 自记暂缓）
- **证据**：`12-05-06/DEV.md:73` 自记未删；现 `frontend/src/vendor/comfyui/single-select/{SingleSelect.vue:3,144,SearchableSingleSelect.vue}`、`select/useSelectSearch.ts` 仍在，全仓无调用方传 `searchable`。
- **选项**：A 按 `AGENTS.md`「删除废弃代码」一次性删除并跑前端检查；B 保留并在 `vendor/comfyui/README.md` 记录原因。
- **建议**：A（改动小、可验证：typecheck + 组件测试）。本轮禁止改代码，需主 Agent 排期。

## 6. C 清单（证据不足）

| # | 事项 | 缺失的证据 |
| --- | --- | --- |
| C-01 | 真实宿主视觉验收（主题、窄侧栏、键盘焦点、跨卷搬迁） | 仓库无用户预览确认记录；`12-05-06/DEV.md:135`、`REVIEW.md:17` 均标「用户预览验收」。不得据静态阅读标记通过 |
| C-02 | `Slider` / `ModelessDialog` 判据的现行适用性 | 绘图面板移除后 `Slider` 判据无消费者；`ModelessDialog` 判据仍适用（`Inspector.tsx:188-190`），但设计系统后续版本是否已提供等价公开能力未核（安装版本仍 1.2.0） |
| C-03 | 来源 A `TEST.md` 的截图证据是否可保全 | `.artifact/frontend-preview/` **已不存在**（`ls .artifact` 仅 4 个 mcp 相关文件），且 `.artifact/` 被 `.gitignore:125` 忽略；截图文件名（`siril-switch-review.png`、`inspector-resize.png` 等）无对应文件 |
| C-04 | R8 入口改动的时间与意图 | 提交历史粒度粗（`git log -- frontend/src/features/storage/useStorageLifecycle.ts` 仅 `d9807ba`、`55608b0`），无法判断是后续有意调整还是实现偏差 |
| C-05 | 处理倍率在后端的实际效果（哪些节点按倍率缩小 FITS） | 属 `extension/siril/previews.py`（本轮代码范围外，仅 `docs/domains/siril.md:108-110` 陈述）；`overview.md:33` 的对错依赖该项 |
| C-06 | 历史测试数字（245/350/376/106 项、349/339+4 失败） | 工作树已变化且本轮禁止运行；只能作为历史记录引用 |
| C-07 | `shared/usePageVisibility` 是有意放弃还是遗漏 | `12-05-06/DEV.md:32-36` 目标结构列该项，无放弃记录；实现改为内联，未见决定 |

## 7. 归档摘要（本轮写入）

- **路径**：`.agents/features/archive/completed/refactor/2026-11-27_前端宿主对齐与分层/log.md`（新建，186 行）。
- **章节**：标题与来源说明 → 当前状态 → 当前需求（A/B 两组）→ 方案与决策（26 条，含决定时间与依据）→ 验收场景（S-A1、S-A2、S-B1…S-B7，含验证方式、归档时实际结果与 2026-12-06 静态复核）→ 影响文件（历史 2026-11-27~12-05 与归档 2026-12-06 分列，含逐文件源→目标映射）→ 关键变化（历史日期与归档日期分别标识）。
- **边界**：未宣称任何测试或用户验收通过；未改 `docs/`、代码、其他归档、其他 Feature；未删除或移动任何源文件；新日志「搬迁/删除前置约束」记录 `docs/architecture/frontend.md:109` 的入链依赖。

## 8. 逐文件删除候选（本轮不删除，供主 Agent 决定）

| 源文件 | 判定 | 原因 |
| --- | --- | --- |
| `2026-11-27-02/PRD.md`（15 行） | **部分覆盖** | R1、R1 修订、R29 与四批用户批准已进新日志「当前需求」/「方案与决策」；但 R6–R28 无 PRD 条目、`PRD.md:13` 的「决定权交回 Agent」与其后被 `R29` 逐项批准的张力只能在此读到 |
| `2026-11-27-02/DEV.md`（83 行） | **部分覆盖** | 保留判据与逐 R 实施要点已提取；未提取：逐 R 的上游参照组件（`NodeOutputsExportDialog`、`Mask Editor`、`NodeLibrarySidebarTab`、`WidgetImageCompare`）、R8 后续修复（Reka `SelectValue` 缓存旧文字）、R16 浮层限高的复现过程、`DEV.md:83` 的归档声明原文 |
| `2026-11-27-02/TEST.md`（93 行） | **部分覆盖** | 验收场景骨架与「已验/待验」要点已提取；未提取：逐 R 的截图文件名、8188/8191/8192 实例操作顺序、真实 Siril `WinError 32` 复现细节。且截图实体已丢失（C-03），删除本文件将无法再复核这些断言 |
| `2026-11-27-02/assets/DESIGN_SYSTEM.md`（89 行） | **部分覆盖** | 有效内容（组件表、主题表、布局与验收规范）已由 `docs/architecture/frontend.md:23-113` 完整取代并有 2026-11-28 迁移记录；但 `:47`（绘图工具栏）与 `:33`（导入模式 RadioGroup）两行**未处置**（B-03、A-03），故不能整份删除 |
| `2026-12-05-06/PRD.md`（85 行） | **部分覆盖** | 8 条决定与目标/约束已提取；`:60-72` 的 20 条不变式清单只有摘要（其中 `:69` 已失效），逐条原文尚无等价的长期页 |
| `2026-12-05-06/DEV.md`（156 行） | **部分覆盖** | 目标结构、决策与暂缓清单已提取；未提取：基线失败明细（`BundleBoundary` 3 例、`Localization` 1 例、`check-proxy` 超时的具体断言与行号）、文件级清单的「调用方/测试」列、风险与协调段（`SirilNodes` 钩子顺序、不并行 Vite build 等操作纪律） |
| `2026-12-05-06/TEST.md`（75 行） | **部分覆盖** | 场景结论已并入 S-B1…S-B7；未提取：全部历史测试计数（339/4、350、376、245、275、106 项）与逐项「入口/结果」表，以及「其它 Agent 的完整后端回归未通过（非本轮）」的原始记录 |
| `2026-12-05-06/REVIEW.md`（21 行） | **完全覆盖** | 8 条自审发现（6 修、1 待用户、1 非本轮）已在新日志「当前状态」「验收场景」S-B4/S-B7 与「关键变化」中完整归纳，含文件与行为；无独有信息 |

结论：**8 个文件中 1 个完全覆盖（`REVIEW.md`）、7 个部分覆盖**。按「不得因部分内容已处理而删除」的规则，本轮全部保留；即便 `REVIEW.md` 也建议与原 Feature 目录一并保留（它是对「自审≠独立审查」的关键说明，且与 `DEV.md:156` 互相印证）。

## 9. 未覆盖与残余风险

1. **未运行任何检查**：typecheck、lint、Vitest（现 37 文件）、`check:build`、`check:proxy`、`tests/packaging/test_document_navigation.py`、真实宿主（8188/8191/8192）全部未执行；所有「一致」结论为静态阅读。
2. **未做用户可见界面判断**：本轮不修改前端，界面是否满足用户预期只能由用户预览决定（C-01）。
3. **代码范围外**：`extension/siril/previews.py` 的倍率实现、`astrophoto/storage/**` 的搬迁后端、`docs/domains/**`（`workflow.md`、`siril.md`、`storage.md`）不在 A8 撰写范围，仅作 CON-04/迁移事实的交叉引用，其结论以对应子报告为准。
4. **文档门禁风险**：`docs/architecture/frontend.md:109` 的断链（A-02）存在于基线，本轮未修；若主 Agent 提交归档目录前运行文档门禁，会因该链接与归档目录 untracked 状态（第一轮 `CON-21`/`DEC-10`）而失败。
5. **部分覆盖项的保全前提**：本轮未假定 Git 可恢复未跟踪内容；源目录仍为 untracked 状态（`git status` 显示 `?? .agents/features/archive/...`），删除任何源文件都会失去唯一副本。截图证据（C-03）已经丢失，这是不可再生损失。
6. **归档目录名与 feature-lifespan 命名**：`2026-11-27_前端宿主对齐与分层` 是任务指定名（合并两个来源）；与 `{状态}/{工作性质}/{原 Feature 目录}/` 的默认「原目录名」惯例不同，理由已写入新日志「归档说明」。

SELFAUDIT: 8 个源文件逐行通读（617 行）、归档日志 186 行落盘并复核行号、报告未断言任何测试或用户验收通过；仅静态核对 frontend/src、extension/siril/frontend、docs/architecture/frontend.md、docs/product/extension/overview.md 与三处倍率文档；模型身份无法自证已如实披露。
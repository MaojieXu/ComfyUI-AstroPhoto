# 09 `.agents` 文档与导航校验影响

任务：只读探查 `.agents/`（skills + features 历史）与 `tests/packaging/test_document_navigation.py` 在方案 B 布局下的失效面，产出文档迁移清单。未修改任何被探查文件。

## 0. 基线与方法

- **基线 = 当前工作树**（HEAD `105ae959` + 未提交修改）。`git status --short` 显示 5 个未提交修改：`README.md`、`docs/development.md`、`js/assets/main.css`、`js/main.js`、`scripts/start_astrophoto_dev_host.ps1`；未跟踪 `.agents/features/active/refactor/`、`.agents/features/active/research/`。本文所有计数与路径均取自工作树，不取自 HEAD。
- 方案 B 目标（`plan-01-src-migration.md:1-31`）：`astrophoto/` → `src/astrophoto/`；`mcp/src/astrophoto_mcp/` → `src/astrophoto/mcp/`；`mcp/tests/` → `tests/mcp/`；`extension/core/` → `src/plugin/`；`extension/siril/` → `src/software/siril/`；`extension/frontend-entry.ts` → `src/web/frontend-entry.ts`；`frontend/` → `src/web/`；`tests/`、`js/`、`locales/`、`docs/`、`.agents/` 位置不变。
- **关键几何事实：四类移动都不改变相对深度。** `.agents/skills/comfy-frontend/references/*.md` 到仓库根是 4 层（`../../../../`），`frontend/src/...` → `src/web/src/...` 后仍是 4 层；`.agents/skills/comfy-frontend/SKILL.md` 是 3 层（`../../../`）。因此 skill 内相对链接的修法是**纯字符串前缀替换**，不需要重算 `../` 级数。同理 `.agents/features/**`（深度 ≥3）全部满足该性质。
- 基线校验通过：`uv run pytest tests/packaging/test_document_navigation.py -q` → `4 passed`。
- 路径计数用一次性只读脚本（未落盘）；`ComfyUI_frontend/`（宿主参考源码）与 HTTP 路由字面量 `/astrophoto/v1/...` 已在计数时排除，否则 `frontend/`、`astrophoto/` 的命中会被严重虚高。

## (a) 各 SKILL.md 行数与含源码路径的行

`.agents/skills/` 共 **10 个 md**：5 个 `SKILL.md` + 5 个 `references/*.md`。

| 文件 | 行数 | 含"被移动目录"路径的行数 |
| --- | --- | --- |
| `.agents/skills/agent-experience/SKILL.md` | 29 | 1 行（L8） |
| `.agents/skills/comfy-frontend/SKILL.md` | 85 | 6 行（L55、L56、L71、L73、L76-78、L81） |
| `.agents/skills/feature-lifespan/SKILL.md` | 139 | **0 行** |
| `.agents/skills/http-develop/SKILL.md` | 18 | 0 行（其 6 个链接指向 `../comfy-frontend/SKILL.md` 与 `docs/*`，位置不变） |
| `.agents/skills/mcp-develop/SKILL.md` | 24 | 3 行（L13、L15、L21） |

参考页（非 `SKILL.md`，但同属 `.agents/skills` 且会被导航测试扫描）：

| 文件 | 行数 | 含被移动路径的行数 |
| --- | --- | --- |
| `.agents/skills/comfy-frontend/references/components.md` | 50 | 29 行 |
| `.agents/skills/comfy-frontend/references/host-routes.md` | 58 | 47 行 |
| `.agents/skills/comfy-frontend/references/visual-checks.md` | 57 | 0 行 |
| `.agents/skills/http-develop/references/development-workflow.md` | 63 | 17 行 |
| `.agents/skills/http-develop/references/operation-plan.md` | 37 | 0 行 |

全量：`.agents/skills/` 中被移动路径共 **约 102 处 / 10 个文件**。`plan-01-src-migration.md:229` 记为"6 个 md，约 72 处"，**实际文件数与处数都偏小**，按本节数据修正。

### a.1 逐条路径（可机械替换，链接形态）

`comfy-frontend/SKILL.md`：

| 行 | 路径文本 | 目标 |
| --- | --- | --- |
| L55 | `../../../frontend/src/node_components/fileWidgets.tsx` | `../../../src/web/src/node_components/fileWidgets.tsx` |
| L55 | `../../../frontend/src/host/mountWidget.ts` | 同上加 `src/web` |
| L55 | `../../../frontend/src/host/domWidgetMounts.ts` | 同上 |
| L56 | `../../../frontend/src/shared/ComfySingleSelect.tsx` | 同上 |
| L56 | `../../../frontend/src/host/notify.ts` | 同上 |

`comfy-frontend/references/components.md`（`../../../../frontend/src/...`，共 24 条链接 + 5 条命令内路径）：

| 行 | 路径文本 |
| --- | --- |
| L5 | `frontend/node_modules/@comfyorg/design-system/dist/` |
| L7 | `frontend/src/components/ui/`（宿主参考路径写法，见"未核实" U4） |
| L13、L35 | `../../../../frontend/src/features/assets/AssetsPanel.vue` |
| L14、L29、L32 | `../../../../frontend/src/node_components/preview/Inspector.tsx` |
| L15、L16 | `../../../../frontend/src/features/equipment/components/equipmentFields.tsx` |
| L17 | `../../../../frontend/src/features/assets/CatalogEditor.vue` |
| L18、L27 | `../../../../frontend/src/features/storage/StoragePage.vue` |
| L19 | `../../../../frontend/src/features/assets/ImportAssets.vue` |
| L21 | `../../../../frontend/src/shared/ComfySingleSelect.tsx` |
| L22 | `../../../../frontend/src/shared/ComfyMultiSelect.tsx` |
| L23 | `../../../../frontend/src/shared/SearchField.tsx` |
| L24 | `../../../../frontend/src/shared/SearchOptions.tsx` |
| L25 | `../../../../frontend/src/features/nodes/NodeTree.tsx` |
| L26 | `../../../../frontend/src/shared/SidebarTabs.tsx` |
| L27 | `../../../../frontend/src/host/dialog.ts` |
| L28 | `../../../../frontend/src/features/assets/AssetFilterPopover.vue` |
| L30 | `../../../../frontend/src/shared/Feedback.tsx` |
| L31 | `../../../../frontend/src/features/tasks/TaskPanel.vue` |
| L33 | `../../../../frontend/src/node_components/preview/settings.ts` |
| L34 | `../../../../frontend/src/shared/DetailAccordion.tsx` |
| L39 | `../../../../frontend/src/features/assets/CatalogProjects.vue` |
| L45 | `Get-ChildItem frontend/node_modules/@comfyorg/design-system/dist/<目录>`（命令） |
| L46 | `rg -n "@comfyorg/design-system/(button\|dialog\|tooltip)" frontend/src extension/siril/frontend`（命令，两处） |
| L50 | `frontend/src/shared/designSystem.ts` |

`comfy-frontend/references/host-routes.md`（44 条链接 + 3 条命令内提及，共 47 处）：

| 行 | 被移动路径 |
| --- | --- |
| L11 | `../../../../frontend/src/host/sidebar.ts`、`../../../../frontend/src/features/sidebar/Sidebar.tsx` |
| L12 | `../../../../frontend/src/shared/SearchField.tsx` |
| L13 | `../../../../frontend/src/host/notify.ts` |
| L14 | `../../../../frontend/src/host/dialog.ts`、`../../../../frontend/src/features/sidebar/Sidebar.tsx` |
| L16 | `../../../../frontend/src/node_components/preview/settings.ts` |
| L17、L23 | `../../../../frontend/src/features/storage/StoragePage.vue` |
| L18 | `../../../../frontend/src/node_components/preview/Inspector.tsx`、`../../../../frontend/src/features/nodes/NodeTree.tsx` |
| L19 | `../../../../frontend/src/shared/ComfySingleSelect.tsx` |
| L20 | `../../../../frontend/src/styles/theme.css` |
| L21 | `../../../../frontend/src/shared/BackButton.tsx` |
| L22 | `../../../../frontend/src/host/locale.ts`、`../../../../frontend/src/i18n/nodeDefinitions.ts` |
| L24 | `../../../../frontend/src/features/assets/AssetsPanel.vue` |
| L25 | `../../../../frontend/src/features/storage/nativePicker.ts`、`../../../../frontend/src/features/assets/SourceBrowser.vue` |
| L26 | `../../../../frontend/src/features/storage/StorageError.vue`、`../../../../frontend/src/features/assets/LibraryError.vue` |
| L27 | `../../../../frontend/src/features/assets/CatalogProjects.vue` |
| L33 | `../../../../extension/siril/nodes/bad_pixels.py` |
| L34 | `../../../../frontend/src/node_components/fileWidgets.tsx` |
| L35 | `../../../../frontend/src/host/mountWidget.ts`、`../../../../frontend/src/host/domWidgetMounts.ts` |
| L36 | `../../../../extension/siril/frontend/SingleImagePreview.tsx` |
| L37 | `../../../../extension/siril/frontend/SirilNodes.tsx` |
| L38 | `../../../../frontend/src/host/canvasActions.ts` |
| L40 | `../../../../frontend/src/host/runFileNode.ts`、`../../../../frontend/src/features/tasks/TaskPanel.vue` |
| L41 | `../../../../frontend/src/features/nodes/errors/NodeErrorDetails.tsx`、`../../../../frontend/src/host/notify.ts` |
| L42 | `../../../../frontend/src/node_components/preview/NodePreview.tsx` |
| L44 | `../../../../frontend/src/node_components/preview/Inspector.tsx`、`../../../../extension/siril/frontend/CropRegion.tsx` |
| L45 | `../../../../frontend/src/node_components/preview/Inspector.tsx` |
| L46 | `../../../../frontend/src/host/dragDrop.ts`、`../../../../frontend/src/features/nodes/NodesPage.tsx` |
| L47 | `../../../../frontend/src/features/nodes/NodeTree.tsx` |
| L48 | `../../../../frontend/src/shared/SearchField.tsx` |
| L49 | `../../../../frontend/src/host/workflowActions.ts`、`../../../../frontend/src/host/canvasBridge.ts` |
| L50 | `../../../../frontend/src/i18n/nodeDefinitions.ts` |

> 说明：`host-routes.md` L5/L11/L13/L14/L22/L34/L35/L50 里的 `reference/ComfyUI_frontend/docs/...`、`reference/ComfyUI_frontend/src/locales/README.md` **不移动**（`reference/` 不参与本次迁移）；L55-57 的 `git -C reference/ComfyUI_frontend show ...` 同样不变。

`http-develop/references/development-workflow.md`：

| 行 | 路径文本 |
| --- | --- |
| L7 | `../../../../astrophoto/api/routes.py` |
| L13 | `../../../../astrophoto/api/dispatch.py` |
| L14 | `../../../../astrophoto/storage/runtime.py`、`../../../../astrophoto/database/manager.py` |
| L16 | `../../../../frontend/src/api/client.ts` |
| L33 | `../../../../frontend/src/features/equipment/api.ts`、`../../../../astrophoto/equipment/devices/routes.py`、`../../../../astrophoto/equipment/devices/service.py` |
| L41 | `../../../../frontend/tests/components/Library.test.ts`（+ 不变的 `../../../../tests/integration/test_equipment_api.py`） |
| L44 | `pnpm -C frontend exec vitest run tests/components/Library.test.ts`（命令） |
| L45 | `uv run pytest -q tests/integration/test_equipment_api.py`（**不变**，`tests/` 不移动） |
| L50 | `../../../../astrophoto/assets/direct_imports/routes.py`、`../../../../astrophoto/assets/direct_imports/service.py` |
| L58 | `../../../../frontend/tests/components/DirectImportRecovery.test.ts` |
| L62 | `pnpm -C frontend exec vitest run tests/components/DirectImportRecovery.test.ts` |

> L33/L54/L55 出现的 `/astrophoto/v1/...` 是 **HTTP 路由字面量**，不是文件路径，**不得替换**。

### a.2 逐条路径（纯文本 / 反引号，导航测试抓不到）

| 文件:行 | 内容 | 迁移后状态 |
| --- | --- | --- |
| `agent-experience/SKILL.md:8` | `mcp/src/astrophoto_mcp/tools/` | 失效 → `src/astrophoto/mcp/tools/` |
| `agent-experience/SKILL.md:8` | `mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md` | 失效 → `src/astrophoto/mcp/skills/astrophoto-management/SKILL.md` |
| `comfy-frontend/SKILL.md:71` | `pnpm -C frontend watch` | 失效 → `pnpm -C src/web watch`（注意产物仍必须落仓库根 `js/`，`plan-01-src-migration.md` 第 4 步） |
| `comfy-frontend/SKILL.md:73` | `scripts/siril_locales.py` | **迁移前已陈旧**：`scripts/` 下实为 `node_locales.py`（`ls scripts`），与 `host-routes.md:50` 的链接文字不一致 |
| `comfy-frontend/SKILL.md:76-78` | `pnpm -C frontend typecheck` / `exec vitest run ...` / `check:design` | 失效 → `-C src/web` |
| `comfy-frontend/SKILL.md:81` | `frontend/scripts/design-tokens-baseline.json` | 失效 → `src/web/scripts/design-tokens-baseline.json`（源文件存在，已核对） |
| `mcp-develop/SKILL.md:13` | `mcp/src/astrophoto_mcp/tools/` | 失效 → `src/astrophoto/mcp/tools/` |
| `mcp-develop/SKILL.md:15` | `astrophoto_mcp.runtime.runlog` | 失效 → `astrophoto.mcp.runtime.runlog` |
| `mcp-develop/SKILL.md:21` | `tests/packaging/test_mcp_boundary.py` | 该测试按 R2 计划删除（`plan-01-src-migration.md:121`），引用需同步改写 |

## (b) `.agents/features` 历史记录的路径引用量与回改判断

### b.1 引用总量

`log.md` 数量：`active` 3、`completed` 444、`paused` 0、`abandoned` 41（`find .agents/features/<state> -name log.md | wc -l`）。md 文件数按状态为 active 20、completed 692、paused 0、abandoned 52（合计 764）。

被移动目录的出现次数（已排除 `ComfyUI_frontend/` 与 `/astrophoto/v1/` 路由字面量）：

| 状态 | md 文件 | `astrophoto/` | `frontend/` | `extension/core` | `extension/siril` | `extension/frontend-entry` | `mcp/src` | `mcp/tests` | 合计 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| active | 20 | 253 | 197 | 24 | 66 | 12 | 97 | 44 | **693** |
| completed | 692 | 2348 | 2112 | 52 | 1174 | 7 | 431 | 294 | **6418** |
| paused | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **0** |
| abandoned | 52 | 102 | 52 | 18 | 55 | 0 | 26 | 11 | **264** |

合计 **约 7375 处**（含 Markdown 链接、日志正文里的反引号路径、`影响文件` 章节的移动记录）。

其中真正会被导航测试判定为失败的形态只有一种：**解析后落在被移动前缀下的 Markdown 链接**。实测：

| 状态 | 该类链接 | 现在是否可解析 | 迁移后 |
| --- | --- | --- | --- |
| active | **0** | — | 导航测试不受影响 |
| completed | **388** | 388 全部存在 | 388 全部断链 |
| abandoned | **0** | — | 无影响 |
| paused | 0 | — | — |

`completed` 的 388 条断链集中在少数热点：`extension/siril/session.py#L49`（9）、`extension/siril/software.py#L34`（9）、`frontend/src/api/client.ts#L12`（8）、`astrophoto/database/manager.py#L167`（8）、`astrophoto/storage/runtime.py#L44`（7）。

### b.2 是否应回改：不应回改历史记录本体

项目规则原文（**两条互相约束，结论是"历史不改、活动必改"**）：

- `AGENTS.md:74`：「修改前搜索 `.agents/features/` 中相关记录，包括历史归档，并按项目内 Feature Lifespan 管理 Feature。**历史记录不是现行设计的自动依据。**」
- `AGENTS.md:71`（同段，见项目指令）：跨层引用历史报告、归档 Feature 与旧测试不自动成为现行设计。
- `.agents/skills/feature-lifespan/SKILL.md:12`：「接手已有 Feature 时沿用原有记录；**旧记录保留原样，无需迁移。** 历史记录不自动代表当前设计。」
- `.agents/skills/feature-lifespan/SKILL.md:136`：「移动后在项目内搜索原目录路径和 Feature 目录名 …… **更新仍需访问的引用到新位置；保留用于说明历史移动过程的原路径，并明确标为历史路径。**」
- `.agents/skills/feature-lifespan/SKILL.md:137`：「检查移动目录内指向外部文件的相对链接 …… 运行项目现有文档导航检查；无法修复或验证的引用写入交付报告与日志。」

判断：

1. **不改 `completed/` 与 `abandoned/` 的 388 + 264 处**。理由：SKILL.md:12 明确"旧记录保留原样"；它们是已完成/放弃工作的历史证据，其中"`extension/siril/session.py`"本身就是当时的事实；批量改写会把 764 个 md 变成迁移 PR 的主体，违反 `AGENTS.md` 的"Change the least amount of files possible"。
2. **必须改 `active/` 中确实指向被移动路径的引用**。实测 active 的 Markdown 链接为 0，但正文反引号路径 693 处（其中本 Feature 自己的 `log.md`、`plan-01-src-migration.md`、`evidence/report-01..06` 占大头）。按 SKILL.md:136，**仍要访问的**改为新路径，**描述"原布局"或"移动动作"的**保留旧路径并标注为历史路径（例如 `impact` 与 `关键变化` 中的"移动：`astrophoto/` → `src/astrophoto/`"记录写法本身就不需要改）。
3. **恢复归档 Feature 时的规则要写进本 Feature 的 `log.md`**：`feature-lifespan/SKILL.md:35` 要求把旧 Feature 目录移回 `active/` 并双向链接。一旦某个 `completed` 目录回到 `active/`，它的 388 条断链就进入导航测试的扫描范围（见 (c)）并直接失败。因此恢复动作的验收项里要加一条"优先修复被恢复目录内的链接"。当前无需预改。
4. 导航测试**只扫 `active`**（见 (c) 的 `test_document_navigation.py:23`），所以 `completed/abandoned` 的断链不会被 CI 拦下；不修不会红，但会留下"点开就 404"的文档债。

## (c) `tests/packaging/test_document_navigation.py` 完整校验规则

文件 103 行，4 个测试函数，现状 `4 passed`。常量：`ROOT = parents[2]`（`:7`）、`ENTRYPOINTS = (README.md, AGENTS.md, mcp/README.md, benchmark/README.md)`（`:8`）、`FEATURE_ROOT = .agents/features`（`:9`）、`FEATURE_STATES = {active, abandoned, completed, paused}`（`:10`）、`FEATURE_KINDS = {feature, bugfix, refactor, research}`（`:11`）。

### c.1 `test_maintained_markdown_links_resolve`（`:19-43`）

扫描源集合（`:21-24`）：

- `docs/**/*.md`（`rglob`，全深度）
- `.agents/skills/**/*.md`（全深度，含 `references/`）
- `.agents/features/active/**/*.md`（**只扫 active**）
- 加上 4 个 `ENTRYPOINTS`（`:24` 用 `(*ENTRYPOINTS, *maintained)`）

每个源文件断言 `is_file()`（`:25`）。链接形态：正则 `\]\(([^)]+)\)`（`:26`），即**只认 Markdown 行内链接的括号形态**；反引号路径、裸路径、标题文字都不检查。

解析规则逐条：

1. `target, separator, anchor = link.partition('#')`（`:27`）——只按第一个 `#` 切分。
2. `^(?:https?:|mailto:)` 的目标整体跳过（`:28`）——外链不校验；`#仅锚点`（target 为空）走 `:30` 的分支解析为源文件自身。
3. 目标路径 `(source.parent / unquote(target)).resolve()`（`:30`）；不存在 → 记错误 `f'{source.relative_to(ROOT)}: {link}'`（`:32`）。
4. 只有**文件存在、后缀为 `.md`、带锚点**时才校验锚点（`:33`）：
   - 形如 `L12` / `L12-L34` 的行号锚点：`re.fullmatch(r'L([1-9]\d*)(?:-L([1-9]\d*))?', anchor)`（`:35`），要求 `first <= last(or first) <= len(contents.splitlines())`（`:37`），越界记错（`:38`）。
   - 否则按标题锚点：从文件抽 `^#{1,6}\s+(.+?)\s*#*$` 全部标题（`:40`），用 `slug()`（`:14-16`，去 HTML/`` ` * _ ~ ``、转小写、删非 `\w\s-`、空白转 `-`）比对；`unquote(anchor).lower()` 不在集合内即记错（`:41-42`）。
5. 末尾 `assert not errors`，失败信息为逐条 `文件: 原始链接`（`:43`）。

对本迁移的直接含义：

- `.agents/skills` 里那 **85 条**解析到被移动前缀且当前存在的链接（components 24 + host-routes 44 + comfy-frontend SKILL 5 + development-workflow 12）**会全部失败**，必须在移动同批修好。
- `ENTRYPOINTS` 里的 `mcp/README.md`（`:8`）在 `mcp/` 被删除后触发 `assert source.is_file()`（`:25`），**即使所有链接都正确也会失败**。`mcp/README.md`（7 行）必须决定新位置（见 U1）。
- 锚点 `#L49` 一类只校验行数，文件整体移动不影响，无需改。

### c.2 `test_feature_lifespan_skill_and_state_logs_available`（`:49-71`）

- `.agents/skills/feature-lifespan/SKILL.md` 必须存在，且包含 6 个章节字面量（`:46` `LOG_SECTIONS`）：`## 当前状态`、`## 当前需求`、`## 方案与决策`、`## 验收场景`、`## 影响文件`、`## 关键变化`（`:50-53`）。
- `.agents/features` 的**直接子目录集合必须恰好等于** `{active, abandoned, completed, paused}`（`:54`）——往 `.agents/features/` 下新建任何别的目录（如 `migration/`、`archive/`）会立即失败。
- 遍历每个状态 → 每个工作性质目录：`kind.name in FEATURE_KINDS`（`:59`），否则 `assert` 失败；每个性质下的**每个目录必须有 `log.md`**（`:61-62`）。
- 至少收集到 1 个 `log.md`（`:64`）。
- 每个 `log.md` 必须含全部 6 个章节字面量，缺失逐条报 `log.md 相对路径: 缺失章节列表`（`:66-71`）。

对本迁移的直接含义：**本报告的存放路径 `.../evidence/migration/report-09-agents-nav.md` 位于 active 下**，因此 c.1 会扫描它；本文全部改用反引号路径、不使用 Markdown 链接，正是为满足这一点。同时该 Feature 目录已有 `log.md` 且 6 章节齐全，新增 `evidence/migration/` 子目录不影响 c.2（它只检查 `state/kind/<dir>/log.md` 这一层）。

### c.3 `test_document_ownership_entrypoints_and_retired_paths`（`:74-92`）

- 18 个 `docs/` 文件必须存在且非空（`:75-84`）。
- `DESIGN_SYSTEM.md` 必须不存在（`:85`）。
- 11 个退役路径必须不存在（`:86-90`），`docs/api/http/catalog-contracts.md` 不存在（`:91`），`docs/architecture/*2026-11-27.md` 不存在（`:92`）。

与本次迁移无交集（`docs/` 只改内容不改文件名，除 `plan-01-src-migration.md:227` 提到的"重写目录表"）。

### c.4 `test_maintained_docs_exclude_retired_contracts`（`:95-103`）

遍历 `docs/**` 的 `.md` 与 `.json`，`casefold()` 后禁止出现字面量 `alembic`、`/previews/autostretch`、`astrophoto_import_roots`（`:96-102`）。与本次迁移无交集，但**批量替换 `docs/` 路径时不要顺手引入这三个词**。

## (d) 新建 Feature / 计划文档的命名与存放约定

来自 `.agents/skills/feature-lifespan/SKILL.md`：

- 目录：`.agents/features/active/{工作性质}/YYYY-MM-DD_功能描述/`（`:9`）；工作性质取 `feature`、`bugfix`、`refactor`、`research` 之一（`:133`），目录名应说明用途（`:9`）。
- 文件架构图（`:16-27`）给出四状态目录 × 四性质 × `YYYY-MM-DD_功能描述/log.md`，并注明"四个状态目录保留在仓库中，工作性质子目录按需要创建"（`:29`）。
- `log.md` 是必需的、固定 6 章节的日志（`:37-64`），由 c.2 机器校验。
- 多轮报告/证据：`log.md` 里链接，报告按任务或轮次命名，**不覆盖他人记录**（`:89`「文件名按任务或轮次区分，检查已有文件，不覆盖其他人的记录」）；并行分工示例为 `report-01-assets.md`、`report-01-storage.md`（`:99`）。
- 交接用 `guide_prompt.md`（`:81`），不在 `docs/` 下建 Feature 计划。

即：本 Feature 的额外计划文档（`plan-01-src-migration.md`、`overview.md`）与 `evidence/report-NN-*.md` 都是**允许的约定内产物**，命名沿用 `plan-NN-*` / `report-NN-*`；本轮子报告放在 `evidence/migration/report-09-agents-nav.md`，与既有 `evidence/report-01..06` 不冲突（按任务分层，符合 `:89`）。

## (e) 迁移需新增 / 修改 / 删除的 `.agents` 文档清单

### e.1 必须修改（不改则导航测试失败或指令失效）

| 文件 | 动作 | 依据 |
| --- | --- | --- |
| `.agents/skills/comfy-frontend/references/components.md` | 24 条链接 + L5/L45/L46/L50 命令与路径改前缀（`frontend/`→`src/web/`、`extension/siril/`→`src/software/siril/`） | (a.1) |
| `.agents/skills/comfy-frontend/references/host-routes.md` | 44 条链接 + L33/L36/L37/L44 的 `extension/siril/` → `src/software/siril/`；`frontend/src/` → `src/web/src/` | (a.1) |
| `.agents/skills/comfy-frontend/SKILL.md` | L55/L56 链接；L71、L76-78 `pnpm -C frontend` → `pnpm -C src/web`；L81 基线脚本路径；顺带修 L73 的陈旧 `scripts/siril_locales.py` | (a.2) |
| `.agents/skills/http-develop/references/development-workflow.md` | 12 条链接加 `src/`（`astrophoto/`→`src/astrophoto/`、`frontend/`→`src/web/`）；L44/L62 命令改 `-C src/web`；L45/L61（`tests/`）不动 | (a.1) |
| `.agents/skills/mcp-develop/SKILL.md` | L13 → `src/astrophoto/mcp/tools/`；L15 → `astrophoto.mcp.runtime.runlog`；**L21 需按 R2 改写**（删除 `tests/packaging/test_mcp_boundary.py` 的阻断说法，改为新的边界断言），L8 的"不直接导入 `astrophoto`/`extension`"同样被 R2 推翻 | `plan-01-src-migration.md:121`；本 Feature `log.md:27` |
| `.agents/skills/agent-experience/SKILL.md` | L8 两处 `mcp/src/astrophoto_mcp/...` → `src/astrophoto/mcp/...` | (a.2) |
| `tests/packaging/test_document_navigation.py` | `:8` 的 `ENTRYPOINTS` 去掉/替换 `mcp/README.md` | (c.1) |

### e.2 不需要修改

| 文件 | 理由 |
| --- | --- |
| `.agents/skills/feature-lifespan/SKILL.md`（139 行） | 全文 0 处被移动路径；只引用 `.agents/features/...` 与 `log.md` 结构，位置不变（`:16-29`、`:131-137`）。6 个 `LOG_SECTIONS` 字面量也不能动，否则 c.2 失败。 |
| `.agents/skills/http-develop/SKILL.md`（18 行） | 6 个链接均为 `../comfy-frontend/SKILL.md` 与 `docs/*`，不受影响。 |
| `.agents/skills/http-develop/references/operation-plan.md`、`.agents/skills/comfy-frontend/references/visual-checks.md` | 0 处被移动路径。 |

### e.3 需要决策 / 新增

| 项 | 现状 | 建议 |
| --- | --- | --- |
| `mcp/README.md`（7 行） | 被 `test_document_navigation.py:8` 当作入口文档；`mcp/` 目录在计划里被 `rmdir`（`plan-01-src-migration.md:118`） | 随包移动到 `src/astrophoto/mcp/README.md` 并同步 `ENTRYPOINTS`；或并入 `docs/modules/mcp.md` 后从入口移除。**未定，见 U1** |
| `.agents/` 新增文件 | 无必需新增 | 不需要新增 SKILL；建议在本 Feature `log.md` 的"关键变化"记录"历史 Feature 不回改、恢复时再修链接"这一约定（(b.2) 第 3 点），避免后来者按 `:136` 去批量回改 388 条断链 |
| `.agents/` 删除文件 | 无 | 无 |
| `docs/` 侧（不在本报告 lane，仅提示） | 15 个 md 含被移动路径，共约 176 处（`docs/modules/nodes.md` 76、`docs/development.md` 24、`docs/modules/siril.md` 15、`docs/modules/frontend.md` 11、`docs/architecture.md` 10 等）；另有 `docs/api/inventory.json` | 由文档 lane 与 `plan-01-src-migration.md` 第 6 步统一处理 |

### e.4 与本任务相邻、但不属于 `.agents` 的同步项（仅记录，供汇总时查漏）

- `pyproject.toml:64` `pythonpath = [".", "mcp/src"]` → `["src"]`；`:65` `norecursedirs` 含 `frontend`、`mcp`；`:84` `[tool.ruff] src = ["nodes", "mcp/src", "tests"]`（`nodes` 已是陈旧名）→ `["src", "tests"]`。
- `AGENTS.md:96-98、100、102-104、110` 的 `pnpm -C frontend ...`、`uv run pytest mcp/tests`、`ruff check astrophoto extension nodes mcp/src mcp/tests ...`。
- `.github/workflows/ci.yml:28-36、55`（`pnpm -C frontend`、`pytest mcp/tests`、`ruff check astrophoto extension mcp/src mcp/tests`）。

## 未核实

- **U1**：`mcp/README.md` 的目标位置未在任何既有文档中确定。`plan-01-src-migration.md:118` 只写了 `rmdir mcp/src mcp`，未提 `mcp/README.md`；`test_document_navigation.py:8` 仍要求它存在。需用户或汇总方决定。
- **U2**：`completed` 的 388 条断链只统计到"解析后落在被移动前缀下"，未逐条打开确认其 `#LNN` 锚点在移动后仍指向同一语义位置（文件内容不变，理论上成立；未抽样验证）。
- **U3**：`agent-experience/SKILL.md:8` 提到的 `mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md` 我只按路径推断其随 `mcp/src/astrophoto_mcp/` 整体移动，未打开该文件确认其中是否还有会被 R2 影响的措辞。
- **U4**：`components.md:7`、`host-routes.md` 里的 `src/components/ui/...`、`packages/design-system/src/css/...` 一类**宿主内部路径**（相对 `reference/ComfyUI_frontend` 的自然语言描述，非本项目路径），本次不改；`components.md:7` 的行文里 `frontend/src/components/ui/` 究竟是宿主还是本项目路径，按上下文应为宿主，未逐条核实。
- **U5**：`.agents` 内是否还有不以 `astrophoto/|extension/|frontend/|mcp/src|mcp/tests` 前缀出现、但同样失效的路径（例如 `siril_locales.py` 这类无前缀文件名的陈旧引用）。本轮只做前缀扫描 + 人工阅读 10 个 skills 文件，未对 764 个 Feature md 做同口径全量扫描。
- **U6**：`paused/` 目前 0 个目录（`ls .agents/features` 有该目录），c.2 的 `:56-63` 遍历为空但 `:64` 的 `assert logs` 由其他状态满足——即"paused 为空"是当前允许状态；本次迁移不会改变它，未做回归。

## 交付边界

- 本报告只读探查，未修改、未移动、未新建任何被探查文件（除本报告与所需父目录）。
- 运行过的命令：`git status --short`、`git log --oneline -5`、`ls`/`find`/`wc -l`/`grep`/`sed`、一次性 Python 只读统计脚本、`uv run pytest tests/packaging/test_document_navigation.py -q`（基线 `4 passed`）。
- 本报告的落盘本身被 (c.1) 扫描：正文 0 个 Markdown 链接（`grep -oE '\]\([^)]+\)'` 计数为 0），落盘后再跑导航测试不新增失败项。
- **当前导航测试是红的，与本报告无关**：并行 lane 的 `evidence/migration/report-08-docs-insight.md` 写了 2 个指向 `../../extension/...` 的 Markdown 链接，`test_maintained_markdown_links_resolve` 因此失败（`1 failed, 3 passed`）。汇总时需请该 lane 改成反引号路径或修链接，否则任何"导航测试 4 passed"的结论都会被这一条推翻。

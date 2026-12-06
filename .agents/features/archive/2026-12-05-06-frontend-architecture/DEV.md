# 前端架构与宿主边界重构 — DEV

## 开发进度

| 需求 | 状态 | 下一步 |
| --- | --- | --- |
| R1 — 验证基线 | 已实现 | 已修复 4 项过期检查并全量通过；等待用户复核 |
| R2–R4 — 生命周期与轮询 | 已实现 | owner、状态调度、隐藏暂停与恢复；等待真实宿主预览 |
| R5 — 通知文字 | 已实现 | 生命周期/任务/错误通知改为标题+描述，业务去重保留 |
| R6–R7 — 图标与控件 | 部分实现 | 8 处自绘图标换宿主 Lucide；移除无产出的 Tailwind 管线；新界面用设计系统组件；自定义树行保留 |
| R8 — 恢复入口 | 已实现 | 失败提示附近显示选择原数据库入口 |
| 结构重构 | 已实现（部分拆分） | 目录迁移、生命周期/设置所有权、数据目录组件、资产选择器拆分、契约加固 |
| 数据目录搬迁 | 已实现 | 后端生命周期/接口 + 前端界面；等待真实宿主预览 |

## 当前基线（2026-12-05，工作树 c31ebf0 + 未提交后端重构）

- Git：分支 `backup_12_5`；`frontend/`、`extension/`、`js/`、`locales/` 干净；`astrophoto/`、`mcp/`、部分 `docs/` 与 Feature 01/03/04/05 文档有未提交改动。`astrophoto/storage/lifecycle.py` 最近修改 04:59，后端架构重构仍在进行；本 Feature 不覆盖其修改。
- 宿主：ComfyUI 0.46.0，`comfyui-frontend-package==1.59.6`；8188 正在监听，未重启。
- 依赖：frontend types 1.59.1、design-system 1.2.0、Vue 3.5.42、vue-i18n 11.4.23、reka-ui 2.11.0；参考 `reference/ComfyUI_frontend` 为 v1.59.6、design-system 1.1.0。
- 无 `.codegraph/`；无前端 watch 进程。
- 已实际运行：`pnpm -C frontend typecheck` 通过；`pnpm -C frontend lint` 通过；`pnpm -C frontend exec vitest run` 为 **339 通过 / 4 失败**；`check:build` 通过；`check:proxy` 超时失败。
- 失败原因：`BundleBoundary` 期望 3 个扩展且未提供生命周期响应；`Localization` 的 key 检查未合并 `mcp.json`；`check:proxy` 期望 4 个扩展。当前源码实际注册 5 个扩展（含 `AstroPhoto.DeclaredPreviews`）。这是测试/检查与当前行为不同步，不是源码运行失败；修复时同步行为契约，不机械删除扩展。

## 目标结构

```text
frontend/src/
  api/            基础请求、状态/存储/MCP 客户端、数据目录搬迁客户端
  bundles/        FrontendBundle 契约
  host/           ComfyUI 能力适配
    comfy.ts, locale.ts, sidebar.ts, mountWidget.ts（domWidget 统一挂载后续）,
    canvas*.ts, dragDrop.ts, domWidgetMounts.ts, nodeBookmarks.ts,
    nodeResultScope.ts, libraryChanges.ts, runFileNode.ts, workflowActions.ts,
    dialog.ts（新增，宿主对话框）
  features/
    sidebar/      shell、标签、header、模块路由
    storage/      useStorageLifecycle、StorageLifecyclePanel、StoragePage、DataRootSection、OperationProgress
    assets/       AssetsPanel、Catalog*、Import*、projects/、imports/、api.ts
    equipment/    api.ts、presets.ts、CameraPresets、pages/（原 library/pages）、components/
    nodes/        catalog/tree/hover、preview/（NodePreview/Inspector/settings/declaredPreview）、sources/（fitsSource）
    drawing/      DrawingApp/Board/ToolBar/VueExampleComponent/mount.ts
    tasks/        taskState、TaskPanel
  shared/         跨 feature 展示/交互：DetailAccordion、RecordRows、ResourceContent、
                  StatusPopover（后续）、ErrorNotice（后续）、SearchField/SearchOptions、BackButton、
                  select 包装、useResource、useMutation、usePageVisibility
  i18n/ styles/ types.ts vendor/
```

职责决定：

- `host/` 只封装宿主能力，不放业务页面；挂载点保留明确入口。
- `features/storage` 拥有生命周期状态和开库/恢复/搬迁操作；`Sidebar` 只消费。
- `features/equipment` 拥有设备 API、预设、页面和字段；`features/library` 不再存在。
- `features/assets` 拥有素材/项目/导入；跨 feature 的 `DetailAccordion` 等进入 `shared/`。
- 状态不引入 Pinia。必须跨侧栏卸载存活的 `taskState`、`canvasBridgeStatus` 保留模块级单例；其余留在组件/组合式函数。
- `vendor/comfyui` 保留，因为设计系统缺少 per-option `disabled`、`contentClass` 和现有触发文本修复；只删除未使用的 `searchable` 分支并记录证据。

## 文件级清单

### 新建

| 文件 | 原因 | 调用方 | 测试/文档 |
| --- | --- | --- | --- |
| `features/storage/useStorageLifecycle.ts` | 生命周期唯一 owner、状态调度、通知、恢复 | `Sidebar`、`StorageLifecyclePanel` | `SidebarNavigation`、新增生命周期测试 |
| `features/storage/StorageLifecyclePanel.vue` | 从 Sidebar 移出开库/通知/恢复 UI | `Sidebar` | 组件测试 |
| `features/storage/DataRootSection.vue` | 设置→存储中的数据目录搬迁界面；客户端函数在 `api/status.ts` | `StoragePage` | `DataRootSection.test.ts` |
| `host/dialog.ts` | 宿主确认对话框适配 | `shared/useMutation` | 现有删除/离开测试 |

### 暂缓（已记录，不在本轮强拆）

- `ImportAssets.vue`、`SirilNodes.tsx`、`StoragePage` 的位置列表/编辑/目录浏览仍保持内聚实现，避免在同一轮同时移动文件和重写行为。
- `StatusPopover`、DOM widget 统一挂载 helper、ErrorNotice、项目树/编辑器拆分留作后续独立变更。
- `vendor` 的未使用 `searchable` 分支未删除，因本轮未完成全量调用面核对；per-item disabled/contentClass/触发文本适配保留。

### 移动

| 原路径 | 新路径 | 原因 | 调用方同步 |
| --- | --- | --- | --- |
| `features/library/pages/*` | `features/equipment/pages/*` | 设备页面归设备 feature | `Sidebar`、`SettingsPage`、`host/sidebar`、测试 |
| `features/library/components/DetailAccordion.tsx`、`RecordRows.tsx`、`ResourceContent.tsx` | `shared/` | 跨 feature 共用 | 素材、设备、存储、Siril |
| `features/library/components/equipmentFields.tsx`、`deviceSpecifications.ts` | `features/equipment/components/` | 设备专用 | 设备页、导入 |
| `features/library/components/useMutation.ts` | `shared/useMutation.ts`（`confirmAction` 拆到 `host/dialog.ts`） | 通用动作/宿主对话框分离 | 全部调用方 |
| `host/fitsSource.tsx` | `features/nodes/sources/fitsSource.tsx` | 业务 UI 离开 host 适配 | `main.ts`、来源测试 |
| `host/declaredPreview.tsx` | `features/nodes/preview/declaredPreview.tsx` | 预览挂载归预览 feature | `main.ts`、预览测试 |
| `host/drawing.ts` | `features/drawing/mount.ts` | 绘图节点挂载归绘图 feature | `main.ts`、绘图测试 |
| `host/notify.ts` | 保留路径，改为 `notify(kind,title,options)` | 统一通知格式但保留单一出口 | 全部通知调用方 |

### 修改

- `Sidebar.tsx`：删除生命周期 state/定时器、settings resources、恢复/通知内联块；只保留 shell、标签、header、设备 guard/session 和 TaskPanel。
- `SettingsPage.tsx`：自持 status/storage resources；删除不可达 `knowledge/memory/agent/system` 分支；接收数据目录资源。
- `McpIndicator.tsx`：轮询可见性；接收生命周期 phase（不是整段字符串）。状态弹层合并留作后续。
- `StoragePage.vue`：接入数据目录路径/搬迁；拆分位置列表/编辑/移除/目录浏览。
- `AssetsPanel.vue`、`CatalogProjects.vue`、`ImportAssets.vue`：拆分职责，保留 emit/ref 契约。
- `taskState.ts`：保留 `seen`/`notifications` 业务去重；通知改标题+描述，不再返回 boolean。
- `nodePreview`/`Inspector`/`NodeTree`/`AssetsPanel`：等价自绘 SVG 替换为宿主 Lucide；保留无替代图标。
- `api/status.ts`、`api/storage.ts`、`api/mcp.ts`：补充真实契约校验；先与后端核对，不放宽现有错误差异。
- `theme.css`、`utilities.css`、`vite.config.mts`：移除当前无产出的本地 Tailwind 管线；保留项目布局/作用域样式；已迁移区域删除不必要 `ap-native-*` 标记。
- `frontend/tests/components/BundleBoundary.test.ts`、`Localization.test.ts`、`scripts/check-proxy.mjs`：同步当前 5 个扩展、生命周期响应和 MCP 字典。
- `docs/architecture/frontend.md`、`docs/domains/storage.md`：更新通知/轮询/职责归属；数据目录搬迁同步 Feature 01 文档和 HTTP 契约。

### 删除

- `frontend/src/features/library/` 空目录及迁移后的旧文件。
- `frontend/src/styles/utilities.css`、`@tailwindcss/vite` 及 `tailwindcss` 构建依赖（若构建验证确认无产出且设计系统样式全部由宿主提供）。
- `vendor/comfyui/single-select/SearchableSingleSelect.vue`、`select/useSelectSearch.ts`、`SingleSelect` 的 `searchable` 分支（确认无调用；保留必要的 disabled/contentClass/trigger 能力）。
- `StorageLifecyclePanel` 移出后 Sidebar 内的旧状态/模板。

## 实施阶段

1. 修复验证基线：`BundleBoundary` 生命周期 mock + 5 个扩展；`Localization` 合并 `mcp.json`；`check-proxy` 用集合断言 5 个扩展。先复现失败再修正。
2. 生命周期 owner：抽出 composable/panel；保持请求顺序、1 秒节奏、恢复/通知 ack；现有 SidebarNavigation 不变。
3. 设置数据归还：`SettingsPage` 自持 status/storage；Sidebar 刷新 token；删除不可达模块。
4. 目录迁移与宿主边界：equipment/library/shared 移动；fitsSource/declaredPreview/drawing 移动；`host/dialog`、`shared/useMutation`。
5. 统一 DOM widget 挂载与取消（部分完成）：`sourcePath` 接收 signal，移除部分未中止的请求；`host/domWidget` 统一挂载留作后续。
6. 组件拆分：CatalogProjects → 树/编辑器/选择器/data；StoragePage → 位置列表/编辑/移除/目录浏览；ImportAssets → 表单/选择状态；SirilNodes → presentation/preview/controls/registration。
7. 契约加固与清理：状态/存储/MCP 校验；vendor 未使用分支；Tailwind 管线；死分支。
8. 体验决定：生命周期失败通知、状态调度、隐藏暂停、通知标题/描述、图标、控件迁移、恢复入口。
9. 数据目录搬迁：核对后端架构重构完成后，按 Feature 01 R3 接入生命周期搬迁接口、进度、成功/失败回执；使用隔离数据根验证。

## 实施结果（2026-12-05）

- 验证基线：`BundleBoundary` 补齐 DeclaredPreviews 和 lifecycle mock；`Localization` 合并 `mcp.json`；`check-proxy` 断言 5 个扩展。全量 Vitest 349 项通过。
- 生命周期：新增 `useStorageLifecycle.ts` 和 `StorageLifecyclePanel.vue`；Sidebar 只消费。开库失败按错误签名通知一次，ready 关闭通知；opening 1s、waiting_retry 5s、waiting_user/ready 10s、relocating 1s；`visibilitychange`/`pagehide` 暂停并恢复立即查询。MCP 状态轮询同样暂停。
- 生命周期 UI：`waiting_user` 直接在失败面板显示“选择原数据库”。
- 通知：`host/notify.ts` 改为返回 `ToastId` 并支持 `description`；删除 boolean/兜底分支。任务保留 `seen`/`notifications` 业务去重。`StorageError`/`LibraryError`/`Feedback`/设备错误/导入/节点错误改用标题+描述；错误详情仍在页面。
- 结构：`features/library` 拆入 `features/equipment/pages|components` 和 `shared`；`useMutation`/`confirmAction` 拆分为 shared/host；`host/fitsSource`、`declaredPreview`、`drawing` 移入 feature；`CatalogProjects` 提取 `projects/ProjectAssetPicker.vue`；`StoragePage` 提取 `DataRootSection.vue`；`SettingsPage` 自持 status/storage resources；删除不可达模块分支。
- 样式/图标：移除无产出的 `utilities.css`、`@tailwindcss/vite` 和 `tailwindcss`；自绘的预览/检查器/目录/空态图标换用宿主 Lucide；保留无等价替代的模式图和节点书签。
- 契约：`AstroStatus` 校验 storage、生命周期校验 relocation、MCP 与 volumes 校验；数据目录搬迁接口和客户端。
- 文档：`docs/architecture/frontend.md`、`docs/domains/storage.md`、`docs/api/http/contracts.md`、`docs/api/http/routes.md`、`docs/api/inventory.json`、相关 skills 链接。

### 未完成/后续

- `ImportAssets.vue`、`SirilNodes.tsx` 仍较大；本轮完成低风险目录/挂载拆分，未做需要共享节点状态模块的高风险拆分。`SirilNodes` 的按节点家族继续拆分需单独 Feature/变更。
- 真实宿主主题、窄侧栏、键盘焦点、搬迁大目录和跨卷未由 Agent 验证；用户预览是验收边界。
- 后端架构重构并行修改 `astrophoto/storage/lifecycle.py` 等；本轮只做增量搬迁支持，未改写其他 Agent 的装配改动。

## 风险与协调

- 后端架构重构正在修改 `astrophoto/storage/lifecycle.py`、`app.py`、路由/契约；第 9 阶段前必须重读最新代码并避免覆盖。搬迁接口优先以新增生命周期方法/路由实现，不改写其他 Agent 的结构调整。
- `StorageLifecycle` 当前没有在线搬迁状态；需设计 `relocating`/步骤或复用明确的生命周期状态，不能直接调用离线 `DataRoots.move` 绕过资源释放。
- 生命周期轮询频率变化影响 SidebarNavigation 的请求序列断言；先保留 1 秒行为完成结构重构，再单独改调度。
- `SirilNodes` 钩子顺序（`onExecuted`、`onConfigure`、`onRemove`、`onConnectionsChange`）必须逐块保留。
- 设计系统控件迁移可能改变布局；用户真实宿主预览是验收边界。
- 构建产物 `js/` 在完成后统一更新；不并行运行多个 Vite build。

## 修改记录

- 2026-12-05：创建本 Feature；记录基线运行结果、目标结构、文件级清单和阶段。
- 2026-12-05：完成验证基线、生命周期/轮询/通知/恢复入口、目录迁移、CatalogProjects 选择器拆分、DataRootSection、契约校验、图标与 Tailwind 清理；记录实施结果和未完成项。
- 2026-12-05：主 Agent 自审记录见 `REVIEW.md`；真实宿主预览和独立审查未执行。
- 2026-12-05：R5 的页面级错误统一通过宿主通知。共享通知和诊断对话框位于 `frontend/src/shared/IssueNotice.ts`、`frontend/src/host/dialog.ts`。迁移节点、素材、存储、设备、任务、MCP 与 Siril 的通知调用，保留字段校验和任务回执。对应组件测试改为检查通知与对话框操作。

## 归档交接（2026-12-05）

归档时 R6–R7 与结构拆分仍记为部分完成；真实宿主界面待用户预览。已有 REVIEW 为主 Agent 自审，不代表独立审查。 用户已确认保留未完成事项并归档；本次未重新执行完整 Feature 测试或将未验收项目标为通过。

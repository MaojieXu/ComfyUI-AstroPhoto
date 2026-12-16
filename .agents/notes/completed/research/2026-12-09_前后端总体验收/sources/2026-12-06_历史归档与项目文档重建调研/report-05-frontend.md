# report-05-frontend：前端宿主对齐与分层 lane（L9）

## 0. 元信息

| 项 | 值 |
| --- | --- |
| lane | L9（第五阶段 Wave 1：调查与场景登记） |
| 报告路径 | `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-frontend.md`（本轮实际写入的是运行器指定的 `subagent-artifacts/.../task-1.md`，内容与之等价；本 lane 未写任何其他文件） |
| 模型/推理等级 | 按派发配置 `opencode-go/deepseek-v4.1-flash` + `high`；本 lane 无法自证模型标识，如实沿用派发配置 |
| 仓库 HEAD | `d9807ba`（`Update AstroPhoto workspace`），工作树含第三/四阶段未提交改动与未跟踪的 `archive/completed/**`、`archive/2026-12-05-01-standardization/` |
| 执行时间 | 2026-12-06 23:29–23:59 |
| 分配源（Markdown） | `A/` = `.agents/features/archive/2026-11-27-02-frontend-host-alignment/`（PRD 15 + DEV 83 + TEST 93 + assets/DESIGN_SYSTEM 89 = **280 行**，4 文件）；`C/` = `.agents/features/archive/2026-12-05-06-frontend-architecture/`（PRD 85 + DEV 156 + TEST 75 + REVIEW 21 = **337 行**，4 文件）；`fe-log` = `.agents/features/archive/completed/refactor/2026-11-27_前端宿主对齐与分层/log.md`（**186 行**） |
| 通读比例 | **9/9 篇全文逐行读过（803 行 = 280 + 337 + 186）**；附件 0 个二进制（`A/assets/` 唯一文件是 Markdown）；文中引用的 **45 个截图名逐一核对存在性** |
| 只读核对对象 | `docs/architecture/frontend.md`（113 行全文）、`docs/domains/storage.md`（相关段）、`docs/development/testing.md`、`frontend/src/**`（目录树 + 21 个具体文件）、`extension/frontend-entry.ts`、`extension/siril/frontend/{SirilSettings,SirilNodes,previewFactor}`、`frontend/tests/**`（31 个组件用例 + 18 个 host 用例的文件名与部分断言）、`frontend/package.json`、`frontend/scripts/check-proxy.mjs`、`.gitignore` |
| 证据标记 | `【用】`用户决定　`【码】`静态读源码/文件（附路径:行）　`【测】`本轮实际运行（本 lane 无）　`【报】`仅来自历史记录、本轮未复核 |
| 本轮结论口径 | **不声明任何场景验收通过。** 本轮未运行 typecheck、lint、Vitest、构建、真实宿主或用户预览；`completed` 判 0 条 |

---

## 1. 场景登记表

统计：**53 条场景**。状态分布：`active-需用户界面验收` 29、`active-未验证` 15、`active-未实现` 3、`active-待决定候选` 2、`active-失败` 1、`abandoned` 3、`completed` **0**、`paused` 0。工作性质：`refactor` 45、`bugfix` 2、`feature` 6。

| ID | 场景名 | 前置条件 | 操作/输入 | 可观察预期 | 需求依据 | 实现证据 | 测试证据 | 用户确认 | 建议状态 | 建议工作性质 | 建议目录名 | 证据附件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SC-L9-01 | Siril 软件管理控件替换 | 真实隔离宿主打开设置→软件 | 查看并操作 Siril 启用、详情操作、路径输入 | 三处分别为设计系统 Switch/Button/Input，安装说明折叠箭头与检测/保存行为不退化 | A/PRD.md:4；A/DEV.md:7 | `extension/siril/frontend/SirilSettings.tsx`；`frontend/src/features/sidebar/SoftwarePage.tsx`；docs/architecture/frontend.md:57【码】 | 用例存在未运行（`SirilSettings.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_Siril软件管理控件改用设计系统 | 4 张截图缺失 |
| SC-L9-02 | PixInsight 规划开关 | 同上，软件列表含 PixInsight 规划项 | 查看该开关 | 为设计系统 Switch 且 disabled=true、aria-checked=false，规划态与详情入口保留 | A/PRD.md:7；A/DEV.md:11 | `SoftwarePage.tsx`；无自绘轨道样式（同文件）【码】 | 用例存在未运行（`SirilSettings.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_PixInsight规划开关保留禁用 | 1 张截图缺失 |
| SC-L9-03 | 项目添加素材复选列表 | 项目详情→添加已有素材，素材数>100 | 整行点击、Space、跨筛选选择、已添加项点击 | Checkbox 语义；整行可选、已添加 disabled、选满 100 后第 101 条禁用、搜索/筛选/目标路径保留 | A/PRD.md:9；A/DEV.md:13 | `frontend/src/features/assets/projects/ProjectAssetPicker.vue`；docs/architecture/frontend.md:61【码】 | 用例存在未运行（`ProjectAssetSelection.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_项目添加素材复选列表 | 2 张截图缺失 |
| SC-L9-04 | 素材导入三处复选控件 | 导入页，已选校准主帧/并行导入/目标位置 | 逐项切换并提交 | 三处为 Checkbox，提交中显式禁用，位置选择与主帧规则不变 | A/PRD.md:11；A/DEV.md:15,17 | `frontend/src/features/assets/ImportAssets.vue`；docs/architecture/frontend.md:49【码】 | 无同名用例；`Library.test.ts` 存在（未运行） | 无 | active-需用户界面验收 | refactor | 2026-11-27_素材导入三处复选控件 | 2 张截图缺失 |
| SC-L9-05 | Siril 比较面板参数控件 | 真实宿主含图像结果节点，打开比较面板 | 修改数值/布尔参数并收录结果 | Input/Switch/Button 承载；参数边界、单色禁用、画布事务不变 | A/DEV.md:19；A/TEST.md:19-21 | `extension/siril/frontend/SirilNodes.tsx`（1255 行）；docs/architecture/frontend.md:65【码】 | 用例存在未运行（`ScientificNodes.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_Siril比较面板参数控件 | 2 张截图缺失 |
| SC-L9-06 | 绘图节点工具栏控件替换 | 绘图节点存在（已不具备） | 使用画笔、清除、色块、笔刷滑块 | 原预期：Button + 色块 + 带标签原生 range | A/DEV.md:21；A/PRD.md 无独立条目 | **实现已移除**：`frontend/src` 无 `features/drawing/`、`grep type="range"` 0 命中【码】 | 已删除（`DrawingApp` 用例不存在） | 有（放弃） | abandoned | refactor | 2026-11-27_绘图节点工具栏设计系统替换 | 2 张截图缺失 |
| SC-L9-07 | 来源节点异步素材控件 | 画布含文件/文件夹来源节点 | 打开下拉、选择/输入路径、触发缺失与重试 | 项目单选适配 + 设计系统 Input/Button；异步查询、缺失占位、双入口保留；长名截断且箭头可见 | A/DEV.md:23；A/TEST.md:25-27,31 | `frontend/src/features/nodes/sources/fitsSource.tsx`；docs/architecture/frontend.md:64【码】 | 用例存在未运行（`SourceSync.test.ts`、`SourceLabels.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_来源节点异步素材控件 | 4 张截图缺失 |
| SC-L9-08 | 来源节点异步名不残留旧值 | 已选来源先用缺失占位，异步选项后到 | 观察触发器文字并保留焦点 | 显示新名称而非 Reka SelectValue 缓存的旧文字；不重建触发器 | A/DEV.md:63（R8 后续修复） | `frontend/src/vendor/comfyui/README.md:7`（响应式渲染已选项）；`single-select/SingleSelect.vue`【码】 | 用例存在未运行（`SourceSync.test.ts`） | 无 | active-未验证 | bugfix | 2026-11-27_来源节点异步名称不残留旧值 | 无 |
| SC-L9-09 | 直传恢复动作按钮 | 存在已暂停/失败的直传任务 | 重新选择、重试、取消、返回、补绑 | 设计系统 Button；待处理/失败列表用统一折叠控件；重选与恢复语义保留，长名不溢出 | A/DEV.md:25；A/TEST.md:29 | `frontend/src/features/assets/DirectImportProgress.vue`；docs/architecture/frontend.md:42【码】 | 用例存在未运行（`DirectImportRecovery.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_直传恢复动作按钮 | 2 张截图缺失 |
| SC-L9-10 | 素材重定位与校准主帧 | 素材外部引用离线/子帧组含校准候选 | 输入新路径；选择/移除/补绑校准主帧 | Input+Button；差异与未知参数说明、请求与错误状态、保存规则保留 | A/DEV.md:27；A/TEST.md:33-35,81 | `frontend/src/features/assets/CatalogDetails.vue`；docs/architecture/frontend.md:46【码】 | 用例存在未运行（`AssetsLibrary.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_素材重定位与校准主帧 | 4 张截图缺失 |
| SC-L9-11 | 设备列表空态与分页刷新 | 设备列表无匹配查询/多页 | 输入无匹配查询、点重置、加载更多、点刷新 | 次要 Button；空态重置清空输入，分页与刷新失败状态可见 | A/DEV.md:29；A/TEST.md:37 | `frontend/src/features/equipment/pages/EquipmentPage.tsx`；docs/architecture/frontend.md:38【码】 | 无同名用例；`Library.test.ts` 存在（未运行） | 无 | active-需用户界面验收 | refactor | 2026-11-27_设备列表空态与分页刷新 | 1 张截图缺失 |
| SC-L9-12 | 节点预览操作按钮 | 画布含 AstroPhoto 预览节点 | 展开、比较、刷新、重置 | 设计系统 Button，自绘外观覆盖已清除，图标与业务状态保留 | A/DEV.md:31；A/TEST.md:39 | `frontend/src/features/nodes/preview/NodePreview.tsx`；docs/architecture/frontend.md:68【码】 | 用例存在未运行（`NodePreviewCancel.test.ts`、`CommonNodePreview.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_节点预览操作按钮 | 1 张截图缺失 |
| SC-L9-13 | 导入流程按钮与移除图标 | 导入页含已选文件、可翻页、可添加节点 | 继续、选源、分页、返回、单文件移除、清除筛选、加载更多、节点详情添加 | Button + 宿主 Lucide x；导入类型卡与树行保留专属语义 | A/DEV.md:33；A/TEST.md:41,87 | `ImportAssets.vue`；`DirectImportProgress.vue`；docs/architecture/frontend.md:40【码】 | 用例存在未运行（`DirectTransfer.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_导入流程按钮与移除图标 | 1 张截图缺失 |
| SC-L9-14 | 素材筛选浮层按钮 | 素材页打开筛选浮层 | 选择/取消选项、清除筛选、Escape | Button；分组、计数、aria-pressed、持续选择、防穿透保留；选中 primary/未选 secondary | A/DEV.md:35；A/TEST.md:43 | `frontend/src/features/assets/AssetFilterPopover.vue`；docs/architecture/frontend.md:35【码】 | 无同名用例；`Library.test.ts` 存在（未运行） | 无 | active-需用户界面验收 | refactor | 2026-11-27_素材筛选浮层按钮 | 2 张截图缺失 |
| SC-L9-15 | Siril 命令用法折叠 | Siril 节点已上屏 | Enter 展开命令用法并移开焦点 | 统一线条箭头 DetailAccordion，命令文本与前置条件保留 | A/DEV.md:37；A/TEST.md:45,69 | `frontend/src/shared/DetailAccordion.tsx:2-15`【码】 | 用例存在未运行（`ScientificNodes.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_Siril命令用法折叠 | 2 张截图缺失 |
| SC-L9-16 | 存储位置编辑浮层 | 设置→存储，存在可用位置 | 打开编辑、保存中外部点击/Escape、部分保存重试、删除 | PopoverContent + Reka；保存中阻止关闭、成功关闭、部分保存刷新、受限高度内滚动 | A/DEV.md:39；A/TEST.md:47,83 | `frontend/src/features/storage/StoragePage.vue`；docs/architecture/frontend.md:55【码】 | 用例存在未运行（`StorageSettings.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_存储位置编辑浮层 | 3 张截图缺失 |
| SC-L9-17 | 目录浏览路径导航按钮 | 存储位置或素材来源的目录弹窗 | 逐级进入目录、长目录名、待加载 | Button 导航；超长单段名换行且无横向溢出，路径层级与禁用保留 | A/DEV.md:41；A/TEST.md:49,67 | `frontend/src/features/assets/SourceBrowser.vue`；`StoragePage.vue`；docs/architecture/frontend.md:59【码】 | 用例存在未运行（`StorageSettings.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_目录浏览路径导航按钮 | 2 张截图缺失 |
| SC-L9-18 | 图像比较工具栏按钮 | 画布含可比较图像 | 切换模式、缩放、刷新、重置、关闭 | Button；关闭经 asChild 保留原生引用与初始焦点，比较本体与非模态生命周期不变 | A/DEV.md:43；A/TEST.md:51,55,91 | `frontend/src/features/nodes/preview/Inspector.tsx:189`（原生 dialog）【码】 | 用例存在未运行（`CanvasReview.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_图像比较工具栏按钮 | 2 张截图缺失 |
| SC-L9-19 | 子帧分页与关联组合入口 | 项目含多页子帧；设备详情含关联组合 | 点加载更多；查看长组合名入口 | Button；出现第二页、长名换行且无横向溢出 | A/DEV.md:45；A/TEST.md:71,87 | `frontend/src/features/assets/CatalogProjects.vue`；`EquipmentPage.tsx`；docs/architecture/frontend.md:38【码】 | 用例存在未运行（`ProjectSubframes.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_子帧分页与关联组合入口 | 2 张截图缺失 |
| SC-L9-20 | 节点树书签按钮与图标 | 节点目录→分类行 | 悬停/聚焦、点击收藏/取消、详情返回 | Button + 宿主 pi-bookmark/pi-bookmark-fill；按下态、持久化、失败处理、焦点恢复保留 | A/DEV.md:57；A/TEST.md:57,87 | `frontend/src/features/nodes/NodeTree.tsx:3-4`；docs/architecture/frontend.md:70【码】 | 用例存在未运行（`NodeCatalog.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_节点树书签按钮与图标 | 2 张截图缺失 |
| SC-L9-21 | 存储状态徽章 | 设置→存储含在线/离线/完成位置 | 查看首选与状态徽章 | Badge square/secondary；圆点与状态文字保留，自绘徽章样式已删除 | A/DEV.md:59；A/TEST.md:59 | `StoragePage.vue`；docs/architecture/frontend.md:54【码】 | 用例存在未运行（`StorageSettings.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_存储状态徽章 | 1 张截图缺失 |
| SC-L9-22 | 比较面板分隔器与窄屏 | 比较面板含图像 | 拖动、Home/End、方向键；窗口宽→窄→宽 | SplitterGroup/Panel/ResizeHandle（keyboardResizeBy=3）；40–80%、15–75% 边界与 58% 断点、比例恢复、无横向溢出 | A/DEV.md:61；A/TEST.md:61 | `Inspector.tsx:219,383,386,393`【码】 | 用例存在未运行（`InspectorLayout.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_比较面板分隔器与窄屏 | 1 张截图缺失 |
| SC-L9-23 | 统一折叠控件接入 | 素材筛选/恢复列表/设备/Siril 折叠区 | Enter 展开、折叠后保留筛选 | DetailAccordion 用 Reka Collapsible 管 ARIA，unmountOnHide=false 保留内容状态，默认态/箭头/计数不变 | A/DEV.md:65；A/TEST.md:65 | `frontend/src/shared/DetailAccordion.tsx:6-15`【码】 | 无专用用例 | 无 | active-需用户界面验收 | refactor | 2026-11-27_统一折叠控件接入 | 无 |
| SC-L9-24 | 主题语义变量映射 | 真实宿主浅/暗主题 | 打开各 AstroPhoto 界面 | 作用域变量映射到 background/foreground/secondary/border/ring，无旧别名优先级与历史回退 | A/DEV.md:67；DESIGN_SYSTEM.md:59-76 | `frontend/src/styles/theme.css:2-7`；docs/architecture/frontend.md:83-90【码】 | 无专用用例 | 无 | active-需用户界面验收 | refactor | 2026-11-27_主题语义变量映射 | 无 |
| SC-L9-25 | 存储重排手柄 | 设置→存储含多位置 | 拖动排序、方向键排序 | Button asChild + 宿主 grip-vertical；原生 draggable、方向键、无障碍名称保留 | A/DEV.md:69；A/TEST.md:75 | `StoragePage.vue`；docs/architecture/frontend.md:56【码】 | 用例存在未运行（`StorageSettings.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_存储重排手柄 | 1 张截图缺失 |
| SC-L9-26 | 比较帮助提示 | 比较面板标题与参数旁 | 键盘聚焦帮助图标 | Tooltip/Trigger/Content + Lucide info；portal 层级在面板之上，键盘可达、说明文字保留 | A/DEV.md:71；A/TEST.md:77 | `Inspector.tsx`（Tooltip 引入）；docs/architecture/frontend.md:67【码】 | 无专用用例 | 无 | active-需用户界面验收 | refactor | 2026-11-27_比较帮助提示 | 2 张截图缺失 |
| SC-L9-27 | 软件图标与子帧组链接 | 软件列表；素材详情所属子帧组 | 查看两处入口 | 软件用宿主 app-window 图标替代占位字符；所属组为 link Button 且长名换行 | A/DEV.md:73；A/TEST.md:79 | `SoftwarePage.tsx`；`CatalogDetails.vue`【码】 | 用例存在未运行（`SirilSettings.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-27_软件图标与子帧组链接 | 1 张截图缺失 |
| SC-L9-28 | 页面错误容器改用设计系统消息 | 直传/存储/设备页出现错误 | 触发错误并查看容器 | 原预期：设计系统 Message severity=error，保留错误码/详情/重试/role=alert | A/DEV.md:77；A/TEST.md:89 | **已被取代**：页面级错误改走宿主通知（`frontend/src/shared/IssueNotice.ts:1-27`、`host/notify.ts:6-12`；docs/architecture/frontend.md:41）【码】 | 原用例 `ErrorBoundaries.test.ts` 已改断言（未运行） | 有（C/PRD.md:46-52，2026-12-05 R5） | abandoned | refactor | 2026-11-27_页面错误容器改用设计系统消息 | 2 张截图缺失 |
| SC-L9-29 | 节点目录改用设计系统树 | 侧栏节点页 | 分类展开/收起、方向键、搜索、收藏、详情返回、从节点主体拖到画布 | Tree/TreeItem 按分类路径与书签路径标识；收藏请求后仅在焦点丢失时恢复，删除收藏行返回搜索 | A/PRD.md:15；A/DEV.md:79；A/TEST.md:93 | `NodeTree.tsx:3-4`；docs/architecture/frontend.md:70【码】 | 用例存在未运行（`NodeCatalog.test.ts`、`SidebarNavigation.test.ts`） | 无 | active-需用户界面验收 | refactor | 2026-11-28_节点目录改用设计系统树 | 无 |
| SC-L9-30 | 项目树行保留自研行交互 | 项目树含文件夹/素材/子帧 | 双击进入、右键菜单、拖放、行内编辑、子帧异步分页 | 仍为自有行实现（非设计系统 TreeItem），上述交互与焦点恢复全部可用 | A/DEV.md:49,55 | `CatalogProjects.vue`（599 行）；`ProjectAssetPicker.vue`【码】 | 用例存在未运行（`ProjectEditing.test.ts`、`Library.test.ts`） | 无 | active-未验证 | refactor | 2026-11-27_项目树行保留自研行交互 | 无 |
| SC-L9-31 | 单选适配保留单项禁用 | 设备/素材表单含历史值缺失的选项 | 打开单选、查看不可用项与空值 | 使用 vendor/Frontend 1.59.1 适配版；单选项 disabled、历史缺失显示、空值语义保留 | A/DEV.md:6,51；DESIGN_SYSTEM.md:54 | `frontend/src/shared/ComfySingleSelect.tsx:1-8`；`vendor/comfyui/README.md:1-7`；docs/architecture/frontend.md:72【码】 | 无专用用例 | 无 | active-未验证 | refactor | 2026-11-27_单选适配保留单项禁用 | 无 |
| SC-L9-32 | 带标签原生滑块不替换 | 绘图节点笔刷滑块（已不存在） | 方向键调整、观察可访问名称 | 原预期：保留带 label 的原生 range，因设计系统 Slider 无 thumb 插槽 | A/DEV.md:75 | **无消费者**：`grep 'type="range"'` 于 `frontend/src`、`extension` 均 0 命中【码】 | 无 | 有（同 SC-L9-06 放弃） | abandoned | refactor | 2026-11-27_带标签原生滑块不替换 | 无 |
| SC-L9-33 | 删除单选适配未用搜索分支 | vendor 适配目录 | 核对 `searchable` 调用面后删除 `SearchableSingleSelect.vue`、`useSelectSearch.ts` | 无调用方传 `searchable`；删除后 typecheck/lint/用例仍通过 | C/DEV.md:73,102；fe-log 决策 22 | **未删除**：`vendor/comfyui/single-select/SearchableSingleSelect.vue`、`SingleSelect.vue:3,144`、`types.ts:7-8` 仍在【码】 | 未运行 | 无 | active-未实现 | refactor | 2026-12-05_删除单选适配未用搜索分支 | 无 |
| SC-L9-34 | 导入模式单选无现行载体 | 存储页 | 查看是否有导入模式选择 | 原预期：RadioGroup 承载导入模式；现行页为工作区 + 容量配额 | DESIGN_SYSTEM.md:33 | `StoragePage.vue`（438 行）无 RadioGroup；`grep RadioGroup` 仅命中 `SearchOptions.tsx:5,38` 与 `storage.css:1` 注释【码】 | 未运行 | 无 | active-待决定候选 | feature | 2026-11-27_导入模式单选无现行载体 | 无 |
| SC-L9-35 | 视觉验收证据格式写入长期文档 | 无（文档规范） | 在 `docs/development/testing.md` 增补视觉/宿主验收格式 | 记录「typecheck/build/组件测试数 + 真实隔离宿主 + 主题×语言×画布×缩放 + 截图名 + 模拟/真实区分」 | A/TEST.md:3-91；report-02-a8 A-01 | `docs/development/testing.md` 仅有宿主验证一句，无该格式【码】 | 未运行 | 无 | active-未实现 | feature | 2026-11-27_视觉验收证据格式写入长期文档 | 无 |
| SC-L9-36 | 开库失败只通知一次 | 宿主打开侧栏，后端开库失败 | 观察通知；等待自动重试再次失败 | 同一错误签名只弹一次，常驻至关闭或恢复；不重复 | C/PRD.md:11-17（R1）；C/TEST.md:26,54 | `frontend/src/features/storage/useStorageLifecycle.ts:61-79`（`signature === notifiedFailure`、`duration: Infinity`）【码】；docs/domains/storage.md:17 | 用例存在未运行（`StorageLifecycle.test.ts`） | 无 | active-未验证 | refactor | 2026-12-05_开库失败只通知一次 | 无 |
| SC-L9-37 | 侧栏保留开库错误详情 | 开库失败，`waiting_user` | 查看侧栏与设置→存储 | 原预期：侧栏继续显示错误详情、诊断信息和处理入口 | C/PRD.md:15（R1 第二条） | **不满足**：资产页仅显示 `storageLifecycle.assetsUnavailable` 文案（`Sidebar.tsx:186-188`）；设置→存储只有 CompatibilitySection + 生命周期面板 + StoragePage（`SettingsPage.tsx:118-123`）；详情只在宿主通知的详情对话框【码】 | 用例存在未运行（`SidebarNavigation.test.ts`） | 无 | active-失败 | feature | 2026-12-05_侧栏保留开库错误详情 | 无 |
| SC-L9-38 | 就绪后低频检查并即时刷新 | 生命周期 `ready` | 保持页面可见；重新显示页面；用户点刷新 | 10s 低频；恢复可见或用户操作立即刷新；不漏关闭/恢复等变化 | C/PRD.md:19-23（R2）；C/TEST.md:27 | `useStorageLifecycle.ts:23,41`（READY_MS）、`:334-386`（可见性/`pagehide`/`pageshow`）【码】 | 用例存在未运行（`StorageLifecycle.test.ts`） | 无 | active-未验证 | refactor | 2026-12-05_就绪后低频检查并即时刷新 | 无 |
| SC-L9-39 | 等待用户处理低频检查 | `waiting_user` | 用户操作或其他页面完成恢复后回到本页 | 10s 低频；操作或可见恢复立即刷新并反映外部恢复 | C/PRD.md:25-29（R3）；C/TEST.md:28 | `useStorageLifecycle.ts:22,39`（WAITING_USER_MS 10000）【码】 | 用例存在未运行（`StorageLifecycle.test.ts`） | 无 | active-未验证 | refactor | 2026-12-05_等待用户处理低频检查 | 无 |
| SC-L9-40 | 页面隐藏暂停轮询 | 标签页隐藏/`pagehide` | 隐藏、恢复、侧栏卸载重挂 | 生命周期与 MCP 状态暂停并恢复时立即同步；任务回执与画布连接语义不变 | C/PRD.md:31-35（R4）；C/TEST.md:29 | `useStorageLifecycle.ts:379-386`；`McpIndicator.tsx:55-67`；`taskState.ts:143-144`、`canvasBridge.ts:243-250`（仅 pagehide/pageshow）【码】 | 用例存在未运行（`StorageLifecycle.test.ts`、`McpIndicator.test.ts`） | 无 | active-未验证 | refactor | 2026-12-05_页面隐藏暂停轮询 | 无 |
| SC-L9-41 | 通知标题描述与时长 | 页面级错误/警告、任务完成 | 触发并观察通知与详情 | 标题说明结果、描述说明原因或下一步；成功 4s、警告 8s、需处理常驻；业务去重保留 | C/PRD.md:37-44（R5）；C/TEST.md:30,55 | `host/notify.ts:6-12`；`shared/IssueNotice.ts:19-27`；docs/architecture/frontend.md:17,41【码】 | 用例存在未运行（`Notify.test.ts`、`IssueNoticeSharing.test.ts`、`TaskPanel.test.ts`） | 无 | active-未验证 | refactor | 2026-12-05_通知标题描述与时长 | 无 |
| SC-L9-42 | 宿主图标替换 | 各界面含自绘图标 | 逐处查看图标与可访问名称 | 有合适公开图标的换宿主 Lucide；无替代的保留；语义与可访问名称不变 | C/PRD.md:46-48（R6）；C/DEV.md:10（部分实现） | `DisclosureChevron.tsx`、`NodeTree.tsx`、`StoragePage.vue`、`ProjectAssetPicker.vue`；`Inspector.tsx:234` 比较模式图标为保留项【码】 | 无专用用例 | 无 | active-需用户界面验收 | refactor | 2026-12-05_宿主图标替换 | 无 |
| SC-L9-43 | 设计系统控件迁移 | 各界面 | 逐处核对按钮/输入等控件 | 控件迁移后焦点、禁用、键盘、主题与可访问性不退化 | C/PRD.md:49-52（R7）；C/DEV.md:10 | 见 SC-L9-01…31 的逐界面证据；`docs/architecture/frontend.md:27-73`【码】 | 无专用用例 | 无 | active-需用户界面验收 | refactor | 2026-12-05_设计系统控件迁移 | 无 |
| SC-L9-44 | 数据库恢复入口位置 | `waiting_user` 且后端 `database_recovery_available` | 观察失败提示与相邻入口并点击 | **PRD**：入口直接在开库失败提示附近；仅适用错误/恢复场景出现 | C/PRD.md:54-58（R8）；C/DEV.md:11；C/TEST.md:33,55 | 现实现仅在通知详情对话框：`useStorageLifecycle.ts:75`、`:216-240`（`selectDatabase` 全仓仅此命中）【码】；docs/architecture/frontend.md:11、docs/domains/storage.md:17 已按对话框写法同步 | 用例存在未运行（`StorageLifecycle.test.ts:157-186` 断言 `database_recovery_available` 分支） | 无 | active-待决定候选 | refactor | 2026-12-05_数据库恢复入口位置 | 无 |
| SC-L9-45 | 前端目录归属与宿主边界 | 源码树 | 检查 `frontend/src` 分层与 import 方向 | `host/` 无业务页面；业务在各 feature；跨 feature 组件在 `shared/`；无 Pinia | C/DEV.md:24-57；C/TEST.md:34 | `frontend/src/{api,bundles,features/{assets,diagnostics,equipment,nodes,sidebar,storage,tasks},host,i18n,shared,styles,vendor}`；`package.json` 无 pinia/vuex【码】 | 用例存在未运行（`BundleBoundary.test.ts`） | 无 | active-未验证 | refactor | 2026-12-05_前端目录归属与宿主边界 | 无 |
| SC-L9-46 | 存储生命周期单一所有者 | 侧栏加载 | 观察生命周期状态与请求来源 | `useStorageLifecycle` 独占状态/调度/通知；`Sidebar` 只消费 `phase`；面板由设置页挂载 | C/DEV.md:8；C/TEST.md:54 | `Sidebar.tsx:12,29,87`；`useStorageLifecycle.ts`（403 行）；`SettingsPage.tsx:119`【码】 | 用例存在未运行（`StorageLifecycle.test.ts`、`SidebarNavigation.test.ts`） | 无 | active-未验证 | refactor | 2026-12-05_存储生命周期单一所有者 | 无 |
| SC-L9-47 | 通知统一出口与业务去重 | 任意通知调用点 | 触发同类通知多次 | 全部经 `notifyHost(kind,title,options)` 返回 `ToastId`；任务 `seen`/`notifications` 去重保留 | C/DEV.md:90,95-96 | `host/notify.ts:6-16`；`features/tasks/taskState.ts:118-135`【码】 | 用例存在未运行（`Notify.test.ts`、`TaskPanel.test.ts`） | 无 | active-未验证 | refactor | 2026-12-05_通知统一出口与业务去重 | 无 |
| SC-L9-48 | 移除无产出 Tailwind 管线 | 前端构建 | 构建并检查依赖与产物 CSS | 无 `tailwindcss`/`@tailwindcss/vite`；项目作用域样式保留；单 JS/CSS 产物 | C/DEV.md:98；C/TEST.md:53 | `frontend/package.json`（仅余运行期 `tailwind-merge`）；`frontend/src/styles/` 仅 `theme.css`、`fits-source.css`、`load.ts`【码】 | 未运行（`check-build.mjs`） | 无 | active-未验证 | refactor | 2026-12-05_移除无产出Tailwind管线 | 无 |
| SC-L9-49 | 前端验证基线三处失败修复 | 2026-12-05 基线：339 通过 / 4 失败 | 复跑 Vitest、`check:build`、`check:proxy` | `BundleBoundary` 断言 5 个扩展、`Localization` 合并 `mcp.json`、`check:proxy` 用集合断言 | C/DEV.md:7,15-22；C/TEST.md:5-19,25 | `frontend/scripts/check-proxy.mjs:42-43`（5 个扩展：ScientificNodes/DeclaredPreviews/Sidebar/Siril/NodeErrors）；`frontend/src/main.ts:16-29`【码】 | 用例存在未运行（`BundleBoundary.test.ts`、`Localization.test.ts`） | 无 | active-未验证 | bugfix | 2026-12-05_前端验证基线三处失败修复 | 无 |
| SC-L9-50 | 数据目录搬迁前端界面 | 设置→存储，隔离数据根 | 预检、确认、开始、失败/中断、选择器不可用 | 源/目标与复制量、阻断任务、阶段与旧副本、pickerUnavailable 手动表单均可见 | C/DEV.md:13,129；C/TEST.md:37,56-57 | `frontend/src/features/storage/DataRootSection.vue`；`SettingsPage.tsx:122`；`useStorageLifecycle.ts:28-30,83-105`【码】 | 用例存在未运行（`DataRootRelocation.test.ts`、`StorageLifecyclePanel.test.ts`） | 无 | active-需用户界面验收 | feature | 2026-12-05_数据目录搬迁前端界面 | 无 |
| SC-L9-51 | 前端契约结构校验 | 后端返回畸形/合法响应 | 注入畸形 `AstroStatus`、`relocation`、MCP、volumes | 畸形统一 `schema` 错误，合法响应不误报；不放宽既有错误差异 | C/DEV.md:129；C/TEST.md:36 | `frontend/src/api/status.ts`；`features/nodes/preview/settings.ts`（schema 错误路径）【码】 | 无同名用例；`Compatibility.test.ts` 存在（未运行） | 无 | active-未验证 | refactor | 2026-12-05_前端契约结构校验 | 无 |
| SC-L9-52 | 项目与存储页组件拆分 | 源码 | 核对拆分边界与行为不变 | `CatalogProjects` → 树/编辑器/选择器；`StoragePage` → 位置列表/编辑/移除/目录浏览；行为与 emit 契约不变 | C/DEV.md:69,121-123；C/TEST.md:35 | `CatalogProjects.vue`、`projects/ProjectAssetPicker.vue`、`StoragePage.vue`（438 行）【码】 | 用例存在未运行（`ProjectEditing.test.ts`、`StorageSettings.test.ts`） | 无 | active-未验证 | refactor | 2026-12-05_项目与存储页组件拆分 | 无 |
| SC-L9-53 | 暂缓拆分项继续落地 | 源码 | 拆分 `ImportAssets`、`SirilNodes`、`StoragePage` 位置/编辑/目录浏览、项目树 | 拆分后行为不变且单文件职责收敛 | C/DEV.md:69-73,132-137 | **仍未拆**：`ImportAssets.vue` 533 行、`SirilNodes.tsx` 1255 行、`StoragePage.vue` 438 行；项目树仅拆出 `ProjectAssetPicker.vue`【码】 | 用例存在未运行 | 无 | active-未实现 | refactor | 2026-12-05_暂缓拆分项继续落地 | 无 |

---

## 2. 逐源文件处置

| 源文件 | 行数 | 通读 | 承载场景 | 处置（迁入场景/合并/无场景仅台账/建议删除） | 依据 |
| --- | --- | --- | --- | --- | --- |
| `A/PRD.md` | 15 | 全文 | SC-01～06、29 | 迁入后**可删**：R1–R5/R29 已被逐场景承接；`:6`「其他界面尚未提出完整方案」是 2026-11-27 临时状态，已被 R6–R28 取代 | 【码】逐条比对；残差 0 |
| `A/DEV.md` | 83 | 全文 | SC-01～35 的实现依据与判据 | 迁入后**可删，但先补** 4 处残差：①`:47-53` 范围核对与保留清单（SC-30/31/34 的依据）；②`:63` R8 后续修复（SC-08）；③`:39` R16 浮层限高复现过程（SC-16）；④逐 R 上游参照（`NodeOutputsExportDialog`、`Mask Editor`、`NodeLibrarySidebarTab`、`WidgetImageCompare`）→ 落 `docs/architecture/frontend.md` 或 SC-35 | 【码】`fe-log` 对①～③仅摘要，④全文未承接 |
| `A/TEST.md` | 93 | 全文 | 各 SC 的历史验证与 45 个截图名 | **不得直接删**：45 张截图全部缺失，本文件是这些断言唯一文字记录。处置：将其逐 R「已验/待验」台账抄入各场景 log 的「历史证据」并注明原路径，再将本文件作为文本证据留在原处或随场景 evidence 保存；删除前须确认抄录完毕 | 【码】`.artifact/frontend-preview/`、`frontend-audit/` 均不存在；45 名 45 缺 |
| `A/assets/DESIGN_SYSTEM.md` | 89 | 全文 | 组件复用表（SC-01～31 的规范依据）+ 2 行残差 | **可删，先处置 2 行**：`:33` 导入模式（→SC-34）、`:47` 绘图工具栏（→SC-06/32）。组件表 46 行中 44 行同名承载于 `docs/architecture/frontend.md:29-73`；主题表 6 行、布局/交互、视觉验收段均同义承接于 `:77-113` | 【码】脚本按行首标签比对：`frontend.md` 46 行 / 本文件 46 行 / 同名 44 / 各独有 2 |
| `C/PRD.md` | 85 | 全文 | SC-36～44（R1–R8）、§5.1 的 11 条不变式、§5.2 约束 | 迁入后**可删，但先补** 11 条不变式逐条原文（现仅 `fe-log` 摘要；`docs/architecture/frontend.md` 无等价条目）。建议并入 `docs/architecture/frontend.md`「宿主与状态边界」或各覆盖场景的当前需求 | 【码】`:62-72` 11 条、`:76-80` 5 条约束；docs 中无同名条目 |
| `C/DEV.md` | 156 | 全文 | SC-45～53、基线（SC-49） | 迁入后**可删，但先补** 4 处残差：①`:15-22` 基线失败明细（3 例 + 1 例 + 4→5 扩展）；②`:58-108` 文件级清单的「调用方/测试」两列；③`:138-146` 风险与协调（`SirilNodes` 钩子顺序、不并行 Vite build、后端并行边界）；④`:31-33,69-73` 3 个规划项（`shared/usePageVisibility`、`StatusPopover`、`ErrorNotice`）的原始位置 | 【码】`fe-log` 决策 17–26 只承接结论 |
| `C/TEST.md` | 75 | 全文 | 各 B 场景历史验证 | **暂留**：历史计数（339/4、349、350、376、275、245、106）、逐场景「入口/结果」表、`test_restore_detects_sidecar_added_during_final_directory_scan` 失败的原始记录均在 `C/REVIEW.md:19` 与本文，`fe-log` 只写「245/350/376/106 项等」。抄录台账后删 | 【码】`fe-log:22` 仅摘要 |
| `C/REVIEW.md` | 21 | 全文 | SC-44（#3、#6）、SC-42/43（#7） | 迁入后**可删**：6 条已修发现已进对应场景；`#7` 用户预览并入 SC-42/43/50；`#8` 非本轮失败属存储 lane（`archive/2026-12-05-01-standardization/DEV.md:99` 有等价记录） | 【码】8 条逐条映射完毕 |
| `fe-log`（completed 合并日志） | 186 | 全文 | 全部 SC（它是本轮被拆分的对象）+ 26 条决策表 | **被本轮场景集合取代后归档/删除**：其 S-A1/S-A2/S-B1…S-B7 九节逐条对应本报告 SC（见 §5.4 映射）；26 条决策表中的 25 条已落到 docs 或代码，1 条（#15 Message）已被取代 | 【码】`fe-log:99-135` 九节；§5.4 给出逐条映射 |

**源路径缩写**：`A/` = `.agents/features/archive/2026-11-27-02-frontend-host-alignment/`；`C/` = `.agents/features/archive/2026-12-05-06-frontend-architecture/`；`fe-log` = `.agents/features/archive/completed/refactor/2026-11-27_前端宿主对齐与分层/log.md`。

---

## 3. 逐附件处置

### 3.1 源目录内附件

| 附件 | 类型/大小 | 内容摘要 | 所属场景 | 去向 | 依据 |
| --- | --- | --- | --- | --- | --- |
| `A/assets/DESIGN_SYSTEM.md` | Markdown 89 行 / 14,425 B | 本地基线、46 行组件复用表、主题变量表、布局交互文案、视觉验收 | SC-01～31（规范依据）、SC-34、SC-06 | 有效内容已由 `docs/architecture/frontend.md` 承接；仅 `:33`、`:47` 两行需先落入 SC-34 / SC-06 后删除 | 【码】行级比对 |
| `A/`、`C/` 内二进制附件 | **0 个** | — | — | 无可丢失的不可再生二进制证据 | 【码】`find` 全量清点 |
| `A/TEST.md` 引用的截图 | 45 个文件名（PNG） | 2026-11-27～11-29 真实宿主渲染证据 | SC-01～29 | **不迁移**：实体全部不存在（§3.2）。仅在对应场景 log 记「截图名 + 缺失事实」，不得写成已迁移或已验收 | 【码】45/45 缺失 |

### 3.2 截图缺失清单（45 个，实测 45/45 不存在）

来源均为 `A/TEST.md`。核对命令：对每个文件名在仓库内 `find`（排除 `node_modules`），结果 0 命中；`.artifact/` 存在但**无 `frontend-preview/` 子目录**（仅有 4 个 mcp 相关工作文件），`frontend-audit/` 目录不存在；`.gitignore:125` 忽略 `/.artifact/`。

| # | 文件名 | TEST.md 行 | 归属场景 | 状态 |
| --- | --- | --- | --- | --- |
| 1 | `siril-switch-review.png` | 4 | SC-01 | 缺失 |
| 2 | `siril-form-review.png` | 4 | SC-01 | 缺失 |
| 3 | `siril-switch-light-en.png` | 7,9,79 | SC-01/02/27 | 缺失 |
| 4 | `siril-form-light-en.png` | 7 | SC-01 | 缺失 |
| 5 | `project-picker-light.png` | 11 | SC-03 | 缺失 |
| 6 | `project-picker-dark-zh.png` | 13 | SC-03 | 缺失 |
| 7 | `import-checkbox-light.png` | 15 | SC-04 | 缺失 |
| 8 | `import-checkbox-dark-zh.png` | 15 | SC-04 | 缺失 |
| 9 | `inspector-light-en.png` | 19 | SC-05 | 缺失 |
| 10 | `inspector-dark-zh.png` | 19 | SC-05 | 缺失 |
| 11 | `drawing-light-en.png` | 23 | SC-06 | 缺失 |
| 12 | `drawing-dark-zh.png` | 23 | SC-06 | 缺失 |
| 13 | `source-light-en.png` | 25 | SC-07 | 缺失 |
| 14 | `source-dark-zh.png` | 25 | SC-07 | 缺失 |
| 15 | `source-folder-nodes2.png` | 27 | SC-07 | 缺失 |
| 16 | `source-missing.png` | 31 | SC-07 | 缺失 |
| 17 | `recovery-light-en.png` | 29 | SC-09 | 缺失 |
| 18 | `recovery-dark-zh.png` | 29 | SC-09 | 缺失 |
| 19 | `relocate-light-en.png` | 35 | SC-10 | 缺失 |
| 20 | `relocate-dark-zh.png` | 35 | SC-10 | 缺失 |
| 21 | `calibration-light.png` | 81 | SC-10 | 缺失 |
| 22 | `calibration-dark-zh.png` | 81 | SC-10 | 缺失 |
| 23 | `equipment-search-light.png` | 37 | SC-11 | 缺失 |
| 24 | `node-preview-classic.png` | 39,45 | SC-12/15 | 缺失 |
| 25 | `import-files-light.png` | 41 | SC-13 | 缺失 |
| 26 | `filter-light.png` | 43 | SC-14 | 缺失 |
| 27 | `filter-dark-zh.png` | 43 | SC-14 | 缺失 |
| 28 | `node-preview-dark-zh.png` | 69 | SC-15 | 缺失 |
| 29 | `storage-popover-light.png` | 47 | SC-16 | 缺失 |
| 30 | `storage-popover-dark-zh.png` | 47 | SC-16 | 缺失 |
| 31 | `storage-popover-narrow.png` | 47 | SC-16 | 缺失 |
| 32 | `storage-directory-light.png` | 49 | SC-17 | 缺失 |
| 33 | `source-directory-light.png` | 67 | SC-17 | 缺失 |
| 34 | `inspector-image-light.png` | 55 | SC-18 | 缺失 |
| 35 | `project-pagination-light.png` | 87 | SC-19 | 缺失 |
| 36 | `equipment-related-light.png` | 71 | SC-19 | 缺失 |
| 37 | `node-bookmark-light.png` | 57 | SC-20 | 缺失 |
| 38 | `node-bookmark-filled.png` | 57 | SC-20 | 缺失 |
| 39 | `storage-before.png` | 59,75 | SC-21/25 | 缺失 |
| 40 | `inspector-resize.png` | 61 | SC-22 | 缺失 |
| 41 | `inspector-tooltip-light.png` | 77 | SC-26 | 缺失 |
| 42 | `inspector-tooltip-dark.png` | 77 | SC-26 | 缺失 |
| 43 | `error-message-light.png` | 89 | SC-28 | 缺失 |
| 44 | `error-message-dark-zh.png` | 89 | SC-28 | 缺失 |
| 45 | `real-siril-inspector.png` | 91 | SC-18（真实 Siril 1.4.5 / 8191） | 缺失 |

- **口径更正**：派发任务书写「43/45 张」，源文件里唯一可复现的计数是 **45 个唯一文件名**（见 §3.2 表），未出现「43」这一截图计数。45 个中只有 2 个带显式目录（`:4` `.artifact/frontend-preview/`、`:91` `frontend-audit/`），其余 43 个仅有文件名——「43/45」很可能由此而来，但按文件名计数应为 45/45 缺失，本报告按 45 计。
- 45 个文件名中 4 个被多处引用（`siril-switch-light-en`、`node-preview-classic`、`storage-before` 各 2～3 处），故「引用次数」大于 45。

---

## 4. 用户决定核对

| 决定 | 来源 | 现状核对 | 结论 |
| --- | --- | --- | --- |
| 2026-11-27 批准 Siril 软件管理三控件（Switch/Button/Input），保留安装折叠箭头 | `A/PRD.md:4` | `SirilSettings.tsx`、`SoftwarePage.tsx` 使用设计系统组件；`docs/architecture/frontend.md:57` 有对应行【码】 | 一致 |
| 2026-11-27 批准 PixInsight 用 Switch，保留禁用与规划态 | `A/PRD.md:7` | 同页；docs `:57` 明写「PixInsight 的规划状态保持禁用」【码】 | 一致 |
| 2026-11-27 批准项目添加素材用 Checkbox，保留 100 项上限/整行点击/跨筛选 | `A/PRD.md:9` | `ProjectAssetPicker.vue`；docs `:61`【码】 | 一致 |
| 2026-11-27 批准导入三处复选用 Checkbox，保留任务禁用 | `A/PRD.md:11` | `ImportAssets.vue`；docs `:49`【码】 | 一致 |
| 2026-11-27 目标更新：方案决定权交回 Agent，逐项用户确认不再适用 | `A/PRD.md:13` | **与现行 `AGENTS.md`「用户可见前端改动」冲突**：现行要求「用户明确确认具体方案后才修改业务代码」【码】`AGENTS.md` 协作与授权段 | **冲突，见 §5-6** |
| 2026-11-28 批准节点目录用设计系统 Tree，保留拖放与焦点恢复 | `A/PRD.md:15` | `NodeTree.tsx:3-4` 引入 Tree/TreeItem；docs `:70`【码】 | 一致 |
| 2026-12-05 八项开库体验决定 R1–R8 | `C/PRD.md:11-58` | R1～R7 有代码与用例；**R8 入口位置与 PRD 措辞不同**（通知详情对话框）【码】 | 7 条一致、R8 待裁决 |
| 2026-12-05 用户确认「保留未完成事项并归档」 | `C/DEV.md:154-156` | 源目录与 `fe-log` 均保留未完成标注 | 一致 |
| 2026-12-06 用户确认放弃绘图板能力 | `phase-04-decisions.md:47-50` | `frontend/src` 无 `features/drawing/`、无 `type="range"`【码】 | 一致（SC-06/32 归 abandoned） |
| 2026-12-06 用户确认页面级错误/警告走宿主通知 | `C/PRD.md:46-52`（R5） | `IssueNotice.ts`、`host/notify.ts`；docs `:41`【码】 | 一致（使 SC-28 的 Message 预期失效） |

---

## 5. 冲突与未决

### 5.1 「16 条不变式」实际条数与逐条承载（含取代关系）

**条数更正**：`C/PRD.md:60-72` 实测是 **11 条**（`:62`…`:72` 各一行）。`report-04-closeout-docs-frontend.md:47,73,210` 记「16 条」，`fe-log:168` 记「20 条」，两处均不可复现；「16」恰等于 11 条 + `:76-80` 的 5 条约束，疑为把「行为与契约保护」与「约束与边界」相加。本报告按 **11 条**登记，并把 5 条约束单列（§5.2）。

| # | 不变式（原文摘要） | 行 | 现行承载 | 取代/失效 |
| --- | --- | --- | --- | --- |
| 1 | 侧栏先查生命周期→按需开库→`ready` 后加载业务内容 | 62 | `Sidebar.tsx:87,186-197`；docs/architecture/frontend.md:11【码】 | 有效 |
| 2 | 首次创建或恢复通知在用户确认前保留 | 63 | docs/domains/storage.md:17；`useStorageLifecycle.ts:108-164`【码】 | 有效 |
| 3 | 导入/迁移/失败/部分完成/暂停恢复/任务通知去重 | 64 | `taskState.ts:118-135`；docs/domains/storage.md:77,79【码】 | 有效 |
| 4 | 素材筛选、分页、批量、删除确认、直传恢复、项目树 | 65 | `AssetFilterPopover.vue`、`AssetsPanel.vue`、`DirectImportProgress.vue`、`CatalogProjects.vue`【码】 | 有效 |
| 5 | 设备字段校验、并发冲突保留输入、离开确认、会话恢复 | 66 | `equipmentFields.tsx`、`EquipmentPage.tsx`、`Sidebar.tsx:57-84`（guard）【码】 | 有效 |
| 6 | 节点目录搜索、排序、书签、键盘、悬停、拖放、添加节点 | 67 | `NodeTree.tsx`、`NodeCatalogView.tsx`、`host/nodeBookmarks.ts`【码】 | 有效 |
| 7 | 节点预览、对比、参数应用、资源释放、会话级显示设置 | 68 | `NodePreview.tsx`、`Inspector.tsx`、`preview/sessionSettings.ts`【码】 | 有效 |
| 8 | 绘图上传失败保留内容并支持重试 | 69 | **无载体**（绘图能力已删） | **失效**（用户 2026-12-06 放弃绘图板） |
| 9 | 画布/MCP 连接、命令、队列和错误回执语义 | 70 | `host/canvasBridge.ts`、`host/canvasRun.ts`、`features/sidebar/McpIndicator.tsx`【码】 | 有效 |
| 10 | 中英切换、宿主主题、代理前缀、单 JS/CSS 发行产物 | 71 | `frontend/src/i18n/**`、`styles/theme.css`、`frontend/scripts/check-proxy.mjs`、`check-build.mjs`【码】 | 有效（代理断言已改为 5 个扩展集合） |
| 11 | 设备与素材 HTTP 错误差异及 MCP 更新错误格式保持 | 72 | `frontend/src/api/**`；docs/api/http/contracts.md【码】 | 有效 |

**历史取代关系（3 条）**：(a) `A/DEV.md:77` R28「页面级错误容器用设计系统 Message」→ 被 2026-12-05 用户确认的 R5「页面级错误/警告走宿主通知」取代（`C/PRD.md:46-52`）；(b) `:69` 绘图上传不变式 → 随 2026-12-06 放弃绘图板失效；(c) `A/DEV.md:75`「Slider 不替换原生 range」判据 → 判据文本仍成立但消费者已不存在。

### 5.2 约束与边界（`C/PRD.md:76-80`，5 条）

`:76` 不一次提交同时移动大量文件并改行为（历史约束，已按阶段执行）；`:77` 不留兼容层/双轨（现行仍成立：`vendor` 适配是「设计系统缺能力」的有证据例外）；`:78` 设计系统版本以安装包与宿主公开能力为准（现行 `@comfyorg/design-system 1.2.0`）；`:79` 数据根搬迁用隔离数据根（属数据目录 lane）；`:80` **真实宿主界面由用户预览验收**——本 lane 29 条 UI 场景全部卡在这一条，仓库内无任何用户确认记录。

### 5.3 无法归属 / 需裁决残留

| # | 残留 | 事实 | 建议 |
| --- | --- | --- | --- |
| R1 | `DESIGN_SYSTEM.md:33`「导入模式 StoragePage RadioGroup」 | 无实现、无 docs 行、无移除记录；`StoragePage.vue` 现为工作区 + 容量配额【码】 | 建 SC-34（待决定）；若确认不恢复，记为「已废止」并补一句原因 |
| R2 | `DESIGN_SYSTEM.md:47`「绘图节点工具栏」 | 能力已下线，用户已放弃【用】 | 随 SC-06 进 abandoned，不必在 docs 留行 |
| R3 | `DESIGN_SYSTEM.md:83` 提及的历史截图对象 `AstroPhoto 素材源`、`Light_0003.fit`、`frontend_only` | 对应截图不存在；现 `nodes/scientific.py` 已区分文件/文件夹来源【码】 | 删除该段或改为纯文字历史说明 |
| R4 | `shared/usePageVisibility` 规划项（`C/DEV.md:31-33`） | **从未创建**；可见性逻辑内联在 `useStorageLifecycle.ts:334-386` 与 `McpIndicator.tsx:50-67`【码】 | 行为已由 SC-40 覆盖，建议把该规划项标「作废」而非留作待办 |
| R5 | `vendor` 的 `searchable` 分支 | `SearchableSingleSelect.vue`、`SingleSelect.vue:3,144`、`types.ts:7-8` 仍在，无调用方传入【码】 | 已建 SC-33 |
| R6 | `fe-log:159` 「搬迁/删除前置约束：`docs/architecture/frontend.md:109` 有 1 条入链指向 `archive/…standardization/UI.md`」 | **陈述已过期**：现行 `frontend.md:109` 指向 `diagnostics.md#诊断导出` 与 `NodeErrorDetails.tsx`，全仓 `docs/`、`AGENTS.md` 已无源目录引用【码】 | 删除/更正该约束；节点错误交互规格现由 `frontend.md:69,103-109` 承载（属标准化 lane 的 `UI.md`/`NODE-ERRORS.md` 范围） |
| R7 | 源目录的跨目录入链 | `archive/2026-11-27-01-contract-governance/assets/architecture-investigations/ownership-contracts-governance-2026-11-27.md:425` 以 Markdown 链接指向 `A/assets/DESIGN_SYSTEM.md`；`archive/completed/refactor/2026-11-25_文档体系重组/log.md:115,121` 以文本提及 `A/` | 删 `A/` 前须改写这 3 处（归档内链接不受文档门禁覆盖） |
| R8 | 绘图残留类型 | `frontend/src/types.ts:4-5` 的 `DrawingValue`/`DrawingWidget` 无任何引用者【码】 | 属 `2026-12-06_V1遗留收尾`（绘图板死键移除）范围，本 lane 只报不处置 |
| R9 | `C/REVIEW.md:19` 非本轮失败用例 `test_restore_detects_sidecar_added_during_final_directory_scan` | `fe-log` 未承接；等价记录在 `archive/2026-12-05-01-standardization/DEV.md:99`【码】 | 归存储 lane；本 lane 仅登记 |

### 5.4 `fe-log` 九节 → 本报告场景映射

| fe-log 章节 | 行 | 对应 SC |
| --- | --- | --- |
| S-A1 逐 R 真实宿主渲染验收 | 99-107 | SC-01…29 |
| S-A2 不可替换判据仍成立 | 108-114 | SC-30、SC-31、SC-32、SC-06 |
| S-B1 生命周期调度与失败通知去重 | 115-122 | SC-36、SC-38、SC-39、SC-44 |
| S-B2 隐藏暂停、任务与画布不暂停 | 123-127 | SC-40 |
| S-B3 通知标题/描述与业务去重 | 128-131 | SC-41、SC-47 |
| S-B4 数据库恢复入口位置 | 132-137 | SC-44（+ SC-37 前置） |
| S-B5 目录迁移与宿主边界 | 138-143 | SC-45、SC-46、SC-48、SC-51 |
| S-B6 数据目录搬迁界面 | 144-147 | SC-50 |
| S-B7 真实宿主主题/窄侧栏/键盘由用户预览 | 148-150 | 不单列；它是 SC-01…29、42、43、50 的共同验收边界 |

### 5.5 其他冲突

1. **R8 入口位置**：`C/PRD.md:54-58` 要「直接在开库失败提示附近」；`C/DEV.md:11`、`C/TEST.md:33,55` 记「失败面板直接显示」；现实现是失败通知的详情对话框（`useStorageLifecycle.ts:75,216-240`），且 `docs/architecture/frontend.md:11`、`docs/domains/storage.md:17` 已按对话框写法同步【码】。三者中两份文档与实现一致、PRD 与归档 TEST 相反 → SC-44 待裁决「算不算满足 UX 意图」。
2. **B-R1 的「侧栏继续显示错误详情、诊断信息」未实现**（SC-37）：这是本 lane 新发现，`fe-log` 只记了恢复入口位置，未记详情承载。
3. **不变式条数三套口径**：11（实测）/16（report-04）/20（fe-log:168）。
4. **组件表行数**：实测 `frontend.md` 46 行、`DESIGN_SYSTEM.md` 46 行、同名 44、各独有 2；`report-04-closeout-docs-frontend.md:114` 记「53 行 / 51 同名」。
5. **A/PRD.md:13（方案决定权归 Agent） vs 现行 `AGENTS.md`（用户先确认方案）**：归档决定只适用于 2026-11-27 那一批；对后续界面应以 `AGENTS.md` 为准，`fe-log` 决策 2 的「已执行」描述不宜再当作流程依据。
6. **预览倍率三处不一致**（`fe-log` 剩余 #4）属预览 lane；本 lane 只保留证据指针。

---

## 6. 本次实际运行的命令与测试

全部为只读检查，未运行任何测试、构建或宿主。

| 命令 | 结果 | 覆盖断言 |
| --- | --- | --- |
| `git log --oneline -3`、`git status --porcelain` | pass | HEAD `d9807ba`；工作树含第三/四阶段改动与未跟踪归档 |
| `wc -l` 于 8 个源文件 + `fe-log` | pass | A=280、C=337、fe-log=186，与 `fe-log:4-5` 声明一致 |
| `cat -n docs/architecture/frontend.md` | pass | 113 行；`:11` 恢复入口、`:41` 错误反馈、`:53` 数据目录搬迁、`:69` 节点执行错误、`:109` 节点错误边界 |
| Python 脚本比对两张组件表 | pass | 各 46 行、同名 44、`DESIGN_SYSTEM` 独有 `导入模式`/`绘图节点工具栏`，`frontend.md` 独有 `数据目录搬迁`/`节点执行错误` |
| `grep -rn "selectDatabase"` | pass | 仅 `useStorageLifecycle.ts:75,216` + 两个 i18n 键；侧栏/设置页 0 命中 |
| `grep -rn "searchable" frontend/src/vendor` + `ls single-select` | pass | `SearchableSingleSelect.vue` 仍存在，`SingleSelect.vue:3,144` 有分支 |
| `grep -rn 'type="range"' frontend/src extension` | pass（0 命中） | 绘图 range 消费者不存在 |
| `sed` 读 `useStorageLifecycle.ts` 常量与可见性段 | pass | 1000/5000/10000/10000；`:379-386` 三类事件 |
| `sed` 读 `Sidebar.tsx:130-210`、`SettingsPage.tsx:85-143`、`StorageLifecyclePanel.vue` | pass | 资产页仅 `assetsUnavailable` 文案；设置→存储无错误详情/诊断段 |
| `cat frontend/src/shared/IssueNotice.ts`、`host/notify.ts` | pass | 共享 toast/owners/retries 去重；时长 4s/8s/∞ |
| `sed` 读 `Inspector.tsx`/`DetailAccordion.tsx`/`ComfySingleSelect.tsx`/`theme.css`/`NodeTree.tsx` | pass | 设计系统 Splitter（`keyboardResizeBy=3`）、Reka Collapsible、vendor 单选、宿主语义变量、Tree/TreeItem |
| `awk`/`sed` 统计 `A/TEST.md` 截图名 | pass | 45 个唯一文件名 |
| `find . -name <45 名>` | pass | **45/45 不存在**；`.artifact/frontend-preview/`、`frontend-audit/` 均无 |
| `grep -rn "2026-12-05-01-standardization"`、`grep -rn "frontend-host-alignment"` | pass | `docs/`、`AGENTS.md`、`frontend/src` 0 命中；仅归档内 3 处引用 |
| `python -c` 读 `frontend/package.json` + `ls frontend/src/styles` | pass | 无 pinpoint/pinia；无 `tailwindcss`/`@tailwindcss/vite`；仅 `tailwind-merge` |
| `grep check-proxy.mjs` / `main.ts` | pass | 5 个扩展：ScientificNodes、DeclaredPreviews、Sidebar、Siril、NodeErrors |

**未运行（按任务白名单为空）**：`pnpm -C frontend typecheck`、`pnpm lint`、`vitest`、`pnpm build`、`check:build`、`check:proxy`、`pytest`、`ruff`、真实宿主、Playwright 宿主用例、用户预览。

---

## 7. 未覆盖与风险

1. **本 lane 无任何当前版本实测证据**：全部「实现存在」为静态阅读；因此 53 条中 0 条可判 `completed`，29 条 UI 场景还需用户预览。
2. **45 张截图不可再生**：删除 `A/TEST.md` 会同时失去这些断言唯一的文字记录；`fe-log` 只承接了总体口径。
3. **`A/` 有跨目录入链**（§5.3 R7），删除前须改 `2026-11-27-01-contract-governance` 的 1 条链接与 `2026-11-25_文档体系重组` 的 2 处文本引用。
4. **`C/TEST.md` 的历史计数未复跑**（339/4、349、350、376、275/245/106）——旧版本通过不能证明当前版本通过。
5. **拆分数量的取舍**：SC-01…29 是 29 个独立界面场景，但剩余工作完全同质（真实宿主 + 用户预览）。按指南「一场景一 Feature」应各建一条；若主 Agent 认为 29 个同质目录噪音过大，需要显式裁决合并方式（例如建 1 个预览验收 Feature、把 29 条作为其验收行），**本 lane 不自行合并，也不虚构合并依据**。
6. **`C/PRD.md:60-72` 的 11 条不变式没有等价长期页**：若直接删 `C/PRD.md`，这 11 条只剩本报告与 `fe-log` 的摘要。
7. **R8 / B-R1 两条需求与实现不符**（SC-44、SC-37），且其中 SC-37 是 `fe-log` 未记录的新发现；是否修实现或改需求需用户/主 Agent 裁决。
8. **节点错误交互规格**（`frontend.md:69,103-109` + `frontend/src/features/nodes/errors/**`）不在本 lane 源内，属标准化 lane；本 lane 只确认 `fe-log` 的旧「搬迁前置约束」已过期。

---

## 8. 建议新建目录名清单（按状态分组）

**abandoned（3，`archive/abandoned/refactor/`）**
`2026-11-27_绘图节点工具栏设计系统替换`、`2026-11-27_带标签原生滑块不替换`、`2026-11-27_页面错误容器改用设计系统消息`

**active-未实现（3）**
`2026-12-05_删除单选适配未用搜索分支`、`2026-11-27_视觉验收证据格式写入长期文档`、`2026-12-05_暂缓拆分项继续落地`

**active-待决定候选（2）**
`2026-11-27_导入模式单选无现行载体`、`2026-12-05_数据库恢复入口位置`

**active-失败（1）**
`2026-12-05_侧栏保留开库错误详情`

**active-未验证（15）**
`2026-11-27_来源节点异步名称不残留旧值`、`2026-11-27_项目树行保留自研行交互`、`2026-11-27_单选适配保留单项禁用`、`2026-12-05_开库失败只通知一次`、`2026-12-05_就绪后低频检查并即时刷新`、`2026-12-05_等待用户处理低频检查`、`2026-12-05_页面隐藏暂停轮询`、`2026-12-05_通知标题描述与时长`、`2026-12-05_前端目录归属与宿主边界`、`2026-12-05_存储生命周期单一所有者`、`2026-12-05_通知统一出口与业务去重`、`2026-12-05_移除无产出Tailwind管线`、`2026-12-05_前端验证基线三处失败修复`、`2026-12-05_前端契约结构校验`、`2026-12-05_项目与存储页组件拆分`

**active-需用户界面验收（29）**
`2026-11-27_Siril软件管理控件改用设计系统`、`2026-11-27_PixInsight规划开关保留禁用`、`2026-11-27_项目添加素材复选列表`、`2026-11-27_素材导入三处复选控件`、`2026-11-27_Siril比较面板参数控件`、`2026-11-27_来源节点异步素材控件`、`2026-11-27_直传恢复动作按钮`、`2026-11-27_素材重定位与校准主帧`、`2026-11-27_设备列表空态与分页刷新`、`2026-11-27_节点预览操作按钮`、`2026-11-27_导入流程按钮与移除图标`、`2026-11-27_素材筛选浮层按钮`、`2026-11-27_Siril命令用法折叠`、`2026-11-27_存储位置编辑浮层`、`2026-11-27_目录浏览路径导航按钮`、`2026-11-27_图像比较工具栏按钮`、`2026-11-27_子帧分页与关联组合入口`、`2026-11-27_节点树书签按钮与图标`、`2026-11-27_存储状态徽章`、`2026-11-27_比较面板分隔器与窄屏`、`2026-11-27_统一折叠控件接入`、`2026-11-27_主题语义变量映射`、`2026-11-27_存储重排手柄`、`2026-11-27_比较帮助提示`、`2026-11-27_软件图标与子帧组链接`、`2026-11-28_节点目录改用设计系统树`、`2026-12-05_宿主图标替换`、`2026-12-05_设计系统控件迁移`、`2026-12-05_数据目录搬迁前端界面`

**已有活动 Feature 承接（不新建）**：SC-06 的残留死类型 `frontend/src/types.ts:4-5` → `已有:2026-12-06_V1遗留收尾`；SC-50 的后端与数据根流程 → 数据目录系列（他 lane）。

**需主 Agent 裁决后再建（3 项）**：①SC-01…29 是否合并为一个「真实宿主界面预览验收」Feature 并把 29 条作为其验收行；②SC-42/43 是否并入 ①（其逐界面证据已分散在 SC-01…31）；③`C/PRD.md:60-72` 的 11 条不变式落 `docs/architecture/frontend.md` 还是各覆盖场景的当前需求。

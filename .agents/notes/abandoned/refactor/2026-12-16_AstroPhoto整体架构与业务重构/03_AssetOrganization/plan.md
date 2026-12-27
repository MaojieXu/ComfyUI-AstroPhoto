# Phase 3 · 项目管理

## Project 全栈退役

用户批准同时移除前端项目入口、HTTP 和 MCP Project 能力及后端运行依赖，并指定清空本仓库的 `.artifact` 后恢复开发宿主的数据初始化。下方旧项目设计与验收作为历史记录。素材库、设备和 ComfyUI 画布继续各自提供原有能力。

| 批次 | 范围 |
| --- | --- |
| P1～P2 | 移除项目导航、页面、组件及专属词条。 |
| P3～P4 | 清理素材导入目标、项目位置和任务回执的前端分支，修改专项测试及构建验收。 |
| P5 | 撤下 HTTP 路由、MCP 分类和操作、项目相关公开参数。 |
| P6 | 移除项目装配、查询、关联写入、删除依赖和 ORM 注册。历史已完成导入仍可查询，旧项目定向重试明确失败。 |
| P7 | 同步文档与基准，执行专项测试。核实宿主及路径，停止对应宿主，清空指定目录并重新初始化。通过 8188 和 8765 验收。 |

- P1～P6 已实施。8188 实际显示「节点、素材、设备」，素材库可读取四个序列和十张单图，设备页显示三套组合。HTTP `/projects` 返回 404，8765 目录无 `projects`，`project_list` 返回 UNKNOWN_TOOL。真实 MCP 将 NGC7000 加为临时画布的「导入文件夹」，前端显示实际来源，验收后关闭临时画布。
- 后端 51 项、前端 56 项专项通过。旧库夹具含项目表及素材引用，新版仍能打开并读取素材。历史项目导入回执可读，定向重试被拒绝。前端测试类型检查、Ruff 和差异检查通过。
- P7 数据重置未完成。已核实并停止开发宿主，执行环境拒绝对指定 `.artifact` 的递归删除。随后恢复宿主，回读确认原开发库身份仍在使用。隔离测试验证了新版的干净库初始化。

## 定位

项目负责组织整份素材引用。素材查找、分类和文件归属见 [Phase 2](../02_Asset/plan.md)。历史目录名保留以维护链接。当前[技术设计](design.md)覆盖项目查询、目录、导入与删除。

## 本轮决定

Q01-B 移除拍摄会话实体和全链路归属。Q02-B 校准资料并入素材。Q03-B 保留筛选、排序和新增三个按钮。Q04-B 沿用帧类型多选。Q05-B 复用分类能力批量修改帧类型和角色。Q06-A 项目从库中按 ID 多选。Q07-B 核实原开发根后重建，无旧库迁移。Q08-B 本阶段收敛为项目管理。

## 项目管理

用户可以把已有素材放进同一个项目，也可以让多个项目共用同一份素材。项目目录只组织引用，不改变素材的磁盘位置。

在搜索框下直接展开项目行，首层同时显示子目录和根层素材。多个项目可独立展开，按需读取。项目数量按素材去重。项目及文件夹悬停或键盘聚焦显示预览和操作按钮。加号只添加内容，更多菜单管理当前对象，项目资料页不重复展示目录。

### 项目浏览与导入优化

早期项目浏览优化 Q01～Q12 均选 B，编号独立于原有项目决策。拖拽、跨页精准定位后置。三个默认目录不变。

| 批次 | 已交付内容 |
|---|---|
| A 01～08 | HTTP 与 MCP 复用 ProjectQuery。按项目名称搜索，按创建时间、更新时间、是否有素材筛选。更新时间默认降序，也可按创建时间、名称或去重素材数排序，重复排序值按 ID 续页。 |
| B 09～15 | 复用公共搜索、筛选菜单、条件标签和排序。清除筛选保留搜索与排序，区分空库、无匹配和读取失败。 |
| C 16～23 | 取消常驻信息按钮。项目与目录分离新增和管理菜单，素材支持查看及从此位置移除。收起时打开项目菜单按需加载。 |
| D 24～30 | 项目预览读取摘要，目录展示直属数量与子目录数。保留序列单帧预览，操作时关闭卡片，详情和表单沿用公共组件。 |
| E 31～39 | 项目根和目录通过共享导入入口显示目标路径。在原登记事务内写引用，重试沿用目标，目录消失保留入库结果，任务详情显示未加入数。见[契约](design.md)。 |
| F 40～48 | 后端组织、媒体、HTTP/MCP 与数据库专项 172 项通过，补充更新时间断言后组织服务 16 项复测通过。前端 50 项单元测试和 7 个文件 61 项 Chromium 测试通过，含项目窄宽布局、预览、菜单和导入。Ruff、两套 vue-tsc、ESLint、watch 构建通过。 |

2026-12-19 复核原宿主已重载且库身份不变，8188 项目按数量升序并筛选有素材返回 1 项，已核对扩展 JS/CSS。真实库未写入，导入、部分失败、重试与目标消失由隔离测试验证。未操作用户浏览器，真实体验待用户确认。本批按用户要求单人实施，跳过独立评审。

| 项目决策 | 已确认的行为 |
|---|---|
| Q01 · B | 项目是支持自定义目录的素材集合。 |
| Q02 · C | 新建时提供「原始素材」「校准素材」「处理结果」三个默认目录。允许新建、重命名、删除和嵌套目录。目录名不限制内容，也不触发自动分类。 |
| Q03 · 引用 | 同一素材可在不同项目或不同目录中出现。同一目录按素材 ID 去重。移除一处引用保留其他位置和素材原件。 |
| Q04 · A | 项目只管理素材引用，不关联 ComfyUI 工作流，不提供工作流目录或版本管理。 |
| Q05 · 资料 | 名称必填，备注可选，创建时间和更新时间自动维护。无需指定摄影目标、设备或日期。 |
| Q06 · A | 选择已有素材时只提交明确选中的素材 ID。目录定向导入仍走普通导入流程。 |

**验收示例**　目录已有 Ha，选择 Ha 和 OIII 后仅新增 OIII。编辑 Ha 时其他引用显示同一份新资料。删除目录只移除该子树内的位置。

## 实施计划

| 编号 | 交付与文件 | 验收 |
|---|---|---|
| A 01～06 | AssetsPage.vue 直接展示 AssetLibrary，保留项目依赖的 browser 插槽、详情和预览 | V01、V14 |
| B 07～14 | AssetFilterMenu.vue 四项拍摄参数，AssetBatchEdit.vue 复用选择器逐项更新，普通导入保留角色选择。移除专属页面和统计视图，保留共享统计 API | V03～07 |
| C 15～21 | 移除 captureSessions 模块、详情归属、导入选择、删除提示、项目来源、运行时路由及翻译 | V02、V08 |
| D 22～36 | 移除实体、外键、查询、服务和注册。清理预检、发布、重试、清单、回执、修复、删除及游标。项目保留版本校验 | V09～13 |
| E 37～47 | 更新 tests、前端组件及 Chromium 用例、Benchmark 场景和覆盖矩阵，重建并核验原宿主 | V01～15 |
| F 48～55 | 更新 Phase 2、Phase 3、统一进度、工程规则与 Skill。单人实施，用户指定跳过本轮评审 | 见下方证据 |

## 实际文件与偏差

- 01～06、15～21。在 src/frontend/src/features/assets 下保留 AssetsPage.vue 作为具名区域及布局容器，AssetLibrary.vue 的 browser 插槽仍由项目使用。删除 captureSessions/ 与 useAssetSessionAssignment.ts。同步 components/、composables/、model/types.ts、schemas/、projects/ 和外层 api/media、Sidebar.vue、TaskDetailDialog.vue、i18n/locales。
- 07～14。calibration/components/CalibrationAssignment.vue 及用例迁到 components/AssetBatchEdit.vue 及对应测试，删除其余 calibration/ 文件。普通导入用 AssetImportDetails.vue 的角色选择，预览沿用原始帧和主帧翻译。
- 22～27、32～36。在 src/astrophoto 下删除 database/models、database/repositories、schemas、services、api/routes、mcp/operations 的 capture_sessions.py 及专属运行时指南。调整 assets、organization、projects、media 的模型和查询、服务装配、HTTP/MCP 注册及 mcp/server.py。
- 28～31。services/media/imports 的 preview、commit、publish、retry，以及 manifest、receipts、deletion、repair 清理归属字段。services/assets 的 projections、service、tokens 和 services/projects.py 保留现有项目目标与幂等保护。
- 37～47。tests 的 contract、integration、unit 相关用例，前端资产、侧栏与 tests/e2e/organization.spec.ts，以及 benchmark 的 database、http、mcp、workflow、frontend、journeys、coverage、support。watch 输出 js/main.js 和 assets/main.css。
- 48～55。根 AGENTS.md、README.md、implementation 与 feature-design 前端参考、docs/frontend、docs/backend 和当前 Feature。沿用 03_AssetOrganization 物理路径，移除旧专题，保留公共 ORM Session 和 MCP 协议会话。

## 验证记录

- V01～08、V14。前端 22 个测试文件 141 项通过，覆盖单页导航、拍摄参数组合请求、批改跳过及冲突、项目选择和多宽度滚动。构建沿用 pnpm watch。浏览器测试使用隔离夹具，未操作用户页面。
- V09～13。13 个后端专项文件共 117 项通过。检查项目引用、导入重试、HTTP 与 MCP、无旧表外键及废弃字段拒绝。真实库只读核对表、列和外键一致性。
- V15。核对原进程及开发根，停止后独占锁重建，旧根含 28 个受管 FITS。8188、8765 已恢复，JS/CSS 与本地一致。真实 MCP 注册仅 equipment、assets、projects。导入专属 Master Dark 后以帧类型、角色、300 秒、Gain 100、−10°C 和 Bin 1 查询命中。加入项目后删除该项目，素材保留。清理测试素材后查询为零。未做用户页面体验验收。
- Benchmark 已重新生成覆盖矩阵。database.library、workflow.service_actions、http.asset_library、http.management、mcp.management、frontend.asset_library 均完成单次 Smoke。前端样本已补齐主光学设备、增益、温度和 Bin。未跑完整性能基线。历史报告不代表当前结构。

## 通知与诊断

项目冲突保留当前输入并重新读取最新版本。重复添加报告跳过数。导入中目录消失时保留已入库素材并显示未加入数。

## 公共滚动区域调整

素材和项目均沿用公共正文滚动区。详情标题吸顶，树保持虚拟滚动。

## 公共树行对齐

空目录保留图标位置。项目显示去重总量，子目录成员按需加载。

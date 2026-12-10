# report-02-a11：素材/设备 HTTP 分层（2026-12-01-01-library-equipment-http）

## 0. 元信息与模型披露

| 项 | 值 |
| --- | --- |
| 调查日期 | 2026-12-06 |
| 角色 | 第二轮只读调查员兼归档执行者（子 Agent，A11） |
| **实际模型** | `PI_PROVIDER=opencode-go`，`PI_MODEL=deepseek-v4.1-flash`，`PI_REASONING_LEVEL=high`。**与任务假定的「DeepSeek V4.1 High」不同：本环境实际执行的是 V4.1 Flash + reasoning high，不是非 flash 版本。** |
| git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（`Update AstroPhoto workspace`，分支 `main`） |
| 工作树已有改动（**不属于本轮**） | `D .agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；`?? .agents/features/archive/2026-12-05-01-standardization/`；`?? .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`；`?? .agents/skills/feature-lifespan/`；`?? .agents/features/archive/completed/`（含其他子 Agent 新建的归档 log） |
| 写入范围 | 仅写本报告与 `.agents/features/archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md`（新建）。未修改 `docs/`、代码、测试、其他归档；未执行 git 写操作；未运行 pytest/构建/前端用例。 |
| CodeGraph | 仓库无 `.codegraph/`，按 AGENTS.md 跳过；全部用 `read`/`rg`/`git show`/`git log -S` 与一次性 Python 脚本做集合比对。 |
| 已读文件 | 9 篇（AGENTS.md 两份、feature-lifespan SKILL、本 Feature log、phase-02 指南、report-01、report-01-archive-late 的 LATE 段与 M 表、源目录 4 篇 + 1 资产） |

## 1. 范围与方法

**源目录（只此一处）**：`.agents/features/archive/2026-12-01-01-library-equipment-http/`

| 文件 | 行 | 内容定性 |
| --- | --- | --- |
| `PRD.md` | 16 | 目标 + R1–R4 已确认需求（`PRD.md:5,11-14`） |
| `DEV.md` | 44 | 进度表、原入口→新所有者映射、设计决定、修改记录（`DEV.md:7-10,16-20,24-26,30-44`） |
| `TEST.md` | 62 | 验收清单 + 重构前后证据（一次性运行数字、真实宿主、2 项缺口） |
| `assets/http-behavior.md` | 75 | 61 行「方法与路径 → pytest 节点 → 业务断言 → 实机观测」（表头 `:13`，数据行 `:14-74`，复跑命令 `:10`） |

**代码/文档核对面**：`astrophoto/api/**`、`astrophoto/assets/**`、`astrophoto/equipment/**`、`docs/api/http/**`、`docs/architecture/ownership.md`、`docs/development/testing.md`、`docs/domains/{assets,storage}.md`、`docs/product/assets/overview.md`、`tests/integration/**`、`tests/backend/**`、`tests/packaging/**`、`tests/library_http_report.py`、`scripts/**`、`frontend/src/features/assets/**`。

**方法**：①用 `docs/api/inventory.json` 重建当前路由集合，与归档 61 行做方法+路径（参数归一化为 `{}`）集合比对；②用正则抽取 20 个 pytest 节点并检查文件与函数存在性；③对 5 个业务分组 86 条路由检查 `docs/api/http/contracts.md` 覆盖；④对缺口逐项定位现行实现/用例；⑤`git log -S` 追查退役路由的来源提交。**全部为静态阅读，未运行任何测试。**

## 2. 源 → 功能点 → 处置映射

| 源（路径:行） | 功能点 | 现行承载 / 代码事实 | 分类 |
| --- | --- | --- | --- |
| `PRD.md:5` | 素材库 47 + 设备库 14 = 61 条路由定义 | 现 5 个分组 86 条（`docs/api/inventory.json`：assets 6、direct-import 5、library 21、catalog 28、equipment 26）；「61」只在归档成立 | A/C |
| `PRD.md:11`、`DEV.md:7,32` | R1 业务模块声明用于注册与生成参考文档 | `astrophoto/api/routes.py:35-62`（`route_specs` 聚合各包 `routes()`）；`scripts/api_inventory.py:25,63`；`docs/api/http/routes.md:1-4`「从实际宿主路由表生成」 | D |
| `PRD.md:11`、`DEV.md:16` | 授权/限额/原始字节/空响应/错误回执 | `astrophoto/api/security.py:7,17,23,40,48,65`（三套授权策略 + 信任检查）；`json_limit` 见 `astro.contract.RouteSpec`（`astrophoto/api/contract.py:105`）；`docs/api/http/README.md:7-14` | D |
| `PRD.md:12`、`DEV.md:17-18` | R2 宿主导入/直传/登记/分类校准/项目树各有所有者 | `astrophoto/assets/{imports,direct_imports,library,catalog,projects,groups}/` 均存在并各自导出 `routes.py`；`docs/architecture/ownership.md:24-26` | D |
| `PRD.md:12`、`DEV.md:24` | 业务操作持有事务；查询与写入分文件 | `tests/packaging/test_library_architecture.py:38-91` 四条架构门禁（HTTP 处理器不得触库、业务模块不得依赖 aiohttp、SQL 变更只在 `*writes.py`、writes 不得自开会话）；`docs/architecture/ownership.md:30` | D |
| `PRD.md:13`、`DEV.md:19` | R3 设备与组合各自入口/模型/服务/查询/写入；PATCH 区分省略与显式空 | `astrophoto/equipment/devices/schemas.py:44-48`（`MISSING` 与 `None` 并存）；`equipment/{devices,trains}/{queries,writes,service,routes,schemas}.py` 全在 | D |
| `PRD.md:13`、`DEV.md:19` | 删除设备同一事务解引用并保留快照 | `astrophoto/equipment/devices/service.py:51-61`（`impact.verify` + `detach_device`/`detach_equipment` + `writes.remove`）；`docs/api/http/contracts.md:67` | D（并见 §3 备注 3） |
| `PRD.md:14`、`DEV.md:10,20` | R4 从路由可导航到实现与测试 | `docs/api/http/routes.md:8-14`（每行链处理器源码）；`docs/development/testing.md:15-31`（按修改内容→测试入口表） | D |
| `PRD.md:14`、`assets/http-behavior.md:13-74` | **61 条「路由→业务断言→测试节点」对照** | 无等价现行页；观察器改为机器覆盖（`tests/library_http_report.py:17,68-81`，86 条）+ `contracts.md` 全 86 条语义 | **B/C（见 §3）** |
| `DEV.md:24` | 路由按顺序注册，项目/子帧专用路径先于通用分类路径 | `astrophoto/api/routes.py:59-61`（注释「These literal project paths overlap the catalog's `/{resource}` routes」+ 先 `project_routes()` 后 `catalog_routes()`） | D |
| `DEV.md:25` | 每个业务切片同更新实现、调用方、用例 | 无法静态验证「同批」；现状表现一致（各包 routes/service/queries/writes 齐备） | — |
| `DEV.md:32` | 61 处理器分布（10/5/7/10/15/7/7） | 已过期；现行分布见第 2 节映射表首行的分组计数 | C |
| `DEV.md:34` | **Reference 选一个完整来源目录 / Copy 从多目录选文件** | 该二分已不存在：`astrophoto/database/models.py:40-50` 仅 `workspace_id`+`relative_key`；无 `storage_mode`/`external_path`（对照 `git show 6fb8274:astrophoto/database/models.py:40-46` 曾有 `external_reference`）；`docs/domains/storage.md:81` 仍写「以引用方式导入…指向原始文件绝对路径」，`docs/product/requirements.md:53` 写「不支持引用导入」 | **B（DEC-09 关键新证据）** |
| `DEV.md:36` | 受管查询/写入分文件；导入组登记归 `groups/` | `astrophoto/assets/library/{managed_queries,managed_writes,managed_delete,managed_rename}.py`、`astrophoto/assets/groups/{queries,writes}.py` | D |
| `DEV.md:40` | CI 启用观察器，按实际成功响应核对方法与模板 | `.github/workflows/ci.yml:43-50`；`docs/development/testing.md:38` | D（数量由 61 变 86，见 §3） |
| `DEV.md:42` | 原 `astrophoto/api/{assets,catalog,direct_import,equipment,library}.py` 已移除 | `astrophoto/api/` 现仅 `contract/dispatch/errors/routes/security.py`；且 `api/storage.py` 亦已移除（存储自持 `astrophoto/storage/routes.py:194`） | D（后续扩展） |
| `DEV.md:44` | 项目列表 JSON Schema 排除 `name`；观察器按声明计入覆盖 | `tests/library_http_report.py:22-27`（按 `spec.group/typed/status` 与 canonical 路径匹配，替身不计入）；`tests/integration/test_library_http_contracts.py:19` 同路径替身不计入的用例 | D |
| `TEST.md:3,44-56` | 运行数字（272/518/379/336/123）与真实宿主 106 次请求 | 一次性证据，按仓库约定留在 Feature；未复跑 | C |
| `TEST.md:19,35,47` | **缺口 1：Copy 预检前逐帧移除（前端）** | 已实现：`frontend/src/features/assets/ImportAssets.vue:242-247`（`removeEntry`）、`:413-419`（逐条移除按钮，`removeEntry` 文案 `frontend/src/i18n/locales/{en,zh}/assets.json:229`）；用例同名同义 `frontend/tests/components/AssetsLibrary.test.ts:835-859`（断言 `Remove First/First.fit` 后剩 1 帧） | **D（缺口已闭合）** |
| `TEST.md:18,53` | **缺口 2：`.agents/skills/comfy-frontend/references/components.md` 50 处本地前端参考中 49 处缺失** | 该文件已改写：现 29 条链接（28 条非外链）**0 断链**，改为「查看 `frontend/node_modules/@comfyorg/design-system/dist/...`」+ GitHub 上游 URL，不再链接仓内 `reference/` 打包源码；`git show 6fb8274:...components.md:5` 曾链接 `reference/ComfyUI_frontend/packages/design-system/src/components` | **D（该文件已闭合）+ C（同类残留见 §5 C-3）** |

## 3. 重点一：61 条「路由→业务断言→测试节点」对照表现状

### 3.1 行级核对结果（机器比对，非运行）

| 维度 | 归档（2026-12-01） | 现状（2026-12-06 静态核对） | 判定 |
| --- | --- | --- | --- |
| 表行数 | 61（`assets/http-behavior.md:14-74`） | 5 个业务分组共 **86** 条（`docs/api/inventory.json`） | 已扩 |
| 仍存在的路由 | 61 | **60**（参数归一化后方法+路径完全命中） | 60/61 有效 |
| 已不存在的路由 | — | **1 条**：`POST /assets/{id}/relocate`（`git show 6fb8274:astrophoto/api/assets.py:38` 存在；`git grep` 显示 HEAD 全仓无此声明，移除提交 `0f35c74`「Refactor AstroPhoto architecture and node previews」2026-12-04，**无 message body、无 PRD/DEV 记录**） | 行失效 |
| 表中未覆盖的现行路由 | — | **26 条**：`GET /fits/assets`、`/library/named/{subframes,append,update,deletion-impact,delete}`、`/library/resolve`、`/library/batch-*`（4）、`/catalog/calibration-candidates`、`/catalog/calibration-bindings/{named,batch}`、`/equipment/resolve`、`/equipment/by-name/{update,archive}`、`GET /equipment/{id}/deletion-impact`、`/equipment/{id}/presets` 系列（4）、`/optical-trains/resolve`、`/optical-trains/by-name/{update,archive}`、`GET /optical-trains/{id}/deletion-impact` | 表已不完整 |
| 20 个 pytest 节点 | 20 | **18 个同名函数仍在**；**2 个已改名**：`test_retry_queued_import_and_relocate_its_reference` → `test_retry_queued_import_copies_file_and_preserves_original`（`tests/integration/test_library_http_contracts.py:103`）；`test_copy_preview_snapshot_and_reference_independent_identity` → `test_copy_preview_snapshot_and_independent_identity`（`tests/integration/test_photography_library.py:2050`） | 18/20 可直接复跑 |
| 业务断言准确性 | 61 行文字 | **抽样发现至少 1 行已不完整**：`DELETE /equipment/{id}` 行只写「204、空响应体、`X-Request-ID`」，现行实现要求**影响令牌**（`docs/api/http/contracts.md:67,128`；`astrophoto/equipment/devices/routes.py:76,90` `body_model=DeleteConfirmation`；`astrophoto/equipment/devices/service.py:55` `impact.verify`；用例 `tests/integration/test_equipment_api.py:41-43,253-256` 先取 `deletion-impact` 再带 `token` 删除）。`DELETE /optical-trains/{id}` 同行同理（`contracts.md:74`） | 至少 2 行需重写；未逐行穷举 |

### 3.2 现行替代机制（这是判 D 的核心依据）

| 归档机制 | 现行机制 | 证据 |
| --- | --- | --- |
| 手工维护 61 行「路由→节点」对照 | 观察器按**声明**核对，任一目标路由无成功观测即令 pytest 失败；覆盖范围 `LIBRARY_GROUPS = (assets, direct-import, library, catalog, equipment)` = 86 条 | `tests/library_http_report.py:17,22-27,57-81` |
| 表内「业务断言」列 | `docs/api/http/contracts.md` 逐路由操作语义，5 个分组 **86/86 全覆盖**（脚本比对 0 缺） | `docs/api/http/contracts.md:60-74,92-141,185-224` |
| 表中「pytest 节点」列 | `docs/development/testing.md:15-31` 按「修改内容→测试入口」给出文件级入口 | `docs/development/testing.md:17-30` |
| 复跑命令 | 已固化，命令与 CI 一致 | `docs/development/testing.md:32-38`、`.github/workflows/ci.yml:43-50`、`assets/http-behavior.md:10` |

**结论**：对照表**不是被丢弃**，而是被「机器覆盖门禁（更严）+ 逐路由语义页」取代；其独有价值仅剩「每条路由一个具体断言句 + 对应 pytest 节点名」的人工三元组，且该三元组已部分过期（1 行失效、2 节点改名、≥2 行断言不完整、26 条新路由未覆盖）。是否重建为 86 行为**待选择项**（B-2）。

## 4. 重点二：2 项未修复缺口现状

| 缺口 | 归档记录 | 现状证据 | 判定 |
| --- | --- | --- | --- |
| 1. Copy 子帧预检前逐帧移除（前端交互） | `TEST.md:3,19,35,47`：基线 `AssetsLibrary.test.ts` 同名场景超时，界面「缺少移除所选帧的按钮」；产品要求保留在 `docs/product/requirements.md` | **已实现**：`frontend/src/features/assets/ImportAssets.vue:413-419` 为每个已选条目渲染移除按钮（`aria-label` = `assetLibrary.removeEntry`），`:242-247` 从 `selected` 过滤并回退分页；文案 `frontend/src/i18n/locales/zh/assets.json:229`「移除 {name}」；组件用例 `frontend/tests/components/AssetsLibrary.test.ts:835-859` 使用**与归档相同的场景名**（`copy subframe selection appends folders and removes only the selected frame`）并断言点击 `Remove First/First.fit` 后显示 `1 frames`。文档侧 `docs/product/assets/overview.md:49` 标「已实现」，`:66` 明写「该记录的逐帧移除缺口由现行组件代码和组件用例核对」 | **已闭合（静态阅读；用例未运行）** |
| 2. 全仓 Skill 参考失效（`comfy-frontend/references/components.md` 50 处本地前端参考中 49 处缺失） | `TEST.md:18,53`：`packages/design-system/src/` 无 `components/` 目录 | **该文件已闭合**：现正文改为「组件包为 `@comfyorg/design-system 1.2.0`，查 `frontend/node_modules/@comfyorg/design-system/dist/...`」+ 官方仓库 URL；链接 29 条（28 条非外链）全部可解析（脚本 `exists()` 0 失败）；`reference/` 在本机存在但 `packages/design-system/src/` 确无 `components/`（与归档判断一致）。**残余**：同目录 `host-ui.md:10,11,25,36-38`、`host-interactions.md:3,47-48` 仍以 `reference/ComfyUI_frontend/...` 为链接/命令目标，该目录被 `.gitignore:103` 忽略 → 干净克隆下 `tests/packaging/test_document_navigation.py` 会因这些链接变红（本机因存在 `reference/` 而当前可解析） | **原文缺口已解决；同类残余转入 C-3** |

## 5. 重点三：分层原则（业务接口随能力、公共治理集中）

| 原则要素 | 归档主张 | 现行代码 | 现行文档 | 判定 |
| --- | --- | --- | --- | --- |
| 业务接口随能力 | 各业务模块自带路由声明（`DEV.md:16-19`） | 每个业务包 `routes.py` 导出 `RouteSpec`：`astrophoto/assets/imports/routes.py:50-56`、`astrophoto/equipment/devices/routes.py:76-90`；存储亦自持 `astrophoto/storage/routes.py:194` | `docs/architecture/ownership.md:15-17,24-26` | 已固化 |
| 公共治理集中 | 注册/授权/解析/错误/清单集中（`DEV.md:16,20`） | `astrophoto/api/routes.py:35-62`（唯一聚合点，含重叠路径排序注释 `:59`）、`security.py:40-65`、`dispatch.py`、`contract.py:89-113` | `docs/api/http/README.md:5-27` | 已固化 |
| 事务归业务操作 | `DEV.md:24` | `tests/packaging/test_library_architecture.py:38-91` 四条可执行门禁 | `docs/architecture/ownership.md:28-31` | 已固化（有门禁） |
| 声明驱动文档 | `DEV.md:20` | `scripts/api_inventory.py:63`、`scripts/render_api_reference.py:1-30` | `docs/api/http/routes.md:1-4` | 已固化 |
| 遗留注意 | — | `RouteSpec` 仍有 16+ 开关（`astrophoto/api/contract.py:89-113`：`raw/native/typed/quiet/single_query_values/...`），「阶段 4 路由声明收敛 / 阶段 5 计划模型」仍未做 | 无承载页 | 交叉第一轮 CON-22 / D-11 / M-45，属其他子 Agent 范围 |

## 6. 分类清单

### 6.1 A — 已有决定（或已实现事实）但 docs 未同步

| # | 事项 | 证据（双方） | 影响 | 建议 |
| --- | --- | --- | --- | --- |
| A-1 | 逐帧移除已实现，但 `docs/product/assets/overview.md:49` 的两条证据锚点漂移：`ImportAssets.vue#L349` 实际是 `} catch (cause) {`（提交异常处理），移除实现位于 `:242-247`、`:413-419`；`AssetsLibrary.test.ts#L753` 实际是 `await button('Filters').click();`（筛选菜单用例），逐帧移除用例位于 `:835` | `docs/product/assets/overview.md:49`；`frontend/src/features/assets/ImportAssets.vue:242-247,413-419,349`；`frontend/tests/components/AssetsLibrary.test.ts:753,835` | 读者按锚点看不到移除实现，误判缺口仍在 | 改 2 个锚点为 `#L413`/`#L835`（2 处行号，低风险） |
| A-2 | 生成页分组标题仍为「宿主路径导入与**引用重定位**」，但 `POST /assets/{id}/relocate` 已于 2026-12-04 移除，该节只剩 `GET /assets/{id}/path` | `scripts/render_api_reference.py:12`（`'assets': '宿主路径导入与引用重定位'`）→ 生成 `docs/api/http/routes.md:6-14` | 文档承诺不存在的能力；与 `docs/product/requirements.md:53`「不支持引用导入」互斥 | 改标题为「宿主路径导入与素材路径查询」（1 行 + 重新渲染） |

### 6.2 B — 确需用户选择

| # | 待选择 | 证据 | 影响 | 选项与建议 |
| --- | --- | --- | --- | --- |
| B-1 | 「引用导入 / 外部路径登记（`external_reference`）」是否为目标能力。**新证据**：该能力曾真实实现（`git show 6fb8274:astrophoto/database/models.py:40-46` 有 `storage_mode`/`external_path`/`external_key` + CHECK 约束），并在 `0f35c74`（2026-12-04 架构重构）中被删除，**无任何决定记录**；本 Feature `DEV.md:34` 的「Reference 选一个完整来源目录」正是该模式的最后文字记录 | `DEV.md:34`；`git show 6fb8274:astrophoto/database/models.py:40-46`；现 `astrophoto/database/models.py:40-50`；`docs/domains/storage.md:81`（写存在）；`docs/product/requirements.md:53`、`docs/product/assets/overview.md:44,58`（写不支持） | 安全边界叙述两说；按 `storage.md:81` 施工会破坏「受管复制」承诺 | A 删除 `storage.md:81` 的引用导入描述并补一句「仅受管复制」；B 立为目标并恢复数据模型列（数据模型级改动）；C 记录为已退役能力并在 `domains/assets.md` 留一行历史。**建议 A**（现状代码只做复制，A 与实现一致，成本 1 段）。与第一轮 DEC-09 同一事项，本条提供「曾经存在→被删」的时间线 |
| B-2 | 61 条（现 86 条）「路由→业务断言→测试节点」对照表是否需要现行承载并重建。 | §3.1/§3.2；`report-01-archive-late.md:168`（M-03 未固化） | 不重建则「哪个用例证明了这条路由的成功路径」只能靠观察器机制 + `contracts.md` 反推；重建需维护 86 行 | A 不重建，只把观察器列为唯一机制（`testing.md:32` 已如此）；B 重建为 86 行并入 `docs/development/testing.md`（约 90 行；每次新增路由需同步）；C 仅在归档保留并在 `testing.md` 加一句指向归档。**建议 A**（机制已更严且零维护；重建属重复真相源）。与第一轮 DEC-11 交叉 |

### 6.3 C — 证据不足需继续调查

| # | 事项 | 已知证据 | 缺什么 | 建议下一步 |
| --- | --- | --- | --- | --- |
| C-1 | `POST /assets/{id}/relocate` 的移除依据 | `git show 6fb8274:astrophoto/api/assets.py:23-24,38`（存在）；`0f35c74`（2026-12-04）后消失；`0f35c74` 无 message body；本 Feature 与 12-04 架构 Feature 的 PRD/DEV 均无记录；`tests/integration/test_photography_library.py:1337-1360` 的「已退役路由」清单**未包含**该路径 | 是否存在用户/产品层面的退役决定（或属附带删除） | 不能仅凭代码缺失判「已放弃」；需主 Agent 或用户确认，确认后转 D 或 B-1 的子项 |
| C-2 | 现行 86 条观察器与 20 个（2 处改名）节点的实际通过状态 | 观察器逻辑 `tests/library_http_report.py:57-81`；CI 步骤 `.github/workflows/ci.yml:43-50` | 未运行（本轮禁止）。归档的 61/61、272、518、379、336、123 等数字未复跑 | 需一次 `uv run pytest tests/integration -m "not host" -p tests.library_http_report --library-http-report ...` 才能断言「86/86」 |
| C-3 | Skill 参考的 `reference/ComfyUI_frontend` 依赖（缺口 2 的同类残余） | `.agents/skills/comfy-frontend/references/host-ui.md:10,11,25,36-38`、`host-interactions.md:3,47-48` 链接/命令指向 `reference/ComfyUI_frontend`；`.gitignore:103` 忽略 `/reference/`；本机该目录存在故 0 断链；`tests/packaging/test_document_navigation.py:17-19` 把 `.agents/skills/**` 纳入链接检查 | 干净克隆下这些链接是否必须可解析（即是否需改成 `git show` 命令或外链） | 在无 `reference/` 的环境验证一次；或把 `host-ui.md` 的 3 条 md 链接改为命令式引用 |
| C-4（跨范围提示） | 文档门禁存在与本 Feature 无关的必然失败点 | `tests/packaging/test_document_navigation.py:47-52` 断言 `.agents/skills/feature-pipeline/templates/{PRD,DEV,TEST,REVIEW}.md`；`.agents/skills/` 现仅 `comfy-frontend, comfyui, development-optimizer, feature-lifespan, http-develop, mcp-develop, node-develop`（`git ls-tree HEAD .agents/skills/` 同） | 该断言是否应随 feature-lifespan 取代 feature-pipeline 而更新 | 属开发/测试与标准化子 Agent 范围；此处仅提示：归档 `TEST.md:18`「文档链接通过」的验证入口现不可用 |

### 6.4 D — 已明确完成

| # | 事项 | 决定/完成记录 | 现状证据 |
| --- | --- | --- | --- |
| D-1 | 素材/设备 HTTP 横向分层整体（R1–R4） | **用户 2026-12-01 确认完整实施**（`DEV.md:30`）；R1–R4 全部「已实现」（`DEV.md:7-10`）；TEST 记录隔离集成 + 真实宿主（`TEST.md:9-20,38-56`） | 分层原则与事务归属仍在 `docs/architecture/ownership.md:15-17,24-31` + `docs/api/http/README.md:5-27`；4 条架构门禁 `tests/packaging/test_library_architecture.py:38-91`；声明驱动清单链 `scripts/api_inventory.py:63` → `docs/api/inventory.json` → `docs/api/http/routes.md:1-4` |
| D-2 | 缺口 1（逐帧移除前端交互） | 归档标为「失败/既有差异」（`TEST.md:19,35,47`），现由实现 + 同名组件用例闭合 | `ImportAssets.vue:242-247,413-419`；`AssetsLibrary.test.ts:835-859`；`docs/product/assets/overview.md:49,66` |
| D-3 | 缺口 2（`components.md` 49 处失效参考） | 归档标为「既有差异」（`TEST.md:53`），该文件已改写为 node_modules + 官方 URL 方案，链接 0 断链 | `.agents/skills/comfy-frontend/references/components.md:3-5`；`git show 6fb8274:...components.md:5`（旧写法） |
| D-4 | 原 `astrophoto/api/{assets,catalog,direct_import,equipment,library}.py` 与 `api/storage.py` 的移除 | `DEV.md:42` 明记为已完成；`git ls-files` 现无这些文件 | `astrophoto/api/` 仅 6 个文件；存储路由自持 `astrophoto/storage/routes.py:194` |

**因此判定：该 Feature 整体为「已完成」，工作性质 `refactor`，可归档到 `completed/refactor/`。** 已创建 `.agents/features/archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md`（详见 §7）。

## 7. 归档摘要（已建立）

| 项 | 内容 |
| --- | --- |
| 归档路径 | `.agents/features/archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md`（**新建**；目标路径此前不存在，未覆盖） |
| 依据 | `feature-lifespan` 归档规则（`completed` + `refactor`）+ 本报告 §6.4 的 D-1…D-4 决定/完成记录 |
| 提取范围 | `PRD.md`(16)+`DEV.md`(44)+`TEST.md`(62)+`assets/http-behavior.md`(75) = **197 行全覆盖**（逐文件读完，非抽样） |
| 归档 log 内容 | 标题、当前状态（状态/范围/实际结果/未完成事项）、当前需求 R1–R4、方案与决策 10 条（含决定时间 2026-12-01 与依据行号；第 10 条标记为已失效）、验收场景 S1–S9（含验证方式与实际状态，静态/运行分开标注）、影响文件（源→目标映射 + 本轮 2026-12-06 新建路径）、关键变化（历史日期 2026-12-01 与归档日期 2026-12-06 分列） |
| 源文件处置 | **未移动、未删除、未改名**；4 篇 + `assets/` 仍在 `.agents/features/archive/2026-12-01-01-library-equipment-http/`。是否搬迁/删除由主 Agent 决定（见 §8、§9） |

## 8. 删除候选逐文件判定（供主 Agent 决定；本人未删除任何文件）

| 源文件 | 判定 | 理由与保留内容 |
| --- | --- | --- |
| `PRD.md`（16 行） | **完全覆盖** | R1–R4 与 61 条范围已完整提取进归档 log 的「当前需求」；分层基线与基线文档入口已在 `docs/architecture/ownership.md`、`docs/api/http/README.md`、`docs/api/http/routes.md`。唯一需要注意的是 §9 的 14 处入链（`docs/product/assets/overview.md` 有 9 条指向 `PRD.md#L12/#L13`），删除前必须同步改这些链接 |
| `DEV.md`（44 行） | **部分覆盖（保留）** | 已提取：原入口→新所有者映射（§2 与 `ownership.md:15-17,24-26`）、设计决定（`ownership.md:28-31` + 架构门禁）、用户确认时间。**保留原因**：①`DEV.md:34` 是「Reference / Copy 两模式」的最后文字记录，而该能力已于 `0f35c74` 删除且无决定记录（B-1/C-1 未决）；②`DEV.md:32` 的 61 处理器分布是唯一的分模块计数快照；③`DEV.md:44` 的审查修正细节（`projects/schemas.py` 的 `name` 排除 + 观察器口径）在别处无记录。混合未决内容，**不可删除** |
| `TEST.md`（62 行） | **部分覆盖（保留）** | 已提取：2 项缺口及其闭合状态、真实宿主与多解释器验证范围、观察器命令。**保留原因**：①一次性运行证据（272/518/379/336/123、106 次请求、`.artifact/library-http-validation/*` 报告名）是唯一「何时在何环境验证过」的记录，仓库约定此类证据留在 Feature；②缺口 1/2 的发现与闭合时序只在此；③`docs/product/assets/overview.md` 有 5 条锚点入链（`TEST.md#L13/#L14/#L45/#L46`）依赖其行号。**删除会同时打断 5 条现行文档入链** |
| `assets/http-behavior.md`（75 行） | **部分覆盖（保留）** | 已提取：61 行 → 86 条机制的取代关系、复跑命令、1 行失效 / 2 节点改名 / 26 条新增未覆盖的差异清单。**保留原因**：60 条仍有效的「具体业务断言句 + 具名 pytest 节点」三元组在现行 docs 无等价物（`contracts.md` 是逐路由语义、`testing.md` 是文件级入口、观察器只有「到过某状态」）。若 B-2 选 A（不重建），退化为「唯一历史依据」，仍不宜在本轮删除 |
| `assets/` 目录（1 个 md，无其他附件） | 随其唯一文件，同上 | 无独立价值 |

**汇总：完全覆盖 1 / 部分覆盖 3 / 无法处置 0。**

## 9. 链接与迁移约束（搬迁或删除前必须处理）

| 约束 | 证据 | 影响 |
| --- | --- | --- |
| `docs/product/assets/overview.md` 有 **14 行、15 处**入链指向本源目录 | `grep -o` 统计：`PRD.md#L12`×7、`PRD.md#L13`×2、`TEST.md#L46`×2、`TEST.md#L45`、`TEST.md#L14`、`TEST.md#L13`；位于 `docs/product/assets/overview.md:19,32,34,49,50,52,54,55,66,77,88,103,122,124,133` | 一旦搬迁/改名/删除源目录，这 15 处全断，`tests/packaging/test_document_navigation.py:12-42` 必红。**本次归档刻意只新增 `completed/refactor/.../log.md`，不移动源文件**，因此现行链接当前仍全部有效 |
| 源目录内部已有 **6 条断链**（搬迁进 `archive/` 后未补 `../`） | `PRD.md:5`（2 条：`../../../docs/api/http/routes.md`、`contracts.md`）、`TEST.md:35`（1 条：`../../../docs/product/requirements.md`）、`TEST.md:62`（3 条：`../../../docs/api/http/contracts.md`、`../../../docs/development/{setup-and-testing,testing}.md`）；脚本 `exists()` 统计 6 失败；`DEV.md` 3 条均为同目录内链接，正常；`http-behavior.md` 无 md 链接 | 基线已有问题，非本轮引入；若主 Agent 搬迁目录可顺带一次性修正 |
| 归档 log 中的链接 | 新建 log 仅链接仓库内现存文件与新报告 | 已按 `test_document_navigation.py` 的 slug 规则书写纯文本路径 + 标准 md 链接 |

## 10. 未覆盖项与残余风险

1. **未运行任何测试/构建/前端用例**：§3、§4 的「已闭合/已实现」均为静态阅读 + 存在性验证，不等于通过；观察器实际是否 86/86、`AssetsLibrary.test.ts:835` 是否通过均未验证。
2. **61 行业务断言未逐行穷举**：只抽样 3 类（删除令牌、改名节点、退役路由），其余 ~57 行是否仍准确未核。
3. **未核 `tests/backend/**` 与本 Feature 的逐项对应**：`test_projects.py`、`test_managed_rename.py`、`test_subframe_groups.py`、`test_equipment*.py` 等存在，但其用例内容与归档断言的一一对应未做（归档 `TEST.md:44,48` 的数字未复跑）。
4. **`inventory.json` 为工作树快照**：86 条计数取自当前 `docs/api/inventory.json`；他人未提交改动可能影响重生成结果。
5. **`reference/ComfyUI_frontend` 未做无副本模拟**：C-3 的「干净克隆会红」是依据 `.gitignore:103` + 链接目标的推断，未在无该目录状态下执行校验脚本。
6. **C-4 属跨范围**：`feature-pipeline` 缺失只做提示，未深入调查该 skill 是被取代还是待建。

SELFAUDIT: 实际读 11/11 篇（必读 6 项 + 源目录 5 文件）（任务指定必读：AGENTS.md[两份，随上下文注入]、feature-lifespan SKILL.md、本 Feature log.md、guide_prompt-phase-02.md、report-01.md、report-01-archive-late.md 的 library-equipment-http 段；源目录 5 个文件 PRD/DEV/TEST/assets/http-behavior 全读；另读 docs 与代码若干辅助页）/归档目录已创建（completed/refactor/2026-12-01_素材设备HTTP分层/log.md，源文件 4+1 未移动未删除）/D 4 项（D-1…D-4）、B 2 项（B-1、B-2）、C 4 项（C-1…C-4，其中 C-4 跨范围）、A 2 项（A-1、A-2）/删除候选：完全覆盖 1、部分覆盖 3、无法处置 0/未覆盖项：未运行测试与构建、61 行业务断言未逐行穷举、tests/backend 逐项对应未核、干净克隆下 reference/ 缺失的链接验证未执行。
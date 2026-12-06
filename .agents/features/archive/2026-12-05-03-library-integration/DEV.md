# 素材库联调与 MCP 优化 — DEV

## 开发进度
| 需求 | 状态 | 下一步 |
| --- | --- | --- |
| R1 — 素材导入与管理 | 已实现 | 用户预览界面并依据反馈调整。 |
| R2 — 校准场与设备 | 已实现 | 用户预览界面并依据反馈调整。 |
| R3 — MCP Tool 职责与联调 | 已实现 | 按验证清单补充真实 Pi 其他业务场景。 |
| R4 — 拍摄预设 | 已实现 | 用户预览预设管理及应用。 |
| R5 — 项目管理 | 已实现 | 用户预览项目交互并核对反馈。 |

## R6 — MCP 内部结构分层

### 现状与目标
- 现状：`tools/catalog.py` 单文件 810 行、单函数 20 个 Tool，内联 12 个闭包；预览→确认→执行有三套实现；目标绑定有三种形态（其一调用 `CatalogHTTP._send` 私有方法，其一为死代码）；9 处分页样板重复；45 处 `INVALID_RESPONSE` 手工校验分布在 tools，`clients/equipment.py` 却已用 pydantic 校验同一类回执；`clients ⇄ runtime` 存在循环依赖；`READ/WRITE/DELETE/UNSET` 与输入别名重复定义；`src/astrophoto_mcp/api/` 为空目录。
- 目标依赖方向：`tools → operations → api → protocol`；`runtime`（runlog、connections、task_origins）为叶子，只被 server 与 protocol 引用。`tools` 内不允许分支、循环、`isinstance` 校验或状态读写。
- 分层判据：协议原语归 `protocol/`；与某个公开 API 形状绑定的适配、投影、回执校验归 `api/<域>/`；组合多个 API 调用或驱动确认状态机归 `operations/<域>/`；业务不变量归 astrophoto 领域层，本次不下沉新增规则。

### 阶段（实际执行顺序）
| 阶段 | 内容 | 验证 |
| --- | --- | --- |
| S0 | 先核对 `docs/api/inventory.json` 与 `tests/packaging/test_api_inventory.py` 的覆盖字段，补齐未冻结字段（工具描述）；不新增第二份长期基线 | 打包契约测试 |
| S1 | 删除死代码（`named_resource`、`tools/catalog.py` 局部 `target_binding`）、空 `api/` 目录、未用参数 | MCP 全量 + ruff |
| S2 | 新建 `protocol/`：注解、错误、payload 工具、命名归一、会话、分页、目标绑定、确认状态机 | MCP 全量 + 契约快照 |
| S3 | 新建 `api/`：传输基类、status/comfy/canvas/workflow、`library`/`equipment`/`projects` 三组 client/models/views | MCP 全量 |
| S4 | 新建 `operations/`：library、equipment、projects 三组编排 | MCP 全量 |
| S5 | `tools/` 按域拆分并压薄；输入 schema 拆到 `tools/schemas/` | MCP 全量 + 契约快照 |
| S6 | 任务来源记录改为显式依赖，删除中间件与 ContextVar；DB 位置与记录语义不变 | `test_http_sessions`、`test_target_discovery` |
| S7 | `scripts/api_inventory.py` 递归扫描，重生成 `docs/api/inventory.json` 与 `docs/api/mcp/*.md` | 打包契约 + 文档导航 |
| S8 | 文档与 Feature 记录同步；真实宿主重启与工具烟测 | 见 TEST |

### 技术决策
- 目标绑定统一为 `[base_url, storage_instance_id]` 两元素列表，与既有会话状态序列化一致；续页沿用 `api.status.target_binding` 的 `has_library` 语义，删除预览沿用原 `status` 载荷语义（`INSTANCE_IDENTITY_UNAVAILABLE`），不把网络失败改写成身份错误。
- 确认状态机统一为 `protocol/confirmations.py`（一个 TTL、一种过期比较、同一组错误码）；消息动词由调用方传入，保持现有错误码和可读性。
- `runtime/task_origins.py` 保留 sqlite 表结构、路径 `<data_home>/runtime/mcp/tasks.sqlite3` 和错误码；中间件与 ContextVar 改为 `TaskOrigins` 显式注入，避免 `api → runtime` 反向依赖。
- 注解按实际值保留：`equipment` 删除工具保留 `idempotentHint: False`，`workflow` 写入工具保留 `idempotentHint: True` 且无 `destructiveHint`。语义核查见待评估。
- 工具签名、docstring、每天注解、返回结构和错误码逐字保留；接口清单的 `source`/`source_line` 允许随文件移动变化，其余字段必须一致。

### 执行结果
- S0–S8 全部完成。MCP 全量 371 passed，打包契约 26 passed，ruff 通过，接口清单与 MCP 参考已重生成。
- 契约回归沿用 `docs/api/inventory.json` 与 `tests/packaging/test_api_inventory.py`，补充冻结 `description` 与 `title`；未新增第二份长期快照。重新生成时 `library_find_calibration` 的枚举顺序由快照中的 `bias,flat` 变为当前代码的 `flat,bias`，取值集合、约束和描述未变；契约测试按集合比较。
- 实现判断：`TechnicalFields` 与 `TECHNICAL_FIELDS` 定义在 `api/equipment/models.py`，因为公开 API 技术字段集合与工具输入必须同源；`tools/schemas/equipment.py` 只引用。`tools/schemas/shared.py` 收纳 library、projects、equipment_groups 共用的 `Name`、`Notes`、`Limit`、`LogicalPath`、`DatedSort`。
- 实现判断：`LibraryClient` 包装 `LibraryAPI`，保留按名称查询与导入提交的编排边界；`EquipmentAPI` 与 `ProjectAPI` 由 operations 直接使用。
- 实现判断：删除 `ImportOrigins` 中间件与两个 `ContextVar`，改为 `runtime/task_origins.py` 的 `TaskOrigins` 显式注入；`tasks.sqlite3` 路径 `<data_home>/runtime/mcp/tasks.sqlite3`、表结构、冲突和不可用错误码保持不变。自动发现模式仍只在 `host_instance_id` 存在时启用。
- 集体回归：与 HEAD 基线比对，素材/设备/删除的既有失败集合一致（设备公开 API 7 项、素材与删除 13 项）。当前工作树同时存在其他 Chat 未提交的 `astrophoto/` 修改（`astrophoto/api/dispatch.py` 等），使 6 个简易 runtime 集成测试失败；本次未改 `astrophoto/`，该差异不属于 MCP 分层，未在本轮处理。
- 真实宿主：重启 8188 测试宿主（数据根 `.artifact/pi-test-data/library-546109d078ce4aaeaeb2d5b8ef2941a1/data`，实例 `bfbd1efa-…`），MCP 8765 正常；分类 8 个、library 20 个工具，`connection_status` ready，素材/设备/组合/项目列表可用，未知导入任务返回 `TASK_ORIGIN_UNKNOWN`，设备与预设创建、影响预览、确认删除，以及项目建目录、读取、影响预览、删除均通过。

### 待评估
- WRITE/DELETE 注解语义逐项核查（本次仅保留现状）。
- 契约回归的长期形态：是否需要在 `docs/api/inventory.json` 之外增加行为断言以外的快照。

## 实施顺序
1. 盘点前端、领域、数据库、API、MCP、测试和其他活动 Feature；核对预设表契约和文件名辅助。
2. 设备与预设：字段、快照、预设及生命周期；用户确认可见方案后实施界面。
3. 素材：文件名辅助、Collection 参数、导入冲突、预设、批量操作及项目关联。
4. 校准：适用关系、类型匹配提示、状态记录、批量绑定和解除。
5. 项目：补齐项目树、引用、重命名与删除影响。
6. MCP 随各业务同步接入和验证，整理职责，最终跨领域联调。
7. 相关自动化、真实 ComfyUI 与 Pi 联调，用户自行预览确认界面。

## 关键位置与技术发现
- 素材与项目：frontend/src/features/assets/、astrophoto/assets/、astrophoto/database/catalog_models.py、docs/domains/assets.md。
- 设备与校准：frontend/src/features/equipment/、frontend/src/features/assets/CatalogCalibration.vue、astrophoto/equipment/、astrophoto/assets/catalog/。
- MCP：mcp/src/astrophoto_mcp/{protocol,api,operations,tools,runtime}/；`server.py` 只装配，`tools/` 只声明，逐项区分协议适配与领域规则。任务来源索引仍在 `runtime/task_origins.py`，数据库路径与记录语义不变。
- 产品场景：docs/product/场景/素材设备预设与项目.md；职责：docs/architecture/ownership.md。
- 当前单帧表记录身份、Collection 和顺序，拍摄参数归 Collection。不要实施用户后来撤销的单帧参数保存。
- 用户撤销导入辅助对 FITS 元数据的读取和写入需求；之前的读取方案研究保留为历史，不再作为开发或验证任务。
- 预设采用独立表，去重实现待设计；其他活动 Feature 正推进数据目录和 MCP 生命周期，实施前重读共享文档与工作树。

## 修改记录
- 初始化 PRD.md、DEV.md、TEST.md。
- 整理已确认需求、顺序及验证场景至 PRD.md、DEV.md、TEST.md 和 docs/assets-projects.md、docs/equipment-presets.md、docs/calibration.md、docs/mcp-integration.md；未修改业务代码。
- 盘点设备及预设现状，记录 docs/inventory-equipment-presets.md；在 docs/equipment-presets.md 确认未知值只等于未知，并更新 PRD.md 待评估事项。
- 按用户决定明确视频暂不新增拍摄参数或参与预设：docs/equipment-presets.md、docs/inventory-equipment-presets.md。
- 按用户决定明确主帧可单独选择相机使用预设；盘点 FITS 元数据及两类导入入口：docs/equipment-presets.md、docs/inventory-fits-import.md。
- 对照目标只读盘点素材、校准、项目与 MCP：docs/inventory-library-calibration-projects.md；未运行测试或修改业务代码。
- 用户确认预设采用独立数据库表，更新 PRD.md、DEV.md、docs/equipment-presets.md、docs/inventory-equipment-presets.md；去重实现待设计。
- 研究 FITS 确认前读取选项及合成样例限制：docs/inventory-fits-import.md；尚未决定方案。
- 按用户决定记录浏览器 FITS 预检优先按需读取部分内容：docs/assets-projects.md、docs/inventory-fits-import.md；未确定具体实现。
- 用户确定重复文件先按文件信息筛选再比较候选内容，更新 docs/assets-projects.md；候选条件与性能待评估。
- 按用户决定以文件名和大小筛选重复候选，再比较内容，记录可能漏报重命名文件：docs/assets-projects.md。
- 补充设备字段、组合、素材快照及预设的前端/API/数据库/MCP/测试矩阵：docs/inventory-equipment-presets.md。
- 用户撤销重复文件内容检查及提示，不以内容重复阻止或询问；文件路径冲突和安全一致性校验保留。更新 PRD.md、DEV.md、TEST.md、docs/assets-projects.md。
- 用户确认图像结果无设备组合时可单独选择相机预设：docs/equipment-presets.md、PRD.md。
- 用户确认主帧和图像结果有设备组合时使用组合中的相机：docs/equipment-presets.md。
- 补充素材、筛选、校准和项目的跨层对应矩阵：docs/inventory-library-calibration-projects.md；未经测试或真实宿主验证。
- 用户决定导入时无法读到 Binning 默认 1×1；更新 docs/assets-projects.md，显式未知及各入口契约待核对。
- 用户确认只有系统默认 Binning 1×1 时不自动收录预设，更新 docs/equipment-presets.md、TEST.md；默认与用户确认的识别方式待设计。
- 用户决定 FITS 相机型号对应多台设备时提示用户选择；Collection 的设备组合入口仍须保持一致：docs/assets-projects.md。
- 用户明确元数据和设备匹配仅辅助填写，导入交互应连贯、避免逐项打断；更新 PRD.md、docs/assets-projects.md，具体方案待设计。
- 依据用户要求按七步汇总现状和分阶段实施建议：docs/staged-recommendation.md；本轮为规划，未修改业务代码。
- 用户取消导入时 FITS 元数据读取和写入，改为仅按文件名辅助；更新 PRD.md、DEV.md、TEST.md、docs/assets-projects.md、docs/staged-recommendation.md 和盘点记录。
- 继续核对七步现状、活动 Feature 集成和测试入口，新增 docs/seven-step-inventory.md；为只读盘点及建议，未执行测试或更改业务代码。
- 按用户要求确定七步实施方向与验收边界，常规技术细节由实施者处理：docs/staged-recommendation.md；未修改业务代码。
- 实施前只读审阅七步规划及并行 Feature 依赖，确认用户可见界面须先获具体方案确认：docs/staged-recommendation.md；未修改业务代码或运行测试。
- 根据用户问题细化前端、后端与 MCP 的职责、Tool 调整及业务调用示例：docs/three-tier-design.md；仅为规划，未修改业务代码。
- 用户明确业务实现优先放在 astrophoto，MCP tools 只做轻量适配；以 project_get 的项目、路径、素材查询为例细化后端统一用例和协议边界：docs/three-tier-design.md、docs/mcp-integration.md。
- 规划全面梳理相关 MCP Tool，明确 astrophoto 业务下沉、协议边界和三端联调步骤：docs/full-implementation-plan.md；本轮未修改业务代码或运行测试。
- 根据用户授权由主 Agent 确定前端设计，记录 docs/frontend-design.md；真实宿主预览仍待用户确认。
- 根据用户反馈调整侧栏风格并复用宿主通知：frontend/src/features/assets/AssetFilterPopover.vue、AssetsPanel.vue、AdvancedFilters.vue、BatchActions.vue、DirectImportProgress.vue、assets.css、frontend/src/features/equipment/CameraPresets.vue、frontend/src/features/library/components/equipment.css、frontend/src/i18n/locales/{zh,en}/assets.json；记录 docs/frontend-design.md。

## 本轮修改记录（MCP 结构分层）
- 新增协议原语 `protocol/{annotations,errors,payloads,naming,session,pagination,targets→api/status,confirmations}.py`；删除 `runtime/{continuation,session,project_read,import_origins}.py`。
- 新增适配层 `api/{http,status}.py` 与 `api/{library,equipment,projects}/{client,models,views}.py`；删除 `clients/`。`disclosure.py` 改名为 `discovery.py`。
- 新增编排层 `operations/{library,equipment,projects}/`；`tools/` 拆为 `tools/library/`、`tools/equipment.py`、`tools/equipment_groups.py`、`tools/projects.py` 与 `tools/schemas/`。
- `server.py` 按域装配并注入 `TaskOrigins`；`scripts/api_inventory.py` 递归扫描 tools，重生成 `docs/api/inventory.json` 与 `docs/api/mcp/*.md`。
- 测试同步新接缝：mcp/tests 与 tests/integration 的导入和 monkeypatch 目标；`tests/packaging/test_api_inventory.py` 冻结描述与标题。
- 文档：`docs/architecture/ownership.md`、`docs/development/setup-and-testing.md`、`docs/product/{memory,skills,system,workflow}/overview.md`、`docs/product/场景/素材设备预设与项目.md` 的源码链接指向新路径。

## 本轮实现位置（MCP 结构分层）
- 协议层：mcp/src/astrophoto_mcp/protocol/{annotations,errors,payloads,naming,session,pagination,targets,confirmations}.py。
- 适配层：mcp/src/astrophoto_mcp/api/{http,status,contracts,errors,comfy,canvas,workflow}.py 及 library/、equipment/、projects/ 三组 client、models、views。
- 编排层：mcp/src/astrophoto_mcp/operations/{library,equipment,projects}/。
- 工具层：mcp/src/astrophoto_mcp/tools/{schemas/,library/,equipment.py,equipment_groups.py,projects.py}。
- 运行时：mcp/src/astrophoto_mcp/runtime/{task_origins,connections,runlog}.py；`runtime/continuation.py`、`runtime/session.py`、`runtime/project_read.py`、`runtime/import_origins.py`、`clients/`、`disclosure.py` 迁出或删除。
- 清单与文档：scripts/api_inventory.py、docs/api/inventory.json、docs/api/mcp/*.md、docs/architecture/ownership.md、mcp/README.md。

## 本轮实现位置
- R1/R4：设备与独立预设、素材导入和批量用例：astrophoto/equipment/devices/、astrophoto/equipment/impact.py、astrophoto/database/equipment_models.py、astrophoto/database/catalog_models.py、astrophoto/assets/imports/、direct_imports/、library/batch.py、library/named.py、catalog/；预设和素材测试位于 tests/backend/ 与 tests/integration/。
- R2：校准候选、按名称及批量绑定、差异及确认令牌：astrophoto/assets/catalog/、astrophoto/database/catalog_models.py、tests/backend/test_calibration_*.py、tests/integration/test_photography_library.py。
- R3/R5：项目查询、目录内引用唯一、删除影响重核及 MCP Tool 业务下沉：astrophoto/assets/projects/、mcp/src/astrophoto_mcp/tools/{projects,catalog,equipment}.py、mcp/src/astrophoto_mcp/clients/、mcp/src/astrophoto_mcp/runtime/project_read.py；相关 MCP 及集成测试同步更新。
- 前端：frontend/src/features/assets/、frontend/src/features/equipment/、frontend/src/features/library/、frontend/src/i18n/locales/{zh,en}/、frontend/tests/components/{AssetsLibrary,Library}.test.ts；监听构建更新 js/main.js 与 js/assets/main.css。
- 长期契约与清单：docs/domains/{assets,equipment}.md、docs/api/http/、docs/api/mcp/、docs/api/inventory.json、tests/packaging/test_api_inventory.py。Pi 联调工具本地标识及测试：benchmark/checks/pi_astrophoto.py、benchmark/checks/test_pi_astrophoto.py。
- 部分领域和 API 文件原有其他活动 Feature 的未提交修改，本轮在共享工作树上增量集成；详细归属以实际变更及各 Feature 文档核对。
- 真实 MCP 联调发现设备删除影响包含已删除组合，更新 astrophoto/equipment/impact.py 及设备查询与测试；修复后宿主重启和复测待完成。

- 修正跨端复核中的校准候选字段详情、批量解除预览及失败计数、按相机身份筛选历史素材：astrophoto/assets/catalog/{schemas,queries}.py、frontend/src/features/assets/{ImportAssets.vue,BatchActions.vue,AdvancedFilters.vue,advancedQuery.ts,AssetsPanel.vue}、相关测试。
- 最终界面按需显示批量选择、在现有筛选弹层显示高级条件，并补充设备/预设与批量结果的宿主通知：frontend/src/features/assets/、frontend/src/features/equipment/、frontend/src/features/library/、frontend/src/i18n/locales/{zh,en}/、frontend/tests/components/{AssetsLibrary,Library}.test.ts；真实界面用户确认仍待完成。

## 归档交接（2026-12-05）

归档时 R1–R5 记录为已实现；真实用户界面与 Pi 多业务场景仍需确认，其他未执行项目和限制以 TEST.md 为准。 用户已确认保留未完成事项并归档；本次未重新执行完整 Feature 测试或将未验收项目标为通过。

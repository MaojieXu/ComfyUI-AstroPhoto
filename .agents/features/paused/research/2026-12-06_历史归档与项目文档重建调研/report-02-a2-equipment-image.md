# 第二轮子报告 A2：设备与图像数据接入（F2）

| 项 | 值 |
| --- | --- |
| 角色 | 第二轮只读调查员 + 归档执行者（Pi scout 子 Agent，非主 Agent） |
| **实际模型（必须披露）** | 会话环境实测 `PI_PROVIDER=opencode-go`、`PI_MODEL=deepseek-v4.1-flash`、`PI_REASONING_LEVEL=high`。**不是**非 flash 的「DeepSeek V4.1 High」，本轮未冒充；与第一轮 `report-01.md` §0 披露的值相同 |
| 调查日期 | 任务声明 2026-12-06。会话文件路径时间戳为 `2026-12-07T00-54-55`（`PI_SESSION_FILE`），两者差异属本机时钟/UTC 口径，未据此改变日期标注 |
| Git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（`Update AstroPhoto workspace`，分支 `main`） |
| 工作树既有改动（**不归因于本轮**） | `D .agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；`?? .agents/features/archive/2026-12-05-01-standardization/`；`?? .agents/features/archive/completed/`（内含其他子 Agent 本轮新建的归档）；`?? .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`；`?? .agents/skills/feature-lifespan/` |
| 本轮实际写入（仅 2 个路径） | ①本报告（写入运行器指定输出路径 `…/subagent-artifacts/outputs/call_e6c75f470e874a95a2bd5ec2/a2-equipment.md`，见文末说明）；②`.agents/features/archive/completed/feature/2026-11-22_设备与图像数据接入/log.md`（新建，161 行，目标目录此前不存在，未覆盖任何文件） |
| 未做 | 未修改 `docs/`、`astrophoto/`、`frontend/`、`tests/`、其他归档或其他 Feature 文件；未执行 git 写操作；**未运行 pytest / vitest / 构建 / 宿主脚本**；未删除任何文件 |
| 只读工具 | `read` / `grep` / `find` / `ls`，以及只读 `git log`、`git show`、`git cat-file` |

> 输出路径说明：运行器把本轮产物定向到 `subagent-artifacts/…/a2-equipment.md`，且声明该路径为本轮权威输出，故报告只写在此处。仓库内预期位置 `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-02-a2-equipment-image.md` 本轮**未写入**（对同一内容做第二份写入会超出「只允许写两个路径」的约束）。需由主 Agent 按既有做法以不覆盖方式复制入该目录。

## 1. 覆盖与读取清单

源目录：`.agents/features/archive/2026-11-22-02-equipment-image-data-integration/`，共 **26 个文件**（11 篇 Markdown / 1 篇 TXT / 4 个 JSON / 2 张 PNG / 8 份 JUnit XML），Markdown 1,985 行。

| 文件 | 行 | 读取方式 | 覆盖 |
| --- | --- | --- | --- |
| `00_FEATURE_INDEX.md` | 47 | 全文 | 通读 |
| `01_PRD.md` | 213 | 全文 | 通读（FR-01～FR-07、D-01～D-19、Q-01～Q-04、AC-01～AC-28） |
| `02_UXUI.md` | 23 | 全文 | 通读 |
| `03_TECH.md` | 132 | 全文 | 通读（含 SPEC-001 C / Q-04 A 两节） |
| `04_DEV_LOG.md` | 489 | 全文（两次读取） | 通读（DEV-001～123） |
| `05_TEST_PLAN.md` | 751 | 结构 + 关键节（§1、§8 映射表 `:638-661`、§12 修订历史 `:726-739`、§13 Open Decisions `:740-751`、52 个 TC 标题与行号） | **部分**（约 1/5 正文字义；TC 逐条输入/预期未读） |
| `06_TEST_REPORT.md` | 234 | 全文 | 通读 |
| `07_CLOSE.md` | 36 | 全文 | 通读 |
| `assets/reviews/REVIEW-001.txt` | 223 | 全文（两次读取） | 通读（F-01～F-06、D-01～D-04、T-01～T-07、Q-01～Q-03 核对） |
| `assets/test-runs/RUN-001/environment.md`、`RUN-003/environment.md`、`RUN-003/host-restart.md` | 25 / 34 / 1 | 未读 | 仅清点 |
| `DEV_117_REVIEW_INPUTS.json`(936) `DEV_118_FIX_INPUTS.json`(129) `REMEDIATION_INPUTS.json`(550) `REVIEW_INPUTS.json`(635) | — | 头部 400 字节 | 仅清点（确认为「文件 → SHA-256」审查清单，绑定 `1772bd5` 工作树） |
| `assets/observations/{storage-drive-root,storage-path-conflict}.png` | — | 未打开 | 仅清点（76 KB / 126 KB） |
| `assets/test-runs/RUN-00{1,2,3}/*.xml`（8 份） | — | 未读 | 仅清点（计数经 `06_TEST_REPORT.md:208-214` 转述） |

**统计口径更正（第一轮）**：`report-01.md:78` 记 F2 为「11 md / 1,985 行 / 12 附件」，`report-01-archive-early.md:29` 记 15 附件 + 4 个 `*_INPUTS.json`。实测非 Markdown 附件为 **15**（2 PNG + 1 TXT + 8 XML + 4 JSON），加 11 篇 Markdown 共 26 个文件；「12」应为笔误。F2 自身 11 篇 1,985 行口径正确。

**代码与文档核对范围**（全部为静态阅读，附行号）：`astrophoto/assets/catalog/{rules,service,planning,writes,queries}.py`、`astrophoto/assets/imports/{service,intake,schemas}.py`、`astrophoto/assets/direct_imports/`、`astrophoto/assets/projects/{service,tree}.py`、`astrophoto/assets/groups/writes.py`、`astrophoto/assets/library/{locations,fits_routes}.py`、`astrophoto/assets/fits.py`、`astrophoto/database/{models,catalog_models,equipment_models,library_models,manager}.py`、`astrophoto/equipment/{rules,snapshots,queries}.py`、`astrophoto/equipment/{devices,trains}/*`、`astrophoto/storage/{manager,config,locations}.py`、`astrophoto/api/{routes,security,contract}.py`、`astrophoto/core/error_catalog.py`、`docs/domains/{assets,equipment,storage}.md`、`docs/product/{requirements.md,assets/overview.md}`、`docs/architecture/frontend.md`、`mcp/src/astrophoto_mcp/{discovery.py,tools/*}`、`frontend/src/features/{assets,equipment}/**`、`frontend/src/i18n/locales/{zh,en}/*.json`、`tests/{backend,integration}/*`（重点用例）。

## 2. 源 → 功能点 → 处置映射

| 源（行） | 功能点 | 现行承载 / 事实 | 处置 |
| --- | --- | --- | --- |
| `01_PRD.md:33-45` FR-01、`:138,147` D-07/D-08、`:41` AC-17 | 设备页命名、分组表单、CRUD/归档/删除、重名 | 命名与 CRUD 仍有效（`docs/domains/equipment.md:11-21`、`astrophoto/equipment/**`）；**表单分组已变**（`frontend/src/features/equipment/pages/EquipmentForm.tsx:30-51` 两 fieldset，无折叠）；类型 **五类**（`astrophoto/database/equipment_models.py:44`）而非四类 | 归档；分组差异 → **B-3**；类型计数 → 历史过期 |
| `01_PRD.md:47-52` FR-02、`:194` Q-02 B | 组合不完整配置、`published` 判定、删除隐藏+释放名称+保留引用 | 一致：`astrophoto/equipment/trains/queries.py:14-18,22,49-53,61`、`trains/writes.py:21`、`tests/integration/test_equipment_api.py:228-273`；规则已写入 `docs/domains/equipment.md:14,16,43` | **已完成，文档已同步** |
| `01_PRD.md:54-81` FR-03、`:141-146` D-09～D-14 | 项目虚拟树、添加已登记素材、两个标签、顶部菜单移除、单张/批量导入、隐藏策略摘要 | 项目树与两标签有效（`astrophoto/assets/projects/**`、`frontend/src/features/assets/AssetsPanel.vue:36`）；导入改为单一入口（`AssetsPanel.vue:340`、`ImportAssets.vue:374-375,429-431`）；**「导入策略/首选位置」设置项已不存在**（`astrophoto/storage/config.py:81-95` 无该字段） | 归档；入口与策略差异 → **B-4** |
| `01_PRD.md:83-91` FR-04、`:191,195,201` Q-01/Q-03、`:197` Q-04 A、`03_TECH.md:33-46,62-132` | MCP CRUD、聊天内分组提案、`requires_new_approval`、`skipped_assets`、提案 TTL 100/24h/30min | MCP CRUD 有效（18 个 `equipment_*`/`optical_train_*` 工具）；**提案/审批体系已移除**：`agent-imports`/`elicit`/`requires_new_approval`/`skipped_assets` 全仓零命中；`git log -S` 显示仅 `268d568`（增）与 `be64ef6`（删）；F3 明记 2026-11-23 用户确认舍弃（`2026-11-24-03-…/01_PRD.md:139`、其 `04_DEV_LOG.md:266-272`） | **已放弃（有取代决定）** → 归档 |
| `01_PRD.md:93-103` FR-05、`:169-171` D-18、`:101` AC-28 | 受管布局、Copy/Reference、子帧成组、多盘直写 | Copy 仍有效（`astrophoto/assets/imports/service.py:19,551-613`、`astrophoto/storage/import_planner.py`）；**Reference 模式已删除且无决定记录**（`git show 6fb8274:astrophoto/database/models.py:36-54` 存在 `storage_mode='external_reference'`/`external_path`，`68db496` 移除；现行 `astrophoto/database/models.py:40-48` 仅受管列） | 归档；Reference → **A-2 + B-1** |
| `01_PRD.md:105-110` FR-06、`03_TECH.md:11` | Alembic 0001–0004 与旧库升级 | 已删：`SCHEMA_REVISION = 1` + `create_all`，无 `migrations/`（`astrophoto/database/manager.py`）；不兼容即 `DEV_SCHEMA_RESET_REQUIRED`（`docs/domains/equipment.md:31`） | **已放弃（被 v1 基线取代）** |
| `01_PRD.md:112-119` FR-07 | 位置列表、删除迁移、最后位置保护 | 仍有效（`astrophoto/storage/locations.py`、`docs/domains/storage.md:15`） | 已完成 |
| `01_PRD.md:14`、`03_TECH.md:8,46` | 两组工具分别授权、独立设备写入凭据、专用审批凭据 | **已放弃**：本机可信直连 + 请求头策略（`astrophoto/api/security.py:47-82`），F4 2026-11-25 取消业务 token 与聊天审批（`2026-11-25-04-agent-asset-management/01_PRD.md:45-47`）；`tests/integration/test_equipment_api.py:228` 用例名即「without credentials or delete approval」 | 已放弃 |
| `01_PRD.md:124`、`03_TECH.md:6` | 宿主 `on_load` 自动初始化存储与库 | 改为前端开库 `POST /storage/open` + 生命周期（`docs/domains/storage.md:17`） | 已放弃（report-01 CON-23） |
| `01_PRD.md:121-126`（FITS 边界相关）、`03_TECH.md:45` Q-03「读取 FITS 头作为候选证据」 | FITS 读取边界与「元数据识别」立场 | 现行边界：只读 memmap、`do_not_scale_image_data=True`、`verify("exception")`、前后指纹不一致即 `SOURCE_CHANGED`、单图 HDU（mono/RGB）（`astrophoto/assets/fits.py:32-41,51-88`）；`inspect_fits` 只被预览与 Siril 节点调用（`astrophoto/workflow/preview/*`、`extension/siril/nodes/*`），**导入/分类不读头识别或预填**（`EXPTIME` 全仓仅 `fits.py:70` 元数据白名单） | 「读头作候选证据」已放弃；现行边界记入归档 |
| `06_TEST_REPORT.md`、`assets/test-runs/**` | RUN-001～003 与 45/54 TC | 历史记录（`06_TEST_REPORT.md:50-92,97-103,201-229`）；对应测试文件 `tests/integration/test_agent_imports.py`、`tests/backend/test_agent_import_plan.py` 已不存在；`tests/integration/test_photography_library.py:2201`（FITS 字节与 9 个头字段）仍在 | 历史证据保留 |
| `assets/reviews/REVIEW-001.txt` | 独立审查 F-01～F-06、D-01～D-04 | D-01（组合删除）/D-02（重名保护）由 DEV-115/DEV-117 修复；D-03（审批决策入口）随审批体系移除而失去对象；F-01～F-06 属直传/任务面，本轮未复核 | 保留；未复核项列入归档「未完成事项」 |

## 3. 分类清单（A / B / C / D）

### A. 已有决定但文档未同步（2 项）

| # | 事项 | 决定 / 代码事实 | 文档现状（需同步处） | 交叉 |
| --- | --- | --- | --- | --- |
| A-1 | **校准温差判据** | 现行参与比较且 ±1°C：`astrophoto/assets/catalog/rules.py:105,120`；用例 `tests/backend/test_calibration_rules.py:16-37`（-10 vs -9 → `match`，-10 vs -8.99 → `difference`，`None` → `unknown`） | `docs/domains/assets.md:33` 已写「温差不超过 1°C 视为匹配」，但 `docs/product/assets/overview.md:100` 仍写「温度保存但不参与当前比较」——同一仓库两说 | 决定链：本 Feature `03_TECH.md:45` 引用「温度差异规则」→ 2026-11-22/23 用户确认 ±1°C（`2026-11-24-03-…/04_DEV_LOG.md:235-237` DEV-036）→ 同日撤销（`:273-277` DEV-042）→ 2026-12-05 素材库联调恢复 ±1°C（`2026-12-05-03-library-integration/docs/calibration.md:22`）。**已由同轮 a3 子报告与 `archive/completed/feature/2026-11-24_素材设备与存储整合/log.md:46` 记为同一 A 类项，勿重复计数** |
| A-2 | **素材位置的「引用（登记不复制）」语义** | 现行只有受管副本：`astrophoto/database/models.py:40-48`（`workspace_id`+`relative_key`，无外部路径列）；导入一律 `stage_copy`+`publish_object`（`astrophoto/assets/imports/service.py:19,551-613`） | `docs/domains/storage.md:81`「登记后的引用指向原始文件绝对路径」与 `docs/domains/equipment.md:36`「`asset_locations` … 受管/引用位置」仍按旧模型描述；`docs/product/requirements.md:53`、`docs/product/assets/overview.md:44,58` 则称「不支持引用导入」 | 移除发生在 `68db496`（2026-12-02「Refactor asset services…」），**无 PRD/DEV 决定记录**；同轮 a11 报告把该变化归于 `0f35c74`，本轮 `git log -S"external_reference"` 指向 `68db496`，请主 Agent 交叉核对提交归属 |

### B. 确需用户选择（4 项）

| # | 事项 | 证据 | 影响 | 可选方案与建议 |
| --- | --- | --- | --- | --- |
| B-1 | **「引用导入」是否作为目标能力** | A-2 证据；本 Feature `01_PRD.md:97` AC-09 曾要求「分别登记一份 Copy 素材、一份 Reference 素材」，`03_TECH.md:10` 有对应设计 | 决定文档侧怎么写：删表述，或立项恢复能力 | A 删两处表述以代码为准（低成本）；B 立为目标能力（需数据模型迁移 + 全仓导入链改造，成本高）。建议 A，并在 `docs/product/requirements.md:53` 补一句「引用模式已于 2026-12-02 移除，无决定记录」（保留 was-not-decided 的事实） |
| B-2 | **项目内「同一素材只能引用一次」是否仍成立** | 本 Feature `01_PRD.md:64` 需求「同一项目内不得重复引用同一素材，跨项目可重复」；现行按父文件夹去重：`astrophoto/assets/projects/service.py:113-114`（`(parent_id, kind, resource_id)` 冲突）、唯一索引 `astrophoto/database/catalog_models.py:170`、用例 `tests/backend/test_projects.py:85`「references are unique per folder」 | 同一素材现可出现在同一项目的不同文件夹；`docs/domains/assets.md` 未描述该规则（`:59` 只说「核对…重复引用」） | A 接受现状并在 `docs/domains/assets.md` 补一句；B 恢复项目级唯一（后端改动 + 迁移 + 用例）。建议 A（现状有用例与索引支撑，且更贴合「项目是逻辑树」的目标） |
| B-3 | **设备表单「基础/高级折叠」是否仍要求** | 已确认 D-08/AC-17（`01_PRD.md:41,147`）；现状两个 fieldset「basics」「specs」，无折叠（`frontend/src/features/equipment/pages/EquipmentForm.tsx:30-51`），类型专属字段表 `frontend/src/features/equipment/components/deviceSpecifications.ts:3-11` | 用户按 AC-17 验收会失败；`docs/domains/equipment.md:12` 未主张分组，无文档冲突 | A 接受现状（只更新归档，不动代码）；B 恢复折叠（前端改动 + 组件用例 + 宿主脚本）。建议 A，并由主 Agent 在需要时走 `comfy-frontend` 流程确认 |
| B-4 | **「单张 / 批量导入」两个入口是否仍要求** | 已确认 D-10（`01_PRD.md:72,145`）；现状单一「导入素材」按钮（`frontend/src/features/assets/AssetsPanel.vue:340`）+ 页内多选/目录与项目下拉（`ImportAssets.vue:374-375,429-431`）；`assetLibrary.importSingle/importBatch` 为无引用死键（`frontend/src/i18n/locales/zh/assets.json:271-272`） | 归档的 AC-19 断言（两入口分别进入）无法重放 | A 接受现状并为 AC-19 记「已被统一入口取代」；B 恢复两入口。建议 A |

### C. 证据不足需继续调查（4 项）

| # | 事项 | 已知 | 缺什么 | 建议调查方式 |
| --- | --- | --- | --- | --- |
| C-1 | **`68db496` 移除 Reference 模式的完整范围** | 已确认 `astrophoto/database/models.py` 的 `storage_mode`/`external_path`/`external_key`/`external_collection_id` 被删除；`assetLibrary.referencePicker`/`referencePickerSingle` 为无引用死键（`frontend/src/i18n/locales/zh/assets.json:276-277`） | 是否同时删除了设置项、MCP 工具、测试与文档段落；有无未归档的决定窗口 | `git show 68db496 --stat` 与逐文件 `git show`；核对 `2026-12-01-01-library-equipment-http` 归档中的 Reference 章节 |
| C-2 | **死翻译键是否尚有动态引用** | `assetLibrary.calibration`（`:163`）、`importSingle/importBatch`（`:271-272`）、`referencePicker*`（`:276-277`）在 `frontend/src` 内 grep 无引用 | 是否存在拼接键名（`'assetLibrary.' + …`）或 Bundle 内动态取用 | 用 `frontend/src` 全量 grep 模板字符串拼接；跑 `pnpm -C frontend lint`（本轮禁止运行） |
| C-3 | **F2 归档 52 个 TC 与现行测试的对应** | 仅核对 3 个：`test_copy_import_preserves_fits_bytes_and_scientific_headers` 仍在（`tests/integration/test_photography_library.py:2201`）；`test_agent_imports.py`、`test_agent_import_plan.py` 已不存在 | 其余 TC 所引测试节点是否仍存在/改名 | 以 `05_TEST_PLAN.md:638-661` 的映射表逐节点 `git grep` |
| C-4 | **REVIEW-001 F-01～F-06 的现行状态** | F-01/F-03/F-04/F-05 涉及直传失败终态、`publish_stat`、`.staging` 残留、唯一约束 500；`astrophoto/assets/direct_imports/{service,routes,queries}.py` 现仍在 | 这些缺陷是否已被后续重构修复（提交 `68db496`、`0f35c74` 改动面较大） | 逐条对照 REVIEW-001 位置与现行 `direct_imports/service.py`，或用例检索「partial/abandoned/staging」 |

### D. 已明确完成或已放弃（5 项）

| # | 事项 | 类型 | 决定/事实证据 |
| --- | --- | --- | --- |
| D-1 | **Feature 整体按例外关闭** | 已完成 | 用户 2026-11-22 明确接受剩余缺口（`07_CLOSE.md:36`、`06_TEST_REPORT.md:232-234`）；结论 `Accepted with Exceptions`，测试结论仍 `INCOMPLETE`（`06_TEST_REPORT.md:13`）；交付提交 `268d568`（2026-11-22） |
| D-2 | **Agent 混合分组提案 / 聊天审批 / `requires_new_approval` / `skipped_assets` / 提案 TTL** | 已放弃 | 2026-11-23 用户确认舍弃（`2026-11-24-03-…/01_PRD.md:139`、`04_DEV_LOG.md:266-272` DEV-041）；代码 `git log -S` 仅 `268d568` 增、`be64ef6` 删；全仓零命中 |
| D-3 | **Alembic 迁移链 0001–0004 与「旧库升级」验收** | 已放弃 | 现 `SCHEMA_REVISION = 1` + `create_all`（`astrophoto/database/manager.py`），无 `migrations/`；`docs/domains/equipment.md:31` |
| D-4 | **两组工具分别授权 / 独立设备写入凭据 / 专用审批凭据 / 秘密只在进程间** | 已放弃 | F4 2026-11-25 本机可信直连（`2026-11-25-04-agent-asset-management/01_PRD.md:45-47`）；现行 `astrophoto/api/security.py:47-82` 无业务 token |
| D-5 | **宿主 `on_load` 自动初始化存储与业务库** | 已放弃 | 改为前端开库 `POST /storage/open`（`docs/domains/storage.md:17`、`astrophoto/storage/routes.py`） |

## 4. 归档摘要（已执行）

- 目标：`.agents/features/archive/completed/feature/2026-11-22_设备与图像数据接入/log.md`（新建，**161 行**）。
- 判定依据：`07_CLOSE.md:3,36` 有明确关闭决定 + 用户接受例外记录 → `completed`/`feature`；不含「状态/范围/依据不明」情形，故未留在 B/C。质量结论 `INCOMPLETE` 已在「当前状态」首段显式标注，未写成通过。
- 章节完整性：标题、当前状态（状态/范围/实际结果/未完成事项 6 条）、当前需求（R1～R7 + 继承约束）、方案与决策（28 条，均带决定时间与源行号 + 现行状态）、验收场景（S1～S10，逐条区分「归档时实际状态」与「2026-12-06 静态复核」）、影响文件（历史/归档分列，源→目标映射）、关键变化（历史日期与 2026-12-06 分列）。
- 交叉去重：素材/校准/项目领域规则指向同级归档 `archive/completed/feature/2026-11-24_素材设备与存储整合/log.md`，未重复维护；A-1（温差）与 B-1（Reference）在该日志中已有记录，本报告标注「勿重复计数」。
- 未声明通过：日志中所有「仍有效」均为静态阅读，明确写「本轮未运行任何测试、构建或宿主脚本」。
- 未覆盖：`05_TEST_PLAN.md` 的 52 个 TC 逐条预期未迁移（日志已声明部分覆盖）；`assets/test-runs/**`、`assets/observations/*.png`、4 个 `*_INPUTS.json` 只清点。

## 5. 删除候选逐文件判定（供主 Agent 决定，本轮未删除任何文件）

| 文件 | 判定 | 理由 |
| --- | --- | --- |
| `00_FEATURE_INDEX.md` | **部分覆盖** | 阶段状态表、待验事项、Git 基线 `1772bd5` 与「本聊天需求对照」台账只在源文件；`07_CLOSE.md` 未完整复述这些阶段门禁状态 |
| `01_PRD.md` | **部分覆盖** | 28 个 AC 的前置条件/操作/预期原文、D-01～D-19 的完整理由、§8「分组与确认设计约束」的方法论只在源文件；归档日志只做了索引与状态判定 |
| `02_UXUI.md` | **部分覆盖** | 侧栏六屏交互交接（设置首页/设备/导入/项目树/配置/任务）与「聊天内分组审批」交互描述无现行等价页；`docs/architecture/frontend.md` 只覆盖通用交互 |
| `03_TECH.md` | **部分覆盖** | 已废口径的完整示例（SPEC-001 C 的两段式时序表、Q-04 A 的两帧示例、提案 24h/100 条/30min 三档有效期）与「版本单调递增→重试永不成功」的推理只在源文件；该推理对将来任何审批式流程仍是有效约束 |
| `04_DEV_LOG.md` | **部分覆盖** | DEV-001～123 的过程流水（含 DEV-111 现场诊断、DEV-113 千帧 195.106s 与 64 MiB ABBA 对比、DEV-112 宿主无右面板扩展点核查）无其他承载；本轮只迁移结论 |
| `05_TEST_PLAN.md` | **部分覆盖** | 52 个唯一 TC 的输入/预期/夹具、`Proposed/Blocked` 分类、§13 十条 Open Test Decisions 只在源文件；`06_TEST_REPORT.md` 只给结果不给设计 |
| `06_TEST_REPORT.md` | **部分覆盖** | 逐 TC 状态与覆盖度（Full/Partial）表格、§6 缺陷登记（ENV-001、SPEC-001）、§8 十二条偏差说明只在源文件 |
| `07_CLOSE.md` | **完全覆盖** | 关闭决定、例外清单、K-001 内容与「现场只有一块物理盘」均已被归档日志「当前状态」与「未完成事项」吸收；保留价值仅为原始签名语境 |
| `assets/reviews/REVIEW-001.txt` | **部分覆盖** | 6 项缺陷与 7 项测试缺口的完整判据（含文件:行号）无其他承载；归档日志只做摘要 |
| `assets/observations/*.png`（2 张） | **无法处置** | 含本机账户路径的现场证据（`07_CLOSE.md:24` 记「含本机路径的截图…留存本地」），删除即失去 DEV-111 诊断的唯一现场依据；且属二进制不可重组 |
| `assets/test-runs/RUN-00{1,2,3}/*.xml`（8 份） | **部分覆盖** | 报告只保留汇总计数（`06_TEST_REPORT.md:208-214`），逐用例结果只在 XML；`RUN-003/host-pytest.xml`（366 B）与 `host-restart.md`（1 行）是宿主验收唯一原始凭据 |
| `DEV_117_REVIEW_INPUTS.json` | **无法处置** | 唯一把「审查结论 → 具体文件内容」绑定的 SHA-256 清单（936 行 / 125 项）；工作树已不可复现，删除后无法再证明审查覆盖了哪些字节 |
| `REVIEW_INPUTS.json` | **无法处置** | 同上（635 行，含 `scope: context` 分类），是 REVIEW-001 的输入快照 |
| `REMEDIATION_INPUTS.json` | **部分覆盖** | 修复批次的文件+摘要清单（550 行）；`03_TECH.md` 与 DEV 记录提到其用途，但逐项对应关系只在此文件 |
| `DEV_118_FIX_INPUTS.json` | **部分覆盖** | 129 行、25 项修复后清单，`03_TECH.md:56` 与 `05_TEST_PLAN.md:11` 引用其作为「修复后基线」识别物 |

**结论**：本目录**没有「完全覆盖」到可以整体删除的文件**，唯一接近的是 `07_CLOSE.md`；但它是关闭决定的原始记录（含用户接受例外的原句），按「不得把无法保全的内容当作无用」的要求，建议**全部保留**。若主 Agent 仍要清理，最小可行组合是只删 `07_CLOSE.md`，且须先把「K-001 原文」与「现场单盘」两句并入归档日志（当前日志已含摘要但未逐字保留 K-001）。

**删除/搬迁的链接前置**：源目录被 4 处引用且均为相对路径——`2026-11-24-03-asset-equipment-storage-integration/00_FEATURE_INDEX.md:30`（3 条）、其 `01_PRD.md:9,157`、`2026-11-27-01-contract-governance/assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md:129`。另源目录自身 92 条内部链接有 26 条已失效（脚本统计），删除前无需处理，但如果搬迁则必须一并决定是否修链。

## 6. 未覆盖项

1. **零运行验证**：未运行 pytest / vitest / 构建 / 宿主脚本；所有「仍有效」「一致」均为源码静态阅读与用例存在性判断，不代表行为正确。
2. `05_TEST_PLAN.md` 52 个 TC 的逐条内容未读（仅标题、映射表、§13）。
3. 未打开 2 张 PNG、8 份 JUnit XML、3 篇 `assets/test-runs/*` Markdown；未逐项解析 4 个 `*_INPUTS.json`（只确认均为 SHA-256 清单）。
4. 未核对 F2 与 F3（`2026-11-24-03`）之间的**全部**交叉项，只核对了与设备/组合/校准/FITS 相关的部分；素材/项目细则以 a3 报告为准。
5. 未复核：设置首页三项的前端实现、`GET /storage/operations` 的任务面板现状、`astrophoto/storage/locations.py` 的迁移行为、五类设备的前端表单细节（`other` 类型的字段呈现）。
6. 未执行 `git show 68db496 --stat` 的逐文件核对（C-1），也未复核 REVIEW-001 F-01～F-06 的现行状态（C-4）。
7. 未评估 `docs/` 修改建议的落地范围（本轮不改文档）；A-1/A-2 的编辑清单可直接由主 Agent 派生，但未逐条给出改前/改后文本。
8. 与同轮其他子报告的**计数去重**：本报告 A-1 / B-1 与 a3（`2026-11-24_素材设备与存储整合`）重叠，a11 对 Reference 移除的提交归属与本报告不一致，需主 Agent 仲裁。

SELFAUDIT: 实读 8/11 篇 Markdown（通读 7：00/01/02/03/04/06/07 + REVIEW-001.txt；部分读 1：05_TEST_PLAN；未读 3：assets/test-runs 下 md），附件 14 项只清点；报告已落盘 138 行（写入运行器权威输出路径，仓库内 report-02-a2-equipment-image.md 未创建，需主 Agent 复制）；归档目录已创建并写 log.md 161 行；A 2 / B 4 / C 4 / D 5；删除候选 15 项（完全覆盖 1・部分覆盖 11・无法处置 3，均建议保留，无一直接删除）；未覆盖项 8 条已列；未运行任何测试/构建。
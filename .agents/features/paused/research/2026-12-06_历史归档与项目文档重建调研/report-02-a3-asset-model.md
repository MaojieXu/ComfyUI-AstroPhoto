# report-02 · F3 素材、设备与存储整合（资产模型 / 校准 / 受管复制 / 事务与恢复）

| 项目 | 内容 |
| --- | --- |
| 调查角色 | 第二轮只读调查员兼归档执行者（scout 子代理） |
| **实际模型** | `PI_PROVIDER=opencode-go`、`PI_MODEL=deepseek-v4.1-flash`、`PI_REASONING_LEVEL=high`。**与任务假定的「DeepSeek V4.1 High」不同**：实际为 V4.1 **Flash**（推理等级 high），本报告不冒充非 Flash 版本。 |
| 调查日期 | 2026-12-06 |
| Git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（分支 main） |
| 工作树已有改动（**不归因于本轮**） | `D .agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；`?? .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`；`?? .agents/features/archive/2026-12-05-01-standardization/`；`?? .agents/features/archive/completed/`；`?? .agents/skills/feature-lifespan/` |
| 本轮实际写入 | ① `.agents/features/archive/completed/feature/2026-11-24_素材设备与存储整合/log.md`（新建，155 行）<br>② 本报告 `.../report-02-a3-asset-model.md`（由运行器落到 `subagent-artifacts/outputs/.../a3-asset-model.md`） |
| 本轮未做 | 未运行 pytest / 构建 / 脚本；未做 git 写操作；未修改 `docs/`、代码、其他归档或其他 Feature 文件；未删除任何文件（无删除权） |
| 静态结论口径 | 全部「已实现 / 一致」为源码与文档的**静态阅读**，不等于运行通过，也不等于用户验收 |

## 1. 覆盖与读取清单

### 1.1 源目录清点（实测，与第一轮口径差异已核对）

| 口径 | 实测 | 第一轮记载 | 说明 |
| --- | --- | --- | --- |
| 文件总数 | **54** | — | `find . -type f` |
| Markdown | **11**（1,581 行） | 11 / 1,581 行 | 8 篇主文档 + `assets/` 下 3 篇 |
| 附件 | **43** | 43（第一轮）、60（`report-01.md:79`） | 31 PNG + 2 XML + 4 JSON + 4 TXT + 2 SHA-256；**「60」无法复现** |
| 空文件 | **1** | 未记 | `assets/DEEPSEEK-full-astrophoto-1.md` 0 字节 |
| 目录体积 | 991 KB | — | — |

### 1.2 逐篇读取

| 文件 | 行数 | 读取程度 |
| --- | --- | --- |
| `00_FEATURE_INDEX.md` | 46 | 全文 |
| `01_PRD.md` | 213/214 | 全文（末 1 行未读） |
| `02_UXUI.md` | 17 | 全文 |
| `03_TECH.md` | 163/164 | 全文（末 1 行未读） |
| `04_DEV_LOG.md` | 约 324/692（约 47%） | 部分：1-120、185-255、560-692；未读 121-184、256-559 |
| `05_TEST_PLAN.md` | 约 76/261（约 29%） | 部分：1-40、95-130 |
| `06_TEST_REPORT.md` | 64/65 | 近全文 |
| `07_CLOSE.md` | 7 | 全文 |
| `assets/DEEPSEEK-2026-11-24-TC-018-current.md` | 36 | 全文 |
| `assets/DEEPSEEK-2026-11-24-TC-018.md` | 45/82（约 55%） | 部分 |
| `assets/DEEPSEEK-full-astrophoto-1.md` | 0 | 空文件 |

合计读取约 **991/1,581 行（约 63%）**；43 个附件**只清点，未读取内容**（31 张截图、2 份 JUnit、4 个脚本 JSON、4 个环境/头文件、2 份哈希清单）。

### 1.3 代码与文档核对清单（全部静态）

`astrophoto/database/models.py`、`astrophoto/database/catalog_models.py`、`astrophoto/database/library_models.py`、`astrophoto/database/manager.py`、`astrophoto/assets/catalog/{rules,schemas,service,writes,queries}.py`、`astrophoto/assets/library/{batch,managed_paths,managed_rename,managed_delete,deletion_impact,locations,writes,routes}.py`、`astrophoto/assets/imports/{schemas,service,intake,routes}.py`、`astrophoto/assets/direct_imports/service.py`、`astrophoto/assets/projects/{tree,service,writes,queries}.py`、`astrophoto/api/{routes,errors}.py`、`astrophoto/storage/import_planner.py`、`docs/domains/{assets,storage,equipment}.md`、`docs/api/http/{routes,contracts}.md`、`docs/product/assets/overview.md`、`docs/api/inventory.json`（定点）、`tests/backend/{test_calibration_rules,test_projects,test_managed_rename,test_calibration_batch_names}.py`、`tests/integration/{test_unified_asset_removal,test_photography_library,test_catalog_pagination}.py`（用例名单）。

## 2. 源 → 功能点 → 处置映射

| 功能点 | 源证据（路径:行） | 现行代码/文档证据 | 处置 |
| --- | --- | --- | --- |
| P1 素材四类分类与共用身份 | `01_PRD.md:27,29`、`03_TECH.md:56-64,72-76`（TECH-005/014） | `astrophoto/assets/catalog/schemas.py:18`、`catalog/rules.py:131-152`、`catalog_models.py:41-101`、`docs/domains/assets.md:5` | D2 |
| P2 名称全库唯一（NFC+casefold） | `01_PRD.md:205`、`04_DEV_LOG.md:564-569`（DEV-092） | `catalog/rules.py:49-50`、`catalog_models.py:98-101`、`catalog/writes.py:64-72`、`catalog/service.py:153-156`；`docs/` 无该规则 | **A1**（决定+代码有，文档缺） |
| P3 绑定快照与 `filter_state` 三值 | `01_PRD.md:47,176`（Q-07）、`04_DEV_LOG.md:230-234` | `catalog_models.py:28-34`、`catalog/rules.py:51-57`；`docs/domains/assets.md:33,43` | D3 |
| P4 校准主帧独立记录、类型四值、来源继承 | `03_TECH.md:78-84`（TECH-006）、`04_DEV_LOG.md:530-535`（DEV-086） | `catalog_models.py:76-92`、`catalog/rules.py:7`、`imports/schemas.py:41-58`；`docs/domains/assets.md:33` | D4 |
| P5 校准绑定类型矩阵 | `01_PRD.md:97`、`03_TECH.md:92-93`（Light→Dark/Bias/Flat，Flat→Bias/Dark Flat，其他无） | `catalog/rules.py:59-60`：另含 dark→{bias}、dark_flat→{bias}；`docs/domains/assets.md:33` 只写比较字段 | **A2**（矩阵未落文档） |
| P6 温度比较 | `01_PRD.md:172`（D-10）、`04_DEV_LOG.md:273-277`（DEV-042 撤销容差） | `catalog/rules.py:120`（1°C 容差）、`docs/domains/assets.md:33`（1°C）、`docs/product/assets/overview.md:100`（「不参与当前比较」） | 原决定 **D5**（已被取代）；产品页 **A4** |
| P7 同类多主帧并存 / 同类型替换 | `04_DEV_LOG.md:571-577`（DEV-093）、`01_PRD.md:185`（Q-04） | `catalog/writes.py:84-90`（同类型删旧再插入）、`docs/domains/assets.md:35` | **D6**（被同类型替换取代）；`docs` 已同步 |
| P8 校准状态三值、绑定≠已校准 | `01_PRD.md:31,105`、`03_TECH.md:58-64` | `catalog_models.py:46-48`、`catalog/schemas.py:20`；`docs/domains/assets.md:35` 只写 Bias 主帧状态 | **A5** |
| P9 项目逻辑树（层级/别名/去重/原子建树/移动不搬文件/删除示影响） | `01_PRD.md:63-83`、`04_DEV_LOG.md:215-224` | `projects/tree.py:1-101`、`catalog_models.py:105-124`、`projects/service.py:145-213`；`docs/domains/assets.md:59,67` | D8 |
| P10 移除引用 / 删除语义分层 | `01_PRD.md:85`、`02_UXUI.md` | 被 F7 FR-chat3-007 统一删除改写：`library/deletion_impact.py:9-19`、`managed_delete.py:39-50`；`docs/domains/assets.md:71`、`docs/api/http/contracts.md:176` | D9（有取代决定） |
| P11 受管可读路径 + 同名不覆盖 + 改名恢复 | `01_PRD.md:29`、`03_TECH.md:1-6`、`04_DEV_LOG.md:621-637` | `library/managed_paths.py:8-25`、`library/managed_rename.py:35-133`、`storage/import_planner.py:34-57,93`；`docs/domains/storage.md:30-35` | D7 |
| P12 「仅登记 / 复制」两种存储模式 | `01_PRD.md:33,143`、`03_TECH.md:58-64`（`storage_mode`/`external_path`） | 代码 `storage_mode`、`external_path` **零命中**；`database/models.py:40-51` 仅 `workspace_id`+`relative_key`；`imports/service.py:248` `originals_retained` 恒 True；`docs/domains/storage.md:81` 仍描述引用模式 | **A3 + B2** |
| P13 `asset_locations` 紧凑列 | `03_TECH.md:58,60`（每资源 `workspace_id`/`relative_path`/`external_path`） | `database/models.py:40-51`：单 `relative_key` + `UNIQUE(workspace_id, relative_key)`；`catalog_models.py:50-56` 同构 `collection_directories`；`docs/domains/equipment.md:36` 只列表名 | **C1** |
| P14 批量编辑/删除逐项事务 | `01_PRD.md`、`04_DEV_LOG.md:679-686` | `library/batch.py:40,63`（1–100）、`:44-60`（禁共用 revision）；`deletion_impact.py:9-19`（影响令牌）；`docs/api/http/contracts.md:144,176` | D10 |
| P15 迁移链 0005–0011 | `03_TECH.md:15,66,99,138` | 已由 F6 D1 删除：`database/manager.py:27,171-174`（`SCHEMA_REVISION=1`+`create_all`） | D11（有取代决定） |
| P16 MCP 工具面（12 设备/组合 + 27→26→23） | `03_TECH.md:103-118,126`、`04_DEV_LOG.md:495-506` | 数字过期；现行以 `docs/api/inventory.json` 与 `docs/api/mcp/contracts.md` 为准 | D12（过期） |
| P17 存储位置列表/限额/面板交互 | `01_PRD.md:112-120`、`04_DEV_LOG.md:10-113` | `docs/domains/storage.md:19`（设置页、顺序、限额） | D13 |
| P18 合成测试数据脚本 | `01_PRD.md:170-178`、`04_DEV_LOG.md:190-194,278-283` | `scripts/generate_library_test_assets.py`、`import_library_test_assets.py`、`verify_library_test_assets.py` 存在（未运行） | D14 |
| P19 分页性能（TC-018） | `assets/DEEPSEEK-2026-11-24-TC-018{,-current}.md`、`04_DEV_LOG.md:663-669` | 实现已改（`catalog/queries.py` 先摘要后当页，`04_DEV_LOG.md:671-677`）；万条 JUnit 指向仓库外 `.artifact/q109final.xml` | D15 + **C3** |
| P20 独立校准主帧的项目引用 | `04_DEV_LOG.md:671-677`（DEV-109 曾修复）、`06_TEST_REPORT.md:49` | `catalog_models.py:115-119`（`kind` 仅 `subframe_collection|video|image_result`）、`projects/service.py:180-189`（按名解析只查 3 类） | **B1 + C2** |
| P21 未决问题 Q-08/09/11/12/14/15 | `01_PRD.md:173-183` | 后续未找到明确答复（本轮抽查 2026-11-27～12-05 归档无对应结论） | **C5**（保留未决） |

## 3. A / B / C / D 分类清单

### 3.1 A —— 已有决定但 `docs` 未同步（5 项）

- **A1 素材名称全库唯一规则缺失于文档。** 决定：`04_DEV_LOG.md:564-569`（DEV-092，用户授权含旧重名补后缀）；需求：`01_PRD.md:205`。代码：`catalog/rules.py:49-50`（`normalize("NFC", strip+casefold)`）、`catalog_models.py:98-101`（`asset_names.name_key` 主键 + `resource_id` 唯一）、`catalog/writes.py:64-72`、`catalog/service.py:153-156`、`imports/service.py:606`、`direct_imports/service.py:440`。`docs/domains/assets.md` 全文无该规则（`grep 唯一/重名` 只命中设备与项目）。**影响**：导入/改名冲突语义（跨四类、Unicode 等价、子帧不占名、删除释放）只能从代码得知。
- **A2 校准可绑定类型矩阵未落文档。** 代码 `catalog/rules.py:59-60`：`light→{dark,bias,flat}`、`flat→{bias,dark_flat}`、`dark→{bias}`、`dark_flat→{bias}`、其余为空。`docs/domains/assets.md:33,35` 只写「按类型比较字段」与「同类型替换」，未写哪类子帧可绑哪类主帧；`docs/api/http/contracts.md:173-175` 只有端点。**影响**：用户与 MCP 使用者无法从文档判断 Dark 能否绑 Bias 主帧。
- **A3 「仅登记（引用）模式」文档残留。** `docs/domains/storage.md:81` 仍写「素材以引用方式导入时…登记后的引用指向原始文件绝对路径」。代码侧：`storage_mode`/`external_path` 零命中；`database/models.py:40-51` 只有受管 `workspace_id`+`relative_key`；`imports/schemas.py:120-150` 无 mode 字段；`imports/service.py:248` `originals_retained: True` 恒真；前端 `frontend/src/features/assets/*.vue` 无「登记」导入入口（仅项目 `references` 计数）。**影响**：文档承诺了不存在的入口；`docs/domains/assets.md:71`「保留外部原件」也因此失去代码对应物（原件因复制而天然保留）。
- **A4 温度比较在产品页与实现/域文档间自相矛盾。** 代码 `catalog/rules.py:120`（`abs(actual-expected) <= 1`），`docs/domains/assets.md:33` 与之一致，但 `docs/product/assets/overview.md:100` 写「温度保存但不参与当前比较」，且同一行以 F3 `01_PRD.md:87` 为需求来源。决定来源为 2026-12-05 素材库联调（`.agents/features/archive/2026-12-05-03-library-integration/docs/calibration.md:22`、`docs/seven-step-inventory.md:17`「用户已确认…温差不超过 1°C 匹配」）。**影响**：产品说明与实测行为相反。
- **A5 子帧组校准状态三值语义未落域文档。** 需求 `01_PRD.md:31,105`（默认 unknown、与帧类型和绑定独立、绑定≠已校准）。代码 `catalog_models.py:46-48`、`catalog/schemas.py:20`。`docs/domains/assets.md:35` 只讲主帧的 Bias 校准状态；子帧组三值仅出现在生成的 `docs/api/mcp/library.md` 枚举里，没有语义说明。**影响**：容易把「已绑定主帧」误读为「已校准」。

### 3.2 B —— 确需用户选择（2 项）

- **B1 独立校准主帧能否加入项目（现为不能）。**
  - 证据：`catalog_models.py:115-119` 的 `ProjectNode` 约束 `kind IN ('subframe_collection','video','image_result')`；`projects/service.py:180-189` 按名称解析时只尝试这三类，否则 `LIBRARY_RECORD_NOT_FOUND`。而 F3 曾专门修复该路径（`04_DEV_LOG.md:671-677`、`06_TEST_REPORT.md:49` 记「旧独立校准主帧项目引用…均通过」），当时以 `resource_kind=calibration_master` 供侧栏与 MCP 读取（`03_TECH.md:154,159`）。`imports/schemas.py:72-81`（`kind="calibration_master"`）经 `catalog/service.py:304-318` 只建 `CalibrationMaster`，不建 `ImageResult`，故这类资产若仍可产生，就无法进项目。
  - 影响：Agent 侧 `POST /library/catalog-import` 以 `calibration_master` 导入的主帧会产生「在素材库可见、不能加入项目」的资产；用户可能看到与 `06_TEST_REPORT.md:49` 相反的失败。
  - 选项：(a) 维持现状，并在 `docs/domains/assets.md` 明确「项目只引用子帧组/视频/图像结果」；(b) 让 `kind=calibration_master` 导入同时建 `ImageResult`，使主帧统一走 `image_result` 节点；(c) 恢复 `calibration_master` 节点类型。
  - 建议：(b) 优先——保留单一路径的项目引用，不复活第三类节点；若用户认为 agent 导入主帧不应存在，则选 (a) 并删除该导入分支。

- **B2 是否保留「仅登记原位置」导入能力。** 现状：能力已不在代码与 UI（见 A3），但 `docs/domains/storage.md:81` 仍宣称存在。选项：(a) 按现状只支持复制，删除文档段落（建议）；(b) 恢复登记模式（属新功能，需重新设计路径授权、删除保护与迁移）。影响：选 (b) 会重新引入外部路径的删除保护与「归属判断不能只看 `.astrophoto`」的复杂规则（历史见 `.agents/features/archive/2026-11-25-04-agent-asset-management/01_PRD.md:51-56`）。

### 3.3 C —— 证据不足需继续调查（5 项）

- **C1 `asset_locations`「紧凑列」契约无决定记录。** `database/models.py:40-51` 用单列 `relative_key` + `UNIQUE(workspace_id, relative_key)` 表达位置，`catalog_models.py:50-56` 同构；F3 `03_TECH.md:58,60` 要求 `storage_mode`/`external_path`/`relative_path` 三字段。`docs/domains/equipment.md:36` 只把表名列入清单，`docs/domains/storage.md` 未写「工作区内相对键唯一」。本轮在 2026-11-27～12-05 归档中未找到「合并/删除这三列」的决定记录（`git` 历史未查，见 §7）。**待查**：确认是否有意变更契约，并决定是否把「受管位置以工作区+相对键唯一」写入 storage 文档。
- **C2 迁移链退役对 `collection_directories` 归属的影响范围。** `0010` 早已并入 v1 基线（`manager.py:27,171-174`），`collection_directories` 仍在（`catalog_models.py:50-56`），但「升级仅依据已有受管成员补记归属」这类迁移期逻辑已无对应实现。属实现细节，不应作为用户决策，仅需在文档重建时避免引用迁移编号。
- **C3 TC-018 万条分页证据无法复核。** `04_DEV_LOG.md:663-669` 记两次 `TIMEOUT`（含一次无并发复测），`04_DEV_LOG.md:671-677` 与 `06_TEST_REPORT.md:50` 记万条遍历通过，JUnit 指向仓库外 `.artifact/q109final.xml`（未随归档保存）。**待查**：是否有其它留存证据；否则该场景应标为「已改实现、性能未复核」。
- **C4 `assets/DEEPSEEK-full-astrophoto-1.md` 为 0 字节。** 无法判断是空占位还是内容丢失；同目录另两份审查可读，但文件名暗示还应有完整审查。
- **C5 6 项未决问题仍未答复。** `01_PRD.md:173-183`：Q-08（组内差异与「阅读 id」含义）、Q-09（解绑后快照展示与历史保留）、Q-11（校准子帧与登记入口衔接、来源参数复制时机）、Q-12（Dark Flat→Flat 处理来源关系）、Q-14（项目统计口径与默认目录）、Q-15（名称跨平台规范化、MCP 确认机制、宿主路径权限）。本轮抽查 2026-11-27～12-05 归档未见明确结论，`docs/domains/assets.md` 也未覆盖。**不应视为已决定**。

### 3.4 D —— 已明确完成或已放弃（15 项）

D1 **Feature 整体完成（用户指定范围）**：`07_CLOSE.md:1-7`（「本轮范围完成」+ 排除真实 stdio/双盘/界面/Computer Use；交付基线 `be64ef6a`）。
D2 素材四类结构（子帧组/视频/主帧/图像结果，主帧与图像结果共用 `image_results` + 属性 role）：`catalog/schemas.py:18`、`rules.py:131-152`、`catalog_models.py:41-101`、`docs/domains/assets.md:5`。
D3 绑定快照不可回写 + `filter_state` 三值 + 滤镜只来自组合：`catalog_models.py:28-34`、`catalog/rules.py:51-57`、`docs/domains/assets.md:43`。
D4 校准主帧独立记录/类型四值/来源继承：`catalog_models.py:76-92`、`imports/schemas.py:41-58`、`docs/domains/assets.md:33`。
D5 **温度不比较（D-10 / DEV-042）已被 2026-12-05 决定取代**（1°C 容差）：`catalog/rules.py:120`、`docs/domains/assets.md:33`。
D6 **同类多主帧并存已被「同类型替换」取代**：`catalog/writes.py:84-90`、`docs/domains/assets.md:35`。
D7 受管可读路径 + 同名不覆盖 + 改名恢复日志：`library/managed_paths.py:8-25`、`managed_rename.py:35-133`、`storage/import_planner.py:34-57`、`docs/domains/storage.md:30-35`；用例 `tests/backend/test_managed_rename.py:15,80`。
D8 项目逻辑树全部规则（含同父名称唯一、同项目去重、原子批量引用、删除影响令牌）：`projects/tree.py:1-101`、`catalog_models.py:110-124`、`projects/service.py:171-213`、`docs/domains/assets.md:59`；用例 `tests/backend/test_projects.py:72,85,123,147`。
D9 删除语义已被 F7「统一删除 + 影响确认」改写（有明确取代记录）：`library/deletion_impact.py:9-19`、`managed_delete.py:39-50`、`docs/domains/assets.md:71`。
D10 批量编辑/删除逐项事务、1–100 上限、禁共用 revision：`library/batch.py:40,44-60,63`、`docs/api/http/contracts.md:144`；用例 `tests/backend/test_calibration_batch_names.py:14,59`。
D11 迁移链 0005–0011 已由 F6 D1 放弃（`.agents/features/archive/2026-11-25-06-v1-legacy-remediation/PRD.md:21`）：`database/manager.py:27,171-174`。
D12 MCP 工具数量（27/26/23）已过期，现行以 `docs/api/inventory.json` 为准（`03_TECH.md:103-118` 与 `04_DEV_LOG.md:495-506` 仅作历史）。
D13 存储位置列表/限额/面板交互：`docs/domains/storage.md:19`、`01_PRD.md:112-120`。
D14 合成测试数据脚本仍在（`scripts/generate_library_test_assets.py` 等三个），仅确认存在，未运行。
D15 分页性能问题已改实现（先摘要后当页）：`04_DEV_LOG.md:671-677`；性能证据见 C3。

## 4. 归档摘要（已创建）

- 路径：`.agents/features/archive/completed/feature/2026-11-24_素材设备与存储整合/log.md`（**155 行**，新建；目标目录此前不存在，无覆盖）。
- 章节：标题 + 归档说明、当前状态（状态/范围/实际结果 8 条/未完成事项 5 条）、当前需求 R1–R6、方案与决策（14 行表：决策 + 决定时间 + 源行号 + 现行状态）、验收场景 S1–S10（含归档时状态与 2026-12-06 静态复核状态，分别标注）、影响文件（源→目标映射 10 条）、关键变化（历史日期 5 条 + 归档整理日期 3 条，分别标识）。
- 判定依据：状态 D（`07_CLOSE.md:1-7` 有明确完成与排除范围决定；核心功能逐项有现行代码证据）。**未**把 B/C 项写成已决定：未决 Q 项、独立校准主帧、仅登记模式、紧凑列契约、万条证据均在「未完成事项」或报告 B/C 中标注。
- 归档内所有路径以反引号文本给出，未新增 `docs` 内相对链接，避免触碰文档链接门禁。

## 5. 删除候选逐文件判定（供主 Agent 决定，本轮不删任何文件）

**前置事实**：该源目录 **54 个文件全部在 Git 索引内**（`git ls-files` = 54），删除可由 Git 恢复；但 **`docs/product/assets/overview.md` 有 7 处入链指向 `01_PRD.md`**（`:27,28,30,49,76,98,100`，均带 `#L##` 锚点），另有 2 处归档内入链指向 `00_FEATURE_INDEX.md`（`.agents/features/archive/2026-11-25-04-agent-asset-management/00_FEATURE_INDEX.md:9`、`01_PRD.md:98`）与 1 处调查记录入链（`2026-11-27-01-contract-governance/assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md:130`）。

| 文件 | 判定 | 理由 |
| --- | --- | --- |
| `00_FEATURE_INDEX.md` | **部分覆盖** | 状态看板与「最新决定」行已并入归档日志；保留原因：①2 处归档内入链；②「待确认」行是 Q-08/Q-09 的唯一索引点；③DEV 编号导航。 |
| `01_PRD.md` | **无法处置** | ①`docs/product/assets/overview.md` 7 处入链 + 锚点；②Q-08/Q-09/Q-11/Q-12/Q-14/Q-15 原文仅存于此（C5 未决）。须待文档重建改链与 Q 项处置后再议。 |
| `02_UXUI.md` | **部分覆盖** | 导入表单与项目树交互细节无等价现行页（`docs/domains/assets.md` 只讲不变量，`docs/architecture/frontend.md` 未覆盖该交互）；保留至前端文档覆盖。 |
| `03_TECH.md` | **部分覆盖** | TECH-005/006/007 字段表已被现行模型取代（`storage_mode`/`external_path` 消失、`relative_key` 替代）；保留原因：TECH-014/017、可读管路径、改名恢复理由、MCP 演进（DEV-079/086/091）仍是有价值的设计依据。 |
| `04_DEV_LOG.md` | **部分覆盖** | 111 条 DEV 的决定与**局部验证数字**（通过/失败/回退）不可从代码重建；归档日志只摘决定。保留。 |
| `05_TEST_PLAN.md` | **部分覆盖** | TC-001～018 与 FR/AC 的映射仅为历史验证依据（工具数基线已过期）；保留至新文档给出等价验证矩阵。 |
| `06_TEST_REPORT.md` | **部分覆盖** | 唯一的 `INCOMPLETE` 正式结论、RUN-001～003 失败与复测（QA-001～004）、DEV-109/111 回归数字；引用 43 个附件。保留。 |
| `07_CLOSE.md` | **部分覆盖** | 决定原文与交付 commit 是归档日志「当前状态」的引用来源；删除将使归档决定失去一手依据。 |
| `assets/DEEPSEEK-2026-11-24-TC-018.md` | **部分覆盖** | 历史静态审查原文（自标「历史快照」，指向复审版）；内容已被实现改动与 C3 取代，但仍是被引用的一手证据。 |
| `assets/DEEPSEEK-2026-11-24-TC-018-current.md` | **部分覆盖** | 复审版含被审文件 SHA-256 表，是唯一可追溯的审查基线。 |
| `assets/DEEPSEEK-full-astrophoto-1.md` | **完全覆盖（0 字节）** | 无任何内容；删除不影响信息。**唯一可安全删除的文件**（仍建议与 C4 一并确认）。 |
| `assets/test-runs/DEV-111/{backend,mcp}.xml` | **无法处置** | 唯一机器可读的最终回归证据（105 通过 / 70 通过）。 |
| `assets/test-runs/RUN-001/*.png`（31 张） | **部分覆盖** | 历史 UI 验收截图；现行前端已多次改动，作证据价值有限，但为 `06_TEST_REPORT.md:17-25` 的取证物。若整份 TEST_REPORT 一并退役可随之删除。 |
| `assets/test-runs/RUN-001/{environment,head,worktree}.txt`、`*.sha256`（6 个） | **无法处置** | 环境与基线哈希，无法重建，且是「源文件 SHA-256 不变」结论的唯一凭据。 |
| `assets/test-runs/{RUN-002,RUN-003}/*.json`（5 个） | **部分覆盖** | 当时复测/分页脚本参数；脚本本体（`scripts/*`）仍存在，参数可重写。 |

统计：完全覆盖 **1**；部分覆盖 **8**；无法处置 **3 组（其中 png 一组 31 个、txt/sha 一组 6 个、xml 一组 2 个）+ 1 个文件**。

## 6. 与第一轮的差异更正

1. 附件数：`report-01.md:79` 记 F3「60」个附件——实测 **43**；`report-01-archive-early.md:30` 的 43 正确；`46 张验收截图` 应为 **31 张 PNG**。
2. 第一轮 `EARLY-27` 称「温度只存原值不比较」并标注「现行仍需核对」——已核对：**现行代码与 `docs/domains/assets.md` 都按 1°C 容差比较**，F3 的 D-10/DEV-042 已被 2026-12-05 决定取代。
3. 第一轮未记录「仅登记/引用模式已从代码消失」与「`asset_locations` 只保留紧凑相对键」这两处结构性变化（`report-01-archive-early.md:88` 仅记 TECH-005 字段）。
4. 第一轮未记录 `docs/product/assets/overview.md` 对 F3 的 7 处直接入链（影响删除判定）。

## 7. 未覆盖项

1. 43 个附件内容（截图/JUnit/JSON/哈希）**未读取**，只清点；其中 JUnit 的通过数与 `06_TEST_REPORT.md` 的一致性未核。
2. `04_DEV_LOG.md` 约 53%（行 121-184、256-559，DEV-015～025、DEV-039～078）未读，可能含未被本轮提取的决策；`05_TEST_PLAN.md` 约 71% 未读；`assets/DEEPSEEK-2026-11-24-TC-018.md` 后半未读。
3. 未查 Git 历史（`git log`/`git show`）确认 `storage_mode`/`external_path`、`resource_kind=calibration_master`、`POST /assets/{id}/relocate` 等退役的提交与日期——故 C1/C2/B1 的「无决定记录」是**归档文本层面**的结论。
4. 未运行任何测试、构建或脚本；所有用例名与断言来自静态阅读。
5. 未核对 `frontend/` 实现细节（仅 grep 入口与文案），UI 行为以 `docs` 与组件测试名单为参照。
6. 未核对 `mcp/src` 工具实现（仅据 `docs/api/mcp/*` 与 inventory 判断工具面变化）。

## SELFAUDIT

SELFAUDIT: 实读 11/11 篇打开、逐行通读 7/11（约 991/1,581 行 = 63%，43 附件未读）；报告已落盘（本文件，运行器路径 `subagent-artifacts/outputs/call_e6c75f470e874a95a2bd5ec2/a3-asset-model.md`）；归档目录已创建（`.agents/features/archive/completed/feature/2026-11-24_素材设备与存储整合/log.md`，155 行）；A=5、B=2、C=5、D=15；删除候选：完全覆盖 1 / 部分覆盖 8 / 无法处置 4 组（44 个文件）；未覆盖：附件正文、DEV_LOG 约 53%、TEST_PLAN 约 71%、Git 历史、全部运行验证、frontend/mcp 实现细节。
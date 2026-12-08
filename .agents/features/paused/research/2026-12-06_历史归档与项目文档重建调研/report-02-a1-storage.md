# report-02 · A1 数据根与开库生命周期（存储）

## 0. 报告头

| 项目 | 实际值 |
| --- | --- |
| 实际模型 | `deepseek-v4.1-flash`（`PI_MODEL`，pi 子 Agent，高推理档）。**与提示词假定的 DeepSeek V4.1 High 不同**：运行环境上报的是 `flash` 变体，本报告不冒充非 flash 型号。 |
| 调查日期 | 2026-12-06（本轮整理日期；历史事件日期另行标注） |
| Git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551` |
| 工作树已有改动（**不归因于本轮**） | 已删除：`.agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`（`git status` 显示 6 个 `D`）；未跟踪：`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`（含第一轮报告与同轮其他 `report-02-*.md`）、`.agents/features/archive/2026-12-05-01-standardization/`、`.agents/features/archive/completed/`、`.agents/skills/feature-lifespan/`。 |
| 本轮写入文件 | 1) `.agents/features/archive/completed/refactor/2026-11-22_数据根与开库生命周期/log.md`（新建，判定 D 后才创建）；2) 本报告。 |
| 边界与限制 | 除上述两个文件外**未写任何路径**；未修改 `docs/**`、`astrophoto/**`、`tests/**`、其他归档或其他 Feature 文件；未做 git 写操作；**未运行 pytest／lint／构建**；未删除或移动任何源文件。所有「已实现／一致」均为源码静态阅读与文档比对，**不等于运行通过或用户验收**。 |

## 1. 覆盖与读取清单

分母同时给出「清点 / 逐篇通读 / 代码核对 / 运行验证」，不把抽样当全量。

| 范围 | 清点 | 逐篇通读 | 代码核对 | 运行验证 |
| --- | --- | --- | --- | --- |
| `.agents/features/archive/2026-11-22-01-mcp-storage-init/`（7 篇 Markdown，363 行） | 7/7 | **7/7 全篇**（`00_FEATURE_INDEX` 25、`01_PRD` 79、`03_TECH` 77、`04_DEV_LOG` 108、`05_TEST_PLAN` 17、`06_TEST_REPORT` 22、`07_CLOSE` 35） | 逐条对现行代码 | 0 |
| 同目录 `assets/`（26 个附件：5 份审查记录含 2,028 行 patch、3 组 test-run、`dev/host-init.json`） | 26/26 | **0 个正文**（仅 `grep` 读取 `REVIEW-002_report.txt:38-200` 的标题与结论） | — | 0 |
| `.agents/features/archive/2026-12-05-01-data-directory-optimization/`（4 篇，254 行 + `docs/` 3 篇 277 行） | 7/7 | **7/7 全篇**（`PRD` 55、`DEV` 66、`REVIEW` 74、`TEST` 59、`docs/current-implementation` 60、`docs/first-initialization-api-design` 127、`docs/first-initialization-plan` 90） | 逐条对现行代码 | 0 |
| 代码：`astrophoto/storage/{lifecycle,routes,data_root,initializer,runtime,recovery,config,notices}.py`、`astrophoto/host/{extension,bootstrap}.py`、`astrophoto/database/manager.py`、`astrophoto/core/{paths,error_catalog}.py` | — | 定点读到函数级（lifecycle/initializer/data_root/manager 为主） | 约 45 处断言级引用 | 0 |
| 文档：`docs/domains/storage.md`（157 行全文）、`docs/api/http/contracts.md`（存储段逐行）、`docs/domains/equipment.md:31`、`docs/api/inventory.json`（枚举段） | — | 是 | 与代码逐条对照 | 0 |
| 测试：`tests/backend/{test_storage_init,test_storage_lifecycle_async,test_storage_reset,test_storage}.py`、`tests/integration/{test_storage_init,test_status_api,test_storage_data_root_relocation}.py` | 存在性 + 断言点 | 只读相关用例 | 是 | **0（禁止运行）** |

第一轮输入核对：`report-01-archive-early.md:44-50`（F1 段，EARLY-01…08）与 `report-01-archive-late.md:74-78`（LATE-15…19）逐条复核。**结论方向一致**，需修正/补强的有三处：①EARLY-05 的 `imports.default_mode` 已被删除（见 §4 D-2）；②LATE-15 的「7 状态」现为 9 状态（§4 A-1）；③LATE-19 记录的「`VACUUM INTO` 快照」已改为 SQLite 在线备份 API（§4 A-2）。

## 2. 源 → 功能点 → 处置映射

| 源（项目相对路径:行） | 功能点 | 处置 |
| --- | --- | --- |
| `archive/2026-11-22-01-mcp-storage-init/01_PRD.md:13-58` | 数据根四目录结构、启动补齐、两份 JSON 契约 | → 归档 log「当前需求 R1」+ 决策 #1/#2 |
| `01_PRD.md:60-73`（D-02…D-14） | 数据根归属、触发点、根内协调、验收收窄 | → 决策 #1–#8；D-14 的范围收窄单列 S1 |
| `03_TECH.md:5-15` + `04_DEV_LOG.md:88-96`（LOG-004） | 取消账号级 `.astrophoto-control/`，根内 `config/` 协调 | → 决策 #4、D-6 |
| `03_TECH.md:40-62` | `ensure_top_level_directories` 语义与失败/重试规则 | → S2 + 未完成事项 5；残余（并发消失分支无专项单测）见 §4 C-2 |
| `03_TECH.md:53-58` | `manifest.json`／`settings.json` 字段契约 | → 决策 #5；**已失效字段**见 §4 D-2 |
| `04_DEV_LOG.md:17-19,37-52`（LOG-001） | MCP `init()` + HTTP 回执闭环 | → §4 D-3（取代链）；未决恢复方案 → §4 C-1 |
| `04_DEV_LOG.md:54-67`（LOG-002） | V3 `on_load` 实现与代码状态 blob | → 决策 #3；blob 台账留在源文件（§6 部分覆盖） |
| `05_TEST_PLAN.md:3-17`、`06_TEST_REPORT.md:3-22` | TC-01 与 RUN-001/002/003 | → S1（归档时实际状态）；RUN 明细留在源文件 |
| `07_CLOSE.md:3-35` | 结项依据、K-001 不合并、44 文件 SHA-256 归档核对 | → 当前状态 + 决策 #8 |
| `archive/2026-12-05-01-data-directory-optimization/PRD.md:9-14`（R1） | 数据目录整体优化（梳理 + 设计） | → 未完成事项 2（由 05/06 承接） |
| `PRD.md:50-54`（R2） | 前端发起异步开库、恢复、通知 | → 当前需求 R3、决策 #9/#10、S4/S5 |
| `docs/first-initialization-api-design.md:5-37,68-94` | 7 状态 + 5 步骤 + 3 个操作 API 的精确契约 | → 决策 #10、S4/S5；**枚举未进人读文档** → §4 A-1 |
| `PRD.md:16-27`（R3）、`DEV.md:44-50` | 界面内整库搬迁 | → 决策 #11、S3 |
| `PRD.md:29-34`（R4） | 素材存储位置转移；「部分素材转移」另立范围 | → B-1（待用户选择） |
| `PRD.md:36-42`（R5）、`DEV.md:52-62` | 数据重置（备份优先、保留素材、中断续跑） | → 决策 #12、S6 |
| `REVIEW.md:11-67` | 9 项 P1/P2 与两轮复审修复、能力边界 | → 决策 #13/#14、未完成事项 5 |
| `TEST.md:15-59` | R2/R3/R5 的验证记录与「真实界面待确认」 | → S3–S6 归档时实际状态；未完成事项 3/4 |
| `docs/current-implementation.md:5-60` | 开库现状快照 + 现状与产品文档差异表 | → 现状部分已被 `docs/domains/storage.md` 与源码取代；差异表仍是 DEC-03/DEC-09 证据（§6 部分覆盖） |
| `docs/first-initialization-plan.md:5-22` | 「前端发起开库覆盖 `on_load` 初始化」的决定与对 `AGENTS.md` 的同步要求 | → 决策 #9（`AGENTS.md` 已同步，见 §3） |

## 3. 分类清单

### A — 已有决定/实现，但文档未同步（4 项）

**A-1（中）生命周期状态与步骤的精确枚举仍只存在于机器清单，且设计稿的 7 状态已被实现扩展为 9 状态。**

- 证据：设计稿 `archive/2026-12-05-01-data-directory-optimization/docs/first-initialization-api-design.md:17-37` 给出 7 个 `status`（`not_open/opening/waiting_retry/waiting_user/ready/closing/closed`）+ 5 个 `step`；实现为 9 个 phase（新增 `relocating`、`resetting`）与同 5 个 step：`astrophoto/storage/lifecycle.py:29-31`。人读文档只有自然语言描述（`docs/domains/storage.md:17`），精确枚举仅出现在生成清单 `docs/api/inventory.json:15507-15519`（status）与 `:15608-15615`（step）。`relocating` 在 `docs/api/http/contracts.md:43` 被顺带提及，`resetting` 在人读文档中完全没有语义说明。
- 影响：前端／MCP／外部读者必须反查 `inventory.json` 才能实现状态机；`resetting` 期间 `POST /storage/open` 返回 423 的行为无任何文档承载（见 A-3）。归档 TEST 中的「7 状态」如果被直接搬运会漏两个状态。
- 建议：在 `docs/domains/storage.md` 增一个 9 状态 + 5 步骤小表（含每个状态的 step 取值与 `waiting_user`/`waiting_retry` 的差异），并在 `contracts.md` 的 `GET /storage` 行引用该表。属文档补写，不改行为。

**A-2（中）数据库一致性快照的实现已从 `VACUUM INTO` 改为 SQLite 在线备份 API，文档仍写 `VACUUM INTO`。**

- 证据：`docs/domains/storage.md:143` 末段「恢复支持由 SQLite `VACUUM INTO` 创建的一致性快照；启用 WAL 仅作用于暂存副本，源文件保持不变」；实现为 `astrophoto/database/manager.py:233-256`（`source.backup(copy, pages=256, progress=check_progress)`，随后 `PRAGMA quick_check`、`journal_mode=WAL`），调用点 `astrophoto/storage/recovery.py:91`。全仓 `grep -rn "VACUUM" astrophoto/` 零命中。归档 `REVIEW.md:72` 记录 Xhigh 审查发现「`VACUUM INTO` 快照误判」已被修复——即改动有决定痕迹，但 `docs` 未随之更新。
- 影响：按文档实现或审计的人会以为存在 `VACUUM INTO` 语句与相应失败模式（如目标文件已存在时的 SQLite 报错），与实际备份 API 的 `STORAGE_BUSY` 进度判定（`manager.py:238-243`）不符。
- 建议：把 `:143` 的「`VACUUM INTO`」改为「SQLite 在线备份 API（分页 256，超时 3 秒按 `STORAGE_BUSY` 中止）」。

**A-3（低）`POST /storage/open` 的 503 / 423 分支未进入契约页。**

- 证据：`docs/api/http/contracts.md:21` 只写「受理返回 202，已就绪返回 200」；实现为 `astrophoto/storage/lifecycle.py:243-246`（`closing/closed` → `STORAGE_UNAVAILABLE`，`resetting` → `STORAGE_BUSY`），错误码分级 `astrophoto/core/error_catalog.py:86-89`（`unavailable`=503、`busy`=423），注册 `astrophoto/storage/routes.py:160-162`。归档设计稿 `docs/first-initialization-api-design.md:80` 明确写过 `closing / closed` → 503 `STORAGE_UNAVAILABLE`，但 `resetting` 是后加的。
- 影响：前端在重置期间或宿主关闭期间收到 503/423 时无契约可依；`docs/api/http/README.md` 的通用错误段也没有这两个分支的入口说明。
- 建议：`contracts.md:21` 补一句「`closing`/`closed` 返回 503 `STORAGE_UNAVAILABLE`；`resetting` 返回 423 `STORAGE_BUSY`」。

**A-4（低）Schema 版本与「无迁移链」只有等价表述，未点明常量与已删除的 Alembic。**

- 证据：实现 `astrophoto/database/manager.py:27`（`SCHEMA_REVISION = 1`）、`:171-177`（`Base.metadata.create_all` + 触发器 + `PRAGMA user_version=1`）、`:117-131`（旧结构 → `DEV_SCHEMA_RESET_REQUIRED`），`astrophoto/database/` 下无 `migrations/`；文档只有等价表述 `docs/domains/storage.md:155`、`docs/domains/equipment.md:31`；测试反向断言 `tests/backend/test_storage_init.py:1145-1147`（`user_version == SCHEMA_REVISION`、无 `alembic_version`）与 `tests/packaging/test_document_navigation.py:69`（`retired = ('alembic', …)`）。
- 影响：`docs` 从不出现「Alembic 已删除／迁移链不存在」，归档中 F2/F3/F5 的迁移链叙述（跨 Feature，见 `report-01.md` CON-25）缺少一个明确的反向锚点。
- 建议：在 `docs/domains/equipment.md:31` 或 `storage.md:155` 加半句「Schema 由 `SCHEMA_REVISION=1` + `create_all` 建立，无迁移链（Alembic 已移除）」。

### B — 确需用户选择（3 项）

**B-1 「选择部分素材转移」是否需要产品入口。**

- 证据：需求侧明确保留待决——`archive/2026-12-05-01-data-directory-optimization/PRD.md:31-33`（「『退役整个位置』与『选择部分素材转移』暂不作为同一需求……部分素材转移需要单独确认范围」）、`:46`（「是否需要『选择部分素材转移』入口，以及它与现有按位置整体迁移的关系」）。实现侧能力已存在：`astrophoto/storage/schemas.py:250-254`（`MigrationBetweenWorkspaces{workspace_id,target_workspace_id,amount,unit∈{GB,%}}`）、`astrophoto/storage/routes.py:202-204`（`POST /storage/migrations/preflight` 接受两种入参）、规则已写入 `docs/domains/storage.md:90-99`。前端无入口：`grep -rn "migrations/preflight" frontend/src` 零命中（前端只读任务进度，`frontend/src/api/storage.ts:90,97`）；MCP 无该能力（`grep -rln "storage/migrations" mcp/` 零命中）。
- 影响：能力仅对直接调用 HTTP 的调用方可见；若产品认为不需要，则应从契约页与 `docs/domains/storage.md` 撤下「部分迁移」章节或标注为内部能力；若需要，则缺一个前端入口与两个 MCP 工具，且 PRD R4 的「与整体位置迁移的关系」仍未定义。
- 选项与建议：A) 明确「部分迁移为 API/MCP 之外的内部能力，不做界面入口」并同步文档（成本≈2 行）；B) 立项补前端部分迁移入口 + MCP 工具（成本高，需 UI 设计）；C) 删除部分迁移能力，只保留按位置整体迁移（成本中，需删 `schemas.py:250-254`、`routes.py:202-204` 分支与 `docs` 8 行）。**建议 A**（现状可用、无用户可见缺口、最小改动），并把「是否删除能力」留给后续产品批次。

**B-2 离线数据根搬迁命令的去留（保留写搬迁 vs 收敛为只读预检）。**

- 证据：需求侧尚未拍板——`PRD.md:25-26`（「离线命令是否保留待定……倾向保留为只读预检、不做写入搬迁，最终由用户确认」）、`:45`（待确认第一项）。实现侧三种子命令都在：`astrophoto/storage/data_root.py:623-648`（`plan` / `move` / `rollback`）；文档把两者都当作维护路径描述：`docs/domains/storage.md:128-135`（含 `plan` 与 `move` 两条命令与 `rollback`）。
- 影响：保留写搬迁意味着第二条会真正改写根登记的路径，需要长期维护两套搬迁语义与文档；收敛为只读预检则必须删除 `move`/`rollback` 及相关根锁/标记逻辑（`data_root.py:414-601`），代价明显更大且会削弱无界面恢复能力。
- 选项与建议：A) 保留现状，文档明确「离线 `move` 为维护/救援路径，界面不依赖」（≈1 行，零代码改动）；B) 收敛为只读预检，删除 `move`/`rollback`（成本高、需回归 `data_root` 全部搬迁用例）；C) 保留但加限制（例如目标必须为空或仅允许停机后执行）。**建议 A**：现状与 `docs/domains/storage.md:128` 的既有表述一致，改动量最小；若产品希望收敛，应在专门 Feature 中处理而非本轮。

**B-3 归档状态口径：R1 未完成的数据目录 Feature 是否可以记为 `completed`。**

- 证据：`DEV.md:7-10`（R1「开发中」、R2/R3/R5「已实现」）、`DEV.md:64-66`（「归档时 R1 仍记录为开发中；……用户已确认保留未完成事项并归档；本次未重新执行完整 Feature 测试或将未验收项目标为通过」）；后续 `2026-12-05-05`／`2026-12-05-06` 承接模块职责收口（`report-01-archive-late.md:148-158`）。
- 影响：本轮按 D 处理并在归档 log 的「当前状态／未完成事项」中显式保留 R1 未完成与真实界面未验收；若用户认为「含未完成事项」应记为 `paused`，则归档目录应为 `archive/paused/refactor/`。
- 建议：维持 `completed`（用户已确认归档，且 R2/R3/R5 有实现与验证证据，R1 由后续 Feature 承接）；请主 Agent 或用户在汇报时确认这一措辞，必要时再改名目录。

### C — 证据不足需继续调查（3 项）

**C-1 F1 LOG-001 的 F-02「Agent Harness 辅助恢复」方案是否已被面板恢复取代。**

- 证据：`archive/2026-11-22-01-mcp-storage-init/04_DEV_LOG.md:43-44`（「现行 TECH §3 仍要求独立位置证据。用户正在讨论由 Agent Harness 辅助恢复的方向，方案和授权边界待确认」）；现行 `POST /storage/recovery/database` 只接受宿主本地路径并由前端提交（`astrophoto/storage/lifecycle.py:560-577`），MCP 无开库/恢复工具（`ls mcp/src/astrophoto_mcp/tools/` 无 `init.py`，`grep -rn "storage/open\|storage/init" mcp/src` 零命中）；「独立位置证据」要求仍在（`astrophoto/storage/recovery.py:105-118` 的 `_verify_default_workspace` + `registry.verify_restored_bindings()`）。
- 缺口：没有任何记录明确写下「Harness 辅助恢复已放弃／已由面板恢复取代」。仅凭工具缺失推断「已放弃」违反本轮规则，故留 C。
- 建议：需要一次用户或主 Agent 的一行确认；若确认放弃，在 `docs/domains/storage.md` 的恢复段补「恢复只通过宿主界面提交本地数据库路径，不提供 Agent 侧恢复入口」。

**C-2 「目录补齐部分成功保留现场」与「并发创建后目标消失」分支的等价性与测试覆盖。**

- 证据：`archive/.../03_TECH.md:60-62` 要求「某个缺项已创建而后续步骤失败，保留本次已创建的目录」与「并发创建时复查已经出现的路径，只有它仍是预期目录才继续」；实现 `astrophoto/storage/initializer.py:100-115`（先收集缺项逐个 `mkdir()`，捕获 `FileExistsError` 后复核，目标消失抛 `STORAGE_INITIALIZATION_FAILED`；最后统一复核全部路径并要求为目录）。静态读等价。现有用例覆盖「单缺/三缺」与「普通文件占位 → `INVALID_STORAGE_PATH` 且其余缺项不创建」（`tests/backend/test_storage_init.py:1037-1071`），但**未找到**针对「并发创建后目标消失」的专项用例（`grep -rn "disappeared after concurrent creation" tests/` 零命中，仅 `initializer.py:109` 与集成测试的 `STORAGE_INITIALIZATION_FAILED` 断言）。
- 缺口：该分支是归档 LOG-003 的修复结果，其回归证据缺失；不能断言「已被测试覆盖」。
- 建议：由后续实现方补一个 monkeypatch `mkdir` 抛 `FileExistsError` 且目标保持缺失的单测（归档 LOG-003 用的是临时探针，非仓库用例）。

**C-3 通知持久化的落盘位置与「通知保存失败不虚报」的实现对应关系。**

- 证据：设计稿 `docs/first-initialization-api-design.md:96-107` 列出「通知保存失败 → 不虚报已生成通知；保留可恢复的事件记录并报告诊断」；实现为 `astrophoto/storage/notices.py:13-14`（`config/notices.json`、`REPEATABLE_NOTICE_TYPES={"storage_created","settings_restored"}`）、`:60-92`（`pending` 标记与发布）、`:100-108`（确认只覆盖已发布 ID）。`docs/domains/storage.md` 只写「通知保留至用户确认」，未记 `config/notices.json` 与 `pending` 语义。
- 缺口：设计表的 8 行失败语义与实现是否一一对应未逐行核对（尤其「保留可恢复的事件记录」是否等价于 `pending` 通知）。
- 建议：若重建文档要写通知契约，需再核一次 `notices.py` 全量与 `runtime.py:136-146` 的 `settings_restore_event_id` 分工。

### D — 已明确完成或已放弃（6 项）

**D-1 `2026-11-22-01-mcp-storage-init` 整体已完成。**
依据：结项记录 `07_CLOSE.md:5,14-20`（用户 D-14 收窄范围后 1/1 Accepted）+ `06_TEST_REPORT.md:5-13`（RUN-003，Windows 10.0.26200 / Python 3.12.16）；索引状态 `00_FEATURE_INDEX.md:5,18-25`（`CLOSE · archived`、TEST_REPORT `passed`）。范围外场景（重启、补齐组合、路径冲突、JSON 损坏、真实宿主安装）按 `01_PRD.md:73` 退出当次验收，**不得视为已验证**。

**D-2 F1 记录的 `settings.json` 字段契约中 `imports.default_mode` 已整体失效（非文档未同步）。**
依据：归档 `03_TECH.md:57-58` 写「`workspace.write_policy=default`、`imports.default_mode=reference`、`cache.path=<root>/runtime/cache`、`cache.max_size_gb=20`」；现行 `astrophoto/storage/config.py:51-63`（`_CacheSettings{path,max_size_gb,former_paths}`）与 `:79-92`（`_StorageSettings` 含 `workspace/cache/preview/volume_quotas/location_quotas/workspace_order/settings_restore_event_id/software`，`extra="forbid"`）**没有 `imports` 段**，`grep -rn "default_mode" astrophoto/` 零命中；首建写入 `astrophoto/storage/initializer.py:176-181` 也不再写 `imports`。`cache.path`、`cache.max_size_gb=20`、`workspace.default_workspace_id`、`schema_version`、`revision` 仍一致。
处置：`docs` 未承诺该字段，故不属 A；归档 log 的「未完成事项 5」已标注，重写文档时不得搬运 `imports.default_mode`。

**D-3 F1 早期的 MCP `init()` 入口已两次被取代并且实现已完全移除。**
依据：`01_PRD.md:63-67`（D-08 取代 D-01）→ 现行面板开库（`docs/domains/storage.md:17`、`astrophoto/storage/lifecycle.py:241-250`）；`mcp/src/astrophoto_mcp/tools/` 无 `init.py`，`grep -rn "storage/open\|storage/init" mcp/src` 零命中；HTTP 侧 `POST /storage/init` 仅作为开库后的布局核对入口保留（`astrophoto/storage/routes.py:173-174`，`docs/api/http/contracts.md:26`）。

**D-4 `2026-12-05-01-data-directory-optimization` 的 R2/R3/R5 已实现并随用户确认归档。**
依据：`DEV.md:7-10`（三项「已实现」）、`DEV.md:64-66`（用户确认保留未完成事项并归档）；代码 `astrophoto/storage/lifecycle.py`、`recovery.py`、`notices.py`、`reset.py`、`routes.py:156-207`；文档 `docs/domains/storage.md:17,126,143,145-151`；用例 `tests/backend/test_storage_lifecycle_{async,recovery}.py`、`test_storage_notices_recovery.py`、`test_storage_reset.py`、`tests/integration/test_storage_data_root_relocation.py`（存在性核对，**未运行**）。R1 的未完成部分见 B-3。

**D-5 Alembic 迁移链已不存在，Schema 收敛为 V1 + `create_all`。**
依据（代码事实 + 后续取代关系，非「仅凭代码缺失」）：`astrophoto/database/manager.py:27,171-177`；`astrophoto/database/` 无 `migrations/`；反向断言 `tests/backend/test_storage_init.py:1147`、`tests/packaging/test_document_navigation.py:69`；后续 `2026-11-25-06-v1-legacy-remediation`（第一轮 `report-01-archive-early.md` F6）确立「旧开发库无需迁移或保护」，现由 `docs/domains/storage.md:155`、`docs/domains/equipment.md:31` 固化。**无显式「放弃 Alembic」记录**，此判定依据是后续 V1 收敛决定与现行实现，引用时应注明。

**D-6 账号级 `~/.astrophoto-control/` 协调目录已放弃。**
依据：`01_PRD.md:71`（D-12 用户决定）、`03_TECH.md:5-15`「不读取或迁移旧 `.astrophoto-control/`」；代码 `astrophoto/storage/data_root.py:33,54,56`（`anchor/config/roots.json`）与 `:292`（`runtime/locks/host.lock`），`grep -rn "astrophoto-control" astrophoto/` 零命中；`docs/domains/storage.md:101` 已按根内协调描述。

## 4. 归档摘要（已创建）

- 目标：`.agents/features/archive/completed/refactor/2026-11-22_数据根与开库生命周期/log.md`（新建，目录此前不存在，无覆盖）。
- 依据：两个来源 Feature 均判定为 D（D-1、D-4 + D-3/D-5/D-6 的取代链），且 7 个必需章节（标题／当前状态／当前需求／方案与决策 14 条／验收场景 S1–S7／影响文件（源→目标映射）／关键变化）均已按来源行号完整填写；历史日期与 2026-12-06 归档日期在「关键变化」分别标识。
- 未完成事项在归档中显式保留 6 条（触发点被取代、R1 未完成、真实界面未验收、测试未复跑、能力边界、产品未决项），未把任何未执行项写成通过。
- 源目录与 `assets/` **未移动、未删除**；归档 log 以「来源路径:行」引用，不复制原文件正文。

## 5. 删除候选逐文件判定（供主 Agent 决定，本轮未删除）

| # | 文件（项目相对路径） | 判定 | 保留原因／风险 |
| --- | --- | --- | --- |
| 1 | `archive/2026-11-22-01-mcp-storage-init/01_PRD.md` | **完全覆盖** | R1 需求、D-02…D-14、AC-01 与移出范围均已进归档 log；残留风险：AC-02…AC-07 编号与逐条措辞不再可查（其语义由 `tests/backend/test_storage_init.py:1037-1071` 承接） |
| 2 | `.../05_TEST_PLAN.md` | **完全覆盖** | TC-01 与「v0.7/v0.8 移出场景」已进 S1 |
| 3 | `.../00_FEATURE_INDEX.md` | **部分覆盖** | 保留原因：`current_phase`、审查门禁状态与「REVIEW-002 覆盖边界」是唯一台账；`06_TEST_REPORT`/`07_CLOSE` 的 blob 与哈希口径在此集中 |
| 4 | `.../03_TECH.md` | **部分覆盖** | 保留原因：`imports.default_mode` 等**已失效字段**的唯一原始清单（D-2）；R-03 并发竞态诊断的原始表述；「v0.8 历史方案」段是唯一记录「`ensure_top_level_directories` 曾为 Proposed」的地方 |
| 5 | `.../04_DEV_LOG.md` | **部分覆盖** | 保留原因：LOG-001 的 F-02「Agent Harness 辅助恢复」未决（C-1）；4 个 blob ID 台账；真实宿主 10 条回执的实际观测描述 |
| 6 | `.../06_TEST_REPORT.md` | **部分覆盖** | 保留原因：RUN-001（默认根场景失败、根因未定）、RUN-002（脚本准备好但未执行）、RUN-003 夹具未清理——这三条是「哪些场景从未真正验证」的唯一证据 |
| 7 | `.../07_CLOSE.md` | **部分覆盖** | 保留原因：K-001 提案原文与「用户选择不合并」的理由；44 份文件 SHA-256 归档核对结论 |
| 8 | `.../assets/**`（26 文件） | **无法处置** | 未读正文（含 2,028 行 `REVIEW-001_diff.patch`、9 份 pytest XML、`dev/host-init.json` 10 条宿主回执）；不得因「已归档」推定无用 |
| 9 | `archive/2026-12-05-01-data-directory-optimization/PRD.md` | **部分覆盖** | 保留原因：R4「退役整个位置 vs 部分素材转移」与「离线命令去留」的**待确认原文**（B-1/B-2 的唯一需求出处） |
| 10 | `.../DEV.md` | **部分覆盖** | 保留原因：R1「开发中」与「归档交接」原文（B-3 依据）；`DEV.md:36-43` 审查修复的修改位置清单（含前端/MCP 文件级去向） |
| 11 | `.../REVIEW.md` | **部分覆盖** | 保留原因：9 项 P1/P2 的**逐项位置与建议**（`astrophoto/...` 行号为 2026-12-05 快照，今已漂移）与两次复审的能力边界结论；本轮只按主题合并进决策 #13/#14 |
| 12 | `.../TEST.md` | **部分覆盖** | 保留原因：全部历史通过数字（33/77/10/25/8/141/223/62/59/3/40/47/43/19）与「真实界面待用户确认」原句；未复跑 |
| 13 | `.../docs/current-implementation.md` | **部分覆盖** | 保留原因：`:51-58` 的「现状 vs 产品文档」四条差异表是 DEC-03/DEC-09（产品页 `config.json`、引用导入）的证据出处；注意 `:8` 列出的 `failed` 状态**已不存在**，直接搬运会引入错误 |
| 14 | `.../docs/first-initialization-api-design.md` | **部分覆盖** | 保留原因：7 状态表 + 3 个 API + 10 条验收场景是**唯一完整契约原文**，而 A-1 的补写尚未发生；删除后 `docs` 无任何来源可对照 |
| 15 | `.../docs/first-initialization-plan.md` | **部分覆盖** | 保留原因：「已确定范围」的逐条推理、`AGENTS.md` 冲突同步要求（A-1/决策 #9 的依据）、以及末尾「工程处理方案」中仍适用的恢复协调原则 |

统计：**完全覆盖 2 / 部分覆盖 12 / 无法处置 1**（另有 `assets/` 26 个附件计为 1 项）。若主 Agent 决定清理，建议只处置 #1、#2 两类完全覆盖项，且必须先把 AC-02…AC-07 的措辞摘要补进归档 log 或 `docs/domains/storage.md` 的验证边界段。

## 6. 未覆盖项

1. `assets/**` 26 个附件正文（含 2,028 行 patch、9 份 pytest XML、3 组 test-run、`dev/host-init.json`）——只清点，未通读。
2. 任何运行验证：未运行 `pytest`、`ruff`、前端 typecheck/lint/build、真实宿主 8188 预览；`docs` 链接门禁也未运行（本轮不改 docs）。
3. `astrophoto/storage/{locations,migration,cache,capacity,reset,operations,history}.py` 只做定点 `grep`（部分迁移、重置、容量），未通读；`reset.py`（755 行）的备份/续跑细节未核。
4. 前端（`frontend/src/features/storage/*`、`frontend/src/api/status.ts`）只核了入口与 preflight/move 调用点，未核 `useStorageLifecycle` 的轮询节奏是否与 `docs/domains/storage.md:17` 的「低频」一致。
5. MCP 侧只确认「无开库/恢复/迁移工具」，未核 `tools/status.py` 读取的生命周期字段集合。
6. 产品页 `docs/product/场景/AstroPhoto 数据目录 生命周期.md`（`config.json`、`longest_edge`、`暂不提供搬迁`）未逐行核（归属 DEC-03，由 DOM 报告与主 Agent 处理）。
7. `docs/api/inventory.json` 作为生成产物未重新生成，149 条路由与枚举快照可能已与工作树差异（工作树有他人未提交改动）。

## 7. SELFAUDIT

SELFAUDIT: 实读 14/14 篇源 Markdown（`mcp-storage-init` 7 篇 + `data-directory-optimization` 7 篇，全篇无抽样；`assets/` 26 个附件 0 篇通读）；报告落盘 1 个文件（本报告）并另建归档 `log.md` 1 个；归档目录**已创建**（`archive/completed/refactor/2026-11-22_数据根与开库生命周期/`，判定 D 后建）；A=4、B=3、C=3、D=6（共 16 项）；删除候选 完全覆盖 2 / 部分覆盖 12 / 无法处置 1（另含 `assets/` 26 附件 1 项）；未覆盖：26 个附件正文、全部运行验证、`reset.py`/`migration.py`/`locations.py` 全文、产品场景页逐行、`inventory.json` 未重生成。

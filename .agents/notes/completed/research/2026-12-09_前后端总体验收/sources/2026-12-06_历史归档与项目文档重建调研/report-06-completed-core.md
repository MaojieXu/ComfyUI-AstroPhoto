# 第六阶段 V2 lane：三份重点 completed 复核

## 1. 任务与范围

复核三份第五阶段归档的 `completed` 是否仍满足完成条件（目标已获用户确认 + 当前版本对应测试实跑通过 + 适用验收齐备），并给出逐场景判定、测试实跑结果、建议目标路径与未覆盖范围。只写本报告，未修改日志、`docs`、代码、测试或配置。

完整阅读：

- `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/phase-06-lane-brief.md`、`guide_prompt-phase-06.md`、`report-05.md`、`report-06-inventory.md`、`log.md`
- `.agents/skills/feature-lifespan/SKILL.md`
- `.agents/features/archive/completed/feature/2026-11-28_移除通用命令节点/log.md`
- `.agents/features/archive/completed/feature/2026-11-28_六阶段十六分组分类与排序/log.md`
- `.agents/features/archive/completed/feature/2026-12-05_开库生命周期九状态与五步骤对外一致/log.md`
- `tests/nodes/test_registration.py`、`tests/integration/test_status_api.py`、`tests/backend/test_storage_lifecycle_async.py`
- `docs/modules/storage.md`（原 `docs/domains/storage.md`，见 §5 并发说明）、`docs/modules/nodes.md`（原 `docs/domains/node-list.md`）

抽样/定点阅读：`phase-04-decisions.md`、`2026-11-28_文件与序列分类及十四节点移除/log.md`、`2026-11-28_高斯模糊/log.md`、`2026-11-28_图像反相/log.md`、`2026-12-06_Siril候选能力/log.md`、`2026-12-06_节点双语与命令面/evidence/{COMMANDS,DECISIONS}.md`、`report-05-siril.md`、`report-05-build-siril-c.md`、`tests/integration/test_storage_init.py:287-320`、`tests/integration/test_storage_api.py:91-113`、`tests/integration/test_http_dispatch.py:205-245`、`astrophoto/storage/{lifecycle,routes,runtime,schemas}.py`、`extension/siril/{registry,commands,command_presentation,node_definition,routes}.py`。

已删除旧目录的原文通过 Git 只读恢复：`git show HEAD:.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md`、同目录 `DEV.md`/`TEST.md`、`HEAD:.agents/features/archive/2026-11-29-01-node-localization-follow-up/{PRD,TEST,DEV}.md`、`HEAD:.agents/features/archive/2026-12-05-01-data-directory-optimization/{PRD,REVIEW}.md`、`.../docs/first-initialization-api-design.md`。

范围分母：`archive/completed` 共 182 份日志，本 lane 只覆盖被点名的 3 份（各含 1 个验收场景）。

## 2. 方法与命令

工作树基线：Git HEAD `d9807ba`，`git status --short` 528 条改动，`git diff --cached` 为空（无暂存）。全部测试与探针在当前未提交工作树上运行。

| # | 命令 | 退出码 | 结果 |
| --- | --- | --- | --- |
| 1 | `uv run pytest -q tests/nodes/test_registration.py` | 0 | **6 passed** |
| 2 | `uv run pytest -q tests/integration/test_storage_api.py` | 0 | **64 passed** |
| 3 | `uv run pytest -q tests/integration/test_status_api.py` | 0 | **3 passed** |
| 4 | `uv run pytest -q "tests/integration/test_storage_init.py::test_open_reports_missing_database_or_default_workspace"` | 0 | **3 passed**（参数化 3 例） |
| 5 | `uv run pytest -q tests/integration/test_storage_data_root_relocation.py tests/integration/test_storage_reset.py` | 0 | **7 passed** |
| 6 | `uv run pytest -q tests/backend/test_storage_lifecycle_async.py` | 0 | **9 passed** |
| 7 | `uv run pytest -q tests/integration/test_siril_api.py` | 0 | **3 passed / 1 skipped**（skip：未设 `ASTROPHOTO_SIRIL_TEST_CLI`，`test_siril_api.py:255`） |

只读探针（`uv run python -c`，不写文件）：

| # | 探针 | 输出 |
| --- | --- | --- |
| P1 | `len(NODE_DEFINITIONS)`、`len(PUBLIC_WORKFLOW_GROUPS)`、`len(COMMANDS)` | 66 / 16 / 201 |
| P2 | `COMMANDS[name].describe()['node_id']`（`gauss`/`neg`/`asinh`/`seqcrop`） | 四者均为 `None`；读源码后确认 `commands.py:130` 把 `node_id` 固定为 `None`，该字段不反映节点注册 |
| P3 | 逐条调用 `describe()` 捕获 `KeyError` | 16 条抛 `KeyError: '01 Preparation and Stacking/01 Files and Sequences'`；`GROUPS` 仅 29 键（16 节点分组 + 13 命令级） |
| P4 | 构造 `StorageLifecycle(config_error=StorageError("DEV_SCHEMA_RESET_REQUIRED"))` 后 `open()`/`wait()` | `status=waiting_user`、`lifecycle_status=waiting_user`、**`step=checking_directory`** |

探针 P4 复现了 `tests/integration/test_http_dispatch.py:236` 的同一条失败路径，并额外打印 `step`，用于核对 `step` 的取值域陈述（见 §3.3）。

## 3. 结果

### 3.1 `2026-11-28_移除通用命令节点`（S1「只注册业务节点」）

日志：`.agents/features/archive/completed/feature/2026-11-28_移除通用命令节点/log.md:32-33`（自述「本轮未运行用例、未启动宿主」）。

| 判定项 | 证据 | 结论 |
| --- | --- | --- |
| 目标已获用户确认 | 唯一源文件 `PRD.md:154-155`（`git show HEAD:.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md`）**无 `@chat1` 标记**；同文件 R9/R10 均有 `@chat1`。日志 `:15` 声称「已确认 2026-11-28，@chat1」 | **证据不足** |
| 当前测试实跑 | 命令 1：6 passed；`test_registration.py:143-144` 断言 `len(COMMANDS)==201` 且注册集合恰为 66 个 `AstroPhotoSiril*` id（集合相等，多一个即失败）；`:131` 断言公用节点恰为 5 个 | **覆盖「148 通用命令节点不注册」部分** |
| 现行实现与 R1 一致性 | R1 第二句要求移除「未经业务设计的高斯模糊、反相节点」；现行 `extension/siril/registry.py:26,32,87` 注册 `INVERT`、`GAUSSIAN_BLUR`，`test_registration.py:144` 的集合含 `AstroPhotoSiril_gauss`、`AstroPhotoSiril_neg`，`docs/modules/nodes.md:112,156` 也列这两个节点 | **与 R1 相反** |

重新公开的书面依据：`2026-12-06_节点双语与命令面/evidence/COMMANDS.md:30`（`neg` 图像反相）、`:44`（`gauss` 高斯模糊）与 `DECISIONS.md:41`（σ=1 初值）；`2026-12-06_Siril候选能力/log.md:35-36` 记「R31 曾下架后重新公开」。但该份候选台账同时写明这些是工程归并决定，且两个对应 completed（`2026-11-28_高斯模糊/log.md:13`、`2026-11-28_图像反相/log.md:13`）自述 **「用户确认：无」**。因此「保留这两个节点」没有可定位的用户决定。

当前分母：201 条命令中 66 条登记为业务节点，135 条不产生节点（其中 119 条 `describe()` 可用、16 条抛 `KeyError`，见 F7）。日志里的「148」是当时命令表的数字，属历史标识，与现行计数不可直接比对。

另需注意：`test_registration.py:220` 的 `COMMANDS["seqcrop"].describe()["node_id"] is None` 是恒真断言（`commands.py:130` 把 `node_id` 写死为 `None`，对任何命令都成立），不能作为该场景证据；「命令级节点不注册」实际由 `:143-144` 的注册集合相等承担（见 F9）。

**判定：拆回活动。** 理由：R1 的后半句被现行实现与现行节点清单否证，且该变更缺用户确认；同一日志又自述未跑用例，无法以当时证据支撑 completed。本轮 6 passed 只能支撑拆出的「通用命令节点不注册」子场景。

**建议目标路径**：`.agents/features/2026-11-28_移除通用命令节点/log.md`（拆回活动），S1 收窄为「201 条命令中仅 66 条登记为业务节点，其余 135 条不登记为节点」，并把「高斯模糊与反相节点是否保留」单列为待用户决定项；用户确认保留后，该子场景可按本轮 6 passed 重新归档 completed。

### 3.2 `2026-11-28_六阶段十六分组分类与排序`（S1「16 分组按数字前缀排序」）

日志：`.agents/features/archive/completed/feature/2026-11-28_六阶段十六分组分类与排序/log.md:32-33`（自述「本轮未运行用例、未启动宿主」）。

| 判定项 | 证据 | 结论 |
| --- | --- | --- |
| 目标已获用户确认 | PRD R9（`@chat1`）确认「按处理阶段与功能分组、单张与序列同组、保留搜索、按流程排序」；六阶段方案见 `HEAD:.../2026-11-29-01-node-localization-follow-up/PRD.md:95-98`（写「按已确认方案」，但该文件**无任何 `@chat1` 标记**）；16 个二级分组由实现确定 | **阶段级可核、16 组切分依据较弱** |
| 分类数据实跑 | 命令 1：6 passed；`test_registration.py:191-208` 断言 16 个分类的节点计数 `4/2/5/2/4/3/6/4/5/4/9/3/5/6/3/1`（合计 66）；`:209-210` 断言分类前缀与展示名；`:213-215` 断言目录行的分类与 `title_zh` 搜索别名；`:216-218` 断言序列变体与其基命令同分类 | **通过（数据面）** |
| 文档一致性 | `docs/modules/nodes.md:3` 声明 71 节点 / 5 公用 / 16 分组 / 66 Siril；`### ` 二级标题实为 16 个且按 01→06 排列；`AstroPhotoSiril` 表格行 66 条 | **一致** |
| 排序与搜索的真实宿主验收 | 无任何用例断言分类顺序或宿主搜索；`HEAD:.../2026-11-29-01/TEST.md:169` 记「真实宿主节点目录显示：待用户确认」，`:171` 记「画布实际显示由用户确认」；本日志 `:33` 自述未覆盖宿主渲染、字母排序与搜索 | **未验收** |

数字前缀使分类字符串在字典序下即为流程序（`command_presentation.py:305` 注释也以零填充前缀保证顺序），但这是数据的静态性质，不等于宿主排序行为已被验证。

**判定：拆回活动**（原 S1 同时包含已实测的分类数据与未验收的宿主排序/搜索）。建议拆为两条：

- 「16 分组分类与 66 节点计数、序列变体同组、搜索别名数据」→ 可按命令 1 的 6 passed 维持 completed（现路径不变，日志内删去排序与搜索断言）。
- 「真实宿主目录按数字前缀排序、搜索命中」→ 新活动场景，建议路径 `.agents/features/2026-11-28_目录排序与搜索（宿主界面验收）/log.md`，验收方式为真实宿主与用户预览，不能用 `test_registration.py` 代替。

### 3.3 `2026-12-05_开库生命周期九状态与五步骤对外一致`（S1「状态与步骤对外一致」）

日志：`.agents/features/archive/completed/feature/2026-12-05_开库生命周期九状态与五步骤对外一致/log.md:26-27`。

| 断言 | 当前证据 | 结论 |
| --- | --- | --- |
| 9 个生命周期状态存在，两接口取同值 | `astrophoto/storage/lifecycle.py:29-30`（`StoragePhase` 9 值）、`:174`（`status` 与 `lifecycle_status` 同取 `_phase`）；`routes.py:18-23` 的 `/storage` 在 `ready` 时用 `service.snapshot()` 覆盖 `status`，`runtime.py:323` 可返回 `degraded` | **结构成立，但「同值」仅对 `lifecycle_status` 成立** |
| 五个固定步骤 | `lifecycle.py:31`（`StorageStep` 5 值）、`:160-163`（仅在 `opening` 时可写）、`open_storage_resources` 的 `progress` 回调（`:63-64`） | 值域成立 |
| `step` 只在 `opening` 非 null | 探针 P4：`waiting_user` 时 `step=checking_directory`；`lifecycle.py:719-736` 失败分支只改 `_phase`/`_error`，**不清 `_step`**；`test_storage_init.py:310` 正是在失败态断言 `step == "preparing_database"` | **日志 R2 与预期文本错误** |
| 搬迁/重置细分阶段不写 `step` | `lifecycle.py:273`、`:377` 置 `None`；命令 5：7 passed（`test_storage_data_root_relocation.py:44,136`、`test_storage_reset.py:58-66`） | **通过** |
| 轻量查询不做全量扫描 | 命令 2：64 passed；`test_storage_api.py:91-113` 用必失败的 `snapshot` 替身断言浅查询仍返回 `ready`/`storage_instance_id`/`data_root`/`notices` 且不含 `operations` | **通过** |
| 两接口逐字段同值 | 无专门用例；`tests/` 内 `lifecycle_status` 只出现在函数名（`test_lifecycle_status_avoids_full_storage_scan`），无字段断言 | **未直接验证** |
| `not_open → ready` | 命令 3：3 passed（`test_status_api.py:74-86` 断言 reopen 后 `/storage/lifecycle` 为 `ready` 且 200；`:61` 断言 `not_open`） | **通过** |
| 状态迁移覆盖 | 命令 6：9 passed（覆盖 `opening`/`ready`/`closed`/`closing`/`waiting_retry`/`waiting_user` 分支）；命令 5 覆盖 `relocating`/`resetting` | **通过** |

关键纠正依据：`HEAD:.agents/features/archive/2026-12-05-01-data-directory-optimization/docs/first-initialization-api-design.md:37` 明写「not_open、ready、closed 的 step 为 null；**waiting_retry、waiting_user 保留最近失败步骤**」。也就是说实现与设计稿一致，日志 R2 与 `docs/modules/storage.md:21`（原文「`step` 只在 `opening` 期间非 null」，与原 `docs/domains/storage.md:21` 同句）都比设计稿更窄。日志 `:19` 已自行登记 `degraded` 偏差，`:27` 也登记了「两接口逐字段比对无专门用例」。

**判定：维持 completed（须两处记录/文档修正，不需重开验证）**。必改：①日志 `:15` 的 R2 与 `:25` 的预期改写为设计稿口径（opening 内取五值；waiting_retry/waiting_user 保留最近失败步骤；not_open/ready/closing/closed 为 null）；②「两接口 `status` 同值」限定为 `lifecycle_status` 字段，并保留 `degraded` 例外（`/storage` 的 `status` 可为 `degraded`，`lifecycle_status` 仍是阶段值）；③同步 `docs/modules/storage.md:21` 同一句。若主 Agent 判定记录不可在本阶段修正，则该场景应拆回活动，剩余验证为「两接口字段一致性专门用例 + 修正后的步骤口径」。

## 4. 发现的问题与处置建议

| 编号 | 类型 | 问题 | 证据 | 建议 |
| --- | --- | --- | --- | --- |
| F1 | 待用户决定 | `移除通用命令节点` R1 要求移除的高斯模糊、反相节点现为公开节点；重新公开只有工程归并记录，无用户决定 | §3.1；`COMMANDS.md:30,44`、`DECISIONS.md:41`、`2026-12-06_Siril候选能力/log.md:35-36` | 主 Agent 向用户确认「保留 / 移除」，再决定该场景维持或收窄 |
| F2 | 待修（记录） | 日志声称 R31「已确认 @chat1」，源文件无该标记 | `PRD.md:154-155` vs 日志 `:15` | 拆回时改写为「历史需求，确认来源缺 `@chat1` 标记」 |
| F3 | 待修（记录） | 两份 completed 自述「本轮未运行用例」，与 completed 判定口径不符 | `移除通用命令节点/log.md:32`、`六阶段十六分组分类与排序/log.md:32` | 拆分后在被保留的 completed 中写入本轮实跑命令与通过数 |
| F4 | 待修（记录） | 十六分组的排序/搜索属宿主界面行为，无测试、历史 TEST 记「待用户确认」 | §3.2 | 按 §3.2 拆出活动场景 |
| F5 | 待修（文档/记录） | `step` 取值域在日志与 docs 中比设计稿更窄 | §3.3；`first-initialization-api-design.md:37`、`docs/modules/storage.md:21` | 只改文字，不改代码行为 |
| F6 | 待修（记录） | 「两接口 status 同值」未限定字段、无专门用例 | `routes.py:18-23`、`runtime.py:323` | 改为 `lifecycle_status` 同值 + `degraded` 例外；如需断言，另立活动场景补用例 |
| F7 | 待修（实现，P2） | 16 条非公开命令仍指向已删除的旧分类键，`describe()` 抛 `KeyError` | 探针 P3；`commands.py:126`、`command_presentation.py:330-337` | 现无生产调用路径（`node_definition.py:18` 与 `routes.py:32` 只处理公开节点），属潜伏不一致；建议后续在映射时补齐或移除这些命令的旧分类 |
| F8 | 转主 Agent | 相邻 completed 的三处状态问题：`2026-11-28_文件与序列分类及十四节点移除/log.md:29` 自述「未运行宿主，也未运行 pytest」却归档 completed；`2026-11-28_高斯模糊`、`2026-11-28_图像反相` 自述「用户确认：无」却 completed | 三份日志正文 | 不在本 lane 三份内，但与 F1 同一代码面；建议由主 Agent 一并决定改判或补证 |
| F9 | 待修（测试） | `test_registration.py:220` 断言恒真，无法支撑「命令级节点不注册」 | `commands.py:130`（`node_id` 恒为 `None`）；探针 P2 | 删除该行，或改为断言 `catalogue()` 不含该命令、注册集合不含对应节点 id；同一场景的证据已由 `:143-144` 的集合相等提供 |

本轮未修改任何日志、`docs`、代码或测试；无已修项。

## 5. 未覆盖范围与限制

1. **真实宿主与真实界面**：未启动 8188，未做节点目录渲染、排序、搜索、`/object_info` HTTP 级别的界面验收；本 lane 的全部节点场景结论只到「注册数据 + 分类数据 + 用例」层面。
2. **真实 Siril CLI**：未设 `ASTROPHOTO_SIRIL_TEST_CLI`，`tests/integration/test_siril_api.py` 有 1 例 skip。三份场景的断言都不依赖真实 Siril，但历史验收（`HEAD:.../2026-11-28-02/TEST.md`）曾依赖它，本轮未复跑。
3. **并发文档重组**：本 lane 开始时 `docs/domains/{storage,node-list}.md` 存在，运行中被并行 lane 重组为 `docs/modules/{storage,nodes}.md`（`docs/api/http/routes.md` 等生成页同期删除）。本报告已改用现行路径复核同一句话，行号 `:21` 与 `:3` 均按重组后文件核对；若该 lane 继续改写，`docs/modules/storage.md:21` 需重新定位。
4. **只覆盖 3/182 份 completed**：其余 179 份未复核；`report-06-inventory.md` §5 的空白仍成立。
5. **未逐字重读历史源**：旧目录已删除，采用 `git show HEAD:` 定点恢复必需段落（R9/R10/R15/R31/R33、TEST 表、初始化接口设计稿），未通读全部 178 行 PRD 与 1,205 行审计台账。
6. **探针 P4 的边界**：只构造 `config_error` 一条失败路径，未覆盖 `preparing_storage`/`finalizing` 在失败态下的保留值；结论「`step` 可在非 opening 态非 null」由该一条路径加 `lifecycle.py:719-736` 的静态阅读共同支撑。

## 6. 模型与实际执行披露

- 派发配置标注目标模型 `opencode-go/deepseek-v4.1-flash`、推理等级 `high`。本 lane 运行环境未暴露可自证的模型/提供商标识，**不作自证声明**，以主 Agent 的派发记录为准。
- 并发：本 lane 为单条子 Agent，未再派发下级；期间观察到并行 lane 正在改写 `docs/`（见 §5.3），因此 docs 行号核对按读取时刻的文件内容记录。
- 失败与重试：本 lane 无 429 或工具失败；全部命令一次通过，退出码已在 §2 记录。未出现文件覆盖：`report-06-completed-core.md` 为新建，写入前 `ls report-06*` 只有 `report-06-inventory.md`。

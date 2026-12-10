# report-02 · A6 `2026-11-25-06-v1-legacy-remediation` 分类与归档调查

## 0. 报告头

| 项 | 值 |
| --- | --- |
| 角色 | 第二轮只读调查员兼归档执行者（子 Agent a6，单源目录） |
| 实际模型 | `PI_PROVIDER=opencode-go`、`PI_MODEL=deepseek-v4.1-flash`、`PI_REASONING_LEVEL=high`。**不是**任务假定的非 flash「DeepSeek V4.1 High」；本环境可用档位同上轮，与 `report-01.md` §0 一致，未冒充 |
| 调查日期 | 2026-12-06（按任务规定）。如实补充：本会话目录时间戳为 `2026-12-07T00-54-55Z`（UTC），两者差异仅为跨零点，仓库无提交发生在期间 |
| Git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（`Update AstroPhoto workspace`，分支 `main`） |
| 工作树既有改动（不归因本轮） | `D .agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；`?? .agents/features/archive/2026-12-05-01-standardization/`；`?? .agents/features/archive/completed/`；`?? .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`；`?? .agents/skills/feature-lifespan/` |
| CodeGraph | 仓库无 `.codegraph/`，按 AGENTS.md 跳过，全部用 `rg`/`read` |
| 本轮实际写入 | 仅 1 个文件：本报告（运行器指定路径）。**未创建** `.agents/features/archive/completed/refactor/2026-11-25_V1遗留清理/`（判定非 D，见 §5） |
| 禁止事项遵守 | 未改 `docs/`、代码、其他归档、其他 Feature 文件；未执行 git 写操作；未运行 pytest/构建/脚本；未删除任何文件 |
| 源目录规模 | 8 篇 / 2,046 行 / 0 附件（`.agents/features/archive/2026-11-25-06-v1-legacy-remediation/`） |

## 1. 覆盖与读取清单

### 1.1 必读输入（6/6 已读）

| 文件 | 读取范围 | 用途 |
| --- | --- | --- |
| `AGENTS.md` | 1-82（全） | 项目约束基线 |
| `.agents/skills/feature-lifespan/SKILL.md` | 1-103（全） | 归档规则、log.md 固定章节 |
| `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/log.md` | 1-93（全） | 第一轮状态与第二轮授权 |
| `…/guide_prompt-phase-02.md` | 1-23（全） | 本轮任务边界与分类要求 |
| `…/report-01.md` | 1-305（全） | CON/SUP/DEC 编号与第一轮结论 |
| `…/report-01-archive-early.md` | §3.6（118-123）、§4 相关行（107、185、227-236、274、281） | F6 的第一轮条目 EARLY-56…EARLY-60 |

### 1.2 源目录 8 篇逐篇读取（全读 5 / 部分 3）

| 文件 | 行数 | 实读 | 说明 |
| --- | --- | --- | --- |
| `PRD.md` | 74 | 1-74 全读 | D1–D5、FR-chat1-001..005、非目标 |
| `CLOSE.md` | 23 | 1-23 全读 | 关闭范围、6 项未复审、K-chat2-001..003 |
| `DEV.md` | 139 | 1-139 全读 | TASK-chat1-001..007、chat4–chat7 审查任务、TASK-chat2-001/002 |
| `REVIEW.md` | 113 | 1-113 全读 | 4 轮审查、16 项发现状态、基线哈希 |
| `TEST_REPORT.md` | 53 | 1-53 全读 | RUN-chat2-001..005 真实数字与未覆盖项 |
| `AUDIT.md` | 1,205 | 1-120、300-420、1,109-1,205 + 全部标题 + 关键词定点（约 300 行，**25%**） | §1 判定依据、§3 摘要、§5 冲突判定、§8 验证计划、尾部状态追加读全；**§6（400-733）/§7（734-1,112）逐文件与逐用例表未逐行** |
| `DEV_LOG.md` | 261 | 230-261 + 定位行（约 50 行，**19%**） | 12 个 `###` 段落，仅读 chat2-006/007 与若干被引用行 |
| `TEST_PLAN.md` | 178 | 140-178（约 39 行，**22%**） | chat5/chat6/chat7 修订与补齐段，前半用例矩阵未读 |

### 1.3 代码与文档核对（静态阅读，**未运行**）

`astrophoto/database/manager.py`、`astrophoto/api/contract.py`（89-138）、`astrophoto/storage/{migration.py,routes.py}`、`astrophoto/assets/fits.py`、`astrophoto/assets/catalog/{rules.py,queries.py,schemas.py}`、`astrophoto/assets/library/queries.py`、`extension/siril/{node_definition.py,registry.py,commands.py,nodes/*.py 抽样}`、`scripts/import_library_test_assets.py`、`tests/packaging/test_contents.py`、`frontend/src/host/{notify.ts,locale.ts,nodeBookmarks.ts}`、`frontend/src/types.ts`、`frontend/src/i18n/locales/{en,zh}/sidebar.json`、`docs/architecture/ownership.md`、`docs/development/{standardization.md,setup-and-testing.md}`、`docs/domains/{storage.md,equipment.md}`、`README.md`、`.pre-commit-config.yaml`、`pyproject.toml`。

### 1.4 分层口径

| 层 | 本轮覆盖 |
| --- | --- |
| L0 清点 | 源目录 8 篇 / 2,046 行全部清点 |
| L1 通读 | 5/8 篇逐字；3 篇按章节/标题/定点（AUDIT 25%、DEV_LOG 19%、TEST_PLAN 22%） |
| L2 代码核对 | 约 22 处断言级核对，均附行号 |
| L3 运行验证 | **未执行**（无 pytest、无构建、无宿主、无 Siril） |

## 2. 源→功能点→处置映射

F6 内容混杂，按实际功能拆为 8 组。处置含义：A/B/C/D 见 §3；「落点」为本轮建议（未实施）。

| # | 功能点 | 源位置 | 关键内容 | 处置 | 建议落点 |
| --- | --- | --- | --- | --- | --- |
| G1 | **「v1 不保留兼容层」六条全局规则 R1–R6** | `AUDIT.md:18-25` | 无历史版本 / 最新设计唯一 / 禁兼容实现 / Schema 直接重构 / 彻底替换 / 复用优先 | **A-01**（原则已升级为项目规则 `AGENTS.md:52`，审计判据与 31 类模式无现行承载） | `docs/development/standardization.md` 增检查项，或 `docs/architecture/ownership.md` 增一节 |
| G2 | **四项具体决断 D1–D5（用户 2026-11-25 确认）** | `PRD.md:19-25` | D1 单一 Schema 源；D2 只留目标宿主 API；D3 保留工作区搬迁；D4 canonical 名称；D5 真实宿主验证门禁 | **D-01…D-05**（逐项核对为现行事实）；D5 的「分别记录真实宿主与离线结果」已在 `docs/development/` 体系内 | `docs/domains/storage.md`、`docs/domains/equipment.md`（已部分覆盖） |
| G3 | **「不是兼容层」保留白名单** | `AUDIT.md:27-39` | 工作区搬迁、`DEV_SCHEMA_RESET_REQUIRED`、`RECOVERY_REQUIRED` 等 fail-fast、系统窗口缺失回退网页、宿主通知缺失回退页内反馈、`catalog.CAPTURE` 映射、`vendor/comfyui`、FastMCP `mode="legacy"`、工作流 `{image}`/`canvasDataURL` 序列化 | **B-04**（是否入 docs 及落点需选择；白名单末两项已因绘图板下线而失效，见 A-04/B-01） | `docs/architecture/ownership.md` 或 `docs/development/standardization.md` |
| G4 | **审计编号与覆盖方法** | `AUDIT.md:41-75`、`:400-1,112`；`DEV.md:22-139`；`REVIEW.md:1-113`；`TEST_PLAN.md`；`TEST_REPORT.md:3-53`；`CLOSE.md:15-21` | 文件编号（F-chat1-001…031）、任务编号（TASK-chat1-001…007 / TASK-chat2-001/002 / TASK-chat4-001…chat7-001）、过程记录（DEV-chat2-001…007）、审查发现（REVIEW-chat4/5/6/7-001-F0x）、用例（TC-chat1-00x）、运行（RUN-chat2-001…005）、知识候选（K-chat2-001…003）；口径 327 维护文件 / 360 用例 / 31 项发现 | **C-01/C-02**（§6–§7 未逐行核，编号体系只可迁移而不删除） | 保留归档；编号互引不迁移 |
| G5 | **复用优先判定记录（F-chat1-030）** | `AUDIT.md:366-380` | 7 项自研的必要性结论（`rename_noreplace`、`file_hash`、keyset 分页、ZIP 打包、PowerShell 目录选择器、vendored 组件、MCP 客户端校验）+ 1 项待核（`_dependencies.py` 双导入上下文） | **A-05 级**：结论仍成立且 `extension/siril/_dependencies.py` 已按「双导入上下文」定案（`AUDIT.md:495`），但无现行方法记录 | `docs/development/standardization.md`（「新增依赖前核对」段落） |
| G6 | **真实宿主验证门禁与方法** | `PRD.md:25`；`AUDIT.md:1,128-1,175`；`TEST_REPORT.md:3-53` | 重启 8188、host pytest、`test:host`、Classic/Nodes 2.0 双模式、隔离 Data Root、分别记录 | **D-05**（方法已固化到 `docs/development/setup-and-testing.md`）；未验证项见 C-04 | 已覆盖 |
| G7 | **残留未完成项** | `CLOSE.md:8`（6 项无独立复审）；`AUDIT.md:1,167-1,171`（§8.4 四个复选框全为 `[ ]`）；`TEST_REPORT.md:14,53`；`CLOSE.md:15-21` | 独立复审缺失、完成前检查未勾、真实 Siril CLI/第二物理卷/宿主重启未验、3 条知识候选 Proposed | **B-02/B-03/B-05 + C-03/C-04** | 不迁移；留 Feature 或转新任务 |
| G8 | **具体代码整改（31 项发现落地）** | `AUDIT.md:81-388` | Alembic 清零、回执双名、旧路由、旧错误码、`toast.add`、`settingsValues`、死导出、`image_result_type` 默认、语言轮询… | **D-06…D-12**（今日代码逐项核对，多数已落地且未被后续 Feature 回退） | 无需文档落点 |

## 3. 逐条分类

### 3.1 A：已有决定但 docs 未同步（6 条）

| # | 事项 | 决定与证据 | 现行 docs 状态 | 影响与建议 |
| --- | --- | --- | --- | --- |
| A-01 | 「不为旧版本保留兼容层、不留双轨、不留 Schema 迁移」的可执行判据（R1–R6 + 31 类残留模式） | 用户 2026-11-25 确认（`PRD.md:19-25`、`AUDIT.md:18-25`）；已升级为项目规则 `AGENTS.md:52`（由提交 `0f35c74`「Refactor AstroPhoto architecture and node previews」2026-12-04 引入） | `docs/development/standardization.md` 全文 158 行**无**「兼容层/双轨/旧入口/Zod 迁移」检查项（最接近的是 `:27` 旧错误词条、`:88` 迁移任务参照）；`docs/architecture/ownership.md` 亦无 | 新增功能时无法自查兼容残留，只能靠个人记忆。建议在 `standardization.md` 增「兼容残留自查」小节：判据 1 条 + 白名单链接 + 常见模式（双名、默认命令名、暴露内部表名、手写持久化轮询、旧密码/旧 token）。落点属 DEC-11 待用户确认项，本报告不代决 |
| A-02 | D1 的「为何没有迁移脚本」理由 | 用户 D1（`PRD.md:21`）+ 实现（`astrophoto/database/manager.py:27` `SCHEMA_REVISION = 1`、`:120-124` 版本不符即 `DEV_SCHEMA_RESET_REQUIRED`） | `docs/domains/equipment.md:31` 已写「V1 由 SQLAlchemy metadata 初始化，SQLite `user_version` 标识版本；旧开发库无需迁移」——**事实已同步**，但无「为何不做迁移」的决策依据 | 只缺 1 句理由（开发期无存量用户、v1 未发布）。低工作量，无需用户裁决 |
| A-03 | D3 工作区搬迁 vs 「禁止 Migration」的边界 | 用户 D3（`PRD.md:23`）+ `AUDIT.md:390-398` §5 判定 | `docs/domains/storage.md:90-98,119,124` 已描述搬迁能力与 `runtime/migrations/`；正文未声明「搬迁不是历史版本兼容」 | 读者可能把 `storage/migrations/*` 误当待删兼容层（F6 自身就是这种误判的高风险区）。建议 `storage.md` 迁移段加 1 句边界说明 |
| A-04 | 绘图板已下线，但文档与前端仍残留其痕迹 | 代码事实：`nodes/` 仅 `__init__.py`、`collect_result.py`、`registry.py`、`scientific.py`；`frontend/src/features/` 无 `drawing/`；`docs/architecture/ownership.md:24` 已把 `nodes/` 写成「V3 Schema 和执行入口；科学节点读文件并交还路径」 | **仍残留 3 处**：`docs/development/setup-and-testing.md:11`「V3 扩展入口，**绘图板**与科学数据节点」；`frontend/src/i18n/locales/en/sidebar.json:78` `"nodeRegistered": "Drawing node registration"` 与 `zh/sidebar.json:78`「画板节点注册」（两文件键对称但语义已死）；`frontend/src/types.ts:4-5` `DrawingValue`/`DrawingWidget` 无引用（`rg` 仅命中小黄自身定义） | `setup-and-testing.md:11` 属事实错误，可直接改（1 行）；i18n 死键与死类型属清理项；`README.md:58` 致谢保留与否是产品态度 → B-01。注意 `AUDIT.md:554-557,600,689` 曾把 `features/drawing/**`、`host/drawing.ts`、`nodes/ComfyUIFEExampleVueBasic.py` 判为 CLEAN 保留，该结论已被后续提交取代 |
| A-05 | 复用优先判定的现行方法（G5） | `AUDIT.md:366-380`、`:495` | `docs/development/standardization.md` 无「新增依赖前先查现有实现/标准库/成熟方案」的可执行步骤 | 与 A-01 同属标准化页缺口，建议合并一次编辑，不单独立项 |
| A-06 | 兼容残留清零的**现行事实**与规则不符（本目录不能归档为 completed 的直接原因） | `AGENTS.md:52` 禁止双轨；`2026-12-05-04-modular-node-interface/PRD.md:33` 要求删除 `extension/siril/node_definition.py` 旧适配（见 `report-01-archive-late.md:143-144,207,228`） | 今日仍存在：`extension/siril/node_definition.py:7-19` 旧 `NodeDefinition`；`extension/siril/registry.py:5,73-87` `_registered_declaration` 过渡包装；**64** 个 `extension/siril/nodes/*.py` 仍 `from ..node_definition import NodeDefinition`（例 `arithmetic.py:8`）；`tests/packaging/test_contents.py:117` 固定其发行；`astrophoto/api/contract.py:102-113` 仍保留 `raw`/`native`/`typed`/`json_limit`/`caller`/`requires_storage`/`body_required`/`unauthorized_response`/`validation_error`/`single_query_values`/`invalid_request_status`/`quiet` 多开关（`report-01.md:227` CON-22 称「16 个开关」） | 这不是 F6 自身遗留，而是后续 Feature 未清；但 F6 的整仓验收条件 AC-01（`PRD.md:31-35`）与 §8.4 门禁（`AUDIT.md:1,169`）在今天为假。**代码清理需独立任务**（属 2026-12-05-04 / 12-05-05 的处理范围），docs 侧应在 `docs/development/node-interface.md` 披露「两试点 + 其余 64 个仍走旧类型」 |

### 3.2 B：确需用户选择（5 条）

| # | 事项 | 证据 | 影响 | 可选方案与建议 |
| --- | --- | --- | --- | --- |
| B-01 | 绘图板能力的最终态度 | 能力已无载体（`nodes/` 4 文件、无 `features/drawing/`）；`README.md:58` 仍致谢「Vue 绘图板示例来自 ComfyUI_frontend_vue_basic」；`sidebar.json:78` 留有「画板节点注册」文案；`AUDIT.md:39` 曾把「工作流 `{image}`/`canvasDataURL` 序列化」列为必须保留的宿主契约 | 用户/贡献者从 README 会以为产品含绘图板；死 i18n 键会让下一个改侧栏的人误判能力存在 | A 确认下线：改 `setup-and-testing.md:11`、删 2 个 i18n 死键与 2 个死类型、README 致谢改写为「历史示例来源」；B 保留致谢原文（成本 0，但持续误导）；C 恢复能力（需重新立项）。建议 A（不改 `{image}`/`canvasDataURL` 宿主序列化契约，仅清文档与死代码） |
| B-02 | 3 条知识候选是否落地 | `CLOSE.md:15-21` 明确「三项均待用户选择」，状态全为 `Proposed`：K-chat2-001（公开字段改名时用维护脚本计划函数 + 夹具做 HTTP 双断言）、K-chat2-002（宿主设置持久化三分支测试）、K-chat2-003（端到端验证先核对 Data Root/队列，部分失败先对账） | 这是 F6 唯一「用户尚未回答」的记录；若不选，随归档消失 | A 全部写入 `docs/development/setup-and-testing.md`（K-002/K-003 目标即该页）；B 只写 K-002；C 全部放弃并在归档记录理由。建议 A：三条都是可复用的验证手法，且目标页已存在 |
| B-03 | 6 项审查发现是否补独立复审 | `CLOSE.md:8`「最后 6 项尚无独立复审记录」；`TEST_REPORT.md:53`「独立复审待执行」；对应 `REVIEW.md:69-113`（chat6-F01..F03、chat7-F01..F03） | F6 的「已修复」结论目前只由实施 Chat（chat2）自证 + 第三/四轮审查者复核；`AUDIT.md:1,167-1,171` 的完成前检查 4 项全未勾 | A 由新一轮审查者按原触发条件复核 6 项并核销（成本：1 次只读审查）；B 接受「实施者验证」并在此归档标注「未经独立复审」；C 不复核但把 6 项转为现行待办。建议 A（我已静态核对其中 3 项现状，见 C-03；剩余无法只读定论） |
| B-04 | 「不是兼容层」白名单（G3）是否进 docs | `AUDIT.md:27-39` 9 条；其中「工作流 `{image}`/`canvasDataURL`」「`vendor/comfyui`」仍有效，「`nodes/ComfyUIFEExampleVueBasic` 序列化」条目已随绘图板下线失效 | 重建文档时最容易被误删的恰是这张表（如把 `storage/migrations/*` 当兼容层删除） | A 并入 A-01 的标准化页小节；B 只写 `docs/architecture/ownership.md` 的「保留能力」段；C 不迁移、仅留归档。建议 A，并在表内标注绘制板条目已失效 |
| B-05 | 未验证的真实环境是否补验 | `TEST_REPORT.md:14`（Siril CLI、第二物理卷、npm 1.59.6 类型包未得）、`:53`（真实宿主未重启验证新 Python 行为）、`AUDIT.md:1,160-1,166` | 这些是环境依赖项，今天是否可验需用户提供宿主/Siril/第二卷 | A 集中补一次真实宿主 + Siril 验证；B 接受环境限制、在 docs 注明「未在真实 Siril 验证」；C 延后。建议 B（与 `docs/integrations/siril.md` 的既有表述一致，避免再次积压） |

### 3.3 C：证据不足需继续调查（5 条）

| # | 事项 | 为何不足 | 已取得的部分证据 | 下一步 |
| --- | --- | --- | --- | --- |
| C-01 | `AUDIT.md` §6（400-733，327 文件逐文件结论 + chat2 实施状态列）与 §7（734-1,112，360 用例逐条判定）未逐行读 | 约 710 行表格，占全文 59%；其中「chat2 实施状态」列是判断每项是否真正落地的主证据 | 只核对了 `AUDIT.md:445-446`（2 个 Alembic 文件 DELETE 已删）、`:495,517,599`（3 项 INVESTIGATE 已定案）、§4 全部 31 项发现标题 | 逐行读 §6/§7，或用 `rg "\| (CHANGE|DELETE|REGEN) \|"` 抽表后按文件抽查 |
| C-02 | `DEV_LOG.md` 12 段（仅读 2）、`TEST_PLAN.md` 前半用例矩阵（仅读末 38 行）未全读 | 过程流水价值低，但 DEV-chat2-001…005 的「Changed Files」表是逐文件改动清单的唯一来源 | 已读 `DEV_LOG.md:230-261`（chat2-006/007）与 `:49,196-198,233` | 若需逐 DEV 改动清单须回读；本条不作为归档阻断 |
| C-03 | 6 项审查发现在**今日代码**中的真实性只做了 3 项静态核对 | 静态阅读不能替代复现；且其中 1 项（chat7-F03「AUDIT 未随修复更新」）本身是文档时序问题 | 已核 3 项：chat7-F01 已改（`scripts/import_library_test_assets.py:110` 用 `master_type`）；chat6-F03 已删补偿整表写入（`frontend/src/host/nodeBookmarks.ts:19-34`，回读失败即抛 `bookmarkUnverified`）；chat7-F02 的 `catalog_resource` 改为按 `CATALOG_MODELS` 精确类型匹配（`astrophoto/assets/library/queries.py:115`），`_search_assets` 已不存在 | 剩余 chat6-F01（收录后串联预览）、chat6-F02（校准主帧 role 漂移）、chat7-F03（AUDIT 自更新）需按原触发条件复跑或逐行比对 |
| C-04 | 真实宿主 / 真实 Siril / 第二物理卷从未验证（历史与本轮均无） | 无运行环境；F6 的 RUN 也明确跳过 | `TEST_REPORT.md:3-16,45-53`（RUN-chat2-001…005 的真实宿主数字：host pytest 1 passed/84-85 deselected、Classic 与 Nodes 2.0 通过） | 需用户环境；与 B-05 交叉 |
| C-05 | §8.4「全仓旧接口/旧字段/旧配置键/旧迁移入口搜索为零」门禁今天为假，但**如何处置**需先确认分类 | 事实已清楚（见 A-06/B-01），但是否算「F6 未完成」还是「后续 Feature 引入的新残留」取决于归属判断 | `AUDIT.md:1,167-1,171` 四项全 `[ ]`；`extension/siril/node_definition.py`、`astrophoto/api/contract.py:102-113`、`setup-and-testing.md:11` | 交主 Agent/用户裁决归属后转为 A-06 的独立任务 |

### 3.4 D：已明确完成或已放弃（子项 12 条）

均为「用户决断 + 代码事实 + 无后续回退」的子项；**不代表整个目录可归档**（见 §5）。

| # | 事项 | 决定记录 | 今日代码证据 | 取代/回退关系 |
| --- | --- | --- | --- | --- |
| D-01 | D1 删除 Alembic 基线，单一 Schema 源 | 用户 D1（`PRD.md:21`）；`AUDIT.md:445-446` DELETE | `astrophoto/database/` 仅 `manager.py` + 4 个模型模块，**无 `migrations/`**；`pyproject.toml`/`requirements.txt` 无 `alembic`；`manager.py:27` `SCHEMA_REVISION = 1`、`:120-124` 版本不符 → `DEV_SCHEMA_RESET_REQUIRED`；`tests/backend/test_storage_init.py:1145-1147` 反向断言无 `alembic_version` | 无任何后续 Feature 恢复 Alembic；`docs/domains/equipment.md:31` 已同步 |
| D-02 | D2 宿主通知只留新 API | 用户 D2（`PRD.md:22`） | `frontend/src/host/notify.ts:7-12` 用 `app.extensionManager.toast[kind]`；全仓 `toast.add`、`settingsValues`、`storeSetting` **0 命中** | 无回退 |
| D-03 | D3 保留工作区搬迁与 fail-fast | 用户 D3（`PRD.md:23`）；`AUDIT.md:29-31` | `astrophoto/storage/migration.py` 存在；`astrophoto/storage/routes.py:202-217` 五条 `/storage/migrations*` 路由 | 保留为产品能力，非「已完成删除项」；docs `storage.md:90-98` 已同步 |
| D-04 | D4 回执/导入字段 canonical 化 | 用户 D4（`PRD.md:24`）；`AUDIT.md:93-104,161-172` | `receipt.get("output_id", …asset_id…)` 双读回退 **0 命中**；`command_id` 为必填并按相等校验（`storage/migration.py:118`、`extension/siril/previews.py:518`），无 `"autostretch"` 默认读；导入判别字段为 `asset_type`（`astrophoto/assets/catalog/schemas.py:413` discriminator） | 无回退；`result_type_from_attributes` 仅为查询函数名，非 API 字段 |
| D-05 | F-chat1-004 FITS 对旧输出的兜底删除 | `AUDIT.md:117-125` | `astrophoto/assets/fits.py` 已无 `resolve_result` / `OUTPUT_NOT_FOUND` 回退 / 「older versions」docstring（`rg` 0 命中） | 无回退 |
| D-06 | F-chat1-018 死错误码清理 | `AUDIT.md:245-252` | `EQUIPMENT_REFERENCED` 全仓 **0 命中** | 无回退 |
| D-07 | F-chat1-012 `catalog_kind` 内部表名不再外泄 | `AUDIT.md:193-201` | `catalog_kind` **0 命中**；改由 `catalog_resource`（`assets/library/queries.py:115`） | 后续以 `catalog_resource` 取代 |
| D-08 | F-chat1-020 `image_result_type` 不再默认 `master_frame` | `AUDIT.md:265-272` | `astrophoto/assets/catalog/rules.py:145-152` 缺 role 或主帧用途即 `RECOVERY_REQUIRED`，无默认值 | 无回退 |
| D-09 | F-chat1-006 旧路由 `/previews/autostretch` 移除 | `AUDIT.md:134-141` | 全仓 `previews/autostretch` **0 命中** | 无回退 |
| D-10 | F-chat1-029 Ruff 版本对齐 | `AUDIT.md:358-365` | `.pre-commit-config.yaml:4` `v0.17.5`，`pyproject.toml:33` `ruff>=0.11,<1`（一致） | 无回退 |
| D-11 | F-chat1-031 语言切换改宿主事件 | `AUDIT.md:382-389` | `frontend/src/host/locale.ts:15` 监听 `Comfy.Locale.change` + `focus` 兜底，无 500ms 轮询 | 无回退 |
| D-12 | G1 六条规则升级为项目规则 | 用户 2026-11-25（`PRD.md:19-25`） | `AGENTS.md:52`「禁止为历史版本保留兼容层、旧适配器、降级或双轨逻辑及 Schema 迁移」（提交 `0f35c74`，2026-12-04） | 原则层面已固化；审计判据仍未固化 → A-01 |

## 4. 归档摘要

**未创建归档目录**（`.agents/features/archive/completed/refactor/2026-11-25_V1遗留清理/` 不存在，本轮未 `mkdir`）。

不判 D 的四条具体理由：

1. **F6 自身记录承认关闭时不完整**：`CLOSE.md:8`「REVIEW 中的 16 项均已由实施 Chat 修复并验证，**最后 6 项尚无独立复审记录**」；`TEST_REPORT.md:53`「独立复审待执行」；`AUDIT.md:1,167-1,171` 的「完成前检查」4 个复选框全部为未勾状态。
2. **整仓验收条件今天为假**：`PRD.md:31-35`（FR-chat1-001/AC-01「仓库中不存在…双轨实现」、AC-04「不留下双轨/双入口」）在今天仍被 `extension/siril/node_definition.py:7-19` + `registry.py:5,73-87` + 64 个节点模块 + `astrophoto/api/contract.py:102-113` 违反（A-06）。
3. **内容未完整提取**：`AUDIT.md` 仅读 25%（§6/§7 共 710 行未逐行），`DEV_LOG.md` 19%，`TEST_PLAN.md` 22%；按 guide 第 5 条「混合或未核完文件保留，不能因部分内容已处理而删除」，源文件不可移除，故不满足「完整提取后归档」。
4. **仍有待用户选择项**：3 条知识候选 `Proposed`（`CLOSE.md:15-21`），属 B-02，不能当作已决事件写入 completed 日志。

**建议目标与拆分方式**（供主 Agent 决定，本轮不执行）：

| 内容 | 建议去向 | 前置条件 |
| --- | --- | --- |
| G1/G3/G5 原则·白名单·复用判据 | `docs/development/standardization.md`（可并入 A-01/A-05） | 用户确认落点（DEC-11） |
| G2/G6/G8 已落地决断与验证方法 | 已在 `docs/domains/{storage,equipment}.md`、`docs/development/` 覆盖，只需补 A-02/A-03 各 1 句 | 无 |
| G7 未完成项（6 项复审、§8.4 门禁、真实环境） | 保留本归档，或转新 Feature | 用户决定 B-03/B-05 |
| 3 条知识候选 | `docs/development/setup-and-testing.md` | 用户选择 B-02 |
| 整目录 | `.agents/features/archive/completed/refactor/2026-11-25_V1遗留清理/` | 仅在 1–4 全部消解，或用户明确接受「以现状关闭」并在 log.md 写明未完成事项后 |

若日后判定为 D，`log.md` 必须按固定章节（标题 / 当前状态（状态·范围·实际结果·未完成事项）/ 当前需求 / 方案与决策（含决定时间 2026-11-25 与依据）/ 验收场景 S1…（含验证方式与实际状态）/ 影响文件（源→目标映射，项目相对路径）/ 关键变化（区分历史日期 2026-11-25 与归档日期 2026-12-06））书写，且在「未完成事项」中保留 §4 的 4 条。

## 5. 逐文件「删除候选」判定（供主 Agent 决定，本轮不删除）

源目录共 8 篇，**0 篇完全覆盖**。

| 文件 | 行数 | 判定 | 理由 |
| --- | --- | --- | --- |
| `PRD.md` | 74 | **部分覆盖（保留）** | D1–D5 是唯一权威原文（`report-01-archive-early.md:185` 明确「迁移时应以 F6 的 D1–D5 为唯一权威表述」）；FR-chat1-001..005 的 AC 已被 `AGENTS.md:52` 部分吸收但未写入 docs（A-01/A-02）。DP-B-04 未决 |
| `AUDIT.md` | 1,205 | **部分覆盖（保留）** | §1.2（六规则可执行解释）、§1.3（保留白名单）、§5（5 条「看似冲突但已判定」）、§8（验证计划与客观阻碍）无其他承载；§6/§7 未逐行核（C-01）；31 项 F 编号被 `REVIEW.md`、`DEV_LOG.md` 交叉引用，删除即断链 |
| `CLOSE.md` | 23 | **部分覆盖（保留）** | 3 条知识候选待用户选择（`CLOSE.md:15-21`）；「最后 6 项无独立复审」是唯一的关闭条件记录（`:8`） |
| `REVIEW.md` | 113 | **部分覆盖（保留）** | 4 轮审查的基线哈希与 16 项发现状态是唯一证据；`REVIEW-chat4-001-F05`（搬迁 command_id 校验）直接解释 `storage/migration.py:118` 的现存实现；chat6/chat7 6 项未独立复审（B-03） |
| `TEST_REPORT.md` | 53 | **部分覆盖（保留）** | RUN-chat2-001…005 的真实宿主数字、初次失败与复测、环境跳过记录不可从代码重建；`:14`「不能判定 Feature 全部验收通过」是反对归档 completed 的原始证据 |
| `DEV.md` | 139 | **无法处置** | TASK 台账 + 接手记录 + chat4–chat7 审查任务定义；与 DEV_LOG 高度重叠但含 D1–D5 的范围映射（TASK-chat1-002..007 的「预计范围」是唯一逐任务文件清单）。未全读语义价值，不足以判「完全覆盖」 |
| `DEV_LOG.md` | 261 | **无法处置** | 12 段过程记录仅读 2 段（C-02）；chat2-001…005 的「Changed Files」表是逐文件改动清单唯一来源 |
| `TEST_PLAN.md` | 178 | **无法处置** | 用例矩阵仅读末 38 行；TC-chat1-00x 编号被 `REVIEW.md`、`AUDIT.md:734-1,112` 引用 |

结论：**整个目录保留在原位**（`archive/2026-11-25-06-v1-legacy-remediation/`），不做任何移动、删除或重命名。

## 6. 未覆盖项

1. `AUDIT.md` §6（400-733）与 §7（734-1,112）未逐行；327 文件 / 360 用例的逐项 chat2 状态未经我复核（C-01）。
2. `DEV_LOG.md` 10 段、`TEST_PLAN.md` 前半未读（C-02）。
3. 6 项审查发现中 3 项（chat6-F01/F02、chat7-F03）未按原触发条件复现（C-03）。
4. 未运行任何测试/构建/脚本；所有「已删除」「已一致」结论为静态阅读 + 存在性验证。
5. 真实宿主（8188）、真实 Siril 1.4.5、第二物理卷、npm 1.59.6 类型包均未验证（C-04）。
6. 未审查 `frontend/tests/**` 与 `tests/**` 中 F6 时期新增的用例是否仍存在（除 `tests/packaging/test_contents.py:117`、`tests/backend/test_storage_init.py:1145-1147` 两处定点）。
7. 未处理 `report-01.md` 的 CON-06/07/22 与 DEC-05/06/11 的完整交叉关系，只在与 F6 直接相关的范围内引用（A-04/A-06/B-01/B-04）。
8. 未核对 `docs/development/node-interface.md` 对「64 个节点仍用旧类型」的表述缺口细节（A-06 只引用他人报告结论 + 自己的 import 计数）。

SELFAUDIT: 实读篇数/总篇数=8/8（全读 5/8：PRD、CLOSE、DEV、REVIEW、TEST_REPORT；部分 3/8：AUDIT 25%、DEV_LOG 19%、TEST_PLAN 22%）+ 必读输入 6/6 篇；报告已落盘 1 个文件（本文件，见下 wc 结果）；归档目录未创建（判定非 D）；A=6 / B=5 / C=5 / D=12；删除候选统计=完全覆盖 0、部分覆盖 5、无法处置 3；未覆盖项 8 条（见 §6）。
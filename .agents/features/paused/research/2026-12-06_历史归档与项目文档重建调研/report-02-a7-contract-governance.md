# report-02-a7：`2026-11-27-01-contract-governance` 归档判定与 C/P/D 编号体系整编

## 0. 报告头

| 项 | 值 |
| --- | --- |
| 任务 | 第二轮只读复核：源目录 `.agents/features/archive/2026-11-27-01-contract-governance/`，把 C-01…C-15、P-01…P-37、D-01…D-14 整成完整可检索表格；判断是否达到「已明确完成或放弃」并决定是否建归档 |
| 实际模型 | `PI_PROVIDER=opencode-go`、`PI_MODEL=deepseek-v4.1-flash`、`PI_REASONING_LEVEL=high`（`env` 实测）。**不是 DeepSeek V4.1 High**：本次运行是 flash 变体，按任务要求如实披露，不冒充 |
| 日期 | 2026-12-06 |
| git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（`Update AstroPhoto workspace`，分支 `main`） |
| 工作树已有改动（**不归因本轮**） | `D .agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`（6 项删除，另 1 项 `PRD.md` 同批）；`?? .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`；`?? .agents/features/archive/2026-12-05-01-standardization/`；`?? .agents/features/archive/completed/`；`?? .agents/skills/feature-lifespan/`。本轮未修改、未回滚、未纳入本报告结论 |
| 实际写入文件 | 仅 1 个：本报告（运行器指定路径 `...\subagent-artifacts\outputs\call_f46b3d6e2026465fa8444969\a7-contract-gov.md`）。**未创建**归档目录 `archive/completed/research/2026-11-27_契约与架构治理/`，**未写**任何 `log.md`，未改 `docs/`、代码、其他归档或其他 Feature |
| 未执行 | 未运行 pytest、未构建、未运行 ruff/typecheck、未执行 git 写操作、未打开真实宿主或真实 Siril。全部结论为静态阅读 + `python -c` 统计，**不等于运行或用户验收** |
| 检索工具 | `rg`/`grep`、`find`、`sed`、`wc`、`python -c`（解析 `docs/api/inventory.json`）。仓库无 `.codegraph/` |

## 1. 结论摘要

1. **判定：未达 D，不建归档。** Feature 级状态既非「已完成」也非「已放弃」：`DEV.md:192-204` 的验收复核表把 G-01–G-08 记为「开发中」、G-09 记为「暂缓」；`DEV.md:560-562` 自述「归档不表示已完成或通过」。按 `feature-lifespan` 的归档条件，不能据此新建 `completed/research/` 归档，也不能标为 `abandoned`。
2. **条目级已有 23 项被现行代码闭合**（含 `C-01/C-02/C-04/C-05/C-07/C-10/C-14`、`P-01/P-03/P-04/P-09/P-10/P-11/P-17/P-18/P-34/P-36`、`D-01/D-02/D-03/D-10/D-11/D-12`）。这些是「历史建议 → 后续实现替代」的 D 类证据，可在报告内记录，但不足以支撑整个 Feature 的完成归档。
3. **治理仍有开放缺口，且是本轮不建归档的主因**：`C-15`/`P-37` 的 MCP 输出契约仍全部宽泛——`docs/api/inventory.json` 中 73 个本机工具里 72 个 `outputSchema` 为无 `properties` 的 `object`，`node_compare` 连 `outputSchema` 都没有（本轮 `python` 统计）。代码已产出 `input_state`/`current_result_state` 等字段（`astrophoto/workflow/preview/inspection.py:77-106`），但没有任何机器可读输出契约，也没有字段级文档。
4. **3 处 A 类文档未同步**：`pending_deletion_cleanup` 有实现、有前端消费、`docs/domains/storage.md:59` 只描述行为而未写字段，`docs/api/http/contracts.md:20` 的 `GET /storage` 行完全未提该字段；`input_state`/`current_result_state` 未进 `docs/api/mcp/node.md`；`docs/development/setup-and-testing.md:11` 仍称 `nodes/` 承担「绘图板」，而该节点已在 `55608b0` 删除。
5. **删除候选为 0 个「完全覆盖可删」**。`TEST.md` 被 `docs/product/workflow/overview.md:13,16,22,26,45` 以 5 条 `#L##` 行锚链接引用，且 `tests/packaging/test_document_navigation.py:19-41` 会校验该锚点是否落在文件行数内——移动或截断 `TEST.md` 会直接触发文档门禁失败。四篇调查是该 Feature 唯一未被 `docs/` 吸收的编号体系载体（`docs/architecture/*2026-11-27.md` 被 `test_document_navigation.py:64` 显式断言不存在）。

## 2. 覆盖清单

### 2.1 源目录清点（全量，7 篇 Markdown + 4 PNG）

| 文件 | 行数 | 本轮读取 | 价值定位 |
| --- | ---: | --- | --- |
| `PRD.md` | 33 | 全文 | 8 条用户已确认可见行为 + 范围裁剪 + 1 条部分完成方案 |
| `DEV.md` | 562 | 全文（分 4 段） | 逐增量实施记录（`13-144`、`145-254`、`255-559`）+ 验收复核表（`192-204`）+ 归档说明（`560-562`） |
| `TEST.md` | 640 | 首 40 行 + 结构 + 关键行 | 验证清单仅 1 行「未执行」（`6-9`），其余为逐轮测试记录；**被 5 条 `docs` 行锚引用** |
| `assets/architecture-investigations/ownership-contracts-governance-2026-11-27.md` | 564 | §5.1–§16（`159-524`）、标题结构 | C-01–C-15（`197-213`）、P-01–P-37（`274-315`）、G-01–G-11（`397-477`）、10 条工程规范（`490-504`）、待决策（`537-551`） |
| `assets/architecture-investigations/boundaries-contracts-assessment-2026-11-27.md` | 254 | §4–§13（`64-254`） | B-01–B-05（`90-100`）、信任边界（`142-162`）、D-01–D-14（`181-198`）、治理缺口（`200-210`） |
| `assets/architecture-investigations/review-2026-11-27.md` | 423 | 首 30 行 + 标题结构 | 架构现状报告；含 §7.1–§7.9 九项问题，计数已全部过期 |
| `assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md` | 339 | 标题结构 + `119-160`、`198-284` | 文档权威映射与 Agent 加载风险；含 2 处指向其他归档目录的纯文本/链接引用 |
| `assets/task-binding-{dark-en,light-zh}.png`、`assets/drawing-upload-failure-{dark-en,light-zh}.png` | 4 | 仅清点 | 截图证据；`TEST.md:208,220` 引用，无外部入链 |

### 2.2 代码/文档核对台账（本轮实际打开）

| 主题 | 位置 |
| --- | --- |
| HTTP 分发与异常归责 | `astrophoto/api/dispatch.py:96-106`（`_json_payload`）、`107-217`（`handler`、`196-215` 五个 `except`） |
| Bundle 能力契约 | `astrophoto/host/bundles.py:16-35`；`docs/architecture/ownership.md:13` |
| 节点检查输出状态 | `astrophoto/workflow/preview/inspection.py:71-107` |
| 素材位置 DTO | `astrophoto/assets/catalog/schemas.py:285-288`、`astrophoto/assets/catalog/queries.py:161-164` |
| 设备/组合分页 | `astrophoto/equipment/pagination.py:15-43`、`devices/schemas.py:111`、`trains/schemas.py:90` |
| MCP 续读句柄 | `mcp/src/astrophoto_mcp/protocol/pagination.py:20-62` |
| 导入回执原子性 | `astrophoto/assets/imports/service.py:61-65,254-312`、`routes.py:8` |
| 存储状态字段 | `astrophoto/storage/runtime.py:310-327`（`pending_deletion_cleanup`）、`frontend/src/api/storage.ts:15,67` |
| 错误码目录 | `astrophoto/core/error_catalog.py:54,88-121` |
| 核心配置默认值 | `astrophoto/core/config.py:80-90`（`DEFAULT_CANVAS_PREVIEW`） |
| 路径安全 | `astrophoto/core/paths.py:56` |
| 文档 | `docs/architecture/ownership.md`（47 行，全文）、`overview.md`（34 行，全文）、`diagnostics.md`（63 行，全文）、`docs/api/http/contracts.md:5,9-21,84,106,150,154-163,198,228`、`docs/domains/storage.md:45,59,65,79,105,139`、`docs/domains/assets.md:25,29,49`、`docs/domains/siril.md:11,27,30,46-49,53,57,61,63-72,104-110`、`docs/api/mcp/node.md:1-40`、`docs/api/mcp/contracts.md:16,31`、`docs/product/workflow/overview.md:13,16,22,26,45`、`docs/development/setup-and-testing.md:11`、`AGENTS.md:50-56` |
| 测试骨架（只读，未运行） | `tests/packaging/test_document_navigation.py:19-41,56-65`、`tests/backend/test_status.py:11` |
| 越界但抽查 | `extension/siril/registry.py:83-95`、`command_presentation.py:341-358`、`extension/siril/frontend/SirilNodes.tsx:101-114`、`frontend/src/api/client.ts:6-9,41`、`frontend/src/features/nodes/api.ts:1-40`、`frontend/src/features/tasks/taskState.ts:103-175,200`、`frontend/src/host/workflowActions.ts:33-47,114-135`、`astrophoto/workflow/canvas/routes.py:30-31` |

### 2.3 口径声明

- **清点** = `find` 全量列出、`wc -l` 计数；**通读** = 逐段完整读取正文；**代码核对** = 打开现行文件给出路径行号。三者分母不同，不互相替代。
- 表内标注 `甲` = 本轮直接读取源码/文档确认；`乙` = 超出本轮指定核对范围（`frontend/`、`mcp/`、`extension/`、`astrophoto/storage/`、`astrophoto/database/`），仅抽查或沿用 `report-01` 结论，需后续核对。
- 「仍适用」只描述**归档判据在今天是否仍有治理意义**，不表示代码有缺陷。

## 3. 源 → 功能点 → 处置映射

| 源（路径:行） | 功能点 | 处置 |
| --- | --- | --- |
| `PRD.md:3-6,29-33` | 治理范围裁剪（G-09/Siril/Node 暂缓，G-10/G-11 排除） | 保留；`DEV.md:145-148` 一致；开放项见 `B2/B3` |
| `PRD.md:7-19` | 8 条用户已确认可见行为（任务栏首读失败、Siril 参数无效、未知异常文案、节点定义部分无效、受管删除未确认、清理未完成、预览缺失、存储状态计数、会话结果清理失败） | 已分散落入 `docs/domains/storage.md:59,65`、`docs/api/http/contracts.md:159`、`docs/api/mcp/contracts.md:31`；状态计数落点缺字段名（`A1`） |
| `PRD.md:33` | 直传/路径导入部分完成 + 补绑 | 保留；`docs/domains/storage.md:45`、`docs/api/http/contracts.md:11` 已落文 |
| `DEV.md:13-144` | G-01–G-09 逐增量实现记录（约 70 条） | 唯一实施决策来源；**不可删**（`docs/` 无对应条目级记录） |
| `DEV.md:192-204` | 治理单元验收状态表 | 事实基线（G-01–G-08 开发中 / G-09 暂缓）；判「未完成」的直接依据 |
| `DEV.md:255-559` | 复核记录 + 每条「未闭合 → 后续替代」链 | 取代链证据（例：`406→412`、`376→378`） |
| `DEV.md:560-562` | 归档说明「不代表完成」 | 决定「不建 D 归档」的关键依据 |
| `TEST.md:6-9` | 验证清单仅 1 行「未执行」 | 说明本 Feature **从未有逐场景验收表**；改用 `DEV.md:192-204` 作状态源 |
| `TEST.md:11-640` | 逐轮测试记录（含 4 张截图引用） | 真实宿主证据；受 5 条 `docs` 行锚约束（`D 类删除候选`） |
| `ownership-…:159-193` | 目标接口契约矩阵（边界/输入/输出） | 高价值方法论；`docs/architecture/ownership.md:9-37` 是其压缩版 |
| `ownership-…:197-213` | C-01–C-15 | 见 §4.2 完整表 |
| `ownership-…:215-268` | 领域不变量与校验责任、异常分层 | 部分落入 `ownership.md:39-45`；逐边界表未迁移（`B5`） |
| `ownership-…:274-315` | P-01–P-37 | 见 §4.3 完整表 |
| `ownership-…:397-477` | G-01–G-11 治理单元定义（目标/保留/接口/测试/验收） | 见 §4.5；`B2/B3/B4` 待用户决定 |
| `ownership-…:490-504` | 10 条工程规范草案 | 部分落入 `AGENTS.md:50-56` 与 `ownership.md:39-45`；缺口清单见 `A4` |
| `ownership-…:537-551` | 10 项待确认产品/技术取舍 | 未裁决；并入 `B` 类 |
| `boundaries-…:90-100` | B-01–B-05 | 见 §4.6；B-01/B-03 已闭合，B-02/B-04/B-05 部分闭合 |
| `boundaries-…:142-162` | 信任边界 + 4 条校验链 | 方法论；`ownership.md:41` 压缩吸收 |
| `boundaries-…:181-198` | D-01–D-14 | 见 §4.4 完整表 |
| `review-…:337-402` | §7.1–§7.9 九项现状问题 | 计数与路径已过期；结论多数已闭合，作历史证据保留 |
| `document-architecture-…:198-217,277-284` | 知识来源映射、Agent 加载风险 | 与 `docs/README.md` 现有结构一致，可作历史依据；含指向其他归档的引用（搬迁需一并处理） |

## 4. 编号体系整编

### 4.1 图例

- **判据字母**（归档原文写法）：`R` 保留、`M` 移除、`Relocate` 迁移、`C` 合并、`X` 替换、`+` 完成/补齐、`?` 待调查。
- **证据等级**：`甲` 本轮源码/文档直读；`乙` 越界未核对。
- **分类编号**：`A1`/`B1`/`C1`/`D1` 是「本轮处置分类」；`C-xx`/`P-xx`/`D-xx`/`G-xx`/`B-xx` 是归档原始编号，两者不同体系，不混用。

### 4.2 C-01 … C-15（接口契约矩阵，`ownership-…:197-213`）

| 编号 | 主题 | 判据（归档建议） | 结论 | 仍适用 | 现行落点 |
| --- | --- | --- | --- | --- | --- |
| C-01 | 素材位置 `external_path`/`relative_path`/`file_path` 三字段回退 | `Replace`：`file_path` 必须是宿主路径或明确不可用，不把相对值伪装成绝对路径 | 同义回退应消除 | 部分 | `astrophoto/assets/catalog/schemas.py:285-288`（`FileLocation.file_path: str \| None`）、`queries.py:161-164`；`external_path` 全仓已不存在（`rg`）甲 |
| C-02 | equipment `next`：UUID 还是「过滤条件+键值+ID」 | `Complete`：写清排序型/无排序型契约，放宽为不透明字符串并回放同查询 | 前端用 UUID 正则代表所有游标是错的 | 否（已实现） | `astrophoto/equipment/pagination.py:15-43`（fingerprint + base64 keyset）、`devices/schemas.py:111`；`docs/api/http/contracts.md:5` 声明 `next` 为不透明续读 甲 |
| C-03 | PATCH `missing` / `null` 双语义 | `Retain` 双语义，按接口写字段表与跨语言对照 | 不能统一成「所有 null 即空」 | 部分 | `astrophoto/assets/imports/schemas.py:143`（`MISSING`）等各模块 schema；无集中字段表 甲 |
| C-04 | `node_inspect` 的 `input_state` / `current_result` | `Complete`：输入可用性与正式结果验证状态分开表达 | 省略同时表示「无正式结果/过期/损坏/服务不可用」是缺陷 | 否（已实现） | `astrophoto/workflow/preview/inspection.py:77,79,84,99-106`（`unsupported/missing/unavailable/available` + `input_error` + `current_result_state/current_result_error`）甲；字段级文档缺失见 `A2` |
| C-05 | Siril Widget 参数缺失 vs 类型错误 | `Replace`：仅「缺失=默认」用默认；类型错误显示不可预览 | 悄悄换默认会让 preview 与执行输入不一致 | 否（已实现） | `extension/siril/frontend/SirilNodes.tsx:101-114`（非有限/越界/类型错一律返回 `null` 停止预览）乙；`docs/api/http/contracts.md:228`（输入无效 `INVALID_REQUEST`）甲 |
| C-06 | MCP job/outputs：404、空 outputs、畸形 JSON | `Investigate/Complete`：按目标宿主 schema 区分「合理空」与 malformed | 空结果与畸形响应可能被合并 | 是（未复核） | 越界（`mcp/src/astrophoto_mcp/tools/workflow.py`、`api/host.py`）乙 |
| C-07 | 绘图上传 `name` / 错误分支 | `Complete/Replace`：先验 HTTP 状态与 `name` 再构造引用 | 非 2xx JSON 可能拼出 `undefined` 路径 | 否（载体已删） | 绘图节点已不存在：`nodes/` 仅 `collect_result.py`、`registry.py`、`scientific.py`；删除提交 `55608b0`；`tests/backend/test_status.py:11` 断言无 `drawing_node` 甲；意图无记录 → `C3` |
| C-08 | 流式上传错误 envelope 字段不一致 | `Consolidate` 共用错误解码，保留 streaming | 同一 envelope 不同 transport 可观测字段不同 | 是（未复核） | 越界（`frontend/src/api/{client,directImport}.ts`）乙 |
| C-09 | 任务部分结果 `phase/error/receipt` | `Retain/Complete`：完成/部分/清理待续分开 | `completed` 可含失败数 | 部分 | `frontend/src/features/tasks/taskState.ts:103-122`（`errors`/`failed` 区分）乙；`docs/domains/storage.md:45` 甲 |
| C-10 | 节点目录「无效条目过滤」 | `Investigate`：至少有可诊断的部分结果 | 过滤后可得到空数组，与「确无匹配」相同 | 否（已实现） | `frontend/src/features/nodes/api.ts:7-14,17-22`（`NodeCatalog {nodes, partial}`，畸形项置 `partial`）乙 |
| C-11 | DB 变更通知「尽力一致」 | `Retain/Complete`：明确 UI 何时回读 | 通知丢失只记日志，无最终刷新保证 | 是（未复核） | 越界（`astrophoto/database/manager.py`）乙 |
| C-12 | Canvas 错误封装与通用 envelope 不同 | `Complete`：按边界列出状态/错误/关联 ID | 两套形态真实存在，客户端须按端点识别 | **是（差异仍在）** | `astrophoto/workflow/canvas/routes.py:30-31`（`{"error":{"code"}}`）vs `astrophoto/api/dispatch.py:112-114`（`{error, request_id}`）甲；`docs/api/http/contracts.md:198` 只写回执状态，未列两套错误形态 甲 |
| C-13 | 节点能力范围（autostretch/gauss/neg vs MCP 仅 AutoStretch） | `Retain/Document`：按入口/节点声明能力 | 「Siril 有预览」≠「任意 Siril 节点可调参」 | 部分 | `extension/siril/command_presentation.py:341-358`（16 组）、`registry.py:83-95`（66 节点）乙；`docs/domains/siril.md:27` 甲 |
| C-14 | Agent 导入任务回执跨事务（operation 已跑、别名失败） | `Complete`：原子建立操作与别名，或给可恢复标识 | 两步不在同一事务 | 否（已实现） | `astrophoto/assets/imports/service.py:61-65`（`_submit_manifest(..., short_task=True)` 同次返回 `operation_id` + `IMP-` 短号）、`:254-312`；`routes.py:8` 甲 |
| C-15 | MCP 输出 Schema 全部是宽泛 `object` | `Complete`：为回执/删除影响/路径/分页/unknown 建立字段级契约与正反 fixture | 宽泛 object 无法表达关键输出字段 | **是（开放，本 Feature 最主要的未闭合项）** | `docs/api/inventory.json`：73 个本机工具中 72 个 `outputSchema` 无 `properties`，`node_compare` 无 `outputSchema`（本轮 `python` 统计）甲；`mcp/src/astrophoto_mcp/tools/node_tuning.py:6,29` 用 `ToolResult` 但未声明结构 乙 |

### 4.3 P-01 … P-37（防御性编程治理清单，`ownership-…:274-315`）

| 编号 | 主题 | 判据 | 结论 | 仍适用 | 现行落点 |
| --- | --- | --- | --- | --- | --- |
| P-01 | 通用 HTTP handler 把内建异常归责 `INVALID_REQUEST` | `Relocate +` | 输入转换错误移到解析点，外层记内部错误 | 否（已实现） | `astrophoto/api/dispatch.py:96-106`（仅 JSON 解码转 `INVALID_REQUEST`）、`:196-215`（未知异常 → 记栈 + `INTERNAL_STORAGE_ERROR`）甲 |
| P-02 | Siril 预览 worker 任意异常改 `failed` 且无日志 | `+` | 预期 error 保留 code，未知异常记 job/堆栈 | 未复核 | 越界（`extension/siril/preview_worker.py`）乙；`docs/api/http/contracts.md:228` 只述对外码 甲 |
| P-03 | NodeTuning formal 失效被无日志 `pass` | `+ / X` | 输入状态与 formal 状态分开 | 否（已实现） | `astrophoto/workflow/preview/inspection.py:99-106` 甲 |
| P-04 | Bundle `.previews`/`shutdown` 动态探测 | `X` | 明确必需生命周期 + 可选预览 | 否（已实现） | `astrophoto/host/bundles.py:16-35`（`PreviewCapability` 协议、`previews: PreviewCapability \| None`、`shutdown()`）甲；`docs/architecture/ownership.md:13` 甲 |
| P-05 | 提交后 DB 通知失败只记日志 | `R/+` | 保留提交语义，明确是否要求最终刷新 | 是（未复核） | 越界（`astrophoto/database/manager.py`）乙 |
| P-06 | 直传 `BaseException` 清理后重抛 | `R` | 清理/恢复有独立责任 | 未复核 | 越界（`astrophoto/assets/direct_imports/`）乙 |
| P-07 | CLI 路径/签名/参数/进程/输出分别检查 | `R` | 不同安全与时点约束，不是重复 | 未复核 | 越界（`extension/siril/{software,session,processing}.py`）乙 |
| P-08 | 前端把非 `ApiError` 异常显示为 `network` | `X/+` | 网络错误由客户端识别，未知异常显示内部错误 | 否（已实现） | `frontend/src/api/client.ts:6-9`（`displayError` → `'unknown'`）、`:41`（仅 fetch 拒绝转 `network`）乙 |
| P-09 | 前端 Widget 缺失/类型错误都用默认 | `X` | 区分缺失与非法（=C-05） | 否（已实现） | `extension/siril/frontend/SirilNodes.tsx:101-114` 乙 |
| P-10 | `path_of` 三字段回退 | `M/X` | 由生产者保证，异常值明确缺失 | 否（已实现） | 同 C-01 甲 |
| P-11 | `nodeCatalog` 静默丢弃无效项 | `?` | 外包过滤保留，本包畸形项给部分信号 | 否（已实现） | `frontend/src/features/nodes/api.ts:7-22` 乙 |
| P-12 | bootstrap 配置失败时构造诊断 runtime | `R` | 这是可见诊断而非静默换库 | 未复核 | 越界（`astrophoto/host/bootstrap.py`）乙 |
| P-13 | MCP/前端边界保留 HTTP status 与 envelope | `R` | 协议边界转换 | 未复核 | 越界（`mcp/src/.../api/host.py`）乙 |
| P-14 | Operations 按阶段持久化 worker 错误 | `R/+` | 阶段恢复必要 | 未复核 | 越界（`astrophoto/storage/operations.py`）乙 |
| P-15 | target 候选探测逐个容错 | `R` | 发现阶段有界降级 | 未复核 | 越界（`mcp/.../target.py`）乙 |
| P-16 | 绘图 `serializeValue` 上传失败返回 `null` | `+ / X` | 验 HTTP 与 name，定义如何阻止执行 | 否（载体已删） | 同 C-07 甲 |
| P-17 | workflow 文件成功但列表同步失败 | `R/+` | 不回滚文件，返回同步未完成 | 否（已实现） | `frontend/src/host/workflowActions.ts:36-47`（`partial` + `sync_state: 'failed'` + `WORKFLOW_SYNC_FAILED`）、`:114-135` 乙 |
| P-18 | 任务轮询计时器跨卸载存活 | `+/?` | 明确宿主页面/扩展所有者与停止条件 | 否（已实现） | `frontend/src/features/tasks/taskState.ts:143`（`pagehide` 挂起）、`:200`（`pageshow`/卸载移除）乙 |
| P-19 | 未知设备拓扑回空集合并共享 lane | `R` | 未知拓扑串行是需求，不是无依据兜底 | 未复核 | `astrophoto/storage/import_planner.py` 存在 乙 |
| P-20 | 受管删除清理失败留 marker 不强删 | `R/+` | 无法安全恢复时不删 | 部分 | `docs/domains/storage.md:59` 甲（行为已落文）；代码越界 乙 |
| P-21 | 源目录扫描逐项容错 | `R/?` | 逐项容错有价值，是否报跳过数待定 | 未复核 | 越界（`astrophoto/assets/imports/`）乙 |
| P-22 | settings 缺省（preview/software 未写入初始配置） | `R/Document` | 缺省是初始化结构的一部分 | **部分（文档未声明）** | `astrophoto/core/config.py:80-90`（`settings.get("preview", {})...DEFAULT_CANVAS_PREVIEW`）甲；`docs/` 未说明「缺省字段是当前初始化契约」甲 |
| P-23 | cache I/O、DB health 把任何异常变状态 | `R/+` | 可用性检查可转换外部资源错误 | 未复核 | 越界（`astrophoto/storage/cache.py`、`astrophoto/system/`）乙 |
| P-24 | MCP `artifacts` 把非对象 outputs 变空列表 | `? / +` | 明确宿主允许的空，再拒绝 malformed（=C-06） | 未复核 | 越界 乙 |
| P-25 | 续读状态按会话作用域保存 | `R` | FastMCP 运行时范围选择，非历史兼容 | 未复核 | 越界（`mcp/.../session.py`、`protocol/pagination.py:20-62`）乙 |
| P-26 | MCP 注册允许 `read_api=None` | `? / X` | 无消费者的部分可用应改为必需依赖 | 未复核 | 越界（`mcp/.../server.py`）乙 |
| P-27 | 数据根整库搬迁与回滚 | `R` | 真实数据位置变更，非旧 Schema 迁移 | 部分 | `docs/domains/storage.md:139` 甲；代码越界 乙 |
| P-28 | `workflow_list` 不安全路径过滤后可能不完整 | `R/?` | 过滤保留，若需告知则加计数 | 未复核 | 越界 乙 |
| P-29 | 预览取消 best-effort | `R/+` | 不保证取消成功 | 未复核 | 越界 乙 |
| P-30 | MCP 内存维护 cancelled 状态 | `R/?` | 补偿宿主无记录，重启后 unknown | 未复核 | 越界；`DEV.md:189` 记录「已在文档明确」甲 |
| P-31 | 直传/JSON 两条错误解码路径重复 | `C` | 合并 envelope 解码，保留 streaming | 未复核 | 越界 乙 |
| P-32 | sessionStorage 受限时保留会话默认 | `R` | 仅 UI 偏好丢失 | 未复核 | 越界 乙 |
| P-33 | runtime 初始化未逆序关闭全部组件 | `+` | 组合根明确所有权转移，保留首错 | 部分 | `docs/architecture/ownership.md:45`（装配者清理 + 清理失败不覆盖原错误）甲；代码越界 乙 |
| P-34 | 素材「批量编辑」逐条部分成功 | `R/+` | 有意部分成功，不做事务性批量 | 否（已放弃） | `DEV.md:135`「素材批量编辑分支无生产调用方…删除该不可达路径及专用文案」；`frontend/src/features/assets/AssetEditor.vue` 已无 batch/errors 逻辑（`rg`）乙；`astrophoto/assets/library/batch.py` 保留项目批量引用 甲 |
| P-35 | 旧开发库拒绝打开、不迁移 | `R` | 拒绝旧数据不是兼容层 | 是 | `AGENTS.md:52`「禁止为历史版本保留兼容层…只在明确隔离的开发或测试数据根重建数据」甲 |
| P-36 | Agent 导入：任务先建、别名后写 | `+ / X` | 定义可恢复的接受/别名/提交顺序 | 否（已实现） | 同 C-14 甲 |
| P-37 | MCP inventory 65 个输出仅 `object` | `+` | 关键业务输出给字段级契约与负例 | **是（开放）** | 同 C-15（现为 72/73 + 1 缺失）甲 |

### 4.4 D-01 … D-14（防御性逻辑审计，`boundaries-…:181-198`）

| 编号 | 主题 | 判据 | 结论 | 仍适用 | 现行落点 |
| --- | --- | --- | --- | --- | --- |
| D-01 | handler 把 `ValueError/TypeError/KeyError/OverflowError/RecursionError` 全转 `INVALID_REQUEST` | 职责不清 / 掩盖诊断 | 先盘点解析点再收窄 | 否（已实现） | 同 P-01：`astrophoto/api/dispatch.py:96-106,196-215` 甲 |
| D-02 | `getattr` 探测 `previews`/`shutdown` | 契约不完整 | 定义可选能力与退出契约 | 否（已实现） | 同 P-04 甲 |
| D-03 | formal 查询异常静默省略 `current_result` | 隐式降级 | 确认是否需显示原因 | 否（已实现） | 同 P-03 甲 |
| D-04 | DB 提交后通知异常被捕获记录 | 合理异常隔离 | 不回滚已提交事务 | 是（未复核） | 越界 乙 |
| D-05 | broker 发送失败/超时 → `unconfirmed` | 有依据的不确定性 | 不得以新 ID 自动重试 | 是 | `docs/api/http/contracts.md:198`、`docs/product/workflow/overview.md:45`、`docs/architecture/ownership.md:43` 甲 |
| D-06 | 直传 `BaseException` 清理后重抛 | 合理资源清理 | 检查清理失败是否覆盖首错 | 未复核 | 越界 乙 |
| D-07 | Siril CLI 路径/名称/签名/权限 + `shell=False` | 必要安全 | 不能合并称重复 | 未复核 | 越界；`AGENTS.md:54`「禁止执行 Agent 提供的任意 shell 命令」甲 |
| D-08 | operations 宽捕获 worker 错误并持久阶段 | 合理错误转换 | 外层状态可观察性待验 | 未复核 | 越界 乙 |
| D-09 | target 候选探测有界降级 | 发现阶段降级 | 是否需诊断依需求 | 未复核 | 越界 乙 |
| D-10 | 前端 Widget 类型不符用命令默认 | 可能掩盖状态异常 | 先查宿主 Widget 生命周期 | 否（已实现） | 同 C-05/P-09 乙 |
| D-11 | `file_path`/`external_path`/`relative_path` 首真值 | 多形态契约待确认 | 核对生产者与消费者 | 否（已实现） | 同 C-01 甲 |
| D-12 | 节点目录跳过无效节点/输入组 | 外部响应容错 | 部分结果语义需确认 | 否（已实现） | 同 C-10/P-11 乙 |
| D-13 | bootstrap 用默认 config 构造但标 `INVALID_STORAGE_PATH` | 诊断降级 | 保留错误可见性 | 未复核 | 越界（`astrophoto/host/bootstrap.py`）乙 |
| D-14 | MCP 非 JSON 错误体降为 `HTTP_ERROR` | 合理协议边界转换 | 不伪造成功 | 未复核 | 越界；`docs/api/mcp/contracts.md:31` 甲 |

### 4.5 G-01 … G-11（治理单元，`ownership-…:397-477`，状态取 `DEV.md:192-204,145-148`）

| 编号 | 主题 | 归档状态 | 本轮核对 | 说明 |
| --- | --- | --- | --- | --- |
| G-01 | 错误来源与诊断 | 开发中 | 主要子项已落地 | `dispatch.py:96-106,196-215` 已按建议收窄；`DEV.md:255-258` 仍称「其他公开 action 需逐入口核对」 |
| G-02 | Bundle 能力、关闭与 NodeTuning | 开发中（NodeTuning 暂缓） | 契约子项已落地 | `host/bundles.py:16-35`；真实宿主优雅关闭未验证 |
| G-03 | 初始化资源、持久任务、文件恢复 | 开发中 | 未复核（越界） | 真实第二物理卷不可用（`DEV.md:257`） |
| G-04 | Widget 参数与绘图上传 | 范围已核对 | **载体已删** | 绘图节点于 `55608b0` 删除，无决定记录 → `C3`；Siril Widget 部分并入 C-05 已实现 |
| G-05 | 素材/分类/项目领域操作 | 开发中 | 部分落地 | `docs/architecture/ownership.md:26-30` 已描述业务包 `routes.py` 与用例；`DEV.md:422`「改回图像结果时来源和用途是否清除仍待用户决定」未见结论 |
| G-06 | MCP 客户端、类型与注册 | 开发中 | 部分落地 | `DEV.md:189` 记录 `LibraryHTTP → HostHTTP` 更名与迁移；输出契约未闭合（C-15） |
| G-07 | 前端状态、部分结果与请求责任 | 开发中（Node 目录暂缓） | 主要子项已落地 | `taskState.ts:143,200`、`nodes/api.ts:7-22`；`DEV.md:202` 称 bfcache 与来源组错误提示未闭合 |
| G-08 | 在线画布、工作流与宿主依赖 | 开发中 | 部分落地 | `workflowActions.ts:36-47`；仍依赖 Frontend 1.59.6 队列内部结构，`docs/architecture/diagnostics.md:57` 已声明精确范围 |
| G-09 | Siril 命令、外部进程与处理结果 | **暂缓**（用户 2026-11-27 决定） | 未复核 | `DEV.md:145-148,204`；`DEV.md:131` 的 `run_cli` kill 失败与子进程所有权问题**未解决** → `B3` |
| G-10 | 分页与规模 | 不在默认范围 | 未复核 | 需性能基准才触发（`ownership-…:479-488` 阶段 5）→ `B4` |
| G-11 | 离线快照执行 | 不在默认范围（产品缺口） | 未复核 | `review-…:341-345`；`docs/product/requirements.md` 仍要求离线执行 → `B4` |

### 4.6 B-01 … B-05（意图与实现差异，`boundaries-…:90-100`）

| 编号 | 主题 | 结论 | 仍适用 | 现行落点 |
| --- | --- | --- | --- | --- |
| B-01 | Protocol 未声明 `previews`/`shutdown` | 契约不完整 | 否（已实现） | `astrophoto/host/bundles.py:16-35` 甲 |
| B-02 | HTTP 层穿透领域规则 | 职责穿透 | 部分 | `docs/architecture/ownership.md:9-37` 已按包声明规则与事务所有权；`DEV.md` 显示逐操作迁移持续进行 甲 |
| B-03 | AGENTS 称画布桥接「仍规划」 | 文档不一致 | 否（已修） | 项目 `AGENTS.md` 无此陈述（`rg` 全文无画布规划字样）甲 |
| B-04 | `StorageRuntime` 跨域聚合 | 职责广 | 部分 | `docs/architecture/ownership.md:12`（`astrophoto/app.py` 为「唯一组合根」）甲 |
| B-05 | `LibraryHTTP` 名称与职责不符 | 命名/职责交叉 | 否（已实现） | `DEV.md:189`：已更名 `HostHTTP` 并迁至 `api/host.py` 甲 |

## 5. A 类：已有决定/实现但 `docs/` 未同步

> 判据：代码或既有决定已确定行为，`docs/` 未记录或记录不足。均只需小改动，但**本轮无权改 `docs/`**，仅列建议。

- **A1 `pending_deletion_cleanup` 字段级文档缺失。** 实现 `astrophoto/storage/runtime.py:326`，前端消费 `frontend/src/api/storage.ts:15,67`（含非负整数校验），行为已在 `docs/domains/storage.md:59` 用自然语言描述，但字段名在 `docs/api/http/contracts.md:20`（`GET /storage`）与 `docs/api/http/routes.md` 均不存在（`grep pending_deletion_cleanup docs/` 为空）。建议：在 `GET /storage` 行补字段名与语义，或确认该字段属于生成快照、应由 `inventory.json` 重新提取。
- **A2 MCP 节点输出字段未进契约页。** `astrophoto/workflow/preview/inspection.py:77-106` 产出 `input_state`（4 值）、`input_error`、`current_result_state`、`current_result_error`；`docs/api/mcp/node.md` 只有输入 Schema 与宽泛输出 `object`，`docs/api/mcp/contracts.md` 未列这些字段。根因与 C-15 相同（无 `outputSchema.properties`）。
- **A3 `docs/development/setup-and-testing.md:11` 仍称 `nodes/` 含「绘图板」。** 代码事实：`nodes/` 仅 `collect_result.py`、`registry.py`、`scientific.py`；`tests/backend/test_status.py:11` 断言无 `drawing_node`；删除提交 `55608b0`。此处是**代码事实与文档不符**，但因无移除决定记录，意图归入 `C3`。
- **A4 归档 §15 的 10 条工程规范只部分进入长期载体。** 已落：`AGENTS.md:50-56`（禁止兼容层、复用现有方案、路径契约、适配器校验、信任边界分层）、`docs/architecture/ownership.md:39-45`（异常/恢复/资源释放）。未落：第 3 条「接口写明 missing/null/default/单位/路径根」、第 8 条「变更影响双向追踪」、第 9 条「每条不变量至少一个跨边界测试」、第 10 条「治理评审不按计数一刀切」。项目级 `AGENTS.md` 无对应措辞（根 `AGENTS.md` 有 `Interface Contracts`/`State Ownership` 章节，但那是宿主仓库规则，非本扩展规则）。

## 6. B 类：需用户选择

- **B1 本 Feature 的归档状态与目标位置。**
  - 证据：`DEV.md:192-204`（G-01–G-08 开发中、G-09 暂缓）、`DEV.md:560-562`（归档不代表完成）、`PRD.md:29-33`（范围裁剪）。
  - 影响：若强行归为 `completed/research`，与 `feature-lifespan`「已完成须有现行决定和实际代码证据」冲突，并会掩盖 C-15/P-37、G-09、G-10/G-11 四项未闭合事实。
  - 选项：①保持现状（留在 `archive/2026-11-27-01/`，本报告作为其处置说明）；②拆成两份——已闭合条目归 `completed/refactor/`（作为「契约治理已落地部分」）、开放项新建活动 Feature；③整份改为 `paused/refactor/` 并标恢复条件。
  - 建议：①+②组合。先保持原目录不动（无删除风险，`TEST.md` 有 5 条入链），把 C-15/P-37 与 G-09/G-10/G-11 作为**新的活动 Feature 议题**另立；不要为本目录新建 `completed/research`。
- **B2 C-15/P-37 是否立项补 MCP 输出契约。**
  - 证据：`docs/api/inventory.json` 72/73 宽泛 + 1 缺失；`mcp/.../tools/node_tuning.py:29` 已用 `ToolResult(structured_content=...)`。
  - 影响：`docs/api/mcp/{node,canvas,library,projects,workflow,equipment}.md` 全部为「仅 object」快照；Agent 消费者只能靠工具描述推断字段，无法做负例校验。
  - 选项：①仅对 5 类高风险工具（任务回执、删除影响、路径、分页、unknown/partial）字段化；②全量字段化；③保持宽松，只在 `docs/api/mcp/contracts.md` 写人工字段说明。
  - 建议：①。改动面最小且与归档 §9 的判据一致；②工作量与回归成本高，③无法被清单测试覆盖。
- **B3 G-09（Siril 专属治理）去向。**
  - 证据：`DEV.md:145-148,204`（用户 2026-11-27 决定暂缓）、`DEV.md:131`（`run_cli` kill 抛非 `ProcessLookupError` 时可能仍有子进程；`Bundle.shutdown` 不持有该子进程；临时目录随后清理）。
  - 影响：这是一个**未解决的真实资源所有权缺陷**，不是已完成项；若长期停留在暂缓，后续 Siril 节点改动会继续继承该风险。
  - 选项：①恢复为活动 Feature 单独治理；②并入 Siril 域文档的已知限制并在 `docs/integrations/siril.md` 写明；③维持暂缓不记录。
  - 建议：①；至少在 `docs/integrations/siril.md` 记一条已知限制。
- **B4 G-10（分页与规模）与 G-11（离线快照执行）。**
  - 证据：`ownership-…:465-477,479-488`；G-11 对应 `docs/product/requirements.md` 的离线执行需求，当前 `workflow_run` 只支持在线主图。
  - 影响：G-11 是**产品缺口**（需求存在、实现不存在），G-10 是「无基准不实施」的暂缓优化。
  - 选项：①G-11 立项、G-10 继续暂缓；②两者都暂缓；③G-10 先做基准再决定。
  - 建议：①：G-11 有明确需求文本，应进入活动 Feature 或产品待办；G-10 无测量证据，不应立项。
- **B5 归档 §15 工程规范与 §12/§17 验证清单的迁移落点。**
  - 证据：`ownership-…:490-504`（10 条，自述「建议草案」）、`515-524`（可执行验证清单）、`537-551`（10 项待确认取舍）。
  - 影响：若迁移到 `docs/architecture/ownership.md`，该页将从 47 行扩展为规则页，与「overview 负责组成、ownership 负责责任」的分工有张力；若进 `AGENTS.md`，则扩大 Agent 常驻上下文。
  - 选项：①补入 `docs/architecture/ownership.md` 新增「工程规范」小节（约 10 行）；②进 `AGENTS.md` 工程约束节；③不迁移，长期留在归档。
  - 建议：①，并只收 3 条真正缺失的（missing/null/default、变更影响双向追踪、每条不变量至少一个跨边界测试）。
- **B6 `TEST.md` 的 5 条 `docs` 行锚是否迁移或改写。**
  - 证据：`docs/product/workflow/overview.md:13,16,22,26,45` 指向 `.../2026-11-27-01-contract-governance/TEST.md#L53/#L132/#L218/#L455`；`tests/packaging/test_document_navigation.py:27-40` 对 `#L##` 锚做行数校验。
  - 影响：**任何**对 `TEST.md` 的删除、截断或搬迁都会让这 5 条链接失效或越界，直接触发文档门禁失败；这也意味着该归档文件事实上已被 `docs/` 依赖。
  - 选项：①保留 `TEST.md` 原样并接受 `docs` 依赖归档；②把 5 处证据改写为「已迁移的现行测试/文档」指向，再允许整理 `TEST.md`；③把 `TEST.md` 的证据段落搬到 `docs/development/testing.md` 后改链。
  - 建议：②，属本轮之外的独立小改动；在此之前 `TEST.md` 应视为不可移动。

## 7. C 类：证据不足，需继续调查

- **C1 归档计数与路径全面过期，无法用归档自身复核任何数量结论。** `ownership-…:60-66`、`review-…:201`、`DEV.md` 中的 105 HTTP / 66·65·2 MCP / 160 节点等数字，现为 149 HTTP / 73 本机 MCP 工具 / 66 Siril 业务节点 / 201 条命令（`python` 统计 `docs/api/inventory.json`；`extension/siril/registry.py:83-95`；`report-01` 结论）。**未复核**：`tests/nodes/test_registration.py` 的 201 条断言本轮未运行。
- **C2 G-08 的宿主私有依赖是否仍成立。** `DEV.md:189` 与 `ownership-…:451-457` 均指向前端队列内部结构；`docs/architecture/diagnostics.md:57` 声明精确范围 `=0.46.0`/`=1.59.6`，但**是否真有队列内部钩子、以及宿主升级是否会破坏**，静态阅读无法判定 → 需真实宿主或代码级追踪 `frontend/src/host/queue*`。
- **C3 绘图节点下线意图。** `55608b0` 删除 `nodes/ComfyUIFEExampleVueBasic.py`，`tests/backend/test_status.py:11` 断言无该能力，但**未找到任何记录该决定的 Feature**（`report-01` MID-C01 同结论）。故不能按「已放弃」归档（`feature-lifespan` 要求有放弃或取代决定），也不能按「已完成」归档。连带 `PRD.md:16-18` 的绘图上传用户确认、`TEST.md:220` 的验收证据、2 张 `drawing-upload-failure-*.png` 均处于「有历史确认、无实现载体」状态。
- **C4 真实环境验证缺口。** `TEST.md:8-9` 明示「真实 ComfyUI 宿主、Siril 和跨盘恢复尚未验证」；`DEV.md:206` 记录真实宿主停止曾因未保存工作流被自动审批拒绝。本轮未运行任何宿主，故所有「已实现」判断仅为静态。
- **C5 G-05 的两条历史未决点当前状态。** ①`DEV.md:422`「改回图像结果时来源和用途是否清除仍待用户决定」——本轮未找到后续结论，也未在 `docs/domains/assets.md` 找到对应规则。②「双时间源」在 `DEV.md:424` 记为未完成，而 `docs/domains/assets.md:25,29,49` 已把「素材身份行 + 分类日期记录两份时间」描述为现行设计 → **文档已定，但缺用户确认记录**。需确认这是设计收敛还是文档代决。
- **C6 BI 域 37 项防御性逻辑中 22 项位于本轮核对范围外。** 表内标 `乙` 的条目（P-05/P-06/P-07/P-12/P-13/P-14/P-15/P-19/P-21/P-23/P-24/P-25/P-26/P-27/P-28/P-29/P-30/P-31/P-32/P-33、D-04/D-06/D-07/D-08/D-09/D-13/D-14）需要一次针对 `astrophoto/storage`、`astrophoto/database`、`mcp/`、`extension/` 的第二轮核对才能给出「仍适用/已闭合」结论。**不得**把它们当作已闭合。

## 8. D 类：已明确完成或已被取代（条目级）

> 证据形态：现行代码 + 取代关系。**这些不构成 Feature 级完成**，仅说明对应条目不再是待办。

| 处置编号 | 对应归档条目 | 取代/完成证据 | 取代关系 |
| --- | --- | --- | --- |
| D1 | P-01、D-01 | `astrophoto/api/dispatch.py:96-106`（仅 JSON 解码转 `INVALID_REQUEST`）、`:196-215`（未知异常 → 日志 + `INTERNAL_STORAGE_ERROR`） | `DEV.md:29`「删除通用 HTTP handler 将内建异常归责为 INVALID_REQUEST 的分支」 |
| D2 | P-04、D-02、B-01 | `astrophoto/host/bundles.py:16-35`（`PreviewCapability` + `previews: ... \| None` + `shutdown()`） | `DEV.md:15`「Bundle 明示可选预览与必需 shutdown，NodeTuning 不再猜测属性」 |
| D3 | P-03、D-03、C-04 | `astrophoto/workflow/preview/inspection.py:71-107` | `DEV.md:38`「用户确认输入有效而正式结果失效时保留预览，并分别报告 missing/available/unavailable」 |
| D4 | P-09、D-10、C-05 | `extension/siril/frontend/SirilNodes.tsx:101-114`（拒绝而非换默认） | `DEV.md:36`「Siril 控件无效时保留原值、停止候选预览并在节点提示」 |
| D5 | P-10、D-11、C-01 | `astrophoto/assets/catalog/schemas.py:285-288`、`queries.py:161-164`；无 `external_path` | 字段重命名 + `file_path` 可为 null 的显式契约 |
| D6 | P-11、D-12、C-10 | `frontend/src/features/nodes/api.ts:7-22`（`partial` 标记） | `DEV.md:97`「节点目录解析输出 nodes 与 partial，保留有效节点/端口并提示」 |
| D7 | P-17 | `frontend/src/host/workflowActions.ts:36-47`（`partial` + `sync_state`） | `DEV.md:121` 同条 |
| D8 | P-18 | `frontend/src/features/tasks/taskState.ts:143,200`（pagehide/pageshow） | `DEV.md:69`「pagehide 中止请求及定时器，pageshow 恢复单条轮询」 |
| D9 | P-34 | 已删除的不可达批量分支；`AssetEditor.vue` 无 batch 逻辑；保留 `astrophoto/assets/library/batch.py` | `DEV.md:135`「删除该不可达路径及专用文案；保留项目批量引用和素材批量导入」——**明确放弃** |
| D10 | P-36、C-14 | `astrophoto/assets/imports/service.py:61-65,254-312` | `DEV.md:47`（短任务号同事务提交并返回 `IMPORT_SCHEDULING_FAILED` + 已持久化标识） |
| D11 | C-02 | `astrophoto/equipment/pagination.py:15-43` + `docs/api/http/contracts.md:5` | 不透明 keyset 游标取代 UUID 假设 |
| D12 | C-14（MCP 侧） | `mcp/src/astrophoto_mcp/protocol/pagination.py:33-52`（`continue_with` + fingerprint 绑定） | `DEV.md:189` |
| D13 | B-03 | 项目 `AGENTS.md` 已无「画布桥接仍规划」 | `DEV.md:260`「G-01/G-08：独立工作流创建路由…」之前的文档订正 |
| D14 | B-05 | `DEV.md:189`「LibraryHTTP 更名为 HostHTTP 并迁至 api/host.py」 | 名称与职责交叉已消除 |

**明确不构成 D 的项**：G-09（暂缓，非完成/放弃）、G-10/G-11（排除在范围外，但 G-11 有未满足的产品需求）、C-15/P-37（开放）、C-12（差异仍在）、P-22（行为保留但文档未声明）、C-07/P-16/G-04（载体消失但无决定记录）。

## 9. 归档摘要（**判定未达 D，未创建目录、未写入 `log.md`**）

### 9.1 判定与理由

- 目标目录 `.agents/features/archive/completed/research/2026-11-27_契约与架构治理/` **未创建**。
- 理由：①状态为「开发中 + 暂缓 + 排除」，不符合 `completed`；②无放弃决定，不符合 `abandoned`；③`DEV.md:560-562` 自述「归档不表示已完成或通过」；④存在 4 项开放治理缺口（C-15/P-37、G-09、G-10、G-11）与 3 处 A 类文档未同步。任务约束「治理仍有开放缺口时只写报告不建归档」直接适用。

### 9.2 备查草案（若用户改判为 D，可据此建 `log.md`；**本轮未落盘**）

- **标题**：契约驱动的架构与代码治理（契约治理与架构边界研究，2026-11-27 起）
- **当前状态**：历史归档材料，原目录 `archive/2026-11-27-01-contract-governance/`。G-01–G-08 记为「开发中」、G-09「暂缓」、G-10/G-11 排除（`DEV.md:145-148,192-204`）。条目级 23 项已由现行代码取代/闭合（§8），剩余开放项 C-15/P-37 与 G-09/G-11 未移交。
- **当前需求**：R1 按完整调用链治理职责、改代码、同步调用方与长期文档并执行验证（`PRD.md:7-9`）；8 条用户已确认可见行为（`PRD.md:11-19`）；范围裁剪（`PRD.md:29-33`）。
- **方案与决策**：决定时间 2026-11-27（用户确认）。依据为四篇架构调查：职责矩阵、信任边界与校验链、C/P/D 编号体系、文档权威映射（`ownership-…:159-504`、`boundaries-…:64-198`、`document-architecture-…:198-284`）；G-09/Siril/Node 暂缓、G-10/G-11 排除（`PRD.md:29`）。
- **验收场景**：`TEST.md:6-9` 仅有 1 行「受影响调用链的正常、非法输入、内部故障、状态与资源生命周期」，结果「未执行」；实际验收散落在 `DEV.md:192-204`（单元级状态）与 `TEST.md:11-640`（逐轮记录，含 4 张截图）。**实际状态：无逐场景验收表；真实宿主/Siril/跨盘未验证。**
- **影响文件（源 → 目标）**：`PRD.md` → 无迁移；`DEV.md` 实施记录 → 仅归档；`TEST.md` → 仍是 `docs/product/workflow/overview.md` 5 条行锚的引用目标（**不可移动**）；`ownership-…md`（C/P/G/规范）→ `docs/architecture/ownership.md`、`docs/api/{http,mcp}/contracts.md`（部分、压缩）；`boundaries-…md`（B/D/信任边界）→ `docs/architecture/ownership.md:39-45`；`document-architecture-…md` → `docs/README.md` 导航结构（已实现，无逐行迁移）。
- **关键变化（区分历史日期与本轮整理日期）**：
  - 2026-11-27（历史）：G-01–G-11 划分，四篇调查完成，8 条用户确认。
  - 2026-11-27（历史）：G-09/Siril/Node 暂缓，G-10/G-11 排除（`DEV.md:145-148`）。
  - 2026-11-27 之后（历史）：`DEV.md:13-559` 逐条增量实施。
  - 2026-12-05（历史，`55608b0`）：绘图节点删除（C-07/P-16/G-04 失去载体，无决定记录）。
  - **2026-12-06（本轮整理）**：本报告完成 C/P/D 整编与条目级处置；未建归档、未删文件、未改 `docs/` 与代码。

## 10. 逐文件删除候选判定（**不得自行删除；本轮未删除任何文件**）

| 文件 | 判定 | 原因与证据 |
| --- | --- | --- |
| `PRD.md`（33 行） | **无法处置（保留）** | 8 条用户确认行为与范围裁剪的唯一原始记录；其中绘图上传条目已无载体（`C3`），其余仍是 `docs` 的自然语言来源。部分覆盖，不足以整体删除 |
| `DEV.md`（562 行） | **保留（不可替代）** | 唯一记录「建议 → 实现 → 被后续条目替代」的链条（如 `406→412`、`376→378`）与 G-01–G-09 状态表（`192-204`）；`docs/` 无条目级对应 |
| `TEST.md`（640 行） | **保留（有外链约束）** | `docs/product/workflow/overview.md:13,16,22,26,45` 以 `#L53/#L132/#L218/#L455` 引用；`tests/packaging/test_document_navigation.py:27-40` 校验 `#L##` 是否 ≤ 行数 → 截断到 454 行以下即破坏门禁。另含 4 张截图的上下文。**部分覆盖，禁止移动/截断** |
| `assets/architecture-investigations/ownership-contracts-governance-2026-11-27.md`（564 行） | **保留（高价值）** | C-01–C-15（`197-213`）、P-01–P-37（`274-315`）、G-01–G-11（`397-477`）、10 条工程规范（`490-504`）在本仓无第二份；`docs/architecture/ownership.md`（47 行）只是压缩版；`test_document_navigation.py:64` 断言 `docs/architecture/*2026-11-27.md` 不存在，故不能搬进 `docs/` |
| `assets/architecture-investigations/boundaries-contracts-assessment-2026-11-27.md`（254 行） | **保留（高价值）** | D-01–D-14（`181-198`）、B-01–B-05（`90-100`）、信任边界 4 条校验链（`142-162`）的唯一载体；`ownership.md:39-45` 仅压缩吸收 |
| `assets/architecture-investigations/review-2026-11-27.md`（423 行） | **部分覆盖（保留）** | 计数与路径全部过期（105 HTTP / 160 节点 / `astrophoto/bootstrap.py` 等）；§7.1–§7.9 的问题清单多数已闭合。唯一性已被前两篇覆盖，但其自身是「首份现状报告」，删除会丢失调查顺序证据。**不建议删除，也不建议再引用其数字** |
| `assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md`（339 行） | **部分覆盖（保留）** | 知识来源映射（`198-217`）与 `docs/README.md` 结构一致，属已实现；加载风险（`277-284`）仍可读。含 2 处指向其他归档目录的引用（`:129`、`:314` 附近），删除该文件不会破坏外链，但会丢失文档治理的历史依据 |
| `assets/task-binding-{dark-en,light-zh}.png` | **无法处置（保留）** | `TEST.md:208` 引用；对应任务栏部分完成提示，行为现仍存在（`docs/domains/storage.md:45,65`）。二进制、无外部入链，但属用户可见验收证据 |
| `assets/drawing-upload-failure-{dark-en,light-zh}.png` | **保留（意图不明）** | `TEST.md:220` 引用；对应能力已删除（`C3`）。因下线无记录，不能判定为「已放弃证据」而删除 |

**结论：0 个「完全覆盖可删」文件。** 若未来要瘦身，唯一相对安全的是 `review-2026-11-27.md`（其独有结论已被后两篇覆盖），但仍需先确认 `document-architecture-…:129` 之外无入链，并取得用户同意。

## 11. 未覆盖与残余风险

1. **66 项编号中 33 项缺少本轮直读的现行证据**（标 `乙`）：C 表 4 项（C-06/C-08/C-10/C-11）、P 表 22 项、D 表 7 项（D-04/D-06/D-08/D-09/D-10/D-12/D-13）。原因是 `astrophoto/storage/**`、`astrophoto/database/**`、`mcp/**`、`extension/**`、`frontend/**` 超出本轮指定核对范围，不能据此认定已闭合。
2. **未运行任何测试**：`tests/packaging/test_document_navigation.py` 的行锚校验是按代码阅读推断的（`:27-40`），非执行结果；`tests/nodes/test_registration.py` 的 201 条命令断言亦未运行。
3. **4 张 PNG 未查看**（二进制），其证据强度按 `TEST.md:208,220` 的文字描述转述。
4. **`docs/architecture/diagram.md`、`docs/api/**`（除 contracts/node）未逐篇核对**，本报告只在被引用处抽查。
5. **C2（宿主队列私有依赖）、C5（G-05 两处未决点）、C3（绘图下线意图）仍需真实宿主或用户确认**，本报告未裁决。
6. 工作树存在他人未提交改动（`2026-12-05-01-standardization` 迁移、`archive/completed/` 新建），归档目录结构可能在并行推进中变化；本报告未对其做任何假设或修改。

SELFAUDIT: 只读完成源目录 7 篇 md 清点与 4 篇调查重点通读，C-01…C-15、P-01…P-37、D-01…D-14 共 66 项全部逐条列表（另附 G-01…G-11、B-01…B-05），判定未达 D 故未建归档、未写 log.md、未删任何文件、未改 docs/代码；33 项含本轮直读证据（甲）、33 项仅有越界证据（乙，逐项标明）已分别说明，未把静态阅读当作运行或验收，未把他人工作树改动归因本轮。
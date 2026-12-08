# 第四阶段子报告：已归档目录收尾（契约治理目录逐文件处置与 66 条编号现状）

> 本报告只给判定与证据，**不改动源目录**：未删除、未移动、未修改 `.agents/features/archive/2026-11-27-01-contract-governance/` 内任何文件，未修改 `docs/`、`AGENTS.md`、代码、测试、其他 lane 文件；未执行任何 git 命令（含只读命令）。所有「已解决」结论为**静态阅读当前工作树**所得，**本轮未运行任何测试、构建、宿主或 Siril**。

## 1 范围与通读状态

| 项 | 实际值 |
| --- | --- |
| 范围 | `.agents/features/archive/2026-11-27-01-contract-governance/` 全部 11 个文件（7 篇 Markdown + 4 张 PNG），2,815 行 / 370,842 字节 |
| 通读 | **7/7 篇 Markdown 全文逐行通读**（`PRD.md` 33 行、`DEV.md` 562 行、`TEST.md` 640 行、4 篇调查共 1,580 行）；**4/4 张 PNG 未查看**（二进制，仅清点字节，按 `TEST.md:208,220` 的文字描述转述） |
| 现行代码核对 | 本轮打开并给出行号：`astrophoto/api/dispatch.py`、`astrophoto/api/errors.py`、`astrophoto/host/bundles.py`、`astrophoto/host/bootstrap.py`、`astrophoto/storage/runtime.py`、`astrophoto/storage/operations.py`、`astrophoto/storage/recovery.py`、`astrophoto/storage/import_planner.py`、`astrophoto/system/status.py`、`astrophoto/database/manager.py`、`astrophoto/core/config.py`、`astrophoto/equipment/pagination.py`、`astrophoto/equipment/queries.py`、`astrophoto/assets/catalog/schemas.py`、`astrophoto/assets/catalog/queries.py`、`astrophoto/assets/library/service.py`、`astrophoto/assets/library/managed_delete.py`、`astrophoto/assets/imports/service.py`、`astrophoto/assets/imports/schemas.py`、`astrophoto/assets/direct_imports/service.py`、`astrophoto/workflow/preview/inspection.py`、`astrophoto/workflow/canvas/routes.py`、`astrophoto/workflow/canvas/workflows.py`、`extension/siril/cli.py`、`extension/siril/process_tree.py`、`extension/siril/previews.py`、`extension/siril/processing.py`、`extension/siril/frontend/SirilNodes.tsx`、`mcp/src/astrophoto_mcp/api/errors.py`、`mcp/src/astrophoto_mcp/api/library/views.py`、`mcp/src/astrophoto_mcp/api/status.py`、`mcp/src/astrophoto_mcp/protocol/pagination.py`、`mcp/src/astrophoto_mcp/server.py`、`mcp/src/astrophoto_mcp/tools/workflow.py`、`frontend/src/api/client.ts`、`frontend/src/features/nodes/api.ts`、`frontend/src/features/tasks/taskState.ts`、`frontend/src/features/assets/imports/api.ts`、`frontend/src/features/assets/CatalogEditor.vue`、`frontend/src/host/workflowActions.ts`、`frontend/src/shared/useStoredChoice.ts` |
| 现行文档核对 | `docs/api/README.md`（40 行全文）、`docs/api/http/README.md`（27 行全文）、`docs/api/mcp/contracts.md`（224 行全文）、`docs/domains/assets.md`（89 行全文）、`docs/architecture/ownership.md`（47 行全文）、`docs/domains/storage.md`（定向 13/50-66/75/81/84-110）、`docs/domains/siril.md`（定向 24-32/108/120-126/132）、`docs/product/workflow/overview.md`（63 行全文）、`docs/api/http/contracts.md`（定向 1-12/188-200）、`docs/development/testing.md`（定向 1-12/15-40）、`docs/development/setup-and-testing.md`（定向 1-20）、`docs/api/mcp/node.md`（定向 1-40）、`AGENTS.md`（分段读） |
| 必读件 | `guide_prompt-phase-04.md`、本 Feature [log.md](log.md)、[phase-04-decisions.md](phase-04-decisions.md)、[report-02-a7-contract-governance.md](report-02-a7-contract-governance.md) 全文、[report-03-api.md](report-03-api.md)、[report-04-closeout-storage.md](report-04-closeout-storage.md)（格式示范）、`.agents/skills/feature-lifespan/SKILL.md`（全文）、`tests/packaging/test_document_navigation.py:1-90` |
| 证据标记 | 【用】用户决定（`phase-04-decisions.md`）；【码】静态阅读当前源码并给出路径行号；【文】现行 `docs`/`AGENTS.md` 正文；【测】测试文件存在且断言如此，**未运行**；【承】沿用 `report-02-a7` 结论，本轮未逐行复核 |
| 基线 | 工作树当前状态（2026-12-06）。`report-02`/`report-03` 记录的 HEAD 为 `d9807ba`；**本轮未运行 git**，跟踪状态不在此重述 |

清点与统计（`wc -l -c` 实测）：

| 文件 | 行 | 字节 |
| --- | ---: | ---: |
| `PRD.md` | 33 | 2,921 |
| `DEV.md` | 562 | 60,865 |
| `TEST.md` | 640 | 65,157 |
| `assets/architecture-investigations/ownership-contracts-governance-2026-11-27.md` | 564 | 135,526 |
| `assets/architecture-investigations/boundaries-contracts-assessment-2026-11-27.md` | 254 | 42,911 |
| `assets/architecture-investigations/review-2026-11-27.md` | 423 | 32,276 |
| `assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md` | 339 | 31,186 |
| **7 篇合计** | **2,815** | **370,842** |
| `assets/task-binding-{dark-en,light-zh}.png` | — | 23,830 + 34,987 |
| `assets/drawing-upload-failure-{dark-en,light-zh}.png` | — | 85,079 + 88,028 |

## 2 逐文件台账

承载列只写可核对的落点。本目录的 Markdown 之间是强互链网（§5.3），因此「处置」按**当前是否可删**判断，不按「是否已归档」推断。

| 源项目相对路径 | 类型 | 行/字节 | 通读 | 承载位置 | 处置 | 阻碍（具体） |
| --- | --- | ---: | --- | --- | --- | --- |
| `PRD.md` | 需求 | 33 / 2,921 | 是 | 8 条用户已确认可见行为已全部进现行文档：任务栏首读失败与节点目录部分提示 `docs/architecture/frontend.md:17`；删除清理未完成与状态计数 `docs/domains/storage.md:75`；任务栏重试 `docs/domains/storage.md:81`；删除后目录状态未确认 `docs/domains/assets.md:71`；Siril 参数无效 `docs/domains/siril.md:124`；预览文件缺失三类错误 `docs/domains/siril.md:126`；会话结果清理失败 `docs/domains/siril.md:132`；直传/追加部分完成 `docs/api/mcp/contracts.md:95`。范围裁剪（G-09 暂缓、G-10/G-11 排除）与「直传已导入但绑定失败」见 `DEV.md:145-148` 与下方 B 索引 Feature | **保留（已完成，作为历史需求原文）** | `:30-33` 的范围裁剪与「部分完成 + 补绑」是唯一把「暂缓/排除」写成用户目标的原文，本报告已转录进 B 索引；删掉会失去原始出处 |
| `DEV.md` | 开发日志 | 562 / 60,865 | 是 | 唯一记录「建议 → 实现 → 被后续条目取代」的链：`:131` G-09 子进程所有权 → 现行 `extension/siril/process_tree.py:117-135`；`:376` marker_matches 未闭合 → `:380` 已区分缺失/无效与访问错误；`:406` 主帧用途未闭合 → `:413` 统一保存 `unknown`；`:422` 主帧角色转换未决 → B 索引 Feature；`当前验收复核` `:192-204`（G-01–G-08 开发中、G-09 暂缓）；`归档说明` `:560-562` | **保留（不可替代）** | `docs/` 无条目级实施记录；且 `:560-562` 是「归档不表示已完成或通过」的唯一自述，决定本目录不能按 `completed` 归档 |
| `TEST.md` | 测试记录 | 640 / 65,157 | 是 | 逐轮验证记录（含 `:208`、`:220` 的 4 张截图引用）与 `:6-9` 的唯一「未执行」验证清单；**另有 5 条来自 `docs/product/workflow/overview.md` 的 `#L` 行锚**（§4） | **保留（有外链约束，禁止移动/截断）** | `docs/product/workflow/overview.md:13,16,22,26,45` 直接引用 `#L53/#L132/#L218/#L455`；`tests/packaging/test_document_navigation.py:35-39` 校验行锚不超过文件行数【测】，裁剪到 L455 以下即触发文档门禁失败 |
| `assets/architecture-investigations/ownership-contracts-governance-2026-11-27.md` | 架构调查（编号体系） | 564 / 135,526 | 是 | C-01–C-15（`:197-213`）、P-01–P-37（`:274-315`）、G-01–G-11（`:397-477`）、§15 十条工程规范（`:490-504`）、§19 十项待决、§20 证据缺口；压缩版进 `docs/architecture/ownership.md:5-45`、`docs/api/http/README.md:11-14`、`docs/api/mcp/contracts.md`、`AGENTS.md`「工程与数据约束」 | **保留（编号体系唯一载体）** | `tests/packaging/test_document_navigation.py:80` 断言 `docs/architecture/*2026-11-27.md` 不存在【测】，故不能改名为 docs 页面搬入 |
| `assets/architecture-investigations/boundaries-contracts-assessment-2026-11-27.md` | 架构调查（边界与防御） | 254 / 42,911 | 是 | B-01–B-05（`:90-100`）、信任边界与 4 条校验链（`:142-162`）、D-01–D-14（`:181-198`）、§9 治理机制缺口；压缩版进 `docs/architecture/ownership.md:39-45`、`docs/domains/storage.md:13` | **保留（D 编号唯一载体）** | 同上一行的命名门禁；另含 3 条指向 `review-2026-11-27.md` 的锚（`:39`、`:88` 的中文 slug） |
| `assets/architecture-investigations/review-2026-11-27.md` | 架构现状报告 | 423 / 32,276 | 是 | §7.1–§7.9 九项问题清单（多数已闭合：§7.1 离线执行仍缺、§7.2 队列私有依赖仍存）、§2 目录树与技术栈、「本次抽样验证」表；计数（105 HTTP / 66·65·2 MCP / 183 命令 / 160 节点）已全部过期 | **保留（首份现状报告；整目录瘦身时唯一相对可删候选）** | §7.9「多套实现」判断、§2 目录树与技术栈为本篇独有叙述；§5 离线执行缺口仍是未闭合项 |
| `assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md` | 文档治理调查 | 339 / 31,186 | 是 | 文档权威矩阵（`:198-217`）与 `docs/README.md` 现行结构一致（已实现）；Agent 加载风险（`:277-284`）与「摘要 vs 主来源」分工仍可读；3 处已确认文档冲突中 2 处已修（画布桥接、MCP 工作流状态），素材删除冲突见 §7 | **保留（文档治理历史依据）** | `:129` 含列出其他归档目录的目录树快照（非链接），删除本目录会使该段成为失效路径文本 |
| `assets/task-binding-dark-en.png`、`assets/task-binding-light-zh.png` | 截图证据 | 23,830 / 34,987 | **未查看** | `TEST.md:208` 引用；对应「直传/路径导入部分完成」提示，现行规则在 `docs/domains/assets.md:17`、`docs/api/mcp/contracts.md:95` | **保留** | 二进制未做内容核对；属用户可见验收的唯一图像证据 |
| `assets/drawing-upload-failure-dark-en.png`、`assets/drawing-upload-failure-light-zh.png` | 截图证据 | 85,079 / 88,028 | **未查看** | `TEST.md:220` 引用；对应能力已删除（`nodes/` 仅 `collect_result.py`、`registry.py`、`scientific.py`；`tests/backend/test_status.py:11` 断言无 `drawing_node`【测】；用户 2026-12-06 确认放弃绘图板【用】） | **保留** | 能力已放弃，但这组截图是该能力唯一的界面验收证据；因已获用户明确放弃，其证据价值降为历史材料 |

小计：**可删除 0**、**必须保留 11**（其中 2 张绘图截图属「已放弃能力的历史证据」）。

## 3 66 条治理编号现状表

编号体系来自 `ownership-contracts-governance-2026-11-27.md`（C-01–C-15 `:197-213`、P-01–P-37 `:274-315`）与 `boundaries-contracts-assessment-2026-11-27.md`（D-01–D-14 `:181-198`），合计 **15 + 37 + 14 = 66**。状态口径：**已解决** = 现行代码/文档已按归档主张落实；**仍偏差** = 现行行为或文档与主张不一致且未闭合；**待决定** = 需要产品或技术选择；**过时** = 载体删除或设计前提消失，主张不再适用。

> 行号基准为 2026-12-06 当前工作树。`report-02-a7` 的多数路径已随 2026-12-04 架构重设计失效（`astrophoto/api/storage.py` → `astrophoto/api/dispatch.py`、`astrophoto/bundles.py` → `astrophoto/host/bundles.py`、`astrophoto/equipment/service.py` → `astrophoto/equipment/queries.py`、`mcp/.../tools/catalog_client.py` → `mcp/.../api/library/views.py` 等），本表已按现行路径重取。

### 3.1 C-01 … C-15（目标接口契约矩阵）

| 编号 | 主张（归档要点） | 现状证据 | 状态 | 建议动作 |
| --- | --- | --- | --- | --- |
| C-01 | 素材位置三字段同义回退应消除；`file_path` 必须是宿主绝对路径或明确不可用 | `astrophoto/assets/catalog/schemas.py:285-288`（`FileLocation.file_path: str \| None`）【码】；`astrophoto/assets/catalog/queries.py:162`（无工作区时 `file_path=None`，不再拼相对值）【码】；`mcp/src/astrophoto_mcp/api/library/views.py:13-19` 仅接受 POSIX/Windows 绝对路径或 null，否则 `INVALID_RESPONSE`【码】；全仓 `external_path` 命中 0【码】 | 已解决 | 无 |
| C-02 | equipment `next` 的排序型/无排序型契约要写清，不透明游标不得用 UUID 正则代表 | `astrophoto/equipment/queries.py:60-71`：无 `sort` 返回 `model.id`，有 `sort` 返回 `sorted_page` 游标【码】；`astrophoto/equipment/pagination.py:16-43`（fingerprint + base64 keyset，非法游标 `invalid_cursor`）【码】；`docs/api/http/contracts.md:5` 声明 `next` 仅表示续页、`null` 结束【文】 | 已解决 | 无需改行为；若日后 UI 开放排序，按 `docs` 现行措辞即已覆盖 |
| C-03 | PATCH 的 missing/null 双语义保留，按接口写字段表 | `astrophoto/assets/imports/schemas.py:23-56` 用 pydantic `MISSING` 区分【码】；`docs/api/mcp/contracts.md:97` 说明 `updated_fields`/`cleared_fields` 与 `capture: null` 不修改【文】；`docs/api/http/contracts.md:5`「带 `?` 的字段可省略」【文】 | 已解决 | 可选：集中字段表仍缺（`docs` 分散在各节），不影响正确性 |
| C-04 | 输入可用性与正式结果验证状态分开表达 | `astrophoto/workflow/preview/inspection.py:71-108`：`input_state` 取 `unsupported/missing/unavailable/available`，附 `input_error`、`current_result_state`、`current_result_error`【码】 | 已解决 | 补字段级文档（见 A2） |
| C-05 | Siril 控件仅「缺失=默认」，类型错误不悄悄换默认 | `extension/siril/frontend/SirilNodes.tsx:100-115`：非有限、越界、类型不符、gauss 零半径一律返回 `null` 停止预览【码】；`docs/domains/siril.md:124`【文】 | 已解决 | 无 |
| C-06 | MCP job/outputs 需区分合理空与 malformed | `docs/api/mcp/contracts.md:198`：待执行/执行中可无 `outputs`，已结束须对象形式，畸形返回 `INVALID_RESPONSE`【文】；`mcp/src/astrophoto_mcp/tools/workflow.py:70-80`（`workflow_status`/`artifact_get`）【码，函数签名级】 | 已解决 | 宿主 job schema 的恶意形态未逐情形复核（§8） |
| C-07 | 绘图上传先验 HTTP 状态与 `name` 再拼引用 | 载体已删：`nodes/` 仅 `collect_result.py`、`registry.py`、`scientific.py`；`frontend/src/features/` 无 `drawing/`；`tests/backend/test_status.py:11` 断言无 `drawing_node`【测】；用户 2026-12-06 确认放弃绘图板【用】 | 过时 | 无；`TEST.md:220` 与 2 张截图按历史证据保留 |
| C-08 | 流式上传与 JSON 请求共用错误解码 | `frontend/src/features/assets/imports/api.ts:2` 从 `frontend/src/api/client.ts` 复用 `httpError`，`:73` 在非 2xx 时调用【码】 | 已解决 | 无 |
| C-09 | 完成/部分/清理待续分开表达 | `docs/domains/assets.md:17`（`partial`）【文】；`docs/domains/storage.md:87-100`（任务历史与精简）【文】；`docs/api/mcp/contracts.md:89-93`（阶段枚举与计数一致性）【文】 | 已解决 | `frontend/src/features/tasks/taskState.ts` 的内部字段本轮未逐行复核（§8） |
| C-10 | 节点目录过滤后要有可诊断的部分结果 | `frontend/src/features/nodes/api.ts:8-31`：`NodeCatalog{nodes,partial}`，畸形项置 `partial`【码】；`docs/architecture/frontend.md:17`【文】 | 已解决 | 无 |
| C-11 | DB 变更通知的「尽力一致」需写明回读时机 | `astrophoto/database/manager.py:202-203`（提交后通知失败仅记录，不回滚）【码】；`docs/domains/assets.md:23`（同一连接通知丢失可能暂时过期，重连重读）【文】 | 已解决 | 无 |
| C-12 | Canvas 错误封装与通用 envelope 的差异需按边界列出 | `astrophoto/workflow/canvas/routes.py:30-31` 返回 `{"error":{"code":...}}`【码】；`astrophoto/api/errors.py:8-14` 返回 `{"error":{...},"request_id":...}`【码】；`docs/api/http/README.md:11` 只描述后者，`docs/api/http/contracts.md:190-200` 未列两套形态【文】 | **仍偏差** | 在 `docs/api/http/contracts.md` 的「在线画布」节补一行：画布路由错误体为 `{"error":{"code"}}`、不含 `request_id`；不改实现 |
| C-13 | 按入口/节点声明能力，不用「Siril 有预览」泛化 | `docs/domains/siril.md:29`（AutoStretch 预览与执行共用节点）、`:37-39`（命令比较端点与节点 ID）、`:48`（三节点参数默认值）【文】 | 已解决 | 66 个业务节点与 MCP 调参范围的对应表未逐项复核（§8） |
| C-14 | Agent 导入的任务与短号需可恢复地成对给出 | `astrophoto/assets/imports/service.py:61-65`（同次返回 `operation_id` 与 `IMP-` 短号）、`:254-312`（幂等复用与别名校验 `RECOVERY_REQUIRED`）【码】 | 已解决 | 无 |
| C-15 | MCP 输出 Schema 需字段级契约与正反 fixture | 本轮统计 `docs/api/inventory.json`：本机 73 个分类工具中 **72 个 `outputSchema` 无 `properties`**、`node_compare` 无 `outputSchema`、**0 个字段化**【码】；`docs/api/mcp/contracts.md` 只写行为不写字段【文】 | **仍偏差** | 需先决定字段化范围（建议只做任务回执、删除影响、路径、分页、unknown/partial 五类），再改 `mcp` 输出模型与生成页；见 B 索引 Feature P1 |

### 3.2 P-01 … P-37（全项目防御性编程治理）

| 编号 | 主张 | 现状证据 | 状态 | 建议动作 |
| --- | --- | --- | --- | --- |
| P-01 | 输入解析错误移到解析点，外层把意外缺陷日志化并报内部错误 | `astrophoto/api/dispatch.py:96-104`（仅 JSON 解码/上限转 `INVALID_REQUEST`）、`:196-219`（未知异常记录并返回 `INTERNAL_STORAGE_ERROR`）【码】；`docs/api/http/README.md:13-14`【文】 | 已解决 | 无 |
| P-02 | 预览 worker 的未知异常要留 job 与堆栈 | `extension/siril/previews.py:611-614`（`logger.exception` 后 `PREVIEW_FAILED`）【码】 | 已解决 | 无 |
| P-03 | 输入状态与 formal 状态分开，不静默 `pass` | 同 C-04：`astrophoto/workflow/preview/inspection.py:71-108`【码】 | 已解决 | 无 |
| P-04 | 可选预览与必需关闭须显式声明 | `astrophoto/host/bundles.py:16-35`（`PreviewCapability` 协议、`previews: PreviewCapability \| None`、`shutdown()`）【码】 | 已解决 | 无 |
| P-05 | 保留提交语义，明确通知丢失后的回读 | 同 C-11【码+文】 | 已解决 | 无 |
| P-06 | 直传 `BaseException` 清理后重抛，关注清理失败遮蔽原异常 | `astrophoto/assets/direct_imports/service.py:319-330`（清理与异常记录分离，保留原异常）【码】 | 已解决 | 无 |
| P-07 | CLI 路径/签名/参数/进程/输出分别检查，不可合并 | `extension/siril/cli.py:77-115`（参数校验、`shell=False`、退出码、日志尾部）、`extension/siril/process_tree.py:117-135`（隔离进程树）【码】 | 已解决 | 真实 Siril 未执行（§8） |
| P-08 | 未知异常显示通用内部错误，只有 fetch 拒绝算网络 | `frontend/src/api/client.ts:7-9`（非 `ApiError` → `console.error` + `'unknown'`）、`:41`（仅 fetch 拒绝 → `network`）【码】 | 已解决 | 无 |
| P-09 | 缺失用默认、非法值停止预览 | 同 C-05【码】 | 已解决 | 无 |
| P-10 | 用生产者保证消除同义路径回退 | `mcp/src/astrophoto_mcp/api/library/views.py:13-19`【码】 | 已解决 | 无 |
| P-11 | 外包过滤保留，本包畸形项给部分信号 | `frontend/src/features/nodes/api.ts:8-31`【码】 | 已解决 | 无 |
| P-12 | 配置失败构造诊断 runtime 属可见诊断，不得删除 | `astrophoto/host/bootstrap.py:66-84`（`load_config({})` + `INVALID_STORAGE_PATH` 诊断）【码】 | 已解决 | 无 |
| P-13 | 协议边界保留 HTTP status 与 envelope 信息 | `mcp/src/astrophoto_mcp/api/errors.py:35-40`（`HostResponseError` 保留 `status/code/fields`）【码】；`frontend/src/api/client.ts:15-21`（`httpError` 保留 `request_id`/`details`）【码】 | 已解决 | 无 |
| P-14 | 按阶段持久化 worker 错误，恢复需要 | `astrophoto/storage/operations.py:282-341`（取消、超时、协调与阶段错误持久化）【码】 | 已解决 | 无 |
| P-15 | target 候选逐个容错、显式目标不自动换实例 | 候选扫描设计已随内置单宿主绑定移除：`mcp/src/astrophoto_mcp/api/status.py:85-90` 只在绑定宿主上做 `target_binding`，失败报 `INSTANCE_UNAVAILABLE`【码】；`docs/api/mcp/contracts.md:18`（服务绑定启动它的宿主，不提供跨实例发现）【文】 | 过时 | 无 |
| P-16 | 绘图 `serializeValue` 需验 HTTP 与 `name` | 同 C-07：节点与 Widget 均已删除【码+测+用】 | 过时 | 无 |
| P-17 | 文件写成而列表同步失败不回滚、明确回报 | `frontend/src/host/workflowActions.ts:36-47`（`partial` + `sync_state: failed` + `WORKFLOW_SYNC_FAILED`）【码】；`docs/api/mcp/contracts.md:210`【文】 | 已解决 | 无 |
| P-18 | 任务轮询的所有者与停止条件要明确 | `frontend/src/features/tasks/taskState.ts:140-145`（`pagehide` 挂起）、`:197-205`（`pageshow` 恢复、显式停止移除监听）【码】；`docs/domains/storage.md:85`【文】 | 已解决 | 无 |
| P-19 | 未知设备拓扑回空集合并共享写入通道是有依据的保守保护 | `astrophoto/storage/import_planner.py:169-181`（`PhysicalWriters` 把未知设备与所有活动写入视为冲突）【码】 | 已解决 | 真实第二物理卷未验证（§8） |
| P-20 | 受管删除清理失败留 marker，不强删 | `astrophoto/assets/library/managed_delete.py:239-245`（`cleanup_pending` 与保留标记）【码】；`docs/domains/storage.md:75`【文】 | 已解决 | 无 |
| P-21 | 源目录扫描逐项容错与拒绝不安全路径 | `docs/domains/assets.md:21`、`docs/domains/storage.md:99`（逐项 `SOURCE_UNREADABLE`/`SOURCE_NOT_FOUND`，其他错误传播）【文】 | 已解决 | 无 |
| P-22 | settings 的缺省字段是当前初始化契约，须在文档声明 | `astrophoto/core/config.py:16`（`DEFAULT_CANVAS_PREVIEW`）、`:81-90`（`validate_canvas_preview` + `canvas_preview` 读取缺省）【码】；`docs/` 未说明「preview/software 缺省字段是初始化契约的一部分」【文】——偏差点在文档，不在实现 | **仍偏差** | 在 `docs/domains/storage.md`「就绪检查与位置记录」或 `docs/architecture/ownership.md` 补一句缺省语义；不改实现 |
| P-23 | 可用性检查可转换外部资源错误，但不与健康状态混淆 | `astrophoto/system/status.py:23-37`（已知 `StorageError` 保留 code，未知异常记日志并报 `INTERNAL_STORAGE_ERROR`）【码】 | 已解决 | 无 |
| P-24 | 明确宿主允许的空 outputs，拒绝 malformed，保留 filtration | `mcp/src/astrophoto_mcp/tools/workflow.py:80`（`artifact_get` 严格前缀模式）、`docs/api/mcp/contracts.md:196-198`【码+文】 | 已解决 | 无 |
| P-25 | 续读状态按会话作用域保存，绑定工具/实例/对象 | `mcp/src/astrophoto_mcp/protocol/pagination.py:18-40`（`page_arguments`/`load_page`/`save_page`，绑定 tool/target/identity 与过期）【码】 | 已解决 | 无 |
| P-26 | 无消费者的可选依赖应改为必需 | `mcp/src/astrophoto_mcp/server.py:66`（`create_server(...)` 已无 `read_api`/`equipment_api` 可选参数）【码】 | 已解决 | 无 |
| P-27 | 数据根整库搬迁与回滚是有依据的真实资源操作 | `astrophoto/storage/migration.py`、`astrophoto/storage/data_root.py` 保留；`docs/domains/storage.md:108-135`（数据根内协调、回滚与首错保留）【文】 | 已解决 | 真实外盘/断电未验证（§8） |
| P-28 | `workflow_list` 安全过滤应保留，但不完整结果须可诊断 | `astrophoto/workflow/canvas/workflows.py:27-44`：畸形条目整页拒绝（`WORKFLOW_LIST_INVALID`）、库根缺失报 `WORKFLOW_LIBRARY_UNAVAILABLE`，不再静默删条目【码】；`docs/api/mcp/contracts.md:185`【文】 | 已解决 | 无 |
| P-29 | 预览取消 best-effort，不保证后台停止 | `extension/siril/previews.py`（作业状态与 TTL 由服务端维护）【承，文件级】；`docs/domains/siril.md:126`【文】 | 已解决 | 前端取消调用路径本轮未逐行复核（§8） |
| P-30 | 宿主无记录的已确认取消只在 MCP 进程内有限保留 | `mcp/src/astrophoto_mcp/tools/workflow.py:75`；`docs/api/mcp/contracts.md:200`（最多 256 条，重启/淘汰后 `unknown`）【码+文】 | 已解决 | 数量上限未复核实现常量（§8） |
| P-31 | 合并错误 envelope 解码，保留流式传输 | `frontend/src/features/assets/imports/api.ts:2,65-90` 复用 `api/client.ts` 的 `httpError` 与 `ApiError`【码】 | 已解决 | 无 |
| P-32 | sessionStorage 受限时保留会话默认，属 UI 偏好 | `frontend/src/shared/useStoredChoice.ts:3`（与本轮 `NodesPage.tsx:32` 使用）【码】 | 已解决 | 无 |
| P-33 | 组合根逆序退出全部已取得资源，保留首错与清理失败 | `astrophoto/storage/runtime.py:334-368`（逐组件停止、记录首个异常、停止失败时不清理缓存、保留锁）【码】 | 已解决 | 真实宿主优雅关闭未验证（§8） |
| P-34 | 素材批量编辑逐条部分成功是有意设计 | `DEV.md:135`（删除无生产调用方的批量编辑分支，保留项目批量引用与批量导入）；`docs/domains/assets.md:51`（批量编辑/删除逐项执行并返回各自结果）【承+文】 | 已解决 | `AssetEditor.vue` 已无 batch 分支本轮未逐行复核（§8） |
| P-35 | 旧开发库拒绝打开不迁移 | `astrophoto/database/manager.py:120-124,190`（`SCHEMA_REVISION` 不符报 `DEV_SCHEMA_RESET_REQUIRED`）【码】；`AGENTS.md`「禁止为历史版本保留兼容层…只在明确隔离的开发或测试数据根重建数据」【文】 | 已解决 | 无 |
| P-36 | 接受/别名/提交顺序定义成可恢复协议 | 同 C-14【码】 | 已解决 | 无 |
| P-37 | 65（现 73）个快照输出需字段级契约与负例 | 同 C-15【码】 | **仍偏差** | 同 C-15（同一件事，合并处置） |

### 3.3 D-01 … D-14（防御性逻辑审计）

| 编号 | 主张 | 现状证据 | 状态 | 建议动作 |
| --- | --- | --- | --- | --- |
| D-01 | handler 内建异常全转 `INVALID_REQUEST` 属职责不清 | 同 P-01：`astrophoto/api/dispatch.py:96-104,196-219`【码】 | 已解决 | 无 |
| D-02 | `getattr` 探测 `previews`/`shutdown` 属契约不完整 | 同 P-04：`astrophoto/host/bundles.py:16-35`【码】 | 已解决 | 无 |
| D-03 | formal 查询异常静默省略 `current_result` | 同 P-03：`astrophoto/workflow/preview/inspection.py:98-106`【码】 | 已解决 | 无 |
| D-04 | DB 提交后通知异常被捕获记录属合理隔离 | 同 C-11：`astrophoto/database/manager.py:202-203`【码】 | 已解决 | 无 |
| D-05 | broker 发送失败/超时 → `unconfirmed`，不得自动重试 | `astrophoto/workflow/canvas/routes.py:30` 起的画布失败路径与 `astrophoto/workflow/canvas/service.py`（命令回执）【码，文件级】；`docs/api/mcp/contracts.md:202-208`、`docs/api/http/contracts.md:198`【文】 | 已解决 | 无 |
| D-06 | 直传 `BaseException` 清理后重抛属合理资源清理 | 同 P-06【码】 | 已解决 | 无 |
| D-07 | Siril CLI 安全边界不能合并称重复 | 同 P-07：`extension/siril/cli.py:99-101`（`shell=False`、`CREATE_NO_WINDOW`）、`extension/siril/process_tree.py:117-135`【码】 | 已解决 | 真实 CLI/跨平台未验证（§8） |
| D-08 | operations 宽捕获须保留，外层可观察性待验 | 同 P-14【码】 | 已解决 | 无 |
| D-09 | target 候选探测有界降级 | 同 P-15：候选扫描已不存在【码】 | 过时 | 无 |
| D-10 | Widget 类型不符用命令默认 | 同 C-05：改为返回 `null` 停止预览【码】 | 已解决 | 无 |
| D-11 | 三路径首真值回退需核对生产者与消费者 | 同 C-01/P-10【码】 | 已解决 | 无 |
| D-12 | 节点目录跳过无效节点/输入组 | 同 C-10【码】 | 已解决 | 无 |
| D-13 | bootstrap 用默认 config 构造但标 `INVALID_STORAGE_PATH` | 同 P-12【码】 | 已解决 | 无 |
| D-14 | MCP 非 JSON 错误体降为通用 HTTP 错误，不伪造成功 | `mcp/src/astrophoto_mcp/api/errors.py:35-40`（`HostResponseError`）【码】；`docs/api/mcp/contracts.md:31`【文】 | 已解决 | 无 |

**计数**：已解决 58（C 12 / P 33 / D 13）、仍偏差 4（C-12、C-15、P-22、P-37）、过时 4（C-07、P-15、P-16、D-09）、待决定 0。

### 3.4 特例：C5「主帧与图像结果类型转换」（不在 66 条内，`phase-04-decisions.md` 的待核实项）

`phase-04-decisions.md` 把本项标为「契约治理调查 C5」，指的是 `report-02-a7-contract-governance.md` §7 的 **C5（G-05 两处历史未决点）**，不是 C-05 的 Siril 控件条目。本轮按要求专项核对：

| 主张 | 现状证据 | 状态 | 建议动作 |
| --- | --- | --- | --- |
| 接口是否允许主帧与图像结果双向转换 | `tests/integration/test_photography_library.py:1742-1790`：同一素材 PATCH `attributes.role` → `master_frame` → 再 `processed` → `master_frame`；相同角色不递增修订，每次实际转换递增；带 `camera_id` 的非法组合返回 422 `INVALID_LIBRARY_REFERENCE` 且事务回滚【测】 | 已核实：**允许双向** | 无需动作；保持测试为契约锚点 |
| 服务侧是否有角色约束 | `astrophoto/assets/library/service.py:143-145`：已有校准主帧记录时 `master` 不为 None，`merged["role"] != "master_frame"` 直接 `INVALID_REQUEST`（校准主帧须先改用途才能改角色）；`:146-153` 图像结果改主帧时 `setdefault("master_type", "unknown")` 并标记 `reclassified`【码】 | 已核实 | 无 |
| 界面是否提供角色控件 | `frontend/src/features/assets/CatalogEditor.vue` 全文无 `role` 字段（grep 命中 0）；`:172` 起为主帧专属块（`master_type` 下拉、Bias 校准状态、相机、校准来源）【码】 | 已核实：**无角色控件** | 无 |
| 现行文档是否已记录 | `docs/domains/assets.md:61`：接口允许 `attributes.role` 双向转换、界面只提供主帧用途下拉、产品规则「主帧就是主帧」是否允许该转换仍待确认、已有校准主帧须先改用途【文】 | 已核实 | 无 |
| 转换后来源与用途是否清除 | `DEV.md:422` 记「改回图像结果时来源和用途是否清除仍待用户决定，未实施依赖该决定的行为」；现行代码未见清除逻辑（`service.py:146-153` 只补 `master_type`）【码】 | **待决定（产品规则）** | 列入 B 索引 Feature 的待回答问题 P2，不擅自在实现中新增清除行为 |
| 双时间源（同一 C5 的第二点） | `DEV.md:329,424,428` 记「双时间源目标设计仍未完成」；而 `docs/domains/assets.md:27-31` 已把「素材身份行 + 分类日期记录」写成现行设计【文】 | 仍偏差（文档已定、缺用户确认） | 列为 B 索引 Feature 的待回答问题 P3；需用户确认「两份时间」是目标设计而非过渡状态 |

## 4 5 条 `docs/product/workflow/overview.md` 行锚映射

使用处均为 `docs/product/workflow/overview.md` 表格的证据列；`TEST.md` 为目标文件（`docs` 全仓唯一的归档行锚引用来源）。

| 源锚 | 使用处（语义） | 内容摘要（`TEST.md` 原文要点） | 建议新目标（标题锚） | 可迁移性 |
| --- | --- | --- | --- | --- |
| `TEST.md#L53` | `overview.md:13` 工作流表第 3 行（`workflow_new`/`workflow_open`，证据名「隔离宿主功能回归」） | 「CanvasReview 浏览器替身测试 10 项（已发送后网络失败、已接受后异常、拒绝回执）；隔离 ComfyUI CLI 真实宿主 canvas-bridge classic 编辑/工作流及 prompt ID 回归通过，未在真实宿主故障注入网络中断。原 8188 会话未动。」 | `docs/development/testing.md#测试分层与验证责任`（「真实宿主 / 外部软件」行）+ B 索引 Feature「验收场景」记录该次宿主运行 | 可迁移（需改写措辞）：该行是一次性宿主证据，`docs` 只保留「哪些行为由真实宿主层证明」，具体运行记录应移入 Feature |
| `TEST.md#L132` | `overview.md:16` 工作流表第 6 行（失败/结果不明时是否重试，证据名「历史模拟验证」） | 「工作流文件操作与画布浏览器测试 20 项通过，覆盖四类操作同步失败、连接中断、5xx 和明确冲突；Broker 与 MCP 部分/未确认回执各 2 项通过；vue-tsc、构建和 Ruff 通过。真实宿主同步与断连故障注入尚未执行。」 | `docs/api/mcp/contracts.md#工作流与执行`（`:210-212` 已规范 `partial`/`unconfirmed`/`sync_state`） | 可直接换指向（规范已在目标页） |
| `TEST.md#L218` | `overview.md:22` 提交表第 1 行（`workflow_run`，证据名「隔离真实宿主历史记录」） | 「工作流回执身份与状态模拟宿主测试 20 项、画布 Broker 集成 4 项及 Ruff 通过；真实宿主 Backend 0.46.0 / Frontend 1.59.6 的 classic 与 Nodes 2.0 画布桥接脚本均通过，覆盖提交 ID、请求回查、重复提交、回执淘汰后查询及画布并发。」 | `docs/api/mcp/contracts.md#工作流与执行`（`:202-204` 提交回执身份与状态规范） | 可直接换指向 |
| `TEST.md#L455` | `overview.md:26` 提交表第 5 行（产物读取，证据名「宿主输出专项历史记录」） | 「非 Siril 的工作流回执、目标取消、错误和宿主输出筛选测试 20 项；14 项未选择，包括暂缓的 Siril 专用输出场景。」 | `docs/api/mcp/contracts.md#工作流与执行`（`:196-198` 产物与 `cleanup_pending` 规则） | 可直接换指向 |
| `TEST.md#L218` | `overview.md:45` 在线画布表第 6 行（部分应用与回执查询，证据名「隔离宿主历史场景」） | 同上（同一行被两处复用，语义偏「Broker 回执与并发」） | `docs/api/mcp/contracts.md#在线画布`（`:175` 目标选择与 `:208` Broker 回执） | 可直接换指向（同一源行对应两个不同语义目标，需拆分：提交语义留「工作流与执行」，回执语义指「在线画布」） |

**可迁移数：5/5。** 其中 4 条可直接把锚换成已有规范标题（L132、L218×2、L455），1 条（L53）需把「一次宿主运行记录」改写为验证层级引用并注明运行细节移入 Feature。迁移前 `TEST.md` 应视为**不可移动、不可截断**：`tests/packaging/test_document_navigation.py:35-39` 对 `#L\d+` 校验行号不超过文件行数【测】，当前最大锚 L455 距 640 行尚有 185 行余量，但任何截断都必须先改这 5 处。

## 5 入链清单

### 5.1 方法（不只 `rg`）

1. `rg -n --hidden --no-ignore --fixed-strings "2026-11-27-01-contract-governance" .`，排除 `.git`、`node_modules`、`.venv`、`reference`、`js`，并用 `grep -v` 去掉源目录自身 → **60 行原始命中**（含本 Feature 4 份 report-04、`report-04-file-inventory.json` 等自产台账）。
2. **全仓逐文件链接解析**（Python，只读）：遍历 **291 个 `.md`**（排除 `.git`、`node_modules`、`.venv`、`__pycache__`、`.dist`、`.artifact`、`reference`、`js`），对每个 Markdown 行内链接抽取目标、按源文件目录 `os.path.normpath` 规范化后与本目录 11 个目标文件**精确比对**（非子串）→ **16 条命中**：外部 5 条、目录内互链 11 条，**0 条解析失败**。
3. 对文本类引用（行内代码、散文、目录树）单独匹配目录名与子路径。

### 5.2 外部入链（真实 Markdown 链接）

| 目标 | 数量 | 来源（逐一） | 性质 |
| --- | ---: | --- | --- |
| `TEST.md` | **5** | `docs/product/workflow/overview.md:13`（`#L53`）、`:16`（`#L132`）、`:22`（`#L218`）、`:26`（`#L455`）、`:45`（`#L218`） | 唯一外部 Markdown 入链来源；均带 `#L` 行锚，受文档门禁行数校验 |
| `PRD.md`、`DEV.md`、4 篇调查、4 张 PNG | **0** | — | 无任何外部 Markdown 链接 |
| `docs/**`（其余页面） | 0 | 实测无链接 | `docs` 只有 `overview.md` 这一页依赖本目录 |
| `.agents/skills/**` | 0 | — | — |
| 根入口（`README.md`、`AGENTS.md`、`mcp/README.md`、`benchmark/README.md`） | 0 | — | — |

### 5.3 目录内互链（决定能否整目录删除）

| 目标 | 入链数 | 来源 |
| --- | ---: | --- |
| `assets/architecture-investigations/review-2026-11-27.md` | 4 | `boundaries-…:5`、`:39`（`#73-…` 中文 slug）、`:88`（`#74-…`）、`document-architecture-…:310` |
| `assets/architecture-investigations/boundaries-contracts-assessment-2026-11-27.md` | 2 | `ownership-…:5`、`review-…:7` |
| `assets/task-binding-{dark-en,light-zh}.png` | 2 | `TEST.md:208` |
| `assets/drawing-upload-failure-{dark-en,light-zh}.png` | 2 | `TEST.md:220` |
| `ownership-…md` | 1 | `boundaries-…:5` |
| `TEST.md`、`PRD.md`、`DEV.md` | 0 | 目录内无互链（`TEST.md` 只被 `docs` 引用） |

### 5.4 非链接型引用（删除或改写后成为失效路径文本）

| 位置 | 形态 | 内容 |
| --- | --- | --- |
| `.agents/features/archive/completed/refactor/2026-11-25_文档体系重组/log.md:16` | 行内代码 | 「…`2026-11-27-01-contract-governance/assets/architecture-investigations/`（4 篇）」 |
| 同上 `:117` | 表格单元格 | 「四份架构调查｜`archive/2026-11-27-01-contract-governance/assets/architecture-investigations/`；规则进入 `AGENTS.md`、`docs/architecture/ownership.md` 与领域页｜归档 + 有条件迁移」 |
| 同上 `:121` | 表格单元格 | 「两个指定 Feature 原文｜…、`archive/2026-11-27-01-contract-governance/`｜整体归档」 |
| `.agents/features/archive/completed/feature/2026-11-22_设备与图像数据接入/log.md:146` | 行内代码 + 行号 | 记本目录 `document-architecture-…:129` 的目录树列举为搬迁/删除前置约束 |
| `.agents/features/archive/2026-11-27-01-contract-governance/assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md:129` | 目录树快照 | 列出 7 个其他归档 Feature 目录（含 `2026-11-22-01-mcp-storage-init/`） |
| 本 Feature 报告：`report-01-archive-mid.md`（5 处）、`report-02.md`（2）、`report-02-a7-contract-governance.md`（4）、`report-02-a5-docs-system.md`（3）、`report-02-a2/a3`（各 1）、`report-03-cleanup-map.md`（6）、`report-03-product-system.md`（1）、`report-04-closeout-storage.md`（1）、`report-04-closeout-equipment-arch.md`（2）、`report-04-v1-legacy.md`（1）、`report-04-file-inventory.json`（22 条） | 台账 | 本轮调研自有记录，随本报告的处置结论更新 |

**结论**：本目录的实际外部依赖只有一处——`docs/product/workflow/overview.md` 的 5 条 `#L` 行锚。其余全部是归档日志的叙述性提及与本 Feature 的自产台账，改写文本即可，不构成链接门禁。

## 6 目录级结论

**总判定：不能整目录删除；当前可删文件 0 个。**

| 目录 | 能否整目录删除 | 依据 |
| --- | --- | --- |
| `2026-11-27-01-contract-governance` | **不能** | ① `TEST.md` 被 `docs/product/workflow/overview.md` 以 5 条 `#L` 行锚引用，删除或截断直接触发文档门禁；② 4 篇调查是 C/P/D/G/B 编号体系的唯一载体，且 `tests/packaging/test_document_navigation.py:80` 禁止以 `*2026-11-27.md` 之名进入 `docs/architecture/`；③ `DEV.md` 是唯一记录「建议 → 实现 → 取代」链与「未完成」状态的日志，第 4 阶段无等价载体；④ `PRD.md:30-33` 与 `DEV.md:145-148` 是「G-09 暂缓、G-10/G-11 排除」的唯一原文 |

### 6.1 部分删除清单

**本轮可删除：0 个**（11 个文件全部属上表「必须保留」）。

### 6.2 条件性清单（先补写再处置，均需主 Agent 执行，本 lane 不改）

| 顺序 | 项 | 前置条件（补写落点） | 补写后可做的事 |
| --- | --- | --- | --- |
| P1 | `TEST.md` 的 5 条 `#L` 锚 | 按 §4 把 `docs/product/workflow/overview.md:13,16,22,26,45` 改为 `docs/api/mcp/contracts.md#工作流与执行` / `#在线画布` / `docs/development/testing.md#测试分层与验证责任`，并把宿主运行细节移到 B 索引 Feature 的「验收场景」 | 解除 `TEST.md` 的行锚约束后，才可讨论把 `TEST.md:11-640` 的逐轮记录压成摘要；**仍不建议删除**，因为 4 张截图的上下文只剩此文件 |
| P2 | `review-2026-11-27.md` | 确认 §7.1–§7.9 九项、§2 目录树与技术栈、抽样验证表在本报告 §3 与 `docs/` 中已有等价记录；同步 `boundaries-…:5,39,88` 与 `document-architecture-…:310` 的 4 条目录内链接 | 若全部确认，可作唯一条目级删除候选（423 行）；但 `report-02-a7` §10 建议保留其「首份现状报告」的顺序证据，需主 Agent 决定 |
| P3 | 整目录搬迁为 `paused/research/2026-11-27_契约与架构治理/` | 完成 P1；在归档 `log.md` 六章节中写明 G-09 暂缓、G-10/G-11 排除、C-15/P-37 未闭合、C5 待产品决定 | **不得**按 `completed` 归档：`DEV.md:560-562` 自述「归档不表示已完成或通过」 |

## 7 需主 Agent 同步修改的引用或归档日志措辞

| # | 位置 | 现状 | 应改为 |
| --- | --- | --- | --- |
| 1 | `docs/product/workflow/overview.md:13` | 证据 `../.agents/features/archive/2026-11-27-01-contract-governance/TEST.md#L53` | `../../development/testing.md#测试分层与验证责任`（或保留一条并在 B 索引「验收场景」记该次宿主运行） |
| 2 | 同上 `:16` | `…TEST.md#L132` | `../../api/mcp/contracts.md#工作流与执行` |
| 3 | 同上 `:22` | `…TEST.md#L218` | `../../api/mcp/contracts.md#工作流与执行` |
| 4 | 同上 `:26` | `…TEST.md#L455` | `../../api/mcp/contracts.md#工作流与执行` |
| 5 | 同上 `:45` | `…TEST.md#L218`（与 `:22` 复用同一行） | `../../api/mcp/contracts.md#在线画布`（回执语义），与 `:22` 分开指向 |
| 6 | `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04-file-inventory.json` | 含本目录 22 条条目 | 任何处置后重新生成，否则与目录实际不符 |
| 7 | `report-03-cleanup-map.md`（6 处）与 `report-01-archive-mid.md`（5 处） | 按旧计数引用本目录 | 补记本报告 §6 的「0 个可删」结论；不要留「待清理」暗示 |
| 8 | `report-02-a7-contract-governance.md` 的路径行号 | `astrophoto/api/storage.py`、`astrophoto/bundles.py`、`astrophoto/equipment/service.py`、`mcp/.../tools/catalog_client.py` 等已不存在 | 加一条更正说明指向本报告 §3（现行路径），或直接把 §4.2–4.6 的表格按本报告重写；**不要在 a7 内静默改行号**，a7 是第二轮时点证据 |
| 9 | `archive/completed/refactor/2026-11-25_文档体系重组/log.md:16,117,121` | 记「四份架构调查…整体归档 + 有条件迁移」 | 若将来搬迁/删除本目录，这三处需改为新路径或明确「已随第四阶段收尾处理，见 `report-04-closeout-contract.md`」 |
| 10 | `archive/completed/feature/2026-11-22_设备与图像数据接入/log.md:146` | 把 `document-architecture-…:129` 的目录树列举列为搬迁前置约束 | 该约束只影响路径文本，不是链接；搬迁时同步改该行措辞为「历史目录树快照，不随搬迁更新」 |
| 11 | 归档日志措辞（若按 P3 归档） | 尚不存在归档 `log.md` | 标题用「契约驱动的架构与代码治理」；「当前状态」必须写 G-01–G-08 开发中、G-09 暂缓、G-10/G-11 排除、C-15/P-37 开放、C5 待产品决定；「方案与决策」引 `PRD.md:30-33`；**禁止**写 `completed`/「已完成」 |
| 12 | 本 Feature [log.md](log.md)「探查任务入口」 | 现只列到第四阶段指南 | 增加本报告与 B 索引 Feature 的入口，并记录 66 条状态计数 |

## 8 未覆盖与限制

1. **未运行任何测试/构建/宿主**：§4 与 §6 关于行锚门禁的结论来自阅读 `tests/packaging/test_document_navigation.py:16-43,49-90` 的断言，**未执行** `pytest`；`fits.emptyFolder` 的既有失败状态未复核。
2. **66 条中 6 条未逐行复核代码**（标【承】或仅函数级）：C-06（宿主 job 的 `outputs` 恶意形态）、C-09（`taskState.ts` 内部字段）、C-13（66 个业务节点与 MCP 调参范围的逐项对应）、P-29（前端取消调用路径）、P-30（256 条上限的实现常量）、P-34（`AssetEditor.vue` 已无 batch 分支）。其余 60 条的现行文件均已打开。
3. **4 张 PNG 未查看**（二进制），证据强度按 `TEST.md:208,220` 的文字描述转述；未做像素或文案核对。
4. **未执行 git**：HEAD 与跟踪状态引自 `report-02`/`report-03`；本报告不声称任何文件的可恢复性。目录内 11 个文件是否 tracked 未重新核实。
5. **真实环境缺口未变**：G-09/Siril、G-10 分页规模、G-11 离线快照执行仍无真实宿主、真实 Siril、真实第二物理卷或性能测量证据；本报告只判定「实现层证据已闭合」，不等于验收通过。
6. **`report-02-a7` 的行号已整体过期**（2026-12-04 架构重设计后路径变化）。本报告 §3 按当前工作树重取，但未逐条回改 a7；两文并存时以本报告为现行证据，a7 保留为第二轮时点记录。
7. **未核对 `docs` 之外是否还有 `#L` 锚指向本目录**：§5.1 的 291 篇 `.md` 全量解析显示外部链接只有 5 条且全部落在 `docs/product/workflow/overview.md`，故未再扩展扫描非 Markdown 文本（如 `.json`、`.py` 中的字符串）。
8. **C5 的产品规则本身未解决**：本报告只核实「接口允许双向、界面无角色控件、文档已标未决」，没有对「主帧就是主帧」是否应禁止转换、转换后来源/用途是否清除作任何判断。

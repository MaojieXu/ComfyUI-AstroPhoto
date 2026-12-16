# 契约治理索引

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动（2026-12-06 建立）。本 Feature 是历史归档 `.agents/features/archive/2026-11-27-01-contract-governance/` 的**编号索引与未闭合项跟踪**，不实施产品功能。
- 目标：让 C-01–C-15、P-01–P-37、D-01–D-14 共 **66 条**治理编号可检索，逐条标明现行落点与状态；把仍未闭合的偏差、待产品决定的问题集中到一处，避免继续依赖已过期的第二轮报告行号。
- 范围：只收录编号、主题、状态与落点指针；原始主张、判据与调查证据保留在原归档目录，不复制、不改写、不删除。
- 当前进度：66 条已逐条复核（60 条打开现行文件，6 条为函数级或沿用第二轮结论）；状态计为**已解决 58、仍偏差 4、过时 4、待决定 0**；另有 1 组产品待决问题（主帧与图像结果的角色转换）与 2 组文档补齐项。
- 剩余工作：①决定 C-15/P-37 的字段化范围；②回答主帧角色转换与「双时间源」两项产品问题；③补 C-12、P-22、A1、A2 的文档缺口；④G-09 真实 Siril、G-10 分页规模、G-11 离线快照执行三项目标仍无真实验证证据。
- 待决定事项：见「验收场景」S2–S4；未获用户决定前不启动实现。
- 来源报告：[report-04-closeout-contract.md](../2026-12-06_历史归档与项目文档重建调研/report-04-closeout-contract.md)（第四阶段逐文件处置与 66 条现状表）、[report-02-a7-contract-governance.md](../2026-12-06_历史归档与项目文档重建调研/report-02-a7-contract-governance.md)（第二轮的编号整编，行号已过期）。

## 当前需求

- R1（已确认）：为新活动 Feature 建立 66 条治理编号的索引，每条给出编号、主题、当前状态与现行落点，使人不必打开归档即可判断是否仍需处理。【来源：第四阶段指南第 2 项；`report-04-closeout-contract.md` §3】
- R2（已确认）：仍未闭合的 4 条偏差与 3 项验证缺口在本 Feature 跟踪；未获用户决定前不启动实现。
- R3（候选、待决定）：主帧与图像结果的角色转换、转换后来源/用途是否清除、以及「双时间源」是否为最终设计，属产品规则问题，需用户回答后才可安排实现。
- R4（已确认）：本 Feature 不是实施授权。归档原文里的目标建议（如 G-11 离线快照执行、G-10 分页优化）不因进入本索引而变为当前开发范围。
- R5（已确认）：历史来源与现行证据分别标识。编号原文属历史材料；状态判定依据 2026-12-06 当前工作树的代码与文档。

## 方案与决策

- 采用「索引、不复制」：本 Feature 不搬移归档正文，只保留编号索引与指针；归档 `PRD.md`、`DEV.md`、`TEST.md` 与 4 篇调查继续作为原始证据留在 `archive/2026-11-27-01-contract-governance/`。
- 状态口径：**已解决** = 现行代码或文档已按归档主张落实；**仍偏差** = 行为或文档与主张不一致且未闭合；**待决定** = 需产品或技术选择；**过时** = 载体已删除或设计前提消失。判定方法为静态阅读当前工作树并给出行号，未运行测试。
- 范围裁剪按用户 2026-11-27 决定保留：G-09 与 Siril、ComfyUI Nodes 专属治理暂缓；G-10 性能与 G-11 离线执行不在默认范围。【来源：归档 `PRD.md:30-33`、`DEV.md:145-148,192-204`】
- 不将归档按 `completed` 处理：归档 `DEV.md:560-562` 自述「归档不表示已完成或通过」，且 C-15/P-37 仍开放。若将来整理该目录，建议 `paused/research/` 并在日志写清未闭合项。
- 已关闭的实现类条目不再逐条复查：本节表格只保留落点指针，重新核实以落点文件为准。第二轮报告 `report-02-a7` 的多数行号因 2026-12-04 架构重设计失效，本 Feature 以 `report-04-closeout-contract.md` §3 为准。

### 66 条治理编号索引

状态：`已解决` / `仍偏差` / `过时` / `待决定`。落点为 2026-12-06 当前工作树的文件与行号；`【承】` 表示沿用第二轮结论、本轮未逐行复核。

| 编号 | 主题 | 状态 | 现行落点 |
| --- | --- | --- | --- |
| C-01 | 素材位置 `file_path`/`external_path`/`relative_path` 三字段同义回退 | 已解决 | `astrophoto/assets/catalog/schemas.py:285-288`、`astrophoto/assets/catalog/queries.py:162`、`mcp/src/astrophoto_mcp/api/library/views.py:13-19`；全仓无 `external_path` |
| C-02 | equipment `next` 的排序型/无排序型契约 | 已解决 | `astrophoto/equipment/queries.py:60-71`、`astrophoto/equipment/pagination.py:16-43`、`docs/api/http/contracts.md:5` |
| C-03 | PATCH 的 missing/null 双语义 | 已解决 | `astrophoto/assets/imports/schemas.py:23-56`、`docs/api/mcp/contracts.md:97`、`docs/api/http/contracts.md:5`（无集中字段表） |
| C-04 | `node_inspect` 输入状态与正式结果状态分开 | 已解决 | `astrophoto/workflow/preview/inspection.py:71-108`；字段级文档仍缺（见 A2） |
| C-05 | Siril 控件「缺失=默认」，类型错误停止预览 | 已解决 | `extension/siril/frontend/SirilNodes.tsx:100-115`、`docs/domains/siril.md:124` |
| C-06 | MCP job/outputs 的 404、空 outputs、畸形响应 | 已解决 | `docs/api/mcp/contracts.md:198`、`mcp/src/astrophoto_mcp/tools/workflow.py:70-80`【承】 |
| C-07 | 绘图上传先验 HTTP 状态与 `name` | 过时 | 载体已删：`nodes/` 无绘图节点、`frontend/src/features/` 无 `drawing/`、`tests/backend/test_status.py:11`；用户 2026-12-06 确认放弃绘图板 |
| C-08 | 流式上传与 JSON 请求共用错误解码 | 已解决 | `frontend/src/features/assets/imports/api.ts:2,73`、`frontend/src/api/client.ts:15-21` |
| C-09 | 任务完成/部分/清理待续分开 | 已解决 | `docs/domains/assets.md:17`、`docs/domains/storage.md:87-100`、`docs/api/mcp/contracts.md:89-93`【承】 |
| C-10 | 节点目录过滤后给出部分结果信号 | 已解决 | `frontend/src/features/nodes/api.ts:8-31`、`docs/architecture/frontend.md:17` |
| C-11 | DB 变更通知的「尽力一致」与回读时机 | 已解决 | `astrophoto/database/manager.py:202-203`、`docs/domains/assets.md:23` |
| C-12 | Canvas 错误封装与通用 envelope 的差异 | **仍偏差** | `astrophoto/workflow/canvas/routes.py:30-31`（`{"error":{"code"}}`）、`astrophoto/api/errors.py:8-14`（`{error,request_id}`）；`docs/api/http/README.md:11` 只写后者，`docs/api/http/contracts.md:190-200` 未列差异 |
| C-13 | 按入口/节点声明预览能力，不泛化 | 已解决 | `docs/domains/siril.md:29,37-39,48`【承】 |
| C-14 | Agent 导入的任务与短任务号成对可恢复 | 已解决 | `astrophoto/assets/imports/service.py:61-65,254-312` |
| C-15 | MCP 输出 Schema 全部是宽泛 `object` | **仍偏差** | `docs/api/inventory.json`：73 个本机工具中 72 个 `outputSchema` 无 `properties`、`node_compare` 无 `outputSchema`、0 个字段化；`docs/api/mcp/contracts.md` 只写行为 |
| P-01 | 通用 handler 把内建异常归责用户 | 已解决 | `astrophoto/api/dispatch.py:96-104,196-219`、`docs/api/http/README.md:13-14` |
| P-02 | 预览 worker 未知异常无日志 | 已解决 | `extension/siril/previews.py:611-614` |
| P-03 | NodeTuning formal 失效被静默 `pass` | 已解决 | `astrophoto/workflow/preview/inspection.py:71-108` |
| P-04 | Bundle `.previews`/`shutdown` 动态探测 | 已解决 | `astrophoto/host/bundles.py:16-35` |
| P-05 | DB 提交后通知失败只记日志 | 已解决 | `astrophoto/database/manager.py:202-203`、`docs/domains/assets.md:23` |
| P-06 | 直传 `BaseException` 清理后重抛 | 已解决 | `astrophoto/assets/direct_imports/service.py:319-330` |
| P-07 | CLI 路径/签名/参数/进程/输出分别检查 | 已解决 | `extension/siril/cli.py:77-115`、`extension/siril/process_tree.py:117-135` |
| P-08 | 前端把非 `ApiError` 异常显示为 `network` | 已解决 | `frontend/src/api/client.ts:7-9,41` |
| P-09 | 前端 Widget 缺失/类型错误都用默认 | 已解决 | `extension/siril/frontend/SirilNodes.tsx:100-115` |
| P-10 | `path_of` 三字段回退 | 已解决 | `mcp/src/astrophoto_mcp/api/library/views.py:13-19` |
| P-11 | `nodeCatalog` 静默丢弃无效项 | 已解决 | `frontend/src/features/nodes/api.ts:8-31` |
| P-12 | bootstrap 配置失败构造诊断 runtime | 已解决 | `astrophoto/host/bootstrap.py:66-84` |
| P-13 | MCP/前端边界保留 HTTP status 与 envelope | 已解决 | `mcp/src/astrophoto_mcp/api/errors.py:35-40`、`frontend/src/api/client.ts:15-21` |
| P-14 | Operations 按阶段持久化 worker 错误 | 已解决 | `astrophoto/storage/operations.py:282-341` |
| P-15 | target 候选探测逐个容错 | 过时 | 候选扫描已随内置单宿主绑定移除：`mcp/src/astrophoto_mcp/api/status.py:85-90`、`docs/api/mcp/contracts.md:18` |
| P-16 | 绘图 `serializeValue` 上传失败返回 `null` | 过时 | 同 C-07：节点与 Widget 已删除 |
| P-17 | 工作流文件成功但列表同步失败 | 已解决 | `frontend/src/host/workflowActions.ts:36-47`、`docs/api/mcp/contracts.md:210` |
| P-18 | 任务轮询计时器跨卸载存活 | 已解决 | `frontend/src/features/tasks/taskState.ts:140-145,197-205`、`docs/domains/storage.md:85` |
| P-19 | 未知设备拓扑回空集合并共享 lane | 已解决 | `astrophoto/storage/import_planner.py:169-181` |
| P-20 | 受管删除清理失败留 marker | 已解决 | `astrophoto/assets/library/managed_delete.py:239-245`、`docs/domains/storage.md:75` |
| P-21 | 源目录扫描逐项容错 | 已解决 | `docs/domains/assets.md:21`、`docs/domains/storage.md:99`【承】 |
| P-22 | settings 缺省字段是初始化契约，须在文档声明 | **仍偏差** | `astrophoto/core/config.py:16,81-90`；`docs/` 未声明缺省语义 |
| P-23 | cache I/O、DB health 把异常变状态 | 已解决 | `astrophoto/system/status.py:23-37` |
| P-24 | MCP `artifacts` 把非对象 outputs 变空列表 | 已解决 | `mcp/src/astrophoto_mcp/tools/workflow.py:80`、`docs/api/mcp/contracts.md:196-198` |
| P-25 | 续读状态按会话作用域保存 | 已解决 | `mcp/src/astrophoto_mcp/protocol/pagination.py:18-40` |
| P-26 | MCP 注册允许 `read_api=None` | 已解决 | `mcp/src/astrophoto_mcp/server.py:66`（已无可选 API 参数） |
| P-27 | 数据根整库搬迁与回滚 | 已解决 | `astrophoto/storage/migration.py`、`astrophoto/storage/data_root.py`、`docs/domains/storage.md:108-135`【承】 |
| P-28 | `workflow_list` 路径过滤后结果可能不完整 | 已解决 | `astrophoto/workflow/canvas/workflows.py:27-44`、`docs/api/mcp/contracts.md:185` |
| P-29 | 预览取消 best-effort | 已解决 | `extension/siril/previews.py`、`docs/domains/siril.md:126`【承】 |
| P-30 | MCP 内存维护 cancelled 状态 | 已解决 | `mcp/src/astrophoto_mcp/tools/workflow.py:75`、`docs/api/mcp/contracts.md:200`（最多 256 条）【承】 |
| P-31 | 直传/JSON 两条错误解码路径重复 | 已解决 | `frontend/src/features/assets/imports/api.ts:2,65-90` |
| P-32 | sessionStorage 受限时保留会话默认 | 已解决 | `frontend/src/shared/useStoredChoice.ts:3` |
| P-33 | runtime 初始化未逆序关闭全部组件 | 已解决 | `astrophoto/storage/runtime.py:334-368` |
| P-34 | 素材「批量编辑」逐条部分成功 | 已解决 | 归档 `DEV.md:135`（删除不可达分支）、`docs/domains/assets.md:51`【承】 |
| P-35 | 旧开发库拒绝打开、不迁移 | 已解决 | `astrophoto/database/manager.py:120-124,190`、`AGENTS.md` 工程与数据约束 |
| P-36 | Agent 导入：任务先建、别名后写 | 已解决 | `astrophoto/assets/imports/service.py:61-65,254-312` |
| P-37 | MCP inventory 输出仅 `object` | **仍偏差** | 同 C-15 |
| D-01 | handler 把内建异常全转 `INVALID_REQUEST` | 已解决 | `astrophoto/api/dispatch.py:96-104,196-219` |
| D-02 | `getattr` 探测 `previews`/`shutdown` | 已解决 | `astrophoto/host/bundles.py:16-35` |
| D-03 | formal 查询异常静默省略 `current_result` | 已解决 | `astrophoto/workflow/preview/inspection.py:98-106` |
| D-04 | DB 提交后通知异常被捕获记录 | 已解决 | `astrophoto/database/manager.py:202-203` |
| D-05 | broker 发送失败/超时 → `unconfirmed` | 已解决 | `astrophoto/workflow/canvas/service.py`、`docs/api/mcp/contracts.md:202-208`、`docs/api/http/contracts.md:198` |
| D-06 | 直传 `BaseException` 清理后重抛 | 已解决 | `astrophoto/assets/direct_imports/service.py:319-330` |
| D-07 | Siril CLI 路径/名称/签名/权限 + `shell=False` | 已解决 | `extension/siril/cli.py:99-101`、`extension/siril/process_tree.py:117-135` |
| D-08 | operations 宽捕获 worker 错误并持久阶段 | 已解决 | `astrophoto/storage/operations.py:282-341` |
| D-09 | target 候选探测有界降级 | 过时 | 同 P-15 |
| D-10 | 前端 Widget 类型不符用命令默认 | 已解决 | `extension/siril/frontend/SirilNodes.tsx:100-115` |
| D-11 | `file_path`/`external_path`/`relative_path` 首真值 | 已解决 | 同 C-01 |
| D-12 | 节点目录跳过无效节点/输入组 | 已解决 | `frontend/src/features/nodes/api.ts:8-31` |
| D-13 | bootstrap 用默认 config 构造但标 `INVALID_STORAGE_PATH` | 已解决 | `astrophoto/host/bootstrap.py:66-84` |
| D-14 | MCP 非 JSON 错误体降为 `HTTP_ERROR` | 已解决 | `mcp/src/astrophoto_mcp/api/errors.py:35-40`、`docs/api/mcp/contracts.md:31` |

### 未解决项与待回答问题

**A. 仍偏差（4 条）**

| 项 | 说明 | 建议处理层 |
| --- | --- | --- |
| C-12 | 画布路由错误体为 `{"error":{"code"}}`，通用 envelope 为 `{"error":{...},"request_id":...}`，`docs/api/http/contracts.md` 未列两套形态 | `docs`（一行说明），不改实现 |
| C-15 / P-37 | 72/73 个本机工具输出无 `properties`，`node_compare` 无 `outputSchema` | `mcp` 输出模型 + 生成页 + 负例测试；范围待决定 |
| P-22 | `settings` 的 `preview`/`software` 缺省是初始化契约的一部分，`docs` 未声明 | `docs/domains/storage.md` 或 `docs/architecture/ownership.md` |

**B. 文档补齐（不在 66 条内，来自第二轮 A 类）**

| 项 | 说明 |
| --- | --- |
| A1 | `GET /storage` 的 `pending_deletion_cleanup` 字段：实现 `astrophoto/storage/runtime.py:326`、`astrophoto/storage/recovery.py:170`、前端 `frontend/src/api/storage.ts:15,67`；`grep pending_deletion_cleanup docs/` 命中 0，行为只在 `docs/domains/storage.md:75` 用自然语言叙述 |
| A2 | `node_inspect` 的 `input_state`/`input_error`/`current_result_state`/`current_result_error` 未进 `docs/api/mcp/node.md` 或 `docs/api/mcp/contracts.md`（根因同 C-15） |
| A4 | 归档 §15 十条工程规范中，「接口写明 missing/null/default/单位/路径根」「变更影响双向追踪」「每条不变量至少一个跨边界测试」未进入 `AGENTS.md` 或 `docs/architecture/ownership.md` |

**C. 验证缺口（实现层已闭合，真实验证未执行）**

| 项 | 说明 |
| --- | --- |
| G-09 | 子进程所有权与关闭失败回执已由 `extension/siril/process_tree.py` 覆盖（`previews.py:704`、`processing.py:41-42` 启用），但真实 Siril 1.4.5 与跨平台进程树未验证；用户 2026-11-27 决定暂缓 |
| G-10 | 分类目录分页存在结构性 O(数据规模×页数) 风险，无性能基准；按用户决定不在默认范围 |
| G-11 | 产品需求要求前端离线可提交已保存/明确提交的 workflow，现行 `workflow_run` 只接在线主图（`docs/product/workflow/overview.md:24` 标「待核对」） |

**D. 待回答的产品问题**

1. **P1（C-15 范围）**：MCP 输出 Schema 要字段化到什么范围？建议只做任务回执、删除影响、路径、分页、unknown/partial 五类高风险输出，不做全量。
2. **P2（主帧角色转换）**：接口当前允许 `attributes.role` 在 `master_frame` 与 `processed` 之间双向转换（`tests/integration/test_photography_library.py:1742-1790`），界面不提供角色控件（`frontend/src/features/assets/CatalogEditor.vue` 无 `role` 字段），服务侧仅禁止校准主帧离开 `master_frame`（`astrophoto/assets/library/service.py:143-145`）。「主帧就是主帧」是否意味着应当禁止该转换？转换后原来源与用途是否清除（归档 `DEV.md:422` 记为未决）？文档已在 `docs/domains/assets.md:61` 标为待确认。
3. **P3（双时间源）**：`docs/domains/assets.md:27-31` 已把「素材身份行 + 分类日期记录」两份时间写成现行设计，而归档 `DEV.md:329,424,428` 记为「目标设计未完成」。需确认这是目标设计还是过渡状态。
4. **P4（归档状态）**：`.agents/features/archive/2026-11-27-01-contract-governance/` 应保持现状、迁为 `paused/research/`，还是按完成归档并保留开放项？`DEV.md:560-562` 自述归档不表示完成，本索引建议 `paused/research/`。

## 验收场景

### S1：编号索引可检索且覆盖完整（关联 R1、R5）

- 前置条件：本轮索引已写入本文件；原始归档目录可读。
- 操作与输入：按编号检索任一 C/P/D 条目，核对主题、状态、落点文件是否存在。
- 预期结果：66 条齐全、编号连续无重复；每条落点路径存在；状态取值限于四种口径；不复制归档正文。
- 当前验证：**未执行**（本轮为静态编写；66 条计数与落点存在性由 `report-04-closeout-contract.md` §3 逐条给出，未做自动化断言）。

### S2：C-15/P-37 字段化范围决定（关联 R2、D-P1）

- 前置条件：用户回答 P1。
- 操作与输入：按决定的范围为对应工具补输出模型与正反 fixture，重新生成 `docs/api/inventory.json` 与分类页。
- 预期结果：`inventory.json` 中目标工具的 `outputSchema` 含字段级 `properties`；负例测试可失败；未纳入范围的工具显式保留宽泛 `object` 并有说明。
- 当前验证：**未执行**（决定未作出）。

### S3：主帧角色转换产品规则（关联 R3、D-P2）

- 前置条件：用户回答 P2。
- 操作与输入：按决定实现或禁止 `attributes.role` 双向转换；同步 `docs/domains/assets.md:61`、接口契约、界面提示与 `tests/integration/test_photography_library.py` 相关用例。
- 预期结果：接口行为、文档与界面一致；禁止时非法转换返回明确错误；允许时转换后来源与用途语义明确。
- 当前验证：**未执行**（现状仅核实「允许双向 + 界面无控件 + 文档待确认」，未做任何行为修改）。

### S4：文档偏差补齐（关联 R2；C-12、P-22、A1、A2、A4）

- 前置条件：主 Agent 获得 docs 写入授权。
- 操作与输入：在 `docs/api/http/contracts.md` 补画布错误体说明；在存储或架构页补 settings 缺省语义；补 `pending_deletion_cleanup` 字段与 `input_state` 字段；补三条工程规范。
- 预期结果：文档描述与代码一致；`grep pending_deletion_cleanup docs/` 与 `grep input_state docs/` 命中目标页；文档导航与链接测试仍然通过。
- 当前验证：**未执行**。

### S5：验证缺口闭合（关联 R2；G-09、G-10、G-11）

- 前置条件：有真实 Siril 1.4.5、可控第二物理卷/大样本数据、以及 G-11 的产品输入与幂等语义决定。
- 操作与输入：分别执行真实 Siril 进程终止与超时、分页性能基准、离线快照提交端到端。
- 预期结果：结果标注环境与替身差异；未执行部分明确列出；不以模拟测试代替真实宿主结论。
- 当前验证：**未执行**（据 `report-04-closeout-contract.md` §8，本轮未运行任何宿主、Siril 或基准）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_契约治理索引/log.md`｜本索引：66 条治理编号索引表、未解决项、待回答问题与验收场景。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04-closeout-contract.md`｜来源报告（由本 lane 写入本 Feature 之外的调研目录）。
- 未改动：`.agents/features/archive/2026-11-27-01-contract-governance/` 全部 11 个文件、`docs/`、`AGENTS.md`、`astrophoto/**`、`extension/**`、`nodes/**`、`mcp/**`、`frontend/**`、`tests/**` 及配置；未删除、未移动、未提交、未执行 git。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：建立本索引 Feature。依据 `report-04-closeout-contract.md` §3 把 C-01–C-15、P-01–P-37、D-01–D-14 共 66 条编号整理为可检索表，状态计为已解决 58、仍偏差 4、过时 4、待决定 0；另记录 A1/A2/A4 文档缺口、G-09/G-10/G-11 验证缺口与 4 个待回答问题。
- 2026-12-06：确认 C-07/P-16 与 P-15/D-09 两组条目已过时——绘图节点与 Widget 已被删除且用户确认放弃该能力；MCP 候选实例扫描已随「服务绑定启动它的宿主、不提供跨实例发现」的设计移除。
- 2026-12-06：确认 C-15/P-37 仍开放：`docs/api/inventory.json` 中 73 个本机工具里 72 个 `outputSchema` 无 `properties`、`node_compare` 无 `outputSchema`、0 个字段化。
- 2026-12-06：主帧角色转换按并行 lane 结论记入待回答问题 P2——接口允许 `attributes.role` 双向、界面无角色控件、服务侧仅约束校准主帧；产品规则「主帧就是主帧」与转换后来源/用途清除仍未决定，本 Feature 不据此安排实现。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07｜新增｜`evidence/architecture-investigations/`（4 份调查 Markdown + 4 张历史截图）｜第六阶段从 `git show HEAD:.agents/features/archive/2026-11-27-01-contract-governance/assets/` 恢复的唯一载体；第五阶段删除旧目录时未搬迁，见 [report-06-evidence.md](../2026-12-06_历史归档与项目文档重建调研/report-06-evidence.md)。

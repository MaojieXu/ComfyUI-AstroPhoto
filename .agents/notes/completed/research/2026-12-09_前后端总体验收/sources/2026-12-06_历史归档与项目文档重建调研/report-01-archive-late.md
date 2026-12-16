# 历史归档与项目文档重建调研 · 报告 01（10 个 Feature 通读，LATE 组）

日期：2026-12-06　基线：HEAD `d9807baf1a09e4c316ec3960fd224b04959b9551`（main）　只读调查

## 0. 模型与推理等级披露

| 项 | 实际值 |
| --- | --- |
| 环境变量 `PI_PROVIDER` | `opencode-go` |
| 环境变量 `PI_MODEL` | `deepseek-v4.1-flash` |
| 环境变量 `PI_REASONING_LEVEL` | `high` |

**不是 DeepSeek V4.1（非 flash）High。** 实际为 DeepSeek V4.1 Flash，推理等级 high。模型档次低于任务假定值，因此本报告刻意压低推断比例：每条结论尽量绑定 `路径:行号`，推断一律标【推断】，不能确认的标「待核实」，不凭记忆补全。

## 1. 范围、方法与证据分级

- 通读对象：`.agents/features/archive/` 下 10 个 Feature 的全部 Markdown（共 56 个文件；`assets/` 只有 `2026-12-01-01/assets/http-behavior.md` 一份 Markdown，无二进制）。行数总量约 5,100 行，逐文件读完，未抽样。
- 对照面：现行 `docs/`（46 篇）、`astrophoto/`、`mcp/src/`、`frontend/src/`、`extension/siril/`、`nodes/`、`docs/api/inventory.json`、`.github/workflows/ci.yml`。
- 方法约束遵守情况：归档不当作现行设计；代码不当作目标需求；未运行测试；未执行任何写操作（除本报告）。
- 证据标签：
  - 【用户已确认】归档中记录的用户决定；
  - 【文档主张】归档/现行 docs 的陈述；
  - 【历史决策】过程性取舍；
  - 【代码实际】当前源码行为；
  - 【测试覆盖】只说明测过什么，不说明该行为正确；
  - 【推断】。
- 「待核实」= 归档与代码/文档存在矛盾，本轮只读无法定论。

### 1.1 现行 docs 与代码的基础盘（本次实测，作为其余结论的锚点）

| 事实 | 证据 |
| --- | --- |
| HTTP 路由 149 条、MCP 工具 73 个（当前快照） | `docs/api/inventory.json`（`http` 各分组求和 149；`mcp.local` 求和 73） |
| MCP 服务固定端口 8765 | `astrophoto/host/mcp_runtime.py:18` |
| 支持范围只含单一版本 `=0.46.0` / `=1.59.6` | `astrophoto/host/compatibility.py:9-10`、`docs/architecture/diagnostics.md:59` |
| 预览倍率 `1|2|4|8`，默认 2，写入 `node.properties.astrophoto_preview_factor`（随工作流） | `extension/siril/frontend/previewFactor.ts:4,6,12,27-29` |
| 存储无「未结束任务 16 上限」，仅 16 线程 | `astrophoto/storage/operations.py:56,144` |
| `astrophoto/app.py` 存在（唯一组合根） | `astrophoto/app.py`、`docs/architecture/ownership.md:13` |
| MCP 分层 `protocol/ api/ operations/ tools/ runtime/ discovery.py`，无 `clients/` | `mcp/src/astrophoto_mcp/`（目录实测） |

## 2. 十个 Feature 通读结论（LATE-01 … LATE-34）

### 2.1 LATE-01 ～ 05：素材库/设备库 HTTP 分层（2026-12-01-01）

- **LATE-01**【用户已确认】范围是「素材库 47 + 设备库 14 路由定义、61 个处理器」，按 HTTP 方法与路径模板计数（`PRD.md:5`、`DEV.md:32`）。现状已有 149 条路由（见 1.1），61 这一数字只在归档里成立。
- **LATE-02**【文档主张→已固化】文件所有者模型（宿主导入/直传/文件登记/分类校准/项目树/设备/组合各自成包，公共注册与分派集中）已固化为 `docs/architecture/ownership.md:26-30` + `docs/api/http/README.md:5-27`。归档的旧入口清单 `DEV.md:16-20` 与现行目录一一对应（`astrophoto/assets/{imports,direct_imports,library,catalog,projects}`、`astrophoto/equipment/{devices,trains}`、`astrophoto/api/{contract,routes,security,dispatch}.py`）。
- **LATE-03**【文档主张→已固化】「由实际注册声明生成参考文档」已落地为 `scripts/api_inventory.py` + `docs/api/inventory.json` + `docs/api/http/routes.md:1-6`，导航与用法记录在 `docs/development/testing.md:28-36`、`docs/development/standardization.md:11`。归档 `DEV.md:20,42` 的生成要求已满足。
- **LATE-04**【文档主张】61 条接口的行为对照表 `assets/http-behavior.md:13-75`（20 个可执行 pytest 节点覆盖 61 组合）是**唯一**存在的「方法与路径 → 业务断言」对照。现行 `docs/api/http/routes.md` 只有方法与模型、`contracts.md` 只有操作语义，没有「哪个测试节点证明了这条路由的成功路径」。归档后这一映射没有现行承载页；`docs/development/testing.md:32` 只说明观察器用法与命令，不含对照表。
- **LATE-05**【文档主张】测试结论（`TEST.md:3,52,54`：272 通过、518 通过、61/61 覆盖）属一次性证据，未进现行 docs，符合仓库约定。但其中两条**未修复缺口**也一并只存在于归档：① Copy 子帧组预检前逐帧移除的前端缺口（`TEST.md:19,35,47`，「基线与重构后均缺少移除按钮」）；② 全仓 Skill 参考失效（`TEST.md:53`，`comfy-frontend/references/components.md` 49 处指向缺失文件）。现行 docs 无任何记录，见 LATE-34。

### 2.2 LATE-06 ～ 08：预览优化（2026-12-01-02）

- **LATE-06**【用户已确认】用户要求：降低预览处理的输入像素、预览可在节点之间传递、**移除环境配置页现有的预览分辨率选项**、候选比例 1/1…1/16（`PRD.md:7-12`）。归档终态是「未开发/未执行」（`DEV.md:6`、`TEST.md:6-9,12`）。
- **LATE-07**【代码实际】该 Feature 被归档为「未实施」，但它的一个子决定已经进入代码：PNG 显示最长边选项（`longest_edge`）在现仓库中**完全不存在**（`grep -rn longest_edge` 仅命中 `docs/product/场景/AstroPhoto 数据目录 生命周期.md:64`）。同时「画布预览宽高」（PRD `DEV.md:39` 要求不得随该选项一起删）仍保留：`astrophoto/storage/config.py:70-77`、`astrophoto/core/config.py:16-18`、`docs/domains/siril.md:110`。→ 归档「未实施」与代码「部分已实施」不一致，待核实是哪次改动落地的（推断在 2026-12-05 R12/节点接口批次）。
- **LATE-08**【文档主张】当前 docs 对「低分辨率预览处理」给出三种互相冲突的说法：
  1. `docs/product/extension/overview.md:32`（需求 8）「可选原图、1/2 或 1/4，默认 1/2，**选择随节点保存在工作流中**」标 **已实现**，证据指向 `previewFactor.ts`；
  2. `docs/product/extension/overview.md:33`（需求 9）「选择 1/2 或 1/4 后，预览使用按对应倍率缩小的 32 位浮点 FITS」标 **已实现**；
  3. `docs/domains/workflow.md:10`「预览的展开、显示分辨率（**1、1/2、1/4、1/8**）及 RGB 联动按节点会话生效，**不写入工作流**」；
  4. `docs/domains/siril.md:106`「在节点预览工具栏选择「原图」「1/2」或「1/4」…**倍率随节点保存到工作流**」、`:108`「AutoStretch 和反双曲正弦拉伸在所选尺寸下处理 float32 FITS，其他处理保留原图尺寸」。
  【代码实际】`previewFactor.ts:4` 是 `1|2|4|8`，`:27` 写入 `node.properties`（随工作流）。→ 结论：`workflow.md:10` 的倍率集合（漏 1/8）与「不写入工作流」两点均与代码不符；`extension/overview.md:33` 把所有「图像预览节点」说成缩小处理，与 `siril.md:108` 的适用范围（仅 AutoStretch/Asinh）冲突；`product/requirements.md:70` 又把整件事登记为「待核对，首批适用节点、分辨率策略、交互与性能验收尚待确定」——同一仓库内三种状态。
- **LATE-08b**【用户已确认】跨节点预览/preview-run 双模式（`PRD.md:9`、`DEV.md:29-33`）在现行 docs 中**无任何对应描述**（`grep 跨节点/preview run` 无命中）。它只以「待核对」一行留存于 `docs/product/requirements.md:70`，后者描述的是「低分辨率输入处理」，未含双模式。

### 2.3 LATE-09 ～ 14：全项目架构重设计（2026-12-04-01，13 篇）

- **LATE-09**【文档主张→已固化】五个一级模块（前端 / MCP / 共用业务后端 / ComfyUI 宿主集成 / 外部软件集成）+ 公共日志（`docs/module-architecture.md:3-69`）改写成现行 `docs/architecture/overview.md:5-30`（表格拆成 6 个「组成」行）与 `docs/architecture/diagram.md:6-47`；公共日志并入 `docs/architecture/diagnostics.md:28-45`。映射成立，但「五个一级模块」这一层级表述在现行 docs 中不再作为术语出现。
- **LATE-10**【文档主张→已固化】开库时序（`docs/architecture.md:15-37`、`docs/storage-design.md:44-62`：前端查询 → POST 打开 → 并发共享 → 失败可见）固化为 `docs/domains/storage.md:17`、`docs/architecture/overview.md:25`、`docs/api/http/contracts.md` 的存储段。
- **LATE-11**【文档主张→未固化/被实现否决】数据目录目标布局 `docs/storage-design.md:20-36` 与 `docs/product/场景/AstroPhoto 数据目录 生命周期.md:9-35,46-67` 都写单一 `config/config.json`（含 `preview.longest_edge`）。【代码实际】`config/manifest.json` + `config/settings.json` + `config/roots.json` + `config/root-link.json`（`docs/domains/storage.md:101,117`；`astrophoto/storage/config.py:78-92`）。现行 docs 内部即自相矛盾（产品场景页 vs 存储领域页），见 LATE-24。
- **LATE-12**【文档主张→已固化】日志设计（`docs/logging-design.md:15-77`：进程内写入 + QueueHandler、JSON Lines、`trace_id/call_id/request_id/operation_id`、5 MiB/100 MiB/7 天、队列满诊断）固化为 `docs/architecture/diagnostics.md:28-45,47-53`。字段表几乎逐条对应（`logging-design.md:35-42` ↔ `diagnostics.md:32-41`）。
- **LATE-13**【文档主张→大部分已固化】目标文件树 `docs/repository-structure-plan.md:17-129` 基本落地：`astrophoto/{app,api,core,database,host,assets,equipment,storage,system,workflow}`、`host/{extension,bootstrap,bundles,events,canvas_bridge,queue,workflow_files,native_dialog}.py`、`workflow/{canvas,execution,preview}`、`system/{status,operations,runlog}` 全部存在（目录实测）。**两处已被后续取代**：① `repository-structure-plan.md:46,90` 的 `storage/{cache,node_results,migration}.py` 之外还计划 `storage/lifecycle.py` —— 已落地，无冲突；② `repository-structure-plan.md:144-153` 的 MCP 目标树（`clients/` + `runtime/{middleware}.py` + `skills/`）被 `2026-12-05-03-library-integration` 的 R6 取代为 `api/ + operations/ + protocol/`（见 LATE-22）。
- **LATE-14**【文档主张→未固化】`docs/tech-stack.md:20,28,36` 计划「OpenAPI 3.1 离线生成 + `openapi-typescript` 生成前端类型」与「Python 静态检查选用 mypy 并纳入构建」。现状：CI 无 mypy（`.github/workflows/ci.yml:20-55` 仅 pnpm/pytest），仓库无 OpenAPI 产物（`docs/api/inventory.json` 是自有格式），`pyproject.toml:67` 只留 mypy 配置段。→ 该技术选型从未实施，也未在现行 docs 里撤销；【推断】属被静默放弃的方案。
- **LATE-14b**【文档主张】首轮验收故事（`docs/first-acceptance-story.md:7-111`，含 `:101-111` 的「现行实现与待接通内容」表）在现行 docs 只压缩为 `docs/product/requirements.md:59` 一句跨模块验收。其中「AutoStretch 结果 → 结果入库」接线已在代码中完成（`astrophoto/workflow/results.py`、`nodes/collect_result.py`、`docs/domains/siril.md:66`），而归档表的「待接通」描述已过时。
- **LATE-14c**【文档主张】`REVIEW.md:52` 记录一项**未修复** P2：`frontend/src/host/runFileNode.ts:42` 的「开始复制」按裸节点 ID 查找子图目标。【代码实际】现 `frontend/src/host/runFileNode.ts:38-55` 改为 `host.rootGraph` 快照 + `getInputNode(index)` 解析上游，不再按裸 ID 查表；是否等于修复待核实。

### 2.4 LATE-15 ～ 19：数据目录整体优化（2026-12-05-01，含 docs/3 篇）

- **LATE-15**【用户已确认】R2 首次创建与恢复（异步开库、并发共享、每 30 秒重试、缺失数据库不建空库、可选原数据库恢复、通知持久）（`PRD.md:50-54`）→ 契约细节 `docs/first-initialization-api-design.md:19-37`（状态 `not_open/opening/waiting_retry/waiting_user/ready/closing/closed` + 5 个 step）与 API `:72-94`。
  【代码实际】`POST /storage/open`、`POST /storage/recovery/database`、`POST /storage/notices/acknowledge`、`GET /storage/lifecycle` 均存在（`astrophoto/storage/routes.py:158-169`）。但**状态枚举名只存在于机器清单**：`grep -rln waiting_retry docs/` 只命中 `docs/api/inventory.json`；`docs/domains/storage.md:17` 用「初始化中/就绪/等待用户处理」等自然语言描述。→ 契约「已实现」，但人读文档未固化精确状态/步骤表。
- **LATE-16**【用户已确认】R3 界面内数据目录搬迁（`PRD.md:16-27`）→ 已实现：`astrophoto/storage/routes.py:133,205-207`（preflight + move）、`docs/domains/storage.md:126`、`docs/api/http/contracts.md:42-43`。且**明确否决了更早的产品方向**：见 LATE-24 的矛盾。
- **LATE-17**【用户已确认】R4 素材存储位置转移（`PRD.md:29-34`，明确「退役整个位置」与「选择部分素材转移」暂不同步）与 R5 数据重置（`PRD.md:36-42`）。R5 已固化 `docs/domains/storage.md:145-151`；R4 只部分固化——`docs/domains/storage.md:54,90-99` 描述的是「删除位置时整体迁移+部分迁移预检」，与 `PRD.md:33` 的「部分素材转移另立范围」不是同一件事，PRD 的待确认项在现行 docs 中未标记为未决。
- **LATE-18**【文档主张】`docs/current-implementation.md:51-58` 的四条「现状 vs 产品文档」差异表，后续走向不一：
  | 议题 | 该表结论 | 现状态 |
  | --- | --- | --- |
  | 数据目录地址固定 vs `ASTROPHOTO_HOME` | 差异 | 仍在（`docs/domains/storage.md:101`、`docs/architecture/overview.md:25`），已作为现行契约描述，未消解 |
  | 合并 `config/config.json` vs manifest/settings | 差异 | 未变，代码仍是拆分文件；产品场景页仍写 `config.json`（LATE-24） |
  | 搬迁「暂不提供」vs 已实现 | 差异 | **已被用户决定推翻**（LATE-16），但产品场景页未改 |
  | 打开时机措辞 | 差异 | `docs/domains/storage.md:17` 已统一为「面板发起」 |
- **LATE-19**【文档主张】`REVIEW.md:11-77` 记录 9 项 P1/P2 与后续「Astra Xhigh 独立审查」发现（WAL sidecar、孤立方库、`VACUUM INTO`、通知误报等），全部标记「已修复」。这些结论固化在 `docs/domains/storage.md:143`（恢复保护记录与 sidecar 判定）与 `docs/domains/storage.md:17`（轻量 lifecycle 查询）。剩余**能力边界**只留在归档：硬断电未验证、不遵守锁的外部程序仍可写入、孤立主库无法证明 WAL 齐全（`REVIEW.md:74`、`TEST.md:29,36`）。IRC：`docs/domains/storage.md:143` 末句保留了「不保证阻止不遵守锁的外部程序」，但硬断电边界未记录。

### 2.5 LATE-20 ～ 24：全项目标准化（2026-12-05-01-standardization，UI.md 信息量最大）

- **LATE-20**【用户已确认】R1–R12 全部记录为已确认（`PRD.md:48`、`UI.md:3`）。固化情况：

  | 归档条目 | 现行 docs 承载 | 状态 |
  | --- | --- | --- |
  | R1 错误码表 + 节点短消息（`PRD.md:7-10`、`DEV.md:66`、`NODE-ERRORS.md:15-19`） | `docs/architecture/diagnostics.md:5-26`、`docs/development/standardization.md:21-27` | 已固化 |
  | R2 quiet 路由/白名单/诊断导出（`DEV.md:67`、`UI.md:120-142`） | `diagnostics.md:28-53` | 已固化 |
  | R3 任务面板（`UI.md:5-37`） | `docs/architecture/frontend.md:15`（一段）、`docs/domains/storage.md:61-69` | 部分固化（面板交互细节只在 UI.md） |
  | R4 30/90 天与精简条件（`DEV.md:68`） | `docs/domains/storage.md:71-75` | 已固化 |
  | R5 双语/IEC（`DEV.md:72`） | `docs/development/standardization.md:29-34` | 已固化 |
  | R6 版本三态（`DEV.md:69`） | `diagnostics.md:55-59` | 已固化，**但数值过时**见 LATE-21 |
  | R7 预览取消（`UI.md:163-173`） | `docs/domains/siril.md:126` | 已固化 |
  | R8 provenance（`DEV.md:71`） | `docs/domains/siril.md:68` | 已固化 |
  | R9 同盘排队 / R10 去 16 上限（`DEV.md:140-144`） | `docs/domains/storage.md:25,27` | 已固化 |
  | R11 移除来源节点重复文件列表（`DEV.md:146`） | `docs/domains/workflow.md:16` | 已固化 |
  | R12 公共预览控制（`PRD.md:69-72`、`DEV.md:149-150`） | `docs/domains/workflow.md:10`、`docs/domains/siril.md:106-108` | 部分且互相矛盾（LATE-08） |
- **LATE-21**【文档主张】同一 Feature 内版本支持范围有两个值：`UI.md:155-157` 写 `ComfyUI >=0.46.0,<0.47.0`、`Frontend >=1.59.1,<1.60.0`；`DEV.md:86` 写「支持范围收紧为实际验证的 `=0.46.0` / `=1.59.6`」。【代码实际】`astrophoto/host/compatibility.py:9-10` 是 `((0,46,0),(0,46,1))`、`((1,59,6),(1,59,7))`，即只接受单一版本；`docs/architecture/diagnostics.md:59` 与代码一致。→ UI.md 的区间值已被 DEV 与代码取代，归档内部就不自洽。
- **LATE-22**【文档主张→未固化】`NODE-ERRORS.md:5-13` 的宿主能力核查结论（ComfyUI 0.46.0 + Frontend 1.59.6 的公开 API **无法**向宿主错误面板注入扩展详情入口；`execution_error` 字段集；原生 V3 节点 `exception_message` 可能是裸码）是现行实现（`frontend/src/features/nodes/errors/`、`docs/development/standardization.md:17`）的**唯一技术依据**，但现行 docs 只引用「Feature UI.md 流程」（`standardization.md:17`），没有一条现行页记录「宿主无错误面板扩展点，所以选择节点内 DOM Widget」这个决定性约束。归档后该结论将失去权威落点。
- **LATE-23**【文档主张】`PI-REVIEW.md:3` 明确：原始 34 项 P1/P2/P3 与 20 项集成失败的具体清单**只存在于仓库外的 Pi 会话**，仓库只有摘要；P2-5（`master_type` 缺省）「仍缺可复现证据」（`PI-REVIEW.md:8`）。【代码实际】`docs/domains/assets.md:45` 已把 `master_type: unknown` 写成契约。→ 行为已固化，证据链缺口仍存。
- **LATE-24**【文档主张（冲突）】数据目录搬迁在四处口径不一，**这是本轮最强的「用户决定只活在归档里」案例**：
  - 【用户已确认】界面内搬迁 + 素材位置转移（`2026-12-05-01-data-directory-optimization/PRD.md:16-34`）；
  - 【代码实际】`POST /storage/data-root/preflight|move` 已实现（`astrophoto/storage/routes.py:205-207`）；
  - 【文档主张】`docs/domains/storage.md:126` 与 `docs/api/http/contracts.md:42-43` 已按用户决定描述；
  - 【文档主张（旧）】`docs/product/场景/AstroPhoto 数据目录 生命周期.md:186` 仍写「**暂不提供**整个数据目录或素材存储目录的搬迁功能」，`:12,64` 仍写 `config/config.json` 与 `preview.longest_edge`。
  → 产品场景页（L0 场景文档）落后于领域页与代码，属「未同步」而非「已否决」。

### 2.6 LATE-25 ～ 27：MCP 生命周期（2026-12-05-02）

- **LATE-25**【用户已确认】一组决定性变更（`PRD.md:22-36`）：MCP 作为 Extension 内置组件、共用宿主 Python、**不再单独发布 MCP 包**、**客户端不再启动 stdio 进程**、固定本机端口、单实例绑定、`connect(role)` 可选、多连接、未知 Agent、面板状态点与可操作悬停详情、面板可重试。
  【代码实际】全部落地：`astrophoto/host/mcp_runtime.py:18`（8765）、`mcp/src/astrophoto_mcp/`（无 stdio 入口）、`frontend/src/features/sidebar/McpIndicator.tsx`、`frontend/src/shared/useStatusPopover.ts`。
  【已固化】`docs/integrations/mcp.md:7-29`（含 `:29` 明确「独立 stdio 启动入口和跨实例目标发现实现已移除」）、`docs/architecture/diagram.md:14`、`docs/development/publishing.md:3,18,22,30`。
- **LATE-26**【文档主张（冲突）】同一决定在现行 L0 文档里仍是「目标」：`docs/product/requirements.md:46`「现有**双包**发行与目标的差异及实现方案待本 Feature 完成」、`:48`、`:60`「现有双包发布流程尚待按此目标调整」、`:76`（P0「双包发行检查」）；`docs/README.md:16`、`docs/development/testing.md:3,11`（「双包边界」「双包发布」）同。这与 `docs/development/publishing.md:3`（已内置、不单独发布）正面矛盾。→ 需在文档重建中统一为单包。
- **LATE-27**【文档主张】MCP 生命周期产品场景页仍保留「具体端口和地址展示待确定」（`docs/product/场景/AstroPhoto MCP 生命周期.md:20`）、「如何确认宿主身份…待技术设计」（`:27`），而实现已固定 8765 + 随机实例路径 + 身份头（`docs/integrations/mcp.md:9,15`）。属「目标页未回填已实现项」。另有未验证项贯穿归档与现行页：五种客户端兼容、真实 Manager 安装/卸载、真实宿主界面（`TEST.md:10,15,28`、`docs/integrations/mcp.md:27`）。

### 2.7 LATE-28 ～ 30：素材库联调与 MCP 优化（2026-12-05-03，docs/12 篇）

- **LATE-28**【用户已确认】业务规则固化为现行领域文档：
  - 设备技术字段、归档、绑定时快照（`docs/equipment-presets.md:5-10`）→ `docs/domains/equipment.md:1-22`；
  - 相机预设独立表、无名称、温差 1°C、未知只等于未知、默认 Binning 不收录、删相机即删预设、写事务内去重（`docs/equipment-presets.md:12-20`）→ `docs/domains/equipment.md:23-27`；
  - 校准适用类型/比较字段/Bias 状态/同类型替换/批量部分失败（`docs/calibration.md:4-23`）→ `docs/domains/assets.md:33-35`；
  - 批量编辑删除逐项结果（`docs/assets-projects.md:17-22`）→ `docs/domains/assets.md:37`；
  - 文件名仅作辅助、不读写 FITS 元数据（`docs/assets-projects.md:10-11`、`docs/inventory-fits-import.md:3`「用户已撤销」）→ `docs/domains/assets.md:13`；
  - 项目引用与文件保留（`docs/assets-projects.md:27-31`）→ `docs/domains/assets.md:31,33`。
  【代码实际】预设收录存在：`astrophoto/assets/catalog/service.py:181,292`（`collect_capture_preset`）。
- **LATE-29**【文档主张（冲突）】`docs/product/场景/素材设备预设与项目.md` 未随实现更新，且保留一个**从未实现、也未见否决记录**的目标概念：
  - `:5`「拍摄预设及设备、预设构成的组合属于本次提出的目标，尚需确认具体规则」；
  - `:12`「拍摄预设…具体字段和适用规则待确认」；
  - `:71`「当前**未发现**独立的预设记录、预设页面或 MCP 预设工具」；
  - `:13,53,61,69,73-88` 整节「拍摄组合」（设备组合 + 预设命名组合）——代码中无对应实现（`grep 拍摄组合` 仅命中该产品页与归档），现行 docs 其他页也无。用户是否已否决该概念，无记录【待核实】。
- **LATE-30**【文档主张→已固化】R6 MCP 内部分层（`PRD.md:22-23`、`DEV.md:15-31`：`tools → operations → api → protocol`，`runtime` 为叶子；`clients/` 删除、`disclosure.py`→`discovery.py`、`tools/schemas/`）→ `docs/architecture/ownership.md:22` 与 `mcp/src/astrophoto_mcp/` 实际目录一致；边界门禁固化为 `tests/packaging/test_mcp_boundary.py`（`docs/development/standardization.md:130`）。`docs/api/mcp/*` 已按新结构重生成（73 工具）。

### 2.8 LATE-31：模块化节点接口（2026-12-05-04）

- **LATE-31**【用户已确认】公共声明（`astrophoto/workflow/node_definition.py`）+ 各模块显式列表（`nodes/registry.py`）+ 全部 Siril 节点迁移、删除旧过渡适配（`PRD.md:20-24,28-34`）→ 固化 `docs/development/node-interface.md:3-11`、`docs/domains/workflow.md:10`。**两处未完成/矛盾**：
  1. 【文档主张 vs 代码实际】`PRD.md:33` 要求「完成后删除 `extension/siril/node_definition.py` 的旧记录类型与 `_registered_declaration` 过渡适配」，但该文件仍存在（19 行，`extension/siril/node_definition.py:7-19`），仍被 `extension/siril/registry.py:5` 导入，且被发行清单固定（`tests/packaging/test_contents.py:117`）。属双轨残留，现行 docs 未记录。
  2. 预览设置语义冲突见 LATE-08（PRD `:24`「仅当前会话有效，不写入工作流」vs 代码持久化）。
- **DESIGN.md** 自我声明为草案（`DESIGN.md:3`），且 `DEV.md:28` 明确「不代表本轮确认方案」→ 归档内已被取代，不得作为现行设计参考。

### 2.9 LATE-32：后端架构重构（2026-12-05-05）

- **LATE-32**【文档主张→已固化】`app.py` 唯一组合根、`storage` 不依赖业务域、作业状态归存储、工作区不可用码表统一、设置单一 Pydantic 模型、包公开面（`DEV.md:16-27,103-113`）→ `docs/architecture/ownership.md:12-13`、`docs/domains/storage.md:29`（不按错误码前缀推断）、`astrophoto/storage/workspace_state.py`、`astrophoto/storage/config.py:78-92`。素材时间戳（`PRD.md:21-28`）→ `docs/domains/assets.md:23-29`、`docs/api/http/routes.md:324`。
- **LATE-32b**【历史决策→未完成且无落点】`DEV.md:7,114` 明确「阶段 4 路由声明收敛」「阶段 5 持久化计划模型」**待开发**。【代码实际】`astrophoto/api/contract.py:89-113` 仍是 `raw/native/typed/quiet/single_query_values/...` 多开关（16 项），未见 Pydantic 计划模型（`storage/operations.py`、`storage/migration.py` 无 `BaseModel` 计划类）。现行 docs 既不描述这 16 个开关，也不记录该未完成项；归档后成为无家可归的技术债。

### 2.10 LATE-33 ～ 34：前端架构与宿主边界（2026-12-05-06）

- **LATE-33**【用户已确认】R1–R8 体验决定（开库失败一次通知、就绪低频检查、`waiting_user` 低频、页面隐藏暂停轮询、通知标题+描述、宿主 Lucide 图标、设计系统控件、失败附近恢复入口）（`PRD.md:11-58`）→ 固化为 `docs/architecture/frontend.md:9-15`（状态边界、通知矩阵、任务面板、可见性）与 `docs/domains/storage.md:17`（轮询节奏与暂停）。目录归属（`DEV.md:24-56`）与 `frontend/src/` 实际一致（`features/{assets,equipment,nodes,storage,tasks,sidebar,diagnostics}`、`host/`、`shared/`）。
  归档的「暂缓」清单（`DEV.md:69-73`：`StatusPopover`、统一 DOM widget 挂载、`vendor` searchable 分支）部分已被后续完成（`frontend/src/shared/useStatusPopover.ts`、`frontend/src/host/mountWidget.ts`、`domWidgetMounts.ts`），无现行记录说明这批何时落地【推断：MCP 生命周期/标准化批次】。
- **LATE-34**【文档主张（残留）】「绘图」示例节点/前端已被整体移除：`nodes/` 仅有 `collect_result.py`、`registry.py`、`scientific.py`，`frontend/src/` 无任何 Drawing 文件，`grep DrawingApp` 全仓无命中。但 `docs/development/setup-and-testing.md:11` 仍写「`__init__.py`、`nodes/`：V3 扩展入口，**绘图板**与科学数据节点」。归档（`repository-structure-plan.md:81`、前端 Feature）中的 drawing 目标树也已过时。
- **LATE-34b**【测试覆盖】前端 Feature 的验证是「模拟宿主 + 用户预览未执行」（`TEST.md:41,61`、`REVIEW.md:3`「自审，非独立审查」），与 MCP/数据目录/标准化同样以「真实界面待用户确认」收尾。归档后这批**未验收**状态没有任何现行页承接。

## 3. 归档设计文档 → 现行 docs 映射表（单列）

状态码：**固化**＝结论已进入现行权威页；**部分**＝有页但缺关键内容；**未固化**＝现行 docs 无承载；**被取代**＝后续用户决定或实现否决。

| # | 归档文件（行） | 结论 | 现行承载 | 状态 |
| --- | --- | --- | --- | --- |
| M-01 | `2026-12-01-01/PRD.md:5,11-13`；`DEV.md:16-20` | 路由随能力、注册/校验/分派集中；模块分工 | `docs/architecture/ownership.md:26-30`；`docs/api/http/README.md:5-27` | 固化 |
| M-02 | `2026-12-01-01/DEV.md:20,42` | 由实际声明生成 API 清单与参考页 | `docs/development/testing.md:28-36`；`docs/api/http/routes.md:1-6`；`scripts/api_inventory.py` | 固化 |
| M-03 | `2026-12-01-01/assets/http-behavior.md:13-75` | 61 条「路由→业务断言→测试节点」对照 | 无等价页 | 未固化 |
| M-04 | `2026-12-01-01/TEST.md:19,35,47,53` | Copy 子帧预检移除缺口、Skill 参考失效 | 无 | 未固化 |
| M-05 | `2026-12-01-02/PRD.md:7-12`；`DEV.md:29-33` | 低分辨率预览、跨节点预览、preview/run 双模式 | `docs/product/requirements.md:70`（仅一行待核对） | 部分 |
| M-06 | `2026-12-01-02/DEV.md:39` | 移除环境页 PNG 最长边选项 | 代码已无 `longest_edge`；`docs/product/场景/AstroPhoto 数据目录 生命周期.md:64` 仍列出 | 部分（产品页未同步） |
| M-07 | `2026-12-04-01/docs/module-architecture.md:3-69` | 五模块 + 公共日志 | `docs/architecture/overview.md:5-30`；`diagram.md:6-47`；`diagnostics.md:28-45` | 固化 |
| M-08 | `2026-12-04-01/docs/architecture.md:15-37`；`storage-design.md:44-62` | 前端发起开库时序、并发共享 | `docs/domains/storage.md:17`；`contracts.md` 存储段 | 固化 |
| M-09 | `2026-12-04-01/docs/storage-design.md:20-36,98-105` | `config/config.json`、`GET /storage`、`POST /storage/open`（同步/异步待定） | `docs/api/http/routes.md:158-163`（异步已定）；布局为 manifest/settings（`domains/storage.md:101,117`） | 部分／被实现修正 |
| M-10 | `2026-12-04-01/docs/logging-design.md:15-77` | 结构化日志、关联 ID、轮转保留、故障可见 | `docs/architecture/diagnostics.md:28-45` | 固化 |
| M-11 | `2026-12-04-01/docs/repository-structure-plan.md:17-129` | 后端/节点/前端目标树 | 现行目录实测一致 | 固化 |
| M-12 | `2026-12-04-01/docs/repository-structure-plan.md:144-153` | MCP 目标树（`clients/`、`runtime/middleware.py`） | 被 `ownership.md:22` + `api/operations/protocol` 取代 | 被取代 |
| M-13 | `2026-12-04-01/docs/tech-stack.md:20,28,36` | OpenAPI 3.1 + openapi-typescript + mypy 纳入构建 | 无（CI 无 mypy、无 OpenAPI 产物） | 未固化 |
| M-14 | `2026-12-04-01/docs/first-acceptance-story.md:7-111` | 单张 FITS 端到端故事与待接通 | `docs/product/requirements.md:59`（一句话） | 部分 |
| M-15 | `2026-12-04-01/docs/requirements.md:7-11` | R1–R5 方向与验收 | 分散于 ownership/storage/api 各页 | 固化 |
| M-16 | `2026-12-04-01/docs/migration-00-coordination.md:9-110` | 子 Agent 分工、端口、C1–C7 契约、合入流程 | 一次性执行记录 | 未固化（应保持 Feature 内） |
| M-17 | `2026-12-04-01/REVIEW.md:52` | 子图「开始复制」P2 | `frontend/src/host/runFileNode.ts:38-55` 已换实现 | 待核实 |
| M-18 | `2026-12-05-01/docs/first-initialization-api-design.md:19-94` | 7 状态 + 5 步骤 + 3 个 API 与错误码 | 代码 `storage/routes.py:158-169`；`domains/storage.md:17`（自然语言） | 部分（枚举只在 `inventory.json`） |
| M-19 | `2026-12-05-01/PRD.md:16-27`；`DEV.md:44-50` | 界面内数据目录搬迁 | `domains/storage.md:126`；`contracts.md:42-43`；`routes.py:205-207` | 固化 |
| M-20 | `2026-12-05-01/PRD.md:29-34` | 素材存储位置转移（整体/部分分开） | `domains/storage.md:54,90-99`（只覆盖删除位置迁移） | 部分 |
| M-21 | `2026-12-05-01/PRD.md:36-42`；`DEV.md:52-62` | 数据重置与自选备份 | `domains/storage.md:145-151` | 固化 |
| M-22 | `2026-12-05-01/REVIEW.md:11-77` | 9 项 P1/P2 修复与 sidecar/WAL 结论 | `domains/storage.md:143`（sidecar/保护记录）；`:17`（轻量查询） | 固化（能力边界未固化） |
| M-23 | `2026-12-05-01-standardization/PRD.md:7-10`；`NODE-ERRORS.md:15-19` | 错误码表、节点短消息 | `diagnostics.md:5-26`；`standardization.md:21-27` | 固化 |
| M-24 | `2026-12-05-01-standardization/UI.md:120-142` | 诊断导出三入口、脱敏、25 MiB | `diagnostics.md:47-53` | 固化 |
| M-25 | `2026-12-05-01-standardization/UI.md:5-37` | 任务面板布局/状态词/清除语义 | `architecture/frontend.md:15`；`domains/storage.md:61-69` | 部分 |
| M-26 | `2026-12-05-01-standardization/UI.md:144-161`；`DEV.md:86` | 版本三态与支持范围（两套数值） | `diagnostics.md:55-59`（=`0.46.0`/`1.59.6`） | 部分（UI.md 数值过时） |
| M-27 | `2026-12-05-01-standardization/UI.md:175-192` | 通知矩阵（4s/8s/常驻/去重） | `architecture/frontend.md:15`；`standardization.md:44-50` | 固化 |
| M-28 | `2026-12-05-01-standardization/UI.md:194-211` | 统一 `errors.<CODE>` 命名空间 | `diagnostics.md:23`；`standardization.md:21-27` | 固化 |
| M-29 | `2026-12-05-01-standardization/NODE-ERRORS.md:5-13,49-52` | 宿主无错误面板扩展点；`execution_error` 字段；裸码 | 仅在 `standardization.md:17` 转述流程，无技术结论页 | 未固化 |
| M-30 | `2026-12-05-01-standardization/DEV.md:140-147` | R9/R10/R11 | `domains/storage.md:25,27`；`domains/workflow.md:16` | 固化 |
| M-31 | `2026-12-05-01-standardization/PRD.md:69-72`；`DEV.md:149-150` | 预览倍率 1/2/4/8、默认 1/2、随节点保存 | `siril.md:106-108`；`workflow.md:10`（漏 1/8、说不保存） | 部分／冲突 |
| M-32 | `2026-12-05-02-mcp-lifecycle/PRD.md:22-36` | 内置 HTTP MCP、8765、单实例、`connect(role)`、未知 Agent、面板状态点 | `integrations/mcp.md:7-29`；`architecture/frontend.md:12-14`；`publishing.md:3` | 固化 |
| M-33 | `2026-12-05-02-mcp-lifecycle/PRD.md:28` | 取消双包发行 | `publishing.md:3,30`（已内置）；`requirements.md:46,48,60,76`／`README.md:16`／`testing.md:3,11` 仍写「双包」 | 固化＋反例未清 |
| M-34 | `2026-12-05-02-mcp-lifecycle/TEST.md:10,15,28` | 五客户端/Manager 安装卸载/界面未验证 | `integrations/mcp.md:27`（保留未验证声明） | 固化 |
| M-35 | `2026-12-05-03-library-integration/docs/equipment-presets.md:5-20` | 设备字段、预设规则（1°C、默认 Binning、去重） | `domains/equipment.md:23-27`；`domains/assets.md:33` | 固化 |
| M-36 | `2026-12-05-03-library-integration/docs/calibration.md:4-23` | 适用类型、比较字段、Bias 状态、替换 | `domains/assets.md:33-35` | 固化 |
| M-37 | `2026-12-05-03-library-integration/docs/assets-projects.md:7-31` | 文件名辅助、批量、项目引用 | `domains/assets.md:9-45` | 固化 |
| M-38 | `2026-12-05-03-library-integration/docs/mcp-integration.md:4-7`；`DEV.md:15-45` | 三端职责、MCP 分层 | `ownership.md:22`；`standardization.md:130` | 固化 |
| M-39 | `2026-12-05-03-library-integration/docs/{inventory-*,seven-step-*,staged-recommendation,three-tier-design,full-implementation-plan}.md` | 一次性盘点与分阶段规划 | 不承载（正确） | — |
| M-40 | `2026-12-05-03-library-integration/docs/frontend-design.md:5-23` | 素材/设备/预设界面方案 | `docs/architecture/frontend.md` 组件表（部分） | 部分 |
| M-41 | `2026-12-05-04-modular-node-interface/PRD.md:20-34`；`DEV.md:42-50` | 公共 NodeDefinition + 显式注册 + 两试点 | `development/node-interface.md:3-11`；`domains/workflow.md:10` | 固化 |
| M-42 | `2026-12-05-04-modular-node-interface/PRD.md:33` | 删除 `extension/siril/node_definition.py` 旧适配 | 文件仍在（`:7-19`），`registry.py:5` 仍用 | 未完成 |
| M-43 | `2026-12-05-04-modular-node-interface/DESIGN.md:3`；`DEV.md:28` | 能力适配器草案 | 自我声明被取代 | 被取代 |
| M-44 | `2026-12-05-05-backend-architecture/DEV.md:105-113` | app.py 组合根、码表、设置模型、时间戳、Siril 包内导入 | `ownership.md:12-13`；`domains/assets.md:23-29`；`domains/storage.md:29` | 固化 |
| M-45 | `2026-12-05-05-backend-architecture/DEV.md:7,114` | 阶段 4 路由声明收敛、阶段 5 计划模型 | 无（代码仍多开关 `contract.py:89-113`） | 未完成／未固化 |
| M-46 | `2026-12-05-06-frontend-architecture/PRD.md:11-58` | R1–R8 体验决定 | `architecture/frontend.md:9-15`；`domains/storage.md:17` | 固化 |
| M-47 | `2026-12-05-06-frontend-architecture/DEV.md:24-56` | 目录与状态归属、无 Pinia | 代码一致；`frontend.md` 组件表 | 固化 |
| M-48 | `2026-12-05-06-frontend-architecture/DEV.md:69-73` | 暂缓：StatusPopover／统一 widget 挂载 | 后续已实现（`shared/useStatusPopover.ts`、`host/mountWidget.ts`） | 已被后续超越 |

## 4. 归档设计与现行代码不一致清单（双方路径行号）

| # | 归档主张 | 代码实际 | 判定 |
| --- | --- | --- | --- |
| D-01 | 预览设置「仅当前会话有效，不写入工作流」（`2026-12-05-04/PRD.md:24`；`docs/domains/workflow.md:10`） | 写入 `node.properties.astrophoto_preview_factor`（`extension/siril/frontend/previewFactor.ts:6,27-29`），并在 `onConfigure` 回读（`:19-24`） | 归档/docs 落后；标准化 R12「随工作流保存」（`2026-12-05-01-standardization/PRD.md:70`）与代码一致 |
| D-02 | 预览倍率 1/1、1/2、1/4、1/8（`PRD.md:70`）；`workflow.md:10` 写 1、1/2、1/4、1/8 | 类型为 `1|2|4|8`，UI 文案见 `frontend/src/i18n/locales/*/sidebar.json`（含 1/16 词条但代码无该档位，待核实是否残留键） | 档位集合需以代码/词条实测为准 |
| D-03 | 「缩小处理」适用于所有图像预览节点（`docs/product/extension/overview.md:33`） | 仅 AutoStretch/Asinh 按所选尺寸处理 float32（`siril.md:108` 自述；`extension/siril/previews.py` 是唯一实现点，`2026-12-05-01-standardization/DEV.md:150` 明确其他节点仅缩放显示） | docs 自相矛盾 |
| D-04 | 版本范围 `>=0.46.0,<0.47.0` / `>=1.59.1,<1.60.0`（`UI.md:155-157`） | `compatibility.py:9-10` 仅单一版本 | 归档内已被 `DEV.md:86` 与代码取代 |
| D-05 | 数据目录单一 `config/config.json`（`storage-design.md:20-36`；产品场景页 `:12,46-67`） | `manifest.json`/`settings.json`/`roots.json`/`root-link.json`（`domains/storage.md:101,117`；`storage/config.py:78-92`） | 产品页未同步 |
| D-06 | 「暂不提供整库或素材目录搬迁」（产品场景页 `:186`） | `POST /storage/data-root/preflight|move`（`storage/routes.py:205-207`） | 用户决定在归档，产品页未同步 |
| D-07 | MCP 双包发行（`requirements.md:46,48,60,76`；`README.md:16`；`testing.md:3,11`） | 单包内置（`publishing.md:3`；`mcp/src` 随扩展打包；`astrophoto/host/mcp_runtime.py:18`） | docs 内部矛盾 |
| D-08 | 预设「尚未发现实现」（`docs/product/场景/素材设备预设与项目.md:71`） | `astrophoto/assets/catalog/service.py:181,292`；`domains/equipment.md:23-27` | 产品页落后 |
| D-09 | 「拍摄组合」为用户目标待确认（产品页 `:73-88`） | 无实现、无现行 docs、无否决记录 | 待核实（悬空概念） |
| D-10 | 删除 `extension/siril/node_definition.py`（`PRD.md:33`） | 文件在（19 行），被 `registry.py:5` 使用并列入发行清单 `tests/packaging/test_contents.py:117` | 未完成 |
| D-11 | 路由声明收敛/计划模型（`backend-architecture/DEV.md:114`） | `api/contract.py:89-113` 仍 16 开关；无计划 Pydantic 模型 | 未完成 |
| D-12 | `nodes/` 含绘图板（`docs/development/setup-and-testing.md:11`；归档目标树 `repository-structure-plan.md:81`） | `nodes/` 仅 3 文件；全仓无 Drawing 实现 | 文档残留 |
| D-13 | 「不支持引用导入」（`docs/product/requirements.md:53`） | `docs/domains/storage.md:81` 描述引用导入与宿主路径引用 | 现行 docs 内部矛盾（超出本次 10 Feature 范围，附带记录） |

## 5. 方案先后与取代关系（时间线，LATE 组）

1. **2026-12-01-01 素材/设备 HTTP 分层**：横向重构，确立「业务接口随能力、公共治理集中」，产生 61 条带契约的业务路由。（`PRD.md:5`）
2. **2026-12-01-02 预览优化**：只有需求与比例讨论，未实施即被搁置（`DEV.md:6`）。其中「移除 PNG 最长边选项」与「编辑器档位」后来由标准化 R12 与节点接口批次以另一种形态落地（LATE-07）。
3. **2026-12-04-01 架构重设计**：全仓目标架构 + 文件树 + 日志 + 存储设计 + 迁移总控，是**总纲**。它设想的 MCP 内部结构（`clients/`）与单一 `config.json` 后来被否决或未采用。
4. **2026-12-05-01 数据目录优化 / 2026-12-05-02 MCP 生命周期**：并行两个「生命周期」Feature，都建立在架构重设计之上；数据目录把「打开」做成前端发起 + 异步状态机，MCP 把「进程模型」从独立 stdio 包改成宿主内置 HTTP 服务 —— **这两条是架构重设计之后最大的方向翻转**，并直接否决了 `repository-structure-plan.md:144-153` 的 MCP 树与双包发行。
5. **2026-12-05-03 素材库联调与 MCP 优化**：业务面补齐（预设/校准/批量/项目）+ **MCP 二次重构**（`tools→operations→api→protocol`，删 `clients/`）。这是取代架构重设计 MCP 目录方案的直接文件（`DEV.md:15-45`）。
6. **2026-12-05-04 模块化节点接口**：把节点声明统一到 `workflow/node_definition.py`，出版本 Feature 的 `DESIGN.md` 被自身 `DEV.md:28` 废弃。
7. **2026-12-05-05 后端架构重构 / 2026-12-05-06 前端架构重构**：同一天的「按层收口」。后端加 `app.py` 组合根、砍 storage→业务依赖；前端把生命周期 state 从 Sidebar 提到 `useStorageLifecycle`，并落地数据目录搬迁界面。两者都**晚于**数据目录 Feature，故它们记录「搬迁由 01 Feature 实施，本文只提供基础」。
8. **2026-12-05-01 标准化**（同日、编号早但收尾最晚，`DEV.md:81-138` 有 2026-12-06 记录）：横向把错误/日志/通知/任务历史/双语/诊断/节点错误详情统一，产出现行 `docs/architecture/diagnostics.md` 与 `docs/development/standardization.md`。

取代链（明确）：
`repository-structure-plan.md:144-153`（MCP `clients/`） → `2026-12-05-03/DEV.md:104-105`（`api/`+`operations/`）；
`2026-12-05-04/DESIGN.md` → `2026-12-05-04/DEV.md:28`（PRD + 计划为准）；
`UI.md:155-157` 版本区间 → `DEV.md:86` → 代码 `compatibility.py:9-10`；
产品场景页 `:186`「暂不提供搬迁」 → `2026-12-05-01/PRD.md:16-34` 用户确认（但产品页未改）；
`architecture-redesign/storage-design.md:20-36` 单一 config → 实现未采用（`domains/storage.md:117`）。

## 6. 待核实（本轮只读无法定论）

1. `frontend/src/i18n/locales/*/sidebar.json` 中的 `1/16` 预览词条是否为无用残留（代码 `PreviewFactor` 只有 1/2/4/8）。
2. `frontend/src/host/runFileNode.ts` 是否真的修好了 `2026-12-04-01/REVIEW.md:52` 的子图 P2（代码已改结构，但没有对应回归证据）。
3. `2026-12-05-03` 「拍摄组合」概念是否已被用户否决（无记录）；若仍有效，它是唯一没有实现也没有现行 docs 位置的已确认方向。
4. 数据目录搬迁 / 素材位置转移的产品场景页是由谁、何时同步（当前明显滞后）。
5. `docs/development/setup-and-testing.md:11` 的「绘图板」是残留还是待恢复能力。
6. 预览倍率究竟「随节点保存」还是「跟随会话」：代码=保存，`workflow.md:10`=会话，`PRD.md:24`（节点接口）=会话，R12=保存。需一次明确裁定。
7. `docs/product/requirements.md:53`「不支持引用导入」与 `docs/domains/storage.md:81-88` 引用导入描述的矛盾来源。

## 7. 归档/清理建议（仅建议，未执行）

- 需要**回写现行 docs**（否则用户决定只活在归档里）：D-06（搬迁）、D-07（双包措辞 6 处）、D-08/D-09（预设与拍摄组合）、D-05（config.json 目标布局）、D-12（绘图板）、D-03/D-01/D-02（预览倍率三处口径）、M-18（生命周期状态/步骤枚举）。
- 需要**新建现行承载**：M-03（路由→测试节点对照，可并入 `docs/development/testing.md`）、M-29（宿主错误面板无扩展点这一硬约束，建议并入 `docs/architecture/diagnostics.md` 或 `docs/architecture/frontend.md`）。
- 建议保留为一次性证据、不进 docs：M-16（迁移总控）、M-39（盘点/七步规划）、各 TEST.md 数字。
- 建议作为未完成项显式登记（否则随归档消失）：M-42（`extension/siril/node_definition.py` 双轨）、M-45（路由声明收敛/计划模型）、M-04（Copy 子帧移除、Skill 参考失效）、LATE-34b（真实宿主界面未验收）。

## 8. 残余风险

1. 本报告未运行任何测试；所有「已实现」判断来自源码静态阅读与目录/manifest 实测，不代表行为正确。
2. `docs/api/inventory.json` 的 149/73 是快照数字，工作树有他人未提交改动，重生成后可能变化。
3. 归档 TEST 中的通过数量（1032、371、386 等）未复跑，仅作历史证据引用。
4. DeepSeek V4.1 Flash（reasoning high）在 5,100 行归档 + 46 篇 docs 的交叉比对中可能存在漏读；已按「不复述未验证细节」原则收敛，重点结论均带行号，便于主 Agent 抽检。
5. 第 6 节 7 项待核实均需一次代码/用户裁定，不能靠文档重建自动消解。

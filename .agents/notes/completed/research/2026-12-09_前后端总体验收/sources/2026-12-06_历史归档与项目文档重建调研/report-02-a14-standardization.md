# report-02-a14：全项目标准化（2026-12-05-01-standardization）只读调查与归档判定

## 0. 报告头

| 项 | 值 |
| --- | --- |
| 任务 | 第二轮（phase-02）子报告：`2026-12-05-01-standardization` 逐文件归档判定 |
| 报告路径 | `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-02-a14-standardization.md`（运行时实际落盘路径见本轮 artifacts，主 Agent 负责并入） |
| 日期 | 2026-12-06 |
| Git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（`Sun Dec 6 18:37:40 2026 -0600`，`Update AstroPhoto workspace`） |
| 实际模型 | **不是 DeepSeek V4.1 High**。本子 Agent 运行在 Pi 子 Agent 运行环境，无法从环境读取确定的模型标识；主 Agent 第一轮披露为 `opencode-go/deepseek-v4.1-flash` + `high`。本报告按「同族 flash 档、非 DeepSeek V4.1 High」披露，确切 id 由主 Agent 核实。 |
| 本轮边界 | 只读调查 + 仅写本报告文件；未写归档 log.md（未判定 D，见 §5） |
| 实际写入文件 | 仅本报告 1 个文件（`a14-standardization.md`）。未创建 `.agents/features/archive/completed/refactor/2026-12-05_标准化与错误契约/`，未修改 `docs/`、代码、测试、其他归档、其他 Feature。 |

### 工作树已有改动（**不归因本轮**，进入本任务前即存在）

```text
 D .agents/features/2026-12-05-01-standardization/DEV.md
 D .agents/features/2026-12-05-01-standardization/NODE-ERRORS.md
 D .agents/features/2026-12-05-01-standardization/PI-REVIEW.md
 D .agents/features/2026-12-05-01-standardization/PRD.md
 D .agents/features/2026-12-05-01-standardization/TEST.md
 D .agents/features/2026-12-05-01-standardization/UI.md
?? .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/
?? .agents/features/archive/2026-12-05-01-standardization/
?? .agents/features/archive/completed/
?? .agents/skills/feature-lifespan/
```

即：6 个源文件在 HEAD 中仍被跟踪，工作树已删除；内容已复制到未跟踪目录 `.agents/features/archive/2026-12-05-01-standardization/`（另一 Agent 的搬迁工作）。本轮**未改动**这两处任何文件。

### 关于「未跟踪文件不可依赖 Git 恢复」的核实结论（修正任务前提）

逐文件比对 HEAD blob 与 archive 副本（`git show HEAD:<旧路径>` vs `git hash-object <新路径>`）：

| 文件 | 原始字节 | 归一化 CRLF 后 | 说明 |
| --- | --- | --- | --- |
| `DEV.md` | 不同 | **相同**（`dc2d2d19`） | archive 副本为 CRLF，共 151 行含 CR |
| `NODE-ERRORS.md` | 相同（`477da8f2`） | 相同 | — |
| `PI-REVIEW.md` | 不同 | **相同**（`ac2567ab`） | CRLF，16 行 |
| `PRD.md` | 不同 | **相同**（`67530cfd`） | CRLF，72 行 |
| `TEST.md` | 不同 | **相同**（`6b83bd68`） | CRLF，92 行 |
| `UI.md` | 不同 | **相同**（`3af31490`） | CRLF，225 行 |

结论：archive 副本本身未跟踪，但**内容可从 HEAD 恢复**（`git show HEAD:.agents/features/2026-12-05-01-standardization/<file>`，或 `git checkout -- <旧路径>`）。差异仅为行尾。风险仍在：一旦“删除旧路径”被提交，HEAD 恢复路径消失，只剩 reflog/不可依赖的本地副本。**本轮不做任何删除**，因此该风险未被触发。

---

## 1. 覆盖清单

### 1.1 源文件（**6/6 全文逐行阅读**，607 行）

| 文件 | 行数 | 读取范围 |
| --- | ---: | --- |
| `.agents/features/archive/2026-12-05-01-standardization/PRD.md` | 72 | 全文 + 标题行号 |
| `.agents/features/archive/2026-12-05-01-standardization/DEV.md` | 151 | 全文 + 标题行号 |
| `.agents/features/archive/2026-12-05-01-standardization/UI.md` | 225 | 全文 + 标题行号 |
| `.agents/features/archive/2026-12-05-01-standardization/TEST.md` | 92 | 全文 + 标题行号 |
| `.agents/features/archive/2026-12-05-01-standardization/NODE-ERRORS.md` | 51 | 全文 + 行号 |
| `.agents/features/archive/2026-12-05-01-standardization/PI-REVIEW.md` | 16 | 全文 |

### 1.2 代码核对（静态阅读，未运行）

| 路径 | 行 | 用途 |
| --- | --- | --- |
| `astrophoto/core/error_catalog.py` | 1-127（全文） | 错误码表、类别→HTTP/级别、`spec_for` 兜底 |
| `astrophoto/core/errors.py` | 1-12（全文） | `StorageError` 实际字段 |
| `astrophoto/system/diagnostics.py` | 1-60 | 脱敏表、25 MiB、路径正则 |
| `astrophoto/system/routes.py` | 1, 14, 25-51, 59 | `POST /diagnostics/export` 注册与错误映射 |
| `astrophoto/host/compatibility.py` | 1-90 | 支持范围常量、四态、Siril 分支 |
| `astrophoto/api/contract.py` | 113 | `RouteSpec.quiet` |
| `astrophoto/storage/history.py` | 18-19 | 30/90 天常量 |
| `astrophoto/workflow/node_definition.py` | 166 | `AstroPhoto/<CODE>: ` 前缀 |
| `astrophoto/workflow/results.py` | 20, 29 | `provenance` 字段 |
| `extension/siril/cli.py` | 41 | `SIRIL_GUI_ONLY` 抛出点 |
| `extension/siril/previews.py` | 21, 62-68, 173-175, 349, 392, 424-440, 540-588 | 预览取消/`cancel_requested`、`display_factor/linked/auto_stretch` |
| `extension/siril/processing.py` | 395-457 | provenance 写入与 `record_output` |
| `extension/siril/frontend/previewFactor.ts` | 1-30 | `1\|2\|4\|8`、`node.properties.astrophoto_preview_factor`、`onConfigure` 回读 |
| `frontend/src/host/notify.ts` | 1-15 | 4s/8s/∞ 通知时长 |
| `frontend/src/i18n/errorText.ts` | 1-15 | `errors.<CODE>` 解析与 `errors.unknown` 回退 |
| `frontend/src/features/nodes/errors/`（7 文件） | 目录 | `NodeErrorDetails.tsx`/`NodeErrorDialog.tsx`/`register.tsx`/`state.ts`/`types.ts`/`open.ts`/css 存在 |
| `frontend/src/features/tasks/`（`TaskPanel.vue`/`taskState.ts`） | 目录 | 任务面板存在 |
| `frontend/src/features/diagnostics/DiagnosticsDialog.vue` | 65 | `include_raw_output`+`raw_acknowledged` 同发 |
| `frontend/src/features/nodes/preview/sessionSettings.ts` | 3-11 | `DisplayFactor`、默认 2、linked 默认 true |
| `frontend/src/features/sidebar/CompatibilitySection.tsx` | 存在 | 版本提示详情 |
| `tests/backend/test_error_catalog.py` | 1-40 | 字面量码门禁（只取 `ast.Constant`） |
| `tests/packaging/`（8 文件） | 目录 | 翻译/MCP 边界/导航门禁存在 |

### 1.3 文档核对（指定范围 + 直接引用页）

| 路径 | 行 | 用途 |
| --- | --- | --- |
| `docs/architecture/diagnostics.md` | 1-63（全文） | 错误契约/日志/诊断导出/版本三态 |
| `docs/development/standardization.md` | 1-158（全文） | 开发入口、跨边界检查、门禁、完成定义 |
| `docs/architecture/frontend.md` | 1-120（全文） | 任务面板/通知/节点错误/诊断版本边界 |
| `docs/domains/storage.md` | 23, 27, 61, 69, 73 | R3/R4/R9/R10 落点 |
| `docs/domains/siril.md` | 66-68, 104-108, 126 | R7/R8/R12 落点 |
| `docs/domains/workflow.md` | 1-16 | R11/R12 落点（`:10` 冲突点） |
| `docs/api/http/contracts.md` | 24 | 诊断导出契约 |
| `docs/api/http/routes.md` | 160 | 路由清单 |
| `docs/product/system/overview.md` | 81 | 交叉旁证（范围外） |

### 1.4 未执行

- 未运行 `pytest`（含 `tests/backend`、`tests/packaging`、`tests/integration`）、未运行 `pnpm typecheck/lint/test/build`、未运行 `ruff`、未运行 `tests/packaging/test_document_navigation.py` 的链接门禁。
- 未启动 8188 真实宿主、未运行真实 Siril、未连接真实 MCP 客户端、未做真实界面预览。
- 因此本报告所有「已实现/一致」均为**静态阅读结论**，不等于运行通过或用户验收。

---

## 2. 源 → 功能点 → 处置映射

功能点拆分按实际能力，不按文件。D 表示内容层面「已由现行决定+代码+文档覆盖」；目录级整体判定见 §5，**不是 D**。

| # | 功能点 | 源（路径:行） | 现行承载（代码 / docs） | 处置 |
| --- | --- | --- | --- | --- |
| F1 | 稳定错误码 + 类别→HTTP/日志级别 | `PRD.md:7-10`、`DEV.md:16-21`、`DEV.md:65` | `astrophoto/core/error_catalog.py:10-127`；`docs/architecture/diagnostics.md:5-21` | **D**（固化） |
| F2 | 节点短消息（`AstroPhoto/<CODE>: ≤200`）+ 原始输出不入首屏 | `PRD.md:9`、`NODE-ERRORS.md:17-19`、`DEV.md:65` | `astrophoto/workflow/node_definition.py:166`；`docs/architecture/diagnostics.md:24`；`docs/domains/siril.md:104` | **D** |
| F3 | 宿主无错误面板扩展点（决定性技术约束） | `NODE-ERRORS.md:5-13`、`UI.md:223-225`、`DEV.md:88` | `docs/architecture/frontend.md:109`（结论一句）、`:69`（实现）；逐 API 证据与裸码规则**无**现行落点 | **A2**（部分未同步） |
| F4 | `execution_error` 字段集 + 裸码解析规则 | `NODE-ERRORS.md:10,51`、`UI.md:113-114` | `frontend/src/features/nodes/errors/state.ts`（实现）；docs 仅 `frontend.md:69,109` 提 `lastExecutionError`，**无裸码规则** | **A2** |
| F5 | 方案 C（重复 toast）不采用 | `NODE-ERRORS.md:37-39` | `frontend/src/host/notify.ts` + `frontend.md:69,109` | **D**（明确放弃） |
| F6 | 方案 D（求上游加扩展点）不纳入本期 | `NODE-ERRORS.md:41-43` | 无（未来需求） | **D**（明确放弃，附条件） |
| F7 | quiet 高频轮询 + 失败/慢请求记录 | `PRD.md:14`、`DEV.md:24-26` | `astrophoto/api/contract.py:113`；`docs/architecture/diagnostics.md:44` | **D** |
| F8 | 日志白名单字段/关联 ID/7 天 100 MiB | `PRD.md:12-16`、`DEV.md:23` | `docs/architecture/diagnostics.md:28-45`；`docs/development/standardization.md:36-42` | **D** |
| F9 | 诊断导出：三入口、脱敏、raw 二次确认、25 MiB | `PRD.md:14`、`UI.md:120-142`、`DEV.md:87` | `astrophoto/system/diagnostics.py:16-53`、`system/routes.py:25-59`；`DiagnosticsDialog.vue:65`；`docs/architecture/diagnostics.md:47-53`；`contracts.md:24` | **D** |
| F10 | 诊断时间窗（错误 ±5 分钟 / 任务前推 5 分钟 / 默认 30 分钟 / ≤1 天） | `UI.md:115-116`、`DEV.md:87` | `docs/architecture/diagnostics.md:49` | **D** |
| F11 | 任务面板布局/状态词/清除语义/能力门控 | `PRD.md:17-21`、`UI.md:5-38` | `frontend/src/features/tasks/TaskPanel.vue`；`docs/architecture/frontend.md:15`；`docs/domains/storage.md:61,69` | **D**（内容）；界面未验收见 B4 |
| F12 | 通知矩阵 4s/8s/∞ + 去重 + Agent 门控 | `PRD.md:20`、`UI.md:175-192` | `frontend/src/host/notify.ts:9`；`docs/architecture/frontend.md:17`；`docs/development/standardization.md:44-50` | **D** |
| F13 | 任务历史 30/90 天 + 精简排除条件 | `PRD.md:22-26`、`DEV.md:32-36` | `astrophoto/storage/history.py:18-19`；`docs/domains/storage.md:73`；`docs/development/standardization.md:58` | **D** |
| F14 | 双语 + IEC 单位 + `errors.<CODE>` 单一命名空间 | `PRD.md:27-31`、`UI.md:194-211`、`DEV.md:73` | `frontend/src/i18n/errorText.ts:6-10`；`docs/architecture/diagnostics.md:23`；`docs/development/standardization.md:29-34`；`tests/packaging/test_frontend_translation_keys.py`、`test_error_catalog_translations.py` | **D** |
| F15 | 版本三态 + 支持范围 | `PRD.md:32-36`、`UI.md:144-161`、`DEV.md:86` | `astrophoto/host/compatibility.py:9-12,45-87`；`docs/architecture/diagnostics.md:55-59`；`docs/architecture/frontend.md:107`；`CompatibilitySection.tsx` | **D** |
| F16 | UI.md 的区间数值（`>=0.46.0,<0.47.0` / `>=1.59.1,<1.60.0`） | `UI.md:155-157` | 被 `DEV.md:86` 与 `compatibility.py:9-10`、`diagnostics.md:59` 取代 | **D**（归档内已被取代） |
| F17 | Siril 预览取消（`cancel_requested` 非终态） | `PRD.md:37-41`、`UI.md:163-173`、`DEV.md:46` | `extension/siril/previews.py:424-440`；`docs/domains/siril.md:126` | **D** |
| F18 | provenance（来源/参数/版本/输出 SHA-256，无绝对路径） | `PRD.md:42-46`、`DEV.md:48-50` | `extension/siril/processing.py:395-457`；`astrophoto/workflow/results.py:20,29`；`docs/domains/siril.md:68` | **D** |
| F19 | R9 同盘导入排队 | `PRD.md:58-61`、`DEV.md:140-142` | `astrophoto/storage/import_planner.py`；`docs/domains/storage.md:23`；`tests/backend/test_import_planner.py` | **D** |
| F20 | R10 取消 16 项受理上限（保留 16 线程） | `PRD.md:62-65`、`DEV.md:143-145` | `astrophoto/storage/operations.py`；`docs/domains/storage.md:27` | **D** |
| F21 | R11 移除来源节点重复文件列表 | `PRD.md:66-67`、`DEV.md:146-147` | `frontend/src/features/nodes/sources/fitsSource.tsx`（无折叠列表相关代码）；`docs/domains/workflow.md:16` | **D** |
| F22 | R12 公共节点预览控制（1/2/4/8、默认 1/2、显示拉伸/RGB、随节点保存） | `PRD.md:69-72`、`DEV.md:149-151`、`TEST.md:90-92` | 代码已具备：`previewFactor.ts:4,10-13,27-29`、`sessionSettings.ts:3-11`、`previews.py:62-68,349,392`；docs：`docs/domains/siril.md:106-108`、`docs/domains/workflow.md:10` | **A1 + B1**（docs 冲突 + 归档状态与代码不符） |
| F23 | 34 项 P1/P2/P3 与 20 项集成失败的回查 | `PI-REVIEW.md:3-16` | 无现行落点；清单只在仓库外 Pi 会话 | **C1** |
| F24 | 验证运行记录（1032/383/32/386 等）与未验证矩阵 | `TEST.md:3-14,27-92` | 无现行落点（一次性证据，按 skill 应留在 Feature） | **C2/保留** |
| F25 | 遗留：`SIRIL_GUI_ONLY` 未登记 | 间接（`PRD.md:9` 验收条件、`DEV.md:17`） | `extension/siril/cli.py:41` 抛出；`error_catalog.py` 无该码 → `spec_for` 回落 `422/input/WARNING/public=False`；词条存在 `extension/siril/frontend/locales/{en,zh}/siril.json:238` | **A3** |
| F26 | 遗留：`StorageError.message` 属性缺失 | 间接（`docs` 主张而非归档主张） | `astrophoto/core/errors.py:9-12` 只存 `code`/`details`，`message` 仅进 `Exception` args | **A4** |
| F27 | 文档引用 Feature `UI.md`（归档后失效） | `UI.md` 整体 | `docs/architecture/frontend.md:109`、`docs/development/standardization.md:17` | **A5** |

---

## 3. A / B / C / D 清单

### A. 已有明确决定，`docs/` 未同步（或已写成「已完成」而实现有缺口）

**A1｜预览倍率持久化：决定 + 代码 vs 两处文档互相矛盾**

- 决定：`PRD.md:70`「已确认：所有节点预览提供 1/1、1/2、1/4、1/8 处理倍率，默认 1/2；预览显示自动拉伸和 RGB 关联默认开启，**设置随节点工作流保存**」。
- 代码：`extension/siril/frontend/previewFactor.ts:6`（`astrophoto_preview_factor`）、`:10-13`（读 `node.properties`，默认 2，接受 1/4/8）、`:27-29`（写入 `node.properties` 后 `graph.change()`）、`:19-24`（`onConfigure` 回读）；`sessionSettings.ts:3-11`（`1|2|4|8`，默认 2，linked 默认 true）；`extension/siril/previews.py:62-68,349,392`（`display_factor`/`display_linked`/`display_auto_stretch`）。
- 文档冲突（两页各错一半）：
  - `docs/domains/workflow.md:10`：含 `1、1/2、1/4、1/8`（正确），但写「按节点会话生效，**不写入工作流**」（与决定和代码相反）。
  - `docs/domains/siril.md:106`：写「选择「原图」「1/2」或「1/4」」（**漏 1/8**），「倍率随节点保存到工作流」（正确）。
- 影响：用户与开发者会得到相反契约；按 `workflow.md` 实现会丢设置。
- 建议（不擅自改）：`workflow.md:10` 改为「随节点工作流保存」，`siril.md:106` 补 1/8，两页口径统一。属文档同步，非产品取舍。
- 交叉：report-01 `LATE-08`、`M-31`、`D-01`、`D-02`（本人复核后修正其口径，见 §3.5）。

**A2｜宿主无错误面板扩展点：结论已部分进 docs，逐 API 证据与裸码规则未落**

- 决定：`NODE-ERRORS.md:3`「用户已确认采用节点内详情入口」、`:28-35`（方案 B）、`UI.md:46-119`（字段/布局）、`UI.md:223-225`。
- 已固化部分：`docs/architecture/frontend.md:109` 首句「当前宿主公开 API 不能向错误面板注入 AstroPhoto 详情入口」，并描述 `executionIdToCurrentId` + `lastExecutionError` 关联、±5 分钟窗口；`:69` 记录节点底部 DOM Widget 与窄节点图标。
- 真实缺口：
  1. **裸码规则**：`NODE-ERRORS.md:51`「原生 V3 节点的 `exception_message` 可能是裸码…解析必须同时接受 `AstroPhoto/<CODE>: ...` 与单个大写裸码」——`docs/` 中 `grep 裸码` 零命中，`docs/architecture/diagnostics.md:24` 只写前缀形式。这是已实施行为（`frontend/src/features/nodes/errors/state.ts`）的契约，却没有权威页记录。
  2. **逐 API 证据**：`NODE-ERRORS.md:9-13`（`showExecutionErrorDialog` 公开输入仅 5 个字段、`ShowErrorsTab` 无法替换、`ExecutionErrorDialogInput`/`ErrorWsMessage` 类型位置、`reference/ComfyUI_frontend` 的 `ErrorNodeCard`/`errorReportUtil.ts`）无现行落点。归档后此证据链消失。
  3. **`execution_error` 字段集**：`NODE-ERRORS.md:51`（`prompt_id`/`node_id`/`node_type`/`executed`/`exception_message`/`exception_type`/`traceback`/毫秒 `timestamp`）未进 `docs/architecture/diagnostics.md` 的事件字段表。
- 判定：**A（已有决定 + 部分同步）**，不是 report-01 的「未固化」。修正见 §3.5 CORR-1。
- 交叉：`report-01` `LATE-22`、`M-29`。

**A3｜`SIRIL_GUI_ONLY` 未登记（决定要求登记，代码未登记，文档已按已登记写）**

- 决定/验收条件：`PRD.md:9`「生产 `StorageError` 字面量码有登记」；`DEV.md:17`「新增 `astrophoto/core/error_catalog.py`，按类别登记生产码」。
- 代码事实：`extension/siril/cli.py:41` `raise errors.StorageError("SIRIL_GUI_ONLY" if path.is_file() else "SIRIL_NOT_FOUND")`；`astrophoto/core/error_catalog.py:10-84` 的 11 个码集均无 `SIRIL_GUI_ONLY` → `spec_for()`（`:126-127`）回落 `ErrorSpec(422,"input","WARNING",False)`，语义应为 `external`（对照 `:57-62`）。
- 门禁为何没拦住：`tests/backend/test_error_catalog.py:18` 只接受 `ast.Constant` 首参，`IfExp` 静默跳过（`:10-24`）。
- 文档：`docs/architecture/diagnostics.md:7` 与 `docs/development/standardization.md:23` 均写「生产码登记在 `error_catalog.py`」，读起来像已成立。
- 前端词条已存在（`extension/siril/frontend/locales/en|zh/siril.json:238`），即用户可见文案在位、契约在位、码表缺位。
- 影响：该码被归为「用户输入错误且不公开」，日志级别降为 WARNING；`spec_for().public=False` 与实际用户可见文案自相矛盾。
- 建议：登记到 `EXTERNAL`；`test_error_catalog.py` 支持 `ast.IfExp` 常量分支；`standardization.md` 补一句「条件表达式首参需人工登记」。（实现改动，不属本轮只读范围。）
- 交叉：`report-01` `CON-08`、`report-01-docs-arch-dev.md:134-136,271`。

**A4｜`StorageError` 没有文档所述的 `message` 属性**

- 文档主张：`docs/architecture/diagnostics.md:7`「`StorageError` 保留稳定 `code`、可选短 `message` 和结构化 `details`」；`:23`「`message` 是短英文诊断」；`docs/development/standardization.md:23`「`message` 只作短英文诊断」。
- 代码事实：`astrophoto/core/errors.py:8-12`：
  ```python
  class StorageError(Exception):
      def __init__(self, code, message=None, *, details=None):
          self.code = code
          self.details = details
          super().__init__(message or code)
  ```
  只有 `code`/`details` 属性；`message` 进 `Exception` args，只能经 `str(exc)` 取得。全仓 `grep '\.message\b'` 在 `astrophoto/`、`extension/`、`nodes/`、`mcp/src/` 无命中（`tests/nodes/test_sources.py:100` 的 `single.message` 是 FileResult 而非 `StorageError`）。
- 影响：文档描述了一个不存在的属性；后续开发者按文档写 `exc.message` 会 `AttributeError`。
- 建议（不动代码）：`diagnostics.md:7,23` 与 `standardization.md:23` 改述为「`str(exc)` 为短英文诊断（`message` 构造参数，缺省回退到 `code`），结构化细节在 `details`」。
- 交叉：`report-01-docs-arch-dev.md:18` 第 3 条。

**A5｜归档后两处文档引用 Feature `UI.md` 会失效**

- `docs/architecture/frontend.md:109` 末句：`UI.md 第 2 节`（链接目标 ../../.agents/features/2026-12-05-01-standardization/UI.md#2-节点错误与详情） → 该活动路径已不存在（`git status` 显示 ` D`），实际文件在 `archive/2026-12-05-01-standardization/UI.md`。这是**本轮之前就已存在的断链**（Feature `2026-11-25_文档体系重组/log.md:24` 已记录为「本轮之外的既有断链」），不是本轮新增。
- `docs/development/standardization.md:17`：以裸名「Feature `UI.md`」引用，无路径无链接；效果等同悬空引用，且写的是「必须按 … Feature `UI.md` 的用户确认流程处理」，把流程权威挂在一个已搬走的 Feature 文件上。
- 影响：`tests/packaging/test_document_navigation.py` 的检查范围只覆盖 `docs/**`、`.agents/skills/**`、活动 Feature 和 4 个入口文件（主 Agent 第一轮模拟结论），**归档目录不在门禁内**，故这条断链不会被自动拦；但用户在文档里点会 404。
- 建议：把该节关键内容自述进 `frontend.md`（与 A2 合并处理），改为指向归档路径或删除链接。需与 A2 的文档落点一并决定（B2）。

### B. 需要用户/负责人选择

**B1｜R12 与整个目录的归档归属（决定是否创建归档、是否删除源文件）**

- 证据：
  - 目录内明写 R12 未完成：`DEV.md:149-151`「开发中…**尚未实现**：Siril 处理节点和声明式候选预览的真实缩小处理、显示开关和持久化；展开视图中调整控件」；`TEST.md:90-92`「待复测…**本功能尚未完成或验收**」。
  - 但当前代码已有对应能力：`previewFactor.ts:4,10-13,27-29`、`sessionSettings.ts:3-11`、`previews.py:62-68,349,392`；`TEST.md:91` 也记录了 8188 真实宿主 1/8 档位、关闭显示拉伸请求返回 ready、582×440。
  - 即：归档的「未实现」记录已被后续代码超越，但**没有任何用户决定或记录宣布 R12 完成**；`docs/domains/siril.md:106` 仍只写 1/1、1/2、1/4。
  - 同时 UI 的「真实宿主界面」从未由用户确认：`UI.md:3`「真实宿主界面仍由用户预览；用户确认前不标记界面已验收」、`PRD.md:48,52-56`、`UI.md:213-221`。
- 影响：决定 6 个源文件能否整体归档为 `completed/refactor/2026-12-05_标准化与错误契约`，以及能否删除源文件。
- 选项：
  - B1-a（**建议**）：本目录**暂不归档**，保持现状（已搬入 `archive/2026-12-05-01-standardization/` 但未进状态子目录）；先由主 Agent 与用户确认 R12 是否视为已由后续批次完成；确认后再整体归档或拆分。本轮不删任何文件。
  - B1-b：拆成两份——R1–R11 归档为 `completed/refactor/2026-12-05_标准化与错误契约`，R12 另建活动 Feature 收尾（需用户授权新建 Feature，且要重写一份 log.md，等于改写而非归档）。
  - B1-c：整体归档为 completed，并在 log.md 明记「R12 未验收、界面未预览」（**不建议**：与 feature-lifespan「状态不明确先核实」冲突）。
- 建议理由：R12 未完成是目录内明文事实，且「界面未验收」也是明文；把未验收内容归档会掩盖缺口。

**B2｜`NODE-ERRORS.md` 技术证据的长期落点**

- 证据：见 A2。决定（节点内 DOM Widget）已实施并被 `frontend.md:69,109` 记录，但**为什么**这样做（宿主 4 条 API 限制、`execution_error` 字段集、裸码解析）只在该归档文件里。
- 影响：一旦删除 `NODE-ERRORS.md`，后来者可能重新尝试注入宿主错误面板（已被证明不可行），或误删裸码兼容分支。
- 选项：
  - B2-a（**建议**）：把 A2 的三项缺口写进 `docs/architecture/frontend.md` 的「诊断、版本与节点错误边界」节（结论 + 一句证据摘要），字段集写进 `docs/architecture/diagnostics.md` 的日志/事件表旁。
  - B2-b：新建一页「宿主扩展边界」（`docs/architecture/` 下），与 `frontend.md` 交叉链接。
  - B2-c：保留 `NODE-ERRORS.md` 不删，仅在归档 log 中指向它（本报告的默认结果）。
- 说明：无论选哪个，**本轮都不改 `docs/`**（phase-02 禁止）。

**B3｜未闭环验证项的承接**

- 证据：`PI-REVIEW.md:3`（34/20 项原始清单只在仓库外 Pi 会话）、`:8`（P2-5 无复现证据）、`:14-16`；`TEST.md:24-26,53,66`（真实 Siril/外部 MCP 客户端/非 Windows/7 天容量未验证）；`DEV.md:60-63`（遗留问题）。
- 影响：归档为 completed 会让「仍缺证据」从活记录里消失。
- 选项：B3-a（**建议**）归档 log.md 的验收场景逐条标「未验证」并保留 PI-REVIEW 作为证据附件；B3-b 另立活动 Feature 追踪；B3-c 视为永久未验证，仅在归档中留一行说明。
- 与 B1 绑定：若选 B1-a，本条自然暂缓。

**B4｜用户界面预览未确认的处置**

- 证据：`UI.md:3`、`UI.md:213-221`（8 项待预览清单）、`PRD.md:52-56`、`DEV.md:6-13` 每行「待用户预览」。
- 影响：标准化 Feature 的界面部分（任务面板、通知、诊断对话框、版本提示点、预览取消按钮、节点错误详情）**从未经用户确认**，`AGENTS.md`「未获用户确认的界面不得标记为已验收」。
- 选项：B4-a（**建议**）在归档/后续记录中永久标注「真实宿主视觉未经用户确认」，不作为缺陷；B4-b 安排一次用户预览后再结案；B4-c 视为仅工程交付，不追求视觉验收。

### C. 证据不足，需继续调查

**C1｜34 项 Pi 审查项与 20 项集成失败的真实处理率**

- `PI-REVIEW.md:3` 自述完整清单仅存在于仓库外的 `...2026-12-05T23-46-46-076Z_01a2489a....jsonl`；仓库只有摘要。
- `PI-REVIEW.md:8`：P2-5（`master_type` 缺省）「仍缺可复现证据」，而 `docs/domains/assets.md:45` 已把 `master_type: unknown` 写成契约。
- 无法判定：34/34 是否真的全部处理、20 项是否为同一批回归、P2-6/8/9/18「需真实宿主界面预览」是否已随手完成。
- 需：用户提供 Pi 会话清单，或接受「永久部分未知」。

**C2｜`frontend.md:109` 的宿主能力结论有时效性**

- 该结论绑定 ComfyUI 0.46.0 + Frontend 1.59.6（`NODE-ERRORS.md:7` 同）。宿主升级后是否仍无错误面板扩展点，静态阅读无法判定；`compatibility.py:9-10` 只接受单一版本，因此在受支持版本内成立，但文档未写「结论绑定 0.46.0/1.59.6」。
- 需：宿主升级时复核；当前不改。

**C3｜`TEST.md:55-66` 的最终运行数字不可复核**

- `TEST.md:56`「1032 passed, 58 skipped」「`:58` 383 passed」「`:59` 32 passed」「`:60` 48 files / 386 tests」等均为历史记录。本轮禁止运行 pytest/构建，无法复核；且 `TEST.md:91` 的 8188 真实宿主记录（PID 14736）无法在只读范围内复现。**不得当作本轮验证通过的证据**。

### D. 已明确完成或放弃（**内容层面**，逐项列示；目录级不成立，见 §5）

| # | 内容 | 完成/放弃依据 | 代码/文档事实 | 取代关系 |
| --- | --- | --- | --- | --- |
| D-1 | F1 错误码表 + 分类 + HTTP 状态 | `PRD.md:47-48` 用户确认 R1–R8；`DEV.md:6` 已实现 | `error_catalog.py:10-127`；`diagnostics.md:5-21` | 无（在建） |
| D-2 | F2 节点短消息契约 | 同上 | `node_definition.py:166`；`diagnostics.md:24` | 取代「拼原始日志进异常」的旧做法 |
| D-3 | F5 额外 toast 方案 | `NODE-ERRORS.md:39` 明确不采用 | `notify.ts`（节点失败不发 toast） | 取代旧 `main.ts` 通用节点错误 toast（`NODE-ERRORS.md:17`） |
| D-4 | F6 上游扩展点方案 | `NODE-ERRORS.md:43` 不纳入本期 | 无 | 无 |
| D-5 | F7–F10 日志与诊断 | `PRD.md:47-48`；`DEV.md:7` | `contract.py:113`、`system/routes.py:59`、`diagnostics.py`、`DiagnosticsDialog.vue:65`、`diagnostics.md:28-53`、`contracts.md:24` | 无 |
| D-6 | F11–F12 任务面板 + 通知矩阵 | `UI.md:37,192` 用户已确认 | `TaskPanel.vue`、`notify.ts:9`、`frontend.md:15,17`、`storage.md:61,69`、`standardization.md:44-50` | 取代 `UI.md:5` 的「仅 `storage.status===ready` 时挂载」 |
| D-7 | F13 任务历史 | `PRD.md:47-48`；`DEV.md:9` | `history.py:18-19`、`storage.md:73` | 无 |
| D-8 | F14 双语/IEC/`errors.<CODE>` | `UI.md:211` 已确认 | `errorText.ts:6-10`、`diagnostics.md:23`、`standardization.md:27,29-34` | 取代 `storage.errors`/`assetLibrary.errors`/`siril.states` 错误条目（`standardization.md:27` 明确禁止加回） |
| D-9 | F15/F16 版本三态与精确范围 | `DEV.md:86`「收紧为实际验证的 `=0.46.0`/`=1.59.6`」 | `compatibility.py:9-12,45-87`、`diagnostics.md:59`、`frontend.md:107` | **取代** `UI.md:155-157` 的区间值 |
| D-10 | F17 预览取消 | `UI.md:173` 已确认 | `previews.py:424-440`、`siril.md:126` | 无 |
| D-11 | F18 provenance | `PRD.md:47-48` | `processing.py:395-457`、`results.py:20,29`、`siril.md:68` | 无 |
| D-12 | F19–F21 R9/R10/R11 | `PRD.md:58-67` 已确认 | `import_planner.py`、`operations.py`、`fitsSource.tsx`、`storage.md:23,27`、`workflow.md:16` | R10 取代「16 项未结束任务上限」；R11 取代旧折叠文件列表 |
| D-13 | `DEV.md:51-52` 修改记录「2026-12-05 初始化 Feature 文档；仅文档」 | 历史事实 | — | 已被后续实施记录取代 |

**不列为 D 的（重要）**：F22/R12（未完成，B1）、F3/F4（部分未同步，A2）、F23（C1）、F24（一次性证据但含未验证结论）、F25/F26（实现缺口，A3/A4）。

### 3.5 对第一轮报告结论的复核修正（不得直接采信）

- **CORR-1（推翻 report-01）**：`report-01-archive-late.md:107`（LATE-22）与 `report-01.md` M-29 称「没有一条现行页记录『宿主无错误面板扩展点』这个决定性约束」——**不成立**。`docs/architecture/frontend.md:109` 首句即记录该结论，`:69` 记录节点内 DOM Widget 实现。真实缺口是「逐 API 证据 + 裸码规则 + `execution_error` 字段集」未进 docs（A2）。
- **CORR-2（修正口径）**：`report-01-archive-late.md:198`（D-02）把「漏 1/8」与「说不保存」都算到 `workflow.md:10` 头上。核实：`workflow.md:10` **含** 1/8、**错**在「不写入工作流」；`siril.md:106` **错**在漏 1/8、**对**在「随节点保存」。两页各错一半，需分别改。
- **CORR-3（补充）**：`report-01` M-26/LATE-21 说 UI.md 数值过时——成立（`UI.md:155-157` vs `compatibility.py:9-10`），但需注意 `UI.md:161`「支持范围只写实际验证过的版本」这条**用户确认**与 `DEV.md:86` 一致，冲突只在线框图示例数值，不是决定冲突。归档时不应把整节判为过时。
- **CORR-4（前提修正）**：任务简报「本目录 6 篇为未跟踪文件，删除不可依赖 Git 恢复」——archive 副本确为未跟踪且 CRLF，但 6 篇归一化后与 HEAD blob 逐字节相同（§0），恢复路径存在，前提需订正。

---

## 4. 归档摘要

### 4.1 本轮结论：**不创建归档**

判定不是 D，因此：
- **未创建** `.agents/features/archive/completed/refactor/2026-12-05_标准化与错误契约/`。
- **未写** 任何 `log.md`（phase-02 只允许在判定 D 且完整提取后写归档 log.md）。
- 6 个源文件**全部保留**，未删除、未移动、未修改。

阻断原因（按 phase-02 步骤 4「状态、范围或依据不明，留在 B/C，不要归档成确定结果」）：
1. R12 在目录内明写「开发中/尚未实现/尚未完成或验收」（`DEV.md:149-151`、`TEST.md:90-92`），但代码已具备能力 → 状态需用户确认（B1）。
2. 界面部分从未经用户确认（`UI.md:3,213-221`、`PRD.md:52-56`）→ B4。
3. 存在无现行落点的技术依据（A2/B2）与未闭环证据（C1/B3）。
4. 源文件当前处于「HEAD 已删 + 新位置未跟踪」的中间态，删除无 commit 保护 → 任何删除都不可逆风险高。

### 4.2 若日后判定 D，归档 log.md 应写的内容骨架（备查，未落盘）

- **标题**：标准化与错误契约（`refactor`，原 `2026-12-05-01-standardization`）
- **当前状态**：`completed`；范围 R1–R11 已完成并固化为 `docs/architecture/diagnostics.md`、`docs/development/standardization.md`、`docs/architecture/frontend.md`；R12 处置见决定记录；界面未获用户预览确认（永久标注）。
- **当前需求**：R1–R12 摘要（来源 `PRD.md:7-72`），逐条标注「已固化 / 部分 / 未验收」。
- **方案与决策（含决定时间与依据）**：
  - 2026-12-05｜用户确认 R1–R8 方向及本期界面方案（`PRD.md:47-48`）。
  - 2026-12-05｜用户确认 UI 第 1–7 节及节点错误详情方案（`UI.md:3`）。
  - 2026-12-06｜用户确认节点内详情入口（`NODE-ERRORS.md:3,47`）；依据「宿主公开 API 无法注入错误面板」核查（`NODE-ERRORS.md:5-13`）。
  - 2026-12-06｜支持范围收紧为 `=0.46.0`/`=1.59.6`、Siril `=1.4.5`（`DEV.md:86`、`compatibility.py:9-12`）。
  - 2026-12-06｜不采用重复 toast（`NODE-ERRORS.md:39`）；不索取上游扩展点（`:43`）。
- **验收场景（含验证方式与实际状态）**：S1 错误契约与节点短消息（`TEST.md:5,55-66`，单元+真实宿主事件，通过但界面未预览）；S2 quiet 日志与诊断导出（`TEST.md:38-42,61-63`，真实宿主 200 zip，通过样本）；S3 任务面板/通知（`TEST.md:62`，组件，界面未预览）；S4 30/90 天（隔离数据根，`DEV.md:95`）；S5 双语/IEC（`TEST.md:62,64`）；S6 版本三态（真实宿主 supported）；S7 预览取消（组件，真实 Siril **未验证**）；S8 provenance（集成，真实 Siril **未验证**）；S9 R9/R10/R11（`TEST.md:75-89`）；S10 R12（`TEST.md:90-92`，**未完成/未验收**）；S11 节点错误详情（`TEST.md:68-73`，10 组件场景 + 真实宿主裸码，通过，界面未预览）。逐条标「自动化通过 / 真实宿主样本通过 / 用户预览未执行 / 从未验证」。
- **影响文件（源 → 目标）**：`2026-12-05-01-standardization/{PRD,DEV,UI,TEST,NODE-ERRORS,PI-REVIEW}.md` → `archive/completed/refactor/2026-12-05_标准化与错误契约/log.md`（合并为单一日志 + 必要附件）。
- **关键变化**：历史日期 2026-12-05（创建、R1–R12 提出）、2026-12-05/06（多轮实现与独立审查）；**归档日期 2026-12-06**（本轮整理，未执行）。

---

## 5. 逐文件删除候选判定（**不得自行删除**）

| 文件 | 判定 | 原因（逐条写入去向） |
| --- | --- | --- |
| `PRD.md`（72 行） | **无法处置（部分覆盖）** | R1–R11 需求与验收条件已固化（F1/F7-F13、F15、F17-F21 → `diagnostics.md`、`frontend.md`、`storage.md`、`siril.md`、`workflow.md`）；但 **R12（`:69-72`）未完成**，且 `:48,52-56` 的「用户已确认范围 + 待预览清单」是唯一决定记录。删除会丢掉 R12 需求与预览缺口。 |
| `DEV.md`（151 行） | **无法处置（部分覆盖）** | `:15-50` 实施方案与 `:65-138` 的 6 段实施/审查记录（含 `:114-124` 正式审查修正、`:131-139` 节点错误详情审查低风险边界、`:101-113` 收尾补齐、`:60-63` 遗留问题）无等价现行页；`:149-151` R12 未实现清单是唯一缺口记录。 |
| `UI.md`（225 行） | **无法处置（部分覆盖）** | §1 任务面板（`:5-38`）→ `frontend.md:15`、`storage.md:61`（部分）；§3 诊断（`:120-142`）→ `diagnostics.md:47-53`（固化）；§5 取消（`:163-173`）→ `siril.md:126`；§6 通知（`:175-192`）→ `frontend.md:17`、`standardization.md:44-50`；§7 错误文案（`:194-211`）→ `diagnostics.md:23`。**未覆盖**：§2 字段表与解析规则（`:46-119`，含裸码、±5 分钟窗、`+5/-5` 与「不可得时整行不显示」等细则）、§4 版本提示文案细目（`:144-161`）、§8 待预览清单（`:213-221`）、§9（`:223-225`）。另外 `docs/architecture/frontend.md:109` 仍**直接链接本文件**，删除即断链。 |
| `NODE-ERRORS.md`（51 行） | **无法处置（部分覆盖）** | 结论摘要已进 `frontend.md:109,69`；但 `:5-13` 逐 API 核查证据、`:21-43` 方案 A–D 取舍与不采用理由、`:49-51` 真实宿主 `execution_error` 字段集与裸码规则**在 docs 无落点**（A2/B2）。删除将使该决定失去唯一技术依据。 |
| `TEST.md`（92 行） | **无法处置（未覆盖）** | 全部为一次性验证证据：`:3-14` 需求×场景矩阵、`:27-92` 七段运行记录与数字、「未验证事项」（`:24-26,53,66,92`）。现行 docs 无承接，且未验证项必须保留（B3）。 |
| `PI-REVIEW.md`（16 行） | **无法处置（未覆盖）** | 唯一记录 34 项/20 项原始清单在仓库外、P2-5 缺复现证据、sidecar 与 Pi 失败非同一问题（`:3-14`）、后续补证条件（`:16`）。C1 未解决前删除等于销毁唯一证据索引。 |

**删除候选合计：0 个。完全覆盖：0；部分覆盖：4（`PRD.md`/`DEV.md`/`UI.md`/`NODE-ERRORS.md`）；未覆盖：2（`TEST.md`/`PI-REVIEW.md`）。** 本轮未删除任何文件；同时提醒：这些文件的 archive 副本未跟踪，删除旧路径若被提交将失去 HEAD 恢复路径（§0）。

---

## 6. 未覆盖范围

1. **未运行任何测试或构建**：`pytest`（backend/integration/packaging/mcp）、`ruff`、`pnpm typecheck/lint/test/build` 全部未执行；`TEST.md` 的 1032/383/32/386 等数字未复核。
2. **未执行链接门禁**：`tests/packaging/test_document_navigation.py` 未运行；A5 的两处断链/悬空引用为静态阅读判定（且该门禁本身不扫描 `.agents/features/archive/**`）。
3. **未验证真实宿主**：未启动 8188，未验证 `/status`、`/diagnostics/export` 实际响应、未验证任务面板/通知/版本提示/节点错误详情/预览取消的任何界面行为。
4. **未验证真实 Siril**：R7 四类取消结果、R8 provenance 真实写入、R12 各处理节点真实倍率均未运行。
5. **未验证真实 MCP 客户端、非 Windows、7 天日志容量。**
6. **未读**：`report-01` 其余 5 份子报告中与标准化无关的段落；`report-02-a9/a10/...` 其他子报告（避免重复与冲突，仅交叉引用 `report-01-archive-late.md` standardization 段与 `report-01-docs-arch-dev.md` 诊断段）。
7. **未核对**：`docs/api/inventory.json` 中诊断路由字段；`docs/architecture/diagram.md` 是否反映诊断链路；`tests/packaging/test_error_catalog_translations.py` 全文（仅确认存在）。
8. **未判定**：`frontend/src/features/nodes/errors/state.ts` 的裸码解析实现细节是否与 `NODE-ERRORS.md:51` 完全一致（只确认文件存在与 docs 缺规则）。
9. **模型标识**：无法从运行环境读取确切模型 id，按「非 DeepSeek V4.1 High」披露，需主 Agent 核对。

---

## 7. 给主 Agent 的直接结论

1. **不要**为本目录创建 `completed/refactor/2026-12-05_标准化与错误契约`，**不要**删除这 6 个文件。原因是 R12（F22）与界面预览（B4）状态不是「已完成」，`NODE-ERRORS.md`/`TEST.md`/`PI-REVIEW.md` 有独立不可替代内容。
2. 需要用户/负责人回答的最小集合：**B1**（R12 归属）、**B2**（宿主能力证据落点）、**B4**（界面预览是否结案）。B3 可随 B1 一起处理。
3. 可立即进入文档重建的确定性修正（不需用户选择，但本轮不得改）：**A1**（`workflow.md:10` / `siril.md:106` 预览倍率与持久化）、**A4**（`StorageError.message` 措辞）、**A5**（`frontend.md:109` 链接）；**A3** 需实现改动，**A2** 需先定落点。
4. 提醒：`report-01` 的 M-29/LATE-22 与 D-02 口径已被本报告修正（CORR-1/2），文档重建时不要按错误口径去「补齐一个已经存在的段落」。

SELFAUDIT: 6/6 源文件全文逐行读完并附行号；结论均带路径:行号；未运行任何测试/构建/真实宿主，所有「已实现」为静态阅读；未创建归档、未写 log.md、未删任何文件、未改 docs/代码/其他 Feature，仅写入本报告 1 个文件；已修正任务前提「不可 Git 恢复」（6 篇归一化后与 HEAD 同内容）与 report-01 两条结论；模型非 DeepSeek V4.1 High 已如实披露。
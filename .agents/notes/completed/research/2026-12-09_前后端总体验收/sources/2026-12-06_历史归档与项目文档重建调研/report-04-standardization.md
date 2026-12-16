# report-04：标准化域通读、契约偏差与文档一致性核对

## 0. 元信息、边界与基线

| 项 | 值 |
| --- | --- |
| 车道 | 第四阶段·标准化域（`archive/2026-12-05-01-standardization/` 6 文件 + `docs/development/standardization.md` + `docs/development/node-interface.md` 与代码/AGENTS.md 一致性） |
| 可写范围 | 本报告；结论为「需要」时另加 `.agents/features/archive/paused/refactor/2026-12-06_错误码与契约一致性/log.md` |
| 未触碰 | `docs/**`、`AGENTS.md`、`astrophoto/**`、`extension/**`、`nodes/**`、`frontend/**`、`tests/**`、其他 lane 文件；无删除、无移动、无 git 写操作 |
| Git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（`Sun Dec 6 18:37:40 2026 -0600`，`Update AstroPhoto workspace`） |
| 工作树相关状态 | 旧路径 `.agents/features/2026-12-05-01-standardization/{PRD,DEV,UI,TEST,NODE-ERRORS,PI-REVIEW}.md` 仍被索引跟踪、工作树已删除（`git status` 显示 ` D`，未暂存）；`git ls-files .agents/features/archive/2026-12-05-01-standardization/` 为空，即 `archive/` 副本为 `??` 未跟踪 |
| 实际模型 | 无法从运行环境读取确切模型标识；按主 Agent 前序披露（`opencode-go/deepseek-v4.1-flash` + `high`）记录，**不是**任务假定的非 flash「DeepSeek V4.1 High」 |
| 本轮运行 | 只读静态核对；仅运行一个文档门禁测试：`.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider` → **4 passed**（写本报告后复核链接）。**未运行** `ruff`、`pnpm`、业务测试、真实宿主 8188、真实 Siril、MCP 客户端；所有「已实现/一致」仍为源码静态阅读 |

标记约定：【码】代码事实、【测】测试事实（含未运行）、【用】用户已确认决定或面向用户行为。

---

## 1. 范围与通读状态（6/6 逐个）

本轮由本 Agent **逐文件重读**全部 6 个文件（607 行），未沿用 `report-02-a14-standardization.md` 的阅读结论；a14 的结论只作为交叉核对对象（§3 已修正其 1 条影响判断）。

| # | 源路径（`.agents/features/archive/2026-12-05-01-standardization/`） | 行数 | 通读 | 说明 |
| --- | --- | ---: | --- | --- |
| 1 | `PRD.md` | 72 | 全文逐行 | 含 R1–R12、产品决策、待预览清单 |
| 2 | `DEV.md` | 151 | 全文逐行 | 含 7 段实施/审查记录与 R9–R12 |
| 3 | `UI.md` | 225 | 全文逐行 | 含 9 节界面方案与「需用户预览确认清单」 |
| 4 | `TEST.md` | 92 | 全文逐行 | 含需求×场景矩阵与 5 组运行记录 |
| 5 | `NODE-ERRORS.md` | 51 | 全文逐行 | 含宿主 API 核查、方案 A–D、`execution_error` 样本 |
| 6 | `PI-REVIEW.md` | 16 | 全文逐行 | 含 34/20 项回查与未闭环条件 |

合计 **607 行**，未读 0。逐行数为 `wc -l` 实测，与 `report-01.md:94` 记录一致。

---

## 2. 逐文件台账表

处置取值：已迁移 / 已取代 / 确认无价值 / 待决定 / 未读。本轮**任何文件都不删除、不移动**（硬约束），"待决定"= 保留原样、已给出后续解锁动作。

| 源路径 | 行数 | 通读 | 关键内容（带行号） | 处置 | 目标 | 依据 |
| --- | ---: | --- | --- | --- | --- | --- |
| `PRD.md` | 72 | 是 | `:7-10` R1 错误契约，`:9` 验收条件「生产 `StorageError` 字面量码有登记」；`:12-16` R2 日志/诊断；`:17-21` R3 任务面板；`:22-26` R4 30/90 天；`:27-31` R5 双语/IEC；`:32-36` R6 版本三态；`:37-41` R7 预览取消；`:42-46` R8 provenance；`:47-56` 产品决策 + 待预览事项；`:58-67` R9/R10/R11；`:69-72` R12 公共预览控制 | **待决定** | R1–R11 已进 `docs/architecture/diagnostics.md:5-59`、`docs/development/standardization.md:21-58`、`docs/domains/storage.md:41,43,77,81,89`、`docs/domains/siril.md:68,126`、`docs/domains/workflow.md:16`；R12（`:69-72`）由活动 Feature `.agents/features/archive/completed/feature/2026-12-06_预览倍率与快速预览/log.md` 承接（并行 lane 同日创建），docs 只留简短状态（`docs/domains/workflow.md:10`、`docs/domains/siril.md:106`） | R12 在 `DEV.md:149-151`、`TEST.md:90-92` 明写未实现；`:9` 的验收条件当前不成立（§3 项 A）；删除会同时丢掉 R12 需求原文与 `:48,52-56` 的用户确认范围 |
| `DEV.md` | 151 | 是 | `:3-13` 进度表（R1/R3/R5/R6/R7 均「待用户预览」）；`:16-50` R1/R2/R4/R6/R7/R8 实施方案；`:51-52` 修改记录；`:54-58` 技术决策（不建通用异常框架/不建新日志库/不新增依赖）；`:60-63` 遗留问题；`:65-113` 多轮实施记录（`:87-93` 8188 真实宿主样本）；`:114-124`、`:131-139` 两轮独立审查修正；`:140-147` R9/R10/R11 已实现；`:149-151` R12「尚未实现」清单 | **待决定** | 实施与审查沿革属 Feature 级证据，长期规则已在 `docs/`；`:60-63` 遗留问题与 `:149-151` R12 缺口无现行落点 | 6 段实施/审查记录（`:65-139`）无等价现行页；`TEST.md` 与 `PI-REVIEW.md` 未销账前删除会丢失唯一缺口记录 |
| `UI.md` | 225 | 是 | `:3` 用户已确认第 1–7 节 + 第 2 节节点错误方案；`:5-38` 任务面板规则（状态词/取消中/清除语义）；`:46-119` 节点错误字段表、裸码解析、宿主运行 ID「不可得时整行不显示」、±5 分钟诊断窗；`:120-142` 诊断导出三入口与 25 MiB；`:144-161` 版本提示（`:155-157` 区间值已被取代，`:161`「只写实际验证过的版本」仍有效）；`:163-173` 预览取消；`:175-192` 通知矩阵；`:194-211` `errors.<CODE>`；`:213-221` 待用户预览 8 项；`:223-225` 宿主核查结论 | **待决定** | `:5-38`→`docs/architecture/frontend.md:15`、`docs/domains/storage.md:77,81`；`:120-142`→`docs/architecture/diagnostics.md:47-53`；`:163-173`→`docs/domains/siril.md:126`；`:175-192`→`frontend.md:17`、`standardization.md:46-50`；`:194-211`→`diagnostics.md:23`。**无现行落点**：`:46-119`、`:144-161` 细目、`:213-221`、`:223-225` | `docs/architecture/frontend.md:109` 直接链接本文件第 2 节（§5）；`:46-119` 的裸码规则已在 `frontend/src/features/nodes/errors/state.ts:9-15` 实施，但 `docs/` 中 `rg 裸码`、`rg execution_error`、`rg exception_message` **零命中**（§4.3） |
| `TEST.md` | 92 | 是 | `:3-14` 需求×场景矩阵（R2–R8 全标「未执行」）；`:16-20` 测试入口；`:27-33` 2026-12-05 运行记录（717/308/379/26）；`:38-44` 真实宿主样本；`:48-56` 前端复核（46 files/371）；`:55-66` 收尾最终运行（1032/383/32/386）；`:68-79` R9；`:81-84` R10；`:86-88` R11；`:90-92` R12「尚未完成或验收」 | **待决定** | 无现行落点（一次性验证证据按 `feature-lifespan` 应留在 Feature 记录，不迁 `docs/`） | 数字为历史运行记录，本轮未复跑（§8）；`:24-26,53,66,92` 的未验证矩阵是唯一记录 |
| `NODE-ERRORS.md` | 51 | 是 | `:3` 用户已确认节点内详情入口；`:5-13` 宿主 4 条公开 API 限制（`showExecutionErrorDialog` 输入字段、`ShowErrorsTab`、`ErrorNodeCard`/`errorReportUtil.ts`）；`:17-22` 删除通用节点错误 toast；`:24-43` 方案 A–D（`:37-39` C 不采用、`:41-43` D 不纳入本期）；`:49-51` 真实宿主 `execution_error` 字段集与「裸码」解析要求 | **待决定** | 结论已进 `docs/architecture/frontend.md:109`、`:69`；**逐 API 证据、`execution_error` 字段集、裸码规则在 `docs/` 无落点** | 该文件是实现（`frontend/src/features/nodes/errors/`）的唯一技术依据；删除会使「为何不能注入宿主错误面板」不可复现 |
| `PI-REVIEW.md` | 16 | 是 | `:3` 34 项 P1/P2/P3 与 20 项集成失败清单只在仓库外 Pi 会话；`:5-9` 可核实结果（40 passed / 310 passed；P2-5 缺复现证据；P2-6/8/9/18 需真实宿主界面）；`:11-14` sidecar 与 Pi 20 项不是同一问题；`:16` 仍需用户提供清单 | **待决定** | 无现行落点 | 唯一索引；未取得仓库外清单前删除等于销毁证据线索（`report-02-a14-standardization.md` §3 C1 同结论，本轮复核成立） |

---

## 3. 3 处契约偏差核对表

三项编号沿用 `report-02.md:120` 与 `report-01-docs-arch-dev.md:18`（该项的原始定义是 `SIRIL_GUI_ONLY` 未登记 / `source`/`outcome` 枚举漏项 / `StorageError` 无 `message` 属性）。

| 项 | 代码证据 | 文档证据 | 现状（2026-12-06 复核） | 建议动作（只建议） |
| --- | --- | --- | --- | --- |
| A. `SIRIL_GUI_ONLY` 未登记 | 【码】`extension/siril/cli.py:41` `raise errors.StorageError("SIRIL_GUI_ONLY" if path.is_file() else "SIRIL_NOT_FOUND")`；`astrophoto/core/error_catalog.py:57-62` 的 `EXTERNAL` 集合无该码（同组已有 `SIRIL_NOT_FOUND`、`SIRIL_EXECUTABLE_INVALID` 等 11 个）；未命中时 `error_catalog.py:126-127` 回落 `ErrorSpec(422, "input", "WARNING", False)`。门禁为何漏检：【测】`tests/backend/test_error_catalog.py:18` 只收 `ast.Constant` 首参，条件表达式（`ast.IfExp`）被静默跳过；行为测试 `tests/backend/test_siril.py:1598-1605` 只断言 `raise` 出来的码字符串，不校验登记。前端词条已存在：`extension/siril/frontend/locales/en/siril.json:238`、`zh/siril.json:238` | 【文档】`docs/architecture/diagnostics.md:7`「`error_catalog.py` 按生产码登记类别、HTTP 状态和日志级别」；`docs/development/standardization.md:23`「领域抛 `StorageError(code)`，生产码登记在 `astrophoto/core/error_catalog.py`」；`docs/development/standardization.md:132` 门禁说明「扫描字面量 `StorageError("...")` 首参」 | **仍未登记**（文件最后修改于 phase-03，未触及码表）。实际后果比 a14 描述的窄：`ErrorSpec.public` 全仓无消费者（仅 `error_catalog.py:96-104` 定义并由 `_group` 赋值，`rg "\.public\b"` 在 `astrophoto/`/`extension/`/`nodes/`/`mcp/src/` 无读取点），HTTP 状态 `external` 与 `input` 同为 422，因此**真实差异只有日志级别**（WARNING ↔ 应为 ERROR）。a14 §2 F25 所称「`spec_for().public=False` 与实际用户可见文案自相矛盾」**不成立** | **改实现**（主责）：把 `SIRIL_GUI_ONLY` 归入 `EXTERNAL`；`test_error_catalog.py` 支持 `ast.IfExp` 常量分支。**辅以改文档 1 句**：`standardization.md:132` 补「条件表达式首参需人工登记」（见 §4.4 建议文本）。结论：**实现有缺口，文档主张本身正确** |
| B. `StorageError.message` 语义 | 【码】`astrophoto/core/errors.py:8-12`：只保存 `self.code`、`self.details`，`message` 经 `super().__init__(message or code)` 进 `Exception` args；`astrophoto/api/errors.py:9-11` 用 `{"code": exc.code, "message": str(exc)}` 输出，即 HTTP 层的 `message` 是 `str(exc)` 而非属性 | 【文档】`docs/architecture/diagnostics.md:7`「保留稳定 `code` 和结构化 `details`；构造时可传 `message`，它只作异常文本（`str(error)`），不单独保存为属性」；`:23`「`message` 是短英文诊断」；`docs/development/standardization.md:23`「可选的 `message` 只作 `str(error)` 的短英文诊断，不单独保存为属性」 | **已闭环**（phase-03 改述文档，代码未动且无需动）。三项中唯一「文档错、代码对」的一项是 B；现已一致 | **无需改动**。仅提示：`:23` 句首「`message` 是短英文诊断」仍是「存在 `message`」的措辞，可加「（构造参数）」以免再被读成属性；非必需 |
| C. 错误码/日志枚举缺项 | 【码】`astrophoto/storage/lifecycle.py:359,509,743` 写 `outcome="failed" if failure else "ready"`，即实际可取 `ready`；`astrophoto/system/runlog.py:28` `_SOURCE = re.compile(r"[a-z][a-z0-9_.]{1,63}")`，**不校验白名单**，任意小写来源都会被接受（`:149` 非法值回落 `host`）；允许字段集合 `runlog.py:31-32` 确实静默丢弃未登记字段 | 【文档】`docs/architecture/diagnostics.md:35` `source` 已含 `host.api/storage/node/siril/lifecycle`、`mcp.tool/http/server`、回落 `host`、丢弃 `mcp.log`（phase-03 补齐，与代码一致）；`:39` `outcome` 列 `succeeded、failed、rejected、denied、cancelled、partial 等` | **部分修复**：`source` 的 `host`/`mcp.log` 与 `outcome` 的 `rejected` 已在 phase-03 补齐（`report-03-architecture.md:47-48` 记录 `ready` 未补）。仍缺 `ready`；因该行以「等」收尾，属**列举不完整**而非硬矛盾。另：`ready` 与同表 `succeeded/failed` 的动词体系不一致 | **改文档**（建议）：`:39` 补 `ready`（生命周期语义），或明确「生命周期事件用 `ready`」。若决定统一成 `succeeded`，属契约变更，需改 `lifecycle.py` 3 处调用 + 断言，**不建议**在文档整理中顺手改实现 |

**结论（谁错）**：A = 实现错（门禁与码表缺口，文档主张正确）；B = 文档曾错、已修正；C = 文档列举不完整（软），代码用词可选优化。

---

## 4. `docs/development/standardization.md`、`node-interface.md` 与代码/AGENTS.md 一致性

### 4.1 `docs/development/standardization.md`（158 行）逐条核对

| 文档位置 | 主张 | 代码/AGENTS 证据 | 结论 |
| --- | --- | --- | --- |
| `:7-15` 入口表 | 6 个变更类型各自的入口页与落点 | `.agents/skills/{comfy-frontend,node-develop,http-develop,mcp-develop}/SKILL.md`、`docs/domains/node-list.md` 均存在【码】 | 一致 |
| `:17` 前端流程 | 节点错误详情/任务面板/诊断/通知按 `comfy-frontend` Skill 与 `AGENTS.md#用户可见前端改动` 处理，主 Agent 不委派设计 | `AGENTS.md:62-64`「由主 Agent 按 comfy-frontend 负责设计、实施及复核；前端设计和 UI/UX 判断不得委派」 | 一致；phase-03 已把原先指向 Feature `UI.md` 的裸名引用换成 Skill + AGENTS 锚点，悬空引用消失 |
| `:23` 错误对象 | 生产码登记在 `error_catalog.py`；`message` 只作 `str(error)` | 见 §3 A/B | B 一致；A 的登记主张被 `SIRIL_GUI_ONLY` 违反（**实现缺口**） |
| `:24` 节点短消息 | `AstroPhoto/<CODE>: <≤200 字符摘要>`，原始输出不进首屏 | 【码】`astrophoto/workflow/node_definition.py:166-171`：加前缀、`len(text) > 200` 时截 `[:199]+"…"`，`details` 原样透传 | 一致 |
| `:25-26` 文案命名空间 | `errors.<CODE>`、回退 `errors.unknown` | 【码】`frontend/src/i18n/errorText.ts:6-10`；`frontend/src/i18n/locales/{en,zh}/sidebar.json:262` 均有 `errors.unknown` | 一致 |
| `:38-42` 结构化日志 | 复用 `runlog`；`quiet` 降噪；白名单外字段静默丢弃 | 【码】`quiet=True` 仅三处：`astrophoto/storage/routes.py:159`（lifecycle）、`:172`（operations）、`astrophoto/host/mcp_runtime.py:171`（`/mcp`），与 `docs/architecture/diagnostics.md:44` 列举的三条高频只读轮询逐条对应；`astrophoto/system/runlog.py:31-32` 的 `_FIELDS` 白名单 + `:162-172` 丢弃未登记字段 | 一致 |
| `standardization.md:46-50` 通知矩阵 | 成功 4 s、警告 8 s、错误 `Infinity`、`info` 4 s | 【码】`frontend/src/host/notify.ts:6-11` | 一致 |
| `:52-58` 长任务 | `cancel_requested` 非终态；成功详情 30 天/失败 90 天 | 【码】`astrophoto/storage/history.py:18-19`（`SUCCESS_DETAILS_NS`/`FAILED_DETAILS_NS`）、`:20` `UNCERTAIN` 保护集合 | 一致 |
| `:60-66` 诊断与隐私 | 25 MiB、默认脱敏、raw 二次确认、Show report 另算 | 【码】`astrophoto/system/diagnostics.py:16` `MAX_BYTES = 25 * 1024 * 1024`；`astrophoto/system/routes.py` 的 export 路由；`docs/architecture/diagnostics.md:47-53` | 一致 |
| `:110-124` 阻断门禁 | 11 条命令 | 【码】`.github/workflows/ci.yml:27-56` 逐条覆盖（ruff、nodes/backend、非 host 集成 + 观测器、packaging、mcp、typecheck/lint/test/check:build/check:proxy）；`frontend/package.json:23-35` 有对应脚本 | 一致 |
| `:127-133` 可靠门禁说明 | 点名的 5 个测试文件与其证明边界 | 【码】`tests/packaging/{test_frontend_translation_keys,test_mcp_boundary,test_error_catalog_translations}.py`、`tests/backend/{test_error_catalog,test_runlog}.py` 均存在 | 文件存在一致，但 `:132` 的证明边界描述漏掉条件表达式（§4.4 项 2） |
| `:147-158` 完成定义 | 6 条 | 与 `AGENTS.md:66-73`「验证与交付」（区分源码检查、模拟环境、真实宿主、用户预览；单次证据留 Feature）一致 | 一致 |

### 4.2 `docs/development/node-interface.md`（11 行）逐条核对

| 文档位置 | 主张 | 代码证据 | 结论 |
| --- | --- | --- | --- |
| `:3` | 公共声明在 `astrophoto/workflow/node_definition.py`，注册入口 `nodes/registry.py`，Siril 入口 `extension/siril/registry.py`；Siril 仅 AutoStretch/Asinh 用公共声明，其余仍用 `extension/siril/node_definition.py` 的 `NodeDefinition`，由注册表统一 | 【码】`nodes/registry.py:3` 导入公共声明；`extension/siril/registry.py:5` 导入业务声明，`:171-181` 的 `_registered_declaration` 把公共 `DECLARATION` 适配成同一业务元数据类型，`:185` 的 `NODE_DEFINITIONS` 混合两类；仅 `extension/siril/nodes/{autostretch,asinh}.py` 从 `.._dependencies` 取公共 `NodeDefinition`，其余 `rg "from ..node_definition import NodeDefinition"` 命中 60+ 文件 | 一致（phase-03 补的这条事实成立） |
| `:5` | `NodeDefinition` 承载 ID/分组/中英文名/输入输出/参数/预览/Python backend；`LocalizedText`；`with_node_context=True` 可拿节点类并返回原生 `NodeOutput` | 【码】`astrophoto/workflow/node_definition.py:13-16`（`LocalizedText`）、`:107`（`with_node_context`）、`:154-157`（注入 `cls`）、`:180-183`（`io.NodeOutput` 直返） | 一致 |
| `:7` | 目前只有 Siril 注册表的声明接入中文资源生成 | 【码】`scripts/siril_locales.py:8,15,52`（`--check` 由 `scripts/check_node.py:58` 调用），`scripts/` 下无其他 locale 生成脚本 | 一致 |
| `:9` | 单图预览适用于一个 `IMAGE_PATH` 输入、声明参数、临时目录安全的节点；`PreviewConfig(trigger="parameter_change", candidate=...)`；候选函数签名 `(源路径, 候选 FITS 路径, 取消检查, 声明参数)` | 【码】`astrophoto/workflow/node_definition.py:18-19`（`PreviewCandidate.__call__(source, candidate, checkpoint, /, **parameters)`）、`:23-33`（`PreviewConfig` 含 `trigger`、`source_input: str = "image_path"`、`candidate`） | 一致，但**漏 `source_input`**（§4.4 项 4） |
| `:11` | AutoStretch/Asinh 保留原触发与结果语义；批处理/多图/正式结果生命周期不由单图接口推断 | 【码】`extension/siril/nodes/autostretch.py`、`asinh.py` 各自声明 `DECLARATION` 并在 `registry.py:171-181` 适配 | 一致（未逐节点核验触发语义差异，见 §8） |

### 4.3 `AGENTS.md`（82 行）交叉核对

| 位置 | 主张 | 结论 |
| --- | --- | --- |
| `:62-64` 用户可见前端 | 主 Agent 负责设计、实施、复核，UI/UX 判断不委派 | 与 `standardization.md:17`、`docs/architecture/frontend.md:111-113` 一致 |
| `:30-46` Commands | 列出 11 条开发者常用命令 | **不完整**：未列 `pnpm -C frontend test`、`check:build`、`check:proxy`、`uv run pytest tests/packaging`，而这 4 条在 `standardization.md:112-123` 与 `.github/workflows/ci.yml:27-56` 都是阻断式或发行前检查（§4.4 项 5） |
| `:52` 工程约束 | 「按最新获准设计彻底替换旧实现，禁止为历史版本保留兼容层、降级或双轨逻辑」 | 与 `node-interface.md` 只记现状、未裁决双轨的写法**一致**（文档没有为旧写法背书）；按同一约束，`astrophoto/core/error_catalog.py:103` 的 `ErrorSpec.public` 死字段应删除或接入（见 §7 R3） |
| `:60` 历史记录定位 | 「修改前搜索 `.agents/features/`（含 archive）；历史记录不自动代表当前设计」 | 与 `standardization.md:3`「不重新定义错误、日志…」的定位一致；本报告的“待决定”处置遵循此规则 |

### 4.4 不一致清单与建议文本（只建议，不修改）

1. **`standardization.md:23` 的登记主张 vs `SIRIL_GUI_ONLY`**（实现缺口，非文档错误）。建议同时改实现；文档侧可选补 1 句。建议文本：在 `:23` 句末加「（含条件表达式分支产生的码；`tests/backend/test_error_catalog.py` 只覆盖字面量首参，其余需人工登记）」。
2. **`standardization.md:132` 证明边界不全**。现文：「扫描字面量 `StorageError("...")` 首参并校验传输类别；动态码和 `mcp/src` 自有码不在这一证明范围内。」建议改为：「…；条件表达式首参、动态码和 `mcp/src` 自有码不在这一证明范围内，出现条件表达式时需人工登记并补一条类别断言。」依据 `tests/backend/test_error_catalog.py:18`（`ast.Constant` 判定）与 `extension/siril/cli.py:41`。
3. **`docs/architecture/diagnostics.md:39` 的 `outcome` 缺 `ready`**。建议改为：「`succeeded`、`ready`、`failed`、`rejected`、`denied`、`cancelled`、`partial` 等；生命周期事件（`storage.open/relocate/reset`）用 `ready` 表示就绪」。依据 `astrophoto/storage/lifecycle.py:359,509,743`。
4. **`node-interface.md:9` 漏 `source_input`**。建议改为：「通过 `PreviewConfig(trigger="parameter_change", source_input="image_path", candidate=...)` 显式提供候选函数（`source_input` 指定提供比较图的 `IMAGE_PATH` 输入，默认 `image_path`）」。依据 `astrophoto/workflow/node_definition.py:23-33`。
5. **`AGENTS.md:30-46` 命令表不完整**。建议在 `:37`「构建一次宿主前端产物」后补 `pnpm -C frontend test`、`pnpm -C frontend check:build`、`pnpm -C frontend check:proxy`，并在 `:41` 后补 `uv run pytest tests/packaging`。依据 `.github/workflows/ci.yml:27-56`、`standardization.md:112-123`。
6. **`docs/architecture/frontend.md:109` 承担了唯一技术依据但缺 2 项契约**：`docs/` 中 `rg "裸码|execution_error|exception_message"` **零命中**，而实现 `frontend/src/features/nodes/errors/state.ts:9-15` 明确「只解析 `AstroPhoto/<CODE>:` 前缀或单个大写裸码」。建议在 `frontend.md` 的「诊断、版本与节点错误边界」节补 2 句（裸码规则 + `execution_error` 字段集），以便 `NODE-ERRORS.md` 有朝一日可归档。

---

## 5. 引用扫描

命令：`rg -n "2026-12-05-01-standardization" . --glob '!*.patch'`（仓库根执行，2026-12-06）

| # | 命中位置 | 类型 | 判定 |
| --- | --- | --- | --- |
| 1 | `docs/architecture/frontend.md:109` | **唯一入链**：Markdown 链接，链接文本为「UI.md 第 2 节」，指向 `archive/2026-12-05-01-standardization/UI.md` 加锚点 `#2-节点错误与详情` | 有效：目标文件存在（`archive/.../UI.md:46` 标题 `## 2. 节点错误与详情`，锚 `#2-节点错误与详情` 成立）；`tests/packaging/test_document_navigation.py` 本轮实测 **4 passed**。**风险**：目标目录未跟踪，干净检出会断链 |

补充扫描（同一 `rg` 系列的旁证，未计入入链）：

| 位置 | 内容 | 判定 |
| --- | --- | --- |
| `.agents/features/2026-12-06_.../report-01-archive-late.md:89-107,189-193,222,247` | 标准化段落的行锚引用（`UI.md:5-37`、`NODE-ERRORS.md:5-13`、`DEV.md:86` 等） | 阶段报告内的历史引用，不构成文档门禁链接；随本轮报告保留 |
| `.agents/features/2026-12-06_.../report-01.md:94,150,227,248`、`report-01-docs-arch-dev.md:83-87` | 清点与断链记录（含旧路径 `features/2026-12-05-01-standardization/UI.md`） | 历史记录；`docs/` 侧断链已在 phase-02 由 `frontend.md:109` 改为 `archive/` 路径，`docs/development/standardization.md:17` 的裸名引用已在 phase-03 移除 |
| `.agents/features/archive/completed/refactor/2026-12-04_架构重设计与后端分层/log.md:196` | 「链接当前失效，交由主 Agent 处理」 | 已闭环（`frontend.md:109` 已指向 `archive/`） |
| 其他 6 文件名（`PRD.md`/`DEV.md`/`TEST.md`/`PI-REVIEW.md`/`NODE-ERRORS.md`）的跨目录入链 | `rg "NODE-ERRORS|PI-REVIEW"` 仅命中 `UI.md:9`（同目录内）与本 Feature 报告 | **无外部入链** |

`#L<n>` 形式引用：本目录 0 条来自 `docs/`；`docs/` 中 79 条归档 `#L<n>` 链接属于 D18 议题（`report-03.md:137`），不含本目录。
中文锚引用：仅 `#2-节点错误与详情` 1 条，有效。

---

## 6. 可删除/保留结论（逐文件）

本轮**不删除任何文件**。下表给出"若日后获得删除授权"的判定与解锁条件。

| 文件 | 结论 | 阻塞条件 | 解锁动作 |
| --- | --- | --- | --- |
| `PRD.md` | **保留**（部分已迁移） | R12（`:69-72`）的详细验收已由 `.agents/features/archive/completed/feature/2026-12-06_预览倍率与快速预览/log.md` 承接，但 `:47-56` 的用户确认范围与待预览清单仍只有本文件记录 | 把 `:47-56` 与 R12 原文作为附件或引用保留后，其余段落的长期规则已在 `docs/` |
| `DEV.md` | **保留**（部分已迁移） | `:60-63` 遗留问题、`:149-151` R12 未实现清单、`:65-139` 审查沿革均无等价载体 | 先把遗留问题与 R12 缺口迁移进活动 Feature，再把审查沿革摘要写进归档 log |
| `UI.md` | **保留**（部分已迁移） | `:46-119` 字段/裸码规则、`:144-161` 细目、`:213-221` 待预览清单无落点；且是 `frontend.md:109` 的链接目标 | 按 §4.4 项 6 把 2 项契约写进 `frontend.md`，改链接或去掉链接；`:213-221` 迁进对应 Feature 的待办 |
| `TEST.md` | **保留**（未迁移） | 一次性证据 + 未验证矩阵；`feature-lifespan` 要求这类内容留在 Feature 记录 | 归档时整篇作为附件保留，或把未验证项逐条搬进归档 log 的验收场景 |
| `NODE-ERRORS.md` | **保留**（部分已迁移） | 逐 API 证据无落点；`UI.md:9` 与 `frontend.md:109` 的说明链条依赖它 | 同 §4.4 项 6；迁移后可作为归档附件保留 |
| `PI-REVIEW.md` | **保留**（未迁移） | 34/20 项原始清单在仓库外，唯一索引 | 用户提供清单或明确「永久部分未知」后，写进归档 log 的未验证项 |

**删除候选合计：0**；已迁移（内容有等价现行载体）：`PRD.md`/`DEV.md`/`UI.md`/`NODE-ERRORS.md` 的多数段落；完全未迁移：`TEST.md`/`PI-REVIEW.md`。

**未跟踪风险（必须随提交处理）**：

- `archive/2026-12-05-01-standardization/` 为 `??` 未跟踪（`git ls-files` 为空），内容只存在于工作树。若不纳入版本控制，该目录不进仓库、不可从 Git 恢复。
- 旧路径 6 文件仍在索引内且工作树已删（` D`）。**在「删除旧路径」被提交之前**，`git show HEAD:.agents/features/2026-12-05-01-standardization/<file>` 与 `git checkout --` 仍可恢复（`report-02-a14-standardization.md` §0 已实测 6 篇归一化后与 HEAD 同内容）。一旦提交该删除，恢复路径只剩 `archive/` 副本，而它未跟踪。
- 因此：**`archive/` 目录必须与旧路径删除一起提交**，否则等于用未跟踪副本替换已跟踪副本。`report-03.md:154`、`report-03.md` §11 P0 已提出同一前置条件。

---

## 7. 是否需要新活动 Feature

**结论：需要**。已创建 `.agents/features/archive/paused/refactor/2026-12-06_错误码与契约一致性/log.md`（唯一新增文件）。

判定依据：

1. `PRD.md:9` 是**用户已确认**（`PRD.md:48`「用户已确认 R1–R8 的方向」）的验收条件：「生产 `StorageError` 字面量码有登记」。该条件当前**不成立**（§3 项 A），且没有任何活动 Feature 承接，只活在未跟踪的归档副本里。符合 `guide_prompt-phase-04.md` 步骤 2「把已确认未实现需求提取为活动 Feature」。
2. 其余候选（门禁覆盖条件表达式、`ErrorSpec.public` 死字段、`outcome` 枚举）都需要一次工程判断，且有可观察验收，但没有产品语义争议——放入同一 Feature 的「候选、待决定」项比塞进 `docs/` 更合适。
3. 未新建 Feature 的内容与理由：
   - **R12 公共节点预览控制**（`PRD.md:69-72`、`DEV.md:149-151`、`TEST.md:90-92`）及其扩展决定（1/16 档位、统一倍率、随工作流保存、默认 1/2、单节点分别触发预览/正式处理、参数变更自动刷新）**不放入**「错误码与契约一致性」，它属于预览功能。已由并行 lane 同日创建的活动 Feature `.agents/features/archive/completed/feature/2026-12-06_预览倍率与快速预览/log.md` 承接（其 R1–R6 覆盖上述决定），本 lane 不重复创建；docs 侧已有简短状态 `docs/domains/workflow.md:10`、`docs/domains/siril.md:106`。
   - **界面未经用户预览**（`UI.md:213-221`、`B4`）与 **PI 34/20 项证据缺口**（`C1`）不构成开发需求，前者是验收状态，后者缺外部证据；只在本报告 §6 与 `report-02-a14-standardization.md` §3 保留，不建 Feature。

新 Feature 的需求与待决清单（写入其 `log.md` 的「当前需求」与「方案与决策」）：

| 编号 | 需求 | 状态 |
| --- | --- | --- |
| R1 | 生产 `StorageError` 字面量码全部登记进 `astrophoto/core/error_catalog.py` 并归入正确类别（含条件表达式分支产生的码） | 已确认未实现 |
| R2 | 错误码登记门禁覆盖条件表达式首参，或明确要求人工登记并补类别断言 | 候选、待决定 |
| R3 | `ErrorSpec.public` 无消费者：删除该字段，或说明其预期用途并接入 | 候选、待决定 |
| R4 | 日志 `outcome` 取值与 `docs/architecture/diagnostics.md:39` 枚举一致（`ready`） | 候选、待决定 |
| R5 | 错误对象契约的文档表述与代码一致（`message` 只是构造参数，仅 `str(error)`） | 已确认、已实现（phase-03），待验证 |

---

## 8. 未覆盖与限制

1. **未运行任何测试或构建**：`pytest`（backend/integration/packaging/mcp）、`ruff`、`pnpm typecheck/lint/test/build/check:*`、`tests/backend/test_error_catalog.py`、`tests/backend/test_siril.py` 全部未执行；`TEST.md:55-66` 的 1032/383/32/386 未复核。
2. **文档门禁只跑了 1 个用例文件**：`tests/packaging/test_document_navigation.py` 4 passed（写入本报告与 Feature 日志后）；未运行 `tests/packaging` 其余 7 个文件（含已知的 `fits.emptyFolder` 失败）。§5 的链接/锚点判定除 pytest 覆盖范围外为静态核对。
3. **未验证真实宿主**：未启动 8188，未复核 `POST /diagnostics/export`、`GET /status` 实际响应，未复核节点错误详情、任务面板、通知、版本提示点的界面行为。
4. **未验证真实 Siril / 真实 MCP 客户端 / 非 Windows / 7 天日志容量。**
5. **未逐节点核验** `node-interface.md:11` 的「AutoStretch/Asinh 保留原有触发与结果语义」：只确认两节点声明存在与注册表适配方式，未比较候选预览触发与正式结果写入的差异。
6. **未核实** `AGENTS.md:30-46` 之外是否还有其他命令清单（如 `docs/development/testing.md`、`setup-and-testing.md`）需要同步；本 lane 只核对了 `standardization.md`。
7. **未读**：`report-02` 其余 15 份子报告中与标准化无关的段落；`PI-REVIEW.md:3` 提到的仓库外 Pi 会话清单（不可获得）。
8. **模型标识**：无法从运行环境读取，按前序披露记录，确切 id 需主 Agent 核对。
9. 本轮未修改 `docs/`、`AGENTS.md`、代码、前端、测试；未删除、未移动任何文件；未做 git 操作。

SELFAUDIT: 6/6 源文件全文逐行重读（607 行）；3 处偏差均给出代码路径:行号 + 文档路径:行号 + 责任判定，并修正 a14 对 `public` 字段影响的高估；`standardization.md` 12 项、`node-interface.md` 5 项、`AGENTS.md` 4 项逐条对照代码；引用扫描全仓执行，入链 1 条且锚点有效；仅运行 `tests/packaging/test_document_navigation.py`（4 passed），未运行业务测试/构建/真实宿主；仅写入本报告 + 新建 1 个活动 Feature 的 `log.md`。

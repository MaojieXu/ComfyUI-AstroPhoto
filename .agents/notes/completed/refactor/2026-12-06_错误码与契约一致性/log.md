# 错误码与契约一致性

## 当前状态

- 当前状态为活动。2026-12-09 按用户确认恢复，由[全业务错误通知与日志接入](../../../completed/feature/2026-12-09_全业务错误通知与日志接入/log.md)承接。下文保留暂缓前的调查和验收记录。
- 状态：活动；需求已记录，**未实施**。来源为第四阶段标准化域的调查结论（[report-04-standardization.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-04-standardization.md)）。
- 目标：让错误码登记、错误对象契约与日志取值枚举三者与文档主张一致，先补实现缺口，再决定是否加门禁。
- 范围：`astrophoto/core/error_catalog.py`、`extension/siril/cli.py` 的码登记、`tests/backend/test_error_catalog.py` 的覆盖范围、日志 `outcome` 取值与 [诊断契约](../../../../../docs/modules/diagnostics.md) 的枚举。不含前端交互、不含预览倍率（属预览功能）。
- 当前进度：仅完成调查与需求登记；没有代码、测试或文档改动。
- 剩余工作：R1（登记 `SIRIL_GUI_ONLY`）待实施；R2–R4 待决定；R5 待验证。
- 待决定事项：R2 门禁是否覆盖条件表达式；R3 `ErrorSpec.public` 删除还是接入；R4 `ready` 改文档还是改实现。

## 当前需求
- R1（**已确认未实现**）：生产 `StorageError` 字面量码全部登记进 `astrophoto/core/error_catalog.py`，并归入正确类别、HTTP 状态与日志级别；条件表达式分支产生的码同等适用。
  - 依据：原 `archive/2026-12-05-01-standardization/PRD.md:9`（历史标识；副本见 `.agents/features/paused/research/2026-12-06_标准化历史验证台账与Pi审查缺口/evidence/standardization-PRD.md:9`，用户已确认的验收条件「生产 `StorageError` 字面量码有登记」）、`PRD.md:48`、[诊断契约](../../../../../docs/modules/diagnostics.md) 错误契约段、`docs/development.md` 的登记规则。
  - 现状违反：`extension/siril/cli.py:41` 抛出 `SIRIL_GUI_ONLY`，`astrophoto/core/error_catalog.py:57-62` 的 `EXTERNAL` 集合没有该码，`spec_for` 回落 `input`/`WARNING`。
- R2（**候选、待决定**）：登记门禁要么覆盖条件表达式首参，要么在文档中明确「条件表达式需人工登记」并补一条类别断言。
  - 依据：`tests/backend/test_error_catalog.py:18` 只收 `ast.Constant`，`ast.IfExp` 被静默跳过；行为测试 `tests/backend/test_siril.py:1598-1605` 只断言抛出的码字符串。
- R3（**候选、待决定**）：`ErrorSpec.public` 当前没有任何读取点；删除该字段，或说明预期用途并接入调用方。
  - 依据：`astrophoto/core/error_catalog.py:96-104`（定义与 `_group` 赋值），`astrophoto/`、`extension/`、`nodes/`、`mcp/src/` 无 `.public` 读取；`AGENTS.md:52`「按最新获准设计彻底替换旧实现…禁止为历史版本保留兼容层」支持删除无消费者的旧字段。
- R4（**候选、待决定**）：日志 `outcome` 的取值集合与文档枚举一致。
  - 依据：`astrophoto/storage/lifecycle.py:359,509,743` 写 `outcome="ready"`；[诊断契约](../../../../../docs/modules/diagnostics.md) 的 `outcome` 枚举列 `succeeded/failed/rejected/denied/cancelled/partial`，无 `ready`。
- R5（**已确认、已实现，待验证**）：错误对象契约的文档表述必须与代码一致——`message` 只是构造参数，只作 `str(error)`，不单独保存为属性；结构化细节在 `details`。
  - 依据：`astrophoto/core/errors.py:8-12`；文档已在第三阶段改述为一致（`docs/architecture/diagnostics.md` 错误契约段、`docs/development/standardization.md:23`）。

## 方案与决策
- 已确认：本 Feature 只处理错误码与契约一致性；预览倍率、1/16 档位、单节点快速预览等已确认需求属预览功能，由 `.agents/features/completed/feature/2026-12-06_预览倍率与快速预览/log.md` 承接，不并入本 Feature。
- 建议方案（未决定）：R1 在 `EXTERNAL` 增加 `SIRIL_GUI_ONLY`，并让 `tests/backend/test_error_catalog.py` 收集 `ast.IfExp` 的常量分支；R2 与 R1 同批实施，避免同类码再漏检。
- 待决定：R4 只改文档（补 `ready`），还是把三处调用统一为 `succeeded`（属契约变更，需改调用方与断言）。
- 待决定：R3 删除 `public` 字段，或保留并说明用途；删除不改变行为，但需确认没有外部使用者依赖该字段。
- 原有依据留档：`archive/2026-12-05-01-standardization/`（`PRD.md`、`DEV.md`、`TEST.md`、`NODE-ERRORS.md`、`UI.md`、`PI-REVIEW.md`）为未跟踪副本，删除前必须先纳入版本控制；旧路径的 6 个文件在工作树中已删除但仍在索引内，提交该删除前仍可用 `git show HEAD:` 恢复。

## 验收场景
### S1：`SIRIL_GUI_ONLY` 按外部程序失败分类（关联 R1）
- 前置条件：`extension/siril/cli.py` 的 `executable(value)` 对名为 `siril`/`siril.exe` 的现存文件抛错。
- 操作与输入：调用 `spec_for("SIRIL_GUI_ONLY")`；并调用 `bundle.software.save(<存在且名为 siril.exe 的路径>)`。
- 预期结果：`spec_for("SIRIL_GUI_ONLY")` 返回 `category == "external"`、`http_status == 422`、`level == "ERROR"`；保存路径抛出的 `StorageError.code == "SIRIL_GUI_ONLY"`，HTTP 响应保持 422；前端 `errors.SIRIL_GUI_ONLY` 仍可解析。
- 当前验证：**未执行**（本轮只读）。验证方式：`uv run pytest tests/backend/test_error_catalog.py tests/backend/test_siril.py -q`。

### S2：未登记的生产码会让门禁失败（关联 R1、R2）
- 前置条件：准备一处条件表达式首参的新 `StorageError(...)` 调用（可临时注入后回退）。
- 操作与输入：运行 `tests/backend/test_error_catalog.py`。
- 预期结果：未登记的码被门禁报出，包含条件表达式分支产生的码；回退注入后恢复通过。
- 当前验证：**未执行**。

### S3：错误对象契约与文档一致（关联 R5）
- 前置条件：构造 `StorageError("INVALID_REQUEST")` 与 `StorageError("INVALID_REQUEST", "short text")`。
- 操作与输入：检查 `hasattr(exc, "message")`、`str(exc)`、`exc.details`。
- 预期结果：两种构造都没有 `message` 属性；`str(exc)` 分别为 `INVALID_REQUEST` 与 `short text`；`details` 原样保留；文档中的描述与此一致。
- 当前验证：**未执行**（第三阶段只核对了代码与文档文本，未运行断言）。

### S4：日志 `outcome` 与枚举一致（关联 R4）
- 前置条件：隔离数据根，触发一次 `storage.open`、一次 `storage.relocate`。
- 操作与输入：读取 `runtime/logs/host/*.jsonl` 中 `event` 为 `storage.open`/`storage.relocate` 的 `finished` 记录。
- 预期结果：`outcome` 取值出现在权威文档的枚举里（当前实现写 `ready`，文档未列）。
- 当前验证：**未执行**。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-12-06_错误码与契约一致性/log.md`｜建立活动 Feature，登记 R1–R5 与验收场景；未改代码、测试或文档。
- 2026-12-06｜新增（关联）｜`.agents/features/active/research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-04-standardization.md`｜本 Feature 的需求来源：标准化域 3 处契约偏差核对与文档一致性结论。

- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-12-06_错误码与契约一致性/evidence/node-error-fields.md`｜迁入标准化目录 UI.md 第 2 节的节点错误字段表、解析规则与诊断时间窗；该规格的展示面证据登记在此，避免随旧目录删除而丢失。

## 关键变化

- 2026-12-09 恢复原日志及附件。由新版逐项核对错误码、登记门禁、错误字段使用者和日志结果枚举。历史 S4 的 JSONL 验证改用统一诊断的 SQLite 投影。

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-06：由第四阶段标准化域调查发现「生产 `StorageError` 字面量码有登记」这一用户已确认验收条件（`archive/2026-12-05-01-standardization/PRD.md:9`）当前不成立——`SIRIL_GUI_ONLY`（`extension/siril/cli.py:41`）未进 `astrophoto/core/error_catalog.py`，回落为 `input`/`WARNING`；建立本 Feature 承接，未实施修复。
- 2026-12-06：确认该缺口未被门禁拦住的原因是 `tests/backend/test_error_catalog.py:18` 只采集 `ast.Constant` 首参；行为测试只断言抛出的码字符串。列为 R2 候选。
- 2026-12-06：确认 `StorageError.message` 的文档偏差已在第三阶段修正为「构造参数、只作 `str(error)`」，与 `astrophoto/core/errors.py:8-12` 一致；R5 转为待验证。
- 2026-12-06：确认 `ErrorSpec.public` 无读取点，且日志 `outcome` 存在文档未列的 `ready` 取值；分别列为 R3、R4 候选，均未决定。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）

- 归档日期与去向：2026-12-10，`active/refactor/2026-12-06_错误码与契约一致性` → `completed/refactor/2026-12-06_错误码与契约一致性`。归档前状态：活动、需求已记录但未实施；2026-12-09 由已完成的全业务错误通知与日志接入恢复承接。。
- 目标与当前方向：让错误码登记、错误对象契约与日志取值枚举三者与文档主张一致，先补实现缺口再决定是否加门禁；仍属现行诊断契约方向。
- 已完成与证据：仅完成调查与需求登记（R1–R5），来源见 `research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-04-standardization.md`；复核证据见 [evidence/node-error-fields.md](evidence/node-error-fields.md)。无代码、测试或文档改动。
- 未完成与已知问题：R1 登记 `SIRIL_GUI_ONLY` 未实施；R2 门禁是否覆盖条件表达式、R3 `ErrorSpec.public` 删除还是接入、R4 `ready` 改文档还是改实现均未决定；R5 未验证。
- 未执行验证：`tests/backend/test_error_catalog.py` 覆盖范围未按 R1–R5 复核，未运行针对性测试；未做真实宿主验证。
- 承接：后续承接待定。

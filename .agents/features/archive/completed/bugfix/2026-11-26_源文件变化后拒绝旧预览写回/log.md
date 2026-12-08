# 源文件变化后拒绝旧预览写回

## 当前状态

- 状态：已完成（2026-12-06 本阶段实测通过集成测试）。
- 目标：节点输入文件在预览或写回前被替换时，旧预览不得被当作当前结果，写回与对照被拒并返回来源变化。
- 范围：输入指纹校验、预览失效错误码、写回前的重核。
- 当前进度：实现存在且通过集成测试；本轮实际运行。
- 剩余工作：无（本场景范围内）。
- 待决定事项：无。

## 当前需求

- R1（已确认 2026-11-26）：每轮基于同一份输入；上游输入改变后旧结果不得继续用于比较或写回。来源：历史记录 2026-11-25-07 的 PRD.md 第 71-76 行与 TECH 的 PreviewExpired/SourceChanged 错误约定。
- R2（已确认）：结果过期或与当前输入失配时标注原因，不只返回旧图。
- R3（已确认）：输入变更使旧输入引用失效，需重新 inspect。
- R4（已确认）：后台处理开始前复核预期指纹，拒绝已替换的源。

## 方案与决策

- 实现：输入引用绑定源指纹；对照与写回前重核指纹，失配返回 SOURCE_CHANGED（astrophoto/core/error_catalog.py 的 CONFLICT 集合内），预览过期返回 PREVIEW_EXPIRED。
- 取舍：宁可拒绝也不复用旧预览，避免把 A 文件的调参结果写回 B 文件的输入。

## 验收场景

### S1：输入被替换后拒绝旧预览（关联 R1~R4）
- 前置条件：已完成一轮预览并获得结果引用。
- 操作与输入：覆盖输入文件内容，再以原输入引用请求对照与写回。
- 预期结果：对照返回 SOURCE_CHANGED；写回被拒；不返回过期图像冒充当前结果。
- 当前验证：已执行。`pytest tests/integration/test_canvas_api.py -q -p no:cacheprovider` 得 22 passed，test_agent_tunes_and_reads_current_canvas_result 在改写源文件后断言返回 SOURCE_CHANGED。
- 未覆盖项：真实 Siril 运行中替换文件的迟到结果；预览缓存清理后的错误文案。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q tests/integration/test_canvas_api.py -p no:cacheprovider` 退出码 0，22 passed；`test_agent_tunes_and_reads_current_canvas_result`（`tests/integration/test_canvas_api.py:307`）在重写源文件后断言 `compare` 返回 `error.code == SOURCE_CHANGED`。写回前的来源重核另由 `.venv/Scripts/python.exe -m pytest -q tests/backend/test_siril.py::test_cli_provenance_rejects_changed_or_replaced_input -p no:cacheprovider` 退出码 0 覆盖（1 passed，`NodeTuning._validate_provenance` 与 `inspect` 在源被替换后报 `SOURCE_CHANGED` 并拒绝提供 `input_ref`）。实现位置：`astrophoto/workflow/preview/{inspection,candidates,stretch}.py`、`astrophoto/storage/manager.py`；`astrophoto/api/**` 已随 2026-12-06 模块划分迁到 `astrophoto/workflow/` 与各领域 `routes.py`。未覆盖项不变。

## 影响文件

- 2026-12-06｜新增｜.agents/features/archive/completed/bugfix/2026-11-26_源文件变化后拒绝旧预览写回/log.md｜单一异常场景完成归档。
- 未改动：astrophoto/workflow/preview/**、astrophoto/api/**、mcp/src/astrophoto_mcp/tools/node_tuning.py、tests/integration/test_canvas_api.py。

## 关键变化

- 2026-12-06：从旧 Feature 2026-11-25-07-agent-knowledge-software 的 FR-chat3-005 拆出异常场景（对应原审查 F05 修复）。判为完成：需求已确认，当前版本有对应该场景的实测通过的集成测试。

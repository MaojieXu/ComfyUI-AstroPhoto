# 校准批量绑定与部分失败

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：一个主帧对多个子帧组批量绑定或解除，逐项回执，单项业务失败不撤销其他项。
- 当前进度：批量入口逐组独立事务执行并捕获业务错误，单组入口同时保留。
- 剩余工作与待决定：无。范围外：同类型替换的令牌语义见 `2026-11-22_同类型校准新绑定替换旧绑定`。

## 当前需求

- R1（已确认，`docs/domains/assets.md:55`）：「素材批量编辑和删除逐项执行并返回各自结果，单项业务失败不撤销其他成功项」；校准绑定批量沿用同一口径。
- R2（已确认，`docs/domains/assets.md:66-68`）：预检只读取，提交在写事务内重新核对确认令牌。
- R3（已确认，历史 PRD R2）：批量只提交一个主帧，多个子帧组共享同一主帧。

## 方案与决策

- 批量实现在 `astrophoto/assets/catalog/service.py:255-288`：按 `collection_ids` 或 `collection_names` 逐个开启独立会话，预览用读事务、提交用写事务。
- 每项 `StorageError` 被捕获后写成 `{"error": code}` 项，循环继续（同文件 `:283-285`），因此失败面只影响该项，其余项保持已提交结果。
- 单项令牌放在 `confirmation_tokens` 映射里按选择键取用，缺令牌或失配由 `verify_binding_token` 拒绝（同文件 `:222`）。
- HTTP 入口为 `POST /catalog/calibration-bindings/batch`（`astrophoto/assets/catalog/routes.py:109`）。

## 验收场景

### S1：批量绑定与解除逐项回执（关联 R1、R2、R3）

- 前置条件：两个子帧组（其一帧类型可绑定目标主帧，其二不可）与一个 Bias 主帧。
- 操作与输入：对两组提交批量绑定预检，再带各项令牌提交；随后对同两组提交批量解除。
- 预期结果：回执逐项给出比较结果与令牌；不可绑定的组返回 `INVALID_CALIBRATION_MASTER`，另一组绑定成功；解除回执逐项给出 `bound` 与令牌。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_catalog_preset_collection.py tests/backend/test_projects.py` → **19 passed**。其中 `test_replacement_batch_partial_failure_and_unbind` 覆盖批量部分失败与解除，`test_confirmation_detects_intervening_binding_and_batch_partial_failure` 覆盖提交期重新核对。
- 未覆盖项：HTTP 层没有该路由的集成用例，是成功路径覆盖门禁的 8 条缺项之一；回执形状只在域内与 MCP 用例里核对。

- 2026-12-07 复核（第七阶段 C3）：四个 backend 文件合并运行 → 19 passed，退出码 0；`test_replacement_batch_partial_failure_and_unbind` 与 `test_confirmation_detects_intervening_binding_and_batch_partial_failure` 断言逐项回执、令牌失配与部分失败。HTTP 批量路由仍无集成用例（日志已记）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_校准批量绑定与部分失败/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜规则与用例都在源码内，无单属附件。

## 关键变化

- 2026-12-05（历史）：绑定/解除从单组入口扩展为批量入口，逐项独立事务。
- 2026-12-06（本轮）：从聚合归档日志 `2026-12-01_素材设备HTTP分层` 与 `2026-12-05-03-library-integration` 中拆出单一场景，复跑两条批量用例通过后按已完成归档；HTTP 覆盖缺口单独留给覆盖门禁场景。

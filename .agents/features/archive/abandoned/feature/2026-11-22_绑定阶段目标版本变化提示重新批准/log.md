# 绑定阶段目标版本变化提示重新批准

## 当前状态
- 状态：归档 / 已放弃（2026-11-23 用户确认舍弃逐组批准，2026-12-06 归档）。
- 目标（原）：组已批准且复制完成，绑定前目标素材被改名导致版本不符时，回执为 `binding_failed` 且带 `requires_new_approval: true`，重试入口保留。
- 进度：该状态字段与提示逻辑随分组提案能力一起移除，全仓无 `requires_new_approval`。
- 剩余工作：无。待决定：无。

## 当前需求
- R1（已废弃）：绑定阶段复核目标版本；版本变化时报 `binding_failed` 并标记需要重新批准。
- R2（已废弃）：不需要重新批准的失败仍可直接重试，两者按字段区分。
- R3（现行）：绑定阶段版本冲突在素材层以 `REVISION_CONFLICT` 表达，重试由用户在素材详情触发。

## 方案与决策
- 放弃依据：用户 2026-11-23 舍弃逐组批准与提案，`requires_new_approval` 字段随实现删除，历史 SPEC-001 C 条款失效。
- 历史判据：TC-117-C 与归档测试报告 §6.1 记录该字段的通过结论；`evidence/DEV_118_FIX_INPUTS.json` 是修复批次文件摘要清单，用于界定「原审查清单已不再覆盖这些文件」。
- 现行替代：绑定失败保留已发布结果并可重试，见「入库后校准绑定失败保留结果并可重试」场景；修订号冲突由绑定提交重新核对令牌。

## 验收场景
### S1（已放弃）：绑定前目标改名触发重新批准（关联 R1、R2）
- 前置条件：组已批准并完成复制，绑定前目标素材被改名。
- 操作与输入：执行绑定；随后重试绑定。
- 预期结果（历史）：首次返回 `binding_failed` 且 `requires_new_approval` 为真；重试入口保留，不丢已复制文件。
- 当前验证：不适用。能力已删除；历史证据为 `evidence/RUN-002` 共享批次中的 `test_binding_version_conflict_flags_new_approval_and_keeps_retry`（`Pass Full`）。
- 未覆盖项：不适用。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/abandoned/feature/2026-11-22_绑定阶段目标版本变化提示重新批准/log.md｜单一场景放弃归档。
- 2026-12-06｜搬入｜evidence/DEV_118_FIX_INPUTS.json｜修复批次 25 项文件摘要与 `reviewed_manifest_sha256`，界定原清单覆盖范围。
- 2026-12-06｜引用｜.agents/features/archive/abandoned/feature/2026-11-22_MCP待批导入提案有效期与队列上限/evidence/RUN-002/backend-integration.xml｜共享逐用例证据（未复制第二份）。

## 关键变化
- 2026-12-06：由旧 Feature `2026-11-22-02-equipment-image-data-integration`（SPEC-001 C、TC-117-C、测试报告 §6.1）迁出（源场景 SC-L2-30）。判为放弃：字段与提示逻辑随逐组批准能力删除，现行绑定版本语义由素材层修订号承接。

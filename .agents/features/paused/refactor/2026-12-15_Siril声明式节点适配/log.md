# Siril 声明式节点适配

## 当前状态

2026-12-15 用户决定延后 Siril 适配。本项从 [Workflow 与声明式节点架构重构](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md) 的 Phase 4 拆出，状态为暂缓。保留[完整迁移计划](plan.md)，本轮未实施迁移。

## 需求背景

公共声明、Core 预览和在线工具已在前一 Feature 实施。隔离 Python 节点的验证不能替代 Siril 软件实测。

## 当前需求

恢复时按 [Phase 1 迁移基线](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/phase1/migration-map.md) 重新清点 66 项能力，覆盖原 64 项私有声明及 2 项旧公共声明。迁入新接口，清理旧声明、专用预览和失效入口。

## 方案与决策

用户明确恢复后，先核对当时源码、软件版本及[既有未决项](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/phase3-test/review.md)，按原计划 4.1–4.9 执行。保留单次登记、软件环境解耦、公共预览和正式 FITS 交付约束。

## 验收场景

- 按[迁移验收](plan.md#测试场景与验收)逐项核对声明、运行结果、错误和派生物，补真实 Siril CLI、浏览器与发行验证。未执行。
- 承接[跨阶段 Closure](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/closure/plan.md) 中依赖 Siril 的回归和审查，参照[原矩阵](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/closure/test-matrix.md)。未执行。

## 影响文件

- `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase4/plan.md` → `.agents/features/paused/refactor/2026-12-15_Siril声明式节点适配/plan.md`。
- 新增 `.agents/features/paused/refactor/2026-12-15_Siril声明式节点适配/log.md`。原设计、清单及其他阶段证据留在已归档 Feature。

## 关键变化

2026-12-15 单独暂缓 Siril，保留迁移设计及恢复入口。未修改软件实现。

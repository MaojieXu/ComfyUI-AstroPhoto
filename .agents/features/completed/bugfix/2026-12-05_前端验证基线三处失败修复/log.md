# 前端验证基线三处失败修复

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动 / 未验证（bugfix）。
- 目标：修复与当前行为不同步的前端验证基线：扩展数量边界、本地化字典合并、代理检查的扩展集合断言。
- 进度：`frontend/scripts/check-proxy.mjs` 已按 5 个扩展做集合断言；本地化用例与扩展边界用例的期望已同步到当前注册面。
- 剩余工作：跑一次 typecheck、lint、完整组件用例与 `check:proxy`，确认修复在当前工作树仍成立。
- 待决定：无。

## 当前需求
- R1：修的是测试/检查与行为不同步，不是源码运行失败；不得为了通过而删减已注册扩展（已确认，2026-12-05 基线结论）。
- R2：扩展集合为 5 个：`AstroPhoto.ScientificNodes`、`AstroPhoto.DeclaredPreviews`、`AstroPhoto.Sidebar`、`AstroPhoto.Siril`、`AstroPhoto.NodeErrors`（已确认，当前注册面）。
- R3：本地化用例必须合并 MCP 字典后再断言键对称，`mcp.*` 不误报缺失（已确认）。
- R4：修复后全量前端用例通过、`check:proxy` 通过（已确认，验收口径）。

## 方案与决策
- 处理方向：同步期望到真实行为（5 个扩展、MCP 字典合并），不机械删除扩展或放宽断言（历史决策，2026-12-05 实施阶段第 1 步）。
- 失败复现顺序：先复现再修正，避免把未观察到的失败当成已修（历史决策）。
- 与检查脚本的关系：`check-proxy.mjs` 用集合断言而不是计数，减少新增扩展时的重复维护（历史决策）。

## 验收场景

### S1：扩展集合与代理检查（关联 R2、R4）
- 前置条件：前端可构建、`check:proxy` 环境可用。
- 操作与输入：`node frontend/scripts/check-proxy.mjs`；查看断言中的扩展名列表。
- 预期结果：检查等待并断言 5 个扩展名，全部资源 200，无页面错误；失败时给出具体缺失名。
- 当前验证：静态执行。本次读到 `frontend/scripts/check-proxy.mjs` 等待 `extensions.length === 5` 并深比较 5 个扩展名。脚本本身未运行（不并行跑构建/浏览器检查）。
- 未覆盖项：脚本运行结果、宿主资源加载。

### S2：本地化与边界用例（关联 R3、R4）
- 前置条件：同上。
- 操作与输入：`pnpm -C frontend exec vitest run`（含 `Localization`、`BundleBoundary`）。
- 预期结果：本地化用例合并 MCP 字典后无缺失键；边界用例按 5 个扩展断言且提供生命周期响应；全量用例通过。
- 当前验证：未执行。`Localization.test.ts`、`BundleBoundary.test.ts` 存在，本轮未运行；历史记录称修复后全量通过，属旧版本结论。
- 未覆盖项：当前工作树的用例计数与失败清单。

## 影响文件
- 2026-12-06｜新增｜.agents/features/paused/bugfix/2026-12-05_前端验证基线三处失败修复/log.md｜拆出的单一场景记录。
- 2026-12-06｜无代码变更｜frontend/scripts/check-proxy.mjs、frontend/tests/components/{BundleBoundary,Localization}.test.ts｜仅记录现状。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的实施阶段 1 与基线复现表拆出。判定未验证：修复已落在源码，本轮未执行任何前端命令。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/bugfix/2026-12-05_前端验证基线三处失败修复` → `completed/bugfix/2026-12-05_前端验证基线三处失败修复`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：扩展数量边界、本地化字典合并与代理检查仍是前端检查基线。
- 已完成与证据：本文件记录 `frontend/scripts/check-proxy.mjs` 的 5 扩展集合断言与用例期望同步。
- 未完成与遗留：未在当前工作树复跑
- 未执行验证：typecheck、lint、完整组件用例与 check:proxy 未运行
- 承接：后续承接待定

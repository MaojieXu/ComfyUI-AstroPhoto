---
name: implementation
description: 已明确获准的复杂实施、跨端改动和迁移。复用已有计划，只调查和交付变化。
---

# 实施与整合

简单改动按目录规则直接完成。复杂任务先核对[本轮授权与恢复范围](../../../AGENTS.md#沟通与协作)，沿用已确认的决定和有效证据。

## 模块交付与测试

按[测试准入](../../../docs/testing/design.md#测试准入)判断需要哪种证据。仅在需要设计或调整用例时使用 [test-design](../test-design/SKILL.md)。

## 实施步骤

1. **查差异**。核对 Git 基线与未提交改动。按[增量探查](../../../docs/development.md#增量探查)读取完整相关上下文，明确正式入口、预期结果、失败后的状态及最小反例。改动宿主调用时，只补核对设计尚未覆盖的[宿主行为](../../../docs/frontend/development.md#宿主扩展与节点)。
2. **确定范围和名称**。从用户操作追到[实际消费者](../../../docs/development.md#公共协议替换)和测试，确定本批文件、公共名称及须保留的外部字段。跨端验证沿用验收编号和[最小反例](references/integration.md#最小反例)。
3. **先验证一条链路**。从正式入口接通一个代表性调用，立即按[代码质量](../../../AGENTS.md#代码质量)核对声明、调用和配套测试的命名及职责说明。Python 定向检查受影响文件，前端定向 lint 并对照[命名规范](../../../docs/standards/naming.md#前端历史基线治理)核实历史抵扣。先修正本批命名和调用不一致，再向其他消费者推广。已有稳定链路复用有效证据。
4. **扩展与整合**。获准并行时按[契约与分工](../../../docs/development.md#契约与分工)和[派工模板](../../../docs/development.md#实施派工模板)分批交接，按需查[协作示例](references/agent-communication.md)。同步消费者、测试、说明和产物，清理被替代的分支。文案变化执行[翻译检查](../../../docs/development.md#文案归属)。
5. **验证与交付**。按[执行与复测](../../../docs/testing/execution.md#执行与复测)合并检查并清理临时材料。范围有疑问时用[执行入口](../../../docs/testing/execution.md#本地分级入口)的 `--plan` 核对选择。后端依赖或测试归属调整时执行[架构检查](../../../docs/backend/architecture.md#架构检查)，打包变化按[发行验证](../../../docs/testing/integration.md#发行验证)区分合成反例与实包结果。按[计划核销](../../../docs/development.md#计划核销与交付)报告结果、警告和缺口。

## 专项入口

沿用已确认的风险取舍。未改变契约或实际后果时，不把评审建议、测试注入或已接受风险变成新增保护。涉及热路径且已获测量授权时，按[性能分析](../performance-analysis/SKILL.md)核对数据契约、同口径基线和已完成的探查。纯测量任务只改获准的测试探针。持续优化时本流程只完成当前候选，专项验证后将差异、结果和缺口交回[优化循环](../performance-analysis/SKILL.md#持续优化循环)裁决。

只在对应问题出现时读相关小节。前端交互查[前端](references/frontend.md)，多入口或重试查[跨端](references/integration.md)，替换及批量路径变更查[迁移](references/refactor.md)。有可用证据时跳过重复探查。

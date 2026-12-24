---
name: implementation
description: 已明确获准的复杂实施、跨端改动和迁移。复用已有计划，只调查和交付变化。
---

# 实施与整合

按[代码质量](../../../AGENTS.md#代码质量)和[命名规范](../../../docs/standards/naming.md)执行。涉及命名、职责说明或调用契约时，按授权范围运行 `uv run --no-sync python scripts/check_standards.py`。结构分析只用于查看调用关系与非行数指标。

简单改动按目录规则直接完成。复杂任务先确认本轮[授权](../../../AGENTS.md#沟通与协作)、用户纠正和当前批次。已确认的目标、设计、路径和测试证据直接复用，只有冲突或实质变化时重开相关决定。

1. **查差异**。核对 Git 基线与未提交改动。按[增量探查](../../../docs/development.md#增量探查)读取完整相关上下文，明确正式入口、预期结果、失败后的状态及最小反例。改动宿主调用时，只补核对设计尚未覆盖的[宿主行为](../../../docs/frontend/development.md#宿主扩展与节点)。
2. **划范围**。替换公共协议时先[核对消费者](../../../docs/development.md#公共协议替换)。沿用验收编号，按 [test-design](../test-design/SKILL.md) 将[最小反例](references/integration.md#最小反例)落实到受影响的用例，复用设计阶段已有判断。默认单人，评审授权不能代替实施授权。获准分工后，主 Chat 按[契约与分工](../../../docs/development.md#契约与分工)确认依赖，按[派工模板](../../../docs/development.md#实施派工模板)分批派发。涉及依赖交接或契约调整时按[协作通信](../../../docs/development.md#协作通信)处理，按需查[多方协作示例](references/agent-communication.md)。
3. **实现**。新协议、Demo 或共享探针先打通一条最小真实链路，按[契约与分工](../../../docs/development.md#契约与分工)扩展。复用稳定接口，按[命名规范](../../../docs/standards/naming.md)组织代码。合并同文件改动，清理本次被替代的分支，同步消费者、测试、说明和产物。文案变化执行[翻译检查](../../../docs/development.md#文案归属)。
4. **验证**。按交接的[验证范围](../../../docs/testing.md#选择验证范围)和执行分工合并检查。缺少交接时按[设计模式](../feature-design/SKILL.md#选择深度)补齐缺省项。按[执行与复测](../../../docs/testing/execution.md#执行与复测)核对结果、警告和未执行项。后端依赖或测试归属调整时执行[架构检查](../../../docs/backend/architecture.md#架构检查)，打包变化按[发行验证](../../../docs/testing/integration.md#发行验证)区分合成反例与实包结果。
5. **交付**。对照[根规则](../../../AGENTS.md#主-chat-与业务交付)处理评审和验收。按原计划合并报告实际结果、偏差、复用证据、未测项及必要命令。用户没要求的阶段不自动启动。

## 专项入口

沿用已确认的风险取舍。未改变契约或实际后果时，不把评审建议、测试注入或已接受风险变成新增保护。涉及热路径且已获测量授权时，按[性能分析](../performance-analysis/SKILL.md)核对数据契约、同口径基线和已完成的探查。纯测量任务只改获准的测试探针。持续优化时本流程只完成当前候选，专项验证后将差异、结果和缺口交回[优化循环](../performance-analysis/SKILL.md#持续优化循环)裁决。

只在对应问题出现时读相关小节。前端交互查[前端](references/frontend.md)，多入口或重试查[跨端](references/integration.md)，替换及批量路径变更查[迁移](references/refactor.md)。有可用证据时跳过重复探查。

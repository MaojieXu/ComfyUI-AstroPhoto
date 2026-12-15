# Phase 1 · 节点架构与执行系统

[开发总览](../plan.md) · [需求与验收](../log.md) · [下一阶段](../phase2/plan.md)

**当前进度：三个步骤均已实现，已有[首次回归记录](../closure/phase1-review.md)。** Step 2.3 后的定向复测发现部分旧断言已失配，进入 [Phase1 Test](../phase1-test/plan.md)。两条数学工作流已再次通过本机 ComfyUI 隔离执行器，结果分别为原图的 5 倍和 4 倍。生产入口不加载测试扩展。

## 三个交付步骤

| 步骤 | 要解决的问题 | 交付结果 |
| --- | --- | --- |
| [1.1 现状探查](step-1.1.md) | 目前有哪些节点，重构时要保留什么？ | 已记录 71 个节点的去向、旧入口的消费者和 S1–S14 的验证方法 |
| [1.2 节点声明与注册](step-1.2.md) | 开发者怎样创建节点？ | 一个模块导出 NODE，登记一次，派生 V3 类型、参数、组件配置、翻译和 Agent 描述 |
| [1.3 声明式节点执行系统](step-1.3.md) | 节点如何执行？ | 注入环境，执行算法，发布文件，交付下游与终点 |

## 两条交付链

```text
FileSource → Multiply ×2 和 ×3 → Add → TestResult
FolderSource → Batch Multiply → Average → TestResult
```

1. FileSource 使用新声明并解析原图引用，FolderSource 沿用现有类型交付目录。
2. 两条链分别验证双分支求和与逐帧处理后整组求均值。终点在宿主输出中提供结果路径及尺寸。
3. Core 确认本轮必需输出可读后再发布。失败或取消保留上一次成功结果，仍在使用的文件等读者释放后再回收。

## 如何接手

静态盘点基于 `9320b5ca`。[迁移底稿](migration-map.md)记录节点与调用方，[验证底稿](verification-map.md)记录已有断言和待补证据。后续按实际变更回填，不重复盘点。每个步骤的独立文档包含相应接口、样例、业务约束和验收条件。

Phase 1 对预览和反馈只交付声明。Phase 2 实现预览、缓存和交互，Phase 3 接入在线画布和 Agent，Phase 4 完成软件迁移。两条执行记录见 [Step 1.3](step-1.3.md#执行记录)。Step 2.3 后在 [Phase1 Test](../phase1-test/plan.md) 复核已有用例、补测并完成全量回归、独立审查及实机验收。Step 2.5 后[再次回归](../phase2/plan.md#phase-12-测试闭环)。最终整体验收见 [Closure](../closure/plan.md)。

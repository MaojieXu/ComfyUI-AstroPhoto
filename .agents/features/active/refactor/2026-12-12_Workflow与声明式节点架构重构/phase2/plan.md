# Phase 2 · 预览、交互与 Core 节点

[交付总览](../plan.md) · [需求与决策](../log.md) · [上一阶段](../phase1/plan.md) · [下一阶段](../phase3/plan.md)

**2.1 已实现 Python 调用入口，[隔离演示](step-2.1.md#实施记录)已完成。2.2、2.3 待实施。** 本阶段只用 Core 和 `src/astrophoto_software/test/` 中的小型 Python 函数。开发、演示和验收均无需外部处理软件。测试扩展仅在隔离宿主显式注入，生产登记和发行包继续排除它。

## 三个交付步骤

| 步骤 | 要解决的问题 | 可观察的结果 |
| --- | --- | --- |
| [2.1 Preview 计算与缓存](step-2.1.md) | 如何按需取得正确的一帧？ | 不开前端也能沿依赖取图、复用结果、切换展示拉伸，保留 current 和 best |
| [2.2 声明式前端组件](step-2.2.md) | 用户如何直接在节点上看图和调参？ | Python 声明驱动控件、选帧、详情、矩形和点集。每张画布最多一个 Live |
| [2.3 Core 迁移与 Python 联调](step-2.3.md) | 新接口能否支撑实际工作流？ | 五个 Core 节点统一接入，验证分支、选集、批量、整组和正式入库边界 |

## 两条交付链

```text
FileSource(X) → Multiply ×2 ─┐
              → Multiply ×3 ─┴→ Add → TestResult(5X)
FolderSource(100) → ExtractFiles(17) → Batch Multiply ×2 → Average → TestResult
```

先在 2.1 用已登记的 Python 节点验证计算，再在 2.2 绑定同一套参数和预览。2.3 接入筛选后的真实目录，改选 12 张时均值只取这 12 张。预览只读，正式入库由 CollectResult 显式触发。

## 如何接手

- 范围为 R1–R4、R7–R12 相关公共能力。各步列出 S1–S7、S10、S11、S13 中可验证的部分。记录路径、调用方、偏差、演示数据和未验证项，测试编写、执行和独立审查按 Closure 安排。
- 主 Agent 负责界面和交互。交给 Phase 3 的是可复现的节点描述、预览结果与隔离样本。画布编辑、模型收图与胜者写回在 Phase 3 实现。
- [Phase 4](../phase4/plan.md) 独立承担全部外部软件迁移。测试函数只证明公共接口行为，不能代替软件命令和算法验收。

# Step 2.3 · Core 节点迁移与 Python 联调

[阶段概览](plan.md) · [组件与交互](step-2.2.md) · [迁移底稿](../phase1/migration-map.md) · [下一步 · 后端自动开库](step-2.4.md)

**待实现。** 用五个 Core 节点接通真实文件和目录。计算样例全部使用小型 Python 函数。先核对端口和回执，再在隔离宿主用已知像素演示预览与正式执行。生产仍只登记业务节点。

## Core 迁移清单

路径相对 `src/astrophoto/nodes/`。沿用现有模块，更新同目录登记入口、翻译和消费者，避免重复发布同一类型。

| 文件 | 业务及交付 | 需要核对的边界 |
| --- | --- | --- |
| file_source.py | 复查 1.3 已迁移的 FileSource，接入预览 | 解析受管素材和本地文件。预览倍率不改变正式原件 |
| folder_source.py | 迁移 FolderSource，按成员生成稳定帧标识 | 排序变化后仍能定位同一来源，空目录和缺帧分别呈现 |
| aggregate.py | 迁移 Aggregate，合并动态 files、folders 输入 | 保留首层展开规则，交付独立目录，下游复用 |
| extract_files.py | 迁移 ExtractFiles，按 selection 生成新目录 | 恰好一张才开放单图输出。改选或失败不能混入旧成员 |
| collect_result.py | 迁移 CollectResult，保留 source、catalog 与任务回执 | 无数据输出。仅正式入库产生 astrophoto_import_task，查看输入不提交任务 |

复核动态端口、条件输出、显式入库和任务关联。发现公共接口缺口时回到声明、执行、预览或组件的责任模块处理。筛选复用 ExtractFiles，不再创建同义节点。

## Python 样本与隔离边界

复用 `src/astrophoto_software/test/nodes/` 的 Multiply、Add、Average、TestResult 和现有 TestBundle。需要新增的样例在首次使用它的步骤接入，此处统一串联。样例名待登记时核实。测试宿主显式注入，生产注册、发现和打包均排除测试节点。

```python
def multiply_pixels(env, source: str, factor: float, destination: str) -> None:
    pixels, header = env.load(source)
    env.save(pixels * factor, header, destination)
```

Multiply 用 `ctx[image]`、`ctx[factor]` 和 `ctx.output_path(result)` 调用该函数，`Batch(source=image)` 提供逐帧变体。系数默认 2.0，范围 0–10，步长 0.1。滑块修改同一份参数，后端收到本轮输入路径。

| 要证明的能力 | 隔离样例及预期 |
| --- | --- |
| 单图、分支与失效 | FileSource(X) 分别乘 2 和 3，Add 得 5X。将第一个系数改成 4，按需得到 7X，另一分支复用 |
| 多输出与帧身份 | TestSplitPlanes 按合成 RGGB 的四个位置取样，四路共用源帧标识。删除某路第 32 帧后不可借用第 33 帧 |
| 多输入角色 | Python 函数按 r、g、b 三个具名输入堆叠常数 1、2、3。交换两条线后核对通道值和比较组失效 |
| 矩形与点集 | TestCrop 改尺寸。减区域均值时只改像素。两帧共用点集，分别减去各自采样均值。检查预览与正式参数 |
| 逐帧与整组 | Batch Multiply 逐张处理，Average 读取交付目录全部成员。只看第 32 帧不会缩小正式处理集合 |

## 从目录选择到整组计算

```text
FolderSource（100 张）→ ExtractFiles（选前 17）→ 目录 A → Batch Multiply ×2 → Average → TestResult
                     └→ 改选前 12            → 目录 B → Batch Multiply ×2 → Average → TestResult
```

准备同尺寸、按编号排序的 100 张 FITS，第 i 张每个像素值为 i，编号从 1 开始。预期两轮输出分别为 18 和 13。核对目录成员与实际读取清单，不能只比最终均值。用小型 Python 批量函数模拟原生入口并记录调用，验证逐帧路径与整组路径的选择。

```mermaid
flowchart TD
    A[收到已筛选的目录] --> B{测试环境能按所选参数原生批处理吗}
    B -->|支持| C[节点组织一次批量函数调用]
    B -->|缺少此能力| D{节点声明允许独立逐帧处理吗}
    D -->|允许| E[Core 为每帧准备输入与输出路径]
    E --> F[逐帧调用同一单图 Backend]
    D -->|未声明| G[说明当前模式不可用]
    C --> S{检查本轮执行结果}
    F --> S
    S -->|全部成功| H[按端口发布完整目录]
    S -->|部分失败且允许 skip| I[仅发布成功帧并单独报告失败清单]
    S -->|默认 stop 遇错、全部失败、取消或结果不明| J[停止下游并报告状态]
```

## 测试场景与验收

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S1–S4 入口 | 分别用 Core 生产登记与隔离 TestBundle 获取节点描述并执行 | 五个 Core 类型各出现一次。测试类型只在隔离宿主可见。预览从半尺寸开始，正式结果保留全尺寸 |
| S5、S13 失败 | 令一个乘法分支失败或取消 | 另一分支可读，Add 不发布错误结果。能定位失败节点、阶段与关联号 |
| S6、S11 对应关系 | 切换通道、缺帧、输入角色和点位 | 显示与依赖一致，按上表核对像素。失效候选不得覆盖 best |
| S7 目录 | 100 → 17 → 12，再模拟筛选失败、单张和部分失败 | 验证成员、均值、条件输出及 stop、skip。未完成的选集不发布 |
| S10 副作用 | 查看 CollectResult 输入，再明确执行入库 | 取图无任务，正式提交可按回执查询。测试终点不触发业务入库 |

## 交接给 Step 2.4 和 Phase 3

Step 2.4 使用本步的 Core 样本验证冷启动后无需打开侧栏就能取图和执行。

回填五个 Core 类型和端口、样本准备步骤、预览参数、已知输出、失败路径和未验证项。将生产可用的 Core 主图与需显式注入的数学调参主图分别交接。Phase 3 用隔离图验证模型调参，不能放开生产发现范围。真实外部软件参数与命令统一由 Phase 4 核对，完整测试与实机验收由 Closure 记录。

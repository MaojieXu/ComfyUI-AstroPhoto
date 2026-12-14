# Step 1.3 · 声明式节点执行系统

[阶段总览](plan.md) · [声明与注册](step-1.2.md) · [后续预览](../phase2/plan.md)

**代码已交付，两条数学工作流已在隔离执行器运行。** 本步只处理正式结果，不要求安装或运行外部天文软件。预览缓存、组件交互、在线编辑与 MCP 由后续阶段接手。

## 两条完整工作流

```mermaid
flowchart LR
    F[FileSource] --> M2[Multiply × 2]
    F --> M3[Multiply × 3]
    M2 --> A[Add]
    M3 --> A
    A --> R[TestResult]
    D[FolderSource] --> B[Batch Multiply]
    B --> V[Average]
    V --> T[TestResult]
```

- 第一条用同一原件验证双分支。输入 `[[1,2],[3,4]]`，两支输出分别为 `[[2,4],[6,8]]`、`[[3,6],[9,12]]`，相加得到 `[[5,10],[15,20]]`。两次乘法共用定义，实参和结果目录独立。
- 第二条用两帧 X、3X，统一乘 2 后交付一个独立目录。Average 对目录中全部成功帧只调用一次，得到 4X。分别确认帧身份、参与数量和像素。
- TestResult 是显式终点，`is_output_node=True`，消费最终 FITS 并返回可核对的路径与尺寸，不导入素材库。普通处理节点保持可连接。只有普通节点时，宿主可能返回 prompt_no_outputs。

## 实施顺序与文件职责

| 工作 | 位置及交付 |
| --- | --- |
| 准备上下文 | `src/astrophoto/workflow/execution/` 按字段对象绑定宿主已解析的实际输入、算法参数和默认值。路径交付绝对字符串，拒绝非本节点字段 |
| 注入环境 | 登记时只记录提供者，执行时按组覆盖或 Bundle 默认值取得 ctx.env。纯 Python 算法也可不使用环境。TestEnvironment 只承担 FITS 读写，不登记业务命令 |
| 调用 Backend | 单图、多个独立输入、整目录算法默认调用一次。通过 ctx.output_path(output) 提供目标。新增文件按声明收集，标量和已有引用直接返回。多个直接值按端口映射，混合输出按声明顺序交付 |
| 管理结果 | 使用既有 NodeResultStore 的作用域、容量检查、清理及 prompt 生命周期。新结果发布前检查所有必需输出，确保旧结果仍可读 |
| 批处理 | Batch 只展开指定输入，固定参考保持单图。原生能力可用则一次传目录，不可用才逐帧。已启动失败不能自动重跑 |
| 接通宿主 | `workflow/comfy.py` 的 execute 负责 V3 输入、取消检查、UI 回执和 NodeOutput。保留诊断关联和异常阶段。FileSource 迁移至新 NODE，保留素材解析与本地预览。FolderSource 复用原有类型，正式迁移仍在 2.3 |
| 独立扩展 | `src/astrophoto_software/test/` 的 bundle、environment、registry 及 nodes 下的 multiply、add、average、result。仅显式装配，排除生产注册、发行和 71 项业务分母 |

## 编写方式

```python
image = Input("image", "IMAGE_PATH", preview=True)
factor = Parameter("factor", "Float", default=2.0, min=0.0, max=10.0, step=0.1)
result = Output("result", "IMAGE_PATH", generated=True, preview=True)

def multiply_pixels(env, source, amount, destination):
    pixels, header = env.load(source)
    env.save(pixels * amount, header, destination)

NODE = NodeDefinition(
    node_id="TestMultiplyPixels",
    inputs=(image,), outputs=(result,), parameters=(factor,),
    components=(Slider(bind=factor), Preview(image, result, default=result)),
    execution=Batch(source=image),
    backend=lambda ctx: multiply_pixels(ctx.env, ctx[image], ctx[factor], ctx.output_path(result)),
)
```

`registry.py` 只登记一次乘法，自动派生 `TestMultiplyPixelsBatch`。Add 通过两个 Input 对象区分来源。Average 直接声明 FOLDER_PATH，不声明 Batch。测试扩展不依赖处理 Bundle 的路由、存储钩子或进程。

## 批量交付

```mermaid
flowchart TD
    A[收到已筛选的目录] --> B{当前软件能按所选参数原生批处理吗}
    B -->|支持| C[节点组织一次原生序列操作]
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

Q12.4 默认 stop，只有可靠识别成功帧时支持 skip。建议执行前确定路径。原生任务启动后发生错误，保留失败信息，避免整批自动重跑。只有逐帧与原生算法语义等价时，单帧预览才能走单图入口。依赖整组统计、参考或联合求解的算法应按真实依赖准备输入。

### Q12.4 批处理部分失败

**已确认 D。** 首期支持 stop 和 skip。批量节点由声明给出默认值，用户或 Agent 可在执行前选择软件支持的策略。以下字段名为示例。

```python
execution = Batch(source=image, native=native_multiply, native_reports_frames=True, on_error="stop")
```

| 策略 | 100 张中有 3 张失败 | 下游 |
| --- | --- | --- |
| stop（默认） | 发现失败后停止，报告失败原因和已完成数量，本轮不发布不完整目录 | 停止 |
| skip（可选） | 成功帧可可靠识别时，检查并发布仅含 97 张成功图像的新目录，标记部分成功 | 继续处理 97 张 |

失败清单与图片目录分开，记录失败帧、处理阶段与原因。逐帧调度和软件原生批处理遵循相同交付规则。软件无法区分每帧结果时禁用 skip。全部失败、任务级崩溃或结果不明时报告失败，取消时报告取消。重试与断点续跑留待后续设计，承接项待定。

### 运行契约

- `Batch(source=image)` 在同一声明上派生目录入口。示例实际使用逐帧路径。可选 `native(ctx)` 一次处理完整目录，`supports_native(ctx)` 可按本轮条件决定能力是否可用。已调用 native 后不再切换策略。
- 以输入文件名标识帧，处理目录第一层的 .fit、.fits、.fts。原生成功返回 None，部分失败按每个已识别的输入返回 `FrameFailure(filename, stage, reason)` 列表。每个输出目录的文件名集合必须与成功帧一致。未知、全部失败或取消时不发布。
- `on_error` 为可选控件，省略时使用声明默认值。跳过失败后在本轮目录的 `failures.json` 记录原因，UI 回执包含 partial。成功图片单独存放。
- `Output.enabled_when(ctx)` 控制可选端口，未启用时该槽交付 None。TestResult 通过输出对象映射返回原路径、宽和高，供宿主回执读取，终点自身不写新文件。

原生回调通过 `ctx.on_error` 读取当前策略。只有显式声明 `native_reports_frames=True` 的原生实现可选择 skip。普通逐帧路径只跳过能归因到具体帧的失败。会话断开、未知异常与取消均终止整轮。

## 正式输出与依赖

```text
execution/
├── current/ref.json          → run-001
└── data/
    ├── run-001/result/image.fit   已发布，下游只读
    └── run-002/result/image.fit   本轮写入，待整批核对
```

成功时一次切换 current。旧读者释放后回收旧目录。首轮失败没有 current，后续失败、取消或过期保留上次成功引用，同时清理本轮暂存。已有源图与显式保存成果不随缓存删除。正式结果不维护 best。

## 执行记录

2026-12-14 使用 ComfyUI 0.46.0 自带 Python、CPU PromptExecutor、临时数据根和合成 FITS。显式注入 TestBundle，按 validate_prompt → execute_async → history_result 读取终点及发布文件。未加载外部处理扩展，未打开 8188 页面。

| 工作流 | 调度与实际读回 |
| --- | --- |
| branch | 输出节点 5，a.fit 的两支输出为 2X 和 3X。节点 4 与终点使用同一文件，像素 `[[5,10],[15,20]]`，尺寸 2 × 2 |
| sequence | 输出节点 4，批量目录保留 a.fit 与 b.fit。节点 3 与终点使用同一文件，像素 `[[4,8],[12,16]]`，尺寸 2 × 2 |

初次批量提交缺少 on_error，宿主返回 required_input_missing。将该控件改为可选后按默认 stop 重跑，两条链均成功。5 个生成节点均看到对应 run_id 的 current 引用。临时文件已清理。此记录仅覆盖两条正常链，以下完整验收仍归 Closure。

## 本轮独立审查

见 [Phase 1 审查与复测记录](../closure/phase1-review.md)。原演示已固化为 `tests/host/declarative_execution.py`。在本阶段提前补齐与已交付代码直接相关的测试，后续阶段仍按 Closure 计划验证。

## 验收与交接

| 场景 | 核对条件 |
| --- | --- |
| S1、S13 环境 | 注册不创建环境。默认和覆盖提供者分别注入，创建失败明确报错，不切换提供者。两个实例的 multiplier 值独立 |
| S4 双分支 | 读取同一路径，旧版直到末位读者释放才清理。来源原件不改写。更改系数基于原输入重算 |
| S7 批量 | 核对两条工作流。另测原生一次、逐帧、一组共享参数、空目录、stop 与 skip。失败清单不出现在结果图像目录 |
| S12 发布 | 首轮失败无 current。已有成功结果后模拟缺件、取消、写入异常和过期完成，多端口不会混版 |
| S13 结果 | 覆盖路径、标量、已有引用、混合与多端口返回。终点消费文件，检查实际图像而非只核对类名 |

本步交付数学扩展与正式执行路径。独立工作流演示记录与 Closure 的全量回归、异常注入和独立审查区分。后续软件接入使用 Phase 4 的迁移清单，原有软件缺陷不作为本步验收条件。

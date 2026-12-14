# 03.7 Software Environment 与 Operation

[需求和决策](../log.md#待确定事项) · [软件生命周期](01-architecture.md#软件执行环境与节点边界) · [节点声明](02-node-definition.md#单图降噪完整示例) · [文件发布](04-preview.md#单节点缓存与声明对象的对应关系)

**Q12.1–Q12.4 已确认。** R9、R10、Q21、Q24 已确认。以下选项聚焦软件操作的表达、绑定和返回。类型、函数及参数均为接口示意，未绑定实际软件命令。Feedback 本期只预留声明。

## 一次调用里谁负责什么

| 角色 | 责任 | 示例 |
| --- | --- | --- |
| Core | 从连线和草稿取值，按预览或正式任务准备输入，分配临时输出目标，验证并发布 | `ctx[image]`、`ctx[strength]`、`ctx.output_path(result)` |
| 节点 Backend | 将输入、用户参数、目的路径组合成一次可执行的操作，决定业务步骤 | 降噪强度如何变成软件参数，裁剪矩形如何转换为软件坐标 |
| Software Environment | 执行所属软件能理解的操作，管理进程或连接、并发能力、中断和资源释放 | 一次运行脚本，或在已建立的会话里完成调用 |
| Operation | 描述本次调用需要执行的工作，随本次请求创建 | 本次处理的源图、操作步骤与写入目标 |

```text
节点登记 → 记录 NODE 所属扩展
执行请求 → Core 准备本轮 ctx → Lambda 取值
         → 节点构造操作 → 调用所属软件提供的接口
         → 写入分配的目标或直接返回值 → Core 检查并发布
```

普通路径型节点可以共用下面的 Lambda。切换预览与正式执行时，Core 改变输入路径和工作区，函数签名保持一致。

```python
backend = lambda ctx: denoise(
    ctx.env, ctx[image], ctx[strength], ctx.output_path(result),
)
```

## Q12.1 操作的表达方式

**用户确认 B+C-2。** Core 向节点 Backend 提供 `ctx.env`。软件扩展决定可用的执行方法和 Operation 的表达方式。每个节点自行组织本次命令、脚本或 SDK 调用。只登记节点一次，无需注册命令或操作。纯 Python 节点可以直接调用算法。代码中的 execute、session 和 request 都是具体扩展示例。

```python
# 脚本型节点
env.execute(script)

# SDK 型节点
with env.session() as session:
    session.process(source, destination)

# 请求型节点
env.request(payload)
```

### 节点登记与操作执行的边界

用户指出，在节点登记之外再向单独的命令表注册每个 operation，会让新增算法同时依赖节点、命令表和执行器。按 Q5 的单次登记原则，只登记 `NODE`。下方方案 A 的按业务名分发表与该目标有冲突。

```text
装配阶段  registry.py → denoise.NODE → 绑定所属软件环境
调用阶段  denoise.py → 构建本轮操作 → env.execute(操作) → 软件
```

节点调用所需的软件协议由适配器提供。环境负责执行、资源和错误处理。新增基于已有执行能力的算法时，节点作者只需在节点模块中描述本次操作。若为 SDK 回调，函数可定义在节点模块中并作为值直接传递。脚本与回调均无需另设业务名查找表。

以下演示 Siril 单图操作的一种写法，类型名为候选。节点已经取得声明约束内的 modulation 参数。软件适配器负责路径处理、参数编码和工作区管理。

```python
# nodes/denoise.py
def denoise(env, image, modulation, destination):
    step = SirilStep("denoise", options={"mod": modulation})
    script = SirilScript(source=image, steps=(step,), outputs={"result": destination})
    env.execute(script)
```

这里的 denoise 是节点作者写入的 Siril 原生命令名。SirilStep 只构造数据，执行器直接按软件协议编码。Agent 通过声明参数调节数值。软件专有的协议知识保留在所属扩展内。

**迁移核对。** 当前 `nodes/denoise.py` 在模块内构造命令并调用 run_script，另从 COMMANDS 取类别。`commands.py` 的 catalogue() 还服务于目录展示，`session.py` 和 `preview_routes.py` 也通过 command_for 查询命令。迁移时分别核对这些用途，保留外部输入校验，避免把旧目录查询引入新节点执行路径。

### 历史方案 A 跨软件通用数据结构（未采用）

```python
def denoise(env, source, strength, destination):
    op = Operation(
        name="denoise",
        inputs={"image": source},
        parameters={"strength": strength},
        outputs={"result": destination},
    )
    env.execute(op)
```

统一记录、检查和传输方便。各软件需要解释相同业务名和参数，或者另建名称映射。增加算法时可能需同时修改节点与环境分发逻辑。不同软件对强度的量纲和有效范围需逐项核对。

### 扩展示例 B 软件自行定义操作类型

```python
from typing import Protocol, TypeVar

Op = TypeVar("Op", contravariant=True)
Result = TypeVar("Result", covariant=True)

class SoftwareEnvironment(Protocol[Op, Result]):
    def execute(self, operation: Op) -> Result: ...
```

该协议仅供选用 execute 的软件在扩展内部使用。初始化、关闭和宿主连接仍由扩展生命周期管理。下例中 SirilScript 是扩展内可复用的脚本结构，单图版支持多个按端口命名的输出。步骤构建函数属于节点模块。

```python
def denoise(env, source, strength, destination):
    op = SirilScript(
        source=source,
        steps=(denoise_step(strength),),
        outputs={"result": destination},
    )
    env.execute(op)

def crop(env, source, area, destination):
    op = SirilScript(
        source=source,
        steps=(crop_step(area),),
        outputs={"result": destination},
    )
    env.execute(op)
```

环境复用加载、执行、收集结果和清理逻辑。节点提供的步骤由软件适配器按其协议执行。操作由节点代码构建，Agent 只更新已声明参数。未来另一款软件可定义自己的处理请求。跨软件共享连线数据、参数注入和结果交付规则。原生批处理可以使用该扩展自己的序列操作结构。

### 扩展示例 C 传入可调用函数

```python
def denoise(env, source, strength, destination):
    def run(session):
        session.load(source)
        session.run(denoise_step(strength))
        session.save(destination)
    env.execute(run)
```

适合需要根据软件中间返回值决定下一步的 SDK。节点必须理解具体会话 API，跨进程转发函数与重放的实现成本较高。共享会话还要隔离每次节点调用的活动图像状态。

## Q12.2 环境绑定

**已确认 B+C。** 每个 Bundle 登记一次默认环境提供方法。只有需要独立环境的节点组才声明覆盖。Core 在装配时记录归属，在实际调用时解析环境并注入 ctx.env。每个 NODE 仅登记一次。

| 方案 | 绑定位置 | 好处 | 成本 |
| --- | --- | --- | --- |
| A | 每个 NODE 声明 `software="siril"` | 单看文件就能确定依赖，允许混合登记 | 同软件节点重复填写 ID，需要校验它与所属扩展一致 |
| B（默认） | 扩展装配时将 NODES 与环境提供方法关联一次 | 同一扩展内各节点自动继承，批量派生沿用来源 | 一个扩展有多套独立环境时，需要由扩展内部路由或分组 |
| C | registry.py 按节点组指定不同环境提供方法 | 同一扩展可以区分多个设备或后端 | 需要维护分组关系和环境选择规则 |

仅使用默认环境的示例，具体类型和名称待定。登记只建立关联。每次调用时由所属 Software 提供可用环境，按其策略复用会话或分配工作资源。

```python
# siril/bundle.py
bundle = SoftwareBundle(
    id="siril",
    nodes=NODES,
    get_env=runtime.get_env,
)
```

```text
Siril 扩展登记一次 → Denoise、Batch Denoise、Crop 继承同一提供方法
实际请求 → Core 找到登记来源 → 调用已选定的环境提供方法
         → 将返回值置入本轮 ctx.env → 调用 NODE.backend(ctx)
```

**同一扩展按需分组。** 下例中 Capture 继承默认环境，调焦节点组引用独立的环境提供方法。软件自行决定是否复用底层连接。名称与构造签名均为草案。

```python
bundle = SoftwareBundle(
    id="nina",
    get_env=runtime.get_env,
    nodes=(
        capture.NODE,
        NodeGroup(
            nodes=(autofocus.NODE, focus_move.NODE),
            get_env=runtime.get_focuser_env,
        ),
    ),
)
```

装配时有组级绑定就选用组级提供方法，其余节点继承 Bundle 默认值。派生的批量类型复用原节点已选定的提供方法。若指定的调焦环境不可用，报告调焦环境错误，避免误用默认环境。纯 Python 节点可直接调用算法。

共享同一提供方法仍允许软件按需创建不同会话。工作目录、参数、取消信号属于单次调用。节点声明不保存运行中的连接。预览、正式执行和批量节点沿用相同归属。环境不可用时报告对应软件状态，避免自动改用其他软件。

## Q12.3 结果与失败建议

**已确认 C。** Software 的内部返回值由软件自定。公共契约只约束节点 Backend 如何向 Core 交付结果。以下以 Q21 预先分配的文件目标为例。

| 方案 | 单文件与多文件 | 取舍 |
| --- | --- | --- |
| A 显式返回 | 单文件返回目标路径，多文件返回端口到路径的映射 | 返回值清晰，但需再次返回 Core 已分配的路径 |
| B 按目标收集 | Backend 写完后正常结束，Core 按已分配目标检查 | 文件节点简单。标量、可选输出和混合输出需补充规则 |
| C 按输出类型交付（已选） | 文件按目标收集；数值、文本和外部已有文件引用显式返回 | 减少重复路径，需在声明中区分新建文件和已有引用 |

**交付约定。** 两个 IMAGE_PATH 端口可能分别代表新生成图和已有源图，需要依据端口声明区分来源。下例的 generated 字段仅示意，名称与默认值待定。

| 输出 | Backend | Core |
| --- | --- | --- |
| 新文件或目录 | 写完分配的目标即可，纯文件节点返回 None | 按端口逐项验证并发布，向下游交付发布后的路径 |
| 已有文件引用 | 返回可读路径 | 保留原件归属，直接向下游传值 |
| 数值、文本 | 返回原生值 | 绑定到对应端口 |
| 混合输出 | 只返回需要传值的部分 | 与生成产物一起核对，按声明顺序交付 |

```python
result = Output("result", "IMAGE_PATH", generated=True, preview=True)
score = Output("score", "Float")

def process(env, source, destination):
    measurement = env.execute(build_operation(source, destination))
    return measurement.score

# outputs=(result, score)，唯一显式返回值属于 score
backend = lambda ctx: process(ctx.env, ctx[image], ctx.output_path(result))
```

单次执行的必需产物缺失时，不能将整次调用标记为成功。多个直接返回值建议按端口对象映射，避免混淆顺序。软件报告失败时保留实际诊断。批处理中的帧级失败另见 Q12.4。

- 失败应指出节点、操作、阶段和实际原因。原生批处理开始后失败，保留失败结果供诊断，避免无意重跑。中断或过期时只清理该次工作区。
- 需要验证单图降噪、裁剪、CFA 四输出、软件原生批处理和逐帧派生。两个同软件节点同时提交时，核对参数和临时目的路径独立。

## Q12.4 批处理部分失败

**已确认 D。** 首期支持 stop 和 skip。批量节点由声明给出默认值，用户或 Agent 可在执行前选择软件支持的策略。以下字段名为示例。

```python
execution = Batch(source=image, native=batch_denoise, on_error="stop")
```

| 策略 | 100 张中有 3 张失败 | 下游 |
| --- | --- | --- |
| stop（默认） | 发现失败后停止，报告失败原因和已完成数量，本轮不发布不完整目录 | 停止 |
| skip（可选） | 成功帧可可靠识别时，检查并发布仅含 97 张成功图像的新目录，标记部分成功 | 继续处理 97 张 |

失败清单与图片目录分开，记录失败帧、处理阶段与原因。逐帧调度和软件原生批处理遵循相同交付规则。软件无法区分每帧结果时禁用 skip。全部失败、任务级崩溃或结果不明时报告失败，取消时报告取消。重试与断点续跑留待后续设计，承接项待定。

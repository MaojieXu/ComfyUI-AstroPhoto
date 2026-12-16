# Auto Stretch：公共节点及前后端联调走查

## 状态和范围

本文是基于当前代码的只读调查与设计草案；具体接口、复用策略和页面行为均未获得整体确认。用户要求先用 Auto Stretch 走查，不授权修改业务代码或实施试点。目标是检验一个节点文件如何提供节点自身的信息与函数，如何声明式加入 Siril extension，以及前后端如何共同消费该声明。

## 现有行为与分散位置

1. `extension/siril/nodes/autostretch.py` 声明 `AstroPhotoSirilAutoStretch`：输入 `image_path`，参数 `shadowsclip=-2.8`、`targetbg=0.25`、`linked=True`，额外结果 scope，以及 `output_path` 和 `formal_result` 两个输出。参数中文文案、帮助和 `execute` 在该文件；英文节点标题、描述、分类等来自 `commands.py`/`command_presentation.py`。
2. `extension/siril/registry.py` 将公共声明包成旧 Siril `NodeDefinition`；`commands.catalogue()` 消费旧记录的 `describe()`；`scripts/siril_locales.py` 从该注册表生成中文节点资源。节点、目录和翻译仍依赖不同层的组合。
3. `__init__.py` 把 SirilBundle 传给 `AstroPhotoExtension`，`extension/frontend-entry.ts` 则单独装配前端 `sirilBundle`；`extension/siril/frontend/index.ts` 及 `SirilNodes.tsx` 按节点 ID 特判 Auto Stretch，加载目录后挂预览。
4. 前端读取输入和参数，经 `POST /astrophoto/v1/previews/siril/autostretch` 创建预览任务，然后按任务状态获取前后图或错误，并支持取消。预览 UI 使用 `manualPreview` 分支，存在显式运行入口；展开/查看状态、源、参数和显示设置也参与请求触发，不能把现状简单说成只有点击才更新。节点声明中的 `parameter_change` 未传入 candidate，通用候选发现器因而跳过该节点。
5. ComfyUI 执行节点时，节点 `execute` 获取 scope、storage、参数和来源信息，调用 `PreviewService.execute_current`。该服务匹配当前输入与参数，并检查状态、源与输出版本、全尺寸及候选资格；符合条件可等待或复用预览，否则启动队列处理。结果经 `publish_formal_result` 建立同一 prompt 的租约，节点返回文件路径、正式结果句柄和 UI 信息。prompt 结束时释放租约；结果收录节点校验句柄属于本次 prompt、当前 storage 和预期文件版本后再入库。

以上为静态阅读，真实 Siril/界面行为尚未在本轮验证。现有测试记录为 6 passed、1 skipped；跳过项依赖官方 Siril 1.4.5 可执行文件。它们验证现有实现，不验证本文草案。

## 节点文件草案

下面是设计示意，不是已存在或批准的 API；双语文案和参数帮助需保留当前完整内容，省略号仅缩短示例。

```python
def execute(context, image_path, shadowsclip, targetbg, linked):
    # 节点负责使用 Siril 能力完成本节点处理；结果发布由协作契约管理。
    return context.siril.autostretch.execute(image_path, shadowsclip, targetbg, linked)

def preview(context, image_path, shadowsclip, targetbg, linked):
    return context.siril.autostretch.preview(image_path, shadowsclip, targetbg, linked)

NODE = NodeDefinition(
    id="AstroPhotoSirilAutoStretch",
    name=Text(en="Auto Stretch", zh="自动拉伸"),
    description=Text(en="...", zh="..."),
    category="AstroPhoto/Siril/...",
    inputs=(ImagePathInput("image_path", text=Text(en="...", zh="...")),),
    parameters=(
        FloatParameter("shadowsclip", default=-2.8, help=Text(en="...", zh="...")),
        FloatParameter("targetbg", default=0.25, minimum=0, maximum=1, help=Text(en="...", zh="...")),
        BoolParameter("linked", default=True, help=Text(en="...", zh="...")),
    ),
    outputs=(ImagePathOutput("output_path"), FormalResultOutput("formal_result")),
    execute=execute,
    preview=Preview(function=preview, source="image_path", trigger="manual"),
)
```

此例中的 `manual` 是用于讨论的候选值，并不声称与现有全部触发细节完全一致。`context.siril` 只表示能力依赖的示意；具体注入方式、函数签名、类别和共享服务责任均待设计。避免只把当前大函数换个名称；应让节点自身的处理入口和行为可定位，同时复用通用资源及软件适配。

## Function 契约：提案

| 函数或能力 | 输入 | 输出 | 责任与失败 |
| --- | --- | --- | --- |
| 节点 execute | 执行上下文、已声明的端口值和参数 | 按声明顺序的输出；必要时携带宿主可显示的结果信息 | 处理节点语义并调用所属软件服务；中断、参数错误、软件错误传播；不得在未知副作用下盲目重试 |
| 节点 preview | 预览上下文、输入图像及声明参数 | 候选结果与显示所需信息，或可查询的任务引用；具体类型待设计 | 不直接执行素材入库；向公共层报告可取消状态、失败及候选是否可用于正式执行 |
| 参数/输入验证 | 类型、范围及跨字段关系 | 通过或明确错误 | HTTP、文件、宿主及外部软件是不同边界；共享定义不使运行时边界校验消失；节点特有规则由节点或所属领域负责 |
| 正式发布 | 生产者指定的已验证结果、执行上下文、来源信息 | 本 prompt 内有效的正式结果句柄及文件路径 | 保留版本校验、租约与 prompt 结束释放；失败时不伪称结果已入库 |

执行上下文应提供必要的 storage、软件能力、scope、取消检查和进度；能否避免暴露宿主节点类本身需要结合现有 `hidden` 和 `runtime` 调查，不能先认定完全可替换。函数输入输出类型、异步方式、上下文所有者及并发合同须补齐。

Auto Stretch 的预览和正式运行不是简单的两个独立函数：当前正式执行可能复用匹配的预览，并在发布前保护结果。方案必须明确复用判据、文件变化检测、队列与预览并发、取消及旧任务晚到时的处理；没有充分证据前不得取消此能力或假设所有节点都适合复用。

## 从声明到前后端联调：提案

1. **装配**：Siril extension 显式列出 Auto Stretch 声明，项目显式登记该 extension；公共装配检查 ID 冲突和声明引用，保持软件生命周期与存储开库分离。
2. **节点信息**：后端从同一声明构建 ComfyUI V3 Schema 与中英文节点资源；目录提取节点信息，同时只引用 Siril 命令表所拥有的软件命令事实。精确投影格式和构建时还是运行时生成待设计。
3. **界面发现**：前端按节点 ID 获取可序列化的 UI 能力描述，包含预览类型、源端口、参数和触发配置；Python 函数和本地资源不下发浏览器。前端公共组件按能力挂载；Siril 专有能力按 extension 的身份适配。
4. **预览请求**：用户触发或自动触发后，前端读取当前连接输入和参数，向受控 HTTP 接口发送节点/能力标识与经过校验的值；后端路由验证外部输入并按已注册声明分发，不接收任意函数名或 shell。具体是否复用现有任务 API、以及新旧地址如何变动需比对消费者后决定。
5. **任务和呈现**：若执行异步，前端跟踪任务、展示准备/运行/结果/失败，停止不再需要的请求；后端负责可查询的状态、取消检查、处理进程和候选资源。旧请求迟到不能覆盖更新的节点状态；取消请求发送成功不等于后端进程已停止。
6. **正式执行**：宿主按节点输出契约执行，公共适配传入上下文及输入；节点执行后将路径和正式结果返回给宿主，同时传递现有 UI 结果所需信息。结果在本次 prompt 内由租约保护，入库是另一个节点的显式动作。
7. **卸载和恢复**：节点移除/页面销毁时卸载组件、监听、定时器及对象 URL，并处理已有请求；服务关闭时处理其拥有的任务和资源。工作流重开后从宿主工作流恢复持久参数，临时预览状态不冒充已验证结果。

前后端不应分别手写 Auto Stretch 节点 ID、参数清单或帮助文案作为独立事实源；但共享组件自身文案、Siril 软件信息和业务算法各有独立所有者。是否需要特别的节点专用前端行为，应先用现有功能逐项对照，不按本草案提前删去。

## 联调和验收清单：尚未执行

| 场景 | 操作与预期观察 |
| --- | --- |
| 声明和注册 | 节点一处声明，Siril 集合和项目 extension 集合各登记一次；重复 ID 清楚报错；保留现有节点 ID、端口、默认值与翻译 |
| 显示与参数 | 创建节点并切换语言；三个参数和帮助与声明一致；刷新工作流后已保存值恢复 |
| 手动/自动预览 | 节点配置的触发方式被实际遵守；源缺失、参数错误或 Siril 未就绪时给出可观察状态，不把旧图当成当前结果 |
| 参数竞态 | 前一次处理慢于后一次，旧结果不覆盖新状态；取消、删除节点或关闭页面后释放前端资源，后端状态按实际进程确认 |
| 正式执行 | 同源同参数并符合条件时验证复用；参数/源/版本不匹配时验证重新处理；全尺寸结果和两个输出与当前契约一致 |
| 入库与租约 | 同一 prompt 中正式结果可收录；过期、跨 prompt、不同 storage 或文件改变时拒绝；prompt 结束释放租约 |
| 故障与环境 | 分别验证缺文件、文件变化、参数无效、软件不可用、处理中断及重试；区分单元替身、HTTP 联调、真实 ComfyUI、真实 Siril 与用户界面验收 |

## 未决事项

- 函数与上下文的精确类型、职责和生命周期；普通节点如何不承担不需要的功能。
- 预览任务、缓存和正式结果发布由哪个公共或软件服务负责；现有复用语义怎样保留。
- 节点声明如何产生前端可读能力，以及静态构建或运行时发现的取舍。
- Auto Stretch 现有实际触发规则是否原样保留，还是由用户确认调整；此前用户只确认每个节点可声明触发方式。
- 必须继续用裁剪、动态端口、多输出和批处理检验；不能由单个 Auto Stretch 推断公共系统完整可用。

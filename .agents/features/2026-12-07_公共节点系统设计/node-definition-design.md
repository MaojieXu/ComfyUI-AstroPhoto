# NodeDefinition 设计草案

## 目标与状态

基于用户确认的单文件节点、节点集合与 extension 集合声明设计；以下字段和类型为供讨论的提案，未实现、未获整体确认。公共定义描述节点，不承担存储、进程、预览任务或 UI 生命周期。节点文件声明双语信息、端口、参数和辅助能力，绑定节点的执行操作；公共运行时消费定义并承担通用执行行为。

## 声明内容

| 部分 | 内容 | 例子/约束 |
| --- | --- | --- |
| 身份与展示 | 稳定 node_id、双语名称/说明、分类、搜索别名 | Auto Stretch 的 `AstroPhotoSirilAutoStretch` 保持现有标识；所有节点专属文本以节点文件为来源 |
| 输入与输出 | 有序 ID、类型、双语名称/帮助、可选性和必要宿主属性 | `image_path` 输入；`output_path`、`formal_result` 两个输出；必须能表达动态端口及无效分支，仍需其他节点验证 |
| 参数 | ID、类型、默认值、约束、双语名称和帮助、必要选项 | `shadowsclip=-2.8`、`targetbg=0.25` 且范围 0–1、`linked=True`；单色图像行为是节点/软件语义 |
| 操作 | 引用节点专属执行函数或经受控适配的操作 | Siril 加载输入、执行 `autostretch`、保存输出；命令和选项经过适配器验证，不接收任意 shell |
| 界面能力 | 预览及其触发策略、输入和参数；可选裁剪、单点/多点、区域选择及参数绑定 | 每个节点明确声明使用哪些组件；未配置不启用；触发细节与 Auto Stretch 现有行为仍需确定 |
| 执行契约 | 声明所需宿主特性、缓存/输出行为和结果能力 | 保持已有 workflow 的 schema、正式结果与中断语义；具体枚举/字段及对不同节点的适用性待设计 |

参数帮助、显示信息属于声明；进程、storage、runtime、job 等可变对象不应保存在共享 NodeDefinition。公共能力只有对节点生效时才请求必要上下文，不为所有节点附带不需要的职责。

## Auto Stretch 示例（伪代码）

**已撤回：**用户明确提出不在节点外另建一套 Siril API。以下旧示例仅保留为历史讨论，不作为当前方案；节点直接组织 Siril 调用并复用现有执行器的具体方式待核对设计。

```python
def autostretch(siril, image_path, shadowsclip, targetbg, linked):
    return siril.process_image(
        image_path,
        operation=AutoStretch(shadowsclip=shadowsclip, targetbg=targetbg, linked=linked),
    )

NODE = NodeDefinition(
    id="AstroPhotoSirilAutoStretch",
    name=Text(en="Auto Stretch", zh="自动拉伸"),
    description=Text(en="...", zh="..."),
    inputs=(ImageInput("image_path", name=Text(en="...", zh="...")),),
    parameters=(
        Float("shadowsclip", default=-2.8, name=Text(en="...", zh="..."), help=Text(en="...", zh="...")),
        Float("targetbg", default=0.25, minimum=0, maximum=1, name=Text(en="...", zh="..."), help=Text(en="...", zh="...")),
        Boolean("linked", default=True, name=Text(en="...", zh="..."), help=Text(en="...", zh="...")),
    ),
    outputs=(ImageOutput("output_path"), FormalResultOutput("formal_result")),
    operation=autostretch,
    ui=(Preview(source="image_path", trigger=NODE_TRIGGER),),
)
```

仅是讨论草图，不代表现有函数、字段或支持的调用方式；`NODE_TRIGGER` 尚未决定，`...` 代表保留的完整双语文本。输入输出名称及实际行为需以现有契约和最新需求为准。`AutoStretch` 是带约束的操作对象示意，如何表达和验证由后续设计决定。

## 谁做什么

1. **节点文件**：持有节点身份、参数语义、文案、输入输出和 UI 配置，定义或绑定节点专属处理方法。对于 Auto Stretch，需要明确 `linked` 在单通道上的处理和三个参数到 Siril 的映射。
2. **公共声明适配**：从声明生成宿主 V3 Schema、节点翻译、节点目录和可序列化的前端组件描述；与 ComfyUI 自身接口保持一致，检查登记时的 ID/引用冲突。面向网络与外部文件的输入仍在边界验证。
3. **公共执行与结果服务**：管理适用节点的运行上下文、作用域、日志、中断、结果包装及 prompt 结果租约；追踪数据收集按契约确定，不能将现有 `StorageError` 静默降级当成已确认需求。
4. **Siril extension/适配器**：声明节点集合、软件生命周期与受控处理能力，负责文件、参数、命令、Siril 进程及错误；处理具体加载、命令和保存。保留或等价实现预览可复用的有效性判断、并发及取消等职责。
5. **公共前端**：消费能力描述并挂载已注册组件，接收节点参数与输入；处理组件销毁、请求取消、过期结果和工作流恢复。前后端仅交换可序列化数据，Python 函数不会直接传给浏览器。

## 端到端流转

`Auto Stretch 节点文件 → Siril 节点集合 → AstroPhoto extension 集合 → 声明适配/前端能力 → 用户输入 → 宿主运行或预览任务 → Siril 处理 → 结果发布和宿主输出`。

预览和正式运行可能共用有效的处理结果；需要保留现有源/参数/版本验证、全尺寸要求、结果版本租约、异步竞态和取消的边界。预览不等于素材入库。真实重用条件是否延续及 UI 触发细节尚待完整核对。

## 需继续验证

- 用裁剪节点检验单点、多点、选区、坐标空间和参数回填；用聚合、批处理、多输出及结果收录节点验证动态端口和副作用；不以 Auto Stretch 覆盖全部节点。
- 用户反对重新构建一套 Siril API，希望节点内直接驱动；现有 `processing.py` 的 `run_script`、`process` 和 `script_target` 的复用方式，以及预览复用和正式发布如何衔接，仍需设计。通用系统不得执行任意 shell。
- 明确预览触发行为、任务和正式结果的所有权、追踪缺失处理、输入输出联调、重复 ID 错误和失败后的资源清理。
- 示例与现有测试没有验证本设计；不运行实现、不声称真实宿主和用户界面验收通过。

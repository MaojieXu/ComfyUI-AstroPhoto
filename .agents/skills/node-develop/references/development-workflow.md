# 节点实现流程

从已完整输出的[节点需求](node-plan.md)开始，按以下顺序实现。发现影响核心行为、正确性或安全性的重大阻塞时，先说明并等待必要的用户决定；其他取舍先按合理方案实现，交付时说明选项。

## 1. 编写节点模块

- 先查当前注册入口、同类节点和已有前端控件，再确定业务模块、调用适配、注册及本地化位置。组合底层能力时核对目标版本的调用顺序、前置状态、参数、临时数据和失败行为。按已确认的下游需求随结果保留辅助产物。
- 在业务模块中定义节点 ID、原生 V3 Schema、参数、文案和执行入口。Schema 与后端共用默认值和范围。修改已有节点时，先对照已确认的 ID、端口类型与顺序、默认值及省略语义。
- 按方案接入已有能力。CLI 复用 Bundle 和受控执行器，API 复用公开契约和现有客户端，项目内服务或算法复用已有业务入口。适配器负责参数映射、调用顺序和产物校验，并传递宿主提供的取消与进度信号。涉及 API 时检查请求、响应、失败和超时。
- 普通参数使用宿主原生控件。方案需要专用交互或预览时，复用已有接口。执行、预览和调参共用参数语义。预览不得改变正式输出。文件来源参考 [PathSourceNode](../../../../nodes/scientific.py)，文件产物复用 [NodeResultStore](../../../../astrophoto/storage/node_results.py)。
- 路径端口需要区分用途时，显示名称采用“用途 · 路径类型”，例如“待校准 · 文件路径”“校准结果 · 文件夹路径”；中英文各自自然且语义一致。节点名称表达用户操作，原命令名可作为搜索别名。同步检查静态和动态端口、状态标签及中英文；显示名称与节点 ID、端口 ID 和类型分开处理。切换输入时若需隐藏输出，先验证宿主能否保留端口索引和连线；不可靠时使用用户确认的可见状态方案。
- 条件不适用时可禁用控件并保留用户输入，仅提交适用参数。
- **参数 helper 规范。** 新增或修改参数提示时，必须读取并按 [参数 helper 规范与示例](node-plan.md#参数-helper-规范与示例) 编写中英文说明；复用项目既定悬停提示，核对换行以及禁用控件的说明是否仍可查看。

Siril 普通单图节点参考 [均衡 CFA 平场通道](../../../../extension/siril/nodes/flat.py)，带参数的单图节点参考 [像素合并](../../../../extension/siril/nodes/binning.py)，单张、批量及专用选区参考 [裁剪](../../../../extension/siril/nodes/cropping.py)。执行和节点回执分别复用 [processing.py](../../../../extension/siril/processing.py) 与 [node.py](../../../../extension/siril/node.py)。版本与进程约定见 [Siril 集成](../../../../docs/integrations/siril.md)。

Siril 单图调参预览复用 [SingleImagePreview](../../../../extension/siril/frontend/SingleImagePreview.tsx) 和已有节点作用域。输入选区参考 [裁剪控件](../../../../extension/siril/frontend/CropRegion.tsx)。对照已确认的预览行为选择接入方式。

### 参数契约

- 带画布缩略预览和大图参数区的节点复用同一份参数定义。业务模块定义默认值及枚举，宿主 Schema 与执行入口共用。[共用预览参数适配](../../../../frontend/src/features/nodes/preview/nodeParameters.ts)从 `beforeRegisterNodeDef` 提供的 Schema 读取字段，复用节点本地化，前端只补充控件布局及选项文案。画布 Widget 保存当前值，两处重置均读取 Schema 默认值。工作流重载后先显示已保存值，再验证两处重置都能恢复默认值。
- 核对目标版本的官方文档、CLI 帮助、API 契约或实现源码。逐项确认参数的名称、位置、类型、单位、可省略性、默认行为、支持范围和组合规则。记录会影响实现的证据和未知项。示例值、默认值和其他版本的实现都不足以证明范围。
- 上游未声明边界时，保留未限定的范围。Agent 不自行加上下限、禁止负数或零、截断、取整、单位换算、默认值或参数组合限制。省略参数有 CLI 自身行为时，保留省略语义。确需增加产品级约束时，说明依据及影响，由用户决定。
- 区分 CLI 参数域、节点产品约束和宿主控件表示。确认省略 `min`、`max`、精度或步长后宿主实际采用的值，防止控件通过点击、拖动或键入缩小有效范围。优先使用宿主原生的无界表示。宿主要求显式边界时，使用能够覆盖已确认参数域的表示范围，并仅在宿主适配处定义。保留必要的数值表示、序列化和命令语法检查，明确这些检查的归属。
- Siril AutoStretch 的 `shadowsclip` 默认是 `-2.8σ`。ComfyUI 浮点控件省略边界时会默认使用 `0` 和 `2048`，导致加减把负值推到零。该节点使用有限浮点数表示范围覆盖宿主默认边界，CLI 参数模型仍无数值上下限。`targetbg` 的 `[0,1]` 属于另一个参数。此例不为其他命令定义通用范围。

### 批量接口

- 按具体操作核对上游提供的批量能力。有适用的原生批量实现时，在同一个业务节点上提供批量输入和对应输出，并复用该实现。
- 该操作只有单项实现时，本阶段仅提供单项接口，暂缓批量适配和公共逐项执行机制。
- 批量部分成功时，输出成功项，并通知用户失败数量；这是已确认的默认决策，无需重复询问。实现时核对上游结果、失败数量和各项必需产物，确保只发布可确认的成功项；无法可靠区分成功与失败时，明确记录限制并先解决，不能猜测数量或把不完整产物作为成功项。

单张与原生批量实现同一业务时，先按[节点需求确认](node-plan.md#单张与批量共用节点)比较行为和参数并说明方案。多文件合成一张图属于组合作业，不视为逐张批量。

对已确认合并的节点：

1. 在同一 Schema 声明文件和文件夹输入及对应输出；执行入口按方案校验互斥输入，要求二选一时，两个都未连接或都连接均阻止执行。
2. 根据有效输入选择上游单张或原生批量能力。仅在参数语义一致时共用参数；模式专有参数按确认的条件处理。
3. 保持输出槽顺序，按[文件结果发布](#文件结果发布)处理未产生的输出及下游连线。
4. 需要展示输入状态时复用现有端口状态机制。隐藏端口前核对宿主能否保留索引和连线；不可靠时保留端口并显示“不可用”或输入冲突。界面文字不阻止连线，不能代替后端校验。
5. 最小验证覆盖单张、批量、两个输入都未连接、同时连接，以及实际产物与输出槽对应关系；界面交互由用户预览。分别报告替身、真实宿主和外部软件的验证范围。

完整实例：[坏像素修复](../../../../extension/siril/nodes/bad_pixels.py) 的 `define_schema()` 声明双输入和双输出，`execute()` 校验输入并选择输出槽，`repair_pixels()` 选择单图／原生序列及普通／CFA 命令；[SirilNodes.tsx](../../../../extension/siril/frontend/SirilNodes.tsx) 的 `updateBadPixelOutputLabels()` 展示不可用和冲突状态；[node.py](../../../../extension/siril/node.py) 的 `path_output()` 处理未使用输出及路径回执。依具体能力调整，不复制该实例的参数或命令组合。

### 文件结果发布

- 直接读取可用的输入路径。确需转换或修改输入时才准备工作副本。保留路径检查以及适配器的调用边界。
- 通过 `for_scope()` 取得节点结果作用域，在 `prepare()` 提供的 `working-*` 内准备产物。使用 `output()` 按端口定位文件或目录，使用 `preview()` 定位预览。发布后的位置分别在 `runtime/cache/nodes/<作用域 UUID>/outputs/<端口标识>/` 和 `previews/` 下。多个实际产物可以对应多个端口，文件格式以业务能力为准。
- 用 `publish(..., files=..., folders=...)` 检查必需产物并替换整套当前结果，再向宿主返回发布后的绝对路径。调用方负责串行发布并阻止过期任务覆盖新结果。生成失败或取消时退出临时工作目录，已有结果可继续读取。
- 改动共享结果存储或预览接入时，用干净的数据根先执行节点并发布正式结果，再为该结果生成只读预览。核对缓存能正常初始化、预览可读，且正式产物的路径和内容保持一致。
- 输出回执和读取方按 [工作流路径契约](../../../../docs/domains/workflow.md) 对齐：`astrophoto_paths` 按 V3 输出顺序保留位置，未发布产物用 `null` 占位。输入预览和单节点运行按连线的实际输出槽取值；该槽不可用时提示用户运行对应上游。Siril 节点用共享的 `path_output()` 生成路径回执。

## 2. 登记节点并生成本地化

节点所有用户可见文案均需支持中英文。按[节点双语开发](node-localization.md)盘点显示位置、定位资源并核对宿主行为。参考其中“导入文件”和“旋转图像”的完整节点实例。

Siril 节点在 `extension/siril/` 的业务模块中提供 `DEFINITION` 和惰性加载的 V3 节点类。将 `DEFINITION` 加入 [registry.py](../../../../extension/siril/registry.py) 的 `NODE_DEFINITIONS`，然后从仓库根运行：

```powershell
python -m scripts.siril_locales
```

宿主注册、HTTP 节点目录和本地化生成共用注册表。若所用命令尚未登记，补齐 [命令定义](../../../../extension/siril/commands.py) 使用的命令数据和 [展示元数据](../../../../extension/siril/command_presentation.py)。收录命令本身不会公开节点。

## 3. 更新契约检查并做最小验证

新增 Siril 节点时，将节点 ID 加入[注册测试](../../../../tests/nodes/test_registration.py)的公开集合，并补齐 [Schema 快照](../../../../tests/nodes/siril_schema.json)。核对已有定向测试是否覆盖新节点的实际行为，缺少覆盖时补上。只有现有筛选无法命中时才调整 [检查入口](../../../../scripts/check_node.py)。

- 根据变更验证节点定义、参数映射、实际产物和关键失败；Siril 可运行 `python -m scripts.check_node <业务 ID>`。
- 本地化变更按[双语最小验证](node-localization.md#4-最小验证与交付)检查。
- 涉及组合约束时，核对适用且开启、适用但关闭、不适用但保存值为开启三种情况及最终命令或请求。涉及可选输出、动态端口或跨节点路径时，验证实际输出槽及下游连线。
- 涉及结果替换或预览时，按风险验证失败后旧结果、取消和正式结果隔离；界面由用户预览。
- 报告实际做过的检查及未验证内容，区分替身、真实处理、真实宿主和用户界面确认。

## 4. 同步节点清单和 Feature 记录

实现和验证后，按实际注册结果更新[节点清单](../../../../docs/domains/node-list.md)。新增、移除、重命名、移动分组，或修改用途、端口条件及源码位置时，更新对应行。登记范围以宿主注册入口为准，端口顺序和条件以实际节点定义为准。

按 [feature-pipeline](../../feature-pipeline/SKILL.md) 更新对应 Feature 的 `DEV.md` 和 `TEST.md`，记录实现变更、实际验证及未覆盖项。

## 节点分组管理

### 1. 确定改动目标

写出目标分类路径或期望排列。新增节点时在[节点方案](node-plan.md)中确定分类。AstroPhoto 目录从宿主 [`/object_info` 读取节点的 `category`](../../../../frontend/src/features/nodes/api.ts)，并按 `/` 拆分层级，省略最外层的 `AstroPhoto`。当前公开目录有 `Data Input`（数据输入，包含导入节点）和 `Siril`。分类由已有节点的路径形成，有节点归入新路径时才会出现该分组。

### 2. 按改动选择入口

| 要改什么 | 修改入口 |
|---|---|
| 移动数据输入节点 | 在 [nodes/scientific.py](../../../../nodes/scientific.py) 修改对应 V3 Schema 的 `category`。导入文件和导入文件夹共用 `PathSourceNode.define_schema()`，汇集和提取各自定义。 |
| 移动 Siril 节点或调整其分组层级 | 在 [command_presentation.py](../../../../extension/siril/command_presentation.py) 找到命令归属及 `WORKFLOW_GROUPS` 映射。[commands.py](../../../../extension/siril/commands.py) 的 `Command.category` 生成完整路径。改单个节点时先检查会共用映射的命令。坏像素修复和图像校准在 [bad_pixels.py](../../../../extension/siril/nodes/bad_pixels.py) 和 [calibration.py](../../../../extension/siril/nodes/calibration.py) 中直接声明分类，这两处也要与相应目录数据对齐。 |
| 添加后续业务域或子分组 | 在该业务的节点模块填写 `AstroPhoto/<业务域>/<子分组>`。在 [locales/zh/main.json](../../../../locales/zh/main.json) 的 `nodeCategories` 为非 Siril 分类补中文标签，键为路径段，段内的点用下划线表示。Siril 分类在 `WORKFLOW_GROUPS` 或 `EXPORT_GROUP` 维护中英文，再运行 `python -m scripts.siril_locales`。标签查找见 [nodeDefinitions.ts](../../../../frontend/src/i18n/nodeDefinitions.ts)。 |
| 调整同层编号分组的先后 | 重新分配相关分类路径段的两位数字前缀，避免同层编号重号，并同步对应中文标签。编号分组只在同层原有的编号位置之间重排。[NodeTree.tsx](../../../../frontend/src/features/nodes/NodeTree.tsx) 的 `buildNodeTree()` 负责这一规则。 |
| 改顶级分组或普通节点的排序方式 | `Data Input` 和 `Siril` 当前没有编号前缀。原始顺序取决于目录输入中各组首次出现的位置及节点顺序，字母排序使用显示标签。改变通用排序策略时，改 [NodesPage.tsx](../../../../frontend/src/features/nodes/NodesPage.tsx) 的排序选项或比较器，以及 [NodeTree.tsx](../../../../frontend/src/features/nodes/NodeTree.tsx) 的 `buildNodeTree()`。需要固定顶级顺序时使用通用规则，供后续业务域复用。 |
| 改目录的视觉排列 | 树行、层级呈现与展开交互在 [NodeTree.tsx](../../../../frontend/src/features/nodes/NodeTree.tsx) 的 `NodeTree` 和 `NodeRow`，相关样式在 [theme.css](../../../../frontend/src/styles/theme.css)。若只调整分组嵌套，修改节点的 `category` 路径。 |

### 3. 验证目录结果

- 改 Python 分类后，按[项目开发说明](../../../../docs/development/setup-and-testing.md)加载更新，检查宿主节点定义返回的 `category`。涉及 Siril 时检查本地化是否同步，并核对 HTTP 节点目录与宿主分类一致。
- 改排序规则时，运行 `pnpm -C frontend exec vitest run tests/components/NodeCatalog.test.ts`，对应检查原始和字母排序下的分组结果。实际目录显示由用户预览。

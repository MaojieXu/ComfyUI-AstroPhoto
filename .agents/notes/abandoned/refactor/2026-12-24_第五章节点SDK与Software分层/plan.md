# 第五章 Node SDK 与 Software 分层重构

2026-12-24 · Active / Refactor · Deep · 计划验证 targeted

**状态：Batch 1～5 已实施，专项验证通过，开发宿主已重载，待用户界面确认与提交。** 本文件最初用于设计，现同时记录实施结果与验证边界。当前工作树已包含第六章 HTTP、MCP 与宿主适配的改动，本章实施保留这些改动。用户已确认保留独立的 `nodes/` 公开契约层，不把整个目录并入 `services/`。

## 1. 结论与范围

第五章处理节点声明、执行契约、软件实现和宿主适配之间的职责。它不实现原生 `IMAGE` / `VIDEO` 迁移、Zarr、数据库或前端页面改版。现有文件节点继续工作，节点 ID、端口 ID、参数 ID、默认值、计算精度、缓存和预览行为不因目录整理改变。

目标分层如下。

```text
astrophoto_software/<software>/nodes
        ↓ 只依赖公开 SDK 与所属 Software
src/astrophoto/nodes/                 公开 Node SDK
        ↓
src/astrophoto/services/nodes/        节点运行时与工作文件服务
        ↓
src/astrophoto/host/nodes/            ComfyUI V3 宿主适配
```

`nodes/` 很薄但仍承担稳定契约。算法作者需要从这里获得端口、参数、控件、声明校验和软件清单类型。把这些类型放进 `services/` 会让每个 Software 依赖运行时，也会使宿主、服务和算法反向纠缠。

目标目录职责如下。

| 位置 | 只负责 | 不得承担 |
| --- | --- | --- |
| `src/astrophoto/nodes/` | 节点声明、类型化端口、参数与组件、声明校验、Batch 派生、软件清单与执行上下文契约、只读 i18n 加载 | 缓存、结果发布、数据库、宿主加载、具体算法、FITS 编解码、ComfyUI 翻译文件写出 |
| `src/astrophoto/services/nodes/` | 输入解析、工作文件转换、几何边界、执行调度、结果与缓存、资源节点操作、预览观察 | ComfyUI Schema 与控件、具体 Software 分支、节点声明定义 |
| `src/astrophoto/host/nodes/` | V3 适配、控件与视图投影、调用者绑定、事件与内部试算、ComfyUI 静态翻译生成 | 算法、缓存规则、数据库判断、具体 Software 实现 |
| `src/astrophoto_software/<software>/` | 稳定软件 ID、节点清单、算法、软件环境或外部程序适配、该软件的中英文资源与测试 | 公共 SDK 定义、通用缓存、宿主注册实现 |

依赖规则保持单向。

- `astrophoto.nodes` 可以读取自身声明的只读资源，不得导入 `astrophoto_software`、`services`、`database`、`storage`、`host`、`api`、`mcp`、Astropy、ComfyUI 或 Torch。
- Software 生产代码只导入自身包和 `astrophoto.nodes`。第三方科学计算库按算法需要导入。
- `services/nodes` 可以依赖 `nodes`、领域类型、仓储和存储，不得导入 ComfyUI 或宿主实现。
- `host/nodes` 可以依赖公开契约和运行时。只有装配入口读取软件清单，通用投影不按具体软件分支。
- 平台专属进程、命名管道和可执行文件元数据留在对应 Software 的适配器。公共 SDK 与通用节点运行时不判断 Windows、Linux 或 macOS。

公开 SDK 保留当前文件节点的 `NodeContext` 和 `RegionReport` 作为执行契约，它们不是运行时实现。上下文只表达本次输入值、输出位置、环境、取消检查、尺寸和测量诊断，不加入会话、缓存、结果库或宿主对象。以后迁移原生 `IMAGE` 时替换执行契约，不在本章同时维护第二套通用执行模型。

## 2. 当前证据

- `src/astrophoto/nodes/` 同时包含声明类型、`NodeContext`、`SoftwareBundle`、Batch 登记，以及 `fits/` 下的 HDU 选择、行序转换和样本缩放。`fits/` 直接依赖 Astropy 与 NumPy，使公开 SDK 绑定了当前工作文件格式。
- `Registration.locale()` 生成宿主所需的中文节点定义，`nodes/declarations/locales.py` 的 `export_locales()` 直接写磁盘。公开契约因此包含 ComfyUI 资源格式和文件写出。
- `src/astrophoto/services/nodes/` 已拥有执行、结果、缓存、资源和预览。`preview/` 与若干 Basic Nodes、Siril 节点共同读取 `nodes.fits` 辅助函数，显示方向、工作像素转换和算法节点边界混在一起。
- `src/astrophoto/host/nodes/` 已负责 V3 Schema、组件投影、标识符转换、原生 `IMAGE` 实验和试算目标。后续重构应继续把宿主格式留在这里。
- Basic Nodes、Siril 与资源节点仍用大量 `Text("English", "中文")` 字面量声明标题、输入输出、参数和选项。Siril 只有未来 `auto_stretch.py` 样板使用 `load_i18n(__file__)`，且该样板与 `image_demo.py` 一直被测试收集、正式发行和普通宿主排除。
- 原有 SDK 用例同时验证声明、翻译写出、FITS 执行、缓存和结果发布，属于多个所有者。公共测试夹具也会导入 Astropy，不能直接证明 SDK 与文件格式解耦。

## 3. 目标契约

### 3.1 公开 SDK

`astrophoto.nodes` 继续作为算法作者唯一需要了解的节点接口。内部可按声明、执行契约、软件登记和本地化拆分文件，公开入口保持清楚，不增加转发层。

- `Input`、`Output`、`Parameter`、`Region`、`Preview`、控件和 `NodeDefinition` 继续只做声明与静态校验。执行时仍由服务层重新核对输入引用、版本、画布、尺寸、参数和输出。
- `SoftwareBundle`、`ExternalProgram`、`Registration` 和 `register()` 保留声明级职责。`register()` 只展开 Batch、检查重复软件和节点 ID，并保持输入输出顺序。
- 删除 `Registration.locale()` 与 `export_locales()` 的宿主职责。节点结构不直接生成 ComfyUI JSON。
- `NodeContext` 和 `RegionReport` 移入独立执行契约模块。它们不依赖 Astropy、ComfyUI、数据库会话或缓存对象。
- `load_i18n(__file__)` 返回 Software 拥有的双语字段。它只读取静态 JSON，不写文件，不访问数据库，不注册节点。

节点 ID、端口名、参数 ID 和序列化值属于用户工作流契约，必须保持。Python 内部文件名、辅助函数名和投影函数可以随职责调整。被删除的旧模块路径不保留兼容别名。

### 3.2 工作文件与 FITS

工作格式是执行层和 Software 适配器的知识，不是节点声明语言。

- 删除 `src/astrophoto/nodes/fits/`。
- 预览与执行服务共用的 `SampleScale`、样本换算、工作文件选择和转换放入 `services/nodes/working_fits.py`，继续遵守 Float32 工作矩阵与显示值规则。
- `BasicNodesEnvironment` 持有 Basic Nodes 的 FITS 读取、HDU 选择、行序换算和保存规则。裁剪、白平衡、背景中和与叠加节点调用自己的环境对象，不再从 SDK 导入 `matrix_rect` 或 `first_image`。
- Siril 的节点形状检查与输入描述放入 Siril 适配器。节点只提交图像路径、固定命令和参数，不解析 HDU 头。
- 普通几何参数仍用显示坐标描述和校验，环境适配器只在落到存储矩阵时处理 `ROWORDER`。没有试算倍率时不做尺寸缩放。
- 不新增通用格式注册表或抽象格式包。当前只有 FITS 工作文件，先让职责归位。

### 3.3 Software 文案与帮助

显示文案由各 Software 独立维护。静态 JSON 随版本提交，不写入 PostgreSQL，也不在运行时生成。

```text
src/astrophoto_software/<software>/
├── bundle.py
├── registry.py
├── environment.py 或 adapter/
├── nodes/<category>/<node>.py
├── i18n/en/
│   ├── bundle.json
│   └── <category>/<node>.json
└── i18n/zh-CN/
    ├── bundle.json
    └── <category>/<node>.json
```

资源路径与节点源码镜像。例如 `siril/nodes/stretch/linear_stretch.py` 使用 `siril/i18n/en/stretch/linear_stretch.json` 和对应中文文件。软件根 `bundle.py` 使用 `bundle.json`。资源包元数据沿用同样相对路径。

每个节点资源包含 `title`、`category`、`description`、按端口 ID 组织的 `inputs` 和 `outputs`，以及按参数 ID 组织的 `label`、`summary`、`description` 和可选 `tips`。选择参数按原机器选项值组织标签，不靠数组顺序对应。默认值、上下界、步长、选项值、节点 ID 和端口绑定继续写在 Python。

`load_i18n(__file__)` 同时校验并载入 `en` 与 `zh-CN`。它返回可由节点直接使用的 `Text` 和参数帮助对象，支持 `i18n.title`、`i18n.inputs.image`、`i18n.parameters.shadowsclip`。参数帮助对象显式携带标签、短摘要、详情和建议。缺少语言、键不一致、重复键、空值或错误类型要在模块导入时报告文件与键。不得静默回退到另一种语言或 Python 字面量。

这些字段必须有实际消费者。原生控件提示和检查器悬停使用短摘要。宿主视图元数据携带说明与建议，现有 `NodeView` / `ParameterControl` 在参数帮助入口展开详情，不新建独立帮助页面。MCP 的节点定义继续读取宿主已返回的组件元数据，不增加协议操作。界面主动策展长文案时仍按原规则控制长度和信息密度。

`locales/zh/nodeDefs.json` 与 `locales/zh/main.json` 仍是 ComfyUI 消费的生成资源，由 `scripts/node_locales.py` 从公开声明和 Software 资源投影，生成逻辑移到宿主侧。生成格式尽量保持当前消费者已解析的结构，不新增第二套前端翻译通道。

## 4. 实施批次

### Batch 1　公开 SDK 与宿主投影分离

- 整理 `nodes/` 内部模块，分离声明、执行契约、软件登记和本地化入口。`__init__.py` 只导出真实公开 API。
- 把 `Registration.locale()` 和 `export_locales()` 移到 `host/nodes/localization.py` 或同职责宿主模块。`scripts/node_locales.py` 调用该投影，不在 SDK 中写文件。
- 保持 `register()` 的 Batch 展开、ID 冲突拒绝、输入输出顺序和组件解析不变。不得把缓存指纹、结果引用或宿主控件 ID 加入 SDK。
- 用独立最小声明测试声明校验、Batch 展开和翻译投影。公共夹具不导入任何具体 Software。

验收 N01 至 N03。SDK 反例导入应被架构检查拒绝。声明测试不需要 FITS 文件、数据库、缓存目录或 ComfyUI 环境。删除的新导出不保留旧别名。

### Batch 2　工作文件适配退出 SDK

- 删除 `nodes/fits/`，把运行时共用的工作 FITS 换算迁至 `services/nodes/working_fits.py`，更新执行和预览导入。
- 扩充 `BasicNodesEnvironment`，让它拥有自己的 HDU 选择、行序换算和读取方法。节点文件只通过 `ctx.env` 调用，不再直接打开 FITS 判断行序。
- 给 Siril 适配器增加私有图像描述检查，替换 `linear_stretch.py` 与 `remove_green_noise.py` 对 `nodes.fits` 的依赖。
- 不改变工作 Float32 规则、`BZERO`、`BSCALE`、`BLANK`、NaN、负值、超过 1 的高光、输出头清理和裁剪放置矩形。

验收 N04 至 N06。对同一组小型合成 FITS 在改动前后比较输出像素、形状和发布元数据，覆盖单色、RGB、TOP-DOWN 与 BOTTOM-UP、空区域和越界区域。SDK 中不得再出现 FITS 或 Astropy 导入。

### Batch 3　Software 自有 i18n 与节点声明迁移

- 在 `nodes/i18n.py` 实现双语资源加载和字段类型，公开 `load_i18n`。加载器不缓存到数据库，不写生成文件，不依赖当前前端语言。
- 将 Basic Nodes、Siril、资源节点和软件 bundle 的标题、描述、端口标签、参数标签、短摘要、详情、建议和选项标签迁入各自 `i18n/`。生产 Software 不再用 `Text` 字面量写显示文案。
- Python 声明保留稳定 ID、机器选项值、默认值、约束、控件种类、Batch 来源、资源动作和软件归属。`Select` 的标签由 `i18n` 按选项值提供。
- 宿主把参数摘要映射到原生控件提示，把摘要、详情和建议作为双语字段投影到现有组件元数据。节点检查器按需展开详情与建议，复用已有表单控件和可访问提示。后端 MCP 协议不新增字段或操作。
- 更新 `scripts/check_i18n.py`，核对每个已注册节点和声明的字段都有中英文资源，语言键与类型一致，资源没有未知或重复键。同步缩减 `scripts/i18n_baseline.json` 中已迁移条目。
- `image_demo.py` 与未来 `auto_stretch.py` 继续被测试、宿主和发行排除。没有正式节点引用的样板文案不进入最终发行包。

验收 N07 至 N09。中英文切换不改变参数值、默认值、工作流序列化或计算。短提示、展开详情和操作建议都来自同一 Software 资源。缺少任一语言、键或占位符时测试必须失败，不能靠英文或中文替代。

### Batch 4　Software 目录与生命周期收口

- 固定每个 Software 的结构为 `bundle.py`、`registry.py`、一个环境或适配目录、`nodes/`、`i18n/`、`tests/`。软件内算法和程序识别留在所属目录。
- `ExternalProgram` 与 `SoftwareBundle` 继续作为 SDK 契约。程序检测、版本验证、会话、管道、可执行文件身份和退出由 Software 适配器实现。`services/software.py` 只管理配置、状态、当前程序快照和启用裁决。
- 保留已确认归属。公共资源节点继续位于 `basic_nodes/nodes/resources/`，由可信本地装配注入。`astrophoto_software/registry.py` 只列出已安装软件，不承载节点算法或宿主投影。
- 清理 SDK、`services/nodes` 和通用 `host/nodes` 中可能出现的具体 Software 判断、Windows 专属调用或外部程序细节。Siril 驱动的平台适配留在 `siril/adapter/`。
- 未来 `IMAGE` 样板和隔离 Demo 不加入正式清单或发行。原生接口迁移仍由后续独立章节实施。

验收 N10 与 N11。软件启停、外部程序变化失效、缓存重算和资源节点可用性保持现有行为。公共运行时对 Basic Nodes 或 Siril 的启停不新增特判。

### Batch 5　测试归属、自动约束与交付

- 拆分 `tests/integration/host/test_node_sdk.py`。纯声明和登记用例进入 `tests/unit/nodes/`，工作文件换算进入 `tests/unit/services/nodes/`，执行、缓存和发布进入 `tests/integration/services/nodes/`，宿主 Schema、回执和标识符留在 `tests/integration/host/`。
- `tests/support/nodes/` 提供不依赖 Astropy 的最小声明夹具。需要真实 FITS 的运行时夹具放入服务集成支持，不能成为 SDK 单元测试的前置依赖。
- Basic Nodes 与 Siril 的算法、软件环境和程序适配测试只留在各自 `tests/`。具体软件继续独立收集和运行。公共测试不得导入具体 Software。
- 采用 FIRST 与 AAA。每条测试使用隔离临时目录和独立预期，围绕一个可观察行为。外部软件真实执行只放在获准的专项验证，默认单元测试用可控边界或纯算法输入。
- 添加属性测试。几何选择在合法范围内往返不丢坐标，越界和错误类型始终拒绝。样本换算在随机整数、浮点、负值、高光和无效像素上满足显式不变量。i18n 加载器对缺键、键类型变化和重复键稳定失败。
- 扩展 `scripts/check_architecture.py`。公开 SDK 禁止依赖宿主、业务运行时、具体 Software 和 FITS 库。Software 生产代码只从框架公共包导入 `astrophoto.nodes`。为每条规则补一个应通过和一个应拒绝的最小样本。
- 同步命名与 Google Style Docstring 检查。公开契约名称按真实接口处理，私有辅助、变量和迁移代码按三层语义命名，不为通过检查增加转发函数。规则维护与业务代码按仓库策略分开。
- 宿主与前端只消费已投影的帮助字段。验证默认悬停显示摘要、展开显示详情和建议、窄宽度及键盘操作可用，不锁死固定像素或内部组件层级。
- 更新架构、Software 开发、测试与发行文档。只在长期规则改变时同步 `AGENTS.md` 和相关 Skill，避免重复描述。打包检查确认每个必需翻译和加载模块进入 ZIP，测试、手册、临时文件和隔离样板不进入 ZIP。

验收 N12。静态检查、目标单元与集成测试、独立 Software 收集、翻译检查、架构反例和隔离解压验证均通过。全量回归、真实宿主、外部 Siril 和统一重载分别沿用用户当次授权，不在本章计划中自动扩大。

## 5. 验收总表

| 编号 | 结果 |
| --- | --- |
| N01 | 公开 SDK 只依赖标准库、共享固定值和自身静态资源，无 FITS、宿主、数据库或 Software 导入 |
| N02 | 声明、Batch 登记、重复 ID 和端口顺序沿用现有结果，独立夹具无需 FITS 或宿主 |
| N03 | ComfyUI 翻译由宿主侧投影生成，SDK 不再写磁盘或理解 ComfyUI JSON |
| N04 | `nodes/fits/` 删除后，工作文件换算只存在于服务层与所属 Software 适配器 |
| N05 | TOP-DOWN 与 BOTTOM-UP 输入产生相同显示语义和预期矩阵结果，裁剪放置元数据不变 |
| N06 | 单色和 RGB 工作像素的类型、范围、NaN、负值与高光逐值保持 |
| N07 | 每个注册节点、端口、参数、选项、短摘要、详情和可选建议都有完整的中英文 Software 资源 |
| N08 | 缺失语言、缺键、类型不符和重复键明确失败，不静默回退 |
| N09 | 生成的中文节点定义与类别资源稳定，前端悬停和展开帮助读取同一资源，切换语言不改变工作流值或计算 |
| N10 | 通用 SDK、运行时和宿主不按具体 Software 或操作系统分叉，平台细节留在软件适配器 |
| N11 | 软件启停、程序变化、缓存失效、资源节点和隔离 Demo 行为不变 |
| N12 | 测试按所有者分层，性质与反例覆盖目标风险，架构检查、发行筛选和文档一致 |

## 6. 文件范围与实施顺序

主要源码范围如下。

- `src/astrophoto/nodes/`
- `src/astrophoto/services/nodes/`
- `src/astrophoto/host/nodes/`
- `src/astrophoto_software/basic_nodes/`
- `src/astrophoto_software/siril/`
- `src/frontend/src/contracts/nodeEditor.ts`、`src/frontend/src/host/widgets/` 与 `src/frontend/src/features/nodeEditor/` 中仅与帮助投影相关的文件
- `scripts/check_architecture.py`、`scripts/check_i18n.py`、`scripts/node_locales.py`、`scripts/release.py`
- `tests/unit/nodes/`、`tests/unit/services/nodes/`、`tests/integration/host/`、`tests/support/nodes/`
- `docs/architecture.md`、`docs/backend/architecture.md`、`docs/modules/software.md`、`docs/backend/development.md`

Batch 1 先固定 SDK 接口和宿主投影。随后公共工作文件适配与 i18n 加载器先合入，Basic Nodes 和 Siril 可由不同负责人按软件目录改造。不要按 Batch 2 和 Batch 3 同时拆给两个人改写同一节点文件。每个节点文件由一名负责人一次性完成格式适配和文案迁移。Batch 4 与 5 在两侧稳定后统一核对，避免长期保留两套声明或重复翻译。

实施前再次核对第六章工作树和受影响的共享接口。本轮已获准修改源码、同步文档与运行专项测试，未包含提交、推送、安装依赖或重载日常宿主。

## 7. 实施结果

- 公开 `astrophoto.nodes` 已独立于宿主、数据库、存储运行时、Software 和 FITS 库。`load_i18n(__file__)` 校验中英文键集、结构、重复键与字段集合；节点声明只保留稳定 ID、机器值、约束、控件与执行逻辑。
- Basic Nodes、Siril 和资源节点的生产文案已迁入各自 `i18n/`。`summary`、`description`、可选 `tips` 与机器值索引的选项标签由宿主投影到原生控件提示和 `astrophoto_components.help`，检查器按需展开详情与建议。
- `nodes/fits/` 已删除。运行时共用换算位于 `services/nodes/working_fits.py`；Basic Nodes 和 Siril 适配器各自持有工作文件访问。TOP-DOWN 与 BOTTOM-UP 行序、样本精度、负值、高光与 NaN 行为不变。
- 宿主翻译投影移到 `host/nodes/localization.py`，`scripts/node_locales.py` 复用该投影生成 ComfyUI 静态资源。未注册的 `image_demo.py`、`siril/nodes/stretch/auto_stretch.py` 及其专属文案不进入发行包。
- 新增 `tests/unit/nodes/`、`tests/unit/services/nodes/test_working_fits.py` 与 `tests/unit/host/test_node_localization.py`；纯声明测试夹具不依赖 Astropy。原 `tests/integration/host/test_node_sdk.py` 的运行时用例迁至 `tests/integration/services/nodes/test_node_execution.py`。
- 架构规则新增 ARCH010～012，并同步反例与正例测试。规则表登记了公开 SDK 的 `load_i18n` 及 `Parameter.summary`、`tips`、`option_labels`；若提交 Git，按 POLICY002 将规则维护与业务代码分开提交。

验证结果：

- `scripts/check_standards.py`：673 个 Python 文件，0 违规；受影响范围 Ruff 检查通过。
- `scripts/check_architecture.py`、`scripts/check_i18n.py`：通过。
- Basic Nodes 单元、契约与打包：209 通过。
- Siril 单元、契约与打包：112 通过。
- 公共节点、宿主本地化、架构、打包与服务节点集成：169 通过。
- 公共宿主集成：148 通过；Software 与环境集成：40 通过。
- 前端 Vitest：825 通过；`typecheck`、`typecheck:test` 与 `eslint --max-warnings 0` 通过；Vite watch 已生成 `js/main.js` 与 `js/assets/main.css` 并持续监听。
- `scripts/release.py check`、隔离构建与 `artifacts --verify-install`：通过，发行清单 422 个文件。
- 受权通过 `scripts/start_astrophoto_dev_host.ps1 -Cpu` 启动新的开发宿主并复用现有 Vite watch；8188 就绪、8765 MCP 运行，实际节点目录包含 Basic Nodes、Siril 与资源节点，隔离 Demo 未加载。

未执行范围：全量公共回归、真实用户页面视觉确认、提交和发布推送。当前开发宿主已加载新模块，前端可在浏览器刷新后观察新参数帮助。

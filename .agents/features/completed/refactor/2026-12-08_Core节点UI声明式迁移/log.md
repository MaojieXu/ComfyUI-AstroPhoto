# Core 节点 UI 声明式迁移

## 当前状态

- 已完成。五个 Core 节点迁移、预览声明统一及单份源缓存已经实施。用户确认修复全部三项审查发现，复测和独立复核均通过，Feature 已归档。

## 当前需求

- R1（已确认）：文件选择、多选、预览等可复用交互由共享节点 UI 提供。节点通过声明绑定控件、端口和预览来源，公共前端负责挂载。
- R2（已确认）：Core 五个内置节点独立于 Siril。Core 继续通过自身 Bundle 注册。
- R3（已确认）：首批覆盖五个 Core 节点。从「导入文件」开始，再复用同一套组件迁移其余四个。
- R4（已确认）：取消跨节点预览链。输入预览使用上游正式输出，输出预览显示本节点正式执行结果。
- R5（已确认）：节点使用统一预览声明，可同时声明输入、输出以及绑定输入的框选和点选。输入和输出在同一预览区域切换，执行完成后保持用户当前选择。
- R6（已确认）：导入文件保留一份预览缓存，相同源文件和倍率时复用；源文件变化后重新生成，节点删除或标签页关闭时清理。
- R7（已确认）：本 Feature 覆盖预览简化和相关局部清理。核对生产调用方和对外契约后决定具体改动。

## 方案与决策

- [节点与扩展组装设计](../../feature/2026-12-08_节点与扩展组装设计/log.md) 已实现 Core 独立注册和预览。新版承接五个节点按 ID 手工挂载的迁移与旧入口清理，沿用 Core 独立预览验收。
- [公共节点系统设计](../../research/2026-12-07_公共节点系统设计/log.md) 提供节点声明、端口、预览和 UI 装配的基础。新版承接控件、端口绑定、预览时机与执行动作的具体声明契约。
- **控件绑定。** 输入端口沿用现有 ComfyUI 自定义 Widget 类型。端口类型已经足以选择控件时直接复用。文件多选的目录来源、预览的输入或输出、已有动作的目标由 Python 节点声明提供。前端映射组件类型和绑定参数，组件只读写声明关联的端口或展示对应结果。
- **前后端归属。** `extension/core/nodes/` 保留五个节点的声明与业务调用，`extension/core/bundle.py` 保留 Core 注册。`astrophoto/workflow/` 持有公共声明、文件预览服务和缓存，`astrophoto/host/` 持有 V3 宿主适配及节点上下文。 `frontend/src/node_components/` 提供文件与文件夹选择、多选、预览、框选、点选及已有动作控件。
- **预览声明。** 面向节点作者统一声明输入、输出和选区，具体类型及前后端载荷在核对既有消费者后确定。文件只读预览与执行后预览保留各自触发时机，Siril 的现有专属预览能力需逐项核对。
- **行为边界。** 保留节点 ID、端口和现有执行契约。Siril 参考文件选择器和现有共享组件消费者需保持可用。跨节点预览链已取消。

### Pi 评估与后续设计（已确认方向，待实施）

- Pi 的[节点后端架构评估原文](pi节点后端评估.txt)基于只读静态检查，未运行测试或真实宿主。其提出收拢预览声明及注册、去除导入文件预览第二份缓存复制、核对未使用字段和转发；这些是待逐项验证的建议。
- 评估认为 `Preview` 的输入输出及选区当前没有生产节点声明，`PreviewConfig` 在 AutoStretch 和 Asinh 中的候选调用未配置，候选发现跳过这些声明。现有消费者数量不足以取消用户已确认的输入、输出及选区能力；统一声明必须承接这些能力。
- 独立源码核对确认，导入文件预览的输入缓存之后存在第二次文件复制。Pi 报告声称启动时构建 71 次 Schema 不准确，`registered_file_previews` 先筛选 `FilePreview`，当前仅为匹配节点构建 Schema。上述核对为静态检查。
- 用户取消跨节点预览链后，输入预览读取上游正式输出。一个节点可同时声明输入和输出预览，前端提供切换，正式执行完成时保持当前选择；矩形和点选绑定输入图像并返回原图像素坐标。
- 导入文件预览复用一份缓存。实施时保留源版本和倍率失效、只读原件、缓存所有权、并发发布、取消、预算和清理行为，核对缓存格式与 PNG 输出的实际契约。
- Pi 建议将预览注册表收拢，核对 `FilePreview` 未用字段及多余三元组、重复输出缓存、`FormalResult.provenance`、`publish_outputs`、重复清理条目、汇集计数和重复覆盖。每项先核对调用方、业务规则及公开接口，避免把静态建议当作已验证事实。其关于删除 Preview、选区和候选管线的建议需按保留的通用能力重新设计。
- Pi 另报告请求取消与线程等待、声明校验时机、处理缓存键、候选 trigger、内部默认值、文档与错误码差异及 `/fits/assets` 消费者情况；具体触发、严重程度和修复范围待独立核实。公开接口和 Siril 专属能力的删除尚未确定。
- 实施顺序：核对四类现有声明和消费者；设计统一声明与发现载荷；迁移公共挂载及输入输出切换；简化导入文件缓存；逐项清理已核实的局部冗余；同步契约、闭环测试和独立审查。详细草案见项目暂存的预览简化计划，当前有效决定以本记录为准。

### Core 目标目录（已确认）

```text
extension/core/
├── __init__.py
├── bundle.py
└── nodes/
    ├── __init__.py
    ├── registry.py
    ├── file_source.py
    ├── folder_source.py
    ├── aggregate.py
    ├── extract_files.py
    └── collect_result.py
```

节点文件声明端口、处理函数和 UI 绑定。公共前端统一挂载共享组件。五个节点完成切换后移除 `extension/core/frontend/`。

### 公共节点文件结构（已确认）

```text
frontend/src/node_components/
├── index.ts                  # 注册公共 Widget，按节点声明挂载额外控件
├── fileWidgets.tsx           # 文件、目录、关联目录多选与参考文件控件
├── nodeActions.tsx           # 绑定和展示已有的节点动作
└── preview/
    ├── declaredPreview.tsx   # 根据声明绑定预览来源和生命周期
    ├── NodePreview.tsx       # 节点内预览、拉伸模式和放大入口
    ├── ImagePreview.tsx      # 共享图像视图
    ├── Inspector.tsx         # 大图查看
    ├── RectangleSelect.tsx   # 框选
    ├── PointSelect.tsx       # 点选
    ├── coordinates.ts        # 界面坐标与图像像素转换
    ├── fitsPreview.ts        # 调用后端 FITS 预览服务
    └── …                     # 沿用现有倍率、设置、参数和样式文件

astrophoto/
├── workflow/
│   ├── node_definition.py    # NodeDefinition、端口、双语文本和声明装配入口
│   └── preview/
│       ├── definition.py     # Preview、FilePreview 和预览绑定声明
│       ├── routes.py         # 节点能力和预览的 HTTP 入口
│       ├── stretch.py        # FITS 预览渲染和显示拉伸
│       └── …                 # 沿用现有文件缓存、帧、设置和候选处理
└── host/
    ├── scientific_node.py    # ScientificNode、原生路径端口与宿主存储上下文
    └── extension.py          # 宿主加载、节点注册、收集和发布节点能力
```

以「导入文件」为例，Core 声明文件选择器及 `file_path` 的预览能力。前端挂载已有控件并读取声明指定的输出，后端文件预览层执行渲染和缓存。预览尺寸标签显示渲染分辨率，框选和点选沿用原图像素坐标。

### 实施顺序

1. **建立共享入口。** 把输入 Widget 注册从 Core 入口移到公共前端，保留 `ASTRO_REFERENCE_FILE`。收拢重复的 Python 声明和端口导出，建立有类型的 UI 声明、能力发现与前端挂载。公共路径的迁移同步更新 Core、Siril 及前端入口的引用，保留同一个 ComfyUI 构建入口和发行产物。
2. **打通导入文件。** 用现有文件输入类型挂载选择器，用 `FilePreview` 声明读取 `file_path`，在正式运行前显示 FITS。保持已有素材 ID、默认倍率、拉伸及导入文件现有缓存。将预览来源和缓存适用性表达为能力，迁出共享层按 Core 节点 ID 分支的判断。这个节点的新入口与旧挂载在同一步切换。
3. **迁移导入文件夹和提取文件。** 将目录选择、目录展开以及文件多选接入共享组件。用命名端口绑定提取节点的目录，保留工作流中多选的现有值格式及输出语义。
4. **迁移汇集文件和结果入库。** 汇集按现有动态输入规则展平文件来源，汇集和提取通过共享动作提交当前节点的部分工作流。结果入库通过执行回执读取已登记的素材 ID，按声明显示预览。
5. **清理旧入口。** 五个节点全部通过声明挂载后移除 `extension/core/frontend/` 的旧入口和节点专用挂载。核对素材页创建节点等业务入口的映射，现有合法消费者继续工作。同步源码引用、架构文档、打包清单与产物。
6. **闭环验收。** 业务实施阶段记录待验证场景。闭环阶段补齐验收，更新既有测试和新增覆盖，运行全量测试与必要检查，核对实际宿主及发行加载，再调用独立 Subagent。按 P0–P2 报告发现，由用户决定修复与延期。

## 验收场景

以下为已定稿计划的验收场景。已核对宿主加载和公开声明，完整场景待闭环。

### S1：导入文件自动挂载（R1、R2）

- 在 Siril 停用的宿主创建「导入文件」并选择本地 FITS。选择器和预览各挂载一次，正式执行前可看图。核对已有素材 ID、预览缓存和重连恢复。

### S2：导入文件夹和提取文件（R1、R3）

- 用目录或已登记子帧组查看 FITS 列表。提取文件的多选跟随绑定的目录端口，预览显示已选文件。核对空选、单选、多选的现有输出行为，其中多选保留单文件输出的阻断语义。确认「开始复制」提交当前节点所需分支。

### S3：汇集文件和结果入库（R1、R3）

- 核对文件与文件夹动态输入的顺序、有单项不可读时仍显示其他可读来源、单节点复制和正式输出。结果入库在正式执行后显示本次入库结果，打开预览不会新增素材。

### S4：宿主加载与共享组件兼容（R1、R2）

- 使用发行构件验证侧栏和五个节点、控件无重复挂载、Siril 的参考文件选择和共享预览仍可使用。闭环时更新验收和既有用例、补新增测试、全量测试并独立审查。

### S5：运行中的预览和控件生命周期（R1、R2）

- 验证只读画布、输入切换、执行回执、节点移除与重连。只读状态限制编辑，旧预览请求随输入切换或移除取消，重连按现有行为恢复。同一张预览的折叠、拉伸和大图状态沿用现有交互。

### S6：公共节点目录和坐标契约（R1、R2）

- 核对共享控件、工作流声明和宿主适配分别位于已确认目录，五个节点切换后旧 Core 前端目录已移除。在缩小倍率下核对预览标签显示渲染尺寸，框选或点选输出对应位置的原图像素坐标。

### S7：统一输入输出预览（R4、R5）

- 节点同时声明输入、输出与选区。输入预览读取上游正式输出，在输入上框选和点选；正式执行后可切换查看输出，且当前选择保持不变。切换、节点移除与取消时释放相关资源。
- 验收覆盖：Chromium 挂载组合预览，使用上游正式路径加载输入，执行前后分别检查当前视图、切换后的输出和同一预览区域；独立验证框选、点选返回原图坐标。真实 ComfyUI 执行器另核对 `IMAGE` 输出生成临时预览。

### S8：单份文件预览缓存（R6）

- 对同一 FITS 使用不同倍率与拉伸模式，核对预览内容、复用与尺寸。源文件变化后重新生成，节点删除或标签页关闭后清理；覆盖并发和取消场景。
- 验收覆盖：HTTP 集成测试使用 1/2/4/8/16 倍率及三种拉伸模式，检查每次仅保留一份 FITS、复用时文件时间戳不变、源更新后重新生成，并核对节点移除、标签页关闭及连接失联回收。

### S9：Pi 评估逐项核对（R7）

- 对报告中的声明、注册、重复复制、字段和局部清理逐项记录调用方、决定、改动与验证；核对现有 Core、Siril 和公开接口消费者。
- 当前验证：仅完成上述静态核对，其他事项待逐项核查。

### 本轮实施与核查

- Core 文件、输入、输出、输入输出组合与参数候选统一通过 `NodeDefinition.preview` 声明。文件使用 `Preview.files(...)`，候选使用 `Preview.parameter_change(port, candidate)`。导入文件声明单份缓存绑定的输入端口，宿主只维护一个预览注册表。文件预览接口继续发布当前 Core 前端使用的载荷。
- Siril AutoStretch、Asinh 的旧通用声明没有提供候选函数，原公共发现均跳过，已移除这两条元数据。保留 Siril 专属预览和公共候选执行入口，后者接受新的统一声明。
- 已清理未读的正式结果凭证来源副本，保留发布时的来源记录。删除无生产调用的 `publish_outputs`、重复的输出目录清理项、无仓库消费者的汇集计数及 Siril 重复的指纹方法。旧测试中的声明类型、缓存目录和发布辅助方法随闭环适配。
- `/fits/assets` 可能存在外部消费者，保留公开入口。FITS 请求断开和线程等待、其他接口错误码差异涉及独立的运行或对外行为，保留为评估项。
- 受影响 Python Ruff 检查通过，Git diff 空白检查通过。8188 开发宿主重启并确认五个 Core 的预览载荷与重启前一致，公共候选列表仍为空，前端资源 HTTP 200。重新生成的 HTTP Schema 与已提交到工作树的清单一致。真实画布交互、FITS 缓存生成和测试闭环待验证。

### 闭环验证记录

- 代码基线为 `038564100d1fb1d028f845cee3f4ec2c1b1c7a81`，审查范围包括当前工作树中的本 Feature 变动和新增节点组件。
- Python 节点和后端 788 通过、57 跳过；HTTP 集成 311 通过、1 跳过、1 个真实宿主用例在独立命令中通过；发行包 33 通过；MCP 388 通过。
- Chromium 组件测试 50 个文件、425 个用例通过。类型检查、Lint、构建产物验证、Chromium 代理前缀检查和全量 Python Ruff 通过。
- 预览及缓存 HTTP 专项 4 通过。真实 ComfyUI 在独立进程执行连接后的 V3 节点并生成 64×64 RGB 输出预览；真实 8188 的状态接口与导入文件输出类型验证通过。
- 真实 Siril 1.4.5 追加回归首次为 300 通过、1 失败。失败用例原先匹配原始 CLI 文案，生产代码返回稳定业务错误 `SIRIL_RUN_FAILED`。改为核对错误码后，该用例及真实 CLI 回归组复跑通过，整组 301 通过。
- 旧前端整页宿主回归的工作流基线文件当前缺失。真实宿主覆盖为运行状态、节点注册与输出类型，真实执行器覆盖正式输出预览。组合预览交互和缓存生成使用 Chromium 组件测试与 HTTP 集成测试覆盖。

### 独立审查发现

独立只读审查未发现 P0，报告 1 项 P1、2 项 P2。触发条件基于源码，实际频率未知。用户选择全部修复。

| 分级 | 位置与触发 | 影响与处理建议 |
| --- | --- | --- |
| P1 | [公共控件挂载](../../../../../frontend/src/node_components/index.ts#L12)首次声明请求因断线、超时或重启失败。 | 已创建的节点在重连后仍缺预览或复制按钮。建议重试仍在图中的待挂载节点，并避免重复挂载。 |
| P2 | [公共控件挂载](../../../../../frontend/src/node_components/index.ts#L14)等待声明时，节点在首次加入画布之后立即被移除。 | 节点可能在删除后仍挂载控件、定时器和事件监听。建议用节点移除生命周期取消未完成的挂载。 |
| P2 | [组合预览](../../../../../frontend/src/node_components/preview/mountNodeWidgets.tsx#L92)输入正在加载时切到输出，或输出可见时上游再次执行。 | 隐藏的输入仍会继续加载、保留 PNG 或发起新请求。建议让当前视图参与请求生命周期，切换后取消隐藏输入请求。 |

### 修复与独立复核

- P1 已关闭。现有节点在宿主重连时重新请求声明，同时处理重连早于旧请求失败的竞争。回归验证重连后仅挂载一次。
- 两项 P2 已关闭。节点移除时取消未完成的挂载并保留原回调；切换到输出时取消输入请求，隐藏输入不会因上游结果更新而发请求。回归验证晚到响应、请求取消和当前输出视图保持。
- 修复后前端全量 Chromium 50 文件、427 项通过，类型检查、Lint、构建及代理加载检查通过。Python、MCP 和真实宿主后端沿用本轮闭环结果。
- 原独立审查者已逐项复核，确认三项均关闭，无新增发现。旧整页宿主脚本所需的基线工作流仍缺失；真实组件交互、HTTP 缓存流程和实际宿主输出分别由上述测试覆盖。

## 影响文件

- 2026-12-08｜新增｜`.agents/features/active/refactor/2026-12-08_Core节点UI声明式迁移/log.md`｜建立需求和验收草案。
- 2026-12-08｜移动及修改｜`.agents/features/paused/feature/2026-12-08_节点与扩展组装设计/` → `.agents/features/active/feature/2026-12-08_节点与扩展组装设计/`｜恢复并关联。
- 2026-12-08｜移动及修改｜`.agents/features/paused/research/2026-12-07_公共节点系统设计/` → `.agents/features/active/research/2026-12-07_公共节点系统设计/`｜连同四份附件恢复并关联。
- 2026-12-08｜修改｜`.agents/features/paused/feature/2026-12-07_Extension生命周期与声明式接入/log.md`｜修正指向公共节点系统设计及附件的引用。

- 2026-12-08｜修改｜`astrophoto/host/bootstrap.py`、`astrophoto/host/bundles.py`、`astrophoto/host/extension.py`、`astrophoto/workflow/node_definition.py`、`astrophoto/workflow/preview/definition.py`、`astrophoto/workflow/preview/routes.py`、`extension/core/bundle.py`、`extension/core/nodes/aggregate.py`、`extension/core/nodes/collect_result.py`、`extension/core/nodes/extract_files.py`、`extension/core/nodes/file_source.py`、`extension/core/nodes/folder_source.py`、`extension/frontend-entry.ts`、`frontend/src/host/runFileNode.ts`、`frontend/src/main.ts`、`frontend/src/features/storage/StoragePage.vue`、`frontend/src/features/storage/useStorageLifecycle.ts`｜变更。
- 2026-12-08｜修改｜`extension/siril/node.py`、`extension/siril/frontend/api.ts`、`extension/siril/frontend/CropRegion.tsx`、`extension/siril/frontend/SingleImagePreview.tsx`、`extension/siril/frontend/SirilNodes.tsx`｜共享组件引用。
- 2026-12-08｜修改｜`docs/README.md`、`docs/architecture.md`、`docs/development.md`、`docs/modules/workflow.md`、`docs/modules/frontend.md`、`docs/modules/siril.md`、`docs/api/http/contracts.md`、`docs/api/inventory.json`、`.agents/skills/comfy-frontend/SKILL.md`、`.agents/skills/comfy-frontend/references/components.md`、`.agents/skills/comfy-frontend/references/host-interactions.md`、`.agents/skills/comfy-frontend/references/host-ui.md`、`.comfyignore`、`scripts/release.py`、`js/main.js`、`js/assets/main.css`｜文档与构建。
- 2026-12-08｜移动｜`extension/node_components/scientific.py` → `astrophoto/host/scientific_node.py`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/index.ts` → `frontend/src/node_components/index.ts`｜归入共享层。
- 2026-12-08｜移动｜`extension/core/frontend/CommonNodePreview.tsx` → `frontend/src/node_components/preview/FileNodePreview.tsx`｜归入共享层。
- 2026-12-08｜移动｜`extension/core/frontend/corePreview.css` → `frontend/src/node_components/preview/fileNodePreview.css`｜归入共享层。
- 2026-12-08｜移动｜`extension/core/frontend/fileWidgets.tsx` → `frontend/src/node_components/fileWidgets.tsx`｜归入共享层。
- 2026-12-08｜移动｜`extension/core/frontend/inputFiles.ts` → `frontend/src/node_components/preview/inputFiles.ts`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/ImagePreview.tsx` → `frontend/src/node_components/preview/ImagePreview.tsx`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/PointSelect.tsx` → `frontend/src/node_components/preview/PointSelect.tsx`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/RectangleSelect.tsx` → `frontend/src/node_components/preview/RectangleSelect.tsx`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/coordinates.ts` → `frontend/src/node_components/preview/coordinates.ts`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/imagePreview.css` → `frontend/src/node_components/preview/imagePreview.css`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/mountNodeWidgets.tsx` → `frontend/src/node_components/preview/mountNodeWidgets.tsx`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/preview/Inspector.tsx` → `frontend/src/node_components/preview/Inspector.tsx`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/preview/NodePreview.tsx` → `frontend/src/node_components/preview/NodePreview.tsx`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/preview/declaredPreview.tsx` → `frontend/src/node_components/preview/declaredPreview.tsx`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/preview/fitsPreview.ts` → `frontend/src/node_components/preview/fitsPreview.ts`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/preview/inspector.css` → `frontend/src/node_components/preview/inspector.css`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/preview/nodeParameters.ts` → `frontend/src/node_components/preview/nodeParameters.ts`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/preview/nodePreview.css` → `frontend/src/node_components/preview/nodePreview.css`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/preview/previewFactor.ts` → `frontend/src/node_components/preview/previewFactor.ts`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/preview/sessionSettings.ts` → `frontend/src/node_components/preview/sessionSettings.ts`｜归入共享层。
- 2026-12-08｜移动｜`extension/node_components/frontend/preview/settings.ts` → `frontend/src/node_components/preview/settings.ts`｜归入共享层。
- 2026-12-08｜新增｜`frontend/src/node_components/bindings.ts`、`frontend/src/node_components/nodeActions.tsx`｜解析共享声明并挂载复制动作。
- 2026-12-08｜删除｜`extension/core/frontend/index.ts`、`extension/core/frontend/aggregate.ts`、`extension/core/frontend/collectResult.ts`、`extension/core/frontend/extractFiles.ts`、`extension/core/frontend/fileSource.ts`、`extension/core/frontend/folderSource.ts`｜按节点 ID 挂载的旧适配。
- 2026-12-08｜删除｜`extension/node_components/__init__.py`、`extension/node_components/definition.py`、`extension/node_components/ports.py`、`extension/node_components/preview.py`｜并入公共工作流声明。
- 2026-12-08｜新增｜`.agents/features/active/refactor/2026-12-08_Core节点UI声明式迁移/pi节点后端评估.txt`｜保存用户提供的 Pi 只读评估原文。
- 2026-12-08｜修改｜`.agents/features/active/refactor/2026-12-08_Core节点UI声明式迁移/log.md`｜记录评估、静态核对、更正、已确认方案及验收。
- 2026-12-08｜修改｜`astrophoto/workflow/preview/definition.py`、`astrophoto/workflow/node_definition.py`、`astrophoto/workflow/preview/routes.py`｜增加同一声明的输入输出预览和输出端口校验，并发布正式路径输出。
- 2026-12-08｜修改｜`frontend/src/node_components/bindings.ts`、`frontend/src/node_components/preview/mountNodeWidgets.tsx`｜组合预览切换与输入选区绑定，输入读取上游正式执行回执。
- 2026-12-08｜修改｜`astrophoto/workflow/preview/file_chain.py`、`astrophoto/workflow/preview/file_cache.py`、`astrophoto/storage/node_results.py`｜源预览直接使用输入缓存，移除无调用方的第二次输出发布。
- 2026-12-08｜修改｜`docs/api/http/contracts.md`、`docs/api/inventory.json`、`js/main.js`、`js/assets/main.css`｜同步接口及前端构建产物。
- 2026-12-08｜修改｜`frontend/src/node_components/index.ts`、`frontend/src/node_components/preview/mountNodeWidgets.tsx`、`frontend/tests/components/NodeComponents.test.ts`、`frontend/scripts/check-proxy.mjs`、`js/main.js`｜处理重连、移除与切换预览，补齐回归并重建前端产物。
- 2026-12-08｜移动｜`.agents/features/active/refactor/2026-12-08_Core节点UI声明式迁移/` → `.agents/features/completed/refactor/2026-12-08_Core节点UI声明式迁移/`｜归档历史路径及对应评估附件，更新两条关联记录。

## 关键变化

- 2026-12-08：用户确定共享控件通过节点声明拼接，要求新建 Feature 并恢复两条相关记录。业务代码尚未实施。
- 2026-12-08：用户确认首批覆盖五个 Core 节点，补充迁移顺序和验收场景，待整体方案确认。
- 2026-12-08：用户确认迁移后的 Core 目录结构，将五个节点切换后移除 `extension/core/frontend/` 纳入迁移完成条件。
- 2026-12-08：用户确认完整迁移计划，进入待实施状态。
- 2026-12-08：用户确认公共前后端文件结构并补入迁移计划，增加对应验收场景。
- 2026-12-08：按确认方案实施。五个 Core 节点通过统一能力接口挂载共享控件，来源预览由后端将输出端口 ID 解析为宿主槽位。前端共用 FITS 请求逻辑，框选与点选继续读取原图坐标尺寸。
- 2026-12-08：复用前端监听构建并核对 JS 入口产物，前端类型检查和 lint、受影响 Python 入口 Ruff 通过。重启 8188 开发宿主，公开接口返回五个 Core 文件控件声明，导入文件对象定义可读，前端 JS 返回 HTTP 200。五个节点的画布交互、测试路径适配、全量测试和独立审查留到闭环。
- 2026-12-08：用户确认取消跨节点预览链、统一输入输出和选区声明、同一视图切换并保持选择、导入文件一份缓存，以及纳入相关局部清理；方案定稿，尚未实施。
- 2026-12-08：开始实施。新增 `Preview.both` 组合声明与前端切换，单份 FITS 缓存直接渲染；补充节点执行回执中的路径输出供输入预览使用。前端类型检查、lint，相关 Python Ruff 检查通过。8188 开发宿主重启后状态正常、五个 Core 文件声明可查询、前端资源 HTTP 200；真实画布交互、缓存实际生成和旧测试适配未验证。现有 FileDisplay、FilePreview 与 PreviewConfig 尚未统一，Pi 报告中的其他清理事项仍待核查。
- 2026-12-08：完成三类旧预览声明迁移、统一宿主注册和已核实的局部清理，更新开发文档并完成宿主接口验证。受影响代码包括 `astrophoto/workflow/preview/candidates.py`、`definition.py`、`routes.py`、`file_chain.py`、`file_cache.py`、`astrophoto/workflow/node_definition.py`、`results.py`、`execution/inputs.py`、`astrophoto/host/bootstrap.py`、`extension.py`、`astrophoto/storage/node_results.py`、五个 Core 节点以及 Siril 的 `node.py`、`_dependencies.py`、`nodes/autostretch.py` 与 `nodes/asinh.py`。
- 2026-12-08：适配旧声明、宿主替身、浏览器注册及发行断言，补齐组合预览保留选择和单份缓存源变更测试。常规全量套件与必要检查已通过，已启动独立只读审查。
- 2026-12-08：用户批准全部修复。更新公共控件注册、组合预览、Chromium 回归测试及代理检查桩，复测通过。独立审查者确认三项均关闭，Feature 和 Pi 评估原文一并归档。

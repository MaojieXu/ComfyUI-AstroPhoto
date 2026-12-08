# 节点与扩展组装设计

## 当前状态

- 已完成并归档 Siril 首期。重连恢复问题已修复，回归测试及独立复核通过。多处理扩展组合与第二类接入保留为后续工作。
- [Core 节点 UI 声明式迁移](../../refactor/2026-12-08_Core节点UI声明式迁移/log.md) 已完成五个 Core 节点的 UI 接线迁移。

## 当前需求
- R1（已确认）：Node 封装自身的声明和执行逻辑，按功能分组并排序后显式加入所属 Extension 的节点集合。
- R2（已确认）：各 Extension 显式加入项目最终 Extensions 集合。
- R3（设计范围）：明确最终 Extensions 集合如何接入 ComfyUI V3，以及节点、后端能力和前端贡献的归属。
- R4（已确认）：Siril 详情页的「连接配置」负责配置并验证 CLI，验证通过后外层开关才允许启用。首次启用时，通用 Extension 生命周期初始化 `.astrophoto/extensions/siril/`，用于日志、设置和扩展所需的模型、脚本等资源。
- R5（已确认）：关闭 Siril 后，AstroPhoto 节点目录隐藏 Siril 节点。已有工作流仍能识别节点，停用时无法执行 Siril 处理。
- R6（已确认）：空闲时，清除 CLI 配置并自动关闭 Siril。有 Siril 任务正在运行时，仅提示任务结束后重试，沿用现有提示方式。

## 方案与决策
- 与[公共节点系统设计](../../../active/research/2026-12-07_公共节点系统设计/log.md)的 R4 衔接。该记录集中讨论 Node 自身的声明，本 Feature 细化跨层组装。既有 Siril 节点声明迁移见[节点接口单轨迁移](../../../paused/refactor/2026-12-06_节点接口单轨迁移/log.md)。
- 当前源码中，根 `comfy_entrypoint()` 返回一个 `AstroPhotoExtension(SirilBundle())`，`get_node_list()` 聚合通用节点和一个可选处理 Bundle 的节点，前端入口独立传入 `[sirilBundle]`。现有边界见[项目架构](../../../../../docs/architecture.md)。
- 显式声明、集中装配：Node → 按能力分组并排序的节点集合 → Siril Extension → 项目 Extensions 集合 → ComfyUI V3 加载入口。宿主注册负责让已有工作流识别节点，Extension 的启停负责使用许可与 AstroPhoto 节点目录的可见性。
- 连接配置和运行生命周期有独立入口。CLI 路径在首次启用前即可验证并保存，扩展专属目录由首次启用触发初始化。目录使用稳定标识 `siril`。
- 实施细节：每层声明的类型与命名、通用节点归属、组合冲突及可选扩展缺席的处理、后端路由和前端贡献的接入方式，以宿主契约和现有实现核定。

### 通用接口边界（已确认）

- 用户已明确：通用接口须适用于 Siril、PixInsight、Fire、ASIAIR、N.I.N.A. 等不同集成。CLI 是 Siril 的接入细节。具体产品的接入方式及开放能力按各自公开资料核实。

| 边界 | 拟定契约 |
| --- | --- |
| 扩展声明 `ExtensionDefinition` | 稳定 ID、名称、有序的节点分组、可选的配置页面与能力。节点继续使用 `NodeDefinition`，ComfyUI 节点 ID 独立于启用状态。 |
| 接入适配 `IntegrationAdapter` | 各扩展拥有自身配置类型、配置校验和状态检查；按需提供运行资源的启动与释放。可接入本地程序、插件、网络服务、设备或文件目录。不存在统一 CLI 路径、地址、进程或命令字段。 |
| 通用生命周期 | 统一持有启用状态、按扩展 ID 分配目录并协调启停。启用前由适配器验证适用的前置条件。保存配置、用户是否启用、运行时是否可用是三个独立事实。 |
| 能力与节点 | 每个扩展只声明已实现的能力。节点通过明确的能力接口执行相应业务，如处理图像、读取会话、导入文件；不把操作包装成跨扩展通用命令字符串。只提供导入的扩展也可以没有节点。 |
| 前端与 HTTP | 已确认：软件管理共用状态和开关，各扩展提供自己的配置页并维护字段、验证和专属交互。Siril 优先复用现有 `/astrophoto/v1/software/siril` 状态、配置、开关和清除接口；新扩展按实际需求提供路由。 |

- 示例：Siril 详情验证本地 CLI；N.I.N.A. 可作为插件/API 接入的设计样例，验证配置与可达性；PixInsight 可用官方 PJSR 作为脚本集成的调查起点。ASIAIR 需先核实可用的公开接入途径；如果只支持正式文件交付，则只规划文件导入能力。Fire 的具体产品与接入契约待核实。
- 状态示例：一个已验证、已启用的网络扩展临时离线，仍保持用户选择的启用状态，并单独显示当前不可用。Siril 的主动清除配置仍按已确认方案关闭扩展；有任务运行时只提示稍后重试。
- 已确认：第一版每个 Extension 只有一个接入目标。用 `extension_id` 定位唯一配置、开关和运行实例，不引入目标 ID 或多实例切换。
- 最小接口职责（方法名为示意）：`ExtensionDefinition` 提供 ID、名称、有序节点集合与可选配置页/能力；适配器提供各自的配置验证和可用性检查，按需接入启停钩子；通用层提供 `status(extension_id)`、`enable(extension_id)`、`disable(extension_id)` 并负责目录与运行状态。
- 外层状态分别表达配置校验结果、用户启用意愿和当前可用性。Siril 保留自己的配置与清除操作；有任务时，清除返回既定提示，空闲时清除并关闭。
- 设计走查建议：以 Siril 的本地程序路径和一个插件/API 或文件型接入对比校验接口。它们使用同一个装配与启停流程，配置内容和业务调用各由适配器处理。第二个扩展用于验证接口形状，未决定实施范围。

## 验收场景
### S1：从 Node 追溯到所属 Extension（关联 R1）
- 以 Auto Stretch 和一个通用节点为例，从节点声明追溯到 Extension。预期能指出声明位置、节点归属，以及新增同类节点时需要修改的入口。
- 当前验证：未执行，待设计走查。

### S2：从 Extension 集合追溯到宿主加载（关联 R2、R3）
- 以同时包含通用能力和 Siril 能力的组合为输入，沿最终 Extensions 声明走到 V3 入口。预期能列出宿主得到的节点、各类贡献和它们的来源，并说明前后端如何保持对应。
- 当前验证：未执行，待设计走查。

### S3：检查可选扩展和标识冲突（关联 R2、R3）
- 分别以缺少可选 Extension、重复节点 ID 和重复扩展标识为输入。预期方案说明各自的加载结果、冲突发现阶段和可定位到的声明。
- 当前验证：未执行，待设计走查。

### S4：配置 CLI 后首次启用（关联 R4）
- 前置条件：Siril 未配置且专属目录尚不存在。先进入详情页验证并保存 CLI，再返回软件管理打开开关。预期验证通过前无法开启，首次启用后初始化目录及运行服务。
- 当前验证：未执行。

### S5：停用后保留工作流识别（关联 R5）
- 前置条件：Siril 已启用，工作流含 Siril 节点。关闭开关并重新打开该工作流。预期 AstroPhoto 目录隐藏 Siril 节点，已有节点仍能识别，执行时提示先启用。
- 当前验证：未执行。

### S6：清除配置与任务状态（关联 R5、R6）
- 在 Siril 处理任务运行中尝试清除配置。预期提示任务结束后重试，任务和配置保持原状。任务结束后清除，预期配置被清除、开关自动关闭、节点从 AstroPhoto 目录隐藏。
- 当前验证：未执行。

### S7：同一通用接口接入不同类型的目标（关联 R2、R3、R4）
- 以 Siril 本地程序与一个网络或文件型适配器为例走查。预期两者各自拥有配置页、校验和能力，复用通用状态与启停；每个扩展只有一份目标配置。网络临时不可用时，单独反映可用性。
- 当前验证：未执行。第二类适配器可用于接口走查，其产品接入实施未列入本次确认范围。

### 首期实施与验收证据

- S1/S2：实际开发宿主 8188 重启后返回 AstroPhotoSirilAutoStretch 的对象定义。真实 Siril 1.4.5 的测试从 V3 Auto Stretch 执行到结果收录及导出，已有节点实现未迁移。
- S4：HTTP 集成验证未配置拒绝启用、保存有效配置后开关仍关闭且目录未创建、首次启用创建 logs/settings/resources、重复启用复用同一份服务。真实宿主重新开库后恢复已启用的 Siril 1.4.5 及上述目录。
- S5/S6：后端验证关闭时拒绝开始预览、任务占用时清除返回 423 SIRIL_BUSY 并保留配置、空闲时清除路径并自动关闭且目录保留。真实宿主节点目录的可见性待用户预览。
- S3/S7：其他扩展、多个处理扩展组合与跨接入类型走查留在后续设计阶段。当前项目入口只装配 Siril 和已有通用节点。
- 验证：Ruff 通过；两批相关 pytest 共 171 项通过、24 项跳过，其中集成批次使用本机 Siril 1.4.5，回归批次按默认配置运行。8188 开发宿主已重启并确认注册、开库、Siril 配置和扩展目录。未进行独立审查或归档。

### 归档前复验与独立审查

- 基线 `038564100d1fb1d028f845cee3f4ec2c1b1c7a81`。复用 Core 迁移闭环的项目全量测试证据。本轮复跑 Siril API、节点注册与真实 8188 宿主共 12 项通过，包含真实 Siril 1.4.5。目录可见性和配置的 Chromium 组件测试共 8 项通过。真实前端的补充浏览器验证等待节点搜索控件超时，目录交互仍未验收。
- S3 涉及多处理扩展的组合冲突，以及 S7 的第二类接入实现和跨接入类型验收，仍沿用首期证据所列后续范围。单处理扩展与 Core 的装配属于本期。
- **P1，已修复。** 已启用的 CLI 在关库期间失效时，开库会跳过专属预览服务启动。重新连接有效 CLI 现在会恢复缺席的服务，持久化失败时释放本次启动的服务。已关闭的 Siril 仍需通过开关启用。[启动及预览检查](../../../../../extension/siril/bundle.py#L23) · [CLI 保存](../../../../../extension/siril/software.py#L92)
- 独立审查未发现 P0 或其他达到报告阈值的 P2。审查为只读静态走查，未单独执行测试。
- 修复后 Siril API 与节点注册 12 项通过，Ruff 和差异空白检查通过。重连回归覆盖失效后重开、持久化失败、恢复成功及重复保存复用。8188 重启后的宿主验证 1 项通过。原审查者复核确认 P1 已关闭，无新增问题。

## 影响文件
- 2026-12-08｜修改｜__init__.py｜声明首期 Siril 扩展集合。
- 2026-12-08｜修改｜astrophoto/host/extension.py｜按扩展集合组装并绑定现有 V3 节点。
- 2026-12-08｜新增｜astrophoto/host/integration.py｜通用开关、目录创建、启停及状态写入。
- 2026-12-08｜修改｜astrophoto/core/error_catalog.py｜将 Siril 忙碌归类为可重试的 423。
- 2026-12-08｜修改｜extension/siril/_dependencies.py｜接入通用生命周期。
- 2026-12-08｜修改｜extension/siril/bundle.py｜分开配置服务和启用后才启动的预览服务。
- 2026-12-08｜修改｜extension/siril/software.py｜保存配置、启用、关闭及清除的独立边界。
- 2026-12-08｜修改｜extension/siril/preview_routes.py｜启用门禁和预览任务进入点。
- 2026-12-08｜修改｜extension/siril/previews.py｜共用生命周期的已启用状态。
- 2026-12-08｜修改｜extension/siril/processing.py｜正式处理在已有运行锁内读取 CLI 配置。
- 2026-12-08｜修改｜extension/siril/session.py｜Siril 会话在已有运行锁内读取 CLI 配置。
- 2026-12-08｜修改｜docs/architecture.md｜记录宿主扩展生命周期职责。
- 2026-12-08｜修改｜docs/modules/siril.md｜同步配置、启用、关闭和清除流程。
- 2026-12-08｜修改｜tests/backend/test_siril.py｜处理测试显式准备启用状态。
- 2026-12-08｜修改｜tests/backend/test_siril_rgradient.py｜真实 CLI 场景显式启用。
- 2026-12-08｜修改｜tests/integration/test_canvas_api.py｜画布预览测试显式准备启用状态。
- 2026-12-08｜修改｜tests/integration/test_preview_result_routes.py｜预览结果撤销测试显式准备启用状态。
- 2026-12-08｜修改｜tests/integration/test_siril_api.py｜覆盖配置、启用、任务占用、清除和真实 V3 处理回归。
- 2026-12-08｜修改｜.agents/features/paused/feature/2026-12-08_节点与扩展组装设计/log.md｜记录实施、验收证据和范围。
- 2026-12-08｜新增｜.agents/features/paused/feature/2026-12-08_节点与扩展组装设计/log.md｜记录设计范围、现状和验收场景。

- 2026-12-08｜修改｜.agents/features/paused/feature/2026-12-08_节点与扩展组装设计/log.md｜记录定稿决定并补充首次启用、停用与清除配置的验收场景。

- 2026-12-08｜修改｜.agents/features/paused/feature/2026-12-08_节点与扩展组装设计/log.md｜补充接口设计草案。

- 2026-12-08｜修改｜.agents/features/paused/feature/2026-12-08_节点与扩展组装设计/log.md｜标记通用接口边界已定稿，补充不同接入类型的验收场景。

## 关键变化
- 2026-12-08：用户选择本轮修复后归档。更新 `extension/siril/software.py` 与 `tests/integration/test_siril_api.py`，复测及独立复核通过后，记录由 `active/feature` 移至 `completed/feature`。
- 2026-12-08：从暂缓区恢复至活动区，保留工作性质与原记录。待核对五个 Core 节点改用声明后的挂载、独立预览与统一打包，实施及验收由新版 Feature 记录。

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-08：按用户要求新建 Feature，单独跟踪 Node → Extension → 最终 Extensions 组合的设计。
- 2026-12-08：用户确认 Extension 生命周期和节点组装方案，进入待实施状态。
- 2026-12-08：按用户反馈补充专门的接口设计，保留待确认状态。
- 2026-12-08：用户明确扩展接入不限定为 CLI，接口草案改为通用生命周期加各扩展独立适配。
- 2026-12-08：用户确认通用配置界面边界，软件管理共用状态和开关，各扩展提供自己的配置页。
- 2026-12-08：用户确认首版每个 Extension 只支持一个接入目标。
- 2026-12-08：用户确认通用接口职责边界，首版每个扩展一个接入目标，进入待实施状态。
- 2026-12-08：完成仅 Siril 的首期 Extension 实现，核对真实 8188 实例及相关测试；其他接入类型未纳入本轮实现。

## 通用节点组件

- 2026-12-08：按用户确认的顺序实现 `extension/node_components/`，独立验证后再迁移 Core，之后重整 Siril。通用声明装配 ComfyUI V3 节点，扩展提供端口和处理函数。
- `Preview.output("image")` 在正式执行后显示指定 IMAGE 输出。`Preview.input(...)` 使用 AstroPhoto 的 FITS 缩略图和显示拉伸，可绑定矩形框选和点选。交互输出原图像素坐标，预览过程独立于 Siril。
- 三图平均由真实 ComfyUI 0.46.0 执行器验证。三个原生图像源接入测试节点，输出预览为 64×64 RGB，检查像素值为 (85, 85, 85)。Chromium 验证执行回执挂载图像、框选和点选。pytest 验证声明、旧候选预览回归、FITS 只读预览、接口清单和 Registry 打包。Core 迁移、Siril 重整和真实画布人工验收留待后续。
- 8188 重启复测发现既有 `extensions/` 被开库校验拒绝为 `TARGET_NOT_EMPTY`。补充按需创建的持久目录声明与重新开库用例，加载修复后确认在原数据根、原实例身份下恢复 `ready`，公共组件接口与既有节点注册正常。追加影响文件：`astrophoto/storage/layout.py`、`docs/modules/storage.md`、`tests/backend/test_data_root_layout.py`、`tests/backend/test_storage_init.py`。
- 影响文件：`extension/node_components/{__init__.py,definition.py,ports.py,preview.py,frontend/{index.ts,mountNodeWidgets.tsx,ImagePreview.tsx,RectangleSelect.tsx,PointSelect.tsx,coordinates.ts,imagePreview.css}}`；`extension/frontend-entry.ts`；`astrophoto/host/{bootstrap.py,extension.py}`；`astrophoto/workflow/{node_definition.py,preview/{candidates.py,routes.py,stretch.py}}`；`frontend/src/i18n/locales/{en,zh}/sidebar.json`；`js/{main.js,assets/main.css}`；`.comfyignore`；`scripts/release.py`；`docs/{modules/workflow.md,api/{README.md,inventory.json,http/contracts.md}}`；`tests/{host/node_components_smoke.py,integration/test_node_components.py,packaging/test_contents.py}`；`frontend/tests/components/NodeComponents.test.ts`。

## Core 节点迁移

- 五个 Core 节点分别在 `extension/core/frontend/{fileSource,folderSource,aggregate,extractFiles,collectResult}.ts` 声明预览来源。共用文件控件位于 `fileWidgets.tsx`，预览格式判断和 FITS 请求位于 `extension/node_components/frontend/preview/fitsPreview.ts`。构建和类型检查已执行，宿主交互和测试适配留待闭环。

- 2026-12-08：用户确认迁移全部节点前端到 Extension，并明确五个 Core 基础节点与 Siril 独立。Core 的前端注册与 FITS 预览调用公共接口，不再通过 Siril 注册或候选预览接口。文件与文件夹控件迁至 `extension/core/frontend/`，共享预览组件迁至 `extension/node_components/frontend/preview/`。节点前端尚存在共用装配文件，逐节点拆分待完成。
- 本轮前端监听构建和 TypeScript 检查通过。真实宿主界面、五个节点的完整预览与边界场景尚未验证；旧测试路径适配和全量测试留到 Feature 闭环阶段。
- 2026-12-08：用户反馈 AstroPhoto 侧栏消失。迁移后的打包产物残留浏览器无法解析的裸模块导入，修正 Vite 对 Extension 前端依赖的解析。重新监听构建成功，独立无头浏览器访问 8188 后确认 AstroPhoto 侧栏入口存在；五个节点的独立前端拆分仍待完成。

- 2026-12-08：修复「导入文件」在 Siril 停用时无法预览。现有查看器对此节点调用公共 FITS 接口，传递倍率、通道联动和显示拉伸选项。真实 8188 宿主在 Siril 停用状态下已为 `NGC 7000 Master Lum` 返回有效 PNG。Chromium 18 项、接口 2 项及类型检查通过。涉及 `extension/siril/frontend/CommonNodePreview.tsx`、`astrophoto/workflow/preview/routes.py`、`frontend/tests/components/CommonNodePreview.test.ts`、`tests/integration/test_node_components.py`、`docs/api/http/contracts.md`、`docs/api/inventory.json` 和 `js/main.js`。

- 2026-12-08：五个内置节点各自使用公共 `NodeDefinition`，通过 `extension/core/bundle.py` 注册。节点 ID 和端口沿用当前对接约定。按用户要求将验收收窄到当前宿主和发行包的兼容性，旧工作流不列为验收场景。
- ComfyUI 0.46.0 的 8188 开发宿主重启后，原数据根重新开库成功。`/object_info` 返回五个 Core 节点，汇集的 files、folders 都是原生 Autogrow，范围为 1–100。发行包、源码边界、双语 Schema 和文档导航共 7 项检查通过。验证范围为注册、端口及发行兼容性。
- 影响文件：新增 `extension/core/{__init__.py,bundle.py,nodes/{__init__.py,registry.py,file_source.py,folder_source.py,aggregate.py,extract_files.py,collect_result.py}}`；基础节点共用存储上下文和路径端口迁入 `extension/node_components/scientific.py`；移除旧 `nodes/{__init__.py,scientific.py,collect_result.py,registry.py}`。同步更新 `astrophoto/host/{extension.py,bundles.py}`、`extension/siril/node.py`、`.comfyignore`、`.github/workflows/ci.yml`、`scripts/release.py`、`tests/{nodes/{test_sources.py,test_node_definition.py},integration/test_node_components.py,packaging/test_contents.py}`、`docs/{README.md,architecture.md,development.md,modules/{workflow.md,siril.md,nodes.md}}`，以及五份活动 Feature 证据里的源码链接。

# 单张 FITS → 原生 IMAGE → Siril Auto Stretch → 前端与 MCP

2026-12-22 · Active / Feature · Deep · 前端 Shared · targeted · **已实施 B1～B5，新版 RGB Demo 通过 A01～A20 联合验收**。见[用户反馈、体验入口与样本](results.md#当前状态)。下文保留初始设计，当前隔离版采用 Siril EX 交换和展示方案 A。全项目迁移仍暂缓。

扩展基线 `backend-frontend-backup@29813755`，本机 ComfyUI 0.49.3，提交 `a75193d3`。本文按当前检出源码和已安装的 Siril 文件设计。表中定位相对仓库根，拟新增名称仅用于交接。已有[全分辨率试算](../../refactor/2026-12-22_节点全分辨率试算/plan.md)继续作为现状基线。[原生 IMAGE 与 VIDEO 草稿](../../refactor/2026-12-22_ComfyUI原生IMAGE与VIDEO/plan.md)涉及全项目迁移，暂缓。本 Demo 以本文范围为准。

## 1. 用户能完成什么

保留用户的六项需求及顺序。最短路径是从现有左侧面板导入 用户指定的 NGC 7000 主图，确认入库，拖出素材，连接 Siril Auto Stretch，调整目标背景，分别在节点和 Agent 端查看同一次计算的结果。

| 编号 | 本轮对齐的需求 | Demo 交付边界 |
|---|---|---|
| 1 | 单张 FITS 导入，SQLite 登记，矩阵仍放 storage | 建议采用 NPY。保留解码样本精度。用户原件只读，受管素材独立可重开。内部编码由后端决定 |
| 2 | 左侧面板拖出直接输出 Image | 自动生成 Image Source，零基 0 号口为原生 `IMAGE`，用户无需指定路径、格式或转换节点 |
| 3 | Siril CLI 经 sirilpy 内存通道运行 autostretch | 一个输入、一个输出，均为 `IMAGE`。真实 Siril 执行，每次试算不写业务输入或结果 FITS |
| 4 | 评估 cache 与 workflow 的存储 | 工程建议沿用画布生命周期，工作流由 ComfyUI 保存。只持久化导入素材，节点计算结果允许释放和重算，详见第 5 节 |
| 5 | 两个 Addition 都从 IMAGE 看图 | 用户已确认「复用现有看图入口，两端都能独立调显示拉伸，无需额外连线」。前端 HTTP UInt8，MCP 每通道 8 位 PNG |
| 6 | 前端可调，Agent 也能调用后端展示 | 算法参数变化按原自动或手动试算规则执行。仅改变观察参数时读取已发布结果。指定相同区域、尺寸、曲线和代次时两端像素一致 |

```text
FITS 原件 ──导入一次──→ SQLite 素材记录 + storage/images/<素材目录>/<文件名>.npy
                                         │ 从左侧面板拖出
                                  Image Source ─── 原生 IMAGE ───→ Siril Auto Stretch
                                         │                              │ 原生 IMAGE
                                         └──── 各自已发布的内存结果 ───────┘
                                                      ↓
                                    共用浮点显示映射，最后量化一次
                                      ↙                       ↘
                              HTTP UInt8 → Canvas        PNG 8 位 → MCP ImageContent
```

**范围限制**　只验证根画布、单张主图、一个算法、两个看图入口。无 VIDEO、SER、序列、Batch 派生、其他算法迁移、格式导出、结果再入库、冷热分层、自动压缩、定量分析新工具或全项目缓存改造。原生连线不承诺所有第三方节点接受单通道，也不扩展任意第三方节点的试算与追踪。保留全分辨率计算，无倍率配置、Geometry 换算或 ROWORDER 判断。

## 2. 在现有工程中隔离验证

1. **工程选择**　复用正式客户端、数据库、工作流、MCP 和 Siril 适配器。在同一代码库增加可明确识别的隔离 Demo 入口。实施前核对 Git 基线、暂存、未暂存和未跟踪项，记录可恢复的源码快照，包含未跟踪设计稿并排除数据根、凭据和临时产物。已在本地备份设计稿和源码，使用独立副本承载隔离宿主。未建分支、提交或推送。
2. **入口约束**　[根扩展](../../../../../__init__.py#L18) → [宿主装配](../../../../../src/astrophoto/host/extension.py#L63) → [load_nodes](../../../../../src/astrophoto/host/nodes/registry.py#L14)。当前只有 `root/.artifact/dev-home/.astrophoto` 注册开发软件，单换数据目录会丢失 Siril。建议在 `core/config/app.py` 与装配处一次判断可信本机和明确的独立根 `<扩展根>/.artifact/image-demo/.astrophoto`。通过现有 `ASTROPHOTO_DATA_HOME` 指定绝对路径，校验真实归属，启动值贯穿注册与 `build_services`。拒绝未就绪、非本机或误指日常根的 Demo 启动，不放宽普通宿主注册条件。由 `app.py` 在装配时将同一个布尔决定交给 `host/nodes/registry.py` 与 `services/__init__.py → MediaRuntime`，避免业务模块分别读取环境变量。
3. **隔离范围**　隔离实例使用独立 ComfyUI 用户目录、工作流、临时目录、空闲 HTTP / MCP 端口和新库。只加载一份目标扩展。随包 JS、语言资源和后端取自同一版，确认实际 URL、PID、端口和数据根。日常 8188 / 8765、原库和原工作流不参与。退出 Demo 回到原启动入口即可。保留隔离数据供 D03 重开，清理仅限确认归属的临时产物。
4. **最小接入**　仅 Demo 组合启用单张 FITS 入库策略及两项业务定义，注册内部试算出口。将两个节点 ID 加入 `app.node_types`，否则 `CanvasCache.sync` 会把只含新节点的画布视为空画布。沿用 `core` 与 `siril` 所属关系、Siril 程序路径和启用检查。正常实例保留原文件节点、算法、Batch、FITS/SER 读写和 16 位节点展示。Demo 不提供把 NPY 当既有 FITS 修复、合并、导出或送入旧路径节点的入口。前端禁用相关动作并说明范围，服务端同样拒绝不支持的操作，仍允许原有资产查询、查看与安全删除。
5. **开放条件**　程序探测与启用沿用 [Software](../../../../../src/astrophoto/services/software.py#L44)。程序缺失、变化、禁用或桥接失败须能区分。缺 Siril 时仍可导入并查看来源。节点库、MCP 的搜索、详情、添加和实际执行沿用相同可用性判断。只有开工后验证通过的独立根才可用于 Demo，不以额外配置要求用户选择存储格式。

## 3. 从导入到可重开的 NPY

### 3.1 正式入口与已有分支

| 位置 | 已核实的现状 | 本次接入 |
|---|---|---|
| [导入交互](../../../../../src/frontend/src/features/assets/composables/useAssetImport.ts#L128)、[HTTP](../../../../../src/astrophoto/api/routes/media.py#L115)、[MCP](../../../../../src/astrophoto/mcp/operations/media.py#L240) | 预检、选择和确认后异步提交，支持按操作号查回执 | 沿用现有上传与已授权来源。Demo 只接收单张 FITS 的 image 导入，复核和重试也走同一策略。无第二套导入接口 |
| [能力](../../../../../src/astrophoto/services/media/access.py#L21)、[探测](../../../../../src/astrophoto/services/media/decoding/probing.py#L73)、[主图读样本](../../../../../src/astrophoto/services/media/decoding/fits.py#L57) | 探测给出 `to_fits` 和 `can_copy_fits`，主 HDU 读原存储样本，标准偏置还原无符号类型 | 复用解码与截断检查。只在 Demo 对已识别的输入选择 `to_npy`，能力、预检、最终文件一致。NPY 仅是内部格式，不扩大用户可上传格式 |
| [预检](../../../../../src/astrophoto/services/media/imports/preview.py#L188)、[转换](../../../../../src/astrophoto/services/media/imports/prepare.py#L88) | 简单 FITS 在预检转为 `copy`，其余生成 FITS 字节。转换窗口、容量与设置变更检查均有 FITS 特判 | 在选复制分支前确定动作，取消该条目的 `can_copy_fits`，用 `.npy` 取名。复核已缓存的探测、重选及 retry，不能把 `to_npy` 再改为 copy。按新格式计容量 |
| [提交](../../../../../src/astrophoto/services/media/imports/commit.py#L178)、[单图发布](../../../../../src/astrophoto/services/media/imports/publish.py#L278)、[暂存](../../../../../src/astrophoto/services/media/imports/generated.py#L20) | 一张图也进 `_publish_image_batch`，经 `stage_members → prepare_file` 后发布、登记 | 在该链加入矩阵写入。保留现有排队、取消、原子发布、核账、清理。只改序列或 `_publish_unit` 路径无法覆盖这次导入 |

### 3.2 文件和数据契约

1. 一次成功导入产生一条 `Asset(media_type=image)` 和一条 [ManagedFile](../../../../../src/astrophoto/database/models/assets.py#L112)，复用现有外键、成员位置和资产内规范化名称唯一约束。仅记录 ID、版本、文件名、像素事实、身份及转换方式。无需新表、BLOB、分层索引或数据库迁移。用户原文件移走后仍能重开。保留样本不代表可恢复原文件字节、所有 HDU 或元数据。
2. 使用 [受管路径](../../../../../src/astrophoto/storage/media/paths.py#L75) 的目录分配和去重，建议在隔离库把素材命名为 `NGC 7000`，无冲突时预期路径为 `storage/images/NGC 7000/NA Nebula DSW - Hdrz57x600.npy`，以预检最终名称为准。保留 `original_filename=NA Nebula DSW - Hdrz57x600.fit`，`stored_filename=NA Nebula DSW - Hdrz57x600.npy`，`file_format=npy`。记录真实宽、高、通道、位深、sample_type、像素表示、实际文件长度和新文件的 registered_fingerprint。建议 `media_properties` 记录布局版本与 shape，`conversion` 记录 `source_format=fits`、`conversion_method=to_npy`、源大小。勿把源 FITS 的 shape、字节数或文件身份当作目标事实。
3. 每个文件只放一个 C 顺序、约定小端的数值数组 `[1,H,W,C]`。单通道 `[H,W] → [1,H,W,1]`，彩色主图按平面顺序 `[3,H,W] → [1,H,W,3]`。行序原样，左上角为矩阵首像素。允许明确的单平面轴。其他通道数、无主图和截断文件预检拒绝，禁止静默截取前三层。三平面按 RGB 处理属本次工程约定，预检告知用户，不推断 CFA 或波段。
4. 复用 `inspect_fits/read_pixels/_fits_storage_samples`，保存解码 dtype，包括标准 UInt16 的 BZERO 偏置还原。落盘前不归一化、不预拉伸、不转 UInt8。遵循[现行原始样本规则](../../../../../docs/backend/storage.md#媒体格式保真与验证)，预检展示仅保留主图以及非标准缩放或空值语义的限制。遇到不能无歧义解释的特殊标定输入，Demo 建议明确拒绝并指出原因，禁止悄然当成普通相机码值。无 FITS Header、WCS、CFA 或方向字段随节点传递。
5. 存储扩展点只设在解码后写矩阵和按已登记格式读矩阵两处。建议新增 `services/media/decoding/npy.py`，使用 [NumPy save](https://numpy.org/doc/stable/reference/generated/numpy.save.html) 和 [load](https://numpy.org/doc/stable/reference/generated/numpy.load.html)，均显式 `allow_pickle=False`。写入受管二进制流，不自行拼绝对路径。读取前以有界头信息核对 dtype、shape、单数组总字节和已有内存上限，拒绝对象数组、错误布局、尾随数据及超长分配。首版读入独立数组，关闭文件后再交给 Tensor，避免 Windows 映射占用文件句柄。未来压缩策略不进入节点签名。

### 3.3 预检、提交与重开

1. 下文 HTTP 路径省略扩展前缀 [`/astrophoto/v1`](../../../../../src/astrophoto/api/router.py#L25)。[宿主](../../../../../../../server.py#L1342) 同时提供 `/api/astrophoto/v1`，前端继续走 `api/transport.ts`，不手工重复拼接 `/api`。工作台沿用 `useAssetImportPlan → useAssetImport`。以已有上传编号为例，`POST /asset-imports/preview` 的正文形如 `{"media_type":"image","source":{"kind":"uploads","items":[{"upload_id":"<已签发编号>","name":"NA Nebula DSW - Hdrz57x600.fit"}]}}`。保留浏览器来源、存储实例、授权和调用域检查，示例占位符不能直接提交。无需用户选择 NPY。仅 `state=ready` 且 `allowed=true` 可确认。清单条目应见 `source_format=fits, action=to_npy, internal_format=npy, stored_filename=NA Nebula DSW - Hdrz57x600.npy`。名称或结果变化时重新确认，失败保留草稿。
2. 同步 `decoding/models.py::MediaAction`、[ImportPlanItem](../../../../../src/astrophoto/schemas/media.py#L185)、`api/media/mediaTypes.ts`、[mediaSchema.ts](../../../../../src/frontend/src/api/media/mediaSchema.ts#L7)、`AssetImportReview.vue` 中的主图提示和中英文文案。更新 `check_settings`、预检内存限制和预计输出长度。用同一 dtype、shape、布局的 NPY 头加像素长度估算，考虑读原图、交错排布、写缓冲峰值。单张直接写 [write_stage](../../../../../src/astrophoto/storage/media/staging.py#L58) 的限额流，跳过旧 FITS 的预取与字节编码，不重复构造整份 NPY 字节串。
3. `POST /asset-imports` 继续使用同一 `preview_id + idempotency_key`，202 返回 `operation_id`。沿用原 operation / item 写入意图、暂存目录身份、源读前后校验、实际写入长度检查、同卷无覆盖发布和短事务 `_register_asset`。事务内一起登记素材、成员身份、操作结果。由 `GET /asset-imports/{id}` 查回执，再从素材列表和文件详情回读实际格式。MCP 沿用 `asset_import_preview / asset_import_plan / asset_import_commit` 和现有短编号映射，调用范围不可混用。
4. 预检后换源、容量不足、写入异常或取消时按原阶段回滚，只删除本次仍能核对归属的暂存或未提交文件。数据库提交未知时按 `WRITE_UNCONFIRMED` 和原操作号核账，禁止当成失败重写、删除或生成第二份。重开沿用 [启动恢复](../../../../../src/astrophoto/services/media/recovery/startup.py#L16) 和 `recovery/imports.py` 的清单与文件身份。重试不放松 source、版本、目标名和操作归属检查。
5. **悬浮预览也要能用**　[AssetPreviewService](../../../../../src/astrophoto/services/assets/preview.py#L42) 目前只带路径和身份，[render_preview](../../../../../src/astrophoto/services/media/preview.py#L61) 直接打开 FITS。给同一次查询补出格式与矩阵事实，沿用版本、受管读取、读后身份和缓存预算。NPY 去批次轴，转成原采样器接受的 HW / CHW 视图，复用缩略图的 UInt8 采样和拉伸。不得把缩略图返送节点。删除或替换素材后，让旧来源失效并提示重新选择。

## 4. 画布与两个原生节点

### 4.1 端口与界面

| 拟定 ID | 用户操作和宿主声明 | 已有代码与改动 |
|---|---|---|
| `AstroPhotoImageSource` | 来源控件仍叫 `source`，绑定 `asset:<instance_id>:<asset_id>`。无图像输入，输出 0 为 `image: IMAGE`。来源查看默认普通拉伸 | 参照 [file_source.py](../../../../../src/astrophoto/nodes/file_source.py) 新建 `nodes/image_source.py`。沿用素材标题与查看器，限制为已入库的单图，隐藏自由路径与视频选择 |
| `AstroPhotoSirilImageAutoStretch` | 输入 0 为 `image: IMAGE`，输出 0 为 `result: IMAGE`。两个 Slider 和一个 Toggle，预览可选输入及输出，默认看结果，线性显示 | 参照 [auto_stretch.py](../../../../../src/astrophoto_software/siril/nodes/stretch/auto_stretch.py) 新建同目录 `image_auto_stretch.py`，复用参数和 `Preview` 布局。原 `AstroPhotoSirilAutoStretch` 的文件契约不变 |

参数顺序固定为 `shadowsclip`（暗部截断，默认 −2.8，范围 −10～10，步长 0.1）、`targetbg`（目标背景，默认 0.25，范围 0～1，步长 0.01）、`linked`（算法通道联动，默认 true）。显示面板里的 linked 独立，不写进算法参数。空库沿用导入入口，源失效显示重新选择，Siril 未配置指向软件设置，运行失败保留参数和手动重试入口。

1. [AssetBrowser.dragAsset](../../../../../src/frontend/src/features/assets/components/AssetBrowser.vue#L116) 当前按单图或序列写死节点 ID。[nodeDrag.ts](../../../../../src/frontend/src/host/nodeDrag.ts#L76) 已能写入 source 控件。建议通过现有素材列表投影提供可选 `source_node_type`，仅为 Demo 的单一 NPY 成员返回新来源 ID。利用 [分页聚合](../../../../../src/astrophoto/database/repositories/assets/queries.py#L134) 同一次查出单成员格式，经 `services/assets/service.py` 的列表及详情、`services/assets/projections.py`、`schemas/assets.py`、前端 `features/assets/model/types.ts` 与 `schemas/assetSchema.ts` 传递。不新增逐行查库、不把节点 ID 存进 SQLite。字段缺省沿用普通实例既有规则，Demo 缺识别结果时禁拖，禁止凭后缀猜测。
2. [add_asset_node](../../../../../src/astrophoto/mcp/operations/workflow.py#L28) 调用 [asset_node_source](../../../../../src/astrophoto/services/nodes/resources.py#L48)，和列表投影复用同一来源分类函数。节点库直接添加后，`NodeResourceControls.vue → NodeSourcePicker.vue` 需支持仅从库内单图选择，沿用当前选择、取消和焦点返回。后端校验 instance_id、素材 ID、单成员未排除、登记格式及文件身份。手写路径、跨库编号、视频和序列成员均不得进入矩阵读取。
3. **只扩展这条执行路径**　现有 [NodeDefinition](../../../../../src/astrophoto/node_sdk/definition.py#L36) 要求资源动作或路径型 backend，[Input.image](../../../../../src/astrophoto/node_sdk/ports.py#L22) 标注 Path，[register](../../../../../src/astrophoto/node_sdk/registration.py#L65) 会为带执行策略的定义追加 Batch。建议为本次来源增加明确资源动作，为内存算法提供与路径 backend 互斥的数组回调，使用类型明确的矩阵输入描述，不给 Path 形参传 Tensor。两项定义均无 Batch 策略，分别从 `nodes/bundle.py`、`astrophoto_software/siril/registry.py` 的 Demo 组合显式注册。更新 `nodes/locales.py` 的生成清单与双语说明，保证只生成一次。
4. [factory.py](../../../../../src/astrophoto/host/nodes/factory.py#L83) 现用 `io.Custom` 和 `Publication.output()` 返回引用。只在两项新定义使用 [io.Image](../../../../../../../comfy_api/latest/_io.py#L422) 的 Input / Output，保留 `astrophoto_components`、控件、唯一 ID 和画布字段。ComfyUI 的 [get_input_data](../../../../../../../execution.py#L186) 直接取上游输出对象，[CacheEntry](../../../../../../../execution.py#L639) 分存 UI 与计算值。因此返回 `io.NodeOutput(tensor, ui={"astrophoto_result":[receipt]})`，JSON 中没有 Tensor、路径、共享内存名或像素。
5. **只连两个节点也能运行**　[宿主校验](../../../../../../../execution.py#L1293) 从 OUTPUT_NODE 选执行终点。新 Siril 定义建议 `terminal=True`，同时保留 IMAGE 出口，验证正式排队及继续连线。来源单独看图走现有试算。试算保留 [trialPrompt](../../../../../src/frontend/src/host/nodeTrial.ts#L51) 的 `partial_execution_targets`，只指定内部 `AstroPhotoPreviewTarget`，不把画布其余输出纳入试算。

### 4.2 读入、计算和精度

1. 来源执行时在 `app.storage.acquire()` 内以素材 ID 解析本库当前成员。用 `storage/media/reading.py` 的受管文件读入口，按已登记身份读取。同库重启复用 instance_id，换库后拒绝旧引用。读取成功后，原文件和 NPY 均不允许被算法原地修改。
2. [原生 IMAGE](https://docs.comfy.org/custom-nodes/backend/datatypes) 采用 Float32 Tensor，形状 `[1,H,W,C]`，C 为 1 或 3。首版在 CPU 处理，宿主适配层负责 Torch 与 NumPy 的视图、连续性和所有权，软件层只接受数组。避免项目独立 Python 环境在模块导入时依赖宿主 Torch。B 不为 1 或布局不支持时明确报错，不取第 0 张冒充整批。
3. 沿用 [working_divisor](../../../../../src/astrophoto/node_sdk/samples.py#L54) 的普通相机码值规则，在导入读取头时确定必要的数值解释并写入矩阵事实，源节点转换一次。普通 UInt8 除 255、标准 UInt16 除 65535，已还原偏置的无符号数组不再加 BZERO。其他有符号、物理单位和浮点样本保留实际数值转 Float32。线性显示范围沿用 [working_range](../../../../../src/astrophoto/services/nodes/preview/frames.py#L66) 的含义，单独传给观察端。没有逐图 min/max 归一化或隐式裁剪。Float64 和大整数落盘保真，计算转 Float32 可能舍入，Siril 算法自身的截断应单独记录。
4. 指定 NGC 7000 主图共 33,313,216 个样本。NPY 的 Float32 像素区和单份计算 Tensor 各为 133,252,864 字节，NPY 另计文件头。全图单通道 UInt8 HTTP 像素体为 33,313,216 字节。以上是由主头推算的有效载荷，未含进程间拷贝、算法临时区、缓存及浏览器开销，不代表实测占用。

## 5. 结果生命周期与缓存

### 5.1 谁拥有什么

| 对象 | 所有者 | 结束条件 |
|---|---|---|
| SQLite 记录与 NPY | 已绑定的素材库 | 受原素材管理和文件身份规则保护，关闭画布、清缓存和重启均保留 |
| 已保存工作流 | ComfyUI | 保存节点 ID、参数、素材引用、连线与布局。用户选择保存后可重开，未保存草稿不承诺持久化 |
| 计算结果 | ComfyUI 负责调度与常规输出缓存，AstroPhoto 保留当前可观察结果的同一块像素 | 每节点每种用途只保留最新一次成功发布，替换、节点删除、关图、库关闭或重启时释放本项目引用。宿主或正在读的请求仍可能持有内存 |
| 观察响应 | 请求与前端当前查看器 | 返回或被新请求替换后释放。显示变化不产生新计算代次，不追加历史像素 |
| Siril 会话和共享内存 | 软件适配器 | 任务像素缓冲在确认读回或终止任务后释放。会话退出、超时或程序身份改变时回收临时目录与进程 |

[CanvasCache.start/sync/close](../../../../../src/astrophoto/services/nodes/cache.py#L64) 启动和退出清理 cache，按画布分配 scope，维护节点目录。保留 `cache/<画布>/<节点>` 的目录管理、改名和销毁语义，允许空目录。Demo 不写每次运行的 working、temp、preview 或 output 像素，不在 cache 另存工作流 JSON。重启仅恢复已保存的图，首次观察需要重新试算。

### 5.2 把图像和观察引用分开

1. [execute_node](../../../../../src/astrophoto/services/nodes/execution.py#L94) 现按引用解析工作 FITS，进入磁盘型 [NodeResults.begin](../../../../../src/astrophoto/services/nodes/results.py#L253)。新节点在工厂分派到单图内存执行函数，跳过 `acquire_working / convert_fits / output_path / _output_size`。复用同一个 NodeResults 的画布、节点、锁、递增代次、writer、users、取消与 drain。内存发布建议给 `_Version` 添加明确的内存端口分支，独立于路径、SourceFile、转发引用。磁盘字节预算不能当 RAM 预算。
2. **发布协议**　开始时占用该节点和用途的运行位置，记录节点实例、输入来源、参数与程序身份。在锁外读写文件、调用 Siril。返回时验证 dtype、形状、通道和取消状态，短锁内再次确认画布与节点仍有效、上游代次未变。一次发布模型输出和观察信息。内存端口保留可与宿主输出做身份比较的对象与共享像素视图，不再复制整图。将引用标记为 `preview` 或 `output`，正式计算不得取未确认的试算代替。失败不发布半张图，旧图只可标为旧状态，释放 writer、users 并通知等待方。
3. **回执与父关系**　沿用 [receipt](../../../../../src/astrophoto/host/nodes/views.py#L91) 的 `canvas_id/node_id/generation/kind/trial/type/ports/parents/parameters`。示例为节点 4 的 `ports=[{"id":"result","count":1,"sequence":false}]`、`parents={"image":["3",7,"image"]}`。现有函数只认 NodeResult。新节点用 `io.Hidden.prompt` 和 unique_id 查实际输入链接，在同画布核对上游节点、槽号、已发布对象身份及代次。别用 Tensor 当字典键或执行数组相等比较。没有可核实的父引用时不得猜最新代次。外部 IMAGE 可按宿主契约正式计算，缺上游凭证时不宣称可追踪试算或输入对比。
4. **试算出口**　[preview_target](../../../../../src/astrophoto/host/nodes/preview.py#L12) 当前强制 NodeResult。让内置出口可访问同一结果服务，按隐藏 prompt 中的 `image=[目标节点,端口序号]` 和实际 Tensor 找到已发布引用，验证画布与对象一致才把目标 generation 交给 `runTrial`。保留旧引用校验，拒绝其他画布、伪造引用与过期输出。前端 [readGraph](../../../../../src/frontend/src/host/nodePreviewSession.ts#L62) 继续检查实参、边与父代次，不因改为 IMAGE 放松校验。试算仍只收集已识别节点，拒绝带入库副作用的分支。
5. **可复用条件**　[宿主 fingerprint_inputs](../../../../../../../execution.py#L96) 只提供常量，宿主还会合入祖先签名。[当前来源](../../../../../src/astrophoto/host/nodes/factory.py#L103) 使用 current_prompt_id，照搬会令每次试算都重新读源。建议 Demo 来源签名使用本库身份、素材及成员 ID、当前版本与已验证文件身份，结合画布、节点、用途和有效发布标记。算法使用参数、程序身份、用途及有效标记，上游变化由宿主链接签名传播。命中需有当前回执对应的内存发布，淘汰、失效、重建或同 ID 换节点时作废旧标记。切参数 A→B→A 不得复活已丢弃代次。即使宿主缓存关闭或已回收，下游也要能在同一队列执行期间从上游拿到像素，刚发布的结果仍可观察。仅显示不入签名。未命中允许重算，禁止每次全图哈希。
6. **并发与失效**　HTTP 和 MCP 在同一锁内按请求固定全部来源，再持有强引用在锁外渲染。替换结果时已开始的读可以完成，新读旧代次明确失败。沿用 [drain](../../../../../src/astrophoto/services/nodes/results.py#L139) 的取消、等待和回收，来源删除、文件替换、库身份变化和旧请求迟到均不可串图。只存最新试算和正式结果，没有跨运行的无界历史表。若无法分配内存，报告失败并允许重新执行，不偷偷降采样或落回 FITS。

## 6. 先验证 Siril 的真实内存往返

### 6.1 证据与未知点

- 本机 `C:\Program Files\Siril\bin\siril-cli.exe` 文件版本 1.4.5。现有 [driver.py](../../../../../src/astrophoto_software/siril/driver.py#L352) 每次建立任务目录，发送 load、算法、save、close。[session.py](../../../../../src/astrophoto_software/siril/session.py#L239) 已有 Windows 命名管道、独立配置、离线模式、Job Object、串行锁、截止时间、取消和进程回收。
- 本机 `C:\Program Files\Siril\share\siril\python_module\sirilpy\connection.py` 的 60、767、1065、1511、1624、1990、2025 行分别可查 MY_PIPE、image_lock、cmd、真实像素读取、读回复制、像素写入和当前图像检查。已见本机 sirilpy 1.0.26 安装目录。[官方 Python API](https://siril.readthedocs.io/en/stable/Python-API.html) 与[命令表](https://siril.readthedocs.io/en/stable/Commands.html) 支持该调用方向。Siril 启动的 Python 通道与 CLI 控制管道不同。不能仅在 ComfyUI 进程 import sirilpy 就假定已连接。
- **设计阶段待核对**　隔离配置下 pyscript 是否顺利启动并获得连接、能否保持会话、一次占位图后能否连续改变尺寸与通道、cmd 完成时机、方向及参数是否正确。官方接口存在不能代替本机实跑。读写和跨进程均存在复制，不承诺零拷贝或加速比例。

- **B1 环境核对**　本机 `%LOCALAPPDATA%\siril\venv\pyvenv.cfg` 的 home 指向 `%LOCALAPPDATA%\Temp\astrophoto-siril-145\siril\python`。核对时该处与 Program Files 下的解释器均存在。临时目录清理后此关联可能失效。首轮握手应由实际脚本报告 `sys.executable`、`sys.base_prefix` 与 `sirilpy.__file__`，区分解释器启动失败、模块导入失败和 MY_PIPE 连接失败。不要改写用户 venv 或依赖临时路径启动。

### 6.2 最小控制流程

1. 拟在 `astrophoto_software/siril/` 下增加受控桥接入口和由 Siril 启动的固定 Python 文件。由 `driver.py` 的数组方法发起，复用程序检测、固定参数构造和 `session.py` 管理。Demo 会话专用，旧文件命令不得插入并 close 当前图。启动成功与一次任务成功分开确认。
2. 用已验证程序和独占临时目录启动 CLI，等管道 ready。会话首次初始化只加载一次自建的 16×16 Float32 空白 FITS。由 CLI 用 `pyscript -async` 启动固定脚本，脚本读取 Siril 提供的连接信息并 `connect()`，确认已加载占位图后答复就绪。此方式需先探针验证，不能只看 CLI 命令 success。若异步方式不通，可在同一 CLI 验证按请求同步 pyscript，保留会话与无业务 FITS 两个条件，记录脚本启动频次和差异。
3. 宿主与脚本使用独立的 Windows 命名管道交换有界控制消息，命名共享内存只承载像素。推荐固定字段的 UTF-8 JSON，禁止 pickle。会话发起方创建不可预测的名称，限定当前用户，按请求序号确认完成。控制内容仅含固定操作、尺寸、通道、Float32 字节数、三项参数和必要的会话标识。两端检查形状、长度、任务归属及有限参数，禁止前端或 MCP 传脚本、管道、内存名、任意命令或可执行路径。可复用同一任务传输区，回写前必须已把输入交给 Siril，绝不覆盖上游 Tensor。
4. `[1,H,W,1] → [H,W]`，`[1,H,W,3] → [3,H,W]`，需要时做连续排列。脚本在 `image_lock()` 中执行 `set_image_pixeldata`，释放锁后调用 `cmd("autostretch", "-linked", "-2.8", "0.25")`。linked 为 false 时省略该选项。再次取得锁，调用 `get_image_pixeldata(preview=False)`。本机 `cmd` 内部接受 CMD_OK 和 CMD_NO_WAIT，不能把“命令已接收”当作像素已就绪。以重新获得图像锁和实际结果核验完成时机，确认返回的是本次任务完成后的 Float32，维度与输入匹配。还原 BHWC、交给独立拥有内存的输出，再关闭映射。不使用 Siril 的 8 位预览，不按 ROWORDER 翻转。
5. 任务串行。宿主总截止时间覆盖等锁、启动、写入、命令和读回，不能只依赖 `cmd` 内部等待。正常完成确认后由创建方释放任务共享内存，脚本与 CLI 可复用。超时、取消、断管、程序更换或响应序号不符时丢弃结果，停止所属进程树，确保对端停止访问后关闭映射，按现有 `shutdown/workspace` 规则清理。下一次显式运行新建会话。不得自动重复不确定操作、运行替代算法或偷偷切回每节点 FITS 传输。
6. **阻塞判据**　若无法完成同一主图再次调参的真实运算，先定位启动、锁或读回环节。此时可以独立完成素材和来源展示，D06、D07 和整链验收保持未通过。涉及安装依赖、改变数据交换方式或使用业务中间文件时另行确认。

## 7. 两个 Addition 如何直接观察 IMAGE

### 7.1 同一后端显示路径

1. [HTTP _lease](../../../../../src/astrophoto/api/routes/node_preview.py#L48) 和 [MCP observe](../../../../../src/astrophoto/services/nodes/preview/observation.py#L52) 目前都从 `acquire_with_info` 拿路径再打开 HDU。建议新增只读的观察入口，返回已固定代次的通道视图、宽高、显示范围、原点与现有 ResultInfo。文件路径继续走原适配，内存端口使用 HWC → CHW 视图，保留真实通道数，坐标从左上角起。禁止为了复用 open_image 伪造 FITS 或重读 NPY。
2. [display.py](../../../../../src/astrophoto/services/nodes/preview/display.py#L46) 与 `observation.py` 共享浮点采样、统计、曲线与 [render_panel](../../../../../src/astrophoto/services/nodes/preview/stretch.py#L66)。保持 `none / normal / strong`，普通与强拉伸目标分别为 0.25、0.75。已转换的 IMAGE 使用自身显示范围，不再应用 FITS 的缩放或偏置。显示计算在浮点工作块中完成，映射、按需缩放后才四舍五入到 0～255。明确处理常量图、非有限数据、通道不匹配和非法区域。
3. 改动要覆盖 `_apply_curve` 的 65535 常量、全图及缩放缓冲、拼图 dtype 和 PNG 编码。按已发布结果选择 255 或 65535，旧 16 位端口保持原值，不允许先转 UInt16 再截低 8 位。测试例 `[0,0.5,1]` 在线性显示下得到 `[0,128,255]`。灰度输出保持单通道，RGB 为交错顺序。MCP 拼图不得因为单通道内部保留轴就误判为 RGB。
4. HTTP 对比沿用 baseline，MCP 沿用 stretch_scope、matched/native、crop 和 inspect。相同观察条件指同代次、同像素范围、同曲线统计区域、同通道规则及同输出尺寸。MCP 默认最长边 1024，前端一般取全图，不能直接比较两端响应体。本次以 NGC 7000 主图的同代次、原生尺寸、线性中心裁剪验证跨端一致性。

### 7.2 Addition 1 · 前端

- 操作链为 `widgets/bindings.ts → widgets/mount.ts → NodeView.vue → nodePreviewSession.ts → nodeRender.ts → PixelCanvas.vue`。沿用既有展开、查看大图、缩放、平移、输入输出切换和对比。参数编辑走已存在的防抖和自动试算开关，开关关闭时只标旧并保留手动刷新。复用取消、工作流归属和修订检查，关闭或切换画布后禁止迟到请求改写现图。
- [display(mode, linked)](../../../../../src/frontend/src/host/nodePreviewSession.ts#L283) 走 `load(false)`，仅改变显示映射。无可用结果显示待试算。改目标背景 0.25 → 0.35 才使下游等候新结果。切换输入输出、刷新和重新连接均需校验实际 receipt，恢复工作流时旧图不当成新结果。
- 示例 `POST /nodes/render`，正文 `{"source":{"canvas_id":2,"node_id":"4","generation":8,"port":"result"},"mode":"none","linked":true}`。baseline 缺省或 null 表示单图，有值必须同画布。沿用存储目标、可信浏览器、权限和资源不存在错误。该 canvas_id 是内部缓存作用域，node_id 是字符串。
- [pixel_response](../../../../../src/astrophoto/api/pixels.py#L8) 继续返回 application/octet-stream 和 Width、Height、Channels、Original-Width、Original-Height、Independent 等头。Demo 返回 `X-AstroPhoto-Pixel-Format=uint8`，旧节点为 `uint16le`。[nodeRender.ts](../../../../../src/frontend/src/host/nodeRender.ts#L71) 不再固定要求 16 位，[pixelFrame.ts](../../../../../src/frontend/src/api/pixelFrame.ts#L3) 对节点严格识别两种标签，按 W×H×C×样本字节数校验。缺失、未知或长度不符时拒绝，素材缩略图原协议单独保留。复用 [PixelCanvas](../../../../../src/frontend/src/shared/components/image/PixelCanvas.vue#L13) 的 Uint8Array、unorm8 和 256 行绘制。位深切换时要重新取得匹配的 Canvas 上下文。

### 7.3 Addition 2 · Agent / MCP

1. 继续走现有四个公开入口和 `node_preview` 分类。Agent 按需从 `list_category_tools` 获取定义，经 `call_tool` 调用。用 `list_canvas` 取得公开 canvas_id，多页面按 SELECT_CLIENT 选择 client_id，用 `list_workflow_nodes` 找节点。节点定位依赖已连接的工作台和 [前端桥](../../../../../src/frontend/src/host/workflow/preview.ts#L24)，不需打开图片窗口，不增加脱离前端的后台图搜索。公开画布短编号与 HTTP 内部作用域不可互换。
2. 示例 `{"name":"get_preview","arguments":{"canvas_id":12,"node_id":4,"port":"result","stretch":"none","linked":true}}`。端口缺省用查看器默认输出，单图 frame 只能为 0。API 原默认 stretch 为 normal，Siril 结果建议显式 none。若图像代次为 8，再传 `expected_generation=8` 请求 strong 或局部检查。输入图查上游节点的 image 输出。示例 ID 不可硬编码。保持 [get_preview、crop_preview、inspect_preview、compare_preview、refresh_preview](../../../../../src/astrophoto/mcp/operations/node_preview.py#L93) 和[现有模型](../../../../../src/astrophoto/schemas/node_preview.py#L16)。
3. `compare_preview` 的 before、after 各用自己的 node_id、port 和 generation 约束。相同几何可用 matched，共享曲线时从第一张取统计。局部查看沿用左上坐标、原生尺寸和越界裁剪。返回 [ImageReply → ImageContent](../../../../../src/astrophoto/mcp/entrypoints.py#L86)，MIME 保持 image/png，PNG IHDR 位深为 8，保留 images 中代次、来源、面板、区域、尺寸。无需新工具、路径、像素 JSON 或新的短编号表。
4. 只读工具不得排队计算。未准备、过期、正在运行或失败时分别处理 `PREVIEW_NOT_READY / PREVIEW_STALE / PREVIEW_RUNNING / PREVIEW_FAILED`。引用已释放可返回 `PREVIEW_UNAVAILABLE`。先读状态，确需计算才明确 `refresh_preview`，运行中限时轮询读操作。工作台离线时提示连接。修改算法仍走 `update_node`，写响应不确定先 `get_node` 和查图，不能自动重复修改。对齐 [node-tuning](../../../../../src/astrophoto/mcp/skills/node-tuning/SKILL.md) 的联动规则。MCP 观察请求不回写前端控件，前端观察也不修改 Agent 参数。

## 8. 实施顺序与依赖

B1～B5 在独立副本中联合验证，日常宿主保持原状。

| 批次 | 交付与主要文件归属 | 依赖、就绪程度与退出条件 |
|---|---|---|
| B1 内存通道可行性 | 第 6 节，Siril `session.py / driver.py / workspace.py`、固定桥接脚本及软件专项测试 | 探针设计就绪。先验证初始化、原样往返、真实 autostretch 和第二次运行。D06、D07 的底层证据。失败先收敛技术风险 |
| B2 导入并重开 | 第 2、3 节，装配、媒体、素材库、预检和缩略图 | 设计就绪，可独立于 B1。D01～D03，数据库、文件、预览和恢复同时成立 |
| B3 从左栏获得 IMAGE | 第 4、5 节，SDK、两类注册、来源、拖拽、回执、试算终点与内存观察入口 | 依赖 B2。先用源节点验证 D04、版本失效、重开与取消。主要共享文件由本批统一变更 |
| B4 连接真实算法 | 复用 B3 工厂与 B1 驱动，完成 Siril 定义、软件可用性、正式排队和双语资源 | 依赖 B1、B3。D05～D07。真实桥接通过前不宣称该批实施就绪 |
| B5 两端观察与联合验收 | 第 7 节，统一渲染、前端二进制解析、MCP 编码、运行时 Skill、文档与实际构建产物 | 可先用 B3 来源验显示，整链依赖 B4。D01～D10 与第 10 节 P01～P30 联合核销，核对非 Demo 实例原行为 |

实施时同步受影响的 `docs/backend/media.md`、`storage.md`、`docs/modules/software.md`、`docs/frontend/node-widgets.md`、`docs/api` 和 MCP 操作说明，明确隔离范围。按现行节点本地化入口生成，复用唯一前端监听。共享协议一次装配后再启动隔离联调，禁止拿不同版 JS 与后端混测。

## 9. D01～D10 联合验收

**用户指定 D01～D10 端到端唯一主样本**

```text
C:\Users\Administrator\Desktop\测试数据\NGC 7000\NA Nebula DSW - Hdrz57x600.fit
```

1. 2026-12-22 只读核对文件属性与两段 FITS 头。原文件 133,384,320 字节。主 HDU 为 `BITPIX=-32, NAXIS=2, NAXIS1=6652, NAXIS2=5008, COLORSPC=Grayscale`，未见额外 BSCALE / BZERO。主头含 THUMBIMG，字节偏移 133,260,480 处为 `XTENSION=IMAGE, EXTNAME=Thumbnail, BITPIX=8`，尺寸 400×301。只用主图，内嵌缩略图不得成为素材、计算输入、节点预览或 MCP 观察来源。此文件不会命中当前单头块 FITS 复制条件。设计时未解码像素，后续已逐样本比对。
2. 原件全程只读，不移动、不重命名、不覆盖、不用于故障注入。正式验收从给定中文含空格路径选择原件并检查 .fit 后缀识别。B1 可先只读使用这张主图做内存往返，D01～D10 须从面板导入后串行复用同一素材 ID、文件 ID、保存的工作流和同一主图，重启后重新获取会话编号。记录实际代次、参数、尺寸、进程、结果与差异。不得用模拟图、其他天体或缩略图替代真实链路。
3. D09 对照采用同代次 `stretch=none`，HTTP 获取整张灰度图。MCP 用 `crop_preview`，中心 `[0.5,0.5]`、尺寸 `[512,512]`、`scale=native`。按 [crop](../../../../../src/astrophoto/services/nodes/preview/observation.py#L26) 预计左上为 `[3070,2248]`，核对返回 region 后将 PNG 解码结果与 HTTP 同区逐像素比较。全图 `get_preview` 默认最长边 1024，按 fit 预期 1024×771。已核对区域、尺寸与像素。
4. 这张图本身无法证明 RGB 排列、UInt16 偏置、单头块直接复制分支或受损文件恢复。相关反例只用既有隔离单元夹具补充，独立报告，不计入本图验收。故障与删除不得作用于桌面原件。

| 编号 | 验收目标 | 可观察证据与最小反例 |
|---|---|---|
| D01 | FITS 入库，SQLite 登记 | 从原面板选择上述 .fit，预检只产生一个 image 条目，确认后提交，查 operation、素材与唯一成员。预检、文件详情与 DB 均为 NPY。同一请求回读不重复创建。换源则拒绝 |
| D02 | 受管原精度 NPY | 独立读取受管 NPY，与原件主 HDU 按矩阵原行序逐样本比较，核对 Float32、`[1,5008,6652,1]`、四角与非有限值位置。400×301 或 UInt8 一律失败。原件未改，受管目录无第二份 FITS |
| D03 | 重启后素材可用 | 保存工作流，重开同一隔离库。查列表和悬浮图，跟踪来源读取，仅访问受管 NPY 即可重算，全程不动桌面原件。旧会话回执不可用于跳过新宿主试算（代次数字可在重启后重用），模拟未确认提交可按原操作号核账 |
| D04 | 左侧面板拖出原生 IMAGE | 真正拖入一次，核对节点 ID、source、0 号口及宿主实际 Tensor 的 Float32、`[1,5008,6652,1]`、行序和样本值，无重复归一化。只看端口文字不算通过。MCP 加同素材得到相同类型，跨库引用失败 |
| D05 | 两节点可连、可运行 | 连接 image → image，手动试算、自动试算和仅含两节点的正式队列都成功。输出能继续连 IMAGE，关闭自动后改参不自启，软件禁用有明确入口提示 |
| D06 | 真实 Siril 内存计算 | 核对 CLI 与脚本连接、默认命令和代表参数。原样往返验证方向和精度，实际拉伸对照同一 NGC 7000 主图及同参数 Siril 参考结果，确认非占位图、尺寸与通道正确。输入未变。模拟驱动不能代替真实执行 |
| D07 | 连续调参复用会话 | 同一 NGC 7000 主图连续执行 0.25 → 0.35 → 0.25。确认每次从原输入计算，不把上一张拉伸结果当成新输入。核对相同 CLI PID、任务序号、结果归属以及仅一次初始化。记录命令和实际文件创建，防止临时文件被删后误判。超时或取消后无迟到发布，下一次可恢复 |
| D08 | 前端直接显示 UInt8 | 查看源和结果，核对响应头、全图 33,313,216 字节、Canvas 类型和实际图像。线性、普通、强拉伸及放大对比正常。缺头或错长度拒绝，原 16 位节点契约仍通过 |
| D09 | MCP 读 PNG 8 位 | 通过真实 MCP 发现并调用全图、裁剪、检查和对比。解析 ImageContent、PNG 位深、灰度/RGB 及代次。按上文中心 512×512 区域与 HTTP 对齐，错误代次不能读到新图 |
| D10 | 两端显示调整互不影响 | 固定结果，前端改 strong，Agent 请求 none 后再独立改 linked。显示随请求变化，算法计数、代次、输入像素、对端显示设置不变。再改 targetbg，验证新代次、下游失效及旧请求迟到保护 |

### 9.1 验证入口与交接

- **公共专项**　`tests/integration/services/media/` 下的 `test_imports.py`、`test_import_fast_path.py`、`test_fits_conversion.py`、`test_recovery.py`。`tests/integration/host/` 下的 `test_entrypoint.py`、`test_core_resource_nodes.py`、`test_node_results.py`、`test_node_preview_display.py`、`test_node_preview_observation.py`。补内存端口的中性夹具。HTTP 重点为 `test_asset_preview.py / test_node_render.py`，MCP 为 `test_workflow.py / test_media.py`。保留旧 FITS 和 PNG16 契约测试。
- **软件专项**　只在 `src/astrophoto_software/siril/tests/` 内扩展 `unit/test_session.py`、`unit/test_driver.py` 和 `contract/`，将真实桥接、参数捕获和受控失败分开。公共用例不引入 Siril。仅做 Demo 所需默认值、代表性参数与内存交接验证，不扩测其他 Siril 算法。
- **前端专项**　`AssetBrowser.test.ts`、`api/pixelFrame.test.ts`、`host/widgets/bindings.test.ts`、`host/nodeTrial.test.ts`、`host/nodePreviewSession.dom.test.ts` 和 `host/workflow/preview.test.ts`，补单图上传清单、结果切换、迟到响应及无第三节点的接入反例。后续按[测试范围](../../../../../docs/testing.md#选择验证范围)执行 Python 专项、Ruff、前端专项与类型检查，再做获准的隔离浏览器、Siril 和 MCP 联调。源码、测试替身、真实进程和用户验收分别登记。
- **交接状态**　本轮已取得实施、脚本和界面操作授权。详见[验收报告](results.md)，其中列出实测边界、未覆盖分支与复现步骤。

## 10. 逐模块性能验收 P01～P30

**新增用户要求**　对这条 Demo 流程中的每个小模块做性能测试。D01～D10 验功能和像素，P01～P30 验性能与执行路径。两组都须交付，不能只给总时间或只跑算法。实测结果见[分段报告](results.md)，无预设耗时指标。测量后按实际瓶颈决定下一步，不在本次设计中承诺加速或启动持续优化。

### 10.1 场景和主指标

所有场景只用第 9 节指定的 NGC 7000 主图。每轮独立隔离库只导入一次，同轮复用素材。固定单用户串行、同版本与设备、同端口配置规则、全分辨率、单通道、算法 `shadowsclip=-2.8, linked=true`。结果显示默认 none，其他差异按场景明确指定。每次记录原图、处理、观察各自的尺寸、通道、dtype 与实际字节。自动化操作间隔、人工思考和逐像素验收不计入动作时间，真实防抖、排队及生产校验计入。

| 场景 | 操作和起止点 | 必须分开报告的条件 |
|---|---|---|
| S1 入库 | 选定文件 → 可确认清单。点击确认 → 提交回执 → 列表可见。首次悬浮 → 缩略图绘制 | 预检、确认及悬浮分别计时，区分上传临时文件、受管文件写入和缩略图缓存命中 |
| S2 重开与来源 | 隔离宿主启动 → 库可读。工作流打开 → 素材引用恢复。面板拖放 → 节点可用。展开来源 → 第一张来源图显示 | 首次读 NPY、来源缓存命中、重启后的首次读分别报。拖放不触发计算时，禁止把后续计算计入拖放 |
| S3 首次试算 | 新宿主和浏览器，已保存两节点图，首次触发 targetbg=0.25 → 该代次最后一次 putImageData → 第二次动画帧 | 首次前确认无来源发布、无 CLI 和桥接进程。若装图时自动试算，捕获真实首次事件，禁止把第二次充作首次。另列已预览来源、Siril 尚冷的常用路径 |
| S4 连续调参 | 同一会话每次参数回调 → 新代次绘制完成及双帧。先按 D07 做 0.25 → 0.35 → 0.25，另测先前未使用的 0.29、0.31、0.33、0.37 | 等上次完成再改，固定并记录间隔。按实际事件分为真实重算、回到旧值、宿主命中。自动、手动刷新及两节点正式排队单列，不把防抖合并或取消算作成功 |
| S5 纯展示 | 同一 generation 下 normal → strong → none，另测显示通道联动和打开输入输出对比，从控件事件至目标画布双帧 | 区分重新渲染、前端直接复用以及只平移缩放。统计请求数、首字节、绘制和跳帧。Siril 新任务、来源重读和计算代次增量均须为 0 |
| S6 MCP | 客户端发起 call_tool → 收到完整 ImageContent → 解码可用。依次测全图、中心 512×512、inspect、前后对比与只改 stretch | 单列首次连接与分类发现、同连接只读调用。全图预期 1024×771。另测明确 refresh_preview → 轮询 → 首张新结果，列出等待、轮询次数和总耗时，不含模型推理 |
| S7 释放与恢复 | 删除隔离画布中的节点或关图 → 项目引用释放。关闭隔离宿主 → CLI、脚本、映射和端口释放 | 记录正常释放前后资源，D07 的取消或异常重建另表，绝不以删除用户原件模拟。未实际触发的失败分支标未测 |

### 10.2 测点清单

每行是一项可核销模块。行内用箭头连接的子步骤各留起止事件、调用数和独立耗时，不能仅记录所在行的整体耗时。具体归属沿用第 3～7 节的源码和拟建入口。跨进程未能拆开的时间段明确标出上下界与缺口。

| 编号 | 模块与计时边界 | 配套证据 |
|---|---|---|
| P01 | 文件选定 → 上传请求 → 临时落盘 → upload_id 返回 | 文件字节、请求数、逻辑写入量、MB/s。走授权路径时标明跳过上传 |
| P02 | 导入预检接收 → 权限与源身份 → 格式探测 → FITS 主头检查 → 估算及清单生成 → 前端可确认 | 主图与 Thumbnail 区分、头读取量、SQL 次数、清单响应字节 |
| P03 | 确认请求 → 幂等查询 → 创建操作和成员 → 事务提交 → 调度器入队 → 工作线程启动 | 202 往返、数据库写锁等待、队列等待分列 |
| P04 | 读前校验 → 打开源 → 读取主图 → 样本解码 → 字节序处理 → 读后身份复查 | 实读量、形状、dtype、临时内存。库调用内读与解码不可分时保留合并项 |
| P05 | HW → BHWC → 连续布局准备 → NPY 头生成 → 写像素 → flush / fsync → 长度校验 | 视图或复制、头与文件字节、写入次数、刷新等待、有效吞吐 |
| P06 | 暂存清单登记 → 无覆盖目录发布 → Asset / ManagedFile 写入 → 操作核账 → SQLite 提交 → 通知 | 按表分读写、事务、行数、SQL 时间、提交耗时和文件操作 |
| P07 | 通知或回执读取 → 列表查询与投影 → HTTP 返回 → 前端列表更新 | 到首行可见耗时、轮询与重复请求、行数、延迟响应 |
| P08 | 悬浮预览请求 → 身份及缓存检查 → NPY 读取 → 采样 → 伸展 → 返回 → 缩略图绘制 | 首次和复用分组，源读次数和输出尺寸 |
| P09 | 宿主启动 → 节点注册与软件探测 → 开库与恢复 → 工作流恢复 → 缓存目录同步 | 按实际起止和重叠记录各段，区分环境启动与用户打开画布 |
| P10 | 拖放事件 → 节点创建 → source 绑定 → 画布同步 → 连线就绪 | UI 耗时、额外查询与请求次数，单列用户连接动作 |
| P11 | 参数事件 → 防抖到期 → graphToPrompt → trialPrompt → 提交请求 | 触发次数、合并次数、序列化和请求大小。手动与自动分组 |
| P12 | 宿主接收 → 校验 → 排队 → 调度 → fingerprint 与缓存查找 → 首个目标执行 | prompt_id、排队深度、命中原因、各节点调用次数 |
| P13 | 素材引用解析 → SQLite 查询 → 文件身份及 NPY 头校验 → 像素读完 → 关闭文件 | 真实 NPY 读取数、字节、MB/s。调参后重复读源须能定位原因 |
| P14 | 数组视图 → 数值解释与 Float32 转换 → Torch 包装 → 来源发布 → 下游实际取值 | 是否共享缓冲、连续化、复制字节、设备迁移。原图 Float32 不虚报类型转换 |
| P15 | Siril 程序身份检查 → 会话锁等待 → 进程创建 → CLI ready | PID、冷启动和已复用分开。启动前软件探测不重复计费 |
| P16 | 首次占位图准备及加载 → pyscript 启动 → sirilpy.connect → 桥接 ready | 进程树、握手和占位文件次数。热会话不得把缺失的启动事件误判为复用 |
| P17 | Tensor 取 CPU 视图 → HW 排布 → 创建或映射共享区 → 写入 → 发送任务 → 脚本接收 | 分配、复制、控制消息等待、共享区字节和序号 |
| P18 | 脚本取锁 → set_image_pixeldata → 官方共享区写入及确认 → 放锁 | 记录第二段传输，锁等待与函数总耗时分列，内部拷贝仅在可观测时细分 |
| P19 | 发 autostretch → cmd 返回 → 再次取得图像锁并确认结果可读 | 命令往返、同步等待、实际参数。未经 Siril 内部测量不得宣称为纯算法 CPU 时间 |
| P20 | get_image_pixeldata(preview=False) → 脚本复制回共享区 → 完成通知 → 宿主读回 → 关闭映射 | 两段读回耗时、字节、任务序号、句柄，标出输出真正独立可用的时刻 |
| P21 | 恢复 BHWC → 结果检查 → 发布代次及父关系 → 宿主缓存和 UI 回执 | 复制次数、发布锁等待、旧结果释放和实际输出大小 |
| P22 | 试算终点 → 宿主完成通知 → history 回读 → 回执校验 → 首个渲染请求 | 通知、轮询、浏览器等待、GC 与排队间隙。正式队列走自己的回执路径 |
| P23 | HTTP 或 MCP 固定来源 → 选区与基准图 → 统计采样 → 曲线求解 | 主图与基准图、共享与独立曲线分列。none 应跳过曲线统计 |
| P24 | 全图或选区浮点映射 → 需要时缩放 → UInt8 量化 → 通道或面板拼装 | 实际处理像素、每百万像素耗时、临时内存。融合的循环只计一次 |
| P25 | HTTP 路由与工作线程等待 → 像素打包 → 响应头 → 浏览器收完响应体 → readPixelFrame | 首字节、读取、字节数、解析耗时。服务端渲染嵌套在请求总时长内 |
| P26 | Canvas 准备 → 分块填充 RGBA → putImageData → 最后写入完成 → 第二个动画帧 | 目标画布和 generation、块数、主线程长任务。双帧是显示等待上界，不代表物理屏幕实测 |
| P27 | MCP 连接与发现 → 调用校验 → 工作台桥往返 → readGraph 定位 → 代次复核 | 每次调用数、失败和轮询，客户端往返与服务端处理分列 |
| P28 | MCP 面板生成 → PNG 编码 → Base64 → ImageContent 序列化 → 客户端接收 → 解码 | P23、P24 另列。记录 PNG、Base64、响应字节、解码像素和耗时，不据此推算视觉 Token |
| P29 | 纯显示切换、复用已有视图、平移缩放和对比操作 → 对应画布更新 | 每种交互分别记录帧间隔和有效显示次数。区分无网络重绘与真实后端渲染 |
| P30 | 取消或关闭 → 队列排空 → 结果引用释放 → 共享区、进程和临时目录回收 | 分节点、画布和宿主三种生命周期。记录前后内存、句柄与残留文件，不能要求关图即杀常驻 CLI |

**P18 / P20 的复制成本。** 本机 Siril 自带模块与其 venv 的 `sirilpy/connection.py` 均在写入时执行 `np.copyto(shared_array, image_data)`（2066 行），读回时执行 `bytearray(shm.buf)[:shm_info.size]`（1594 行）及 `np.copy(arr)`（1624 行）。本图每份完整像素为 133,252,864 字节。若映射恰为一帧，单次 SDK 读回的构造、切片、数组复制合计约 399.8 MB 逻辑复制量，另计回传给宿主的复制。此为源码推算，不能当作峰值内存、实测带宽或耗时。B1 记录实际加载的模块路径、映射长度与有效帧长度，按进程采集峰值。若只测到 API 外层耗时，内部复制只列估算，不重复加到总耗时。

### 10.3 采样、归因与报告

1. **独立实验归属**　按[公共测量口径](../../../../../benchmark/README.md#测量口径)和 [Siril 实验说明](../../../../../src/astrophoto_software/siril/tests/performance/README.md)组织。可复用公共 SQL、I/O、线程测量器。整链依赖 Siril，新增场景与探针只放在该软件的 `tests/performance/`。已有公共注册场景按原框架独立做局部对照，不能代替本图整链。旧高斯报告只借用起止点，禁止跨图、跨算法计算加速比。
2. **现有探针要适配**　[trace_host.py](../../../../../src/astrophoto_software/siril/tests/performance/trace_host.py#L14) 当前盯住 acquire_working、convert_fits、CLI 文件命令和 dev-home。[preview_latency.mjs](../../../../../src/astrophoto_software/siril/tests/performance/preview_latency.mjs#L13) 用旧 FileSource 和路径直填。[report_latency.py](../../../../../src/astrophoto_software/siril/tests/performance/report_latency.py#L48) 固定 13 个合成样本及 Reading FITS 日志。Demo 独立选择新根、真实面板、节点与矩阵事件，保留原探针。增加桥接脚本侧时钟和真实 MCP 客户端记录。[旧 MCP 基准](../../../../../benchmark/mcp/node_preview.py#L18) 只测本地渲染。不得执行其余负载代替指定主图。
3. **建议采样预算**　先做一轮不计成绩的探针自检，再用 5 个独立隔离会话，每会话 S1～S3 各取一次真实首次。S2 来源展示与 S3 冷启动用重新启动且空发布的宿主分开。每轮再用一个新会话先看来源后跑 Siril，作为来源已热组。S4 在五轮主会话各测四个新值，目标为 20 次真实重算，回旧值、刷新和正式运行单列。S5、S6 在五轮主会话每种重复操作先预热一次，每会话再测 4 次，首个连接或冷读另列。S7 每会话记一次正常退出，失败恢复只按获准反例记录。各组按实得有效次数统计。记录宿主、扩展与 Siril 版本、工作树、CPU、可用内存、线程数、设备、浏览器、窗口尺寸、缩放和缓存状态。这里的冷指进程、会话或结果缓存首次使用，不主动清空系统文件缓存。
4. **测量分离**　先低干扰 Benchmark 记录用户端总等待，再用同图同参数的独立 Profile / Trace 解释内部热点。至少让每种适用路径命中一次详细追踪，重点路径复测，列出插桩开销。浏览器用 performance.now，宿主与脚本用单调高精度时钟。按 run_id、operation_id、prompt_id、画布、节点、generation、任务序号、请求号和 PID 串联。跨进程用往返校时并报告误差，无法校准就只给本地耗时和外层往返。父子、并行与共享阶段不累加，不相减独立中位数求瓶颈。关键路径按同一次操作的区间并集核对，保留未归因等待。
5. **资源和真实性**　各组记录 CPU、进程及子进程内存峰值与结束值、共享内存申请与复制量、磁盘读写次数与字节、SQL、垃圾回收、前端传输和绘制。共享页面不重复当成私有内存求和。分别列逻辑 I/O 与可测的系统 I/O。监控包括创建后删除的业务 FITS，区分原件、初始化占位、NPY、SQLite、日志与实验文件。每次检查本图、节点、参数、输出尺寸、位深、像素及代次。禁止为测试给生产链路增加整图副本或内容摘要。失败、超时、取消、错图、丢事件及未执行各自记数，不从分母消失。
6. **判读**　每个模块给出样本数、调用数、原始值、中位数、最小与最大值、波动和关键路径占比。至少 20 个同类有效样本再给 P95，少量首次给逐次值。建议以（最大值 − 最小值）/ 中位数超过 15% 标记波动并复核，分母为零时只报原始值。预算内未稳定的结论标不确定。缓存命中、未适用、探针缺失与实测 0 分开。特别核对 S4 来源是否重读、S5 是否误触算法、S6 是否反复计算。没有独立可见事件时宁可标合并项，不编造子项时间。
7. **交付与核销**　B1 建 P15～P20 和回收测点，B2 建 P01～P09，B3 建 P10～P14、P21～P22，B4 验真实计算链，B5 完成 P23～P30 并统一复测。证据单独放 `.artifact/benchmark/<实验名>/`，保留 manifest、原始分端事件、逐次样本 CSV、分段与资源汇总、覆盖表和报告。按[六项视图](../../../../../benchmark/README.md#六项强制测量视图)列出关键节点、数据库、函数热点、文件、时间线、覆盖。逐项对应 D、S、P 编号与分支，报告应测、命中、未测、失效及原因。首屏分别列首次、再调参、仅展示和 MCP 的总等待及前三个瓶颈。P01～P30 未覆盖项不能记为通过，未设定固定毫秒目标时只建立基线。

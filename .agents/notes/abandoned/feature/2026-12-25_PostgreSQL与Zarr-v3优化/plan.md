# PostgreSQL 与 Zarr v3 优化

2026-12-25 · Active / Feature · Standard · Draft（需求已收口；尚未获得实施授权）

流程与阶段总览见 [overview.md](overview.md)。

**用户原文（2026-12-25）**：创建一个新 feature，负责将 PostgreSQL 对于我们天文图像的增删改查的开发计划写好。

**后续确认与范围收敛（2026-12-25）**：

- 用户先要求单独规划 PostgreSQL 素材增删改查，随后加入本地压缩矩阵存储，确认正式格式采用 Zarr v3；最终明确：**不再拆分 Feature，合并为一个“PostgreSQL 与 Zarr v3 优化”Feature。**
- 沿用现有设计，不做整体重构：
  - 数据库仍使用 `AssetMediaType = image | sequence | video`；
  - 不改为 `asset_kind` + `asset_structure` 两维模型；
  - 继续使用现有 `assets`、`managed_files`、`asset_sources`、`asset_operations`、`asset_operation_items`；
  - 继续沿用现有“预检 → 操作登记 → staging → 发布 → 数据库短事务 → 回执”主流程。
- 小写 `image`、`sequence`、`video` 是素材分类；ComfyUI 的大写 `IMAGE` / `VIDEO` 是后续读取适配时转换出的宿主类型，不进入素材表作为新的分类字段。
- PostgreSQL 保存元数据、关系、版本、操作回执与矩阵引用；图像/视频像素不进入 PostgreSQL。
- 视频不保留音频；只保存帧矩阵与可核验的时间元数据。
- 初版只做媒体资产底座与 Zarr 读取；处理软件适配、ASIAIR/NINA 控制、目标/计划/场次、设备使用记录和知识库拆到后续。
- 业务元数据由用户填写，不从文件名、目录名或 FITS 头卡自动推断目标、滤镜、曝光等语义。系统只测量正确解码所需的宽、高、通道、dtype、位深、帧数、可靠帧率、格式和大小。
- 导入沿用“一次一个明确素材单元”：`image` 对应单图，`sequence` 对应调用方明确给出顺序的图像成员组，`video` 对应单个视频文件。库不自动分组、不自然排序、不去重。
- 一条素材必须至少有一个完整发布的受管矩阵；不建立空素材、占位记录或长期外部路径引用。
- 管理粒度只到素材与图像序列成员，不记录视频内部逐帧质量、评分或挑选。
- 首批输入格式：图像 `FITS/TIFF/PNG/JPEG`，视频 `SER/AVI/MOV/MP4`；其余已有解码路径保留但不作为首版验收承诺。
- Q3 选 A：一组导入或追加中任一单元失败，整组不产生正式结果。
- Q4 选 B：允许用户或 Agent 明确追加到已有图像序列；禁止自动分组、自动排序和自动合并。
- Q5 选 A：视频帧率无法可靠确定时允许保存完整矩阵，但帧率保持缺失，不伪造；需要可靠帧率的宿主输出明确拒绝。
- Q6 选 A：成功导入后不长期保留原文件绝对路径；活动作业可按恢复需要临时持有。
- 天文数据可能达到 10GB、20GB、100GB；大型源文件不通过浏览器上传，调用方提交本机路径清单和用户元数据，后端只读原件并流式转换。
- Zarr 物理布局仍待基准决定：图像序列 A1（每个逻辑成员一个矩阵数组）或 A2（同构成员组成 run 数组并允许 chunk 跨成员）；以及成员维 chunk 大小、sharding、codec 和缓存范围。

本轮只更新 Feature 记录；未修改源码、数据库、配置或服务，未安装依赖、启动宿主或执行基准。

## 当前状态

- 基线：`backend-frontend-backup@0f2971cc`；本机 ComfyUI `0.50.0`（commit `f9d2c108`）；Zarr `3.4.2`。
- 阶段：Draft。产品目标和现有实现边界已经明确；正在步骤 2“技术方案与契约”，尚未定稿表字段、矩阵引用和性能方案。
- 原则：**先复用现有表和流程，只补实际缺口。** 不新增平行素材模型，不重写操作框架，不提前引入未被真实需求证明的缓存或抽象。
- 下一步：核对现有矩阵引用、帧率和目录布局缺口，确认最小方案后进入表、主键、外键、唯一/检查约束和版本规则设计。源码实施需单独授权。

## 1. 现有表、分类与流程

### 1.1 沿用现有表

| 表 | 当前职责 | 本 Feature 的处理 |
| --- | --- | --- |
| `assets` | 素材身份、`asset_media_type`、名称、版本、拍摄/设备元数据 | 沿用；仅按实际缺口补矩阵相关关联，不替换分类模型 |
| `managed_files` | 素材成员/视频、顺序、尺寸、dtype、来源文件身份、排除状态、转换属性 | 沿用；补充经核实的矩阵引用/帧率承载方式 |
| `asset_sources` | 素材间和外部来源关系 | 沿用现有字段；B1 核对保留和收紧范围，不扩展业务记录 |
| `asset_operations` | 导入、追加、删除等操作的状态、幂等、阶段与总回执 | 沿用；Zarr 转换复用同一操作生命周期 |
| `asset_operation_items` | 操作内各输入/单元的意图、阶段、回执与错误 | 沿用；保存必要的矩阵转换检查点 |

数据库结构通过 `src/astrophoto/database/connection/schema.py` 校验为 revision 2 的目录快照。B1 只对实际缺失字段或约束修改模型，并同步 revision/快照、补新库与重开测试；不编写旧开发库迁移。

### 1.2 沿用现有分类

保留 `AssetMediaType = Literal["image", "sequence", "video"]`：

| `asset_media_type` | 素材含义 | 关联成员 | 矩阵逻辑形态 |
| --- | --- | --- | --- |
| `image` | 单张图像素材 | 1 个图像文件 | `[1,H,W,C]` |
| `sequence` | 图像序列素材 | 明确顺序的多个图像成员 | 每个逻辑成员一个可独立定位的 `[1,H,W,C]` 矩阵；物理组合可待定 |
| `video` | 单个视频素材 | 1 个视频文件，不建内部逐帧成员行 | `[F,H,W,C]`，无音频 |

不新增 `asset_kind`、`asset_structure` 或持久化 `comfy_port_type`。`IMAGE` / `VIDEO` 是后续向 ComfyUI 暴露时由 AstroPhoto 适配层产生的宿主类型，不是素材库分类字段。

### 1.3 沿用现有发布流程

当前代码已经具备并应复用的主链路：

```text
导入预检 preview
    ↓
提交确认，登记 asset_operations，返回 operation_id / 202
    ↓
后台 worker：preparing → 暂存/转换 → verifying → publishing
    ↓
同卷 staging 完成后无覆盖发布受管对象
    ↓
短事务登记 assets / managed_files / asset_sources 与操作回执
    ↓
GET 操作回执；成功后才对外可见
```

更新、显式追加、删除预检和删除执行已有自己的 Service/操作路径，也继续复用。Zarr 引入只改变受管像素对象的生成、引用和清理方式，不重写操作与事务编排。

## 2. 需求与已确认决定

### 2.1 需求编号

| 编号 | 需求 | 完成条件 |
| --- | --- | --- |
| P01 新增 | 导入 image / sequence / video 后登记完整素材 | 稳定 `asset_id`、成员、版本、用户元数据和矩阵引用存在；失败无可见半成品 |
| P02 读取 | 列表、筛选、统计、详情、成员页、删除影响查询 | 同快照一致；空结果为空页；非法输入拒绝 |
| P03 更新 | 修改可编辑元数据和序列成员排除状态 | 只有净变化递增 `row_version`；过期版本冲突且不半写 |
| P04 删除 | 整素材删除、sequence 成员删除；video 整条删除 | 预检只读；执行重查版本/依赖；数据库与矩阵分别核账 |
| P05 数据分层 | PostgreSQL 存元数据与引用，Zarr v3 存像素 | 数据库不存像素；缺块明确报错不补零；视频无音频 |
| P06 分类保持 | 保持 `image / sequence / video` 与现有约束、名称唯一键和索引 | 不引入二维分类；`master` 仍只允许单图 `image`；三种素材规则与原设计一致 |
| P07 用户元数据 | 业务字段由用户填写 | 不从名称、目录、FITS 头推导目标、滤镜、曝光等字段 |
| P08 格式范围 | 首批核心图像/视频格式完整通过 | 未承诺格式保留已有路径但不计入首版验收 |
| P09 显式导入 | 一次导入按调用方给出的一个素材单元和顺序执行 | 不自动分组、不自然排序、不去重；sequence 顺序明确 |
| P10 边界 | 不允许空素材/外部路径引用；不建视频内部帧状态 | 每条素材有完整矩阵；无视频逐帧质量/挑选入口 |
| P11 既有接口 | 复用现有 HTTP/MCP 与天文元数据字段 | 不新增平行 API、不新增天文语义字段/索引 |
| P12 追加与原子 | 显式尾部追加；导入/追加整组原子 | 带目标与 `expected_version`；任一单元失败不产生部分结果 |
| Z01 本机大文件 | 大文件从本机路径只读导入 | 前端/Agent 不传像素字节；源文件只读；变化时停止 |
| Z02 流式转换 | 解码、压缩和写入有界执行 | 不生成完整 NPY；不将整个大视频装入内存；失败只清理本次对象 |
| Z03 物理布局 | 用真实样本决定成员维 chunk、空间 chunk、shard 和 codec | A1/A2、`K`、文件数和单成员/ROI 成本有基准依据 |
| Z04 压缩语义 | 正确使用 Zarr chunk 与 sharding | 跨成员压缩只在同一 chunk 包含多个成员时发生；sharding 只减少文件数、inner chunk 仍独立压缩/读取 |
| Z05 大素材接入 | 大图、长视频和序列视图通过轻量引用进入 AstroPhoto 节点 | 原生 `IMAGE`/`VIDEO` 只在内存预算内物化；不静默降采样、截断或伪造帧率 |
| Z06 派生缓存 | 对可重算的大结果使用有界磁盘缓存 | 缓存键包含素材 generation、视图、转换、节点和参数；`node_id` 不单独决定命中 |
| Z07 生命周期 | 处理 ComfyUI RAM 缓存与外部缓存接口边界 | 大对象不长期驻留 RAM；缓存失效/清理不伤害正式 Zarr |
| Z08 进度与基准 | 长任务可观察、取消和重试；真实样本可比较 | 进度和清理可核实；记录压缩率、文件数、IO、峰值内存与耗时 |

### 2.2 已确认决定

| 编号 | 决定 | 影响 |
| --- | --- | --- |
| D01 | PostgreSQL 保存元数据与后续知识库；像素不进入 PostgreSQL | 数据库备份只包含元数据与矩阵引用 |
| D02 | 视频不保留音频 | 只存帧矩阵和时间元数据；不建音频字段 |
| D03 | 正式矩阵采用 Zarr v3（`zarr==3.4.2`） | NPY 只作隔离实验/交换或临时解码形式，不作正式主存储 |
| D04 | 沿用 `AssetMediaType = image | sequence | video` | 不新增二维分类；不重写现有约束、唯一键、统计和页面分类 |
| D05 | `IMAGE` / `VIDEO` 是后续宿主适配输出 | 不作为 PostgreSQL 分类字段；转换规则归 Zarr/宿主接入部分 |
| D06 | `master` 只允许 `image` | sequence 与 video 不可成为 `master`，保持现有规则 |
| D07 | 业务元数据由用户填写 | 系统只测技术事实；缺失保持空或 `unknown` |
| D08 | 首批格式按 P08 | 其他格式不删除，但需后续补测后才承诺 |
| D09 | 一次导入一个明确素材单元；sequence 顺序由调用方提供 | 不自动分组、自然排序、去重；R/G/B 等分次导入 |
| D10 | 只管理素材/sequence 成员级 | video 内部逐帧状态属于 node/canvas |
| D11 | 禁止空素材、占位记录和外部路径引用 | 每条素材至少有一个完整矩阵 |
| D12 | 复用现有天文元数据字段与 JSONB | 不新增天文语义字段/索引，除非有真实消费者和查询 |
| D13 | 复用现有 HTTP/MCP 服务与入口 | 不建 v2 或独立媒体 API |
| D14 | Q3 选 A：整组导入/追加原子 | 任一成员失败不产生部分正式结果 |
| D15 | Q4 选 B：允许显式尾部追加 | 不修改原 sequence 共享元数据和已有顺序；禁止自动合并 |
| D16 | Q5 选 A：未知帧率不伪造 | 可保存矩阵；需要可靠帧率的 `VIDEO` 输出拒绝 |
| D17 | Q6 选 A：不长期保存绝对源路径 | 活动作业可临时保存以支持恢复；终止后只保留非路径技术来源 |
| D18 | 复用现有表与操作/发布流程，不做整体重构 | 只补实际缺口；Schema 变化必须同步 revision/快照且不迁移旧开发库 |
| D19 | Q2 物理布局待基准决定 | A1/A2、成员 chunk `K`、sharding、codec 不得提前固化为业务约束 |
| D20 | 大文件从本机路径读取 | 浏览器上传不作为 10GB～100GB 正式主入口 |
| D21 | Zarr 压缩以 chunk 为单位 | sharding 不等于跨 chunk 压缩；读取一个成员的成本取决于成员维 chunk 是否包含同组其他成员 |
| D22 | 画布使用轻量引用与预算物化 | 超预算不完整加载原生张量；明确拒绝或走 ROI/tile/范围节点 |
| D23 | 派生物缓存复用 `NodeResultStore` 思路 | `node_id` 只定位目录；命中由完整内容签名决定；ComfyUI `CacheProvider` 只作可选桥接 |

## 3. 现状证据与缺口

### 3.1 代码与数据库

- `AssetMediaType = Literal["image", "sequence", "video"]`，`assets.asset_media_type`、唯一键 `(asset_media_type, asset_name_key)` 和 `master = image` 是现有正式模型。
- `managed_files` 已保存成员位置、文件名、格式、尺寸、通道、样本类型、文件身份、转换信息 JSONB 和 `is_file_excluded`；目前没有独立的 `MatrixRef` 字段。
- `asset_operations` / `asset_operation_items` 已具备幂等键、状态、阶段、取消/清理标记、进度、回执和错误，可直接承载 Zarr 转换。
- 当前单图正式路径仍复制/转换 FITS，视频路径仍转 SER，Zarr 仅处于隔离配置/测试状态。
- 当前正式结构没有可靠视频帧率字段；视频 `media_properties` 记录 container、frame_count、has_timestamps。
- `MediaImportInput` 已支持 `host_paths` 和 `host_directory`，但同时存在 `order="natural"`、默认去重和目录枚举；正式导入必须改为显式顺序和显式选择，不能继续隐式推断。

### 3.2 Zarr 官方语义

官方资料：

- [Zarr Python 性能指南](https://zarr.readthedocs.io/en/stable/user-guide/performance/)
- [Zarr Python 数组指南](https://zarr.readthedocs.io/en/stable/user-guide/arrays/)
- [Zarr v3 Core 规范](https://zarr-specs.readthedocs.io/en/latest/v3/core/index.html)
- [Zarr v3 Sharding Codec 规范](https://zarr-specs.readthedocs.io/en/latest/v3/codecs/sharding-indexed/)

关键事实：

- chunk 是独立读取与压缩单位；读取切片只访问重叠 chunk，但选中的压缩 chunk 通常整体解码。
- 成员维 chunk 为 1 时，读取一个 sequence 成员只访问该成员；为 `K>1` 时，最多解码包含它的 `K` 成员组，不读取其余成员。
- shard 将多个 inner chunk 放进一个存储对象；例如 100GB 数组用 1MB chunk 会有大量文件，sharding 可减少文件数。
- shard 内 inner chunk 仍分别压缩和序列化，可以独立读取；sharding 不提供跨 inner chunk 压缩。
- 支持范围读取的 Store 可读取 shard index 和目标字节范围；本地文件通常可利用，具体以实测为准。
- 修改 shard 内 chunk 通常以 shard 为写入单位，物理删除 sequence 成员可能触发 shard 重写。
- 跨成员压缩要通过“同一 chunk 包含多个成员”实现，与单成员读取延迟存在直接取舍。

### 3.3 ComfyUI 0.50.0 与 AstroPhoto 缓存

- ComfyUI 普通节点输出由 `RAMPressureCache` / LRU 管理；内存压力时驱逐，不自动落盘。
- `Caching.CacheProvider` 是外部缓存接口，但没有内置磁盘 provider，且只接受可规范化的缓存键；失败不阻断执行，不能承担正确性。
- AIMDO / `safetensors` 文件映射针对模型权重，不是任意压缩 Zarr 图像/视频的通用懒加载层。
- `LoadImage` 解码成完整张量；`VideoFromFile.get_components_internal()` 将全部帧解码为完整 `[F,H,W,C]` 张量。
- AstroPhoto `NodeResultStore` 已有按画布/节点组织、原子 staging/发布、占用与清理，且缓存键包含节点类型、输入引用、参数和帧；可扩展为通用大对象缓存，但不适合强行承载所有 Zarr 原始素材。
- 结论：不能依赖 ComfyUI 直接处理完整 10GB～100GB 张量；需要在 AstroPhoto 侧保留“轻量引用 + 预算物化 + 可重算磁盘缓存”。

## 4. 技术方案

### 4.1 PostgreSQL 侧最小改动

沿用现有表和操作模型：

- `assets.asset_media_type` 保持 `image | sequence | video`，不增加第二维分类字段。
- `image` 对应单成员；`sequence` 对应有序多成员；`video` 对应单成员且不建帧行。
- `managed_files` 继续承载成员文件事实、顺序和排除状态。矩阵引用优先作为受约束的持久字段或受验证 JSONB；B1 对照 C2 `MatrixRef` 契约和现有 `managed_file_conversion` 后决定最小落点，禁止无依据新增平行表。
- `asset_operations` / `asset_operation_items` 继续服务 Zarr 的 import、append、repair、delete 等流程，不新增另一套任务表。
- 只对实际缺口修改 `database/connection/schema.py` 的 revision 2 快照；不迁移旧开发库。

矩阵引用至少能表达：库内 store 身份、受管 key、不可变 generation、逻辑 shape 和 dtype；定位不得用素材名称拼路径。物理 chunk/shard/run 索引不暴露到业务或 HTTP/MCP。

### 4.2 PostgreSQL 流程沿用与最小修正

- 保持现有 preview → operation → staging → publish → short DB transaction → receipt 主链路。
- 将当前文件的 staging/publish 改为 Zarr 对象 staging/publish；仍只做短数据库事务，文件 I/O 与等待不占写锁。
- `operation_id`、幂等键、提交未知核账、取消和 cleanup pending 继续沿用已有机制。
- 正式导入关闭隐式 `natural` 排序和自动去重：输入必须给出明确成员顺序，重复来源要求调用方确认。
- 用户业务元数据只来自请求；必要的技术事实由预检/转换获得。FITS 头卡不作为业务元数据批量导入来源。
- 删除继续采用预检 → 执行时重查 → 受管对象核账；Zarr 对象与数据库行的清理责任明确，缺失阻塞不得补零或伪造。

### 4.3 Zarr v3 导入与物理布局

逻辑矩阵：

- 单图 `[1,H,W,C]`；
- sequence 每个逻辑成员 `[1,H,W,C]`；
- video `[F,H,W,C]`，无音频。

流程：

```text
本机路径 + 用户元数据
    ↓
预检：格式/shape/dtype/帧数/可靠帧率/源身份/空间与内存预算
    ↓
沿用现有 operation 登记
    ↓
流式解码并写入目标卷同卷 staging Zarr（不生成完整 NPY）
    ↓
校验写入结果、shape/dtype 和块覆盖
    ↓
同卷原子发布
    ↓
沿用现有短事务登记 asset/member/矩阵引用与回执
```

待 Q2 决定：

- **A1**：每个 sequence 成员一个独立 Zarr 数组。单成员读取最清晰、支持异构尺寸；不能跨成员压缩。
- **A2**：同一素材 store 中，同构成员组成 `[Kmembers,H,W,C]` run，`chunks=(Kchunk,...)`；按 `(run_id, member_index)` 定位成员。支持跨成员压缩，但 `Kchunk` 越大，单成员读取的解压成本越高；append 优先新增 run，不重写旧数组。
- sharding 用于减少文件数量；不能当成跨成员压缩。写入/物理删除可能以 shard 为单位。
- 首期可以用最简单的每逻辑矩阵一个数组闭环；分块/shard/codec 参数必须由真实样本验证后固化，不能猜。

### 4.4 大素材在 AstroPhoto / ComfyUI 中的读取

- AstroPhoto 节点间传 `AssetViewRef`：素材/矩阵 generation、成员或帧范围、ROI、通道、dtype/显示转换和版本。
- 原生ComfyUI `IMAGE` / `VIDEO` 仅在所选视图满足内存预算时物化。超出预算时，只允许 AstroPhoto 的 ROI/tile/范围节点继续处理，普通节点明确拒绝。
- video 的元数据、尺寸、帧数和帧率查询不加载全片；`get_components()` 需要完整帧栈，只能在预算内范围调用。
- 帧率不可靠时不伪造；需要 `VIDEO` 且缺少可靠帧率时拒绝该输出路径。
- 不把 Zarr 路径、chunk 布局或内部临时路径写入工作流。

### 4.5 缓存与生命周期

- 正式 Zarr 是事实来源；缓存只是可重算派生结果，删除不影响素材正确性。
- 首期优先复用/扩展现有 `NodeResultStore` 为通用大对象缓存，不新建平行节点缓存系统。
- 缓存键包含库实例、矩阵 ID/generation、成员/帧/ROI 视图、转换/dtype、节点类型与版本、输入 generation 和参数；`node_id` 只用于分区定位。
- 缓存条目以 manifest + 不可变文件发布，读取持有占用，按预算清理；发生素材 generation 变更或删除后不得命中旧结果。
- ComfyUI `RAMPressureCache` 只保留小张量或轻量引用。是否接入 `CacheProvider` 作为磁盘缓存桥接，由基准证明收益后再决定；首期不依赖它保证正确性。

## 5. 实施批次

| 批次 | 目标 | 工作内容 | 完成条件 | 依赖 |
| --- | --- | --- | --- | --- |
| B1 现状差距与契约定案 | 在不重构的前提下确认最小改动 | 对照现有五张表、现有 preview/operation/publish/delete 流程，核对矩阵引用、帧率、路径顺序/去重、Schema revision；用真实样本定 Q2 与 chunk/shard 基线 | 每项缺口有入口、事务/失败语义、影响和验收编号；确认哪些行为原样保留 | D01～D23 |
| B2 PostgreSQL 最小变更 | 只改必要字段与约束 | 保留 `asset_media_type image/sequence/video`；补矩阵引用/帧率承载和必要约束；保持现有主/外键、唯一键和 `master` 规则；同步 schema revision/快照 | 分类和 CRUD 回归不变化；新库、重开、结构漂移有反例；不迁移旧库 | B1 |
| B3 最小 Zarr v3 闭环 | 打通单图/sequence/video 到 Zarr | 复用现有 operation/staging/publish；实现流式写入、缺块拒绝、同盘原子发布、与短事务连通；不落完整 NPY | 无音频、无损、缺块/失败/提交未知有反例；老 FITS/SER 流程切换范围明确 | B1、B2 |
| B4 大规模物理布局与流式 | 面向 10GB～100GB | 根据基准落地 A1/A2、chunk/shard、codec；进度/取消/空间预检；大文件 host_path 输入 | 峰值内存/临时空间有界；文件数和压缩率有实测；不改变业务分类/接口语义 | B2、B3 |
| B5 读取适配与派生缓存 | 避免完整大矩阵直接进入画布 | ViewRef、ROI/帧范围读取、预算物化；扩展 NodeResultStore；按证据决定 CacheProvider 桥接 | 预算内外行为正确；缓存命中/失效/清理可核验；不误用正式素材 | B3、B4 |
| B6 联合验收与性能 | 完成业务、恢复与性能闭环 | 运行功能、契约、恢复、真实样本基准；更新文档 | 验收场景通过；性能和限制如实记录；未执行项明确列出 | B1～B5 |

## 6. 验收场景

默认使用临时 PostgreSQL 和隔离数据根；真实大样本与性能基准需单独授权，当前未执行。

| 编号 | 场景 | 预期 | 关联 |
| --- | --- | --- | --- |
| S01 基础创建 | 导入 FITS 单图并重开 | 现有 `image` 分类、版本 1、成员和矩阵引用正确；Zarr `[1,H,W,C]` 逐值一致 | P01、P05、P06 |
| S02 版本并发 | 相同 `expected_version` 并发更新及同值更新 | 只有一个成功且版本加一；另一个冲突；同值不递增 | P03 |
| S03 分类与查询 | image / sequence / video 混合查询、分页、统计 | 现有分类和过滤语义不变；无丢行/重复；统计一致 | P02、P06 |
| S04 sequence 管理 | 导入 sequence、排除成员、追加到尾部、删除成员 | 成员顺序和排除生效；显式追加不改旧成员；整组失败不半写 | P04、P12 |
| S05 删除边界 | 被引用素材、sequence 成员、video 整删 | 预检只读；执行重查；video 无内部帧删除；数据库/矩阵核账 | P04、P10 |
| S06 提交未知 | 模拟提交后响应丢失 | 原操作/幂等键核账，不重复创建或删除 | P01、P04 |
| S07 缺块与不覆盖 | 移走 chunk、错误 shape/dtype、重复发布 | 缺块明确不可用不补零；错误/覆盖拒绝 | P05、Z04 |
| S08 视频无音频 | 导入带音轨 video | 不保存音频；帧数/帧率按真实值或缺失记录；无逐帧行 | P05、P10、D16 |
| S09 元数据与顺序 | M86 R/G/B 分次导入、显式序列顺序、重复文件名 | 不推断目标/滤镜/曝光；不自然排序/自动去重；字段只反映用户输入 | P07、P09 |
| S10 既有入口 | HTTP/MCP 查询、更新、追加、删除、分类过滤 | 现有接口与分类字段继续工作，不引入二维模型/平行 API | P11、D04、D13 |
| S11 大文件流式 | 本机大图/长视频 host path 导入 | 不经过浏览器上传副本、不生成完整 NPY；内存/磁盘峰值受控 | Z01、Z02 |
| S12 Q2 读取粒度 | `[100,H,W,C]` 数组，成员维 chunk 为 1 与 K>1 | K=1 只访问目标成员；K>1 最多解码同组 K 个，不读取其余成员 | Z03、Z04、D21 |
| S13 sharding | 相同数组开/关 sharding | 文件数下降；inner chunk 仍独立压缩/读取；不以 sharding 宣称跨成员压缩 | Z03、Z04 |
| S14 大素材画布准入 | 完整图超预算、ROI 在预算内；长视频范围/未知帧率 | 超预算明确拒绝或走分块；预算内正确物化；不静默降采样；未知帧率拒绝 | Z05、D22 |
| S15 缓存复用 | 相同/不同参数、矩阵 generation 变化、清空缓存 | 命中不重算；变化不误命中；清空后可重算 | Z06、Z07、D23 |
| S16 取消与恢复 | 转换中取消、进程重启、目标空间不足 | 仅清理可核实归属的对象；无半成品 asset；可安全重试 | Z02、Z08 |
| S17 数据库恢复 | 恢复数据库、移走矩阵、补回矩阵 | 仅恢复记录；缺矩阵报不可用；恢复完整矩阵后可读 | P05 |
| S18 性能基准 | 固定真实样本比较布局/缓存 | 记录压缩率、文件数、首读/顺序/ROI/单成员耗时、峰值内存与临时空间 | Z03、Z08 |

获授权后的候选验证入口：`tests/unit/domain/test_assets.py`、`tests/integration/database/repositories/assets/`、`tests/integration/services/assets/`、`tests/integration/services/media/`、`tests/integration/services/nodes/`、`tests/integration/storage/test_zarr_settings.py`、`tests/contract/http/`、`tests/contract/mcp/`、`tests/performance/` 及宿主适配专项。按授权范围执行，不把未执行写成通过。

## 7. 预计影响文件

以下为实施前预估；B1 后按实际缺口裁剪，当前未修改源码。

| 类别 | 文件 | 用途 |
| --- | --- | --- |
| 领域与数据库 | `src/astrophoto/domain/assets.py`、`database/models/assets.py`、`media_operations.py`、`database/connection/schema.py` | 保留现有分类；补矩阵引用/帧率承载和必要约束；更新 revision/快照 |
| 素材服务 | `services/assets/service.py`、`rename.py`、`preview.py`、`projections.py`、`database/repositories/assets/queries.py` | 既有 CRUD、版本、统计、sequence 排除/追加语义 |
| 导入与操作 | `services/media/imports/{preview,prepare,publish,append,commit}.py`、`services/media/deletion.py`、`frame_deletion.py`、`operations.py`、`recovery/` | 复用操作框架，接入 Zarr staging/publish、显式顺序与原子规则 |
| Zarr 存储 | `storage/matrices.py`、`storage/media/`、新增的分块/分片/矩阵读写模块 | 流式转换、缺块拒绝、同盘发布、读取与清理 |
| 宿主与缓存 | `host/nodes/image.py`、视频适配模块、`services/nodes/execution.py`、`services/nodes/results.py`、`storage/nodes/results.py` | ViewRef、预算物化、NodeResultStore 通用化及可选 CacheProvider 桥接 |
| 协议 | `schemas/assets.py`、`schemas/media.py`、`api/routes/assets.py`、`api/routes/media.py`、`mcp/operations/assets.py`、MCP Skill | 保持现有分类与入口；仅升级必要契约 |
| 测试 | `tests/unit/`、`tests/integration/database/`、`tests/integration/services/`、`tests/integration/storage/`、`tests/contract/`、`tests/performance/` | 分类回归、版本、Zarr、大文件、恢复、缓存和基准 |
| 文档 | `docs/backend/storage.md`、`media.md`、`database.md`、`services.md`、`docs/api/README.md`、`docs/backend/mcp.md` | 同步最小改动、Zarr 主存储、限制与性能证据 |

## 8. 交付与授权

- 当前只更新 Feature 记录；未修改源码、数据库、配置、依赖或服务，未执行测试/基准。
- 保留 `image / sequence / video` 和现有数据库/操作流程，任何改动先证明缺口和消费者，不做整体重写。
- Q2 的 A1/A2、chunk/shard 参数、缓存桥接仍需基于真实样本定案；未决定前不实施对应优化。
- 进入源码实施及全面验证前需取得单独授权。
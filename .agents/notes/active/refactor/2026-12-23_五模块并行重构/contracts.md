# AstroPhoto 公共契约

[返回实施计划](plan.md) · 2026-12-23 · C1～C5 是稳定的接口编号，可在多章中复用。

本页统一跨模块数据、调用语义与失败处理。签名省略已有的实例绑定和依赖注入。实现时核对实际入口，变更同步更新受影响的调用方与本页。

| 契约 | 提供方 | 消费方 | 跨界数据 |
|---|---|---|---|
| C1 库和事务 | 数据库 | 存储、素材服务 | 存储位置、素材记录、任务回执 |
| C2 矩阵存储 | 存储 | 素材服务 | NumPy 数组、内部位置引用 |
| C3 素材与任务 | 素材服务 | 画布、HTTP、MCP | 来源、版本、帧范围、任务号 |
| C4 节点与观察 | SDK 和宿主适配层 | 素材拖放、软件节点、宿主 | 原生端口、执行参数、观察引用 |
| C5 软件适配 | SDK 定义接口，软件包实现 | 执行器、软件驱动 | 软件清单、执行环境、像素结果 |

下文 Python 路径以 `src/astrophoto/` 为根。节点经素材服务读取矩阵。SDK 声明独立于素材服务及具体软件，宿主装配时注入软件清单。测试替身只用于专项验证。

## C1 库和事务

- `database/session.py` 保留 `Database.instance_id` 属性和 `read() → Session`、`write() → WriteTransaction` 两个上下文管理器。数据库层负责事务机制，调用方决定业务原子范围。Repository 只用传入的 Session，禁止内部提交。跨线程或离开会话前投影为值对象。
- `instance_id` 标识库，`runtime_id` 标识本次宿主运行。素材、成员、目标和任务 ID 使用现有正整数 ResourceId。更新携带 `expected_version`，成功回传新 `row_version`。持久化大小使用可容纳大视频的整数类型。
- `database/repositories/` 提供下表操作。存储位置及引用的基础值在 `domain/storage.py` 定义，数据库和存储层共用。数据库不依赖 Zarr 或 torch。

| 调用 | 返回和约束 |
|---|---|
| `list_stores(session)`、`get_store(session, store_id)` | `Store(id, kind, name, location, credential_ref, enabled, is_default, row_version)`，kind 为 local、lan、s3。密钥由存储层在本机解析，公开只给可选项 ID、名称、类型及可用性 |
| `save_store(session, spec, expected_version)` | 新建省略版本，更新校验版本。有引用的目标禁止原地改址，迁移生成新引用 |
| `resolve_asset(session, asset_id, file_id=None)` | 素材类型、名称、row_version、有序成员。成员含 file_id、position、excluded、原名、矩阵引用和解码信息 |
| `register_asset(session, data, members)` | 在调用方事务内登记素材及完整成员，返回 asset_id、row_version、file_ids。一次操作可有多个独立发布单元 |
| `replace_matrix(session, asset_id, file_id, expected_version, ref)` | 修复或移动时按版本替换，返回旧引用与新版本。删除用同一版本与引用保护 |
| `find_operation(session, kind, caller_scope, idempotency_key)` | 沿用现有任务仓库。唯一键由调用域、动作和幂等键组成，同键不同意图拒绝。同一预检不得重复兑现 |

`tx.changed(scope)` 仍在提交成功后触发宿主资源刷新。单进程复用 `host/events.py`。有独立写进程时才启用 [LISTEN / NOTIFY](https://www.postgresql.org/docs/current/sql-notify.html)，仅传库、范围与记录标识，重连后先监听再重查。回执以表为准，避免同次提交重复广播。

## C2 矩阵存储

**值和坐标**。一图 `[1,H,W,C]`，一段视频 `[F,H,W,C]`，序列逐成员独立存放。保留解码样本 dtype、有效位深、码值解释、通道顺序及可用时间信息。存储层不做拉伸、归一化或方向翻转。以左上为原点，`(x,y)` 对应 `[f,y,x,c]`。帧窗 `[start,stop)`，ROI 为原图整数 `(x,y,w,h)`，宽高为正，越界拒绝。

**内部引用**。`MatrixRef(store_id, key, generation, shape, dtype)` 由存储层产生，数据库持久化。key 是受管相对对象名，generation 区分不可变版本。定位只用绑定库中的目标及引用，不拼接素材名称。数据按 [Zarr v3](https://zarr.readthedocs.io/en/stable/user-guide/arrays/) 无损分块写入，可分片。每个目标用独立 [Store](https://zarr.readthedocs.io/en/stable/user-guide/storage/)。正式矩阵单一归属，支持不同素材分布在不同硬盘。

| 存储接口 | 语义 |
|---|---|
| `stores.available() → StoreChoice[]` | 可展示的目标与离线原因。不得向浏览器、工作流或 Agent 返回凭据 |
| `matrices.stage(store_id, operation_id, unit, spec) → writer` | 返回本次独占写入者，提供可核账的暂存标识。spec 给出帧尺寸、dtype 和可选帧数 |
| `writer.append(frames)`、`writer.finish() → MatrixRef` | 按帧顺序追加四维数组，允许分批。完成时核对非空、实际帧数、结构、块覆盖和写入结果。仅完整版本可登记 |
| `matrices.read(ref, frames, roi=None) → ndarray` | 维度不降，返回原 dtype。单帧读取不整片解码。缺少应有块时明确失败，禁止把缺块填零当成功 |
| `matrices.copy_to(ref, writer, checkpoint) → MatrixRef` | 迁移时分块复制并完成目标写入。可取消，保留原版本，由素材服务决定何时切换引用 |
| `writer.abort()`、`matrices.remove_owned(ref, proof)` | 前者只清未发布暂存，后者仅在素材服务已确认无有效引用、无在用读取且身份匹配时执行。恢复按原始归属证据处理 |

例：三帧 8×6 灰度视频，`read(ref, (2,3), (1,2,4,3))` 返回 `[1,3,4,1]`，首像素等于第 3 帧第 3 行第 2 列。视频按需读帧，大于一帧的结果保持顺序。不同尺寸照片不得静默补边。

## C3 素材、任务和发布

- 在 `services/assets/sources.py` 调用 `describe(source) → SourceInfo`，返回 media_type、title、source、source_node_type、row_version、成员或视频帧信息。来源串使用 `asset:<instance_id>:<asset_id>[:<file_id>]`，file_id 仅定位序列成员。拖放和 MCP `add_asset_node` 共用该裁决。来源串不包含路径和凭据。
- `read(source, expected_version, frames, roi=None) → ndarray` 由素材服务重核库、版本、成员、排除状态，并调用 C2。读取期间保护该代数据，读取结束释放。来源节点从同一 SourceInfo 获取样本解释，版本变化重新解析，禁止混用两代帧。序列按登记顺序枚举有效成员。
- 导入预检加入 `store_id`，省略使用唯一可用的默认目标，显式 null 或无默认时提示选择。预检回显实际目标、目标版本、矩阵信息及 `action=to_zarr`。确认仍用 `preview_id + idempotency_key`，目标变化须重新预检，离线禁止暗换磁盘。
- 正式结果入库节点调用素材服务的 `collect(frames, spec, metadata, store_id, idempotency_key)`，接收有序 NumPy 帧批及必要的读依赖，受理时固定输入代次，完成、取消或失败均释放。导出由素材服务的专用编码入口完成，试算无这两类副作用。
- HTTP 和 MCP 沿用 `AcceptedOperation(operation_id, kind, status)` 及 `operation_receipt`。调用域由服务端确定。受理后按任务号查，受理响应丢失按 C1 的唯一键查。部分完成须列出成功单元、失败原因和可重试单元。重试只处理允许重试的部分。

**共同样例**。实例 I 中，用户选择 2 号盘导入 RGB 图。预检返回 `store_id=2` 和 `preview_id`，确认受理得到 `operation_id=41`。回执完成后读取 `asset_id=17`。素材服务的 `describe("asset:I:17")` 返回 `source_node_type=AstroPhotoImageSource`、`row_version=1`。来源节点以该版本读 `(0,1)`，拖放和 MCP 都得到同一 IMAGE。将目标盘改为离线后再次读取须报告不可用，不能显示为全黑。I 代指真实实例标识。

### 每个发布单元的顺序

1. 素材服务先登记意图和目标，记录存储层返回的暂存归属。库内短事务不覆盖解码、上传或远端等待。
2. 存储层写新版本并返回完整引用。素材服务将它和原归属关联，以便中断后按任务核账。完成写入尚不会出现素材行。
3. 素材服务在 C1 的同一事务内提交素材、成员引用和成功明细，提交后刷新。任务汇总允许稍后完成。对象存储不依赖目录重命名或与数据库跨系统原子提交。
4. 取消或明确失败只清理本次未提交且仍归己的对象。提交未知返回 `WRITE_UNCONFIRMED`，先查任务和引用，禁止盲重试或删除。移动先复制再切换引用，删除先确认解除引用，旧对象清理失败保留可核账状态。
5. 错库、版本冲突、不可读和非法参数分别沿用 `TARGET_INSTANCE_MISMATCH`、`REVISION_CONFLICT`、`ASSET_FILE_UNAVAILABLE`、`INVALID_REQUEST`。外部仅给可操作原因，不泄露内部位置。断网不得显示成空库。

## C4 节点与观察

| 来源 | 固定节点类型 | 输出 |
|---|---|---|
| 图像或单个有效成员 | AstroPhotoImageSource | IMAGE |
| 视频 | AstroPhotoVideoSource | VIDEO |
| 整个照片序列 | AstroPhotoSequenceSource | 选择成员后输出 IMAGE，帧序号由控件指定 |

- 宿主适配层发布 Float32 BHWC Tensor。普通单图 B=1，C=1 或 3 按算法能力准入。执行层交给算法的是同布局的 NumPy Float32。UInt8、UInt16 全量程除以 255、65535，其他整数按解码器声明处理。浮点不重复归一化，保留负值和高光。禁止静默取首张、裁通道、翻行或原位改变输入。
- 库内视频由宿主侧 VideoInput 实现，支持 `get_components`、`save_to`、`as_trimmed`。尺寸与帧数查询不加载全片。指定帧按 C2 读取，仅显式请求组件时物化所选范围。界面第 3 帧对应 index=2。无可靠时间轴不伪造拍摄帧率。照片序列保留成员顺序及排除语义，不合成伪视频。
- `astrophoto.node_sdk` 导出 IMAGE、VIDEO、NodeDefinition、Parameter、Preview、load_i18n。NodeDefinition 的 inputs、outputs 是有序名称到类型的映射。输入名与参数 ID 按名称绑定 `backend=execute`。单输出返回值，多输出按声明顺序返回。取消检查和软件上下文由执行器绑定。
- 计算值直接送下游。试算与正式结果各自按画布、节点、端口、代次观察，迟到响应不覆盖当前图。小窗沿用方案 A，Inspector 使用金字塔与原图 Tile，前端 uint8、MCP PNG8，像素读数来自计算矩阵。两端可独立选 `none / normal / strong`，切换不触发算法。同一输入调参时复用上游，Current 对应上一轮实际选中结果。

## C5 软件适配

SDK 提供 SoftwareBundle 和 ExternalProgram 契约，`src/astrophoto_software/registry.py` 的 `installed_bundles()` 返回清单。沿用 detect、validate、create、shutdown。执行器按当前调用绑定 `current_execution() → (program, checkpoint, source_key)`，软件适配器读取，执行结束即解除。program 是已选程序及身份，纯数组算法无需程序。checkpoint 为无参取消检查。source_key 包含可确认的上游身份、版本或代次及选帧范围，缺失时不复用输入，不以裸路径或张量地址作为身份。

以 [auto_stretch.py](../../../../../src/astrophoto_software/siril/nodes/stretch/auto_stretch.py) 为样板。输入 `image`，输出 `result`，`execute(image, shadowsclip, targetbg, linked) → IMAGE` 显式调用 Siril。默认 `(-2.8, 0.25, True)`，预览 `none`。SDK 加载中英文资源和参数 Helper，软件包维护内容。适配器保证临时输出映射在下游使用期间有效，取消、异常、换程序及退出释放相关资源。私有 XISF、TIFF32、软件会话不出适配层。

# 素材库与设备库 · 业务代码实施计划

2026-12-15 · 设计稿 · 探查起点 `b49af41105197de7e90008df64eacd7892d41a5b`。复核时工作树的 Workflow 变更已提交为 `8844a377`，两库业务和本计划引用的工具清单未随该提交改变。需求来源为 [Feature 日志](log.md)。本文件列出实施顺序、入口、数据变化及完成条件。尚未开始开发。

## 1. 用户要完成什么

用户选择一批拍摄文件，临时登记缺少的相机和设备组合，在同一页完成导入。事后发现组合选错，直接纠正这批素材，不重传文件。系统列出能保留和必须解除的校准关系，用户可以取消。Agent 从 MCP 操作时遵守同一业务规则。

| 已确认决定 | 实施约束 |
| --- | --- |
| Q1 · R10 | Light、Flat 及对应用途的主帧要求含相机的组合。Dark、Dark Flat、Bias 要求相机。视频和图像结果可跳过。校准与项目均可后补 |
| Q2 · R6 | 设备档案可编辑，设备类型和 ID 固定。未用组合可直接改成员。已用组合变更相机、主光学设备、光学附件时另存，原组合和历史资料不动 |
| Q3 · R7 | 允许纠正目标素材的设备、滤镜及用途。只有实际损失关系时才要求确认。共享主帧必须反向检查所有引用组 |
| Q4 · R9 | 先检查用途，再按拍摄快照核对设备身份。其余拍摄参数只比较和提示。设备不匹配时，按名称、ID、批量或导入均不得建立关系 |

R1、R2 覆盖前端、HTTP、业务服务和 MCP。R8 已完成现状审核。R3–R5 是验证一致性、故障恢复和测量性能的建议，不预设耗时门槛。保持项目多处引用、受管副本、原件所有权、单宿主、宿主自动开库和页面观察就绪状态的规则。项目树重做、跨素材类别转换、校准算法、恢复相机预设、改造 Workflow 执行器均不在本计划中。

**实施前确认项。** 用户已确认产品方向。下面的界面组织、请求与返回字段、示例函数名及两项新增 MCP 工具是建议。项目现有直连授权覆盖原 59 个工具，新增工具接入 `HostServices` 和具体可见界面按项目规则单独确认。业务开发期间记录待测差异，测试代码统一按 [测试实施计划](plan-02-tests.md) 在 Feature 闭环阶段处理。

## 2. 源码基线与实施顺序

下文路径相对仓库根。表内采用目录前缀，花括号代表所列文件分别处理。

| 前缀 | 实际路径 | 所有者 |
| --- | --- | --- |
| A | `src/astrophoto/assets/` | 素材分类、拍摄信息、文件、校准、项目 |
| E | `src/astrophoto/equipment/` | 设备档案、组合、成员及设备快照读取 |
| H | `src/astrophoto/host/services/` | 向 MCP 注入公开服务、租约、工作线程、回执校验 |
| M | `src/astrophoto/mcp/` | 渐进发现、按名称操作、确认句柄、面向模型的投影 |
| F | `src/frontend/src/` | 页面、侧栏、表单、节点和宿主通信 |

`src/astrophoto/app.py` 构造运行时。`src/astrophoto/api/routes.py` 已装配各领域路由，前端走 `/astrophoto/v1`。MCP 从 `M/server.py` 注册，经 `M/tools → M/operations → H` 直连同一业务服务。现有 Pydantic、SQLAlchemy、Vue、宿主设计系统和 FastMCP 能满足方案。无需新增依赖、独立数据库或新的锁管理器。

```mermaid
flowchart LR
    B1[1 校准规则统一] --> B3[3 素材纠错与关系确认]
    B2[2 设备编辑与组合另存] --> B3
    B2 --> B4[4 导入与快速新增]
    B1 --> B4
    B3 --> B5[5 MCP 与契约收口]
    B4 --> B5
    B5 --> T[Feature 测试闭环]
```

按 B1 → B2 → B3 → B4 → B5 实施。每步记录改动和待测场景。建议只新增 `A/catalog/edits.py`、`F/features/assets/CaptureEquipment.vue` 两个业务文件，其余就地修改。没有计划中的移动、删除或兼容层。新增文件名可随职责调整。

## 3. B1 · 统一校准候选、预检与实际写入

**当前缺口 P1-01。** `queries.calibration_candidates` 和 `list_resources` 使用 `calibration_candidate`。实际提交经过 `assign_masters → queries.comparisons → rules.comparison`，后者能报告设备不同，却没有完整拒绝该绑定。按名称直接提交可绕过候选。

| 子帧组用途 | 允许主帧 | 必须相同的身份 |
| --- | --- | --- |
| Light | Dark、Bias、Flat | Dark 和 Bias 对相机 ID，Flat 对组合 ID |
| Flat | Bias、Dark Flat | 相机 ID |
| Dark、Dark Flat | Bias | 相机 ID |
| Bias、用途未知 | 无 | 不接受新增绑定 |

1. **修改 `A/catalog/rules.py`。** 保留 `binding_types`。将 `calibration_candidate` 内的判断提取为可返回原因的 `binding_issue(capture, master)`，供候选、提交和 B3 拟修改数据共用。按快照 ID 判断，名称、型号、组合成员相似度不能代替身份。设备退役后仍可使用有效历史快照。导入草稿缺设备时提示待补字段。Light 草稿仅有相机时可以先查同机 Dark、Bias，补齐组合才能筛选 Flat 和正式入库。已存快照损坏按现有 `RECOVERY_REQUIRED` 诊断。
2. **修改 `A/catalog/queries.py`。** `calibration_candidates` 和 `list_resources` 先用同一条件筛选，再分页。保留已有组排除已绑定项、导入草稿保留仍有效选择的区别。`comparisons` 保留重复类型校验，新增拟绑定主帧逐项准入，失败返回 `INVALID_CALIBRATION_MASTER`、失败阶段、主帧用途和设备不符原因。写入前验证整组，不写一半。
3. **分清读取与新增。** `rules.comparison` 继续计算参数差异和未知项，`queries.calibration_warnings` 负责 Bias 曝光提示。`linked_masters`、详情和解绑仍能读取、移除历史错绑。旧数据不自动清理。增益、ISO、温度、偏置、曝光、Binning、读出模式和滤镜差异不得过滤、拒绝或自动解绑。
4. **修改 `A/catalog/service.py`。** ID、名称、批量分别由 `assign`、`named_binding`、`batch_bindings` 汇入 `assign_masters`。预检不写库，确认复算 `binding_token`，提交再次检查设备，最后才调用 `writes.add_bindings`。同类型替换显示旧名称。单组多选整体失败，多个组沿用逐组事务和逐项回执。解绑不做新增准入检查。
5. **覆盖导入。** `A/catalog/planning.py::preflight` 调用同一比较入口。`finish_bindings` 发布时用实际登记的组和主帧重新核对，保留嵌套事务。预检后主帧被删、改归属或出现同类冲突时保留已复制文件，并返回 `binding_error`，不可隐式替换。
6. **说明空结果。** 在 `A/catalog/schemas.py::CatalogPage` 与候选查询增加可选的空结果原因。建议区分缺少相机或组合、无适用用途、有效候选已全部绑定、当前筛选无匹配。只在能依据查询结果判明时给出具体原因，不能把筛选或翻页后的空页认作库内为空。`F/features/assets/{ImportForm.vue,CatalogCalibration.vue,calibrationOption.ts,RetryCalibrationBinding.vue}` 展示原因、已有绑定、差异和替换提示，MCP 同步见 B5。

**完成条件。** 同相机不同曝光的 Dark 可选，异相机 Dark 不可强行提交。同组合不同滤镜的 Flat 可选，同相机不同组合的 Flat 不可提交。绑定不改变 `calibration_state`。对应 S4、S5、S11、S13。

## 4. B2 · 设备档案编辑与组合另存

### 后端与接口

1. **复用现有模型。** `E/devices/schemas.py` 已有 `PatchDevice/UpdateDeviceByName/DeviceUpdateResult`，`E/trains/schemas.py` 已有 `PatchTrain/UpdateTrainByName/TrainUpdateResult`。为组合补空补丁检查。沿用 `src/astrophoto/core/equipment_fields.py` 的规格约束，避免复制第三份字段规则。缺省保持，允许清除的字段用 `null`，多选清空用 `[]`。设备类型由现有数据库触发器保护。
2. **修改 `E/{devices,trains}/routes.py`。** 各增加一条 `PATCH /equipment/{id}`、`PATCH /optical-trains/{id}`，沿用 `IdPath`、`auth=equipment`、`INPUT_POLICY`。成功分别返回 200 和 `DeviceDetail`、`TrainDetail`，与现有前端解析器一致。按名称的 MCP 更新直接进入相同服务，不增加镜像路由。
3. **修改 `E/{devices,trains}/service.py`。** 在写事务内按 ID 或现有 `_by_name` 定位，排除已删除记录。`queries.name_taken(..., excluding=当前ID)` 校验改名，保留已删除名称占用。区分同名设备和同产品型号。组合先 `selections.resolve`，只合并显式传入字段，再用 `E/snapshots.py::validate_train_components` 验证完整成员角色、存在性和重复项。
4. **使用情况。** 在 `E/trains/queries.py` 新增 `has_capture_references(session, train_id)`，参照 `E/impact.py::_assets` 查子帧组、视频、图像结果、校准主帧，并检查 `AssetAttributes.attributes` 中的 `optical_train_id`。使用存在性查询，不为每行列表构造删除影响。建议以当前有拍摄记录引用作为“已使用”的依据。对预检完成、尚未登记的任务，按第 7 项在首次发布时复核。若要求所有引用删除后仍永久记住使用历史，需另定持久字段，当前表没有该标记。
5. **决定原位或另存。** 在 `E/trains/schemas.py::TrainDetail` 和 `queries.describe(detail=True)` 增加只读的 `has_capture_references`，同步前端 `Train` 和 MCP 详情。写入时重新查。已用组合的 `camera_id/primary_optics_id/accessory_id` 实际改变时拒绝原位写入，建议 `409 REVISION_CONFLICT` 携带 `reason=save_as_required` 及字段。前端和 Agent 以原成员加修改项、明确的新名称走既有 `POST /optical-trains` 或 `equipment_group_create`，获得新 ID。取消、新名冲突或创建失败都保留原组合。仅改名称备注不触发另存。滤镜和其他成员列表建议允许原位维护，历史选片仍从快照读取。
6. **修改 `E/{devices,trains}/writes.py`。** 只对实际变化调用 `E/writes.py::revise_record`，沿用行版本条件更新。`E/rules.py::update_result` 生成前后值、变化与清空字段。由 `change_log.stage_equipment` 暂存事件，提交后发布，避免备注泄露。无变化不推进版本。不重写任何旧素材的快照。 设备页提交时若采用 `expected_version`，需在 Patch 模型和前端同时声明，并在合并前比对详情中的 `row_version`。单靠 `revise_record` 只能保护本次读写之间的并发。
7. **处理导入窗口。** `A/direct_imports/service.py::_recheck_saved_catalog` 已核对直传预检快照，`A/imports/service.py` 核对路径导入计划。开始后到首次登记之间仍可能有人更换成员。把核对冻结核心成员的查询放在分类领域，分别在直传 `_publish` 和路径导入 `import_copy` 的首次文件发布事务中、移动文件前调用。失配走现有冲突及恢复路径。首个成员落库后依靠引用检查阻止原位替换。追加到已有组继续使用其历史归属。

**建议契约样例。** 更新传送差异，另存走创建。下表的 ID 为说明用简写，真实请求使用已有 UUID。设备改名后的历史搜索要区分 `A/catalog/queries.py::_camera_identity` 与 `_filter_value`，前者按拍摄身份判断，后者读快照显示值。不要通过回写历史名称来修复搜索。

| 请求 | 关键输入 | 预期 |
| --- | --- | --- |
| `PATCH /equipment/{C1}` | `{"name":"主相机","pixel_size_um":3.76,"notes":null}` | ID 不变、备注清空，设备详情返回新值 |
| `PATCH /optical-trains/{U}` | `{"primary_optics_id":"O2"}` | 未使用的 U 保留 ID 与未指定成员 |
| `PATCH /optical-trains/{A}` | `{"primary_optics_id":"O2"}` | 已使用的 A 需要另存。前端保留选择，MCP 提示指定新名称 |
| `POST /optical-trains` | `{"name":"深空 B","camera_id":"C1","primary_optics_id":"O2","filter_ids":["R","G"]}` | 201，返回新 ID，不迁移引用 |

### 设备管理界面

| 文件（相对 `F/features/equipment/`） | 改动 |
| --- | --- |
| `pages/EquipmentDetails.tsx`、`pages/OpticalTrainDetails.tsx`、`components/DetailActions.tsx` | 现有 `DetailActions` 只有收到 `onEdit` 才显示按钮。接回两页已有 `edit` 回调，保留影响查询和删除确认 |
| `pages/EquipmentPage.tsx`、`pages/EquipmentForm.tsx` | 复用 `editDevice/startTrain`、会话草稿、离开确认和 `savedDevice`。加载已保存名称后改型号不得覆盖名称。旧 `reloadDevice` 只替换版本号，改成取回完整新值并让用户决定是否放弃草稿 |
| `pages/OpticalTrainEditor.tsx`、`api.ts` | 复用 `changedFields/saveEquipment/saveTrainDraft/createTrain/withNewDevice`。增加另存模式，带入完整成员、清空待输入的新名称，保存后打开新 ID。409 时保留草稿，重新取详情后根据冲突原因提示，不自动重发 |
| `components/equipmentFields.tsx`、`pages/EquipmentList.tsx` | 字段错误回到具体控件。提交后保留列表筛选、重新拉取详情和列表。草稿差异逐字段比较，数组按成员比较 |

```text
设备组合 · 深空 A（已有素材引用）
相机    [相机 1 ▾]    主镜    [新主镜 ▾]
新名称  [深空 B                         ]
原组合和已登记素材保持不变
                     [取消] [另存为新组合]
```

**完成条件。** 设备资料修改后同一 ID 可回读，历史仍能解释拍摄信息。已用组合另存不改旧数据，未用组合可原位保存。对应 S1、S5、S8、S15。

## 5. B3 · 一次纠正素材归属，先显示关系损失

### 先补足现有入口

- `A/catalog/schemas.py` 的 `CollectionPatch` 没有相机选择，`ImagePatch` 只有 `camera_id`。给适用类型补齐按 ID 或名称选择相机，用 `selections.resolve` 统一解析，保留 `ResourcePatch/_select_patch` 按 URL 区分类型。视频不接受子帧用途，普通结果不转主帧。
- `A/catalog/service.py::update_resource` 当前直接拒绝更换组或相机。移除该限制前，先落实下面的最终状态校验和关系计算。`A/library/named.py::update` 也必须走同一条路径。`A/library/resolution.py` 将主帧按 `image_result` 定位，要再读取实际主帧角色，不能只看 URL。
- `A/library/routes.py::update_asset` 与 `A/library/service.py::update_asset` 仍是文件属性接口。对已有分类身份的素材，禁止通过单文件属性绕过组级相机、组合、用途、角色及校准关系约束。保留未分类文件的合法属性编辑。`AssetEditor.vue` 和 `CatalogEditor.vue` 分属不同入口，不能互相替代。

### 计算影响和提交

在新文件 `A/catalog/edits.py` 集中放编辑计划的纯计算和编排，SQL 读取归 `queries.py`，变更归 `writes.py`。不另建通用审批服务。

1. `plan_edit(session, kind, id, patch)` 读取目标、主帧对应行和当前快照，检查可选 `revision`。先解析名称，再合并最终用途、相机、组合、滤镜和拍摄参数。允许原 Dark 同时改 Light 并补组合。只修改备注时不重新解析已退役的设备。
2. 新选组合用 `queries.optical` 读取有效成员，从组合继承相机，显式相机与组合冲突时报字段错误。改为仅需相机的用途时可显式清空组合并保留或指定有效相机。换组合时原滤镜仍属于新组合可保留，否则提示重选或明确设为未知。滤镜归属校验与 Q4 跨滤镜比较分开。只在明确改变归属时重建对应快照。
3. `plan_binding_changes` 参照 `A/library/managed_queries.py::affected_bindings`，从 `CalibrationBinding` 正向查组的主帧，反向查共享主帧被哪些组使用。补查参与比较的快照和版本，不能直接用只含名称和 ID 的删除摘要。以拟保存的最终状态逐条调用 B1。保留适用项，列出解除项、目标组、原主帧、原因。共享主帧改变用途时原用途槽位将消失，建议列为解除，绝不自动占用新槽位或顶替已有主帧。参数差异不计入解除。
4. `preview_edit` 使用读事务，不触碰目录、时间戳、事件或版本。建议新增 `POST /catalog/{resource}/{id}/edit-preview`，在 `A/catalog/routes.py` 注册。沿用 `ResourcePath/ResourcePatch`，由 `A/catalog/schemas.py` 定义 `EditImpact`。按名预检由 `A/library/named.py` 复用同一计算，供 `H/library.py` 调用。已有按名 HTTP 调用方可先经 `POST /library/resolve` 解析 ID，再用同一预检路由，提交附 `expected_id`。普通名称、备注、参数更新无需额外往返。
5. 凭据沿用 `binding_token` 的影响核对思路，覆盖目标 ID、原修订、规范化改动、解析后的设备和版本、相关组与主帧及实际关系。不能只比较组修订号，现有绑定变动可能只更新日期。大范围影响返回总数和有界明细，确认覆盖完整集合，未看全时可按目标续查。具体分页字段待定。
6. `PATCH /catalog/{resource}/{id}` 和 `POST /library/named/update` 均重新计算实际影响。前者在补丁中接收可选 `confirmation_token`，后者在 `UpdateInput` 外层接收，同业务字段分开。没有损失按原返回保存。建议缺少必要确认返回 422 和 `confirmation_token/required`，影响变化返回 409 `REVISION_CONFLICT`。返回时包含操作阶段和重新预检的原因。即使新影响为空，携带的过期确认也不能当作新变更执行。
7. 在 `library/managed_rename.py::catalog_edit` 原有事务中完成复核、改名协调、解绑、更新与事件。先复核再写，不嵌套第二个写事务。改绑不搬文件。真正改名才走现有目录声明、日志和失败恢复。取消无写入，提交前失败回滚并复核目录，提交后丢失回执则按实际状态回查。
8. 修改 `writes.change_frame_type/remove_master_role`，不再自行无提示清关系。按已确认清单解除后再改用途，保留 `update_collection_capture/sync_member_usage` 的成员同步。主帧在校准用途之间切换时尽量原位更新类型，升降为普通 Light 主帧时处理同 ID 的 `ImageResult/CalibrationMaster`、`record_master_type/sync_master_image` 和拍摄参数。不得删除项目引用或文件。对受影响组更新时间和版本，避免同一目标重复递增。
9. `queries.view/linked_masters` 和 `library/named.UpdateResult` 回读有效值及实际解除项。建议保留日志草图的“暂不绑定”项。若这次还要选新主帧，用最终设备查询候选，补丁支持按 ID 或名称任选一种选择器。预检列出新旧主帧，令牌覆盖新目标及版本。同事务按确认清单解除再绑定，任一项失败全部回滚。不选新主帧则只解除已确认项。

**请求顺序示意。** `edit-preview` 接收与目标资源相同的业务补丁。`ResourcePatch` 的路径判别必须保留。确认令牌从业务字段剥离，不能写入 ORM 或回显在 `updated_fields`。

```text
POST  /catalog/subframe_collection/{L}/edit-preview
      {"revision":7,"equipment_train_id":"<B 的 UUID>","filter_id":"<R 的 UUID>","filter_state":"selected"}
      → 返回下面的影响，读取详情仍为 A
PATCH /catalog/subframe_collection/{L}
      {"revision":7,"equipment_train_id":"<B 的 UUID>","filter_id":"<R 的 UUID>","filter_state":"selected","confirmation_token":"<预检令牌>"}
      → 返回已更新资源。核对失效则返回 REVISION_CONFLICT，重新取影响
```

```json
{
  "status": "preview",
  "name": "M31 Light A",
  "keep": ["Dark 120s", "Bias 100"],
  "detach": [{"collection": "M31 Light A", "name": "Flat R A", "reason": "equipment_group_changed"}],
  "confirmation_token": "<供宿主核对的令牌>"
}
```

### 前端交互

在本步新增 `F/features/assets/CaptureEquipment.vue`，先由同目录 `CatalogEditor.vue` 使用，B4 将导入页接入同一选择组件。按变更发送最小补丁。拍摄信息、用途和设备作为一个草稿。仅改参数直接保存。可能影响关系时先预检，展示前后组合、相机、保留项、解除项和原因。取消保留草稿，确认后只提交一次。修改草稿立即使旧预检失效。

```text
M31 Light A · 更正拍摄信息
组合   深空 A → 深空 B       相机 1（未变）
保留   Dark 120s、Bias 100
解除   Flat R A（组合不符）
文件   100 张不变            项目引用不变
                 [取消] [保存并解除 1 项]
```

`CatalogDetails.vue` 修正仅有相机快照的主帧显示，保留 `refreshPending`，保存后重取正确资源类型。`CatalogCalibration.vue` 现仅随组 ID 装载，需在同 ID 绑定变化后刷新。核对 `AssetsPanel.vue`、`CatalogProjects.vue` 及子帧只读入口，列表刷新不覆盖编辑。对应 S4、S8–S11、S13。

## 6. B4 · 选好文件后补齐设备并完成导入

### 6.1 让导入草稿贯穿设备新增

以下文件相对 `F/features/assets/`。现状是 `ImportAssets.vue::chooseKind` 先 `clear()` 再打开选择器，`ImportForm.vue` 的用途监听也会无条件重置设备。不能从新增设备返回后重新走这两个入口。

1. **文件与类型。** 在 `ImportAssets.vue` 把来源选择和分类分开。建议保留四个类型快捷入口，同时让用户先选文件或目录。先选时，目录或多文件进入子帧组，单文件由用户明确选择类型。切到不支持多文件的类型时说明数量要求，保留原选择直到用户主动更换。取消选择器不抹掉已选内容。
2. **草稿归属。** `importSession.ts::createImport/ImportSessionView` 保持页面级唯一编辑器。原生 `File`、选中顺序、分页、备注、拍摄参数、项目和待提交内容由 `ImportAssets.vue` 持有。快速新增使用同一编辑器里的子视图，保留父表单，避免嵌套 HTML form。切换侧栏仅移动挂载点，真正退出沿用 `discardDraft`。
3. **共享选择。** `ImportForm.vue` 接入 B3 的 `CaptureEquipment.vue`，与 `CatalogEditor.vue` 共用选择逻辑。新组件只负责设备选择、可用成员和快速新增。复用 `../equipment/api.ts` 的分页读取、`../equipment/pages/EquipmentForm.tsx`、`../equipment/pages/OpticalTrainEditor.tsx` 和 `withNewDevice`。原入口 `CatalogOpticalBinding.vue` 不在当前详情编辑链，先复用可用逻辑，不并行挂两份。`importForm.ts` 统一计算需要组合、仅需相机或无需设备，保留 `catalogFromForm/missingOwnership` 的最终校验。
4. **快速新增。** 缺相机时直接新建相机，缺组合时进入新组合，组合内仍可快速新增成员。成功后用返回 ID 选中并刷新选项，取消时回到上一层。组合创建失败保留已成功创建的相机和未保存成员，不再重复创建。已关闭表单的迟到响应不能写入新草稿。
5. **切换与候选。** Light → Flat 保留仍有效的组合和滤镜。转到仅需相机时优先继承原相机，移除不适用的组合字段。用途与设备变化只剔除不再适用的主帧并说明原因。候选请求传入当前用途、设备、滤镜及已填写拍摄参数，沿用取消旧请求、续页去重及每用途一张。只改变拍摄参数不得清掉已选项。候选加载失败且已有选择时，允许重试或明确清空后继续。
6. **表单的第二个消费者。** `F/node_components/importSettings.tsx::SettingsDialog/formFromSettings` 共用导入表单，沿用节点固定的来源、类型和保存方式。只更新设置，不在弹窗提交导入或改变运行语义。取消不改 Widget。节点结果继续走 `import_node_result` 的路径授权和租约。

```text
导入素材 · 100 个文件                         [更换来源]
类型       [子帧组 ▾]       用途 [Light ▾]
设备组合   [深空 A ▾]                      [+ 新增组合]
相机       主相机            滤镜 [R ▾]
拍摄参数   曝光 300s         增益 100
校准主帧   Dark [120s ▾]     曝光时间不同
           Flat [稍后选择 ▾] Bias [稍后选择 ▾]
项目       [暂不加入 ▾]                      [导入]
```

### 6.2 入库前后各自的责任

| 路径 | 调用顺序及调整 |
| --- | --- |
| 浏览器直传 | `ImportAssets.importSelected → previewDirectImport → submit → DirectImportProgress.vue`。保留 `imports/api.ts`、`directTransfer.ts` 和 `/library/direct-imports` 的 preview、start、单项 PUT、状态、取消。首次确认前改动草稿使旧预检失效。已拿到票据时恢复原任务，禁止因一次普通读取失败另建任务 |
| 宿主路径与 Agent | `H/imports.py::ImportCalls.submit → A/imports/service.py::import_catalog → _submit_catalog → _submit_manifest`。保留 `POST /library/catalog-import` 的调用方规则、原操作号、幂等语义和提交前后错误区分。`/assets/import/preview` 与 `/assets/import` 也经过 `planning.preflight` |
| 节点正式结果 | `A/imports/service.py::import_node_result` 使用同一登记和关系检查。已有目录的追加继续按原组归属处理，不通过追加覆盖拍摄信息 |

**接通名称选择。** `A/imports/schemas.py` 的 `ImportCatalog` 使用可带 `master_ids` 的 `SubframeImport`，`AgentImportCatalog` 的组分支却只接受 `SubframeSource`。建议新增 `AgentSubframeImport(SubframeSource)`，只在这个分支声明可选 `master_names` 并更新联合类型。浏览器分支仍收 ID，单文件类型不接收主帧列表。`selected_master_names` 仅用于候选查询，不代表写入意图。名称使用现有规范化与去重。空选择可省略。

在 `A/catalog/planning.py::prepare` 中用 `queries.master_by_name` 同一读事务解析已选名称为 ID，写入 `plan.master_ids`。复用 B1 校验。重复用途、缺失主帧、错误设备在排队前指出目标与原因。预检与提交之间同名对象变更时核对已冻结 ID，提交后绝不按名称重找。`H/imports.py` 和 `A/imports/routes.py` 共用 `AgentCatalogImport`，两条入口均需验证实际请求。

**回执。** `A/imports/intake.py::register_file` 完成登记。`associate_project` 按现有项目引用事务处理，校准主帧以同 ID 的 `image_result` 引用。`A/direct_imports/service.py::_publish` 在整组复制完成时调用 `finish_bindings`，宿主路径导入则在完成阶段调用。项目与绑定的失败各自记录。不得给文件已成功但未绑定的组伪造完整成功。

| 观测结果 | 前端和 Agent 的下一步 |
| --- | --- |
| 预检拒绝 | 定位字段，保留输入。修正后重新预检 |
| 已排队或等待回执 | 展示实际操作号和进度。使用同一 UUID 回查，短号仅展示。无操作号时核对任务列表和素材，不自动重发 |
| 部分文件失败 | 分列已复制、失败、跳过数量和失败项。只按已有能力处理剩余文件，不能推断校准和项目也成功 |
| 文件完成，关联失败 | `binding_error` 由 `RetryCalibrationBinding.vue` 或现有 MCP 绑定工具处理。`project_error` 只补项目引用。两者可同时存在，成功项保持不变 |
| 已完成 | 刷新列表、详情、项目，按组回读子帧数和绑定。历史已精简时仅展示留存的事实 |

核对 `A/{imports,direct_imports}/schemas.py`、`src/astrophoto/storage/operations.py` 与 `DirectImportProgress.vue` 的投影。浏览器任务摘要与作业详情的字段不同，不从缺失的主帧 ID 猜测重试目标。对应 S2、S3、S6、S12、S14。

## 7. B5 · 让 Agent 与界面遵守同一套规则

### 7.1 建议的工具变更

保留 `usage_guide → list_tool_categories → list_category_tools → call_tool`。下表均为 `call_tool` 的业务名。新增两项需要批准，现有库工具不另起一组。

| 工具 | 实施位置和调用 |
| --- | --- |
| 新增 `equipment_update` | `M/tools/equipment.py` 声明，`M/operations/equipment/records.py` 组装补丁，`H/equipment.py::EquipmentCalls.update` 解析 `UpdateDeviceByName` 并进入 B2 |
| 新增 `equipment_group_update` | 同一声明文件，`M/operations/equipment/groups.py` 复用 `member_fields`，把 `camera` 映射成 `camera_name` 等。按名称定位、解析成员和更新在同一事务内。需另存时返回原因和建议新建操作，不替用户自动创建 |
| `library_update` | `M/tools/library/assets.py` 增加可选确认字段。`M/operations/library/assets.py` 仅对可能影响关系的补丁调用 `H/library.py::LibraryCalls.preview_update`。无解除项在同一次工具调用中直接交给 `update_asset`。有影响先返回预检，确认后按原目标提交 |
| `library_import` | `M/tools/library/imports.py`、`M/tools/schemas/library.py`、`M/operations/library/imports.py` 增加子帧组可选主帧名称，传给 B4。更正漏组合的 Light 示例，说明仅需相机的用途和项目可省略 |
| `library_import_status`、`library_get` | 同步 `M/api/library/{models,views}.py` 与操作层。区分文件数、关联失败、项目引用、原任务未知、已绑定列表。只公开必要字段，不返回私有令牌或整份内部快照 |
| 两个候选、单组绑定、解绑与批量工具 | `M/tools/library/calibration.py`、`M/operations/library/calibration.py`、`H/library.py`。同步空原因、替换前主帧和逐项结果，保留 `continue_with`、原操作范围及确认协议。实际绑定不调用自身 HTTP |

`M/tools/schemas/equipment.py` 复用 `TechnicalFields`。区分未提供、显式清空及有效数值 0，使用 `UNSET`、`model_dump(exclude_unset=True)` 和 `M/protocol/payloads.py::patch`。`M/operations/library/payloads.py::equipment_fields` 需要明确清空语义。Light 不能清空必需组合，Dark 单独保留合法相机才可解除组合。错误指出需补哪个字段。

`M/operations/equipment/__init__.py` 补 `update` 动作和未确认结果，`save_as_required` 应映射为明确另存建议，不能只给出 `VERSION_CONFLICT`。`M/api/equipment/views.py` 保留面向用户的字段名。`H/__init__.py::_invoke` 继续在线程内持租约、按输出模型裁剪响应，声明新增字段后再让工具读取。`WriteUnconfirmed` 或提交后回执损坏时提示按原名、新名查证，不再次写入。

### 7.2 端到端样例

以下示例名称仅用于说明。假设已登记设备与可用的 Dark A、Flat A。项目允许稍后再加。

```json
{"name":"equipment_update","arguments":{"name":"相机 1","technical_fields":{"pixel_size_um":3.76}}}
```

```json
{"name":"library_import","arguments":{"asset_type":"subframe_collection","name":"M31 Light","frame_type":"light","source_paths":["D:/Astro/M31/Light"],"equipment":{"equipment_group":"深空 A","filter_name":"R"},"capture":{"exposure_seconds":300,"gain":100},"master_names":["Dark A","Flat A"],"project_name":"M31"}}
```

收到任务后轮询 `library_import_status(task=完整UUID)`。用 `library_get` 查看已绑定主帧，`library_find_calibration` 只看其余候选。纠正为同相机的组合 B 时，示例调用和返回如下。

```json
{"name":"library_update","arguments":{"name":"M31 Light","equipment":{"equipment_group":"深空 B","filter_name":"R"}}}
```

```json
{"status":"preview","keep":["Dark A"],"detach":[{"name":"Flat A","reason":"equipment_group_changed"}],"confirmation":"<句柄>"}
```

模型展示影响并等待明确确认，再按原参数附加 `confirmation` 与 `confirmed=true`。`M/protocol/confirmations.py::preview/confirm` 保存用户可见操作、原始目标 ID、改动及后端令牌，沿用现有会话期限。改参数、换目标、过期或关联变化均重新预检。提交后按新名称读回。撤销预检不产生写入。

### 7.3 刷新、诊断与交付

1. `src/astrophoto/database/manager.py` 当前 `LIBRARY_TABLES` 未含 `equipment/optical_trains`。建议扩展现有提交后通知，复用 `src/astrophoto/host/events.py` 和 `F/host/libraryChanges.ts`。设备页、组合选择器和已开详情按需订阅。当前宿主发空负载。若需区分设备变化，建议在同一事件加变更范围，`subscribeLibraryChanges` 订阅方按需合并刷新，避免来源节点无条件重取图片，也避免本地保存触发重复查询。编辑期间仅更新可选项或标记待刷新，不覆盖草稿。存储未就绪不发请求，不改变开库和侧栏生命周期。
2. 表单使用宿主 `Button/Input/Textarea`、`ComfySingleSelect/ComfyMultiSelect`、项目 `confirmAction`。沿用 `.ap-*` 作用域、关联 label、键盘顺序和焦点回退。宽度低于 288px 时标签在上。同步 `F/i18n/locales/{zh,en}/{assets,sidebar}.json` 及实际错误词条。冲突、拒绝、部分成功、回执不明要有不同文案。
3. `E/http_errors.py` 处理字段错误。`M/api/errors.py::safe_fields` 当前读取 `details.fields`，目录层常用 `field/reason`。在 `M/api/library/errors.py` 显式映射允许的字段与原因，保留阶段和可用关联号。优先复用已登记错误码。新增码需同步 `src/astrophoto/core/error_catalog.py`、HTTP 状态、双语和日志白名单。日志复用 `change_log.py` 与 `system/log_events.py`，不记确认凭据、完整路径和备注正文。
4. 更新 `docs/modules/{equipment,assets,mcp,frontend}.md`、`docs/architecture.md`、`docs/README.md`、`docs/api/README.md`、`docs/api/{http,mcp}/{contracts,examples}.md` 和 `M/skills/astrophoto-management/SKILL.md`。核实 `AGENTS.md` 中既有直连授权和历史工具数。保持主帧用途调整与素材类别转换的区别，移除已经核实的陈旧描述。用下方命令重新生成清单，禁手改。
5. 现场盘点为 HTTP 128 条（含 Siril 15）、观察器五组 68 条、MCP 业务工具 59 个。`docs/api/README.md` 写的 HTTP 127 与快照有偏差。若仅新增本案的两条 PATCH、一条预检路由和两个工具，预期分别为 131、71、61。并行 Workflow 变动先重算基线，再按新增名称与方法逐项核对。

```powershell
uv run --frozen python -m scripts.api_inventory --output docs/api/inventory.json
uv run --frozen python scripts/render_api_reference.py --output .artifact/api-reference
```

### 7.4 交付检查

- B1–B4 覆盖 S1–S6、S8–S15。R5/S7 先建立测量基线，定位 `A/catalog/queries.py::listing_rows/list_resources` 的全量读取、`F/features/assets/api.ts::allCatalogRows` 及设备下拉逐页加载的成本。根据实测决定是否调整查询或加载方式，不在数据不足时重写分页。
- B5 对照 HTTP、界面和 MCP 逐项核实同一对象的编辑、预检、错误原因及回查。若展示截断，必须给出继续查看办法。新工具文案保留完整例子并比较分类页响应大小。
- 完成业务代码后，在 Feature 记录实际路径、接口和偏差、未验证项与待更新的旧断言。按测试计划逐项完成闭环。此计划不触发提交、推送或归档。

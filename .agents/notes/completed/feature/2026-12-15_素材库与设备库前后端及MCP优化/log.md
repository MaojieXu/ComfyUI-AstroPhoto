# 素材库与设备库前后端及 MCP 优化

## 当前状态

**2026-12-15 已完成归档。** 用户确认按已交付范围收尾。保留[验收证据](evidence/acceptance.md)与未验项目，未补签真实界面。

### 归档前记录

- 业务实现和测试补齐已落盘。最终全量（启用跨盘）1931 通过、56 跳过，前端 486 通过。独立审查 3 项全部修复并复核关闭。实机进程尚未加载最终修复，真实界面待用户确认。见[实施与回归记录](evidence/acceptance.md)。
- 2026-12-15 已检索四个状态目录，暂缓区无待恢复记录。已抽查当前工作树的界面入口、路由、业务服务和工具声明。Git 基线为 `main` 的 `b49af41105197de7e90008df64eacd7892d41a5b`，工作树另有 Workflow 相关改动。
- 已完成首轮产品审核。已查前端与后端源码、在线 MCP 的工具和库内数据，并在隔离临时库验证绑定、替换、解绑及用途修改。未改业务代码，未改用户库，未操作真实界面。
- Q1–Q4 产品方向均已确认。已完成[业务代码实施计划](plan-01-business.md)和[测试代码与验收计划](plan-02-tests.md)，用户已同意按两份计划实施。

## 需求背景

### 用户希望达到的效果

用户希望登记错误能直接纠正，避免因为参数填错而删除设备、重新复制整批素材、再建关联。用户原先设想的顺序如下，设备 pair 在现有产品中称为设备组合。

```text
登记设备 → 组成设备组合 → 选择素材 → 素材类型 → 必选设备组合
         → Light 绑定校准场 → 填写拍摄参数 → 项目归属
```

用户进一步指出 Flat 也有校准需求，并希望更正已入库素材的设备归属。上图保留最初构想，当前决定见 Q1–Q4。

### 当前需要核实的问题

立项时整理的历史差异如下。当前产品审核及可复现行为见「首轮产品审核」。

| 线索 | 已核实的现状 | 仍需核对 |
| --- | --- | --- |
| 设备及组合编辑 | 提交 `28f7c231` 同时移除了两个详情页的编辑回调和相应 HTTP 更新路由。前端 `src/frontend/src/features/equipment/api.ts` 仍保留 `saveEquipment` 的更新分支及 `saveTrainDraft` | 旧设计有意取消编辑。按新需求重新定义可改范围，再决定哪些分支能复用 |
| 主帧与图像结果互转 | [素材模块](../../../../../docs/modules/assets.md)正文要求角色固定，末尾仍称可以互转。`src/astrophoto/assets/library/service.py` 的 `update_asset` 已限制角色变更 | 分别核对文件属性、分类更新和按名称更新入口，确认实际覆盖范围再订正文档 |
| 旧验收记录 | [前后端总体验收](../../../completed/research/2026-12-09_前后端总体验收/log.md)归档时部分场景没有完整证据。随后设备编辑、相机预设及候选筛选规则已有变化 | 逐项核对后续实现和验证，避免把过期的验收步骤当作当前需求 |

### 典型业务场景

用户有两台相同型号的相机 A、B。A 配合主镜和 R 滤镜组成「深空 A」。用户用它拍摄 100 张 M31 亮场，另有同相机的暗场、同组合的平场和另一套设备的主帧。用户在界面登记器材，Agent 导入亮场，用户回到素材库查看拍摄信息并选取主帧。之后即使相机退役，也需要能解释这批数据当时如何拍摄、为何匹配这些主帧。

## 当前需求

1. **R1 已确认**　素材库的前端、后端及 MCP 纳入同一轮优化。
2. **R2 已确认**　设备库的前端、后端及 MCP 纳入同一轮优化。
3. **R3 建议**　用设备归属、拍摄快照和校准关系贯通两库。比较各入口的业务结果，允许交互步骤和返回字段按使用者需要有所差异。
4. **R4 建议**　检查操作失败、部分完成、回执丢失和删除影响时，用户与 Agent 能否判断已发生的变化和下一步操作。
5. **R5 建议**　对大批量导入、长列表搜索、翻页和刷新先测量耗时、请求次数及结果完整性，再确定性能目标。
6. **R6 已确认（Q2）**　允许编辑设备档案和素材参数。未使用的设备组合可直接修改成员，已使用组合更换核心光学成员时另存为新组合，保留旧组合及历史素材。
7. **R7 已确认（Q3）**　允许纠正素材绑定的相机、设备组合和滤镜。保留仍适用的校准关系，列出不再适用的关系及原因，经用户确认后解除。
8. **R8 用户要求审核**　核对 Light、Flat 在界面及 MCP 的主帧查找、绑定、更换与解绑能力，明确如何适配新编辑能力。
9. **R9 已确认（Q4）**　在用途适用的前提下，校准主帧只按设备身份限制绑定。其余拍摄参数不同或未填写，仍允许用户选择和绑定。
10. **R10 已确认（Q1）**　允许先选素材，再按用途补齐设备。导入页可快速新增设备和组合，校准主帧及项目归属可在入库后补充。

## 方案与决策

### 现行架构和代码入口

以下为实施前基线。最新接口和变更见本节末及回归记录。

```mermaid
flowchart LR
    UI[侧栏与导入表单] --> HTTP[公开 HTTP 路由]
    Agent[Agent] --> Tools[MCP 分类发现与工具调用]
    Tools --> Host[HostServices]
    HTTP --> E[设备与组合]
    HTTP --> I[导入与任务]
    HTTP --> A[素材目录与校准]
    Host --> E
    Host --> I
    Host --> A
    I --> A
    A -->|登记时读取设备身份和快照| E
    E --> DB[(assets.db)]
    A --> DB
    I --> Files[工作区受管副本]
```

| 范围 | 前端 | 后端 | MCP |
| --- | --- | --- | --- |
| 设备库 | `src/frontend/src/features/equipment/`，设备登记、组合成员选择、详情和删除影响 | `src/astrophoto/equipment/`，设备与组合名称、角色、当前引用和历史快照 | `src/astrophoto/mcp/tools/equipment.py`，单设备及组合共 10 个工具，经 `HostServices.equipment` |
| 素材库 | `src/frontend/src/features/assets/`，导入、列表、详情、校准及项目引用 | `src/astrophoto/assets/` 和 `src/astrophoto/storage/`，目录、导入任务、文件、校准关系和删除 | `src/astrophoto/mcp/tools/library/`，16 个工具，经 `HostServices.library`、`HostServices.imports` |
| 与项目的交界 | 通过项目树查看和移除引用 | `src/astrophoto/assets/projects/`，维护逻辑树和引用 | `src/astrophoto/mcp/tools/projects.py` 经 `HostServices.projects`。项目管理整体是否纳入待确定 |

前端经 HTTP 访问宿主，现有 MCP 工具经 [HostServices](../../../../../src/astrophoto/host/services/__init__.py) 直连公开业务服务。工具数量是本次盘点基线。新工具、权限和接口调整需单独确定。

### 建议沿一条真实操作链核查

1. **登记设备。** 从设备页及组合内快速新增入口分别登记相机。检查自定义名称、重复型号、同名冲突和组合成员类型。用 `equipment_get`、`equipment_group_get` 回读同一对象。
2. **导入素材。** 浏览器选择本地文件，Agent 提交宿主可读路径。分别检查子帧组、视频、主帧、图像结果的必填项、复制结果和失败信息。用不同的素材名区分两次验证。
3. **核对结果。** 按操作号查任务，再按素材名查详情和子帧。检查界面刷新、搜索和翻页后显示的组、文件数、拍摄参数及设备归属。
4. **校准与引用。** 比较导入前、素材详情和 Agent 的候选。核对同类型主帧替换、解绑以及项目引用的实际影响。
5. **删除与回查。** 对比设备删除、从项目移除引用和删除库内素材三个操作。分别核对当前关联、历史快照、库内副本和外部原件。

### 现有 MCP 调用示例

下面是 `call_tool` 的示例参数，未实际提交。假设「深空 A」包含相机和 R 滤镜，目录为宿主可读测试目录。

```json
{
  "name": "library_import",
  "arguments": {
    "asset_type": "subframe_collection",
    "name": "M31 Light A",
    "frame_type": "light",
    "source_paths": ["D:/Astro/M31/Light"],
    "equipment": {"equipment_group": "深空 A", "filter_name": "R"},
    "capture": {"exposure_seconds": 120, "gain": 100}
  }
}
```

[`import_asset`](../../../../../src/astrophoto/mcp/operations/library/imports.py) 提交成功返回 `status=queued`、`task`、`operation_id` 和展示用的 `task_number`。排队只说明任务已登记。后续用完整的 `task` 查询。

```json
{"name":"library_import_status","arguments":{"task":"3f153604-0c7c-4808-b9ca-aba91defd44a"}}
```

上面的 UUID 仅示意。收到未确认结果时优先查询原任务，未取得操作号时核对任务列表和库内素材，避免重复提交。

### 现行约束与相邻工作

- [设备规则](../../../../../docs/modules/equipment.md)区分设备名称和产品型号。已删除名称仍被占用，已删除设备不能用于新绑定。核对已有素材时须区分当前引用和拍摄时的快照。
- [设备登记调整记录](../../../completed/research/2026-12-09_前后端总体验收/设备登记界面调整计划.md)与[校准候选筛选记录](../../../completed/research/2026-12-09_前后端总体验收/校准主帧候选筛选计划.md)可提供历史场景。早期相机预设、设备编辑和规格折叠方案不自动恢复。
- [Workflow 与声明式节点架构重构](../../refactor/2026-12-12_Workflow与声明式节点架构重构/log.md)已另行归档。此处建议只核对素材选择、入库回执和列表变更等交界行为，避免重复改动画布与预览。

### 首轮产品审核

**现状。** 先区分素材的存放形式和拍摄用途。Flat 子帧组可以关联校准主帧。由平场生成的 Master Flat 是供 Light 选择的一张主帧。两者不能互相代替。登记关联本身不会运行校准算法，也不会把素材自动标为已校准。

| 素材 | 现行导入条件 | 可绑定的校准主帧 |
| --- | --- | --- |
| Light 子帧组 | 含相机的设备组合 | Dark、Bias、Flat |
| Flat 子帧组 | 含相机的设备组合 | Bias、Dark Flat |
| Dark 或 Dark Flat 子帧组 | 相机即可 | Bias |
| Bias 子帧组 | 相机即可 | 无 |
| 主帧 | 按用途要求同上，Light 主帧不作为校准候选 | 主帧自身没有子帧组的绑定入口 |
| 视频、图像结果 | 可不选设备 | 无 |

校准主帧和项目可留空，项目持有引用，素材可以出现在多个项目。参见[导入归属](../../../../../src/astrophoto/assets/catalog/planning.py)、[校准规则](../../../../../src/astrophoto/assets/catalog/rules.py)、[表单提交](../../../../../src/frontend/src/features/assets/importForm.ts)和[详情校准组件](../../../../../src/frontend/src/features/assets/CatalogCalibration.vue)。

**按影响排序。** P1 表示可能形成错误关系或无提示地失去关联，P2 表示操作受阻或难以理解。这里是产品审核建议，未确定开发顺序或发生频率。

| 编号 | 可观察行为和证据 | 用户影响与建议 |
| --- | --- | --- |
| P1-01 | [候选查询](../../../../../src/astrophoto/assets/catalog/queries.py)调用 `calibration_candidate`。按名称提交经 `assign_masters → comparisons → comparison`，检查用途和比较字段，未统一执行设备准入条件。隔离库替换为其他相机的 Dark、其他组合的 Flat 均成功 | Agent 直接提供名称能绑定界面候选中看不到的主帧。预检、提交、导入和批量路径应与候选共用同一适用规则。曝光、增益、温度差异继续单独展示 |
| P1-02 | [修改用途](../../../../../src/astrophoto/assets/catalog/service.py)调用[关系写入](../../../../../src/astrophoto/assets/catalog/writes.py)。Light 改 Flat 后 Dark、Flat 解绑，Bias 保留。共用 Bias 主帧改 Dark 后两个组均失去该 Bias。MCP 回执只列出字段变更 | 修改一张主帧会影响其他组。保存前按组列出保留、解除及原因，允许取消，保存后回读实际影响 |
| P2-01 | 设备和组合无更新入口。素材可改名称、备注、适用的拍摄参数、用途和滤镜等，但子帧组与主帧的相机、组合受限。只登记相机的 Dark 即使同时补传组合，也不能改成 Light | 参数录错可局部修正，归属录错却难以修正。应允许一次提交最终用途和完整设备归属 |
| P2-02 | [前端导入](../../../../../src/frontend/src/features/assets/ImportForm.vue)可带 `master_ids`。[MCP 导入](../../../../../src/astrophoto/mcp/tools/library/imports.py)没有主帧参数，Light 示例还漏了设备组合。照示例省略组合在隔离库被拒 | 补齐按用途区分的示例，允许 Agent 导入时可选主帧，保留导入后单独绑定 |
| P2-03 | `library_update` 写着 `equipment=null` 可清空，但改 Light 的组合或清空设备实际返回 `INVALID_REQUEST`。只给用途、不提供设备的导入前查询返回空。已绑定主帧也会被候选查询排除 | Agent 难以区分缺少输入、没有匹配、全部已绑和操作不允许。返回具体字段、原因、可选操作，已绑定和可新增分开显示 |
| P2-04 | 前端切换用途清空组合、相机和已选主帧。[详情编辑](../../../../../src/frontend/src/features/assets/CatalogEditor.vue)只展示原组合。只填相机的主帧在[详情](../../../../../src/frontend/src/features/assets/CatalogDetails.vue)的相机展示分支受 `groupId` 限制 | 切换后应保留仍适用的选择，提示失效项。只登记相机时也应看得到拍摄相机。以上为静态检查，未做界面复现 |

### Q1 按用途登记设备（R10，用户已确认，已实施）

```text
选择文件或目录 → 选择素材类型及拍摄用途
  ├─ Light、Flat                    → 选择含相机的设备组合
  ├─ Dark、Bias、Dark Flat          → 选择相机即可
  └─ 视频、图像结果                 → 可跳过设备选择
填写拍摄参数 → 可选校准主帧和项目 → 提交导入 → 可在详情中补充关联
```

子帧组和主帧按上述用途选择设备，只有适用的子帧组显示校准绑定。缺少设备或组合时，在导入页快速新增后继续填写，保留已选文件和表单。提交时仍须满足设备要求，避免用户反复切换页面，也让入库后的校准筛选有明确依据。

### Q4 校准主帧匹配（R9，用户已确认，已实施）

沿用上表的主帧用途范围。按拍摄时记录的设备身份判断，同型号的两台相机仍是不同设备。

| 校准主帧 | 必须匹配 | 允许用户选择的示例 |
| --- | --- | --- |
| Dark、Bias、Dark Flat | 同一台相机 | 300 秒 Light 可以选择同相机的 120 秒 Dark，即使温度、增益不同 |
| Flat | 同一设备组合 | R 滤镜的 Light 可以选择同组合的 G 滤镜 Flat |

前端和 MCP 在导入、查询候选、预检、单项或批量绑定及替换时沿用同一规则。设备不匹配时不列为候选，直接按名称或 ID 提交也应拒绝并说明原因。P1-01 记录的现行提交路径仍需修复。

曝光、增益、ISO、偏置、温度、Binning、读出模式、滤镜等只提供比较信息。参数不同或未知时不隐藏候选、不阻止提交，也不据此自动解绑。是否使用该主帧由用户判断。此决定只涉及校准关系，不改变素材自身的录入规则。

### Q2 组合变化与 Q3 素材归属（R6、R7，用户已确认，已实施）

| 操作 | 目标行为 | 影响范围 |
| --- | --- | --- |
| 改设备名、产品型号、技术参数、备注 | 直接保存，保留同一设备 ID。换成另一台实物时登记新设备 | 当前档案和今后的登记使用新信息。旧素材仍展示拍摄快照，可另示设备现名 |
| 改组合名、备注，或调整未使用组合的成员 | 直接保存 | 不改已有素材 |
| 更换已使用组合的相机、主镜或光学附件 | 带入现有成员另存为新组合，旧组合可继续使用 | 平场按组合 ID 匹配。新组合使用独立 ID，避免新光路误用旧平场。原素材不随另存操作改绑 |
| 更正素材名称、备注、曝光、增益、温度等 | 直接改登记信息，更新相关参数比较。涉及已绑定主帧的差异应可见 | 不重写 FITS 内容，不重跑处理。名称变更沿用受管目录改名流程 |
| 更正某组或主帧的设备、滤镜、用途 | 在素材详情修改，提交前按最终状态核对，只有影响既有关系时才要求确认 | 更新目标快照，不改设备档案和其他素材的拍摄快照。若目标是共享主帧，必须反查引用它的所有组 |
| 调整项目 | 随时增删项目引用，导入时可选 | 不复制或删除素材，不改变设备和校准关系 |

设备档案变更不批量覆盖历史。录错设备时，用户在目标素材上单独纠正，无需删除重导或重新选择全部主帧。改绑保留素材 ID、成员文件和项目引用，原始文件不动。前端和 MCP 都依据同一规则列出影响。

```mermaid
flowchart TD
    A[修改当前素材] --> B[按最终用途检查设备和滤镜]
    B -->|必填项缺失| C[保留草稿并定位字段]
    B -->|有效| D[核对已有绑定及引用这张主帧的组]
    D -->|无关系损失| E[保存并回读]
    D -->|有关系损失| F[列出保留与待解除项]
    F -->|取消| G[原数据保持不变]
    F -->|确认且影响未变| E
    F -->|影响变化| D
```

示例草图。用户误选光路，切换到另一套使用同一相机的组合，R 滤镜仍可用。

```text
┌ M31 Light A · 更正拍摄信息 ───────────────────┐
│ 设备组合   深空 A   →   深空 B                │
│ 相机       相机 1（未变）  滤镜 R（保留）      │
│ 保留       Dark 120s、Bias 100                │
│ 解除       Flat R A（组合不符）               │
│ 新平场     [ 暂不绑定 ▾ ]                     │
│ 原文件、100 张子帧和项目引用不变              │
│                     [取消] [保存并解除 1 项]  │
└───────────────────────────────────────────────┘
```

如果连相机也换了，重新检查 Dark 和 Bias。如果只改曝光，保留同相机的 Dark 并显示曝光差异。若新组合没有原滤镜，明确要求重新选择或设为未知。新主帧不自动代选。

### MCP 操作与适配（R8）

**现有路径。** 在 `library` 分类发现工具后，用 `call_tool` 调用。导入前可用 `library_find_import_calibration` 查候选，导入后等原任务完成。下列示例针对已登记的 Flat 子帧组，末两步仅在用户同意且取得真实预检结果后执行提交并核实。

```text
library_get(name="Flats") → calibration_masters 为已有绑定
library_find_calibration(collection_name="Flats") → 未绑定的 Bias、Dark Flat 候选
library_bind_calibration(collection_name="Flats", master_names=["Bias","DF"])
  → status="preview"，检查差异与 previous_master_name，取得 confirmation
library_bind_calibration(collection_name="Flats", master_names=["Bias","DF"],
                         confirmation=<上一步返回值>, confirmed=true)
  → status="submitted"
library_get(name="Flats") → 核对 calibration_masters
```

同类型新绑定替换旧主帧。单项解除用 `library_unbind_calibration`，一个主帧对多个组用 `library_batch_calibration`，都先预检再确认。批量回执须逐组核对。[现行工具](../../../../../src/astrophoto/mcp/tools/library/calibration.py)与[确认流程](../../../../../src/astrophoto/mcp/operations/library/calibration.py)。

**已接通的接口。** 沿用现有分类。新增两个更新工具经宿主公开业务服务调用。以下为业务参数示意。

```text
equipment_update(name="相机 1", new_name="主相机", notes="固定在主镜")
equipment_group_update(name="深空 A", notes="冬季配置")
library_import(..., frame_type="flat", equipment={"equipment_group":"深空 A"},
               master_names=["Bias","DF"])
library_update(name="M31 Light A", equipment={"equipment_group":"深空 B","filter_name":"R"})
```

普通修改只提交变化字段。涉及解除或替换时，`library_update` 第一次只回传影响，确认后提交同一变更。复用现有校准预检与确认方式。示例返回如下。

```json
{
  "status": "preview",
  "name": "M31 Light A",
  "keep": [{"collection":"M31 Light A","name":"Dark 120s"},{"collection":"M31 Light A","name":"Bias 100"}],
  "detach": [{"collection":"M31 Light A","name": "Flat R A", "reason": "equipment_group_changed"}],
  "confirmation": "<本次预检返回值>"
}
```

确认后在同一次业务提交中保存改动和关联变化。导入回执分别报告文件入库、校准绑定、项目引用。若文件已入库而绑定失败，只重试绑定。候选为空时返回缺少的条件或排除原因，避免反复查询或绕开候选直接提交。

### 待确定事项

用户已同意两份计划。新增 `equipment_update`、`equipment_group_update` 直连。组合按当前拍摄引用判定，全部解除后可原位更新。共享主帧改变用途时列出全部旧关系，确认后解除，不自动占用新槽位。项目树独立管理界面、节点选择器、跨素材类别转换及性能目标未在本轮定案。

### 开发与测试顺序

业务按统一校准规则 → 设备编辑与组合另存 → 素材归属纠错与影响确认 → 导入页快速新增和主帧选择 → MCP 与接口契约依次实施。进入 Feature 闭环后再适配旧断言、构造隔离样本、编写领域与跨入口用例，最后完成全量回归、宿主验收及独立审查。测试计划逐项对应下表 S1–S15。

## 验收场景

以下为验收标准。自动化证据和实机边界按编号见[实施与回归记录](evidence/acceptance.md)。

| 编号 | 前置条件与操作 | 可观察的预期结果 |
| --- | --- | --- |
| S1 · R2 | 登记两台同型号不同名的相机，再尝试同名登记。页面与 MCP 分别查询 | 两台相机可区分，重名失败能定位名称字段，未新增重复对象 |
| S2 · R1、R2、R3 | 用缺相机的组合导入亮场，再换用完整组合。分别从界面和 Agent 尝试 | 缺相机时说明具体原因，完整组合可提交。完成后组成员、拍摄参数、设备和滤镜与输入相符 |
| S3 · R1、R4 | 分别导入四类素材，另在受控环境模拟任务回执中断与部分文件失败 | 能定位成功项、失败原因及原任务。回查不会再次入库，外部原件保持不变 |
| S4 · R1、R3 | 准备同相机不同组合的暗场和平场，在导入界面、详情与 MCP 查候选并替换同类主帧 | 亮场找平场按组合筛选，找暗场按相机筛选。更换前能识别旧绑定，更换后各入口回读一致 |
| S5 · R2、R3、R4 | 在隔离库用已绑定素材的测试设备执行影响查询及确认删除 | 新绑定不再列出该设备，已删除名称仍不可复用。旧素材快照及依据快照匹配的候选可回查 |
| S6 · R1、R4 | 同一素材加入两个项目。从一处移除引用，再查看删除素材的影响 | 另一引用和库内文件仍存在。删除影响能辨认剩余引用，预检本身不删除文件 |
| S7 · R1、R2、R5 | 准备跨多页的设备和素材，固定数据集与排序，执行搜索、翻页及导入后刷新 | 无漏项、重复或错误选中。记录数据量、耗时及请求数，尚无性能通过阈值 |
| S8 · R6、R7 | 修改相机规格，再单独纠正一个组的归属 | 旧素材不随设备参数变化。只有被纠正的组更新快照，其他组和项目引用不变 |
| S9 · R7、R8、R9 | Light 已绑定 Dark、Bias、Flat。分别尝试同相机换组合、跨相机换组合、只改增益 | 同相机换组合保留 Dark、Bias，提示解除原 Flat。跨相机换组合提示解除三项。只改增益保留全部绑定。取消不改变归属与绑定，确认后界面与 Agent 回读一致 |
| S10 · R6、R8 | 修改两个组共用的 Bias 主帧用途 | 保存前列出受影响的两个组，取消不丢关系，提交后可核对实际解除项 |
| S11 · R8、R9 | 分别用 Light 和 Flat 子帧组查询、绑定、替换、解绑。按名称和 ID 直接提交另一台相机的 Dark、同相机不同组合的 Flat | 设备不匹配的主帧不列为候选，直接提交与批量提交中对应项均拒绝，保留原绑定并说明原因 |
| S12 · R8 | Agent 导入时同时选择主帧和项目，分别模拟绑定或引用失败 | 各步骤结果清晰，只补做失败部分，不重复导入文件 |
| S13 · R9 | 前端与 MCP 分别选择同相机不同曝光的 Dark、同组合不同滤镜的 Flat、同相机温度未知的 Dark Flat，使用各自适用的子帧组 | 候选可见，差异或缺失值可辨认，绑定和替换均能成功。回读确认用户选定的主帧 |
| S14 · R10 | 空设备库中先选 Light 文件，在导入页新增相机和组合，不选主帧及项目。另用相机单独导入 Dark | 原文件选择和已填信息保留。归属齐全即可提交，Light 入库后可补选主帧、加入项目，Dark 不强制建组合 |
| S15 · R6、R9 | 分别更换未使用和已有素材引用的组合主镜 | 未使用组合可原位保存。已使用组合另存获得新 ID，旧组合、旧素材和旧绑定不变。新组合的 Light 不匹配旧组合的 Flat |

### 2026-12-15 产品审核证据

- **当前在线 MCP，只读。** `sequence` 为 100 张 Light，`calibration_state=calibrated`，`calibration_masters=[]`。库中三张主帧用途均为 Light。该组候选和相同设备组合的 Flat 导入前候选均为 0。该现象不能说明绑定工具缺失。
- **隔离临时库。** 复用 `tests/integration/test_photography_library.py` 的 `library_host` 与 `bound_server`，经 FastMCP 客户端、`call_tool`、真实领域服务和临时 SQLite，以合成 8×8 FITS 构造两台相机、三个组合和多种用途。导入前查询和已有组查询均返回 Light 的三类及 Flat 的两类候选。预检、提交、回读、同类替换、单项解绑和跨组 Bias 批量解绑再绑定成功。Flat 绑定普通 Dark 被拒。所有候选均已绑定后查询返回 0，详情仍有绑定。
- **反例。** 隔离库复现 P1-01、P1-02。修改增益成功，更换或清空亮场组合被拒。只登记相机的 Dark 改 Light 并同时提供设备组合被拒。缺组合导入 Light 被拒，缺设备的导入前候选查询只返回空列表。
- **边界。** 临时探查脚本和库已清理。未向用户库写入，未实测浏览器、真实外部客户端写入或图像校准计算。上述结果不代表全量回归。

## 影响文件

- 2026-12-15｜新增｜`.agents/features/active/feature/2026-12-15_素材库与设备库前后端及MCP优化/log.md`｜记录立项目标、现行链路、差异线索和验收草案。
- 2026-12-15｜修改｜`.agents/features/active/feature/2026-12-15_素材库与设备库前后端及MCP优化/log.md`｜补充编辑与重新绑定的产品审核、MCP 实测、方案和待决策项。
- 2026-12-15｜修改｜`.agents/features/active/feature/2026-12-15_素材库与设备库前后端及MCP优化/log.md`｜记录 Q4 决定、R9 及对应验收场景。
- 2026-12-15｜修改｜`.agents/features/active/feature/2026-12-15_素材库与设备库前后端及MCP优化/log.md`｜确认 Q1–Q3，更新导入、组合另存、素材改绑和验收场景。

- 2026-12-15｜新增｜`.agents/features/active/feature/2026-12-15_素材库与设备库前后端及MCP优化/plan-01-business.md`｜业务调用链、文件、接口、界面与变更顺序。
- 2026-12-15｜新增｜`.agents/features/active/feature/2026-12-15_素材库与设备库前后端及MCP优化/plan-02-tests.md`｜旧断言承接、样本、测试实现与验收矩阵。
- 2026-12-15｜修改｜`.agents/features/active/feature/2026-12-15_素材库与设备库前后端及MCP优化/log.md`｜关联两份计划，更新进展和待确定事项。

- 2026-12-15｜设备编辑、版本与引用｜`src/astrophoto/equipment/devices/routes.py`、`src/astrophoto/equipment/devices/schemas.py`、`src/astrophoto/equipment/devices/service.py`、`src/astrophoto/equipment/devices/writes.py`、`src/astrophoto/equipment/trains/queries.py`、`src/astrophoto/equipment/trains/routes.py`、`src/astrophoto/equipment/trains/schemas.py`、`src/astrophoto/equipment/trains/service.py`、`src/astrophoto/equipment/trains/writes.py`。
- 2026-12-15｜目录影响、校准与导入｜`src/astrophoto/assets/catalog/planning.py`、`src/astrophoto/assets/catalog/queries.py`、`src/astrophoto/assets/catalog/routes.py`、`src/astrophoto/assets/catalog/rules.py`、`src/astrophoto/assets/catalog/schemas.py`、`src/astrophoto/assets/catalog/service.py`、`src/astrophoto/assets/catalog/writes.py`、`src/astrophoto/assets/direct_imports/service.py`、`src/astrophoto/assets/imports/schemas.py`、`src/astrophoto/assets/imports/service.py`、`src/astrophoto/assets/library/named.py`、新增 `src/astrophoto/assets/catalog/edits.py`。
- 2026-12-15｜宿主服务、事件及 MCP｜`src/astrophoto/database/manager.py`、`src/astrophoto/host/events.py`、`src/astrophoto/host/services/equipment.py`、`src/astrophoto/host/services/library.py`、`src/astrophoto/mcp/api/equipment/views.py`、`src/astrophoto/mcp/api/library/errors.py`、`src/astrophoto/mcp/operations/equipment/__init__.py`、`src/astrophoto/mcp/operations/library/assets.py`、`src/astrophoto/mcp/operations/library/imports.py`、`src/astrophoto/mcp/skills/astrophoto-management/SKILL.md`、`src/astrophoto/mcp/tools/equipment.py`、`src/astrophoto/mcp/tools/library/assets.py`、`src/astrophoto/mcp/tools/library/imports.py`、`src/astrophoto/mcp/tools/schemas/library.py`。
- 2026-12-15｜界面、组件及双语｜`src/frontend/src/features/assets/CatalogDetails.vue`、`src/frontend/src/features/assets/CatalogEditor.vue`、`src/frontend/src/features/assets/ImportAssets.vue`、`src/frontend/src/features/assets/ImportForm.vue`、`src/frontend/src/features/equipment/api.ts`、`src/frontend/src/features/equipment/pages/EquipmentDetails.tsx`、`src/frontend/src/features/equipment/pages/EquipmentPage.tsx`、`src/frontend/src/features/equipment/pages/OpticalTrainDetails.tsx`、`src/frontend/src/features/equipment/pages/OpticalTrainEditor.tsx`、`src/frontend/src/host/libraryChanges.ts`、`src/frontend/src/i18n/locales/en/assets.json`、`src/frontend/src/i18n/locales/en/sidebar.json`、`src/frontend/src/i18n/locales/zh/assets.json`、`src/frontend/src/i18n/locales/zh/sidebar.json`、新增 `src/frontend/src/features/assets/CalibrationPicker.vue`、新增 `src/frontend/src/features/assets/CaptureEquipment.vue`。
- 2026-12-15｜测试与门禁｜`src/frontend/tests/components/AssetsLibrary.test.ts`、`src/frontend/tests/components/Library.test.ts`、`tests/backend/test_calibration_batch_names.py`、`tests/backend/test_calibration_rules.py`、`tests/integration/test_calibration_ownership.py`、`tests/integration/test_equipment_api.py`、`tests/integration/test_library_mcp.py`、`tests/integration/test_photography_library.py`、`tests/integration/test_train_flat.py`、`tests/mcp/domains/equipment/test_equipment.py`、`tests/mcp/domains/equipment/test_equipment_names.py`、`tests/mcp/protocol/discovery/test_disclosure.py`、`tests/packaging/test_contents.py`、`tests/packaging/test_mcp_service_boundary.py`、新增 `tests/backend/test_catalog_edits.py`、新增 `tests/integration/test_library_edits.py`。
- 2026-12-15｜文档和构建产物（含共享文件）｜`AGENTS.md`、`docs/README.md`、`docs/api/README.md`、`docs/api/http/contracts.md`、`docs/api/http/examples.md`、`docs/api/inventory.json`、`docs/api/mcp/contracts.md`、`docs/api/mcp/examples.md`、`docs/architecture.md`、`docs/development.md`、`docs/modules/assets.md`、`docs/modules/equipment.md`、`docs/modules/frontend.md`、`docs/modules/mcp.md`、`js/assets/main.css`、`js/main.js`。
- 2026-12-15｜修改｜`src/frontend/src/features/equipment/components/equipmentFields.tsx`｜409 冲突后提供明确的重新载入入口。
- 2026-12-15｜新增｜`.agents/features/active/feature/2026-12-15_素材库与设备库前后端及MCP优化/evidence/siril-cli.md`｜按用户决定仅记录 15 条可选 CLI 失败。
- 2026-12-15｜新增｜`.agents/features/active/feature/2026-12-15_素材库与设备库前后端及MCP优化/evidence/acceptance.md`｜实施差异、按场景的测试证据和未验证项。同步更新本日志。

## 关键变化

- 2026-12-15　最终回归 `final.xml` 共 1987 项，1931 通过、56 项按环境跳过、0 失败。跨盘 3 项已执行。独立启用的 8188 只读测试通过，Siril CLI 另测 40/55 通过。未提交、推送或归档。独立审查两项 P1、一项 P2。用户决定全部修复。续页沿用首个影响版本，末页才返回确认句柄。导入冻结主帧用途和匹配设备。移除独立组用途写入入口。45 条定向回归通过，原审查者复核三项均关闭。另见 [Siril 可选回归](evidence/siril-cli.md)，本次不改 Siril。
- 2026-12-15　按获准计划实施 B1–B5。补齐 S1–S15 相关测试，保留用户实机验收。HTTP 观察器 71/71，Chromium 组件 485 项通过。并行 Workflow 的功能和测试由另一工作处理。

- 2026-12-15　按用户要求在同一个 Feature 内梳理两库的前端、后端和 MCP。仅确认总体范围，后续按具体业务场景确定优化方案。
- 2026-12-15　用户重新审视过去设备创建后只可删除、素材归属固定的约束，提出允许事后编辑。已核实 MCP 支持两种子帧组的校准关系管理，导入时选择主帧及纠正归属仍有缺口。具体改动待确认。
- 2026-12-15　用户确认 Q4。用途适用时只强制匹配设备，其余差异由用户判断。候选和提交均须遵守此规则，S9、S11、S13 待验证。
- 2026-12-15　用户确认 Q1、Q2、Q3 均采用方案 B。按用途在导入页补齐设备，已使用组合更换核心成员时另存，素材归属可纠正并保留仍适用的绑定。取代原先设备及组合只可删除、素材归属固定的设计。S8、S9、S14、S15 待验证。
- 2026-12-15　按源码和现有测试形成两份实施计划。临时生成接口清单与仓库快照逐字节相同，含 128 条 HTTP 路由、59 个 MCP 业务工具。[接口参考页](../../../../../docs/backend/http.md#接口参考)的 127 条 HTTP 计数需在契约更新时校正。在 `8844a377` 复核，`test_document_navigation.py` 与 `test_api_inventory.py` 共 11 项通过。仅验证文档和现有清单，业务用例与真实宿主未执行。

- 2026-12-15｜按用户确认从 `.agents/features/active/feature/2026-12-15_素材库与设备库前后端及MCP优化` 移到 `.agents/features/completed/feature/2026-12-15_素材库与设备库前后端及MCP优化`。历史路径保留。

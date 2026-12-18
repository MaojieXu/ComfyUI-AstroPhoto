# Project 数据库、HTTP、MCP 与验收

> [产品决策](../decisions.md) · [设计总览](../overview.md)。产品选择已确认，技术细节为设计基线。

[项目](project.md) · [目录与引用](references.md) · [工作流链接与结果](workflow.md) · [总览](../overview.md)

**设计阶段。** 服务端统一处理树、权限、去重、修订与影响。HTTP、MCP 不各写一套规则。以下为工程方案及响应节选，ID 仅供示意，不代表已注册接口或已验证的宿主行为。

## 数据库

沿用 projects 与 project_nodes 两张核心表。相较旧版不透明的 kind + resource_id，分别约束 Asset 外键和宿主定位，不单独维护文件夹、各媒体引用和结果引用的多棵树。

```text
projects
  id TEXT PK, name TEXT, name_key TEXT UNIQUE, notes TEXT?
  status TEXT, row_version INTEGER, created_at_utc, updated_at_utc

project_nodes
  id TEXT PK, project_id FK → projects.id, parent_id?
  kind TEXT, folder_name?, folder_name_key?, folder_role?, alias?
  asset_id? FK → assets.id RESTRICT
  workflow_path?, workflow_fingerprint?
  row_version INTEGER, created_at_utc, updated_at_utc
  UNIQUE(project_id, id)
  FK(project_id, parent_id) → project_nodes(project_id, id)
```

- ? 表示可空，root 以 parent_id=null 表达。项目状态 active 或 archived。主键为稳定 ID，修订从 1 起，时间由服务管理。模板不是长期强制约束。项目及子树级联仅限自有节点，绝不级联到 Asset、工作流文件或历史执行。
- folder 仅有必填 folder_name 和比较键、可空 folder_role。asset 仅有目标 asset_id 和可空 alias。workflow 仅有受控宿主定位、核验依据和可空 alias。互斥检查避免一条节点同时表示两种资源。若宿主有公开稳定 ID，落地时以其作为唯一定位键，路径作为可更新的显示信息。
- 部分唯一索引按 project_id、父级、类型相关目标建立。文件夹按规范化名称、素材按 asset_id、工作流按规范化定位去重。根级 parent_id IS NULL 和非根级分别建唯一约束，避免 SQLite 空值绕过去重。非空 folder_role 按项目唯一。反查项目位置按 asset_id 索引。
- 同项目复合外键防止跨项目挂载。服务在写事务中验证父级为目录，沿父链拒绝自指及环。批量按最终结构校验。改用途和移目录不能留下短暂双默认或孤立节点。原始顺序可按创建时间及 ID 稳定输出，暂不增加自定义排序系统。
- 新建项目及模板一次提交。改资料只更新项目版本。增删、改名、别名、移动和重关联更新项目及实际变化的节点版本，每次有效批次项目版本只增一次。重复添加或无差异提交不增加。外部素材、序列和宿主工作流变化分别核实，不批量改项目版本。
- 所有写入先核对项目状态和预期版本。节点变更同时核对节点版本，重关联明确原目标。删除确认绑定数据实例、动作、项目与节点 ID、具体子树成员、版本、父级、目标、默认用途和活动回写关系。相同数量不同对象同样失效。确认值不进 URL、日志或对话。数据库无法保证宿主文件长期存在，打开和执行时再次检查。

## HTTP 契约

公共前缀 `/astrophoto/v1`。ID、确认值、游标为非空字符串，版本和 limit 为正整数，时间为 UTC。q、status、sort、after、limit 均为可选查询字段。集合返回 items、total、next_cursor，游标结束为 null。查询条件改变重置游标，跨页树版本变化重读。错误沿用公共投影及 request_id。

| 方法与路径 | 请求 | 成功响应 |
|---|---|---|
| GET /projects | q、status、sort、after、limit | 200，分页项目，默认 active |
| POST /projects | name 必填，notes 可空，template 为 standard 或 blank，默认 standard | 201，项目及默认目录映射 |
| GET /projects/{id} | 路径 ID | 200，资料、版本、默认目录、摘要。未接入的统计不伪造零值 |
| PATCH /projects/{id} | expected_version，name、notes 或 status | 200，最新详情。已归档时仅允许明确恢复，再编辑 |
| GET /projects/{id}/deletion-impact | 项目 ID | 200，影响、阻止项、可删除时的 confirmation |
| DELETE /projects/{id} | JSON 传 expected_version、confirmation | 204，无正文，不删除实际文件 |
| GET /projects/{id}/nodes | parent_id、q、sort、after、limit、expected_version。无父级读根，搜索明确当前层或子树 | 200，分页节点、项目修订及显示路径 |
| POST /projects/{id}/folders | expected_version、parent_id、items，逐项 name 和可选 folder_role | 201，新增目录和版本，父级必须存在 |
| POST /projects/{id}/references | expected_version、parent_id、非空 items | 200，created、already_present、row_version |
| PATCH /projects/{id}/nodes/{node_id} | expected_version、expected_node_version、差量及适用的原目标依据 | 200，最新节点和项目版本，不能修改 kind 或 project_id |
| GET /projects/{id}/nodes/{node_id}/impact | 项目和节点 ID | 200，移除影响及确认依据 |
| DELETE /projects/{id}/nodes/{node_id} | expected_version、expected_node_version、confirmation | 204，移除引用或本子树，不删除全局目标 |

PATCH 省略字段不变，alias=null 恢复跟随，notes=null 清空，parent_id=null 明确移到根，folder_role=null 清除用途。拒绝未知字段、空变更、类型不匹配。批量新增在同项目内按事务核对。跨项目复制向目标 POST，按条回读，不能把上游项目 ID 当作目标父级。大规模批量移动的原子请求形状待真实需求核对，不能把多次单节点 PATCH 宣称为一个事务。

### 典型交互

创建标准项目，响应里的 ID 用于后续操作。

```json
{"name":"NGC 7000 SHO","notes":"制作自然色调的 SHO 图像","template":"standard"}
```

```json
{"id":"project-001","name":"NGC 7000 SHO","status":"active","row_version":1,"default_folders":{"inputs":"folder-001","workflows":"folder-002","results":"folder-003"}}
```

批量添加素材及其回执。重复项返回原引用身份。若其他项非法，报告项索引和原因，批次不部分提交。

```json
{"expected_version":1,"parent_id":"folder-001","items":[{"kind":"asset","asset_id":"sequence-ha"},{"kind":"asset","asset_id":"sequence-oiii"},{"kind":"asset","asset_id":"sequence-sii"}]}
```

```json
{"created":[{"id":"reference-001","asset_id":"sequence-ha"},{"id":"reference-002","asset_id":"sequence-oiii"},{"id":"reference-003","asset_id":"sequence-sii"}],"already_present":[],"row_version":2}
```

关联受控原生工作流，核对定位、宿主权限与格式。成功且新增时项目修订变为 3。

```json
{"expected_version":2,"parent_id":"folder-002","items":[{"kind":"workflow","workflow_path":"AstroPhoto/SHO.json","alias":"SHO 合成"}]}
```

仅替换 reference-001 的目标，不改工作流和其他位置。

```json
{"expected_version":3,"expected_node_version":1,"expected_asset_id":"sequence-ha","asset_id":"sequence-second-night"}
```

删除预检只列逻辑子树、引用和必要写入占用。

```json
{"project_id":"project-001","row_version":12,"allowed":true,"impact":{"folders":8,"asset_references":24,"workflow_references":4,"managed_files_to_delete":0},"blockers":[],"confirmation":"<confirmation>"}
```

```json
{"expected_version":12,"confirmation":"<confirmation>"}
```

### 跨服务读写

- GET /assets?project_id=project-001 查去重的直接引用，具体位置读 nodes。处理结果通过资产来源查看，不建设运行查询。
- 关联目的地显式传 project_target，预检核对真实目录、版本和归档状态。
- 回执示例表示正式结果已保存、项目追加失败。重试前先确认当前目标与版本，只调用添加引用。若请求中断先回读实际目标和操作结果。

```json
{"asset_id":"result-001","project_target":{"project_id":"project-001","parent_id":"folder-003"},"project_reference_id":null,"project_error":{"reason":"destination_unavailable","request_id":"request-001"}}
```

| HTTP | 条件与恢复 |
|---|---|
| 404 | 直接查询的项目、节点或素材不存在，刷新后核对稳定身份 |
| 409 | 名称冲突、目标已改变、归档、过期修订、删除影响变化、待回写任务，保留输入并重新核对 |
| 422 | 非法父级、循环、目标类型不匹配、越界工作流路径或无效字段 |
| 200 读取 | 链接丢失或暂不可用仍返回可管理的工作流引用，不把整棵树判为失败 |

```json
{"error":{"code":"REVISION_CONFLICT","message":"REVISION_CONFLICT","details":{"reason":"project_impact_changed"}},"request_id":"request-002"}
```

## MCP 工具

按 Project 类别渐进发现。类型、分页、版本、状态和确认同 HTTP。路径与名称仅辅助解析，写入前定位 ID。沿用旧版 `src/astrophoto/mcp/tools/projects.py` 中项目和目录分工，避免按名称直接写入。复用 Asset、Import、Calibration、Workflow、Processing 各自公开能力。

| 工具 | 输入 → 结果 |
|---|---|
| project_list | 查询、状态、排序、游标 → 项目摘要 |
| project_get | project_id → 详情、默认目录与版本 |
| project_create | name、可选 notes 和 template → 项目与目录 ID |
| project_update | project_id、expected_version、差量 → 最新资料或状态 |
| project_nodes | project_id、parent_id 和分页条件 → 节点、目标与版本 |
| project_create_folders | project_id、父级、目录清单、版本 → 目录 ID |
| project_add_references | project_id、父级、目标清单、版本 → 新增和已存在引用 |
| project_update_node | 项目与节点 ID、双版本、适用原目标与差量 → 改名、移动、角色变更或重关联结果 |
| project_impact | project_id、可选 node_id → 删除或移除影响与阻止原因 |
| project_remove_node | 项目与节点 ID、双版本、confirmation → 仅移除指定位置 |
| project_delete | project_id、expected_version、confirmation → 删除项目的回执，保留资源 |

1. **创建 SHO**。查明目标与具体序列 ID，多个同名素材由用户选择，按资产 ID 加入项目并回读。示例仅展示一个输入。

```text
project_list({"q":"NGC 7000 SHO"})
project_create({"name":"NGC 7000 SHO","template":"standard"})
project_add_references({"project_id":"project-001","parent_id":"folder-001","expected_version":1,"items":[{"kind":"asset","asset_id":"sequence-ha"}]})
project_nodes({"project_id":"project-001","parent_id":"folder-001"})
```

2. **复用至 HOO**。回读 SHO 的实际 Asset ID，建 HOO 后添加 Ha 和 OIII。核对新增两个引用、零新增图像与文件，不能仅凭同名断定复用。
3. **结果入库**。接收已有正式输出，核对登记和目标引用，失败只补关联。项目备注不能授权执行。
4. **删除 HOO**。project_get → project_impact → 用户确认 → project_delete → 核对目标已移除、SHO 与共享资源仍存在。模糊的「删掉项目里的图」先区分移除位置和永久删除，不能代为扩大授权。

## 验收计划

全部待实施。PR01～PR20 以服务、数据库与组件为主，PR21～PR40 增加宿主、任务与跨域验证，PR41～PR50 覆盖事务、权限、MCP 及用户界面。每项记录环境、输入 ID、修订、调用、回读、失败阶段及未覆盖范围。公共测试位于 tests_new，前端局部就近、跨端按项目规范。具体 Software 的全部相关测试归各自 tests/，不进入公共测试。

| 编号 | 操作与通过条件 |
|---|---|
| PR01 | 标准项目与三个默认目录同事务创建，失败无残留 |
| PR02 | 空白项目无默认目录，可显式添加到根 |
| PR03 | 规范化重名及并发重名受保护 |
| PR04 | 同级文件夹重名被拒，包含根级 |
| PR05 | 不同项目允许相同目录名 |
| PR06 | 拒绝移到自身或后代 |
| PR07 | 拒绝跨项目父节点和非文件夹父级 |
| PR08 | 默认目录改名后仍按 ID 定位 |
| PR09 | 删除默认结果目录后不自动选择其他目录 |
| PR10 | 归档只读，恢复可写。全局删除确认后只解除列明的位置，归档状态不变 |
| PR11 | Image、Sequence、Video 均能建立引用 |
| PR12 | 同一素材跨项目共享 ID |
| PR13 | 同目录重复添加回读已有项，不重复写入 |
| PR14 | 同项目不同目录可引用同一素材 |
| PR15 | 本地别名不改全局名称 |
| PR16 | 修改素材名称只影响未设置别名的显示 |
| PR17 | 同名不同资源可识别，歧义写入须消歧 |
| PR18 | 跨项目复制引用保留来源，零文件复制 |
| PR19 | 移除项目引用不删除 Asset |
| PR20 | 修改指定引用不改变目标文件和其他项目位置 |
| PR21 | 关联合法 ComfyUI 原生工作流 |
| PR22 | 同一工作流可被多个项目引用 |
| PR23 | 移除工作流引用保留原 JSON |
| PR24 | 外部改名后旧定位失效可识别，不静默换文件 |
| PR25 | 明确重关联后恢复访问 |
| PR26 | 内容改变与文件缺失、宿主离线可区分 |
| PR27 | 项目引用替换不改已保存图输入 |
| PR28 | 切换当前标签后，已确认的项目引用目的地不变 |
| PR29 | 链接失效不影响其他素材浏览 |
| PR30 | 越界工作流定位被拒 |
| PR31 | 临时预览不进项目 |
| PR32 | 正式结果可只入素材库 |
| PR33 | 明确选择后写指定项目和目录 |
| PR34 | 结果用于另一项目输入时不复制文件或改变角色 |
| PR35 | 目标失效时保留正式 Asset |
| PR36 | 重试只补引用，不再执行或登记 |
| PR37 | 运行中切换项目不改变回写目标 |
| PR38 | 组织项目不改写正式来源 |
| PR39 | 引用外部成果不伪造本项目处理事实 |
| PR40 | 删除项目保留处理结果及必要来源 |
| PR41 | 删除目录只移除对应逻辑子树 |
| PR42 | 删除项目不删除外部、受管或宿主文件 |
| PR43 | 删除项目不解除整份素材的校准选择 |
| PR44 | 共享资源仍可从其他项目读取 |
| PR45 | 确认后节点替换即使数量不变也使旧确认失效 |
| PR46 | UI 与 MCP 并发编辑，过期版本被拒 |
| PR47 | 归档后拒绝新增引用，回写失败不丢结果 |
| PR48 | MCP 创建项目后前端读到相同 ID 和默认位置 |
| PR49 | 活动任务需回写时阻止删除，其他项目读取共享资源不误阻止 |
| PR50 | Agent 区分删除项目、移除引用及永久删除素材 |

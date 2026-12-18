# 暂缓 数据库、HTTP、MCP 与验收

> **暂缓资料，不属于素材管理交付或验收。** 以下保留原讨论。仅正式素材交接见[当前契约](../../../active/refactor/2026-12-17_AstroPhoto资源领域模型与素材管理重构/02_Asset/access.md)。

> [返回当前范围](../../../active/refactor/2026-12-17_AstroPhoto资源领域模型与素材管理重构/overview.md)。本页不参与产品决策。

[产品与状态](log.md) · [执行](execution.md) · [预览](preview.md) · [来源](provenance.md) · [重跑](rerun.md)

**设计阶段，未实施。** 字段和 JSON 为逻辑契约或响应节选。由后端服务维护事实和权限，前端与 MCP 共用公开服务。宿主能力未证实时保留未知，禁止以示例或模拟回执作为实际成功依据。

## 数据模型

```text
processing_runs
  id PK, submission_id, host_instance_id, host_prompt_id,
  project_id?, project_name_snapshot?, workflow_reference_id?, workflow_name_snapshot?,
  parent_run_id?, initiator, execution_scope, state, provenance_status,
  submitted_at_utc, started_at_utc?, finished_at_utc?, error_code?, error_stage?

processing_snapshots
  run_id PK, execution_graph?, editable_workflow?, workflow_digest?,
  environment_snapshot, execution_targets, snapshot_schema, missing_evidence

processing_node_runs
  id PK, run_id, node_execution_id, node_type, software_id?, state,
  started_at_utc?, finished_at_utc?, parameter_snapshot, error_code?

processing_inputs
  id PK, run_id, node_execution_id?, input_port, input_index, input_kind,
  asset_id?, file_id?, file_position?, asset_revision?,
  file_digest?, evidence

processing_artifacts
  id PK, run_id, node_execution_id, output_port, output_index, version,
  media_type, availability, storage_reference?, created_at_utc

processing_outputs
  id PK, run_id, artifact_id, asset_id?, output_role, publication_status,
  import_operation_id?, project_receipt?, calibration_receipt?
```

- ? 表示不适用或无法取得，缺少关键事实时说明原因。ID 为不透明字符串，时间用 UTC，位置和输出索引从 0 起。snapshot_schema 标记结构，不能据此增加旧产品双写或迁移分支。
- 提交阶段复用可持久查询的操作凭据，保存幂等键、目标、规范化请求依据、未决清单和宿主响应。接受前不计正式 Run。按提交子身份和宿主实例内 Prompt 唯一关联。重复事件原子归并，前后端同时观察不能写两条。对账与占用交接需覆盖宿主已接受、本地尚未写入之间的崩溃窗口。
- Run 与快照一对一，节点、输入、产物和输出一对多。实际调用在 Run 内唯一。输入清单不可被当前库更新覆盖。可用 JSON 存放图、环境与证据细节，按常查身份、版本、端口与位置建结构化关系。必要时用 processing_edges 连接实际输出与输入，明确源调用、端口、项索引和目标输入，不按 Run 全体输入作笛卡尔连接。
- 正式保存按逻辑产物和幂等操作去重，批量按输出项定位。业务终态与后续发布、补关联、内容释放独立更新。保留当时 ID 和必要摘要，删除当前素材、项目、工作流链接或临时文件不能级联删除历史。敏感字段先过滤再存，读取再次按权限投影。
- 按项目和提交时间、状态和提交时间、parent_run_id、宿主实例与任务、节点实例、来源资产、输出资产和上下游边索引。完整图按需读取。按实际查询计划决定物理分表，不建独立执行队列、图数据库或完整环境仓库。

[跨域操作与恢复](../../../active/refactor/2026-12-17_AstroPhoto资源领域模型与素材管理重构/06_CrossDomain/contracts.md)规定未确认提交按原身份核账。首期不提供删除 Run 的 HTTP 路由或 MCP 工具。release-artifacts 仅释放明确选中、当前不受保护的物理临时内容。无画布最新结果按宿主会话保留。主帧停用按相关计算实际开始时间复核，联测 XD21、XD35、XD44～XD45。

## HTTP 契约

前缀 `/astrophoto/v1`。沿用公共错误、权限与请求编号。列表 after 为不透明游标，limit 为正整数，items、total、next_cursor 为分页结果，时间范围带时区且左闭右开。以稳定 ID 打破同值。已有 Workflow 负责正式提交，Preview 负责取图，不复制其实现。

| 方法及路径 | 输入 → 回执 |
|---|---|
| GET /processing-runs | 可选 project_id、workflow、state、initiator、software_id、node_type、input_asset_id、output_asset_id、has_registered_output、时间范围和分页 → 200，按提交时间倒序 |
| GET /processing-runs/{id} | Run ID → 200，状态、来源完整性、摘要、失败阶段和保存情况 |
| GET /processing-runs/{id}/inputs | 可选调用、端口、类型及分页 → 200，固定清单与实际使用差异 |
| GET /processing-runs/{id}/nodes | 可选状态及分页 → 200，真实调用、参数、端口、耗时和例外 |
| GET /processing-runs/{id}/outputs | 可选登记状态与分页 → 200，Artifact、Asset 和分阶段回执 |
| GET /processing-runs/{id}/workflow | 可选图类型 → 200，仅返回允许公开的快照及缺失说明 |
| POST /processing-runs/{id}/cancel | 指定运行，代理同一宿主定向取消服务 → 202，cancel_requested 与当前可确认状态，随后回读 |
| GET /assets/{id}/provenance | 可选 depth、分页 → 200，该输出的直接或递归输入 |
| GET /assets/{id}/derived-assets | 可选 depth、分页 → 200，使用过该资源的后续产物 |
| GET /processing-runs/{id}/provenance | 可选节点、输出身份、深度和分页 → 200，真实调用边和证据缺口 |
| GET /processing-artifacts/{id} | 200，元数据、可用性及失效依据。已释放仍可读历史说明 |
| POST /processing-artifacts/{id}/save | 幂等键、名称、角色、可选项目与校准意图 → 202，保存任务，或 200 已完成回执 |
| POST /processing-runs/{id}/release-artifacts | 明确 artifact_ids 与所选范围 → 200，逐项释放或占用状态，不能触及正式文件 |
| POST /processing-runs/{id}/rerun-preview | historical 或 current，当前模式还需经确认的图定位与修订 → 200，条件检查，不排队 |
| POST /processing-runs/{id}/rerun | 预检凭据、模式、幂等身份、经核对的输出选择 → 已接受返回 202，未确认沿原提交查询 |

直接来源默认一层。depth 有限，分页说明截断和已访问节点。已删除的资源从仍存在的 Run 或后续输出访问历史摘要，不能把旧 ID 解析为同名新文件。未保存画布恢复走宿主画布服务，不以重新运行代替。

### 回执示例

以下执行成功只表示宿主终态。4 个产物里 2 个正式登记并不意味着其他 2 个失败。

```json
{
  "id":"run-001","submission_id":"submit-001","host_prompt_id":"prompt-001",
  "project_id":"project-sho","workflow_name":"SHO Combination","initiator":"agent",
  "state":"succeeded","provenance_status":"complete","duration_ms":156000,
  "input_summary":{"images":3,"sequences":0,"videos":0},
  "output_summary":{"artifacts":4,"registered_assets":2,"failed_publications":0}
}
```

输入统计需注明是直接输入、序列内文件还是递归来源。保存前先核实完整输出及版本，下例中位置已由用户明确选择。

```json
{"idempotency_key":"save-001","name":"NGC 7000 SHO Final","role":"result","project_target":{"project_id":"project-sho","parent_id":"folder-results","expected_version":7}}
```

```json
{"artifact_id":"artifact-001","operation_id":"import-001","asset_id":"result-001","publication_status":"succeeded","project_reference_id":"reference-001"}
```

历史重跑预检输入 `{"mode":"historical"}`，下例显示需确认的环境差异。仅在允许时发出可提交凭据，示例值不可实际使用。

```json
{
  "source_run_id":"run-001","status":"review_required",
  "checks":{"workflow":"available","inputs":"available","calibration":"available","software":"changed","environment":"changed"},
  "differences":[{"field":"software_version","previous":"1.0","current":"1.1"},{"field":"compute_device","previous":"GPU A","current":"GPU B"}],
  "blockers":[],"preview_id":"rerun-preview-001","confirmation":"<confirmation>"
}
```

```json
{"mode":"historical","preview_id":"rerun-preview-001","confirmation":"<confirmation>","submission_id":"submit-002","project_target":null}
```

```json
{"submission_id":"submit-002","submission_state":"accepted","host_prompt_id":"prompt-002","run_id":"run-002","parent_run_id":"run-001"}
```

示例不自动保存到原项目。预检绑定输入证据、图、节点能力、实际环境及已展示差异。确认不能替代用户授权。状态待核实时返回可查询身份，不伪造 run_id 或新发任务。令牌不放 URL、日志或公开输出。

| 状态 | 条件与恢复 |
|---|---|
| 404 | 不存在的 Run 或 Artifact，按身份重新定位 |
| 409 | 预检变化、输入不一致、软件或必要主帧停用、取消不可用、占用冲突。复查原状态，不自动换用其他对象 |
| 410 | 已知产物内容释放后请求取内容或保存。历史元数据仍可查询 |
| 422 | 模式不支持、所需图不可恢复、预览冒充完整产物或请求类型错误 |
| 200 预检 | blocked 或 unknown 是有效检查结果，不误报服务失败 |

```json
{"error":{"code":"REVISION_CONFLICT","message":"REVISION_CONFLICT","details":{"reason":"rerun_evidence_changed"}},"request_id":"request-002"}
```

## MCP 工具与操作

沿用类别渐进发现。具体名称为设计稿，查询和写入共用公开服务，不能通过历史快照读取任意路径或绕过宿主权限。旧版参考 `src/astrophoto/mcp/tools/workflow.py`、`node_tuning.py`。同一请求在插件、HTTP 与宿主中应能按实际关联身份回读。

| 工具 | 输入与结果 |
|---|---|
| workflow_run、workflow_status、workflow_cancel | 明确画布和修订、提交或任务身份，回读提交、状态和指定任务取消 |
| node_preview、node_compare、node_decide | 画布、节点、端口及实际版本，返回预览、比较或参数决定，不隐式提交 |
| processing_run_list、processing_run_get | 过滤与分页或 run_id → 执行摘要、状态与证据范围 |
| processing_run_inputs、processing_run_nodes、processing_run_outputs | run_id 与分页 → 固定输入、节点调用、输出及回执 |
| processing_run_workflow | run_id、图类型 → 经权限过滤的快照或缺失依据 |
| processing_rerun_preview、processing_rerun | run_id、模式及必要图定位 → 差异和阻止项，确认后按原预检提交新 Run |
| artifact_get、processing_save_artifact | artifact_id → 实际可用性，明确保存时另传 Idempotency Key 与目标，回读入库任务 |
| asset_provenance、asset_derived_assets | asset_id、有限深度与分页 → 直接来源、祖先或后续产物 |

1. **解释 SHO Final**。asset_search → asset_get → asset_provenance → processing_run_get → inputs 与 nodes。沿分支核对实际使用的 70 张及两晚 Flat。缺证据说明未知，不用当前目录猜。
2. **按上次条件重跑**。先消歧来源，检查历史图、文件、主帧与环境。缺 3 张时阻止并列缺失项。差异需确认，提交后查原任务与输出。不能自行启用软件、替换资源或扩大计算范围。
3. **补拍后计算**。用户明确新的素材范围后再发起当前条件预检。
4. **保存第三个节点结果**。定位具体调用和端口，检查是否上次成功版本、是否完整、是否仍可用。版本歧义先询问。保存后回读 operation_id、asset_id 与项目结果。仅有关联失败时不再执行。
5. **比较两份结果**。核实输入、成员、校准、参数、软件、设备与显示变换。0.35 与 0.65 是可观察的强度差异，若多个变量变化不能宣称唯一因果。

```text
processing_rerun_preview({"run_id":"run-001","mode":"historical"})
processing_rerun({"run_id":"run-001","mode":"historical","preview_id":"<原预检>","confirmation":"<已确认凭据>","submission_id":"submit-002","project_target":null})
workflow_status({"task_id":"prompt-002"})
processing_run_outputs({"run_id":"run-002"})
```

## 验收计划

全部未执行。保留环境、任务与 Run ID、输入修订、实际清单、文件状态、失败阶段、回读及未覆盖项。公共后端按 tests_new 分层，前端局部就近维护。真实宿主、MCP、文件恢复、用户验收与模拟结果分开。具体 Software 测试含跨模块集成、算法和实机用例均归该 Software 自己的 tests/。

### 正式执行与快照

| 编号 | 输入与通过条件 |
|---|---|
| PP01 | 同一正式 Prompt 多入口观察只产生一个 Run |
| PP02 | 纯预览不产生正式 Run |
| PP03 | 只保存工作流不产生 Run |
| PP04 | 宿主验证拒绝不能记为已入队 |
| PP05 | 提交回执丢失后先对账，不重复执行 |
| PP06 | 前端与 MCP 查询同一任务及 Run |
| PP07 | 目标取消不影响其他任务 |
| PP08 | 取消请求与最终取消分离，竞态正常完成不误标 |
| PP09 | 局部执行只记录实际目标，其他分支不冒充已执行 |
| PP10 | 自动排队依真实宿主任务记录，预览不再排队 |
| PP11 | 修改当前工作流不改历史图 |
| PP13 | 序列受管文件的顺序保留 |
| PP14 | 两个序列使用各自指定的 Flat |
| PP15 | 修改绑定不改变已提交输入 |
| PP16 | 使用前发现文件内容变化并阻止错误替代 |
| PP17 | 设备改名或退役不改历史拍摄依据 |
| PP18 | 版本、模型、设备与精度区分已知和未知 |
| PP19 | 凭据不进入持久快照、日志或公开输出 |
| PP20 | 混合图不可观察的依赖明确标缺，不伪造 |

### 缓存、文件、入库与来源

| 编号 | 输入与通过条件 |
|---|---|
| PP21 | 真实执行与缓存复用分开，未知缓存来源不臆测 |
| PP22 | 子图、重复调用及不同输出端口可定位 |
| PP23 | 批处理例外关联具体失败输入和阶段 |
| PP24 | 并发读者或入库任务持有时文件不被删除 |
| PP25 | 重算成功后旧版本等最后依赖解除才回收 |
| PP26 | 重算失败标记上一次成功，不冒充当前结果 |
| PP27 | 关闭标签不清理其他画布缓存 |
| PP28 | 浏览器断开，队列与正式执行仍获保护 |
| PP29 | 临时内容释放后缓存不返回失效路径 |
| PP30 | 宿主重启按证据对账，恢复或清理受控暂存 |
| PP31 | 正式保存创建可回读的受管 Asset |
| PP32 | 拒绝把降采样预览当作完整科学结果 |
| PP33 | 并发双击和重试不会重复登记同一输出 |
| PP34 | 独立运行产生新 Run，输出相同不吞并运行事实 |
| PP35 | 多输入叠加可追溯实际参与项和排除项 |
| PP36 | 同 Prompt 的独立 Ha 与 OIII 分支来源不串联 |
| PP37 | 视频提取结果可查原视频和实际帧索引 |
| PP38 | 删除原始输入后历史证据可读，文件不可越权恢复 |
| PP39 | 项目关联失败仍可读取正式素材 |
| PP40 | 重试校准登记或项目关联不会重新执行或重复入库 |

### 重跑与 Agent

| 编号 | 输入与通过条件 |
|---|---|
| PP41 | 历史文件缺失时不得以重新导入的同名素材替代 |
| PP42 | 当前重跑展示新旧输入与参数差异 |
| PP43 | 有编辑图时恢复至新画布，不覆盖原画布、不主动执行 |
| PP44 | 缺少必需历史输入时阻止 |
| PP45 | 环境差异给出复核理由，不保证逐像素相同 |
| PP46 | 停用 Software 不自动启用，停用主帧不自动替换 |
| PP47 | 已退役设备不阻止处理仍可用的历史素材 |
| PP48 | 真正重跑创建新 Run 并关联来源，重试不重复 |
| PP49 | Agent 区分选择、传入、实际校准和正式保存 |
| PP50 | 直接、递归及反向来源查询支持分页、防循环及缺失证据 |
| PP51 | Agent 不替换失效输入，先说明缺口 |
| PP52 | 宿主完成、逐项入库和项目关联分别回读 |

补充覆盖 D15：同视图、同拉伸比较两份可读结果及参数，校验尺寸不同时提示限制、文件释放后不显示错误版本、多个变量变化时不作唯一因果断言。

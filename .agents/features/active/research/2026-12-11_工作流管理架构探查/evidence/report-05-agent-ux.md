# 报告 05：以 Agent 为使用者，Workflow 管理的最小必要工具面

范围：`src/astrophoto/mcp/tools/{workflow,canvas,node_tuning}.py`、`src/astrophoto/mcp/api/{workflow,canvas,comfy,status}.py`、宿主 `server.py` 的 `/prompt`、`/object_info`、`/history`、`/userdata`，以及 `reference/comfy-mcp`。仅分析，不改代码。

标注约定：**【事实】** 已由源码或实测命令确认；**【推断】** 由事实推理得出、未实测；**【建议】** 设计提案，需用户确认。

---

## 0. 结论摘要

- **【事实】** 三个模块共注册 **23** 个工具（workflow 12、canvas 9、node 2），不是 20 个。
- **【事实】** 其中 **6 个**（`workflow_list/get/import/rename/delete`、`canvas_open_subgraph` 的读取半部）本质上是对宿主原生 HTTP 的薄包装；`workflow_list/get` 落地在 ComfyUI 自己的 `/userdata` 接口上（`workflowActions.ts:62,84` 使用 `listUserDataFullInfo('workflows')` 与 `getUserData`）。
- **【事实】** 唯一**不能**用文件 + 原生 HTTP 替代的能力是：**UI 格式 → API 格式转换后提交执行**。转换函数 `graphToPrompt` 只存在于浏览器（`src/frontend/src/host/canvasRun.ts:29,53`），宿主 Python 侧没有任何等价实现（全仓 `grep graph_to_prompt|api_format` 无命中）。`POST /prompt` 只吃 API 格式。
- **【建议】** 目标 <8 个工具：`canvas_get`、`canvas_apply`、`workflow_publish`、`workflow_run`、`job_get`、`job_cancel`、`node_schema`、`workflow_validate`。文件 CRUD 交给 Agent 的文件工具，`workflow_list/get/new/open/save/import/rename/delete` 与 `canvas_find_nodes/command_status/list_sessions/list_subgraphs/open_subgraph` 可以下线。
- **【事实】** `canvas_get` 比读文件**更省上下文**而不是更贵：11 节点真实工作流，`canvas_get` 实测等值约 5.1 KB，磁盘文件 11.5 KB（原始缩进）/6.3 KB（压缩）。理由是文件里的 `properties`、`definitions.subgraphs`、`size/flags/order/mode` 都不参与编辑。
- **【推断】** 工具减少后，**Skill 必须变厚**：Agent 需要自己维护 `widgets_values` 索引、link 三元组、`last_node_id/last_link_id` 计数器。这些规则可写清，但有一条无法靠文档消除（`control_after_generate` 造成的索引错位），见 §5.4。

---

## 1. 证据基础

| 证据 | 来源 | 结论 |
| --- | --- | --- |
| 工具清单与描述 | `tools/workflow.py`(82 行)、`tools/canvas.py`(138 行)、`tools/node_tuning.py`(29 行) | 23 个工具，描述均为单行祈使句 |
| 回执行状态机 | `api/canvas.py:31-35` `CommandReceipt.state ∈ {completed, rejected, unconfirmed, partial}` | 已有四态回执，可复用为文件工具语义 |
| 文件修订 | `workflow_files.py` + `workflowActions.ts:21 revision(content)` | 修订 = 内容 SHA-256，不依赖 mtime |
| 原生写入口的存在性保护 | 宿主 `app/user_manager.py:384` `overwrite=false` → 409 | 只能防覆盖，不能防"基于旧内容改写" |
| 原子发布 | `host/workflow_files.py:create_workflow_file` 用 `tempfile` + `os.link` | 已存在目标时 `EEXIST`，天然不覆盖 |
| 覆盖写不可用 | `workflowActions.ts:100` `if (request.mode === 'overwrite') throw WORKFLOW_OVERWRITE_UNAVAILABLE` | 现行设计根本没有"原位覆盖" |
| 打开态保护 | `workflowActions.ts:127-131` 读文件修订比对 + `openWorkflows` 归一化路径比对 | 改名/删除已拒绝"文件被打开" |
| 原生 `/object_info` | 实测 `GET /object_info` = **2,459,186 B**，1136 个节点类型；其中 AstroPhoto **71** 个 | 全量 schema 不可整读，必须按类型取 |
| 原生单节点 schema | 实测 `GET /object_info/AstroPhotoFileSource` = **769 B** | 单类型查询便宜，Agent 可直接用 |
| 原生校验报错 | 实测 `POST /prompt` 未知类型返回 `missing_node_type` + `extra_info.{node_id,class_type,node_title}` | 宿主校验已可直接诊断 |
| 历史结构 | 宿主 `execution.py:1383-1388` | `{prompt:[number,prompt_id,prompt,extra_data,outputs], outputs:{}, status:{}}` |
| 原生 userdata | 实测 `GET /v2/userdata?dir=workflows&recurse=true&full_info=true` 可用 | 文件列出/读写/移动/删除都有原生入口 |
| 参考实现风格 | `reference/comfy-mcp/src/comfy_mcp/instructions.py:1-120` | 连接时一次性下发"规范流程"，工具描述保持一行 |

---

## 2. 现有 23 个工具逐一评估

列含义：**需要？** = Agent 完成真实工作是否真需要该工具；**文件替代** = 能否用「读文件 + 写文件 + JSON 编辑」替代；**替代损失** = 失去的东西（校验/并发/回执）。

| # | 工具 | 需要？ | 文件替代 | 替代损失 | 判断 |
| --- | --- | --- | --- | --- | --- |
| 1 | `workflow_list` | 弱 | **可**（`ls`/`/userdata` + glob） | 分页与路径安全校验；`next_cursor` 语义 | 下线，Skill 给路径约定 |
| 2 | `workflow_get` | 弱 | **可**（读文件） | `file_revision`（SHA-256）；JSON 解析校验 | 下线；修订由 `workflow_publish` 自算 |
| 3 | `workflow_new` | 否 | **可**（写 `{nodes:[],links:[]}` 骨架） | 新建标签页这一 UI 副作用 | 下线（开辟标签页非 Agent 职责） |
| 4 | `workflow_open` | 是（用户可见） | **否**（写文件不会让用户看到） | 打开/聚焦标签并复用草稿 | 保留为**用户动作**，合并进 `workflow_publish(..., open=true)` |
| 5 | `workflow_save` | 弱 | **可**（写文件） | 主图快照与修订守卫；`partial` 的列表同步回执 | 下线，由 `workflow_publish` 覆盖 |
| 6 | `workflow_rename` | 否 | **可**（`mv`） | `FILE_CONFLICT` 修订比对 + `WORKFLOW_OPEN` 打开态拒绝 | 保留语义，合并进 `workflow_publish` |
| 7 | `workflow_delete` | 否 | **可**（`rm`） | 同上 + 删除前列表对照 | 保留语义，合并进 `workflow_publish` |
| 8 | `workflow_import` | 否 | **可**（写文件） | 原子发布（temp+link）、目标冲突 | 合并进 `workflow_publish` |
| 9 | `workflow_run` | **是** | **否** | UI→API 转换、修订守卫、队列请求序号绑定、`reused` 幂等 | 必留（唯一硬需求） |
| 10 | `workflow_status` | 是 | **部分**（`GET /history/{id}`、`/api/jobs/{id}`） | `request_id` 反向恢复、产物 ID 规范化、畸形回执拒绝 | 合并为 `job_get` |
| 11 | `workflow_cancel` | 是 | **可**（`POST /interrupt`、`POST /api/jobs/{id}/cancel`） | 单任务精确取消（而非"打断当前"）；无历史队列的取消记忆 | 合并为 `job_cancel` |
| 12 | `artifact_get` | 弱 | **部分**（`/view` 自带） | 任务历史安全文件引用过滤、`cleanup_pending` | 合并进 `job_get` 的 `outputs` |
| 13 | `canvas_list_sessions` | 弱 | **否** | 页面枚举与可编辑态 | 合并进 `canvas_get()` 无参形态 |
| 14 | `canvas_get` | **是** | **否**（草稿不在磁盘） | 未保存节点、`revision`、活动槽与连线 | 必留 |
| 15 | `canvas_find_nodes` | 否 | **可**（在 `canvas_get` 结果里筛） | 无 | 下线 |
| 16 | `node_search` | 是（弱） | **部分**（`/object_info` 全量 2.4 MB，需自筛） | 71 个 AstroPhoto 类型的按名/别名检索、可用性 | 合并为 `node_schema(query)` |
| 17 | `node_describe` | **是** | **部分**（`/object_info/{class}` 769 B） | 归属过滤、`addable`、软件可用性 | 合并为 `node_schema(type)` |
| 18 | `canvas_apply` | **是** | **否** | 修订 CAS、浏览器 undo 栈、widget 回调触发预览、拖拽期间拒绝 | 必留 |
| 19 | `canvas_command_status` | 弱 | **否** | 未确认命令回查 | 合并进 `canvas_apply` 的 `command_id` 重放 |
| 20 | `canvas_list_subgraphs` | 弱 | **部分**（`definitions.subgraphs`） | 实例路径 `root/72/67` 与嵌套上限 24 层 | 合并为 `canvas_get(graph=...)` |
| 21 | `canvas_open_subgraph` | 否 | **否**（切换 UI 焦点） | 画布焦点切换 | 下线；读写按 `graph_id` 参数寻址 |
| 22 | `node_inspect` | 是（调参场景） | **否** | 当前结果状态、`input_ref` | 属"单节点调参"域，不进本次最小集 |
| 23 | `node_compare` | 是（调参场景） | **否** | 渲染出的 PNG，磁盘上没有 | 同上 |

**【推断】** 可下线 12 个（1,3,5,6,7,8,13,15,19,20,21 + 22/23 移出域），剩余 11 个再合并为 8 个，符合目标。

---

## 3. 十个场景在"文件优先"下的推演

调用次数按"最省事的正确做法"计；上下文按 §7 实测字节折算（≈3.3 B/token）。

| # | 场景 | 工具调用序列 | 次数 | 上下文/场景 | 失败能自诊断？ |
| --- | --- | --- | --- | --- | --- |
| 1 | 查找读取 | `ls`/glob → read | 2 | 目录 ~0.2 KB + 文件 11.5 KB（11 节点） | **能**：ENOENT、JSON 解析错 |
| 2 | 从零创建 | `node_schema(type)`×N → write → `workflow_validate` | 3–5 | 每个 schema 0.8–3 KB | **能**，前提是先查 schema；凭记忆写 `class_type` 必然失败 |
| 3 | 改一个参数 | read → `node_schema`（确认索引）→ edit | 3 | 11.5 KB + 1 KB | **能**，但**索引错位**是静默错误（见 §5.4） |
| 4 | 加节点重连 | `node_schema` → read → edit（3 处：nodes/links/last_link_id + 目标 node.inputs[].link）→ read 复核 | 4 | 23 KB | **能**，但一次编辑需同步 5 处，漏一处 `workflow_validate` 才报 |
| 5 | 删节点修连接 | read → edit（nodes+links 双向清理）→ read 复核 | 3 | 23 KB | 中：孤立 link 宿主不报错，只表现为"连线幽灵" |
| 6 | 复制/改名/删除 | copy: read+write(2)；rename: `mv`(1)；delete: `rm`(1) | 1–2 | 复制 = 11.5 KB | **能**，但无修订比对：目标已存在时 `mv`/`cp` 覆盖或不覆盖取决于命令，Agent 不得到 409 这类信号 |
| 7 | 用户在 ComfyUI 打开查看 | `workflow_publish(open=true)` 或 0（让用户自己点） | 0–1 | ~0.1 KB | **能** |
| 8 | 文件已被打开且有未保存修改 | 文件侧**无法探测**；需 `canvas_get(workflow=path)` 1 次 | 1(+写) | 5 KB | **不能（纯文件）**：写盘成功但用户保存草稿时反向覆盖；Agent 看不到任何异常 |
| 9 | 两个 Agent 同时改 | read(A) → read(B) → write(A) → write(B)，无 CAS | 2–4 | 23 KB | **不能**：lost update 完全静默。加 `workflow_publish(expected_revision)` 后可检测，+1 次 |
| 10 | 改完提交执行并按错误回改 | `workflow_run` → `job_get`（1–n 轮询）→ read → edit → `workflow_run` | 4–7 | 提交回执 ~0.3 KB；错误报文 ~0.5 KB；重读写 11.5 KB | **能**：宿主 `node_errors` 已含 `node_id/class_type`，可直接定位到节点 |

**【推断】** 纯文件方案在 6/10 场景不劣于现状，在 4 个场景劣化：8（打开态）、9（并发）、6（覆盖保护）、5（图一致性）。这 4 项正是**服务必须保留的最小职责**。

---

## 4. "必须由服务提供"的最小能力清单

| 能力 | 为什么不能交给 Agent | 原生替代？ | 归属 |
| --- | --- | --- | --- |
| **UI→API 格式转换 + 提交**（含子图展开、隐藏输入 `unique_id`/`extra_pnginfo` 注入、`widgets_values`→`inputs` 映射） | 转换器只在浏览器 `graphToPrompt` 内（`canvasRun.ts:29`）；Python 侧无实现。Agent 手工转换需为 71 个 AstroPhoto 类型逐一维护映射，且子图 `72:67` 命名、`astrophoto_*` 私有 widget 过滤都不可猜 | `/prompt` 只接受 API 格式 | **必需**（`workflow_run`） |
| **在线画布读写**（未保存草稿、图修订、子图寻址、预览回调） | 草稿只在浏览器内存；磁盘上没有 | 无（WebSocket 桥 `canvasBridge.ts`） | **必需**（`canvas_get`/`canvas_apply`） |
| **修订型原子发布 + 打开态保护**（`expected_revision` CAS、临时文件 + `os.link` 原子落地、改名/删除前的打开态拒绝） | Agent 写工具是"覆盖式"；`POST /userdata/{file}?overwrite=false` 只能做到"存在返 409"（`app/user_manager.py:384`），**没有**按内容修订的 CAS，也不原子替换（宿主直接写目标），改名/删除无"文件被打开"检查 | 部分（只提供存在性保护） | **必需**（`workflow_publish`） |
| **执行态与结果读取**（`request_id→task_id` 反查、产物 ID、安全文件引用、畸形回执拒绝） | `/history` 返回原始结构，产物路径需安全过滤；`request_id` 映射只在 MCP 进程内 | 部分（`/history/{id}`、`/api/jobs/{id}`） | **必需**（`job_get`） |
| **单类型节点 schema 规范化**（widget 顺序索引、`control_after_generate` 额外位、隐藏输入、`addable`/可用性） | `/object_info/{class}` 给的是输入声明，**不是** `widgets_values` 索引；`KSampler` 就是 6 输入对 7 值 | 部分 | **强烈建议**（`node_schema`） |
| **图校验**（UI 格式的 `class_type` 存在性、连线双向一致、`widgets_values` 长度、`last_*` 计数器） | 宿主只在 API 格式 `POST /prompt` 时校验；UI 格式写坏后要到用户打开才暴露 | 无 | **建议**（`workflow_validate`） |
| 分页、命名、确认、会话绑定 | 属协议装饰，配合文件读取会重复 | — | 保留在 Skill 层 |

---

## 5. 建议最小工具集（8 个）

| 工具 | 签名 | 返回 | 错误语义 | 与文件/原生 HTTP 的关系 |
| --- | --- | --- | --- | --- |
| `canvas_get` | `(session_id?=auto, target_id?, graph_id="root", detail="nodes"\|"values")` | `{state, session_id?, target_id, revision, workflow_name, path?, unsaved, scope, editable, graphs[], nodes[{id,node_type,title,position,parameters,inputs[{slot,name,type,link}],outputs}], links[{id,from{node_id,slot},to{node_id,slot}}]}` | `CANVAS_UNAVAILABLE` / `CANVAS_TARGET_AMBIGUOUS` / `CANVAS_TARGET_CHANGED` / `INVALID_RESPONSE` | **补充**：草稿不在磁盘。无参调用即今日的 `canvas_list_sessions` |
| `canvas_apply` | `(session_id, target_id, expected_revision, command_id, commands[]≤32)` | 每步 `{action,node_id,status,error?}` + 新 `revision` | `GRAPH_CONFLICT`（附当前 revision）/`CANVAS_EDIT_IN_PROGRESS`/`CANVAS_READ_ONLY`/`NODE_SOURCE_RESTRICTED`/`NODE_SOFTWARE_UNAVAILABLE`/`unconfirmed` | **补充**：浏览器 undo、widget 回调、修订 CAS |
| `workflow_publish` | `(path, content\|source_target_id, expected_revision?, mode="create"\|"save_as"\|"move"\|"delete", open=False, request_id)` | `{state, path, file_revision, sync_state, intended_file_revision?, opened}` | `FILE_CONFLICT`（附 `existing_path`）/`WORKFLOW_OPEN`/`INVALID_WORKFLOW_PATH`/`partial`/`unconfirmed` | **补充**：原生只给 `overwrite=false` 的存在性保护；本工具额外提供内容修订 CAS、`os.link` 原子落地与打开态拒绝 |
| `workflow_run` | `(source="canvas"\|"file", target_id?/path?, expected_revision?, request_id)` | `{state, task_id, request_id, submitted_revision, reused}` | `GRAPH_CONFLICT`/`ROOT_GRAPH_REQUIRED`/`CANVAS_BUSY`/`CANVAS_UNSUPPORTED`/`NODE_SOFTWARE_UNAVAILABLE`/`unconfirmed` | **包装+补充**：`/prompt` 是原生，但 UI→API 转换与幂等 ID 是服务独有 |
| `job_get` | `(task_id?\|request_id?)` | `{task_id, request_id?, state, nodes[]?, outputs[{artifact_id,node_id,media_type,filename,subfolder,type,availability}]}` | `INVALID_REQUEST`（两个都给/都不给）/`OPERATION_NOT_FOUND`/`INVALID_RESPONSE` | **包装**：`/history/{id}`、`/api/jobs/{id}`；补充产物安全引用 |
| `job_cancel` | `(task_id)` | `{task_id, state, cancel_requested}` | `CANVAS_UNAVAILABLE`（宿主不可达时无法定向取消）/`INVALID_RESPONSE` | **包装**：`/api/jobs/{id}/cancel`，比 `/interrupt` 精确 |
| `node_schema` | `(query? \| node_type?, limit=10, cursor?)` | `{count, items{node_type,title,category,addable,available}, next_cursor}` 或详情 `{node_type, source, definition, widget_order[{index,name,kind,options,default,hidden}], hidden_inputs[]}` | `NODE_NOT_REGISTERED`/`NODE_SOURCE_RESTRICTED`/`NODE_SOFTWARE_UNAVAILABLE`/`INVALID_CURSOR` | **包装 `/object_info/{class}` + 补充**：`widget_order` 是本项目独有的派生信息 |
| `workflow_validate` | `(path?, content?)` | `{ok, errors[{code, node_id?, class_type?, field?, detail}], warnings[], stats{nodes,links,max_id,max_link_id}}` | 全部以 `ok:false` 结构返回，不抛异常 | **补充**：宿主无 UI 格式校验 |

**【建议】** `workflow_run` 的 `source="file"` 分支是新增能力（现状只有在线主图，`docs/modules/workflow.md` 已把"离线提交已保存工作流"标为 2026-12-06 放弃）。若用户维持该决定，`workflow_run` 退回纯在线语义，工具总数降到 8 以内仍然成立。

---

## 6. Skill 文档大纲：`astrophoto-workflow`

目标读者是模型。目录结构（随包交付，位于 `src/astrophoto/mcp/skills/astrophoto-workflow/SKILL.md`）：

```
1  Workflow 是文件
   1.1 库根 = ComfyUI user/default/workflows，路径相对根、`/` 分隔、禁用 % : \ 与点开头段
   1.2 两种格式：前端格式（画布，可编辑、含坐标）vs API 格式（只能执行）
   1.3 默认策略：读文件 → 改文件 → 调 workflow_publish 发布；执行用 workflow_run
2  文件结构（带 3 行注释的最小骨架）
   revision/last_node_id/last_link_id/nodes/links/groups/config/extra/version
   definitions.subgraphs（只读，禁止手改）
3  坐标与链接
   3.1 pos/size 只影响观感；新节点按 (x,y) 网格排布，避免重叠
   3.2 links 是 [id, origin_id, origin_slot, target_id, target_slot]
   3.3 node.inputs[].link 与 links 必须双向一致；断开置 null
   3.4 last_link_id/last_node_id 必须大于所有已用 ID
4  widgets_values 与节点定义
   4.1 值顺序 = node_schema 返回的 widget_order，不是 object_info 的 required 顺序
   4.2 control_after_generate 占额外一位（KSampler 有 7 个值、6 个输入）
   4.3 已验证与连线互斥：变成输入的 widget 不出现在 widgets_values
   4.4 隐藏输入（unique_id、extra_pnginfo、dynprompt）不写进文件
5  常见坑（每条 1 行 + 1 行修法）
   前端/API 混用 · 子图实例 ID `72:67` · 只改 links 不改 inputs · 复制节点忘记改 ID
   · 重名工作流 · 文件被打开时写盘 · 中文路径 · 大 workflow 的截断读取
6  验证清单（发布前逐条勾）
7  错误与自恢复（见 §7 的映射表）
8  不要做什么（不手改 definitions.subgraphs、不写 API 格式进画布文件、不覆盖他人文件）
```

关键段落示例（不超过 80 行）：

```markdown
## 2 文件结构

最小可打开的工作流（`nodes` 为空也可被 ComfyUI 打开）：

{"revision":0,"last_node_id":0,"last_link_id":0,"nodes":[],"links":[],
 "groups":[],"config":{},"extra":{},"version":0.4}

新增节点时必须同步四处：`nodes[]` 追加、`links[]` 追加、两端 `link` 字段、`last_*`。

## 4 widgets_values 与节点定义（最容易错）

先查 `node_schema`，读它返回的 `widget_order`，按 index 写入值。

已验证的错位例子（本机宿主实测）：`KSampler`

    object_info.input.required 顺序：
      model seed steps cfg sampler_name scheduler positive negative latent_image denoise
    widgets_values（真实 fixture）：
      [685468484323813, "randomize", 20, 8, "euler", "normal"]
       ↑seed            ↑"randomize" = control_after_generate
                                  ↑steps=20（在第 2 位，不是第 1 位）

规则：凡是带 `control_after_generate` 的 INT widget，其后紧跟一个控制值。
不要按 `required` 顺序数位；数错的结果不是报错，而是"参数悄悄写到别的字段"。

## 5 常见坑

| 症状 | 原因 | 修法 |
| --- | --- | --- |
| ComfyUI 打开后节点全成红色 | 把 API 格式写进了画布文件 | `class_type/inputs` 只在 API 格式；画布文件要 `type/widgets_values` |
| 连线看不见 | 只改了 `links` 没改 `node.inputs[].link` | 双向同时改；断开写 `null` |
| 新节点抢了别的节点 ID | `last_node_id` 未更新 | 写完后取 `max(node.id)` 回写 |
| 报 `missing_node_type` | `type` 或 `class_type` 拼错 | 先 `node_schema(query=...)` 确认 |
| 子图里改了没生效 | 改的是实例外壳而非 `definitions.subgraphs` 内部 | 只读子图定义；实例用 `graph_id` 寻址 |
| 用户看不到改动 | 写盘不会刷新已打开的标签 | `workflow_publish(open=true)` 或提示用户重开 |

## 6 验证清单（发布前）

1. JSON 可解析，顶层键齐全；
2. 每个 `nodes[].type` 都能在 `node_schema` 找到；
3. `links` 与 `nodes[].inputs[].link` 双向一致，无悬挂 id；
4. 每个节点 `widgets_values` 长度 == `widget_order` 长度；
5. `last_node_id >= max(id)`，`last_link_id >= max(link id)`；
6. `expected_revision` 来自最后一次读取，不是记忆中的值；
7. 发布用 `mode="create"`；改名/删除前确认文件未被打开。
```

**【推断】** Skill 能替代大部分读工具，但不能替代三件事：在线草稿读取、修订 CAS、UI→API 转换。这三件必须留在工具里。

---

## 7. 错误可诊断性设计

现状已有基础：【事实】`api/errors.py` 已从 `X-AstroPhoto-Error-Code`、`X-AstroPhoto-Failure-Stage`、`X-AstroPhoto-Failure-Reason`、`X-Request-ID` 提取 `code/stage/reason_code/request_id`，并拼进错误文本；`runtime/runlog.py` 有 `mcp_call_id`/`trace_id`。缺的是**结构化**回传与**操作**字段。

【建议】统一错误对象：

```json
{"error":{"code":"GRAPH_CONFLICT","operation":"canvas_apply","stage":"check_revision",
  "observed":{"expected_revision":"…","current_revision":"…","changed_nodes":[12,15]},
  "target":{"session_id":"…","target_id":"…","path":"e2e/stack.json"},
  "recovery":"re-read canvas_get, re-apply the same commands with the new revision",
  "ids":{"command_id":"…","request_id":"…","task_id":null,"call_id":"…"}}}
```

| 失败面 | `code` | Agent 自恢复路径 |
| --- | --- | --- |
| 修订过期 | `GRAPH_CONFLICT` / `FILE_CONFLICT` | 回读拿新 revision，**重放同一批命令**（命令是幂等描述而非增量） |
| 目标歧义 | `CANVAS_TARGET_AMBIGUOUS` | `canvas_get()` 列页面 → 显式指定 |
| 页面不可用 | `CANVAS_UNAVAILABLE` | 提示用户打开 ComfyUI 页面；不重试 |
| 用户正在编辑 | `CANVAS_EDIT_IN_PROGRESS` | 等待，不重试；或改用文件路径 |
| 命令结果不明 | `state:"unconfirmed"` | `canvas_apply` 同 `command_id` 重放（不重复生效）；`job_get(request_id)` 反查 |
| 文件列表未同步 | `partial` + `WORKFLOW_SYNC_FAILED` | 刷新列表确认，**不重放**文件操作 |
| 节点不可用 | `NODE_SOFTWARE_UNAVAILABLE` / `NODE_SOURCE_RESTRICTED` | 改选可用类型或提示用户启用 Siril |
| 校验失败 | `workflow_validate.ok=false` + 每节点 `class_type` | 按 `node_id` 定位修改 |
| 宿主拒收 | 原生 `node_errors[node_id]` | 逐节点回改后重提 |

【建议】错误文本保持 `CODE: English`，但把 `observed` 放结构化字段：模型对结构化差异的定位远好于散文。

---

## 8. 上下文成本对比（真实文件实测）

| 对象 | 原始测量 | 折算 kToken（3.3 B/tok） |
| --- | --- | --- |
| `sd15_ui_workflow.json` 磁盘原文（11 节点 9 链接） | 11,552 B | ≈3.5 |
| 同文件压缩后 | 6,344 B | ≈1.9 |
| 同文件 `canvas_get` 等值（按 `describeNode` 结构、真实 `object_info` 命名重建） | **5,118 B** | **≈1.55** |
| `gallery/flux_dev_checkpoint_example.json`（3 节点，含 `definitions`） | 26,159 B / 压缩 12,035 B | ≈7.9 / 3.6 |
| `gallery/02_qwen_Image_edit_subgraphed.json`（7 节点） | 42,878 B / 压缩 20,200 B | ≈13.0 / 6.1 |
| `GET /object_info`（全量） | 2,459,186 B | ≈745 |
| `GET /object_info/{class}` | 769 B | ≈0.23 |

【事实】文件体积构成（`sd15_ui_workflow.json`）：`nodes` 5,899 B、`links` 246 B、`groups` 377 B；节点内 `properties` 占文件 7%，`definitions` 0%。模板类文件里 `definitions.subgraphs` 占 **35–41%**。
【推断】`canvas_get` 省略 `properties`/`definitions`/`size/flags/order/mode`，所以比文件小 **约 55%**（对含子图模板更小），代价是丢失 `properties.models`（模型清单）与子图定义——需要这两项时应直接读文件。
【推断】外推到 30 节点 AstroPhoto 工作流：文件 ≈31 KB（9.4 kTok），`canvas_get` ≈14 KB（4.2 kTok）。

---

## 9. 残余风险与待用户决定

| 项 | 说明 |
| --- | --- |
| 文件根目录可达性【推断】 | "文件优先"要求 Agent 与宿主同机且能读 `user/default/workflows`；远程 Agent 只能走 `/userdata`（原生 HTTP），Skill 需两条路径都给 |
| 纯文件方案的静默错误 | 场景 8、9 无任何报错信号，只能靠 `workflow_publish(expected_revision)` 兜底 |
| `widget_order` 派生逻辑 | 需覆盖 `control_after_generate`、`forceInput`、`serialize:false`、`astrophoto_*` 私有 widget（`describeNode` 已过滤 `astrophoto_` 前缀，见 `canvasActions.ts:93-95`） |
| 用户 2026-12-06 决定 | "离线提交已保存工作流"已被放弃；本报告的 `workflow_run(source="file")` 与之冲突，需用户重新裁决 |
| 真实宿主界面验收 | 全部 UI 交互结论仍需用户在真实宿主上预览确认，本报告未做界面验收 |

# Workflow 管理架构探查与重新设计

- 性质：只读探查 + 架构评估。未修改业务源码、现有测试、权威文档，未提交 Git。
- 方法：5 路并行源码审计（`evidence/report-01..05`），主 Agent 对关键结论逐条复核（✓ 标记）。
- 日期：2026-12-11。
- 标记：**【事实】** 源码/实测可直接验证；**【推断】** 由代码结构推导、未运行验证；**【建议】** 设计判断，需用户确认。

---

## 0 摘要

1. **【事实】** 今天读一个 Workflow 文件，最终是**浏览器**去调 ComfyUI 自己的 `/api/userdata`（`src/frontend/src/host/workflowActions.ts:57-59,66,83`）。磁盘文件与 Agent 在同一台机器上，却要绕 Agent → MCP → 宿主回环 HTTP → WebSocket → 浏览器 → 宿主 userdata 五跳。✓
2. **【事实】** 改一个节点参数**不落盘**（`canvasActions.ts:207-221` 是唯一写入点），落盘只有 `workflow_save`。因此"文件"和"画布"是两套真源，且各自有一套 revision 语义。
3. **【事实】** AstroPhoto 没有 Workflow 数据库表（`src/astrophoto/database/*_models.py` 无 workflow 表），也不存在 Python 侧 UI→API 转换器（`grep graph_to_prompt|graphToPrompt` 在 `src/**/*.py` 无命中）。✓
4. **【事实】** 宿主已经完整提供工作流文件的列表/读/写/不覆盖/移动/删除（`app/user_manager.py:150-470`，原子 `mkstemp` + `os.replace`，`overwrite=false` → 409），以及执行、队列、历史、事件、产物（`server.py:599-1348`）。✓
5. **【事实】** 参考实现的主流做法是"Workflow 就是文件路径"：comfy-mcp 的 42 个工具里只有 7 个和 workflow 有关，自身解析 0 行 workflow JSON；comfy-cli 直接 `json.loads(path.read_text())` 后原子写回。两者都没有文件锁。
6. **【推断】** 当前 canvas/workflow 相关实现约 3260 行，其中约 2197 行（≈67%）是为"同时管理磁盘文件与在线画布"付的账；23 个 MCP 工具中 12 个可由文件操作替代。
7. **【建议】** 推荐**方案 C：双域解耦**——文件域完全交还宿主与 Agent 的文件工具，画布域只保留"在用户眼前改图并提交执行"，两域不做自动同步。可立即删除 8 个工具与约 300 行，不新增组件、不损失现有能力闭环。若"Agent 必须在无浏览器下执行"成为确认需求，再升级为方案 B。

---

## 1 当前实现与复杂性来源

### 1.1 四类边界今天被焊在一起

需求要求区分的四类能力，在当前实现中的耦合关系：

| 能力 | 现状归属 | 是否依赖其他三类 |
| --- | --- | --- |
| ① 磁盘文件管理 | 名义上在浏览器（`workflowActions.ts`），实际调宿主 `/userdata`；`save/import` 例外，走扩展后端 `POST /canvas/workflows`（`routes.py:44-70`） | **依赖 ③**：`workflow_rename/delete` 要求"恰好一个在线页面"（`canvas/service.py:36-37`） |
| ② 内容编辑 | 只在浏览器 litegraph 内（`canvasActions.ts:207-221`） | **完全依赖 ③**，没有离线编辑路径 |
| ③ 在线画布交互 | WebSocket 桥（`host/canvas_bridge.py` + `frontend/src/host/canvasBridge.ts`） | 独立 |
| ④ 执行 | 浏览器劫持 `graphToPrompt`/`queuePrompt` 后提交（`canvasRun.ts:60-90`） | **完全依赖 ③**，无离线执行路径 |

**【事实】** 于是"读文件"被迫走 ③，"删文件"被迫等 ③ 报页面数。①④ 都不是独立能力。

### 1.2 一次节点参数修改的真实链路

`canvas_apply` + `set_parameters`，14 个逻辑步骤（详见 `evidence/report-01` §2c）：

```
Agent
 └─1 MCP tool  canvas_apply                 tools/canvas.py:110-122
     └─2 HTTP client                        mcp/api/canvas.py:47-54
         └─3 [进程边界] 宿主 MCP 监听器 127.0.0.1:8765
             └─4 回环 HTTP（同进程仍走 TCP）+ 写前 GET /status 探针 1s
                 └─5 aiohttp 路由 + 信封校验   canvas/routes.py:235-248
                     └─6 broker：command_id 去重 / 5s 票 / 10s 兜底
                         └─7 [进程边界] WebSocket → 浏览器
                             └─8 expires_at / CANVAS_BUSY
                                 └─9 target_id + graph revision 双守卫  canvasBridge.ts:175-202
                                     └─10 整批预检（widget 类型/范围/combo）canvasActions.ts:126-189
                                         └─11 真正写 widget.value（唯一写入点）canvasActions.ts:207-221
                                             └─12 onNodeParametersApplied → 预览重启
                                                 └─13 [进程边界] WS 回程 + 回执校验
                                                     └─14 异步旁路：tab cache 300ms 轮询
```

| 指标 | 数值 |
| --- | --- |
| 逻辑步骤 | 14（含 1 条异步旁路） |
| 涉及源文件 | 12 |
| 进程 | 3（Agent、宿主、浏览器渲染） |
| 跨进程往返 | ≥3（Agent→MCP、MCP→宿主 HTTP、宿主↔浏览器 WS） |
| 必须携带的标识/校验值 | 9（`session_id`/`target_id`/`expected_revision`/`command_id` + `expires_at` + 3 个内部头 + 新 `revision`） |
| Agent 前置调用 | 1–2（`canvas_list_sessions` + `canvas_get`） |

**【事实】** 终点不落盘。要落盘必须再走一次 `workflow_save`。

### 1.3 哪些复杂性是真的，哪些是自造的

| 类别 | 机制 | 判断依据 |
| --- | --- | --- |
| **真需求** | graph revision + `target_id` | 人与 Agent 共享同一可变图，没有别的办法阻止脏执行【事实】`canvasBridge.ts:65-79` |
| **真需求** | `command_id` 去重 + `unconfirmed` | 宿主 HTTP/WS 都没有服务端幂等键，断线后无法区分"没做"与"做了没回执" |
| **真需求** | `expected_file_revision`（rename/delete） | 宿主自认不对外部写者做版本检查 |
| **真需求** | `CANVAS_EDIT_IN_PROGRESS` | 1 行判断换用户半截输入不被吞 |
| **真需求** | `tab-` 缓存作用域 | 未保存草稿没有 workflow id，`wf-<id>` 无法定位（**双模型的直接产物**） |
| **自造** | 文件读取经浏览器 | 磁盘就在本机，Agent 有 fs；这一跳没有获得任何校验或权限，只增加 3 跳 |
| **自造** | 文件 CRUD 要求"只有一个在线页面" | 用画布状态给文件操作做前置条件，两域本可无关 |
| **自造** | MCP→宿主同进程仍走回环 HTTP + 写前 status 探针 | `equipment_get` 已有同实例直连先例；`verify_runtime` 已在响应头校验 |
| **自造** | 三处同构回执校验 | 同一规则在 `api/workflow.py`、`execution/service.py`、`api/canvas.py` 各写一遍 |
| **自造** | `target_id` 作为随机不透明令牌外化到 17 个 payload | "同一 graph 对象"这一内部身份被包装成协议负担 |
| **自造** | `canvas_open_subgraph` | 改变用户视线是展示性副作用，不是编辑能力 |
| **自造** | `previews/settings` 自带 revision | 显示参数互覆盖无数据风险 |
| **低性价比** | 幂等票不落盘 | 250 行机制，宿主重启后 `canvas_command_status` 一律 404 |

### 1.4 代码规模分布（`wc -l` 实测，测试不计）

| 组 | 内容 | 行数 |
| --- | --- | --- |
| 仅因在线画布存在（前端） | `canvasBridge` 289、`canvasActions` 260、`canvasRun` 113、`workflowCache` 240、`nodeResultScope` 32、`canvas` 63、`nodeSearch` 46 | 1043 |
| 仅因在线画布存在（后端） | `canvas/{service,routes,schemas}` 418、`host/canvas_bridge` 51、`mcp/tools/canvas` 138、`mcp/api/canvas` 145 | 752 |
| 按标签分层的缓存 | `node_results` tab 部分 76、`cache_sync` 30、`file_chain` tab 部分 12、`preview/routes` cache 分支 12、`preview/schemas` 6 | 136 |
| 文件/草稿同步 | `workflowActions.ts` | 146 |
| 执行回执 | `execution/*` 410、`results` 96、`workflow_files` 48、`mcp/tools/workflow` 82、`mcp/api/workflow` 116 | 752 |
| 会话登记 | `mcp/runtime/connections` 141、`discovery` 折算 47 | 188 |
| 节点调参（依赖活画布） | `preview/inspection` 155、`mcp/tools/node_tuning` 29 | 184 |
| **合计** | | **≈3260** |

**【推断】** 为"文件 + 在线画布"双模型付出的部分约 2197 行（67%）。只保留文件库 + 执行回执约 1060 行。

---

## 2 参考项目源码分析

| 问题 | comfy-mcp | comfy-cli | ComfyUI 前端 |
| --- | --- | --- | --- |
| 工具总数 | 42（`README.md:99`） | `comfy workflow` 26 子命令 | 无 MCP |
| workflow 相关 | **7** | 26 | — |
| 直读文件 | **否**，只透传 `workflow_path` | **是**，`json.loads(p.read_text())` | 否，走 `/userdata` |
| 节点级编辑工具 | **无**，只有"槽位"（`<node>.<input>`） | **有**，15 个结构化子命令 | 画布交互 |
| 输入 schema 校验 | 无（`schemas/workflow.json` 是**输出信封**） | 编辑时用 CQL Graph 逐字段查 | zod |
| 依赖运行中的 ComfyUI | 是 | 部分（`slots/validate/run` 需 `/object_info`） | 是（自身是客户端） |
| 文件锁 | 无 | 无（只有 tmp+`os.replace`） | — |
| 幂等/版本 | 无 request_id；`--base-version` 是调用者自说自话 | op_id 幂等 + LWW 因果戳 | 无 |

关键证据：

- comfy-mcp 的架构铁律是"薄包装、禁止 HTTP 客户端"：`reference/comfy-mcp/AGENTS.md:30-35`；`run_workflow` 只把路径交给 `comfy run --workflow`（`server.py:4352-4362,4480-4492`）。
- comfy-mcp 把"建图"交给 Agent 写 JSON + `validate_workflow` 预检，并**逐条列出校验盲区**（`server.py:13976-14005`）。
- comfy-cli 的编辑是"领域 op + 原子写"（`workflow_ops.py:1-60`、`workflow_edit.py:162-203`），不是 JSON Patch；`--base-version` 默认 0 无人校验（`workflow_edit.py:44-46`）。
- 两个项目**都没有** Workflow 文件锁；并发写靠"最后写赢"，只在能收敛的地方做冲突上报。

**【事实】** comfy-mcp 的 42 个工具能压住，靠三件事：多动作合一（`job(action=...)`）、工具描述一行 + 握手 `INSTRUCTIONS` 一次性下发（`instructions.py:1-267`）、把通用 JSON 编辑整体交还 Agent。

**【建议】** 可借鉴的三条：① "Workflow 就是一个文件路径"的对外契约；② 只暴露"槽位"抽象而非全套建图原语；③ 校验前置且"无效是正常返回、不抛异常"。

**【限制】** 参考实现不为 AstroPhoto 解决执行转换问题：comfy-cli 为此自带 3322 行 `workflow_to_api.py` Python 移植（`workflow_to_api.py:1-20`），这是"无浏览器执行"的真实价格标签。

---

## 3 ComfyUI 原生能力

### 3.1 已提供，AstroPhoto 无须重复实现

| 能力 | 入口 | 关键限制 |
| --- | --- | --- |
| 列文件 | `GET /api/userdata?dir=workflows&recurse&full_info` | 无排序保证 |
| 读文件 | `GET /api/userdata/{file}` | 原始字节，无 schema 校验 |
| 写/覆盖 | `POST /api/userdata/{file}` | 原子 `mkstemp`+`os.replace`（`app/user_manager.py:400-408`），**无锁无 ETag**，last-write-wins ✓ |
| 新建不覆盖 | `POST ...?overwrite=false` → 409 | 仅存在性检查 ✓ |
| 移动/删除 | `POST .../move/{dest}`、`DELETE` | 无回收站 |
| 路径安全 | `get_request_user_filepath` 双向 `commonpath`（`app/user_manager.py:72-103`） | 相对用户根 |
| 节点定义 | `GET /api/object_info[/{class}]` | 实测全量 **2,459,186 B**（✓），单类型 769 B；单节点异常静默跳过 |
| 提交执行 | `POST /api/prompt` | **只吃 API 格式**，至少一个输出节点 |
| 队列/中断 | `/api/queue`、`/api/interrupt`、`/api/free` | — |
| 任务/历史 | `/api/jobs`、`/api/jobs/{id}`、`/api/history/{id}` | history 仅内存，上限 10000 |
| 事件 | `/ws?clientId=` | 只发给提交时的同 `clientId` |
| 产物 | `/view?filename&subfolder&type` | 需自行拼 URL |

### 3.2 未提供（必须自行解决）

| 缺口 | 说明 |
| --- | --- |
| **UI→API 转换** | 唯一实现是浏览器 `graphToPrompt`（`FE/utils/executionUtil.ts:63-215`）；宿主 Python 侧无实现 ✓。`POST /prompt` 只读扁平 `{class_type, inputs}`（`execution.py:1176-1347`） |
| **UI 格式校验** | 宿主只在 API 格式提交时校验；UI 文件写坏后要到用户打开才暴露 |
| **文件变更通知** | 无 watcher、无事件；前端只在启动/恢复/侧栏刷新时比对 `modified`+`size`，且**显式跳过当前活动标签**（`FE/.../workflowStore.ts:440-470`）✓ |
| **`/api/workflows`（comfy-agent）** | 契约存在（`app/agent_host.py:1-31`），但本机 wheel 未安装：实测 `GET /api/workflows` → **404** ✓，`/features` 无 `agent` 键。**不可依赖** |

### 3.3 由此推出的边界结论

**【事实】** ①②（文件管理、内容编辑）可以完全独立于 ③④。
**【事实】** ④（执行）**不能**独立于 ③，除非补一个 Python UI→API 转换器——这是整个架构里唯一真正的技术约束。

---

## 4 必要性审计

完整逐项表见 `evidence/report-04-necessity-audit.md`（覆盖 50+ 机制、23 个工具逐个判定）。此处给关键项与反事实。

### 4.1 关键项

| 当前机制 | 解决的问题 | 实际触发场景 | 移除后影响 | 更简单替代 | 建议 |
| --- | --- | --- | --- | --- | --- |
| 文件读取经浏览器 | 复用前端 `userdata` 封装 | 每次 `workflow_get` | 无（Agent 可直读磁盘） | `read file` 或 `GET /api/userdata/{file}` | **删除整条路径** |
| 文件操作要求单页面 | 防"文件被打开时改名/删除" | rename/delete | 失去打开态保护 | CAS 发布 + 打开态可选提示 | **降为可选** |
| graph revision | 防脏执行 | 每次 apply/run/save | 结果与眼前画布不符 | 无（保留） | **保留** |
| file revision | 防覆盖用户改动 | rename/delete | 静默覆盖 | 无（保留） | **保留** |
| `target_id` 随机令牌 | 区分同 session 内不同图 | 切标签/子图 | 跨图误写 | `(session, path, graph_id)` 短标识 | **简化** |
| 写前 `GET status` 探针 | 提前确认实例身份 | 每次非 GET | 少一层时序保证（`verify_runtime` 已覆盖） | 删 ✓ `api/http.py:137-139` | **删除** |
| 三处回执校验 | 各层独立定位 | `workflow_run` | 一处漏校验即漂移 | 只留对外一层 | **合并** |
| `canvas_open_subgraph` | 切换用户视图 | 子图 | 子图仍可按 `graph_id` 寻址 | 并入 `canvas_get` | **删除** |
| tab cache 300ms 轮询 | 未保存草稿的预览目录回收 | 页面常开 | 缓存泄漏 | 事件驱动 + 5s 兜底 | **简化** |
| 幂等票不落盘 | — | 宿主重启 | `command_status` 一律 404，Agent 只能盲重试 | 落盘最近 N 条 | **简化（当前是缺陷）** |
| `workflow_import` | 发布原生图 | 导入 | 与 save 重叠 | 合并 | **合并** |
| `artifact_get` | 产物安全引用 | 取结果 | 可并入 status | 合并 | **合并** |

### 4.2 反事实：删掉会发生什么

| 假设 | 可删代码 | 失去的能力 | 是否可接受 |
| --- | --- | --- | --- |
| (i) 完全去掉在线画布 | ≈1678 行（44%） | 未保存草稿的读写/运行、参数即时预览、子图导航、连线合法性校验、用户"所见即所改" | **取决于产品**（见 §9 D1） |
| (ii) 修订号改文件锁 | ≈120 行 | **无效**：锁挡不住 ComfyUI 原生 Ctrl+S，扩展无法参与宿主前端写盘 | **不可行** |
| (iii) 去掉幂等 request_id | ≈130 行 | run 侧几乎无损失（`prompt_id` 本身就是持久键）；文件侧失去唯一确认手段 | **部分可行** |
| (iv) tab 缓存改工作流级 | ≈422 行 | 未保存草稿的预览与结果；同文件双标签独立缓存 | **取决于产品** |

**【事实】** (ii) 是本次审计最重要的否定结论：**文件锁无法替代 revision**，因为宿主前端会不经扩展直接写同一个文件。

### 4.3 工具面

23 个（workflow 12 / canvas 9 / node 2，✓ 实测）。可按以下方式压到 7–8 个：

- **下线 8 个**：`workflow_list`、`workflow_get`、`workflow_new`、`workflow_save`、`workflow_import`、`workflow_rename`、`workflow_delete`、`canvas_open_subgraph`。
- **合并 4 个**：`canvas_find_nodes`→`canvas_get`、`node_describe`→`node_schema`、`canvas_list_sessions`→`canvas_get()`、`canvas_command_status`→`canvas_apply` 的 `command_id` 重放。
- **重命名/合并 3 个**：`workflow_status`+`artifact_get`→`job_get`；`workflow_cancel`→`job_cancel`；`node_search`→`node_schema`。
- **保留**：`canvas_get`、`canvas_apply`、`workflow_open`（可选）、`workflow_run`、`job_get`、`job_cancel`、`node_schema`，加可选的 `workflow_publish`（CAS）。

---

## 5 三种候选方案

三个方案在"谁拥有 Workflow"与"怎么执行"上不同，不是同一设计的裁剪版。

---

### 方案 A：纯文件（零 Workflow 业务）

**核心思想**：Workflow 就是 `user/default/workflows/*.json`。Agent 用自带的文件工具读写；执行由用户在 ComfyUI 里打开后点运行。AstroPhoto 不为 Workflow 提供任何专用接口。

**架构与数据流**

```
Agent ──(read/write)──> user/default/workflows/*.json   ← 唯一事实源
                                │
                                └──(用户手动)──> ComfyUI 画布 ──> 队列 ──> 输出
MCP（仅保留 library/equipment/projects/status）     扩展后端（无 workflow 模块）
```

| 项 | 内容 |
| --- | --- |
| 唯一事实源 | 磁盘文件 |
| 工具 | **0 个**；ComfyUI 的 `/api/userdata` 作为远程 Agent 的等价入口 |
| 删除 | `workflow/canvas/*`、`workflow/execution/*`（除产物读取）、`host/canvas_bridge.py`、`workflow_files.py`、`mcp/tools/{workflow,canvas,node_tuning}.py`、`mcp/api/{workflow,canvas}.py`、前端 `src/host/{canvas*,workflow*,nodeSearch,nodeResultScope}.ts`、23 个工具 |
| 新增 | 一份 Skill 文档（≈200 行）+ 节点 schema 的获取方式说明（`GET /api/object_info/{class}`） |
| 规模 | **净减 ≈2100 行**，工具 23→0 |
| 一致性/并发 | Agent 写文件用 fs 自身的原子替换（写临时文件 + rename）；无 CAS，两 Agent 并发 = last-write-wins |
| 异常 | JSON 解析错误、UNKNOWN class_type 只能靠用户打开时发现 |
| 支持 | 1、2、3、4、5、6、7 |
| 不支持 | 8（无法感知打开态）、9（静默丢失更新）、10（无执行） |

**迁移**：删除面大但都是整文件删除；风险集中在"用户和 Agent 的工作流体验断裂"，不在技术。

---

### 方案 B：文件为源 + 最小执行/校验服务（5 个工具）

**核心思想**：Agent 负责一切内容编辑；服务只补三件 Agent 做不到的事——**节点 schema 的 widget 顺序**、**UI→API 转换**、**任务与结果**。

**架构与数据流**

```
Agent ──read/write──> workflow.json  ──(validate)──> workflow_check
   │                        │
   └───────────────────────>└── workflow_run(path) ──> [UI→API 转换器] ──> POST /api/prompt
                                                                              │
                                                          job_get <── /api/history|/api/jobs
```

| 项 | 内容 |
| --- | --- |
| 唯一事实源 | 磁盘文件 |
| 工具（4+1） | `node_schema(query\|type)`、`workflow_check(path\|content)`、`workflow_run(path)`、`job_get`、`job_cancel`；可选 `workflow_publish`（修订 CAS） |
| 新增组件 | **Python UI→API 转换器**（widget 顺序映射、links、`mode` mute/bypass、UI-only 节点跳过、子图展平、`__value__` 包装）。参考 comfy-cli 的 3322 行移植，裁剪后约 700–1000 行 |
| 删除 | 整个 canvas 编辑链（≈1678 行）、8 个文件工具、tab 缓存 |
| 规模 | 净减 ≈900–1200 行，但**新增一个需跟随上游前端变化的组件** |
| 一致性/并发 | 文件写 + 可选 `workflow_publish(expected_revision)` CAS；执行按 `prompt_id` 幂等 |
| 异常 | 转换器的错误必须能定位到 node_id；`workflow_check` 覆盖 UI 格式的结构错误 |
| 支持 | 1–7、9（带 CAS）、10（核心优势：无浏览器也能跑） |
| 不支持 | 8（无画布可探测）、在线协同编辑（彻底放弃） |

**迁移**：先在旁路实现转换器并用现有 `tests/integration` 的图做等价性验证，再切 `workflow_run` 的实现，最后删画布链。

---

### 方案 C：双域解耦（文件域原生 + 画布域保留）

**核心思想**：不消灭在线画布，而是把它降级为**只做"在用户眼前改图并提交执行"的适配器**；文件域完全交还宿主与 Agent，两域之间**不做自动同步**，边界由操作语义显式声明。

**架构与数据流**

```
                       ┌──────────── 文件域（唯一持久化事实源）────────────┐
Agent ──read/write──>  │ user/default/workflows/*.json                    │
                       │ 远程场景：原生 /api/userdata（overwrite=false 409）│
                       └───────────────────┬─────────────────────────────┘
                                           │ 用户打开 / Agent 显式 workflow_open
                                           ▼
                       ┌──────────── 画布域（临时编辑会话，自有 revision）──┐
                       │ litegraph 图 ── canvas_apply（CAS）──> graph      │
                       │ graph ── graphToPrompt（浏览器）──> POST /api/prompt│
                       └───────────────────┬─────────────────────────────┘
                                           ▼
                                  job_get / job_cancel（宿主 /api/jobs、/api/history）
```

| 项 | 内容 |
| --- | --- |
| 唯一事实源 | **文件域**为持久化真源；画布域只在"当前会话"内是真源，退出即失效 |
| 工具（7+1） | `canvas_get`、`canvas_apply`、`workflow_open`、`workflow_run`、`job_get`、`job_cancel`、`node_schema`；可选 `workflow_publish`（原子不覆盖 + 打开态提示 + 可选 CAS） |
| 删除 | `workflow_list/get/new/save/import/rename/delete`、`canvas_open_subgraph`、`canvas_list_subgraphs`、`canvas_find_nodes`、`canvas_command_status`、`node_search/describe`（合并）；扩展后端 `POST /canvas/workflows`（`routes.py:44-70`）、`host/workflow_files.py`、`workflowActions.ts`；`workflowCache` 轮询简化 |
| 规模 | **净减 ≈300–450 行**，工具 23→7/8 |
| 一致性/并发 | 文件域：fs 原子写；可选 CAS（`expected_revision` = 内容 SHA-256）。画布域：现有 graph revision + command_id 幂等，**语义不变** |
| 异常 | 文件域错误直接来自 fs/JSON；画布域沿用现有错误码 |
| 支持 | 1、2、3、4、5、6、7、10；8（仅"可选提示"，不阻断）；9（仅在有 `workflow_publish` 时） |
| 不支持 | 文件与画布的双向自动同步（这是**有意放弃**，不是遗漏） |

**迁移**：三批删除，每批可独立验证：① 删 8 个文件工具与扩展写路径 → ② 合并非画布工具 → ③ 简化 tab cache。全程不改 `canvas_apply` 语义，风险最低。

---

## 6 统一场景推演

调用次数为"最省事的正确做法"；上下文按 3.3 B/token 折算。

| # | 场景 | A 纯文件 | B 文件+服务 | C 双域解耦 | 现状 |
| --- | --- | --- | --- | --- | --- |
| 1 | 查找并读取 | `ls`+read = **2**，3.5 kTok | 同 A = **2** | 同 A = **2**（或 `workflow_open` 让用户在界面看） | `workflow_list`+`workflow_get` = **2–3**，经 3 跳 + 浏览器 |
| 2 | 从零创建 | `node_schema`×N + write = **3–5** | 同 A + `workflow_check` = **4–6** | 同 A = **3–5** | `node_search`+`node_describe`+`canvas_get`+`canvas_apply` = **4–6**，且必须开页面 |
| 3 | 改一个参数 | read + schema + edit = **3** | 同 A = **3** | 同 A = **3** | `canvas_get`+`canvas_apply` = **2**（线上）/ **2**（文件需 save 再加 2） |
| 4 | 加节点重连 | schema + read + edit(5 处) + read = **4** | 同 A = **4** | 同 A = **4** | `node_search`+`canvas_get`+`canvas_apply` = **3**（有连线合法性校验） |
| 5 | 删节点修连接 | read + edit + read = **3** | 同 A + check = **4** | 同 A = **3** | **3** |
| 6 | 复制/改名/删除 | `cp`/`mv`/`rm` = **1–2** | 同 A = **1–2** | 同 A，或 `workflow_publish` = **1** | `workflow_get`+操作 = **2**，且要求单页面 |
| 7 | 用户在 ComfyUI 查看 | 用户自己点 = **0** | **0** | `workflow_open` = **1** | `workflow_open` = 1（现状可用） |
| 8 | 文件已被打开且有未保存修改 | **不支持**（静默覆盖风险） | **不支持** | **可探测**（`canvas_get` 查 path = +1），提示用户 | **支持**（rename/delete 拒绝；save 另存不覆盖） |
| 9 | 两个 Agent 同时改 | **静默 lost update** | `workflow_publish(expected_revision)` = 失败可诊断 | 有 `workflow_publish` 时同 B | **支持**（file revision，但只覆盖 rename/delete） |
| 10 | 改完执行并按错误回改 | **不支持** | `workflow_run`→`job_get`→edit→run = **4–7** | 同 B，但需先 `workflow_open` 让图进画布 = **5–8** | `canvas_get`+`workflow_run`+`workflow_status` = **3–5** |

**【事实】** 纯文件在 6/10 场景不劣于现状；劣化的 4 项恰好是场景 8、9、10 与 4 的连线合法性——它们就是"服务必须保留的最小职责"。

**【推断】** 方案 C 在场景 3/4 上比现状多 1–2 次调用（读文件 vs 读画布），但少 3 跳网络、少 4 个标识、不需要页面在线。对 Agent 而言，**心智成本**下降远大于调用次数上升。

---

## 7 横向对比

| 维度 | A 纯文件 | B 文件+最小服务 | C 双域解耦 | 现状 |
| --- | --- | --- | --- | --- |
| 新增代码 | 0（仅 Skill） | ≈700–1000（转换器）+ 4 工具 | ≈0（+可选 publish） | — |
| 删除代码 | ≈2100 | ≈1678 + 8 工具 | ≈300–450 + 8 工具 | — |
| 净规模 | **−2100** | −900~−1200 | **−300~−450** | 基线 3260 |
| 新增组件 | 无 | 1 个（需跟随上游） | 无 | — |
| 工具数 | 0 | 4–5 | 7–8 | 23 |
| 唯一事实源 | 文件 | 文件 | 文件（画布仅会话态） | 文件 + 画布（双源） |
| 依赖浏览器 | 否 | 否 | **仅执行时** | 全部 |
| 执行 | 用户手动 | 服务直提 | 浏览器转换 | 浏览器转换 |
| 并发保护 | 无 | CAS | 画布 CAS + 可选文件 CAS | 两套 revision |
| 场景覆盖 | 7/10 | 9/10 | 9/10（8 为提示级） | 10/10 |
| 迁移风险 | 高（体验断裂） | 中（新组件正确性） | **低（分批删除）** | — |
| 维护成本 | 最低 | 中（转换器跟上游） | 低 | 高 |

---

## 8 推荐

### 8.1 推荐方案 C，并把 A 作为它的第一阶段

**理由（按用户优先级）**

1. **简单性**：C 删掉的是"机械复杂度"——文件操作经浏览器、两套 revision 语义同时出现在一个工具签名里、8 个只做转发的工具；保留的是"语义复杂度"——人机共享可变图的 CAS。A 更简单，但要放弃执行闭环。
2. **文件优先**：C 让文件成为唯一持久化真源，`workflow_get/save/import` 这些"把文件当远端资源"的抽象整体消失。
3. **低耦合**：C 之后文件域不依赖 MCP、不依赖前端、不依赖宿主内部实现；只有画布域依赖 WebSocket 桥，而这是它自身的实现手段。
4. **原生复用**：C 的每一项文件能力都能映射到宿主 `/userdata` 的既有语义（`overwrite=false` 409 ↔ 不覆盖发布）。
5. **Agent 易用性**：7 个工具、单一事实来源、失败即 JSON/fs 错误，不需要理解 `target_id`/`session_id`/`expires_at` 才能改一个参数。
6. **不取消产品能力**：C 完整保留在线协同编辑与即时预览，符合"不擅自取消已有能力"。

**不推荐 A 作为终态**：`report-05` 场景 10 是天文工作流的核心回路（调参 → 跑 → 看结果 → 再调），A 把它整个交给用户手动，等于让 Agent 只做半个工作。

**不推荐 B 作为第一步**：转换器是唯一需要"追随上游前端实现"的组件，先把文件域解耦、观察真实需求，再决定是否付这笔钱。

### 8.2 建议实施顺序（本次不实施）

| 阶段 | 内容 | 可删/可改 | 验证 |
| --- | --- | --- | --- |
| 0 | 快赢，与架构无关：删写前 status 探针、合并三处回执校验、删 `canvas_open_subgraph`、回执落盘 | ≈−100 行，工具 23→22 | 现有 `tests/mcp/domains/workflow`、`tests/integration/test_canvas_api.py` |
| 1 | 文件域解耦：删 8 个文件工具 + 扩展 `POST /canvas/workflows` + `workflow_files.py`，Agent 直读直写；可选 `workflow_publish` 兜底 | ≈−300 行，工具 23→15 | 新增"文件 + 打开态提示"契约测试 |
| 2 | 工具收敛：合并 `node_search/describe`、`canvas_list_sessions/find_nodes`、`status/cancel/artifact` | 工具 15→8 | 契约测试改签名 |
| 3 | 简化 tab cache（事件驱动 + 5s 兜底）或按产品决定保留/删除 | ≈−200 行 | 预览链路回归 |
| 4（可选） | 若确认"无浏览器执行"是需求，再引入 B 的转换器，`workflow_run(source="file")` | +700–1000 行 | 与浏览器 `graphToPrompt` 的等价性用例 |

### 8.3 无论选哪个方案都应保留的机制

`expected_file_revision`（防覆盖）· graph revision（防脏执行）· `unconfirmed` + `command_id` 去重（协议缺口无替代）· `workflow_open` 复用 `activeState`（防草稿丢失）· `tab-` 缓存作用域（未保存草稿的唯一身份）· `formal_processing` 发布锁（防半写读取）· `CANVAS_EDIT_IN_PROGRESS` · 实例边界头。

---

## 9 需要用户决定的产品能力与架构方向

| # | 决策 | 选项 | 影响 |
| --- | --- | --- | --- |
| D1 | **在线画布编辑是否保留** | 保留（→ C）／只保留执行（→ B）／全部删除（→ A） | 决定 2197 行与 9 个工具的存废；决定"Agent 与用户在同一个图上协作"是否是产品 |
| D2 | **执行是否必须脱离浏览器** | 必须（→ 需 B 的转换器）／不必须（→ C 足够） | 决定是否新增 700–1000 行、需跟随上游前端 |
| D3 | **Agent 与宿主是否同机** | 同机（文件工具即可）／可能远程（必须走 `/userdata`） | 决定文件域走 fs 还是原生 HTTP |
| D4 | **并发保护级别** | 无／`workflow_publish(expected_revision)` CAS／文件锁 | 文件锁已证明不可行（挡不住 Ctrl+S），只剩前两项 |
| D5 | **未保存草稿的预览缓存是否保留** | 保留（→ 保留 tab cache）／只对已保存工作流预览（→ 省 422 行） | 决定"边改边看"能力 |
| D6 | **Agent 是否需要编辑子图内部** | 需要／只需要主图 | 决定 `graph_id` 寻址与 24 层路径逻辑是否保留 |
| D7 | **"离线提交已保存工作流"是否解禁** | 解禁（与 2026-12-06 决定冲突）／维持放弃 | 与 D2 绑定 |
| D8 | **历史版本库 / 用途索引**是否仍要做 | 做／不做 | 做则需新的持久层，与"文件是唯一事实源"冲突，需重新设计 |

---

## 10 证据与核验说明

### 10.1 本报告复核过的关键断言（✓）

| 断言 | 核验方式 | 结果 |
| --- | --- | --- |
| 无 Python UI→API 转换器 | `grep -rn "graph_to_prompt\|graphToPrompt" src/**/*.py` | 无命中 ✓ |
| `host/canvas_run.py` 不存在 | `ls src/astrophoto/host/` | 仅 14 个文件，无 canvas_run ✓ |
| 工具数 12/9/2 | `grep -c "@server.tool"` | 12/9/2 ✓ |
| 文件读取发生在浏览器 | 读 `workflowActions.ts:57-59,66,83` | `getUserData` / `listUserDataFullInfo` ✓ |
| 宿主写盘原子且可 409 | 读 `app/user_manager.py:393-408` | `overwrite=false` → 409；`mkstemp`+`os.replace` ✓ |
| 活动标签不感知外部改动 | 读 `FE/.../workflowStore.ts:440-470` | `if (isActiveWorkflow) return` ✓ |
| 300ms 轮询存在 | `grep setInterval workflowCache.ts` | `:200` ✓ |
| 写前 status 探针 | 读 `mcp/api/http.py:137-139` | `timeout=1.0` ✓ |
| `/api/workflows` 不可用 | `curl` 本机 8188 | 404；`/features` 无 agent 键 ✓ |
| `/object_info` 体积 | `curl -w %{size_download}` | 2,459,186 B ✓ |
| 无 workflow 数据库表 | 遍历 `__tablename__` | 无 workflow 表 ✓ |

### 10.2 子报告中的修正与保留意见

- `report-01` 指出任务清单里的 `host/canvas_run.py` 实际不存在，提交逻辑在 `frontend/src/host/canvasRun.ts`。✓ 确认。
- `report-01` 给出"14 步 / 12 文件 / 3 进程 / ≥3 往返 / 9 标识"，本报告直接采用；其中"跨进程"按严格定义计 3 次，MCP→宿主为同进程回环 TCP，已在表中注明。
- `report-04` 的"双模型占 67%"是**估算**（按函数边界取份额，非行数平摊），用于量级判断，不宜当作精确指标。
- `report-05` 的上下文对比（`canvas_get` 5.1 KB vs 文件 11.5 KB）依赖"按 `describeNode` 结构重建"的折算，属**推断**，不是两个真实响应的对比。
- `report-02` 的 comfy-cli 参照提供的是"无浏览器执行"的价格标签（3322 行移植），不代表 AstroPhoto 必须照抄其全部边界。
- 所有子报告均未运行测试、未在真实宿主执行写操作。

### 10.3 未覆盖

真实宿主界面验收（需用户预览）· 远程 Agent 场景实测 · `comfy-agent` wheel 的 `/api/workflows` schema（未安装）· 多用户 `comfy-user` 行为 · 上游前端 `graphToPrompt` 未来变更的影响面。

---

## 附：证据文件

| 文件 | 内容 |
| --- | --- |
| `evidence/report-01-current-implementation.md` | 模块清单、6 条调用链、状态清单、数据归属、统计、逐层删除影响 |
| `evidence/report-02-reference.md` | comfy-mcp / comfy-cli / 前端源码分析、复杂度控制手段、可借鉴与局限 |
| `evidence/report-03-native.md` | `/userdata`、`/prompt`、`/object_info`、格式差异、执行与结果、前端文件关系、宿主 agent 契约 |
| `evidence/report-04-necessity-audit.md` | 50+ 机制必要性表、23 工具逐个判定、4 组反事实推演、高风险点 |
| `evidence/report-05-agent-ux.md` | 工具面评估、10 场景调用序列、最小能力清单、8 工具设计、Skill 大纲、错误契约、上下文实测 |

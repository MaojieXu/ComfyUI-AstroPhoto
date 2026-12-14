# report-03：ComfyUI 宿主与官方前端已提供的工作流能力

审计日期：2026-12-11
审计范围（只读）：宿主根目录 `C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0`（`server.py`、`folder_paths.py`、`execution.py`、`app/`、`comfy_api/`、`comfy_execution/`），参考前端 `custom_nodes/ComfyUI_AstroPhoto/reference/ComfyUI_frontend/src`。
路径约定：宿主源码路径相对宿主根；前端路径以 `FE/` 前缀指代 `reference/ComfyUI_frontend/src`。
标注约定：【已验证事实】= 读过源码或实测响应确认；【分析推断】= 由已读代码推断、未实测；【设计建议】= 给 AstroPhoto 的取舍建议，不是宿主行为。

实测环境：宿主进程 `main.py --cpu --listen 127.0.0.1 --port 8188`（无 `--enable-agent`），仅使用 GET 请求，未写入任何宿主文件。

## 0. 结论摘要

1. 工作流文件的存储、列表、读取、覆盖、不覆盖（409）、删除、重命名全部由宿主 `/api/userdata` 提供；宿主没有"工作流库"概念，只有"用户文件"，也无并发/版本控制。
2. UI Workflow → API prompt 的转换只存在于前端 `graphToPrompt`；宿主只接受扁平的 `{class_type, inputs}` 字典，可直接由外部程序构造，节点约束的唯一权威来源是 `/api/object_info`。
3. 执行、队列、历史、事件、结果取回均已有原生接口（`/api/prompt`、`/api/queue`、`/api/history`、`/api/jobs`、`/ws`、`/view`）。
4. 已打开标签与磁盘文件之间**没有**版本号、ETag、文件监听或变更事件；宿主不会通知外部修改。
5. `comfy-agent` wheel 未安装，`/api/agent`、`/api/workflows` 在本机返回 404，仅存在契约（`app/agent_host.py:1-31`）。

---

## 1. Workflow 文件的存储：`/userdata` 是唯一通道

### 1.1 目录归属与路径映射

- 【已验证事实】用户数据根是 `<base_path>/user`：`folder_paths.py:73`（`user_directory = os.path.join(base_path, "user")`），读取入口 `get_user_directory()` `folder_paths.py:155-156`，可被 `set_user_directory()` 改写 `folder_paths.py:158-160`（`--base-directory`）。
- 【已验证事实】HTTP 可见的用户目录是 `user/<user_id>`：`get_public_user_directory()` `folder_paths.py:200-225`；系统用户以 `__` 前缀标记且对 HTTP 完全隐藏（`SYSTEM_USER_PREFIX` `folder_paths.py:166`，返回 `None` 于 `folder_paths.py:223-224`）。
- 【已验证事实】用户身份来自 `comfy-user` 请求头，且仅在 `--multi-user` 时生效；未启用多用户时固定为 `default`：`app/user_manager.py:59-70`，`app/user_manager.py:52-53`（`self.users = {"default": "default"}`）。
- 【已验证事实】`workflows/` 子目录本身不由宿主创建，也没有任何"工作流库"的概念：宿主只在启动时确保 `user/` 根存在（`app/user_manager.py:37-42`）。`workflows/` 目录由第一次写入时创建（见 1.3 的 `create_dir` 行为）。
- 【已验证事实】路径拼接与穿越防护：`get_request_user_filepath()` `app/user_manager.py:72-103`——先 `parse.unquote`（`%` 存在时，`:90-91`），再 `os.path.abspath(os.path.join(user_root, file))`，用双向 `commonpath` 约束不允许离开 `user_root`（`:94-96`）与 `user/` 根（`:85-86`）；`create_dir=True` 时自动 `makedirs` 目标文件的父目录（`:98-101`）。
- 【已验证事实】实测映射：`GET /api/userdata?dir=workflows&recurse=true` 返回 `[]`、HTTP 200，说明磁盘上已存在 `user/default/workflows`（目录不存在时该端点返回 404，见 `app/user_manager.py:180-183`）。当前该目录为空。

### 1.2 读：两个列表端点 + 一个文件端点

- 【已验证事实】`GET /userdata?dir=&recurse=&full_info=&split=`：`app/user_manager.py:150-212`。`dir` 必填，缺失 400（`:178-179`），非法 403（`:181-182`），目录不存在 404（`:184-185`）；`full_info=true` 时每条记录含 `path/size/modified/created`（`app/user_manager.py:27-32`，毫秒时间戳）。
- 【已验证事实】`GET /v2/userdata?path=`：`app/user_manager.py:214-318`，一次返回该目录下所有文件与子目录（`name/type/path/size/modified`），目录在前、按名称小写排序（`:311`）；目标不存在时若等于用户根返回 `[]`，否则 404（`:283-291`）。
- 【已验证事实】`GET /userdata/{file}`：`app/user_manager.py:334-362`。返回 `web.FileResponse` 原始字节；`Content-Type` 由 `mimetypes.guess_type` 推测（`:345`），危险类型（html/js/css/svg/xml）降级为 `application/octet-stream`（`:354-356`，判定表见 `folder_paths.py:283-306`），并统一加 `Content-Disposition: attachment` 与 `X-Content-Type-Options: nosniff`（`:356-362`）。唯一例外是用户根下的 `user.css`（`:348-352`）。
- 【已验证事实】前端读取该端点时按文本处理，不依赖 Content-Type：`FE/stores/userFileStore.ts:96-113`（`await resp.text()`）。

### 1.3 写：原子替换、可选不覆盖、无并发控制

- 【已验证事实】`POST /userdata/{file}`：`app/user_manager.py:364-424`。请求体为**原始字节**（`await request.read()`，`:401`），不解析 JSON、不校验扩展名、不限制内容类型；落盘方式为同目录 `tempfile.mkstemp` + `os.replace`（`:403-408`），即原子替换。
- 【已验证事实】覆盖语义由查询参数决定：`overwrite=false` 且文件已存在返回 409（`:394-398`）；`full_info=true` 时返回写入后的 `path/size/modified/created`（`:413-421`）。
- 【已验证事实】没有并发保护：无锁、无 `ETag`/`If-Match`、无"上次 mtime"前置条件，行为是最后一次 `os.replace` 获胜（last-write-wins）。同时在线程/协程层面 `request.read()` 到 `replace` 之间无互斥。
- 【已验证事实】唯一的写入大小限制是 aiohttp 全局 `client_max_size`：`server.py:294-295`（`args.max_upload_size * 1024 * 1024`），默认 100 MB（`comfy/cli_args.py:68`）。
- 【已验证事实】`DELETE /userdata/{file}` 返回 204：`app/user_manager.py:427-435`；`POST /userdata/{file}/move/{dest}` 同样支持 `overwrite`/`full_info`，返回 200：`app/user_manager.py:437-470`。
- 【分析推断】因此格式限制完全在前端：JS 侧工作流固定为 `.json`（见 6.1），而宿主允许把任意字节写进 `workflows/` 下的任意名字。

### 1.4 与执行无关

- 【已验证事实】宿主没有任何端点把"工作流文件"与"执行"关联：`/prompt` 只接收 API prompt（`server.py:1164-1246`），没有 "queue this workflow file" 路由。在宿主源码中检索 `workflows/` 只命中 `app/custom_node_manager.py` 的示例模板逻辑（`app/custom_node_manager.py:96-137`）。

---

## 2. 原生 HTTP 接口清单与语义

- 【已验证事实】所有 `self.routes` 中的路由都会被复制一份到 `/api` 前缀：`server.py:1336-1348`，因此下表每个路径在 `/X` 与 `/api/X` 下都可用（实测 `GET /api/object_info` 200）。

| 端点 | 方法 | 关键请求 | 关键响应 | 错误 | 证据 |
|---|---|---|---|---|---|
| `/prompt` | POST | `prompt`(必填)、`number`、`front`、`prompt_id`(UUID)、`client_id`、`extra_data`、`partial_execution_targets`、`workflow_metadata`(≤256B) | `{prompt_id, number, node_errors}` | 400 `{"error":{type,message,details,extra_info},"node_errors":{}}`；`no_prompt` / `invalid_prompt_id` / 校验失败 | `server.py:1164-1246`，`server.py:83-111` |
| `/prompt` | GET | — | `{exec_info:{queue_remaining}}` | — | `server.py:839-841`，`server.py:1393-1399` |
| `/queue` | GET | — | `{queue_running:[],queue_pending:[]}`（已剥离敏感 extra_data） | — | `server.py:1156-1162` |
| `/queue` | POST | `{clear:true}` 或 `{delete:[prompt_id]}` | 200 空体 | — | `server.py:1248-1260` |
| `/history` | GET | `max_items`、`offset` | `{prompt_id: {prompt, outputs, status, meta}}` | — | `server.py:1137-1150`，`execution.py:1447-1472` |
| `/history/{prompt_id}` | GET | — | 同上，仅一条；未知 id 返回 `{}` | — | `server.py:1151-1154` |
| `/history` | POST | `{clear:true}` / `{delete:[id]}` | 200 空体 | — | `server.py:1305-1317` |
| `/interrupt` | POST | 可空；可带 `prompt_id` 定向，否则全局中断 | 200 空体 | — | `server.py:1262-1292` |
| `/free` | POST | `{unload_models, free_memory}` | 200 空体 | — | `server.py:1294-1303` |
| `/object_info` | GET | — | `{node_class: {...}}`（字段见 4.1） | 单节点异常被吞掉并记日志 | `server.py:892-909` |
| `/api/jobs` | GET | `status`、`workflow_id`、`sort_by`、`sort_order`、`limit`、`offset` | `{jobs:[...], pagination:{offset,limit,total,has_more}}` | 400 参数错误 | `server.py:913-1009` |
| `/api/jobs/{job_id}` / `.../cancel` / `/api/jobs/cancel` | GET/POST | — | job 详情 / `{cancelled:bool}` | — | `server.py:1011-1135` |
| `/view` | GET | `filename`、`subfolder`、`type=output|temp|input`、`preview`、`channel` | 原始图片字节 | 400 非法路径/类型、403 subfolder 越界、404 | `server.py:599-751` |
| `/userdata*` | GET/POST/DELETE | 见第 1 节 | 见第 1 节 | 400/403/404/409 | `app/user_manager.py:150-470` |
| `/workflow_templates` | GET | — | `{custom_node_name: [template_name]}` | — | `app/custom_node_manager.py:96-119` |
| `/api/workflow_templates/{module}` | GET | — | 静态文件（自定义节点 `example_workflows/` 等） | 404 | `app/custom_node_manager.py:121-137` |
| `/global_subgraphs`、`/global_subgraphs/{id}` | GET | — | 全局子图索引 / 单个子图定义 | — | `app/subgraph_manager.py:123-130` |
| `/settings`、`/settings/{id}` | GET/POST | — | 应用设置 | 见实现 | `app/app_settings.py:37-62` |
| `/default_workflow` | GET | — | `default_workflow.json` | — | `server.py:835-837` |
| `/features` | GET | — | 服务端特性开关字典 | — | `server.py:827-833` |
| `/ws?clientId=` | WebSocket | — | 见 5.3 | — | `server.py:336-395` |

- 【已验证事实】`/api/workflows` 与 `/api/agent*` **不在**上表：它们由 `comfy-agent` wheel 挂载（`server.py:1323-1329`）。实测两者均 404（见第 7 节）。

---

## 3. Workflow（UI 格式）与 API Prompt 的差异及转换位置

### 3.1 UI Workflow 结构

- 【已验证事实】顶层字段：`id`(GUID, 可选)、`revision`、`last_node_id`、`last_link_id`、`nodes[]`、`links[]`、`floatingLinks[]`、`groups[]`、`config`、`extra`、`version`、`models[]`、`definitions.subgraphs[]`：`FE/platform/workflow/validation/schemas/workflowSchema.ts:421-437`。
- 【已验证事实】节点字段：`id`(数字或字符串)、`type`、`pos`、`size`、`flags`、`order`、`mode`、`inputs[]`、`outputs[]`、`properties`、`widgets_values`、`color`、`bgcolor`，且 `.passthrough()` 允许额外字段：`workflowSchema.ts:300-317`。子图实例节点 `type` 为 GUID：`workflowSchema.ts:327-345`。
- 【已验证事实】`extra` 承载前端私有状态：`ds`（dynamic prompts 种子）、`frontendVersion`、`reroutes`、`linkPresentation`、`linearMode`、`workflowRendererVersion` 等：`workflowSchema.ts:370-388`。

### 3.2 API Prompt 结构

- 【已验证事实】`{ "<node_id>": { "inputs": {...}, "class_type": "<NODE_CLASS>", "_meta": {"title":..., "cnr_id"?:..., "aux_id"?:..., "ver"?} } }`：由 `graphToPrompt` 生成 `FE/utils/executionUtil.ts:178-186`。
- 【已验证事实】输入只有两种形态：值为字面量，或连线为 `[origin_id, origin_slot]`（长度 2 的数组）：`FE/utils/executionUtil.ts:165-176`；后端据此区分（`execution.py:957-963` 校验长度必须为 2）。
- 【已验证事实】数组字面量必须被包成 `{"__value__": [...]}`，否则会被当成连线；后端执行前解包：`FE/utils/executionUtil.ts:150-157`（前端包装）、`execution.py:1022-1033`（后端解包）。curve 值额外包 `{"__type__":"CURVE","__value__":...}`：`FE/utils/executionUtil.ts:152-156`。
- 【已验证事实】`_meta` 除错误信息里的 `title` 外后端不读：`execution.py:1181-1199` 只读 `class_type`/`_meta.title`；`server.py:1209-1230` 不检查 `_meta`。

### 3.3 转换发生在哪

- 【已验证事实】唯一实现是前端 `graphToPrompt`：`FE/utils/executionUtil.ts:63-215`。它先 `graph.serialize()` 得到 UI workflow（`:75-88`），再遍历执行序节点生成 API prompt；`mode` 为 NEVER/BYPASS 的节点与 virtual node 被跳过（`:97-104`、`:124-136`）；widget 参与 prompt 的条件是 `widget.options.serialize !== false`（`:139-146`）；没被引用的入边会被清理（`:186-196`）。
- 【已验证事实】子图、组节点在转换时被**展平**成内部节点（`getInnerNodes()` + `ExecutableNodeDTO`，`FE/utils/executionUtil.ts:79-88`、`:108-120`、`:137-145`），所以 API prompt 里出现的是 `"12:3"` 这类内部 id，宿主的 `prompt` 字典接受任意字符串 id（`execution.py:1177-1179` 只用 `prompt[x]` 取键）。
- 【已验证事实】后端**没有**任何 UI 格式解析：`execution.py` 中 `subgraph` 字样只与节点级 `expand`（`NodeOutput.expand`/`new_graph`）相关，与 UI 子图无关（`execution.py:357-420`）；`validate_prompt` 只遍历 `class_type` + `inputs`（`execution.py:1176-1347`）。
- 【已验证事实】校验要点：缺 `class_type` → `missing_node_type`（`execution.py:1181-1199`）；未知 `class_type` → 同类型错误并给出 `node_title`（`:1192-1199`）；没有一个 `OUTPUT_NODE` → `prompt_no_outputs`（`:1201-1223`）；失败汇总为 `prompt_outputs_failed_validation`（`:1324-1336`）。
- 【分析推断】外部程序（含 AstroPhoto 后端）**可以**完全绕过前端自造 API prompt：`POST /prompt` 只读 `prompt` 字典，不读 UI workflow（`server.py:1197-1246`）。代价是必须自己把"widget 顺序"映射成输入名——这个映射的唯一权威来源是 `/object_info` 的 `input_order` 与 `input.required/optional`（`server.py:844`）。
- 【分析推断】dynamic prompts（`extra.ds`）与前端 prompt 展开只影响 UI 序列化结果，不影响 API prompt 语义；一旦决定由后端直接构造 API prompt，就要自带种子/随机数的生成策略。

---

## 4. 节点定义与约束来源

### 4.1 `/object_info` 内容

- 【已验证事实】`node_info()` 返回字段：`input`、`input_order`、`is_input_list`、`output`、`output_is_list`、`output_name`、`name`、`display_name`、`description`、`python_module`、`category`、`output_node`、`has_intermediate_output`、`output_tooltips`、`deprecated`、`experimental`、`dev_only`、`api_node`、`search_aliases`、`essentials_category`：`server.py:843-891`。
- 【已验证事实】V3 节点（`_ComfyNodeInternal`）走 `GET_NODE_INFO_V1()`：`server.py:845-847` → `comfy_api/latest/_io.py:2268-2272` → `Schema.get_v1_info()` `comfy_api/latest/_io.py:1966-2011`，其中 `hidden` 输入被塞进 `input.hidden`（`_io.py:1969-1971`）。
- 【已验证事实】实测 `GET /api/object_info/SaveImage`：`input.required` = `{"images": ["IMAGE", {"tooltip": ...}], "filename_prefix": ["STRING", {"default": "ComfyUI", "tooltip": ...}]}`，`input.hidden` = `{"prompt": "PROMPT", "extra_pnginfo": "EXTRA_PNGINFO"}`，`output_node: true`。完整 `/api/object_info` 约 2.46 MB。
- 【分析推断】`/object_info` 不携带 schema 版本号；V3 → V1 的降级形状（COMBO 为 `[[选项...], {…}]`，`io.Combo` 变成列表）是当前稳定契约，前端与第三方都依赖它（`server.py:845-847` 是唯一降级点）。
- 【已验证事实】单个节点取值失败只记录日志并跳过（`server.py:894-901`），因此"节点缺失"在 `/object_info` 里表现为**静默缺席**，不是错误。

### 4.2 能否离线从源码生成

- 【分析推断】可以：`node_info()` 只依赖 `INPUT_TYPES()`/`GET_SCHEMA()` 与类属性（`server.py:843-891`），不需要 aiohttp 或运行中的服务器；但需要 import `nodes.py` 以填充 `NODE_CLASS_MAPPINGS`，从而加载全部内置节点并触发模型目录扫描（COMBO 选项来自 `folder_paths`）。
- 【已验证事实】`comfy_api/generate_api_stubs.py:1-80` 生成的是 API `.pyi` 存根，与 `/object_info` 无关，不能替代。

---

## 5. 执行与结果

### 5.1 提交与队列

- 【已验证事实】队列元素是 6 元组 `(number, prompt_id, prompt, extra_data, outputs_to_execute, sensitive)`：`server.py:1230`，入队 `execution.py:1345-1349`，历史以 `prompt[1]` 为键（`execution.py:1383`）。
- 【已验证事实】`number` 用于排序/插队，`front: true` 时取负值：`server.py:1170-1178`；`prompt_id` 可由客户端指定，必须是规范化小写 UUID，否则 400 `invalid_prompt_id`：`server.py:1197-1208`。

### 5.2 历史

- 【已验证事实】历史项结构 `{prompt: [...6 元组...], outputs: {node_id: {…}}, status: {status_str, completed, messages}, meta: {...}}`：`execution.py:1369-1389`（`task_done`）与 `execution.py:856-862`（`history_result`）。
- 【已验证事实】历史上限 10000 条，超出后丢最早一条：`execution.py:1332`、`execution.py:1373-1374`。历史仅存内存，重启即失效。

### 5.3 WebSocket 事件

- 【已验证事实】`/ws?clientId=`：同一 `clientId` 重连会替换旧连接，连接建立即收到 `status`（`server.py:336-352`）；首条消息可为 `feature_flags` 协商（`server.py:363-380`）。
- 【已验证事实】事件名与载荷：`executing`（`{node, display_node, prompt_id}`，`execution.py:517`）、`executed`（`{node, display_node, output, prompt_id}`，`execution.py:591-595`）、`execution_error`（含 `exception_message/exception_type/traceback/current_inputs/current_outputs`，`execution.py:716-732`）、`execution_interrupted`（`execution.py:713-721`）、`execution_start`（`execution.py:762`）、`execution_cached`（`execution.py:807`）、`execution_success`（`execution.py:860`）、`progress_state`（`comfy_execution/progress.py:183-186`）、`status`（队列剩余，`server.py:1522-1523`）。
- 【已验证事实】除 `execution_interrupted`（`broadcast=True`，`execution.py:721`）外，事件都只发往"发起该 prompt 的 `client_id`"（`execution.py:702-706`）。外部程序要收事件，必须在 `/prompt` 里带自己的 `client_id` 并连 `/ws?clientId=` 同名连接。

### 5.4 结果定位与命名

- 【已验证事实】输出节点把结果写进 `{filename, subfolder, type}`（`nodes.py:1720-1724`），前端用 `/view?filename=&subfolder=&type=` 取回（`server.py:599-751`；安全检查：`filename` 不得以 `/` 开头或含 `..`，`:626-628`；`subfolder` 必须落在 `output_dir` 内，否则 403，`:634-639`）。
- 【已验证事实】文件名规则：`get_save_image_path()` 支持 `%width%/%height%/%year%...` 变量与子目录前缀，并在目标目录内取"同前缀最大计数 + 1"（`folder_paths.py:529-576`，越界保护 `:561-566`）；`SaveImage` 实际文件名为 `f"{filename}_{counter:05}_.png"`（`nodes.py:1719`）。
- 【已验证事实】UI workflow 的传递方式是 `extra_data.extra_pnginfo.workflow`（`FE/scripts/api.ts:1332-1341`），由 `SaveImage` 写进 PNG 文本块 `prompt` 与 `workflow`（`nodes.py:1707-1713`），`--disable-metadata` 可关闭（`nodes.py:1705`）。

### 5.5 缓存

- 【已验证事实】缓存由 CLI 决定：默认 RAM 压力缓存，可选 `--cache-classic`、`--cache-lru N`、`--cache-none`：`main.py:341-357`，参数定义 `comfy/cli_args.py:139-142`。当前宿主未带这些参数，即默认 RAM 压力缓存。

---

## 6. 前端与磁盘的关系

### 6.1 打开与保存

- 【已验证事实】所有工作流都在 `workflows/` 前缀下：`ComfyWorkflow.basePath = 'workflows/'`（`FE/platform/workflow/management/stores/comfyWorkflow.ts:302`），标签的 key 是去掉前缀的相对路径（`:344-346`）。
- 【已验证事实】打开 = `GET /userdata/workflows/<name>.json` 取文本后 `JSON.parse`：`FE/stores/userFileStore.ts:96-113`，`FE/platform/workflow/management/stores/comfyWorkflow.ts:365-405`。
- 【已验证事实】保存 = `POST /userdata/<path>?overwrite=&full_info=`，body 为 `JSON.stringify(activeState)`：`FE/stores/userFileStore.ts:141-160`、`FE/platform/workflow/management/stores/comfyWorkflow.ts:415-428`（保存前强制要求有 activeState，否则抛错，`:283-297`）。
- 【已验证事实】"另存为"通过临时文件走 `overwrite=false`，目标已存在时由服务端返回 409（`FE/stores/userFileStore.ts:133-139` → `:141-149`；服务端 `app/user_manager.py:397-398`）。这是宿主唯一提供的"不覆盖"保护。
- 【已验证事实】删除 `DELETE`、重命名 `POST move`：`FE/stores/userFileStore.ts:163-195`。
- 【已验证事实】列表读取 `GET /userdata?dir=workflows&recurse=true&split=false&full_info=true`，404 视为空目录：`FE/scripts/api.ts:1813-1826`。
- 【已验证事实】前端还能从 `png/webp/flac/json` 中提取内嵌 workflow 元数据：`FE/platform/workflow/utils/workflowExtractionUtil.ts:101-110`。

### 6.2 外部修改是否被感知

- 【已验证事实】同步逻辑只比较 `modified`（毫秒）与 `size`：`FE/platform/workflow/management/stores/workflowStore.ts:416-470`。若元数据变化且该工作流**不是当前活动标签**，则 `unload()` 其内容（`:459`），下次打开时重新 GET 磁盘内容；被删除的非活动工作流会从标签栏移除（`:462-469`）。
- 【已验证事实】当前活动标签被显式跳过（`:451-453`），即外部改写文件时活动标签既不重载、也不告警。
- 【已验证事实】同步只在以下时机触发，没有文件监听、没有 WebSocket 通知、没有轮询：启动（`FE/scripts/app.ts:896-898`、`FE/stores/bootstrapStore.ts:105`）、标签恢复（`FE/platform/workflow/persistence/composables/useWorkflowPersistenceV2.ts:344`、`:456`）、侧栏刷新按钮（`FE/components/sidebar/tabs/BaseWorkflowsSidebarTab.vue:21`）、agent 面板（`FE/workbench/extensions/agent/AgentPanelRoot.vue:1458`）。
- 【已验证事实】宿主侧不存在"用户数据变更"事件：`send_sync` 的全部调用点只有 execution/progress/status 系列（`execution.py:517/559/595`、`server.py:1522-1523`）。
- 【已验证事实】没有 ETag、没有版本号前置条件、也没有"文件已变更"提示；文件内的 `id`(GUID)/`revision` 属于工作流身份与共享标识（`FE/platform/workflow/validation/schemas/workflowSchema.ts:421-423`），不参与并发校验。本地草稿的有效性判断仅用 `draft.updatedAt < workflow.lastModified`（`comfyWorkflow.ts:206-215`）。
- 【分析推断】因此"外部改文件 + 前端已打开该标签 + 用户随后保存"会静默覆盖外部修改；反过来，外部改动在侧栏/重新打开之前对活动标签不可见。

---

## 7. 宿主 agent 集成：`/api/agent`、`/api/workflows`

### 7.1 契约

- 【已验证事实】宿主只定义很薄的 v1 契约：entry point group `comfyui.agent`，协议名 `v1`，host 必须实现 `register(app)`、`start(*, comfy_url, comfy_path, logger, on_change)`、`stop(timeout)`、`status()`：`app/agent_host.py:1-31`、`app/agent_host.py:33-34`、`app/agent_host.py:81-96`、`app/agent_host.py:135-168`。
- 【已验证事实】路由挂载点与其归属注释："The comfy-agent host mounts its own /api/agent and /api/workflows routes (the proxy + trust boundary now live in the wheel)"：`server.py:1323-1329`（仅在 `args.enable_agent` 为真时调用 `agent_host.register(self.app)`）。
- 【已验证事实】生命周期：`main.py:132-134`（`agent_host.load()`）、`main.py:647-654`（服务器监听后用 `comfy_url` 启动 host）；状态通过 `agent` feature flag 与 `agent_status` WebSocket 消息发布（`app/agent_host.py:170-200`）。
- 【已验证事实】包缺失时的行为是固定文案 + failed 原因，而不是异常：`app/agent_host.py:47-70`，安装提示取自 `agent_requirements.txt`（内容仅一行 `comfy-agent`）。

### 7.2 本机是否可用：**不可用，仅契约存在**

- 【已验证事实】宿主 venv（`<host>/.venv`）中 `importlib.metadata.entry_points(group='comfyui.agent')` 返回空列表；遍历全部发行包未见 `comfy-agent`/`comfyui-agent`（只有 `comfyui-frontend-package 1.59.6`、`comfyui-workflow-templates*`、`comfy-kitchen`、`comfy-aimdo` 等）。
- 【已验证事实】宿主进程命令行 `python.exe main.py --cpu --listen 127.0.0.1 --port 8188`，**没有** `--enable-agent`。
- 【已验证事实】实测 `GET /api/workflows` → 404，`GET /api/agent/status` → 404；`GET /features` 响应中无 `agent` 键（输出含 `manager/node_replacements/assets/deploy_to_cloud` 等，无 agent）。
- 【已验证事实】前端确实带有 agent 客户端，其路径为 `/agent/threads...`、`/agent/identity`、`/agent/run-mode`、`/workflows`（分页索引）、`/workflows/{id}`：`FE/workbench/extensions/agent/services/agent/agentRestClient.ts:750-880`（`/workflows` 见 `:826-847`）；`FE/workbench/extensions/agent/composables/agent/useAgentWorkflowSelection.ts:261` 提到 `GET /api/workflows/{id}` 决定归属。这些只是前端编译进产物的调用路径，未安装 wheel 时全部 404。
- 【分析推断】由于 wheel 未安装，`/api/workflows` 的请求/响应 schema 无法在本机验证；且该路径在前端语义里是"云端工作流索引 + 单个工作流"，不是本地工作流文件的 CRUD 通道，不能拿来替代 `/userdata`。

---

## 8. 汇总表

| 能力 | 宿主已提供 | 入口 | 限制 | AstroPhoto 是否仍需自建 |
|---|---|---|---|---|
| 列工作流文件 | 是 | `GET /api/userdata?dir=workflows&recurse&full_info`、`GET /api/v2/userdata?path=` | 无排序保证（v1 为 glob 顺序）；404 表示目录不存在 | 否 |
| 读工作流文件 | 是 | `GET /api/userdata/{file}` | 原始字节，无 schema 校验；`attachment` 头 | 否 |
| 保存/覆盖 | 是 | `POST /api/userdata/{file}?overwrite=true` | last-write-wins，无并发/版本控制 | 否（需要版本时另议） |
| 新建不覆盖 | 是 | `POST ...?overwrite=false` → 409 | 仅存在性检查 | 否 |
| 删除/重命名 | 是 | `DELETE`、`POST .../move/{dest}` | 无回收站 | 否 |
| 路径安全 | 是 | `app/user_manager.py:72-103` | 相对用户根，`__` 前缀系统目录不可见 | 否 |
| 工作流格式转换 | 前端 `graphToPrompt` | `FE/utils/executionUtil.ts:63-215` | 只能在浏览器内用；后端无实现 | 是（若不走前端画布，需自造 API prompt） |
| 节点定义/约束 | 是 | `GET /api/object_info` | 2.46 MB，无版本号，单节点异常静默跳过 | 否 |
| 提交执行 | 是 | `POST /api/prompt`（`/prompt` 同名） | 只吃 API prompt，要求至少一个输出节点 | 否 |
| 队列控制 | 是 | `POST /api/queue`、`/api/interrupt`、`/api/free` | 中断仅作用于当前运行项 | 否 |
| 任务查询 | 是 | `GET /api/jobs`、`GET /api/jobs/{id}`、`GET /api/history` | history 仅内存、上限 10000；jobs 由 history+queue 合成 | 否 |
| 事件推送 | 是 | `GET /ws?clientId=` | 需自己的 client_id；无"文件变更"事件 | 否（文件变更需另想办法） |
| 结果取回 | 是 | `GET /view?filename&subfolder&type`；history 的 `outputs[*].images` | 需自行拼接 `/view` URL | 否 |
| 已保存工作流内嵌元数据 | 是 | PNG/WebP 文本块 `prompt`/`workflow`（`nodes.py:1707-1719`） | 仅内置保存节点 | 否 |
| 示例工作流模板发现 | 是 | `GET /api/workflow_templates`、`/api/workflow_templates/{module}` | 只扫自定义节点的 `example*`/`workflows` 目录 | 否 |
| 全局子图库 | 是 | `GET /api/global_subgraphs[/{id}]` | 只读注册表 | 否 |
| agent/工作流 API | **否（wheel 未装）** | `--enable-agent` + `comfyui.agent` entry point | 本机 404，契约见 `app/agent_host.py:1-31` | 不适用（不可依赖） |

---

## 9. 与 AstroPhoto 现状的对照

- 【已验证事实】AstroPhoto 已经把工作流根解析为宿主 `user/default/workflows`：`src/astrophoto/host/extension.py:76-81`（`folder_paths.get_public_user_directory("default") / "workflows"`，仅在 `trusted_local` 时启用）。
- 【已验证事实】写入路径是自建的原子发布：`src/astrophoto/host/workflow_files.py:13-48`（校验相对路径、禁止覆盖同名文件、同目录临时文件 + `os.fsync` + `os.link`）。
- 【已验证事实】执行结果查询已经走宿主 `/api/jobs`：`src/astrophoto/workflow/execution/service.py:40-50`（`host.job(task_id)` → `NativeJob`）。
- 【分析推断】也就是说：宿主已提供的"文件 CRUD + 列表 + 结果定位"与 AstroPhoto 现有自建路径存在重叠；差异不在能力，而在 AstroPhoto 额外实现的行为（不覆盖语义、路径规则、日志/错误码）。二者可以并存，因为 `os.link` 与 `overwrite=false` 的语义等价。

## 10. 关键载荷样例（按源码字段构造，非实测响应）

以下结构用于核对字段名，构造依据均为已读代码；本次未执行写入或排队，故不声称是实测响应。

- 【已验证事实】`POST /api/prompt` 请求体字段：`prompt`、`number`、`front`、`prompt_id`、`client_id`、`extra_data`（其中 `extra_pnginfo.workflow` 为 UI workflow）、`partial_execution_targets`、`workflow_metadata`（序列化后 ≤ 256 字节，否则被丢弃并回落到 `extra_pnginfo.workflow.id`）：`server.py:1164-1246`、`server.py:83-111`、`FE/scripts/api.ts:1326-1348`。
- 【已验证事实】`POST /api/prompt` 成功体：`{"prompt_id": "<uuid>", "number": <float>, "node_errors": {}}`：`server.py:1232-1234`。失败体：`{"error": {"type", "message", "details", "extra_info"}, "node_errors": {"<node_id>": {"errors": [...], "dependent_outputs": [...], "class_type": "..."}}}`：`execution.py:1243-1246`、`execution.py:1275-1286`。
- 【已验证事实】`execution_error` 载荷字段：`prompt_id`、`node_id`、`node_type`、`executed[]`、`exception_message`、`exception_type`、`traceback`、`current_inputs`、`current_outputs[]`：`execution.py:723-733`。
- 【已验证事实】`executed` 载荷字段：`node`、`display_node`、`output`（即节点的 `ui` 字典，如 `{"images": [{"filename", "subfolder", "type"}]}`）、`prompt_id`：`execution.py:591-596`、`nodes.py:1721-1728`。
- 【已验证事实】`/api/userdata` 列表项（`full_info=true`）：`{"path": "workflows/x.json", "size": <int>, "modified": <ms>, "created": <ms>}`：`app/user_manager.py:27-32`。
- 【已验证事实】`/api/history/{prompt_id}` 条目：`{"prompt": [number, prompt_id, prompt, extra_data, outputs_to_execute, sensitive], "outputs": {...}, "status": {"status_str", "completed", "messages"}, "meta": {...}}`：`execution.py:1383-1388`、`execution.py:856-862`。
- 【已验证事实】`/api/jobs` 条目/分页：`{"jobs": [...], "pagination": {"offset", "limit", "total", "has_more"}}`，`limit` 非正数或非整数返回 400：`server.py:976-1006`。
- 【已验证事实】`/view` 参数组合：`filename` + 可选 `subfolder`、`type`（`output`/`temp`/`input`）、`preview=webp;90|jpeg;N`、`channel=rgb|rgba`：`server.py:599-700`。

## 11. 设计建议（非宿主行为）

1. 【设计建议】文件层面的增删改查直接使用 `/api/userdata`，不要自建第二套 HTTP；AstroPhoto 只需决定自己的路径命名规则与错误码映射。
2. 【设计建议】不要自建"Workflow UI 格式 → API prompt"转换器。两条可行路线：借前端画布（现状），或由后端直接构造 API prompt 并用 `/object_info` 的 `input_order` 做 widget→input 名映射；后者的代价是放弃子图、组节点、前端 widget 序列化钩子。
3. 【设计建议】需要"不被覆盖"语义时用 `overwrite=false` 的 409，而不是自己加锁；需要"外部改动能被察觉"时必须自己记录 `modified`+`size`（列表端点已提供），宿主不会通知。
4. 【设计建议】节点约束（min/max/step/COMBO 选项）一律从 `/object_info` 读取，不要在后端复制一份；注意单个节点取值失败会静默缺席，因此"节点不存在"与"节点加载失败"无法从该端点区分。
5. 【设计建议】不要把任何能力建立在 `/api/workflows`、`/api/agent` 上：本机未安装 `comfy-agent`，这些路径 404。

## 12. 未覆盖与边界

- 【已验证事实】本次未实测多用户（`comfy-user` 头）行为、`--max-upload-size` 实际拒绝阈值，以及 409 的真实响应（服务端代码明确，但读操作约束下未发写请求）。
- 【已验证事实】`/object_info` 已取到约 2.46 MB 响应，但未统计节点总数。
- 【分析推断】`comfy-agent` wheel 的路由、请求/响应结构无法验证（未安装），第 7 节结论只到"契约存在且不可用"。
- 【分析推断】前端"外部修改感知"结论属"以缺少代码为据"的负向证据：已确认无 `setInterval`/`FileSystemWatcher`/相关 WebSocket 事件，但仍可能通过扩展包（如 comfyui-manager）引入第三方行为，本次未审计自定义节点。

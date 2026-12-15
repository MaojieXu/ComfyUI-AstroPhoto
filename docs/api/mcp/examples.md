# MCP 隔离调用示例

## 设备、素材和校准补充示例

以下删除操作先预检，确认后使用返回的确认句柄与 `confirmed: true` 再次调用。预设 ID 使用隔离实例的实际 ID。

### equipment-deletion-impact
```json
{"name":"Demo Camera"}
```

### equipment-group-deletion-impact
```json
{"name":"Demo Train"}
```

### library-find-import-calibration
```json
{"frame_type":"light","equipment":{"equipment_group":"Demo Train"}}
```

### library-batch-calibration
```json
{"collection_names":["Demo Light"],"master_name":"Demo Dark","action":"bind"}
```

本文仅提供调用示例，不定义工具行为；参数或结果语义变化时与[工具契约](contracts.md)一起更新。

每个小节只演示一个工具。示例均为示意，自动检查入参符合运行时 Schema。使用新的临时 Data Root 和专门生成的测试文件，将 `C:/astrophoto-demo/inputs` 替换为宿主上的隔离来源目录，实例地址和任务 ID 也使用本次运行实际取得的值。写入和删除只针对该隔离实例。

发现工具和 `call_tool` 示例的 JSON 参数直接传给对应入口。业务工具示例的 JSON 是业务入参，可直接传给已知工具，或放入 `call_tool` 的 `arguments` 并指定 `name`。

## 发现和连接

### list-tool-categories

启动隔离 MCP 服务。查看 `categories` 中实际提供的分类。

```json
{}
```

### list-category-tools

使用提供 `library` 的可信本机实例。查看 `tools` 中的名称和输入 Schema。

```json
{"category":"library"}
```

### call-tool

在隔离 MCP 服务中调用已发现的 `equipment_list`，查看返回的设备列表。

```json
{"name":"equipment_list","arguments":{}}
```

### usage-guide

读取模块清单、发现路径和操作规则。

```json
{}
```

## 设备和设备组合

### equipment-list

预先登记临时相机。确认 `items` 中只有符合筛选的记录。

```json
{"equipment_type":"camera","limit":5}
```

### equipment-get

预先登记临时相机。核对返回的名称和设备类型。

```json
{"name":"Demo Camera"}
```

### equipment-create

预留唯一名称。创建后用 `equipment_get` 回读。

```json
{"equipment_type":"camera","name":"Demo Camera","product_name":"Fixture Camera"}
```

### equipment-update

用原名称指定设备，单独修改像元尺寸。

```json
{"name":"Demo Camera","technical_fields":{"pixel_size_um":3.76}}
```

### equipment-delete

只使用专门创建的临时相机。检查 `deleted`，再按名称确认条目已消失。

```json
{"name":"Demo Camera"}
```

### equipment-group-list

预先创建临时组合。查看 `items`、`has_more` 和 `continue_with`。

```json
{"limit":5}
```

### equipment-group-get

预先创建临时组合。检查组合名和成员摘要。

```json
{"name":"Demo Train"}
```

### equipment-group-create

预先创建未归档的临时相机。用 `equipment_group_get` 核对成员。

```json
{"name":"Demo Train","camera":"Demo Camera"}
```

### equipment-group-update

只改备注，保留成员。

```json
{"name":"Demo Train","notes":"Winter"}
```

### equipment-group-delete

只使用专门创建的临时组合。检查 `deleted`，再按名称确认组合已消失。

```json
{"name":"Demo Train"}
```

## 素材、导入和校准

### library-list

先登记临时视频。核对 `items` 中的类型和名称。

```json
{"query":"Demo","asset_type":"video","limit":5}
```

### library-get

先登记临时子帧组。查看组摘要和校准绑定。

```json
{"name":"Demo Lights"}
```

### library-list-subframes

先登记含至少一帧的临时组。查看成员文件名及 `file_path`。

```json
{"collection_name":"Demo Lights","limit":5}
```

### library-inspect-folder

只列隔离来源目录。检查 `items` 中的相对路径。

```json
{"folder_path":"C:/astrophoto-demo/inputs","limit":5}
```

### library-import

先在隔离来源目录放入临时视频。保存返回的 `task` 操作号，用它查询同一作业；不要重复提交。

```json
{"asset_type":"video","name":"Demo Video","source_paths":["C:/astrophoto-demo/inputs/video.ser"]}
```

### library-import-status

使用导入时返回的 `task` 完整操作 UUID 替换示意值。检查 `status`，完成后用 `library_get` 回读。

```json
{"task":"01234567-89ab-4cde-8f01-23456789abcd"}
```

### library-add-subframes

准备临时子帧组和未登记的临时帧。用返回的 `task` 操作号轮询 `library_import_status`，再查看组成员；不要重复追加。

```json
{"collection_name":"Demo Lights","source_paths":["C:/astrophoto-demo/inputs/next.fit"]}
```

### library-update

先登记临时视频。用 `library_get` 核对新备注。

```json
{"name":"Demo Video","notes":"isolated fixture"}
```

### library-remove

只删除隔离测试视频；检查 `removed`、受管文件删除结果及外部原件保留情况。若有关联，先检查影响并取得用户同意。

```json
{"name":"Demo Video"}
```

### library-remove-subframe

对以引用模式导入的临时组使用 `library_list_subframes` 返回的准确路径。检查 `removed`、成员列表及原文件。

```json
{"collection_name":"Demo Lights","file_path":"C:/astrophoto-demo/inputs/next.fit"}
```

### library-find-calibration

登记已指定帧类型的临时组和临时暗场主帧。查看候选及逐字段比较。

```json
{"collection_name":"Demo Lights","master_type":"dark"}
```

### library-bind-calibration

准备可绑定的临时组及主帧。用 `library_get` 检查绑定。

```json
{"collection_name":"Demo Lights","master_names":["Demo Dark"]}
```

### library-unbind-calibration

先在临时组绑定临时主帧。确认该绑定已移除且主帧仍可查询。

```json
{"collection_name":"Demo Lights","master_name":"Demo Dark"}
```

## 项目

### project-list

先创建临时项目。查看 `items`、`has_more` 和 `continue_with`。

```json
{"query":"Demo","limit":5}
```

### project-get

预先建立临时项目和 `/Raw` 文件夹。查看节点和直接子项。

```json
{"project_name":"Demo Project","path":"/Raw"}
```

### project-create

预留唯一名称。用 `project_get` 回读空项目。

```json
{"name":"Demo Project"}
```

### project-update

先创建临时项目。用 `project_get` 核对备注。

```json
{"project_name":"Demo Project","notes":"isolated fixture"}
```

### project-delete

只使用专门创建的临时项目。不带确认句柄的调用返回 `CONFIRMATION_REQUIRED`；先用 `project_impact` 查看当前数量，再用返回的 `confirmation` 并显式同意，删除后核对项目列表和原素材登记。

```json
{"project_name":"Demo Project","confirmation":"<project_impact 返回的确认句柄>","confirmed":true}
```

### project-create-folders

先创建临时项目。用 `project_get` 查看新路径。

```json
{"project_name":"Demo Project","paths":["/Raw/Lights"]}
```

### project-add-assets

准备临时项目、文件夹和已登记的临时视频。用 `project_get` 核对别名路径。

```json
{"project_name":"Demo Project","folder_path":"/Raw","assets":[{"name":"Demo Video","alias":"Demo Clip"}]}
```

### project-update-node

先建立临时引用。回读新路径并核对引用仍指向同一素材。

```json
{"project_name":"Demo Project","path":"/Raw/Demo Clip","new_name":"Renamed Clip"}
```

### project-remove-node

只移除临时引用。先对该路径调用 `project_impact` 取得确认句柄，再提交句柄并显式同意；缺少句柄返回 `CONFIRMATION_REQUIRED`。用 `project_get` 查看父文件夹，用 `library_get` 验证素材仍登记。

```json
{"project_name":"Demo Project","path":"/Raw/Demo Clip","confirmation":"<project_impact 返回的确认句柄>","confirmed":true}
```

### project-impact

预先建立临时树。核对 `affected_folders` 与 `affected_references`。

```json
{"project_name":"Demo Project","path":"/Raw"}
```

### canvas-list-sessions

```json
{}
```

### canvas-get

```json
{"session_id":"00000000-0000-4000-8000-000000000001"}
```

### canvas-find-nodes

```json
{"query":"AstroPhotoFileSource"}
```

### node-search

```json
{"query":"AstroPhotoFileSource"}
```

### node-describe

```json
{"node_type":"AstroPhotoFileSource"}
```

### canvas-apply

```json
{"session_id":"00000000-0000-4000-8000-000000000001","target_id":"00000000-0000-4000-8000-000000000002","expected_revision":"00000000-0000-4000-8000-000000000003","command_id":"00000000-0000-4000-8000-000000000004","commands":[{"action":"add_node","node_type":"AstroPhotoFileSource"}]}
```

### canvas-command-status

```json
{"command_id":"00000000-0000-4000-8000-000000000004"}
```

### canvas-list-subgraphs

以 `canvas_get` 返回的 `session_id,target_id` 查询。核对 `graphs` 包含主图及当前工作流中的实例。

### canvas-open-subgraph

使用同一 `session_id,target_id`、列表返回的 `graph_id` 与新 `request_id`。进入后以返回的 `target_id` 继续操作。用 `graph_id: "root"` 返回主图。

### workflow-list

从 `canvas_list_sessions` 选择页面。以 `query` 搜索测试工作流，分页继续传入 `next_cursor`。

### workflow-file-get

从列表选定 `path`，读取 `workflow` 与 `file_revision`。当前画布草稿通过 `canvas_get` 读取。

### workflow-new

传 `session_id` 与新 `request_id`。使用返回的目标读取空白图。

### workflow-open

用 `session_id,path,request_id` 打开文件。若该文件已打开，核对返回同一标签中的草稿。

### workflow-save

使用 canvas_id 和新的 command_id 保存当前已关联的文件。无路径时改用 workflow_save_as。

### workflow-rename

用已关闭测试文件的 `path,file_revision` 构造 `path,expected_file_revision`，再传 `new_path,request_id`。

### workflow-delete

仅对已关闭的测试副本传 `path,expected_file_revision,request_id`。通过列表核对。

### workflow-import

用测试图对象作为 `workflow`，并传新 `path,request_id`。通过 `workflow_file_get` 核对内容。

### workflow-run

从主图读取 `session_id,target_id,revision`，提交前三个对应字段和新 `request_id`。成功回执包含任务 ID。

### workflow-status

传 `task_id` 或已知提交的 `request_id`。用 `outputs` 的产物 ID 查询你的测试图。

### workflow-cancel

只传要停止的测试任务 `task_id`。通过状态工具观察最终结果。

### artifact-get

传状态工具返回的 `artifact_id`。可用时从返回的宿主视图引用查看产物。

### node-input-inspect

从当前画布读取 `session_id,target_id,node_id`。以连接 FITS 的自动拉伸节点获得 `input_ref`。

### node-compare

用 `canvas_apply` 提交节点的 `set_parameters` 命令，然后用 `node_input_inspect` 查询当前结果。就绪后传节点目标和最新的 `input_ref`，对照原图和当前图。可指定 `view: "center"` 检查原始像素。

## 工作流、子图与节点示例

以下标识和路径均为占位示例；实际调用使用当前工具返回的值，并只操作隔离测试实例。

### library-deletion-impact

```json
{"name":"Demo Video"}
```

### canvas-list-subgraphs

```json
{"session_id":"00000000-0000-4000-8000-000000000001","target_id":"00000000-0000-4000-8000-000000000001"}
```

### canvas-open-subgraph

```json
{"session_id":"00000000-0000-4000-8000-000000000001","target_id":"00000000-0000-4000-8000-000000000001","graph_id":"root","request_id":"00000000-0000-4000-8000-000000000001"}
```

### workflow-list

```json
{}
```

### workflow-file-get

```json
{"path":"demo.json"}
```

### workflow-new

```json
{"session_id":"00000000-0000-4000-8000-000000000001","request_id":"00000000-0000-4000-8000-000000000001"}
```

### workflow-open

```json
{"session_id":"00000000-0000-4000-8000-000000000001","path":"demo.json","request_id":"00000000-0000-4000-8000-000000000001"}
```

### workflow-save

```json
{"canvas_id":"00000000-0000-4000-8000-000000000001","command_id":"00000000-0000-4000-8000-000000000002"}
```

### workflow-rename

```json
{"path":"demo.json","new_path":"renamed.json","expected_file_revision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","request_id":"00000000-0000-4000-8000-000000000001"}
```

### workflow-delete

```json
{"path":"demo.json","expected_file_revision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","request_id":"00000000-0000-4000-8000-000000000001"}
```

### workflow-import

```json
{"path":"demo.json","workflow":{},"request_id":"00000000-0000-4000-8000-000000000001"}
```

### workflow-run

```json
{"session_id":"00000000-0000-4000-8000-000000000001","target_id":"00000000-0000-4000-8000-000000000001","expected_revision":"00000000-0000-4000-8000-000000000001","request_id":"00000000-0000-4000-8000-000000000001"}
```

### workflow-status

```json
{"task_id":"00000000-0000-4000-8000-000000000001"}
```

### workflow-cancel

```json
{"task_id":"00000000-0000-4000-8000-000000000001"}
```

### artifact-get

```json
{"artifact_id":"00000000-0000-4000-8000-000000000001:0"}
```

### node-input-inspect

```json
{"session_id":"00000000-0000-4000-8000-000000000001","target_id":"00000000-0000-4000-8000-000000000001","node_id":1}
```

### node-compare

```json
{"session_id":"00000000-0000-4000-8000-000000000001","target_id":"00000000-0000-4000-8000-000000000001","node_id":1,"input_ref":"00000000-0000-4000-8000-000000000001"}
```

## 在线声明式主图

以下示例相互独立，每次写入另取新命令号。替换示例会清空草稿，仅用于空白测试标签。factor 示例适用于测试扩展 TestMultiplyPixels。

### workflow-canvases

```json
{}
```

### workflow-inspect

```json
{"canvas_id":"00000000-0000-4000-8000-000000000001"}
```

### workflow-get

```json
{"canvas_id":"00000000-0000-4000-8000-000000000001"}
```

### workflow-patch

```json
{"canvas_id":"00000000-0000-4000-8000-000000000001","command_id":"00000000-0000-4000-8000-000000000002","patch":[{"op":"replace","path":"/nodes/0/pos/0","value":240}]}
```

### workflow-replace

```json
{"canvas_id":"00000000-0000-4000-8000-000000000001","command_id":"00000000-0000-4000-8000-000000000002","workflow":{"version":0.4,"last_node_id":0,"last_link_id":0,"nodes":[],"links":[],"groups":[],"config":{},"extra":{}}}
```

### node-inspect

```json
{"canvas_id":"00000000-0000-4000-8000-000000000001","node_id":1}
```

### node-update

```json
{"canvas_id":"00000000-0000-4000-8000-000000000001","command_id":"00000000-0000-4000-8000-000000000002","node_id":1,"parameters":{"factor":1.2}}
```

### workflow-save-as

```json
{"canvas_id":"00000000-0000-4000-8000-000000000001","command_id":"00000000-0000-4000-8000-000000000002","path":"demo.json","overwrite":false}
```

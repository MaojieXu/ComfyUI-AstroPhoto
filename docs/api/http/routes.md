# HTTP 注册路由清单

本页从实际宿主路由表生成。素材和设备接口的字段来自运行时使用的 Pydantic 模型。JSON 响应的业务字段由相应响应模型描述，公共处理器另加 `request_id`。204 响应通过 `X-Request-ID` 提供请求标识。接口或模型变化时重新提取并渲染本页。[HTTP 操作与副作用](contracts.md) · [机器可读清单](../inventory.json)

## 宿主路径导入与引用重定位

| 方法 | 路径 | 成功码 | 处理器与源码 | 访问与正文 | 字段模型 |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/astrophoto/v1/assets/import` | 202 | [submit](../../../astrophoto/assets/imports/routes.py) | storage · JSON ≤ 524288 B | [JSON](#assets--imports--schemas--importsubmission--输入) · [响应](#assets--imports--schemas--operationid--响应) |
| `POST` | `/astrophoto/v1/assets/import/preview` | 200 | [preview](../../../astrophoto/assets/imports/routes.py) | storage · JSON ≤ 524288 B | [JSON](#assets--imports--schemas--importpreview--输入) · [响应](#assets--imports--schemas--previewresult--响应) |
| `GET` | `/astrophoto/v1/assets/imports/{id}` | 200 | [status](../../../astrophoto/assets/imports/routes.py) | storage | [路径](#api--contract--idpath--输入) · [响应](#assets--imports--schemas--importstatus--响应) |
| `POST` | `/astrophoto/v1/assets/imports/{id}/cancel` | 200 | [cancel](../../../astrophoto/assets/imports/routes.py) | storage | [路径](#api--contract--idpath--输入) · [响应](#assets--imports--schemas--importstatus--响应) |
| `POST` | `/astrophoto/v1/assets/imports/{id}/retry` | 202 | [retry](../../../astrophoto/assets/imports/routes.py) | storage | [路径](#api--contract--idpath--输入) · [响应](#assets--imports--schemas--importstatus--响应) |
| `GET` | `/astrophoto/v1/assets/{id}/path` | 200 | [asset_path](../../../astrophoto/assets/imports/routes.py) | storage | [路径](#api--contract--idpath--输入) · [响应](#assets--imports--schemas--assetpath--响应) |

## 在线画布

| 方法 | 路径 | 成功码 | 处理器与源码 | 访问与正文 | 字段模型 |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/astrophoto/v1/canvas/socket` | 101 | [socket](../../../astrophoto/workflow/canvas/routes.py) |  |  |
| `GET` | `/astrophoto/v1/canvas/sessions` | 200 | [agent](../../../astrophoto/workflow/canvas/routes.py) |  |  |
| `POST` | `/astrophoto/v1/canvas/commands` | 200 | [agent](../../../astrophoto/workflow/canvas/routes.py) |  |  |
| `GET` | `/astrophoto/v1/canvas/commands/{id}` | 200 | [agent](../../../astrophoto/workflow/canvas/routes.py) |  |  |
| `POST` | `/astrophoto/v1/canvas/node/{action}` | 200 | [agent](../../../astrophoto/workflow/canvas/routes.py) |  |  |
| `POST` | `/astrophoto/v1/canvas/workflows` | 200 | [create_workflow](../../../astrophoto/workflow/canvas/routes.py) |  |  |
| `GET` | `/astrophoto/v1/canvas/outputs/{id}` | 200 | [agent](../../../astrophoto/workflow/canvas/routes.py) |  |  |

## 素材目录、校准与项目

| 方法 | 路径 | 成功码 | 处理器与源码 | 访问与正文 | 字段模型 |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/astrophoto/v1/catalog/projects` | 200 | [list_projects](../../../astrophoto/assets/projects/routes.py) | library | [查询](#assets--projects--schemas--projectquery--输入) · [响应](#assets--projects--routes--list-projects--response-get-catalogprojects--响应) |
| `POST` | `/astrophoto/v1/catalog/projects` | 201 | [create_project](../../../astrophoto/assets/projects/routes.py) | library · JSON ≤ 65536 B | [JSON](#assets--projects--schemas--createproject--输入) · [响应](#assets--projects--schemas--projectrecord--响应) |
| `GET` | `/astrophoto/v1/catalog/projects/{id}` | 200 | [get_project](../../../astrophoto/assets/projects/routes.py) | library | [路径](#api--contract--idpath--输入) · [查询](#assets--projects--schemas--projectviewquery--输入) · [响应](#assets--projects--schemas--projectview--响应) |
| `PATCH` | `/astrophoto/v1/catalog/projects/{id}` | 200 | [update_project](../../../astrophoto/assets/projects/routes.py) | library · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#assets--projects--schemas--updateproject--输入) · [响应](#assets--projects--schemas--projectrecord--响应) |
| `DELETE` | `/astrophoto/v1/catalog/projects/{id}` | 200 | [delete_project](../../../astrophoto/assets/projects/routes.py) | library · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#api--contract--empty--输入) · [响应](#assets--projects--schemas--removal--响应) |
| `POST` | `/astrophoto/v1/catalog/projects/{id}/folders` | 201 | [create_folders](../../../astrophoto/assets/projects/routes.py) | library · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#assets--projects--schemas--createfolders--输入) · [响应](#assets--projects--schemas--nodes--响应) |
| `POST` | `/astrophoto/v1/catalog/projects/{id}/nodes` | 201 | [create_node](../../../astrophoto/assets/projects/routes.py) | library · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#assets--projects--schemas--createnode--输入) · [响应](#assets--projects--schemas--projectnode--响应) |
| `POST` | `/astrophoto/v1/catalog/projects/{id}/references` | 201 | [add_references](../../../astrophoto/assets/projects/routes.py) | library · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#assets--projects--schemas--addreferences--输入) · [响应](#assets--projects--schemas--nodes--响应) |
| `PATCH` | `/astrophoto/v1/catalog/projects/{id}/nodes/{node_id}` | 200 | [update_node](../../../astrophoto/assets/projects/routes.py) | library · JSON ≤ 65536 B | [路径](#assets--projects--schemas--nodepath--输入) · [JSON](#assets--projects--schemas--updatenode--输入) · [响应](#assets--projects--schemas--projectnode--响应) |
| `DELETE` | `/astrophoto/v1/catalog/projects/{id}/nodes/{node_id}` | 200 | [delete_node](../../../astrophoto/assets/projects/routes.py) | library · JSON ≤ 65536 B | [路径](#assets--projects--schemas--nodepath--输入) · [JSON](#api--contract--empty--输入) · [响应](#assets--projects--schemas--removal--响应) |
| `POST` | `/astrophoto/v1/catalog/source-folder` | 200 | [inspect_folder](../../../astrophoto/assets/catalog/routes.py) | library · JSON ≤ 65536 B | [查询](#assets--catalog--schemas--directoryquery--输入) · [JSON](#assets--catalog--schemas--directoryrequest--输入) · [响应](#assets--catalog--routes--inspect-folder--response-post-catalogsource-folder--响应) |
| `GET` | `/astrophoto/v1/catalog/subframe_collection/{id}/files` | 200 | [collection_files](../../../astrophoto/assets/catalog/routes.py) | library | [路径](#api--contract--idpath--输入) · [查询](#assets--catalog--schemas--membersquery--输入) · [响应](#assets--catalog--schemas--memberpage--响应) |
| `GET` | `/astrophoto/v1/catalog/subframe_collection/{id}/files/{file_id}` | 200 | [collection_file](../../../astrophoto/assets/catalog/routes.py) | library | [路径](#assets--catalog--schemas--memberpath--输入) · [响应](#assets--catalog--schemas--subframefile--响应) |
| `GET` | `/astrophoto/v1/catalog/subframe_collection/{id}/files/{file_id}/deletion-impact` | 200 | [member_impact](../../../astrophoto/assets/catalog/routes.py) | library | [路径](#assets--catalog--schemas--memberpath--输入) · [响应](#assets--library--managed-schemas--deletionimpact--响应) |
| `POST` | `/astrophoto/v1/catalog/subframe_collection/{id}/files` | 202 | [append_subframes](../../../astrophoto/assets/catalog/routes.py) | library · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#assets--imports--schemas--catalogimportsources--输入) · [响应](#assets--imports--schemas--catalogtask--响应) |
| `DELETE` | `/astrophoto/v1/catalog/subframe_collection/{id}/files/{file_id}` | 200 | [remove_member](../../../astrophoto/assets/catalog/routes.py) | library · JSON ≤ 65536 B | [路径](#assets--catalog--schemas--memberpath--输入) · [JSON](#assets--library--managed-schemas--deleterequest--输入) · [响应](#assets--library--managed-schemas--deletionreceipt--响应) |
| `POST` | `/astrophoto/v1/catalog/subframe_collection/{id}/bindings` | 200 | [assignments](../../../astrophoto/assets/catalog/routes.py) | library · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#assets--catalog--schemas--bindmasters--输入) · [响应](#assets--catalog--schemas--comparisons--响应) |
| `GET` | `/astrophoto/v1/catalog/subframe_collection/{id}/bindings` | 200 | [linked_masters](../../../astrophoto/assets/catalog/routes.py) | library | [路径](#api--contract--idpath--输入) · [响应](#assets--catalog--schemas--masterlist--响应) |
| `DELETE` | `/astrophoto/v1/catalog/subframe_collection/{id}/bindings/{master_id}` | 200 | [unlink](../../../astrophoto/assets/catalog/routes.py) | library | [路径](#assets--catalog--schemas--bindingpath--输入) · [响应](#assets--catalog--schemas--unlinked--响应) |
| `DELETE` | `/astrophoto/v1/catalog/subframe_collection/{id}` | 200 | [remove_collection](../../../astrophoto/assets/catalog/routes.py) | library · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#assets--library--managed-schemas--deleterequest--输入) · [响应](#assets--library--managed-schemas--deletionreceipt--响应) |
| `GET` | `/astrophoto/v1/catalog/{resource}/{id}/deletion-impact` | 200 | [resource_impact](../../../astrophoto/assets/catalog/routes.py) | library | [路径](#assets--catalog--schemas--resourcepath--输入) · [响应](#assets--library--managed-schemas--deletionimpact--响应) |
| `GET` | `/astrophoto/v1/catalog/{resource}` | 200 | [listing](../../../astrophoto/assets/catalog/routes.py) | library | [路径](#assets--catalog--schemas--listingpath--输入) · [查询](#assets--catalog--schemas--catalogquery--输入) · [响应](#assets--catalog--schemas--catalogpage--响应) |
| `GET` | `/astrophoto/v1/catalog/{resource}/{id}` | 200 | [detail](../../../astrophoto/assets/catalog/routes.py) | library | [路径](#assets--catalog--schemas--resourcepath--输入) · [查询](#assets--catalog--schemas--detailquery--输入) · [响应](#assets--catalog--schemas--catalogresource--响应) |
| `PATCH` | `/astrophoto/v1/catalog/{resource}/{id}` | 200 | [edit](../../../astrophoto/assets/catalog/routes.py) | library · JSON ≤ 65536 B | [路径](#assets--catalog--schemas--resourcepath--输入) · [JSON](#assets--catalog--schemas--resourcepatch--输入) · [响应](#assets--catalog--schemas--catalogresource--响应) |
| `DELETE` | `/astrophoto/v1/catalog/{resource}/{id}` | 200 | [remove_file](../../../astrophoto/assets/catalog/routes.py) | library · JSON ≤ 65536 B | [路径](#assets--catalog--schemas--resourcepath--输入) · [JSON](#assets--library--managed-schemas--deleterequest--输入) · [响应](#assets--library--managed-schemas--deletionreceipt--响应) |

## 浏览器直传

| 方法 | 路径 | 成功码 | 处理器与源码 | 访问与正文 | 字段模型 |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/astrophoto/v1/library/direct-imports/preview` | 200 | [preview](../../../astrophoto/assets/direct_imports/routes.py) | direct · JSON ≤ 16777216 B | [JSON](#assets--direct-imports--schemas--previewrequest--输入) · [响应](#assets--direct-imports--schemas--previewresponse--响应) |
| `POST` | `/astrophoto/v1/library/direct-imports` | 201 | [start](../../../astrophoto/assets/direct_imports/routes.py) | direct · JSON ≤ 65536 B | [JSON](#assets--direct-imports--schemas--startrequest--输入) · [响应](#assets--direct-imports--schemas--jobresponse--响应) |
| `GET` | `/astrophoto/v1/library/direct-imports/{id}` | 200 | [status](../../../astrophoto/assets/direct_imports/routes.py) | direct | [路径](#api--contract--idpath--输入) · [响应](#assets--direct-imports--schemas--jobresponse--响应) |
| `DELETE` | `/astrophoto/v1/library/direct-imports/{id}` | 200 | [cancel](../../../astrophoto/assets/direct_imports/routes.py) | direct · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#api--contract--empty--输入) · [响应](#assets--direct-imports--schemas--jobresponse--响应) |
| `PUT` | `/astrophoto/v1/library/direct-imports/{id}/files/{entry_id}` | 200 | [put_file](../../../astrophoto/assets/direct_imports/routes.py) | direct · 原始文件流 | [路径](#assets--direct-imports--schemas--uploadpath--输入) · [查询](#assets--direct-imports--schemas--uploadquery--输入) · [响应](#assets--direct-imports--schemas--filereceipt--响应) |

## 设备和设备组合

| 方法 | 路径 | 成功码 | 处理器与源码 | 访问与正文 | 字段模型 |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/astrophoto/v1/equipment` | 200 | [listing](../../../astrophoto/equipment/devices/routes.py) | equipment | [查询](#equipment--devices--schemas--devicequery--输入) · [响应](#equipment--devices--schemas--devicepage--响应) |
| `GET` | `/astrophoto/v1/equipment/{id}` | 200 | [detail](../../../astrophoto/equipment/devices/routes.py) | equipment | [路径](#api--contract--idpath--输入) · [响应](#equipment--devices--schemas--devicedetail--响应) |
| `POST` | `/astrophoto/v1/equipment` | 201 | [create](../../../astrophoto/equipment/devices/routes.py) | equipment · JSON ≤ 65536 B | [JSON](#equipment--devices--schemas--createdevice--输入) · [响应](#equipment--devices--schemas--devicedetail--响应) |
| `PATCH` | `/astrophoto/v1/equipment/{id}` | 200 | [edit](../../../astrophoto/equipment/devices/routes.py) | equipment · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#equipment--devices--schemas--patchdevice--输入) · [响应](#equipment--devices--schemas--devicedetail--响应) |
| `DELETE` | `/astrophoto/v1/equipment/{id}` | 204 | [remove](../../../astrophoto/equipment/devices/routes.py) | equipment · JSON ≤ 65536 B · 空响应 | [路径](#api--contract--idpath--输入) · [JSON](#api--contract--empty--输入) |
| `POST` | `/astrophoto/v1/equipment/{id}/archive` | 200 | [archive](../../../astrophoto/equipment/devices/routes.py) | equipment · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#api--contract--empty--输入) · [响应](#equipment--devices--schemas--devicedetail--响应) |
| `POST` | `/astrophoto/v1/equipment/{id}/restore` | 200 | [restore](../../../astrophoto/equipment/devices/routes.py) | equipment · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#api--contract--empty--输入) · [响应](#equipment--devices--schemas--devicedetail--响应) |
| `GET` | `/astrophoto/v1/optical-trains` | 200 | [listing](../../../astrophoto/equipment/trains/routes.py) | equipment | [查询](#equipment--trains--schemas--trainquery--输入) · [响应](#equipment--trains--schemas--trainpage--响应) |
| `POST` | `/astrophoto/v1/optical-trains` | 201 | [create](../../../astrophoto/equipment/trains/routes.py) | equipment · JSON ≤ 65536 B | [JSON](#equipment--trains--schemas--createtrain--输入) · [响应](#equipment--trains--schemas--traindetail--响应) |
| `GET` | `/astrophoto/v1/optical-trains/{id}` | 200 | [detail](../../../astrophoto/equipment/trains/routes.py) | equipment | [路径](#api--contract--idpath--输入) · [响应](#equipment--trains--schemas--traindetail--响应) |
| `DELETE` | `/astrophoto/v1/optical-trains/{id}` | 204 | [remove](../../../astrophoto/equipment/trains/routes.py) | equipment · JSON ≤ 65536 B · 空响应 | [路径](#api--contract--idpath--输入) · [JSON](#api--contract--empty--输入) |
| `PATCH` | `/astrophoto/v1/optical-trains/{id}` | 200 | [edit](../../../astrophoto/equipment/trains/routes.py) | equipment · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#equipment--trains--schemas--patchtrain--输入) · [响应](#equipment--trains--schemas--traindetail--响应) |
| `POST` | `/astrophoto/v1/optical-trains/{id}/archive` | 200 | [archive](../../../astrophoto/equipment/trains/routes.py) | equipment · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#api--contract--empty--输入) · [响应](#equipment--trains--schemas--traindetail--响应) |
| `POST` | `/astrophoto/v1/optical-trains/{id}/restore` | 200 | [restore](../../../astrophoto/equipment/trains/routes.py) | equipment · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#api--contract--empty--输入) · [响应](#equipment--trains--schemas--traindetail--响应) |

## 素材记录、导入与受管文件

| 方法 | 路径 | 成功码 | 处理器与源码 | 访问与正文 | 字段模型 |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/astrophoto/v1/library/catalog-import` | 202 | [catalog_import](../../../astrophoto/assets/imports/routes.py) | library · agent · JSON ≤ 65536 B | [JSON](#assets--imports--schemas--agentcatalogimport--输入) · [响应](#assets--imports--schemas--catalogtask--响应) |
| `GET` | `/astrophoto/v1/library/catalog-import/{id}` | 200 | [catalog_status](../../../astrophoto/assets/imports/routes.py) | library · agent | [路径](#assets--imports--schemas--taskpath--输入) · [响应](#assets--imports--schemas--importstatus--响应) |
| `POST` | `/astrophoto/v1/library/imports/{id}/retry-remaining` | 202 | [retry_remaining](../../../astrophoto/assets/imports/routes.py) | library · browser · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#api--contract--empty--输入) · [响应](#assets--imports--schemas--operationid--响应) |
| `GET` | `/astrophoto/v1/fits/assets` | 200 | [frames](../../../astrophoto/assets/library/fits_routes.py) | storage | [查询](#assets--library--fits-routes--fitsquery--输入) · [响应](#assets--library--fits-routes--fitspage--响应) |
| `GET` | `/astrophoto/v1/library/assets` | 200 | [list_assets](../../../astrophoto/assets/library/routes.py) | library | [查询](#assets--library--schemas--assetlistquery--输入) · [响应](#assets--library--schemas--assetpage--响应) |
| `GET` | `/astrophoto/v1/library/assets/{id}` | 200 | [asset_detail](../../../astrophoto/assets/library/routes.py) | library | [路径](#api--contract--idpath--输入) · [响应](#assets--library--schemas--assetrecord--响应) |
| `GET` | `/astrophoto/v1/library/import-groups` | 200 | [list_groups](../../../astrophoto/assets/library/routes.py) | library | [查询](#assets--library--schemas--groupquery--输入) · [响应](#assets--library--schemas--importgrouppage--响应) |
| `POST` | `/astrophoto/v1/library/assets` | 201 | [collect_output](../../../astrophoto/assets/library/routes.py) | library · JSON ≤ 65536 B | [JSON](#assets--library--schemas--collectoutput--输入) · [响应](#assets--library--schemas--assetrecord--响应) |
| `PATCH` | `/astrophoto/v1/library/assets/{id}` | 200 | [update_asset](../../../astrophoto/assets/library/routes.py) | library · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#assets--library--schemas--editfile--输入) · [响应](#assets--library--schemas--assetrecord--响应) |
| `GET` | `/astrophoto/v1/library/assets/{id}/deletion-impact` | 200 | [deletion_impact](../../../astrophoto/assets/library/routes.py) | library | [路径](#api--contract--idpath--输入) · [响应](#assets--library--managed-schemas--deletionimpact--响应) |
| `DELETE` | `/astrophoto/v1/library/assets/{id}` | 200 | [remove_file](../../../astrophoto/assets/library/routes.py) | library · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#assets--library--managed-schemas--deleterequest--输入) · [响应](#assets--library--managed-schemas--deletionreceipt--响应) |

## Siril Bundle

| 方法 | 路径 | 成功码 | 处理器与源码 | 访问与正文 | 字段模型 |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/astrophoto/v1/software/siril` | 200 | [status](../../../extension/siril/routes.py) | storage | [响应](#extension--siril--schemas--softwarestatus--响应) |
| `POST` | `/astrophoto/v1/software/siril/discover` | 200 | [discover](../../../extension/siril/routes.py) | storage | [响应](#extension--siril--schemas--softwarediscovery--响应) |
| `PUT` | `/astrophoto/v1/software/siril` | 200 | [save](../../../extension/siril/routes.py) | storage · JSON ≤ 65536 B | [JSON](#extension--siril--schemas--softwarepath--输入) · [响应](#extension--siril--schemas--softwarestatus--响应) |
| `DELETE` | `/astrophoto/v1/software/siril` | 200 | [clear](../../../extension/siril/routes.py) | storage | [响应](#extension--siril--schemas--softwarestatus--响应) |
| `PUT` | `/astrophoto/v1/software/siril/enabled` | 200 | [set_enabled](../../../extension/siril/routes.py) | storage · JSON ≤ 65536 B | [JSON](#extension--siril--schemas--softwareenabled--输入) · [响应](#extension--siril--schemas--softwarestatus--响应) |
| `GET` | `/astrophoto/v1/software/siril/commands` | 200 | [commands](../../../extension/siril/routes.py) | storage | [响应](#extension--siril--schemas--commandcatalogue--响应) |
| `GET` | `/astrophoto/v1/siril/spcc-references` | 200 | [spcc_references](../../../extension/siril/routes.py) |  |  |
| `POST` | `/astrophoto/v1/siril/crop-preview` | 200 | [crop_preview](../../../extension/siril/preview_routes.py) |  |  |
| `POST` | `/astrophoto/v1/siril/result-preview` | 202 | [start_result_preview](../../../extension/siril/preview_routes.py) |  |  |
| `POST` | `/astrophoto/v1/siril/single-image-preview/{kind}` | 202 | [start_single_image_preview](../../../extension/siril/preview_routes.py) |  |  |
| `POST` | `/astrophoto/v1/previews/siril/{command_id}` | 202 | [start_preview](../../../extension/siril/preview_routes.py) |  |  |
| `GET` | `/astrophoto/v1/previews/jobs/{id}` | 200 | [preview_status](../../../extension/siril/preview_routes.py) |  |  |
| `POST` | `/astrophoto/v1/previews/jobs/{id}/cancel` | 200 | [cancel_preview](../../../extension/siril/preview_routes.py) |  |  |
| `GET` | `/astrophoto/v1/previews/jobs/{id}/validate` | 200 | [validate_preview](../../../extension/siril/preview_routes.py) |  |  |
| `GET` | `/astrophoto/v1/previews/jobs/{id}/{side}` | 200 | [image](../../../extension/siril/preview_routes.py) |  |  |

## 状态

| 方法 | 路径 | 成功码 | 处理器与源码 | 访问与正文 | 字段模型 |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/astrophoto/v1/status` | 200 | [status_handler](../../../astrophoto/system/routes.py) | public | [响应](#system--schemas--systemstatus--响应) |

## 存储

| 方法 | 路径 | 成功码 | 处理器与源码 | 访问与正文 | 字段模型 |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/astrophoto/v1/storage` | 200 | [snapshot](../../../astrophoto/storage/routes.py) | storage | [响应](#storage--schemas--storagestatus--响应) |
| `POST` | `/astrophoto/v1/storage/open` | 200 | [open_storage](../../../astrophoto/storage/routes.py) | storage_open · browser · JSON ≤ 65536 B | [JSON](#api--contract--empty--输入) · [响应](#storage--schemas--storageopenreceipt--响应) |
| `GET` | `/astrophoto/v1/storage/operations` | 200 | [list_operations](../../../astrophoto/storage/routes.py) | storage | [响应](#storage--schemas--operationlist--响应) |
| `POST` | `/astrophoto/v1/storage/init` | 200 | [init_storage](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [JSON](#api--contract--empty--输入) · [响应](#storage--schemas--storagelayoutreceipt--响应) |
| `PATCH` | `/astrophoto/v1/storage/settings` | 200 | [settings](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [JSON](#storage--schemas--settingsupdate--输入) · [响应](#storage--schemas--storagesettings--响应) |
| `PUT` | `/astrophoto/v1/storage/location-policy` | 200 | [update_location_policy](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [JSON](#storage--schemas--locationpolicy--输入) · [响应](#storage--schemas--updated--响应) |
| `POST` | `/astrophoto/v1/storage/locations` | 201 | [add_location](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [JSON](#storage--schemas--addlocation--输入) · [响应](#storage--schemas--locationreceipt--响应) |
| `GET` | `/astrophoto/v1/storage/directories` | 200 | [browse_directories](../../../astrophoto/storage/routes.py) | storage | [查询](#storage--schemas--directoryquery--输入) · [响应](#storage--schemas--directorylisting--响应) |
| `GET` | `/astrophoto/v1/storage/collection-folder/{id}` | 200 | [collection_folder](../../../astrophoto/storage/routes.py) | storage | [路径](#api--contract--idpath--输入) · [响应](#storage--schemas--pathreceipt--响应) |
| `POST` | `/astrophoto/v1/storage/native-picker` | 200 | [native_picker](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [JSON](#storage--schemas--nativepickerrequest--输入) · [响应](#storage--routes--native-picker--response-post-storagenative-picker--响应) |
| `PATCH` | `/astrophoto/v1/storage/locations/{id}` | 200 | [update_location](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#storage--schemas--updatelocation--输入) · [响应](#storage--schemas--locationreceipt--响应) |
| `DELETE` | `/astrophoto/v1/storage/locations/{id}` | 200 | [remove_location](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#storage--schemas--removelocation--输入) · [响应](#storage--schemas--locationremoval--响应) |
| `POST` | `/astrophoto/v1/storage/locations/{id}/validate` | 200 | [validate_location](../../../astrophoto/storage/routes.py) | storage | [路径](#api--contract--idpath--输入) · [响应](#storage--schemas--locationreceipt--响应) |
| `POST` | `/astrophoto/v1/storage/locations/{id}/relocate` | 200 | [relocate](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#storage--schemas--relocatelocation--输入) · [响应](#storage--schemas--locationreceipt--响应) |
| `PATCH` | `/astrophoto/v1/storage/locations/{id}/volume` | 200 | [update_volume](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#storage--schemas--volumeupdate--输入) · [响应](#storage--schemas--volumestatus--响应) |
| `POST` | `/astrophoto/v1/storage/cache/configure` | 200 | [configure_cache](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [JSON](#storage--schemas--cacheconfigure--输入) · [响应](#storage--schemas--cachestatus--响应) |
| `POST` | `/astrophoto/v1/storage/cache/clear` | 200 | [clear_cache](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [JSON](#storage--schemas--cacheclear--输入) · [响应](#storage--schemas--cacheclearreceipt--响应) |
| `POST` | `/astrophoto/v1/storage/migrations/preflight` | 200 | [migration_preflight](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [JSON](#storage--routes--migration-preflight--body-post-storagemigrationspreflight--输入) · [响应](#storage--schemas--migrationpreflight--响应) |
| `POST` | `/astrophoto/v1/storage/data-root/preflight` | 200 | [data_root_preflight](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [JSON](#storage--schemas--migrationroottarget--输入) · [响应](#storage--schemas--rootpreflight--响应) |
| `POST` | `/astrophoto/v1/storage/migrations` | 202 | [start_migration](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [JSON](#storage--routes--start-migration--body-post-storagemigrations--输入) · [响应](#storage--schemas--operationid--响应) |
| `GET` | `/astrophoto/v1/storage/migrations/{id}` | 200 | [migration_status](../../../astrophoto/storage/routes.py) | storage | [路径](#api--contract--idpath--输入) · [响应](#storage--schemas--operationstatus--响应) |
| `POST` | `/astrophoto/v1/storage/migrations/{id}/cancel` | 200 | [cancel_migration](../../../astrophoto/storage/routes.py) | storage | [路径](#api--contract--idpath--输入) · [响应](#storage--schemas--operationstatus--响应) |
| `POST` | `/astrophoto/v1/storage/migrations/{id}/retry` | 202 | [retry_migration](../../../astrophoto/storage/routes.py) | storage | [路径](#api--contract--idpath--输入) · [响应](#storage--schemas--operationstatus--响应) |
| `POST` | `/astrophoto/v1/storage/migrations/{id}/discard-target` | 200 | [discard_migration_target](../../../astrophoto/storage/routes.py) | storage · JSON ≤ 65536 B | [路径](#api--contract--idpath--输入) · [JSON](#storage--schemas--discardmigration--输入) · [响应](#storage--schemas--discardreceipt--响应) |

## 工作流执行

| 方法 | 路径 | 成功码 | 处理器与源码 | 访问与正文 | 字段模型 |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/astrophoto/v1/workflow/status` | 200 | [_handle](../../../astrophoto/workflow/execution/routes.py) |  |  |
| `POST` | `/astrophoto/v1/workflow/jobs/{id}/cancel` | 200 | [_handle](../../../astrophoto/workflow/execution/routes.py) |  |  |
| `GET` | `/astrophoto/v1/workflow/artifacts/{id}` | 200 | [_handle](../../../astrophoto/workflow/execution/routes.py) |  |  |

## 工作流预览

| 方法 | 路径 | 成功码 | 处理器与源码 | 访问与正文 | 字段模型 |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/astrophoto/v1/previews/settings` | 200 | [get_preview_settings](../../../astrophoto/workflow/preview/routes.py) | storage | [响应](#workflow--preview--schemas--previewsettings--响应) |
| `PUT` | `/astrophoto/v1/previews/settings` | 200 | [set_preview_settings](../../../astrophoto/workflow/preview/routes.py) | storage · JSON ≤ 65536 B | [JSON](#workflow--preview--schemas--updatepreviewsettings--输入) · [响应](#workflow--preview--schemas--previewsettings--响应) |
| `DELETE` | `/astrophoto/v1/node-results/{owner}` | 200 | [retire_node_result](../../../astrophoto/workflow/preview/routes.py) | storage | [路径](#workflow--preview--schemas--resultowner--输入) · [响应](#api--contract--empty--响应) |

## 字段模型

每个模型按导入名与使用方向索引。属性、约束、联合类型及嵌套结构可在机器可读清单的 `http_schemas` 中按 JSON Pointer 解析。[清单](../inventory.json)

### api / contract / Empty · 响应

`serialization.astrophoto.api.contract.Empty`。空对象 `{}`。

### assets / catalog / routes / inspect folder / response POST /catalog/source-folder · 响应

`serialization.astrophoto.assets.catalog.routes.inspect_folder.response POST /catalog/source-folder`。适用结构 `NamedFiles`、`FileNamePage`。

### assets / catalog / schemas / CatalogPage · 响应

`serialization.astrophoto.assets.catalog.schemas.CatalogPage`。必填 `items`、`next`、`total`。

### assets / catalog / schemas / CatalogResource · 响应

`serialization.astrophoto.assets.catalog.schemas.CatalogResource`。适用结构 `CollectionRecord`、`VideoRecord`、`ImageRecord`、`MasterRecord`。按 `asset_type` 区分。

### assets / catalog / schemas / Comparisons · 响应

`serialization.astrophoto.assets.catalog.schemas.Comparisons`。必填 `items`。

### assets / catalog / schemas / MasterList · 响应

`serialization.astrophoto.assets.catalog.schemas.MasterList`。必填 `items`。

### assets / catalog / schemas / MemberPage · 响应

`serialization.astrophoto.assets.catalog.schemas.MemberPage`。必填 `collection_name`、`items`、`next`、`total`。

### assets / catalog / schemas / SubframeFile · 响应

`serialization.astrophoto.assets.catalog.schemas.SubframeFile`。必填 `collection_id`、`file_name`、`file_path`、`id`、`relative_path`、`size_bytes`、`workspace_id`。

### assets / catalog / schemas / Unlinked · 响应

`serialization.astrophoto.assets.catalog.schemas.Unlinked`。必填 `deleted`。

### assets / direct imports / schemas / FileReceipt · 响应

`serialization.astrophoto.assets.direct_imports.schemas.FileReceipt`。必填 `id`、`status`、`workspace_id`。

### assets / direct imports / schemas / JobResponse · 响应

`serialization.astrophoto.assets.direct_imports.schemas.JobResponse`。必填 `binding_error`、`copied`、`entries`、`failed`、`group_id`、`id`、`pending`、`phase`、`total`。

### assets / direct imports / schemas / PreviewResponse · 响应

`serialization.astrophoto.assets.direct_imports.schemas.PreviewResponse`。必填 `failed`、`file_count`、`preview_id`、`size_bytes`、`workspaces`。可选 `calibration`。

### assets / imports / schemas / AssetPath · 响应

`serialization.astrophoto.assets.imports.schemas.AssetPath`。必填 `path`。

### assets / imports / schemas / CatalogTask · 响应

`serialization.astrophoto.assets.imports.schemas.CatalogTask`。必填 `operation_id`、`task`。

### assets / imports / schemas / ImportStatus · 响应

`serialization.astrophoto.assets.imports.schemas.ImportStatus`。必填 `cancel_requested`、`error`、`kind`、`operation_id`、`phase`、`receipt`、`status`、`workspace_id`。

### assets / imports / schemas / OperationId · 响应

`serialization.astrophoto.assets.imports.schemas.OperationId`。必填 `operation_id`。

### assets / imports / schemas / PreviewResult · 响应

`serialization.astrophoto.assets.imports.schemas.PreviewResult`。必填 `failed`、`file_count`、`free_bytes`、`originals_retained`、`size_bytes`、`workspace_id`。可选 `calibration`、`errors`、`preview_id`。

### assets / library / fits routes / FitsPage · 响应

`serialization.astrophoto.assets.library.fits_routes.FitsPage`。必填 `assets`、`next`。

### assets / library / managed schemas / DeletionImpact · 响应

`serialization.astrophoto.assets.library.managed_schemas.DeletionImpact`。必填 `asset_ids`、`calibration_bindings`、`files`、`has_associations`、`id`、`impact_revision`、`kind`、`member_id`、`name`、`projects`、`revision`、`sources`。

### assets / library / managed schemas / DeletionReceipt · 响应

`serialization.astrophoto.assets.library.managed_schemas.DeletionReceipt`。必填 `cleanup_pending`、`deleted`、`deleted_files`、`id`、`removed_asset_ids`、`removed_associations`。

### assets / library / schemas / AssetPage · 响应

`serialization.astrophoto.assets.library.schemas.AssetPage`。必填 `items`、`next`。

### assets / library / schemas / AssetRecord · 响应

`serialization.astrophoto.assets.library.schemas.AssetRecord`。必填 `attributes`、`available`、`id`、`import_group_id`、`import_index`、`mtime_ns`、`name`、`reason`、`revision`、`size_bytes`、`workspace_id`。可选 `catalog_resource`。

### assets / library / schemas / ImportGroupPage · 响应

`serialization.astrophoto.assets.library.schemas.ImportGroupPage`。必填 `items`、`next`。

### assets / projects / routes / list projects / response GET /catalog/projects · 响应

`serialization.astrophoto.assets.projects.routes.list_projects.response GET /catalog/projects`。适用结构 `ProjectPage`、`Summary`、`Tree`、`NodePage`、`DescendantPage`、`Impact`、`NodeDetails`、`ReferenceDetails`。

### assets / projects / schemas / Nodes · 响应

`serialization.astrophoto.assets.projects.schemas.Nodes`。必填 `items`。

### assets / projects / schemas / ProjectNode · 响应

`serialization.astrophoto.assets.projects.schemas.ProjectNode`。适用结构 `FolderRecord`、`ReferenceRecord`。按 `kind` 区分。

### assets / projects / schemas / ProjectRecord · 响应

`serialization.astrophoto.assets.projects.schemas.ProjectRecord`。必填 `created_at_utc`、`id`、`name`、`notes`、`revision`、`updated_at_utc`。

### assets / projects / schemas / ProjectView · 响应

`serialization.astrophoto.assets.projects.schemas.ProjectView`。适用结构 `Summary`、`Tree`、`NodePage`、`DescendantPage`、`Impact`、`NodeDetails`、`ReferenceDetails`。

### assets / projects / schemas / Removal · 响应

`serialization.astrophoto.assets.projects.schemas.Removal`。必填 `affected_folders`、`affected_references`、`deleted`、`id`。

### equipment / devices / schemas / DeviceDetail · 响应

`serialization.astrophoto.equipment.devices.schemas.DeviceDetail`。必填 `archived_at_utc`、`created_at_utc`、`equipment_type`、`id`、`name`、`notes`、`product_name`、`row_version`、`updated_at_utc`、`usage_summary`。

### equipment / devices / schemas / DevicePage · 响应

`serialization.astrophoto.equipment.devices.schemas.DevicePage`。必填 `items`、`next`、`total`。

### equipment / trains / schemas / TrainDetail · 响应

`serialization.astrophoto.equipment.trains.schemas.TrainDetail`。必填 `accessory_id`、`archived_at_utc`、`camera_id`、`components`、`created_at_utc`、`deleted_at_utc`、`filter_ids`、`id`、`name`、`notes`、`other_ids`、`primary_optics_id`、`row_version`、`status`、`summary`、`updated_at_utc`。

### equipment / trains / schemas / TrainPage · 响应

`serialization.astrophoto.equipment.trains.schemas.TrainPage`。必填 `items`、`next`、`total`。

### storage / routes / native picker / response POST /storage/native-picker · 响应

`serialization.astrophoto.storage.routes.native_picker.response POST /storage/native-picker`。适用结构 `NativePickerPath`、`NativePickerPaths`。

### storage / schemas / CacheClearReceipt · 响应

`serialization.astrophoto.storage.schemas.CacheClearReceipt`。必填 `failed`、`removed`、`removed_bytes`、`skipped`。

### storage / schemas / CacheStatus · 响应

`serialization.astrophoto.storage.schemas.CacheStatus`。必填 `path`、`status`。

### storage / schemas / DirectoryListing · 响应

`serialization.astrophoto.storage.schemas.DirectoryListing`。必填 `directories`、`parent`、`path`。可选 `files`。

### storage / schemas / DiscardReceipt · 响应

`serialization.astrophoto.storage.schemas.DiscardReceipt`。必填 `files`、`removed`。

### storage / schemas / LocationReceipt · 响应

`serialization.astrophoto.storage.schemas.LocationReceipt`。必填 `id`、`status`。

### storage / schemas / LocationRemoval · 响应

`serialization.astrophoto.storage.schemas.LocationRemoval`。必填 `removed`。

### storage / schemas / MigrationPreflight · 响应

`serialization.astrophoto.storage.schemas.MigrationPreflight`。必填 `plan_id`、`source`、`target`。

### storage / schemas / OperationId · 响应

`serialization.astrophoto.storage.schemas.OperationId`。必填 `operation_id`。

### storage / schemas / OperationList · 响应

`serialization.astrophoto.storage.schemas.OperationList`。必填 `operations`。

### storage / schemas / OperationStatus · 响应

`serialization.astrophoto.storage.schemas.OperationStatus`。必填 `kind`、`operation_id`、`phase`。可选 `status`。

### storage / schemas / PathReceipt · 响应

`serialization.astrophoto.storage.schemas.PathReceipt`。必填 `path`。

### storage / schemas / RootPreflight · 响应

`serialization.astrophoto.storage.schemas.RootPreflight`。必填 `source`、`target`。

### storage / schemas / StorageLayoutReceipt · 响应

`serialization.astrophoto.storage.schemas.StorageLayoutReceipt`。必填 `checks`、`created`、`data_root`、`status`。

### storage / schemas / StorageOpenReceipt · 响应

`serialization.astrophoto.storage.schemas.StorageOpenReceipt`。必填 `capabilities`、`data_root`、`lifecycle_status`、`status`、`storage_instance_id`。可选 `error`、`reason`。

### storage / schemas / StorageSettings · 响应

`serialization.astrophoto.storage.schemas.StorageSettings`。必填 `revision`。

### storage / schemas / StorageStatus · 响应

`serialization.astrophoto.storage.schemas.StorageStatus`。必填 `capabilities`、`data_root`、`lifecycle_status`、`status`、`storage_instance_id`。可选 `error`、`reason`。

### storage / schemas / Updated · 响应

`serialization.astrophoto.storage.schemas.Updated`。必填 `updated`。

### storage / schemas / VolumeStatus · 响应

`serialization.astrophoto.storage.schemas.VolumeStatus`。必填 `id`。

### system / schemas / SystemStatus · 响应

`serialization.astrophoto.system.schemas.SystemStatus`。必填 `api_version`、`capabilities`、`data_home`、`extension`、`runtime`、`status`、`storage`、`storage_instance_id`。

### workflow / preview / schemas / PreviewSettings · 响应

`serialization.astrophoto.workflow.preview.schemas.PreviewSettings`。必填 `canvas`、`canvas_max`、`canvas_min`、`revision`。

### extension / siril / schemas / CommandCatalogue · 响应

`serialization.extension.siril.schemas.CommandCatalogue`。必填 `commands`、`version`。

### extension / siril / schemas / SoftwareDiscovery · 响应

`serialization.extension.siril.schemas.SoftwareDiscovery`。必填 `candidates`、`state`。

### extension / siril / schemas / SoftwareStatus · 响应

`serialization.extension.siril.schemas.SoftwareStatus`。必填 `enabled`、`os`、`state`、`target_version`。可选 `path`、`verified_at`、`version`。

### api / contract / Empty · 输入

`validation.astrophoto.api.contract.Empty`。空对象 `{}`。

### api / contract / IdPath · 输入

`validation.astrophoto.api.contract.IdPath`。必填 `id`。

### assets / catalog / schemas / BindMasters · 输入

`validation.astrophoto.assets.catalog.schemas.BindMasters`。必填 `master_ids`。可选 `preview`。

### assets / catalog / schemas / BindingPath · 输入

`validation.astrophoto.assets.catalog.schemas.BindingPath`。必填 `id`、`master_id`。

### assets / catalog / schemas / CatalogQuery · 输入

`validation.astrophoto.assets.catalog.schemas.CatalogQuery`。可选 `after`、`asset_type`、`binning`、`calibration_state`、`camera`、`collection`、`equipment`、`exact_name`、`exposure_seconds`、`filter`、`frame_type`、`gain`、`iso`、`limit`、`master_type`、`offset`、`q`、`readout_mode`、`sort`、`temperature_c`。

### assets / catalog / schemas / DetailQuery · 输入

`validation.astrophoto.assets.catalog.schemas.DetailQuery`。可选 `bindings`、`summary`。

### assets / catalog / schemas / DirectoryQuery · 输入

`validation.astrophoto.assets.catalog.schemas.DirectoryQuery`。可选 `after`、`limit`。

### assets / catalog / schemas / DirectoryRequest · 输入

`validation.astrophoto.assets.catalog.schemas.DirectoryRequest`。必填 `path`。

### assets / catalog / schemas / ListingPath · 输入

`validation.astrophoto.assets.catalog.schemas.ListingPath`。必填 `resource`。

### assets / catalog / schemas / MemberPath · 输入

`validation.astrophoto.assets.catalog.schemas.MemberPath`。必填 `file_id`、`id`。

### assets / catalog / schemas / MembersQuery · 输入

`validation.astrophoto.assets.catalog.schemas.MembersQuery`。可选 `after`、`limit`、`view`。

### assets / catalog / schemas / ResourcePatch · 输入

`validation.astrophoto.assets.catalog.schemas.ResourcePatch`。适用结构 `CollectionPatch`、`ImagePatch`、`VideoPatch`。

### assets / catalog / schemas / ResourcePath · 输入

`validation.astrophoto.assets.catalog.schemas.ResourcePath`。必填 `id`、`resource`。

### assets / direct imports / schemas / PreviewRequest · 输入

`validation.astrophoto.assets.direct_imports.schemas.PreviewRequest`。必填 `files`、`settings_revision`。可选 `attributes`、`catalog`、`parallel`、`workspace_ids`。

### assets / direct imports / schemas / StartRequest · 输入

`validation.astrophoto.assets.direct_imports.schemas.StartRequest`。必填 `idempotency_key`、`preview_id`。

### assets / direct imports / schemas / UploadPath · 输入

`validation.astrophoto.assets.direct_imports.schemas.UploadPath`。必填 `entry_id`、`id`。

### assets / direct imports / schemas / UploadQuery · 输入

`validation.astrophoto.assets.direct_imports.schemas.UploadQuery`。可选 `workspace_id`。

### assets / imports / schemas / AgentCatalogImport · 输入

`validation.astrophoto.assets.imports.schemas.AgentCatalogImport`。必填 `catalog`、`sources`。可选 `operation_id`。

### assets / imports / schemas / CatalogImportSources · 输入

`validation.astrophoto.assets.imports.schemas.CatalogImportSources`。必填 `sources`。可选 `operation_id`。

### assets / imports / schemas / ImportPreview · 输入

`validation.astrophoto.assets.imports.schemas.ImportPreview`。必填 `sources`。可选 `allow_duplicate`、`attributes`、`catalog`、`settings_revision`、`workspace_id`。

### assets / imports / schemas / ImportSubmission · 输入

`validation.astrophoto.assets.imports.schemas.ImportSubmission`。必填 `idempotency_key`、`sources`。可选 `allow_duplicate`、`attributes`、`catalog`、`preview_id`、`settings_revision`、`workspace_id`。

### assets / imports / schemas / TaskPath · 输入

`validation.astrophoto.assets.imports.schemas.TaskPath`。必填 `id`。

### assets / library / fits routes / FitsQuery · 输入

`validation.astrophoto.assets.library.fits_routes.FitsQuery`。可选 `after`。

### assets / library / managed schemas / DeleteRequest · 输入

`validation.astrophoto.assets.library.managed_schemas.DeleteRequest`。可选 `impact_revision`、`revision`。

### assets / library / schemas / AssetListQuery · 输入

`validation.astrophoto.assets.library.schemas.AssetListQuery`。可选 `after`、`asset_ids`、`available`、`band`、`batch`、`binning`、`calibration_method`、`calibration_source_asset_id`、`calibration_state`、`camera_id`、`captured_at`、`channel`、`equipment_ids`、`exclude_calibration`、`exposure`、`extension`、`file_kind`、`filter`、`fwhm`、`gain`、`import_group_id`、`iso`、`limit`、`node`、`notes`、`offset`、`optical_train_id`、`order`、`panel`、`q`、`readout_mode`、`region`、`role`、`snr`、`sort`、`source_asset_id`、`source_collection_id`、`stage`、`target`、`target_type`、`temperature`、`usage`、`workflow`、`workspace_id`。

### assets / library / schemas / CollectOutput · 输入

`validation.astrophoto.assets.library.schemas.CollectOutput`。必填 `output_id`。可选 `attributes`。

### assets / library / schemas / EditFile · 输入

`validation.astrophoto.assets.library.schemas.EditFile`。必填 `attributes`。

### assets / library / schemas / GroupQuery · 输入

`validation.astrophoto.assets.library.schemas.GroupQuery`。可选 `after`、`limit`。

### assets / projects / schemas / AddReferences · 输入

`validation.astrophoto.assets.projects.schemas.AddReferences`。必填 `assets`、`parent_path`。

### assets / projects / schemas / CreateFolders · 输入

`validation.astrophoto.assets.projects.schemas.CreateFolders`。必填 `paths`。

### assets / projects / schemas / CreateNode · 输入

`validation.astrophoto.assets.projects.schemas.CreateNode`。适用结构 `CreateFolder`、`CreateReference`。按 `kind` 区分。

### assets / projects / schemas / CreateProject · 输入

`validation.astrophoto.assets.projects.schemas.CreateProject`。必填 `name`。可选 `notes`。

### assets / projects / schemas / NodePath · 输入

`validation.astrophoto.assets.projects.schemas.NodePath`。必填 `id`、`node_id`。

### assets / projects / schemas / ProjectQuery · 输入

`validation.astrophoto.assets.projects.schemas.ProjectQuery`。适用结构 `ProjectListQuery`、`NamedProjectQuery`。

### assets / projects / schemas / ProjectViewQuery · 输入

`validation.astrophoto.assets.projects.schemas.ProjectViewQuery`。可选 `after`、`exact_name`、`limit`、`path`、`q`、`sort`、`view`。

### assets / projects / schemas / UpdateNode · 输入

`validation.astrophoto.assets.projects.schemas.UpdateNode`。可选 `name`、`parent_id`、`parent_path`、`revision`。

### assets / projects / schemas / UpdateProject · 输入

`validation.astrophoto.assets.projects.schemas.UpdateProject`。可选 `name`、`notes`、`revision`。

### equipment / devices / schemas / CreateDevice · 输入

`validation.astrophoto.equipment.devices.schemas.CreateDevice`。必填 `equipment_type`、`name`、`product_name`。可选 `notes`。

### equipment / devices / schemas / DeviceQuery · 输入

`validation.astrophoto.equipment.devices.schemas.DeviceQuery`。可选 `after`、`archived`、`exact_name`、`limit`、`q`、`sort`、`type`。

### equipment / devices / schemas / PatchDevice · 输入

`validation.astrophoto.equipment.devices.schemas.PatchDevice`。可选 `name`、`notes`、`product_name`。

### equipment / trains / schemas / CreateTrain · 输入

`validation.astrophoto.equipment.trains.schemas.CreateTrain`。必填 `name`。可选 `accessory_id`、`accessory_name`、`camera_id`、`camera_name`、`filter_ids`、`filter_names`、`notes`、`other_ids`、`other_names`、`primary_optics_id`、`primary_optics_name`。

### equipment / trains / schemas / PatchTrain · 输入

`validation.astrophoto.equipment.trains.schemas.PatchTrain`。可选 `accessory_id`、`accessory_name`、`camera_id`、`camera_name`、`filter_ids`、`filter_names`、`name`、`notes`、`other_ids`、`other_names`、`primary_optics_id`、`primary_optics_name`。

### equipment / trains / schemas / TrainQuery · 输入

`validation.astrophoto.equipment.trains.schemas.TrainQuery`。可选 `after`、`archived`、`exact_name`、`limit`、`q`、`sort`、`status`。

### storage / routes / migration preflight / body POST /storage/migrations/preflight · 输入

`validation.astrophoto.storage.routes.migration_preflight.body POST /storage/migrations/preflight`。适用结构 `MigrationToPath`、`MigrationBetweenWorkspaces`。

### storage / routes / start migration / body POST /storage/migrations · 输入

`validation.astrophoto.storage.routes.start_migration.body POST /storage/migrations`。适用结构 `MigrationStartToPath`、`MigrationStartFromPlan`。

### storage / schemas / AddLocation · 输入

`validation.astrophoto.storage.schemas.AddLocation`。必填 `name`、`path`。可选 `request_id`。

### storage / schemas / CacheClear · 输入

`validation.astrophoto.storage.schemas.CacheClear`。必填 `scope`。

### storage / schemas / CacheConfigure · 输入

`validation.astrophoto.storage.schemas.CacheConfigure`。必填 `expected_revision`、`max_size_gb`、`path`。

### storage / schemas / DirectoryQuery · 输入

`validation.astrophoto.storage.schemas.DirectoryQuery`。可选 `files`、`path`。

### storage / schemas / DiscardMigration · 输入

`validation.astrophoto.storage.schemas.DiscardMigration`。可选 `confirm`。

### storage / schemas / LocationPolicy · 输入

`validation.astrophoto.storage.schemas.LocationPolicy`。必填 `expected_revision`、`order`、`quotas`。

### storage / schemas / MigrationRootTarget · 输入

`validation.astrophoto.storage.schemas.MigrationRootTarget`。必填 `target_path`。

### storage / schemas / NativePickerRequest · 输入

`validation.astrophoto.storage.schemas.NativePickerRequest`。必填 `kind`。可选 `language`。

### storage / schemas / RelocateLocation · 输入

`validation.astrophoto.storage.schemas.RelocateLocation`。必填 `new_path`。可选 `allow_partial`。

### storage / schemas / RemoveLocation · 输入

`validation.astrophoto.storage.schemas.RemoveLocation`。必填 `expected_revision`。可选 `target_workspace_id`。

### storage / schemas / SettingsUpdate · 输入

`validation.astrophoto.storage.schemas.SettingsUpdate`。必填 `expected_revision`。可选 `cache`、`workspace`。

### storage / schemas / UpdateLocation · 输入

`validation.astrophoto.storage.schemas.UpdateLocation`。必填 `expected_revision`。可选 `default`、`enabled`、`name`。

### storage / schemas / VolumeUpdate · 输入

`validation.astrophoto.storage.schemas.VolumeUpdate`。必填 `expected_revision`、`quota_bytes`。

### workflow / preview / schemas / ResultOwner · 输入

`validation.astrophoto.workflow.preview.schemas.ResultOwner`。必填 `owner`。

### workflow / preview / schemas / UpdatePreviewSettings · 输入

`validation.astrophoto.workflow.preview.schemas.UpdatePreviewSettings`。必填 `canvas`、`expected_revision`。

### extension / siril / schemas / SoftwareEnabled · 输入

`validation.extension.siril.schemas.SoftwareEnabled`。必填 `enabled`。

### extension / siril / schemas / SoftwarePath · 输入

`validation.extension.siril.schemas.SoftwarePath`。必填 `path`。

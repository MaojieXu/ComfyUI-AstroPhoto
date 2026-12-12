# 报告 03：`src/astrophoto/assets/` 领域结构分析

- 范围：`src/astrophoto/assets/**`，并追踪其在 `src/astrophoto/`、`src/astrophoto_software/`、`tests/` 中的调用点。
- 方式：只读分析。逐文件完整阅读；入边统计由 AST 解析 `src/` 与 `tests/` 全部 `*.py` 的 import 语句得到（含函数内延迟导入），不含运行期字符串引用。
- 结论标记：【事实】有 `path:line` 证据；【推断】由证据推导；【建议】可执行判断。

---

## 结论摘要

1. 【事实】规模不是「约 43 个文件」：`src/astrophoto/assets/` 实为 **56 个 `.py`，7 394 行**（分布：根 5、`catalog` 9、`library` 19、`imports` 7、`direct_imports` 6、`groups` 3、`projects` 7；最大单文件 `imports/service.py` 705 行）。文件数呈明显长尾：**32 个文件 ≤100 行（占 57%，合计 1 334 行，其中 7 个是空 `__init__.py`）**，横向切分集中在 `library/` 与 `groups/`。
2. 【事实】`queries.py / writes.py / service.py / routes.py / schemas.py` 五件套在 **catalog、library、imports、direct_imports、projects** 五个包中重复出现，但这套切分并不等价于「同一业务被切碎」：`routes.py` 是纯协议适配、`queries.py/writes.py` 已被强制为「caller-owned session」，`service.py` 才是事务所有者。【推断】五件套本身合理，真正被切碎的是 **service 层之外的第三、第四层**：`library/` 一个包内并存 12 个「业务/协调/查询」模块（`service, locations, named, resolution, deletion_impact, managed_delete, managed_queries, managed_writes, managed_paths, managed_rename, workspace_delete, result_intake`）。
3. 【事实】最实质的重复不在文件内部，而在**同一业务的两条并行实现**：宿主路径导入（`imports/service.py:115-293`）与浏览器直传（`direct_imports/service.py:158-211`）各自实现了一遍「settings revision 校验 → `planning.preflight` → `rules.import_attributes` → `require_classified_capture` → `library.validate_import` → `managed_relative_key` 分配 → `check_destination` → 保存 preview（expires=1800）」。
4. 【事实】存在 15 组重复实现（第 4 节），其中 3 组会直接导致行为漂移风险：受管目录分类字面量（3 处，D3）、删除影响 token（3 套 sha256 载荷，D4）、文件指纹比较（4 种写法，D7）。
5. 【事实】包级依赖出现双向：`catalog/service.py:13` 依赖 `library/managed_rename`，而 `library/managed_delete.py:16-18`、`library/named.py:7-9`、`library/resolution.py:8` 依赖 `catalog/*`。【推断】`catalog ↔ library` 已形成包循环，「五件套」的分层在包级别被打破。
6. 【建议】9 个文件/包可合并（56 → 47），预计减少 9 个文件、约 12 个 import 边；**必须保留** 4 类边界：事务所有权、文件操作与意图日志的两阶段协调、工作区租约/写者门闩、删除/改名的失败补偿。详见第 6 节。

---

## 1 目录树与职责

行数为 `wc -l` 实测值。「入边」= 第 5 节统计的内部 import 边数。

```
src/astrophoto/assets/                                    56 files / 7 394 lines
├── __init__.py                              1     空文档串，无导出
├── library_rules.py                        29     素材标识规范化：UUID 严格校验 identifier()、展示名 label()、批量标识去重 identifiers()
├── pagination.py                           39     PageLimit/SortOrder 类型别名；page() 按 id 游标切片，filtered_page() 追加 exact_name/q 过滤与 4 种排序并返回 total
├── change_log.py                           36     事务内暂存业务事件（stage/queue → session.info["asset_events"]），提交后由 publish 转 runlog；含字段脱敏与 "update 但无变化→unchanged" 归并
├── fits.py                                208     FITS 只读检查（image_hdu 选 HDU、BSCALE/BZERO 校验、指纹前后比对）与 PNG 线性渲染；不写任何文件
├── catalog/                                                 9 files / 1 771 lines
│   ├── __init__.py                          1     空文档串
│   ├── rules.py                           164     纯领域规则，无 DB 访问：name_key 归一化、revision 校验、binding_types 校准兼容矩阵、comparison 逐项比对、import_attributes 由导入计划推出角色
│   ├── schemas.py                         426     /catalog 全部 HTTP 契约：路径/查询模型、3 种 Patch 模型与 PATCH_MODELS 映射（156）、校准候选/绑定量、4 种资源 Record
│   ├── queries.py                         446     目录读 + 列表组装；含列表级业务：filter_listing（287）、calibration_candidates（316）、list_resources（337）在内存中过滤排序并抛领域错误
│   ├── writes.py                          191     调用方事务内的目录写原语：reserve_name/AssetName 占位、touch_dates 时间戳记录、add_bindings 同类型替换、attach_file 挂 Subframe
│   ├── service.py                         317     /catalog 用例与事务：update_resource（103）跨 4 张表改属性、assign_masters/batch_bindings 校准绑定、publish/finish_bindings 供导入侧调用
│   ├── planning.py                         76     导入前置：require_classified_capture、prepare（名称/设备/快照解析成导入计划）、preflight（自带读事务）
│   ├── selections.py                       31     把 patch 中的 equipment_group/camera/filter_name 名称解析为 ID，并维护 filter_state 一致性
│   └── routes.py                          119     18 条 /catalog 路由；其中 4 条（72-90）直接调用 library.managed_delete，绕过 catalog.service
├── library/                                                19 files / 2 264 lines
│   ├── __init__.py                          1     空文档串
│   ├── schemas.py                         179     AssetProperties（33 个可检索属性）/StoredProperties/AssetRecord/AssetListQuery（create_model 动态生成）
│   ├── managed_schemas.py                  83     删除契约：DeleteRequest、DeletionImpact、DeletionReceipt（同时被 catalog/routes.py:8 引用）
│   ├── queries.py                         215     Asset/AssetLocation/AssetAttributes 读；file_rows（146）与 search_assets（164）在内存中做 q/属性/扩展名/可用性过滤与排序
│   ├── writes.py                          139     Asset 写原语；remove_assets（92）级联清理绑定、项目引用、属性互引、FormalOutput
│   ├── service.py                         245     PhotographyLibrary 运行时服务：可用性探测（37）、列表分页、update_asset、FormalOutput 归集（collect_output 201）、节点结果落地入口
│   ├── locations.py                        85     AssetService（路径解析 18-43+list）与 3 个模块级 resolve_input/resolve_result/resolve_fits_path（56-85）
│   ├── resolution.py                       58     按名称解析目录资源（AssetName→3 模型探测，18-44）+ ResolveRequest/ResolveResult
│   ├── named.py                           100     「按名称操作」5 个用例 + 其 8 个输入/输出模型（模型不进 schemas.py，与其它包不一致）
│   ├── deletion_impact.py                  43     删除影响快照 + sha256 impact_revision + 审批校验（check_deletion_approval 10）
│   ├── managed_queries.py                 153     受管文件读：受影响 asset/project/binding/source、file_locations 唯一性校验、改名登记分组
│   ├── managed_writes.py                   30     3 个协调器共用的事务内写：remove_collection、update_file_keys、move_directory_claim
│   ├── managed_paths.py                    25     受管相对键生成：objects/{subframes|videos|masters|images}/{material}/{name}
│   ├── managed_delete.py                  298     受管删除协调器：所有权校验、marker 意图文件、逐文件删除、失败补偿与 partial 回执
│   ├── managed_rename.py                  139     受管目录改名：journal 落盘 → 临时目录 → 目标目录，启动时 _reconcile 恢复
│   ├── workspace_delete.py                181     整个工作区删除：影响快照（54）、设置默认工作区改选（123）、输出的 receipt 文件校验（149）
│   ├── result_intake.py                   170     节点结果落地：租约内 staging→校验→publish，失败后按 intent 记录回收
│   ├── routes.py                           91     /library 13 条路由（asset、import-groups、collect-output、named、resolve、删除）
│   └── fits_routes.py                      29     仅 /fits/assets 一条路由 + 3 个模型
├── imports/                                                 7 files / 1 147 lines
│   ├── __init__.py                          3     仅一个常量 MAX_FILES=10_000（被 3 个模块引用）
│   ├── schemas.py                         223     宿主路径导入契约：11 个导入模型 + SourceSelection/ImportPreview/ImportSubmission/ImportReceipt
│   ├── queries.py                          51     导入期读：group_owns_directory、preview_data/expired_previews、next_frame_index、asset_registered
│   ├── writes.py                           35     3 个写：register_collection_directory、save_preview、advance_collection
│   ├── intake.py                           63     两种传输共享的「注册已发布文件」：insert asset/location → 组归属 → catalog.publish → 集合目录登记 → 属性 → 项目关联容错
│   ├── service.py                         705     宿主导入全流程：源扫描（_walk）、selection 校验、preview、幂等提交、并发/容量编排、单文件复制发布、中断恢复
│   └── routes.py                           67     /assets + /library/catalog-import 共 9 条路由
├── direct_imports/                                          6 files / 1 053 lines
│   ├── __init__.py                          1     空文档串
│   ├── schemas.py                         131     浏览器清单契约：PreviewRequest/ManifestFile/JobResponse/FileReceipt（参数上限 2**53-1）
│   ├── queries.py                          77     作业/条目持久读：record/entry 校验 kind、recovery_work 找中断写入、receipt_entries 投影
│   ├── writes.py                          117     作业状态机持久写：10 个函数，逐个改写 LibraryRecord.data 字段（writing/publish_stat/directory_intent/status）
│   ├── service.py                         659     direct 传输：preview 规划、start 幂等、put 流式落盘、publish、recover、cancel（Condition+Event 管理在飞传输）
│   └── routes.py                           68     5 条 /library/direct-imports 路由（含 asyncio 读超时桥接 30-55）
├── groups/                                                  3 files / 52 lines
│   ├── __init__.py                          1     空文档串
│   ├── queries.py                          27     group_summaries：一份 collection×workspace 计数聚合查询
│   └── writes.py                           24     create_group（按首文件名生成默认组名）/ link_frame（插入 AssetImportFrame）
└── projects/                                                7 files / 794 lines
    ├── __init__.py                          1     空文档串
    ├── schemas.py                         248     项目树契约：≈30 个模型（含 CreateNode 别名、Tree/NodePage 组合）
    ├── queries.py                          41     项目/节点读 + describe（引用节点补 resource_name/asset_type）
    ├── writes.py                           43     save_project/save_node（创建或 revision+1）、remove（逆序删避免 SQLite 级联深度）、unlink_resources
    ├── tree.py                            110     纯树规则：路径分段校验、父链环路检测、子树遍历、后代路径、影响计数
    ├── service.py                         275     项目用例与事务：视图分派（summary/node/children/descendants/impact）、影响 token、批量引用容错、删除
    └── routes.py                           76     10 条 /catalog/projects 路由
```

【事实】6 个 `__init__.py` 中 5 个只有一句文档串；唯一有内容的是 `imports/__init__.py:3`（常量）与 `groups/__init__.py`（无导出）。package 边界在这里不承担导出聚合职责，仅作目录分隔。

---

## 2 典型调用链

### 2.1 浏览器直传导入（preview → PUT 流 → publish）

【事实】完整链路（5 个业务模块 + 2 个 storage 模块串联一次单文件发布）：

1. `direct_imports/routes.py:14` `preview()` → `service.direct_imports.preview`
2. `direct_imports/service.py:164-211`：`_settings`（158，校验 settings_revision）→ `planning.preflight`（171，`catalog/planning.py:71`）→ `rules.import_attributes`（175）→ `planning.require_classified_capture`（176）→ `runtime.library.validate_import`（177 → `library/service.py:129`）→ `plan_import`（181）→ 每文件 `managed_relative_key`（193 → `library/managed_paths.py:7`）+ `check_destination`（197）→ `writes.save_preview`（203，1800s 过期）
3. `direct_imports/routes.py:18` `start()` → `service.start`（213）→ `_recheck_saved_catalog`（52，重跑 `planning.prepare` 比对冻结字段）→ `capacity.check`（234）→ `create_group`（238 → `groups/writes.py:10`）→ `writes.start_job`（239，preview 行原地改为 job 行）
4. `direct_imports/routes.py:30` `put_file()` → `service.put`（520）→ `_put`（553）→ `writers.claim`（583，跨传输写者门闩）+ `registry.lease`（584）→ `_stage`（598 → 294；`writes.begin_entry_write` 304、fsync、`writes.set_entry_identity` 340）→ `_publish`（600 → 445）→ `_prepare_destination`（390，目录意图 → `publish_object`）→ `publish_object`（484）→ `register_file`（497 → `imports/intake.py:26`）→ `catalog_service.publish`（`intake.py:35` → `catalog/service.py:267`）→ `writes.attach_file`（`catalog/writes.py:169`）→ `finish_bindings`（503）→ `writes.record_copy`（507）

【推断】单文件发布跨越 `direct_imports.service → imports.intake → catalog.service → catalog.writes → library.writes`，其中 `intake.py` 是唯一被两条传输共享的接缝；若拆分继续细化，跨模块跳转成本会集中在这条链上。

### 2.2 宿主文件导入（异步作业）

1. `imports/routes.py:7` `submit()` → `imports/service.py:295` `import_assets` → `298` `_submit_manifest`
2. `300` `registry.lock()` → `323` `_selection`（115：settings revision、源路径授权 `validate_selected_source_path` 107、`planning.preflight` 146、`require_classified_capture` 157、`library.validate_import` 160）→ `362` `ops.create` → `364` `ops.submit`
3. 作业执行 `imports/service.py:414` `run` → `419` `self.runtime.direct_imports.writers.claim(...)`（【事实】宿主导入复用浏览器导入服务的 `PhysicalWriters` 实例）→ `420` `registry.lease` → `426` `_run_files` → `432` `_assign_destinations`（448；`managed_relative_key` 466、`group_owns_directory` 474）→ `441` `_process_files`（494）→ `519` `import_copy`（625）→ `634` `stage_copy` → `695` `publish_object` → `701` `_asset`（610）→ `622` `intake.register_file` → `704` `_record`

【事实】同一「注册已发布文件」逻辑由两条链分别调用：`imports/service.py:622` 与 `direct_imports/service.py:497`（均为 `register_file`）。

### 2.3 素材删除

1. `library/routes.py:34` `remove_file()` → `library/managed_delete.py:106` `remove_file`
2. `107` `deletion_session`（140-173：`ExitStack` 装租约 → `db.session(transaction="write")` → 3 个 except 分支做「已删文件但库未提交」的补偿与 `RECOVERY_REQUIRED` 上报）
3. `111` `managed_queries.deletion_target`（`managed_queries.py:25`）→ `114` `check_deletion_approval`（`deletion_impact.py:10`）→ `inspect_deletion`（`deletion_impact.py:23`）→ `managed_queries.affected_assets`（36）/`affected_projects`（55）/`affected_bindings`（65）/`affected_sources`（84）+ `files.inspect`（`managed_delete.py:243`）→ sha256 token（`deletion_impact.py:41-42`）
4. `123` `files.prepare`（229）→ `_prepare`（193：所有权判定 195-201、marker 199-212、`st_nlink` 219、指纹 222）→ 逐工作区 `lease`（231-232）
5. `124` `files.remove`（258：写 marker 262-263、二次 `source_stat` 264、`unlink` 271、`sync_directory` 273）
6. `128-129` `library_queries.asset` + `library_writes.remove_assets`（`library/writes.py:92`）→ `catalog_writes.remove_master_bindings`（46）/`remove_file_catalog`（50）/`projects_writes.unlink_resources`（`projects/writes.py:39`）
7. `173` `files.finish()`（284：目录 rmdir + marker unlink，失败置 `cleanup_pending`）

【事实】一次删除经手 6 个业务模块（`library.routes → managed_delete → deletion_impact → managed_queries → library/catalog/projects writes`）+ `storage.manager/paths`，其中 3 个模块（`deletion_impact`、`managed_queries`、`managed_writes`）的**唯一或主要目的就是服务这条链**。

### 2.4 项目批量引用

1. `projects/routes.py:33` `add_references()` → `projects/service.py:194` `add_references`（195 开写事务）
2. `206` `add_references_in_session` → `207` `queries.project` → `208` `project_nodes` → `209` `tree.subtree`（`tree.py:67`）→ `210` `tree.by_path`（`tree.py:24`）
3. 逐条（213-234）：`218` `AssetName` 命中 → `224-228` 遍历 `CATALOG_MODELS` 猜 kind → `229` `queries.resource`（`projects/queries.py:31` → `catalog/queries.py:28` require）→ `231` `_store_node`（112：`tree.validate_parent` 114、同名/同资源冲突 119-124）→ `233` `rows.append` → `125` `writes.save_node`
4. `198-202` `change_log.queue` 记录批量结果

【事实】第二条入口：`imports/intake.py:44-63` `associate_project` 在同一导入事务内 `begin_nested()`（53）调用 `project_service.add_references_in_session`（60），失败仅回落 `project_error`（63），不回滚导入。

【事实】批量引用是「一失败即整体失败」（`projects/service.py:235-244` 逐条 `raise`），而已有的 `catalog/service.py:228-259` `batch_bindings` 是逐项容错 —— 两种批量语义并存，命名相同级别的操作但失败语义相反。

### 2.5 校准绑定

1. 单集合：`catalog/routes.py:48` `assignments()` → `catalog/service.py:215` `assign`（216：preview 用 read 事务）→ `202` `assign_masters` → `205` `require` collection → `206` `binding_token`（179：sha256(instance_id, collection revision, selected revisions, 当前绑定)）→ `209` `queries.comparisons`（`catalog/queries.py:143` → `rules.comparison` `rules.py:241`）→ `211` `writes.add_bindings`（`catalog/writes.py:84`，同类型替换 87-89）→ `212` 返回 items+token
2. 批量：`catalog/routes.py:58` → `catalog/service.py:228` `batch_bindings` → `237` **每个 collection 独立 session**（非原子批次）→ `243` 复用 `assign_masters` → `255-258` 单项失败转 `items[].error`
3. 导入收尾：`imports/service.py:537`（子帧集合）/`direct_imports/service.py:503`（direct 完成时）→ `catalog/service.py:290` `finish_bindings` → `295` `begin_nested()` → 失败只写 `binding_error`
4. 解绑：`catalog/routes.py:68` → `catalog/service.py:262` `unbind` → `writes.unlink_master`（`catalog/writes.py:75`）
5. 按名称绑定：`catalog/routes.py:53` → `catalog/service.py:220` `named_binding`（薄封装：名称→ID 后转调 `assign_masters`）

---

## 3 过度拆分清单

判定口径：①是否只是转发/重导出/单行包装；②是否只有单一调用方且该调用方已持有同一职责；③是否把同一业务切到需跨 3+ 文件才能读完。

| # | 文件（行数） | 入边 | 真实调用方 | 判定 | 证据 |
|---|---|---|---|---|---|
| 1 | `library/deletion_impact.py` (43) | 1 | `managed_delete.py:22` 唯一 | 【事实】单一调用方 | `check_deletion_approval`/`inspect_deletion` 只被 `managed_delete.py:47,66,114` 使用；`inspect_deletion` 产出的 dict 直接被 `ManagedDeletion.prepare` 消费 |
| 2 | `library/fits_routes.py` (29) | 1 | `api/routes.py:47` | 【事实】为 1 条路由新开文件 | 与 `library/routes.py:63-91` 的 `routes()` 同构，只是不同 URL 前缀 |
| 3 | `library/managed_schemas.py` (83) | 2 | `library/routes.py:6`、`catalog/routes.py:8` | 【事实】纯 pydantic 响应模型 | 无任何逻辑；`library/schemas.py` 已承载同类模型 |
| 4 | `imports/writes.py` (35) | 3 | `intake.py:13`、`service.py:28` | 【推断】与 `intake.py` 同职责 | 3 个函数都是「导入期集合簿记」；`register_collection_directory` 唯一调用点是 `intake.py:39` |
| 5 | `groups/`（3 文件 52 行） | q:1 / w:3 | 见 §1 | 【事实】包规模小于其边界 | `queries.py` 仅 1 个函数 1 个调用方（`library/service.py:80`）；`writes.py` 2 个函数被 2 条传输各调 1 次 |
| 6 | `catalog/selections.py` (31) | 2 | `planning.py:6`、`service.py:14` | 【推断】是 planning 的字段预处理步骤 | 只被「导入准备」与「资源更新」两处调用，两者都在解析 patch 名称 |
| 7 | `library/named.py` (100) | 1 | `library/routes.py:5` | 【事实】模型与用例混装 + 用例是组合 | 16-59 行 8 个模型；`subframes`(62) 两行、`append`(70) 一行、`impact`(90) 一行、`delete`(94) 六行——全部转发到 `catalog_queries`/`runtime.imports`/`managed_delete` |
| 8 | `direct_imports/writes.py` (117) | 1 | `service.py:35` 唯一 | 【推断】贫血的状态机字段映射 | 10 个函数全部是 `row.data = {**row.data, ...}` 改写；而读取与判定散落在 `service.py:446,459,471,552`，拆分只覆盖写侧 |
| 9 | `library_rules.py` (29) | 4 | 见 §5 | 【推断】`label()` 仅 1 个调用方 | `label` 仅被 `projects/tree.py:5,14` 使用；`identifier` 被 4 处使用 |

纯转发/重导出证据（补充）：

- `imports/queries.py:9` `from ..catalog.queries import require`，随后 `27-28` 定义 `require_collection(session, group_id): return require(...)` —— 重导出包一层。
- `library/service.py:166-167` `record_output(...)` 把 5 个参数收成单元素元组转调 `record_outputs` —— 1 行包装，真实调用方只有 `astrophoto_software/siril/processing.py:474`（其余为测试）。
- `library/locations.py:69-71` `resolve_result(runtime, result_id): return runtime.library.resolve_output(result_id)` —— 一行转发，2 个调用方（`astrophoto_software/siril/previews.py:491,519`）。
- `catalog/service.py:42-44` `edit_resource` = 开 `catalog_edit` + 调 `update_resource`；而 `update_resource` 又被 `library/named.py:224` 直接调用 —— 同一业务两个入口，事务由谁开取决于入口。
- `imports/service.py:81-83` 与 `85-87`：`append_subframes` / `append_named_subframes` 除 key 名外完全相同（`collection_id` vs `collection_name`）。
- `library/managed_delete.py:28` 在函数内 `from .resolution import resolve_in_session`（延迟导入）——【推断】循环依赖征兆：`resolution → catalog.queries`，`managed_delete → catalog.writes`。

五件套职责是否真被分离（按包判定）：

| 包 | queries | writes | service | routes | schemas | 判定 |
|---|---|---|---|---|---|---|
| catalog | 446 行，**含用例级逻辑**（`filter_listing:287`、`calibration_candidates:316`、`list_resources:337` 共 96 行内存过滤/组装/抛错；`list_resources` 内延迟导入 `projects`：345,351,358） | 191，纯原语 | 317，事务所有者；但 `update_resource(103)`/`assign_masters(202)`/`publish(267)` 接受外部 session，`list_resources(20)`/`assign(215)` 自己开事务 —— 两种约定并存 | 119，纯适配 | 426，含 `PATCH_MODELS`（156）业务映射 | 【推断】queries 越界，其余分离成立 |
| library | 215，纯读 + 内存过滤 | 139，纯原语 | 245，事务所有者 | 91，纯适配 | 179 + 83（重复拆分） | 【事实】五件套成立；问题在 service 之外的 12 个模块 |
| imports | 51，纯读 | 35，3 个函数 | 705，事务+作业编排+扫描+发布 | 67 | 223 | 【推断】writes 过薄（3 函数），其余成立 |
| direct_imports | 77 | 117（单调用方的字段映射） | 659 | 68 | 131 | 【推断】writes 拆分未闭合 |
| projects | 41 | 43 | 275 | 76 | 248 | 【事实】分离干净，`tree.py` 为真实领域模块 |

---

## 4 重复实现

| # | 概念 | 重复对（行号） | 后果 |
|---|---|---|---|
| D1 | 名称→目录资源解析 | `library/resolution.py:18-44`（AssetName → 遍历 3 模型）；`catalog/queries.py:47-53` `collection_by_name`、`56-62` `master_by_name`（同类探测，单模型）；`projects/service.py:218-228`（AssetName 命中后再遍历 `CATALOG_MODELS` 猜 kind） | 3 套错误码/细节不一致（`LIBRARY_RECORD_NOT_FOUND` vs `RECOVERY_REQUIRED`） |
| D2 | `expected_id` 冲突校验 | `library/named.py:79-80`（update）与 `65-66`（subframes）；`managed_delete.py:33-38`；`catalog/service.py:105-106`（revision） | 同一语义 3 处手写，错误码/`details` 不一致 |
| D3 | 受管目录分类字面量 | 生成侧 `library/managed_paths.py:16-24`（role/file_kind → category）；反向侧 `library/managed_rename.py:91-93`（category → `{"subframes":{"role":"raw"},...}` 反推 attrs）；校验侧 `library/managed_delete.py:195-197`（硬编码 `parts[1] in {"subframes","videos","masters","images"}`） | 【事实】新增分类需改 3 处，漏改则删除所有权判定与改名同时失效 |
| D4 | 删除影响快照 + token | `library/deletion_impact.py:23-43`（token 41-42，member 场景剔除 revision）；`library/workspace_delete.py:54-101`（token 100；64-77 内联手写 bindings 查询，未复用 `managed_queries.affected_bindings`）；`projects/service.py:84-89`（`impact_token`） | 3 套载荷与字段名（`impact_revision` vs `impact_token`） |
| D5 | 分页/游标 | `pagination.py:19-26` `page`、`29-39` `filtered_page`；`library/service.py:19-25` `frame_assets`（手工 limit+1）；`library/locations.py:45-53` `list`（手工 limit+1）；`catalog/queries.py:396-408` `list_members`（`tuple_` keyset + total）；`catalog/service.py:308-317` `inspect_folder`（名称游标） | 5 种游标语义；`page()` 用 `id` 位置游标，`list_members` 用 `(frame_index,id)` keyset |
| D6 | 同一列表两条分页路径 | `library/service.py:71-75`：`available` 分支先全量 `inspect`（每行一次 `source_stat`）再 `page()`，普通分支先 `page()` 再 `inspect`；两者都绕过 `filtered_page` | 【推断】`available=true` 时对全表做文件探测，代价随库规模线性增长；分页与排序语义也与 `filtered_page` 不同 |
| D7 | 文件指纹/身份 | `storage/manager.py:17-20` `fingerprint`（5 元组）；`direct_imports/service.py:94-99` `identity`（4 元组，去 ctime）；`library/managed_rename.py:15-17` `_identity`（2 元组 dev/ino）；`imports/service.py:582` 与 `697` 手工切片 `[*info[:2], *info[3:]]` 比较 | 4 种等价表达；切片比较绕过 `fingerprint` 的语义注释（`manager.py:18` 解释 Windows ctime） |
| D8 | 删除候选 6 元组构造 | `library/managed_delete.py:193-227` `_prepare`；`library/workspace_delete.py:149-180` `_output_candidate` | 结构镜像（marker→stat→nlink→fingerprint→tuple），仅 marker 名与额外 receipt 校验不同 |
| D9 | 集合时间戳推进 | `catalog/writes.py:180-183` `touch_collection`；`imports/writes.py:30-33` `advance_collection` | 【事实】函数体逐行等价（revision+1、updated_at_utc、touch_dates） |
| D10 | 同名不同义的 `detach_equipment` | `library/writes.py:76-89`（改 AssetAttributes JSON）；`catalog/writes.py:186-191`（改目录表列） | 【事实】调用方靠 import 别名区分（`equipment/devices/service.py:4-5`） |
| D11 | 素材行投影 | `library/queries.py:106-119` `asset_fields`；`catalog/queries.py:173-175` `location_fields`；`library/locations.py:48-52` 内联 dict | 3 种形状（`relative_path` vs `relative_key` vs 无） |
| D12 | UUID 校验 | `library_rules.py:8-14` `identifier`；`library/locations.py:56-66` `resolve_input` 内联 `str(UUID(value))` | 内联版本错误码为 `FITS_INVALID`，库版本为 `INVALID_REQUEST` |
| D13 | 设备引用校验 | `library/service.py:104-127` `_check_asset_links`；`catalog/queries.py:81-103` `optical`；`catalog/service.py:147-150`（更新后再查 camera）；`catalog/service.py:272-284`（publish 第三套：`current_camera_id`/`OpticalTrain`/`device_exists`） | 4 处校验同一组设备外键 |
| D14 | 两条并行导入预览 | `imports/service.py:115-293`（`_selection`+`_preview_manifest`）；`direct_imports/service.py:158-211`（`_settings`+`preview`） | 【事实】重叠：settings revision、`planning.preflight`、`rules.import_attributes`、`require_classified_capture`、`validate_import`、`managed_relative_key`、`check_destination`、preview 记录 1800s（`imports/writes.py:21-29` vs `direct_imports/writes.py:14-22`） |
| D15 | 常量归属混乱 | `imports/__init__.py:3` `MAX_FILES`（被 3 个模块引用）；`direct_imports/schemas.py:18` `MAX_SAFE_INTEGER` | 【推断】包级 `__init__` 承载业务上限，读取方需 `from ..imports import MAX_FILES`（`direct_imports/schemas.py:14`），边界不可见 |

【事实】死代码/未使用导出：`catalog/queries.py:43-44` `name_in_use` 在 `assets/` 内无任何调用（设备域另有独立实现 `equipment/queries.py` 的同名函数）。

---

## 5 入边统计

【事实】内部 import 边合计 215 条（不含 `tests/`）。

枢纽（≥5 条内部入边）：

| 模块 | 行数 | 内部入边 | 主要来源 |
|---|---|---|---|
| `catalog/rules.py` | 164 | 15 | planning, queries, schemas, service, writes, direct_imports.service, imports.intake, imports.service, managed_delete, managed_queries, resolution, pagination, projects.queries, projects.service, projects.tree |
| `library/`（包本身） | 1 | 13 | 包内 10 个模块 + `imports.intake:9` + `catalog.routes:6` + `equipment/devices/service.py:5`（注：其中多数是 `from . import x` 被同时计入包与子模块，包级计数属统计口径产物，不代表实际耦合） |
| `catalog/queries.py` | 446 | 11 | planning, service, writes, imports.queries, imports.service, managed_delete, managed_queries, named, resolution, projects.queries, projects.service |
| `imports/schemas.py` | 223 | 8 | catalog.routes, direct_imports.schemas, direct_imports.service, imports.routes, imports.service, library.named, library.routes, host.node_import |
| `pagination.py` | 39 | 7 | catalog.queries, catalog.schemas, named, library.schemas, library.service, projects.schemas, projects.service |
| `library/writes.py` | 139 | 7 | imports.intake, managed_delete, managed_writes, result_intake, library.service, workspace_delete, equipment.devices.service |
| `fits.py` | 208 | 6 | workflow.preview 的 display/file_cache/frames/inspection/routes/stretch |
| `library/queries.py` | 215 | 6 | catalog.queries, locations, managed_delete, result_intake, library.service, library.writes |
| `catalog/schemas.py` | 426 | 6 | catalog.routes, direct_imports.schemas, imports.schemas, named, resolution, projects.schemas |
| `library/managed_queries.py` | 153 | 5 | deletion_impact, managed_delete, managed_rename, managed_writes, workspace_delete |
| `library/managed_paths.py` | 25 | 5 | direct_imports.service, imports.service, managed_rename, managed_writes, result_intake |
| `change_log.py` | 36 | 5 | catalog.service, direct_imports.writes, library.service, projects.service, database.manager |
| `catalog/service.py` | 317 | 5 | catalog.routes, direct_imports.service, imports.intake, imports.service, named |

叶子（内部入边 ≤1，且多为「只有装配点使用」）：

| 模块 | 内部入边 | 唯一使用者 |
|---|---|---|
| `catalog/routes.py` `imports/routes.py` `direct_imports/routes.py` `library/routes.py` `projects/routes.py` `library/fits_routes.py` | 各 1 | `api/routes.py:44-49` |
| `library/service.py` | 2 | `app.py:14`、`fits_routes.py:6` |
| `library/workspace_delete.py` | 1 | `app.py:15` |
| `imports/service.py` | 1 | `app.py:11` |
| `direct_imports/service.py` | 1 | `app.py:10` |
| `library/managed_rename.py` | 3 | `app.py:13`、`catalog.service:13`、`named:13` |
| `library/deletion_impact.py` | 1 | `managed_delete.py:22` |
| `library/result_intake.py` | 1 | `library/service.py:13` |
| `groups/queries.py` | 1 | `library/service.py:9` |
| `library_rules.py` | 4 | catalog.queries, result_intake, library.service, projects.tree |

【推断】import 图低估了实际耦合：`assets` 的 3 个运行时服务通过 `runtime.library / runtime.assets / runtime.imports` 属性调用，不产生 import 边。真实扇入还有：

- `runtime.assets`：`workflow/execution/inputs.py:29,67,70,93`、`storage/routes.py:75`、`astrophoto_software/siril/_dependencies.py:6`
- `runtime.library`：`astrophoto_software/siril/processing.py:474,478,480,543`、`siril/session.py:310,360`
- `runtime.imports`：`storage/operations.py:137,295,346`、`storage/history.py:100`、`host/node_import.py:85`
- `runtime.direct_imports`：`storage/operations.py:160`、`imports/service.py:419`（写者门闩）

【建议】因此「删掉某个 service 类方法」不能只看 import 入边；`library/service.py` 的 `record_output/resolve_output/has_output` 属外部契约（siril 依赖），不是内部冗余。

---

## 6 合并建议

### 6.1 必须保留的边界（不应为减少文件而合并）

| 边界 | 载体 | 证据 | 保留理由 |
|---|---|---|---|
| 事务所有权 | `runtime.db.session(transaction=...)` 只在 `service`/协调器内开启；`queries.py`/`writes.py` 只接受外部 session | `catalog/writes.py:1` 文件 docstring「in a caller-owned SQLAlchemy session」；`catalog/service.py:103` `update_resource(session, ...)` 与 `:20` `list_resources(runtime, ...)` 双形态 | 合并会让 session 生命周期散落到 CRUD 模块，直接破坏 `deletion_session` 的补偿语义 |
| 文件操作与意图日志的两阶段协调 | `library/managed_delete.py:140-173`（`deletion_session`）、`library/managed_rename.py:73-139`（`catalog_edit`）、`library/result_intake.py:81-170`、`direct_imports/service.py:294-508` | 三者都遵循「先落 marker/intent → 动文件 → 提交库」，失败分支必须读回 marker 判定 | 这是本域最高风险逻辑（已删文件/未提交库），不可与 CRUD 混写 |
| 并发与租约 | `storage/locations.py:200-204`（lock/lease）、`imports/service.py:419` + `direct_imports/service.py:107,583`（`PhysicalWriters.claim`）、`direct_imports/service.py:108-124`（`_active` + `Condition`）、`imports/service.py:439`（capacity.reserve） | 两条导入传输共用同一个 `PhysicalWriters` 实例 | 合并 service 文件时，`writers` 的单例所有权必须显式保留在 `DirectImportService`（当前是隐式共享，见 §2.2） |
| 纯树规则 | `projects/tree.py`（110 行，无 DB 访问） | 被 `projects/service.py:114,146,177,210,255` 与 `schemas.py:14` 使用 | 独立可测的领域算法，与 IO 无关 |

### 6.2 建议合并清单（56 → 47 文件）

| # | 现状 | 目标 | 变更 | 影响面 |
|---|---|---|---|---|
| M1 | `library/fits_routes.py` (29) | 并入 `library/routes.py` | 追加 1 条 `RouteSpec` + 3 个模型；`api/routes.py:47-48` 合并为一次 import | 2 个文件 |
| M2 | `library/managed_schemas.py` (83) | 并入 `library/schemas.py` | 删除 `DeleteRequest/DeletionImpact/DeletionReceipt` 独立文件；`catalog/routes.py:8` 改指 `..library.schemas` | 3 个 import 点 |
| M3 | `library/deletion_impact.py` (43) | 并入 `library/managed_delete.py` | 单调用方；合并后 ~341 行，仍是「受管删除」一个概念 | 1 个 import 点 |
| M4 | `imports/writes.py` (35) | 并入 `imports/intake.py` | 3 个函数都是注册期簿记；`save_preview` 与 `intake` 同属导入事务内写 | `imports/service.py`、`direct_imports`（仅 `queries`） |
| M5 | `catalog/selections.py` (31) | 并入 `catalog/planning.py` | `resolve` 是 `prepare` 的第一步（`planning.py:19` 即调用）；合并后 ~107 行 | `planning.py`、`catalog/service.py:108` |
| M6 | `library/named.py` (100) | 模型 → `library/schemas.py`；用例 → `library/resolution.py`（重命名语义一致的「按名称寻址」） | 消除「一个包内 2 个文件各自持有一半名称解析」 | `library/routes.py:5,68-78` |
| M7 | `groups/` 整个包（3 文件 52 行） | `groups/writes.py` → `imports/intake.py`；`groups/queries.py` → `library/queries.py` | 组生命周期只服务导入，组统计只服务 library 列表 | `imports/service.py:26,618`、`direct_imports/service.py:30,238`、`library/service.py:9`、`tests/backend/test_subframe_groups.py:5` |
| M8 | `imports/__init__.py:3` `MAX_FILES` | 移到 `imports/schemas.py` | 常量不应放在 package `__init__` | 3 个 import 点 |
| M9 | `library/locations.py`（双职责） | `AssetService` 留在 `locations.py` 或并入 `library/service.py`；`resolve_input/resolve_result/resolve_fits_path`（56-85）移到 `library/resolution.py` | 名称解析与路径解析同属「输入定位」，统一在一个模块 | `workflow/preview/inspection.py:12`、`siril/_dependencies.py:6`、`siril/previews.py:491,519` |

可选（需权衡，不建议本轮执行）：

- `direct_imports/writes.py`（117）：保留则必须补上读侧封装（当前 `service.py:446-552` 直接读 `entry.data`，拆分只覆盖写侧）；合并则 `service.py` 达 776 行。两者都不理想，属「状态机持久表示是否独立成层」的设计选择，应先定契约再动代码。
- `catalog/queries.py:287-393` 的 3 个列表用例（96 行）上移到 `catalog/service.py`：能消除 `queries.py` 内部对 `projects` 的延迟导入（345,351,358），但会牵动 `tests/backend/test_catalog_query_contract.py:4` 的导入路径。

### 6.3 合并前后对照

```
合并前（56 文件 / 7 394 行）                     合并后（47 文件 / ≈7 394 行）
assets/                                         assets/
├── library_rules.py        (4 入边)            ├── library_rules.py
├── pagination.py           (7 入边)            ├── pagination.py
├── change_log.py           (5 入边)            ├── change_log.py
├── fits.py                                      ├── fits.py
├── catalog/ 9 files                             ├── catalog/ 8 files   (selections → planning)
├── library/ 19 files                            ├── library/ 15 files
│   ├── schemas.py                               │   ├── schemas.py      (+managed_schemas, +named 模型)
│   ├── managed_schemas.py     ─── M2 ───▶        │   ├── routes.py       (+fits_routes)
│   ├── fits_routes.py         ─── M1 ───▶        │   ├── managed_delete.py (+deletion_impact)
│   ├── deletion_impact.py     ─── M3 ───▶        │   ├── resolution.py   (+named 用例, +resolve_input 等)
│   ├── named.py               ─── M6 ───▶        │   ├── locations.py    (仅 AssetService)
│   ├── locations.py           ─── M9 ───▶        │   └── (其余不变)
│   └── … 14 files                               ├── imports/ 6 files   (+MAX_FILES 常量位置调整)
├── imports/ 7 files                             │   ├── intake.py       (+writes.py, +groups/writes)
├── direct_imports/ 6 files                      │   └── …
├── groups/ 3 files            ─── M7 ───▶        ├── direct_imports/ 6 files
└── projects/ 7 files                            └── projects/ 7 files
```

净效果：文件 −9，import 边约 −12（`groups` 3 条、`fits_routes` 1 条、`managed_schemas` 2 条、`deletion_impact` 1 条、`selections` 1 条、`named` 2 条、`imports/writes` 2 条），事务与租约边界 0 变化。

### 6.4 与重复实现配套的收敛项（合并之外）

【建议】按收益排序，均属「同一概念只留一处」：

1. 受管分类字面量（D3）：让 `managed_rename.py:91-93` 与 `managed_delete.py:195-197` 都从 `managed_paths.py` 取分类表（新增一个 `CATEGORIES` 常量与 `category_of(key)` 函数即可，25 行文件增至 ~35 行）。
2. 指纹比较（D7）：`imports/service.py:582,697` 的切片比较改为 `fingerprint` 语义函数；`direct_imports/service.py:94` 的 `identity` 与 `managed_rename._identity` 合并为 `storage.manager` 的一个 `file_identity`/`directory_identity` 家族。
3. 集合时间戳（D9）：删掉 `imports/writes.py:30-33`，直接调 `catalog_writes.touch_collection`。
4. 删除影响（D4）：`workspace_delete.py:64-77` 改用 `managed_queries.affected_bindings`；3 个 token 统一命名与载荷构造。
5. 双预览（D14）：把「settings 校验 + preflight + attributes + 相对键分配 + preview 记录」抽成一个 `imports/planning.py` 级函数，两条传输只保留各自的数据来源（路径扫描 / 清单）。
6. 清理 `catalog/queries.py:43-44` 未使用的 `name_in_use`。
7. 反向依赖（§结论 5）：`catalog/service.py:13` 对 `library.managed_rename.catalog_edit` 的依赖应改为「catalog 提供 rename 回调」或把 `catalog_edit` 上移到双方都允许依赖的层；否则 `catalog ↔ library` 循环会随合并进一步加深。

---

## 附：方法与局限

- 逐文件完整阅读了 56 个 `.py`（含 7 个 `__init__.py`）。
- 入边统计脚本解析 `src/` 与 `tests/` 的 `ast.Import`/`ast.ImportFrom`，按模块路径解析相对导入，逐别名匹配（`from ..catalog import queries, rules` 记 2 条边）。
- 未统计：`monkeypatch.setattr("astrophoto.assets.…")` 形式的字符串引用（如 `tests/backend/test_library_availability.py:43`）、`runtime.*` 属性调用（已在 §5 单列）、`astrophoto_software/siril` 的测试目录。
- 行数为 `wc -l` 结果，含空行；未做复杂度度量，本报告不把文件长度当作拆分/合并依据（符合 Feature 约束 C6）。

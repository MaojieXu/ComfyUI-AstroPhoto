# 素材库与设备库 · 测试代码开发与验收计划

2026-12-15 · 测试设计，尚未执行新功能验收。探查起点 `b49af41105197de7e90008df64eacd7892d41a5b`，复核时并行 Workflow 提交为 `8844a377`，闭环前需要重新取收集清单。需求见 [Feature 日志](log.md)，建议的实现落点见 [业务计划](plan-01-business.md)。

## 1. 测试要证明什么

一名用户在侧栏选择 100 张 Light，登记缺少的设备并导入。Agent 随后纠正选错的设备组合。界面和 MCP 必须能解释保留了哪些校准主帧、哪几项需要确认解除，以及文件与项目引用是否仍在。反向从 Agent 导入、界面编辑也要成立。

| 编号 | 业务规则 | 必须看到的证据 |
| --- | --- | --- |
| Q1 | 按拍摄用途补齐设备，支持导入页快速新增 | 文件和草稿保留，缺设备不提交。校准、项目留空也能完成导入 |
| Q2 | 设备可编辑，已用组合更换核心成员时另存 | 原组合 ID、旧素材快照和已有校准绑定保持。新组合独立可选 |
| Q3 | 允许纠正素材归属 | 修改前明确影响，取消无副作用，确认后只变更目标和经确认的关系，正反两个方向均验证 |
| Q4 | 限制用途和设备身份，参数差异只提示 | 页面、HTTP、MCP 的候选与提交结论相同。历史错绑可查看、可解绑 |

**执行时点。** 业务实施阶段只记录待测事项。业务完成且进入 Feature 闭环后，按 T0–T6 编写、适配和运行测试。没有逐步提交授权。下文的文件名、函数名和返回样例均为计划，不能据此标记已通过。

## 2. T0 · 固定基线，先保住旧断言

1. 仓库根执行 `git rev-parse HEAD`、`git status --short`。记录 Feature 实际业务起点、闭环前 HEAD 和未提交路径。不得清理同工作树的其他改动。比较测试清单时按用例 ID 和参数组区分本 Feature 与并行新增。
2. 复核 `pyproject.toml` 两棵 pytest 收集树、`src/frontend/package.json`、uv 与 pnpm 锁文件、浏览器环境。`uv run --frozen pytest --collect-only -q` 保存闭环前用例清单和收集错误。收集数不等于通过数。
3. 核对新增契约和真实响应，先给下列旧用例写承接清单，再修改桩与预期。每个被替换的断言都保留原来仍成立的保护点。旧用例失效不能成为保留错误产品行为的理由。
4. 对 P1-01、P1-02 使用隔离样本复现原行为并与修复结果对照。若业务改动已完成，记录已有隔离探查证据及当前结果，不在工作树回滚源码。每个失败记录测试节点、实际返回、预期、复现命令和复测结果。

### 旧断言与夹具的具体承接

路径均相对仓库根。下列行号按立项时源码，实际修改以用例名和断言为准。

| 现有文件与位置 | 旧行为与改法 | 继续证明 |
| --- | --- | --- |
| `tests/integration/test_equipment_api.py:214–250` | `test_equipment_create_read_delete_without_edit` 的两处 PATCH 405 改为修改成功并 GET 回读。末尾原来能再次创建 Updated group，因为改名被拒。现在改为验证该名称删除后仍被占用，另用全新名称验证能创建 | 跨来源拒绝、预设端点仍 404、影响查询、删除 204、解除当前相机、旧记录 404 |
| `tests/integration/test_train_flat.py:28–44` | PATCH 405 改 200，回读及升序首页从 Test 改为 Updated | Alpha、Updated、Zulu 三项不丢不重，反向复用游标仍 422 |
| `tests/integration/test_calibration_ownership.py:70–114` | 拆开“切换组合一律拒绝”和历史快照。新例改到 Second，候选随组合改变。原例保持 First 后再删除设备 | 同型号不同相机分离、同相机跨组合暗场可见、已删除设备的历史查询、绑定替换和解除 |
| `tests/integration/test_photography_library.py:496–568` | 直接把已绑 Dark 的 Light 改为 Bias 原来静默解绑。先预检、取消、拒绝无凭据提交，再确认。内部 `update_collection_capture` 的直接调用不能绕过影响核对 | 组用途、成员用途、校准状态同步，主帧文件仍在，失败整笔回滚 |
| `tests/backend/test_calibration_rules.py`、`test_calibration_batch_names.py`（同目录） | 若成功夹具直接造无设备记录，改为相同有效相机快照。只测损坏或缺失的反例明确保留空值。跨库令牌测试使两边输入各自有效 | 旧令牌、主帧改名指向变化、温度比较、重复类型、批量部分失败、Bias 提示 |
| `tests/backend/test_calibration_candidates.py` | 保留只填相机、草稿尚缺组合时对同机 Dark 的查询。此时不得给出 Flat，正式提交 Light 仍要求组合。区分完全缺设备和仅缺组合 | 名称与 ID 结果一致，候选不创建素材或绑定 |
| `tests/integration/test_photography_library.py:1699–1735` | 保留 Light 主帧清空必需组合失败，另加合法组合替换成功。不能把拒绝清空的断言改成所有改绑都成功 | 已退役的滤镜快照能读，名称或备注更新不会无意清空归属 |
| `tests/mcp/domains/equipment/test_equipment_names.py:15–40`、`test_equipment.py` | 更新“没有更新工具”、`EXPECTED`、未绑定宿主参数组。新工具只在获准并实际注册后添加 | 不恢复预设和组合版本工具，创建必填项、名称解析、只读标注和原删除确认仍有效 |
| `tests/mcp/protocol/discovery/test_disclosure.py`、`tests/packaging/test_contents.py:120–133` | 同步设备分类精确集合、发行包工具数、设备 PATCH 负断言。增加组合 PATCH 和编辑预检路由正断言 | 四个初始入口、六分类、本地与非直连可见性、退役工具拒绝、归档内加载 |
| `tests/packaging/test_mcp_service_boundary.py` | 新工具加入 `TOOL_STEP` 与新增进度点，保留历史 09 的 59 基线，更新 `MIGRATED_THROUGH`。与并行变更核对集合后再算总数 | 清单、运行时注册和工具体扫描一致，禁止 MCP 直连数据库、领域私有模块、自管租约、HTTP 回退。负例继续能触发 |
| `tests/mcp/domains/library/{test_contracts,test_imports,test_catalog,test_calibration}.py` | 补 `master_names`、确认参数及预检返回。核对直接调用 `import_asset` 等函数的旧签名和 `UNSET`。不再假设任意素材可清空设备 | 缺省、显式空、非法字段、对错误和未确认结果的区别处理 |
| `src/frontend/tests/components/AssetsLibrary.test.ts` | 保留四类型快捷入口、目录追加及候选加载。约 379 行的设备修改测的是 `AssetEditor` 文件属性，新增 `CatalogDetails → CatalogEditor` 的实际组和主帧编辑 | 单文件属性测试仍在，不能把它计为组级改绑覆盖。历史相机重命名、重复名称和未保存草稿继续覆盖 |

## 3. T1 · 先写公共数据构造和业务断言

### 隔离方式

- 后端用 `AstroPhotoRuntime.initialize(tmp_path / "data", {})`，在 fixture 结束时 `close()`。HTTP 复用 `tests/integration/test_photography_library.py` 的 `library_host/library_client/request/import_items/wait_import` 和 `tests/integration/test_equipment_api.py` 的 `equipment_client`。按现有 helper 的实际返回区分 runtime、storage 与 HTTP client。
- 跨层夹具建议新增 `tests/support/library_scenarios.py`，仅放设备、素材和快照构造与读取。局部夹具留在各用例文件。沿用 `tests/integration/test_calibration_ownership.py` 的 `preview/upload` 思路，需跨文件复用时迁出通用部分，不复制整套宿主。测试正常输入优先经公开服务入库，直接造坏行仅用于损坏与恢复。
- MCP 真服务用 `bound_server(client, runtime)` 与 FastMCP `Client`，通过 `call_tool` 实际执行。`tests/mcp/support.py` 的 `HostServicesDouble` 增加 `update`、记录参数和失败注入，`LibraryCalls` 增加 `preview_update`。替身只证明参数、确认流程和错误投影，不能证明事务或文件。
- 前端复用 `src/frontend/tests/setup.ts`、`host.ts`、`host/fixtures.ts`、`Library.test.ts` 的 `serve/mountSidebar` 和 `AssetsLibrary.test.ts` 的 `serve/openSidebar/selectImportFile`。用 Chromium 的可访问角色、真实表单和 File。拦截请求时检查方法、路径、请求体、次数和顺序。未匹配请求直接报告，不能总返回成功。
- 不污染本机开发库。使用可识别前缀和临时目录，工作区外留一份原始文件。普通契约可用最小文件。涉及 FITS 真实性、主帧或人工预览时用现有 Astropy 写带不同内容的 8×8 测试图，不读用户素材。

### 固定样本

| 名称 | 配置及用途 |
| --- | --- |
| C1、C2 | 两台同型号、不同 ID 的相机。O1、O2 为主镜，X 为光学附件，R、G 为滤镜 |
| A、B、C | A=C1+O1+X+R/G，B=C1+O2+X+R/G，C=C2+O1+R。另建未使用的 U、无相机的 Empty、同成员不同 ID 的 A2 |
| L、F | L 为 A 的 100 张 Light，R、300 秒、增益 100。F 为 A 的 Flat 组。普通单项测试可仅用 2 张。整组纠错与真实验收要覆盖 100 张 |
| D1、D2、D3 | C1 的 120 秒 Dark，C1 的 300 秒 Dark，C2 的 300 秒 Dark |
| FA、FAG、FB、FA2 | A 的 R 平场、A 的 G 平场、B 的平场、A2 的平场，均为 Master Flat |
| Bias1、DF1 | C1 的 Master Bias 和 Master Dark Flat。DF1 温度未知。L 和 F 共用 Bias1 |
| P、Q | 两个项目均引用 L。一个项目也引用 Bias1。另备视频、普通图像结果和普通 Light 主帧 |

候选测试从无绑定开始，纠错测试显式建立 L→D1/FA/Bias1 和 F→DF1/Bias1。每例用独立数据库或重建样本，禁止依赖运行顺序。

### 断言工具建议

1. `read_capture_state` 同时取组或主帧详情、修订、日期、设备 ID 和快照、成员用途、校准边、项目节点及文件位置。比较稳定字段，忽略无关的本次请求编号。不能用生产匹配函数生成预期答案。
2. `assert_files_unchanged` 逐项比外部原件和受管副本的路径、长度与内容摘要，核对成员 ID 和顺序。改名单独核对受管目录移动与恢复，内容和项目引用仍保持。
3. `assert_no_effect` 验证取消、拒绝、预检前后业务数据、版本、文件、写入事件和通知计数一致。允许正常请求诊断。成功后用新读会话回查，并选择关键用例关闭再开库。
4. 异步等待用任务回执、可控事件或可解析 Promise，不靠固定睡眠。记录首次提交次数、回执丢失后的查询次数、失败后是否发生重复写入。

**示例断言结构。** 下例用 T1 拟建的 `open_scenario` 管理临时宿主和公开 HTTP 请求。每组单独构造初始关系。`state` 返回读回的业务字段，`binding_names` 按主帧名称组成集合。正式用例还要覆盖无确认和过期两个失败分支。

```python
@pytest.mark.parametrize(("target", "keep", "detach"), [
    ("B", {"D1", "Bias1"}, {"FA"}),
    ("C", set(), {"D1", "Bias1", "FA"}),
])
def test_reassignment(tmp_path, target, keep, detach):
    async def exercise():
        async with open_scenario(tmp_path) as scenario:
            before = await scenario.state("L")
            patch = {"revision": before.revision, "equipment_train_id": scenario.id(target)}
            impact = await scenario.preview("L", patch)
            assert {item["name"] for item in impact["detach"]} == detach
            assert await scenario.state("L") == before
            await scenario.patch("L", patch, token=impact["confirmation_token"])
            after = await scenario.state("L")
            assert after.binding_names == keep
            assert after.equipment_train_id == scenario.id(target)
            assert after.files == before.files
            assert after.project_references == before.project_references

    asyncio.run(exercise())
```

`open_scenario` 和读取函数需要按上节先实现。此示例展示用例如何驱动实际请求，尚未写入测试树。

## 4. T2 · Python 领域测试

### 设备与组合

修改 `tests/backend/test_equipment.py`、`tests/backend/test_equipment_simple.py`，沿用现有 runtime 和删除影响构造。

| 拟写用例 | 输入与动作 | 核心断言 |
| --- | --- | --- |
| `test_device_patch_preserves_identity` | 五类设备参数化，修改名称、型号、规格、备注，清空可空字段，重复保存相同值 | ID、类型、创建时间不变，只有实际变化推进版本。未提交字段保留，原素材快照不变 |
| `test_device_patch_rejects_bad_fields` | 空补丁、空白名称、负像元、非法枚举、类型变更、未知字段、改到另一台或已删除名称 | 每个输入单独断言具体字段与原因，原记录保持。自己名称的大小写或 NFC 等价不误判为另一设备 |
| `test_train_patch_resolves_in_one_transaction` | U 分别按名称、ID 选择组合成员，重复选择、错误角色、同字段双选择器、已删除成员、清空单选和多选 | 成功只改指定成员，同一事务按最终成员组合校验。任一错误整笔回滚 |
| `test_used_train_requires_save_as` | A 改名、改备注、变更相机或主镜、移除附件，分别以组、主帧、视频或结果为唯一引用 | 普通编辑原位保存。核心变化不能改旧 ID。另存至新名称后，A 的旧素材、项目、平场仍一致。失败及取消不产生空组合 |
| `test_train_used_after_editor_open` | 打开未用组合后另一路导入首组素材，再提交旧成员修改。反向在首次发布前换成员 | 服务端复核当前归属。冻结计划不能把另一套光路登记为原组合，失败遵守已有文件恢复流程 |
| `test_train_reference_scope` | 最后一条素材删除或改绑后再编辑原组合。比较只做预检和真正完成登记的区别。若使用可选版本字段，另设同 ID 的旧版本请求 | 先按最终确认的“已使用”口径写期望，明确区分无引用、正在发布和历史引用三种情况。旧版本不能覆盖新值 |

覆盖删除保留名称、历史快照、角色损坏、重复成员、修改后旧删除令牌失效。检查 `tests/backend/test_library_notifications.py` 与 `tests/backend/test_runlog.py`，一次成功提交最多一次对应刷新，回滚不发成功事件，通知失败不把已提交结果变成失败。

### 主帧适用性与编辑影响

修改 `tests/backend/{test_calibration_rules,test_calibration_candidates,test_calibration_batch_names,test_catalog_query_contract}.py`，建议新增 `tests/backend/test_catalog_edits.py`。前者测准入与协议，后者集中测拟修改状态、正反向影响、确认和事务。

1. **用途矩阵。** 参数化 Light、Flat、Dark、Dark Flat、Bias、未知用途 × Dark、Flat、Bias、Dark Flat 四类主帧。预期集合依次为 `{Dark,Flat,Bias}`、`{Bias,Dark Flat}`、`{Bias}`、`{Bias}`、空、空。未知用途只用于候选或旧记录，正式新导入仍应拒绝。
2. **设备矩阵。** 在未绑定的初始样本上，L 可见 D1、D2、FA、FAG、Bias1，不含 D3、FB、FA2、DF1。F 可见 Bias1、DF1，不含普通 Dark。相同型号不同相机、相同成员不同组合必须区分。使用历史快照时停用设备不改变结论。损坏快照不能退化成“设备相同”。
3. **参数差异。** 改曝光、增益、ISO、温度、偏置、Binning、读出模式、滤镜，一次只改一个，另测缺值和 0。温差 1°C 与大于 1°C 可改变比较状态，不能改变准入。先确认候选可见，再实际提交、回读和替换。
4. **旁路与批量。** 对候选排除的 D3、FB 直接发 ID、名称、批量预检和提交，覆盖导入携带主帧。单组选择合法与非法混合时零变化，多组批量只改变有效目标。同类型双选拒绝，重选同一张不重复建边，历史错误关系仍可读、可解除。
5. **仅参数修改。** L 增益 100→0、曝光清空，保持三条绑定和独立的校准状态。只改名称不重建历史快照。Dark 仅有相机改为 Light 时，缺组合失败，同时提供 A 成功。
6. **同相机与跨相机。** L 从 A 改 B 预检保留 D1、Bias1，解除 FA。改 C 列出三项。分别验证取消、无确认、确认后回读，以及原滤镜存在和不在新组合时的明确选择。只更换 R→G 不自动解绑 FA。
7. **共享主帧。** Bias1 改用途前列出 L、F 两组。更换其相机后按各组重新判断，不能只看当前组。若 L 已有同用途主帧，不能静默顶替。核对项目可继续按原资源 ID 读取，普通 Light 主帧与校准用途切换时双表、属性、版本和文件一致。
8. **过期与失败。** 预检后改名、换目标、增删一条引用、变更所选组合、篡改字段、换同名对象，逐例验证拒绝旧凭据，尤其覆盖组版本未改变但绑定已改变。失败注入点选在解绑后写入前、改名后提交前、提交后回执生成时，前两种回滚，第三种核对原目标、禁止重发。
9. **防止旁路。** 同一素材分别走分类编辑、按名编辑、单文件属性更新。成员文件不能绕过组级用途和相机规则。普通图像结果不能靠传 `role/master_type` 转为主帧。视频不接受组的用途。保留独立文件属性编辑能力。
10. **改绑时另选主帧（建议接口）。** 从 A 改 B 同时以 FB 替换 FA，按 B 查询候选。确认后保留 D1、Bias1，新建 FB 关系。若预检后 FB 被删除或改为其他用途，整笔失败，A、FA 和原快照均不变。

继续运行 `tests/backend/{test_asset_timestamps,test_managed_rename,test_projects,test_library_capture_properties}.py`，验证更新日期、改名恢复、项目引用、非有限值和曝光字段。

## 5. T3 · HTTP、文件入库与真实业务服务

### 对照测试文件

| 现有位置（`tests/integration/` 下） | 新增或改写的场景 |
| --- | --- |
| `test_equipment_api.py`、`test_train_flat.py` | 独立请求两条 PATCH，验证 200、详情结构、回读、拒绝未授权来源、404、422、冲突、重复名称和角色错误。对需另存的响应检查原因，随后以新名称实际 POST 创建 |
| `test_calibration_ownership.py` | 复用 preview、upload 与真实 SQLite，做同设备/异设备候选和改绑矩阵。`POST /catalog/calibration-candidates` 测选中项保留、名称与 ID 互斥、limit=1 续页及空原因 |
| `test_library_http_contracts.py` | 增加 `POST /catalog/{resource}/{id}/edit-preview` 的成功观察和错误体。向 `PATCH /catalog/{resource}/{id}`、`POST /library/named/update` 分别发无影响和有影响请求。使用正确的 browser/agent 头，验证绕过预检也不能破坏关联 |
| `test_photography_library.py` | 复用文件与项目辅助函数，补用途改变、共享主帧、删除设备后仍可读、双表读回。保留 `test_copy_binding_failure_preserves_published_collection` 和 `test_path_import_binding_failure_is_retained_in_task_receipt` 的“文件已在、只补关联”断言 |
| `test_direct_import.py` | 浏览器清单 preview → start → PUT → 查询。覆盖预检后档案或组合改变、选中主帧后被删除、传输中断、原票据恢复、项目失败、绑定失败、两者同时失败。回查磁盘和组成员，不只看 HTTP 200 |
| `test_import_direct.py`、`test_library_mcp.py` | Agent 以名称选主帧。断言同名解析、原任务 UUID、任务压缩、提交异常、断线、重启回查、无 UUID 不猜测任务。核对重复提交保护、注册前失败无任务、状态部分成功 |
| `test_unified_asset_removal.py`、`test_catalog_pagination.py` | 改绑前后的删除影响与确认失效、已引用素材保护、原件保留。名称筛选、跨页游标、多个项目引用 |
| `test_core_node_imports.py` 及 `tests/backend/test_node_import.py` | 节点设置复用表单后仍只处理正确的来源。预览零入库、正式执行一次登记、恢复路径不丢文件租约 |

### HTTP 流程示例

每条写操作先记录原始 ID 和关联，再按以下顺序实现。具体字段随已确认契约调整。

```text
GET  /catalog/subframe_collection/{L}                  → 记录 revision、master_ids
POST /catalog/subframe_collection/{L}/edit-preview     → 提交组合 B，核对保留与解除
GET  /catalog/subframe_collection/{L}/bindings         → 仍有三项
PATCH /catalog/subframe_collection/{L}                 → 缺确认且会解绑，拒绝
PATCH /catalog/subframe_collection/{L}                 → 原补丁及有效 confirmation_token，成功
GET  /catalog/subframe_collection/{L}/bindings         → 只剩 D1、Bias1
GET  /catalog/projects/{P} 和 /catalog/projects/{Q}     → 引用仍指向 L
```

所有 HTTP 路径前缀为 `/astrophoto/v1`。对拒绝分支单独构造新用例，确认成功流程不依赖上一次失败遗留状态。测试中通过生产 `register_routes` 注册，不能绕过请求模型直调处理函数冒充 HTTP 覆盖。

## 6. T4 · MCP 契约、确认机制与跨入口一致性

### 6.1 替身和协议层

| 位置 | 编写方法 |
| --- | --- |
| `tests/mcp/domains/equipment/{test_equipment,test_equipment_names,test_equipment_public_api}.py` | 发现设备与组合更新工具。精确检查按名称定位、`new_name`、`technical_fields`、空备注、成员别名与部分更新。只改名称不发送设备类型或空成员。更新后名称查询应落到原 ID，旧名不可再误指。覆盖未绑定宿主、库未就绪、非法回执、重复名、需另存 |
| `tests/mcp/domains/library/{test_contracts,test_catalog}.py` | 真实工具 Schema 验证候选、导入、更新的字段可见性、必填项和可空性。模拟缺设备、无匹配、全部已绑、变化后可重新选择。核对显示名称、缺失值、差异和恢复建议，不能吞掉具体字段原因 |
| `tests/mcp/domains/library/{test_imports,test_import_recovery}.py` | 检查 `master_names` 只随子帧组提交，导入前 `selected_master_names` 不等于提交。两个名称规范化后重复、同类多选、类型错误分别拒绝。保留 `task` 完整 UUID、短号无效、未知结果不重发、精简任务只返回留存计数 |
| `tests/mcp/domains/library/test_calibration.py` | 单组多主帧预检、有效确认、过期、换目标、重复、一个成功一个失败、解绑及损坏回执。查找只返回未绑定，`library_get` 仍列原绑定。按名称直接调用与真实绑定结果在集成层对照 |
| 建议新增 `tests/mcp/domains/library/test_edit_impact.py` | 用 `HostServicesDouble` 精确断言下表的预检和提交次数。原始后端令牌不得出现在工具输出。超过展示上限的影响提供总数和取回其余明细的方法 |

| `library_update` 情况 | 预期调用和可见反馈 |
| --- | --- |
| 普通备注或增益 | 不需要用户额外确认。省略保持，数值 0 原样保留，显式清空可空字段。实际写入一次 |
| 更正设备但无需解除 | 校验通过后在同一次工具调用内完成。只有一次写入 |
| 更正设备需解除 | 首次只读，返回 `preview`、保留项、解除原因和句柄。未确认时零写入 |
| 只给 `confirmed=true`、只给句柄、参数变化或过期 | 明确提示缺少预检、缺确认或需重新核对，不提交 |
| 正确句柄及确认 | 与原目标和改动一致才提交一次。旧影响变化时拒绝。回读实际设备、绑定和项目引用 |
| 已写入但回执损坏 | 未确认信息包含核对目标的方法。再次查询原名或新名，不自动重试写入 |

### 6.2 真实服务对照

扩展 `tests/integration/test_equipment_direct.py`、`test_library_direct.py` 与 `test_library_mcp.py`。用 `library_host`、`bound_server` 和 `live_tools`，同一进程中的真实服务、临时库与 FastMCP 客户端组成一组验证。若比较两个有副作用的入口，使用两份等价样本或明确不同的测试名称，不在同一对象重复写入后声称结果等价。

1. 由 HTTP 建 C1、A 和项目，Agent 查询相同设备，创建 D1、FA、Bias1 并导入 L。按操作号轮询到终态，经 HTTP 取 L 的详情、成员、绑定和项目节点，核实同一对象。反向由直传导入 F，经 Agent 绑定 Bias1、DF1，浏览器 API 回读。
2. Agent 纠正 L 到 B。首次返回保留 D1、Bias1，解除 FA，HTTP 仍读到三项。确认后读回两项和 B 的快照。双方独立构造按 ID 和名称的预检，核对语义，不比较令牌明文或随机 ID。
3. 让服务在预检后、提交前改变关联，确认旧句柄失效。用可控事件阻塞工作线程再取消等待，验证租约随线程释放，取消等待不会再次提交。故障注入覆盖写入前与提交后两个边界。 通过同一宿主上的连续操作制造预检过期即可。
4. 对 MCP 操作拦截扩展 HTTP 自调用，保留独立浏览器请求用于回读。正例必须证明预期的 `HostServices` 方法确实执行。让服务故意抛业务异常时仍不得回退 HTTP。分别核对设备更新、组合更新、入库、改绑、状态和校准工具。
5. 在隔离库同时模拟主帧失效与项目不存在，分别断言文件复制数、`binding_error`、`project_error`、任务展示状态。修正后只补绑定与项目引用，原导入计数不增加。覆盖单独失败、两者同时失败以及至少一张源图失败的情况。
6. `POST /library/catalog-import` 独立发送带 `master_names` 的 Agent 请求，核对任务结果及组详情。覆盖没有该字段的普通导入，以及在视频或主帧上传入该字段被拒绝。浏览器继续传 `master_ids`。比较已绑定、关联失败和候选已全部绑定三种回读。

## 7. T5 · 前端组件、宿主交互与真实验收

### 7.1 Chromium 组件测试

以下文件相对 `src/frontend/tests/`。测试从用户能看到的入口触发，保存后关闭再打开详情，同时核对请求与界面。对涉及真实交互的断言不只调用组件内部方法。

| 文件 | 操作与断言 |
| --- | --- |
| `components/Library.test.ts` | 设备详情“编辑”进入有原值的表单，改型号不覆盖自填名称。显式清空备注、重复名、错误定位、取消、409、重载、关闭侧栏再打开。另存时验证新名称必填、已知已使用时不先 PATCH 原组合、新建成功打开新 ID。保留原有快速新增、两页独立筛选和键盘用例 |
| `components/AssetsLibrary.test.ts` | 保住四类型快捷入口。增加先选文件或目录、单文件改类型、取消选择器、多文件误选单图类型、清除后重选。选择器取消时不丢原列表，用户确认改变来源才替换 |
| 建议新增 `components/ImportEquipment.test.ts` | 从无设备的 Light 导入页进入组合，快速新增相机再返回。检查 File 对象、文件名、顺序、数量、项目、备注、曝光及分页。取消一层只回上一层，组合创建失败不重复创建相机。核实相机创建、组合创建、预检、任务提交顺序及次数 |
| 同上 | Light→Flat 保留仍有效组合和滤镜，只剔除不适用校准。Dark 仅需相机，Bias 不显示主帧选择，视频和结果无强制设备。模拟 A 查询晚于 B 返回、关闭后响应到达、候选分页去重、未知拍摄参数、错误恢复。切换设备时禁止展示旧设备候选 |
| 建议新增 `components/CatalogEdits.test.ts` | 经全部素材、项目详情各进入组和主帧编辑。核对只登记相机的主帧能看见相机，历史设备不可新选，原归属未编辑时可保存备注。核对最小补丁、同相机与跨相机影响、共享主帧的多组提示、取消和过期确认、保存后同 ID 刷新 |
| `components/DirectImportRecovery.test.ts`、`host/{directImportContract,ImportPreflight,ImportReceipts,taskReceiptContract}.test.ts` | 断网、缺失作业、预检过期、取消和恢复。区分普通 404 与明确作业不存在，确认恢复只使用原票据。验证绑定和项目失败可单独处理，已完成文件不再上传 |
| `components/{LibraryChanges,ImportSettings,ProjectEditing,ProjectAssetSelection,ProjectSubframes}.test.ts` | 库未就绪不发请求，变更合并，编辑中不覆盖草稿，卸载后停止订阅。节点弹窗保存只改设置、取消不改值，结果收录只追原任务。改绑后两个项目仍可读，移除一处引用不删另一处或素材 |
| `host/catalogPagination.test.ts`、`components/AssetsLibrary.test.ts` | 跨页搜索和筛选，测试重复游标、缺字段、空库和最后一页。大列表核对实有名称集合，比较同一数据集下请求数和渲染耗时 |

复用既有测试辅助函数时按需抽到 `src/frontend/tests/host/fixtures.ts`，避免从其他测试文件直接 import 触发重复收集。`AssetsLibrary.test.ts::serve` 默认会提供相机和组合，空库和快速新增场景必须显式覆盖这两条列表及新增后的 GET。测试结束卸载、移除监听、清空测试票据、还原 mock。覆盖中英文、窄栏、长名称、Tab、Enter、Esc、错误焦点与忙时重复点击。

### 7.2 实机验收顺序

使用独立数据根，先核对目标本机 8188、端口所属进程、扩展路径、运行构件及实际连接的 MCP。禁止向日常素材库写入样本。用户操作真实界面，未经另行授权不代点。真实 MCP 使用获准的隔离测试数据和操作，删除前遵循影响查询和用户确认。

1. **首次导入。** 进入“素材 → 全部素材 → 导入”，选择 L 的文件。在导入页快速创建 C1、O1、X、R、G 及组合 A，选 R，填写曝光 300 秒和增益 100，返回应仍显示所选文件和已填参数。项目、主帧留空，完成后重新打开详情核对 100 张和组合。
2. **档案与另存。** 从“设置 → 设备管理”修改 C1 型号再查看 L。档案为新值，历史快照保持原值。新建 O2，修改 A 的主镜并另存 B（本例开始前不预建 B）。重新打开时 A、B 都在，L 仍用 A。
3. **校准。** 依次导入 D1、FA、FAG、Bias1、DF1 和 F。L 可选不同曝光的 D1 和不同滤镜的 FAG，F 可选 DF1、Bias1。先将 L 绑定 D1、FA、Bias1，F 绑定 DF1、Bias1。让 Agent 查详情和剩余候选，二者分开记录。
4. **纠正设备。** 将 L 同时放进 P、Q。编辑 L 切到 B，确认页只列出原 FA 失效。取消后重开一切不变。再次提交并确认，Agent 读回 B、D1、Bias1，两个项目引用和文件仍在。
5. **反向影响。** 修改共用 Bias1 的用途，确认影响包含 L、F。取消后检查两者仍关联。独立样本实际提交并核对被解除的关系，不能覆盖其他已绑主帧。
6. **恢复与显示。** 窄于 288px、288px 及以上分别核对布局，切换深浅主题和中英文，保留未保存草稿。重启后重新读取已保存归属、有效绑定和项目。记录任务面板、HTTP、MCP 与真实界面各自的证据。

已有 `src/frontend/tests/host/equipment-host.mjs` 依赖 `COMFYUI_TEST_URL`、`ASTROPHOTO_TEST_EQUIPMENT_RUN`，`assets-host.mjs` 依赖 `COMFYUI_TEST_URL`、`ASTROPHOTO_TEST_ASSETS_ROOT` 和 `ASTROPHOTO_TEST_ASSET_SOURCE`。脚本会真实点击和写入。先核对旧选择器、创建与清理契约并取得所需授权。宿主脚本成功不能代替用户确认。

## 8. T6 · 运行顺序、覆盖门禁与报告

下列命令从仓库根目录执行。先检查独立开发环境、锁文件和已有构建监听，再按影响面迭代。产物统一写入 `.artifact/library-equipment/`，测试报告与命令退出码保留到 Feature 证据记录。

### 定向复测

```powershell
uv run --frozen pytest -q -rs tests/backend/test_equipment.py tests/backend/test_equipment_simple.py tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_calibration_batch_names.py tests/backend/test_catalog_edits.py
uv run --frozen pytest -q -rs tests/integration/test_equipment_api.py tests/integration/test_train_flat.py tests/integration/test_equipment_direct.py tests/integration/test_calibration_ownership.py tests/integration/test_library_http_contracts.py
uv run --frozen pytest -q -rs tests/integration/test_direct_import.py tests/integration/test_import_direct.py tests/integration/test_library_direct.py tests/integration/test_library_mcp.py tests/integration/test_photography_library.py
uv run --frozen pytest -q -rs tests/mcp/domains/equipment tests/mcp/domains/library tests/mcp/protocol/discovery
pnpm -C src/frontend exec vitest run tests/components/Library.test.ts tests/components/AssetsLibrary.test.ts tests/components/ImportEquipment.test.ts tests/components/CatalogEdits.test.ts tests/components/DirectImportRecovery.test.ts tests/components/ImportSettings.test.ts
```

新文件需先按本计划创建。若最终合入现有文件，执行清单按实际位置修订并核对用例已收集。失败先单项复现，修复后复跑受影响分组。

### 接口、架构、全量与打包

```powershell
uv run --frozen python -m scripts.api_inventory --output docs/api/inventory.json
uv run --frozen python scripts/render_api_reference.py --output .artifact/library-equipment/reference
uv run --frozen pytest -q -rs tests/packaging/test_api_inventory.py tests/packaging/test_library_architecture.py tests/packaging/test_mcp_service_boundary.py tests/packaging/test_document_navigation.py
uv run --frozen pytest tests/integration src/astrophoto_software/siril/tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/library-equipment/http.json
uv run --frozen ruff check src tests scripts __init__.py
pnpm -C src/frontend typecheck
pnpm -C src/frontend lint
pnpm -C src/frontend test
pnpm -C src/frontend check:build
pnpm -C src/frontend check:proxy
pnpm -C src/frontend check:design
uv run --frozen pytest -q -rs --junitxml=.artifact/library-equipment/results.xml
```

- `tests/library_http_report.py` 只统计通过用例对目标 method、路由模板和声明成功状态的真实 HTTP 请求。原五组 assets 6、direct-import 5、library 17、catalog 28、equipment 12，合计 68。增加两条 PATCH 和一条预检后应有 71 条，要求 `missing=[]`。失败状态码、业务副作用和 MCP 单独断言。
- 生成清单前后比较设备分类和全部工具名，核对本计划增量。基线 128 条 HTTP、59 个 MCP 业务工具，若无并行变化且新增方案获准，应为 131、61。四个初始入口不计入 61。用 `test_api_inventory.py` 检查 Schema、渲染页、手写工具表和示例，保留 `test_contents.py` 的真实归档加载及退役接口负例。
- `pnpm test` 已含构建，全量 pytest 涵盖根测试与 Siril 自有测试。记录测试收集、通过、失败、错误、跳过、警告、未收集或被过滤情况。宿主、跨盘、外部软件与环境缺失单列，禁止把自动跳过算作已验收。保留 Ruff、lint、类型检查完整结果。
- 性能记录采用相同机器、数据集、页大小、界面和冷热状态，示例为超过两页的设备、素材和校准候选。记录请求次数、首屏、搜索、翻页、导入后刷新和返回集合。重复测量并列原始值，不凭单次耗时设门槛。 前端与 MCP 分开记录首屏请求、分页次数和返回字节。报告运行环境、样本数及中位数，功能结果先按 ID 集合和页面顺序核对。

### S1–S15 验收追踪

| 场景 | 主要证据 | 通过条件 |
| --- | --- | --- |
| S1 同型号与唯一名称 | T2 设备、T3 设备 HTTP、T4、T5 | 同型号不同设备可区分，重名失败不写入 |
| S2 必填归属 | T3 归属、T5 导入 | 缺相机拒绝，补齐成功 |
| S3 四类导入与断线 | T3 两条导入链、T4、T5 恢复 | 数量、失败项、操作号、原件与重复提交次数正确 |
| S4 校准选择 | T2 矩阵、T3 候选、T4 | 选择、替换和回读一致 |
| S5 删除与历史 | T2 设备、T3 归属、T4 | 新绑定剔除已删除对象，快照仍可匹配 |
| S6 多项目引用 | T3 项目、T5 详情 | 移除一处保留另一处和文件 |
| S7 性能与分页 | T5、T6 记录 | 无漏项重复，给出实际数据和未定阈值 |
| S8 档案与纠错 | T2、T4、T5 实机 2 | 影响限于显式纠正目标 |
| S9 变更影响 | T2、T3、T4、T5 实机 4 | 保留、解除、取消、过期符合拟保存状态 |
| S10 共享主帧 | T2、T5 实机 5 | 反查完整，无静默替换 |
| S11 设备不符 | T2、T3、T4 | 被排除项不能通过名称、ID 或批量绕过 |
| S12 组合导入 | T3、T4 关联故障注入 | 文件已完成时只补失败的关系 |
| S13 参数差异 | T2、T5 实机 3 | 参数差异与缺失不阻止选择 |
| S14 快速新增 | T5 实机 1 和组件 | 文件及表单保留，无重复设备或任务 |
| S15 组合另存 | T2、T3、T5 实机 2 | 已用生成新 ID，未用原位修改，旧平场不误配 |

建议闭环时按以下字段写入 `evidence/acceptance.md`。这是后续报告模板，当前没有创建或填写结果。

| 场景 | 环境与提交 | 自动化节点或人工操作 | 预期及实际 | 证据文件与退出码 | 未覆盖项 | 结论 |
| --- | --- | --- | --- | --- | --- | --- |
| 示例 S9 | 待填 | 预检、取消、复核、确认和回读 | 待实测 | 待填 | 待核对 | 未执行 |

闭环报告逐项列出场景、实际测试节点、命令、环境、退出码、预期与观测、证据位置和未覆盖项。所有必需验证完成后按项目生命周期做独立审查，发现按 P0/P1/P2 交用户决定，修复后复测复核。只有明确要求时才提交、推送或归档。

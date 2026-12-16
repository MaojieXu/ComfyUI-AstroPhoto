# Phase 1 后的旧测试分类审计

2026-12-14 · [逐文件清单](audit-01-test-files.md) · [场景矩阵](test-matrix.md) · [Step 1.3 执行证据](../phase1/step-1.3.md#执行记录)

## 结论与口径

**先适配 3 个已经与 FileSource 失配的测试函数，没有找到可以立即删除的整份测试文件。** 最危险的缺口是旧替身仍能通过，但完全绕过新登记、实际发布和读者释放。先建立新断言，再退役最后一个旧消费者的专属断言。

7 名 GPT-6.3 Astra（low）分别只读审计节点与宿主、后端、集成、MCP、Siril、前端测试代码以及打包与 CI。主 Agent 核对关键调用点、夹具、测试目录与提交差异。依据为 main 的 `9320b5ca01b25fe8679c3a490c9604dc7cb56bc9` 加本地未提交的 Phase 1。测试目录相对该提交无改动。本次没有运行测试，未修改测试或业务代码。以下是静态判断，不是失败统计或覆盖率。

| 目录或入口 | 文件 | 当前重写 | 保留并补强 | 后续重写 | 原样保留 | Python 定义 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| tests/nodes | 4 | 1 | 1 | 1 | 1 | 12 |
| tests/backend | 44 | 0 | 5 | 0 | 39 | 397 |
| tests/integration | 33 | 1 | 4 | 8 | 20 | 333 |
| tests/mcp | 28 | 0 | 1 | 5 | 22 | 172 |
| tests/packaging | 9 | 0 | 3 | 1 | 5 | 41 |
| src/astrophoto_software/siril/tests | 64 | 1 | 0 | 25 | 38 | 248 |
| src/frontend/tests 下的 Vitest | 51 | 0 | 11 | 9 | 31 | — |
| src/frontend/tests/host 下的 mjs | 8 | 0 | 2 | 4 | 2 | — |
| tests/host 独立 Python 脚本 | 1 | 0 | 0 | 1 | 0 | — |
| 合计 | 242 | 3 | 27 | 54 | 158 | 1203 |

分母为 Git 跟踪的 182 份 test_*.py、51 份 *.test.ts 和 9 份宿主脚本。Python 以 AST 统计同步和异步 test_ 函数，未展开参数化。逐文件清单覆盖以上 242 份，相关代码重点核读，无关领域按原职责保留。辅助夹具、配置、快照、CI 和 README 不计入分母。文件只计首要动作，局部重写仍保留其他业务断言。删除按断言判定，新增按缺失行为判定，均不重复计为旧文件。

## A · Closure 首先处理的现有失配

| 位置 | 实际问题 | 保留什么，怎样改 |
| --- | --- | --- |
| `tests/nodes/test_sources.py:7,17–18,33,49–52` · test_registered_source_nodes_return_absolute_paths | 新 V3 execute 只接受关键字，三次 asset_node.execute(value) 都传了位置参数。旧运行时只给 storage 与 trusted_local，缺少 lifecycle | 按 Schema ID 找类型，改为 `execute(source=value)`。用真实隔离生命周期或提供返回同一已开库对象的 storage_request。保留素材 UUID、本地绝对路径、源文件删除后 SOURCE_NOT_FOUND、目录与集合读取。FolderSource 仍在旧入口 |
| `tests/integration/test_node_components.py:126–132` · test_file_source_cache_reuses_linear_frames_and_retires_by_tab | file_source 模块仅导出 NODE。FILE_SOURCE 只在 registry 内作别名。单改成 NODE 仍绕过 Registration 分支 | 经 on_load 取得 runtime.previews 中的真实登记项，核对与 V3 的 astrophoto_registration 同一对象，且 registration.node 指向 NODE。验证 GET widgets 的 file_path、槽 0 和 POST 缓存输入 source。保留尺寸、像素、拉伸复用、只读、标签隔离、读者退出及断线清理 |
| `src/astrophoto_software/siril/tests/integration/test_siril_api.py:222–238` · test_generic_scientific_nodes_and_routes_without_siril | 同一新 FileSource 仍按位置调用。该测试验证没有软件扩展时的 Core 行为 | 改用关键字 source，保留实际开库、未启用软件时读取本地 FITS、软件能力禁用和路由 404。可将 Core 通用部分迁到 tests/integration，软件专属断言留原处。无需为此启动 CLI |

**依据。** `src/astrophoto/workflow/comfy.py:37–40,63–86`、`nodes/file_source.py:5–24`、`nodes/registry.py:7–11`、`host/extension.py:62,74–76`、`workflow/preview/routes.py:67–75,118–125`。后四个路径相对 src/astrophoto。

**先处理夹具。** `tests/support/host_doubles.py:32–90` 需要提供可中断的 comfy.model_management 检查点。io.Hidden 增加 extra_pnginfo 供生成型节点使用，FileSource 本身不需要生成目标。按身份登记与卸载缓存提供者，避免重复 on_load 的替身覆盖第一个 provider。旧 CLI 的 cache_provider 问题仍要按现场复核。

**两个现有弱断言。** 在 test_node_components.py:194，列表与整数比较永远不等。应在源文件重写前后读取相同倍率的线性像素或跟踪算法调用次数。:279 使用 or 只证明两项中至少一项被淘汰，改为核对全部应保留和应淘汰的键。现阶段还有每口 8 项规则，Phase 2 再切为字节配额与 LRU。

## B · 节点声明与宿主

- **保留** `tests/nodes/test_registration.py:5,24,32` 的双语、节点目录、唯一性、稳定类身份、插槽、翻译同步和发行资源。:40–42 改用登记来源与独立能力表识别 Core。`tests/integration/test_status_api.py:58` 和 `test_storage_api.py:662` 按 ID 替代列表首项，仍验开库前后与降级状态。
- **暂留** `tests/nodes/test_node_definition.py:4,60,84`。FolderSource、Aggregate、ExtractFiles、CollectResult 仍依赖旧声明。最后消费者退出时删除旧 Preview 对象身份、位置参数和 tuple 自动拆包约定。新多输出按 Output 对象映射，按槽序交付，保留诊断码、阶段和关联证据。
- **保留** `tests/nodes/test_extract_failures.py` 的选择、目录、拷贝和失败阶段证据。2.9 切换时将 `test_sources.py:57–103` 的 Aggregate 与 ExtractFiles 分开验证。固定路径覆盖改成 current 切换及旧读者保护。保留防穿越、文件内容与失败不破坏上次成功结果。另验 CollectResult 的真实入库与预览不入库。
- **后续重写** `tests/host/node_components_smoke.py:10,19–31,46–54` 和 `tests/integration/test_node_components.py:22,66`。迁移后保留真实 validate_prompt、像素读回、坐标、PNG 及拒绝响应。用新终点和路径回执承接旧 PreviewImage 专属断言，独立脚本及开发指南命令同时更新。

## C · 文件发布、取消与读者

- `tests/backend/test_node_results.py:17,58,93,135,173,196,214,284,354,393`、`test_workflow_results.py:31` 和 `test_node_cache_identity.py:28–153` 继续保留。`workflow/execution/inputs.py` 的集合发布和旧软件的 lease_version 都有实际消费者。旧路径通过不能证明 execution/current 生效。
- **优先补测** `storage/node_results.py:298–323,383–424` 的两个写者交错、发布前取消、指针替换失败、多端口缺件、读者异常退出、退役与关闭。必须检查内存当前记录、ref.json、磁盘字节和未发布暂存，不只比较返回字符串。
- `test_workflow_results.py:38–43` 在退役后、end_prompt 前再读一次原字节。新链还要覆盖生产完成到下游尚未启动的间隔。`workflow/results.py:84–89` 与 `workflow/execution/executor.py` 持有 prompt 引用，最后读者结束前旧目录必须可读。
- **待实测风险**　常规 retire 会等待读者，而直接 clear 会清掉 execution 目录。分别核对 `storage/node_results.py` 的 recover、clear、close 与 `src/astrophoto_software/siril/previews.py:236` 的调用前提。启动恢复通常无活跃读取。只有证明正常生命周期可重叠才应报业务缺陷。

## D · 预览及组件契约

`tests/backend/test_preview_display.py:255` 自造旧 Declaration，使用 FileSource 名称仍只命中旧分支。保留它作为旧组件覆盖，同时用真实 Registration 核对新分支。:239 的合法 Inspector 字段检查仍有旧节点消费。

Phase 2 替换 `tests/integration/test_node_components.py:227,286` 的固定缓存布局，增加跨标签 RAM 与磁盘分别施压、A/B/A 先清 B、共享计量、唯一最佳副本和使用中路径保护。`test_preview_result_routes.py:22,53` 替换专用服务调用断言，保留实际撤销、错误码、阶段及 request_id。`tests/packaging/test_node_inspector_contract.py:6–19` 等旧渲染器退役后，用声明实际产物与渲染器支持集合替换对常量数组文本的正则检查。

## E · Workflow 与 MCP

Phase 3 切换前保留当前协议。涉及旧编辑动作的测试需按能力逐项替换。

| 入口 | 承接目标 |
| --- | --- |
| tests/integration 下 test_canvas_api.py:147,171,353、test_canvas_direct.py:76,208、test_canvas_receipts.py:19,50,79,115、test_canvas_binding.py:41,56、test_canvas_broker_edges.py:64 | 指定 canvas_id 的前台目标、整图与六种标准 Patch、节点按名写回。保留失效目标、错误回执、未确认、一次通知和不重发。编辑同字段后写生效，切后台拒绝，坏补丁无半次修改 |
| 同目录 test_canvas_comparison.py:46,61,82,89、test_canvas_direct.py:158、test_canvas_binding.py:68、test_canvas_broker_edges.py:76,86 | input_ref 输入/输出对照退出后，单图建基准，再同帧、同区域、同实际曲线交付 best/current。保留跨传输解码、过期保护、异步与来源校验，检查真实模型收到两张不同图 |
| 同目录 test_workflow_direct.py:34,77,152,159,174、test_workflow_execution_api.py:13,106 | 保存与另存分开。保留队列回查、取消、原生状态优先、产物权限、清理、已存在文件管理功能。取消编辑修订前置条件不能取消任务回执校验 |
| tests/mcp 下 domains/canvas/test_canvas_selection.py:69、protocol/connection/test_http_sessions.py:11、support.py:127 | 删除旧编辑成功请求与旧回执替身。保留连接隔离、断线清理和只有确认生效才记录变更。自动选页断言等最后消费者迁走再撤 |
| 同目录 domains/workflow/test_workflow_tools.py:153、protocol/discovery/test_disclosure.py:56–61、protocol/connection/test_entry_handshake.py:44,50–52、protocol/skills/test_management_skill.py:11 | 保留错任务拒绝、分页与协议发现。改验 workflow 同组发现、可查询目标 ID、按需取详情、旧命令退出。扩展管理 Skill 的工具交叉核对范围 |

## F · 前端测试代码

下表路径相对 src/frontend/tests。当前静态检查没有确认 Phase 1 直接破坏前端用例。模拟响应只能证明消费者行为。

| 阶段 | 后续改写 | 保留及新增断言 |
| --- | --- | --- |
| 2 | components/NodeComponents.test.ts:42–146、CommonNodePreview.test.ts:42–307、CoreFilePreview.test.ts:21–163、widgets/cropRegion.test.ts:4 | 新配置缺省、显式、空组件，单次挂载与释放，多实例、缺帧、切源、数值和几何写回，展示不占参数序号。删除各节点独立倍率持久化要求 |
| 2、4 | components/ScientificNodes.test.ts:32–472、SirilChainedPreview.test.ts:57–122、host/sirilPreviewApi.test.ts:31–109 | 保留控件约束、取消未确认及资源释放。按需刷新、每画布单 Live、Agent 独立读取，只有末位读者退出才取消，过期结果不覆盖新图 |
| 3 | components/CanvasReview.test.ts:6–214、host/workflowActions.test.ts:12–86、host/canvas-bridge.mjs:60–368、host/review-fixes.mjs:82–99 | 以草稿和新调用替代旧五动作，保留任务提交与序列化期间防错投、列表同步失败和断线回查 |
| 2、4 | host/siril-host.mjs:49–53,175–250、host/siril-presentation.mjs:29–109 | 按真实派生槽及组件读取参数，保留中英文、原件哈希、重开与实际产物。专用任务 URL 在消费者切换后退出 |

## G · 软件专属测试

以下路径相对 src/astrophoto_software/siril/tests。Phase 1 的纯 Python 数学验证与这些软件专项回归分开记录。

- **登记。** nodes/test_siril_registration.py:9,45,74,110 及同目录四份算法契约用例。按业务、声明、派生类型分别计数。替换旧私有 load、双可选输入、占位输出及固定内部计数，保留参数联动、端口、目录、缺失和冲突输入。fixtures/siril_schema.json 必须与独立能力表及宿主实际类型交叉核对。
- **预览。** units/test_current_view.py、test_siril_preview_references.py、test_siril_memory_preview.py、test_siril_crop.py、test_siril_rgradient.py、test_siril.py:846–1528 和 integration/test_siril_api.py 仍有现行路径。迁移后撤下私有 jobs、单条 recent、专用内存映射及路径布局断言。将原件、参考修订失效、读者、结果有效性、坐标和全分辨率用途移至 Core 及相应集成测试。
- **批处理。** 逐文件清单标出 14 份。重点看 units/test_siril_frame_identity.py:138、test_siril_richardson_lucy.py:34–65、test_siril_split_bregman.py:150、test_siril_wiener.py:61、test_siril_mixed_batch.py:16,86。撤下原生失败后自动拆组重跑的预期。默认 stop，明确 skip 才发布可确认的成功帧，保留身份、PSF、通道配对和 drizzle 权重。算法主动剔除与执行异常分别判断。
- **保留。** CLI 产物、像素、命令与选项、错误诊断、进程树、会话释放、显式导出冲突与原子性。旧入口迁出后更新调用和夹具，不得因接口变化删除算法回归。历史 I-020 和 CLI 失败不计入本次新发现。

## H · 发行与收集

- `.comfyignore:16` 已排除单数 test 扩展，`scripts/release.py:124–139` 的归档检查只识别复数 tests。`tests/packaging/test_contents.py:34,50,134` 应在成品及人为注入的 ZIP 上分别验收。逐一缺失 workflow 下 comfy、components、definition、registry、execution/batch、execution/context、execution/executor 时应识别损坏，再从隔离解压目录实际加载。此处报告校验缺口，未发现当前发行包已泄漏的证据。
- `test_api_inventory.py:15–163`、`test_mcp_service_boundary.py:64–75,291,298` 和 `test_contents.py:95–104` 随契约变更更新受批准的集合。旧 59 项直连授权不自动外推，保留 MCP 无 HTTP 回退与公共 HTTP 独立覆盖。`test_document_navigation.py` 原有失效链接另计，不能删除导航检查。
- `pyproject.toml:56–65` 和 `.github/workflows/ci.yml:38–55` 收集两个 Python 测试树，不含示例扩展。`tests/conftest.py:11` 的观察器与 `tests/library_http_report.py:17` 的路由分母不能直接当作新 Workflow 全覆盖证据。CI 排除 host，`pnpm -C src/frontend test` 不运行宿主 mjs。补录实际收集、跳过及独立宿主命令。

## 建议新增的验收用例

| 建议落点 | 最小能检出错误的场景 |
| --- | --- |
| tests/nodes/test_declarative_registration.py | S1–S3、S14。4 份声明派生 5 个测试类型，生产不载入。重复 ID、同名外部对象、无效绑定、缺译、三种组件、Feedback 省略与读回 |
| tests/backend/test_workflow_execution.py | S4、S12、S13。UUID 与路径、错误环境、参数越界、可选端口、混合返回、缺件、取消和实际错误阶段，核对 Backend 调用次数与源文件内容 |
| tests/backend/test_node_results.py、test_workflow_results.py | S4、S12。交错写者、多读者、替换失败及 prompt 空档。不止检查路径存在，还要读回旧帧字节 |
| tests/backend/test_workflow_batch.py | S7。原生只调用一次，启动失败不回退。逐帧固定参考，100 败 3 时 stop 不发布、skip 交付 97 张，目录外失败清单与 partial 回执一致。重复、未知失败帧及全败拒绝 |
| tests/host 下独立执行器脚本 | S7、S13。将已演示的双分支 5X 和批量均值 4X 固化，核对调用次数、真实像素、输出目录、原件与终点回执 |
| tests/integration 与 src/frontend/tests | S5、S6。真实 Registration 投影到组件，联合验证多帧、矩形、点集、单 Live、错序回包和不改变用户选择 |
| tests/mcp/domains/workflow 与 tests/integration | S8–S12。用实际发现入口构图、调参、取单图和双图、恢复胜者、显式保存、队列回执丢失与指定取消 |
| tests/packaging/test_contents.py | S2、S3。测试扩展泄漏、漏装公共模块、旧入口残留与缺一项业务的反例 |

## 清理顺序

1. Closure 先修 A 组和共享夹具，再加 B、C、H 的 Phase 1 缺口。保留旧实现仍在用的行为测试。
2. 根据 Phase 2–4 实际交付逐条将旧业务意图迁至新入口。单份文件有多种责任时只改受影响段落。
3. 每条待删除断言记录最后使用者、替代用例与结果。仅实现细节消失且业务已覆盖时撤下。按现场记录收集数、通过、跳过、实机范围，避免把少跑误当通过。

审计仅供制定测试改造计划，未批准删除任何用例。

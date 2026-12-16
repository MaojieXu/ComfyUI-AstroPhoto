# 1.1g 验证底稿

[基线与迁移分批](migration-map.md) · [Closure 追踪表](../closure/test-matrix.md) · [完整验收](../closure/plan.md)

2026-12-14，基线 9320b5ca。以下 14 行均待 Closure 完整验收。两条数学工作流的正常路径已运行，见[实际结果](step-1.3.md#执行记录)。Closure 补齐缺件、部分成功、中断、读者与并发发布，并将 `tests/integration/test_node_components.py` 直接读取 FILE_SOURCE 的旧用例改为核对新声明和文件预览消费者。

Phase 1 使用 [TestBundle 的两条数学工作流](step-1.3.md#两条完整工作流) 检查 S1、S3、S4、S7、S12、S13。无外部软件要求。以下专属软件检查只用于后续阶段的回归。

路径缩写 T = tests/，S = src/astrophoto_software/siril/tests/，F = src/frontend/。函数按文件列出，可在同一文件按关键词定位。N = T/nodes/test_node_definition.py，R = T/nodes/test_registration.py，SR = S/nodes/test_siril_registration.py，P = T/integration/test_node_components.py，U = S/units/test_siril.py。

| 场景 | 已有断言定位及去向 | Closure 环境、补充操作和预期证据 |
|---|---|---|
| S1 新增成本 | N 的 test_declaration_builds_schema_and_locale_and_forwards_execution、test_ordinary_python_backend_returns_native_outputs 保留转发与输出，换新声明 | V3 替身及宿主分别登记Core 和独立 test 扩展，覆盖单文件与同名包。检查生产装配不加载 TestBundle。改一次默认值，比较 Schema/翻译/控件/Agent，登记时算法调用 0，两实例独立 |
| S2 单轨迁移 | R 的 test_v3_registration_and_definition、SR 的 test_siril_registration_and_definition 改为按能力对照，保留唯一性 | 源码、发行包、宿主交叉比对 71 行去向，派生类型反查 NODE，AutoStretch/Asinh 不经旧包装，旧模块没有消费者 |
| S3 契约一致 | R 的 test_business_node_descriptions_and_output_tooltips_are_bilingual 及 SR 的 Schema 比对保留，更新快照 | 真实 /object_info、双语目录、前端和 MCP 对照。单删 tuning 译项只回退该项。新版图保存重开执行，端口顺序与参数一致 |
| S4 计算与显示 | P 的 test_display_preview_loads_fits_and_returns_original_coordinates、U 的 test_display_only_preview_does_not_publish_or_modify_result 保留原件和正式结果不变 | 可辨尺寸 FITS 串两级再分叉。源只缩小一次，切拉伸调用增量 0，双支读同一路径，释放一支后另一支可读，正式输出全尺寸 |
| S5 按需刷新 | P 的 test_file_source_cache_reuses_linear_frames_and_retires_by_tab、test_folder_preview_caches_each_viewed_image_and_keeps_the_last_eight 保留命中和回收，旧容量按新策略改写 | 两标签、前端与 MCP 交错请求，同一版本复用，无请求不算，手动和 Live 仅算必要依赖，延迟旧请求不得覆盖新值，记录预算和调用顺序 |
| S6 端口编辑 | SR 的 test_bad_pixel_repair_routes_inputs_and_outputs、test_calibration_routes_options_and_input 保留路由断言，改派生类型 | 替身加宿主及真实 Siril。省略组件、显式结果、空元组，Agent 同样能取图。无来源无空预览。错绑和重复 ID 定位字段，四路同源与缺帧按 frame_id，核对矩形和点集实参 |
| S7 计算范围 | SR 上述两例、P 的 test_extract_files_reuses_its_per_file_preview_cache 保留文件选择与复用，补策略测试 | 100→17→12 核对目录与 Stack 一次调用。原生一次、逐帧 N 次、固定参考不展开、各帧共享参数。原生启动失败不重跑。100 败 3，stop 不发布，skip 仅交 97 并另报 3。全败、未知、取消不发布，无法辨帧禁用 skip |
| S8 构图保存 | T/integration/test_workflow_direct.py:34、F/tests/host/workflowActions.test.ts:12 保留分页、文件回执与同步错误，重写旧命令 | 宿主整图导入及局部改图，草稿可见且文件未变。显式保存、另存、默认拒覆盖、明确覆盖、重开，核对关联路径和内容 |
| S9 直接写入 | T/integration/test_canvas_api.py:171、test_canvas_receipts.py:50 保留能力失效与损坏回执判定，核对旧冲突断言 | 双前台切换配合模拟延迟。目标转后台拒绝整图及局部修改，同字段后写生效，删除目标报错，改名 ID 稳定，关闭重开 ID 更换。双图回读及用户确认 |
| S10 工具发现 | T/integration/test_canvas_direct.py:76、T/mcp/domains/canvas/test_canvas_selection.py:54 保留分页和回执校验，改分组 | 真实 MCP 客户端列工具并与前端比对。切 Siril 状态、按名改值、回读控件及重绘范围，禁用时仍能新增 Core |
| S11 视觉调参 | T/integration/test_canvas_direct.py:158、test_canvas_comparison.py:46 保留解码、来源与区域校验，把旧 input/current 对照改到目标版本语义 | 合成 FITS 先核对顺序，再用宿主和真实视觉模型记录实际输入。单图建基准，同帧同条件 best/current 对比，末轮落败恢复胜者，核对画布参数和版本释放 |
| S12 正式任务 | T/integration/test_workflow_direct.py:77、test_workflow_execution_api.py:13、T/mcp/domains/workflow/test_workflow_tools.py:18 保留状态、取消和产物解析 | 模拟丢回执，按原请求回查无重复提交。真队列分别取消排队和运行中任务。真实 FITS 核对尺寸、像素、路径，缺必需件或取消不切 current，禁用的可选件除外 |
| S13 软件边界 | T/backend/test_node_results.py 的 test_formal_results_survive_concurrent_cleanup_until_the_last_reader_exits、test_workflow_results.py 的 test_publishing_a_formal_version_survives_the_prompt_and_releases_the_cache、U 的 test_real_cli_direct_path_and_chained_output 保留租约和串接 | 替身记录默认/覆盖组、常驻/按需、跨软件和中间节点重算。覆盖缺失报错。真 Siril 读本轮路径，混合文件、标量及旧引用同轮发布，缺件、崩溃或取消保留上次成功版本，末位读者退出再回收 |
| S14 预留 | 本次未定位到目标 Feedback 声明测试，新增 | 纯声明替身分别省略和声明 temperature / Float，读回 ID 和类型，采集、订阅与推送均为 0 |

## 环境和历史失败

- Python 3.12 独立 uv 环境、前端组件环境、真实 ComfyUI 0.46.0、真实 Siril、真实模型、用户确认分列。U 多处在未配置合适的 ASTROPHOTO_SIRIL_TEST_CLI 时跳过，另有 Windows 限定。需要单色、RGB、CFA、带 WCS 的图、星表、序列及可注入失败的目录。缺依赖时记录被阻塞的子场景。
- [历史 Step 09](../../../../completed/refactor/2026-12-12_后端架构精简与MCP深度整合/evidence/implementation/step-09.md) 的 I-020 对应 S12/S13。A/storage/manager.py:35（A 为 src/astrophoto）要求关键字 stage。src/astrophoto_software/siril/processing.py:396 的 stretch 与同目录 previews.py:692、1016 均只传两项。三处当前签名不符，历史实机预览失败定位到 stretch，未取得 node_compare 图片。Closure 分开覆盖直接拉伸、代理准备及另一预览路径，保留节点、阶段、请求号与错误记录。
- 历史启用 CLI 时 1846 通过、15 失败、0 跳过，暂缓 CLI 后 1806 通过、0 失败、55 跳过。15 项失败都在 Siril 测试树，另有测试替身缺 cache_provider 的线索（S/integration/test_siril_api.py:389 直接访问 extension.host.cache_provider）。按用例重取首个异常并区分软件、替身和路径准备错误。原生 EmptyImage → PreviewImage 的 128×128 PNG 成功仅覆盖当时原生任务与取件，不能代替 Siril FITS 验收。
- 交接时用 T/packaging/test_contents.py 的 test_registry_archive、test_api_inventory.py、文档导航检查、scripts/node_locales.py --check 和 scripts/release.py 的发行清单对照 S2/S3，分别记录 Schema、实际包内容与宿主加载结果。

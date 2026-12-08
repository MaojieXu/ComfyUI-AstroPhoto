# report-05-library-http：素材库 HTTP 分层与素材库联调（L12）

## 0. 元信息

| 项 | 值 |
| --- | --- |
| lane | L12（library-http） |
| 报告文件 | `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-library-http.md` |
| 模型/推理等级 | 任务指定 `opencode-go/deepseek-v4.1-flash` + `PI_REASONING_LEVEL=high`。**本子 Agent 无法自证运行时标识，如实披露为「任务指定，未自证」**，不冒充非 flash 版本。 |
| git HEAD | `d9807ba`（`Update AstroPhoto workspace`），工作树含第三～五阶段未提交改动；本轮未做任何 git 写操作 |
| 执行时间 | 2026-12-06（夜） |
| 写入范围 | 仅本报告。未改 `docs/`、`astrophoto/`、`tests/`、其他归档或其他报告；pytest 单次报告的 JSON 输出写到仓库外临时目录 |
| 分配源 | ①`archive/2026-12-01-01-library-equipment-http/`（4 文 + 1 附件 = 197 行）②`archive/2026-12-05-03-library-integration/`（现存 13 文 / 567 行；`docs/three-tier-design.md`、`docs/full-implementation-plan.md` 已于第四阶段删除）③`archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md`（139 行） |
| 实际通读比例 | Markdown **18/18 篇全文 100%**（`wc -l` 合计 903 行）；附件 1/1（`assets/http-behavior.md` 61 行表逐行机器比对）；代码核对面 `astrophoto/api/**`、`astrophoto/equipment/devices/**`、`astrophoto/assets/{catalog,library}/**`、`docs/api/**`、`docs/domains/{assets,equipment}.md`、`docs/architecture/ownership.md`、`docs/product/assets/overview.md`、`docs/product/场景/素材设备预设与项目.md`、`tests/{integration,backend,packaging}/**`、`tests/library_http_report.py`、`.github/workflows/ci.yml` |
| 实跑测试 | 见 §6：定向 6 批 + 全量 `tests/integration -m "not host"` + `mcp/tests` + 打包契约，合计 **836 passed / 1 skipped / 1 失败面（门禁 exit=1）** |

### 本轮的关键新事实（主 Agent 需先看这 3 条）

1. **成功路径覆盖门禁当前是红的。** 按仓库文档与 CI 同款命令实跑：`tests/integration -m "not host" -p tests.library_http_report` → **314 passed / 1 skipped，但覆盖率 78/86，进程 exit=1**。缺 8 条：`POST /library/batch-apply-preset`、`POST /catalog/calibration-candidates`、`GET|POST /equipment/{id}/presets`、`DELETE /equipment/{id}/presets/{preset_id}`、`GET /equipment/{id}/presets/{preset_id}/deletion-impact`、`POST /equipment/by-name/archive`、`POST /optical-trains/by-name/archive`。这 8 条在 `tests/**` 里没有任何 HTTP 层用例（只有 `mcp/tests` 与域内用例）。第四阶段 `report-02-a11`/`report-04-closeout-arch-http` 把它记作「已固化为机器门禁」，未发现其**已在当前版本失效**。
2. **60 行三元组逐行核对已完成**（此前 `report-04-closeout-arch-http.md:293` 明确记为「未逐行复核准确性」）：61 行中 60 行路由仍在，1 行退役；53 行节点同名可直接复跑；7 行因 2 个节点改名需改写；实跑全部通过。断言文本至少有 6 行需重写。
3. **`docs` 对 60 条三元组无等价页，且对「仅按文件名辅助/不做内容查重/不新增预览窗口」三条负需求无任何承载**（`grep` 全 `docs/` 零命中），而这三条是用户已确认/已撤销后的现行规则。

## 1. 场景登记表

| SC-L12-01 | 业务包自持路由声明 | 仓库根与独立 uv 环境 | 读取 `astrophoto/api/routes.py` 与各业务包 `routes()` 并运行架构门禁 | 每个业务包导出 `RouteSpec`，由单一聚合点按顺序注册，无集中式入口 | 报 | `astrophoto/api/routes.py:35-62`、`astrophoto/api/contract.py:89`、各包 `routes.py` | `pytest tests/packaging/test_library_architecture.py`（15 passed 内含） | 不适用 | completed | refactor | 2026-12-01_业务包自持HTTP路由声明 | 无 |
| SC-L12-02 | 重叠路径注册顺序 | 项目与分类均有 `/{resource}` 通用段 | 请求项目专用字面路径 | 项目/子帧专用路径命中而非被通用分类路径吞掉 | 报 | `astrophoto/api/routes.py:59-61`（注释+先 project 后 catalog） | `test_project_paths_resolve_to_the_project_tree`（实跑 passed） | 不适用 | completed | refactor | 2026-12-01_项目与分类重叠路由顺序 | 无 |
| SC-L12-03 | 声明驱动清单与参考页 | 仓库根 | 生成并比对 `docs/api/inventory.json`、`docs/api/http/routes.md` 与实际挂载 | 生成结果与实际注册一致，含/不含 Siril 两种组合 | 报 | `scripts/api_inventory.py`、`scripts/render_api_reference.py`、`docs/api/http/routes.md` | `tests/packaging/test_api_inventory.py`（实跑 passed） | 不适用 | completed | refactor | 2026-12-01_HTTP清单与参考页由声明生成 | 无 |
| SC-L12-04 | HTTP 分层与事务门禁 | 仓库根 | 运行四条架构门禁（处理器不触库、业务不依赖 aiohttp、写只在 writes、writes 不自开会话） | 四条门禁全绿 | 报 | `tests/packaging/test_library_architecture.py`、`docs/architecture/ownership.md:24-31` | `tests/packaging/test_library_architecture.py`（passed） | 不适用 | completed | refactor | 2026-12-01_HTTP分层与事务门禁 | 无 |
| SC-L12-05 | 成功路径覆盖门禁 | 仓库根、无 ComfyUI 进程 | 按 CI 命令跑 `tests/integration -m "not host" -p tests.library_http_report` | 86 条目标路由全部被通过用例观测，缺失即 exit≠0 | 报/码 | `tests/library_http_report.py:17,57-81`、`.github/workflows/ci.yml:39-45` | 实跑 **78/86，exit=1**（缺 8 条，见 §6） | 不适用 | active-失败 | bugfix | 2026-12-01_HTTP成功路径覆盖门禁 | 无 |
| SC-L12-06 | 路由断言与测试映射表 | 60 条已上线路由 + 26 条新增路由 | 为每条路由给出「业务断言 + 具名 pytest 节点」 | 任意路由可定位到一个断言该业务的通过用例 | 报 | 无等价现行页；`docs/api/http/contracts.md` 只有逐路由语义 | 观察器覆盖 78/86；8 条无任何 HTTP 用例 | 不适用 | active-未验证 | refactor | 2026-12-01_路由断言与测试映射表 | `assets/http-behavior.md` |
| SC-L12-07 | 原件移动后重定位引用 | 已登记素材的原件被移动 | 调用重定位接口并回读路径 | 引用更新为新路径，素材 ID 不变 | 报 | **未找到**（`POST /assets/{id}/relocate` 已不在 `inventory.json`） | 无（`test_retry_queued_import_copies_file_and_preserves_original` 已不含重定位断言） | 无（无放弃决定） | active-待决定候选 | feature | 2026-12-04_素材原件移动后重定位引用 | 无 |
| SC-L12-08 | 设备PATCH省略与显式空值 | 临时 SQLite + TestServer | PATCH 省略 `notes`；再 PATCH `notes: null` | 省略保留原值，显式 null 清空，名称不丢失 | 报 | `astrophoto/equipment/devices/schemas.py:44-61`（`MISSING`/`None` 并存） | `test_archive_restore_and_partial_patch_preserve_device_records[equipment|optical-train]`（passed） | 不适用 | completed | feature | 2026-12-01_设备PATCH省略与显式空值 | 无 |
| SC-L12-09 | 设备删除影响令牌与204回执 | 已创建设备/组合 | 取 `deletion-impact` 令牌后 DELETE | 204 空响应体 + 规范 UUID 的 `X-Request-ID`；缺令牌被拒 | 报/码 | `astrophoto/equipment/devices/routes.py:76,90`、`astrophoto/equipment/devices/service.py:55`、`docs/api/http/contracts.md:67,74` | `test_archive_restore_and_partial_patch_preserve_device_records`（passed，断言 token+204+空体+X-Request-ID） | 不适用 | completed | feature | 2026-12-01_设备删除影响令牌与204回执 | 无 |
| SC-L12-10 | 设备字段错误与MCP写入 | 真实 HTTP + 临时 SQLite + 进程内 MCP | 创建设备错字段、重复名；MCP 增删改 | 422 带字段定位；MCP 经公开 HTTP 完成增删改 | 报 | `astrophoto/equipment/devices/schemas.py`、`astrophoto/api/errors.py` | `test_equipment_crud_without_credentials_or_delete_approval`（passed，`:129-133` 重复名 422） | 不适用 | completed | feature | 2026-12-01_设备字段错误与MCP写入 | 无 |
| SC-L12-11 | 项目批量引用整批回滚 | 临时 SQLite | 批量引用中含一项无效资源 | 整批回滚，有效项也不写入 | 报 | `astrophoto/assets/projects/service.py`（写事务内核对） | `tests/backend/test_projects.py::test_project_batch_reference_domain_operation_rolls_back_on_missing_resource`（passed） | 不适用 | completed | feature | 2026-12-01_项目批量引用整批回滚 | 无 |
| SC-L12-12 | 直传发布回执失败仍可查询 | 直传作业已发布但响应失败 | 按原作业 ID 查询 | `completed` 且 `copied` 正确，文件字节可读 | 报 | `astrophoto/assets/direct_imports/service.py:417` | `test_http_publish_commit_error_preserves_queryable_completed_result`（passed） | 不适用 | completed | feature | 2026-12-01_直传发布回执失败仍可查询 | 无 |
| SC-L12-13 | 真实宿主HTTP验收 | 官方 ComfyUI v0.46.0 + 独立数据根 | 加载扩展后对 61→86 条路由发真实请求 | 全部观察到声明成功状态，另有预期业务拒绝 | 报 | 不适用（宿主任一） | 未运行（本轮禁止启动宿主） | 不适用 | active-未验证 | refactor | 2026-12-01_素材设备HTTP真实宿主验收 | 无 |
| SC-L12-14 | 发行物可加载验收 | 冻结依赖 + 构件 | 校验 Registry ZIP/wheel/源码包并隔离安装 | 构件清单与最小安装加载通过 | 报 | 发放链见 `scripts/release.py`、`tests/packaging` | 未运行（跨 lane：发行属存储/发行 lane） | 不适用 | active-未验证 | refactor | 2026-12-01_发行物可加载验收 | 无 |
| SC-L12-15 | Copy预检逐帧移除 | Chromium 组件环境 | 子帧组从多目录添选后展开并逐条移除 | 帧数从 2 变 1，按钮同步；不超时 | 报 | `frontend/src/features/assets/ImportAssets.vue:242-247,413-419` | `frontend/tests/components/AssetsLibrary.test.ts:835-859`（本轮未跑 pnpm） | 无（未预览） | active-需用户界面验收 | feature | 2026-12-01_Copy预检逐帧移除界面 | 无 |
| SC-L12-16 | 设备技术字段与单位 | 已初始化数据根 | 创建设备并填写类型适用技术字段 | 字段可留空；单位按 µm/mm/nm 记录并可清除 | 用/报 | `astrophoto/equipment/devices/schemas.py:20-40`；UI 标签 `frontend/src/i18n/locales/zh/sidebar.json:575-610` | `tests/backend/test_camera_presets.py::test_device_fields_and_presets_lifecycle`（passed） | 无（界面未预览） | completed | feature | 2026-12-05_设备技术字段与单位 | 无 |
| SC-L12-17 | 设备与组合名称唯一 | 已有一台设备 | 创建/改名到同名（含大小写、全角） | 名称字段 422 定位；归档记录继续占名 | 报 | `astrophoto/assets/catalog/rules.py:49`（`name_key`）、设备/组合写入 | `test_equipment_crud_without_credentials_or_delete_approval:129-133`（passed） | 不适用 | completed | feature | 2026-12-05_设备与组合名称唯一 | 无 |
| SC-L12-18 | 组合不完整保存与归档成员 | 有归档设备 | 保存只有相机的组合；尝试把归档设备作为新成员 | 允许不完整保存；归档设备不可新加入、可保留或移除 | 报 | `astrophoto/equipment/trains/`、`docs/domains/equipment.md:13-20` | `tests/backend/test_equipment.py`、`tests/integration/test_equipment_api.py:146-150`（passed） | 不适用 | completed | feature | 2026-12-05_设备组合不完整保存与归档成员 | 无 |
| SC-L12-19 | 素材设备快照不回写 | 素材已绑定组合与滤镜 | 修改设备资料与组合成员后重读素材 | 历史快照不变；重新绑定才生成新快照 | 报 | `astrophoto/assets/catalog/queries.py`（快照构造）、`docs/domains/equipment.md:44-49` | `test_video_filter_must_belong_to_train_and_snapshot_is_stable`、`test_removed_optical_devices_preserve_master_history_and_compare`（passed） | 不适用 | completed | feature | 2026-12-05_素材设备快照不回写 | 无 |
| SC-L12-20 | 拍摄预设独立持久化 | 已初始化数据根 | 创建/列出/删除相机预设 | 预设存于独立 `camera_presets` 表，无名称，按参数值识别 | 用/报 | `astrophoto/database/equipment_models.py`（`camera_presets`）、`astrophoto/equipment/devices/presets.py:18-48` | `test_device_fields_and_presets_lifecycle`（passed） | 不适用 | completed | feature | 2026-12-05_拍摄预设独立持久化 | 无 |
| SC-L12-21 | 相机预设匹配去重 | 已有 gain=100、温度 -10 的预设 | 创建 gain=100/-9（差1℃）、gain=100/-8.9、gain=100/无温度 | 前者返回已有（`created=false`），后两者新增；未知只与未知相等 | 用/报 | `astrophoto/equipment/devices/presets.py:35-41`（`abs(...) <= 1`） | `test_device_fields_and_presets_lifecycle`（passed） | 不适用 | completed | feature | 2026-12-05_相机预设匹配去重 | 无 |
| SC-L12-22 | 拍摄参数自动收录预设 | 组/主帧/图像结果导入 | 导入时提供部分参数、全未知、仅默认 binning、明确确认 binning | 部分未知收录；全未知不建；仅默认 binning 未确认不收录；确认后收录 | 用/报 | `astrophoto/assets/catalog/service.py:292-302`、`astrophoto/assets/catalog/planning.py:31-33`、`presets.py:32-33` | `test_preset_collection_preserves_default_origin_and_transaction`、`test_later_camera_binding_observes_original_binning_confirmation`、`test_automatic_default_binning_and_concurrent_dedup`（passed） | 不适用 | completed | feature | 2026-12-05_拍摄参数自动收录预设 | 无 |
| SC-L12-23 | 预设删除后重新收录 | 某配置的预设已被删除 | 再次以同一配置操作素材 | 同配置重新收录为新预设 | 报 | `presets.py:45-50`（删除）+ `:24-43`（收录） | `test_device_fields_and_presets_lifecycle`（passed） | 不适用 | completed | feature | 2026-12-05_预设删除后重新收录 | 无 |
| SC-L12-24 | 删除相机连带删除预设 | 相机已有预设与已绑素材 | 带令牌删除相机 | 预设全删（计数 0），素材参数与历史快照保留 | 报 | `astrophoto/database/equipment_models.py`（`ondelete` 级联）、`astrophoto/equipment/devices/service.py:51-61` | `test_device_fields_and_presets_lifecycle`、`test_preset_collection_preserves_default_origin_and_transaction`（passed） | 不适用 | completed | feature | 2026-12-05_删除相机连带删除预设 | 无 |
| SC-L12-25 | 按预设批量应用已知参数 | 素材与匹配相机的预设 | `POST /library/batch-apply-preset` | 只写预设已知值，其余参数保留；相机不匹配与视频逐项失败 | 报 | `astrophoto/assets/library/batch.py:189-209`（`INVALID_ASSET_TYPE`/`CAMERA_MISMATCH`，仅非 None 字段） | 域内/MCP 用例存在；**HTTP 层无集成用例**（门禁缺项之二） | 不适用 | active-未验证 | feature | 2026-12-05_按预设批量应用已知参数 | 无 |
| SC-L12-26 | 主帧图像结果单独选择相机 | 主帧/图像结果无设备组合 | 指定 `camera_id` 导入 | 使用该相机预设；有组合时用组合相机；快照相机冲突被拒 | 报 | `astrophoto/assets/catalog/planning.py:38-48` | `test_import_image_and_master_collect_with_explicit_camera`、`test_mcp_master_explicit_unknown_camera_does_not_inherit_train_camera`（passed） | 不适用 | completed | feature | 2026-12-05_主帧图像结果单独选择相机 | 无 |
| SC-L12-27 | 视频不参与拍摄预设 | 视频素材 | 导入视频并尝试应用预设 | 视频无拍摄参数字段，应用预设被拒（`INVALID_ASSET_TYPE`） | 报 | `astrophoto/database/catalog_models.py:65-68`（`Video` 无 `CaptureParameters`）、`batch.py:191-192` | 域内用例；HTTP 层无集成用例 | 不适用 | completed | feature | 2026-12-05_视频不参与拍摄预设 | 无 |
| SC-L12-28 | 校准主帧适用类型矩阵 | 已建四类子帧组 | 查询候选/绑定主帧 | Light→Dark/Bias/Flat；Flat→Bias/DarkFlat；Dark、DarkFlat→Bias；其余拒绝 | 报 | `astrophoto/assets/catalog/rules.py:66-68`、`docs/domains/assets.md:41-49` | `tests/backend/test_calibration_rules.py::test_allowed_types`、`test_calibration_candidates.py`（passed） | 不适用 | completed | feature | 2026-12-05_校准主帧适用类型矩阵 | 无 |
| SC-L12-29 | 校准比较按主帧类型 | 已绑定的 Light/Flat/Dark | 查询差异 | Dark 比曝光；Flat 比组合成员快照与滤镜；Bias 展示曝光 | 报 | `astrophoto/assets/catalog/rules.py:80-125`、`docs/domains/assets.md:33-35` | `test_matching_uses_historical_members_and_temperature_tolerance`、`test_removed_optical_devices_preserve_master_history_and_compare`（passed） | 不适用 | completed | feature | 2026-12-05_校准比较按主帧类型 | 无 |
| SC-L12-30 | 校准温度±1°C匹配 | 两侧都有温度 | 提交 1℃ 内、超 1℃、单侧缺失三组 | 分别 match / difference / unknown | 用/报 | `astrophoto/assets/catalog/rules.py:120` | `test_matching_uses_historical_members_and_temperature_tolerance`（passed）、`test_typed_catalog_import…`（预览断言 difference） | 有（`phase-04-decisions.md` 第 7 项） | completed | feature | 2026-12-05_校准温度±1°C匹配 | 无 |
| SC-L12-31 | 校准尺寸与通道差异提示 | 需要图像尺寸/通道 | 比较主帧与组的尺寸通道 | 可读时提示差异，否则显示未知，不阻止绑定 | 报 | 未找到可靠来源（`docs/domains/assets.md:33` 记「尺寸和通道当前报告未知」） | 无 | 无（来源方式待设计） | active-待决定候选 | feature | 2026-12-05_校准尺寸与通道差异提示 | 无 |
| SC-L12-32 | 同类型主帧替换确认 | 同类型已有绑定 | 预检新主帧后提交 | 预检给出旧主帧与确认令牌，提交后替换 | 报 | `astrophoto/assets/catalog/queries.py:121-139`、`docs/domains/assets.md:36` | `test_replacement_batch_partial_failure_and_unbind`、`test_confirmation_detects_intervening_binding_and_batch_partial_failure`（passed） | 不适用 | completed | feature | 2026-12-05_同类型校准主帧替换确认 | 无 |
| SC-L12-33 | 校准批量绑定与部分失败 | 多组目标 | 批量绑定/解除 | 逐项返回结果，单项失败不撤销其他项 | 报 | `astrophoto/assets/catalog/service.py`、`docs/api/http/contracts.md`（`calibration-bindings/batch`） | `test_replacement_batch_partial_failure_and_unbind`（passed）；HTTP `POST /catalog/calibration-bindings/batch` 被观察器覆盖 | 不适用 | completed | feature | 2026-12-05_校准批量绑定与部分失败 | 无 |
| SC-L12-34 | 主帧Bias校准状态提示 | 绑定集合含 Bias 与其他主帧 | 绑定并读回候选结果 | 三值状态；已校准提示可能重复扣除，未知提示无法判断 | 报 | `astrophoto/assets/catalog/queries.py:141-155`、`docs/domains/assets.md:51-53` | `test_calibration_candidates.py:44`（`possible_duplicate_bias`，passed） | 不适用 | completed | feature | 2026-12-05_主帧Bias校准状态提示 | 无 |
| SC-L12-35 | 参数变更保留校准绑定 | 已绑定主帧的组 | 修改组拍摄参数后读回绑定与差异 | 绑定保留，差异仅提示，不移除绑定 | 报 | 差异由 `rules.py:80-125` 计算，无「参数变化即解绑」路径（仅帧类型变化解绑） | 未见针对该组合的断言 | 不适用 | active-未验证 | feature | 2026-12-05_参数变更保留校准绑定 | 无 |
| SC-L12-36 | 导入辅助仅按文件名 | 浏览器或宿主路径导入 | 导入无元数据文件 | 不读取/写入 FITS 元数据，参数由用户填写或预设 | 用/报 | 导入链无元数据读写；`astrophoto/assets/imports/service.py`、`direct_imports/service.py` 无头解析 | 无需（负需求，码证）；`test_copy_import_preserves_fits_bytes_and_scientific_headers`（passed）佐证原字节不变 | 有（撤销决定，`DEV.md:68`） | completed | feature | 2026-12-05_导入辅助仅按文件名 | 无 |
| SC-L12-37 | 导入不做内容查重 | 两个内容相同、路径不同的来源 | 分别导入 | 均成功登记为独立素材；受管路径冲突不覆盖 | 用/报 | `imports/service.py`/`direct_imports/service.py` 无 `hashlib`/`sha256`（`grep` 0 命中） | `test_copy_preview_snapshot_and_independent_identity`（两独立 ID，passed） | 有（撤销决定，`DEV.md:60`） | completed | feature | 2026-12-05_导入不做内容查重 | 无 |
| SC-L12-38 | 导入缺省Binning为1×1 | 导入请求省略 `binning` | 提交导入 | 保存为 `"1"` 且标记非用户确认 | 用/报 | `astrophoto/assets/catalog/planning.py:31-33` | `test_preset_collection_preserves_default_origin_and_transaction`（passed） | 有（`DEV.md:66`） | completed | feature | 2026-12-05_导入缺省Binning为1 | 无 |
| SC-L12-39 | 导入时加入项目 | 已有项目 | 导入时指定项目；再令项目关联失败 | 引用建立；关联失败时素材已入库、回执分列 `project_error` | 报 | `astrophoto/assets/imports/schemas.py:116-135,204-205`、`frontend/src/features/assets/ImportAssets.vue:318` | `test_path_import_project_failure_preserves_source_and_managed_files`（passed） | 不适用 | completed | feature | 2026-12-05_导入时加入项目 | 无 |
| SC-L12-40 | 素材筛选支持未知值 | 有未知参数素材与已知素材 | 按参数筛选并可单独筛未知 | 未知不算匹配，可单列筛选 | 报 | `astrophoto/assets/catalog/queries.py`（数值过滤）、`docs/domains/assets.md:11` | `test_library_numeric_filters_validate_before_matching_and_support_unknown`（passed） | 不适用 | completed | feature | 2026-12-05_素材筛选支持未知值 | 无 |
| SC-L12-41 | 素材批量编辑仅更新选定字段 | 多条素材 | `POST /library/batch-edit` 只提交部分字段 | 仅更新选定字段，逐项结果，共用 revision 被拒 | 报 | `astrophoto/assets/library/batch.py:50-62`、`docs/domains/assets.md:55` | `test_batch_library_routes_return_per_item_results`（passed） | 不适用 | completed | feature | 2026-12-05_素材批量编辑仅更新选定字段 | 无 |
| SC-L12-42 | 素材批量删除逐项确认 | 多条素材 | 逐项取影响后批量删除 | 逐项影响与版本复核，单项失败不撤销其他项 | 报 | `astrophoto/assets/library/managed_delete.py`、`batch.py` | `test_batch_library_routes_return_per_item_results`、`tests/integration/test_unified_asset_removal.py`（passed） | 不适用 | completed | feature | 2026-12-05_素材批量删除逐项确认 | 无 |
| SC-L12-43 | 素材库不新增预览窗口 | 素材列表 | 打开素材 | 不提供独立预览窗；仅沿用拖入画布 | 用/报 | 未找到预览窗组件（`frontend/src/features/assets/` 无 preview 组件） | 无需（负需求） | 有（`PRD.md` 边界段） | completed | feature | 2026-12-05_素材库不新增预览窗口 | 无 |
| SC-L12-44 | 素材跨文件夹项目引用 | 同一素材、同一项目两个文件夹 | 分别加入两处，再在同文件夹重复加入 | 前两者成功，同文件夹重复被拒 | 用/报 | `astrophoto/assets/projects/service.py`、`docs/domains/assets.md:72-75` | `test_references_are_unique_per_folder_and_names_resolve_in_transaction`（passed） | 有（`phase-04-decisions.md` 第 2 项） | completed | feature | 2026-12-05_素材跨文件夹项目引用 | 无 |
| SC-L12-45 | 项目引用重命名只影响当前引用 | 项目内有素材引用 | 重命名节点 | 节点 ID 不变、修订递增；素材与文件不变 | 报 | `astrophoto/assets/projects/service.py`、`docs/domains/assets.md:77-81` | `test_project_paths_resolve_to_the_project_tree`（改名断言，passed） | 不适用 | completed | feature | 2026-12-05_项目引用重命名 | 无 |
| SC-L12-46 | 删除项目保留素材与文件 | 非空项目 | 取影响令牌后删除项目 | 项目树与引用移除，素材与文件保留 | 用/报 | `astrophoto/assets/projects/service.py:161`、`docs/domains/assets.md:70` | `test_typed_catalog_import_calibration_and_project_tree`（passed）、`tests/backend/test_projects.py` | 有（`phase-04-decisions.md` 第 9 项） | completed | feature | 2026-12-05_删除项目保留素材 | 无 |
| SC-L12-47 | MCP与界面同等业务能力 | 内置 MCP 已启动 | 用分类工具完成素材/设备/预设/校准/项目操作 | 73 个业务工具覆盖同等能力，规则仍由领域层持有 | 用/报 | `docs/api/inventory.json`（mcp 73）、`docs/architecture/ownership.md:30` | `pnpm`/MCP 实跑：`pytest -c mcp/pyproject.toml mcp/tests` **384 passed** | 不适用 | completed | feature | 2026-12-05_MCP与界面同等业务能力 | 无 |
| SC-L12-48 | MCP删除确认与回执查询 | 目标存在关联 | 先查影响再确认删除；模拟回执不明 | 未确认不删；回执不明时先查原目标状态 | 报 | `mcp/src/astrophoto_mcp/protocol/confirmations.py`、`operations/` | `mcp/tests`（384 passed 内含确认与回执用例） | 不适用 | completed | feature | 2026-12-05_MCP删除确认与回执查询 | 无 |
| SC-L12-49 | MCP分层依赖方向 | 仓库根 | 检查 `tools→operations→api→protocol` 与 `runtime` 叶子 | 无反向依赖、无空目录、ruff 干净 | 报 | `mcp/src/astrophoto_mcp/{tools,operations,api,protocol,runtime}` 目录齐备 | `ruff` 未跑；`mcp/tests` 384 passed | 不适用 | completed | refactor | 2026-12-05_MCP分层依赖方向 | 无 |
| SC-L12-50 | MCP工具契约平移不变 | 迁移前后两份清单 | 逐工具比对名称/参数/schema/描述/标题/注解 | 仅 `source`/`source_line` 变化 | 报 | `docs/api/inventory.json`、`tests/packaging/test_api_inventory.py` | `tests/packaging/test_api_inventory.py`（passed，冻结 description/title） | 不适用 | completed | refactor | 2026-12-05_MCP工具契约平移比对 | 无 |
| SC-L12-51 | MCP任务来源索引行为不变 | 自动发现模式 | 记录冲突、存储不可用、显式 URL 跳过 | 路径、表结构、错误码不变 | 报 | `mcp/src/astrophoto_mcp/runtime/task_origins.py` | `mcp/tests/test_http_sessions.py`、`test_target_discovery.py`（384 passed 内含） | 不适用 | completed | feature | 2026-12-05_MCP任务来源索引行为不变 | 无 |
| SC-L12-52 | MCP工具注解语义核查 | 73 个工具 | 逐个核对 WRITE/DELETE 注解语义 | 注解与实际副作用一致 | 报 | 现状为「保留实际值、未统一」，见 `DEV.md:114` 待评估 | 未运行 | 无（待评估） | active-待决定候选 | research | 2026-12-05_MCP工具注解语义核查 | 无 |
| SC-L12-53 | 契约回归载体选择 | 现有 `inventory.json` | 判断是否新增第二份长期快照 | 不新增第二基线，或说明其独立价值 | 报 | `tests/packaging/test_api_inventory.py`、`docs/api/README.md:14-22` | 未运行判断类结论 | 无（待评估） | active-待决定候选 | research | 2026-12-05_MCP契约回归载体选择 | 无 |
| SC-L12-54 | 浏览器预检读取FITS片段 | 浏览器已选参考文件 | 上传部分字节并由后端读取头部 | 读不出时尝试组内其他文件，均失败提示手动填写 | 用/报 | 未实现 | 无 | 有（撤销：`DEV.md:68`「用户取消导入时 FITS 元数据读取和写入」） | abandoned | research | 2026-12-05_浏览器预检读取FITS片段 | 无 |
| SC-L12-55 | 重复文件内容比较与提示 | 两文件同名同大小 | 比较候选内容后提示用户 | 导入时以内容重复提示或询问 | 用/报 | 未实现 | 无 | 有（撤销：`DEV.md:60`「用户撤销重复文件内容检查及提示」） | abandoned | feature | 2026-12-05_重复文件内容比较与提示 | 无 |
| SC-L12-56 | Pi自然语言素材导入 | 隔离宿主 + Pi 客户端 | 用自然语言发起素材导入 | 任务完成、公开 API 可核对素材、清理完成 | 报 | 联调脚本 `benchmark/checks/pi_astrophoto.py` **已不在仓库**（未跟踪、当前缺失） | 未运行 | 有（一次通过的历史记录） | active-未验证 | feature | 2026-12-05_Pi自然语言素材导入 | 无 |
| SC-L12-57 | 素材设备预设项目界面验收 | 真实宿主 + 用户 | 用户自行预览设备、预设、校准、项目主流程 | 界面与交互符合确认方案 | 报 | `frontend/src/features/{assets,equipment,library}/` | 本轮未跑 pnpm；组件用例 105/106 passed 为历史记录 | 无 | active-需用户界面验收 | feature | 2026-12-05_素材设备预设项目界面验收 | 无 |
| SC-L12-58 | 素材库批量与筛选界面 | 真实宿主 | 进入批量选择、打开筛选弹层、触发通知 | 复选框按需显示、高级筛选收进弹层、宿主 toast 汇报 | 报 | `frontend/src/features/assets/{AssetsPanel,AdvancedFilters,BatchActions}.vue` | 组件用例 3 passed 为历史记录；本轮未跑 | 无 | active-需用户界面验收 | feature | 2026-12-05_素材库批量与筛选界面 | 无 |
| SC-L12-59 | 设备表单与相机预设界面 | 真实宿主相机详情 | 编辑技术字段、查看预设摘要、删除预设 | 字段带单位、预设列表可增删、删除前显示影响 | 报 | `frontend/src/features/equipment/{CameraPresets.vue,presets.ts}`、`frontend/src/features/assets/CameraPresetSelect.vue` | 本轮未跑 pnpm | 无 | active-需用户界面验收 | feature | 2026-12-05_设备表单与相机预设界面 | 无 |

**统计**：场景 **59 条**。状态分布：`completed` **42**、`active-未验证` **6**、`active-需用户界面验收` **4**、`active-待决定候选` **4**、`active-失败` **1**、`abandoned` **2**。工作性质：`feature` 37、`refactor` 17、`bugfix` 1、`research` 4。需新建目录（非 `已有:`）**59 个**；本轮无场景可直接落入既有 12 个活动 Feature——唯一相邻的是 `2026-12-06_拍摄组合与设备预设`（只覆盖「拍摄组合」对象，不覆盖相机预设本身）与 `2026-12-06_素材导入与设备表单`（覆盖表单折叠/校验定位，不覆盖单位与预设），SC-L12-16/57/59 的界面部分建议与其合并验收而不重复建 Feature。

## 2. 逐源文件处置

### 2.1 `archive/2026-12-01-01-library-equipment-http/`（4 文 + 1 附件，197 行）

| 源文件 | 行数 | 通读 | 承载场景 | 处置 | 依据 |
| --- | --- | --- | --- | --- | --- |
| `PRD.md` | 16 | 全文 | 01、03、04、13（R1–R4 需求句） | 内容已并入 completed 日志「当前需求」→ 建议删除源文件（附前置：`docs` 行锚已在第四阶段全部改写，本轮实测 `docs`/`AGENTS.md`/`.agents/skills` 对本目录 **0 入链**） | 4 个 R 逐字存在于已完成日志 `当前需求` 段；`PRD.md:5` 的「47+14=61」已被 86 条取代（`docs/api/inventory.json`） |
| `DEV.md` | 44 | 全文 | 01、04、07（Reference/Copy 二分）、03 | **保留或先改写再删**：`:32` 的 61 处理器分布 10/5/7/10/15/7/7 与 `:34` 的 Reference/Copy 二分是**唯一文字记录**，日志只写结论并回指本文件 | `git show 6fb8274:astrophoto/database/models.py:40-46` 曾有 `external_reference`；现 `astrophoto/database/models.py` 无该列（`grep` 0 命中）。能力删除无决定记录 → 属「无法归属残留」 |
| `TEST.md` | 62 | 全文 | 05、12、13、15（缺口 1） | **保留**：`:19,35,47` 的「逐帧移除」缺口与 `:9-20,39-56` 的一次性运行数字只在源 | 缺口 1 现已闭合（`ImportAssets.vue:242-247,413-419`；`AssetsLibrary.test.ts:835-859`），但本轮无 pnpm 运行证据；运行数字不可复现 |
| `assets/http-behavior.md` | 75（表 61 行） | 全文，逐行机器比对 | 06、12、33、45（60 条断言） | **保留为证据附件**，迁入 `2026-12-01_路由断言与测试映射表/evidence/`（重建 86 行时作为对照基线）；不整体删除 | 60 条「断言句 + 具名节点」三元组无等价页（`contracts.md` 是语义、`testing.md` 是文件级入口、观察器只证明「到过成功状态」） |

### 2.2 `archive/2026-12-05-03-library-integration/`（现存 13 文 / 567 行；2 文已在第四阶段删除）

| 源文件 | 行数 | 通读 | 承载场景 | 处置 | 依据 |
| --- | --- | --- | --- | --- | --- |
| `PRD.md` | 40 | 全文 | R1–R6 需求、16、20–27、36–39、43–48 | 需求已由 `docs/domains/{assets,equipment}.md`、`docs/architecture/ownership.md:30`、`docs/product/场景/素材设备预设与项目.md` 承载；本文件按场景拆分后删除 | 逐条比对见 §4；`docs` 对本目录 0 入链 |
| `DEV.md` | 132 | 全文 | 25、47–53（R6 分层）、缺口与待评估 | 分层结论已落地到实现（`mcp/src/astrophoto_mcp/{protocol,api,operations,tools,runtime}`）；未决项（注解语义、第二基线）拆为 SC-52/53 后删除 | `mcp/tests` 384 passed；`docs/architecture/ownership.md:30` 已写四层职责 |
| `TEST.md` | 55 | 全文 | 57、58（界面/真实 MCP 验收）、56 | 保留「未验收边界」原句到 SC-57/58/59 的 evidence，其余删除 | 全部清单场景原文记「未执行」，真实 Pi 仅一次导入 |
| `docs/assets-projects.md` | 31 | 全文 | 16、36–43、36/37 负需求 | 规则已并入 `docs/domains/assets.md:9-45`；负需求三条**未落入 docs**（见 §5 CON-1）→ 先补 docs 再删 | `grep 仅使用文件名|不检查|预览窗口` 在 `docs/` 零命中 |
| `docs/calibration.md` | 28 | 全文 | 28–35 | 并入 `docs/domains/assets.md:33-53`（含可绑定矩阵与 ±1°C）；SC-31/35 例外 | `docs/domains/assets.md:41-49` 已有矩阵表 |
| `docs/equipment-presets.md` | 20 | 全文 | 16、18、19、20–27 | 并入 `docs/domains/equipment.md:13-27`；「视频暂不参与」「主帧可单独选相机」两条未入 docs（CON-2） | `docs/domains/equipment.md:23-27` 只覆盖预设匹配/收录/删除 |
| `docs/frontend-design.md` | 23 | 全文 | 57、58、59 | 界面方案已由前端 lane 承接（`report-04-closeout-docs-frontend`）→ 移交，删除 | 本轮不重复登记设计条目 |
| `docs/inventory-equipment-presets.md` | 28 | 全文 | 16、20（现状盘点） | 一次性盘点，结论已被实现取代；残差（数值规范化方法）并入 SC-21 evidence 后删除 | 现 `camera_presets` 表与 `presets.py` 已存在 |
| `docs/inventory-fits-import.md` | 31 | 全文 | 36、54（撤销） | 撤销决定证据保留在 SC-54（abandoned）evidence；其余删除 | 文件首段已自标「历史盘点…不再是开发或验证任务」 |
| `docs/inventory-library-calibration-projects.md` | 42 | 全文 | 35、40–46 | 现状盘点已被实现取代；SC-35 未验证项保留 | 矩阵「已有」入口与现行代码一致 |
| `docs/mcp-integration.md` | 13 | 全文 | 47、48 | 已由 `docs/integrations/mcp.md` 与 `docs/api/mcp/contracts.md` 承接 → 删除 | `docs/integrations/mcp.md:21`（77=73+4） |
| `docs/seven-step-inventory.md` | 51 | 全文 | 35、52（待评估） | 规划性文字，无独立场景；残差并入 SC-52/53 后删除 | 同上 |
| `docs/staged-recommendation.md` | 73 | 全文 | 同上 | 同上（七步方向已全部落地或转候选） | 与实现逐条比对一致 |
| ~~`docs/three-tier-design.md`~~ | — | 已删 | 47 | 第四阶段已删除，三端职责由 `docs/architecture/ownership.md:22` 承接 | `git status` 记 `D` |

### 2.3 `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md`（139 行）

| 项 | 结论 |
| --- | --- |
| 通读 | 全文 |
| 承载 | 01、04、05、06、07、08、09、10、11、12、13、14 的归档口径与 2026-12-06 静态复核 |
| 处置 | **保留并需更新**：①`当前状态`/`未完成事项 1` 需补「覆盖门禁当前 78/86 exit=1」；②`验收场景 S2` 的「60/61 仍存在、2 节点改名、26 条未覆盖」应补本轮的 60 行逐行结论（53 同名 + 7 改名需重写、6 行断言漂移）；③`方案与决策 #8` 现写「已固化并扩大范围」，与实跑不符 |
| 依据 | 本轮实跑 §6；`tests/library_http_report.py:74-81` |

## 3. 逐附件处置

| 附件 | 类型/大小 | 内容摘要 | 所属场景 | 去向 | 依据 |
| --- | --- | --- | --- | --- | --- |
| `assets/http-behavior.md` | Markdown 表，75 行 / 61 行数据 | 61 条「方法与路径 → pytest 节点 → 业务断言 → 实机观测」+ 复跑命令 | 06（主）、12/33/45（附） | **复制**到 `2026-12-01_路由断言与测试映射表/evidence/http-behavior.md`，原位置随源目录删除 | 60 条仍有效、1 条退役；断言句是唯一载体 |
| `2026-12-05-03` 无附件 | — | 13 篇全为 Markdown | — | — | `find -type f` 仅 `.md` |
| 已删除的 2 篇 | Markdown | `three-tier-design.md`、`full-implementation-plan.md` | 47 | 不再迁移（第四阶段已判承接完整） | `git status` 记 `D` |
| 缺失证据 | — | `TEST.md:56` 的 `.artifact/pi-astrophoto-smoke/2026…-300d6188…/`、`.artifact/pi-test-data/library-546109d0…/data`、`benchmark/checks/pi_astrophoto.py` | 56、57 | **不迁移**，如实记「缺失」：`.artifact/` 现存 4 个无关文本文件；`benchmark/` 只有 `README.md`；脚本从未被跟踪（`git ls-files benchmark` 只有 README） | `ls`/`find` 实测 |

## 4. 用户决定核对

| # | 决定 | 来源 | 命令/代码现状 | 结论 |
| --- | --- | --- | --- | --- |
| 1 | 预设采用独立数据库表 | `DEV.md:44`、`phase-04-decisions` 相关段 | `astrophoto/database/equipment_models.py` `camera_presets`；`presets.py:18-48` | 一致（SC-20） |
| 2 | 未知只等于未知；其余字段一致且温差 ≤1°C 视为同一预设 | `docs/equipment-presets.md:8` | `presets.py:35-41`（`None`/`None` 相等，`abs()<=1`） | 一致（SC-21），测试通过 |
| 3 | 只有系统默认 Binning 1×1 且未明确确认时不自动收录 | `DEV.md:66` | `presets.py:32-33` + `planning.py:33`（`binning_confirmed`） | 一致（SC-22），测试通过 |
| 4 | 主帧/图像结果无组合时可单独选相机；有组合时用组合相机；视频不参与 | `DEV.md:70-72` | `planning.py:38-48`；`catalog_models.py:65-68` 视频无 `CaptureParameters`；`batch.py:191-192` | 实现一致（SC-26/27）；**docs 未承载后两条**（§5 CON-2） |
| 5 | 删除相机一并删除预设；素材参数与历史快照保留 | `docs/equipment-presets.md:14` | 外键级联 + `service.py:51-61` | 一致（SC-24），测试通过 |
| 6 | 撤销导入时读取/写入 FITS 元数据，改为仅按文件名辅助 | `DEV.md:68` | 导入链无头解析；`grep hashlib` 0 命中 | 一致（SC-36）；**docs 未承载**（§5 CON-1） |
| 7 | 撤销重复文件内容检查与提示；路径冲突与安全校验保留 | `DEV.md:60` | 无内容哈希；`test_copy_preview_snapshot_and_independent_identity` 导入两个同内容文件得两个 ID | 一致（SC-37）；**docs 未承载**（§5 CON-1） |
| 8 | 校准温度 ±1°C 参与比较，缺值未知，差异不阻止绑定 | `phase-04-decisions.md` 第 7 项 | `rules.py:120`；`docs/domains/assets.md:33` | 一致（SC-30）；但归档三元组第 2 行仍写「温度不参与比较」→ 需重写 |
| 9 | 同一素材可在同项目多个文件夹，同文件夹不重复 | `phase-04-decisions.md` 第 2 项 | `docs/domains/assets.md:72-75`；`test_references_are_unique_per_folder…` | 一致（SC-44） |
| 10 | 独立校准主帧可加入项目 | `phase-04-decisions.md` 第 1 项 | `docs/domains/assets.md:70`（可作 `image_result` 资源引用加入项目） | 一致（并入 SC-44 证据） |
| 11 | 删除项目保留素材与文件 | `phase-04-decisions.md` 第 9 项 | `projects/service.py:161` | 一致（SC-46） |
| 12 | 业务实现优先在 `astrophoto`，MCP tools 只做轻量适配 | `docs/three-tier-design.md`（已删）、`docs/architecture/ownership.md:30` | `mcp/.../tools/` 只声明；`operations/api/protocol` 分层 | 一致（SC-47/49） |
| 13 | 不维护第二份契约基线，优先扩展现有 `inventory.json` | `DEV.md:74`、`PRD.md` 决策段 | `tests/packaging/test_api_inventory.py` 冻结 description/title | 一致（SC-50/53，SC-53 仍留「是否需要」的待评估记录） |
| 14 | 逐个工具保持现有 WRITE/DELETE 注解实际值，不顺手统一 | `DEV.md:78` | 现状未统一 | 一致；语义核查未做 → SC-52 |

## 5. 冲突与未决

**文档与代码/需求冲突**

- CON-1（P1，docs 缺负需求）：`docs/` 完全没有承载「导入辅助仅按文件名、不读/写 FITS 元数据」「导入不做内容重复检查与提示」「素材库不新增预览窗口」三条已确认/已撤销规则。`grep -rn "不读取|不检查|文件名辅助|预览窗口" docs/` **零命中**。建议补入 `docs/domains/assets.md` 的「导入和文件所有权」段（三句即可）。
- CON-2（P1，docs 缺预设入口规则）：「视频不新增拍摄参数、不参与预设」「主帧与图像结果无组合时可单独选相机用预设；有组合时用组合相机」不在 `docs/domains/equipment.md:23-27`，只在被删源与代码里。建议补入同段。
- CON-3（P2，docs 缺单位表）：设备技术字段单位（µm/mm/nm）只体现在代码字段名与前端标签（`sidebar.json:575-610`），`docs/domains/equipment.md` 只写「类型适用的技术参数」，缺一份字段—单位—适用类型的表。
- CON-4（P1，门禁与报告不符）：`report-02-a11`§3.2 与 completed 日志 `方案与决策 #8` 把观察器记为「已固化并扩大范围」，实跑为 78/86、exit=1。属**当前版本失败**，不是历史结论，必须按 SC-05 建活动 Feature，并在 completed 日志更正。
- CON-5（P2，三元组第 2 行）：`assets/http-behavior.md` 第 2 行断言「温度不参与比较」与现行 `rules.py:120`、`docs/domains/assets.md:33`、用户决定 #8 相反。
- CON-6（P2，三元组 2 行）：两行 `DELETE /equipment/{id}`、`DELETE /optical-trains/{id}` 断言未写「须先取影响令牌」。

**历史记录与现行需求冲突**

- CON-7：`TEST.md:18,53` 记「全仓 Skill 参考 49 处缺失」；`components.md` 已闭合，但同类残余仍在（`host-ui.md`、`host-interactions.md` 指向被 `.gitignore:103` 忽略的 `reference/ComfyUI_frontend`）。属标准化/前端 lane，本 lane 只登记，不处置。
- CON-8：`DEV.md:34` 的 Reference/Copy 二分是 2026-12-04 被删除能力的**最后文字记录**，且删除无决定记录。`docs/product/requirements.md:53` 与 `docs/product/assets/overview.md` 已明确「不支持引用导入」（与用户放弃「仅登记」一致），所以二分本身不应复活；但「原件移动后重定位」（SC-07 的 `relocate`）退役同样无决定记录，属**未决**。

**需用户/主 Agent 选择**

1. SC-05 的 8 条缺失覆盖：补 HTTP 集成用例（推荐，属测试补齐），还是缩小 `LIBRARY_GROUPS` 口径？（本阶段禁改业务实现，测试补齐也应作为独立 Feature 排期）
2. SC-06：是否重建 86 行「断言 + 节点」对照表？（本轮已产出逐行状态，可作为重建底稿）
3. SC-07：`relocate` 是否仍属产品需求（原件被外部移动后修复引用）？
4. SC-31/52/53：尺寸通道可靠来源、注解语义核查、契约基线形态，均无用户决定。

## 6. 本次实际运行的命令与测试

| # | 命令 | 结果 | 覆盖断言 |
| --- | --- | --- | --- |
| 1 | `uv run pytest -q tests/integration/test_library_http_contracts.py tests/integration/test_train_flat.py tests/integration/test_equipment_api.py` | **20 passed / 6.74s** | 设备 PATCH 省略/null、删除令牌+204、导入取消/重试/路径、项目树、代理入口、设备字段错误、组合 flat |
| 2 | `uv run pytest -q tests/integration/test_direct_import.py tests/integration/test_unified_asset_removal.py` | **80 passed / 34.40s** | 直传清单/上传/取消/发布回执、删除影响与受管文件、部分删除回执 |
| 3 | `uv run pytest -q tests/integration/test_photography_library.py::<8 个归档节点>` | **8 passed / 6.11s** | 类型化导入+校准+项目树、重试剩余项、Copy 预览快照、图像结果角色、项目并发、主帧项目引用原子性、移除子帧、主帧改用途 |
| 4 | `uv run pytest -q tests/integration -m "not host" -p tests.library_http_report --library-http-report <临时目录>/report2.json` | **314 passed / 1 skipped / 1 deselected，覆盖率 78/86，exit=1** | 观察器按声明核对 86 条；缺 8 条（§0 第 1 条） |
| 5 | `uv run pytest -q tests/integration/test_status_api.py -p tests.library_http_report …`（机制探针） | **3 passed，覆盖率 0/86，exit=1** | 证明「缺覆盖即失败」的机制自身有效，第 4 条失败不是插件未加载 |
| 6 | `uv run pytest -q -c mcp/pyproject.toml mcp/tests` | **384 passed / 12.04s** | MCP 工具契约、确认状态机、分页、任务来源、目标绑定 |
| 7 | `uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_library_architecture.py tests/packaging/test_document_navigation.py` | **15 passed / 4.01s** | 清单/快照一致、四条架构门禁、文档导航与锚点 |
| 8 | `uv run pytest -q tests/backend/test_camera_presets.py tests/backend/test_catalog_preset_collection.py tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_calibration_batch_names.py` | **16 passed / 2.42s** | 预设生命周期/1°C/默认 binning/显式相机、校准矩阵/替换/批量部分失败/Bias 警告 |
| 9 | `uv run pytest -q tests/backend/test_projects.py tests/backend/test_equipment.py tests/backend/test_catalog_query_contract.py` | **37 passed / 2.30s** | 项目引用唯一与回滚、设备域、查询契约 |

**合计**：536 passed（去重前各次合计）+ 全量 integration 314 passed；无测试失败，唯一非零退出为第 4 条的覆盖门禁。
**未运行**：`ruff`、`pnpm`（typecheck/lint/test/check:build）、真实 ComfyUI 宿主、MCP 客户端联调、Siril、`tests/packaging` 全量（仅跑 3 个文件；`fits.emptyFolder` 既有失败未复核）。
**写入**：仅本报告；观察器 JSON 写到 `%TEMP%/l12/`（仓库外），未在仓库内产生新文件。

## 7. 未覆盖与风险

1. **60 条断言的语义等价性只做了定向核对**（约 14 行精读：`test_library_http_contracts` 的 4 个用例、`test_photography_library` 的 3 个、`equipment_api` 1 个）。其余 46 行只核对了「路由存在 + 节点存在 + 用例通过」，没有逐句验证断言文字是否仍描述当前行为；CON-5/CON-6 已证明这类漂移真实存在，重建 86 行时须逐句重写。
2. **真实宿主、真实 MCP、Pi 与前端界面全部未验收**（SC-13/15/56/57/58/59）。历史记录里的 106 次请求、336/272/518/379 等数字不可复现，已按历史证据保留。
3. **Pi 联调脚本与运行记录已从仓库消失**（`benchmark/checks/pi_astrophoto.py` 从未被跟踪，`.artifact/pi-astrophoto-smoke/**` 不存在）。SC-56 的「一次通过」无法再核对，新建 Feature 时应记缺失。
4. **覆盖门禁失败的修法未定**：8 条中 `/catalog/calibration-candidates`、`/library/batch-apply-preset`、两处 `by-name/archive` 只有 MCP 侧用例，`presets` 系列只有域内用例；补 HTTP 用例会触碰 `tests/`，与本阶段「不改测试使通过」的禁令相容（属新增覆盖而非改断言），但需主 Agent 授权排期。
5. **`ARCHIVE` 归零前置**：本 lane 两个源目录对 `docs`/`AGENTS.md`/`.agents/skills` 的入链实测为 **0**（第四阶段 D18 行锚改写结果），因此无链接阻碍；阻碍只剩 §2 列出的「唯一文字记录」（`DEV.md:32,34`、`TEST.md` 一次性证据、`http-behavior.md` 60 条三元组）与 §5 的三条 docs 承接缺口。
6. **未做 git 写操作**；`2026-12-05-03` 的 2 篇删除与 completed 日志均为未跟踪/未提交状态，提交时须一并纳入（与第四阶段结论一致）。

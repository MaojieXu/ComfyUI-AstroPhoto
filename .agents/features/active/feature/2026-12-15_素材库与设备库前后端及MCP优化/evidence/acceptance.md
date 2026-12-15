# 素材与设备 · 实施与回归记录

2026-12-15，开发起点 `8844a377d4bc59fabdd65553cfdeb03f06aab1c2`。同一工作树并行实施 Workflow，测试数字描述运行时整棵树。以[需求](../log.md)、[业务计划](../plan-01-business.md)、[测试计划](../plan-02-tests.md)区分改动归属。未向真实素材库写入。

## 实施差异

- 并行工作在本轮期间提交为 `87614e9c`，未提交本 Feature。原计划 59 个工具的基线受并行开发影响。生成前已有 67 个分类工具，设备增加 2 个，现有 69 个分类工具、4 个入口。公开 HTTP 共 131 条，设备 14、分类 29。打包门禁在 09 的历史数字后独立核对两批增量。
- 组合使用情况取当前引用。已有引用改核心成员另存时，保留原名供核对，用户必须填入不同名称才允许创建。修改或取消不会迁移历史素材。版本字段为 `expected_version`。
- 设备单独发 `astrophoto.equipment_changed`，共享页面的存储就绪和事件合并逻辑。素材筛选和图像节点无需因设备备注修改重新加载。
- `edits.prepare` 负责计算最终状态和双向关系，提交时由写事务重新计算。确认令牌包括目标及变更、已解析设备快照、变更前的关联和选中主帧版本。编辑提交的解绑集中到 `writes.detach_confirmed`。已有替换绑定接口保持独立。
- 校准选择抽为 `CalibrationPicker.vue`，复用于导入和纠正设备时选择替换主帧。快速新增仅在导入表单中显示。复用现有设备编辑器，不在详情页嵌套表单。MCP 影响明细按每类 50 项翻页，HTTP 确认窗口接收完整影响。
- 测试复用已有隔离数据库上传、HTTP 和 FastMCP 工厂，新增用例按职责并入既有界面用例和两个 Python 测试文件，未增加依赖或新的共享夹具目录。文件名见日志。

## 自动化证据

结果目录为仓库根下 `.artifact/library-equipment/`。测试替身和真实浏览器中的组件测试均不代替用户在 8188 的验收。

| 场景 | 自动化证据及实际检查 |
| --- | --- |
| S1 | `test_equipment_api.py` 和 `test_equipment_event_only_for_actual_committed_edits` 检查同型号、唯一名称、失败无通知、无变化不推进版本 |
| S2 | `test_calibration_ownership.py` 覆盖用途必填、不完整组合、视频和图像结果无需设备 |
| S3 | `test_photography_library.py`、`test_import_direct.py`、`DirectImportRecovery.test.ts` 覆盖部分失败、恢复、断线后不重复提交 |
| S4 | `test_import_candidates_http_filters_by_camera_and_pages_before_binding` 和 `test_candidates_follow_historical_identity_and_allow_rebinding` 核对候选、替换、解绑 |
| S5 | `test_removed_optical_devices_preserve_master_history_and_compare` 及设备 CRUD 检查删除后快照、名称占用、在途导入拒绝 |
| S6 | `test_edit_and_remove_collection_preserves_files_and_project_protection`、项目引用测试覆盖引用保护及原件保留 |
| S7 | 下方隔离分页测量、`test_train_flat_http`、前端分页用例核对顺序、游标、重复项和筛选 |
| S8 | `test_move_collection_requires_exact_effect` 改相机名称与规格后核对原拍摄快照、组 ID，保留增益 0 |
| S9 | 同上按两种目标组合验证保留 2 或 0 条。另测变更参数、重放旧确认、取消、解除后异常的回滚和同笔更换 Flat |
| S10 | `test_shared_master_reverse_lookup_and_changed_edges` 共用 Bias 的两个组、预检后少一条边、重新确认后不顶替已有 Dark |
| S11 | `test_capture_identity_matrix` 24 个组合，`test_device_mismatch_cannot_bypass_candidates` 覆盖 ID、名称、批量与导入 |
| S12 | `test_library_edits.py` 经 FastMCP 同时导入主帧关系与项目。注入两种关联同时失败，确认一张素材仍在且原件未改 |
| S13 | `test_flat_and_dark_to_light_and_parameters_are_advisory` 与历史滤镜用例覆盖不同曝光、温度、增益、ISO、读出模式等不强制拒绝 |
| S14 | `AssetsLibrary.test.ts` 的 file-first 场景从无设备的 280px 侧栏逐层创建相机和组合，检查原文件及预检请求。提交和恢复由直传用例另测 |
| S15 | `test_used_train_and_pending_import` 和 `Library.test.ts` 验证有引用时拒绝原位改、界面仅 POST、未使用时原 ID 更新和发布前复核 |

## 回归过程

1. 首轮 pytest 1849 通过、30 失败、59 跳过。存在旧 405 断言、无相机夹具、隐式解绑、清单和并行 Workflow 断言。SQL 写入门禁发现服务层直接操作会话，已移入写入模块。修复后独立运行打包、设备及素材 MCP 相关用例共 250 通过。
2. 前端首轮 475 通过、2 失败。补齐预检模拟，保留删除断言并增加编辑入口。新增测试查出缺省规格被作为 null 提交，已改为只提交变化字段。整套运行又查出候选查询失败时选中名称消失，现仅在身份或用途切换时清旧选项。最终 `pnpm -C src/frontend test` 62 文件、485 通过。新增 409 重载确认与取消后再次运行，62 文件、486 通过，构建成功，见 finalui.log。
3. 使用 HTTP 观察器的非宿主集成测试 518 通过、1 跳过、1 排除。http.json 的 71 条目标各有独立成功请求，缺项为空。后续新增的双失败注入用例计入全量。新增两个测试文件单跑合计 34 通过。
4. Ruff、vue-tsc、ESLint、check:build、check:design、check:proxy 通过。接口参考页成功生成。审查前默认全量 1922 通过、59 跳过，见 full.xml。复审后针对当前 `87614e9c` 工作树，指定 D 盘为第二卷和备份测试卷后运行 `uv run --frozen pytest -q -rs --tb=short --junitxml=.artifact/library-equipment/final.xml`。1987 项中 1931 通过、56 跳过、0 失败、0 错误，退出码 0，耗时 256.07 秒。跳过包括真实宿主 1 项及可选 Siril 55 项。前述补跑结果单独列出，不累计为全量通过。

## 独立审查和复核

初审 P0 为 0，以下三项由用户确认全部修复。初审及复核均为只读静态审查，执行测试由主 Agent 完成。45 个定向用例通过，见 review.log。原审查者逐项复核并确认关闭。前端沿用宿主 Button、Input、Textarea 和项目 ComfySingleSelect、ComfyMultiSelect、confirmAction。复用 ap-asset-field、ap-equipment-form 等作用域类，字段标签关联控件 ID，图标按钮提供可访问名。沿用宿主视觉基线中的控件档位和窄栏单列规则。组件测试验证 245px、280px 下的部分选择与输入路径。

| 分级 | 触发和影响 | 修正及回归 |
| --- | --- | --- |
| P1 | 共享主帧跨页后绑定变化，确认可能覆盖没展示的组 | 移除偏移量。首次 `library_update` 预检后仅传 `name` 和 `continue_with`。保存原补丁、目标和影响令牌，变化时拒绝续查，末页才给确认。覆盖 51 组、插入、失效、越界、续页句柄误作确认 |
| P1 | 复制期间同 ID 主帧用途或设备变化，可能绑定错误主帧 | 两类导入均冻结每个 ID 对应用途与设备身份，发布时重新比对。不一致保留文件并报告绑定失败。覆盖 Dark 改 Bias、相机变更及仅改增益 |
| P2 | 旧组用途写函数单独调用可跳过确认 | 合入 `update_resource`，验证缺确认不写入并保留绑定 |

[可选 CLI 异常记录](siril-cli.md)列出补跑 59 项的 44 项通过和 15 项 Siril 失败，未修改 Siril。

## 分页实测

Windows 本机临时 SQLite，aiohttp 测试宿主和进程内 FastMCP。26 台相机、25 个 Dark 和一组 Light，按名称检索排序，每页 10 条，连续三次遍历，各 3 请求。每次断言名称集合及顺序严格相符。下表为三页合计耗时的中位数，单位毫秒。原始每页耗时和 JSON 字节数保留在 timing.json。未计真实侧栏布局和绘制时间，未设置性能门槛。

| 检索 | HTTP | MCP |
| --- | ---: | ---: |
| 设备 | 10.99 | 20.81 |
| 素材 | 49.71 | 54.12 |
| 校准候选 | 33.53 | 39.14 |

## 真实宿主与限制

- 8188 的隔离开发库为 `.artifact/dev-home/.astrophoto`。真实 8765 MCP 分类发现设备 12 项、素材 16 项，核对新增更新工具与导入、改绑参数。只读查询 sequence 返回 no_match，未修改用户库。
- 独立启用 `COMFYUI_TEST_URL`，只读宿主状态及 FileSource 注册检查 1 项通过。自动审批拒绝停止并重启 8188，返回 `blocked by policy`。进程 37928 在末轮后端修复前启动，在线结果仅证明当时版本。
- 真实界面由用户操作，按测试计划 T5.2 逐项核对。尚未确认深浅主题、窄栏及完整键盘路径。真实导入、改绑、另存及删除未在用户库执行。当前证据不代表人工验收通过。

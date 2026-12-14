# Pi 执行进度与问题记录

本文件记录恢复点与问题。Pi 读取当前状态，交付时在聊天中简述改动。Codex 在验收时维护审查结论。见[单步实施指南](guide_prompt-implementation.md)。

## 当前恢复点

| 字段 | 内容 |
| --- | --- |
| 仓库、分支、BASE | `C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0/custom_nodes/ComfyUI_AstroPhoto`，`main`，BASE=`49e3b5ba0636a78212bd52b34e523dcb8cc3ac1c` |
| 最后核实的提交 | Step 09 本记录所在提交 |
| 当前 Step 与阶段 | 09 · 实施、回归和独立复核完成，已提交 |
| 已完成及证据 | [总报告](implementation-report.md) · [Step 09](evidence/implementation/step-09.md) |
| 待处理编号 | I-014、I-018、I-019、I-020 |
| 结果位置 | `.artifact/mcp-integration/09/codex/closure/` |
| 下一项具体操作 | 待用户决定后续归档。Siril 留待流程重设计 |
| 禁止重复的操作 | 重连前先核对现有进程、任务凭据、写入结果、暂存区和提交记录 |

## 步骤进度

使用“未开始、实现中、验证中、审查中、修正中、待提交、已提交、暂时阻塞”。有待人工验收的步骤在最后一列保留编号，不能据此宣称实机通过。报告路径为本目录下的 `evidence/implementation/step-NN.md`。

| Step | 状态 | BEFORE | 测试和证据位置 | 独立审查与复核 | 提交或定位方式 | 问题编号 |
| --- | --- | --- | --- | --- | --- | --- |
| [00](step-00.md) | 已提交 | `49e3b5ba` | `.artifact/mcp-integration/00/`、`evidence/step-00-baseline.md` | 2 轮（f57b0152、a5f2867b），结论 OK with notes | `26a3524` | I-001–I-008 |
| [01](step-01.md) | 已提交 | `26a3524` | `.artifact/mcp-integration/01/`、`evidence/implementation/step-01.md` | 3 轮（effe4f8d、0d682b79、6435da89），结论 OK with notes，P1/P2 已处置 | `f932989` | I-004、I-009、I-010、I-011、I-012 |
| [02](step-02.md) | 已提交 | `f932989` | `.artifact/mcp-integration/02/`、`evidence/implementation/step-02.md` | 2 轮（88e8715d、3fbeb191），第 2 轮 BLOCK 的 P1 已修并补测 | `1ca1636` | I-013 |
| [03](step-03.md) | 已提交 | `76060a71` | `.artifact/mcp-integration/03/`、`evidence/implementation/step-03.md` | 1 轮（211e22aa），OK with notes，无 P0/P1，6 条 P2 已处置或记录 | `111d8de7` | I-014、I-015 |
| [04](step-04.md) | 已提交 | `2a3a028e` | `.artifact/mcp-integration/04/`、`evidence/implementation/step-04.md` | 首轮 3 路（e7c6a988 / 8bce0f99 / 049b6986）+ 复核 2 路（9af8d365 / 06ce314f）；2 个 BLOCK 的 P1 已修，复核 OK with notes | `fa47eae5` | I-016、I-017、I-018、I-019 |
| [05](step-05.md) | 已提交 | `5b80ba2d` | [实施](evidence/implementation/step-05.md)、[复核与验收](evidence/implementation/step-05-review.md) | 两路独立审查及复核通过，用户确认前端验收通过 | 本记录所在提交 | I-005 |
| [06](step-06.md) | 已提交 | `c0dccf52` | [复核](evidence/implementation/step-06-review.md) | 自动化通过，真实宿主完整业务链待验 | `99e07734` | 待实机 |
| [07](step-07.md) | 已提交 | `3e7b8250` | [报告](evidence/implementation/step-07.md) | 已复核，在线预览待验 | `cbabb1d1` | 待实机 |
| [08](step-08.md) | 已提交 | `cbabb1d1` | [报告](evidence/implementation/step-08.md) | 独立复核后补测，真实工作流已验 | `4c11ddbc` | 见综合审查 |
| [09](step-09.md) | 已提交 | `4c11ddbc` | [报告](evidence/implementation/step-09.md) | final09 两项 P2 已修正并复核 | 本记录所在提交 | I-020 |

## 问题清单

每项问题一行，编号从 `I-001` 递增。发现即记录，解决后保留原条目。后续步骤复现时沿用原编号并补充证据。重大问题在下方追加详情。不得写入凭据、密钥、用户文件内容或原始日志。

| 编号 | 发现 Step | 优先级 | 观察与影响 | 当前处置 | 状态 | 证据及复查时机 |
| --- | --- | --- | --- | --- | --- | --- |
| I-001 | 00 | P1 | 首轮审查指出：`CategoryDisclosure` transform 使 `Client.list_tools()` 只返回 4 个入口，首版门禁的注册集合恒为 4，`business` 恒为空集，Step 00 空转且 Step 01 起会误报“工具未注册”。基线文档与本文原写的“in-memory `list_tools()` 返回 63”不成立 | 门禁改为经 `list_tool_categories` + `list_category_tools` 取 59 个业务名，`list_tools()` 只取 4 个入口，并分别断言集合相等；实测 59/4/63 均与 `TOOL_STEP` 和 `docs/api/inventory.json` 一致；基线文档与本文同步更正 | 已关闭 | `tests/packaging/test_mcp_service_boundary.py`；`.artifact/mcp-integration/00/handshake.json`；每步扩表时重跑 |
| I-002 | 00 | P1 | 只跑 `tests/integration` 时 HTTP 观察器为 67/68，缺 `GET /fits/assets`，其消费者在 Siril 集成树。按矩阵漏跑会使后续步骤误报路由覆盖下降 | 统一使用矩阵完整命令：同时跑 `tests/integration` 与 `src/astrophoto_software/siril/tests/integration`；本步复测 68/68 | 已关闭 | `evidence/step-00-baseline.md` §3；每步按该命令执行 |
| I-003 | 00 | P2 | 门禁检查器最初假设所有扫描路径都在仓库内（`relative_to`），反例使用 `tmp_path` 时崩溃，导致反例无法证明检查器有效 | 统一用 `display()` 与 `module_imports()` 的容错分支；反例组 8 组通过 | 已关闭 | `tests/packaging/test_mcp_service_boundary.py`；Step 01–08 扩展门禁时重跑 |
| I-004 | 00 | P1 | 门禁的迁移进度由 `MIGRATED_THROUGH` 常量决定；若某步迁移工具后未同步该常量，旧客户端检查会继续扫空集合而看似通过 | 新增已迁移集合与注册集合相等断言 | 已关闭 | [Step 09](evidence/implementation/step-09.md) |
| I-005 | 00 | P2 | MCP 私有 SQLite 索引的许可在两处登记 | 已删除索引实现和两项许可，两个门禁均增加 SQLite 子模块反例 | 已关闭 | [Step 05 复核](evidence/implementation/step-05-review.md) |
| I-006 | 00 | P2 | 基线算术错误：首版把四个分组命令的 1589 passed 当成全量套件结果。全量套件实际为 1584 passed / 59 skipped / 1643 collected（由 `after.txt` 1597 − 13 新门禁反推）；分组合计 1649 是因为 6 个 Siril 集成项被两组重复计入 | 已更正基线文档 §3 与 log 关键变化；后续步骤核对收集数统一用全量口径 1643/1584 | 已关闭 | `evidence/step-00-baseline.md` §3；`collect-before.txt`、`after.txt` |
| I-009 | 01 | P2 | Step 00 提交漏了 `evidence/implementation/step-00.md`（指南要求在提交内）。另：Step 01 首轮重启宿主时直接 `Start-Process`，未设置 `USERPROFILE`，宿主把 `data_home` 解析为用户家目录 `C:\Users\Administrator\.astrophoto`，隔离开发数据根未生效 | Step 00 报告已在本步补记，不追加提交改历史。宿主已停止，改用 `scripts/start_astrophoto_dev_host.ps1` 重启，`data_home` 恢复为 `.artifact/dev-home/.astrophoto`；已验证家目录未创建 `.astrophoto`。后续重启一律走该脚本 | 已关闭 | `.artifact/mcp-integration/01/host-mcp.json`；每步重启前先看脚本头注释 |
| I-010 | 01 | P2 | 开库后实机补验 | 10 个设备工具实测，用户确认新增和删除可见 | 已关闭 | [验收记录](implementation-report.md#实机验收) |
| I-011 | 01 | P2 | `tests/integration/test_photography_library.py` 的 `library_client` 给 `AstroPhotoRuntime` 挂了测试专用 `host_runtime` 属性，生产类没有该属性；审查指出它不属于生产契约 | 由 library_host 提供宿主，已迁移所有旧属性调用方 | 已关闭 | [Step 09](evidence/implementation/step-09.md) |
| I-012 | 01 | P2 | 存储错配误归为运行时授权失败 | 对齐 HTTP 的 check_instance 和 workspace_identity_mismatch，记录 rejected | 已关闭 | test_bound_tools_keep_identity_receipts_and_validation |
| I-013 | 02 | P2 | Step 02 实际 1585 通过、59 跳过。JUnit 标识少 55、新增 36，含改名与参数编号变化，净减 19 | 已复核成员、分页和身份错配，按当前业务行为验收，不追认历史测试完全等价 | 已关闭 | [Step 09](evidence/implementation/step-09.md) |
| I-014 | 03 | P2 | `src/astrophoto/change_log.py:46-47` 的 `preset` 分支随原样迁移带入，`EQUIPMENT_LOG_FIELDS["preset"]` 全仓无生产者，属死代码 | 本步按 step-03 §3.1“原样迁移”保留，不改语义；Step 09 收口时按删除死代码规则处理并复核 `entity["camera_id"]` 假设 | 待处理 | Step 03 审查 `211e22aa` P2-3；Step 09 收口 |
| I-015 | 03 | P2 | 初次交付缺少真实导入与改名验证 | 已在 8188/8765 补验任务排队、完成、素材改名并清理测试数据 | 已关闭 | [复核记录](evidence/implementation/step-03.md#补充复核) |
| I-016 | 04 | P1 | `HostServices._invoke` 在 `commit_started` 为真时把任意异常折成 `WriteUnconfirmed("WRITE_UNCONFIRMED")`，丢弃 `StorageError.code` 与 `details`；素材整组部分删除、提交失败与回执投影失败因此丢失 `catalog_state`/`deleted_files`/`removed_asset_ids`/`remaining_asset_ids`/`cleanup_pending`，MCP 统一报 `DELETION_UNCONFIRMED`，与 HTTP 回执不同 | `_invoke` 保留原码与 details；`operations/library/deletion.py` 对含 `catalog_state`/`remaining_asset_ids` 的详情走 `failure(exc)` 渲染原码。新增三条直连提交点用例 | 已关闭 | Step 04 审查 `8bce0f99` P1、`049b6986` P1；`tests/integration/test_library_direct.py` |
| I-017 | 04 | P2 | 迁移 `test_library_unavailable.py` 时删除 `unreachable`/`invalid-status`/`unknown-library` 三个 HTTP 探测用例，但 `api/status.py` 的 `target_binding` 仍是导入与项目工具的唯一绑定入口，三条 `INSTANCE_UNAVAILABLE` 文案一度全仓无断言 | 在 `test_target_discovery.py` 用仍走 HTTP 的 `library_import` 复测同三条文案 | 已关闭 | Step 04 审查 `8bce0f99` P2-4、`049b6986` P2；`tests/mcp/runtime/host_binding/test_target_discovery.py` |
| I-018 | 04 | P2 | 真实宿主验收产生的测试设备与组合为软删除，名称（如 `Step04 probe camera`）仍在隔离开发库中占用，无法用同名重建 | 已改用带随机后缀的名称，验收数据本身已按确认契约删除；该库为可丢弃开发数据，需要时按开发重建规则清空数据根 | 待人工确认 | `.artifact/mcp-integration/04/live-report.json` |
| I-020 | 09 | P1 | Siril 1.4.5 预览失败，启用 CLI 后 15 个用例失败 | 用户决定在 Siril 流程重设计时处理。撤回临时修正，保留故障及复验范围 | 已延期 | [Step 09](evidence/implementation/step-09.md) |
| I-019 | 04 | P2 | `tests/backend/test_fits_png.py::test_prepare_preview_preserves_processed_fits_and_png[clean]` 在 `tests/nodes tests/backend siril` 分组首次运行中失败一次，单独与随后整组复跑均通过；全量套件未复现 | 记为偶发，与本步改动无关；若再次复现按真实回归处理 | 观察中 | Step 04 分组运行记录；`tests/backend/test_fits_png.py` |
| I-008 | 00 | P2 | 间接调用可能绕过门禁 | 实际工具上下文拦截 HTTPX 异步和 aiohttp 请求，附两项嵌套调用反例 | 已关闭 | [Step 09](evidence/implementation/step-09.md) |
| I-007 | 00 | P1 | 本 Feature 的 `log.md`、`decision-list.md`、`plan-01`、`proposal-02`、`step-07`、`step-08` 含指向并行未入库 Feature 目录的相对链接；本地因文件存在而通过导航测试，干净检出后会断链 | 6 个文件的 12 处跨 Feature 链接改为纯文字路径（`` `../…/log.md` ``），不依赖未入库目录；对应 Feature 入库后可恢复链接 | 已关闭 | `tests/packaging/test_document_navigation.py`；本步提交的干净检出 |

状态可选“处理中、已修复待复核、已关闭、待人工验证、待用户决策、暂时阻塞”。未处理项不因上下文切换、完成提交或跨步而消失。

## Step 00–02 独立复核

- CR-01 删除预检核对名称、目标 ID、引用与令牌。回查只认原始 ID。CR-02 数据库事务进入提交阶段后无法交付可靠回执时保留未确认，不自动重发。
- CR-03 技术字段改用严格共享模型。CR-04 恢复分页、组合约束。CR-05 区分未确认、存储错配与运行时授权失败。
- CR-06 详见 I-008。CR-07 更正恢复记录，以当前 Git 为准。历史 Step 02 最后一轮 BLOCK 后缺少当时的独立复核凭据，本轮复核独立记录，不回填历史结论。
- 复核者 cr_review 要求删除后核对回查 ID、HTTP 测试使用平铺字段。两处已修，复核通过。设备定向、MCP 设备和门禁合计 50 项通过。开发宿主 8188 已重启，8765 发现 10 个设备工具及更新后的数值约束，未开库时读取按预期拒绝。随后完成开库验证，见 I-010。

## 问题详情模板

按需复制以下条目，保留实际时间线。简单问题可只填表。

- 编号、发现时间、Step、来源、审查轮次与关联问题
- 失败操作、预期与实测、文件及行号、复现命令、退出码、脱敏证据位置
- 影响的业务、依赖步骤、是否影响安全、数据、授权或验收
- 已尝试的处理、失败原因、采用的保守方案及选择理由
- 下一项可执行动作、复测条件、最终修复、独立复核结论及提交定位
- 如需用户决定，列明选项、建议、代价和不决定的影响

## 收尾核对

Step 09 提交前逐项重查，能解决的当场解决。按编号列出剩余待决事项、待补实机验证、真正阻塞及各自影响，写入总报告的索引。没有剩余项时明确写“无”。报告中的已完成数、待验收数和未完成数必须能与 Git 及上表逐项核对。

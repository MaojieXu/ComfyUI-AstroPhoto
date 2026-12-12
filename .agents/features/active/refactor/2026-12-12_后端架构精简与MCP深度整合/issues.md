# Pi 执行进度与问题记录

本文件是 [无人值守实施指南](guide_prompt-implementation.md#无人值守执行)的唯一问题清单。由 Pi 主 Agent 更新，独立审查者只读。每次启动、恢复上下文、切换 Step、提交前和最终交付前都要重读。初始状态仅表示交接准备完成。

## 当前恢复点

| 字段 | 内容 |
| --- | --- |
| 仓库、分支、BASE | `C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0/custom_nodes/ComfyUI_AstroPhoto`，`main`，BASE=`49e3b5ba0636a78212bd52b34e523dcb8cc3ac1c` |
| 最后核实的提交 | `1ca1636e4e11682c57679b9b2b3c1e06748e8058`（Step 02） |
| 当前 Step 与阶段 | 03 · 未开始（00–02 已提交） |
| 已完成及证据 | Step 00（`26a3524`）、01（`f932989`）、02（`1ca1636`）已提交；证据见 `.artifact/mcp-integration/00..02/` 与 `evidence/implementation/step-0{0,1,2}.md` |
| 待处理编号 | I-004、I-005、I-008 |
| 正在运行的命令、工作目录与结果位置 | 无；最新结果在 `.artifact/mcp-integration/02/` |
| 下一项具体操作 | 读取 `step-03.md`，按 Step 00–02 的闭环模式实施存储/持久任务/诊断收拢（公共能力步），先记录 BEFORE=`1ca1636` |
| 禁止重复的操作 | 重连前先核对现有进程、任务凭据、写入结果、暂存区和提交记录 |

## 步骤进度

使用“未开始、实现中、验证中、审查中、修正中、待提交、已提交、暂时阻塞”。有待人工验收的步骤在最后一列保留编号，不能据此宣称实机通过。报告路径为本目录下的 `evidence/implementation/step-NN.md`。

| Step | 状态 | BEFORE | 测试和证据位置 | 独立审查与复核 | 提交或定位方式 | 问题编号 |
| --- | --- | --- | --- | --- | --- | --- |
| [00](step-00.md) | 已提交 | `49e3b5ba` | `.artifact/mcp-integration/00/`、`evidence/step-00-baseline.md` | 2 轮（f57b0152、a5f2867b），结论 OK with notes | `26a3524` | I-001–I-008 |
| [01](step-01.md) | 待提交 | `26a3524` | `.artifact/mcp-integration/01/`、`evidence/implementation/step-01.md` | 3 轮（effe4f8d、0d682b79、6435da89），结论 OK with notes，P1/P2 已处置 | `f932989` | I-004、I-009、I-010、I-011、I-012 |
| [02](step-02.md) | 已提交 | `f932989` | `.artifact/mcp-integration/02/`、`evidence/implementation/step-02.md` | 2 轮（88e8715d、3fbeb191），第 2 轮 BLOCK 的 P1 已修并补测 | `1ca1636` | I-013 |
| [03](step-03.md) | 未开始 | — | — | — | — | — |
| [04](step-04.md) | 未开始 | — | — | — | — | — |
| [05](step-05.md) | 未开始 | — | — | — | — | — |
| [06](step-06.md) | 未开始 | — | — | — | — | — |
| [07](step-07.md) | 未开始 | — | — | — | — | — |
| [08](step-08.md) | 未开始 | — | — | — | — | — |
| [09](step-09.md) | 未开始 | — | — | — | — | — |

## 问题清单

每项问题一行，编号从 `I-001` 递增。发现即记录，解决后保留原条目。后续步骤复现时沿用原编号并补充证据。重大问题在下方追加详情。不得写入凭据、密钥、用户文件内容或原始日志。

| 编号 | 发现 Step | 优先级 | 观察与影响 | 当前处置 | 状态 | 证据及复查时机 |
| --- | --- | --- | --- | --- | --- | --- |
| I-001 | 00 | P1 | 首轮审查指出：`CategoryDisclosure` transform 使 `Client.list_tools()` 只返回 4 个入口，首版门禁的注册集合恒为 4，`business` 恒为空集，Step 00 空转且 Step 01 起会误报“工具未注册”。基线文档与本文原写的“in-memory `list_tools()` 返回 63”不成立 | 门禁改为经 `list_tool_categories` + `list_category_tools` 取 59 个业务名，`list_tools()` 只取 4 个入口，并分别断言集合相等；实测 59/4/63 均与 `TOOL_STEP` 和 `docs/api/inventory.json` 一致；基线文档与本文同步更正 | 已关闭 | `tests/packaging/test_mcp_service_boundary.py`；`.artifact/mcp-integration/00/handshake.json`；每步扩表时重跑 |
| I-002 | 00 | P1 | 只跑 `tests/integration` 时 HTTP 观察器为 67/68，缺 `GET /fits/assets`，其消费者在 Siril 集成树。按矩阵漏跑会使后续步骤误报路由覆盖下降 | 统一使用矩阵完整命令：同时跑 `tests/integration` 与 `src/astrophoto_software/siril/tests/integration`；本步复测 68/68 | 已关闭 | `evidence/step-00-baseline.md` §3；每步按该命令执行 |
| I-003 | 00 | P2 | 门禁检查器最初假设所有扫描路径都在仓库内（`relative_to`），反例使用 `tmp_path` 时崩溃，导致反例无法证明检查器有效 | 统一用 `display()` 与 `module_imports()` 的容错分支；反例组 8 组通过 | 已关闭 | `tests/packaging/test_mcp_service_boundary.py`；Step 01–08 扩展门禁时重跑 |
| I-004 | 00 | P1 | 门禁的迁移进度由 `MIGRATED_THROUGH` 常量决定；若某步迁移工具后未同步该常量，旧客户端检查会继续扫空集合而看似通过 | 每步提交前必须把 `MIGRATED_THROUGH` 改为本步编号并核对 `MIGRATION_PROGRESS` 累计数；审查清单固定检查该项。Step 00 已验证：模拟 `01`/`02`/`04` 时分别报 1/10/23 个真实违规 | 处理中 | `evidence/step-00-baseline.md` §6；每步审查时复查 |
| I-005 | 00 | P2 | MCP 的 SQLite 豁免在两处重复登记：新门禁 `LEASE_ALLOWED` 与 `tests/packaging/test_library_architecture.py:97-113`。Step 05 删除 `task_origins.py` 时若只改一处，新门禁会因许可指向已不存在的路径而继续通过，旧门禁会因 `allowed.is_file()` 而失败 | Step 05 的删除清单必须同时列出两处；在此之前不改动 | 待处理 | Step 05 实施时逐项核对 |
| I-006 | 00 | P2 | 基线算术错误：首版把四个分组命令的 1589 passed 当成全量套件结果。全量套件实际为 1584 passed / 59 skipped / 1643 collected（由 `after.txt` 1597 − 13 新门禁反推）；分组合计 1649 是因为 6 个 Siril 集成项被两组重复计入 | 已更正基线文档 §3 与 log 关键变化；后续步骤核对收集数统一用全量口径 1643/1584 | 已关闭 | `evidence/step-00-baseline.md` §3；`collect-before.txt`、`after.txt` |
| I-009 | 01 | P2 | Step 00 提交漏了 `evidence/implementation/step-00.md`（指南要求在提交内）。另：Step 01 首轮重启宿主时直接 `Start-Process`，未设置 `USERPROFILE`，宿主把 `data_home` 解析为用户家目录 `C:\Users\Administrator\.astrophoto`，隔离开发数据根未生效 | Step 00 报告已在本步补记，不追加提交改历史。宿主已停止，改用 `scripts/start_astrophoto_dev_host.ps1` 重启，`data_home` 恢复为 `.artifact/dev-home/.astrophoto`；已验证家目录未创建 `.astrophoto`。后续重启一律走该脚本 | 已关闭 | `.artifact/mcp-integration/01/host-mcp.json`；每步重启前先看脚本头注释 |
| I-010 | 01 | P2 | 真实宿主开库后的 `equipment_get` 成功路径未在实机验证：无人值守期间不代用户打开 AstroPhoto 面板，宿主按契约保持 `not_open` | 失败路径已在 8765 实测（`INSTANCE_UNAVAILABLE` + 无自动开库）；成功路径由 `tests/integration/test_equipment_api.py` 的真实 runtime + aiohttp + 零 HTTP 拦截覆盖。待用户打开面板后可复验 | 待人工验证 | `evidence/implementation/step-01.md` §2；用户下次开面板时补验 |
| I-011 | 01 | P2 | `tests/integration/test_photography_library.py` 的 `library_client` 给 `AstroPhotoRuntime` 挂了测试专用 `host_runtime` 属性，生产类没有该属性；审查指出它不属于生产契约 | 影响面仅该用例，`library_client` 每次新建运行时、无跨用例泄漏；Step 09 收口时评估是否改为单独的宿主 fixture | 待处理 | `tests/integration/test_photography_library.py:1000-1006` |
| I-012 | 01 | P2 | 直连路径的 `TARGET_INSTANCE_MISMATCH` 在 `mcp.tool` 事件中 `outcome` 可能记为 `failed`，迁移前 HTTP 路径记为 `rejected`；错误码与阶段已由 P1-1 修复 | Step 02 引入写操作时连同 P-9 一并核对 `runlog` 的分类；不影响当前只读工具的正确性 | 待处理 | `src/astrophoto/mcp/runtime/runlog.py:226-245`；Step 02 测试补断言 |
| I-013 | 02 | P2 | 旧 HTTP 客户端删除后，本步删除了 33 个收集项（旧 DTO/传输用例），净新增 11 项直连与绑定用例；断言总数仍下降 22 项，需在报告中逐项列出承载点，避免被误读为“放松测试” | 已在 `evidence/implementation/step-02.md` §4 列出删除与新增承载点；全量 1582 passed / 59 skipped，无失败或跳过变化。审查确认删除项均只覆盖已删除的旧客户端代码 | 已关闭 | 本步报告 §4；Step 09 复核时对照 |
| I-008 | 00 | P2 | `step-00.md` §4.2 的「间接重导出」与「迁移链经间接客户端回退」两个反例没有实现：静态门禁只看已迁移工具函数体内的 `client/api/local_lookup` 直接引用，若工具把调用委托给持有客户端的 helper，静态检查会漏报 | 该洞由每步的运行时出站拦截（`step-01.md` §4 的零内部 HTTP 断言）覆盖；静态门禁明确只保证直接引用。不加检测代码，避免 AST 数据流推断的误报 | 待处理 | 每步实现零 HTTP 断言时对照；Step 09 收口复核 |
| I-007 | 00 | P1 | 本 Feature 的 `log.md`、`decision-list.md`、`plan-01`、`proposal-02`、`step-07`、`step-08` 含指向并行未入库 Feature 目录的相对链接；本地因文件存在而通过导航测试，干净检出后会断链 | 6 个文件的 12 处跨 Feature 链接改为纯文字路径（`` `../…/log.md` ``），不依赖未入库目录；对应 Feature 入库后可恢复链接 | 已关闭 | `tests/packaging/test_document_navigation.py`；本步提交的干净检出 |

状态可选“处理中、已修复待复核、已关闭、待人工验证、待用户决策、暂时阻塞”。未处理项不因上下文切换、完成提交或跨步而消失。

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

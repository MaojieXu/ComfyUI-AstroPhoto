# report-05-build-agent：Agent 素材、知识与软件节点 SOP（B15）

## 0. 元信息与分配区间

- 模型与推理等级：实际为 opencode-go/deepseek-v4.1-flash + high（子 Agent 无法自证运行环境，按任务配置披露）。HEAD `d9807ba`，未提交；本轮未 reset、checkout、stash。
- 执行时间：2026-12-06（夜）。lane：B15，调查与建档一体。
- 分配源：①`.agents/features/archive/2026-11-25-04-agent-asset-management/`（14 文件 / 8 篇 Markdown / 400 行 / 6 附件）②`.agents/features/archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md`（106 行，混合 completed 日志）③`.agents/features/archive/2026-11-25-07-agent-knowledge-software/`（7 篇 / 1,107 行 / 无附件）。合计 15 篇 Markdown 与 6 个附件，**15/15 全文通读，6/6 附件按类型读取**（脚本与两个 JSON 全文、两份 pytest 尾部全文、基线 JSON 结构与 92 条哈希键）。
- 写入范围：本轮只写自己名下的 22 个新 Feature 目录（含 evidence/）、3 个既有活动 Feature 的追加段（工作流历史版本、用户记忆与个性化、知识检索）与本报告；未删任何旧目录与旧日志，未改 docs、AGENTS.md、代码、测试、locales、frontend、mcp。
- 结果计数：新建活动 Feature 8 个、归档 Feature 14 个（completed 12 / abandoned 2）、并入既有活动 Feature 6 条场景、附件搬迁 3 份、未落地 4 项（见 §5）。

## 1. 场景登记表

| SC id | 场景名 | 前置条件 | 操作/输入 | 可观察预期 | 需求依据 | 实现证据 | 测试证据 | 用户确认 | 建议状态 | 建议工作性质 | 建议目录名 | 证据附件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SC-B15-01 | 真实 Agent 联调可观测 | 隔离数据根、内置 HTTP MCP、选定客户端 | 自然语言完成设备/素材/项目并故意重复建项目 | 事件与调用可对应、回读一致、冲突有回执、缺口标示 | /用/报 | 现行内置 HTTP 见 astrophoto/host/mcp_runtime.py；历史脚本已迁 evidence/ | 未运行（历史记录为通过，前置已失效） | 无 | active-未验证 | feature | 2026-11-25_真实Agent联调可观测 | 脚本+2 JSON |
| SC-B15-02 | 产品 Skill 随包可读取 | MCP 服务已注册业务工具 | 列出并读取产品 Skill，与注册工具比对 | Skill 可读、与工具一致、非法 Skill 启动失败 | 用/码 | mcp/src/astrophoto_mcp/server.py:115 | mcp/tests/protocol/skills 实测 8 passed | 无 | completed | feature | archive/completed/feature/2026-11-25_产品Skill随包可读取 | 无 |
| SC-B15-03 | MCP 工具按类别披露 | 业务工具已注册、客户端已连接 | 读初始列表、类别列表、按名直接调用 | 初始只有发现入口、类别与注册一致、调用一致 | 用/码 | mcp/src/astrophoto_mcp/discovery.py:22,41-69 | mcp/tests/protocol/discovery 实测 8 passed | 无 | completed | feature | archive/completed/feature/2026-11-25_MCP工具按类别披露 | 无 |
| SC-B15-04 | 本机直连不要求业务令牌 | 回环单用户宿主、无令牌 | Agent 读写并附 Authorization 重试 | 无令牌可用、带 Authorization 直连被拒 | 用/码 | astrophoto/api/dispatch.py:113-119 | test_agent_direct_rules 31 passed；test_http_dispatch 6 passed | 无 | completed | feature | archive/completed/feature/2026-11-25_本机直连不要求业务令牌 | 无 |
| SC-B15-05 | 显式地址与 Desktop 自动发现 | 宿主已启动并加载扩展 | 显式/自动/多实例三种连接方式 | 显示来源与地址、不自动切换、多实例待指定 | 用/报 | mcp/src/astrophoto_mcp/config.py（仅校验宿主基础地址） | 未运行（能力已移除） | 有（2026-12-05 取代） | abandoned | feature | archive/abandoned/feature/2026-11-25_显式地址与Desktop自动发现 | 无 |
| SC-B15-06 | 来源节点输出绝对路径 | 受管素材与子帧组目录已登记 | 文件来源按素材/路径/组执行，文件夹来源执行 | 返回绝对路径或真实目录，不虚构路径 | 用/码 | nodes/scientific.py:32-68 | tests/nodes/test_sources.py 实测通过 | 无 | completed | feature | archive/completed/feature/2026-11-25_来源节点输出绝对路径 | 无 |
| SC-B15-07 | 来源素材缺失时报错 | 来源节点已成功解析某素材 | 删除受管文件后同 ID 再执行 | 抛 SOURCE_NOT_FOUND，不返回路径 | 用/码 | astrophoto/core/error_catalog.py（NOT_FOUND） | test_sources.py 断言 SOURCE_NOT_FOUND 实测通过 | 无 | completed | bugfix | archive/completed/bugfix/2026-11-25_来源素材缺失时报错 | 无 |
| SC-B15-08 | 混合来源复制聚合 | 两目录含同名文件、另有嵌套与单文件 | 目录+目录+文件混合聚合 | 三文件无覆盖、原件不变、不递归、进度完成 | 用/码 | astrophoto/storage/aggregation.py | test_aggregation.py 实测通过 | 无 | completed | feature | archive/completed/feature/2026-11-25_混合来源复制聚合 | 无 |
| SC-B15-09 | 聚合失败清理不完整结果 | 目标工作目录为空 | 缺失来源/来源改写/复制失败/中断 | 报错并清空目标、保留主错误 | 用/码 | astrophoto/storage/aggregation.py | test_aggregation.py 四条失败路径实测通过 | 无 | completed | bugfix | archive/completed/bugfix/2026-11-25_聚合失败清理不完整结果 | 无 |
| SC-B15-10 | 按软件操作清单生成节点 | 软件清单与分类操作文件存在 | 运行生成器并按清单注册节点 | 节点与端口符合清单、错误有定位 | 用/报 | 未找到（从未实现） | 未运行（Planned） | 有（2026-12-06 放弃） | abandoned | feature | archive/abandoned/feature/2026-11-25_按软件操作清单生成节点 | 无 |
| SC-B15-11 | 素材变更仅在提交后通知 | 注册通知回调 | 只读、回滚、提交新增与删除 | 仅提交后通知、回滚不通知 | 用/码 | astrophoto/database/manager.py:199-201 | test_library_notifications.py 实测通过 | 无 | completed | feature | archive/completed/feature/2026-11-26_素材变更仅在提交后通知 | 无 |
| SC-B15-12 | 通知失败不误报已提交写入 | 通知回调必定抛错 | 提交写入后回读 | 写入有效可回读、日志记失败 | 用/码 | astrophoto/database/manager.py:199-201 | test_notification_failure_does_not_misreport_committed_write 实测通过 | 无 | completed | bugfix | archive/completed/bugfix/2026-11-26_通知失败不误报已提交写入 | 无 |
| SC-B15-13 | 素材变更后侧栏与来源节点自动刷新 | 打开侧栏与来源节点、有筛选与草稿 | MCP 导入、删除、断连重连 | 两处自动更新、草稿保留、重连补齐 | 用/码 | frontend/src/host/libraryChanges.ts:4-19 | 未运行（前端用例与真实宿主均未执行） | 无 | active-未验证 | feature | 2026-11-26_素材变更后侧栏与来源节点自动刷新 | 无 |
| SC-B15-14 | 所选素材移除提示与离线区分 | 来源节点已选中素材 | 断网刷新，再删除后刷新 | 离线可重试、删除要求重选、不误判 | 用/码 | frontend/src/host/fitsSource.tsx | 未运行 | 无 | active-未验证 | feature | 2026-11-26_所选素材移除提示与离线区分 | 无 |
| SC-B15-15 | 画布读取当前图与节点 | 浏览器打开在线画布 | 列会话、读图、查实例、列子图 | 返回目标/修订/节点/连线，多页面要求指定 | 用/码 | mcp/src/astrophoto_mcp/tools/canvas.py:70-131 | 集成测试为模拟页面，真实画布未验证 | 无 | active-未验证 | feature | 2026-11-26_画布读取当前图与节点 | 无 |
| SC-B15-16 | 画布编辑与占用替换 | 在线画布打开测试工作流 | 加点、改参、占用连线（含替换）、断开移除 | 逐步回执、占用未声明替换即拒、撤销可回退 | 用/码 | frontend/src/host/canvasActions.ts:13-53,172,232 | 未运行（用户界面验收） | 无 | active-需用户界面验收 | feature | 2026-11-26_画布编辑与占用替换 | 无 |
| SC-B15-17 | 画布目标失效时拒绝写入 | 已发出未应用的画布命令 | 期间切换页面/图后送达并重放 | 返回目标变更或图冲突、重放返回既有回执 | 用/码 | frontend/src/host/canvasBridge.ts:97,105,131,172-173 | tests/integration/test_canvas_api.py 22 passed | 无 | completed | feature | archive/completed/feature/2026-11-26_画布目标失效时拒绝写入 | 无 |
| SC-B15-18 | 节点单轮调参预览与对照 | 自动拉伸节点且输入可解析 | inspect→对照→一组参数→状态→再对照→写回 | 全图≤1024、裁片 512、同输入、画布不变 | 用/码 | mcp/src/astrophoto_mcp/tools/node_tuning.py | 集成测试用模拟拉伸；真实 Siril 未运行 | 无 | active-未验证 | feature | 2026-11-26_节点单轮调参预览与对照 | 无 |
| SC-B15-19 | 源文件变化后拒绝旧预览写回 | 已有本轮预览结果引用 | 覆盖输入后再对照与写回 | 返回 SOURCE_CHANGED，不冒充当前结果 | 用/码 | astrophoto/core/error_catalog.py（CONFLICT） | test_agent_tunes_and_reads_current_canvas_result 实测通过 | 无 | completed | bugfix | archive/completed/bugfix/2026-11-26_源文件变化后拒绝旧预览写回 | 无 |
| SC-B15-20 | 工作流文件另存与读取 | 一个未保存草稿与一份已保存工作流 | 打开、改参、另存、重开 | 原文件不变、草稿保留、新文件可重开 | 用/码 | mcp/src/astrophoto_mcp/tools/workflow.py:14-58 | 未运行（用户手验） | 无 | active-未验证 | feature | 2026-11-26_工作流文件另存与读取 | 无 |
| SC-B15-21 | 工作流执行提交与任务回执 | 在线画布有可运行工作流 | 提交两份不同参数快照，取消其一 | 任务 ID 与产物正确、仅取消指定任务 | 用/码 | mcp/src/astrophoto_mcp/tools/workflow.py:65-86 | 模拟宿主 2 passed；真实宿主未运行 | 无 | active-未验证 | feature | 2026-11-26_工作流执行提交与任务回执 | 无 |
| SC-B15-22 | 同名工作流并发创建冲突 | 目标路径不存在 | 并发两次创建同一路径 | 一个成功另一个冲突、文件完整 | 用/码 | astrophoto/workflow/canvas/workflows.py | test_workflow_concurrent_create_publishes_only_one_complete_file 实测通过 | 无 | completed | bugfix | archive/completed/bugfix/2026-11-26_同名工作流并发创建冲突 | 无 |
| SC-B15-23 | 工作流记忆重命名不丢关联 | 已有说明条目 | 重命名工作流后按工作流查阅 | 说明仍关联、可按版本定位 | 用/报 | 未找到 | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_工作流历史版本（追加 S3） | 无 |
| SC-B15-24 | 画布结构记忆随版本 | 主图已记结构说明 | 切子图或改结构后按当前图查 | 返回归属与版本、变化标记历史 | 用/报 | 未找到 | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_用户记忆与个性化（追加 S3） | 无 |
| SC-B15-25 | 节点经验晋升与证据缺失 | 已有轮次观察 | 用户确认后晋升，清理预览后检索 | 未确认不晋升、附条件与证据、缺证据标注 | 用/报 | 未找到 | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_用户记忆与个性化（追加 S4） | 无 |
| SC-B15-26 | 全局操作日志按授权记录 | 用户已授权记录写入 | 写入后按对象或任务查询 | 记录完整、普通读取不入长期日志 | 用/报 | 未找到 | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_用户记忆与个性化（追加 S5） | 无 |
| SC-B15-27 | 用户偏好仅授意写入 | 无既有偏好 | 单次调参后明确授意保存并召回 | 单次不入偏好、召回按序 | 用/报 | 未找到 | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_用户记忆与个性化（追加 S6） | 无 |
| SC-B15-28 | 视频资料时间位置与许可 | 一个已登记视频来源 | 按目标检索条目并看来源位置 | 语音/画面/时间位置与许可可追溯 | 用/报 | 未找到 | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_知识检索（追加 S3） | 无 |

## 2. 逐源文件处置

| 源文件 | 行数 | 通读 | 承载场景 | 处置 | 依据 |
| --- | ---: | --- | --- | --- | --- |
| 04 `00_FEATURE_INDEX.md` | 40 | 全文 | SC-01（任务边界）、SC-02/03/04（增量状态） | 合并入对应场景，原文件保留原位（本 lane 无删除权） | 预览数据准备（33/69/42/7/2 与 .artifact 路径）无等价载体，需主 Agent 决定补录 |
| 04 `01_PRD.md` | 119 | 全文 | FR-01→SC-01、FR-02→SC-04、FR-03→SC-05、FR-04→SC-03 | 迁入四个场景 | AC-01~17 逐条拆到 SC-01/04；FR-03 整体废弃 |
| 04 `03_TECH.md` | 15 | 全文 | SC-03、SC-04 | 迁入两个场景 | 分类披露机制（local_provider）与直连边界仍为现行 |
| 04 `04_DEV_LOG.md` | 117 | 全文 | SC-01~05 | 只取结论入场景，流水留在原文件 | DEV-001~009 的回归计数与哈希仍为唯一过程记录 |
| 04 `05_TEST_PLAN.md` | 64 | 全文 | SC-01~05 | 测试矩阵作为场景证据来源，未整篇迁 | TC-chat1-001~005 与入口映射只在源 |
| 04 `06_TEST_REPORT.md` | 19 | 全文 | SC-01、SC-02、SC-03、SC-04 | 结论迁入场景；文件保留 | 基线 HEAD 与环境表只在源 |
| 04 `07_CLOSE.md` | 14 | 全文 | SC-01/04 的关闭依据、SC-05 的放弃依据 | 决定依据迁入；文件保留 | K-chat1-001/002 候选原文只在源 |
| 04 `DEV.md` | 12 | 全文 | 无独立场景（台账） | 仅台账，不建 Feature | 与 skill 现行 log 六章节重复度最高 |
| 07 `PRD.md` | 142 | 全文 | SC-06~10（chat3-001/002）、SC-11~14（chat3-003）、SC-15~17（chat3-004）、SC-18~19（chat3-005）、SC-20~27（chat3-006 与 chat2-001） | 按场景拆分迁入；文件保留 | 21 条 docs 行锚仍指向该文件（历史遗留，本轮无权改 docs） |
| 07 `DEV.md` | 196 | 全文 | SC-06~22 的任务状态与未完成项 | 状态并入场景「当前状态/剩余工作」 | TASK-chat1-001/002/004、TASK-chat3-002 的未完成声明 |
| 07 `DEV_LOG.md` | 407 | 全文 | SC-06~22 | 只取可观测结论入场景；逐轮流水保留 | 宿主任务 ID、实例 ID、审查 F01~F06 行号只在源 |
| 07 `TECH.md` | 154 | 全文 | SC-15~21 的契约细节 | 契约摘要入场景；文件保留 | 第 8 节 MCP-REVIEW-chat3-001（Proposed）本轮未落地，见 §5 |
| 07 `TEST_PLAN.md` | 172 | 全文 | SC-06~22 | 用例映射作为场景证据来源 | TC-chat3-001~020 的覆盖与未覆盖结论只在源 |
| 07 `REVIEW.md` | 20 | 全文 | SC-19、SC-22（F01/F05 修复） | 发现与修复状态并入对应场景 | 七条发现原文只在源 |
| 07 `CLOSE.md` | 16 | 全文 | SC-05/10 之外的归档依据 | 归档状态与「未完成项保留历史」写入各场景关键变化 | K-chat1-001 候选与本轮未落地项相关 |
| completed `2026-11-25_Agent素材管理与分类披露/log.md` | 106 | 全文 | S1→SC-01、S2→SC-04、S3→SC-05、S4→SC-02+SC-03、S5→台账 | 逐场景二次拆分；该混合日志未改动，待主 Agent 统一处置 | 原日志把 FR-01~04 合成一个 completed，违反单场景要求 |

## 3. 附件搬迁明细

| 旧路径 | 新路径 | 大小 | 所属场景 |
| --- | --- | ---: | --- |
| archive/2026-11-25-04-agent-asset-management/assets/test-runs/RUN-chat1-001/feature_acceptance_agent.py | .agents/features/archive/paused/research/2026-11-25_真实Agent联调可观测/evidence/feature_acceptance_agent.py | 5,593 B | SC-01 |
| 同目录 feature-close-verified-agent.json | 同上 evidence/feature-close-verified-agent.json | 4,530 B | SC-01 |
| 同目录 feature-close-baseline.json | 同上 evidence/feature-close-baseline.json | 9,246 B | SC-01 |

- 搬迁方式：普通 `mv`（同一文件系统内重命名），未用 `git mv`。搬前确认三份文件仅被 SC-01 使用；旧目录中不再存在这三份文件。**跟踪状态风险**：三份原文件在 Git 索引内，`git status` 现显示 `D`（旧路径删除）与 `??`（新 evidence/ 未跟踪），提交时必须同时纳入两侧，否则旧路径的删除会丢失证据。
- 未搬（留原位，供主 Agent 决定）：`feature-close-host.txt`（1,028 B，pytest 尾部 238 passed/5 skipped）、`feature-close-mcp.txt`（183 B，98 passed）、`retest-hashes.json`（491 B，4 条哈希中 3 条路径已失效）。理由：三份都属 04 的整体回归摘要而非单一场景的可复核证据，且前两份的计数已被历史记录转述。
- 07 目录无附件。

## 4. 场景落地表

| SC id | 目标路径 | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-B15-01 | .agents/features/archive/paused/research/2026-11-25_真实Agent联调可观测 | active-未验证 | 是（45 行） | 3 | — |
| SC-B15-02 | archive/completed/feature/2026-11-25_产品Skill随包可读取 | completed | 是（41 行） | — | — |
| SC-B15-03 | archive/completed/feature/2026-11-25_MCP工具按类别披露 | completed | 是（41 行） | — | — |
| SC-B15-04 | archive/completed/feature/2026-11-25_本机直连不要求业务令牌 | completed | 是（41 行） | — | — |
| SC-B15-05 | archive/abandoned/feature/2026-11-25_显式地址与Desktop自动发现 | abandoned | 是（42 行） | — | — |
| SC-B15-06 | archive/completed/feature/2026-11-25_来源节点输出绝对路径 | completed | 是（41 行） | — | — |
| SC-B15-07 | archive/completed/bugfix/2026-11-25_来源素材缺失时报错 | completed | 是（39 行） | — | — |
| SC-B15-08 | archive/completed/feature/2026-11-25_混合来源复制聚合 | completed | 是（41 行） | — | — |
| SC-B15-09 | archive/completed/bugfix/2026-11-25_聚合失败清理不完整结果 | completed | 是（40 行） | — | — |
| SC-B15-10 | archive/abandoned/feature/2026-11-25_按软件操作清单生成节点 | abandoned | 是（41 行） | — | — |
| SC-B15-11 | archive/completed/feature/2026-11-26_素材变更仅在提交后通知 | completed | 是（41 行） | — | — |
| SC-B15-12 | archive/completed/bugfix/2026-11-26_通知失败不误报已提交写入 | completed | 是（39 行） | — | — |
| SC-B15-13 | .agents/features/archive/paused/bugfix/2026-11-26_素材变更后侧栏与来源节点自动刷新 | active-未验证 | 是（41 行） | — | — |
| SC-B15-14 | .agents/features/archive/paused/bugfix/2026-11-26_所选素材移除提示与离线区分 | active-未验证 | 是（41 行） | — | — |
| SC-B15-15 | .agents/features/archive/paused/feature/2026-11-26_画布读取当前图与节点 | active-未验证 | 是（41 行） | — | — |
| SC-B15-16 | .agents/features/archive/paused/feature/2026-11-26_画布编辑与占用替换 | active-需用户界面验收 | 是（41 行） | — | — |
| SC-B15-17 | archive/completed/feature/2026-11-26_画布目标失效时拒绝写入 | completed | 是（40 行） | — | — |
| SC-B15-18 | .agents/features/archive/paused/feature/2026-11-26_节点单轮调参预览与对照 | active-未验证 | 是（42 行） | — | — |
| SC-B15-19 | archive/completed/bugfix/2026-11-26_源文件变化后拒绝旧预览写回 | completed | 是（40 行） | — | — |
| SC-B15-20 | .agents/features/archive/paused/feature/2026-11-26_工作流文件另存与读取 | active-未验证 | 是（41 行） | — | — |
| SC-B15-21 | .agents/features/archive/paused/feature/2026-11-26_工作流执行提交与任务回执 | active-未验证 | 是（42 行） | — | — |
| SC-B15-22 | archive/completed/bugfix/2026-11-26_同名工作流并发创建冲突 | completed | 是（39 行） | — | — |
| SC-B15-23 | .agents/features/2026-12-06_工作流历史版本（追加 S3） | active-待决定候选 | 原有六章节保持 | — | 是 |
| SC-B15-24 | .agents/features/2026-12-06_用户记忆与个性化（追加 S3） | active-待决定候选 | 原有六章节保持 | — | 是 |
| SC-B15-25 | 同上（追加 S4） | active-待决定候选 | 同上 | — | 是 |
| SC-B15-26 | 同上（追加 S5） | active-待决定候选 | 同上 | — | 是 |
| SC-B15-27 | 同上（追加 S6） | active-待决定候选 | 同上 | — | 是 |
| SC-B15-28 | .agents/features/2026-12-06_知识检索（追加 S3） | active-待决定候选 | 原有六章节保持 | — | 是 |

## 5. 未能落地的场景与残留

1. **07 `TECH.md` 第 8 节 MCP-REVIEW-chat3-001（Proposed）**：8 类 66 工具的流程/参数/描述审查建议与 5 条优先级、9 个模块建议，属审查提案而非已确认需求，未建 Feature。建议主 Agent 决定是否作为 data 留存于既有 `2026-12-06_契约治理索引` 或直接随旧目录退出。
2. **07 `K-chat1-001`（Proposed，未获选择）**：Pi 联调记录调用轨迹并经公开接口独立验证的知识候选。与 SC-01 同源，但用户从未选择落地，未建场景；记录在源 `CLOSE.md` 与本报告。
3. **07 `TASK-chat1-004`（In Progress）**：五项审查修复（统一文件夹端口类型、画布修订指纹、Siril 产物标识、清理旧来源预览分支、测试替身）。修复内容多已被后续重构吸收，剩余项无法从已确认需求构造可观测场景，且真实宿主/Siril 验证从未完成。未建 Feature，建议主 Agent 决定是否登记为遗留审查项。
4. **07 `TASK-chat3-019`（已实现）**：项目级 MCP 工具设计 Skill。原路径 `.agents/skills/mcp-tool-design/` 已不存在，现行同类 Skill 为 `mcp-develop`；无当前载体可验收，未建场景。
5. **04 三份附件留原位**：见 §3「未搬」。
6. **04 `00_FEATURE_INDEX.md` 的预览夹具数据段**（2026-11-24 清空 .artifact、71 个合成文件、回读 33 素材/69 文件记录/42 设备/7 组合/2 项目）无等价载体，未进入任何场景，随旧文件保留。

## 6. 实际运行的命令与测试

| 命令 | 结果 | 覆盖断言 |
| --- | --- | --- |
| `.venv/Scripts/python.exe -m pytest tests/nodes/test_sources.py tests/backend/test_aggregation.py tests/backend/test_library_notifications.py -q -p no:cacheprovider` | 11 passed | 来源路径/子帧组、聚合混合输入与四条失败路径、通知仅提交后触发与通知失败不误报 |
| `.venv/Scripts/python.exe -m pytest tests/integration/test_canvas_api.py -q -p no:cacheprovider` | 22 passed | 同名并发创建、画布目标绑定与命令重放、未确认回执不重发、node_inspect 失败回执、工作流分页边界、文件回执、inspect→对照→写回→SOURCE_CHANGED |
| `.venv/Scripts/python.exe -m pytest tests/integration/test_workflow_execution_api.py -q -p no:cacheprovider` | 2 passed | 状态查询与取消使用同一原生宿主、按回执恢复原任务 |
| `.venv/Scripts/python.exe -m pytest tests/backend/test_agent_direct_rules.py -q -p no:cacheprovider` | 31 passed | 设备删除解除组合并保留快照、字段级更新、导入别名与恢复语义 |
| `.venv/Scripts/python.exe -m pytest tests/integration/test_http_dispatch.py -q -p no:cacheprovider` | 6 passed | 调用者策略先于请求体校验、带 Authorization 的直连上传被拒 |
| `uv run pytest -c mcp/pyproject.toml mcp/tests/protocol/discovery mcp/tests/protocol/skills -q -p no:cacheprovider` | 8 passed | 类别目录与直接调用（参数化模式/地址）、代理结构化错误、包内 Skill 可发现且与工具一致、非法 Skill 启动失败 |
| 只读检查 | — | `ls`/`wc -l`/`grep` 核对源文件行数、六章节、目录名冲突、代码行号 |
| `.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider` | 3 passed / 1 failed | 归档日志六章节与活动 Feature 结构校验通过；唯一失败来自其他 lane 的 `2026-12-06_节点失败单次提示与节点内错误详情/evidence/NODE-ERRORS.md` 指向 `UI.md#2-…`，非本 lane 产物 |

未运行：前端 vitest、pnpm 构建、真实 ComfyUI 宿主、真实 Siril CLI、真实浏览器画布、MCP 客户端联调；`tests/packaging` 其余用例由主 Agent 收口。

## 7. 未覆盖与风险

- **completed 判定口径**：12 个 completed 场景的当前证据均为本轮实际运行的 Python/协议测试，**不含**真实宿主、真实浏览器或用户确认。凡可观察结果必须依赖界面或真实引擎的场景（画布编辑、调参预览、工作流另存手验、执行回执、素材同步、联调可观测）一律留活动，未以测试全绿顶替。
- **旧记录未删除**：04 与 07 两个旧目录、6 份保留附件、混合 completed 日志全部保留原位；本轮无删除权。旧格式目录是否归零由主 Agent 统一执行，`docs` 中 26 条指向旧 PRD/PRD 行锚的链接本轮未改（无 docs 写权限），删除前必须先改锚。
- **历史测试计数不可复核**：DEV_LOG 中的 98/99/115 passed 等计数、宿主任务 ID、实例 ID 只能作为历史记录；本报告不据此声称当前版本通过。
- **真实引擎缺口**：Siril CLI 从未配置，节点调参与产物回执一律为模拟；画布两渲染模式与定向取消未复验。
- **候选需求边界**：SC-23~28 全部标「候选、待决定」，来自 2026-11-26 的历史需求原文，未获实施授权；不构成开发许可。
- **跨 lane 风险**：其他 lane 同期在 `.agents/features/` 下新增单场景目录，本轮写入前已核对无同名目录；若主 Agent 需合并同场景，以本报告 §1 的 SC id 为追溯锚点。

# Phase 3 Test · 独立审查

[总计划](plan.md) · [测试报告](report.md) · [断言迁移](migration.md)

## Step 3.3 独立审查

2026-12-15，GPT-6.3 Astra xhigh。只读审查 6d936aaa052442d24af0da059ea239d2f4cdc8c8 之后的本步工作树和 5 个未跟踪的测试文件。P0 未发现，P1 三项，P2 三项。以下为静态调用链证据，频率未知，未逐条动态复现。以下保留原始发现，处理结果见文末。

## P1

### P1-01 恢复旧胜者可能写到新来源

- 位置为 src/astrophoto/host/services/canvas.py 第 152–175 行，src/frontend/src/host/onlineCanvas.ts 第 220–229 行。
- 判定后到 draft_update 真正写入前，如果用户换源或同号重建节点，写入只验证新请求找到的对象。写后才发现错配，控件已改变，宿主自动排队可能已触发。
- 建议仅在收尾时复核预览目标、依赖和候选，普通 node_update 不增加版本锁。D05 在两次请求间换源，断言零写入。

### P1-02 多输出共享版本号，判断可以串端口

- 位置为 src/astrophoto/workflow/preview/cache.py 第 181–199 行与 service.py 第 730–755 行。
- TestSigmaClippingStack 的 result、rejection_map 分别建基准后改阈值，只比较 result。两端口共享版本号，替换 port 后仍可能采纳未比较的 rejection_map。
- 建议让判断关联画布、节点、端口、帧和两版，保留共享计算。D03 补错端口拒绝。现有 test_agent_frame_identity_and_independent_output_baselines 仅证实独立基准和共享 ID。

### P1-03 正式产物描述与任务归属缺少交叉核对

- 位置为 src/astrophoto/workflow/execution/artifacts.py 第 21–51、67–72 行与 service.py 第 112–128 行。宿主 comfy_execution/jobs.py 第 261–268 行提供原任务上下文。
- 若两个画布均有节点 12，将 B 的整份合法描述混到 A 的同号节点中，作用域格式、文件指纹和文件头可全部通过，A 可能返回 B 的文件。需要任务历史混入错误描述才能触发。
- 建议按原任务 prompt 与 extra_data 核对作用域、生成节点和端口，保留正常缓存复用。R09 在 test_workflow_declared_artifacts.py 增加同号跨画布互换。

## P2

### P2-01 过期修订重放可能掩盖已有任务

- src/frontend/src/host/onlineCanvas.ts 第 164–170 行先检查修订，canvasRun.ts 第 10–17 行才查原任务。src/astrophoto/workflow/execution/service.py 第 75–82 行优先返回拒绝票据。
- 旧票据被淘汰、草稿改变后，手动重放旧提交号可能产生拒绝票据，导致原号查询显示拒绝，实际任务仍在运行或已完成。建议先查已有任务，再核对新提交修订。R03、R04 联合覆盖。

### P2-02 派发前拒绝和写入未确认混用

- src/astrophoto/host/services/canvas.py 第 163–179 行将写入异常统一标为未确认。src/astrophoto/workflow/canvas/service.py 第 154–157 行会在派发前明确拒绝命令号冲突。
- 此时回查可能得到另一笔操作的回执。建议分别表示派发前拒绝、发送后失联和写后核验失败。D06 补冲突及切页。

### P2-03 目录扫描失败可能丢失实例参数

- src/astrophoto/workflow/preview/compute.py 第 175–178 行目录迭代可抛 OSError。preview/service.py 第 660–672 行及 src/astrophoto/mcp/api/canvas.py 第 195–205 行只处理 StorageError。
- 权限变化、目录被删除时可能导致整个 node_inspect 失败。建议在文件系统边界归一错误，P02 断言失败端口带 count_error，其他端口和已读参数仍保留。

旧五命令、旧 MCP 输入对照及分类未发现仍可调用的生产路径。独立 HTTP 对照仍有消费者。已确认延期的 Phase 2 预检竞态未重复计入本表。

## 修复与复核

- P1-01、P1-03 按用户决定接受限制。前者涉及用户主动干预，后者尚无正常宿主混入错误历史的证据。保留已有读回、运行目录和指纹校验。
- P1-02 仅在 MCP 返回的版本号上加端口前缀。判断时分别验证 best、current，缓存和 UI 沿用物理版本号。不承诺防止调用方刻意伪造前缀。
- P2-01 原号查询先使用原生作业记录，无作业时才使用运行票据。非运行票据仍拒绝。
- P2-02 明确冲突返回 rejected，失联返回 unconfirmed。已确认写入后无法读回则保留 completed 和 finished=false，标记 verify_restore。
- P2-03 目录消失和权限异常分别映射 SOURCE_NOT_FOUND、SOURCE_UNREADABLE，只影响对应端口计数。
- 原独立审查者 GPT-6.3 Astra xhigh 静态复核确认四项修复成立。已补实例参数保留测试并为非法判断用例提供有效版本前缀。新增 P2 为 224 字符以上端口与 256 字符版本字段的长度冲突，内置节点未发现受影响者。

## Phase 3 整体独立审查任务

**状态：独立 Agent 已完成只读风险抽查，结果见下。** 前述审查仅覆盖 Step 3.3。定向和全量回归完成后，使用未参加本阶段实施的独立审查者。建议 GPT-6.3 Astra xhigh，按实际模型和审查范围留证。

1. 从 b49af411 开始，分别对照 8844a377、87614e9c、2a62dbff 和本轮实际变更。审查 3.0、3.0.1、3.0.2、3.1、3.2、3.3、PT3.1–PT3.5，包括新增且尚未跟踪的文件。排除 6d936aaa 和无关工作，不整体回退共享文件。
2. 只读核对 T00–T14，重点检验哪些断言只回显请求、哪些用例未收集、哪些 mock 绕过真实宿主、旧协议退出是否损失独立 HTTP 或文件职责。前端视觉设计与用户确认仍由主 Agent 和用户负责。
3. 检查版本及真实像素、端口与成员身份、按需计算、读者释放、选中参数恢复、原生队列、正式 FITS、提交号与断线处理。检查是否引入不符合单用户边界的额外防御。已接受限制仅在发现新的正常业务证据时重新评估。
4. 单列 224 字符长端口问题，先核实可登记长度、版本输出和决定输入。无用户决定时保持待决。不要借此改变物理缓存结构。
5. 列出 P0/P1/P2，记录位置、触发条件、影响、证据类型、出现频率及建议。没有证据的频率写未知。由用户决定修复或延期，修复后关联失败用例、定向与全量结果、实机补验和原审查者复核。

| 编号 | 文件及行号 | 触发及影响 | 动态或静态证据 | 频率 | 建议与用户决定 | 修复或承接 | 复测与复核 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| P1-01 | tests/host/declarative_execution.py:83–101、src/frontend/tests/host/canvas-tuning.mjs:25–26 | 复用已被写入 is_changed 的图，把两次独立提交的正常重算误判成失败 | fresh.log 两个不同 run_id，均有正确 FITS | 真实频率未知 | 两次独立构图，核对产物与旧引用，额外标记处理待决 | 待定 | 已反证 |
| P2-01 | src/frontend/tests/host/canvas-drafts.mjs:36–40、85–89、109–120 | 未直接监测加载次数、撤销与用户数据写入，不能证明无副作用 | 静态 | 未知 | 增加独立观测、实际模式检查 | 待定 | 尚未实机 |
| P2-02 | src/frontend/tests/host/canvas-client.mjs:83–93、canvas-e2e.mjs:20–30、41–43 | 高斯和第 32 帧只查图片签名，错误像素可能通过 | 静态 | 未知 | 全部解码，比较实际像素和可区分样本 | 待定 | 尚未实机 |
| P2-03 | src/astrophoto/workflow/definition.py:192–207、execution/artifacts.py:47 | result-map 能登记和产出，查询却拒绝 | 主 Agent 复现 ports2.log，文件存在，INVALID_RESPONSE | 内置未见 | 登记与查询采用同一端口规则 | 待定 | 待定 |
| P2-04 既有 | src/astrophoto/mcp/tools/node_tuning.py:19、62–64、api/canvas.py:240–242 | 可登记的端口拼接版本后超过协议上限 | ports2.log，223→256 可用，224→257 和 256→289 被拒 | 内置未见 | 版本单独限长 289 | 待定 | 待定 |

审查者 phase3_final_review，未参与实施，模型沿用当前会话。覆盖基线 b49af411 后的三个阶段提交和测试工作树，排除 6d936aaa。P0 未发现。按风险抽查，没有操作宿主或界面。动态证据由主 Agent 补充。未发现 testpaths 或 CI 漏收。保留 D05、R09 和 R06 原决定。

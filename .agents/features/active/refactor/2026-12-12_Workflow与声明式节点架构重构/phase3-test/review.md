# Step 3.3 独立审查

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

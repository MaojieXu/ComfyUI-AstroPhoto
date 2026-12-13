# Step 08 独立代码审查

> **审查后决策 C**　按[最新 D3](../../log.md)采用单用户、单 Agent、单宿主。01 依赖两个宿主竞争端口，移出阻塞项，保留原始分析供追溯。当前待处理 3 项 P2（02–04）及测试适配。04 以登记输出读取期间的存储租约解决，取消实例比对。

基线 `cbabb1d1231e23f89afe14a98b514e07408a1cc0`。GPT-6.3 Astra High 审查 8 个已跟踪修改和新增的 `src/astrophoto/host/services/workflow.py`，主审复核宿主源码及定向测试。结论为暂缓通过。实际发生频率均未知。下列生产路径相对 `src/astrophoto/`。

## 原 P1 · 已按决策 C 移出范围

### 01 宿主监听就绪前可能向另一实例发出取消请求

`host/services/workflow.py:16–31` 对比两个源自同一启动配置的 URL 和内存实例号。两者一致仍无法证明目标端口已由本进程监听。`host/extension.py:83–115` 在加载扩展时启动 MCP。ComfyUI 的 `main.py:611,656–658` 先加载节点再启动 HTTP，`server.py:1560–1569` 在监听成功后记录地址。

若 A 已占用端口，B 使用相同 ComfyUI 端口、不同 MCP 端口启动，B 在启动窗口内可能把任务查询、取消或产物请求交给 A。取消还需要已知的有效任务号。静态确认时序，未实机触发。建议从宿主装配层提供当前实例实际监听就绪证据，未确认时拒绝创建队列客户端。模拟端口占用、未就绪、正常绑定，断言前两者零请求。

## P2 新增或迁移暴露

### 02 超大导入的公开 HTTP 与直连错误不一致

`workflow/canvas/routes.py:194–217` 与 `workflow/canvas/service.py:58–72`。离线复现完整信封超过 4 MiB 时旧 HTTP 入口给出 400 和 `INVALID_CANVAS_REQUEST`，迁移后 MCP 给出 `CANVAS_REQUEST_TOO_LARGE`。差异在 Step 07 已存在，本步首次影响导入工具。按公开契约确定错误映射，测试恰好上限及多一字节，超限零派发。

### 03 队列故障被记成输入拒绝

`mcp/api/workflow.py:87–89,111–113,125–127`、`mcp/runtime/runlog.py:230–236`、`core/error_catalog.py:73–84`。离线复现 `HOST_JOB_UNAVAILABLE` 被记录为 `rejected`，旧 HTTP 503 记录为 `failed`。取消不可用和宿主响应损坏存在同类问题。建议按队列操作的故障语义记录，逐项比对错误码、阶段、原因与结果，保留真实输入错误的拒绝分类。

## P2 既有风险

### 04 查询任务期间存储可能关闭

`host/services/workflow.py:50,77–78`、`workflow/execution/service.py:115–124`。先获取 storage 引用，等待队列返回后再在线程内解析登记输出。中途重置可能关闭旧库。基线 HTTP 路径也存在该窗口，未实测竞态。建议仅在访问登记输出的工作线程内取得租约并复核原实例，覆盖重置、切库和取消等待。原生图片仍允许未开库访问。

## 测试和门禁

- 定向 pytest 运行 `tests/mcp/domains/workflow`、`tests/integration/test_workflow_execution_api.py`、`tests/integration/test_canvas_direct.py`、`tests/mcp/runtime/logging/test_log_handover.py`、`tests/packaging/test_mcp_service_boundary.py`。61 项中 32 通过、29 失败。27 项 Workflow 测试、1 项旧 HTTP 选页和 1 项日志测试依赖迁移前的传输或装配。需改为注入服务并保留原错配断言。
- 门禁仍停在 07。用 `migrated_tools("08")` 模拟时，`tests/packaging/test_mcp_service_boundary.py:33,155–195` 将 `mcp/tools/workflow.py` 的模块别名 `api` 判为旧客户端，12 项全报。建议显式导入协议函数并保留旧客户端反例。
- 源码核对显示 9 个页面工具复用 broker，3 个队列工具复用 WorkflowExecution。尚缺 59 项逐工具的运行证据、全量回归和真实宿主验收。

# Step 3.3 实施记录

BEFORE 6d936aaa052442d24af0da059ea239d2f4cdc8c8。已有 9 份修改、2 份删除、3 份新建的规划文档，暂存区为空。基线收集 1987 项、前端 62 文件。复用已有 Vite watch。

已接入页面快照、共用序号、草稿运行、新版工具与比较决定，撤下旧编辑。完成正式产物、旧调用方切换及回归。取图和比较采用同一个公开 preview 方法，共用参数检查，直接等待渲染。

## 实施检查点

已实现正式产物、测试签名迁移、HTTP 独立验证和文档清单同步。定向 325 项通过。复核期间补上 UI 与 MCP 共用版本、HTTP MCP 双图序列化、两种运行票据、按需恢复和预检改图回放。首次视觉回放发现未收尾时字段列表为空，已在协议入口归一为空序列。CPU PromptExecutor 通过 5X、4X、17/12/1/100/17 和产物实读。8188 旧进程重启命令被自动审批拒绝，旧进程仍在运行。

## 实际接口与偏差

- 协议 scoped_nodes=4。草稿读取、预览和运行使用当前活动主图。draft_preview 在 cacheNode 完成后同步采图，和两个查看器共用 previewSnapshot 序号。没有改变组件、布局、样式、键盘和标签。快照大回复按 4 MiB 限制，PNG 不进入页面消息。
- counts 单独获取同修订快照，只计数。预览服务将 count_ports、observe、decide、confirm_restore 收在现有服务中。MCP 通过公开画布服务调用。每次取图直接等待结果，没有新增轮询队列。输入、文件源和转交像素不建 best。更新最佳指针时保护原版和目标版免受配额回收。
- node_preview / node_compare 用原始 PNG 图片块，region 使用四个预览像素整数。无基准和同版不返回重复图片。node_decide 在 finish=true 时要求具名参数与 command_id，仅回写差值，重新取快照并核对目标槽位及胜者。未确认不自动重发。
- 运行复用原生 runCanvas。draft_run 与 HTTP workflow_run 共用原号查询。生成节点只发布实际生成的 IMAGE_PATH，正式结果根据原任务的 scope、run_id、port、指纹和 FITS 文件头核验。不枚举文件夹。旧版独立 HTTP、原生视图、登记输出和 Inspector 保留。
- 测试脚本拆分。canvas-bridge.mjs 用页面原生 API 布置混合图，以 HTTP 正式提交。旧 Siril 可选场景仅保留独立 HTTP 测试，本步不做 Siril 实机。canvas-tuning.mjs 要求指定已准备的前台 A、节点 ID 和系数 2，无需测试脚本自行查找原件。
- [路径与断言](../phase3-test/migration.md) · [验证证据](../phase3-test/report.md) · [审查](../phase3-test/review.md)。不进入 Phase 4，无提交或推送。

最终全量 pytest 1958 通过、59 跳过，Vitest 63 文件 491 通过。独立审查完成，未发现 P0，原六项中四项已修复、两项接受限制。见[复核记录](../phase3-test/review.md#修复与复核)。

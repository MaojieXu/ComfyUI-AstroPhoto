# 数据目录主线补验（2026-12-07）

## 本轮结果

- 首建、配置恢复和数据重建默认 200 GiB，已有自定义值重开保留；隔离 HTTP 验证和子进程模拟外部输出超限见 [report-cache-200.md](report-cache-200.md)。两个文件全量 40 passed，后补恢复断言定向 1 passed。超限发布报 CACHE_LIMIT_EXCEEDED，保留旧结果并清理暂存；真实 Siril、宿主和界面错误通道未验。
- 存储设置组件用例按新界面更新，Chromium 33 passed，使用 HTTP 替身；详见 [report-storage-ui.md](report-storage-ui.md)。
- 数据根布局、异步生命周期、生命周期恢复与节点缓存身份四个后端测试文件 125 passed，命令为 `.venv/Scripts/python.exe -m pytest tests/backend/test_data_root_layout.py tests/backend/test_storage_lifecycle_async.py tests/backend/test_storage_lifecycle_recovery.py tests/backend/test_node_cache_identity.py -q`。
- 真实文件与临时数据库恢复筛选 5 passed，生命周期恢复 33 passed；测试含故障注入，见 [report-recovery-current.md](report-recovery-current.md)。
- `tests/integration/test_direct_import.py` 四个故障测试名筛选得到 6 passed、54 deselected；以隔离临时目录及可控故障验证，不等于所有中断点均有真实进程终止覆盖。
- 清单逐组候选映射及缺口见 [report-matrix-current.md](report-matrix-current.md)，其中候选节点未逐项执行，不计为当前通过。

## 真实宿主刷新尝试

用户明确选择临时重启 8188。先核对开发根，再以 `.artifact/verify-workflow-reload/.astrophoto` 启动隔离宿主。首次 POST 未携带 Origin 得到 403，补同源 Origin 后开库。独立无头浏览器通过图 API 新建文件夹来源与提取节点，连接并配置合成文件；两次程序化建图刷新后均恢复宿主默认画布，未进入队列执行。由于建图未证明触发宿主草稿保存，不把结果认定为产品刷新缺陷，也不记作刷新后执行通过。临时脚本已删除，隔离目录及日志保留。

结束后恢复原开发脚本，`/astrophoto/v1/status` 确认 8188 ready 且数据根为 `.artifact/dev-home/.astrophoto`。本轮未清空开发数据或外部素材。

## 未完成

- 尚无真实浏览器通过正常画布操作创建未保存工作流、刷新后执行节点并核对缓存身份与结果的证据。
- 尚未建立所有 B/F/G 实际持久边界前后故障及子进程中断的逐点映射和覆盖。真实只读卷、真实满盘、真实 Siril、跨平台与真实断电未覆盖。
- 新存储界面真实宿主用户预览未确认；组件模拟不代替预览。超限报错 UI 与真实外部程序链路未验。
- 不具备完成归档结论；继续保持活动并逐项补验。

## 在途导入与重建回归

首次重建回归中，旧用例构造已移除的 migration 任务并期待阻止重建，实际 202。当前生产任务创建入口使用 import，重建已有在途导入阻断检查；将该旧用例改为 queued import，并保留状态码、活跃任务详情和就绪状态断言。重新运行 backend reset、lifecycle recovery、integration reset 三文件，58 passed、2 skipped；Ruff 检查测试文件通过。不能据此推断其他真实操作均已覆盖。

## 刷新后真实队列执行补充

再次经用户已授权的 8188 隔离宿主测试，浏览器创建文件夹来源及提取节点、连接并设置合成文件，通过派发 graphChanged 事件等待工作流草稿写入 localStorage；刷新前后各经浏览器 graphToPrompt 和宿主 queuePrompt 执行，均成功，工作流 ID 和节点 ID 均保持。需要注意 graphChanged 事件由测试脚本显式派发，本次不能证明真实鼠标建图的事件产生。

发现验收缺口：刷新前后的输出分别位于 `runtime/cache/explicit/a6b035c7-b7f7-4e45-bcd3-8861416f75bd/` 与 `runtime/cache/explicit/c3584d7c-2750-45b0-ba94-c75b0d210799/`，同一节点没有复用工作流/节点目录。静态定位为 frontend/src/host/nodeResultScope.ts 创建内存实例随机 UUID 并注入队列，astrophoto/workflow/execution/inputs.py 的 result_scope 优先采用显式 owner。该令牌还用于 Siril 预览、节点结果清理和画布桥接，简单移除会影响这些路径；稳定身份、预览关联与卸载/删除清理须一并设计和验证。因此 C02 结果仍未通过，Feature 保持活动。

用户对「设置 → 配置」中存储位置菜单、路径提示和容量滑块预览反馈“符合预期”，仅代表该界面视觉预览，不代表数据目录全部故障场景通过。完成隔离验证后已恢复原开发宿主并重新开库，核对 `.artifact/dev-home/.astrophoto` 为 ready。临时脚本已删除，隔离数据和日志保留。

## 通用文件节点缓存身份修复及复验

针对 `AstroPhotoAggregate` 和 `AstroPhotoExtractFiles`，前端隐藏作用域输入改为空字符串，队列执行交由后端根据 workflow ID 和完整执行节点 ID 派生目录；没有修改 Siril 的预览令牌链路。`ScientificNodes.test.ts` 22 passed，`SourceLabels.test.ts` + `SourceSync.test.ts` 6 passed，前端 typecheck/lint 通过。

再次使用隔离 8188 与无头浏览器：程序化建图并显式派发 graphChanged 等待草稿落盘，刷新前后均经真实 graphToPrompt、queuePrompt 和宿主节点执行。工作流 `cec7f4dd-1d7f-4dd3-acca-3665e6b70bec`、节点 `2` 保持一致，两次结果都位于 `runtime/cache/wf-cec7f4dd-1d7f-4dd3-acca-3665e6b70bec/node-2/outputs/folder_path`。本次不证明真实鼠标建图产生事件、子图实例、所有节点或 Siril 预览正式结果关联；模拟/临时数据根的运行方式及这条限制保留。

Siril 节点的队列和预览仍共享每个内存节点随机 UUID，刷新后 scope 会变化；Siril AutoStretch 预览与正式执行依赖同一 owner，不能简单将一个入口置空。需要统一工作流与完整执行身份，处理子图实例、预览、清理与节点卸载等契约并补验。该问题尚未修复，C02 不可整体标通过，Feature 不归档。

补充：MCP 开库前日志交接测试 9 passed；文档导航和 API 清单 11 passed；前端 typecheck 和 lint 通过。用户确认存储位置界面预览符合预期。

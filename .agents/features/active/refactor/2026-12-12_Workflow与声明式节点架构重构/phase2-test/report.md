# Phase2 Test · 执行结果

基线 main 93ea9ab577eac12429b1fbc48560e45fec0f65c2。原工作树干净。[命令](plan.md) · [迁移](migration.md) · [矩阵](test-matrix.md) · [审查](review.md) · [人工验收](acceptance.md)

证据位于仓库 .artifact/phase2-test/，默认不提交。本轮提交包含业务、测试和记录。

| 验证 | 实测 | 证据 |
| --- | --- | --- |
| 旧版测试首轮 | Python 1875 通过、3 失败、59 跳过，前端 364 通过、83 失败。两项退出码 1。与开发并行，仅定位旧断言 | before.xml、before.log、before-ui.log |
| 定向迁移 | 状态、存储、MCP 提示、候选接口 62 项通过。单图与集合 2 项，RGB 图像 1 项分别通过 | py2.log 及终端 |
| Python 全量 | 1878 通过，59 跳过，退出码 0 | full.xml、full.log。补充 RGB 逐端口断言及 FITS 诊断后再次全量，1878 通过，59 跳过，287.44 秒，退出码 0，见 final.xml 与 final.log |
| Chromium | 60 个文件 463 项通过，退出码 0。旧 447 项增加 16 项，含 100 张草稿重挂、真实 Vue 错误恢复及选择竞态 | final-ui.log |
| 源码与构建 | Ruff、node_locales、typecheck、lint、check:build、check:design、check:proxy 通过。设计检查指出已有 equipment.css 间距基线可收紧 | final-*.log |
| 真实 CPU 进程 | 独立空根 V3 自动 open、复用、closed。执行器结果 5X、4X、18、13、64、101、18 | startup.log、cpu.log |
| 8188 | 重启前核对开发数据根、空队列及已完成操作。启动后 ready，单独运行 test_host_runtime 1 通过，真实 MCP 设备查询成功 | host.xml 与工具回包 |
| 原生画布转换 | 新浏览器上下文的独立图在四种模式下得到 ExtractFiles、FolderSource、空、ExtractFiles，均使用槽 0 或缺失。没有 POST prompt 或 storage/open | graph.log |

默认跳过包括 55 条 Siril CLI、3 条第二卷环境和 1 条真实宿主。真实宿主已另跑，不重复计数。修复后 graph.log 已将同一次浏览器构图的预览快照和原生请求送至独立 CPU 执行器。第一次重启日志出现一次 Windows 10054，未定位断开方，随后宿主检查正常。

自动化不代替用户验收。跨页面更换库、真实传输中途隐藏、真实队列入库和用户画布交互仍需核实。未操作用户画布或清空开发库。独立审查的 P1-01 与三项 P2 已处理，P1-02 按用户同意的建议延期。Phase 3 暂未放行。

## 审查修复后的最终回归

- Python 全量 1878 通过、59 跳过，退出码 0，见 recheck.xml 和 recheck.log。8188 重启后 ready，commit-host.log 单独 1 通过。
- Chromium 60 文件 473 项通过，退出码 0，见 approved-ui.log。中间一次 BundleBoundary 的两个测试因页面启动新增请求未模拟而超时，补齐真实响应结构后重跑通过。Ruff、翻译、类型、lint、构建、代理及设计检查通过，见 commit-ruff.log、recheck-locale.log 和 approved-*.log。
- 串联测试先修正原生执行可包含多个输出的断言，再关闭测试读取时的 FITS 内存映射以释放 Windows 文件句柄。最终 graph.log 显示两条链路像素 18、101、静音缺口、18。独立审查者确认漏收终态事件的恢复用例也已覆盖。

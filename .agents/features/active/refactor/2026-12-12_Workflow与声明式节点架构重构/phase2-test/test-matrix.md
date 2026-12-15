# Phase2 Test · 场景与证据

[报告](report.md) · [用户验收](acceptance.md)

前端文件省略 src/frontend/tests/ 和 .test.ts，后端省略 tests/。表中列为长期自动化入口，未自动化的边界见末列。

| 组 | 测试入口 | 核心断言与边界 |
| --- | --- | --- |
| T1 | integration/test_status_api.py、test_storage_api.py、host/storage_autostart.py | 新建、复用、非空根保护和关闭。MCP 设备读取在真实宿主另验 |
| T2 | host/StorageSession、WorkflowCacheRecovery、components/StorageLifecycle、SidebarNavigation、DeclaredPreview | 无面板 GET、倍率、断线、标签重挂和取消。跨页换库未确认 |
| T3 | components/AssetsLibrary、DirectImportRecovery | 100 张与名称跨卸载保留，失败后仅补传缺项。真实传输第 40 张隐藏待验 |
| T4 | host/ImportReceipts、components/ImportSettings、TaskPanel、integration/test_core_node_imports.py | 断线回查、终态迟到、早晚回包、同号节点、异常回执、通知、重试和实际受管副本。真实 MCP 入库联调待验 |
| T5 | components/NodeComponentRecovery、NodeComponents | Vue setup/render 失败后重挂，断线恢复与删除 |
| T6 | integration/test_host_runtime.py、host/effective-graph.mjs | 8188 状态及独立画布序列化。当前用户画布未操作 |
| T7 | host/EffectiveGraph、host/declarative_execution.py | 模式、连续旁路、同槽优先、类型不匹配、100 帧均值。host/effective-graph.mjs 将同一临时图双快照交给 CPU 进程核对预览及正式像素 |
| T8 | components/FileSelection、SourceSync | A 迟到、B 的 6/30 匹配，7→1→30，拒绝只读写入、保留缺失名 |
| T9 | nodes/test_sources.py、integration/test_node_components.py | 集合文本附属件、单图拒绝、文件数与帧数、伪造请求 |
| T10 | host/ImportPreflight、components/AssetsLibrary、ImportSettings | Light、Flat、Dark、Bias、未知类型及局部运行；真实设备失效仍需联调 |
| T11 | components/DeclaredPreview、backend/test_declarative_preview.py | RGB 输入逐一检查端口、标签、图像与帧标识，保持正式图不变 |
| T12 | components/InspectorLayout、ScientificNodes | 无分析隐藏分隔条，有内容保留键盘调整。主题与窄屏待人工确认 |

前序声明、注册、批量、缓存、取消及 Core 回归继续采用[第一次矩阵](../phase1-test/test-matrix.md)。

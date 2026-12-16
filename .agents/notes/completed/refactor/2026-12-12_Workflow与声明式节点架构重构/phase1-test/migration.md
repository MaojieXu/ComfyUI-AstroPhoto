# Phase1 Test · 旧断言去向

[计划](plan.md) · [场景映射](test-matrix.md)

基线 main 580407d0d5ae99846e628187ec156af9e31201bc。Python 全量初跑 1,899 项，1,814 通过、26 失败、59 跳过。原先 11 条定向失败中 8 条属于 Python，3 条属于前端。Python 另发现 18 条。以下分组按实际参数化用例计数。文件名相对仓库。

| 原位置 | 数量 | 原因及承接 |
| --- | ---: | --- |
| tests/nodes/test_declarative_registration.py | 1 | 01。仅注入 TestBundle 时 7 + 5，检查独立 ID 集合、重复和归属。宿主同时装配 PreviewBundle 才有 22 个类型 |
| tests/nodes/test_registration.py | 2 | 02、03。生产 Core 七种类型，单选与多选固定输出。保留双语断言，补 FolderSource、Aggregate、ExtractFile、ExtractFiles 输出提示并重生成中文目录 |
| tests/nodes/test_sources.py | 2 | 04、05。补 tests/support/host_doubles.py 的 ComfyAPISync 进度接口。通过 V3 命名组和类型 ID 调用。改查新不可变目录和旧读者，移除同一路径覆写及旧双槽要求 |
| tests/integration/test_node_components.py | 2 | 06、07。合并至 test_declared_folder_and_selection_reuse_frames。通过实接 WebSocket 生命周期与 HTTP 快照核对候选、目录、选集、下游、逐帧复用及关闭。固定保留八张已退出，由缓存测试验证字节预算。保留有消费者的旧路径测试 |
| tests/integration/test_status_api.py | 1 | 08。对照真实登记的 definition 与默认预览来源，保留首次开库时序、鉴权和重复加载 |
| tests/nodes/test_extract_failures.py | 8 | 旧 extract_files 拆为 selection_names、selected_paths、resolve_folder、正式执行。保留原因码、复制阶段、越界和原件。修复传入普通文件时与路径无效混淆的诊断 |
| tests/backend/test_node_import.py | 6 | 指明 image 或 folder 并解包操作号与分类证据。保留持久化请求、错误分类及失败零入队 |
| tests/backend/test_node_results.py | 1 | 检查结构化 code，保留容量超限、旧结果和临时空间释放 |
| tests/backend/test_storage_failure_evidence.py | 2 | 手工构造的 Operations 补读者表，保留原始故障证据及终态只记录一次 |
| src/astrophoto_software/siril/tests/integration/test_siril_api.py | 1 | 原无 Siril 宿主测试按七个 Core 核对，保留软件不可用与通用路由断言。未改 Siril 实现 |
| src/frontend/tests/components/SourceSync.test.ts | 3 | 09–11。补集合列表响应，核对选中项和持久 UUID，再切到本地看路径。实点全选、反选和清空。保留掉线与删除反馈差异 |

旧入口 CommonNodePreview 和 CoreFilePreview 仍覆盖 FileNodePreview。新版 mountDeclared 由新增 Chromium 测试单独验收。原有文件数量或总通过数不用于证明业务覆盖。

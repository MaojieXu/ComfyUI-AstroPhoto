# 测试分层与验证责任

本文定义按风险选择验证层及证据边界；新增功能的入口与跨边界核对见[开发入口与标准化检查](standardization.md)，环境准备与具体命令见[开发与验证](setup-and-testing.md)，发布门禁见[双包发布](publishing.md)。测试结构、宿主或外部进程边界变化时同步更新。

| 层次 | 入口 | 可以证明 | 不能单独证明 |
| --- | --- | --- | --- |
| 单元 | `tests/nodes/`、`tests/backend/`、`mcp/tests/` | 节点 Schema、领域规则、失败和资源责任；MCP 使用内存 Client 和 HTTPX 替身 | 实际宿主、网络及外部软件行为 |
| HTTP 集成 | `tests/integration/` 非 host | aiohttp 路由、真实请求解析、状态与数据库/文件副作用 | ComfyUI 实际加载或真实跨进程部署 |
| 浏览器组件 | `frontend/tests/` | Vue 交互、请求失败、组件状态及部分真实构建加载 | 不同宿主版本或真实处理结果 |
| 真实宿主 / 外部软件 | `tests/integration/` 的 host 标记、`frontend/tests/host/` 及对应隔离测试 | 指定版本和环境中的注册、工作流、UI 或 CLI 行为 | 其他版本、平台和未执行场景 |
| 打包和契约 | `tests/packaging/`、`scripts/api_inventory.py` | 双包边界、文档链接、HTTP 注册与 MCP 声明 Schema 的快照 | 全字段业务语义或实际目标环境运行 |

契约变更应验证生产者和真实消费者，以及适用的无效输入、冲突、状态变化、副作用、清理和恢复；不要为过时测试保留废弃行为。标明环境、测试替身、执行范围和实际结果。宿主、Siril、Desktop 或物理卷未实际参与时不得声称相应实机通过。Feature 的测试方案与一次性证据保存在其 `TEST.md` 和资源目录，不放入长期规范。

## 素材库与设备库

先按方法和路径在[HTTP 参考页](../api/http/routes.md)定位实现，再按下表选取行为测试。在仓库根执行 `uv run pytest -q <文件或 pytest 节点>`。每行给出一个可独立运行的入口。

| 修改内容 | 测试入口 | 主要断言 |
| --- | --- | --- |
| 本机授权、设备及设备组合 | `tests/integration/test_equipment_api.py` | 检查状态码、字段错误、归档、组合成员与删除回执。文件中还包含 MCP 通过公开 HTTP 操作设备的用例。 |
| 文件登记、宿主导入和设备快照 | `tests/integration/test_photography_library.py` | 检查来源与受管副本、任务回读、当前关联和绑定时的快照。 |
| 浏览器直传 | `tests/integration/test_direct_import.py` | 上传真实字节，检查取消、重试、重启恢复以及已提交但回执失败时的数据库和磁盘状态。 |
| 分类与分页 | `tests/integration/test_catalog_pagination.py` | 检查列表顺序、变更后的游标、主帧候选及下一页。 |
| 项目树、逻辑引用和校准绑定 | `tests/integration/test_photography_library.py::test_typed_catalog_import_calibration_and_project_tree` | 类型化导入、校准和项目查询共用实际素材登记。 |
| 受管文件协调 | `tests/backend/test_managed_rename.py` | 对临时工作区中的文件执行改名，核对登记并从中断点恢复。 |
| 公共分派与依赖边界 | `tests/integration/test_http_dispatch.py`、`tests/packaging/test_library_architecture.py` | 前者使用请求和响应检查分派行为，后者核对已注册的 HTTP 处理器、业务模块与持久写入的依赖。 |
| 路由与参考文档 | `tests/packaging/test_api_inventory.py` | 核对基础和 Siril 路由组合、接口快照与生成页面。链接导航由 `tests/packaging/test_document_navigation.py` 检查。 |

新增或变更路由时给实际 HTTP 请求添加断言。专用路径与动态路径有重叠的场景应请求两种资源，确认响应属于各自的业务处理器。对写操作同时检查回执和后续查询，涉及受管文件时检查实际字节或文件归属。测试失败时可用相同 pytest 节点重现，并用 `--junitxml=<路径>` 保存该环境的运行结果。

审计完整 HTTP 覆盖时，在现有隔离集成测试上启用[路由观察器](../../tests/library_http_report.py)。报告按方法和实际匹配的路由模板列出已通过用例中观察到的成功响应。结合对应 pytest 节点的断言，核对该响应证明的业务行为。显式传入 `--library-http-report` 会检查全部目标路由，遗漏任何一条成功路径时 pytest 返回非零。日常单项测试直接运行对应 pytest 节点。

```sh
uv run pytest tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/library-http-report.json
```

CI 的非宿主集成步骤启用同一观察器，并按 Python 版本上传 `library-http-coverage-py<版本>` JSON 报告。用报告中的 pytest 节点复跑缺失或变化的路径。[CI 配置](../../.github/workflows/ci.yml)

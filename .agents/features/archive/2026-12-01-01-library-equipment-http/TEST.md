# 素材库与设备库 HTTP 分层验证

目标 61 个方法和路径组合均在隔离 HTTP 测试及官方 ComfyUI 宿主观察到成功响应。完整非宿主集成 272 通过，单独的真实宿主加载用例通过。最终剩余两项既有差异分别是 Copy 导入前逐帧移除的前端交互、前端 Skill 指向的外部参考路径。

## 验收清单

状态对应重构后的当前实现。执行入口从仓库根运行，使用独立 uv workspace。涉及宿主的项使用单独的预览或测试实例。

| 需求 | 场景及可观察结果 | 状态 | 验证入口与环境 |
| --- | --- | --- | --- |
| R1、R4 | 61 条目标接口关联模型或明确的正文策略。基础注册 96 条，加载 Siril 后 111 条，生成结果与实际挂载一致。 | 通过 | `tests/packaging/test_api_inventory.py` 7 通过，核对隔离路由表、快照与生成文档。 |
| R1、R4 | 实际请求命中对应专用或通用路由。每条方法和路径有业务结果或持久副作用的断言。 | 通过 | [61 条真实 HTTP 行为对照](assets/http-behavior.md)。TestServer 上 20 个用例逐项命中全部成功状态；真实宿主状态码见表末列。 |
| R1、R3 | 设备授权、字段错误详情、PATCH 省略与显式空值、204 回执正确。MCP 能使用公开 HTTP 完成增删改。 | 通过 | `tests/integration/test_equipment_api.py`，真实 HTTP、临时 SQLite、进程内 MCP。 |
| R2、R3 | 项目批量引用失败整批回滚，跨项目节点受保护。设备删除解除当前关联并保留素材快照。 | 通过 | `tests/integration/test_photography_library.py`、`tests/backend/test_projects.py`，临时 SQLite。 |
| R2 | 直传接收原始字节。发布已提交但回执失败时 PUT 报错，按原作业 ID 可查到 completed，文件内容可读。 | 通过 | `tests/integration/test_direct_import.py::test_http_publish_commit_error_preserves_queryable_completed_result`，真实 HTTP 与临时工作区。 |
| R2 | 导入取消、重试、中断恢复、删除部分完成和受管改名均按实际数据库与磁盘状态给出回执，外部原件保留。 | 通过 | `tests/integration/test_direct_import.py`、`tests/backend/test_managed_rename.py`、`tests/integration/test_unified_asset_removal.py`。 |
| R4 | 锁文件、发行依赖、Registry 安装包和独立 MCP 能加载。 | 通过 | 依赖及构件校验、隔离安装与 stdio 调用。 |
| R4 | 长期 `docs/` 与本 Feature 的本地文档链接和锚点均可解析。 | 通过 | 按仓库维护文档导航的规则检查全部长期文档和本 Feature。全仓 Skill 参考差异另记。 |
| R4 | 前端相关测试全部通过。 | 失败 | 6 个相关测试文件中保留 1 个可复现的基线界面缺口，详见下文。 |
| R4 | 指定真实 ComfyUI 加载扩展、注册路由，并通过公开 HTTP 使用设备及素材服务。 | 通过 | 官方 v0.46.0 隔离实例覆盖全部 61 项。普通操作和业务拒绝分别验证。 |

## 重构前证据

设计阶段运行 15 个隔离用例，全部通过。其中 4 个覆盖路由和文档，2 个覆盖设备 HTTP 与 MCP，2 个覆盖直传协议和提交回执，3 个覆盖项目与设备跨域操作，4 个参数化用例覆盖受管改名和恢复。这些记录用于与重构后的行为对照。

### 实施开始时的消费端基线

| 环境及范围 | 实际结果 |
| --- | --- |
| 独立 MCP 素材及设备工具 | 单跑目录、设备、名称和项目更新摘要的四个测试文件，255 通过。独立 MCP 全量结果见重构后阶段证据。 |
| 前端 Vitest Chromium | `catalogPagination`、`directImportContract`、`Library`、`LibraryChanges`、`DirectImportRecovery` 五个测试文件共 36 通过。`AssetsLibrary` 组件测试 84 通过、4 失败。 |
| 重构前基线工作树的真实宿主 | 官方 ComfyUI v0.46.0、前端 v1.59.6、Pydantic 2.14.3、CPU 和独立数据根。`pytest tests/integration/test_host_runtime.py -m host -q` 1 通过。最后一轮在全新基线数据根观察到 104 次 HTTP 响应，61 个模板均有成功响应，另有业务拒绝及磁盘文件核验。 |
| 重构前基线工作树的路由行为对照 | 在隔离 aiohttp 测试宿主中复跑表内的 20 个用例，20 通过。实际匹配 61/61 个方法和路径模板，每个均观察到声明的 2xx 成功状态。 |

基线界面差异：Copy 子帧组要求在预检前可逐条移除待导入的文件。现有前端基线的 `AssetsLibrary.test.ts` 场景 `copy subframe selection appends folders and removes only the selected frame` 触发超时。该交互保留在[产品需求](../../../docs/product/requirements.md)，HTTP 重构的验收单独核对已经选定的文件清单和后端导入结果。

## 重构后阶段证据

| 需求 | 入口与实际结果 | 验证边界 |
| --- | --- | --- |
| R1、R2、R3 | 以真实 `aiohttp.web.RouteTableDef` 挂载基础与 Siril 两种配置，分别有 96、111 个注册定义，两者均有 61 个已关联类型契约的业务接口。`pytest -q tests/packaging/test_library_architecture.py tests/integration/test_http_dispatch.py` 8 通过。 | 隔离进程内校验路由、模块依赖和公共分派。 |
| R1、R4 | `uv lock --offline` 和 `uv lock --check` 成功。`scripts/release.py check` 核验版本 0.0.1。Registry ZIP 200 个文件、MCP wheel 29 个文件、源码包 44 个文件通过构件检查。隔离安装 MCP 后通过 stdio 握手与工具调用。`tests/packaging/test_contents.py` 和 `test_versions.py` 共 12 通过，涵盖 Registry ZIP 解包及独立解释器实际注册。 | 发行依赖、构件内容与最小安装加载。 |
| R2 | `tests/backend/test_storage.py` 与 `test_storage_review.py` 87 通过，2 跳过。 | 临时工作区存储回归。两项迁移场景需要第二物理卷。 |
| R2 | `tests/backend/test_managed_rename.py` 与 `test_subframe_groups.py` 共 8 通过。`tests/integration/test_library_mcp.py::test_name_tools_import_append_and_calibration[copy]` 通过。 | 临时工作区与 SQLite，多种目录冲突、改名回滚和再次追加的回执。 |
| R1、R4 | 在新注册器上运行行为对照中列出的 20 个用例，20 通过。测试观察器仅记录通过用例实际匹配的模板和状态码，61/61 个组合观察到声明的成功状态。每一行同时核对了对应 pytest 节点和独立业务断言。 | aiohttp TestServer、临时 SQLite 和工作区。复跑指令与逐条对照见[行为证据](assets/http-behavior.md)。 |
| R4 | 真实宿主加载后，`pytest tests/integration/test_host_runtime.py -m host -q` 1 通过。最终 106 次 HTTP 请求覆盖 61 个组合，全部观察到 2xx，另有预期业务拒绝。取消 40 项复制任务后，剩余项重试形成新任务并完成。对同一正式 FITS 重复收录得到同一 ID。MCP 完成设备增改查删及项目列表查询。 | 官方 ComfyUI v0.46.0、前端 v1.59.6、CPU、Pydantic 2.14.3 和独立数据根。正式 FITS 输出由合法测试夹具预先登记，任务轮询次数随运行变化。 |
| R4 | 前端类型检查通过。选择的 6 个 Vitest 文件合计 123 通过、1 失败。基线和重构后的 Copy 选择均可展开两帧，界面仅显示文件名，缺少移除所选帧的按钮。 | Chromium 组件与客户端。 |
| R1、R2、R3 | 设备 27 项后端、HTTP 与跨库回归通过，49 项设备 MCP 用例通过。365 组设备解析结果与重构前相符。直传集成 43 项、统一删除 23 项、项目相关后端／HTTP／MCP 19 项通过。 | 各专项可共享同一用例，数字按各次运行计。 |
| R1 | 公共分派专项通过。32 个行为测试逐字段核对了 559 个成功响应，覆盖 59 个返回 JSON 的目标接口。另两项 204 空响应与 `X-Request-ID` 通过。以全新数据根分别启动基线和重构后宿主，66 组稳定响应样本的全部嵌套字段名与 JSON 类型一致。 | 前者比较隔离 aiohttp 的业务返回与序列化结果，后者比较真实宿主公开响应结构。任务未结束时的轮询次数和捕捉到的阶段随调度变化，分开记录。 |
| R1、R2、R3 | 修正项目视图中非活动查询参数的处理后，固定样例前后对照 1,462 次。640 个普通输入、615 个导入或直传输入、207 个项目视图组合在状态、错误及详情、成功响应字段结构上均一致。 | 相同临时 SQLite、文件夹和请求，对照基线及新注册器。样例包括部分重叠场景。 |
| R1、R2 | 另以真实宿主对照 69 组单项或组合错误，66 组的状态和业务错误一致。余下 3 组同时提交过期设置版本和非法 `size_bytes`（布尔值、字符串、负数）。新边界先报告 422 `INVALID_REQUEST`，基线先报告 409 `REVISION_CONFLICT`。单独改变字段的 15 组控制均一致。 | Pydantic 结构校验先于存储设置版本检查。单独的合法结构、过期版本请求仍返回版本冲突。 |
| R4 | 在指向同一工作树的短路径运行完整 `pytest tests/nodes tests/backend`，518 通过、68 跳过、1 个 Astropy 警告。 | 仓库原绝对路径过长会触发 Siril wavelet 测试的 80 字节限制，干净基线与当前树都能复现。跳过项按测试的安装环境或硬件条件区分。 |
| R4 | 从仓库根同一进程执行完整 `pytest tests/packaging`，26 通过、1 失败。唯一失败是全仓文档导航。`.agents/skills/comfy-frontend/references/components.md` 的 50 处本地前端参考中，仅设计系统 README 存在，49 处指向缺失的组件目录或文件，涉及 46 个唯一路径。 | 独立检出官方 `Comfy-Org/ComfyUI_frontend` 的 v1.59.6，直接检查该标签完整 Git 树。其 `packages/design-system/src/` 没有 `components/` 目录。 |
| R1 至 R4 | 最终执行 `pytest tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/library-http-validation/coverage-final.json`，272 通过，1 个真实宿主用例按标记另行执行。与 CI 相同的观察器报告 61/61 个成功路径。`pytest mcp/tests` 379 通过。 | 隔离 HTTP、临时 SQLite 和独立 MCP 测试。真实宿主结果单列。 |
| R3、R4 | 在真实宿主前端加载完成后，通过官方 `api.fetchApi` 创建设备得到 201，删除得到 204 空响应和 `X-Request-ID`。 | ComfyUI 前端 1.59.6、Playwright Chromium 和独立数据根。 |
| R1 至 R4 | 冻结安装 CPython 3.11.18，共 336 通过，含接口清单与架构 11 项、HTTP 域 161 项及独立 MCP 消费者 164 项。3.11.18 与 3.12.15 重建的 HTTP 清单及模型 Schema 均与发布用快照完全相同。 | 两个独立工作区解释器。3.11 三组报告为 `.artifact/library-http-validation/` 下的 `py311-schema.xml`、`py311-http.xml`、`py311-consumers.xml`。 |

## 入口

审查修正后，项目与接口快照测试 14 项通过，同路径替身的 aiohttp 回归 1 项通过。使用收紧后的覆盖观察器重跑行为对照中的 20 项测试，全部通过，报告仍覆盖 61/61 个接口。

既有行为、运行环境及测试分层分别见[公开操作契约](../../../docs/api/http/contracts.md)、[开发与验证](../../../docs/development/setup-and-testing.md)和[测试分层](../../../docs/development/testing.md)。执行后按场景记录实际命令、断言、结果及适用环境。

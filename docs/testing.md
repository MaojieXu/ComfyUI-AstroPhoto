# 测试开发规范

新增测试时先判断它依赖哪个模块，再决定测试层级和运行方式。开发环境与宿主启动见[开发指南](development.md)，脚本执行权限见 [AGENTS.md](../AGENTS.md#沟通与协作)。

## 测试所有权

**凡涉及具体 Software 的测试，一律放在 `src/astrophoto_software/<软件名>/tests/`，独立维护、独立运行。** 注册、发行、真实宿主、跨模块集成、前端控件、性能和压力场景均无例外。测试工具、执行进程和调用链长度不改变归属。

按以下顺序确定落点，命中后无需继续判断。

1. 用例需要某个 Software 的节点、参数、配置、依赖、夹具、样本或发行文件，归该 Software。一次涉及多个 Software 时，由发起并验证该场景的 Software 维护。
2. 与具体 Software 无关的公共前端行为放在 [src/frontend/tests/](../src/frontend/tests/)。组件用例使用 `*.test.ts`，公共真实宿主浏览器脚本放在其 `host/` 下。
3. 与具体 Software 无关的公共框架和 Core 行为放在根 [tests/](../tests/)，按下表选择目录。

| 根目录 | 验证对象 |
| --- | --- |
| `tests/backend/` | 公共服务、数据一致性、缓存、并发和资源释放 |
| `tests/nodes/` | Core 节点、通用声明、注册与执行机制 |
| `tests/integration/` | 公共模块协作，如设备变更后的查询、HTTP 请求与数据库写入 |
| `tests/mcp/` | MCP 协议、工具发现、会话和公共业务契约 |
| `tests/packaging/` | 通用发行流程、元数据、导入和包边界 |
| `tests/host/` | 独立于具体 Software 的 ComfyUI 宿主适配 |
| `tests/support/`、`tests/assets/` | 公共测试替身、共享夹具与可重建的数据工具 |

### 根目录的依赖限制

- 不直接导入具体 Software，也不通过默认入口、共享夹具、脚本或打包器间接依赖其实现。检查测试实际加载的模块和文件。
- 不硬编码具体 Software 的名称、路径、节点 ID、参数、节点数量或发行文件清单。
- 验证通用机制需要节点时，优先使用 Core 或最小独立声明。只提供该场景需要的输入、输出和行为，避免复刻一套软件。
- 评审时检查新增、移除或重命名某个 Software 是否迫使根 `tests/` 跟着修改。如果会，先调整测试归属或隔离依赖。

### 归属示例

| 需要证明的行为 | 测试位置 |
| --- | --- |
| 公共注册器拒绝两个同 ID 的最小声明 | `tests/nodes/` |
| 高斯降噪在不同预览倍率下正确换算半径 | `basic_nodes/tests/unit/nodes/` |
| 裁剪节点在宿主注册后能通过 MCP 预览 | `basic_nodes/tests/integration/` |
| 入库接口收到无效字段时返回对应错误 | `tests/integration/` |
| 通用打包器拒绝包含测试数据的构件 | `tests/packaging/`，使用独立构件样本 |
| 发行包能导入指定 Software 并注册预期节点 | 该 Software 的 `tests/integration/` |

上表给出归属规则。判断现有用例时还需沿调用链检查间接依赖，不能仅凭目录或导入语句断定已完成隔离。

## 测试分层

| 层级 | 适用场景 | 验证重点 |
| --- | --- | --- |
| 单元 | 独立函数、类、算法 | 用小型内存数据验证公式、边界和失败条件 |
| 集成 | 真实文件、SQLite、HTTP、执行器或多个组件协作 | 核对接口回执与最终状态，例如文件内容和数据库归属 |
| 端到端 | 在真实宿主或客户端完成用户操作 | 从操作入口验证到最终产物，记录实际使用的环境 |
| 性能 | 固定输入和环境，重复测量 | 比较耗时、吞吐或峰值内存，同时检查输出正确性 |
| 压力 | 大批量、资源限制、取消或中断 | 检查资源释放、部分失败和已有结果是否仍可用 |

回归验证可从以上各层选择。无需为同一行为额外建立一套回归用例。Software 内部的目录、文件命名和实例见 [Software 测试结构](modules/software.md#测试结构)。

## 编写与清理

- 先说明一个可观察的预期结果。算法用数值和容差，文件操作用内容和归属，异步任务区分受理与完成。
- 同一规则优先在最直接的一层验证。上层只补充跨边界风险，避免把全部参数组合在每一层重复执行。
- 使用参数化覆盖同类输入。只有具备独立验证价值的场景才新增测试文件。
- 删除功能或替换设计时同步删除专属用例、夹具和失效调用。混合用例保留仍有独立价值的断言。
- 不建立 Markdown 导航、固定文档模板、历史记录格式或 API 文档快照管理测试。实际 HTTP、MCP、翻译资源和发行构件的行为仍按契约验证。
- 仅对本项目承担的行为做断言，避免用源码字符串、内部调用次数或第三方组件自身的实现细节替代结果验证。

### 夹具与数据

夹具放在使用它的测试范围内，公共夹具不反向导入 Software。优先使用 `tmp_path` 和固定随机种子创建小样本。测试退出时释放自己创建的线程、数据库连接、文件和进程。

`.artifact/` 用于可重建的开发数据与报告。测试不能要求该目录预先存在某次运行留下的工作流、日志或唯一输入。涉及真实宿主、外部服务、物理卷或大量数据时，先核对目标、写入范围和清理方式。

## 运行与验证

以下命令从扩展仓库根执行。根据改动选择相关范围，命令表不授予 Agent 运行权限。

| 目的 | 命令 |
| --- | --- |
| 根 pytest 默认收集范围 | `uv run pytest -rs` |
| 单个测试函数 | `uv run pytest tests/nodes/test_registration.py::test_v3_registration_and_definition` |
| 公共节点和后端 | `uv run pytest tests/nodes tests/backend` |
| 公共集成 | `uv run pytest tests/integration` |
| MCP | `uv run pytest tests/mcp` |
| 发行边界 | `uv run pytest tests/packaging` |
| Basic Nodes 常规测试 | `uv run pytest src/astrophoto_software/basic_nodes/tests` |
| 公共前端组件 | `pnpm -C src/frontend test` |
| 单个前端文件 | `pnpm -C src/frontend exec vitest run tests/components/NodeCatalog.test.ts` |

[pytest 配置](../pyproject.toml) 的 `testpaths` 只选择根目录下的节点、打包、后端、集成和 MCP 测试。各 Software 目录单独指定。性能与压力脚本按需显式运行，避免进入常规收集范围。

前端 `test` 先构建再运行 Vitest，浏览器提供者为 Playwright Chromium。单独运行 Vitest 时不会自动重建发行产物。依赖准备见[常用命令](development.md#常用命令)。

### 真实宿主验证

先确认目标为隔离开发实例。以下命令会使用浏览器操作真实画布与工作流，按需执行。

```powershell
$env:COMFYUI_TEST_URL = 'http://127.0.0.1:8188'
pnpm -C src/frontend test:host
```

[宿主脚本](../src/frontend/tests/host/host-runtime.mjs) 使用空工作流，可通过 `ASTROPHOTO_HOST_REPORT_DIR` 指定报告目录。其他脚本的环境变量、写入范围及清理条件见[前端测试说明](../src/frontend/tests/README.md#真实宿主脚本)。

### CI 与验证结果

[CI 配置](../.github/workflows/ci.yml) 定义版本矩阵和执行命令。Linux 作业分组执行公共 Python 测试，单独收集 `src/astrophoto_software/*/tests`，并通过 [HTTP 观察器](../tests/library_http_report.py) 记录集成请求。主版本作业额外执行前端检查、核对 `js/` 并上传发行构件。Windows 作业验证运行依赖安装、依赖一致性和科学计算包导入。

报告实际运行的范围、通过和失败情况、跳过原因及未验证项。仅收集用例不能证明用例通过。宿主替身、浏览器组件测试、真实宿主执行和用户界面验收分别记录。

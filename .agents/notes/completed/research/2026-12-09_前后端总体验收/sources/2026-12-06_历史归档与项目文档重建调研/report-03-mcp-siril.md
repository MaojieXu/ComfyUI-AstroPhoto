# report-03：MCP 与 Siril 集成 lane 迁移

## 0. 元信息

| 项 | 值 |
| --- | --- |
| 调查与写入日期 | 2026-12-06 |
| git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（分支 `main`） |
| lane 范围 | 只改 `docs/integrations/mcp.md`、`docs/integrations/siril.md`、`docs/domains/siril.md`，并新增本报告 |
| 未改动 | 代码、测试、归档、其他 `docs`、`report-03.md`；无 git 写操作；未删除文件 |
| 依据 | `AGENTS.md`、`docs/README.md`、`report-02.md` §4、`report-02-a15-mcp-lifecycle.md`、`report-02-a9-siril-nodes.md`、`report-02-a10-node-locale.md`、`archive/completed/feature/2026-12-05_MCP内置生命周期/log.md`、`docs/development/publishing.md`，并与现行源码核对 |
| 证据分级 | 【读】通读既有文档与报告；【码】静态阅读源码；【计】脚本统计；【修】本次修改；未运行后端/前端/MCP 测试，未启动宿主 |

## 1. 迁移条目表

| # | 迁移条目 | 依据（决定或实现事实） | 落点 | 结果 |
| --- | --- | --- | --- | --- |
| 1 | 单包内置：MCP 随 Extension 交付、共用宿主 Python 与版本、依赖随 Extension 声明 | `docs/development/publishing.md:3,30`；`mcp/pyproject.toml` 只有 pytest 配置、无 `[project]`/入口脚本；`mcp/src/astrophoto_mcp/` 无 `__main__` | `integrations/mcp.md`「部署与生命周期」首段 | 已写 |
| 2 | 清除双包/独立发布/独立 CLI 进程表述 | 同上；原末段「独立 stdio 启动入口和跨实例目标发现实现已移除，发行流程不再发布独立 MCP 包」 | 改为正面陈述「没有独立 MCP 包、独立 CLI 或由客户端启动的 MCP 进程」；末段只保留实现指针 | 已写 |
| 3 | 宿主内启动 HTTP、默认 8765、不换端口 | `astrophoto/host/mcp_runtime.py:18-19` | 同节第 2 段 | 已写 |
| 4 | 单实例 | `mcp_runtime.py:82-86`（重复启动短路）、`:100-104`（固定端口独占绑定） | 同节第 2 段 | 已写 |
| 5 | 随宿主生命周期启停 | `astrophoto/host/extension.py:77-78,91`（加载后启动）、`:116`（应用清理关闭）；`mcp_runtime.py:141-150` | 同节第 2 段 | 已写 |
| 6 | 异常隔离 | `mcp_runtime.py:111-124`（失败态与错误码）、`extension.py:84-93`（失败不阻止其他功能） | 同节第 3 段，列出 `HOST_NOT_LOCAL`/`DEPENDENCY_MISSING`/`CODE_MISSING`/`PORT_IN_USE`/`START_FAILED` | 已写 |
| 7 | 只接受直接本机请求 | `mcp_runtime.py:37-54`（Host 精确匹配、拒绝 `Origin`/`Forwarded`/`X-Forwarded-*`/`Sec-Fetch-Site`、对端回环） | 同节第 4 段 | 已写 |
| 8 | 工具面数字：77 注册、73 业务、4 个入口 | `mcp/src/astrophoto_mcp/discovery.py:22`（`ENTRY_POINTS`）；`docs/api/inventory.json` 分类合计 73；`docs/api/mcp/contracts.md` 工具行 77 | 新增「工具面」节第 1 段，写明口径差异，并声明运行时 `list_category_tools` 与工具契约为准 | 已写 |
| 9 | 四层 `tools→operations→api→protocol` 与公开接口边界 | 目录分层；`mcp/src/astrophoto_mcp/server.py:65,119` 为唯一装配点；MCP 不导入 `astrophoto`/`extension`（`tests/packaging/test_mcp_boundary.py`） | 「工具面」节第 2 段，依赖方向链接到 `architecture/ownership.md` | 已写 |
| 10 | Siril 受控路径与 `pyscript` 边界 | `extension/siril/session.py:52-88`（参数拒绝绝对路径、父目录跳转、控制字符；`set` 只接受标量）、`:108-113`（脚本白名单）、`:115-146`（StarNet/Astrometry 环境变量） | `integrations/siril.md` 环境变量段扩写 | 已写 |
| 11 | 预览候选只从节点来源或上游取得 | `frontend/src/host/runFileNode.ts:19-35`（只读来源控件或上游 `astrophoto_paths`）；`extension/siril/frontend/CommonNodePreview.tsx:73-101`（候选来自已连接输入） | `domains/siril.md:114` 原「直接上游 AutoStretch」改为通用表述 | 已写 |
| 12 | 版本窗口为半开区间 | `astrophoto/host/compatibility.py:9-10,27`（`[下界, 上界)`）、`:53`（`range` 只报告下界）、`:82-83`（Siril 精确比较）；`extension/siril/software.py:83`（`SIRIL_VERSION_MISMATCH`） | `integrations/siril.md` 新增一段，范围值仍由 `architecture/diagnostics.md#版本与支持范围` 定义 | 已写 |

## 2. 改动与行数变化

| 文件 | 行数（改前→改后） | diff | 说明 |
| --- | --- | --- | --- |
| `docs/integrations/mcp.md` | 29 → 37 | +15 −7 | 重写部署与生命周期 4 段；新增「工具面」节 2 段；删除原「双包/stdio 已移除」末段；发现类工具说明并入工具面 |
| `docs/integrations/siril.md` | 21 → 23 | +4 −1 | 扩写 `pyscript` 与环境变量段；新增版本判定段 |
| `docs/domains/siril.md` | 132 → 132 | +1 −1 | 预览候选来源一句改为与实现一致 |

合计 3 个受控文件、`+19 −9`（含行内改写；不含本报告）。

## 3. 保留待决项（未裁决）

| 编号 | 事项 | 现状与证据 | 本次处理 |
| --- | --- | --- | --- |
| D12 | 五客户端兼容与真实 Manager 安装/升级/卸载验收 | `integrations/mcp.md` 原「尚需逐项实测」；a15 §3 记为唯一无可复核证据的方向 | 原样保留，未写成已验证；Pi 1.7 / OpenCode 2.2.5 的历史记录因产物缺失未写入 |
| D13 | 「双包」叙事收口 | `publishing.md:3,30` 已定单包 | 本 lane 三页按 `publishing.md` 陈述；`docs/product/requirements.md:46,48,60,76`、`docs/README.md:16`、`docs/development/testing.md:3,11`、场景页等 7 处不在本 lane 文件范围，未改 |
| B-5 | MCP 未就绪时面板如何呈现 | a15 §7 B-5；`mcp_runtime.snapshot()` 无存储字段 | 保留「面板中面向用户的故障指引尚未验收」，未决定呈现方式 |
| a10 B4 | `pyscript` 受控路径是否算已定 | `session.py:52-113` 的白名单与参数校验只被 `tests/backend/test_siril.py` 调用；`make_step`/`_stage`/`execute_session` 无生产调用方，`registry.py` 无 `pyscript` 节点 | 只按实现记录约束，未改判定，也未删除代码；是否接入节点或清理双轨需用户决定 |
| — | `ASTROPHOTO_SIRIL_PYTHON_SCRIPTS` 的实际可达性 | 仅 `session.py:108` 读取；`ASTROPHOTO_SIRIL_STARNET(_WEIGHTS)` 经 `_plugin_settings`（`:127`）被 `extension/siril/nodes/star_separation.py:47` 使用，属活路径 | 文档未区分可达性，等 B4 决定后同步 |

## 4. 验证命令与结果

| 命令 | 结果 |
| --- | --- |
| `./.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q`（本次改动完成后首次运行） | `4 passed`，含新增链接 `../architecture/diagnostics.md#版本与支持范围` 的锚点校验 |
| 同上，之后重跑 | `1 failed, 3 passed`；唯一错误为其他 lane 同期新增的 `report-03-cleanup-map.md:14`：该行把门禁使用的链接正则原样写成行内代码，正则里的括号目标被当成相对链接。用只读脚本逐条复现时，本 lane 三个文件与新报告 0 错误 |
| 只读脚本：合计 `docs/api/inventory.json` 各分类工具数并与 `docs/api/mcp/contracts.md` 工具行比对 | 73 与 77，差集恰为 `connect`、`list_tool_categories`、`list_category_tools`、`call_tool` |
| `cat mcp/pyproject.toml`；`ls mcp/src/astrophoto_mcp \| grep main` | 无 `[project]`/入口脚本，无 `__main__.py`，支持「无独立 CLI」表述 |
| 逐段核对 CRLF 是否保持（字节计数） | 三个受控文件仍为 CRLF，未引入行尾变化 |

## 5. 未覆盖

1. 未运行后端、MCP、前端测试与构建；未启动 8188 宿主，未验证面板与 8765 监听。
2. 未重跑 `scripts.api_inventory` 与 `scripts.render_api_reference.py`，`docs/api/mcp` 生成页与运行时的漂移未复检；本报告只静态比对 `inventory.json` 与 `contracts.md`。
3. 未实测任何 Agent 客户端、Manager 安装或真实宿主界面，D12 相关未验收表述保持原样。
4. 未核对本 lane 之外的「双包」残留表述与 `benchmark/README.md` 失效引用（属 D13 与 a15 A-7）。
5. 行数按 `splitlines()` 统计；`git show` 统计的改前行数与工作树文件可能因末尾换行相差 1 行。

# 报告 03-API：lane「API 文档」迁移记录

本轮把第二轮调查中已确定、且只影响 API 页的结论落进 `docs/api/`。写入范围原本是 8 个手写页；`scripts/render_api_reference.py` 的一处渲染标签经主 Agent 批准（选项 B）后一并修改，否则生成页标题与生成器不一致。未改 `docs/api/inventory.json`、业务代码、测试、归档与其他 docs。

## 0. 读取与核对范围

| 依据 | 内容 |
| --- | --- |
| 规范 | `AGENTS.md`（根 + 扩展）、`docs/README.md`（API 页为「跨边界输入、结果、错误及副作用」所有者） |
| 调查报告 | `report-02.md` §4（分类汇总）、`report-02-a11-library-http.md` §3.1/§6.1 A-2、`report-02-a15-mcp-lifecycle.md` §4 R10/R13、`report-02-a7-contract-governance.md` §4.6 B-04、`report-01-docs-api.md` §3/§4/§7、`report-02-a14-standardization.md` A4 |
| 源码核对 | `astrophoto/api/{routes,contract,errors,dispatch}.py`、`astrophoto/core/errors.py`、`astrophoto/host/bootstrap.py`、`astrophoto/system/status.py`、`astrophoto/storage/routes.py:194`、`mcp/src/astrophoto_mcp/{server,discovery}.py`、`mcp/src/astrophoto_mcp/tools/status.py`、`scripts/api_inventory.py` |
| 生成链路 | `scripts/api_inventory.py` → `docs/api/inventory.json` → `scripts/render_api_reference.py` → `docs/api/http/routes.md`、`docs/api/mcp/<category>.md` |
| 复核方式 | 静态阅读 + 实际注册表统计（`uv run` 在项目环境内跑通注册函数与 MCP 工具目录），未启动真实宿主 |

核对中确认两处与任务措辞不同，按实现落笔：

1. **`StorageError` 的 `message` 语义**：`astrophoto/core/errors.py:9-12` 只保存 `code`/`details`，`message` 进 `Exception` args；而 HTTP 响应体的 `error.message` 一定存在，取 `str(exc)`（`astrophoto/api/errors.py:11`）。因此文档写成「响应有 `message`、领域异常没有该属性」，不删响应字段。
2. **`POST /assets/{id}/relocate`**：`inventory.json` 的 `assets` 分组现有 6 条，无该路径；现行 6 条为 `POST /assets/import`、`POST /assets/import/preview`、`GET /assets/imports/{id}`、`POST /assets/imports/{id}/cancel`、`POST /assets/imports/{id}/retry`、`GET /assets/{id}/path`。

## 1. 迁移条目表

| # | 源 | 目标章节 | 处置 |
| --- | --- | --- | --- |
| 1 | `report-01-docs-api.md:256`（API-06，73/77 口径）、`:283`（API-10，「隔离进程内」措辞）、`report-02.md` §4 | `docs/api/README.md`「数量口径」 | 新增口径表（149/134/77/73/4）与两个脚本的生成关系；删掉原「隔离进程内提取」措辞 |
| 2 | `report-02-a15-mcp-lifecycle.md:119`（R13「独立 MCP 服务」）、`:116`（R10「目标发现」） | `docs/api/README.md` 首段与导航列表 | 改为「Extension 内置的 MCP 服务」；链接文字改为「内置服务的启停、地址和连接边界」 |
| 3 | `report-01-docs-api.md:239`（API-04）、`astrophoto/host/bootstrap.py:29`、`astrophoto/api/routes.py:84-104` | `docs/api/README.md`「私有实例前缀」 | 新增一段：多实例隔离的出现场景、镜像范围（除 `mcp` 分组与 `/canvas/socket`）、两个身份头、403、不进生成物 |
| 4 | `report-01.md:201`（CON-09）、`report-02-a14-standardization.md:184`（A4） | `docs/api/http/README.md` 通用请求段、`docs/api/http/examples.md` 前言 | 写清错误封装：`error.code`/`error.message`/`error.details` 与 `request_id`；领域异常只带 `code` 和 `details` |
| 5 | `report-02-a11-library-http.md:104`（A-2）、`scripts/render_api_reference.py:12` | `docs/api/http/routes.md:5` | 标签改为「宿主路径导入」，用渲染脚本重新生成，未手改生成页 |
| 6 | `report-01-docs-api.md:211`（API-01）、`mcp/src/astrophoto_mcp/tools/status.py:19-20` | `docs/api/mcp/contracts.md:15` | `version` 改为「返回 MCP 包名与版本；扩展版本见 `GET /status` 的 `extension.version`」 |
| 7 | `report-01-docs-api.md:220`（API-02）、`report-01.md:206`（CON-14） | `docs/api/mcp/contracts.md:111` | 删除幽灵错误码 `FRAME_TYPE_REQUIRED` 一句（全仓仅该处出现） |
| 8 | `report-01-docs-api.md:270`（API-08）、`astrophoto/assets/imports/routes.py:63` | `docs/api/mcp/contracts.md:106` | `GET /library/catalog-import/{task}` 改为 `{id}`，并说明取值可为操作 UUID 或 `IMP-…` 短任务号 |
| 9 | `report-01-docs-api.md` §3（149/149 路由与状态码一致）、§4（73 工具行与分类一致） | `docs/api/http/contracts.md`、`docs/api/mcp/README.md`、`docs/api/mcp/examples.md` | 核对一致，未改 |

## 2. 改动与行数变化

| 文件 | 改动 | 行数 | 字节（去 CR） |
| --- | --- | --- | --- |
| `docs/api/README.md` | 2 行改写 + 2 个新章节（口径表、私有实例前缀） | 24 → 40 | 2,158 → 3,716（+1,558） |
| `docs/api/http/README.md` | 1 行改写（错误封装） | 27 → 27 | 3,195 → 3,480（+285） |
| `docs/api/http/examples.md` | 新增 1 段（失败响应封装） | 38 → 40 | 2,472 → 2,770（+298） |
| `docs/api/http/routes.md` | 生成页 1 行标题（脚本重渲染，其余字节不变） | 848 → 848 | 70,232 → 70,214（−18） |
| `docs/api/mcp/contracts.md` | 3 行改写（`version`、导入状态路径参数、校准查询错误码） | 224 → 224 | 29,781 → 29,835（+54） |
| `scripts/render_api_reference.py` | 1 行：`GROUPS['assets']` 标签 | 127 → 127 | 6,558 → 6,540（−18） |

`docs/api/inventory.json` 未改（`md5 = 28cd0e71799c345c71a61bb64803243e`，重渲染前后一致）。`docs/api/http/contracts.md`、`docs/api/mcp/README.md`、`docs/api/mcp/examples.md` 未改。

**脚本改动授权说明**：任务原定只允许改 8 个 docs 页，但生成页标题由 `scripts/render_api_reference.py:12` 产出，且 `tests/packaging/test_api_inventory.py::test_rendered_reference_is_up_to_date` 逐字节比对渲染结果与仓库页。已向主 Agent 申请并按回复选 B：仅改这一处文案常量并重渲染。本 lane 内除该行外未触碰任何代码。

## 3. 保留待决项

| # | 事项 | 现状与原因 |
| --- | --- | --- |
| D1 | CON-22：`astrophoto/api/contract.py:89-112` 的 `RouteSpec` 仍是 17 个可选字段 + 多个布尔开关（`raw`/`native`/`typed`/`requires_storage`/`body_required`/`single_query_values`/`quiet`），无显式路由种类模型 | 任务要求不裁决。API 页不描述声明机制，本轮未新增相关表述，故暂无与实现冲突的文案 |
| D2 | `docs/api/mcp/contracts.md` 的续页/确认句柄（`contracts.md:16,26` 一带）与「最多 256 条已确认取消记录」（`contracts.md:200`） | 任务标为未核。本轮只读代码中未发现 256 条记录的容器；未核清是删文案还是补实现，故原文保留 |
| D3 | `docs/api/mcp/examples.md:451-514` 有 16 个重复标题且无 JSON，`canvas-*`/`node-*` 首份落在「## 项目」之下（API-03） | 修法需删除约 64 行并搬迁小节，属结构调整；本轮未做。锚点仍解析到无 JSON 的第一份 |
| D4 | `docs/api/http/contracts.md:192-201` 把 3 条 `/workflow/*` 放在「## 在线画布」，`inventory.json` 与 `routes.md` 归为「工作流执行」（API-09） | 分组不一致属结构问题，非字段/状态码错误；搬 3 行需新增小节，本轮未做 |
| D5 | `docs/api/mcp/README.md:5` 的推荐序列未提 `connect`（API-12） | 三处口径（强建议/可选/不提）需统一措辞，本轮未改 |
| D6 | `report-02-a7` A1：`pending_deletion_cleanup` 未进 `docs/api/http/contracts.md` 与 `routes.md` | 属补字段说明（新增内容），按「不新增未实现能力」本轮未做 |
| D7 | 私有实例前缀是否对外公开（`report-03-architecture.md` D4） | 本轮按任务要求写入 URL 规则与两个头名；如需保密，回退「私有实例前缀」整段即可 |
| D8 | `docs/architecture/diagnostics.md:7` 仍称 `StorageError` 保留可选短 `message` | 不在本 lane 可写范围；与 `docs/development/standardization.md:23` 同一表述，需架构或标准化 lane 收口 |

## 4. 实际统计命令与结果

HTTP 路由（用生成器的注册函数在项目环境内实跑，不依赖真实宿主）：

```sh
uv run --quiet python - <<'EOF'
from collections import Counter
from scripts.api_inventory import registered_routes
from extension.siril.bundle import SirilBundle
for label, bundle in (('with-siril', SirilBundle()), ('no-siril', None)):
    specs = [r.handler.astrophoto_route for r in registered_routes(bundle)]
    print(label, len(specs), dict(sorted(Counter(s.group for s in specs).items())))
EOF
```

结果：

| 口径 | 数量 | 分组 |
| --- | --- | --- |
| 挂载标准 Siril Bundle | 149 | assets 6、canvas 7、catalog 28、direct-import 5、equipment 26、library 21、mcp 2、siril 15、status 2、storage 29、workflow 3、workflow_preview 5 |
| 不挂 Bundle | 134 | 同上，无 `siril` |

与 `docs/api/inventory.json` 的 12 组 149 条逐组一致。

MCP 工具（`create_server` + `list_tool_categories`/`list_category_tools`，进程内）：

```sh
uv run --quiet python - <<'EOF'
import asyncio
from fastmcp import Client
from astrophoto_mcp.server import create_server
async def main():
    async with Client(create_server('http://127.0.0.1:8188')) as client:
        names = [t.name for t in await client.list_tools()]
        total = 0
        for c in (await client.call_tool('list_tool_categories', {})).data['categories']:
            total += len((await client.call_tool('list_category_tools', {'category': c['name']})).data['tools'])
        print('entry', len(names), 'categorized', total, 'registered', len(names) + total)
asyncio.run(main())
EOF
```

结果：入口 4（`call_tool`、`connect`、`list_category_tools`、`list_tool_categories`），分类 73（connection 2、equipment 11、equipment_groups 7、library 20、projects 10、canvas 9、workflow 12、node 2），注册合计 **77**。`docs/api/inventory.json` 的 `mcp.local` 为 73 条，与分类口径一致；`scripts/api_inventory.py:96-111` 只按分类列举，入口工具不进快照。

其他核对：

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 退役路由 | `grep -rn "relocate" astrophoto/` + `inventory.json` 的 `assets` 分组 | 只剩 `POST /storage/{locations/{id},data-root}/relocate` 与 `astrophoto/storage/lifecycle.py` 内部方法；`POST /assets/{id}/relocate` 不存在 |
| 私有前缀 | `astrophoto/host/bootstrap.py:29`、`astrophoto/api/routes.py:84-104` | 前缀 `f"/astrophoto-instance/{uuid4()}"`；镜像除 `mcp` 分组与 `/canvas/socket`；校验 `direct_local_request` + `X-AstroPhoto-Agent: 1` + 单值 `X-AstroPhoto-Runtime-ID`，否则 403 |
| 错误封装 | `astrophoto/api/errors.py:7-13`、`astrophoto/core/errors.py:8-12` | 响应 `{error:{code,message,details?},request_id}`；`StorageError` 只有 `code`/`details` |
| `version` 工具 | `mcp/src/astrophoto_mcp/tools/status.py:18-20` | 返回 `{"name":"astrophoto-mcp","version":<MCP 包版本>}`；扩展版本在 `astrophoto/system/status.py:72` 的 `extension` |
| 幽灵错误码 | `grep -rn FRAME_TYPE_REQUIRED`（排除报告） | 仅 `docs/api/mcp/contracts.md:111` 一处，已删 |
| 导入状态路径参数 | `astrophoto/assets/imports/routes.py:63` | `RouteSpec("GET", "/library/catalog-import/{id}", …)` |

## 5. 验证

| 命令 | 结果 |
| --- | --- |
| `uv run python scripts/render_api_reference.py` | 输出「Rendered HTTP routes and MCP input/output schemas」；仅 `routes.md` 标题行变化，`inventory.json` 的 md5 不变 |
| `uv run pytest tests/packaging/test_api_inventory.py tests/packaging/test_document_navigation.py -q -p no:cacheprovider` | **11 passed**（改动前后各跑一次；改动前基线单跑 `test_rendered_reference_is_up_to_date` 为 1 passed） |
| `git status --porcelain docs/api scripts` | 仅 6 个文件（5 个 docs 页 + `scripts/render_api_reference.py`），无新增/删除文件 |
| `git diff --numstat docs/api scripts` | `README.md` 19/3、`http/README.md` 1/1、`http/examples.md` 2/0、`http/routes.md` 1/1、`mcp/contracts.md` 3/3、`render_api_reference.py` 1/1 |

未运行：后端/集成/MCP 测试、`pnpm` 相关检查、`scripts/api_inventory.py --output`（未重算快照）、真实宿主 8188。

## 6. 未覆盖

1. **私有实例前缀只做静态核对**：未启动宿主验证镜像路由实际可达与 403 分支；`X-AstroPhoto-Agent`、`X-AstroPhoto-Runtime-ID` 的浏览器侧来源未核对。
2. **`inventory.json` 未重新生成**：149/134 与 73 的计数来自现行快照与实际注册函数，未跑 `api_inventory.py --output` 复核 `$defs`/Schema 层。
3. **MCP 分页与确认句柄未核**：`contracts.md` 中续页、确认句柄、256 条取消记录等描述按任务要求保持原文，未做代码级核对（D2）。
4. **`mcp/examples.md` 与 `http/contracts.md` 未逐条核对**：两份手写页共 850 余行只按 `report-01-docs-api.md` 的机器核对结论采信（149 路由状态码、73 工具行、示例入参 Schema），本轮未重跑脚本。
5. **未跨 lane 收口**：`docs/architecture/diagnostics.md:7`、`docs/development/standardization.md:23` 的 `StorageError.message` 表述仍在（D8）；`docs/domains/storage.md:81` 的引用导入叙述不在本 lane。
6. **未改 `report-03.md`**，未运行汇总流程。

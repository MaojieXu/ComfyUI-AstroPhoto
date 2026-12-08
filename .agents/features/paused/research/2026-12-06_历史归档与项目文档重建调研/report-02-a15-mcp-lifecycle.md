# report-02（A15）：MCP 内置生命周期归档核查

## 0. 元信息

| 项 | 值 |
| --- | --- |
| 调查日期 | 2026-12-06 |
| 实际模型 | 本子 Agent 无法从会话内自证运行标识。本项目第一轮记录的执行标识为 `PI_PROVIDER=opencode-go`、`PI_MODEL=deepseek-v4.1-flash`、`PI_REASONING_LEVEL=high`（`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-01.md:8`）。若本轮相同，则**实际是 V4.1 Flash + high，不是提示词假定的非 flash「DeepSeek V4.1 High」**；该差异由主 Agent 最终确认并在其汇总中披露。 |
| git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（`Update AstroPhoto workspace`），分支 `main` |
| 工作树已有改动（**不属于本轮**） | `D .agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`（6 项删除）；`?? .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`；`?? .agents/features/archive/2026-12-05-01-standardization/`；`?? .agents/skills/feature-lifespan/` |
| 本轮写入 | 本报告（子 Agent 产物路径）＋ `.agents/features/archive/completed/feature/2026-12-05_MCP内置生命周期/log.md`（新建目录与文件）。未改 `docs/`、代码、其他归档、其他 Feature；未做 git 写操作；未运行 pytest/构建 |
| 证据性质 | 全部为静态阅读与存在性核对。**任何「通过」均为源文件当时的记录，本轮未复跑**；不含运行验证、不含用户验收 |

### 0.1 实际读取清单

| 文件 | 行数 | 读取深度 |
| --- | --- | --- |
| `AGENTS.md`（根 + `custom_nodes/ComfyUI_AstroPhoto/AGENTS.md`） | — | 全文（系统提供） |
| `.agents/skills/feature-lifespan/SKILL.md` | 102 | 全文 |
| `.agents/features/2026-12-06_…调研/log.md` | 93 | 全文 |
| `.agents/features/2026-12-06_…调研/guide_prompt-phase-02.md` | 23 | 全文 |
| `.agents/features/2026-12-06_…调研/report-01.md` | 305 | 全文（分两段读完） |
| `.agents/features/2026-12-06_…调研/report-01-archive-late.md` | 274 | mcp-lifecycle 相关段（§2.6、映射表 M-32/M-33/M-34、D-07、§§5–6 结论段）＋上下文 |
| `.agents/features/archive/2026-12-05-02-mcp-lifecycle/PRD.md` | 43 | 全文 |
| `…/PLAN.md` | 24 | 全文 |
| `…/DEV.md` | 111 | 全文 |
| `…/TEST.md` | 31 | 全文 |

代码核对范围（按任务指派）：`astrophoto/host/mcp_runtime.py`（全文 175 行）、`mcp/src/astrophoto_mcp/**`（结构 + `server.py`、`config.py`、`discovery.py`、`api/http.py`、`runtime/task_origins.py` 定点）、`docs/integrations/mcp.md`（全文 29 行）、`docs/development/publishing.md`（全文 36 行）；交叉核对 `docs/product/requirements.md`、`docs/product/场景/*.md`、`docs/README.md`、`docs/development/testing.md`、`docs/architecture/{ownership,frontend,diagram}.md`、`docs/api/README.md`、`astrophoto/host/{extension,bootstrap}.py`、`astrophoto/api/routes.py`、`mcp/pyproject.toml`、`mcp/README.md`、`benchmark/README.md`、`git ls-tree/show`。

## 1. 重点一：stdio 双包 → 内置 HTTP 单包的翻转原因与时间

### 1.1 翻转链条（按记录顺序）

| 序号 | 决定 | 证据 | 说明 |
| --- | --- | --- | --- |
| F1 | 版本共同发布，卸载 Extension 一并卸载 MCP | `DEV.md:30` | 转折起点：MCP 与扩展生命周期对齐 |
| F2 | 共用 ComfyUI 宿主 Python，替代独立环境 | `DEV.md:32`；`PRD.md:22` | 独立环境的必要性消失 |
| F3 | MCP 作为 Extension 内置组件，**不单独发布或安装 MCP 包** | `DEV.md:34`；`PRD.md:28` | 双包发行被否决；同条注明「现有双包发布、依赖管理和 Agent 启动需重新设计」 |
| F4 | 依赖缺失时运行时自动安装 | `DEV.md:36` | **随后被 F5 取代** |
| F5 | 依赖列入 Extension 依赖，随正常安装 | `DEV.md:42`；`PLAN.md:20` | 取代 F4；不提供离线安装材料 |
| F6 | **选本机 HTTP，服务随 AstroPhoto 启停，替代客户端启动 stdio** | `DEV.md:38`；`PRD.md:23`；`PLAN.md:5,11` | 进程模型翻转的落点 |
| F7 | 固定默认端口、单实例、占用不切换 | `DEV.md:44,50,52`；`PRD.md:27` | 与单实例绑定配套 |
| F8 | 固定操作启动它的宿主，不提供跨实例发现与切换 | `PRD.md:26` | 与旧「目标发现」方案决裂 |
| F9 | 增加随机实例路由与运行身份确认，清理旧发现与 stdio 入口 | `DEV.md:102`；`TEST.md:29` | 翻转后的收尾加固 |

**翻转原因（记录中的显性理由与可验证的效果，未做推断性归因）**：MCP 与扩展共用宿主与版本（F1–F3）后，独立包与独立进程不再有存在理由；改为宿主内 HTTP 使 MCP 随宿主启停（F6）、目标唯一（F8），并避免客户端各自启动进程。归档未记录被否决方（每客户端配置 stdio 命令）的更多理由，此项属**记录缺口**，不在本轮补写。

### 1.2 时间

| 事项 | 时间 | 证据 |
| --- | --- | --- |
| Feature 创建 | 2026-12-05（目录名 `2026-12-05-02-mcp-lifecycle`） | 目录名；`PRD.md:3-5` |
| 决策序列 F1–F9 | 2026-12-05（`DEV.md` 未记时刻，按记录顺序排列；本报告不虚构更细时间） | `DEV.md:30-107` |
| 代码首次落地 | 2026-12-05 | `git log --diff-filter=A -- astrophoto/host/mcp_runtime.py` → `c31ebf0 2026-12-05 Backup local workspace on 12-05` |
| 归档目录进入 Git | 2026-12-05 | `git log --diff-filter=A -- …/PRD.md` → `55608b0 2026-12-05` |
| 文档固化与联调记录 | 2026-12-05（`55608b0`）至 2026-12-06（`d9807ba`） | `git log -- docs/integrations/mcp.md` |

结论：决策与实现在**同一天（2026-12-05）**完成，属「同日翻转＋落地」，不存在长周期过渡；对上游架构设计的否决点见 `report-01-archive-late.md:238`（`2026-12-04-01` 的 MCP `clients/` 树与双包）。

### 1.3 翻转的代码事实（静态核对）

| 断言 | 证据 | 结果 |
| --- | --- | --- |
| 固定 MCP 端口 8765 | `astrophoto/host/mcp_runtime.py:18`（`MCP_PORT = 8765`）、`:19`（`MCP_URL`） | 成立 |
| Extension 加载后启动监听 | `astrophoto/host/extension.py:77-78`（构造）、`:91`（`await runtime.mcp.start()`） | 成立 |
| 宿主关闭释放监听 | `astrophoto/host/extension.py:116`（`await runtime.mcp.close()`）；`mcp_runtime.py:141-150` | 成立 |
| 无独立包元数据/CLI 入口 | `mcp/pyproject.toml` 全文仅 `[tool.pytest.ini_options]`，无 `[project]`/`[project.scripts]`；`mcp/src/` 无 `__main__.py` | 成立 |
| 依赖随扩展声明 | 根 `pyproject.toml:13-23`（`fastmcp==4.2.0` 等 10 项）、`requirements.txt:1-10` | 成立 |
| 旧 stdio/发现入口已移除 | `docs/integrations/mcp.md:29`；`grep stdio` 在 `mcp/src`、`astrophoto/` 无命中 | 成立（`discovery.py` 现为工具分类渐进披露，不是跨实例目标发现；见 §2.4） |
| 随机实例路由 + 身份头 | `astrophoto/host/bootstrap.py:28-29`（`runtime_instance_id`、`mcp_route_prefix=/astrophoto-instance/{uuid4()}`）；`extension.py:78`；`mcp/src/astrophoto_mcp/api/http.py:19-20,114-122`；`astrophoto/api/routes.py:84` | 成立 |
| 状态/重试接口 | `mcp_runtime.py:155-176`（`GET /mcp`、`POST /mcp/retry`，`auth="public"` + 内部 `direct_local_request` 校验）；前端 `frontend/src/api/mcp.ts:7,20` | 成立 |

## 2. 重点二：8765 端口、单实例与进程模型

| 维度 | 实现事实 | 文档状态 |
| --- | --- | --- |
| 端口固定值 | `mcp_runtime.py:18` `MCP_PORT = 8765`；`:19` `http://127.0.0.1:8765/mcp` | `docs/integrations/mcp.md:9` 已写明 8765 与「不自动切换端口」 |
| 绑定地址 | `mcp_runtime.py:102-104` 显式 `bind(("127.0.0.1", MCP_PORT))`，`listen(SOMAXCONN)`；uvicorn 直接接管该 socket | 一致（`mcp.md:9`「仅允许直接本机请求」） |
| 单实例 | `mcp_runtime.py:100-101` `SO_EXCLUSIVEADDRUSE`（Windows）+ 固定端口；重复 `start()` 由 `_lock` 与 `_task` 短路（`:82-86`） | 一致（`PRD.md:27`、`mcp.md:9`） |
| 端口冲突 | `mcp_runtime.py:111` `OSError` errno ∈ {98,48,10048} → `PORT_IN_USE`；`:115-118` 失败态含 `message`，依赖缺失另给 Windows 修复命令（`_powershell_repair_command`，`:26-33`） | 一致（`mcp.md:9`「记录失败状态，不阻止其他功能」） |
| 进程模型 | MCP 无独立进程：随 Extension `on_load` 在宿主进程内起 uvicorn Server 任务（`mcp_runtime.py:105-108`），`capture_signals = nullcontext` 避免抢占宿主信号 | 一致（`mcp.md:7,9`；`mcp/README.md:3`） |
| 本机边界 | `LocalOnly.__call__`（`mcp_runtime.py:37-54`）：Host 必须恰为 `127.0.0.1:8765`、拒绝 `Origin`/`Forwarded`/`X-Forwarded-*`/`Sec-Fetch-Site`、对端必须回环 | 一致（`mcp.md:9`）；具体实现文档未展开 |
| 宿主绑定（不可跨实例） | 内嵌服务回宿主经实例前缀 + `X-AstroPhoto-Runtime-ID`（`api/http.py:19-20,114-122`；`astrophoto/api/routes.py:84-90`） | `mcp.md:9` 描述方向正确；**镜像路由与头规则在 `docs/api/http` 无专文**（`report-01.md:213` CON-12） |
| 数据根未就绪 | `extension.py:73-75` `ready_root()` 仅当 `lifecycle.view()` 状态为 `ready` 才返回根；否则日志落宿主 stderr（`mcp.md:24`） | 一致 |

## 3. 重点三：客户端兼容状态

| 客户端 | 源记录状态 | 证据 | 现行文档 | 本轮可复核性 |
| --- | --- | --- | --- | --- |
| Pi | 记录为「已实际连接并发现 4 个入口」（1.7） | `TEST.md:10`；`DEV.md:105` | `mcp.md:27` 统一写「五种客户端尚需逐项实测」 | **不可复核**：无留存产物；`.artifact/pi-astrophoto-smoke/` 不存在，`.artifact/` 未被 Git 跟踪；联调脚本已在 `d9807ba` 删除 |
| OpenCode | 同上（2.2.5） | `TEST.md:10` | 同上 | 同上 |
| Codex | 未实测 | `TEST.md:10,27`；`PRD.md:40` | 同上 | — |
| DeepSeek Harness | 未实测 | 同上 | 同上 | — |
| 腾讯 WorkBuddy | 未实测 | 同上 | 同上 | — |
| 五种客户端的 role / 断线 / 重连 | 均未完整验证 | `TEST.md:10,27`；`PRD.md:40` | `mcp.md:27` | — |
| 不可关联会话降级为「未知 Agent」 | 记录为已实现并测（两种协议） | `TEST.md:11,12`；`mcp.md:17` | `mcp.md:17` 已固化「2026-07-28 及更新协议不关联会话，`connect` 返回 `associated=false`」 | 代码路径存在（`runtime/connections.py`、`discovery.py:16`）；未复跑 |

净结论：客户端兼容是**本 Feature 唯一尚无任何可复核证据的方向**（真实宿主 UI 预览同属未验收，但有模拟测试记录）。现行文档对此保留了正确的未验证声明（`mcp.md:27`），不存在「文档宣称已验证」的过度声明。

## 4. 「双包」及同源残留表述清单（顺带核对）

判定列：**A** = 已有决定但 docs 未同步；**残留** = 同一翻转留下的措辞，需并入 A 的收口批次。

| # | 路径:行 | 现文（要点） | 与何冲突 | 判定 |
| --- | --- | --- | --- | --- |
| R1 | `docs/product/requirements.md:46` | 「现有**双包**发行与目标的差异及实现方案待本 Feature 完成」 | `publishing.md:3`「不单独发布或安装 MCP 包」；`PRD.md:28` | A-1 |
| R2 | `docs/product/requirements.md:48` | 链接文本「双包发布（目标文件 ../development/publishing.md）」 | 同上（链接文本过期，目标页已改名「Extension 发行」） | A-1 |
| R3 | `docs/product/requirements.md:60` | 「现有[双包发布]流程尚待按此目标调整」 | 同上 | A-1 |
| R4 | `docs/product/requirements.md:76` | P0「双包发行检查」 | 同上 | A-1 |
| R5 | `docs/README.md:16` | 导航「双包发布（目标文件 development/publishing.md）」 | 同上 | A-1 |
| R6 | `docs/development/testing.md:3` | 「发布门禁见[双包发布]」 | 同上 | A-1 |
| R7 | `docs/development/testing.md:11` | 打包契约列「双包边界」 | `publishing.md:18-24`（单构件） | A-1 |
| R8 | `docs/product/场景/项目初期.md:15-22` | 「已安装且版本一致…未安装或版本不一致时 Extension 自动尝试安装」「MCP 通过 pip 管理版本」 | `PRD.md:22,28-29`；`DEV.md:42`；`publishing.md:3` | A-2（**注意：此处不是「双包」字样，而是前置独立包＋自动安装模型；`report-01.md:189` CON-02 把它记作「双包」表述不准确，应更正为「独立包 + pip 自动安装」**） |
| R9 | `docs/product/场景/AstroPhoto 数据目录 生命周期.md:126` | 「**独立 MCP** 与 ComfyUI 使用同一个 Windows 用户」 | `PRD.md:28`（不再有独立 MCP 包） | A-4 |
| R10 | `docs/api/README.md:10` | 「[MCP 安装与连接]：进程启动和**目标发现**」 | `mcp.md:29`「跨实例目标发现实现已移除」 | A-5 |
| R11 | `docs/architecture/ownership.md:22` | 职责表「Agent 协议、**目标发现与固定**、工具…」 | 同 R10 | A-5 |
| R12 | `docs/architecture/ownership.md:37` | 「MCP `tasks.sqlite3` 只保存**自动发现模式**下导入任务来源」 | `runtime/task_origins.py:1,12` 实为「短任务号 → 接受它的存储」索引，无「发现模式」概念 | A-5 |
| R13 | `docs/api/README.md:5` | 「外部 Agent 使用**独立** MCP 服务」 | 语义可读作「另设服务」而非「独立包」，边界含糊 | A-5（低优先） |
| R14 | `mcp/src/astrophoto_mcp/config.py:1` | docstring「Configuration shared by the **CLI** and Python callers」 | 无 CLI 入口（`mcp/pyproject.toml` 无 scripts）；`grep -rn "CLI" mcp/src` 仅此 1 处 | A-6（代码注释，本轮不改） |
| R15 | `benchmark/README.md:5,11,21` | 指示运行 `benchmark/checks/pi_astrophoto.py`、`pytest benchmark/checks/test_pi_astrophoto.py` | 该目录已在 `d9807ba` 删除（`git show --stat d9807ba -- benchmark` 显示 3 个文件 −412 行）；`git ls-tree -r d9807ba benchmark` 仅剩 `README.md` | A-7（跨范围，直接破坏 `TEST.md:13` 证据链） |

正确侧（无需修改，供对照）：`docs/integrations/mcp.md:7,29`、`docs/development/publishing.md:3,30`、`docs/product/场景/AstroPhoto MCP 生命周期.md:9`、`docs/architecture/diagram.md:14`、`docs/architecture/frontend.md:13`、`mcp/README.md:3`。

## 5. 源 → 功能点 → 处置映射表

| 源（`2026-12-05-02-mcp-lifecycle`） | 功能点 | 现行落点 | 判定 |
| --- | --- | --- | --- |
| `PRD.md:22,28-29`；`DEV.md:32-34,42` | 交付形态：内置单包、共用宿主 Python、依赖随扩展 | `publishing.md:3,18-24,30`；`mcp.md:7`；`pyproject.toml:13-23`；`mcp/pyproject.toml` | D-1 |
| `PRD.md:23,25`；`PLAN.md:11,13` | 宿主加载即启动 HTTP、失败不阻塞、面板重试 | `mcp_runtime.py:84-124,155-176`；`extension.py:84-93`；`mcp.md:9` | D-2 |
| `PRD.md:26,27,40`；`DEV.md:44-52` | 固定 8765、单实例、不自动切换、绑定所属宿主 | `mcp_runtime.py:18,100-111`；`mcp.md:9` | D-3 |
| `PRD.md:24,36`；`DEV.md:84-96,107` | 状态点绿/红/灰 + 可操作悬停详情 + 重试 | `McpIndicator.tsx`、`useStatusPopover.ts`、`api/mcp.ts`；`frontend.md:13` | D-4（交互设计与用户复核有记录；真实宿主预览未验收 → C-3） |
| `PRD.md:31-33`；`PLAN.md:12` | 多连接 / `connect(role)` / 未知 Agent / 不可关联会话不误归属 | `server.py:24,41-50`；`discovery.py:16`；`runtime/connections.py`；`mcp.md:15-17` | D-5 |
| `PRD.md:29,30` | 可复制配置指引、不自动写客户端配置、不提供主动断开 | `mcp.md:19`；无断开接口 | D-6 |
| `DEV.md:36` → `DEV.md:42`；`PLAN.md:20` | 「运行时自动安装依赖」被取代 | `DEV.md:42`；`publishing.md:3`；`mcp_runtime.py:111-118`（仅给修复命令） | D-7（已放弃/被取代，有记录） |
| `DEV.md:102`；`TEST.md:29` | 随机实例路由 + 运行身份确认；随机路径非认证 | `bootstrap.py:28-29`；`api/http.py:19-20,114-122`；`mcp_runtime.py:164-165` | D-8 |
| `PRD.md:34,40`；`TEST.md:10,27` | 五客户端兼容 | `mcp.md:27`（保留未验证声明） | B-1 / C-1 |
| `PRD.md:41`；场景页 `:12,47` | 更新/卸载期间运行中服务与共享依赖 | 无实现（`mcp_runtime.py` 仅 start/close/retry） | B-2 |
| `PRD.md:42`；`TEST.md:15,28` | 真实 Manager 安装/升级/卸载验收 | 未执行 | B-4 |
| `PRD.md:39`；场景页 `:23` | 数据目录初始化失败时 MCP 的呈现与恢复 | `ready_root`（`extension.py:73-75`）只影响日志落点；`snapshot()`（`mcp_runtime.py:69-75`）无存储状态字段 | B-5 |
| `PRD.md:28`；`DEV.md:34` | 「不再双包」决定 | 见 §4 R1–R8、R9–R14 | A-1…A-7 |
| `TEST.md:6-15,17-22` | 验收场景与通过数字 | 本归档 log S1–S7 | C-2 / C-3 |
| `DEV.md:109-111` | 用户确认保留未完成事项并归档 | 本归档 log「当前状态」「关键变化」 | D（Feature 级） |
| `PLAN.md:9-14` | 六步实施顺序 | 第 1–5 步完成；第 6 步（真实客户端与发行验收）未完成 | B-1/B-4 |
| 内部层次（`DEV.md:99`） | `protocol/ api/ operations/ tools/ runtime/` | 后续 `2026-12-05-03-library-integration` 二次重构（`report-01.md:203` M-38、`standardization.md:130`） | 已被取代，属后续 Feature 职责 |

## 6. A 类清单：已有决定但 docs 未同步

| # | 事项 | 决定证据 | 未同步位置 | 建议动作（本轮未执行） |
| --- | --- | --- | --- | --- |
| A-1 | 「双包」称谓 7 处 | `PRD.md:28`；`DEV.md:34`；`publishing.md:3,30` | `requirements.md:46,48,60,76`；`README.md:16`；`testing.md:3,11` | 统一为「Extension 单包发行」，`requirements.md` 的「待完成」改为「已内置，剩余为 Manager 与客户端验证」（与 B-3 交叉） |
| A-2 | `项目初期.md` 仍是「独立包 + pip 自动安装 + 版本一致检测」 | `PRD.md:22,28-29`；`DEV.md:42` | `项目初期.md:15-22` | 按现行实现重写该节；同时更正 `report-01` CON-02 对该文件的「双包」定性 |
| A-3 | mcp-lifecycle 场景页 3 处「待确定」已被实现 | `PRD.md:24-27`；`DEV.md:44,102` | 场景页 `:17`（端口与地址展示）、`:25`（宿主身份确认）、`:11`（依赖不完整的提示与修复） | 回填 8765（`mcp_runtime.py:18`）、随机实例路由与身份头（`bootstrap.py:28-29`、`api/http.py:19-20`）、Windows 修复命令（`mcp_runtime.py:36-45`）；UI 呈现方式仍属 B-5 |
| A-4 | 「独立 MCP」称谓 | `PRD.md:28` | `数据目录 生命周期.md:126` | 改为「内置 MCP」 |
| A-5 | 「目标发现/自动发现模式」措辞 | `mcp.md:29`（已移除） | `api/README.md:5,10`；`ownership.md:22,37` | 改为「绑定所属宿主」/「导入任务来源索引」；`ownership.md:37` 措辞需按 `runtime/task_origins.py:1,12` 重写 |
| A-6 | 代码 docstring 残留「CLI」 | 无 CLI 入口（`mcp/pyproject.toml`） | `mcp/src/astrophoto_mcp/config.py:1` | 删除「CLI」措辞（代码改动，需另批授权） |
| A-7 | `benchmark/README.md` 引用已删除脚本 | `git show --stat d9807ba -- benchmark`（3 文件 −412 行） | `benchmark/README.md:5,11,21` | 删除该 3 处引用或恢复脚本；跨本 Feature 范围，需主 Agent 决定归属 |

说明：A-3 与 B-5 交叉（「端口/地址如何呈现」已有实现可回填＝A-3；「界面如何展示地址与目录状态」仍是设计判断＝B-5）。A-1 与 B-3 交叉（「改称谓」是 A；「requirements 的目标/现状双栏怎么收口」是 B）。

## 7. B 类清单：确需用户选择

| # | 事项 | 证据 | 影响 | 可选方案 | 建议 |
| --- | --- | --- | --- | --- | --- |
| B-1 | 五客户端兼容验证是否现在执行、范围如何 | `TEST.md:10,27`；`PRD.md:34,40`；`mcp.md:27` | 决定「MCP 生命周期」能否从「未验收」转正；影响产品页与集成页的措辞 | A 立即实测 Codex/DHS/WorkBuddy 并回填 `mcp.md` 与场景页；B 保留未验证声明，仅在 `mcp.md` 注明「Pi 1.7 / OpenCode 2.2.5 曾记录连接发现（产物不可复核）」；C 降级为「仅支持 Streamable HTTP 客户端」的显式声明 | B 立刻做（零风险、纠正信息不对称）＋A 排期；不建议 C（会缩窄既有承诺） |
| B-2 | Extension 更新/卸载期间运行中服务与共享依赖如何处理 | `PRD.md:41`；场景页 `:12,47`；`mcp_runtime.py` 无 update/uninstall 逻辑 | 卸载/升级路径当前只依赖宿主重启；用户按场景页会期待自动处理 | A 明确「更新/卸载需重启宿主，不实现热更新」并写入 `mcp.md`；B 实现运行中停止/清理与依赖保护；C 维持未决并标注 | A（成本最低且与现有实现一致） |
| B-3 | `requirements.md` 的「双包→单包」叙事如何收口 | `requirements.md:46,60,76`；`report-01.md:266` DEC-02（第一轮未决，本轮仍未找到用户决定） | 决定改 7 行称谓还是重写需求状态段 | A 全面改写为「已内置，剩余为 Registry/Manager 与客户端验证」；B 保留「目标/现状」双栏并标注已完成项 | A（与 A-1/A-2 同批做，减少二次改动） |
| B-4 | 是否安排真实 Manager 安装/升级/卸载验收 | `TEST.md:15,28`；`PRD.md:42`；`publishing.md:34`（同样声明需目标环境验证） | 发行链路的最后一个未验证环；影响 `publishing.md` 与 `requirements.md:60` 的措辞 | A 在目标环境执行并记录；B 明确「由用户按发行说明自行验证」并写入文档 | 需用户提供环境后再定；文档侧先把「未验证」写实（低成本） |
| B-5 | 数据目录未就绪/初始化失败时 MCP 的呈现方式与地址展示 | `PRD.md:39`；场景页 `:17,23`；`mcp_runtime.py:69-75`（`snapshot()` 无存储字段） | 决定是否在状态接口增加存储状态字段（改契约）或仅在文案层面提示 | A 扩展 `/mcp` 状态返回存储状态（改 API 契约 + 前端）；B 仅用现有 `storage` 状态接口在前端组合，MCP 状态不变；C 维持未决 | B（不改 MCP 契约，前端已有开库状态可复用）；A 若产品要求单点呈现 |

## 8. C 类清单：证据不足需继续调查

| # | 事项 | 现有证据 | 缺口 | 下一步 |
| --- | --- | --- | --- | --- |
| C-1 | 「Pi 1.7 / OpenCode 2.2.5 已连接并发现 4 个入口」 | 仅 `TEST.md:10`、`DEV.md:105` 的叙述 | 无留存产物；`.artifact/pi-astrophoto-smoke/` 不存在；`.artifact/` 未被 Git 跟踪；脚本 `benchmark/checks/*` 已在 `d9807ba` 删除 | 若要复原证据须重跑（需外部模型与授权）；否则在文档中降级为「历史记录，无法复核」 |
| C-2 | 组件测试最终计数（16 还是 18 passed） | `TEST.md:8`（16）与 `TEST.md:31`（18）同文件互相矛盾 | 未复跑；`tests/packaging` 26、`mcp/tests` 363 等数字同样只有原记录 | 复跑 `pnpm -C frontend test` 与 `uv run pytest -c mcp/pyproject.toml mcp/tests` 后以实测替换（本轮禁止运行，未做） |
| C-3 | 真实宿主界面预览（状态点/悬停/重试） | `TEST.md:9,31`；`mcp.md:27`；`DEV.md:107`（用户曾复核交互行为） | 归档同时存在「用户已确认交互」与「UI 预览未完成」两种陈述；具体哪一次是真实宿主验证无法从记录判定 | 由用户在真实宿主预览后确认；在此之前按「未验收」处理 |
| C-4 | `ownership.md:37`「自动发现模式」的确切所指 | `runtime/task_origins.py:1,12`（短任务号 → 存储/身份的索引） | 无法判定该词是否指已移除的跨实例发现，还是仅措辞随意 | 由文档重建时按实现重写；本报告按「措辞过期」记入 A-5，未断言 |
| C-5 | 数据根未就绪时 MCP 的日志与状态组合是否与 `mcp.md:24` 完全一致 | `extension.py:73-75`；`mcp.md:24` | 未在真实宿主观察两种状态切换 | 与 C-3 同批做 |

## 9. D 类清单：已明确完成或已放弃

| # | 事项 | 决定/完成证据 | 代码事实 | 结论 |
| --- | --- | --- | --- | --- |
| D-1 | MCP 交付形态＝Extension 内置单包、共用宿主 Python、依赖随扩展 | `PRD.md:22,28`；`DEV.md:32-34,42`；`publishing.md:3,30` | `mcp/pyproject.toml` 无 `[project]`；`pyproject.toml:13-23`；`requirements.txt` | 完成 |
| D-2 | 宿主加载即启动 HTTP；失败不阻塞；面板可重试 | `PRD.md:23,25`；`PLAN.md:11`；`mcp.md:9` | `extension.py:77-93`；`mcp_runtime.py:84-124,155-176` | 完成 |
| D-3 | 固定 8765、单实例、不自动切换、绑定所属宿主 | `PRD.md:26,27`；`DEV.md:44-52` | `mcp_runtime.py:18,100-104,111` | 完成 |
| D-4 | 面板状态点 + 可操作悬停详情 + 重试 | `PRD.md:24,36`；`DEV.md:84-96,107` | `McpIndicator.tsx`、`useStatusPopover.ts`、`api/mcp.ts:7,20`；`frontend.md:13` | 完成（界面验收另见 C-3） |
| D-5 | 多连接、`connect(role)`、未知 Agent、不可关联会话不误归属 | `PRD.md:31-33`；`PLAN.md:12` | `server.py:24,41-50`；`discovery.py:16`；`runtime/connections.py`；`mcp.md:15-17` | 完成 |
| D-6 | 可复制配置指引；不自动写客户端配置；不提供主动断开 | `PRD.md:29,30` | `mcp.md:19`；无断开接口 | 完成 |
| D-7 | **放弃**「依赖缺失时运行时自动安装」 | `DEV.md:36` → `DEV.md:42`（取代）；`PLAN.md:20` | `mcp_runtime.py:111-118` 仅生成修复命令 | 已放弃（有取代记录） |
| D-8 | 随机实例路由 + 运行身份确认；随机路径不作认证 | `DEV.md:102`；`TEST.md:29` | `bootstrap.py:28-29`；`api/http.py:19-20,114-122`；`mcp_runtime.py:164-165` | 完成 |
| D-9 | **放弃**独立 MCP 包发布（wheel/sdist、PyPI、GitHub Release）、客户端启动 stdio、跨实例目标发现与切换 | `PRD.md:23,26,28`；`DEV.md:34,38`；`publishing.md:30`；`mcp.md:29` | `mcp/pyproject.toml`；`grep stdio` 无命中 | 已放弃（各有决定记录） |
| D-10 | Feature 级归档决定：用户确认保留未完成事项并归档 | `DEV.md:109-111`（2026-12-05） | — | 已归档（本轮按 feature-lifespan 重建为 `archive/completed/feature/…`） |

## 10. 归档摘要（已建）

- 目标：`.agents/features/archive/completed/feature/2026-12-05_MCP内置生命周期/log.md`（新建目录，无同名冲突：`ls .agents/features/archive/completed` → 不存在）。
- 判定依据：D-1…D-9 均为「用户决定已实现 + 代码事实」或「有明确取代记录的放弃」；`DEV.md:109-111` 另有用户确认归档的决定。R2/R3 的未完成部分在 log「当前状态·未完成事项」逐条保留，未标为通过。
- 章节：标题／当前状态（状态·范围·实际结果·未完成事项 6 项）／当前需求 R1–R4／方案与决策（20 条，含时间与依据行号）／验收场景 S1–S7（验证方式 + 原记录 + 本归档静态核对 + 未覆盖）／影响文件（源→目标 12 行映射）／关键变化（2026-12-05 历史 8 条 + 2026-12-06 归档日 1 条）。
- 源文件未删除、未移动（本轮只新增日志）。旧目录 `archive/2026-12-05-02-mcp-lifecycle/` 仍留在原位，删除由主 Agent 决定（见 §11）。

## 11. 逐文件「删除候选」判定

| 源文件 | 行数 | 判定 | 理由与保留原因 |
| --- | --- | --- | --- |
| `archive/2026-12-05-02-mcp-lifecycle/PRD.md` | 43 | **部分覆盖** | 已提取：R1–R4（`log` 当前需求，含未细化的验收条件）、20 条决策中的 19 条、待确认事项 5 项。保留原因：①它是「决策前原始措辞」与 R1/R2「验收条件待明确」状态的唯一原文，`log` 为摘要；②`PRD.md:35` 关于「本 Feature 独立于数据目录 Feature、集成时重新核对契约」的协作约束在 `log` 中未逐字保留；③`log` 以行号引用源文件，删除后引用不可达。建议在 A 类文档收口完成后重评 |
| `archive/2026-12-05-02-mcp-lifecycle/PLAN.md` | 24 | **部分覆盖** | 已提取：方案一句话（`PLAN.md:5`）、六步实施顺序→S1–S7、`PLAN.md:18-22` 需进一步设计 5 项。保留原因：`PLAN.md:19-21` 的过程性设计约束（会话版本兼容、无法观测断开、数据目录状态契约「沿用数据目录 Feature 最终契约」）在现行 docs 只剩结果描述，无设计依据；B-2/B-5 的决策仍需引用这段 |
| `archive/2026-12-05-02-mcp-lifecycle/DEV.md` | 111 | **部分覆盖** | 已提取：20 条决策（含 F4→F5 取代链）、实施落点、六张进度表判断、归档交接。保留原因：`DEV.md:36`（被取代的自动安装方案）与 `DEV.md:30-34`（版本共发布的演进）是「为什么改」的唯一记录；`DEV.md:103` 记录了 `benchmark/checks/*` 的迁移动作，是 A-7/C-1 追溯链的一环 |
| `archive/2026-12-05-02-mcp-lifecycle/TEST.md` | 31 | **部分覆盖** | 已提取：10 行验证清单→S1–S7、未验证事项、两处计数矛盾（已记为 C-2）。保留原因：它是 363/26/16/18 passed 等数字的唯一记录（`log` 明确标注「未复跑」），且引用已在 `d9807ba` 删除的脚本（C-1），删除会切断证据链与残差风险的出处 |

合计：完全覆盖 0 / 部分覆盖 4 / 无法处置 0。**本报告未删除任何文件。**

## 12. 未覆盖项与残差风险

1. **未运行任何测试/构建/宿主**：`TEST.md` 的 passed 数字未复跑；§1.3 的「成立」均为源码存在性与形状核对。
2. **未读** `mcp/src/astrophoto_mcp/**` 全部 72 个 py 文件：只读 `server.py` 头部、`config.py`、`discovery.py`、`api/http.py`、`runtime/task_origins.py` 及目录结构；`tools/`、`operations/`、`protocol/` 未逐文件核（第一轮 `report-01-docs-api.md` 已做工具级核对，本轮不重复）。
3. **未核** `tests/integration/test_mcp_runtime.py`、`mcp/tests/**` 断言内容（仅确认存在）。
4. **`report-01-archive-late.md` 只读 mcp-lifecycle 相关段**，其余 Feature 段未复核（属其他子 Agent 范围）。
5. **时间精度**：`DEV.md` 无时刻，决策时间统一记为 2026-12-05，未据 Git 提交时刻反推单条决定时间。
6. **风险 R-a**：`benchmark/README.md` 引用已删除脚本（A-7）会使按 README 复验 MCP 客户端联调必然失败；该项跨本 Feature 范围，需主 Agent 分派。
7. **风险 R-b**：`benchmark/checks/*` 虽已从 HEAD 删除，但在 `c31ebf0` 中仍可检出（`git ls-tree -r c31ebf0 benchmark` 含 3 文件），故 C-1 的追溯**未完全丢失**；但 `.artifact/` 运行产物从未入库，不可恢复。
8. **风险 R-c**：若主 Agent 删除 §11 的 4 个源文件，`log` 中大量「`源:行号`」引用将不可达；建议先复制原文件内容或改为指向 Git 提交。
9. **风险 R-d**：`log` 把 Feature 记为 completed，而 R2/R3 客观未完成；若后续要求「completed 目录内不得有未完成需求」，需改判为 `paused`（`DEV.md:109-111` 的记录同时支持两种读法）。此判断留主 Agent/用户。

SELFAUDIT: 实际读 10 篇／要求 10 篇（AGENTS.md、SKILL.md、log.md、guide_prompt-phase-02.md、report-01.md、report-01-archive-late.md（mcp 段，非全文）、PRD/PLAN/DEV/TEST 4 篇；另加代码与 docs 交叉核对 12 处）；归档目录已创建（`.agents/features/archive/completed/feature/2026-12-05_MCP内置生命周期/log.md`）；分类 A 7 项 / B 5 项 / C 5 项 / D 10 项；删除候选：完全覆盖 0 / 部分覆盖 4 / 无法处置 0；未覆盖：mcp/src 全量 py 逐文件、mcp/tests 断言内容、其他 Feature 的 LATE 段、一切运行验证与真实宿主验证。
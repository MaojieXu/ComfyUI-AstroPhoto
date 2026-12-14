# 测试文档现状盘点（只读）

范围：`docs/development.md`、`docs/README.md`、`docs/modules/*.md`、`.agents/skills/*/SKILL.md`，并用 `pyproject.toml`、`src/frontend/package.json`、`tests/` 实际内容交叉核对。未修改任何文件。

## 1. `docs/development.md` 测试分层章节

### 1.1 章节骨架

| 段落 | 行号 |
| --- | --- |
| `## 常用命令` | 65-84 |
| `## 测试分层与验证责任` | 86-107 |
| `### 素材库与设备库测试入口` | 109-132 |
| `## 宿主验证` / `### 本机前端预览` | 134-167 |
| `### 宿主回归` | 169-182 |
| `## 新增或修改功能` | 184-235 |
| `### 门禁与人工审查` | 214-231 |
| `### 完成定义` | 233-235 |

### 1.2 分层表（development.md:88-96）

- 88：总则「按风险选择验证层，标明环境、测试替身、执行范围和实际结果；宿主、Siril、Desktop 或物理卷未参与时不得声称相应实机通过。」
- 90-96：五层表「层次 / 入口 / 可以证明 / 不能单独证明」
  - 92 单元：`tests/nodes/`、`tests/backend/`、`tests/mcp/`；MCP 用「内存 Client 和 HTTPX 替身」
  - 93 HTTP 集成：`tests/integration/` 非 host
  - 94 浏览器组件：`src/frontend/tests/`
  - 95 真实宿主 / 外部软件：`tests/integration/` 的 host 标记、`src/frontend/tests/host/`
  - 96 打包和契约：`tests/packaging/`、`scripts/api_inventory.py`
- 98-103：四条分层命令（nodes+backend / integration not host / packaging / mcp）
- 105：「节点测试……使用覆盖宿主 API 的窄 test double（`tests/conftest.py`）。……根 pytest 默认收集 nodes/backend/integration/packaging/mcp，真实 host 测试默认 skip，不扫描 `reference/`。」
- 107：契约变更须验证生产者与真实消费者；「Feature 的验收场景与一次性证据留在其 `log.md`，不放入长期规范。」

### 1.3 该章节声称的规则（归纳）

1. 五层命名固定，每层带「不能单独证明」的免责边界。
2. 层与入口一一映射到目录；`-m "not host"` 是唯一的层级开关。
3. 单一 fixture 说明点：`tests/conftest.py`（105）。
4. 测试替身 ≠ 真实宿主；不可把替身标记为实机通过。
5. 一次性证据归 Feature 的 `log.md`，长期文档不写验收记录。

### 1.4 同时存在的「第二套入口表」（development.md:111-122）

- 111：「先按方法和路径在[接口参考] (api/README.md)定位实现，再按下表选取行为测试；每行可独立运行 `uv run pytest -q <文件或节点>`。」
- 113-122：8 行「修改内容 / 测试入口 / 主要断言」，与 1.2 的分层表并列，形成第二张按业务而非按层的入口表。
- 124、126-132：`--junitxml=<路径>` 复现与 `tests/library_http_report.py` 路由观察器（129 命令）。

## 2. `docs/modules/*.md` 的「测试」行 / 章节

| 文件 | 行号 | 声称入口 |
| --- | --- | --- |
| `docs/modules/assets.md` | 87-89（`## 接口与验证边界`）、99（未验收「自动化覆盖见下方测试入口」）、**101-109** 代码与测试入口，**107** 测试行 | `tests/integration/test_photography_library.py`、`test_direct_import.py`、`test_catalog_pagination.py`、`test_unified_asset_removal.py`、`tests/backend/test_projects.py`、`tests/backend/test_managed_rename.py` |
| `docs/modules/diagnostics.md` | 124-126（兼容性「本期实际验证」）、136-139（状态表）、**142-150** 入口表，**150** 测试行 | `tests/backend/test_runlog.py`、`test_error_catalog.py`、`tests/integration/test_diagnostics.py`、`tests/mcp/runtime/logging/`、`tests/packaging/test_error_catalog_translations.py` |
| `docs/modules/equipment.md` | 52（内联「设备接口测试」）、59（未验收）、**61-68**，**66** 测试行 | `tests/integration/test_equipment_api.py`、`tests/integration/test_library_http_contracts.py`、`tests/integration/test_photography_library.py` |
| `docs/modules/frontend.md` | 48（i18n 校验）、62（最小检查 × dev.md#本机前端预览）、**73-80**，**80** 测试行 | `src/frontend/tests/components/`、`src/frontend/tests/host/`、`pnpm -C src/frontend typecheck`、`lint`、`test`、`check:build`、`check:proxy` |
| `docs/modules/frontend-components.md` | 无 | **无任何测试章节或测试行** |
| `docs/modules/frontend-design.md` | 155（仅 `check:design` 基线追踪） | 无测试入口表 |
| `docs/modules/mcp.md` | 39-47（`## 诊断与验证边界`）、55-62（未验收）、**64-70**，**70** 测试行、**73** 补充命令 | `tests/mcp/`、`tests/packaging/test_library_architecture.py`、`tests/packaging/test_contents.py`；73：「从仓库根执行 `uv run pytest tests/mcp`」 |
| `docs/modules/nodes.md` | 3（注册测试锁定）、173（宿主验收）、**175-180**，**180** 测试行 | `tests/nodes/test_registration.py`、`tests/nodes/`、`src/frontend/tests/components/ScientificNodes.test.ts` |
| `docs/modules/siril.md` | 25（链接 dev.md#测试分层）、**114**（第二次列出同一组测试并加注「后端、真实 HTTP、Vue Widget 交互和 ComfyUI 端到端证据」）、168-174、**174** 测试行 | `tests/backend/test_siril*.py`、`tests/integration/test_siril_api.py`、`src/frontend/tests/components/ScientificNodes.test.ts`、`src/frontend/tests/host/siril-host.mjs` |
| `docs/modules/storage.md` | 125（关闭场景「仍需分别验证」）、172（未验收）、**174-181**，**179** 测试行 | `tests/backend/test_storage_init.py`、`tests/integration/test_storage_api.py`、`tests/integration/test_storage_init.py`、`tests/integration/test_direct_import.py` |
| `docs/modules/workflow.md` | 3（「变化时应同步本文与相应 Schema、调用方和测试」）、**53**（「测试见 `tests/nodes/`、`tests/integration/` 和 `src/frontend/tests/host/`」）、72（未验收）、**74-81**，**79** 测试行 | `tests/integration/test_canvas_api.py`、`src/frontend/tests/host/canvas.test.ts`、`src/frontend/tests/host/workflowActions.test.ts`、`tests/mcp/domains/workflow/` |

共 12 个模块页：**10 个有「代码与测试入口」测试行**，`frontend-components.md`、`frontend-design.md` 没有。

## 3. `docs/README.md` 任务索引中与测试相关的条目

- 7-20「按任务进入」表：每行的第三列「主要落点与验证」直接列测试路径
  - 9：`tests/integration/test_photography_library.py`、`test_direct_import.py`
  - 10：`tests/integration/test_equipment_api.py`
  - 11：`tests/backend/test_storage_init.py`、`tests/integration/test_storage_api.py`
  - 12：`tests/nodes/`、`src/frontend/tests/components/`
  - 13：`tests/backend/test_siril*.py`、`tests/integration/test_siril_api.py`
  - 15：`tests/backend/test_runlog.py`、`tests/integration/test_diagnostics.py`
  - 16：`tests/mcp/`、`tests/packaging/test_library_architecture.py`
  - 17：`tests/integration/`、`tests/packaging/test_api_inventory.py`
  - 18：指向 `development.md#新增或修改功能`（「选择入口、跨边界检查与门禁」）
  - 19：`tests/packaging/`
- 24-36「知识所有者」：**27** 行把「测试分层」的所有权明确归 `development.md`；**36** 行「同一规则只在一处维护，其他页面链接到该小节」。
- 49：模块页只在状态表列未实现/候选/未验收。
- 84（文档维护）：页面改名时运行 `uv run pytest tests/packaging/test_document_navigation.py`。
- 99-103 跨模块待核对项：**103**「真实宿主、真实 Siril 界面、各 MCP 客户端与 Manager 装/卸……未执行即标未验收，不以自动化测试或历史记录代替。」

## 4. `.agents/skills/*/SKILL.md` 的测试要求

| 文件 | 行号 | 内容 |
| --- | --- | --- |
| `feature-lifespan/SKILL.md` | 70-73 | 「实施与测试阶段」：业务实现阶段**不写不跑测试**，测试统一到闭环阶段（72）；闭环阶段「补齐正常流程、失败和边界场景……运行项目全量测试及必需检查，在 `log.md` 记录执行范围、结果、失败和未覆盖项」（73） |
| 同上 | 113 | 归档第 1 步复述同一规则（「运行项目全量测试及必需检查」） |
| 同上 | 114-116 | 测试通过后才做独立只读审查；修复后「运行相关测试并请审查者复核」 |
| `http-develop/SKILL.md` | 10 | 「MCP 消费相关接口时，一并核对其公开 HTTP 调用及测试」 |
| 同上 | 15-16 | 实现「按操作复用已有层和测试」；交付时「对写入同时核对回执和回读……接口变化时检查生成参考页及契约测试」 |
| `http-develop/references/development-workflow.md` | 22-25 | 三层验证对照表（路由/请求 → `test_http_dispatch.py`；前端与 MCP 消费者 → 组件或 MCP 测试；注册与文档 → `test_api_inventory.py`、`test_library_architecture.py`） |
| 同上 | 27 | 「从项目独立 uv 环境运行 Python 验证，前端使用 pnpm。aiohttp 请求用例需要允许本机回环的环境。涉及宿主生命周期……记录具体环境和观察到的结果」+ 链到 `development.md#测试分层与验证责任` |
| 同上 | 44-45、61-62 | 可复制命令：`pnpm -C src/frontend exec vitest run tests/components/Library.test.ts`、`uv run pytest -q tests/integration/test_equipment_api.py::test_...`（含精确 `::node` 的用法） |
| `mcp-develop/SKILL.md` | 17 | 「运行 MCP 测试、工具 Schema/示例生成、错误/分页/取消/恢复路径……真实客户端连接和断开必须在对应客户端上单独验证，不能用内存 Client 代替」 |
| 同上 | 21 | `tests/packaging/test_library_architecture.py` 阻断 MCP 直接读写 SQLite |
| `comfy-frontend/SKILL.md` | 48 | 「标注过的测试替身只能算部分证据……源码通过和用例通过都不能代替渲染结果」 |
| 同上 | 73 | 文案改动「无需另跑测试」；节点/分类文案走 `scripts/siril_locales.py` + pytest |
| 同上 | 75-81 | 命令行：`typecheck`、`pnpm -C src/frontend exec vitest run tests/components/SourceSync.test.ts`、`check:design`（81 解释基线机制） |
| `agent-experience/SKILL.md` | — | **没有任何测试或验证要求** |

## 5. 重复、矛盾与缺失

### 5.1 重复陈述（同一规则多处维护）

1. **门禁命令集有 4 份**：`AGENTS.md:96-105`、`docs/development.md:69-82`（常用命令）、`docs/development.md:98-103`（分层示例）、`docs/development.md:216-227`（门禁）。其中 98-103 与 216-227 在同一文件内近乎逐行重复（nodes+backend / integration not host / packaging / mcp），只差 ruff 与前端项。
2. **业务测试入口有 3 份**：`docs/README.md:9-17` 第三列、各 `docs/modules/*.md` 的测试行、`docs/development.md:113-122` 的 8 行表。同一文件被反复列举，例如 `tests/integration/test_equipment_api.py` 同时出现在 `README.md:10`、`equipment.md:66`、`development.md:115`；`test_photography_library.py` 出现在 `README.md:9`、`assets.md:107`、`equipment.md:66`、`development.md:116,119`。
3. **`siril.md` 内部重复**：114 与 174 是同一组四个测试入口，只是一处加了「证据类型」注释。
4. **「未验收 → 自动化覆盖见下方测试入口」句式有 4 份**：`assets.md:99`、`equipment.md:59`、`storage.md:172`、`workflow.md:72`；而 `diagnostics.md:136-139` 改写为具体「部分执行」状态，颗粒度不一致。
5. **「测试替身不是实机」有 4 份**：`development.md:88`、`development.md:105`、`workflow.md:53`、`comfy-frontend/SKILL.md:48`（另 `mcp-develop:17`、「内存 Client 不能代替真实客户端」为第 5 份同构表述）。

### 5.2 互相矛盾

1. **门禁范围不一致**：`docs/development.md:222-226` 要求 `pnpm -C src/frontend test`、`check:build`、`check:proxy`；`AGENTS.md:96-105` 的前端命令只有 `build`/`watch`/`typecheck`/`lint`，**没有 `test`**，且 Python 侧只跑 `test_document_navigation.py` 而非 `tests/packaging/`。两边都自称「命令与验证」。
2. **「单元测试」定义与 MCP 层归属**：`development.md:92` 把 `tests/mcp/` 归为「单元」，但同一页 105 说 MCP 测试「使用进程内 Client、HTTPX MockTransport 及**回环 HTTP**」，而 93 把「真实请求解析」划给 HTTP 集成层；`mcp.md:73` 又称其为「回归」。三处对同一目录的层级定性不同。
3. **「唯一 fixture 出处」与代码不符**：`development.md:105` 只提 `tests/conftest.py`，但存在第二个 autouse fixture 文件 `tests/mcp/conftest.py:6-9`（`isolated_log_root`），文档未提。
4. **前端「一条命令跑测试」有两种说法**：`package.json:26` 的 `test` = `vite build && vitest run`；`development.md:84` 说「只需单项组件测试时用 `... exec vitest run tests/components/<file>`，避免重复构建」。两说并不冲突，但文档未说明 `test` 隐含一次完整 build（与 `check:build` 重复），容易让人以为 `build` 与 `test` 可省其一。

### 5.3 明显缺失

1. **fixture / 夹具位置没有系统性说明。** 实际存在但文档零处提及：`tests/mcp/conftest.py`（autouse 日志根隔离）、`src/frontend/tests/setup.ts`、`src/frontend/tests/host/fixtures.ts`、`tests/nodes/siril_schema.json`、`scripts/seed_equipment_fixture.py`、`scripts/generate_library_test_assets.py`（后者只在 `development.md:162-164` 的「本机前端预览」出现，不在测试章节）。
2. **没有说明如何「只跑某一层」的完整方法。** 98-103 只给了 colect 级命令；`-m "not host"` 是唯一层级开关说明。未说明 `tests/integration/` 内 host 用例的筛选粒度（文件级 vs marker 级）、也未说明 `tests/backend` 里靠环境变量而非 marker 跳过的用例。
3. **环境变量门控的用例完全没有文档。** 实际存在 `ASTROPHOTO_SIRIL_TEST_CLI`（`tests/backend/test_siril.py:63,143,202,267,343,675,706,722,945,968`）、`ASTROPHOTO_TEST_SECOND_VOLUME`（`tests/backend/test_storage.py`，见归档 XML 的 skip 消息），文档里只有 `COMFYUI_TEST_URL`（`development.md:174`）与 `ASTROPHOTO_BASELINE_WORKFLOW`/`ASTROPHOTO_MIGRATION_EVIDENCE`（176-177）。`development.md:105` 说「真实 host 测试默认 skip」，读者会误以为只有一种 skip 机制。
4. **`tests/host/` 目录无归属。** 存在 `tests/host/node_components_smoke.py`，不在 `pyproject.toml` 的 `testpaths`（只有 nodes/packaging/backend/integration/mcp），也不出现在任何文档中（`docs/` 内 5 处 `tests/host` 匹配全部是 `src/frontend/tests/host/`）。
5. **前端 host 测试脚本只文档化了一个。** `package.json:30-36` 有 `test:host`、`test:equipment-host`、`test:storage-host`、`test:siril-host`、`check:build`、`check:proxy`、`check:design`；`development.md:178-182` 只写 `test:host` / `test:host --nodes-2`（后者确实被 `src/frontend/tests/host/host-runtime.mjs:11` 支持），`siril.md:174` 提到 `siril-host.mjs` 却没有给出命令。
6. **「项目全量测试及必需检查」没有可执行定义。** `feature-lifespan/SKILL.md:73/113` 与 `AGENTS.md:89` 都要求跑「全量测试」，具体集合须由读者从 `development.md:216-227` 反推，而该集合与 `AGENTS.md:96-105` 不一致（见 5.2-1）。
7. **`frontend-components.md` 与 `frontend-design.md` 缺测试入口。** 前者涉及组件选型与禁止项，后者涉及视觉基线，都只有 `check:design` 一条（`frontend-design.md:155`），没有指向 `src/frontend/tests/components/` 或 `host/` 的入口行，与其余模块页格式不齐。
8. **`agent-experience/SKILL.md` 完全缺失验证要求**，而同族 `mcp-develop:17` 要求「工具 Schema/示例生成」与真实客户端验证；该类改动实际会落到 `tests/mcp/`。

## 6. 结论（6 行内）

1. **分层应只保留 `development.md#测试分层` 一处**：Python 五层（nodes/backend/mcp 单元、integration 非 host、host 标记、packaging 契约）+ 前端三层（`tests/components`、`tests/host` 脚本、`typecheck/lint/check:*`），每层写「入口、开关（`-m host` / 环境变量清单）、fixture 位置」。
2. **合并**：`development.md:98-103` 与 `216-227` 合成一份「门禁命令」；`AGENTS.md:96-105` 改为指向该处，消除 5.2-1 的分歧；`development.md:111-122` 的按业务入口表降级为「案例索引」，不再复述目录/层级语义。
3. **下沉**：每个 software/领域的测试入口只写在其模块页（`assets/equipment/siril/storage/workflow/mcp/nodes/diagnostics/frontend`），`docs/README.md:9-17` 第三列改为链接模块页，不再重列测试文件名。
4. **删除**：`siril.md:114`（与 174 重复）、4 处「自动化覆盖见下方测试入口」套话（`assets:99`、`equipment:59`、`storage:172`、`workflow:72`）统一成一句规则写在 `development.md`。
5. **补写**：fixture 清单（`tests/conftest.py`、`tests/mcp/conftest.py`、`src/frontend/tests/setup.ts`、`host/fixtures.ts`、`scripts/seed_equipment_fixture.py`）、环境变量表（`COMFYUI_TEST_URL`、`ASTROPHOTO_SIRIL_TEST_CLI`、`ASTROPHOTO_TEST_SECOND_VOLUME`、`ASTROPHOTO_BASELINE_WORKFLOW`、`ASTROPHOTO_MIGRATION_EVIDENCE`）、`tests/host/` 归属、`test:equipment-host|storage-host|siril-host` 与 `check:design` 命令。
6. **前端 vs 项目级**：项目级只保留命令与层级语义；`check:design`/`check:build`/`check:proxy` 的判定规则留在 `frontend-design.md`、`frontend.md`、`comfy-frontend/SKILL.md`，`check:*` 只在 `development.md` 的命令块出现一次。

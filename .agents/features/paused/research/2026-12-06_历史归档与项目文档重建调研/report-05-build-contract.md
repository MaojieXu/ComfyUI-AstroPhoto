# report-05-build-contract：契约治理归档（2026-11-27-01-contract-governance）场景化落地

## 0. 元信息与分配区间

- lane：B17（调查与建档一体）。实际模型 `opencode-go/deepseek-v4.1-flash`，`PI_REASONING_LEVEL=high`；时间 2026-12-06（夜）；HEAD `d9807ba`，工作树含他人未提交改动，本 lane 未执行任何 git 写命令。
- 源：`.agents/features/archive/2026-11-27-01-contract-governance/`，11 文件（7 篇 Markdown 2,815 行 + 4 张 PNG 231,924 B）。
- 通读比例：`PRD.md`(33) 与 `DEV.md`(562)、`TEST.md`(640) 全文逐行；`ownership-contracts-governance-2026-11-27.md` 读 §1–§3.1、§5–§9、§13–§17（约 470/564 行）；`boundaries-contracts-assessment` 与 `review-2026-11-27`、`document-architecture-…` 本轮未逐行重读，D-01–D-14 与 §7 九项沿用 `report-04-closeout-contract.md` §3.3 的逐条结论并标【承】。4 张 PNG 未做像素核对，按 `TEST.md:208`、`:220` 的上下文归属。
- 写入范围：新建 6 个活动 Feature、3 个归档 Feature（2 `abandoned` + 1 `paused`）、搬迁 4 张 PNG、本报告；未删除旧目录，未改 `docs/**`、`AGENTS.md`、`astrophoto/**`、`mcp/**`、`tests/**`。

## 1. 编号处置总表（逐编号 → 场景 → 去处）

编号体系：`ownership-…-2026-11-27.md` 的 C-01–C-15、P-01–P-37 与 `boundaries-…-2026-11-27.md` 的 D-01–D-14，合计 **66**；另有 G-01–G-11 治理单元与 1 组 C5 特例（主帧转换、双时间源）。编号索引已存在于活动 Feature `2026-12-06_契约治理索引`，本 lane 不重建索引。

### 1.1 已解决：58 条，只入台账，不建目录

判据为当前工作树代码/文档已按主张落实（`report-04-closeout-contract.md` §3 逐条给出落点，本轮抽查 C-01/C-04/C-11/C-14/P-01/P-20/P-33 落点仍在）。

| 组 | 编号 | 去处 |
| --- | --- | --- |
| C 已解决 12 条 | C-01、C-02、C-03、C-04、C-05、C-06、C-08、C-09、C-10、C-11、C-13、C-14 | 台账；落点见索引 Feature 表 |
| P 已解决 33 条 | P-01–P-14、P-17–P-21、P-23–P-36（除 P-22、P-37） | 台账 |
| D 已解决 13 条 | D-01–D-08、D-10–D-14（除 D-09） | 台账 |

### 1.2 过时：4 条，只入台账

| 编号 | 过时原因 | 证据 |
| --- | --- | --- |
| C-07 | 绘图上传能力已删除且用户放弃 | `nodes/` 仅 `collect_result.py`、`registry.py`、`scientific.py`；`frontend/src/features/` 无 `drawing/`；`tests/backend/test_status.py:11` 断言无 `drawing_node` |
| P-16 | 同上，Widget 与节点均不存在 | 同上 |
| P-15 | MCP 候选实例扫描已随「服务绑定启动它的宿主」设计移除 | `mcp/src/astrophoto_mcp/api/status.py:85-90`、`docs/api/mcp/contracts.md:18` |
| D-09 | 同 P-15，候选探测有界降级无载体 | 同上 |

C-07/P-16 的历史界面证据（2 张截图）随场景迁入放弃归档，不随编号删除。

### 1.3 仍偏差 4 条 → 3 个场景（C-15 与 P-37 同一偏差，合并）

| 编号 | 场景 Feature（活动） | 状态 |
| --- | --- | --- |
| C-12 | `2026-11-27_画布错误体与通用错误封装差异写入文档` | 未实现（docs 缺口） |
| C-15 + P-37 | `2026-11-27_MCP输出Schema字段化范围` | 待决定（范围） |
| P-22 | `2026-11-27_设置文件预览与软件缺省语义` | 未实现（docs 缺口） |

### 1.4 待决定（C5 特例，2 点）

| 场景 | 去处 | 依据 |
| --- | --- | --- |
| 主帧与图像结果角色互转 | 并入已有 `2026-11-22_主帧与图像结果类型入库后固定`（其 S1 已覆盖「入库后拒绝互转」，本轮不新增目录、不改其日志） | 用户 2026-12-06 决定「入库后类型固定」；接口仍允许互转 |
| 双时间源（身份行 + 分类日期记录） | 新建活动 `2026-11-27_素材时间戳身份行与分类日期双来源` | 归档开发记录列为未闭合，`docs/domains/assets.md` 已按双来源写现行行为，去留无用户决定 |

### 1.5 验证缺口 3 条（G-09 / G-10 / G-11）适用范围逐项核对

| 编号 | 归档主张的实际范围 | 现状 | 用户决定与适用范围 | 去处 |
| --- | --- | --- | --- | --- |
| G-09 | Siril 命令白名单与逐命令参数、外部进程所有权与关闭、临时目录清理、处理结果发布与恢复标记（`ownership-…:460-467`） | `extension/siril/process_tree.py:117-135` 已实现作业对象/进程组封装；`tests/backend/test_siril_process_tree.py` 本轮 6 passed；真实 Siril 1.4.5 与跨平台终止无证据 | 2026-11-27 用户决定「G-09、Siril 和 ComfyUI Nodes 专属治理暂缓」，明确只暂缓 Siril/Node 专属治理，不含公共契约同步 | `archive/paused/refactor/2026-11-27_Siril真实环境与子进程终止验证` |
| G-10 | 分类目录分页、设备分页、MCP 续页在目标数据规模下的时延与 SQL 条数，按测量触发 | `tests/integration/test_catalog_pagination.py:27-28` 有 1000/10000 正确性参数化；`docs` 无性能目标；本轮万条用例 66.47 秒通过，无阈值断言 | 2026-11-27 用户决定「G-10 和 G-11 不纳入默认范围」，属范围排除而非放弃；目标值与阈值未定 | 活动候选 `2026-11-27_素材分页目标规模性能基准` |
| G-11 | 产品要求浏览器离线时经 MCP 提交已保存/API 快照 workflow | `mcp/src/astrophoto_mcp/tools/workflow.py` 的 `workflow_run` 只接在线 session/target/revision；`docs/product/requirements.md:69`、`docs/product/workflow/overview.md:24` 仍标「待核对」 | **用户 2026-12-06 第二批第 6 项：不需要该目标，移除相关目标描述** → 放弃，而不是待验证 | `archive/abandoned/feature/2026-11-27_浏览器离线时经MCP提交已保存工作流` |

核对结论：G-09 = 暂缓（paused）；G-10 = 范围外候选（活动待决定，不实施）；G-11 = 放弃（abandoned）。三者的适用范围互不覆盖：G-09 是 Siril 专属治理，G-10 是分页规模，G-11 是离线提交产品目标。

### 1.6 文档补齐项 A1 / A2 / A4（不在 66 条内）

| 项 | 现状 | 去处 |
| --- | --- | --- |
| A1 `pending_deletion_cleanup` 字段无字段级文档 | `astrophoto/storage/runtime.py:326`、`astrophoto/storage/recovery.py:170` 有实现；`grep pending_deletion_cleanup docs/` 命中 0 | 台账；根因同 C-15，随 MCP 输出字段化范围一并处理 |
| A2 `node_inspect` 的 `input_state`/`current_result_state` 未进 MCP 页 | `astrophoto/workflow/preview/inspection.py:71-108` | 台账；同 C-15 根因 |
| A4 三条工程规范未进 `AGENTS.md`/ownership 页 | 归档 §15 第 3、8、9 条 | 台账；属主 Agent 文档决策，未建场景 |

## 2. 逐场景落地表

| SC | 目标路径 | 状态 | 六章节 | 附件 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| B17-01 C-12 | `2026-11-27_画布错误体与通用错误封装差异写入文档/` | active-未实现 | 是（35 行） | 无 | 否 |
| B17-02 C-15+P-37 | `2026-11-27_MCP输出Schema字段化范围/` | active-待决定 | 是（36 行） | 无 | 否 |
| B17-03 P-22 | `2026-11-27_设置文件预览与软件缺省语义/` | active-未实现 | 是（35 行） | 无 | 否 |
| B17-04 双时间源 | `2026-11-27_素材时间戳身份行与分类日期双来源/` | active-待决定 | 是（36 行） | 无 | 否 |
| B17-05 G-10 | `2026-11-27_素材分页目标规模性能基准/` | active-待决定候选 | 是（35 行） | 无 | 否 |
| B17-06 任务栏部分完成 | `2026-11-27_任务栏显示导入部分完成与绑定失败/` | active-需用户界面验收 | 是（38 行） | 2 张 | 否（回执语义另在已完成场景） |
| B17-07 G-11 | `archive/abandoned/feature/2026-11-27_浏览器离线时经MCP提交已保存工作流/` | abandoned | 是（36 行） | 无 | 否 |
| B17-08 绘图上传失败 | `archive/abandoned/feature/2026-11-27_绘图上传失败在节点提示/` | abandoned | 是（38 行） | 2 张 | 否（残留清理归 V1 遗留收尾） |
| B17-09 G-09 | `archive/paused/refactor/2026-11-27_Siril真实环境与子进程终止验证/` | paused | 是（36 行） | 无 | 否 |
| 主帧角色互转 | `2026-11-22_主帧与图像结果类型入库后固定/`（既有） | active-未实现 | 已有 | 无 | 是 |

## 3. 附件搬迁明细

| 旧路径 | 新路径 | 大小 | 所属场景 |
| --- | --- | --- | --- |
| `archive/2026-11-27-01-contract-governance/assets/task-binding-dark-en.png` | `2026-11-27_任务栏显示导入部分完成与绑定失败/evidence/task-binding-dark-en.png` | 23,830 B | B17-06 |
| `…/assets/task-binding-light-zh.png` | `2026-11-27_任务栏显示导入部分完成与绑定失败/evidence/task-binding-light-zh.png` | 34,987 B | B17-06 |
| `…/assets/drawing-upload-failure-dark-en.png` | `archive/abandoned/feature/2026-11-27_绘图上传失败在节点提示/evidence/drawing-upload-failure-dark-en.png` | 85,079 B | B17-08 |
| `…/assets/drawing-upload-failure-light-zh.png` | `archive/abandoned/feature/2026-11-27_绘图上传失败在节点提示/evidence/drawing-upload-failure-light-zh.png` | 88,028 B | B17-08 |

搬迁用普通 `mv`（同盘重命名）。搬迁后 `TEST.md:208`、`:220` 的图片相对路径失效，属历史记录的路径漂移，已在两份新日志的「关键变化」与本节登记；`assets/` 只剩 `architecture-investigations/`。

## 4. 逐源文件处置

| 源文件 | 行/字节 | 通读 | 承载 | 处置 |
| --- | --- | --- | --- | --- |
| `PRD.md` | 33 / 2,921 | 全文 | 12 条用户确认可见行为 + 范围裁剪（G-09 暂缓、G-10/G-11 排除） | 保留原位；范围裁剪已转录进 1.5 与索引 Feature |
| `DEV.md` | 562 / 60,865 | 全文 | G-01–G-09 实施链、11 条「仍待产品决定/未闭合」记录、归档说明 | 保留原位；未闭合项按 1.3–1.5 归位 |
| `TEST.md` | 640 / 65,157 | 全文 | 逐轮验证与 4 张截图上下文；`docs/product/workflow/overview.md` 的 5 条 `#L` 行锚指向本文件 | 保留原位，禁止截断（行锚门禁）；本轮未改 docs，5 条行锚仍在 |
| `assets/architecture-investigations/ownership-….md` | 564 / 135,526 | 约 470 行 | C/P/G 编号唯一载体、§15 十条规范、§19/§20 缺口 | 保留原位（编号索引 Feature 指针引用） |
| `…/boundaries-contracts-assessment-….md` | 254 / 42,911 | 部分【承】 | B-01–B-05、D-01–D-14 | 保留原位 |
| `…/review-2026-11-27.md` | 423 / 32,276 | 部分【承】 | 首份现状报告、§7.1–§7.9 | 保留原位 |
| `…/document-architecture-…-investigation-….md` | 339 / 31,186 | 部分【承】 | 文档权威矩阵、Agent 加载风险 | 保留原位 |
| 4 张 PNG | 231,924 B | 未做像素核对 | 见第 3 节 | 已按场景迁出 |

## 5. 未能落地的场景

- 场景级未落地：**0**。66 条编号 + G 单元 + C5 两条全部有去处（建库 9、并入 1、台账 62）。
- 未落地的是**文件级删除**：旧目录 11 个文件中 7 篇 Markdown 仍在原位，本 lane 被明确禁止删除旧目录；删除与 `docs/product/workflow/overview.md` 的 5 条 `#L` 行锚改写须由主 Agent 统一执行。
- G-11 的文档目标描述移除未做：`docs/product/requirements.md:69`、`docs/product/workflow/overview.md:24` 仍以「待核对」保留该已放弃目标，需 docs 写入授权。

## 6. 实际运行的命令与结果

| 命令 | 结果 | 用途 |
| --- | --- | --- |
| `uv run pytest -q tests/integration/test_canvas_api.py -k workflow` | 17 passed | C-12：画布错误体只断言 `error.code` |
| `uv run pytest -q tests/packaging/test_api_inventory.py` | 7 passed | C-15/P-37：门禁只校验已声明 Schema 与注册一致 |
| `uv run pytest -q tests/backend/test_storage_init.py -k settings` | 1 passed | P-22：初始化/设置读取，不含缺省文档断言 |
| `uv run pytest -q tests/integration/test_photography_library.py -k date` | 8 passed | 双时间源：日期记录损坏/缺失/改名前置 |
| `uv run pytest -q "tests/integration/test_catalog_pagination.py::test_catalog_pagination_with_unique_names[10000]"` | 1 passed，66.47 s | G-10：万条正确性，无阈值 |
| `uv run pytest -q tests/integration/test_photography_library.py -k binding_failure` | 2 passed | B17-06：绑定失败回执保留 |
| `uv run pytest -q tests/backend/test_siril_process_tree.py` | 6 passed | G-09：进程树封装隔离用例 |
| `uv run pytest -q tests/packaging/test_document_navigation.py` | 3 passed / 1 failed | 失败为他人 lane 的跨 Feature 证据互链：`2026-12-06_标准化历史验证台账与Pi对齐报告/evidence/standardization-UI.md` → `NODE-ERRORS.md`，`2026-12-06_节点失败的错误提示与节点内存清理/evidence/NODE-ERRORS.md` → `UI.md#2-节点错误与详情`；本 lane 九个新日志不在错误列表，归档日志六章节检查通过 |
| `python`（一次性只读脚本，读 `docs/api/inventory.json`） | 73/72/1/0 | C-15 计数复核，与索引一致 |

## 7. 未覆盖与风险

1. `boundaries-…`、`review-2026-11-27.md`、`document-architecture-…` 未逐行重读，D-01–D-14 与 §7 九项沿用第四阶段结论（标【承】），若主 Agent 要求逐行复核需另派。
2. 4 张 PNG 未做像素核对，证据强度依赖 `TEST.md:208`、`:220` 的文字描述；B17-06 的界面验收仍是注入回执，非真实绑定失败。
3. `TEST.md` 的 5 条行锚（`docs/product/workflow/overview.md:13,16,22,26,45`）未迁移；迁移前 `TEST.md` 不可截断，且其第 208/220 行的图片路径已因本次搬迁失效。
4. B17-05（G-10）是候选记录：目标规模与时延阈值未定，万条 66.47 秒不能作为性能结论，也不能据此声称存在性能故障。
5. 本 lane 未运行真实宿主、真实 Siril、MCP 客户端与前端构建；界面与外部软件结论均为未验证。
6. 门禁失败项属他人 lane 的跨 Feature 证据互链，本 lane 无权修改；需主 Agent 在收口时统一处理。

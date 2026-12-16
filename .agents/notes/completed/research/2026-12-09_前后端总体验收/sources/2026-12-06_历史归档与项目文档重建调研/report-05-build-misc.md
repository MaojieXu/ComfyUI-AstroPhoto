# report-05-build-misc（lane B19：MCP 生命周期 / 标准化 / 预览优化 / 模块化节点 / 后端架构）

## 0. 元信息与分配区间

- lane：B19（调查+建档一体）。任务：把 5 组旧来源拆成场景级 Feature，标准化 6 篇唯一载体先落地再交主 Agent 删除。
- Git HEAD：`d9807ba`（未提交工作树，含第三、四阶段改动与全部未跟踪 Feature）。本轮未 reset/checkout/stash，未做 git 写操作。
- 模型与推理等级：无法从运行环境读取确切标识；按主线披露的 `opencode-go/deepseek-v4.1-flash` / `high` 记录，未独立核实。
- 分配源：19 篇 Markdown 全量通读（`2026-12-05-02-mcp-lifecycle` 4 篇 209 行、`2026-12-05-01-standardization` 6 篇 607 行、`2026-12-01-02-preview-optimization` 3 篇 75 行、`2026-12-05-04-modular-node-interface` 3 篇 117 行、`2026-12-05-05-backend-architecture` 3 篇 197 行），另读 `archive/completed/feature/2026-12-05_MCP内置生命周期/log.md`（151 行，MCP 场景拆分基线）与三份阶段报告（`report-04-standardization.md`、`report-04-preview.md`、`report-04-closeout-node-interface.md`）。通读比例 100%，无附件（PNG/脚本/JSON）分配到本 lane。
- 起始分母（本 lane 相关）：活动 Feature 13 个、`archive/completed` 日志 9 篇、`archive/` 根部旧目录 21 个。

## 1. 逐场景落地表

| SC id | 场景 | 状态 | 目标路径 | 六章节 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- | --- |
| SC-B19-01 | 节点失败单次提示与节点内错误详情 | 活动/需用户界面验收 | `2026-12-06_节点失败单次提示与节点内错误详情` | 齐 | NODE-ERRORS.md | 字段表另存错误码 Feature |
| SC-B19-02 | 诊断导出默认脱敏与原始输出确认 | 活动/未验证 | `2026-12-06_诊断导出默认脱敏与原始输出确认` | 齐 | 无 | 否 |
| SC-B19-03 | 高频只读轮询不写日志 | 活动/未验证 | `2026-12-06_高频只读轮询不写日志` | 齐 | 无 | 否 |
| SC-B19-04 | 侧栏任务面板长任务与操作 | 活动/需用户界面验收 | `2026-12-06_侧栏任务面板长任务与操作` | 齐 | 无 | 否（通知矩阵并入通知 Feature） |
| SC-B19-05 | 任务详情按期限精简并保留摘要 | 活动/未验证 | `2026-12-06_任务详情按期限精简并保留摘要` | 齐 | 无 | 否 |
| SC-B19-06 | 界面文案双语与 IEC 单位一致 | 活动/未验证 | `2026-12-06_界面文案双语与IEC单位一致` | 齐 | 无 | 否 |
| SC-B19-07 | 版本超出支持范围提示但可继续 | 活动/需用户界面验收 | `2026-12-06_版本超出支持范围提示但可继续` | 齐 | 无 | 否 |
| SC-B19-08 | Siril 预览取消未确认提示 | 活动/未验证 | `2026-12-06_Siril预览取消未确认提示` | 齐 | 无 | 否 |
| SC-B19-09 | 正式收录结果可追溯 provenance | 活动/未验证 | `2026-12-06_正式收录结果可追溯provenance` | 齐 | 无 | 否 |
| SC-B19-10 | Agent 任务成功通知与表单原地反馈 | 活动/需用户界面验收 | `2026-12-06_Agent任务成功通知与表单原地反馈` | 齐 | 无 | 否 |
| SC-B19-11 | 来源节点移除重复文件列表 | 活动/需用户界面验收 | `2026-12-06_来源节点移除重复文件列表` | 齐 | 无 | 否 |
| SC-B19-12 | 标准化历史验证台账与 Pi 审查缺口 | 活动/未验证（research） | `2026-12-06_标准化历史验证台账与Pi审查缺口` | 齐 | PRD/DEV/TEST/UI/PI-REVIEW 副本 | 否 |
| SC-B19-13 | 节点声明接入统一翻译生成与候选预览 | 活动/未实现 | `2026-12-06_节点声明接入统一翻译生成与候选预览` | 齐 | 无 | 否 |
| SC-B19-14 | 路由声明收敛为显式执行方式 | 活动/未实现（refactor） | `2026-12-06_路由声明收敛为显式执行方式` | 齐 | 无 | 否 |
| SC-B19-15 | 持久化计划按模型读写 | 活动/未实现（refactor） | `2026-12-06_持久化计划按模型读写` | 齐 | 无 | 否 |
| SC-B19-16 | Siril 仅作为包内能力导入 | 活动/未验证（refactor） | `2026-12-06_Siril仅作为包内能力导入` | 齐 | 无 | 否 |
| SC-B19-17 | MCP 状态点与连接详情 | 活动/需用户界面验收 | `2026-12-06_MCP状态点与连接详情` | 齐 | 无 | 否 |
| SC-B19-18 | MCP 客户端连接与安装验收 | 活动/未验证 | `2026-12-06_MCP客户端连接与安装验收` | 齐 | 无 | 否 |
| SC-B19-19 | MCP 服务随扩展启停与端口冲突 | 归档/completed | `archive/completed/feature/2026-12-06_MCP服务随扩展启停与端口冲突` | 齐 | 无 | 否 |
| SC-B19-20 | MCP 连接角色隔离与未知 Agent | 归档/completed | `archive/completed/feature/2026-12-06_MCP连接角色隔离与未知Agent` | 齐 | 无 | 否 |
| SC-B19-21 | 业务装配与应用组合根 | 归档/completed（refactor） | `archive/completed/refactor/2026-12-06_业务装配与应用组合根` | 齐 | 无 | 否 |
| SC-B19-22 | 素材记录创建与更新时间 | 归档/completed | `archive/completed/feature/2026-12-06_素材记录创建与更新时间` | 齐 | 无 | 否 |
| SC-B19-23 | 同盘导入排队自动继续并可取消 | 归档/completed | `archive/completed/feature/2026-12-06_同盘导入排队自动继续并可取消` | 齐 | 无 | 否 |
| SC-B19-24 | 导入任务不受未结束数量上限 | 归档/completed | `archive/completed/feature/2026-12-06_导入任务不受未结束数量上限` | 齐 | 无 | 否 |
| SC-B19-25 | 公共节点预览控制（标准化 R12） | 活动/未验证 | 已有：`2026-12-06_预览倍率与快速预览` | 齐 | 无 | 是（R1–R13 已覆盖） |
| SC-B19-26 | 环境配置不再提供预览分辨率选项 | 活动/未验证 | 已有：`2026-12-06_预览倍率与快速预览` 新增 S14 | 齐 | 无 | 是 |
| SC-B19-27 | 预览倍率语义、跨节点传递已放弃、比例档位 | 活动/未验证 | 已有：`2026-12-06_预览倍率与快速预览` | 齐 | 无 | 是（R1–R8 已覆盖） |
| SC-B19-28 | 公共声明与试点、全部节点迁移 | 活动/未实现 | 已有：`2026-12-06_节点接口单轨迁移` | 齐 | 无 | 是（R1–R5、S1–S3 已覆盖） |
| SC-B19-29 | 声明与注册入口的目录归属、单 Bundle 约束 | 活动/未实现 | 已有：`2026-12-06_节点接口单轨迁移` 新增 S4 | 齐 | 无 | 是 |
| SC-B19-30 | 节点错误字段表与裸码解析规格 | 活动/未验证 | 已有：`2026-12-06_错误码与契约一致性` 的 `evidence/node-error-fields.md` | 齐 | UI.md 第 2 节 | 是 |
| SC-B19-31 | 通知时长与去重、成功/警告/错误矩阵 | 活动/未验证 | 已有：`2026-12-05_通知标题描述与时长`、`2026-12-05_通知统一出口与业务去重` | 齐 | 无 | 是（仅登记，未改写他人日志） |
| SC-B19-32 | 对外契约保持（设备/素材/MCP/节点） | 无独立场景 | — | — | 无 | 记录为负需求，不建档 |

统计：新建活动 18 个（含 1 个 research、3 个 refactor）、新建归档 6 个（5 feature + 1 refactor）、并入已有 5 条（涉及 4 个已有 Feature，其中 3 个做了追加写入）、无独立场景 1 条。

## 2. 附件 / 唯一载体搬迁明细

| 旧路径 | 新路径 | 行数 | 所属场景 |
| --- | --- | --- | --- |
| `archive/2026-12-05-01-standardization/PRD.md` | `2026-12-06_标准化历史验证台账与Pi审查缺口/evidence/standardization-PRD.md` | 72 | SC-B19-12 |
| `…/DEV.md` | `…/evidence/standardization-DEV.md` | 151 | SC-B19-12 |
| `…/TEST.md` | `…/evidence/standardization-TEST.md` | 92 | SC-B19-12 |
| `…/UI.md` | `…/evidence/standardization-UI.md` | 225 | SC-B19-12 |
| `…/PI-REVIEW.md` | `…/evidence/standardization-PI-REVIEW.md` | 16 | SC-B19-12 |
| `…/NODE-ERRORS.md` | `2026-12-06_节点失败单次提示与节点内错误详情/evidence/NODE-ERRORS.md` | 51 | SC-B19-01 |
| `…/UI.md` 第 2 节（摘录重写） | `2026-12-06_错误码与契约一致性/evidence/node-error-fields.md` | 34 | SC-B19-30 |

- 全部为 `cp` 复制，原目录与源文件未删除、未移动；旧路径仍是唯一被跟踪副本（`archive/` 副本未跟踪）。
- 两处副本的 Markdown 链接改为纯文本，避免 `tests/packaging/test_document_navigation.py` 把证据目录里的失效相对链接判为断链。
- 其余 13 篇源文件（MCP 4 篇、预览 3 篇、模块化 3 篇、后端架构 3 篇）无附件，内容已逐条写入对应场景 log 的「当前需求 / 方案与决策 / 实现证据」，不需要复制原文件。

## 3. 未能落地的场景

1. **对外契约保持（后端架构 R4）**：属负需求（状态码、错误码、节点契约不变），无可独立观察的新行为，未建档；改动若发生由各契约 Feature 承接。
2. **预览三源同类产品调研（预览 DEV.md，Q6）**：探索性资料、无用户决定，未建档；原文保留在 `archive/2026-12-01-02-preview-optimization/DEV.md`，主 Agent 删除前可选择并入知识候选。
3. **Pi 34 项 / 20 项原始清单**：只存在仓库外 Pi 会话记录，仓库仅有摘要。已作为证据缺口写入 SC-B19-12，不新建 Feature、不声称通过；需用户提供清单或明确接受永久未知。

## 4. 实际运行的命令

| 命令 | 结果 | 覆盖断言 |
| --- | --- | --- |
| `.venv/Scripts/python.exe -m pytest -q tests/backend/test_asset_timestamps.py tests/packaging/test_library_architecture.py tests/backend/test_bundle_contract.py` | **17 passed** | 时间戳 7 项、库分层 4 项、Bundle 生命周期 3 项 |
| `.venv/Scripts/python.exe -m pytest -q tests/integration/test_mcp_runtime.py` | **6 passed** | 端口冲突/重试/关闭、启动中关闭、取消监督者、运行身份与私有路由、依赖修复命令 |
| `.venv/Scripts/python.exe -m pytest -q -c mcp/pyproject.toml mcp/tests/protocol/connection mcp/tests/runtime` | **62 passed** | 角色隔离与可靠断开、现代协议未知 Agent 分页确认、配置与日志 |
| `.venv/Scripts/python.exe -m pytest -q tests/integration/test_photography_library.py -k "same_disk or more_than_sixteen or browser_upload_waits"` | **4 passed**（60 deselected） | 同盘排队继续与取消、超过 16 个导入、浏览器直传等待同盘导入 |
| `.venv/Scripts/python.exe -m pytest -q tests/backend/test_task_history.py` / `test_compatibility.py` / `test_workflow_results.py` | **6 / 2 / 3 passed** | 30/90 天边界与保护、版本三态与 `/status`、provenance 无路径 |
| `.venv/Scripts/python.exe -c "import astrophoto.storage, sys; …"` | 仅 `astrophoto.database.equipment_models` | 存储包不加载 `astrophoto.assets/equipment/workflow` 运行模块 |
| `.venv/Scripts/python.exe -m pytest -q tests/packaging/test_document_navigation.py` | **1 failed, 3 passed** | 失败项全部来自他人 Feature `2026-12-04_首轮端到端验收前端轮/evidence/first-acceptance-story.md` 的失效链接；本 lane 新建日志与证据目录已不再产生断链 |

未运行：`ruff`、`pnpm typecheck/lint/test/build`、`tests/packaging` 其余用例、`tests/backend/test_siril*.py`、真实宿主 8188、真实 Siril、外部 MCP 客户端。

## 5. 未覆盖与风险

1. **全部界面类场景未获用户预览**：SC-B19-01、04、07、10、11、17 的验收状态依赖真实宿主视觉与交互，本轮未启动宿主，一律标「未执行」。
2. **真实外部依赖未验证**：真实 Siril（取消、正式处理 provenance）、外部 MCP 客户端（Codex/DeepSeek Harness/WorkBuddy）、真实 Manager 安装升级卸载、非 Windows、多物理磁盘。相应场景保持活动。
3. **前端口径未复跑**：错误详情、诊断对话框、任务面板、通知门控、双语与单位、来源节点的组件用例都只有历史记录，本轮未运行 `pnpm`。
4. **文档偏差未修**：`docs/product/场景/AstroPhoto 数据目录 生命周期.md` 仍把 `preview.longest_edge` 写成设置项，`docs/architecture/frontend.md` 缺裸码与 `execution_error` 字段说明，`docs/development/standardization.md` 未写条件表达式登记要求；按约束不得改 docs，仅在各场景「未覆盖」登记。
5. **跨车道写入**：为完成「并入」向 3 个他人 Feature 的日志各追加 1 段（预览 S14、节点接口 S4、错误码影响文件 1 行），均为尾部插入的独立段落，未改既有条目；若与其他车道冲突以主 Agent 裁决为准。
6. **归档判定依据当前测试**：6 个归档场景的 completed 只依据本轮实际运行的自动化结果与代码证据，未把历史运行或归档指令当作通过；SC-B19-23 的「不同盘并行」仅由历史记录支撑，已在 log 中列为未覆盖。
7. **旧目录仍全部保留**：本 lane 未删除、未移动任何旧目录或 completed 日志；标准化目录 6 篇、MCP 4 篇、预览 3 篇、模块化 3 篇、后端架构 3 篇仍在原位，待主 Agent 统一删除。

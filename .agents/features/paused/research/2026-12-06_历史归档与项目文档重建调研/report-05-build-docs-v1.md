# report-05-build-docs-v1

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B16（调查 + 建档一体） |
| 日期 | 2026-12-06（夜） |
| Git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`，未提交；工作树含第三至第五阶段改动与大量并行 lane 新目录 |
| 实际模型 | 子 Agent 无法自证；按任务配置 `opencode-go/deepseek-v4.1-flash`、推理等级 `high`，与 lane 说明一致（无法独立核实） |
| 源目录 | `.agents/features/archive/2026-11-25-05-docs-reorganization/`（7 篇 / 814 行）、`.agents/features/archive/completed/refactor/2026-11-25_文档体系重组/log.md`（141 行）、`.agents/features/archive/2026-11-25-06-v1-legacy-remediation/`（8 篇 / 2,046 行，含 1,205 行 AUDIT） |
| 通读 | 16/16 篇全文；05 目录 814/814 行，06 目录 2,046/2,046 行，completed 日志 141/141 行 |
| 分配区间 | 全部 05 文档体系重组场景 + 全部 06 V1 遗留场景（含 AUDIT 31 项发现的场景归并） |
| 写入 | 17 个 `archive/completed/refactor/2026-11-25_*` 目录、2 个活动 `2026-11-25_*` 目录、追加 `2026-12-06_V1遗留收尾/log.md`、本报告 |
| 未做 | 未删除或移动任何旧目录与 completed 日志；未改 `docs/**`、`AGENTS.md`、业务代码、测试、`locales/**`、`frontend/**`、`mcp/**`；未 `git add/commit` |

起始分母：archive 根部 20 个旧格式目录（其中本 lane 负责 2 个）+ `completed/` 下既有日志 9 篇（其中混合日志 1 篇属本 lane）。结束：本 lane 负责的 2 个旧目录**内容已全部按场景承接**，但目录本身按指令保留（禁止删除），由主 Agent 统一退出。

## 1. 逐场景落地表

| SC id | 场景名 | 目标路径 | 状态 | 六章节 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- | --- |
| SC-B16-01 | 文档知识权责入口与非空权威页 | `archive/completed/refactor/2026-11-25_文档知识权责入口与非空权威页` | completed | 是（40 行） | none | 否 |
| SC-B16-02 | 维护文档链接与标题锚点解析 | `archive/completed/refactor/2026-11-25_维护文档链接与标题锚点解析` | completed | 是（40 行） | none | 否 |
| SC-B16-03 | 接口清单生成与工具示例校验 | `archive/completed/refactor/2026-11-25_接口清单生成与工具示例校验` | completed | 是（45 行） | none | 否 |
| SC-B16-04 | 文档不残留已退役契约 | `archive/completed/refactor/2026-11-25_文档不残留已退役契约` | completed | 是（39 行） | none | 否 |
| SC-B16-05 | 知识候选不写入长期知识 | `archive/completed/refactor/2026-11-25_知识候选不写入长期知识` | completed | 是（38 行） | none | 否 |
| SC-B16-06 | Feature 流程入口与归档日志章节门禁 | `archive/completed/refactor/2026-11-25_Feature流程入口与归档日志章节门禁` | completed | 是（39 行） | none | 否 |
| SC-B16-07 | 数据库 Schema 单一来源与旧库拒绝 | `archive/completed/refactor/2026-11-25_数据库Schema单一来源与旧库拒绝` | completed | 是（45 行） | none | 否 |
| SC-B16-08 | 退役导入审批与暂存上传入口不可写 | `archive/completed/refactor/2026-11-25_退役导入审批与暂存上传入口不可写` | completed | 是（40 行） | none | 否 |
| SC-B16-09 | 单一 canonical 导入类型与非法角色拒绝 | `archive/completed/refactor/2026-11-25_单一canonical导入类型与非法角色拒绝` | completed | 是（45 行） | none | 否 |
| SC-B16-10 | Siril 正式回执单一标识与搬迁校验 | `archive/completed/refactor/2026-11-25_Siril正式回执单一标识与搬迁校验` | completed | 是（40 行） | none | 否 |
| SC-B16-11 | 上游结果收录前后下游预览稳定 | `archive/completed/refactor/2026-11-25_上游结果收录前后下游预览稳定` | completed | 是（40 行） | none | 否 |
| SC-B16-12 | 校准主帧资源名与角色一致 | `archive/completed/refactor/2026-11-25_校准主帧资源名与角色一致` | completed | 是（45 行） | none | 否 |
| SC-B16-13 | 画布预览设置保存与非法值拒绝 | `archive/completed/refactor/2026-11-25_画布预览设置保存与非法值拒绝` | completed | 是（38 行） | none | 否 |
| SC-B16-14 | 旧预览路由不再注册 | `archive/completed/refactor/2026-11-25_旧预览路由不再注册` | completed | 是（39 行） | none | 否 |
| SC-B16-15 | MCP 连接状态结构化输出与无凭据 | `archive/completed/refactor/2026-11-25_MCP连接状态结构化输出与无凭据` | completed | 是（40 行） | none | 否 |
| SC-B16-16 | 宿主通知使用当前 API 并保留页面内兜底 | `archive/completed/refactor/2026-11-25_宿主通知使用当前API并保留页面内兜底` | completed | 是（38 行） | none | 否 |
| SC-B16-17 | 书签写入回读与跨标签页不覆盖 | `archive/completed/refactor/2026-11-25_书签写入回读与跨标签页不覆盖` | completed | 是（38 行） | none | 否 |
| SC-B16-18 | 宿主设置写入被拒时报告且不覆盖 | `.agents/features/archive/paused/bugfix/2026-11-25_宿主设置写入被拒时报告且不覆盖` | active-未验证 | 是（39 行） | none | 否 |
| SC-B16-19 | 文档区分历史规划与未验证 | `.agents/features/archive/paused/refactor/2026-11-25_文档区分历史规划与未验证` | active-未验证 | 是（40 行） | none | 否 |
| SC-B16-20 | 绘图板残留清理 | 已有:`2026-12-06_V1遗留收尾`（R1、S1、S2） | 并入 | — | none | 是 |
| SC-B16-21 | 三条知识候选（K-chat2-001…003）去留 | 已有:`2026-12-06_V1遗留收尾`（R2、S3） | 并入 | — | none | 是 |
| SC-B16-22 | 兼容判据与保留白名单文档落点 | 已有:`2026-12-06_V1遗留收尾`（R3、S4） | 并入 | — | none | 是 |
| SC-B16-23 | 六项审查发现的独立复审记录 | 已有:`2026-12-06_V1遗留收尾`（R4） | 并入 | — | none | 是 |
| SC-B16-24 | 真实 Siril／第二物理卷／宿主重启补验 | 已有:`2026-12-06_V1遗留收尾`（R5） | 并入 | — | none | 是 |
| SC-B16-25 | V1 留存记录按现状收口归档 | 已有:`2026-12-06_V1遗留收尾`（S5） | 并入 | — | none | 是 |
| SC-B16-26 | AUDIT 327 文件／360 用例台账与四轮审查证据 | 未落地（见 §3） | 未落地 | — | none | 否 |
| SC-B16-27 | 复用优先判定（F-chat1-030，10 项自研保留结论） | 未落地（见 §3） | 未落地 | — | none | 否 |

统计：**归档 17 / 活动 2 / 并入已有 6 / 未落地 2**（合计 27 行场景）。

## 2. 附件搬迁明细

| 旧路径 | 新路径 | 大小 | 所属场景 |
| --- | --- | --- | --- |
| 无 | 无 | — | — |

两个源目录均**无二进制附件、无子目录**（`find -type f ! -name "*.md"` 零命中；05 为 7 篇 Markdown、06 为 8 篇 Markdown）。历史记录提到的截图与复现脚本均在 `.artifact/`（被 `.gitignore` 忽略，不在仓库）或已在原轮次删除（`.artifact/review-chat7/**`、`.artifact/frontend-preview/**`），本轮未搬、也无法搬，不声称已迁移。

## 3. 未能落地的场景（原因）

1. **SC-B16-26 AUDIT 逐文件与逐用例台账**：不是可观察场景（无前置 + 操作 + 预期结构），且 327 文件／360 用例的正则与行号台账合并即失真。处理：结论按场景摘录进 17 个 completed 日志的「方案与决策」「验收场景」「关键变化」（每条注明来源发现编号 F-chat1-0xx、评审轮次与选择器名），原始台账随旧目录保留，由主 Agent 决定去留。
2. **SC-B16-27 复用优先判定（F-chat1-030）**：审计结论为「除 Alembic 外未发现重复自研违规」，10 项自研各有理由，无可观察的通过/失败结果，无法写成验收场景。处理：结论保留在 06 目录 AUDIT §4 F-chat1-030 与第四阶段 `report-04-v1-legacy.md` §4（R3 候选落点已并入 `2026-12-06_V1遗留收尾` R3）。
3. 另有三项**不构成本 lane 场景**、未建目录：`.agents/features/2026-12-05-01-standardization` 的节点错误与宿主 API 约束（属其他 lane）；`extension/siril/node_definition.py` 双轨（归属 `2026-12-05-04-modular-node-interface`）；`2026-11-28-01` 的文档契约治理（已由既有 `2026-11-25_文档体系重组` 承接，本 lane 只拆其中 docs 场景）。

## 4. 实际运行的命令

| 命令 | 结果 | 覆盖断言 |
| --- | --- | --- |
| `uv run pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py` | **11 passed** | 4 个文档门禁用例（链接、技能与归档日志六章节、权威页与退役路径、退役契约扫描）+ 7 个接口清单用例（含逐工具示例 Schema 校验） |
| `uv run pytest -q tests/packaging` | 8 failed / 24 passed | 失败项：`test_contents.py::test_registry_archive[*]` 4 例与 `test_registry_loads_library_http_and_declares_its_validator`、`test_registry_archive_ships_only_the_siril_runtime`（原因：仓库根出现**他人在写**的未跟踪文件 `scen_tmp.py`，被 `registry_files()` 收进 Registry 后判为意外内容，`scripts/release.py:126`）；`test_frontend_translation_keys.py`（缺 `fits.emptyFolder` en 词条，HEAD 既有）；`test_document_navigation.py::test_maintained_markdown_links_resolve`（并行 lane 当刻在写的 evidence 文件越级相对链接，随后修复） |
| `uv run pytest -q tests/packaging/test_document_navigation.py::test_maintained_markdown_links_resolve`（复跑） | **1 passed** | 并行修复后断链归零，故 SC-B16-02 判 completed |
| `uv run pytest -q tests/backend/test_storage.py::test_v1_reopens_with_schema_only_in_committed_wal tests/backend/test_storage.py::test_never_replaces_an_existing_asset_database tests/integration/test_storage_init.py::test_development_database_is_rejected` | **8 passed** | SC-B16-07 的 S1／S2（含 6 个参数化旧库用例） |
| `uv run pytest -q tests/backend/test_storage.py::test_partial_migration_moves_formal_result_and_required_receipt_together tests/integration/test_siril_api.py::test_formal_output_feeds_downstream_previews_before_and_after_collection` | **2 passed** | SC-B16-10、SC-B16-11 |
| `uv run pytest -q tests/integration/test_photography_library.py::test_retired_library_routes_and_import_fields_cannot_write …::test_image_result_import_uses_one_asset_type_and_rejects_invalid_roles …::test_unified_calibration_master_import_binding_and_edit …::test_fixture_import_plans_calibration_master_with_canonical_field` | **4 passed** | SC-B16-08、SC-B16-09、SC-B16-12 |
| `uv run pytest -q tests/integration/test_siril_api.py::test_generic_scientific_nodes_and_routes_without_siril` | **1 passed** | SC-B16-13（canvas PUT/GET/409/422） |
| `uv run pytest -q tests/integration/test_siril_api.py::test_scientific_api_access_source_and_cache` | **1 passed** | SC-B16-14（`POST /previews/autostretch` → 404） |
| `uv run pytest -c mcp/pyproject.toml mcp/tests -q -k "status or credential or contract"` | **65 passed / 319 deselected** | SC-B16-15 |
| `frontend/node_modules/.bin/vitest run tests/components/NodeCatalog.test.ts` | **18 passed** | SC-B16-17（书签写入回读、跨标签页不覆盖、同步拒绝） |
| `frontend/node_modules/.bin/vitest run tests/components/AssetsLibrary.test.ts` | **89 passed** | SC-B16-16（通知适配器）、SC-B16-12（校准主帧详情路由） |
| 结构自查（`uv run python` 脚本） | 19 篇新日志均 6 章节齐备、38–45 行、0 个 Markdown 链接 | 日志门禁与「无 Markdown 链接」要求 |

未运行且不声称：真实宿主（8188）、`pnpm` 全量、真实 Siril 1.4.5 CLI、第二物理卷、MCP 客户端/Desktop、`ruff`。

## 5. 未覆盖与风险

1. **导航门禁与并行 lane 互扰**：`test_maintained_markdown_links_resolve` 会扫描全部活动 Feature 的 `*.md`（含 evidence 子目录），因此任何并行 lane 在写的文件都会让门禁短暂变红。本 lane 四次实测结果不同：先 1 failed（并行 lane 的 GOAL 证据文件越级链接）→ 1 passed → 11 passed（同批）→ 收尾复跑 1 failed（另一条 lane 新建的 evidence/NODE-ERRORS.md 引用 UI.md 行内锚点）。归档判定采用「维护文档自身零失败」的三次通过结果，并把两次失败写入该场景日志；风险是主 Agent 收口时若仍有 lane 在写文件会复现失败。
2. **`tests/packaging` 整体仍非全绿**：8 failed 中有 6 项由仓库根未跟踪文件 `scen_tmp.py` 引起（非本 lane 产物，未擅自删除），1 项为 HEAD 既有 `fits.emptyFolder`。SC-B16-07 的 Registry 断言因此只能标为「本轮未通过」并写入该场景的未覆盖项。
3. **SC-B16-05 为否定型决定**：验收方式是目标页检索而非测试，已在日志中披露「不能排除改写表述」的残余风险；若主 Agent 要求纯测试证据，应改判活动。
4. **SC-B16-18／19 保持活动**：前者依赖真实宿主 403 注入，后者的四态约定缺少可执行校验。两篇日志的「当前验证」明确写「未执行」。
5. **历史证据一律标为历史**：06 目录的 RUN-chat2-001…005 数字、四轮评审结论、真实宿主 Classic／Nodes 2.0 结果均按历史记录引用，未作为当前版本通过依据。
6. **旧目录未退出**：按指令未删除 `archive/2026-11-25-05-docs-reorganization/`、`archive/2026-11-25-06-v1-legacy-remediation/` 与 `archive/completed/refactor/2026-11-25_文档体系重组/log.md`。三者内容已被 19 个场景日志完整承接，主 Agent 可在核对后退出；其中 05 的 `DEV.md` V1 处置清单 8 行、06 的 `AUDIT.md` §6/§7 台账属唯一证据，退出前需决定是否保留。
7. **归档日志引用的旧路径**：新日志只用目录名与场景编号追溯（例如「F-chat1-012／chat6-F02」），不使用旧文件行号，因此旧目录删除后不产生断链；但读者无法再从日志直接跳到旧台账，需靠主 Agent 的 report-05 汇总表定位。

## 6. 逐源文件与附件处置

| 源文件 | 行数 | 通读 | 承载场景 | 处置 |
| --- | --- | --- | --- | --- |
| `2026-11-25-05-docs-reorganization/PRD.md` | 64 | 全文 | SC-01、03、19 | 需求要点迁入三篇日志的「当前需求」；FR-chat1-003 的 V1 兼容边界迁入 SC-07、08 |
| `…/DEV.md` | 140 | 全文 | SC-01、03、08 | 「V1 处置清单」8 行要点迁入 SC-08；任务台账本身不单独承接 |
| `…/DEV_LOG.md` | 293 | 全文 | SC-01、02、03 | 改名与新增映射迁入 SC-01「影响文件」；测试与轮次流水只摘结论 |
| `…/REVIEW.md` | 91 | 全文 | SC-02、03、08、09 | 三轮评审 10 项发现按场景摘录（命名契约、链接、示例） |
| `…/TEST_PLAN.md` | 143 | 全文 | SC-02、03、07、08、09 | TC 选择器名迁入各场景「验收场景」；缺口表只作历史 |
| `…/TEST_REPORT.md` | 54 | 全文 | SC-02、03、19 | 239/309 与 SHA-256 基线记为历史数字，不作当前证据 |
| `…/CONTENT_AUDIT.md` | 29 | 全文 | SC-19 | 章节级对照矩阵作为历史依据；已不可复算的事实写入未验证 |
| `completed/refactor/2026-11-25_文档体系重组/log.md` | 141 | 全文 | SC-01、02、03、05、06 | 混合日志的 S1–S6 逐场景拆到 5 个新目录；S5（V1 兼容边界）由 SC-07／08 取代 |
| `2026-11-25-06-v1-legacy-remediation/PRD.md` | 74 | 全文 | SC-07、08、09、10、16 | D1–D5 与 FR-chat1-001…005 迁入各场景「当前需求／方案与决策」 |
| `…/AUDIT.md` | 1,205 | 全文（分 4 段） | SC-07…17、26、27 | 31 项发现按场景归并；§1.3 白名单并入 `2026-12-06_V1遗留收尾` R3；§6／§7 台账见 §3-1 |
| `…/DEV.md` | 139 | 全文 | 各场景 | 工作包与依赖风险按发现编号摘录，不单独承接 |
| `…/DEV_LOG.md` | 261 | 全文 | 各场景 | 12 段实施流水只取与场景相关的结论与失败复测要点 |
| `…/REVIEW.md` | 113 | 全文 | SC-09…17、23 | 四轮评审 16 项发现的处置结论写入对应场景「关键变化」；复审缺口并入 R4 |
| `…/TEST_PLAN.md` | 178 | 全文 | SC-07…15 | TC-chat1-001…012 的选择器名逐条迁入场景；覆盖缺口并入对应未覆盖项 |
| `…/TEST_REPORT.md` | 53 | 全文 | SC-07…17、24 | RUN-chat2-001…005 全部标为历史；真实宿主与 Siril 跳过原因并入 R5 |
| `…/CLOSE.md` | 23 | 全文 | SC-21、23、25 | 三条知识候选进 R2／S3，6 项无独立复审进 R4，关闭范围进 S5 |

附件：两目录均 0 个非 Markdown 文件，无搬迁。

## 复核结论（先行）

本轮 docs 改动**总体准确**：抽查的路由数（149/134/11 组）、MCP 工具数（77 = 73 + 4）、生命周期 9 状态 / 5 step、`StorageError` 形态、镜像前缀与身份头 403、命名空间与 `ASSET_NAME_CONFLICT`、校准可绑定矩阵、±1 °C、项目按父文件夹去重、节点数（71 = 5 + 66，16 组，201 命令）、预览候选来源、登记文件字段、`relocate` 存在性、去“双包”措辞等，均能与源码逐项对上。

但有 3 处必须修：1 处产品页把已实现的位置迁移写成不存在，1 处新链接指向本轮**尚未纳入索引的未跟踪文件**，1 处与同日已确认的用户决定相反。

> 说明：我没有 shell/写文件工具，**未能执行** `uv run pytest tests/packaging -q -p no:cacheprovider`，也未写入 `report-03-review.md`（原文本附在下方，供运行时落盘）。测试命令与静态预期见“测试”一节。

---

## Review

### Correct（已核对成立，含证据）

| 断言 | 证据 |
|---|---|
| HTTP 路由 149 = astrophoto 134 + Siril 15；11 组逐组数量（storage 29 / catalog 28 / equipment 26 / library 21 / canvas 7 / assets 6 / direct-import 5 / workflow_preview 5 / workflow 3 / mcp 2 / status 2） | `docs/api/http/routes.md:9-212` 行计数；`astrophoto/api/routes.py:53-54` 仅在 `processing_bundle` 存在时加 siril 组 |
| MCP 77 = 73 分类 + 4 入口；8 个分类 | 分类工具名计数 73（`inventory.json:19408-25035`）；`mcp/src/astrophoto_mcp/discovery.py:20` `ENTRY_POINTS` 恰为 4 个；`discovery.py:7` 8 个 `Category` |
| `version` 返回 MCP 包名+版本，扩展版本在 `GET /status` 的 `extension.version` | `mcp/src/astrophoto_mcp/tools/status.py:18-21`；`astrophoto/system/status.py:71` |
| `StorageError` 只带 `code`/`details`，`message` 仅作 `str(exc)`；错误封装 `{"error":{code,message,details?},request_id}` | `astrophoto/core/errors.py:8-12`；`astrophoto/api/errors.py:8-13` |
| 9 个 `status`、5 个 `step`、`USER_ERRORS` 五码、30 秒重试、`waiting_user` 不沿用恢复来源、`relocating` 不新起尝试、`resetting`→423、`closing/closed`→503 | `astrophoto/storage/lifecycle.py:29-31,118-120,236,242-249,273,733-735,174`；`astrophoto/core/error_catalog.py:86-88,37,48` |
| 搬迁 step = preparing/copying/verifying/switching/failed；preflight 返回 7 个字段 | `lifecycle.py:269,305,310,316,353`；`astrophoto/storage/data_root.py:409-411` |
| `roots.json` 条目含 `active/previous/aliases/opened/host_temp` 与回执；`root-link.json` 为 `{anchor,instance_id}` | `data_root.py:121,216,306,455-466` |
| `manifest.json` 无内容而缺失时报错不补建；`settings.json` 四字段 | `initializer.py:134-145,176-179` |
| 镜像前缀 `/astrophoto-instance/{uuid}/astrophoto/v1/**`、排除 `mcp` 组与 `/canvas/socket`、要求 `X-AstroPhoto-Agent: 1` + 单值 `X-AstroPhoto-Runtime-ID`、否则 403 | `astrophoto/host/bootstrap.py:29`；`astrophoto/api/routes.py:86-104` |
| 监听只接受 `Host: 127.0.0.1:8765`、拒 `Origin/Forwarded/X-Forwarded-*/Sec-Fetch-Site`、回环对端 | `astrophoto/host/mcp_runtime.py:39-53` |
| `HOST_NOT_LOCAL/DEPENDENCY_MISSING/CODE_MISSING/PORT_IN_USE/START_FAILED` 与修复命令 | `mcp_runtime.py:82,111-124`；前端 `McpIndicator.tsx:75` |
| MCP 四层目录且唯一装配点 `server.py`；`tests/packaging/test_mcp_boundary.py` 存在 | `mcp/src/astrophoto_mcp/{tools,operations,api,protocol,server.py}`；`tests/packaging/test_mcp_boundary.py` |
| 名称空间/NFC+casefold/`ASSET_NAME_CONFLICT`/删除释名/` (2)`(3)` 且 ≤120 字 | `catalog/rules.py:47-49`；`catalog/queries.py:33-38`；`database/equipment_models.py:81-84`；`catalog/service.py:321-331` |
| 可绑定矩阵与 `INVALID_CALIBRATION_MASTER`；±1 °C；Bias 三值提示 | `catalog/rules.py:59-60,83,113`；`catalog/queries.py:143-152` |
| 项目“同一父文件夹去重、不同文件夹可重复、同父节点名称唯一” | `assets/projects/service.py:104-115` |
| 温度/尺寸/通道行为、`master_frame` 展示、按 `image_result` 引用 | `rules.py:103-113`；`catalog/queries.py:197`；`projects/schemas.py:20` |
| 节点 71 = 5 + 66、16 组、201 命令 | `tests/nodes/test_registration.py:127-143`；`extension/siril/command_presentation.py:341-358`（16 条）；`registry.py` 66 项 |
| Siril 仅 asinh/autostretch 用公共声明，注册表 `_registered_declaration` 归一 | `grep '_dependencies import .*(Input|NodeDefinition)'` 仅两处；`extension/siril/registry.py:76-84` |
| 版本窗口半开区间、`range` 只报下界、Siril `=1.4.5`、`software.py` 抛 `SIRIL_VERSION_MISMATCH` | `astrophoto/host/compatibility.py:11-28,53`；`extension/siril/software.py:83` |
| `pyscript` 白名单/`set` 只标量；`SIRIL_SCRIPT_NOT_CONFIGURED` | `extension/siril/session.py:68-88` |
| 预设无名称、±1 °C 去重、导入自动收录（默认 Binning 且未确认不收录）、5 个 MCP 工具 | `equipment/devices/presets.py:24-42`；`tools/equipment.py:30-52`；`tools/library/assets.py:101` |
| 索引行号抽查：`__init__.py#L11`、`host/extension.py#L96`、`tools/canvas.py#L95`、`ImportAssets.vue#L413`、`AssetsLibrary.test.ts#L835`（帧移除用例） | 各文件对应行 |
| `FRAME_TYPE_REQUIRED` 已从 docs 移除（全仓仅报告提及）；`library_import_status` 路径 `{id}` 接受 UUID/`IMP-` | `astrophoto/assets/imports/schemas.py:151-152`；`routes.md:107` |
| `publishing.md` 的临时目录 + `zip_files` 描述 | `scripts/release.py:143,155-158`；文件筛选 `release.py:59-66`（`git ls-files --cached --others --exclude-standard`） |
| `diagnostics.md` 的 `host` 回落与 `mcp.log` 丢弃记录、`rejected` 结果 | `astrophoto/system/runlog.py:149`；`mcp/src/astrophoto_mcp/runtime/runlog.py:224,313` |
| 官方日志/MCP 目录与 30 秒/保留一致性；`runtime/logs/mcp/` | `runlog.py:23,71`；`tests/backend/test_runlog.py:13` |

---

### Finding: P0/P1

**1. P0 — 产品场景页把“存储位置迁移”写成不存在，且与本轮同页陈述自相矛盾**
- 位置：`docs/product/场景/AstroPhoto 数据目录 生命周期.md:167`（§7.4，本轮新增）、`:164`（§7.2，保留句）。
- 证据：§7.4 写“当前界面只有按路径整体搬迁”，§7.2 写“更改位置…不会自动复制或搬迁文件”。但移除存储位置会迁移受管文件：`astrophoto/storage/routes.py:95-99` → `astrophoto/storage/migration.py:138-175`（无文件才直接注销，有文件则创建 `migration` 作业并搬移）；前端移除对话框要求选择目标位置（`frontend/src/features/storage/StoragePage.vue:348-358`，文案 `frontend/src/i18n/locales/zh/sidebar.json:412-417`“将「{name}」的受管文件迁移到哪里…将移除此位置”）；`docs/domains/storage.md` 也写“删除位置涉及搬迁时…保留错误码”。
- 最小修法：把 §7.4 改为“不提供按单个素材选择迁移的界面入口；现有迁移按存储位置移除或数据目录搬迁整体执行”，并删掉 §7.2 的无条件“不会自动复制或搬迁文件”。

**2. P1 — 新链接指向本轮仅存在于未跟踪状态的归档文件**
- 位置：`docs/architecture/frontend.md:109` → `.agents/features/archive/2026-12-05-01-standardization/UI.md#2-节点错误与详情`。
- 证据：`watchdog_diff` 的 untracked 列表中含 `.agents/features/archive/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`，同时 diff 删除 `.agents/features/2026-12-05-01-standardization/*`。`tests/packaging/test_document_navigation.py:16-44` 以工作树路径解析链接，本机通过；干净检出（未 `git add` 该目录）会失败。锚点本身正确（`UI.md:39` 为 `## 2. 节点错误与详情`）。
- 最小修法：本次提交必须包含该归档目录（与 `.agents/features/archive/completed/**/log.md` 一并），否则回退该链接到现行页面。

**3. P1 — 与同日已确认的用户决定相反**
- 位置：`docs/product/场景/素材设备预设与项目.md:8`“仍属目标概念，尚未实现，去留待确认”；`:90`“拍摄组合及其预设关联尚未实现，去留待确认”。
- 证据：`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/phase-04-decisions.md`“已确认：保留拍摄组合作为产品目标”（含“一个拍摄组合关联一个拍摄预设”）。第三阶段 lane 被隔离于该文件，因此这是流程性冲突而非写错；但页面本轮被修改，现文本与已确认决定相反。
- 最小修法：改为“拍摄组合保留为产品目标（已确认），尚未实现”，或由主 Agent 明确排入第四阶段任务。

### Finding: P2（建议级，可后续）

4. **同一“73”在两页用不同标签**：`docs/api/README.md:21-23` 称“分类工具 73”，`docs/integrations/mcp.md:23` 称“73 个业务工具”。73 内含 `version`、`connection_status`（`inventory.json:20108,20132`，属 `connection` 分类），故“业务工具”不准；数字本身无误。
5. **重复定义同一规则**：`docs/api/README.md:28`（私有实例前缀全文）与 `docs/architecture/overview.md:28`（同一规则再述一次，含头名与 403）重复；另 `api/README.md:28` 称“业务路由”，实际镜像是“除 `mcp` 组与 `/canvas/socket` 外全部”，含 `status` 组（`routes.py:87-90`）。
6. **手写数量无测试守护**：`docs/api/README.md:17-24` 的 149/134/77/73/4 只存在于手写页；`tests/packaging/test_api_inventory.py` 只比对 `inventory.json` 与生成页（`:15,114,132`），增删路由/工具时该表会静默漂移。建议加一条断言或改成指针。
7. **同轮两页重复错误封装**：`docs/api/http/README.md:11` 与 `docs/api/http/examples.md:7` 同段重复定义 `error.code/message/details`；examples 页保留一句并链接即可。
8. **登记文件表不完整**：`docs/domains/storage.md:120-125` 未记 `manifest.json` 在初始化完成时把 `initialized` 置 true 的回写（`astrophoto/storage/runtime.py:163`）、`bootstrap_database` 临时字段（`astrophoto/storage/recovery.py:53`），也未记 `roots.json` 的 `initial_manifest`（`data_root.py:216`）。
9. **悬空交叉引用**：`docs/product/场景/素材设备预设与项目.md:14,28` 说“各设备类型适用哪些字段见[设备与设备组合]”，但 `docs/domains/equipment.md:15` 只写“类型适用的技术参数”，无映射；映射实际在 `frontend/src/features/equipment/components/deviceSpecifications.ts:3-9`。建议补表或删“各设备类型适用哪些字段”。
10. **版本说明式残留**：`docs/domains/equipment.md:5`“适用于 AstroPhoto Extension / MCP 0.0.1”与单包共用版本契约（`docs/development/publishing.md:3,7`；`mcp/src/astrophoto_mcp/__init__.py` 从根 `pyproject.toml` 取版本）不符且写死版本号。
11. **索引缺口（`docs/README.md` 权责表 vs 实际文件）**：`docs/product/场景/AstroPhoto MCP 生命周期.md`、`docs/product/场景/项目初期.md` 在 `docs/**`、`AGENTS.md`、`.agents/skills/**` 内均无入链（仅 `数据目录 生命周期.md`、`素材设备预设与项目.md` 被 `requirements.md:55`、`assets/overview.md:5,58` 引用）；`architecture/diagram.md` 仅经 `overview.md:7` 可达；`docs/README.md:22` 的 `feature-lifespan` 为纯文本（同页其他 skill 用链接）。属既有缺口，本轮修改了两篇孤儿页却仍未挂入索引。
12. **预览倍率页间不一致 + 已确认目标未落文档**：`docs/domains/workflow.md:10` 列 1/2/4/8，`docs/domains/siril.md:106` 与 `docs/product/extension/overview.md:32` 只到 1/4，代码支持 1/2/4/8（`frontend/src/features/nodes/preview/NodePreview.tsx:14-17`，`CommonNodePreview.tsx:244` `allowEighth`）；`phase-04-decisions.md` 已确认 1/16。本轮未改这些行，属遗留风险，不构成本轮新增矛盾。
13. **错误码枚举漏项**：`docs/integrations/mcp.md:11` 的 `HOST_NOT_LOCAL/DEPENDENCY_MISSING/CODE_MISSING/PORT_IN_USE/START_FAILED` 缺 `SERVER_STOPPED`（`astrophoto/host/mcp_runtime.py:131`）。
14. **术语/文字**：`docs/integrations/mcp.md:21` 的“工具面”是 tool surface 直译，本地风格多用“工具/能力”；`docs/development/publishing.md:24` 未提 stage 目录另有 `git init` + `git add`（`release.py:155-158`），按字面复现 `zip_files` 会失败。
15. **代码注释与文档相反**：`__init__.py:1` 仍写“MCP is independently launched.”，与本轮确立的“内置监听”相反（代码未改，仅提示后续清理）。

---

### 测试

**未执行**（本 lane 无 shell/写文件工具）。请主 Agent 运行：

```sh
uv run pytest tests/packaging -q -p no:cacheprovider
```

静态预判（逐条核对，非运行结果）：
- `test_maintained_markdown_links_resolve`：新增/改动链接目标均存在——`scripts/{api_inventory,render_api_reference}.py`、`astrophoto/host/bootstrap.py`、`astrophoto/api/routes.py`、`api/mcp/README.md`、`architecture/diagnostics.md#版本与支持范围`（`diagnostics.md:55`）、`AGENTS.md#用户可见前端改动`、`tests/packaging/test_contents.py`、`tests/nodes/test_registration.py`、`extension/siril/{command_table,command_presentation}.py`、`archive/2026-12-05-01-standardization/UI.md#2-节点错误与详情`；行锚点 `L11/L96/L95/L413/L835` 均在上界内。**风险仅为本报告 Finding 2 的未跟踪文件**。
- `test_feature_lifespan_skill_and_archive_logs_available`（本轮替换旧断言）：`.agents/skills/feature-lifespan/SKILL.md` 含六个章节（`:40-58`）；`archive/{completed,abandoned,paused}/**/log.md` 命中 8 个文件，全部含六章节（逐个 grep 确认）。旧断言 `feature-pipeline/templates/*` 的失败是**既有问题**：`.agents/skills/` 现无 `feature-pipeline`（仅 `feature-lifespan`），且 `.agents/features/2026-12-06_.../log.md:4,128` 记录“本轮之前实测 3 通过、1 失败，失败为旧 feature-pipeline 断言”。本轮改动属修复，不是新引入失败。
- `test_document_ownership_entrypoints_and_retired_paths`、`test_maintained_docs_exclude_retired_contracts`：涉及文件均存在，docs 新增文本未含 `alembic`、`/previews/autostretch`、`astrophoto_import_roots`。
- `test_rendered_reference_is_up_to_date`（同目录）：`scripts/render_api_reference.py:12` 的分组标签已同步 `docs/api/http/routes.md:5`“宿主路径导入”，一致。

### 剩余风险

- 我无法审阅**已提交区间**（`watchdog_diff` 不覆盖）；`AGENTS.md`、`.agents/skills/feature-lifespan/**` 的现行文本只能按工作树核对，其变更是否已在提交中不可见。
- 归档迁移（旧平铺目录 → `archive/{状态}/{性质}/`）使归档内既有相对链接大面积失效；`test_maintained_markdown_links_resolve` 不扫描归档，故不会被发现，但 `docs/**` 有 20+ 条链接进入这些归档路径（如 `product/workflow/overview.md:12-59`、`product/requirements.md:70,72`），任何一次再搬迁都会立刻造成断链。
- `docs/api/inventory.json` 与生成页未在本轮 diff 中变化，说明生成脚本未重跑；若实际路由/工具已变，手写数量表与清单可能已漂移（本轮无证据表明已变）。
- 产品页与 `phase-04-decisions.md` 的其余已确认项（1/16 预览、设备表单折叠高级字段、统一导入入口、预览倍率随工作流保存）尚未落入本轮 docs，需第四阶段统一收口。

---

## 待落盘文件内容

目标路径：`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-03-review.md`
（无写文件工具，无法写出；上文即为完整内容，请运行时落盘。若需我改写结构或压缩篇幅，请告知。）
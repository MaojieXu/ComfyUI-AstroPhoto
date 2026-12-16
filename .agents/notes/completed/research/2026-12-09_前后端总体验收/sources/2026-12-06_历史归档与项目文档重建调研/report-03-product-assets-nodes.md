# report-03：产品素材页、扩展页与节点清单迁移

| 项 | 值 |
| --- | --- |
| 通道 | 第三轮 lane「产品素材/扩展页与节点清单」（此前 429 未启动，重新派发） |
| 日期 | 2026-12-06 |
| git HEAD | `d9807ba`（工作树含其他通道未提交改动） |
| 写入范围 | 仅 `docs/product/assets/overview.md`、`docs/product/extension/overview.md`、`docs/domains/node-list.md`，以及本报告 |
| 未触碰 | 代码、测试、其他 docs、`.agents/features/archive/**`、`report-03.md` 及其余 `report-03-*.md`；无 git 写操作；未删除文件 |
| 证据分级 | 【读】逐行通读；【码】静态阅读源码/脚本核对；【跑】已执行命令 |

## 1. 迁移条目

| # | 条目 | 来源 | 目标章节 | 处理 |
| --- | --- | --- | --- | --- |
| 1 | 逐帧移除的两处证据锚点已漂移 | `report-02-a11-library-http.md` §6.1 A-1、§4 | `docs/product/assets/overview.md#素材导入`「导入需求对照」第 1 行 | 【跑】改 `ImportAssets.vue#L349`（实为 `} catch (cause) {`）→ `#L413`（逐帧条目与移除按钮）；改 `AssetsLibrary.test.ts#L753`（实为筛选菜单用例）→ `#L835`（同名逐帧移除用例） |
| 2 | `POST /assets/{id}/relocate` 已移除，产品页不得再宣称引用重定位 | `report-02-a11-library-http.md` §6.1 A-2、§6.3 C-1 | `docs/product/assets/overview.md` 全页 | 【跑】`grep -rn 引用重定位 docs/` 0 命中；`grep -rn "/relocate" astrophoto/assets/` 0 命中。产品页无该表述，未改。生成页标题已由其他通道改为「宿主路径导入」（`docs/api/http/routes.md:5`） |
| 3 | 16 个分组与 `PUBLIC_WORKFLOW_GROUPS` 一致 | `report-02-a10-node-locale.md` §7 A6、§3 F9 | `docs/domains/node-list.md` 全部 `###` 分组 | 【跑】逐组比对分组名与组内节点数，16/16 一致（见 §4）。按指示未改分组 |
| 4 | 节点数量口径 | `report-02-a10-node-locale.md` §1.3、§6 | `docs/domains/node-list.md` 首段 | 【跑】写入 71 个节点 = 5 个公用 + 66 个 Siril、分属 16 组、取自 201 条命令；补 `command_table.py`、`test_registration.py`、`command_presentation.py` 三处权威链接 |
| 5 | 旧 `WORKFLOW_GROUPS`/`EXPORT_GROUP` 与旧翻译键的文档残留 | `report-02-a10-node-locale.md` §7 A6 | `docs/domains/node-list.md`、`docs/product/extension/overview.md` | 【跑】`grep -rn`「02 基础处理\|03 图像增强\|04 分析与高级工具\|05 保存与导出\|01 准备与叠加\|01 校准与叠加\|运行与会话」`docs/` 0 命中。docs 无残留，未改；代码/locale 残留见 §3 |
| 6 | 归档 `PRD.md` 行号锚可点击性 | `report-02.md` §9 D18、`report-02-a10-node-locale.md` §1.1 | `docs/product/extension/overview.md` 全页 23 处、`docs/product/assets/overview.md` 全页 22 处归档锚 | 【跑】逐条解析：目标文件存在、行号在范围内、所指行为对应标题或需求行（如 `2026-11-29-01/PRD.md#L19`→`### R11 — RGB / LRGB 合成`）。锚点未搬迁也未漂移，保持行号锚，未改 |
| 7 | `__init__.py#L85`/`#L90` 越界（该文件现 14 行） | 本轮新增核对（`report-02-a10-node-locale.md` §4.2 指向 `overview.md:61`） | `docs/product/extension/overview.md`「外部软件集成」1–2 行、「PixInsight」2–3 行 | 【跑】`宿主装配`/`现行 Bundle 装配` 改指 `__init__.py#L11`（`AstroPhotoExtension(SirilBundle())`）；`宿主注册`/`现行节点注册` 改指 `astrophoto/host/extension.py#L96`（`get_node_list`） |
| 8 | `mcp/.../tools/canvas.py#L142` 越界（该文件 134 行） | 同 #7 | `docs/product/extension/overview.md`「外部软件集成」第 3 行 | 【跑】改指 `#L95`（`node_search`，同处 `node_describe` 在 `#L101`） |

## 2. 改动与行数变化

| 文件 | 行数 | diff | 改动 |
| --- | ---: | --- | --- |
| `docs/product/assets/overview.md` | 135 → 135 | +1 −1 | 1 行内 2 处行号 |
| `docs/product/extension/overview.md` | 76 → 76 | +5 −5 | 5 行内 5 处链接目标 |
| `docs/domains/node-list.md` | 163 → 163 | +2 −2 | 首段补充数量口径与三处权威链接；次段补「节点数和分组数变化时同步首段统计」 |
| 合计 | — | +8 −8 | — |

`docs/product/assets/overview.md` 工作树原为 LF，已按 `core.autocrlf=true` 与其余 docs 统一回 CRLF；提交差异仍为 1 行。

## 3. 保留待决项

| 编号 | 事项 | 现状证据 | 为何不处置 |
| --- | --- | --- | --- |
| D16 | 节点迁移双轨（64/66 个节点文件仍 import 旧 `extension/siril/node_definition.py`） | `report-02-a16-library-modular.md` §3 A-01、`registry.py:73-87` 的 `_registered_declaration` | 未获裁决，不在文档侧单方定性；`node-list.md` 只记公开节点集合，未描述迁移状态 |
| D17 | 47 条 DECISIONS / 126 条 COMMANDS 的长期落点 | `report-02-a10-node-locale.md` §7 A1/A2、B2 | 落点未定；`node-list.md` 只补命令总数（201）与公开子集（66），未搬入取舍表 |
| — | 节点双语取舍 | `report-02-a10-node-locale.md` §7 B3、C1 | 属待裁决；`node-list.md` 维持「节点名称」单列中文，未增双语列 |
| — | 旧分类键与中间分类的代码残留 | 【跑】`GROUPS` 共 29 键，其中 16 个为 `PUBLIC_WORKFLOW_GROUPS`，13 个为旧/中间键；`locales/*/main.json` 仍含旧分类键（`report-02-a10-node-locale.md` A6） | 属代码与 locale 清理，本通道只允许改文档 |
| — | 「引用导入 / 外部路径登记」是否为目标能力 | `report-02-a11-library-http.md` §6.2 B-1 | 已在产品页以「不支持引用导入」表述两次，与 `docs/product/requirements.md:53` 一致；`docs/domains/storage.md:81` 的对立表述不在本通道文件内 |

未删表：`node-list.md` 的 71 行节点表与 `extension/overview.md` 的 22 行需求表均保持原样。

## 4. 验证命令与结果

| 命令 | 结果 |
| --- | --- |
| 【跑】`pytest tests/packaging/test_document_navigation.py tests/nodes/test_registration.py -q` | `10 passed`（链接、锚点、行号范围、注册集合、Schema、翻译键一次通过） |
| 【跑】自写只读脚本解析三文件全部 markdown 链接 | 文件存在、`.md` 行号锚在范围内、标题锚命中，0 问题 |
| 【跑】自写只读脚本比对 `node-list.md` 与 `PUBLIC_WORKFLOW_GROUPS` | 16/16 分组名与组内节点数逐一相等 |
| 【跑】`command_table.py` 长度 / `NODE_DEFINITIONS` 长度 / 文档表行 | `201` / `66` / `71`（5 公用 + 66 Siril） |
| 【跑】越界锚点复核 | `__init__.py` 14 行、`canvas.py` 134 行，原 L85/L90/L142 均越界；新锚点命中目标符号 |
| 【跑】`grep` 旧分组标签 / `引用重定位` / `/relocate` | 三项在 `docs/` 与 `astrophoto/assets/` 均 0 命中 |
| 【跑】`git diff --cached --name-only` | 空，无暂存文件 |

## 5. 未覆盖

1. 未启动真实宿主（8188），未预览任何界面；`node-list.md` 的端口与选项描述仍以源码和 `tests/nodes/siril_schema.json` 为准，未做界面核对。
2. `docs/product/assets/overview.md` 与 `docs/product/extension/overview.md` 中仍有约 20 处代码行号锚落在目标符号上一行（多为空行或装饰器行），指向的文件正确、行号偏 1–2 行。本轮按「最小 diff」只改了越界锚点与任务点名的 2 处，其余未动。
3. `docs/product/assets/overview.md` 第 1 行沿用「已通过 Chromium 组件用例」表述，组件用例未运行，只核对了用例名与场景一致。
4. 47 条 DECISIONS、126 条 COMMANDS、201 条命令的产品去留未迁移，也未逐条比对（D17 未决）。
5. `locales/zh/main.json`、`locales/en/main.json` 的旧分类键是否仍被宿主或前端读取未核（属 C5）。
6. 未运行 `ruff`、`pnpm typecheck/lint/build`、MCP 测试与 `tests/integration`。

# tests 与 scripts 迁移方案审计

**结论：原稿不能照单执行。修订后可按条件实施。** 条件是先建立同环境的逐项运行基线，再按 S1–S5 验证。没有发现必须改变 D1–D7 的事项。用户追加授权后已直接修订计划和日志，尚未迁移文件或改动实现。

## 取证范围

以下行号均指 Git 提交 `dabc71a6`，可用 `git show dabc71a6:<路径>` 回看。P01、P02 分别为同目录 plan-01、plan-02。依据 log、guide、两份计划、evidence 索引和报告 05–09 的相关段落核对现行源码、CI、配置及文档。用 git status、ls-files、git grep、rg、Python AST 和 pathspec 复核，未采信未复现实验作为通过依据。

使用项目 `.venv/Scripts/python.exe -B -m pytest --collect-only -q -p no:cacheprovider`，另限定 tests/nodes 和 tests/integration（排除 host，带 --trace-config）。共 1640 项，backend 854、integration 332、mcp 380、nodes 39、packaging 35。非 host 集成 331 项。仅收集不能证明任何用例通过。

## 发现与修订

按项目分级，无 P0。以下均为原稿风险，实际发生频率未知。修订指计划已改，落地效果未验证。

### P1 影响执行或覆盖

1. **节点拆分边界错误。** P01:19,172、P02:75。按 147–176 剪切会截断列表推导，丢下依赖 by_id、definitions 的断言。原 `tests/nodes/test_registration.py:35-135,136-156,173-180,181-239,240-250` 分别含专属执行、共享装配、快照、专属契约、公共节点。另见 `test_cfa_extraction.py:9-21` 与 `test_resampling_registration.py:7-11`。S2 已明确四个整文件、三个函数和一个混合函数的处理，根保留全注册表和 locale 同步。
2. **fixture 搬深一层且作用域变化。** P02:52-53 原样搬会用 `tests/__init__.py` 装配。根 autouse 无法保证独跑 software 时子解释器继承 src。见 `tests/conftest.py:12-27,114-132` 和 `tests/backend/test_siril_process_tree.py:57-79`。S1 共享两项 fixture 并修正根，S2 明确 Windows 子进程路径和独跑验证。
3. **CI 分组与测试数量不闭合。** P01:214,267、P02:72-79,143-152。原 CI 显式传目录，增加 testpaths 无法覆盖它。只加整棵 Siril 会改变 HTTP 观察范围，两个任务都加则重复。见 `.github/workflows/ci.yml:38-55`、`tests/library_http_report.py:47-81`。S2 分开加入对应子目录，非 host 集成仍是 331，迁出 6 项后根单跑仅 325。P02:147 的 327/1 不能作目标。
4. **S3 会改坏保留脚本并掩盖工具失效。** P01:212-213、P02:101-118。7 处导入只有 `tests/integration/test_photography_library.py:1477-1478` 需改。其余为 `tests/packaging/test_api_inventory.py:12,116,141`、`test_contents.py:12`、`test_versions.py:5`、`tests/nodes/test_registration.py:150`。迁后 `scripts/seed_equipment_fixture.py:13` 会指向 tests/src，`scripts/test_performance_report.py:16-25,46,120` 会扫描 tests/tests。S3 修改定位和扫描范围，分别验 CLI、导入和两树工具命中。
5. **忽略文件不等于拒绝篡改。** P01:207-209、P02:78-79,96。实测 `.comfyignore:17` 的现行规则已匹配嵌套 README、JSON、Python。正常打包另有 `tests/packaging/test_contents.py:149-153`。但 :29-45 的泄漏样本在打包后写入，`scripts/release.py:120-135` 允许该位置的 .py。S2 补 ZIP 路径段拒绝和参数样本。:81-117 的 required 不含新测试，保持不变。
6. **验收无法证明覆盖不变。** P02:59-63,85-91,143-152 未生成 S1 对照文件，原始输出含耗时，改名和拆分无法仅按前缀解释。总数相同可掩盖跳过互换与删断言。现按路径和函数映射、结果及原因、断言差异三层核对。新注册项与泄漏样本各加 1，预计 1642，非实测结果。
7. **越界扫描和漏验。** `tests/backend/test_error_catalog.py:10-12` 递归扫描 software，迁入的测试会被当作生产代码。`tests/packaging/test_document_navigation.py:19-26` 没有从包内 README 出发校验。`src/frontend/package.json:33` 仅运行 siril-host，未执行 siril-presentation。S2、S4 分别补边界、两处实际快照路径及文档出链检查。

### P2 归属与说明

1. P01:34,168-170,306-319 与 P02:71-73 冲突。按旧表会拆分 D4 或漏掉无下划线文件。修订后统一用 57 个整体移动，分类见 A2。
2. P01:218,225-234 与 P02:122-130。原稿泛化要求改写未移动的 API 和 skills 链接，漏了案例索引及 `docs/modules/nodes.md:3,180` 的语义同步。S4 改为逐目标判断，并补手动冒烟、环境变量和脚本索引。
3. P02:104-107 让 S2 提交后的 `scripts/check_node.py:65-85` 指向失效文件。依 D6 在 S2 同步删除，S3 复核。:60,86-92 还组合 locale 和前端检查，单独 pytest 选择器不能替代全部功能。

## 14 条核对结论

原 P01 §1.2 实际有 12 项，A1 全部核对。以下判断针对修订前版本。

| 编号 | 结论 | 依据 |
| --- | --- | --- |
| A1 | 有问题 | 逐项见下表。 |
| A2 | 有问题 | 57 个文件确实存在，列出的 16 个均存在，余下 40 个带下划线和 1 个 test_siril.py。AST 分类为 15 无直接项目导入、37 仅 node_results、1 仅 errors、2 两者、2 其他。见 edge_preserving:37、rgradient:46-48、test_siril.py:17-23。 |
| A3 | 有问题 | 见 P1-1，8–32 也覆盖所有注册节点，属于项目横向检查。 |
| A4 | 通过 | 排除历史 Feature 与脚本自身，未检出 check_node、test_performance_report 的现行调用，无法证明无人手动使用。seed 与 render 的调用已确认。 |
| B5 | 有问题 | 见 P1-2 至 7。pre-commit:1-10 无路径绑定。pyproject:64-66 的 -p mcp 实测加载虚拟环境 mcp，未证明有必要移除。docs/api/mcp/contracts.md:18 等指向未迁文件，http-develop/references/development-workflow.md:41-45 同理。 |
| B6 | 有问题 | S2 与 §5.1 拆分指令冲突。S3 涵盖 §5.3 的移动但错误改写保留项。S4 缺 §5.5 原第 227 行案例索引。 |
| C7 | 有问题 | log:94 与 P01:306-311 提到代价及根负向替代，P02 未交代。根 test_api_inventory.py:20-37 的表级检查不等价于 test_siril_api.py:222-254 实际执行与两次 404。 |
| C8 | 有问题 | P01:32,170 与 log:95 标出三例，但 P02:72 未列名称，P01 要求拆分。三例不是逐用例穷举。 |
| C9 | 通过 | P01:134 仅警告禁止该写法，P02:52-53 用直接导入。原探针未复现。 |
| D10 | 有问题 | P1-6。收集只能证明发现，执行记录查漏跑和跳过，内容须逐断言复核。 |
| D11 | 有问题 | P1-2 至 7。保留 pythonpath 与 CI 的 python -m pytest，不删除 confcutdir。独测验证 fixture，不能凭根全量通过推断。 |
| D12 | 无法验证 | 上次迁移 Feature 的 log.md:137 记载 1581/59，合计与当前收集相符，当前通过与跳过分布未验证。 |
| E13 | 通过 | AGENTS.md:56-59 暂缓逐源文件映射。D1、D2 仅调整已确认范围，不移动产品逻辑。 |
| E14 | 有问题 | AGENTS.md:87-90 与项目 feature-lifespan 技能:70-73,113-117 要求区分阶段。原 P02:40-47,139-153 未交代闭环与实施后独立审查，现已补明。 |

### A1 逐项核对

| 项 | 结论与证据 |
| --- | --- |
| P1-1 | 通过。test_siril.py:764,804,1083,1587,1692,1934 确有两层行为。 |
| P1-2 | 有问题。见 A2，不能凭导入数量判断所有断言。 |
| P1-3 | 有问题。依赖成立，另有 test_siril_api.py:222,349 和子进程环境。 |
| P1-4 | 通过。节点 background:32、registration:173、rgb_composition:23，前端 siril-host:11、siril-presentation:8，快照 66 键。 |
| P2-1 | 通过。test_fits_png.py:10、test_storage_init.py:429、test_canvas_api.py:17-18、test_preview_result_routes.py:16 均使用 Siril。 |
| P2-2 | 通过。tests/host 仅 node_components_smoke.py，pyproject:56-62 未列。 |
| P2-3 | 有问题。vitest.config.mts:25-32、tsconfig.json:27 和 package.json:26-36 支撑工具差异，development.md:84 已说明定向运行。 |
| P2-4 | 通过。AGENTS.md:96-105 与 development.md:98-105,216-227 命令覆盖不同，MCP 局部 fixture 见 tests/mcp/conftest.py:7-9。 |
| P2-5 | 有问题。CLI 变量 10 文件 54 行。development.md:174-177 已含迁移证据变量。test_storage_reset.py:332,356 还有备份盘门控。 |
| P2-6 | 通过。限仓库现行静态引用，见 A4。 |
| P2-7 | 有问题。5 个文件 7 处，见 P1-4。 |
| P2-8 | 通过。import_library_test_assets.py:22 的裸导入依赖同目录与搜索路径。 |

## 决策和未验证范围

文档修订后运行 `.venv/Scripts/python.exe -B -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider`，4 项通过。跟踪文件的 `git diff --check` 通过。该结果只覆盖当前文档。

- D1 支持，须同步发行、生产扫描和 CI。D2 支持，根保留跨组件与公共契约。
- D3 支持，根单跑不再验证实际 HTTP 404，联合集成保留。D4 支持，项目层三例随迁，未来纯化另行定范围。
- D5 支持，需共享路径 fixture 和替身。D6 支持，退役组合入口需记录替代步骤。D7 支持，包内 README 需验证出链。
- 未验证迁移后代码、全量运行结果、真实宿主、外部 CLI、其他平台、CI、发行包及参考仓库行为。未对 1966 行文件逐用例做业务归属裁定。历史探针和参考项目经验不作为本轮通过依据。

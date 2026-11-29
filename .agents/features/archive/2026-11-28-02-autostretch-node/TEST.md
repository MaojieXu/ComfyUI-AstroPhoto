# 自动拉伸节点精简 — TEST

## 修复复测

本轮复测覆盖此前四项失败。环境为 Windows、Siril 1.4.5、ComfyUI 0.46.0 / Frontend 1.59.6。下方“当前测试收尾”是修复前的复现记录。

| 范围 | 状态 | 验证证据 |
| --- | --- | --- |
| R21、R25–R30 可选路径输出 | 通过 | 测试替身使用与宿主相同的 ExecutionBlocker 导入位置。Python 通过单张/批量、文件提取及固定槽位回执。隔离宿主跑通原失败的裁剪 → 像素合并，确认有效路径传给下游、未使用槽的回执为 null。 |
| R28–R29 配准、叠加及参数 | 通过 | 真实 Siril 的普通手动参考配准、Drizzle 配准到叠加和分离剔除图通过。参数回归检查显式归一化、默认、关闭三种情况。真实 RGB 合成帧中位数叠加使用 `-norm=add -fastnorm -rgb_equal`，三通道背景中位数一致。发布测试注入一次 WinError 5，确认重试成功；永久发布失败仍回滚。 |
| R23、R34 缓存身份及 Windows 清理 | 通过 | 默认缓存归属标记在存储初始化时建立。真实叠加发布后，以默认缓存生成只读拉伸预览，主图和高低剔除图字节保持。注入一次 WinError 32，处理目录清理重试成功。Windows 持续占用仍按失败处理。 |
| R31–R33 公共目录和发布门禁 | 通过 | 通用编号排序测试、包边界和文档快照均通过；独立宿主中英文 × 经典画布/Nodes 2.0 的目录和裁剪恢复四组通过。 |

- Siril、节点、HTTP 与打包 Python 回归 **158 通过**，存储相关回归 **123 通过，2 跳过**（本机没有可用的第二卷）。入口和 JUnit 回执为 `.artifact/sfn-a20b24/results.xml` 与 `.artifact/sfs-ffab8c/results.xml`。
- 13 个 Chromium 测试文件 **76 项通过**，TypeScript 类型检查、生产构建、发布产物检查、Ruff 和 Siril 本地化检查通过。
- 独立宿主 `.artifact/fix-siril-337693/` 上跑通 AutoStretch 调参、对比、正式队列、工作流重开与裁剪到像素合并。完成后关闭 8194。
- 用户确认无需保留正在编辑的画布后重启 8188。旧的无标记节点缓存移入同一数据根的 `runtime/previous-node-cache-9a8f36a2`。已核对扩展状态正常、11 个 Siril 节点、前端资源 HTTP 200 及新标记。
- 待用户确认：真实观测数据的视觉体验。仍未覆盖此前列出的所有观测格式、设备与批量交互分支，GOAL 中的设计候选仍按其设计状态管理。

## 当前测试收尾

范围为本工作树已登记的 11 个 Siril 业务节点、相关来源节点、预览与路径结果契约。R31 移除的通用命令节点仅检查未重新注册。[GOAL.md](GOAL.md) 中的候选及公共预览去重方案按各自的设计状态保留，未纳入已实现行为验收。本轮使用 Windows、本机 Siril 1.4.5、独立 ComfyUI 0.46.0 / Frontend 1.59.6 和合成 FITS。实际观测素材、用户视觉验收与下列未覆盖分支仍单独跟踪。

| 范围 | 状态 | 当前证据与下一步 |
| --- | --- | --- |
| R1–R7、R16、R19 AutoStretch | 通过 | 独立宿主中预览随控件变化，Inspector 并排、滑动、单图、键盘和缩放、主题及中英文通过；队列正式运行成功，源 FITS 校验和保持，工作流重开保留参数和连线。 |
| R17–R23 来源、素材选择与结果生命周期 | 通过 | 来源、聚合、结果发布失败保留及节点撤销由 Python 回归覆盖。Chromium 来源选择替身补齐真实宿主连线对象后，组件回归通过。 |
| R24、R31–R33 注册、目录与本地化 | 通过 | 11 个节点的 Schema 基线、目录和翻译一致。真实宿主中英文 × 经典画布/Nodes 2.0 四种组合通过，覆盖裁剪选区和自定义标题保存重载。 |
| R24、R32 包边界 | 失败 | `tests/packaging/test_contents.py::test_public_sources_stay_independent_of_the_processing_bundle` 发现公共 `NodeTree.tsx` 内有 Siril 目录排序特判。保留原门禁，需处理公共组件与处理 Bundle 的边界后复跑。 |
| R25–R27 坏像素修复、校准、平场和 X-Trans | 通过 | Python 用例覆盖真实 Siril 单张与批量校准、CFA 坏像素、均衡平场，以及非 X-Trans 模式明确失败。真实 X-Trans 成功样本仍未执行。 |
| R28–R29 配准到叠加 | 待复测 | 首轮真实 Drizzle 在发布结果时出现 WinError 5；换隔离目录定向复跑，两条真实链路（普通手动参考帧、Drizzle 默认参考帧）通过，未证明 Windows 发布稳定。 |
| R29 叠加参数 | 失败 | 截取命令验证中位数 + 加法归一化，启用快归一化与 RGB 均衡仍只生成 `stack … median -norm=add …`，缺 `-fastnorm` 与 `-rgb_equal`。真实 Siril 主图和分离高低剔除图读取通过，不能替代这两个选项的映射验收。 |
| R30 裁剪 | 失败 | 真实 Siril 单张及混合 FITS 行序批量像素验证通过。真实宿主提交单张「裁剪 → 像素合并」时，在返回未使用的文件夹槽时失败。生产 `extension/siril/node.py` 访问 `io.ExecutionBlocker`，0.46.0 的公开接口不存在该成员，而测试替身提供了它。修复后复测单张、批量、其他可选槽及下游执行。 |
| R34 结果预览 | 失败 | 线性读取真实叠加主图、两张剔除图以及替身端口/只读契约通过；自动拉伸专项中，先发布节点结果再访问默认缓存，得到 `CACHE_IDENTITY_MISMATCH`。使用宿主临时缓存继续探查时，处理临时目录清理出现 WinError 32/5，回执为 `PREVIEW_FAILED`。需分别复测缓存初始化及清理；批量帧/多槽的真实宿主选择、过期和工作流恢复尚未验收。 |
| R35–R36 翻转、旋转和双层候选预览 | 通过 | 新增真实 Siril 用合成 FITS 校验横向、纵向翻转和 180° 旋转像素，并检查前后 PNG 不替换正式 FITS。Chromium 测试覆盖工作流参数恢复、两层重置、自动更新和已有的取消场景；实际观测数据、任意角度及全部插值方式未覆盖。 |
| 真实宿主视觉验收 | 待用户确认 | 浏览器自动化仅证明本轮断言和涉及的交互；禁用控件悬停、真实观测素材、真实批量帧与预览体验仍需用户确认。 |

本轮入口与结果：

- Python 首轮定向回归 `tests/nodes`、相关 Siril/聚合/结果存储后端、Siril/画布 HTTP 集成和相关打包契约共 **144 通过、3 失败**。Drizzle 定向复跑 **2 通过**。新加真实几何/剔除图用例 **4 通过**。首轮的生成路由文档快照差异经生成器同步，定向复跑 **2 通过**。公共节点树包边界的失败仍待修复。各计数内可能有复跑重叠。
- 前端定向回归 **12 个测试文件、58 项全部通过**。类型检查、Siril 本地化检查、Ruff 和前端发布产物检查通过。
- 独立宿主入口为 `frontend/tests/host/siril-presentation.mjs`、`frontend/tests/host/siril-host.mjs`。两个脚本均同步到当前 Schema，后者通过目录和 AutoStretch 验证后在裁剪连线处失败。隔离宿主及合成数据位于 `.artifact/test-close-b43a8d/`，测试结束已关闭该实例。
- 本轮更新测试位于 `tests/backend/test_siril.py`、`frontend/tests/components/SourceSync.test.ts` 和上述两个宿主脚本。生成路由表由 `scripts.render_api_reference` 同步。业务回归的失败保留为后续修复入口。

## 验证清单
| 需求 | 场景及预期 | 状态 | 验证入口 / 结果与限制 | Chat |
| --- | --- | --- | --- | --- |
| R1 | 自动拉伸隐藏命令详情，其他预览节点保留 | 通过 | ScientificNodes.test.ts；本机 Chromium 模拟宿主，15 项通过 | @chat1 |
| R1 | 前端构建、类型检查 | 通过 | pnpm run build；pnpm run typecheck | @chat1 |
| R1 | 宿主实际渲染、参数帮助、单色提示、预览状态及工具提示 | 未执行 | 8188 端口没有监听实例；需要目标宿主及输入数据 | @chat1 |
| R1 | Feature 及受影响模块完整回归、视觉验收 | 未执行 | 用户明确要求收尾时进行 | @chat1 |

## 重要验证记录
- @chat1：Vitest 首次因沙箱内浏览器缺失、随后因本地网络限制未运行；使用本机浏览器并获环境权限后 15 项通过。模拟宿主不能代替真实宿主验收。

## R2 验证
- @chat1 通过：节点注册测试 2 项，宿主替身核对浮点表示范围及负值后端校验。
- @chat1 未执行：真实 Node 2.0 加减、工作流保存重开、Siril 正式执行；以宿主实际复验结果为准。
- @chat1 通过：重启真实 8188 测试宿主后，状态接口正常，object_info 返回阴影裁剪 min/max 为有限浮点表示范围、步长 0.01，数据根与预览配置一致。Ruff 检查通过；未操作画布加减按钮。
- @chat1 通过：cli-to-node 通过 Skill 格式校验，三个本地引用均存在。此项验证仅覆盖 Skill 文档。

## R3 验证
- @chat1：Siril 1.4.5 独立实测带空格的绝对输入与输出路径成功，源文件字节未改变。
- @chat1：后端测试首次 52 通过 1 失败；修正两处旧输出身份断言后，真实 Siril 串联单项通过。完整相关回归尚未复跑。
- 未执行：特殊 FITS、最新结果替换及并发、下游失效、MCP 调参和用户界面验收。
- @chat1：修正断言后，使用真实 Siril 1.4.5 复跑 tests/backend/test_siril.py，53 项通过；未覆盖的特殊 FITS 与节点当前结果、MCP 等仍待验证。

- @chat1 通过：Siril、画布 HTTP、节点注册相关回归 74 项；当前结果真实 CLI、并发替换及 API 清单检查 8 项；前端组件与 API 测试 20 项，类型检查和构建通过。
- @chat1 通过：通过 HTTP 在 8188 真宿主使用临时 FITS 验证节点注册、队列复用同一预览结果 ID、第二个节点直接处理该 FITS，测试结果已清理。
- @chat1 通过：用户在 8188 生成的自动拉伸结果（阴影裁剪 -2.79、目标背景 0.25）经 HTTP 回读为 ready。数据根的 runtime/cache/nodes 下有同版本 result.fit 和 preview.png，Local Workspace 的 outputs 和 formal_outputs 无对应新结果。真实浏览器中的 MCP 连续调参仍未执行。
- 未执行：用户界面预览由用户完成。已模拟画布与 MCP 调参的接口交互，未驱动真实浏览器测试 Agent 调参。


---

## 合并来源：2026-11-28-01-document-contract-governance

# 文档体系与契约治理 — TEST

## 验证清单
| 需求 | 场景及预期 | 结果 |
| --- | --- | --- |
| R4 | 指定文档与 Feature 按责任迁移，原始阶段材料及未完成状态完整归档 | 通过：逐文件核对，迁移映射见 DEV；两份 Feature 的原内容、资源及四份调查和原前端规范保留 |
| R5 | 长期文档、入口、Skills 和活动 Feature 本地链接及锚点有效 | 通过：`tests/packaging/test_document_navigation.py` 4 项；指定归档另做本地链接与锚点检查 |
| R5 | HTTP 注册、MCP 运行时 Schema/注解与示例及生成页面一致 | 通过：`tests/packaging/test_api_inventory.py` 6 项；完整提取比较清单并刷新源码行号 |
| R5 | 文件权责、现行知识与证据边界清晰 | 通过：逐项对照原文、已确认 Feature、实际实现和导航；无法确认的输出字段与实机条件保留在 DEV |
| R5 | 检查修改的工程工具及包过滤 | 通过：四个 Python 生成/测试文件 Ruff；相关打包过滤测试 1 项；任务范围 `git diff --check` 通过 |

## 测试入口和结果

- `.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider`：4 passed。
- `.venv/Scripts/python.exe -m pytest tests/packaging/test_api_inventory.py -q -p no:cacheprovider`：6 passed；在允许本机回环的环境中执行，FastMCP 内存客户端验证自动、本机及远程三种注册模式。受限沙箱中对应客户端检查等待，已停止该次进程。
- `scripts.api_inventory --output .artifact/api-inventory-current.json`：重新提取 105 条 HTTP 定义以及 MCP 自动／本机／远程模式 66／65／2 个业务工具；与先前快照仅源码行号有差异，更新后重新生成全部参考页。
- `.venv/Scripts/python.exe -m pytest tests/packaging/test_contents.py::test_local_observation_data_is_excluded_from_registry_and_git -q -p no:cacheprovider`：1 passed。
- `.venv/Scripts/python.exe -m ruff check scripts/api_inventory.py scripts/render_api_reference.py tests/packaging/test_api_inventory.py tests/packaging/test_document_navigation.py`：通过。
- 两个指定归档和项目 Skills 的相对链接另行检查；归档中的一处失效架构行号已更新为现行架构入口。

## 验证边界

未运行全量业务、真实 ComfyUI、实际 Siril 或多物理卷测试：本次不修改业务逻辑，清单测试不能证明所有业务响应的字段级语义。MCP 已声明输出 Schema 多为宽泛 object；不可将快照一致当成全部输出行为已验证。旧 Feature 的实机结论和未完成事项以各自记录为准。


---

## 合并来源：2026-11-28-03-asset-node-simplification

# 素材节点精简 — TEST

## 验证清单
| 需求 | 场景及预期 | 结果 | Chat |
| --- | --- | --- | --- |
| R6 | 素材刷新和移除反馈 | 通过，SourceSync.test.ts 两项，Chromium 模拟宿主 | @chat1 |
| R6 | 前端类型检查与构建 | 通过，pnpm typecheck 和 build | @chat1 |
| R6 | 三个节点真实宿主界面与选择器交互 | 待用户确认 | @chat1 |


@chat1 更正：此前判断 8188 端口没有监听实例来自受限沙箱，随后在宿主环境确认实例运行；真实界面验收仍未执行。

## R7 验证
- @chat1 通过：ScientificNodes.test.ts 16 项，Chromium 模拟宿主覆盖更新中、失败保留和成功替换；前端 typecheck 通过，watch 首次构建成功。
- @chat1 待用户确认：真实宿主中的淡入、状态、缩放平移及连续调参体验。

## R8 验证
- @chat1 通过：tests/nodes/test_registration.py 2 项，验证模拟宿主端口名称、类型与生成翻译；Ruff 通过。
- @chat1 未执行：多文件角色化输出尚未实现；真实宿主界面待用户确认。

## R9 验证
- @chat1 通过：节点注册测试 2 项覆盖 183 个节点、15 个分组、序列归组和搜索别名；Chromium 模拟宿主 NodeCatalog.test.ts 18 项、typecheck 与 Ruff 通过，watch 构建完成。
- @chat1 待用户确认：真实宿主目录显示、排序和搜索交互；未由 Agent 操作宿主页面。

## R10 验证
- @chat1 通过：tests/nodes/test_registration.py 2 项，验证 14 个节点不注册、剩余 169 个节点及 14 个分类、排序分类和翻译。
- @chat1 待用户确认：真实宿主目录显示及搜索；Agent 未操作宿主页面。
- @chat1 通过：Siril API 相关测试 1 项、NodeCatalog 组件测试 18 项；重启 8188 后 status 正常，数据根为 astrophoto-train-v3，object_info 显示 169 个 Siril 节点和 14 个分组。

## R11 验证
- @chat1 通过：节点注册与本机 Siril 1.4.5 真实执行共 3 项，覆盖单通道文件路径含空格、-1 阈值、当前结果替换、双 -1 CLI 失败保留上次结果；Ruff、前端 typecheck 通过，监听构建生成最新产物。
- @chat1 待用户确认：真实宿主的节点显示、阈值控件与坏像素修正节点交互；Agent 未操作宿主界面。
- @chat1 通过：重启 8188 后 status 正常、数据根为 astrophoto-train-v3；object_info 确认三个输入、BAD_PIXEL_MAP_PATH 输出及浮点范围。

## R12 验证
- @chat1 通过：节点注册 2 项及 Siril 1.4.5 真实单张和双帧批量测试，覆盖含空格路径、修正像素、零阈值、负阈值失败保留旧结果、结果替换与原文件不变；Ruff、前端 typecheck 通过。
- @chat1 待用户确认：真实宿主节点界面和连接交互；当前测试为合成 FITS，其他输入格式和真实观测数据未覆盖。
- @chat1 通过：8188 重启后 status 正常，object_info 确认单张 IMAGE_PATH 和批量 FOLDER_PATH 端口及阈值。

## R13 验证
- @chat1 通过：Siril 1.4.5 真实 CLI 验证单张/批量校准（含偏置图及常量）、自动修复与按列表修复、平场均衡和 X-Trans 不适用错误；节点注册、选择外部 .lst 路径相关测试及 SourceSync 组件测试通过；Ruff、前端 typecheck 通过。
- @chat1 待用户确认：真实宿主界面与连线；未执行真实 X-Trans 相机数据的成功修复、其他图像格式及真实观测数据验证。
- @chat1 通过：8188 测试实例重启后状态正常，object_info 确认分类内 13 个专用节点和外部坏像素图选择入口已注册；数据根保持 astrophoto-train-v3。

## R14 验证
- @chat1 通过：节点注册及无 Siril 模式 3 项，节点目录可用性组件测试 1 项，Ruff、前端 typecheck；复用监听构建已更新。
- @chat1 待用户确认：真实宿主目录与显示。
- @chat1 通过：8188 重启后状态正常；object_info 确认三个数据输入节点和 Siril 坏像素图选择节点位于各自分类。

## R15 验证
- @chat1 通过：节点注册、四种分支路由、单/双输入错误、零与负阈值、真实 Siril 1.4.5 单张批量及普通/CFA 修复、模式切换结果清理和命令目录测试；SourceSync 与 NodeCatalogVisibility 组件共 3 项，typecheck、Ruff 通过。
- @chat1 待用户确认：真实宿主界面与单张/批量连线交互；真实观测数据、其他图像格式未覆盖。
- @chat1 通过：8188 重启后 status 正常；object_info 和 Siril 命令目录确认统一节点及端口已注册，旧节点和坏像素图选择入口已移除。

## R16 验证
- @chat1 通过：两项 AutoStretch 针对性测试验证固定结果路径和连续调参时最新任务生效；Ruff 通过。
- @chat1 待用户确认：宿主中节点显示与实际工作流使用。
- @chat1 通过：8188 重启后服务正常，AutoStretch 节点已注册。

## R17 验证
- @chat1 通过：节点测试 5 项，覆盖路径输出及整理节点混合路径输入；SourceSync 组件测试 2 项，前端 typecheck 与 Ruff 通过。
- @chat1 待用户确认：真实宿主节点显示和连线；子帧组专用入口待后续设计。
- @chat1 通过：8188 重启后服务正常，object_info 确认文件入口仅输出 IMAGE_PATH，文件夹入口仅输出 FOLDER_PATH，整理节点为路径输入。

## R18 验证
- @chat1 通过：11 项合成文件测试覆盖跨目录复制、单工作区容量不足、复制重试、整组移动、外部引用成员解析及节点路径；前端 typecheck、Ruff 通过。
- @chat1 通过：按用户要求清空 .artifact/frontend-preview 并重启 8188，新结构初始化成功；重新以外部引用登记 M86 Blue/Green/Red 三组共 9 张子帧，以及 15 张主帧，导入回执均成功。
- @chat1 未执行：完整 Feature 回归和真实宿主界面验收；此前预览库中的设备及素材绑定已随清空移除，尚未重新创建。
# @chat1 子帧组画布入口

- 通过：前端 typecheck；后端改动文件 Ruff。
- 未执行：子帧组拖放和目录解析回归、监听构建与真实宿主验证；需要更新前端产物并重启宿主后由用户预览。

## R19 通用节点接口首批接入
- @chat1 通过：6 项定向测试覆盖来源节点与端口、外部引用子帧组解析、AutoStretch 当前结果复用和替换、下游读取、过期任务拒绝及模拟发布失败的回滚。入口为 `tests/nodes/{test_sources,test_registration}.py` 和 `tests/backend/{test_siril,test_node_results}.py`。AutoStretch 使用模拟 Siril 和合成 FITS。Ruff 通过。
- @chat1 通过：重启 8188 预览实例，通过状态与 object_info API 核对数据根和三个节点的注册及端口。
- @chat1 未执行：真实 Siril 全链路与 Feature 收尾回归。画布交互由用户预览。
- @chat1 通过：`cli-to-node` Skill 使用 `quick_validate.py`（Python UTF-8 模式）通过校验，相对链接和引用的代码符号已核对。本项为流程文档验证。
- @chat1 通过：更名后的 `node-develop` Skill 通过 `quick_validate.py`；Skill 内相对链接及 `AGENTS.md` 路由已核对。
- @chat1 通过：更新后的 `node-develop` 使用 `quick_validate.py`（Python UTF-8 模式）校验通过，参数契约及批量规则保留。
- @chat1 通过：组合能力评估规则更新后，`node-develop` 使用 `quick_validate.py` 校验通过；未执行独立行为测试。
- @chat1 通过：更新后的 `development-optimizer` 使用 `quick_validate.py`（Python UTF-8 模式）校验通过；未做独立行为测试。
### R20 — 整理到文件夹接入通用结果存储
- @chat1：通过。`tests/nodes/test_sources.py`、`tests/backend/test_aggregation.py` 共 9 项，覆盖混合输入、结果替换、失败保留及复制规则；Ruff 检查通过。
- @chat1：未执行。真实宿主操作由用户预览；Feature 收尾时执行相关完整回归。
### R21 — 汇集和提取文件
- @chat1：通过。`tests/nodes/test_sources.py` 2 项，覆盖单文件、多文件输出及非法选择；前端 typecheck 与 Ruff 通过，监听构建已生成产物。
- @chat1：通过。用途与路径类型命名调整后，节点注册测试 1 项、动态端口组件测试 1 项和前端 typecheck 通过；真实画布显示待用户预览。
- @chat1：未执行。真实宿主界面及文件选择交互由用户预览；完整回归留待 Feature 收尾。
### R22 — 导入文件夹显示成员
- @chat1：通过。前端 typecheck 与 `SourceSync.test.ts` 的 3 项组件测试通过，覆盖本地文件夹、素材库分页与来源状态；监听构建生成前端产物。
- @chat1：未执行。真实宿主界面由用户预览，Feature 收尾时执行完整回归。
- @chat1：通过。折叠组件替换后前端 typecheck 和 `SourceSync.test.ts` 的 3 项测试通过，监听构建生成产物；真实宿主显示待用户预览。
- @chat1：通过。素材库成员选择和复选框交互覆盖于 `SourceSync.test.ts`，共 4 项通过，typecheck 通过；真实宿主画布交互待用户预览。
- @chat1：通过。`SourceSync.test.ts` 验证下拉加载素材库成员及连续选择两张，4 项通过，typecheck 通过；M86 Red 登记目录存在且有 3 个 FITS 文件。真实宿主交互待用户预览。
- @chat1：通过。移除全选和调整多选宽度后 typecheck 与 `SourceSync.test.ts` 的 4 项通过。真实宿主显示待用户预览。
- @chat1：通过。文件及文件夹分组的节点替身测试 2 项，按钮、标签和来源组件测试共 7 项，前端 typecheck 与 Ruff 通过；真实宿主使用合成文件验证独立汇集和提取节点执行成功。未执行真实宿主画布交互。
- @chat1：通过。文件夹端口名称及 Python 语法检查、Ruff 通过；真实宿主显示待用户预览。

### R23 — 节点结果缓存生命周期
- @chat1：通过。`tests/backend/test_node_results.py`、`tests/nodes/test_sources.py` 共 4 项，覆盖发布失败保留、撤销阻止发布及节点复制输出；Ruff 和前端 typecheck 通过。
- @chat1：通过。`SourceSync.test.ts` 与 `RunFileNode.test.ts` 共 6 项；重启 8188 后 HTTP 200，宿主节点定义及监听构建产物均包含新的作用域入口。
- @chat1：未执行。真实宿主画布删除、切换工作流与撤销删除的行为尚待验证；完整回归留到 Feature 收尾。

### R24 — Siril 节点业务化重构
- @chat1：未执行。本轮仅核对仓库命令表和节点定义并形成清单；目标版本各命令的真实参数范围、默认值与产物及各节点的实际运行均待逐项核实。
- @chat1：通过。本机 Siril 1.4.5 CLI 隔离目录查询首批七条命令帮助，确认命令语法与说明；坏像素阈值上下限、X-Trans 批量路径及实际处理仍未验证。
- @chat1：通过。查询 `seqfind_cosme_cfa` 帮助确认存在对应批量命令；查询 `seqfix_xtrans`、`seqgrey_flat` 均返回命令不可用，不据此排除其他原生批量方式。
- @chat1：通过。隔离目录通过本机 Siril 1.4.5 `help` 查询 164 条当前注册及坏像素底层命令，164 次帮助调用均有记录，CLI 未报告命令不可用；没有执行图像处理。完整帮助位于 `.artifact/siril-1.4.5-command-help.txt`。

### R25 — 坏像素修复端口与结果结构
- @chat1：通过。3 项后端测试覆盖节点路由、单张及批量结果替换、失败保留和作用域清理；前端端口状态测试 1 项、typecheck 和 Ruff 通过。测试使用替身，未执行真实 Siril 处理。
- @chat1：未执行。真实宿主中端口显示、连接及交互由用户预览；节点删除和工作流切换的宿主行为待进一步验证。

### R26 — 合并单张和批量校准
- @chat1：通过。4 项定向测试覆盖节点注册、输入选择、单张和批量命令参数映射及目录接口；typecheck、Ruff 通过，使用替身与合成数据。
- @chat1：失败。运行完整 `tests/integration/test_siril_api.py` 时，已有通用节点测试将五个节点解包为四个而失败；与本轮合并无关，定向目录接口测试通过。
- @chat1：通过。更新通用节点测试以检查包含提取文件在内的五个节点后，重新运行 `tests/integration/test_siril_api.py`，3 项通过。
- @chat1：未执行。真实 Siril 处理及宿主画布控件行为由用户预览或后续 Feature 收尾验证。
- @chat1：通过。预览实例重启后 HTTP 200，`object_info/AstroPhotoSirilCalibration` 返回合并节点及参数，监听构建产物包含该节点；不代表真实画布视觉验收。
- @chat1：通过。校准端口命名调整后，节点注册测试 1 项、输出状态组件测试 2 项及前端 typecheck 通过；真实宿主显示待用户预览。

### R26 — 均衡 CFA 平场通道节点适配
- 通过：单张节点作用域测试、模拟处理与结果发布测试、中文名称检查及 Ruff。首次测试因沙箱临时路径过长失败，使用短路径后通过。真实 Siril 处理和宿主画布待验证；预览实例尚未重启。
- @chat1：通过。节点注册、作用域传递与模拟 Siril 命令、结果路径、原文件保留和作用域清理共 3 项；前端 typecheck、Ruff 通过。未执行真实 Siril 处理与真实宿主画布交互，由用户自行预览。
# R27 — X-Trans 伪影修复节点适配
- @chat1：通过。`tests/nodes/test_registration.py -k cfa_operation_uses_single_file_result_scope`，2 项通过，验证单张节点作用域与调用；前端类型检查、Ruff 和 Siril 本地化一致性检查通过。
- @chat1：未执行真实 Siril 图像处理；真实宿主界面待用户预览。

### R28 — 配准图像节点适配
- @chat1：通过。模拟普通及 Drizzle 部分成功、缺失权重拒绝发布共 3 项；节点注册测试 6 项、本地化检查、Ruff 和前端类型检查通过。
- @chat1：未执行真实 Siril 配准、权重与叠加联调及宿主界面预览；需要用户预览界面。
- @chat1：通过。模拟手动参考帧映射与自动两阶段、普通和 Drizzle 结果以及缺失权重共 5 项；节点注册 6 项。真实转换报告与配准联调、宿主交互未验证。
### R29 — 叠加图像节点
- 通过：替身测试覆盖剔除图三种模式、Drizzle 权重复制与零阈值拒绝；前端类型检查和 Python 编译通过。
- 未执行：真实 Siril、配准和 Drizzle 联调，以及用户宿主界面预览。首次测试因沙箱临时路径超过 Windows 路径长度失败，改用较短测试目录后通过。
- 节点注册测试在当前沙箱中等待且无结果，已中断，未计为通过；本地化同步检查和 Ruff 通过。

### R30 — 裁剪图像节点
- 通过。定向后端、节点注册和 HTTP 清单检查共 13 项。无头 Chromium 坐标映射测试、前端类型检查、监听构建和 Ruff 通过。使用合成 FITS 与实际 Siril 1.4.5 核对单张和两种行序混合批量的裁剪像素。
- 待用户确认。宿主画布拖动交互待预览。检查到 8188 有活动画布会话，无法确认未保存工作流已保留，该实例未重启。

### R31 — 移除旧 Siril 节点
- 通过。节点注册测试 5 项、Ruff 与本地化一致性检查通过。真实宿主节点目录待重启后由用户预览。
- 通过。`tests/nodes/test_registration.py` 交叉核对 9 个公开节点的宿主注册、目录、翻译键和静态端口。`tests/integration/test_siril_api.py` 删除对旧目录和下架节点的断言，保留 HTTP 接口验证；两份测试与 `tests/backend/test_siril_crop.py` 共 11 项通过。本地化生成检查及 Ruff 通过。
- 未执行。`frontend/tests/host/siril-presentation.mjs` 和 `frontend/tests/host/siril-host.mjs` 仍引用旧节点或旧裁剪控件，需要按当前流程更新后再验证。

### R32 — 九节点按业务模块组织
- 通过。注册、HTTP、翻译及九节点 Schema 基线一致。Python 定向回归共 83 项，覆盖节点结果、Registry 打包及真实 Siril 1.4.5 合成 FITS。真实 CLI 验证手动参考帧、Drizzle 到叠加、裁剪行序，以及校准、坏像素修复和 CFA 操作。
- 通过。前端 19 项定向测试、类型检查及离线翻译一致性。隔离的真实 ComfyUI 实例核对九节点注册及裁剪工作流的序列化，在中英文和两种画布下检查目录和重载。8188 已重启并核对注册、目录各 9 项。实际观察数据和完整视觉验收未执行。
- 通过。`python -m scripts.check_node grey_flat` 与 `python -m scripts.check_node crop` 可独立运行定向检查。
- @chat1 通过：本轮 `node-develop` 文档更新通过 `quick_validate.py`（Python UTF-8 模式），12 个相对链接可解析，`python -m scripts.check_node --help` 识别现有九个业务 ID。本轮只更新流程说明和记录，未重跑业务回归。

### R33 — 校准与叠加分类及参数提示
- 通过：Ruff 和 `python -m scripts.siril_locales --check`；8188 重启后宿主接口确认分类加载。节点注册测试在沙箱中等待过久而中断，不计为通过。
- 待用户确认：中英文悬停提示、禁用控件是否能显示说明及节点内旧命令用法是否消失。参数场景覆盖和实际命令映射仍需检查。

### R34 — Siril 结果预览
- 通过：前端 typecheck、Ruff；`tests/backend/test_siril.py -k preview` 8 项通过；`-k display_only_preview` 在宿主环境 1 项替身测试通过，确认不修改源文件、不发布正式结果。该测试在沙箱内因 Windows 临时路径问题失败。
- 通过：监听构建包含预览代码；8188 重启后节点加载、新增接口返回输入校验响应。
- 未执行：真实 Siril 自动拉伸处理、批量帧与多输出端到端、结果更新和恢复、取消竞态、CFA 显示，以及用户宿主视觉验收。完整回归留到 Feature 收尾。
- 通过：`node-develop` 更新经 skill-creator 的 `quick_validate.py` 校验；本次为流程文档修改，未运行节点业务回归。

### R35 — Siril 图像翻转
- 通过：`python -m scripts.check_node flip` 的注册、目录、翻译与行为测试共 10 项；替身覆盖 `mirrorx`、`mirrory`、无效方向和源文件保留。前端 typecheck 与 Ruff 通过，监听构建包含节点预览挂载。
- 待用户确认：真实宿主界面及预览显示；未执行真实 Siril 像素处理。

### R37 — 节点双语适配
- 通过：`tests/nodes/test_registration.py` 和 `tests/nodes/test_image_io.py` 共 11 项，其中图像校准中文搜索别名的早期失败已修复并复测通过。Siril 翻译同步和 Ruff 通过。
- 通过：`frontend/tests/components/ScientificNodes.test.ts` 与 `frontend/tests/components/BundleBoundary.test.ts` 共 19 项，`frontend/tests/components/SourceSync.test.ts` 的汇集动态端口定向回归 1 项，覆盖新增端口键、工作流恢复回调和语言切换。前端类型检查通过。
- 通过：真实 8188 宿主重启后，`/object_info` 返回 16 个节点的 23 个输出提示，`/api/i18n` 可读取中文节点资源，扩展前端资源包含最新双语改动。
- 待用户确认：画布和大图的实际双语显示、动态端口悬停、禁用控件的提示和执行失败通知。宿主原始异常和 Siril 日志保留诊断文本。

### R36 — Siril 图像旋转
- 通过：`frontend/tests/components/ScientificNodes.test.ts` 16 项 Chromium 模拟宿主测试。新增用例验证重载值用于初次预览，缩略预览和大图重置使用宿主注册的数值、布尔和枚举默认值。5 项翻转和旋转后端替身测试、前端类型检查、监听构建及 Skill 格式校验通过。8188 返回当前节点 Schema 和已更新的前端资源。真实宿主的界面交互待用户确认。
- 通过：Skill quick_validate 与前端 typecheck。宿主 `/object_info/AstroPhotoSiril_rotate` 返回 angle、expand、interpolation、clamp 默认值及选项；没有实施参数来源重构，真实画布提示待用户预览。
- 通过：前端 typecheck 与宿主 Chromium 中的 InspectorLayout、ScientificNodes 共 16 项组件测试。沙箱中 Chromium 不可用，改在宿主环境运行；自动更新及真实宿主交互待用户预览。
- 通过：7 项定向替身测试覆盖翻转、旋转、两张显示图应用默认拉伸参数、预览路径与正式结果保留。前端类型检查、监听构建和 Ruff 通过。
- 通过：8188 重启后在独立 Chromium 中使用合成 FITS 和真实 Siril 验证两种节点均出图。大图修改角度写回画布，编辑和重置均未发出预览请求，手动刷新发送当前角度并更新图片，未提交宿主队列。两个作用域均生成处理前后 PNG，无临时 FITS 留存。
- 通过：在 8188 宿主的独立 Chromium 会话复现工具栏缺失，修复后确认翻转和旋转都显示工具栏。模拟预览接口验证展开、刷新和恢复默认方向会发送预期请求，未提交宿主队列。前端类型检查及构建通过。本轮未运行真实 Siril 图像处理。
- 通过：`python -m scripts.check_node rotate` 注册、目录、翻译和行为共 11 项；替身覆盖默认与显式插值、扩展画布、限制条件及源文件保留；Ruff、前端 typecheck 通过。
- 待用户确认：真实宿主界面与预览；未执行真实 Siril 像素处理或进一步验证 `none` 插值在旋转中的实际行为。
- 通过：翻转、旋转映射和独立候选预览替身测试共 7 项，核对预览不发布正式结果、不修改输入；前端 typecheck 和 Ruff 通过。
- 未执行：真实 Siril 处理、宿主画布展开/刷新/重置和取消竞态；由用户预览界面。接口清单生成最初在沙箱等待后中断，宿主环境已生成。

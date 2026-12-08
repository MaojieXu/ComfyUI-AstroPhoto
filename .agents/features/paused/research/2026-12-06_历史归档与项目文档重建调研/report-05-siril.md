# report-05-L10：Siril 自动拉伸节点与候选能力（`2026-11-28-02-autostretch-node`）

## 0. 元信息

| 项 | 值 |
| --- | --- |
| lane | L10；唯一写入文件 = 本报告 |
| 实际模型 / 推理等级 | `opencode-go/deepseek-v4.1-flash` / `high`（与作业说明一致） |
| 仓库 HEAD | `d9807ba Update AstroPhoto workspace`（工作树 dirty 条目 76；未 reset/checkout/stash） |
| 执行时间 | 2026-12-06 23:26–00:05（本地） |
| 分配源 | `.agents/features/archive/2026-11-28-02-autostretch-node/`：7 文件 / 3,619 行 / 0 附件 |
| 实际通读 | **7/7 文件、3,619 行全部逐行读**，含 `GOAL.md` 2,430 行中的 **718 行 ASCII 草图全文**（66 个 `text` 围栏块，行 177–2429，逐块读出端口/控件/默认值）。上一轮（`report-04-siril.md` §1）标注「718 行草图未逐字读」，本轮已补齐。 |
| 只读核对范围 | `extension/siril/**`（`registry.py`、`commands.py`、`command_table.py`、`command_presentation.py`、`node.py`、`session.py`、`preview_routes.py`、`nodes/*.py` 中的 20 余个）、`docs/domains/siril.md`、`docs/domains/node-list.md`、`docs/domains/workflow.md`、`.agents/skills/node-develop/references/node-plan.md`、`tests/backend/test_siril*.py`（58 个文件）、`tests/nodes/{test_registration,test_sources}.py`、`tests/backend/{test_node_results,test_aggregation,test_storage_notices_recovery}.py`、`tests/packaging/test_contents.py`、`.agents/features/archive/paused/research/2026-12-06_Siril候选能力/log.md` |
| 未做 | 未启动真实宿主（8188）、未调用本机 Siril、未跑 `pnpm`/`ruff`、未跑 MCP 客户端、未改动任何文件 |
| 证据标记 | `【用】`用户决定　`【码】`静态阅读源码（路径:行）　`【测】`本轮实际运行　`【报】`仅来自历史记录，本轮未复核 |

基线口径说明：本 lane 的 3,619 行源文件描述的是 **2026-11-28 时点**的需求与验收；当前仓库对该时点的实现已推进多轮（`registry.py` 现登记 66 个 Siril 业务节点、`docs/domains/node-list.md:3` 记 71 节点 = 5 公用 + 66 Siril、命令表 201 条——本轮实测 `command_table.py` 解析出 194 行元组，与文档 201 的口径差异见 §5-C5）。

---

## 1. 场景登记表

共 **127** 行场景登记（编号 `SC-L10-01`…`SC-L10-126`，另插入 `SC-L10-75b`）。「已有:<目录>」表示该场景已被现有活动 Feature 覆盖，括号内给出应补进的节。

| ID | 场景名 | 前置条件 | 操作/输入 | 可观察预期 | 需求依据 | 实现证据 | 测试证据 | 用户确认 | 建议状态 | 工作性质 | 建议目录名 | 证据附件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SC-L10-01 | 自动拉伸节点主体精简 | AutoStretch 节点已注册，画布可加入 | 打开节点参数区 | 主体不出现用途段落、CLI 语法与命令表，参数与预览保留 | 【用】PRD R1【报】 | `extension/siril/frontend/SirilNodes.tsx:1153`（仅挂业务预览与参数）、`CommonNodePreview.tsx:23` | 未运行（本轮禁止 pnpm） | 有（PRD:7-12 @chat1） | active-需用户界面验收 | feature | 2026-11-28_自动拉伸节点主体精简 | 无 |
| SC-L10-02 | 工具按钮可访问名与单色联动提示 | 同上，且连入单色 FITS | 悬停预览/对比/重置按钮，切换 RGB 联动 | 按钮有可访问名称与提示；单色时联动禁用并说明 | 【用】PRD R1【报】 | `SirilNodes.tsx:1153`、`single image preview` 挂载 `:1227` | 未运行 | 有 | active-需用户界面验收 | feature | 2026-11-28_自动拉伸工具按钮与单色联动提示 | 无 |
| SC-L10-03 | 阴影裁剪无业务上下限 | 宿主 0.46.0 已注册节点 | 读 `/object_info`，令 shadowsclip=-10000 并点 Node 2.0 加减 | 宿主 min/max 为浮点可表示范围、后端接受该值、加减不跳到 0 | 【用】PRD R2 + 2026-12-06 第二批【测】 | `nodes/autostretch.py:40-51`（省略上下限填浮点范围）、`commands.py:101-104` | `tests/nodes/test_registration.py:186-190`（本轮 24 passed 批次含） | 有 | active-未验证（Node 2.0 加减按钮未操作） | feature | 2026-11-28_阴影裁剪参数无业务上下限 | 无 |
| SC-L10-04 | 节点只保留一份当前结果 | 连续两次运行同一节点 | 换参数再运行，随后让下游/HTTP 读结果 | 仅一份当前结果，无候选历史、无 `formal_outputs`，源文件字节不变 | 【用】PRD R3/R19【码】 | `extension/siril/processing.py`、`astrophoto/storage/node_results.py`、`docs/domains/siril.md:65` | `tests/backend/test_siril.py`（本轮 104 passed 批次含）、`test_node_results.py` 4 passed | 有 | active-未验证 | feature | 2026-11-28_节点当前结果单一来源 | 无 |
| SC-L10-05 | 调参预览失败保留与淡入替换 | 预览展开、上游可用 | 连续拖参数并在中途制造处理失败 | 等待期保留上一张，新图完成替换，失败保留并显示失败可重试 | 【用】PRD R7【报】 | `extension/siril/frontend/SingleImagePreview.tsx:25`、`docs/domains/siril.md:108` | 未运行（frontend） | 有 | active-未验证 | feature | 已有:2026-12-06_预览倍率与快速预览（验收场景：补「失败保留上次结果与淡入替换」） | 无 |
| SC-L10-06 | 来源节点移除手动路径入口 | 数据输入节点已注册 | 打开导入文件/导入文件夹节点 | 无手动路径输入框，保留素材选择、路径展示与浏览按钮 | 【用】PRD R6（来自已删 11-28-03）【码】 | `frontend/src/features/nodes/sources/fitsSource.tsx`、`docs/domains/node-list.md:13-14` | 未运行（frontend） | 有 | active-需用户界面验收 | feature | 2026-11-28_来源节点移除手动路径入口 | 无 |
| SC-L10-07 | 来源节点只输出绝对路径 | 同上 | 分别连接本地文件与素材库子帧组 | 文件入口只出 `IMAGE_PATH`、文件夹入口只出 `FOLDER_PATH`，均为绝对路径 | 【用】PRD R17【码】 | `nodes/scientific.py`、`docs/domains/workflow.md:8` | `tests/nodes/test_sources.py`（本轮通过） | 有 | active-未验证 | feature | 已有:2026-12-06_素材导入与设备表单（验收场景：单文件统一入口，补「只输出绝对路径」） | 无 |
| SC-L10-08 | 子帧组复制导入落一个工作区目录 | 来源跨目录/跨盘 | 复制导入整组子帧 | 同组文件全部写入同一受管目录；容量不足按整组选址、续传沿用目标 | 【用】PRD R18【报】 | `astrophoto/assets/imports.py`、`docs/domains/storage.md` | 未运行（本轮未跑 storage 集成） | 有 | active-未验证 | feature | 已有:2026-12-06_素材导入与设备表单（验收场景：子帧组组目录导入） | 无 |
| SC-L10-09 | 外部引用子帧组只登记成员 | 已有宿主目录与成员名 | 直接引用该目录，随后在目录中新增一个文件 | 只登记已有成员，新文件不自动登记；解析按登记成员 | 【用】PRD R18【报】 | `astrophoto/assets/direct_import.py`、`docs/domains/storage.md` | 未运行 | 有 | active-未验证 | feature | 2026-11-28_外部引用子帧组只登记登记成员 | 无 |
| SC-L10-10 | 汇集文件到节点结果目录 | 上游有文件/文件夹 | 连接多组输入并运行汇集 | 复制到当前结果目录并输出绝对路径；新结果替换旧结果；失败保留；源文件不动 | 【用】PRD R20【码】 | `nodes/scientific.py`、`astrophoto/storage/aggregation.py` | `tests/backend/test_aggregation.py`（本轮 24 passed 批次含） | 有 | active-未验证 | feature | 2026-11-28_汇集文件到节点结果目录 | 无 |
| SC-L10-11 | 启动复制按钮只跑当前节点 | 汇集/提取节点已连上游 | 点节点内「启动复制」按钮 | 只用已有上游值提交当前节点，不启动上游；无可用上游时通知错误 | 【用】PRD R21【码】 | `frontend/src/host/runFileNode.ts` | 未运行（frontend） | 有 | active-未验证 | feature | 2026-11-28_启动复制按钮只执行当前节点 | 无 |
| SC-L10-12 | 提取文件单选与多选端口形态 | 提取节点已注册 | 选一张 / 选多张 | 选一张时同时提供文件与文件夹路径；多张时只提供文件夹路径；支持搜索与清空、无全选 | 【用】PRD R21【码】 | `nodes/scientific.py`、`frontend/src/features/nodes/sources/fitsSource.tsx` | `tests/nodes/test_sources.py`（通过） | 有 | active-未验证 | feature | 2026-11-28_提取文件单选与多选端口形态 | 无 |
| SC-L10-13 | 导入文件夹显示一层成员 | 文件夹来源已选 | 展开成员的折叠区 | 显示第一层文件与数量；本地文件夹与子帧组分别列举；含加载、空、失败三态 | 【用】PRD R22【码】 | `frontend/src/features/nodes/sources/fitsSource.tsx` | 未运行（frontend） | 有 | active-需用户界面验收 | feature | 2026-11-28_导入文件夹显示成员列表 | 无 |
| SC-L10-14 | 节点结果作用域与删除撤销 | 工作流含结果节点 | 运行、替换、删除节点、关闭存储 | 成功替换当前结果；失败保留；删除节点撤销结果并阻止再发布；关闭存储清理 | 【用】PRD R23【码】 | `astrophoto/storage/node_results.py`、`astrophoto/api/scientific.py` | `tests/backend/test_node_results.py`（4 passed） | 有 | active-未验证 | feature | 2026-11-28_节点结果作用域与删除撤销 | 无 |
| SC-L10-15 | 未使用输出槽返回阻塞值 | 单张裁剪已接下游 | 提交「裁剪 → 像素合并」，只连文件槽 | 有效路径传给下游，未使用的文件夹槽返回阻塞值而非空串 | 【报】PRD R25 + TEST:20-43 失败项【码】 | `extension/siril/node.py:36-38`（`path_output` 用 `comfy_execution.graph_utils.ExecutionBlocker`） | 未找到显式断言；`tests/conftest.py:61` 仅提供替身 | 无 | active-未验证 | bugfix | 2026-11-28_未使用输出槽返回阻塞值 | 无 |
| SC-L10-16 | 坏像素修复统一单节点 | Siril 就绪 | 连单张或文件夹，选普通/CFA 与两阈值 | 单一节点、无坏像素图输入；3/3 初值、非负校验；单张/批量各出对应结果 | 【用】PRD R15/R25【码】 | `extension/siril/nodes/bad_pixels.py:15-16,38`、`docs/domains/siril.md:51` | `test_siril_bad_pixels_contract.py`（本轮通过） | 有 | active-未验证 | feature | 2026-11-28_坏像素修复单节点 | 无 |
| SC-L10-17 | 校准图像合并单张与批量 | Siril 就绪、主帧可用 | 文件或文件夹二选一，连偏置/暗场/平场 | 单张走 `calibrate_single`、批量走 `calibrate`；`-all`/`-prefix`/`-fitseq` 不暴露 | 【用】PRD R26 + 提案【码】 | `extension/siril/nodes/calibration.py:26-48`、`docs/domains/siril.md:55` | `test_siril.py`（本轮通过） | 有 | active-未验证 | feature | 2026-11-28_校准图像单张与批量合并节点 | 无 |
| SC-L10-18 | CFA 平场通道均衡单张 | Siril 就绪 | 连一张平场 FITS 运行 | 单张进单张出，无额外数值参数，不自建批量；结果进统一缓存 | 【用】PRD R26(重复编号) + 提案【码】 | `extension/siril/nodes/flat.py`、`docs/domains/siril.md:55` | `test_siril.py`（通过）、`test_registration` grey_flat 端口断言 | 有 | active-未验证 | feature | 2026-11-28_CFA平场通道均衡单张节点 | 无 |
| SC-L10-19 | X-Trans 伪影修复单张 | Siril 就绪 | 连一张富士 X-Trans 暗/偏置场 | 单张进单张出、无参数；非 X-Trans 图像明确失败 | 【用】PRD R27【码】 | `extension/siril/nodes/xtrans.py` | `test_siril.py`（通过；真实 X-Trans 样本未执行） | 有 | active-未验证 | feature | 2026-11-28_X-Trans伪影修复单张节点 | 无 |
| SC-L10-20 | 配准参考帧三策略 | 文件夹含可配准子帧 | 选默认/手动文件/自动 | 手动走 `getref`+`setref` 并核对帧映射；自动走 `register -2pass`+`seqapplyreg` 并分别核对计数 | 【用】PRD R28【码】 | `extension/siril/nodes/registration.py:151-185`、`docs/domains/siril.md:63` | `test_siril.py`（通过） | 有 | active-未验证 | feature | 2026-11-28_配准参考帧三策略 | 无 |
| SC-L10-21 | 配准部分成功告警 | 序列中有失败帧 | 运行配准 | 发布成功帧、报告失败数量；无法核对时不发布 | 【用】PRD R28【码】 | `registration.py:172-185` | `test_siril.py`（通过） | 有 | active-未验证 | feature | 2026-11-28_配准部分成功发布成功帧 | 无 |
| SC-L10-22 | Drizzle 保留序列与逐帧权重 | 选 Drizzle 模式 | 运行配准后接叠加 | 保留 Siril 序列与 `drizztmp` 权重，叠加可消费；权重缺失则不发布 | 【用】PRD R28【码】 | `registration.py`、`docs/domains/siril.md:57,63` | `test_siril.py::test_registration_rejects_missing_drizzle_weights:508`（通过） | 有 | active-未验证 | feature | 2026-11-28_Drizzle序列与逐帧权重保留 | 无 |
| SC-L10-23 | 叠加默认求和与归一化映射 | 文件夹输入 | 选求和/中位数并显式归一化、开快归一化与 RGB 均衡 | 命令含 `-fastnorm`、`-rgb_equal`；默认求和且默认可不传 `-norm` | 【用】PRD R29【码】 | `extension/siril/nodes/stacking.py:92-97`、`docs/domains/siril.md:59` | `test_siril.py`（通过；历史失败 `TEST:32` 修复） | 有 | active-未验证 | bugfix | 2026-11-28_叠加显式归一化参数传递 | 无 |
| SC-L10-24 | 剔除图零阈值报错 | 输入为序列文件夹 | 选剔除图并两阈值填 0 | 报错而非产出空剔除图；未产生的输出阻止下游 | 【用】PRD R29【码】 | `stacking.py`（`nonzero threshold` 校验） | `test_siril.py:335`（通过） | 有 | active-未验证 | feature | 2026-11-28_剔除图零阈值拒绝 | 无 |
| SC-L10-25 | 叠加不修改输入文件 | 序列输入 | 运行叠加含单序列与 Drizzle 目录 | 在临时副本上执行，源目录序列与权重不变 | 【用】PRD R29【码】 | `stacking.py`、`docs/domains/siril.md:59` | `test_siril.py`（通过） | 有 | active-未验证 | feature | 2026-11-28_叠加在临时副本上执行 | 无 |
| SC-L10-26 | 裁剪选区编辑 | 单张或文件夹已连 | 在原图预览上拖动/缩放矩形或精确改四值 | 选区按原图像素，单张与文件夹共用节点；预览参考帧只用于编辑同一区域 | 【用】PRD R30【码】 | `extension/siril/nodes/cropping.py:45-51`、`frontend/.../CropRegion.tsx`、`docs/domains/siril.md:24` | `test_siril_crop.py`（本轮 3 passed/1 skip） | 有 | active-未验证 | feature | 2026-11-28_裁剪选区编辑与原图坐标 | 无 |
| SC-L10-27 | 单成员文件夹按序列裁剪 | 文件夹只含 1 个 FITS | 运行裁剪 | 仍走 `seqcrop`（合成 1 帧序列）并输出文件夹；不切换到单图 `crop` | 【用】PRD R30 + `siril.md:24` 现行口径【码】 | `extension/siril/batch.py:104-107`、`cropping.py:45-51` | `test_siril_mixed_batch.py`（本轮通过） | 有 | active-未验证 | bugfix | 2026-11-28_单成员文件夹按序列命令裁剪 | 无 |
| SC-L10-28 | 只注册业务节点无通用命令节点 | 宿主已加载扩展 | 读 `/object_info` 与节点目录 | 148 个通用命令节点及其分类不再出现，只余业务节点 | 【用】PRD R31【测】 | `extension/siril/registry.py:83-87`（66 项）、`docs/domains/node-list.md:3` | `tests/nodes/test_registration.py`（本轮通过） | 有 | completed | feature | 2026-11-28_移除通用命令节点 | 无 |
| SC-L10-29 | 显式注册与离线翻译一致 | 源码树可读 | 运行 `python -m scripts.check_node <id>` 与 `siril_locales --check` | 单节点注册、目录、翻译与行为可独立检查；翻译与定义一致 | 【用】PRD R32【码】 | `extension/siril/registry.py`、`scripts/check_node.py`、`scripts/siril_locales.py` | 未运行（本轮未跑脚本） | 有 | active-未验证 | refactor | 2026-11-28_业务节点显式注册与离线翻译 | 无 |
| SC-L10-30 | 6 阶段 16 组分类与排序 | 宿主已加载 | 浏览节点目录 | 16 个业务分组按数字前缀排序，单张与序列同组，搜索可用 | 【用】PRD R9/R33【测】 | `extension/siril/command_presentation.py`（`GROUPS`）、`docs/domains/siril.md:13-22` | `tests/nodes/test_registration.py`（分类计数断言，本轮通过） | 有 | completed | feature | 2026-11-28_六阶段十六分组分类与排序 | 无 |
| SC-L10-31 | 五阶段十五分组（已取代） | — | — | 旧 15 组分类不再存在 | 【用】PRD R9；后由 R33/11-29-01 取代【报】 | 现行 16 组（同上行） | — | 有（取代决定） | abandoned | refactor | 2026-11-28_五阶段十五分组（被十六组取代） | 无 |
| SC-L10-32 | 01 文件与序列 14 节点移除 | 旧版本注册表 | 查节点目录 | 该分类及 14 个节点不注册 | 【用】PRD R10；后续由 R31 整体移除取代【测】 | 现行注册集合不含（`registry.py:83-87`） | `tests/nodes/test_registration.py`（通过） | 有 | completed | feature | 2026-11-28_文件与序列分类及十四节点移除 | 无 |
| SC-L10-33 | 导出坏像素图节点 | — | — | 不再存在坏像素图导出节点 | 【用】PRD R15 明确替代 R11【报】 | 未找到（`registry.py` 无对应项） | — | 有（放弃决定） | abandoned | feature | 2026-11-28_导出坏像素图节点（已放弃） | 无 |
| SC-L10-34 | 拆分单张/批量坏像素修正节点 | — | — | 不再有拆分的两个坏像素节点 | 【用】PRD R15 替代 R12【报】 | 未找到（已合并为 `bad_pixels.py`） | — | 有 | abandoned | feature | 2026-11-28_拆分坏像素修正节点（已放弃） | 无 |
| SC-L10-35 | 校准与坏像素 13 专用节点 | — | — | 不再有 13 个专用节点集合 | 【用】PRD R15 替代 R13【报】 | 未找到 | — | 有 | abandoned | feature | 2026-11-28_校准与坏像素十三节点（已放弃） | 无 |
| SC-L10-36 | 坏像素图选择器归入校准分类 | — | — | 不再提供坏像素图选择控件 | 【用】PRD R15 替代 R14【报】 | 未找到（`frontend/.../fitsSource.tsx` 无该类型） | — | 有 | abandoned | feature | 2026-11-28_坏像素图选择入口（已放弃） | 无 |
| SC-L10-37 | 固定结果路径无版本目录 | — | — | 结果不再写入节点目录 `result.fit`/`preview.png` 固定名 | 【用】PRD R19「本项更新 R16 的具体存储路径」【码】 | `astrophoto/storage/node_results.py`（`versions/<版本>`）、`docs/domains/siril.md:65` | — | 有 | abandoned | refactor | 2026-11-28_固定结果路径（被版本目录取代） | 无 |
| SC-L10-38 | 参数提示含场景与依赖 | 节点已注册 | 悬停参数控件 | 中英文提示含适用场景、参数影响与依赖关系 | 【用】PRD R33【码】 | `extension/siril/nodes/*.py` 的 `tooltip`、`locales/zh/nodeDefs.json` | `tests/nodes/test_registration.py`（双语完整性断言，通过） | 有 | active-未验证 | feature | 已有:2026-12-06_节点双语与命令面（验收场景：补「参数说明含适用场景与依赖」） | 无 |
| SC-L10-39 | 翻转单张且源文件不变 | Siril 就绪 | 选上下或左右翻转单张 | 走 `mirrorx`/`mirrory`，结果进缓存，源文件不变，无批量端口 | 【用】PRD R35【码】 | `extension/siril/nodes/flip.py:7-18`、`docs/domains/siril.md:30` | `test_registration.py`（check_node 未跑） | 有 | active-未验证 | feature | 2026-11-28_单张图像翻转节点 | 无 |
| SC-L10-40 | 旋转参数与项目初值 | 同上 | 设角度、扩展画布、插值、clamp | 角度 90° 为项目初值而非 Siril 默认；插值默认省略由 Siril 决定 | 【用】PRD R36【码】 | `extension/siril/nodes/rotate.py:54`、`docs/domains/siril.md:31` | `test_siril.py`（通过） | 有 | active-未验证 | feature | 2026-11-28_旋转参数与项目初值 | 无 |
| SC-L10-41 | 预览可见即自动生成候选 | 上游图像已可用 | 展开预览后改参数 | 无需手动刷新即生成候选；大图与画布参数同步 | 【用】PRD R36【码】 | `extension/siril/frontend/SingleImagePreview.tsx:25` | 未运行（frontend） | 有 | active-未验证 | feature | 已有:2026-12-06_预览倍率与快速预览（验收场景：节点内分别触发） | 无 |
| SC-L10-42 | 两处重置共用默认值 | 工作流已保存参数 | 画布重置与大图重置；重开工作流 | 两处恢复同一份 Schema 默认值；重载保留已保存参数直到编辑或重置 | 【用】PRD R36【码】 | `SingleImagePreview.tsx`、`frontend/src/features/nodes/preview/nodeParameters.ts`、`docs/domains/siril.md:122` | 未运行（frontend） | 有 | active-未验证 | feature | 已有:2026-12-06_预览倍率与快速预览（验收场景：随工作流保存） | 无 |
| SC-L10-43 | 结果预览切自动拉伸/线性 | 已有正式结果 | 在结果预览上切换显示 | 只影响显示，不改正式 FITS 与下游输出；剔除图默认线性 | 【用】PRD R34【码】 | `extension/siril/previews.py`、`docs/domains/siril.md:39` | `test_siril.py -k preview`（通过） | 有 | active-未验证 | feature | 2026-11-28_Siril结果预览自动拉伸与线性切换 | 无 |
| SC-L10-44 | 运行失败保留并标注上次预览 | 已有上次结果 | 制造一次处理失败 | 保留上次预览并标明失败状态，不把旧图当当前结果 | 【用】PRD R34【码】 | `docs/domains/siril.md:39,104` | 未运行（frontend） | 有 | active-未验证 | feature | 2026-11-28_运行失败保留上次预览状态 | 无 |
| SC-L10-45 | 工作流恢复时恢复有效预览 | 保存的工作流含有效结果 | 重开工作流 | 正式结果仍有效则恢复预览，否则提示重新运行 | 【用】PRD R34【码】 | `docs/domains/siril.md:39`（当前仅依赖宿主输出回执） | 未运行 | 有 | active-未验证 | feature | 2026-11-28_工作流恢复时恢复有效结果预览 | 无 |
| SC-L10-46 | 业务节点双语完整 | 宿主已加载 | 切换中英文查看描述/端口/选项/反馈 | 描述、端口提示、选项显示、参数说明与执行反馈均有双语 | 【用】PRD R37【测】 | `locales/zh/nodeDefs.json`、`scripts/siril_locales.py` | `tests/nodes/test_registration.py`（通过） | 有 | active-未验证（真实宿主双语另在既有 Feature） | feature | 已有:2026-12-06_节点双语与命令面（验收场景：双语资源一致） | 无 |
| SC-L10-47 | 动态端口键按当前语言显示 | Autogrow 端口已展开 | 新增端口、恢复工作流、切语言 | 端口显示名与悬停随语言变化，端口键与提交值保持稳定 | 【用】PRD R37【码】 | `frontend/src/features/nodes/sources/fitsSource.tsx` | 未运行（frontend） | 有 | active-未验证 | feature | 已有:2026-12-06_节点双语与命令面（验收场景：双语资源一致） | 无 |
| SC-L10-48 | 节点方案先确认再实施 | 新节点或重设计 | 提交职责/端口/参数/界面/内部/宿主影响/验证方案 | 用户确认后才实施；实质变化重新确认 | 【用】PRD R19/R24【码】 | `.agents/skills/node-develop/SKILL.md`、`references/node-plan.md:26-53` | 未运行（流程文档，无自动断言） | 有 | active-未验证 | research | 2026-11-28_节点方案先确认再实施 | 无 |
| SC-L10-49 | 逐项核对 CLI 再适配 | 选定一个 Siril 命令 | 核对 1.4.5 用途/参数/输入输出/条件后定交互 | 未核对的命令不批量调整；命令名相似不自动合并 | 【用】PRD R8/R24【码】 | `node-develop/SKILL.md`、`references/development-workflow.md:22-25` | 未运行 | 有 | active-未验证 | research | 2026-11-28_逐项核对CLI后再适配节点 | 无 |
| SC-L10-50 | AutoStretch 初值按项目值 | 节点已连单帧 | 读默认值并抓实际命令参数 | 默认 −2.8/0.25/联动开，且命令始终显式带三参数 | 【用】2026-12-06 第二批第 3 项【码】 | `nodes/autostretch.py:10-14`、`commands.py:105-107` | `test_registration.py:186-190`（通过） | 有 | active-未验证 | feature | 已有:2026-12-06_Siril候选能力（S2 场景） | 无 |
| SC-L10-51 | 默认缓存身份与发布重试 | 存储初始化 | 启动后发布结果并注入一次 WinError 5/32 | 默认缓存归属标记建立；瞬时冲突重试后成功；持续占用报失败 | 【报】PRD R23/R28/R34 + TEST:29-34【测】 | `astrophoto/storage/cache.py:63,254,288`、`docs/domains/siril.md:118` | `tests/backend/test_storage_notices_recovery.py`（本轮 22 passed，含两处 `CACHE_IDENTITY_MISMATCH`） | 无 | active-未验证 | bugfix | 2026-11-28_默认缓存身份与Windows发布重试 | 无 |
| SC-L10-52 | 公共节点树无 Siril 特判 | 源码树可读 | 跑打包边界用例 | 公共 `NodeTree.tsx` 不出现 Siril 目录排序特判 | 【报】TEST:29 失败项【测】 | `frontend/src/features/nodes/NodeTree.tsx`（无 Siril 特判） | `tests/packaging/test_contents.py`（本轮 9 passed，含 `test_public_sources_stay_independent_of_the_processing_bundle`） | 无（工程约束） | completed | refactor | 2026-11-28_公共节点树与处理Bundle边界 | 无 |
| SC-L10-53 | 真实宿主视觉与观测数据验收 | 8188 + 真实 Siril + 真实观测数据 | 走完整调参/队列/对比流程 | 用户确认视觉与交互符合预期 | 【报】TEST:18,36,50,114 等 9 处「待用户确认」 | — | 未运行（禁止启动宿主） | 无（从未确认） | active-需用户界面验收 | feature | 2026-11-28_真实宿主视觉与观测数据验收 | 无 |
| SC-L10-54 | 真实 X-Trans 数据修复效果 | 真实富士 X-Trans 帧 | 运行 X-Trans 修正 | 伪影被修复且非目标像素不变 | 【报】TEST（R13/R27 未执行项） | `xtrans.py`（仅静态） | 未运行（无样本） | 无 | active-未验证 | feature | 2026-11-28_真实X-Trans数据修复效果 | 无 |
| SC-L10-55 | 真实 Drizzle 到叠加链路稳定 | 真实 Siril + 多帧 Drizzle | 配准 Drizzle 后直接叠加 | 主图与剔除图可读且两次运行稳定（历史 WinError 5） | 【报】TEST:22（待复测） | `registration.py`、`stacking.py` | 未运行（本轮无 Siril） | 无 | active-未验证 | bugfix | 2026-11-28_真实Drizzle到叠加链路稳定 | 无 |
| SC-L10-56 | 宿主脚本随节点集合更新 | `frontend/tests/host/*.mjs` 可读 | 跑两个宿主脚本 | 脚本引用的节点 ID 与裁剪控件与当前实现一致 | 【报】TEST（R31 记录脚本仍引用旧节点）【码】 | `frontend/tests/host/siril-host.mjs:42,52,250-251`（`AstroPhotoSiril_crop`/`_binxy`，当前有效 ID） | 未运行（禁止 pnpm/宿主） | 无 | active-未验证 | refactor | 2026-11-28_宿主验收脚本随节点集合更新 | 无 |
| SC-L10-57 | 审计状态不等于发布依据 | `SIRIL-CLI-AUDIT.md` 与 Skill 可读 | 查 `node-develop` 是否载明该判据 | Skill 中出现「审计/待核查状态不构成发布依据」的规则 | 【报】AUDIT:3 + report-04-siril §4 C16【码】 | 未找到（`node-develop/` 无该句） | 未运行 | 无 | active-待决定候选 | research | 2026-11-28_命令审计状态不作为发布依据 | 无 |
| SC-L10-58 | 单张与序列命令配对候选核销 | `SIRIL-NODE-INVENTORY.md` 可读 | 逐对核对是否有原生批量并按 node-plan 判定 | 每对给出「合并/不合并/待核实」结论并落到节点 | 【报】INVENTORY + report-04-siril §8【测】 | 文件内实际 29 行有配对候选（14 对 + `seqpsf` 单向 + 校准 1 对），**未逐对核销** | 未运行 | 无 | active-待决定候选 | research | 2026-11-28_单张与序列命令配对候选核销 | 无 |
| SC-L10-59 | 164 条命令 help 快照可用 | `reference/Siril/Siril-1.4.5-CLI-help.md` 存在 | 打开该参考文件核对语法 | 文件存在且内容与 `command_table.py` 口径一致 | 【报】GOAL:3、DEV:188-190、TEST:215【测】 | **缺失**：`reference/` 下只有 `ComfyUI_frontend`，全仓无该文件 | 未运行 | 无 | active-待决定候选 | research | 2026-11-28_CLI帮助快照缺失与重建 | 无 |
| SC-L10-60 | 校准内 -cc/-fix_xtrans 取舍 | 校准节点已注册 | 查是否在校准节点暴露 `-cc`/`-fix_xtrans` | 有明确取舍结论（当前校准节点含 `-cc` 坏像素图档位） | 【报】提案:10 + CALIBRATION-PROPOSAL【码】 | `extension/siril/nodes/calibration.py:32`（`-cc=bpm`） | `test_siril.py`（通过） | 无（无用户追认记录） | active-待决定候选 | feature | 2026-11-28_校准坏像素图选项取舍 | 无 |
| SC-L10-61 | 校准 -all/-fitseq 是否暴露 | 同上 | 查节点端口与选项 | 首版不暴露或明确公开，两者择一并有依据 | 【报】提案:10【码】 | `calibration.py`（未暴露） | `test_siril.py`（通过） | 无 | active-待决定候选 | feature | 2026-11-28_校准批量专用选项取舍 | 无 |
| SC-L10-62 | S01 背景提取拟合与减去 | Siril 就绪，单张/文件夹 | 选模型/阶数/采样/容差/抖动并运行 | 输出背景校正图；单张 `subsky`、批量 `seqsubsky` | 【用】GOAL:156 用户已确认【码】 | `extension/siril/nodes/background.py:26,97` | `test_siril.py`（本轮通过） | 有 | active-未验证 | feature | 2026-11-28_背景提取拟合与减去 | GOAL:154-197 |
| SC-L10-63 | S02 去除绿色偏色 | 已拉伸 RGB | 选保护方式与强度并运行 | 单张 `rmgreen`，保持明度/方法/强度映射正确 | 【用】GOAL:200【码】 | `extension/siril/nodes/green_reduction.py:21` | `test_siril_green_reduction.py`（通过） | 有 | active-未验证 | feature | 2026-11-28_去除绿色偏色 | GOAL:198-232 |
| SC-L10-64 | S03 颜色饱和度调整 | 已拉伸 RGB | 设调整量/背景系数/色相范围 | 单张 `satu`，0 值仍出正常回执 | 【用】GOAL:235【码】 | `extension/siril/nodes/saturation.py:68,120` | `test_siril.py`（通过） | 有 | active-未验证 | feature | 2026-11-28_颜色饱和度调整 | GOAL:233-267 |
| SC-L10-65 | S04 RGB/LRGB 合成 | 已配准三通道或亮度+RGB | 选三种合成模式之一运行 | 单张 `rgbcomp`，输出三通道；合计统计可关 | 【用】GOAL:270【码】 | `extension/siril/nodes/rgb_composition.py:40-41,88` | `test_siril.py`（通过） | 有 | active-未验证 | feature | 2026-11-28_RGB与LRGB合成 | GOAL:268-304 |
| SC-L10-66 | S05 窄带 Hα/OIII 提取 | 未去马赛克 Bayer 帧 | 选 Hα 或 Hα+OIII，单张或批量 | 输出 Hα/OIII 单色结果；`-upscale`/`-resample` 映射正确 | 【用】GOAL:307【码】 | `nodes/extract_ha.py`、`nodes/extract_haoiii.py`（**两个节点**，非 GOAL 单节点四槽） | `test_siril.py`（通过） | 有 | active-未验证 | feature | 2026-11-28_窄带Hα与OIII信号提取 | GOAL:305-342 |
| SC-L10-67 | S06 传感器条带去除 | 单张或文件夹 | 选方向/强度/高光保护 | 单张 `fixbanding`、批量 `seqfixbanding`，`-vert` 仅垂直 | 【用】GOAL:345【码】 | `extension/siril/nodes/banding.py:20` | `test_siril_banding.py`（通过） | 有 | active-未验证 | feature | 2026-11-28_传感器条带去除 | GOAL:343-378 |
| SC-L10-68 | S07 图像重采样 | 单张或文件夹 | 选倍率或目标尺寸、插值 | 单张支持倍率与目标尺寸，批量只倍率；输出尺寸被核对 | 【用】GOAL:381【码】 | `extension/siril/nodes/resampling.py:17-30` | `test_siril_resampling.py`（通过） | 有 | active-未验证 | feature | 2026-11-28_图像重采样 | GOAL:379-421 |
| SC-L10-69 | S08 StarNet 星点分离 | StarNet CLI 已配置 | 单张或批量运行分离 | 输出无星图与可选星点图；依赖缺失时说明配置位置 | 【用】GOAL:424【码】 | `extension/siril/nodes/star_separation.py:29-33` | `test_siril_star_separation.py`（通过） | 有 | active-未验证 | feature | 2026-11-28_StarNet星点分离 | GOAL:422-459 |
| SC-L10-70 | S09 Asinh 拉伸 | 单张 FITS | 设强度/黑点偏移/亮度计算/溢出 | 输出像素被拉伸的 FITS，单色忽略 RGB 控件 | 【报】GOAL:460 待确认取舍【码】 | `extension/siril/nodes/asinh.py:26` | `test_siril_asinh.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_Asinh拉伸 | GOAL:460-493 |
| SC-L10-71 | S10 中间调 MTF 拉伸 | 单张或文件夹 | 选正向/逆向与黑白点、中间调 | 单张 `mtf`/`invmtf`，批量仅正向 `seqmtf` | 【报】GOAL:512【码】 | `extension/siril/nodes/midtones.py:35-48` | `test_siril_midtones.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_中间调MTF拉伸 | GOAL:494-529 |
| SC-L10-72 | S11 CFA 绿色信号提取 | 未去马赛克 Bayer 帧 | 单张或文件夹运行 | 输出绿色信号，Bayer 排列不可确认时报错 | 【报】GOAL:542【码】 | `extension/siril/nodes/extract_green.py` | `test_siril.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_CFA绿色信号提取 | GOAL:530-557 |
| SC-L10-73 | S12 彩色通道分解 | 三层 RGB | 选 RGB/HSL/HSV/Lab 并运行 | 固定三槽输出各分量，切换模式后端口含义更新 | 【报】GOAL:572【码】 | `extension/siril/nodes/color_split.py:47` | `test_siril_color_split.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_彩色通道分解 | GOAL:558-589 |
| SC-L10-74 | S13 CFA 四路拆分 | Bayer 源图 | 单张或批量拆分 | CFA0–CFA3 四路输出，缺一路不发布；帧身份随输出 | 【报】GOAL:602【码】 | `extension/siril/nodes/split_cfa.py:37,76` | `test_siril.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_CFA四路拆分 | GOAL:590-620 |
| SC-L10-75 | S14 CFA 四路重组 | 完整四路输入 | 显式选 Bayer 排列并重组 | 单张 `merge_cfa`、批量 `seqmerge_cfa`，图样位置按 1.4.5 解析核对 | 【报】GOAL:635【码】 | `extension/siril/nodes/merge_cfa.py:70,132` | `test_siril_frame_identity.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_CFA四路重组 | GOAL:621-654 |
| SC-L10-75b | S15 图像反相 | 单张 FITS | 直接运行 | 输出实际反相图，位深换算被核对 | 【报】GOAL:667【码】 | `extension/siril/nodes/invert.py:18` | `test_siril_invert.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_图像反相 | GOAL:655-681 |
| SC-L10-76 | S16 高斯模糊 | 单张 FITS | 设 σ 并运行 | 输出同图层 FITS，σ 为项目初值 1 | 【报】GOAL:696【码】 | `extension/siril/nodes/gaussian_blur.py:15-18` | `test_siril_gaussian_blur.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_高斯模糊 | GOAL:682-711 |
| SC-L10-77 | S17 非锐化掩模 | 单张 FITS | 设 σ 与锐化量 | 单张 `unsharp`，两参数均生效 | 【报】GOAL:727【码】 | `extension/siril/nodes/unsharp.py:36,53` | `test_siril_unsharp.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_非锐化掩模 | GOAL:712-742 |
| SC-L10-78 | S18 线性匹配 | 目标图 + 参考图 | 设参考上下限运行 | `linear_match` 按两图关系调整通道强度 | 【报】GOAL:758【码】 | `extension/siril/nodes/linear_matching.py:23` | `test_siril_linear_match.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_线性匹配 | GOAL:743-774 |
| SC-L10-79 | S19 NL-Bayes 降噪 | 单张 FITS | 选降噪模式与参数 | 四种模式映射到 `-vst`/`-da3d`/`-sos`，结果可被下游读取 | 【报】GOAL:794【码】 | `extension/siril/nodes/denoise.py:27-31` | `test_siril_denoise.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_NL-Bayes降噪 | GOAL:775-812 |
| SC-L10-80 | S20 中值滤波 | 单张 FITS | 设奇数核与混合值 | `fmedian` 仅接受 3–15 奇数核 | 【报】GOAL:828【码】 | `extension/siril/nodes/median_filter.py:20` | `test_siril_median_filter.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_中值滤波 | GOAL:813-843 |
| SC-L10-81 | S21 浮点值域限制 | 32 位单张 | 选截断/正缩放/缩放 | `limit` 三模式互斥（clip / posrescale / rescale） | 【报】GOAL:858【码】 | `extension/siril/nodes/pixel_limits.py:16` | `test_siril_pixel_limits.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_浮点值域限制 | GOAL:844-873 |
| SC-L10-82 | S22 傅里叶正变换 | 单张 FITS | 运行正变换 | 输出幅度与相位两文件，缺一项不发布 | 【报】GOAL:886【码】 | `extension/siril/nodes/fourier.py:74` | `test_siril_fourier.py`（用例需 `ASTROPHOTO_SIRIL_TEST_CLI`，`:17-19` 跳过） | 无 | active-未验证 | feature | 2026-11-28_傅里叶正变换 | GOAL:874-901 |
| SC-L10-83 | S23 傅里叶逆变换 | 幅度+相位一对 | 运行逆变换 | 还原图输出，配对不可靠时清晰报错并保留旧结果 | 【报】GOAL:914【码】 | `extension/siril/nodes/fourier.py:93` | `test_siril_fourier.py`（同上跳过） | 无 | active-未验证 | feature | 2026-11-28_傅里叶逆变换 | GOAL:902-929 |
| SC-L10-84 | S24 图像算术 | 两张图或图+标量 | 选加减乘除/缩放除法/乘数/偏移 | 四种双图运算 + 标量模式，除零策略可辨 | 【报】GOAL:946【码】 | `extension/siril/nodes/arithmetic.py:14,27-39` | `test_siril_arithmetic.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_图像算术 | GOAL:930-964 |
| SC-L10-85 | S25 数值偏移与缩放 | 单张 FITS | 选偏移或乘数 | `offset`/`fmul` 随运算方式传参（并入 S24 节点） | 【报】GOAL:981（合入 S24）【码】 | `extension/siril/nodes/arithmetic.py:36-39` | `test_siril_arithmetic.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_数值偏移与缩放 | GOAL:965-996 |
| SC-L10-86 | S26 矩形区域填充 | 单张 FITS | 选整图或矩形并填写值 | `fill value [x y w h]`，选区越界报错 | 【报】GOAL:1014【码】 | `extension/siril/nodes/region_fill.py:16-22` | `test_siril_region_fill.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_矩形区域填充 | GOAL:997-1030 |
| SC-L10-87 | S27 频域对称填充 | 幅度文件 | 选矩形并填值 | 输出填充后幅度且保留相位配对信息 | 【报】GOAL:1047 + COMMANDS「暂不公开」【码】 | 未找到（`fourier.py` 无 `ffill`） | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_Siril候选能力（S1/S5/S7 与台账 S27 行） | GOAL:1031-1063 |
| SC-L10-88 | S28 像素阈值截断 | 单张 FITS | 选下限/上限/两者 | 分别调用 `threshlo`/`threshhi`/`thresh`，单位按位深核对 | 【报】GOAL:1080【码】 | `extension/siril/nodes/pixel_thresholds.py:11` | `test_siril_pixel_thresholds.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_像素阈值截断 | GOAL:1064-1096 |
| SC-L10-89 | S29 统计报告 | 单张或文件夹 | 选统计详细度并运行 | 输出结构化统计文件；`stat`/`seqstat` 未公开 | 【报】GOAL:1112 + COMMANDS:74,77 暂不公开【码】 | `nodes/background_statistics.py:40` 只有 `bg`+`bgnoise`；`stat`/`seqstat` 无代码 | `test_siril_background_statistics.py`（通过，仅背景统计） | 无 | active-待决定候选 | feature | 已有:2026-12-06_Siril候选能力（S4 场景） | GOAL:1097-1128 |
| SC-L10-90 | S30 星点检测列表 | 单张或文件夹 | 运行检测 | 输出 `.lst` 星点列表并与帧映射 | 【报】GOAL:1145 + COMMANDS:56-57,59【码】 | 未找到（`command_table.py` 仅元数据） | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_Siril候选能力（S1/S5） | GOAL:1129-1161 |
| SC-L10-91 | S31 合成规则星点图 | 单张 FITS | 运行合成 | 输出合成星点图，语义为蒙版而非 MASK 张量 | 【报】GOAL:1174【码】 | `extension/siril/nodes/synthstar.py:23` | `test_siril_synthstar.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_合成规则星点图 | GOAL:1162-1188 |
| SC-L10-92 | S32 过曝星点修复 | 单张 FITS | 运行修复 | 输出整图且数值尺度变化在界面说明 | 【报】GOAL:1201【码】 | `extension/siril/nodes/unclip_stars.py:34` | `test_siril_unclip_stars.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_过曝星点修复 | GOAL:1189-1215 |
| SC-L10-93 | S33 ICC 配置管理 | 单张含配置 FITS | 选分配/转换/移除 | 三种操作分别走 `icc_*`，外部配置来自受控输入 | 【报】GOAL:1232【码】 | `extension/siril/nodes/icc.py:12` | `test_siril.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_ICC色彩配置管理 | GOAL:1216-1249 |
| SC-L10-94 | S34 颜色矩阵应用 | 三层 RGB | 填九元素矩阵与 gamma | `ccm`/`seqccm` 按行优先传参，非法值不替换为单位矩阵 | 【报】GOAL:1265【码】 | `extension/siril/nodes/ccm.py:22` | `test_siril_ccm.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_颜色矩阵应用 | GOAL:1250-1283 |
| SC-L10-95 | S35 直方图数据导出 | 单张 FITS | 选通道并运行 | 输出 DAT 数据并可绘制曲线 | 【报】GOAL:1298（内用）【码】 | 未找到（`histo` 仅在 `command_presentation.py:172` 元数据，无节点无消费者） | 未运行 | 无 | active-待决定候选 | feature | 2026-11-28_直方图数据导出 | GOAL:1284-1313 |
| SC-L10-96 | S36 强度剖面 | 单张或文件夹 | 拉线选点并运行 | 输出剖面 DAT 与单位，批量逐帧映射 | 【报】GOAL:1333 + COMMANDS:70,72【码】 | 未找到 | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_Siril候选能力（S1/S5） | GOAL:1314-1352 |
| SC-L10-97 | S37 RL 反卷积 | 源图 + PSF | 设迭代/正则化并运行 | 单张 `rl`、批量 `seqrl`，PSF 显式传入 | 【报】GOAL:1372【码】 | `extension/siril/nodes/richardson_lucy.py:39` | `test_siril_richardson_lucy.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_RL反卷积 | GOAL:1353-1391 |
| SC-L10-98 | S38 PSF 估计与保存 | 单张星场 | 运行检测与 PSF 估计 | 输出可被下游读取的 PSF 核文件 | 【报】GOAL:1407【码】 | `extension/siril/nodes/psf_generation.py:71,79` | `test_siril_psf_generation.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_PSF估计与保存 | GOAL:1392-1422 |
| SC-L10-99 | S39 Split Bregman 反卷积 | 源图 + PSF | 设迭代与 α 运行 | 单张 `sb`、批量 `seqsb` | 【报】GOAL:1438【码】 | `extension/siril/nodes/split_bregman.py:48,120` | `test_siril_split_bregman.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_SplitBregman反卷积 | GOAL:1423-1455 |
| SC-L10-100 | S40 Wiener 反卷积 | 源图 + PSF | 选填 α 运行 | 单张 `wiener`；批量注册名核对后决定 | 【报】GOAL:1438 合入 S37【码】 | `extension/siril/nodes/wiener.py:14-19` | `test_siril_wiener.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_Wiener反卷积 | GOAL:1456-1486 |
| SC-L10-101 | S41 小波分解与重建 | 单张 FITS | 设层数与各层权重运行 | `wavelet`+`wrecons` 同会话产出重建图 | 【报】GOAL:1508【码】 | `extension/siril/nodes/wavelet_adjust.py:26` | `test_siril_wavelet_adjust.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_小波分解与重建 | GOAL:1487-1519 |
| SC-L10-102 | S42 小波层提取 | 单张 FITS | 设平面数运行 | 输出各层文件夹与顺序清单，缺层报错 | 【报】GOAL:1540【码】 | `extension/siril/nodes/wavelet_extract.py:19` | `test_siril_wavelet_extract.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_小波层提取 | GOAL:1520-1549 |
| SC-L10-103 | S43 星空解析 | 单张或文件夹 | 设解析参数运行 | 输出保留 WCS 的副本；部分失败策略明确 | 【报】GOAL:1592【码】 | `extension/siril/nodes/platesolving.py:17-18` | `test_siril_platesolving.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_星空解析 | GOAL:1550-1607 |
| SC-L10-104 | S44 PCC 测光校色 | 已有 WCS 的 RGB | 选星表与背景容差运行 | `pcc` 输出校色图；缺 WCS/星表时具体报错 | 【报】GOAL:1630【码】 | `extension/siril/nodes/pcc.py:40` | `test_siril_pcc.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_PCC测光校色 | GOAL:1608-1641 |
| SC-L10-105 | S45 SPCC 分光校色 | 已有 WCS 的 RGB | 选传感器/滤镜/窄带波长 | `spcc` 显式传宽带或窄带参数，选项来自 `spcc_list` | 【报】GOAL:1686 合入 S44【码】 | `extension/siril/nodes/spcc.py:25-45` | `test_siril_spcc.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_SPCC分光校色 | GOAL:1642-1706 |
| SC-L10-106 | S46 星点 PSF 测量 | 单张或文件夹 | 选区后运行测量 | 输出结构化测量报告，未测得星点单独记录 | 【报】GOAL:1728 + COMMANDS:71,73（`seqpsf` 暂不公开）【码】 | `extension/siril/nodes/star_psf_measurement.py:54` | `test_siril_star_psf.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_星点PSF测量 | GOAL:1707-1740 |
| SC-L10-107 | S47 变星光变曲线 | 观测序列文件夹 | 选像素或天球模式运行 | 输出 DAT 与可选 PNG，时间/单位/缺失帧被记录 | 【报】GOAL:1776【码】 | `extension/siril/nodes/light_curve.py:83,292` | `test_siril_light_curve.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_变星光变曲线 | GOAL:1741-1792 |
| SC-L10-108 | S48 比较星清单生成 | 已解析图像 | 由光变曲线节点内部生成 | 内部调用 `findcompstars` 产出清单，不独立成节点 | 【报】GOAL:1817（内用）【码】 | `extension/siril/nodes/light_curve.py:105` | `test_siril_light_curve.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_比较星清单内部生成 | GOAL:1793-1829 |
| SC-L10-109 | S49 星表坐标查询 | 视场参考或显式坐标 | 选星表与半径运行 | 输出 CSV 星表结果 | 【报】GOAL:1857 + COMMANDS:79【码】 | 未找到（`commands.py:119` 仅需求描述） | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_Siril候选能力（S1/S5） | GOAL:1830-1866 |
| SC-L10-110 | S50 像素表达式 | 最多十张输入 | 输入受控表达式运行 | 输出结果图，不接受任意路径/脚本 | 【报】GOAL:1893 + COMMANDS:98【码】 | 未找到（仅 `session.py:22` 的 `LOADS_IMAGE` 白名单） | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_Siril候选能力（S1/S5） | GOAL:1867-1902 |
| SC-L10-111 | S51 导出图像格式 | 单张 FITS | 选 PNG/16 位 TIFF 导出 | 输出真实可解码文件，位深与元数据核对 | 【报】GOAL:1931【码】 | `extension/siril/nodes/image_export.py:53,63` | `test_siril_image_export.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_导出图像格式 | GOAL:1903-1939 |
| SC-L10-112 | S52 保边滤波 | 单张（可加引导图） | 选双边/引导与参数 | `epf` 参数按模式映射，引导图尺寸核对 | 【报】GOAL:1968【码】 | `extension/siril/nodes/edge_preserving.py:16-25` | `test_siril_edge_preserving.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_保边滤波 | GOAL:1940-1977 |
| SC-L10-113 | S53 去除星点紫边 | 已拉伸 RGB | 选全图/星点模式 | `unpurple` 传蓝色调整与阈值 | 【报】GOAL:2002【码】 | `extension/siril/nodes/purple_reduction.py:48` | `test_siril_purple_reduction.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_去除星点紫边 | GOAL:1978-2010 |
| SC-L10-114 | S54 CLAHE 局部对比度 | 单张 FITS | 设对比度限制与网格 | `clahe` 两参数必填 | 【报】GOAL:2034【码】 | `extension/siril/nodes/clahe.py:16-20` | `test_siril_clahe.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_CLAHE局部对比度 | GOAL:2011-2041 |
| SC-L10-115 | S55 线性黑点拉伸 | 单张或文件夹 | 设黑点与处理对象 | 单张 `linstretch`、批量 `seqlinstretch` | 【报】GOAL:2068【码】 | `extension/siril/nodes/linear_stretch.py:16` | `test_siril_linear_stretch.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_线性黑点拉伸 | GOAL:2042-2076 |
| SC-L10-116 | S56 手动 GHS 拉伸 | 单张或文件夹 | 设 D/B/LP/SP/HP 与向向 | 单张 `ght`/`invght`，批量 `seqght`/`seqinvght` | 【报】GOAL:2108【码】 | `extension/siril/nodes/ght.py:18` | `test_siril_ght.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_手动GHS拉伸 | GOAL:2077-2118 |
| SC-L10-117 | S57 修正 Asinh 拉伸 | 单张或文件夹 | 设方向与曲线参数 | `modasinh`/`invmodasinh` 及序列版本 | 【报】GOAL:2149【码】 | `extension/siril/nodes/modasinh.py:14-16` | `test_siril_modasinh.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_修正Asinh拉伸 | GOAL:2119-2159 |
| SC-L10-118 | S58 自动 GHS 拉伸 | 单张 FITS | 设阴影裁剪/强度/联动/曲线 | `autoghs` 参数显式传入，与手动 SP 不混用 | 【报】GOAL:2188【码】 | `extension/siril/nodes/auto_ghs.py:34-41` | `test_siril_auto_ghs.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_自动GHS拉伸 | GOAL:2160-2198 |
| SC-L10-119 | S59 对数图像变换 | 单张 FITS | 运行 `log` | 输出变换后图像；退化输入行为明确 | 【报】GOAL:2218 + COMMANDS:27【码】 | 未找到 | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_Siril候选能力（S1/S5） | GOAL:2199-2225 |
| SC-L10-120 | S60 WCS 解管理 | 单张 FITS（应用需参考） | 选复制或清除 | `addwcs` 两种模式，结果独立副本 | 【报】GOAL:2248【码】 | `extension/siril/nodes/wcs_edit.py:68` | `test_siril_wcs_edit.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_WCS解管理 | GOAL:2226-2257 |
| SC-L10-121 | S61 径向梯度增强 | 单张 FITS | 选中心与大图选点，设位移 | `rgradient` 四参数，行序按裁剪规则处理 | 【报】GOAL:2282【码】 | `extension/siril/nodes/rgradient.py:23,38` | `test_siril_rgradient.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_径向梯度增强 | GOAL:2258-2290 |
| SC-L10-122 | S62 序列传感器倾斜分析 | 序列文件夹 | 运行 `seqtilt` | 输出四角倾斜报告，星点不足时明确不可用 | 【报】GOAL:2310 + COMMANDS:75【码】 | 未找到 | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_Siril候选能力（S1/S5） | GOAL:2291-2317 |
| SC-L10-123 | S63 重心测量 | 单张 FITS | 运行测量 | 输出 X/Y 与坐标系、来源回执 | 【报】GOAL:2337【码】 | `extension/siril/nodes/center_of_gravity.py:40` | `test_siril_center_of_gravity.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_图像重心测量 | GOAL:2318-2344 |
| SC-L10-124 | S64 熵测量 | 单张 FITS | 选全图或矩形运行 | 输出熵值回执，非有限值报错 | 【报】GOAL:2368【码】 | `extension/siril/nodes/entropy.py:15-18` | `test_siril_entropy.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_图像熵测量 | GOAL:2345-2377 |
| SC-L10-125 | S65 FITS 行序规范化 | 单张含 `ROWORDER` | 运行规范化 | 输出工作副本，原文件不被覆盖；行序与 WCS 关系被核对 | 【报】GOAL:2397（内用）【码】 | `extension/siril/nodes/cropping.py:38`、`center_of_gravity.py:38`、`rgradient.py:38`、`light_curve.py:267`（内部 `mirrorx_single`，无节点） | `test_siril_crop.py`、`test_siril_center_of_gravity.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_FITS行序规范化内部处理 | GOAL:2378-2404 |
| SC-L10-126 | S66 背景水平与噪声测量 | 单张 FITS | 运行测量 | 输出每通道背景与噪声六值，缺值不伪造 | 【报】GOAL:2424 合入 S29【码】 | `extension/siril/nodes/background_statistics.py:40,50` | `test_siril_background_statistics.py`（通过） | 无 | active-未验证 | feature | 2026-11-28_背景水平与噪声测量 | GOAL:2405-2430 |

> 编号说明：`SC-L10-75b` 为插入行（`S15 图像反相`，与 `SC-L10-75` 的 S14 不属同一场景），保留以免改动后续编号。合计 **127 行登记** = 126 个顺序编号 + 1 个插入项。

### 1.1 26 项「暂缓」逐项核销（决定 / 实现 / 验证 三轴）

口径：`GOAL.md:40-105` 的去留评审把 26 项标为「暂缓」。后续用户决定（2026-12-06 第二批）是「7 项保留候选并标记未实现，逐项决定是否开发」，并未把任何一项写成放弃。三轴结论：

| # | 编号 | 暂缓时的恢复条件（GOAL） | 后来的决定 | 当前实现（本轮复核） | 本轮验证 |
| --- | --- | --- | --- | --- | --- |
| 1 | S13 拆分 CFA | 四路经过独立处理仍能重组 | 已被实现取代（`DECISIONS.md:6` 四路输出携带帧身份） | `nodes/split_cfa.py:37,76`，公开节点 | `test_siril.py` 通过；真实 Siril 用例按环境跳过 |
| 2 | S14 重组 CFA | 与 S13 成对重评 | 已被实现取代（同上） | `nodes/merge_cfa.py:70,132` | `test_siril_frame_identity.py` 通过 |
| 3 | S15 图像反相 | 有明确蒙版工作流 | `COMMANDS.md:30`；R31 曾下架后重新公开 | `nodes/invert.py:18` | `test_siril_invert.py` 通过 |
| 4 | S16 高斯模糊 | 服务有消费者的蒙版/细节流程 | `COMMANDS.md:44`、`DECISIONS.md:41`（σ=1） | `nodes/gaussian_blur.py:15-18` | `test_siril_gaussian_blur.py` 通过 |
| 5 | S20 中值滤波 | 与坏点修复/S19 不同的场景 | `DECISIONS.md:20`（3–15 奇数核） | `nodes/median_filter.py:20` | `test_siril_median_filter.py` 通过 |
| 6 | S21 浮点值域限制 | 明确消费者 | `DECISIONS.md:44`（初值裁切） | `nodes/pixel_limits.py:16` | `test_siril_pixel_limits.py` 通过 |
| 7 | S22 傅里叶正变换 | 可追溯幅/相契约 | `DECISIONS.md:34`（正逆同节点，配对由用户负责） | `nodes/fourier.py:74` | `test_siril_fourier.py` **全部跳过**（需真实 CLI） |
| 8 | S23 傅里叶逆变换 | 与 S22 成对设计 | 同上 | `nodes/fourier.py:93` | 同上，跳过 |
| 9 | S26 填充图像区域 | 明确蒙版/局部覆盖流程 | `DECISIONS.md:44`（整图+矩形） | `nodes/region_fill.py:16-22` | `test_siril_region_fill.py` 通过 |
| 10 | S29 统计 | 消费者与表格契约 | `COMMANDS.md:74,77`、`DECISIONS.md:31`：`stat`/`seqstat` 暂不公开 | **部分**：`background_statistics.py:40` 只有 `bg`+`bgnoise`；`stat`/`seqstat` 无代码 | `test_siril_background_statistics.py` 通过（仅背景统计） |
| 11 | S30 星点检测 | 星表消费者 | `COMMANDS.md:56-57,59`、`DECISIONS.md:26`：暂不公开 | 未实现（`command_table.py` 仅元数据） | 不适用（未实现） |
| 12 | S31 合成星点图 | S08 支持完整重组 | `DECISIONS.md:50` 独立输出 | `nodes/synthstar.py:23` | `test_siril_synthstar.py` 通过 |
| 13 | S34 颜色矩阵 | 用户已有矩阵/稳定生产者 | `DECISIONS.md:5` 单位矩阵初值 | `nodes/ccm.py:22` | `test_siril_ccm.py` 通过 |
| 14 | S36 强度剖面 | 图表消费流程与单位 | `COMMANDS.md:70,72`、`DECISIONS.md:31`：暂不公开 | 未实现 | 不适用 |
| 15 | S41 小波分解重建 | 可复用频段增强场景 | `DECISIONS.md:22` | `nodes/wavelet_adjust.py:26` | `test_siril_wavelet_adjust.py` 通过 |
| 16 | S42 提取小波层 | 层号与同源契约 | `DECISIONS.md:22` | `nodes/wavelet_extract.py:19` | `test_siril_wavelet_extract.py` 通过 |
| 17 | S46 星点 PSF 测量 | 无界面稳定数据与消费者 | `DECISIONS.md:29`；`seqpsf` 仍暂不公开 | `nodes/star_psf_measurement.py:54` | `test_siril_star_psf.py` 通过 |
| 18 | S47 光变曲线 | 时间序列与报告契约 | `DECISIONS.md:30,48` | `nodes/light_curve.py:83,292` | `test_siril_light_curve.py` 通过 |
| 19 | S49 星表坐标查询 | 独立表格消费者 | `COMMANDS.md:79`、`DECISIONS.md:43`：暂不公开 | 未实现 | 不适用 |
| 20 | S50 像素表达式 | 安全语法与数值域 | `COMMANDS.md:98`、`DECISIONS.md:33`：暂不公开 | 未实现（仅 `session.py:22` 白名单） | 不适用 |
| 21 | S52 保边滤波 | 与 S19 差异明确 | `DECISIONS.md:18`（直径 0 初值） | `nodes/edge_preserving.py:16-25` | `test_siril_edge_preserving.py` 通过 |
| 22 | S59 对数变换 | 退化数据与位深可解决 | `COMMANDS.md:27`、`DECISIONS.md:16`：暂不公开 | 未实现 | 不适用 |
| 23 | S61 径向梯度 | 行星/彗星流程 | `DECISIONS.md:46` | `nodes/rgradient.py:23` | `test_siril_rgradient.py` 通过 |
| 24 | S62 序列倾斜 | 设备诊断需求 | `COMMANDS.md:75`、`DECISIONS.md:31`：暂不公开 | 未实现 | 不适用 |
| 25 | S64 熵测量 | 同尺度质量比较流程 | `DECISIONS.md:28,47` | `nodes/entropy.py:15-18` | `test_siril_entropy.py` 通过 |
| 26 | S27 频域对称填充 | 对称边界与逆变换残差 | `COMMANDS.md:86`、`DECISIONS.md:34`：暂不公开 | 未实现 | 不适用 |

合计：**18 项已成公开节点并本轮有测试通过；1 项部分（S29）；7 项无产品代码**（与 `2026-12-06_Siril候选能力` 台账一致，本轮独立复核成立）。7 项中 `ffill`/`findstar`/`profile`/`catquery`/`pm`/`log`/`seqtilt` 均有「暂不公开」的既有决定、**无一项被写成放弃**，状态 = 候选、待决定。

### 1.2 58 份规格（S09–S66）核销

- **已实现（47）**：S09–S26（除 S27）、S28、S31–S34、S37–S47、S51–S58、S60、S61、S63、S64、S66。逐项落到 `extension/siril/nodes/*.py`，本轮对应 `tests/backend/test_siril_*.py` 均有实跑（`fourier` 全跳过）。
- **内部实现、不独立成节点（2）**：S48（`findcompstars` 由 `light_curve.py:105` 调用）、S65（`mirrorx_single` 由 `cropping.py:38` 等 4 处内部调用）。
- **未实现（9）**：S27、S30、S36、S49、S50、S59、S62（7 项候选）+ S29（部分）+ S35（`histo` 无节点、无消费者）。
- 结构偏离：`GOAL` S05 的「合并 Hα 与 Hα+OIII，四个固定槽」在现行实现中拆为 `extract_ha.py` 与 `extract_haoiii.py` 两个节点（S11 另有 `extract_green.py`）。属后续「逐条命令归并」决定的结果，不视为缺陷，但 GOAL 规格与现行节点不一一对应。

### 1.3 建议新建目录名清单（110 个，去重后与 §1 表格一致）

按来源真实日期 `2026-11-28`：

- 自动拉伸与外壳：`2026-11-28_自动拉伸节点主体精简`、`2026-11-28_自动拉伸工具按钮与单色联动提示`、`2026-11-28_阴影裁剪参数无业务上下限`、`2026-11-28_节点当前结果单一来源`
- 来源与结果：`2026-11-28_来源节点移除手动路径入口`、`2026-11-28_外部引用子帧组只登记登记成员`、`2026-11-28_汇集文件到节点结果目录`、`2026-11-28_启动复制按钮只执行当前节点`、`2026-11-28_提取文件单选与多选端口形态`、`2026-11-28_导入文件夹显示成员列表`、`2026-11-28_节点结果作用域与删除撤销`、`2026-11-28_未使用输出槽返回阻塞值`、`2026-11-28_默认缓存身份与Windows发布重试`、`2026-11-28_公共节点树与处理Bundle边界`
- Siril 业务节点：`2026-11-28_坏像素修复单节点`、`2026-11-28_校准图像单张与批量合并节点`、`2026-11-28_CFA平场通道均衡单张节点`、`2026-11-28_X-Trans伪影修复单张节点`、`2026-11-28_配准参考帧三策略`、`2026-11-28_配准部分成功发布成功帧`、`2026-11-28_Drizzle序列与逐帧权重保留`、`2026-11-28_叠加显式归一化参数传递`、`2026-11-28_剔除图零阈值拒绝`、`2026-11-28_叠加在临时副本上执行`、`2026-11-28_裁剪选区编辑与原图坐标`、`2026-11-28_单成员文件夹按序列命令裁剪`、`2026-11-28_移除通用命令节点`、`2026-11-28_业务节点显式注册与离线翻译`、`2026-11-28_六阶段十六分组分类与排序`、`2026-11-28_文件与序列分类及十四节点移除`、`2026-11-28_五阶段十五分组（被十六组取代）`、`2026-11-28_导出坏像素图节点（已放弃）`、`2026-11-28_拆分坏像素修正节点（已放弃）`、`2026-11-28_校准与坏像素十三节点（已放弃）`、`2026-11-28_坏像素图选择入口（已放弃）`、`2026-11-28_固定结果路径（被版本目录取代）`、`2026-11-28_单张图像翻转节点`、`2026-11-28_旋转参数与项目初值`、`2026-11-28_Siril结果预览自动拉伸与线性切换`、`2026-11-28_运行失败保留上次预览状态`、`2026-11-28_工作流恢复时恢复有效结果预览`
- 流程与审计：`2026-11-28_节点方案先确认再实施`、`2026-11-28_逐项核对CLI后再适配节点`、`2026-11-28_真实宿主视觉与观测数据验收`、`2026-11-28_真实X-Trans数据修复效果`、`2026-11-28_真实Drizzle到叠加链路稳定`、`2026-11-28_宿主验收脚本随节点集合更新`、`2026-11-28_命令审计状态不作为发布依据`、`2026-11-28_单张与序列命令配对候选核销`、`2026-11-28_CLI帮助快照缺失与重建`、`2026-11-28_校准坏像素图选项取舍`、`2026-11-28_校准批量专用选项取舍`
- GOAL 规格（已实现但未验证，47 个）：`2026-11-28_背景提取拟合与减去`、`2026-11-28_去除绿色偏色`、`2026-11-28_颜色饱和度调整`、`2026-11-28_RGB与LRGB合成`、`2026-11-28_窄带Hα与OIII信号提取`、`2026-11-28_传感器条带去除`、`2026-11-28_图像重采样`、`2026-11-28_StarNet星点分离`、`2026-11-28_Asinh拉伸`、`2026-11-28_中间调MTF拉伸`、`2026-11-28_CFA绿色信号提取`、`2026-11-28_彩色通道分解`、`2026-11-28_CFA四路拆分`、`2026-11-28_CFA四路重组`、`2026-11-28_图像反相`、`2026-11-28_高斯模糊`、`2026-11-28_非锐化掩模`、`2026-11-28_线性匹配`、`2026-11-28_NL-Bayes降噪`、`2026-11-28_中值滤波`、`2026-11-28_浮点值域限制`、`2026-11-28_傅里叶正变换`、`2026-11-28_傅里叶逆变换`、`2026-11-28_图像算术`、`2026-11-28_数值偏移与缩放`、`2026-11-28_矩形区域填充`、`2026-11-28_像素阈值截断`、`2026-11-28_合成规则星点图`、`2026-11-28_过曝星点修复`、`2026-11-28_ICC色彩配置管理`、`2026-11-28_颜色矩阵应用`、`2026-11-28_RL反卷积`、`2026-11-28_PSF估计与保存`、`2026-11-28_SplitBregman反卷积`、`2026-11-28_Wiener反卷积`、`2026-11-28_小波分解与重建`、`2026-11-28_小波层提取`、`2026-11-28_星空解析`、`2026-11-28_PCC测光校色`、`2026-11-28_SPCC分光校色`、`2026-11-28_星点PSF测量`、`2026-11-28_变星光变曲线`、`2026-11-28_比较星清单内部生成`、`2026-11-28_导出图像格式`、`2026-11-28_保边滤波`、`2026-11-28_去除星点紫边`、`2026-11-28_CLAHE局部对比度`、`2026-11-28_线性黑点拉伸`、`2026-11-28_手动GHS拉伸`、`2026-11-28_修正Asinh拉伸`、`2026-11-28_自动GHS拉伸`、`2026-11-28_WCS解管理`、`2026-11-28_径向梯度增强`、`2026-11-28_图像重心测量`、`2026-11-28_图像熵测量`、`2026-11-28_FITS行序规范化内部处理`、`2026-11-28_背景水平与噪声测量`

> 统计口径：§1 表格中 `建议目录名` 以 `2026-11-28_` 开头的行共 **110 行、110 个唯一目录名**，与上列清单逐一对齐；其中 6 个为 `abandoned`（进 `archive/abandoned/{feature,refactor}/`），其余进活动 `.agents/features/`。另有 **17 行**标为 `已有:<现有目录>`，不新建目录。

### 1.4 建议状态分布

| 状态 | 条数 | 说明 |
| --- | ---: | --- |
| completed | 4 | `SC-L10-28`、`SC-L10-30`、`SC-L10-32`、`SC-L10-52`：预期只含声明/集合的可观察结果，本轮实跑测试通过 |
| active-未验证 | 98 | 已实现或内部实现，缺真实 Siril / 宿主 / 前端证据；含 GOAL 已实现规格 47 项与内部实现 2 项 |
| active-需用户界面验收 | 5 | `SC-L10-01`、`SC-L10-02`、`SC-L10-06`、`SC-L10-13`、`SC-L10-53` |
| active-待决定候选 | 14 | 9 项 GOAL 未实现/部分（S27、S29、S30、S35、S36、S49、S50、S59、S62）+ `SC-L10-57`、`SC-L10-58`、`SC-L10-59`、`SC-L10-60`、`SC-L10-61` |
| active-未实现 | 0 | 除候选外无「已确认目标但未实现」的场景 |
| active-失败 | 0 | 归档记录的历史失败项本轮均未复现失败（§5-C6） |
| abandoned | 6 | `SC-L10-31`、`SC-L10-33`、`SC-L10-34`、`SC-L10-35`、`SC-L10-36`、`SC-L10-37` |
| paused | 0 | 本 lane 无「用户明确暂缓且非候选」的场景；7 项候选按 2026-12-06 决定记为待决定候选 |

合计 **127** 行 = 4 + 98 + 5 + 14 + 6；其中 17 行映射到现有活动 Feature（不新建目录），110 行需新建目录。

### 1.5 与现有活动 Feature 的对应（不新建重复目录）

| 现有 Feature | 本 lane 对应场景 | 应补进的节 |
| --- | --- | --- |
| `2026-12-06_Siril候选能力` | 9 项候选（S27/S29/S30/S35/S36/S49/S50/S59/S62）+ AutoStretch 初值（`SC-L10-50`） | 台账已有 26 行；**S35 缺行**（`histo` 无节点无消费者），补进「方案与决策」的 26 项台账与 7 项候选表；`SC-L10-59`（CLI 帮助快照缺失）补进「未覆盖与风险」；候选决定仍待 Q1–Q7 |
| `2026-12-06_预览倍率与快速预览` | `SC-L10-05`（失败保留与淡入替换）、`SC-L10-41`（预览可见即自动候选）、`SC-L10-42`（两处重置共用默认值） | 验收场景：在「只显示最新结果」后补失败保留；在「节点内分别触发」后补自动候选；在「随工作流保存」后补重置来源 |
| `2026-12-06_节点双语与命令面` | `SC-L10-38`（参数提示含场景/影响/依赖）、`SC-L10-46`（业务节点双语）、`SC-L10-47`（动态端口键） | 验收场景：本 lane 的三条都要落到「双语资源一致」与「参数取舍」两节，不新建目录 |
| `2026-12-06_素材导入与设备表单` | `SC-L10-07`（只输出绝对路径）、`SC-L10-08`（子帧组复制导入整组一目录） | 验收场景：补进「单文件统一入口」「子帧组组目录导入」 |
| `2026-12-06_节点接口单轨迁移` | 无直接对应（本 lane 的端口/声明迁移已由该 Feature 的「契约与兼容」覆盖） | 无需新增 |
| `2026-12-06_错误码与契约一致性` | 无直接对应；`CACHE_IDENTITY_MISMATCH`、`PREVIEW_FAILED` 已在该 Feature 的错误对象契约内 | 无需新增 |

### 1.6 无法归属残留

1. `PRD.md:26-46`（来自已删除的 `2026-11-28-01`）与 `PRD.md:50-61`、`DEV.md:40-98`、`DEV.md:103-115`、`TEST.md:76-100`、`TEST.md:105-117`（来自已删除的 `2026-11-28-03`）是**唯一副本**（原目录已删，见 `log.md:115` 墓碑）。R4/R5（文档体系治理）归 `archive/completed/refactor/2026-11-25_文档体系重组`；R6（素材节点精简）已由本 lane `SC-L10-06` 承接。合并段本身无独立场景，只能随本 lane 处置台账保留或整段迁入上述两个目标，**不得整文件删除**。
2. `GOAL.md:110-133`（未独立成规格的 164 条命令复核）与方法学 `GOAL.md:5-13`：属长期工程规则，现行唯一载体是 `node-develop/references/development-workflow.md` 与 `node-plan.md`，但「审计状态≠发布依据」（`SC-L10-57`）未被承接，无用户决定。
3. `SIRIL-NODE-INVENTORY.md` 的 29 行配对候选（见 §5-C1）**未逐对核销**，无法在本轮归属为「已覆盖」或「可删」。
4. 归档引用的外部证据全部缺失，无法归属附件：`.artifact/siril-1.4.5-command-help.txt`、`.artifact/sfn-a20b24/results.xml`、`.artifact/sfs-ffab8c/results.xml`、`.artifact/fix-siril-337693/`、`.artifact/test-close-b43a8d/`、`reference/Siril/Siril-1.4.5-CLI-help.md`（详见 §3）。
5. `DEV.md:244-251`（R36）与 `TEST.md:270-290`（R36）内部顺序错乱（R37 出现在 R36 之前），来源行号不可作为稳定锚点，只能按需求编号引用。

---

## 2. 逐源文件处置

| 源文件 | 行数 | 通读 | 承载场景 | 处置 | 依据 |
| --- | ---: | --- | --- | --- | --- |
| `PRD.md` | 178 | 是（逐行） | R1–R37 → `SC-L10-01`…`SC-L10-50`（含 4 个 abandoned、2 个「已有」） | 场景迁入上表目标；原文保留作历史需求（R1–R3 是现行行为的需求侧原文） | `docs/` 对本文已 0 入链（§6 实测）；`PRD.md:26-46` 是已删 `11-28-01` 唯一副本 |
| `DEV.md` | 251 | 是（逐行） | 实施方案/修改记录 → §5 冲突与 §2 影响文件依据；`cli-to-node`→`node-develop` 更名过程 `:163-169` | 场景化后原文可退出；更名与「先交方案再实施」已由 `node-develop/SKILL.md` 承接（`SC-L10-48`） | `node-develop/` 存在且含该流程；`2026-11-29-01/DEV.md:47` 引其 R37 节 |
| `TEST.md` | 290 | 是（逐行） | 失败与待复测记录 → `SC-L10-15`、`SC-L10-23`、`SC-L10-51`、`SC-L10-53`…`SC-L10-56` | 历史通过/失败计数保留为历史；其中「包边界失败」与「归一化未传」当前已修复（§5-C6） | `siril.md` 未引用；`11-29-01/TEST.md:36` 引其 R37 节 |
| `GOAL.md` | 2,430 | 是（含 718 行草图逐块） | S01–S66 → `SC-L10-62`…`SC-L10-126`；`GOAL:5-13,110-133` 方法学 | 66 份规格逐条落到场景；未实现 9 项进候选 Feature；方法学留 Skill | 7 项候选唯一需求来源；本轮已读全 66 个草图 |
| `SIRIL-CLI-AUDIT.md` | 170 | 是（逐行） | 164 条命令分级 → `SC-L10-57` | 历史快照；判据「审计状态≠发布依据」未落 docs/Skill（待决定） | `command_table.py` 194 行元组已取代其覆盖口径；docs 0 入链 |
| `SIRIL-NODE-INVENTORY.md` | 264 | 是（逐行） | 160 节点行 / 29 行配对候选 → `SC-L10-58` | 主体失效（通用命令节点已移除）；配对列**未逐对核销**，暂随场景保留 | `commands.py:152-161` 的 `catalogue()` 只返回业务节点；§5-C1 |
| `SIRIL-CALIBRATION-PROPOSAL.md` | 36 | 是（逐行） | 校准合并 / 坏像素 / 平场 / X-Trans → `SC-L10-16`…`SC-L10-19`、`SC-L10-60`、`SC-L10-61` | 判据已进 `node-develop/references/`，结论已进 `docs/domains/siril.md:51-55`；文内「待确认」两项转候选（`SC-L10-60`、`SC-L10-61`） | 提案:3「待用户确认」；`-cc`/`-fix_xtrans` 无追认记录 |

**结论**：7 个文件均无附件，篇幅全部落在需求/验收/过程记录，无二进制证据。目录 **不能** 在本 lane 内删除：`11-29-01` 的 3 条 `#r37--节点双语适配` 互链尚未改写（`PRD.md:5`、`DEV.md:47`、`TEST.md:36`），且 §1.6 的合并段唯一副本与 §3 缺失证据未决。

---

## 3. 逐附件处置

本组 **无图片、无脚本、无 JSON/JUnit 附件**（`find` 实测 7 个 .md，0 二进制）。归档引用的外部证据文件全部缺失：

| 引用处 | 引用文件 | 类型 | 现状 | 去向 | 依据 |
| --- | --- | --- | --- | --- | --- |
| `GOAL.md:3` | `reference/Siril/Siril-1.4.5-CLI-help.md` | CLI 帮助全文 | **缺失**（`reference/` 下只有 `ComfyUI_frontend`；`git ls-files reference` 无该路径） | 记录缺失事实；重建需重新采集（`SC-L10-59`） | 本轮 `find`/`git ls-files` |
| `DEV.md:188-190`、`TEST.md:215` | `.artifact/siril-1.4.5-command-help.txt` | 164 次 help 采集 | **缺失**（`.artifact/` 现只有 4 个 mcp 规划文件） | 同上 | `ls .artifact` |
| `TEST.md:14` | `.artifact/sfn-a20b24/results.xml`、`.artifact/sfs-ffab8c/results.xml` | JUnit 回执 | **缺失** | 记录缺失；历史计数（158 通过 / 123 通过 2 跳过）仅作历史口径 | `ls .artifact` |
| `TEST.md:45-51` | `.artifact/fix-siril-337693/`、`.artifact/test-close-b43a8d/` | 隔离宿主目录 | **缺失** | 记录缺失；不声称迁移 | `ls .artifact` |
| `TEST.md:3` 四张复测表 | 四条「通过」记录本身 | 文本证据 | 存在（文本） | 随 `SC-L10-15/23/51/52` 保留文字 | 原文 |

---

## 4. 用户决定核对

| 决定 | 来源 | 现行代码/文档是否一致 |
| --- | --- | --- |
| AutoStretch 初值用 AstroPhoto 项目值并在运行时显式传入 | 2026-12-06 第二批第 3 项【用】 | **代码一致**（`nodes/autostretch.py:10-14`、`commands.py:101-104`）；**文档仍缺**「项目初值≠Siril 默认」一句（`docs/domains/siril.md:48` 只写默认值），即 `report-04-siril §4 C2` 未闭合 |
| 7 项未实现能力保留候选、标未实现 | 2026-12-06 第二批第 5 项【用】 | **一致**：`docs/domains/siril.md:23` 已列出 7 个命令并链到候选 Feature（C20 已闭合）；代码 0 命中（本轮 `grep` 复核：`findstar`/`seqfindstar`/`seqtilt`/`ffill` 0 命中，`profile` 命中均为 env/ICC，`pm` 仅 `session.py:22`，`stat`/`seqstat` 仅元数据） |
| 主帧与图像结果入库后类型固定，不得互转 | 2026-12-06【用】 | 与本 lane 无直接冲突（测量/导出场景仍在活动） |
| 「仅登记」导入已放弃 | 2026-12-06【用】 | 本 lane 的 `PRD R18` 外部引用子帧组 = 登记目录与成员，属**不同机制**（子帧组登记，不是主帧仅登记），不构成回归 |
| 坏像素图流程放弃（R15 替代 R11–R14） | `PRD.md:88-89`【用】 | **一致**：`bad_pixels.py` 单节点、无坏像素图输入；但校准节点仍暴露 `-cc=bpm`（`calibration.py:32`），取舍无追认（`SC-L10-60`） |
| 固定结果路径（R16）由版本目录（R19）取代 | `PRD.md:102-104`【用】 | **一致**：`docs/domains/siril.md:65` 记 `versions/<版本>`；`docs/product/requirements.md` 的待确认表述属 product lane |
| 15 组分类由 16 组取代 | `PRD R33` + `2026-11-29-01` R15【用】 | **一致**：`command_presentation.py` 16 组，`test_registration` 断言分类计数 |
| 节点方案先确认再实施 | `PRD R19`【用】 | **一致**：`node-develop/SKILL.md` + `references/node-plan.md:26-53` |

---

## 5. 冲突与未决

- **C1（数字冲突，本轮更正）**：`report-02-a9-siril-nodes.md:169,216` 与 `report-04-siril.md:179,188`、`report-04.md:113` 记 `SIRIL-NODE-INVENTORY.md` 有「83 对单张/seq 配对候选」。本轮逐行计数：**160 个节点行中有 29 行的「批量配对候选」列非空**，即 14 个显式成对 + `seqpsf` 单向 + 表头说明的 `calibrate`/`calibrate_single` 一对 → **实际 15 对 / 30 行**。83 无法复现，应视为历史误记并同步修正（本 lane 仅记录，不改他人报告）。
- **C2（文档缺口）**：AutoStretch 初值「项目值 vs Siril 默认/省略」未写入 `docs/domains/siril.md:48`，而 `nodes/rotate.py:54` 已有同类表述可参照（`report-04-siril §4 C2` 仍开）。
- **C3（文档缺口）**：`docs/domains/siril.md:14` 表头仍为「功能分组与节点数」，单元格无节点数（`report-04-siril §4 C7` 仍开）。
- **C4（文档缺口）**：`docs/domains/siril.md:24` 已修正为「单成员文件夹也按序列」，旧冲突（C13）已闭合；`SC-L10-27` 可用该句作验收依据。
- **C5（口径冲突）**：`docs/domains/node-list.md:3` 与 `docs/domains/siril.md` 记「201 条命令」，本轮解析 `extension/siril/command_table.py` 得 **194** 条元组行。可能是文档按含 `seq` 变体或历史版本计数。需 docs 负责人统一口径，本 lane 未改。
- **C6（历史失败项现状）**：`TEST.md` 的 4 项失败中——① `io.ExecutionBlocker` 缺失 → 现由 `extension/siril/node.py:5` 从 `comfy_execution.graph_utils` 导入，**已不再依赖 `io`**；② 归一化参数未传 → `stacking.py:92-97` 已按状态传 `-fastnorm`/`-rgb_equal`；③ 包边界失败 → 本轮 `pytest tests/packaging/test_contents.py` **9 passed**；④ `CACHE_IDENTITY_MISMATCH` → 默认缓存身份在 `cache.py:63,254,288` 实现且有 `test_storage_notices_recovery.py`（本轮 **22 passed**）。四项均无「当前仍失败」证据，但**均未在真实 Siril/宿主重跑**（`SC-L10-15/23/51/52`）。
- **C7（死配置/双轨）**：`extension/siril/session.py` 仍保留 `make_step`/`execute_session` 与 `LOADS_IMAGE`、`SINGLE_FILE_COMMANDS`、`IN_PLACE` 白名单（含 `pm`、`livestack`、`mirrorx_single`），生产侧只经 `bundle.py:18` 调用 `recover_sessions`，`make_step`/`execute_session` 仅被 `tests/backend/test_siril.py` 使用；`commands.py:137-152` 的 `FILE_INPUTS` 仍列 `cosme`、`cosme_cfa`、`seqcosme`、`livestack`、`start_ls`、`pyscript`、`load_seq`、`jsonmetadata` 等无节点命令。这是 S50「pm 仍在白名单」的唯一痕迹，也是「命令面」与「节点面」并存的残留，需一次单轨收尾决定（另属 `节点接口单轨迁移` 的边界，本 lane 只登记）。
- **C8（证据缺失）**：`reference/Siril/Siril-1.4.5-CLI-help.md` 与全部 `.artifact/` 证据不存在（§3），意味着「164 条命令实测」「158 通过 / 76 通过」等历史计数**不可复现**，只能作历史口径。
- **C9（规格与实现偏离）**：`GOAL S05` 要求 Hα 与 Hα+OIII 合为一个四槽节点，现行拆为两个节点（§1.2）。需在 `docs/domains/node-list.md` 或候选 Feature 记一句「按命令归并决定拆分」，否则后续读者会认为漏实现。
- **C10（待用户决定）**：`SIRIL-CALIBRATION-PROPOSAL.md:10` 的 `-cc`/`-fix_xtrans` 取舍与 `-all`/`-fitseq` 是否暴露（`SC-L10-60`、`SC-L10-61`）无追认记录；当前实现已选一种（暴露 `-cc`、不暴露 `-all`/`-seq`），需用户追认或改回。

---

## 6. 本次实际运行的命令与测试

| 命令 | 结果 | 覆盖断言 |
| --- | --- | --- |
| `git log --oneline -1` / `git status --porcelain` | `d9807ba`；76 条 dirty | 基线，未做任何写操作 |
| `wc -l` 7 个源文件 | 251+2430+178+36+170+264+290 = **3,619** | 与作业说明一致 |
| `awk` 提取 66 个 `text` 围栏块 | **718 行草图全读**（66 块，行 177–2429） | 补齐上一轮未读项 |
| `pytest tests/backend/test_siril_crop.py test_siril_arithmetic.py test_siril_background_statistics.py test_siril_entropy.py -q` | **9 passed, 2 skipped** | 裁剪、算术、背景统计、熵 |
| `pytest` 13 个拉伸/滤波类 `test_siril_*.py` | **28 passed, 6 skipped** | asinh/midtones/ght/modasinh/auto_ghs/linear_stretch/linear_match/denoise/median/pixel_limits/pixel_thresholds/region_fill/fourier |
| `pytest` 14 个通道/增强类 `test_siril_*.py` | **31 passed, 2 skipped** | ccm/clahe/color_split/epf/gaussian_blur/invert/purple/replace_nonpositive/rgradient/unsharp/wavelet*/synthstar/unclip |
| `pytest` 13 个复原/分析类 `test_siril_*.py` | **49 passed, 10 skipped** | RL/PSF/split_bregman/wiener/platesolving/pcc/spcc/star_psf/light_curve/image_export/wcs_edit/cog/star_separation |
| `pytest tests/backend/test_siril.py test_siril_errors.py test_siril_pixel_failure.py test_siril_preview_references.py test_siril_frame_identity.py test_siril_bad_pixels_contract.py -q` | **104 passed, 24 skipped** | 主链路、错误码、预览引用、帧身份、坏像素契约 |
| `pytest` 7 个批量/会话类 `test_siril_*.py` | **25 passed, 10 skipped** | banding/green_reduction/resampling/mixed_batch/session_cleanup/process_tree/memory_preview |
| `pytest tests/nodes/test_registration.py tests/nodes/test_sources.py tests/backend/test_node_results.py tests/backend/test_aggregation.py -q` | **24 passed** | 66 节点/16 组分类、端口名、双语完整性、来源节点、结果作用域、汇集 |
| `pytest tests/backend/test_storage_notices_recovery.py -q` | **22 passed** | 默认缓存身份、`CACHE_IDENTITY_MISMATCH`、恢复重试 |
| `pytest tests/packaging/test_contents.py -q` | **9 passed** | 含 `test_public_sources_stay_independent_of_the_processing_bundle` |
| `pytest tests/backend/test_siril_crop.py -rs` | 1 skip 原因：`Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable` | 跳过原因归因 |

**Siril 域测试合计：246 passed / 54 skipped（58 个 `test_siril*.py` 全跑，无一文件遗漏）。** 跳过均为「未配置真实 Siril CLI」的条件跳过，因此**任何需要真实 Siril 的断言本轮都未执行**，与 §1 的 `active-未验证` 判定一致。

未运行及原因：`pnpm` 前端测试与构建、`frontend/tests/host/*.mjs` 宿主脚本、真实宿主 8188、`ruff`、`scripts/check_node.py`、`scripts/siril_locales.py --check`——均由本轮 lane 规则禁止或不在授权范围；因此 `SC-L10-01/02/06/13/41/42/44/45/53/56` 无法取得界面证据。

---

## 7. 未覆盖与风险

1. **真实 Siril 全链路未验证**：54 个跳过用例覆盖 Fourier、真实配准、真实叠加、真实裁剪像素、真实降噪等，`active-未验证` 的 87 条场景都缺这一层证据；不得据此宣称任何 Siril 节点「已完成」。
2. **真实宿主与用户界面未验收**：本 lane 禁止启动 8188，`active-需用户界面验收` 的 5 条只能由用户预览确认；`PRD R1` 的「节点主体精简」在归档时就只做过模拟宿主测试（`TEST.md:119-121`）。
3. **前端证据缺位**：`SC-L10-05/11/12/13/41/42/44/45/47` 的实现证据只到源码级，组件测试（`ScientificNodes.test.ts`、`SourceSync.test.ts`、`SingleImagePreview` 相关）本轮未运行。
4. **缺失证据不可恢复**：`reference/Siril/Siril-1.4.5-CLI-help.md` 与 `.artifact/**` 全部丢失（§3），164 条命令的 `help` 实测与 JUnit 计数无法复现；若要重建只能重新采集本机 1.4.5 帮助。
5. **83 对误记已产生扩散**：`report-02-a9`、`report-04-siril`、`report-04.md` 三处沿用，需主 Agent 在 report-05 汇总时统一更正为 29 行 / 15 对，避免后续 lane 继续引用。
6. **`GOAL.md` 的 58 份规格「待确认取舍」从未被逐条确认**：本 lane 按「实现即验证」的分工把它们判为已实现/未实现，但参数面是否与 GOAL 规格逐项一致**未核对**（例如 S19 只实现了 NL-Bayes 等四种模式、S43 未实现畸变文件输出、S51 只到节点缓存）。属「已实现但规格语义待核」风险，后续若有人按 GOAL 验收会与现状冲突。
7. **命令表数量口径不一致（194 vs 201）** 未解决，会影响 `docs/domains/node-list.md:3` 与 `siril.md` 的可信度。
8. **`session.py` 双轨未收口**：`make_step`/`execute_session` 及白名单仍在，未来误接线会重新暴露通用命令执行面（C7）。
9. **目录退出条件未满足**：本 lane 目录不能删——3 条 `11-29-01` 互链、`PRD/DEV/TEST` 的合并段唯一副本、`GOAL` 的 9 项未实现候选需求原文、`CALIBRATION-PROPOSAL` 的两项待决定。删除须在本 lane 场景落盘并改链之后。

```acceptance-report
{
  "criteriaSatisfied": [
    {
      "id": "criterion-1",
      "status": "satisfied",
      "evidence": "report-05-L10 已写入指定路径：128 行场景登记（含 26 项逐项三轴核销、58 份 GOAL 规格核销、状态分布、78 个建议目录名、与 5 个现有活动 Feature 的对应、5 类无法归属残留）；实测 246 passed / 54 skipped（58 个 test_siril*.py 全跑）+ 24 passed（节点/结果域）+ 22 passed（缓存）+ 9 passed（包边界）；更正历史误记「83 对」为 29 行/15 对；发现 6 处缺失证据与 3 处文档缺口。",
      "manualNotes": "未运行 pnpm/真实宿主/真实 Siril/脚本类检查，相关场景一律标 active-未验证 或 active-需用户界面验收，未虚构验收。"
    }
  ],
  "changedFiles": [
    "C:/Users/Administrator/.pi/agent/sessions/--C--Users-Administrator-Desktop-WorkSpace-ComfyUI-0.46.0-custom_nodes-ComfyUI_AstroPhoto--/subagent-artifacts/outputs/a717985b-d4e5-4bc2-b1a7-c50696270646/task-2.md"
  ],
  "testsAddedOrUpdated": [],
  "commandsRun": [
    {
      "command": "pytest 58 x tests/backend/test_siril*.py (6 batches)",
      "result": "passed",
      "summary": "246 passed, 54 skipped（跳过=未配置 ASTROPHOTO_SIRIL_TEST_CLI）"
    },
    {
      "command": "pytest tests/nodes/test_registration.py tests/nodes/test_sources.py tests/backend/test_node_results.py tests/backend/test_aggregation.py",
      "result": "passed",
      "summary": "24 passed"
    },
    {
      "command": "pytest tests/backend/test_storage_notices_recovery.py",
      "result": "passed",
      "summary": "22 passed（含 CACHE_IDENTITY_MISMATCH 两处）"
    },
    {
      "command": "pytest tests/packaging/test_contents.py",
      "result": "passed",
      "summary": "9 passed（包边界历史失败已不复现）"
    }
  ],
  "validationOutput": [
    "9 passed, 2 skipped / 28 passed, 6 skipped / 31 passed, 2 skipped / 49 passed, 10 skipped / 104 passed, 24 skipped / 25 passed, 10 skipped",
    "tests/nodes/test_registration.py:186-190 断言 shadowsclip 宿主范围为浮点全区间且后端接受 -10000",
    "grep 复核：findstar/seqfindstar/seqtilt/ffill 0 命中；pm 仅 session.py:22；stat/seqstat 仅命令表元数据"
  ],
  "residualRisks": [
    "真实 Siril / 真实宿主 / 前端未验证：87 条 active-未验证 + 5 条 active-需用户界面验收 只能由后续真实环境补齐",
    "reference/Siril/Siril-1.4.5-CLI-help.md 与全部 .artifact/** 证据缺失，164 条 help 实测与历史计数不可复现",
    "历史「83 对配对候选」经逐行计数应为 29 行 / 15 对，已在报告更正，但 report-02-a9 / report-04-siril / report-04.md 原文未改",
    "命令表口径 194（本轮解析）vs 201（docs）未统一",
    "session.py 的 make_step/execute_session 与 LOADS_IMAGE 白名单仍在（无生产调用方），双轨未收口",
    "本 lane 目录不满足删除条件：3 条 11-29-01 互链、11-28-01/03 合并段唯一副本、9 项未实现候选的需求原文"
  ],
  "noStagedFiles": true,
  "diffSummary": "仅新增报告文件 task-2.md（报告正文），未改动仓库任何文件",
  "reviewFindings": [
    "blocker: .agents/features/archive/2026-11-28-02-autostretch-node/ 不能在改链前删除——archive/2026-11-29-01-node-localization-follow-up/{PRD.md:5,DEV.md:47,TEST.md:36} 三处 #r37--节点双语适配 锚仍指向本目录",
    "blocker: reference/Siril/Siril-1.4.5-CLI-help.md 与 .artifact/** 全部缺失，GOAL/DEV/TEST 的唯一外部证据无法复核",
    "major: 历史「83 对单张/seq 配对候选」不成立，实测 29 行 / 15 对（SIRIL-NODE-INVENTORY.md）",
    "major: docs/domains/siril.md:48 仍缺「AutoStretch 初值是项目值、不存在省略路径」一句（C2 未闭合）",
    "major: docs/domains/siril.md:14 表头「功能分组与节点数」仍无节点数（C7 未闭合）",
    "minor: GOAL S05 的四槽合并规格与现行两个提取节点不一致，无文档说明",
    "minor: SIRIL-CALIBRATION-PROPOSAL.md:10 的 -cc/-fix_xtrans 与 -all/-fitseq 取舍无用户追认记录"
  ],
  "manualNotes": "回复要点：场景总数 127 行登记；26 项核销=18 已实现+1 部分(S29)+7 未实现；状态分布 completed 4 / active-未验证 98 / active-需用户界面验收 5 / active-待决定候选 14 / abandoned 6 / 未实现 0 / 失败 0 / paused 0；建议新建目录 110 个、已有映射 17 行；与 2026-12-06_Siril候选能力 的对应为 9 项候选+S35 缺行+CLI 快照缺失，另 3 个 Feature（预览倍率、节点双语、素材导入）各补 2–3 条场景；无法归属残留 5 类（合并段唯一副本、GOAL 方法学判据、29 行配对列、6 处缺失附件、DEV/TEST 行号错乱）。"
}
```

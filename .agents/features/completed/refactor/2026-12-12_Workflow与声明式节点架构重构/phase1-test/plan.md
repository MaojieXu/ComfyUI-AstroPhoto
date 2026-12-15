# Phase1 Test · Phase 1 至 Step 2.3 第一次测试闭环

[开发总览](../plan.md) · [上一步 · 七个 Core 节点](../phase2/step-2.3.md) · [验收矩阵](../closure/test-matrix.md) · [放行后 · Step 2.4](../phase2/step-2.4.md)

**状态：自动化回归和独立复核通过，用户反馈人工验收基本通过并授权提交。** 初跑、修复及最新结果见[报告](report.md)、[旧断言迁移](migration.md)和[场景映射](test-matrix.md)。历史 Live 开关场景按 U07 最新决定改为当前节点自动预览。

## 八步执行清单

以下按交付顺序执行。后文六节分别给出失败清单、逐项业务断言、全量命令、审查、实机验收和放行条件。测试按业务落到现有目录。测试名和文件拆分可随职责调整。

| 测试步骤 | 执行内容 | 必须留下的证据 |
| --- | --- | --- |
| Test 01 · 1.1 | 全量基线与旧用例审计。依次判定保留、改调用、改业务断言、旧能力退出、替身缺失、产品缺陷或缺测 | migration.md 记录每条失败和旧断言的新位置。退出项写明消费者与依据 |
| Test 02 · 1.2 | 在 nodes 与 packaging 核对重复 ID、错误绑定、默认来源、组件三态、无可预览端口、批量派生及 Bundle 隔离 | 改一个默认值核对 V3、组件及描述。只删一项译文检查局部回退。登记时环境和算法均零调用 |
| Test 03 · 1.3 | backend 正式执行、批处理与结果生命周期，host 原生调度 | 环境覆盖失败不得回退，两个实例参数独立。测试单图 5X、序列 4X、空目录和 97/100，核对输出文件及末位读者释放 |
| Test 04 · 2.1 | 按需计算、全局倍率、线性 FITS、比较、资源与并发 | 见下方三个状态序列。检查调用次数、数据内容、物理版本、峰值预算及取消后的最终清理 |
| Test 05 · 2.2 | Chromium 组件测试、graphInputs 快照、后端声明式路由 | 走 declared 入口。检查参数双向同步、展示与计算分离、控件写回、抢占和迟到响应 |
| Test 06 · 2.3 | 七个 Core 分别测试再联调。覆盖 Aggregate、Extract 单选多选、真实目录边和两种入库 | 核对 17 → 12 → 1、读入成员与发布目录。单图与目录分别预览十次、正式执行一次，按原号核对任务和副本 |
| Test 07 | 受影响用例、全量、静态检查、CPU 执行器，之后独立审查 | test-matrix.md 按 Step、场景映射到测试名。review.md 单列发现、决定及复核。修复后重跑受影响项及全量 |
| Test 08 | 8188 隔离宿主与用户确认 | report.md 汇总各层结果、未验项和放行结论。原始日志、JUnit 置于 .artifact/phase1-test/ |

### 共用样本与观测方式

使用 pytest 临时目录、NumPy 和 Astropy 按需生成 FITS。保留源文件字节，在结束前比对，测试间不共享可变存储。不读取用户素材。通用样本按复用需要放 tests/support，前端沿用 Chromium 与现有宿主替身。

| 数据 | 用途 |
| --- | --- |
| 8 × 8 浮点恒值 10，RGB 分别 1、2、3 | 分支计算，通道顺序。另用非对称行检查方向 |
| Light_0001.fit 到 Light_0100.fit | 各帧像素等于序号。核对筛选、批量、首层与入库 |
| 坐标渐变、棋盘格 | 看出矩形偏移、点集误写、Threshold 白点丢失 |
| 空目录、空文件、损坏帧、相差一行或一列 | 区分缺失、坏帧、部分成功、整批尺寸拒绝 |
| 同名不同源、子目录、原件及其筛选副本 | 交付路径去重、后缀、首层范围及不同接线顺序 |

### Test 04 的三条状态序列

1. **计算次数。** 以 A、B、Add 为序。挂载增量 (0,0,0)，首次取图 (1,1,1)，重复取图及单独改参均为零。A 改为 4 后取图 (1,0,1)，B 改为 1 后取图 (0,1,1)。显示切换全部为零。6000 × 4000 在 bin2 下两级均为 3000 × 2000，正式仍为全尺寸。
2. **胜者。** v1 同时为 current 和 best，v2 胜出后回收失去引用的 v1。v3 落败，通过 restore_best 取得 v2 的参数，应用并取图后 finish，检查只剩胜者。未恢复时拒绝结束。检查 compare 的前后图顺序、原有读者及输入方向限制。
3. **资源。** 用事件控制新旧请求完成次序，不靠睡眠制造竞态。内存或磁盘预算单独调低，保护正在读取及唯一胜者。两个视图共享一次计算，取消一个不影响另一个。最后一个取消后确认线程退出再释放租约，关闭画布不误删其他画布结果。

### Test 05 的交互顺序

- 通过当前组件声明验证滑块、数字输入、选项、来源及帧选择。节点系数 2 → 3，大图改为 4，关闭重开后仍为 4。只保存一份值，第二个节点保持原值。
- 挂载不取图，首次展开一次，大图不重复首次取图。切换 Live A → B，切到后台不刷新，返回有效图不重算、过期图只补最新一次。分别先关闭节点或大图，最后关闭清除防抖。再展开默认关闭。
- 用同一选区验证 Crop 与区域均值实参。框选、拖动、取消、清空、右下角一像素、点选不移动。预览面积向外取整，正式坐标保持不变。检查单图、并排和滑动模式及跨通道限制。
- 前端从 FolderSource.source 和 folder_path 输出连线构造 graph，后端按相同形状解析。只列候选时不执行算法。解码响应图片并核对帧、尺寸、方向、错误和部分失败。

### Test 08 用户验收编号

U01 分组、U02 两类来源、U03 百选十七、U04 串联预览、U05 大图同步、U06 拉伸和布局、U07 Live 与标签、U08 框选取样、U09 RGB 与通道、U10 正式结果、U11 两类入库、U12 保存重开、U13 双语主题及窄宽度。逐项分别记录已确认、失败或待验。

## 目的与边界

Phase 1 有长期用例。Step 2.1–2.3 改变了注册、预览、执行和入库契约，三个实现提交未同步修改自动化测试。需要把隔离演示和审查修复转成可重复运行的用例，区分旧断言、测试环境缺口和产品缺陷。

```text
Phase 1（1.1–1.3）→ Phase 2（2.1–2.3）
    ↓
Phase1 Test
    核对基线与旧断言 → 补齐用例 → 修复并复测 → 全量回归
    → 独立审查与复核 → 真实宿主和用户验收 → 记录并本地提交
    ↓ 通过后
Step 2.4 → Step 2.5 → 第二次测试闭环 → Phase 3 → Phase 4 → 最终 Closure
```

- 只验证已交付的 Core 和隔离 Python 节点。测试环境显式注入 `src/astrophoto_software/test/bundle.py` 的 TestBundle、PreviewBundle，生产注册和发行包排除二者。测试节点提供输入、算法与观测点，验收断言放在可收集的测试或可独立运行的宿主脚本中。
- 保留现行开库顺序。真实界面先打开 AstroPhoto 侧栏并确认存储就绪。自动开库、面板卸载后的任务追踪与恢复属于 2.4。旁路与静音、搜索范围、换源时的候选刷新、单图格式限制、入库缺项提前提示及大图布局改动属于 2.5。
- 只用纯 AstroPhoto 主图。无需安装或配置 Siril。全量回归保留默认收集范围，单列外部环境跳过项。真实软件迁移、MCP 画布编辑与模型收图按各自阶段验收。
- 保留已确认的范围。2.1 的目录新增帧在途检查和测试节点 WCS 调整暂缓。连续裁剪的缩略图存在取整偏差，精确比较用 1/1。无需引入几何映射系统。

## 1. 建立基线，迁移旧断言

执行前记录完整 HEAD、工作树差异及运行环境。对照 [1.1 迁移底稿](../phase1/migration-map.md)、[验证底稿](../phase1/verification-map.md) 和[旧测试分类](../closure/audit-01-test-classification.md)，按当前消费者重新核对。保留历史快照，不把旧的节点数作为现行契约。

| 证据 | 实测 | 能证明的范围 |
| --- | --- | --- |
| [Phase 1 回归](../closure/phase1-review.md)，提交 `4593773a` | Python 收集 1,899，1,840 通过、59 跳过。前端 51 文件、424 通过 | 当时新增注册 4、批处理 10、执行 16 项。历史 JUnit 位于 `.artifact/phase1-verified.xml` |
| `580407d0` Python 定向复测 | 8 个文件，36 通过、8 失败，退出码 1 | 只覆盖下列命令选中的 44 项 |
| 同版 Chromium 定向复测 | 7 个文件，36 通过、3 失败，退出码 1 | 失败集中在 SourceSync。旧预览组件通过不能证明新入口已测 |
| 同版原生 CPU 执行器 | branch 5X、sequence 4X 通过，退出码 0 | 两条隔离图。未覆盖 8188 前台交互和入库 |

从仓库根目录用 PowerShell 复现本次抽查。记录每条命令的退出码与首个失败，继续检查被旧断言提前挡住的后续分支。

```powershell
uv run --frozen pytest -q -rs --tb=short -p no:cacheprovider tests/nodes/test_declarative_registration.py tests/backend/test_workflow_batch.py tests/backend/test_workflow_execution.py tests/nodes/test_registration.py tests/nodes/test_sources.py tests/integration/test_node_components.py tests/integration/test_status_api.py tests/packaging/test_node_inspector_contract.py
pnpm -C src/frontend exec vitest run tests/components/CommonNodePreview.test.ts tests/components/CoreFilePreview.test.ts tests/components/SourceSync.test.ts tests/components/NodeComponents.test.ts tests/components/InspectorLayout.test.ts tests/components/NodePreviewCancel.test.ts tests/components/PreviewRequest.test.ts
& "../../.venv/Scripts/python.exe" -B tests/host/declarative_execution.py --cpu --disable-auto-launch
```

### 11 条失败逐项承接

行号对应抽查基线。每行记录迁移后的测试名、失败原因、修复位置和复测结果。序号仅用于此次复测，不沿用产品审查和各步代码审查的 P 编号。

| 序号 | 失败位置 | 观测与处置目标 |
| --- | --- | --- |
| 01 | `tests/nodes/test_declarative_registration.py:61` | 单独注入 TestBundle 后实际 12，旧断言 10。核对 7 个 Core 与 5 个派生测试类型的 ID、唯一性及归属，不能只改总数 |
| 02 | `tests/nodes/test_registration.py:20` | FolderSource 输出缺英文提示。按 2.3 的双语要求核对所有有输出的 Core，补声明和翻译，保留中英文提示断言 |
| 03 | `tests/nodes/test_registration.py:41` | 旧集合只有 5 个 Core。补 ExtractFile、CollectFolder，独立列出期望 ID、分组与固定端口，核对无重复 |
| 04 | `tests/nodes/test_sources.py:36` | 替身缺 ComfyAPISync。核对 `tests/support/host_doubles.py` 和真实宿主接口，恢复素材 ID、集合与绝对路径断言 |
| 05 | `tests/nodes/test_sources.py:84` | Aggregate 仍用位置参数调用，后续沿用旧双输出。按类型 ID 定位节点，改走 V3 命名参数与动态组，分别验证单图和目录交付 |
| 06 | `tests/integration/test_node_components.py:233` | FOLDER_SOURCE 常量退出。用当前登记获取 FolderSource，验证选帧、复用、释放及新缓存预算 |
| 07 | `tests/integration/test_node_components.py:292` | EXTRACT_FILES 常量退出。按新版声明构图，验证选集及不同成员的预览缓存 |
| 08 | `tests/integration/test_status_api.py:64` | 旧 Widget 顶层 port 不存在。检查 declared、definition、来源和默认项，保留重复装配、开库前可查与面板开库断言 |
| 09 | `src/frontend/tests/components/SourceSync.test.ts:89` | 素材库集合路径读到 undefined。核实实际请求、响应替身及控件，确认选中集合可辨识，未发生多余文件枚举 |
| 10 | 同文件第 132 行 | 旧断言禁止出现全选文字，当前已有全选。改验选中值、全选、反选和清空的结果，搜索范围留到 2.5 |
| 11 | 同文件第 165 行 | 旧只读输入框未读到文件路径。核查当前展示与保存值，保留离线和素材已删除两种不同反馈 |

再检查 `tests/nodes/test_extract_failures.py`、`tests/backend/test_workflow_results.py`、`tests/packaging/test_contents.py` 以及所有命中旧符号、槽位和组件的用例。上述 11 条是已观察到的失败，不能据此推断全量失败数。

## 2. 补齐长期用例

先把每项行为映射到现有测试，再补遗漏。下列新文件名为建议，可按测试职责合并。所有样本用临时数据根生成，保留原图字节供读回比对。对照前后输出、调用次数和文件副作用，避免只断言请求成功。

### 1.1–1.3 · 声明、执行和正式发布

| 场景 | 测试落点与判据 |
| --- | --- |
| S1–S3、S10、S14 登记 | `tests/nodes/test_declarative_registration.py`、`test_registration.py`。核对原五个 Core 到七个类型的去向、登记时算法调用为零、重复 ID、错误字段绑定、批量派生、默认与覆盖环境、实例值独立。对照 V3、双语翻译、描述和组件。Feedback 可省略或读回 temperature / Float，不启动订阅 |
| S4、S12、S13 正式结果 | `tests/backend/test_workflow_execution.py`、`test_workflow_results.py`。已有绝对路径、标量和生成文件混合交付。首轮缺件不发布，下一轮取消、过期或失败时上一轮完整可读。所有端口同轮切换，最后一个读者释放才回收 |
| S7 批处理 | `tests/backend/test_workflow_batch.py`。有原生能力调用一次，缺能力且声明允许才逐帧。原生失败不自动改走逐帧。100 帧中 3 帧失败，stop 不发布，可可靠归因时 skip 交付 97 帧和独立失败清单。全败、取消、无法归因均阻断 |
| S3、S4 真实执行器 | 复用 `tests/host/declarative_execution.py`。同一 X 经 ×2 和 ×3 相加得 5X，目录含 X 和 3X 经 ×2 再求均值得 4X。逐像素核对 FITS、尺寸、原件、路径、终点回执。宿主脚本单独运行 |

### 2.1 · Preview 计算和缓存

建议在 `tests/backend/test_declarative_preview.py`、`tests/backend/test_preview_cache.py` 及 `tests/integration/test_node_components.py` 固化以下行为，覆盖 S4–S7、S11–S13 的公共部分。

1. 不请求不计算。X=10 的两条分支从 ×2、×3 调成 ×4、×3，再改为 ×4、×1，线性结果为 50 → 70 → 50。只重算失效依赖，倍率 1/2 只在源头缩小一次。下游读同一线性 FITS，切换三档拉伸不重跑算法。
2. 按 index=31 查看第 32 帧，再用 frame_id 跨四路输出切换。各端口共用一次计算版本，缺帧不借相邻帧，模拟发布失败不得混用新旧版本。只读输入不能修改 best。
3. 逐轮验证 current 与 best 共用、替换、落败恢复及无引用回收。换源或改选后不能晋升旧候选，迟到请求不能删除新 best。并发请求不同参数时，分别核对返回图与参数，过期请求允许明确取消，不能串图。同一计算两名读者只执行一次，取消一名保留另一名。最后取消后待计算线程退出，再核对租约、临时目录和预算释放。
4. 施加内存压力后复用磁盘版本。跨标签按 A、B、A 顺序访问可回收条目，核对淘汰顺序、共享计量和读者保护。覆盖磁盘不足、RGB 三通道预算、写入中断和关闭标签清理。
5. 对整组依赖分别测试坏帧 stop、skip 与全坏。两张图仅相差一列，普通乘法允许混合尺寸，声明 require_same_size=True 的整组 Crop 在预览和正式执行均拒绝。不能靠 skip 绕过尺寸检查。

### 2.2 · 声明式组件、Inspector 和 Live

前端用例置于 `src/frontend/tests/components/`。复核 `CommonNodePreview.test.ts`、`CoreFilePreview.test.ts`、`InspectorLayout.test.ts`、`NodeComponents.test.ts`，建议补 `DeclaredPreview.test.ts`、`DeclaredSelectors.test.ts`。后端路由在 `tests/integration/test_node_components.py` 验证。

- 从真实登记的组件配置进入 `mode="declared" → mountDeclared → DeclaredPreview → /astrophoto/v1/node-components/preview`。核对快照、帧和可解码 PNG。保留仍有消费者的旧接口测试，旧 FileNodePreview 与 fits-preview 通过不能代替新入口。
- S5 首次展开请求一次，Live 默认关闭。手动调参只标过期，刷新后展示新图。同画布切换唯一 Live，后台暂停、返回恢复，节点与大图按两种顺序关闭，最后一处关闭才停。迟到回包不覆盖新图。
- S6 省略、显式指定和空组件分别验证。节点与大图共享参数，保存只写一份，重开后值和连线一致。单图、并排、滑动与三档拉伸分别核对。切换单图清除旧帧，坏帧后仍可翻页，错误原因可见。
- S6 矩形半开区间在 1/2 下从 `[601,3001)` 向外取整到 `[300,1501)`，正式仍为 2400 列。点选不移动，拖动只提交一次，取消不回写。核对 Threshold 二值白点、Merge RGB 通道次序、单通道和 RGB 不能共用曲线时的展示限制。

### 2.3 · 七个 Core 节点

以 `tests/nodes/test_sources.py`、`test_extract_failures.py`、`tests/integration/test_node_components.py`、`src/frontend/tests/components/SourceSync.test.ts` 为起点。建议增加 `tests/integration/test_core_node_imports.py`，将入库任务与只读取图分开验证。

| 节点 | 操作与期望 |
| --- | --- |
| FileSource | 本地文件与素材 UUID 均交付实际绝对路径。换源、素材移动、删除和离线分别验证，原件不变 |
| FolderSource | 本地目录和库内集合都能浏览首层。连到 Batch Multiply 或 Average，快照保留 source 和 folder_path 边。看第 32 帧仍交付整个目录 |
| Aggregate | 两组动态槽按数字排序。检查重复路径、同名后缀、原件与选集副本、混合来源两种接线顺序。预览不复制原件，运行只交付首层，取消和空间不足保留上次结果 |
| ExtractFile | 准确文件名选中第 32 张，只返回已有 IMAGE_PATH。拒绝空选、越界、大小写别名和缺失。上游换目录后按当前同名文件解析 |
| ExtractFiles | 选择 17、12、1 张始终只交付 FOLDER_PATH。翻页不改选集，拒绝重复和失效成员。先浏览后运行，核对选集、实际副本与下游读取清单 |
| CollectResult | 单图或 Master 设置随来源更新。连续预览 10 次零提交，正式运行一次得到一个 operation_id，回查终态及一张可读的受管副本 |
| CollectFolder | 目录首层 17 张，连续预览 10 次零提交。有效设置运行一次只提交一个集合任务，核对 17 张。用含子目录样本区分节点首层与素材库递归导入 |

两种入库分别覆盖无效设置不入队、回执丢失不沿用旧号或重发、已知操作号回查、暂停后上游重新发布仍可按原号重试、终态释放旧缓存。素材库副本在缓存释放后仍能独立读取。

```text
样本 Light_0001.fit … Light_0100.fit，每张 8 × 8，像素恒为序号 i
FolderSource → ExtractFiles → Batch Multiply ×2 → Average → TestResult
                 前 17 张 → 18     前 12 张 → 13     仅第 32 张 → 64
FolderSource → ExtractFile（第 32 张）→ Multiply ×2 → TestResult → 64
```

同一实例连续改选。用真实连线生成快照，半尺寸预览读 4 × 4 线性 FITS，正式执行读 8 × 8 FITS。每轮同时检查像素、文件清单、目录是否有残留以及单图和目录的不同路径语义。

## 3. 修复与全量回归

1. 先复现，再判断契约。旧接口退出时迁移断言，替身缺失时对齐真实宿主，产品不符合已确认行为时先固化失败再修复。保留失败、取消、原件保护及资源回收断言。不得以恢复旧接口、放宽期望、跳过或删除失败用例换取通过。
2. 逐项核对 [Phase 1 审查](../closure/phase1-review.md)、[2.1 修复](../phase2/step-2.1.md#实施记录)、[2.2 审查](../phase2/review-2.2.md) 和 [2.3 修订](../phase2/step-2.3.md#实施记录)，给已修问题标出可重跑的回归入口。按原 Step 区分同号问题。明确延期和已接受限制单列。
3. 先重跑受影响的用例及隔离执行器，再在仓库根目录执行以下检查。保存完整输出、退出码、收集数、实际执行数、失败、错误、跳过和原因，核对新增测试名实际出现。独立宿主脚本和界面验收分开统计。

```powershell
uv run --frozen ruff check src tests scripts __init__.py
uv run --frozen python -m scripts.node_locales --check
uv run --frozen pytest -q -rs --junitxml=.artifact/phase1-test/results.xml
pnpm -C src/frontend typecheck
pnpm -C src/frontend lint
pnpm -C src/frontend test
pnpm -C src/frontend check:build
pnpm -C src/frontend check:design
pnpm -C src/frontend check:proxy
```

## 4. 独立代码审查与复核

全量通过后，由未参与实现的独立审查者只读核对 `9320b5ca` 以来本 Feature 已交付的实现、测试和本轮修复。核对测试是否真正走新版入口、断言是否覆盖失败时的副作用、是否有漏收集或误删旧覆盖。用户可见的交互和布局由主 Agent 复核。

按 P0、P1、P2 记录位置、触发条件、影响、频率、证据与建议。频率无证据时标为未知。用户决定修复或延期，修复后重跑相关测试并由独立审查者复核。最终代码重新通过全量检查。实机发现需要改动时回到相应环节。

## 5. 真实宿主和用户验收

核实 8188 对应当前代码、隔离数据根和最新前端产物。由主 Agent 准备入口及合成样本，用户操作真实界面并确认。保留 2.2 已确认的范围，复核之后修复及七节点联调影响的行为。

1. 打开侧栏确认就绪。核对七个 Core、隔离测试分组、真实连线和首次预览。切换中英文、深浅主题、288 px 两侧宽度、键盘及只读状态。
2. 运行分支和筛选样本。核对第 32 帧、17 → 12 → 1 的实际结果，打开大图调参，切换工作流和 Live，保存重开后复查参数、来源与动态连线。
3. 在隔离库分别验收两个入库终点，按操作号回查实际结果及文件数。记录真实界面、接口回执和文件读回三类证据。没有用户确认时保持界面待验收。

## 6. 交付与放行

执行时在本目录新增 `report.md`，在 [Feature 日志](../log.md) 回填摘要和报告入口。原始运行证据放入 `.artifact/phase1-test/`。每个子场景分别登记，不用整行通过代替缺失项。

| Step / S 编号 | 旧断言与处置 | 新用例路径和名称 | 输入、预期与实测 | 命令、环境、退出码及证据 | 状态与复核 |
| --- | --- | --- | --- | --- | --- |
| 待填 | 保留、迁移、补测或已退出及原因 | 待填 | 待测 | 待记录 | 未执行 |

- [x] 11 条定向失败、全量额外失败与审查发现已处理，测试入口和旧断言去向见场景表。实机确认独立记录。
- [x] Python、前端全量回归与必需检查通过。跳过项已归因，真实宿主状态用例已单跑。
- [x] [独立审查及修复复核](review.md)完成，两轮发现均已处理。
- [x] 隔离执行器、8188 状态检查和用户反馈分别留证。未逐项确认的界面细节保留原记录。
- [x] 记录结果，按用户授权本地提交，完整提交号见交接回复。不推送、不归档。

全部满足后才进入 Step 2.4。Step 2.5 完成后再按[第二次测试闭环](../phase2/plan.md#phase-12-测试闭环)验证新增行为，复跑本轮用例及全量检查，完成审查和实机确认后交接 Phase 3。

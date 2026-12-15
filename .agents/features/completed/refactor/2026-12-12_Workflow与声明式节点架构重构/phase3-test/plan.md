# Phase 3 Test · 在线构图与视觉调参闭环

**状态：自动化已实施，实机与用户签收待完成。** 从仓库根执行。覆盖 Step 3.0、3.0.1、3.0.2、3.1、3.2、3.3。验收目标是让 Agent 在用户指定的前台主图构图、读取科学图像、比较候选并恢复最佳参数，最后按用户意图分别保存和正式执行。每个结果都要能回到同一画布、参数、帧、任务或文件核实。

[阶段开发记录](../phase3/plan.md) · [T00–T14 与子用例](test-matrix.md) · [旧断言迁移](migration.md) · [实际结果](report.md) · [独立审查](review.md) · [Feature 日志](../log.md)

## 实施顺序

| 顺序 | 先准备什么 | 本步要交付的证据 | 进入下一步的条件 |
| --- | --- | --- | --- |
| [PT3.1 节点与组件](test-01-nodes.md) | 可重复生成的 FITS、隔离 test 软件包、pytest 收集和 CI | T00、T05 控件部分。15 个原型和 13 个 Batch 均有登记、真实像素和预览证据，空状态可恢复 | 28 个 ID 逐个对齐，软件测试能独立跑且全量不漏收 |
| [PT3.2 在线编辑](test-02-workflow.md) | 两张同名草稿、宿主替身、真实页面消息和 MCP 客户端 | T01–T06。整图、六种 Patch、按名写入、故障隔离、加载及副作用计数 | 从空图构建再读回，非法修改不留下半张图，后台目标无写入 |
| [PT3.3 预览与判断](test-03-preview.md) | 可编辑主图、实图缓存、可识别样本 | T07–T09。P01–08、I01–06、D01–08，图片、实参、版本、缓存引用相互对应 | 最后一轮落败后能恢复最佳值，输入不改 best，错误回执不重发 |
| [PT3.4 保存与执行](test-04-execution.md) | 临时工作流库、CPU 执行器、可控队列 | T10–T12。R01–09、C01–03，文件、运行、取消、产物与旧接口承接 | 磁盘内容、队列次数、真实 FITS 均可验证，独立 HTTP 与原生能力仍在 |
| [PT3.5 最终验收](acceptance.md) | 上述定向结果、全量检查、版本匹配的隔离宿主 | T13、T14、C03–04，复验 T00–T12 的实机部分。客户端、模型、用户分别留证 | 独立审查、修复复核、最终全量、缺口处置完成，才建议放行 |

先做每步的自动化，再把需要真实页面的断言集中到 PT3.5。单独的环境阻塞只暂停依赖该环境的用例。无关用例继续执行并记录。按业务结果划分，文件数、提交数不作为验收指标。

## 三个基线不要混用

| 用途 | 基线及使用方法 |
| --- | --- |
| 阶段审查 | `b49af411` 为 Step 2.5 后起点。按 `8844a377`、`87614e9c`、`2a62dbff` 及后续本阶段提交逐项审阅，排除 `6d936aaa` 的素材与设备改动。共享文件按提交及差异块核对 |
| 既有测试 | Step 3.3 修复前收集 2017，1958 通过、59 跳过，前端 63 文件 491 通过。审查修复后定向 204 通过，尚无该修复后阶段全量记录。旧数字仅供追踪，禁止相加或当作当前结果 |
| 本次实施 | 计划核对时 main 为 `2a62dbff3a3bd1105b27f249c853da52916b0e11`。真正开始时重新记录 HEAD、工作树、暂存、前端构建及依赖状态。实际执行详见 report.md |

当前清单为 4 个首层入口、5 个业务分类、69 个工具，workflow 26、canvas 5、equipment 12、library 16、projects 10，HTTP 定义 131。上一轮实查连接服务仍暴露 6 类、workflow 23，缺视觉入口。先核对在线与磁盘版本，禁止把旧进程的结果计入本轮。

## 计划依据和冲突处理

- [Step 3.0](../phase3/step-3.0.md)、[3.0.1](../phase3/step-3.0.1.md)、[3.0.2](../phase3/step-3.0.2.md)分别定义天文算法、Inspector 与空状态。软件测试遵循项目开发指南的测试落点。大图默认可用，展示变更不写回科学参数。
- [Step 3.1](../phase3/step-3.1.md) 和 [Step 3.2](../phase3/step-3.2.md)给出编辑、发现和失败样本。旧清单的 23 项和协议 3 仅供追溯。页面交互以用户确认的前台主图、直接编辑、显式保存为准。
- [Step 3.3 设计](../phase3/step-3.3-tests.md)、[实施差异](../phase3/step-3.3-progress.md)与[修复决定](review.md#修复与复核)共同确定当前取图、版本、提交及回查行为。以已确认的修复决定替换原设计中失效的假设。
- [Phase 2 的证据](../phase2-test/report.md)与[最终 Closure](../closure/test-matrix.md)用于划分范围。测试失败先判断哪个契约生效，历史材料、新建议与用户授权冲突时记录并交用户决定，不为了通过旧断言恢复旧接口。

## 五步共用的准备工作

1. 阅读 AGENTS.md、项目 Feature Lifespan、docs/development.md 的测试落点和宿主验证段，再读当前步骤。若存在 CodeGraph 索引，定位源码前按仓库规则使用。所有新路径为实施目标，先检查当前分支是否已有同职责用例。
2. 在 [migration.md](migration.md) 追加本轮 BEFORE 与已存在的其他改动。按 [test-matrix.md](test-matrix.md) 的 W01–W24、P/I/D/R/C 原编号逐项定位测试函数，先保留既有断言。同一用例可以证明多个条件，但每个条件要说明具体断言。
3. 根目录 PowerShell 建立本轮证据目录。以下变量在后续命令中沿用。每次运行使用新的 run 名称。

```powershell
git rev-parse --show-toplevel
git rev-parse HEAD
git status --short --branch
git diff --cached --stat
$run = Get-Date -Format 'yyyyMMdd-HHmmss'
$out = ".artifact/phase3-test/$run"
New-Item -ItemType Directory -Force -Path $out | Out-Null
git rev-parse HEAD > "$out/before.sha"
git status --porcelain=v1 > "$out/before-status.txt"
uv sync --frozen --group test-nodes
pnpm -C src/frontend install --frozen-lockfile
uv run --frozen --group test-nodes pytest --collect-only -q > "$out/before-python.txt"
pnpm -C src/frontend exec vitest list --filesOnly > "$out/before-frontend.txt"
```

4. 每条命令单独核对退出码，失败记录完整输出、环境和原因。检查测试夹具是否需要 Chromium。宿主 Python 独立安装运行依赖，不向宿主同步开发环境。仅文档修改不启动宿主。
5. 先建立样本和断言，跑失败用例得到可重现证据，再按授权修改。固化修复前后读回或调用次数。临时探针仅存于本轮证据目录，完成后清理脚本，保存必要的日志与最小样本说明。
6. 每个 PT 步骤结束向 [report.md](report.md) 追加已完成、首次失败、复测、剩余、下一条命令和证据路径。上下文压缩后先核对 HEAD 与差异，再从最后未通过的子项继续。

## 统一判定标准

- 仅使用 Core、TestBundle、PreviewBundle 和本地临时数据。生产不登记测试节点。Step 3.0 的 28 项是新增集合，已有 Core、辅助节点不计入这 28 项。当前隔离装配总数预期 7 + 5 + 38 = 50，须核对 ID 集合与来源。
- 单用户、单 Agent、单宿主。A/B 是同一页面的两张草稿。旧页、双页面覆盖及断线用例验证既有行为，不引入多实例路由、全图锁或持久化判断数据库。
- AstroPhoto 纯声明主图才进入在线编辑及提交。原生混合图、子图只验证独立保留的检查、文件与 HTTP 能力。不得以兼容旧工具为由增加新入口。
- 算法使用线性 FITS 检验，PNG 检验展示与模型输入。控件、序列化、磁盘文件、队列、缓存分别取证。服务替身不能代签实机，收到可解码 PNG 不能代签模型判断。
- 故障测试用可控 Promise、Event、测试时钟和注入点。等待真实作业要有截止时间和末次状态。对写操作超时只按原号回查，严禁自动重发。
- 素材和设备库不改实现、不迁移数据。R06 仅用已获准隔离夹具验证工作流边界。真实写入、清理或驱动浏览器必须符合当前授权。未授权时保留待验项。
- [既有审查](review.md)中接受的 P1-01、P1-03 和 [Phase 2 预检延期](../phase2-test/review.md)保留原决定。长端口版本标识另列待决。T05 控件和空状态按 3.0.1、3.0.2、U07 验证，不恢复 Live 或刷新按钮。

## 最终回归

在 PT3.1–PT3.4 定向通过后按顺序执行。先核对根目录、可选依赖和已有前端 watch。以下为项目标准路径，输出文件名可加轮次后缀。命令执行后立即记录 `$LASTEXITCODE`，不能由末尾命令覆盖失败。

```powershell
uv run --frozen --group test-nodes ruff check src tests scripts __init__.py
uv run --frozen --group test-nodes pytest --collect-only -q > "$out/after-python.txt"
pnpm -C src/frontend exec vitest list --filesOnly > "$out/after-frontend.txt"
uv run --frozen --group test-nodes pytest -q -rs --junitxml="$out/pytest.xml"
pnpm -C src/frontend typecheck
pnpm -C src/frontend lint
pnpm -C src/frontend test
pnpm -C src/frontend check:build
pnpm -C src/frontend check:proxy
pnpm -C src/frontend check:design
git diff --check
```

1. 比较收集前后测试 ID。每个新增文件至少命中计划中的测试，删除或改名逐项标明去向。核对 JUnit 与实际失败、跳过、警告，保留日志全量。`pnpm test` 包含构建，记录 js/main.js 和样式摘要及版本。
2. PT3.4 的 API 清单、发行检查、CPU 原生脚本也须执行。真实 host 使用独立命令，不能仅凭默认环境中的 skip 代签。历史 59 项中 55 个 Siril CLI、3 个第二卷环境不属本期新增能力，按实际条件明确记录，1 个宿主可选项须在目标服务另验。
3. 运行 PT3.5，收齐真实客户端和用户结果。由独立审查者对整个阶段及新增测试只读复核，逐项分析误通过、漏收、旁路替身和接口退役。建议 GPT-6.3 Astra xhigh。前端可见设计判断归主 Agent。
4. P0/P1/P2 分别列出位置、触发、影响、可用频率证据及建议，用户决定修复或延期。修复后重跑相关组、整套回归和受影响实机路线，请原审查者复核。新发现仍单独处理。

## 放行清单

- [ ] T00–T14、W01–W24 和 35 个 Step 3.3 子项均已映射到测试或实机记录，未满足项有明确处理决定。
- [ ] 28 项节点、在线整图与 Patch、原生参数、视觉比较与恢复、显式保存与正式执行都有可重复验证结果。
- [ ] 自动化、CPU 执行器、隔离宿主、客户端、模型所见、用户确认分开记录。至少留存一条原生图片输入链及一条用户亲验链，无法完成时单列待验或明确延期。
- [ ] 完成旧断言承接、发行边界、全量回归、独立审查和复核。无未解决且未经用户同意延期的必需项。
- [ ] 同步报告、矩阵、迁移与复核记录、Feature 日志。标出最后一次测试对应 SHA 或工作树差异。Phase 1、2 尚欠人工确认的重叠项单独登记。
- [ ] 交付结论写「可进入 Phase 4」或「暂不放行」及具体原因。未获用户指令不进入 Phase 4，不提交、推送或归档。最终 Closure 另行复跑跨阶段链路。

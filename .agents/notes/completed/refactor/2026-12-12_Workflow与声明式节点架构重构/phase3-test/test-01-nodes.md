# PT3.1 · 天文测试节点、声明与用户控件

[返回总计划](plan.md) · [场景矩阵](test-matrix.md) · [下一步](test-02-workflow.md)

**目标。** 验证 Step 3.0 新增 15 个原型及 13 个派生节点的科学结果，覆盖 T00、T05 的控件与空状态。已有临时探针算出过样本，尚需把算法、实际文件和组件行为固化为持续回归。无需安装或运行 Siril。

## 1. 先让测试真正被执行

所有路径相对仓库根。软件专属算法与本地夹具放 `src/astrophoto_software/test/tests/`。该路径当前未列入 pytest 默认收集，属于待新增目录。不要把测试脚本放入 scripts/。

| 新增文件 | 实施内容 |
| --- | --- |
| `conftest.py` | tmp_path 建独立数据根、原件目录、会话和节点作用域。按测试创建 FITS，关闭句柄、服务与临时资源。需要宿主替身时显式导入 tests.support.host_doubles 的共享 fixture |
| `test_registration.py` | 独立列举类型、批处理、端口、默认值、双语、tuning、控件和 V3 Schema。对每个新增 ID 真实执行并查看所有生成端口 |
| `test_alignment_stack.py` | 偏移、旋转、无星、无覆盖、叠加及剔除分母 |
| `test_background.py` | 自动采样、手动优先、拟合阶数、亮度保持及背景独立输出 |
| `test_stretch_color.py` | 四种拉伸、三种调色的数值、端点、端口显示范围和非法输入 |
| `test_denoise.py` | 三种降噪及锐化，亮点、边缘、强度与降采样 |
| `test_batch.py` | 13 项派生的成员、固定参考、失败归属、清理和与单帧的一致性 |
| `README.md` | 记录依赖组、样本定义、阈值依据、独立命令、CI 路径、不能证明的实机行为 |

1. 核对 `src/astrophoto_software/test/bundle.py` 的 ASTRONOMY、TestBundle、PreviewBundle，按下表手写预期集合。原型 ID 为 Test 加无空格英文标题，派生名追加 Batch。两种 Stack 已接收序列，不派生。比对完整差集，不能从同一注册表生成预期。
2. 修改 `pyproject.toml` 的 pytest.testpaths，保留现有根测试与 Siril，追加新目录。遵循 importlib 和现有软件测试包方式，处理测试模块同名问题。嵌套 conftest 不声明 pytest_plugins。按已有软件测试树选择包标识和模块名，避免两棵树同时收集时出现 tests.conftest 身份冲突。核对 `tests/conftest.py` 的生效范围，独立运行时不依赖隐式的根 fixture。
3. 修改 `.github/workflows/ci.yml`，显式跑新目录和 `--frozen --group test-nodes`。当前 CI 明列各测试路径，只改 testpaths 不够。凡执行依赖此组的集成或算法测试的 uv run 命令也带该组。检查缓存恢复与同步后可导入 astroalign、scipy、skimage，无依赖时不能静默 skip。
   - 在原有 CI 测试分组中加入显式命令 `uv run --frozen --group test-nodes pytest -q -rs src/astrophoto_software/test/tests`。独立安装环境先执行 `uv sync --frozen --group test-nodes`。本地只跑新增文件和完整测试均需启用同一组。
4. 更新 `docs/development.md` 中测试树与执行说明，复核 `tests/packaging/test_contents.py` 和 `scripts/release.py` 的生产排除。Registry 包不得包含 test 软件包、测试数据和测试代码，独立安装不能要求测试组。无须为新增测试修改生产节点清单。若新增目录与现有软件测试树发生同名模块冲突，按现有包布局补 tests/__init__.py 后分别核对独立和根收集。
5. 在 `tests/nodes/test_declarative_registration.py` 保留已有高斯和 Linear 的控件断言，扩展到共享规范。项目级注册、运行入口、HTTP widgets 和 Preview 仍在根测试树，独立算法不复制到 Core。

## 2. 样本与独立判据

生成时固定随机种子，记录 shape、dtype、ROWORDER、通道顺序、亮点和预期坐标。Astropy 读写真实 FITS，Windows 用 memmap=False，在替换和删除文件前关闭 HDU。原件记录前后字节摘要。下列 F01–F09 是阶段样本，括号标出与 3.3 样本的对应。

| 样本 | 生成与断言 |
| --- | --- |
| F01（F1） | float32 单色，宽 12 高 8，值 0.1。Bin2 得 6×4，乘 3 后正式均值 0.3。无拉伸 PNG 约 77 |
| F02（F2） | R/G/B 常数 0.1、0.2、0.3，另做非对称梯度、四角标记及两种行序。检验轴序、RGB 分离、预览左上坐标 |
| F03（F3） | Light_0001.fit 至 Light_0100.fit，各像素等于文件编号。另加 notes.txt。先选择前 17 或 12 张再乘 2，平均为 18 或 13，全体平均 101。数值从 FITS 读取 |
| F04（F4 的配准样本） | 合成 256×256 或更大非对称星场，星心位置和亮度已知，保留独立参考图。平移 4 像素，另测轻微旋转、反向行序、RGB 及无星输入 |
| F05 | 归一坐标平面 B=0.2+0.02x−0.03y，叠加少量避开手动采样区的亮星。另制二阶与三阶面、三通道不同底值、共线点和重复点 |
| F06 | 固定种子高斯噪声，保留空背景、中心星点和弱结构区域。整幅和降采样均记录背景方差、中心位置及通道 |
| F07 | 孤立热像素、阶跃边缘、相邻两颗不同亮度星点、单平面脉冲。用独立区域测锐度与通道串扰 |
| F08 | 损坏第 10 帧、空目录、仅 TXT、8×8 与 9×8、无覆盖 NaN、全无效区域。分别建立副本，不污染 F03 |
| F09（F5 实机） | 经许可只读使用 NGC 7000 的有效素材或等效真实天文图。事先检查尺寸、通道、线性范围和适用性。不进入仓库与 CI |

**建议初始容差。** 简单线性 float32 计算用 rtol=1e-6、atol=1e-6，纯整数和掩膜逐项比对，NaN 分布单独断言。PNG 量化允许 1 灰阶。无噪声平面拟合在避开边缘的有效区建议最大绝对残差 ≤1e-4，星场平移在共同覆盖区建议星心中位误差 ≤0.5 个输出像素。先用固定样本重复验证稳定性，旋转与插值另给有依据的容差。超限先保留差异图和环境，不追着实测值放宽。仅作回归样本标准，不宣称科学精度。

## 3. 逐项验证 15 个原型

各行均执行 `Registration → execute_node → 读取生成 FITS`，另经 `PreviewService.update → request` 验证有预览能力的输入与输出。先 Bin1 核心数值，再 Bin2 检查尺寸、尺度和坐标。正式执行总用原图。以独立公式、手算值或样本几何作判据，禁止用待测函数生成期望值。

| ID（均有 Test 前缀） | 输入和操作 | 必须断言 |
| --- | --- | --- |
| StarAlignment | F04 的 image 与固定 reference，改变 max_control_points、detection_sigma、min_area | result 使用参考网格，RGB 共用变换。mask=1 为无覆盖，边缘无效值与位置一致。曝光沿用源，掩膜无强度单位。空星场或错通道明确失败 |
| MedianStack | frames=[1,3,9] 及 [1,3,5,9]，插入无效样本 | 分别为 3、4，有效样本取中值，全缺失区域仍无效，异尺寸拒绝 |
| SigmaClippingStack | 5 张中 4 张为 1、1 张为 100，记录实际 sigma_low、sigma_high、max_iterations，再用连续分布测阈值 | 手算样本剔除后 result=1、rejection_map=0.2。无覆盖样本不计分母，全无效处不报零剔除。额外验证双端口归属 |
| BackgroundExtraction | F05 空点网格、手动点、重复覆盖、越界和退化点。degree=1/2/3，strength=0/0.5/1 | 手动优先，清空恢复自动。独立样本秩至少 3/6/10。background 始终返回完整模型。保亮时结果为 I−s×(B−median(B))，关闭为 I−s×B。分通道验证 |
| LinearStretch | black=-100，white=65535，输入低于、等于、介于及高于两端 | clip((x−black)/(white−black),0,1)。white≤black 拒绝 |
| AsinhStretch | 归一梯度，正强度 s 取两档 | asinh(sx)/asinh(s) 的有效区、端点和单调性 |
| LogStretch | 同一梯度与暗部标记 | log1p(sx)/log1p(s)，低亮层次与裁切正确 |
| GammaStretch | gamma=1 和 2.2 | 有效区 x^(1/gamma)，1 保持归一原值，四条曲线均检查 0–1 显示范围 |
| ColorBalance | F02 单独改变任一增益 | 仅目标通道按比例改变，单色拒绝 |
| Saturation | F02 取 0、1、增强档 | 0 为按 0.2126、0.7152、0.0722 加权的灰度，1 还原，单色拒绝 |
| Contrast | 对称梯度，改变 pivot 和 contrast | (x−pivot)×contrast+pivot，支点不变，contrast=1 为原值 |
| GaussianDenoise | F06，固定 sigma，strength=0 与正强度 | 0 无损，处理后空背景方差下降。检查 sigma 随空间倍率缩放，强度不缩放 |
| MedianDenoise | F07，半径 1 和更大，含孤立亮点 | 零强度不变，足够窗口削弱孤立点，窗口为奇数，分通道运算 |
| BilateralDenoise | F06/F07，固定 sigma_color，改变 sigma_spatial | 均匀区降噪、边缘仍可区分。空间尺度随倍率变化，色差尺度不变，RGB 独立 |
| UnsharpMask | F07，amount=0、正量、不同 threshold | 中性值不变，仅超过阈值的高斯残差被增强。检查平坦区、边缘及 NaN 恢复 |

**重点组合。** 先用 FolderSource → ExtractFiles 选集。一路 ExtractFile.file_path 固定为参考，另一路送 TestStarAlignmentBatch.image，再将 result 接 TestSigmaClippingStack.frames。验证选择发生在上游、参考没有被批量展开、对齐空洞不参与统计。相同编号的常数图不适合星点配准，须用 F04 的真实星点序列。

## 4. Batch 与公共组件

1. 对 13 个派生 ID 参数化，分别输入 1、17、100 帧。轻量算子可直接用 F03 缩放到适用值域。对齐、RGB、背景使用有足够星点、通道或独立样本的专用序列。重样本单独报告时长，仍纳入指定回归命令。
2. 每批核对原型与派生的 image 类型、result 和辅助端口目录、固定输入、默认策略与选项。按名称对齐每帧和原型的独立执行结果，核对文件数量与原件未变。完整输出成功前不得发布半套端口。
3. 空目录、仅 TXT、单帧损坏、全部损坏、取消和写出失败逐一注入。stop 保留上次有效结果，skip 给实际总量、成功数与归因，全部失败不得发布成功。核对工作目录清理。
4. 叠加和要求同尺寸的 Batch 检查节点实际收到的整组。先裁剪后筛选不能掩盖 8×8 和 9×8 的差异。先筛选到相同尺寸可运行。其他节点不额外施加同尺寸约束。
5. 扩展 `src/frontend/tests/components/DeclaredPreview.test.ts`、`DeclaredSelectors.test.ts`，复用 `InspectorLayout.test.ts`。检查画布原生参数在上、Preview 在下，Inspector 与节点读写同一 Widget。调 sigma、strength、负黑场、65535 白场，联动重置及撤销，序列化无重复参数。两个同型节点不串值。
6. 背景缺线、文件源未选、选集为空、RGB 缺多个通道时提示具体操作，计算次数为零。补齐即恢复，空采样点允许自动背景。坏帧可见错误详情且能翻页。只读、禁用、仅选择模式不写。传统和 Vue Nodes 的真实撤销、控件及空状态交 PT3.5。

## 5. 定向执行与交付

```powershell
uv run --frozen --group test-nodes pytest --collect-only -q src/astrophoto_software/test/tests
uv run --frozen --group test-nodes pytest -q -rs src/astrophoto_software/test/tests tests/nodes/test_declarative_registration.py tests/backend/test_declarative_preview.py tests/integration/test_node_components.py
pnpm -C src/frontend exec vitest run DeclaredPreview DeclaredSelectors InspectorLayout
uv run --frozen --group test-nodes pytest --collect-only -q
```

将 28 个类型按「ID、原型或派生、输入、每个输出、测试函数、正式数值、预览、失败策略」写入本轮证据。比较独立收集与根收集中的完整测试 ID，并核查 CI 分组。登记成功但没运行算法的行不能通过。把实际文件路径、失败与复测填入 [report.md](report.md)，把旧断言和新入口填入 [migration.md](migration.md)。

# Step 3.0 · 天文图像处理测试节点集

[阶段总览](plan.md) · [后续测试](../phase3-test/test-matrix.md)

目标是用真实 FITS 验证构图、调参、观察中间产物和恢复最佳参数。用户批准先做本步。3.1 仍须满足 Phase 2 放行条件。本步不接入 Siril，不修改正式节点目录或 MCP。

## 接口与文件

在 src/astrophoto_software/test/nodes/ 每项一个模块，导出 NODE。登记到隔离宿主已有 PreviewBundle，与基础 TestBundle 一起注入。按 AstroPhoto/test 下的业务分类显示。15 项声明，除两种叠加外均从 image 派生 Batch，其他输入固定。派生项不重复计数。

- Input(image, IMAGE_PATH) 接收绝对路径，Output(result, IMAGE_PATH) 由 Core 分配生成目标。所有图像端口可预览。批量时 image 和生成端口改为 FOLDER_PATH。优先保留原始物理像素与行方向，通道在前，RGB 不跨通道滤波。
- 每个 Parameter 有默认值、范围、步长、双语说明和 tuning。显示层使用 Slider，物理黑白场用 NumberField。普通节点预览默认 Result，手动采样默认 Image。各算法输出为 float32 FITS，PNG 仅用于查看。
- ctx.preview_scale 表示当前预览相对原图的线性比例，正式为 1，空间参数由节点换算，采样点由 Core 处理。降采样预览近似正式效果。显示拉伸不写回 FITS。

## 处理定义与控件顺序

| 模块 | 输入及参数默认值 | 输出与行为 |
| --- | --- | --- |
| star_alignment | image + reference，max_control_points 50、detection_sigma 5、min_area 5 | Astroalign 匹配星点，输出参考网格 result 和 mask（1 为无覆盖），无效边缘记 NaN，失败说明匹配阶段。不保证精密测光 |
| median_stack | frames 目录，无参数 | 整组同尺寸，逐块计算有效样本中值 |
| sigma_stack | frames 目录，sigma_low 3、sigma_high 3、max_iterations 5 | 按帧轴 SigmaClip 后求均值，另交 rejection_map 表示有效样本剔除比例 |
| background_extraction | sample_points 空，grid_size 12、sample_radius 8、degree 2、rejection_sigma 2.5、strength 1、preserve_background 默认开启 | 空点集用网格，手动点集优先。采样中值、拒绝离群点、1–3 阶二维最小二乘，缺少独立样本拒绝。开启时逐帧逐通道扣除 strength × (模型 − 模型中值)，关闭时扣除 strength × 模型。background 始终输出完整模型，Preview 共享曲线不变 |
| linear_stretch | black 0、white 1 | (x-black)/(white-black)，白场必须高于黑场 |
| asinh_stretch | strength 10 | asinh(s·x)/asinh(s)，增强暗部 |
| log_stretch | strength 10 | log1p(s·x)/log1p(s)，压缩动态范围 |
| gamma_stretch | gamma 2.2 | x 的 1/gamma 次幂，1 原样 |
| color_balance | red_gain、green_gain、blue_gain 各 1 | RGB 独立乘增益，单色拒绝 |
| saturation | saturation 1 | RGB 亮度加颜色差乘系数，0 灰度、1 原样 |
| contrast | contrast 1、pivot 0.5 | 围绕支点线性缩放 |
| gaussian_denoise | sigma 1.5、strength 0.5 | 空间高斯平滑后混合原图 |
| median_denoise | radius 1、strength 0.5 | 奇数窗口中值混合，观察热像素和小星点 |
| bilateral_denoise | sigma_color 0.05、sigma_spatial 2、strength 0.5 | 单通道分别双边滤波，色差尺度按输入数值 |
| unsharp_mask | radius 2、amount 1、threshold 0 | 高斯残差超过阈值才增强，检查星点光晕 |

非线性拉伸使用标准化输入，必要时前接 Linear Stretch。四种拉伸将输入映射或裁切到 0–1，输出声明该显示范围。Agent 优先在 None 下比较实际非线性变化。普通调色与滤波不强制裁切。

## 前端示意

```text
┌ Gaussian Denoise ──────────────┐
│ ● Image              Result ● │
│ Sigma      ━━━●━━━━      1.50  │
│ Strength   ━━━━━●━━      0.50  │
│ ▾ Preview              [大图] │
│ Source [ Image | Result ]     │
│          PNG                  │
│ None | Normal | Strong        │
└───────────────────────────────┘

Star Alignment         Image + Reference → Result + Mask
Sigma Stack            Frames → Result + Rejection Map
Background Extraction  Image → Result + Background
  ▾ Preview  [Image | Background | Result]
  ┌────────────────────────┐
  │  ⊕        ⊕         ⊕ │
  │       星云             │
  │  ⊕                  ⊕ │
  └────────────────────────┘
```

各节点按上表顺序展示控件。多输出通过同一 Preview 切换；背景 PointsSelector 绑定 image 的原始坐标。目录输入可翻帧，叠加结果只有一张。沿用大图与自动刷新，不增加 Live 或手动刷新按钮。

## 开发流程与验收

1. A 在 pyproject.toml 加 test-nodes 组并锁定，独立宿主仅补运行依赖。environment.py 增加分块 FITS 读取，节点共享声明装配。确认生产不导入测试算法。
2. B 接七项拉伸与调色。验证黑白端点、单调性、中性参数、RGB 顺序与灰度拒绝。
3. C 接四项降噪锐化。噪声背景检查方差、孤立亮点、强度零与锐化残差；比较全图和降采样半径。
4. D 合成平面与亮星，验证自动和手动拟合，检查两个输出及退化点集错误。
5. E 合成偏移星场验证对齐误差与掩膜。FolderSource → Filter → Batch Star Alignment（Extract 提供固定参考）→ Sigma Stack。用离群帧、空目录、异尺寸和无覆盖边缘核对剔除图与中值。不在叠加节点筛选文件。
6. 登记后核对 15 个原型、13 个派生、正式 FITS 与 Preview。Phase 3 Test 补长期用例，真实 Agent 依次试降噪 0.30、0.60、0.80、0.45，按同帧同曲线比较并恢复，另查背景模型和剔除图。用户界面由用户验收。

## 实施记录

- 2026-12-14 在测试目录 bundle.py 的 ASTRONOMY 列表统一登记。基础 TestBundle 原有 4 个声明保持不变，隔离宿主同时注入 PreviewBundle。原型 ID 为 Test 加英文标题去空格，派生追加 Batch。普通节点在 imaging.py 复用声明装配和交付，处理算法仍在各自模块。无需新增前端组件。
- 使用 uv sync --frozen --group test-nodes；运行测试同样带 --group test-nodes。开发组包含 NumPy、SciPy、scikit-image、Astroalign。ComfyUI 独立环境仅补运行所需包。Preview 根据实际宽高比的均值注入 preview_scale，正式执行默认 1。叠加按行带读取，目标输入块 32 MiB，另计输出、临时数组与最小一行。
- 开发及宿主 Python 环境各用临时数据根验证 28 项正式执行和全部输出预览。合成 RGB 星场平移 4 像素后，对齐结果内部区域平均绝对像素值误差约 0.000004。自动和手动平面背景残差最大约 0.00000012。5 帧中 1 个离群样本剔除比例 0.2，中值与剔除后均值均为 1。另测四条拉伸单调与端点、灰度饱和度和高斯降噪方差。
- 宿主 Python 装配 28 个原生 V3 Schema。Ruff 通过，已有注册、预览、批处理和导航回归共 50 项通过。以上为隔离验证，未代替在线用户界面验收、全量回归或 T00 长期用例。

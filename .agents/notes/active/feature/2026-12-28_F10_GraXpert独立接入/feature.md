# F10 GraXpert 独立接入

[返回需求总览](../../../README.md#待验收) · 已接入 · 待用户验收

## 用户目标

用户在软件管理中连接本机 GraXpert，在画布上使用其原生图像处理能力。独立 Bundle 直接调用官方程序，无需先配置 PixInsight 或 Siril。F08 保留 PixInsight 中的脚本来源记录，F09 不重复注册独立节点。

## 软件与模型

在「设置 → 软件管理 → GraXpert」自动检测或指定程序，下载入口指向[官网](https://graxpert.com/)。以 4.0.0 Charon 为基准。GPU 加速、图块并行数和单帧超时由 Bundle 声明，沿用公共设置与持久化。

用户在 GraXpert 内安装和更新模型。打开详情读取本地状态，手动刷新时查询官方 CLI 返回的远程版本。按语义版本选择本机最高的非空 model.onnx，固定本次任务的版本。旧格式、缺失或空文件提示安装，远程不可用时不阻断已具备模型的任务。只检查文件结构，不把文件存在解释为推理通过。

## 节点与执行

| 节点 | 用户操作 | 输出 |
|---|---|---|
| AI 背景提取 | 选择减法或除法，调整平滑强度 | 校正图、背景模型 |
| 无采样背景提取 | 使用随软件提供的模型，调整尺度、结构保护和拟合 | 校正图、背景模型 |
| 采样点背景提取 | 在 Inspector 的输入图像选择背景点，选择 RBF、Kriging 或 Splines | 校正图、背景模型 |
| AI 降噪 | 调整降噪强度 | 降噪图 |

以上各提供一个 SDK 批量版本。采样点按原始像素坐标保存，序列要求同尺寸，用户需保证对齐。复用现有点选控件和 MCP 几何参数。普通预览整帧计算，缩放显示由现有视口处理。多输出节点不开放仅支持单输出数值参数的比较工具。

图像路径指向 NPY 缓存。Adapter 在节点私有交换目录暂存 32 位 FITS 和采样配置，受管进程按帧串行执行，SDK 在全部输出成功后发布。用户的模型与偏好不纳入清理。官方 CLI 自身可能联网、迁移旧目录或保存偏好，临时采样配置不能隔离这些行为。

## 验收与证据边界

未安装、版本不支持、缺少模型和执行失败应分别提示下一步。检测不触发安装或推理。取消、失败或缺少结果时不覆盖输入或发布残缺输出。

参考[官方参数](https://github.com/Dark-Matters-Astro/GraXpert/blob/4.0.0/graxpert/main.py)、[模型发现](https://github.com/Dark-Matters-Astro/GraXpert/blob/4.0.0/graxpert/ai_model_handling.py)与[文件交换](https://github.com/Dark-Matters-Astro/GraXpert/blob/4.0.0/graxpert/cmdline_tools.py)。[节点声明](../../../../../src/astrophoto_software/graxpert/registry.py)与[验证记录](log.md)分别维护能力和证据。

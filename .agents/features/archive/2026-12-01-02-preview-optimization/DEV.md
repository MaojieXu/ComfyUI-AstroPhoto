# 预览功能优化 — DEV

## 开发进度
| 需求 | 状态 | 下一步 |
| --- | --- | --- |
| R1 — 低分辨率快速预览 | 待开发 | 确认适用节点、分辨率策略和展示需求；形成可审阅方案。 |

## 实施方案
### R1 — 低分辨率快速预览
- 当前事实：环境配置控制显示 PNG 尺寸；候选处理使用原尺寸输入。AutoStretch 当前结果可被正式队列复用。
- 待设计：预览输入的降采样、受影响算法及参数、预览与正式结果的边界、缓存和界面展示。
- 关键代码位置：`extension/siril/previews.py`、`extension/siril/processing.py`、`extension/siril/frontend/SirilNodes.tsx`、`frontend/src/features/nodes/preview/NodePreview.tsx`；现行领域契约见 `docs/domains/siril.md`。
- 修改记录：记录 R1 目标与待确认事项，更新 `.agents/features/2026-12-01-02-preview-optimization/PRD.md`、`DEV.md`、`TEST.md`。

## 遗留问题
- 首批范围、缩放控制、速度与精度权衡和具体展示方式待确认。
- 不同操作的像素尺度、图像坐标和元数据语义需要按适用范围逐项评估。

## 初始化记录
- 初始化 Feature 文档：`.agents/features/2026-12-01-02-preview-optimization/PRD.md`、`DEV.md`、`TEST.md`。

## 同类产品调研（探索，尚未确认方案）
- [PixInsight 官方介绍（2006 年资料，第 24、26 页）](https://pixinsight.com/astrophotocl/outreach/pixinsight_eccai_2006.pdf)：可在原图定义临时局部预览进行处理试验；实时预览支持参数反馈及结果对比。该历史资料不足以证明当前版本对整图统一降采样的实现方式。
- [darktable 5.6 像素管线](https://docs.darktable.org/usermanual/5.6/en/darktable_user_manual.pdf#page=34)：交互视图处理可见区域，缩略图管线优先速度；高质量模式处理完整图像后再缩小显示，响应较慢。邻域相关处理的预览可能与导出不同。
- [Siril 1.4.4 界面文档](https://siril.readthedocs.io/en/stable/GUI/main-interface.html)：显示模式中的自动拉伸仅改变预览显示，不等同于修改图像数据。
- 初步方向：区分快速整图近似预览、细节检查和正式全尺寸处理；首批节点和具体呈现需先与用户确认。局部预览和全尺寸精确预览是可选探索，不能假定所有算法都适用。
- 修改记录：将调研结果与来源追加到 `.agents/features/2026-12-01-02-preview-optimization/DEV.md`。

## 跨节点预览与运行模式（讨论）
- 用户提出考虑 preview / run 两种模式，以解决预览不能在节点之间贯通的问题；具体方案尚未确认。
- 现状：只有文件来源和直接上游已就绪的 AutoStretch 等已接入自动候选解析；AutoStretch 当前结果与队列执行复用，其他路径生产者和跨子图边界尚未统一接入。
- 探索方向：同一条工作流分别执行快速预览和原尺寸正式运行；预览中间结果仅传给支持该语义的下游，正式结果不复用低分辨率产物。具体如何复用宿主队列和表达执行上下文尚待技术设计。
- 待确认：触发方式、适用节点和不支持节点的反馈，预览的持久副作用，分辨率策略及精度差异。多输入、批处理、CFA、坐标和像素尺度参数需要按节点评估。
- 修改记录：补充用户的跨节点目标及双模式探索，更新 `.agents/features/2026-12-01-02-preview-optimization/PRD.md` 和 `DEV.md`。

## 比例档位评估（讨论）
- 推荐比例表示预览输入宽和高各自相对原图的线性比例，不是像素总数比例；1/1 仍是预览执行，不等于正式运行。速度需实测，不能按像素数直接推算。
- 为各原始图像准备一次对应比例的预览输入，后续受支持节点消费已有预览结果，避免每经过一个节点再次缩小；分支、多输入、文件夹及无法支持的节点需要明确规则。
- 不再提供截图中的全局 PNG 最长边下拉框；移除涉及环境页面、设置 Schema/API、消费方和测试。画布预览宽高、PNG 显示采样及 Agent 独立视图有不同职责，不能随该选项一并删除或未经设计套用处理比例。
- FITS 重采样须评估数据精度、非整除尺寸、CFA/WCS、像素坐标及相关算法参数；现有 PNG 渲染为 8 位显示代理，不能直接作为科学处理输入。节点覆盖范围、默认比例、比例选择位置与触发方式均未确认。
- 修改记录：记录用户要求移除现有选项与比例评估，更新 `.agents/features/2026-12-01-02-preview-optimization/PRD.md`、`DEV.md`、`TEST.md`。

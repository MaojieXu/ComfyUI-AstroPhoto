# AstroPhoto 全项目架构重设计 — REVIEW

## 审查范围

独立审查：GPT 6.2 Astra medium；2026-12-04。范围为 R7 五个公用节点预览及结果入库回执，依据当前工作树源码及现有测试做静态审查。未检查整个项目，未运行测试或真实宿主。

## 审查发现

### R7-1 上游结果路径不变时，预览不会更新
- 严重程度：P2
- 位置：`extension/siril/frontend/CommonNodePreview.tsx:78`、`nodes/scientific.py:99`
- 问题与影响：汇集节点重新生成同一路径、相同数量的文件后，提取节点的判变数据可以不变，导致展示旧图或旧文件列表。
- 修复建议：让上游执行版本或结果变化参与失效判断，覆盖同路径覆盖与列表变化。
- 状态：已修复；独立复审通过。

### R7-2 切换文件时旧图与新选择不一致
- 严重程度：P2
- 位置：`extension/siril/frontend/CommonNodePreview.tsx:101`、`frontend/src/features/nodes/preview/NodePreview.tsx:103`
- 问题与影响：选择 B 后，B 生成期间仍显示 A，且加载提示被图片遮盖；大图也会打开 A，用户可能误认结果。
- 修复建议：明确显示旧图及正在更新状态，或在切换时清除图片并禁用大图。
- 状态：已修复；独立复审通过。

### R7-3 Siril 不可用时错误原因不明确
- 严重程度：P2
- 位置：`extension/siril/frontend/CommonNodePreview.tsx:109`、`extension/siril/software.py:22`
- 问题与影响：通用节点预览依赖 Siril；未配置或禁用时合法 FITS 无法预览，界面只提示检查文件。
- 修复建议：明确产品是否接受此依赖，并按服务端错误显示配置或启用指引。
- 状态：已修复；独立复审通过。

### R7-4 失败或清空时 Blob URL 泄漏
- 严重程度：P2
- 位置：`extension/siril/frontend/CommonNodePreview.tsx:97`、`:109`
- 问题与影响：清空选择或失败时直接丢弃旧图片地址而未释放；部分失败结果的 before 图片也可能未释放。反复操作会增加页面内存占用。
- 修复建议：在所有替换、清空、失败和取消路径释放拥有的 Blob URL。
- 状态：已修复；独立复审通过。

### R7-5 大图默认空白一栏且重复生成
- 严重程度：P3
- 位置：`extension/siril/frontend/CommonNodePreview.tsx:87`、`:125`、`frontend/src/features/nodes/preview/Inspector.tsx:70`
- 问题与影响：仅传 after 图片但默认展示双栏，可切到空白的 before；打开或关闭大图还会重新列文件并申请预览。
- 修复建议：单图使用合适的查看模式，复用已生成图片并避免重复请求。
- 状态：已修复；独立复审通过。

## 验证缺口

现有五节点组件测试模拟 HTTP，只覆盖首次生成，不覆盖切换、上游重跑、Siril 不可用、取消与资源释放。本次未执行测试或真实宿主复现。静态核对显示正式结果的素材 ID 和受管文件由现有收录服务负责，未发现本次预览变更破坏该链路。

## 修复复审与独立审查（2026-12-04）

- GPT 6.2 Astra medium 修复复审：R7-1 至 R7-5 通过，最新修复范围未发现剩余 P0–P3；独立运行模拟宿主 Chromium 组件和 API 测试 22 项通过。
- GPT 6.2 Astra medium 独立审查：五个公用节点预览及正式入库链路未发现新增 P0、P1、P2。该轮为只读静态复核，未执行真实画布。
- 相邻既有 P2：`frontend/src/host/runFileNode.ts:42` 的汇集/提取「开始复制」在子图按裸节点 ID 查找目标；可能找不到子图节点或命中同 ID 主图节点。该复制按钮问题未在本轮修复。

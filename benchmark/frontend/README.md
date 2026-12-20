# 前端与浏览器基准

本目录测量 API Client、状态计算和浏览器渲染成本。统一约定见[基准总览](../README.md)。

当前统一入口：`benchmark/run.py run --scenario frontend.equipment_list|frontend.asset_library|frontend.browser_workspace --mode benchmark`。Node 解析与 Chromium DOM/虚拟化/长任务分开报告。

## 测量边界

- 纯解析、Schema 校验和 Composable 计算可以使用 Node 或隔离浏览器运行。
- 布局、绘制、滚动和主线程长任务必须使用 Chromium，不以 Node 计算结果代替。
- 先用确定性传输或固定响应隔离前端成本，再用真实 HTTP/MCP 数据核对组合结果。
- 不把接口响应时间算作前端渲染时间，也不以截图加载完成代替性能测量。

## 适合的场景

- 设备列表、素材树和项目列表的初次加载与筛选
- 分页追加、树展开、搜索防抖和状态更新
- `JSON` 解码、前端 Schema 解析和错误映射
- 大列表 DOM 数量、虚拟化、滚动和重排
- 导入弹窗计划、预览图片加载和任务状态更新

首批候选包括 `equipment_list.py`、`asset_tree.py`、`import_plan.py` 和 `preview_display.py`。业务场景应从前端正式组件或 Composable 入口运行，避免复制计算公式。

当前入口：

```powershell
.venv/Scripts/python.exe benchmark/frontend/equipment_list.py --output .artifact/benchmark/reports/frontend-equipment.json
```

当前首版使用 Vitest Node 环境调用正式 `parsePage`、`parseDevice` 和 `equipmentTree`，覆盖响应 JSON 解析、Schema 校验和设备树构造。DOM 布局、绘制和浏览器长任务仍需在 Chromium 场景中补充，不能用本入口代替。

## 记录指标

- 浏览器网络瀑布、请求数和传输字节
- JSON 解析、Schema 校验和状态计算时间
- 主线程长任务、布局、绘制和交互延迟
- DOM 节点数、JS 堆内存和重渲染次数
- 在固定视口、设备和缓存条件下的重复测量结果

测试环境、浏览器版本、视口和是否使用生产构建必须写入报告；不比较不同构建模式下的绝对耗时。

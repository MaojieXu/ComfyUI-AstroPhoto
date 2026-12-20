# 真实宿主关键旅程基准

本目录测量隔离真实宿主上的端到端用户旅程。统一约定见[基准总览](../README.md)。

当前统一入口：`benchmark/run.py run --scenario journeys.equipment_host|journeys.media_host --mode benchmark`。`journeys.media_host` 覆盖项目、HTTP 导入、MCP 回读、预览、导出、删除和清理；仅使用专用隔离端口和临时数据根。

## 测量边界

- 只覆盖少数高价值或跨层链路，不重复下层已经定位的微基准。
- 使用隔离 ComfyUI 实例、独立数据根、临时端口和真实前端/HTTP/MCP。
- 不操作日常开发库，不中断用户实例；运行后核对实例身份、产物和清理结果。
- 先使用下层结果定位候选瓶颈，再在这里验证组合后的实际表现。

## 适合的旅程

- 打开设备页、筛选、翻页并读取详情
- 打开素材库、搜索、展开资源树和查看预览
- 导入预检、提交、等待任务终态并读回素材
- 导出、删除、修复和恢复后的回读
- 大序列或大目录的首次打开与连续滚动

首批候选包括 `equipment_browse.py`、`asset_library.py`、`import_flow.py` 和 `preview_browse.py`。每条旅程要记录准备、首次可用、稳定态和清理四个阶段。

当前入口：

```powershell
.venv/Scripts/python.exe benchmark/journeys/equipment_host.py --runs 3 --output .artifact/benchmark/reports/journey-equipment.json
```

脚本在所有专用端口空闲时启动隔离 ComfyUI 宿主，通过真实 HTTP 和 MCP 执行设备创建、列表、修改、读取和清理。默认结束后清理隔离宿主机目录；`--keep` 可保留现场排查。当前首版不启动浏览器页面，浏览器体验仍由前端基准和真实宿主前端验收覆盖。

## 记录指标

- 用户完成整段操作的实际耗时
- 关键请求的阶段耗时和排队时间
- 宿主、数据库进程和浏览器的 CPU、RSS、磁盘读写
- 页面交互响应、长任务和异步刷新时间
- 失败、取消、重试和清理后的状态

依赖具体 Software 的旅程不放这里，统一放在对应 `src/astrophoto_software/<软件>/tests/performance/`。

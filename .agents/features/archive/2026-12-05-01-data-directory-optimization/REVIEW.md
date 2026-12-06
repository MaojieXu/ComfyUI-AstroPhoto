# 数据目录整体优化 — REVIEW

审查者：独立 GPT-6.2 Astra High。用户要求本次独立代码审查；只读静态检查，未修改业务代码或运行复现实验。

## 审查范围

R2 首次创建、异步开库、重试、数据库恢复、通知、前端状态及 MCP 状态消费；对照 `docs/first-initialization-api-design.md`。真实用户界面和故障复现未验证。未发现 P0。

## 审查发现

### 1. 空目录可被恢复请求阻塞
- 严重程度：P1；状态：已修复并复审通过。
- 位置：`astrophoto/storage/recovery.py:14`、`astrophoto/storage/initializer.py:54`、`astrophoto/storage/data_root.py:147`。
- 空数据目录首次开库前收到恢复请求时，先创建 bootstrap 锁再发现 manifest 不存在；后续开库把锁目录视为未知内容而持续失败。
- 建议：在无初始化依据时拒绝恢复且不制造阻塞首次创建的痕迹，并增加端到端回归。

### 2. 恢复发布前未复核数据库辅助文件
- 严重程度：P1；状态：已修复并复审通过。
- 位置：`astrophoto/storage/recovery.py:17`、`astrophoto/database/manager.py:220`。
- 复制期间其他进程放入目标 WAL 或 journal，发布只核对主文件名，可能使新快照与其他副文件同时存在；SQLite 的具体后果取决于副文件内容。
- 建议：设计目标主库与辅助文件的协调、最终发布检查及竞争测试。

### 3. 生命周期轮询触发全量存储扫描
- 严重程度：P1；状态：已修复并复审通过。
- 位置：`frontend/src/features/sidebar/Sidebar.tsx:49`、`frontend/src/api/status.ts:28`、`astrophoto/storage/routes.py:21`、`astrophoto/storage/runtime.py:327`、`astrophoto/storage/locations.py:287`。
- 面板每秒调用的存储快照检查所有素材和缓存；大库扫描超过前端 10 秒超时后，即使库已就绪也可能无法进入面板，重复轮询加重磁盘负担。
- 建议：提供轻量生命周期查询，完整工作区扫描按需执行。

### 4. 已搬迁库使用错误的数据根
- 严重程度：P1；状态：已修复并复审通过。
- 位置：`astrophoto/storage/data_root.py:215`、`astrophoto/storage/lifecycle.py:161`、`:211`、`:254`、`astrophoto/storage/routes.py:43`。
- 按当前仍支持的搬迁登记从原路径启动时，开库使用有效根，但通知和数据库恢复仍使用初始根；旧库副本存在时会导致恢复错误拒绝或通知位置错误。
- 建议：统一解析活动根并在恢复、状态和通知中使用；结合用户决定处理既有搬迁库。

### 5. 首次请求断网后不自动发起开库
- 严重程度：P2；状态：已修复并复审通过。
- 位置：`frontend/src/features/sidebar/Sidebar.tsx:41`、`:49`、`:52`。
- 首次 GET 失败或 POST 未送达后，定时查询即使恢复并看到 not_open，也不会再提交开库，直到刷新或重开面板。
- 建议：恢复连接后按状态重新发起幂等开库，覆盖断连场景。

### 6. 源数据库暂时不可用被判成永久无效
- 严重程度：P2；状态：已修复并复审通过。
- 位置：`astrophoto/storage/recovery.py:25`、`astrophoto/database/manager.py:203`、`astrophoto/storage/lifecycle.py:279`。
- 健康检查将 SQLite BUSY 或暂时 CANTOPEN 归为 DATABASE_INVALID，恢复源被丢弃；文件解锁后用户仍需重选。
- 建议：区分暂时不可用与损坏，覆盖真实 SQLite 锁错误而非仅替身异常。

### 7. 数据库缺失的失败步骤不正确
- 严重程度：P2；状态：已修复并复审通过。
- 位置：`astrophoto/storage/runtime.py:139`、`:141`。
- 检查缺失数据库的代码在设置 preparing_database 步骤前执行，面板将数据库缺失显示为配置准备问题。
- 建议：在相应检查开始前更新步骤，并添加断言。

### 8. 设置重建通知遗漏配额和排序
- 严重程度：P2；状态：已修复并复审通过。
- 位置：`astrophoto/storage/runtime.py:65`、`:68`、`astrophoto/storage/capacity.py:61`、`:85`、`:208`。
- 重建设置可能恢复默认磁盘配额、工作区配额和排序，通知仅列 workspace、cache、preview，用户无法得知原容量限制已解除。
- 建议：准确列出所有重置项目，并覆盖原有配额和顺序的恢复场景。

### 9. 关闭期间仍可确认通知
- 严重程度：P2；状态：已修复并复审通过。
- 位置：`astrophoto/storage/routes.py:43`、`astrophoto/storage/notices.py:73`、`:78`。
- 通知确认直接写文件，未检查 closing/closed，可能在关闭期间执行写入。
- 建议：纳入生命周期写入协调并覆盖关闭竞争。

## 验证缺口

本轮为静态审查，问题未运行复现实验。所选来源缺失历史 WAL 时，孤立主库可能通过现有检查，无法据此证明历史提交完整；现有 Feature 已记录此限制。用户尚未验收真实界面。MCP 新状态解析未发现独立阻塞问题。

## 本轮复审与新增发现

- GPT-6.2 Astra Medium 对原九项进行逐项复审。首次修复的 WAL 扫描期间竞争被实际复现后再次修复；最终 62 项后端回归、轻量状态 HTTP 与两项 Chromium 断线回归通过。
- GPT-6.2 Astra Xhigh 独立审查并复现：搬迁前旧备份可能指向旧工作区或缺当前默认工作区；首次建库可能误改外部 SQLite 或孤立 sidecar；配置恢复通知可误报或吞掉后续事件；确认通知可无限累积及预确认；公开状态泄露通知明细；`VACUUM INTO` 快照误判；首次缓存空目录中断无法续建；启动按名称清理未知配置副本。这些问题已修复并在隔离数据根复审通过。
- 独立审查最终复跑后端 59 项、HTTP 集成 3 项通过。用户真实界面仍待预览。
- 文件保护以应用协调锁与最终可观察的文件核验为界：未验证硬断电；不遵守锁的外部程序仍可在最后核验后写入。孤立 SQLite 主文件无法证明历史 WAL 是否齐全。

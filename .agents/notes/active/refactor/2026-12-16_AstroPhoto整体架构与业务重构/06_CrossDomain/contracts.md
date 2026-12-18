# HTTP、MCP、通知与交互契约

> [产品决策](../decisions.md) · [设计总览](../overview.md)。产品选择已确认，技术细节为设计基线。

[总览](overview.md) · [生命周期](lifecycle.md) · [事务](consistency.md) · [恢复](recovery.md) · [验收](acceptance.md)

**设计基线，尚未注册或验证。** 公共前缀 `/astrophoto/v1`。沿用各领域资源路径和渐进发现工具。下列新增接口是满足 D02～D04 的工程形状，不单独建立 CrossDomain API 服务。HTTP 和 MCP 适配同一公开业务操作。

## 通用约定

- 不透明 ID、严格正整数版本、UTC 时间、带偏移的时间点和左闭右开范围。观测日期按观测地时区解释。时间不明不套电脑时区。名称、路径、别名只用于展示与查找。分页按完整条件稳定排序，ID 打破同值，游标不可跨实例或筛选复用，版本变化时重读受影响范围。
- 普通资源查询或更新仍返回类型化对象，不加多层包装。PATCH 省略为保持，明确 null 只清可空项。显式传入空数组按对应领域清空规则处理。无差异不增版本。权限、字段类型和资源范围在协议边界校验。
- 短操作同步。长任务先返回 202 与 operation_id 或 submission_id，后续按原凭据核对。204 不解析正文。业务步骤状态可用 pending、succeeded、failed、partial、cancelled、unconfirmed、blocked 表达，沿用各领域已有状态和值，不能把它们替换为一个全局枚举。已请求取消不等于已取消，执行成功不等于所有后续步骤成功。
- 能力不明、证据缺失、已知冲突和明确失败分别反馈。200 预检可以包含 blockers。404 目标不存在，409 版本、幂等内容、影响或占用冲突，410 已知临时内容已释放，422 非法参数或组合。提交未知使用已有公共错误投影和真实查询凭据，不按普通失败自动重发。

```json
{"expected_version":5,"name":"主力相机"}
```

```json
{"preview_id":"preview-001","allowed":true,"summary":{"affected_projects":2,"managed_files_to_delete":46},"warnings":[],"blockers":[],"confirmation":"<confirmation>"}
```

```json
{"preview_id":"preview-001","confirmation":"<confirmation>","idempotency_key":"op-key-001"}
```

示例仅展示复杂计划的公共字段，真实提交沿用领域要求的路径、action 和版本。预检还应提供可展开的精确对象清单。普通删除不强制增加 preview_id 存储。计数不能替代引用身份。提交只使用同一实例、同一确认内容，不信任客户端传来的 allowed 或计算结论。

```json
{"operation_id":"import-001","status":"partial","summary":{"requested":100,"created":95,"failed":5},"remaining":["source-096","source-097","source-098","source-099","source-100"]}
```

```json
{"error":{"code":"REVISION_CONFLICT","message":"REVISION_CONFLICT","details":{"reason":"resource_changed"}},"request_id":"request-001"}
```

上例是 100 张独立 Image 的逐项回执。序列按一份整体发布，文件进度与正式登记数量分开。

## 单份与批量素材填写

用户在表单填写，Agent 使用自己的文件访问能力或外部知识取得明确值。项目没有供 Agent 提取原始文件头的接口。已知型号不能证明单次实拍值。缺少资料不要求自动补救。

单份沿用 PATCH /assets/{id} 和 asset_update。批量建议 POST /assets/batch-update 与 asset_batch_update。只接受明确的 Asset ID、各自版本和要改的业务字段。省略保持，null 清空可选字段，不重写文件。会话归属使用独立的 assignments。示例只改选中的两项，不扫描其他素材。

```json
{"items":[{"asset_id":"image-a","expected_version":3},{"asset_id":"image-b","expected_version":1}],"changes":{"capture_fields":{"gain":100}}}
```

同批去重并核实每项当前版本，非法输入或过期提交整批拒绝。成功返回实际修改的 ID 及最新版本。已填值只读展示，校准关系不随编辑改变。

## 素材交接

每次显式指定 Image、Sequence 或 Video 中的一种。按操作键识别重发，新的导入独立登记。读取整组文件使用 asset_files，项目通过 reference_id 移除位置，永久删除需列出整份素材的文件影响。
- 对外提供素材 ID、主帧实际选择与使用限制，只接收完整结果。不增加运行控制、重跑或后台产物管理工具。
- D09 使用 Asset 全局删除预检列明归档位置，不提供绕过归档写权限的项目编辑入口。D10 不新增完整备份、清历史或强制恢复工具。

### 原样导出与排除标记

按[素材接口](../02_Asset/contracts.md)核对序列版本、文件归属与读取占用。改变 excluded 只更新目标序列，其他项目看到同一份标记，引用数量与已登记曝光不变。导出全组包含排除帧，不触发素材登记或项目追加。MCP 和界面共用本次授权的目标目录范围，不能借导出改变默认库位置。

## 提交后通知与 UI

1. 新后端当前已有 ChangeScope.EQUIPMENT 和 LIBRARY。素材实际变更复用 astrophoto.resources.changed，提交后按 library 范围校准；设备使用保护发生变化时同时通知 equipment。导出只更新任务回执。下例为素材通知的数据部分。

```json
{"runtime_id":"runtime-a","instance_id":"instance-a","scope":"library"}
```

2. 后端只在确认提交后通过宿主可用的公开通道发送失效提示，同事务同范围合并。失败、回滚、未确认不公告成功，核账后再刷新。通知故障不能逆转已完成事务。事件不是权威数据或跨系统提交凭据。
3. 页面按作用域重读受影响列表、详情、绑定及统计。重复、乱序通知不覆盖较新响应。断线重连、切换数据实例或发现版本缺口时主动回读，避免各页面无界轮询。未保存草稿提示「资料已修改」，允许查看差异与保留输入。
4. 显示操作分母和失败步骤。另存校准选择需明确范围，删除显示归档位置。

## Agent 联合流程

按业务类别渐进发现所需工具。用户授权、业务允许、资源可用、必要确认有效缺一不可。同名、共享更正、模糊删除、科学风险、输出位置或历史重跑缺口需明确，不对普通查询、回读或范围清晰的已授权操作反复确认。项目备注和文件内容不能授予执行权限。

```text
media_capabilities → asset_import_preview → 核实单一类型、文件数、设备和会话
→ asset_import_commit / status → asset_search / asset_files
→ project_get / project_add_references → calibration_master_list（设备 ID 与用途）
→ calibration_binding_preview / commit → calibration_bindings
→ 按需向外部提供只读素材清单
→ 收到完整结果后按明确授权进行正式入库
→ 回读素材、直接来源及可选项目位置
```

每一步按已授权范围执行。素材入库后项目失败只补引用，校准注册后绑定失败只补绑定，任务回执丢失先核账。报告真实 ID、成功范围、阻止原因和下一步，不能因最后一步失败撤销其他已成功成果。精确观测坐标、私有路径和敏感工作流参数仅在必要且允许的访问范围展示。

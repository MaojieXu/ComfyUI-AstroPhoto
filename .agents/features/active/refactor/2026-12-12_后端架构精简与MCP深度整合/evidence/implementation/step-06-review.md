# Step 06 项目树与引用业务代码审查

## 修复进展

2026-12-12 已处理下列五项代码问题，补齐测试并更正实施报告。初审意见保留在下方，行号对应修复前版本。

- 空更新在写入前拒绝。读取检查项目归属、路径末段与子项父节点，写入后核对备注、项目身份、引用及删除令牌与计数。列表按查询变体校验，保留空游标诊断。长逻辑路径超过 1024 字符时显式标记截断。
- 新增七个写工具的真实存储回执故障与回读、写入取消、十工具错库、旧协议跨会话、确认过期及同名替换用例。成功删除路径拦截 HTTP，核对素材 ID 和受管副本内容。
- 首轮 1699 通过、1 项空游标提示失败。恢复具体提示后全量重跑退出码 0，1700 通过、59 跳过、1 条既有 Astropy 警告。HTTP 观察器 68/68，Ruff 通过。证据位于 `.artifact/mcp-integration/06/codex/final/`。
- 8188 重启后状态与节点注册验证通过。开发库未打开，完整项目操作链由隔离集成测试验证，真实界面业务验收待进行。

## 初审记录

**结论：暂缓通过。** 空节点更新会实际写库。异常回执可能让工具选错节点或误报成功。交接报告另有两处失效链接。建议先修复下列问题，再进行 Step 06 验收。

- 审查基线为本地 main 的 `c0dccf522d685e1542eee3cbff39a399068bb4a6`。对照当前工作树，含未跟踪的 `src/astrophoto/host/services/projects.py` 和 [Pi 实施报告](step-06.md)。其他 Feature 的移动和新增不在范围内。
- 主审及三路独立静态审查分别核对写入与确认、读路径与宿主服务、测试与门禁。依据 [Step 06](../../step-06.md)、[开发索引 P-9/P-10](../../plan-02-development-index.md)、[测试矩阵](../../test-matrix.md)。本轮只读源码、差异和已有测试产物，未运行测试、重启宿主或修改实现。以下行号以审查时工作树为准。各项实际发生频率未知。
- 已核实 10 个工具均经宿主注入的 `services.projects`，7 个服务方法复用 `_invoke`。创建已绑定实例，工作线程持租约核对实例。删除提交使用预检保存的原令牌，领域层重新计算影响并比对。生产代码已移除 ProjectAPI，门禁登记为 36/59。静态检查未发现管理域 HTTP 回退。

## P1 需要优先修复

### 1. 空节点更新会写库并使已有确认失效

- 位置：`src/astrophoto/mcp/operations/projects/tree.py:226–244`、`src/astrophoto/mcp/api/http.py:192–196`、`src/astrophoto/assets/projects/service.py:128–154`、`src/astrophoto/assets/projects/writes.py:21–28`。
- 触发：已有项目 P 和文件夹 /A，调用 `project_update_node(project_name="P", path="/A")`，或将两个新值都设为 null。原 PublicAPI.update 对空 changes 返回 INVALID_ARGUMENT。直连后 compact 生成空字典，仍提交仅含 revision 的请求。领域层复用原名称与父节点，写入层仍递增修订号。
- 影响：工具返回成功，原节点的影响令牌及绑定该修订号的续页失效。项目级更新已有空变更检查，节点更新遗漏。
- 修复与验收：在发起节点写入前拒绝无变更字段的请求。两种输入都应精确返回 INVALID_ARGUMENT，写入调用为零。用真实库核对 revision、原影响令牌、原续页仍有效。保留仅改名、仅移动和移到根目录的合法操作。

### 2. 读回执未充分核对目标，错误节点可能被实际更新

- 位置：`src/astrophoto/mcp/operations/projects/tree.py:32–54、79–122、226–252`、`src/astrophoto/assets/projects/schemas.py:159–191`。这是本步应补齐的身份校验。以下触发依赖业务服务返回结构合法但对象错误的回执。
- 场景：请求重命名 /A，读取却返回同项目真实 /B 的 ID、名称和 revision。node_record 只检查节点形状和标识格式，下一步按 B 的 ID 更新，写后还会按同一份错误记录验证。目标父目录查询也存在同类风险。后端按项目 ID 限制节点归属，不能消除同项目错选。
- 修复与验收：读取目标及父节点时核对 project_id 和路径末段，名称沿用后端的空白、大小写及 Unicode 规则。project_get 的引用、目标文件夹和条目也应核对项目归属，直接子项核对 parent_id，递归结果按实际父路径处理。注入合法 UUID 的错项目、错名称、错父目录，返回 INVALID_RESPONSE，写入次数为零。仅凭末段无法区分不同目录下的同名节点，报告中应明确可验证范围。

### 3. 写后结构合法但语义错误的回执仍可能被判成功

| 路径及行号（相对 src/astrophoto/mcp/operations/projects） | 可触发的错误回执 | 修复后预期 |
| --- | --- | --- |
| tree.py:169–181 | 创建传入 notes 为 original，回执返回 old。现有 tests/mcp/domains/projects/test_writes.py:76–80 明确把它断言为成功 | 按 CreateProject 的规范化结果核对显式备注，异常返回 PROJECT_CREATE_UNCONFIRMED。正常用例应返回一致的备注 |
| tree.py:209–223、242–259 | 建目录返回其他项目的文件夹，或改节点回执的 project_id 被替换，其他字段仍正确 | 核对所选项目与节点身份，分别返回 PROJECT_FOLDERS_UNCONFIRMED、PROJECT_NODE_UPDATE_UNCONFIRMED。已有目录和自动补建父目录会使创建数量不同于请求条数 |
| references.py:21–44 | 条目数量、素材名和别名正确，但节点属于别的项目。工具仍拼接请求路径返回 | 逐项核对 project_id、引用身份及可验证的父目录关系，返回 PROJECT_REFERENCES_UNCONFIRMED |
| deletion.py:26–57、60–84 | 删除 ID 正确，但回执携带其他 impact_token 或与预览不同的非负数量 | 对照原令牌与已确认计数，异常返回 PROJECT_REMOVE_UNCONFIRMED。领域层 service.py:248–275 已返回本次实际影响，禁止刷新令牌后再次提交 |

以上是回执异常场景。修复时保留写前明确拒绝的原错误码，提交后只回查原实例和目标。替身应提供真实模型必填字段，特别是 project_id。每个反例核对一次提交、零重发。更新项目原有 PROJECT_UPDATE_UNCONFIRMED 也应纳入下述真实故障测试。

## P2 协议与诊断

### 4. project_list 没有限定返回变体

`src/astrophoto/host/services/projects.py:19–30` 对列表与按名查询共用 ProjectPage 或 ProjectView。若列表请求误得合法 Summary，联合模型可放行，`mcp/operations/projects/tree.py:136–144` 调用 `protocol/pagination.py:83–88` 直接索引 next，可能抛 KeyError。原 PublicAPI.page 在 `mcp/api/http.py:184–190` 会验证 OpaquePage。建议按解析出的查询类型约束返回模型，列表只投影约定字段。补错误 Summary、缺 next 和非列表 items，断言 INVALID_RESPONSE 且不签发续页。

### 5. 长路径重复引用冲突丢失定位信息

`src/astrophoto/mcp/operations/projects/__init__.py:8–19` 将完整 existing_path 限为 120 字符。原 `mcp/api/errors.py:121–126` 会保留冲突路径。每个路径段均合法时，完整路径仍可超长。在深目录用不同别名重复引用同一素材，`assets/projects/service.py:119–124` 返回的原路径被静默省略。按逻辑路径规则安全投影，超出展示上限时明确标注截断。补单段 120 字符及多层长路径用例，核对冲突码和定位提示。

## 测试证据与验收缺口

下列事项对应 Step 06 §4 与 §5.3。属于覆盖缺口，不能据此认定线上已发生相应故障。

1. **成功删除与零 HTTP。** `tests/mcp/domains/projects/test_writes.py:307–360` 中两个删除工具均缺句柄，在拒绝分支结束，最后的调用集合也未包含 project_remove。`tests/integration/test_library_mcp.py:490–505` 有成功删除及原令牌失效场景，但允许 HTTP。应在拒绝型 transport 下分别预检并成功删除项目和节点，按工具核对调用序列、原令牌、实际 ID、一次写入和零请求。
2. **确认边界。** `tests/mcp/domains/projects/test_deletion.py:41–52、121–166` 的共享上下文和路径不匹配场景不能证明真实过期、同名替换或旧协议跨会话拒绝。验证到期、同名不同 ID、换实例、错路径时零错误写入。按 `mcp/protocol/session.py:8–25` 区分旧协议会话隔离和新协议能力句柄。缺句柄时精确断言错误码，避免子串匹配把 USER_CONFIRMATION_REQUIRED 当作 CONFIRMATION_REQUIRED。
3. **实例和取消。** `tests/integration/test_direct_services.py:151–162、234 起` 只直接验证创建错实例及读取取消。`test_library_mcp.py:176–228` 对加引用手动抛出错库异常、创建使用过期绑定。补 10 工具的错实例参数化用例，实际经过租约内复核。对写入用事件控制线程，在等待者取消后验证租约直到工作结束才释放，回查原实例且无第二次写。
4. **六类写后故障。** `tests/integration/test_library_mcp.py:230–247` 已覆盖创建真实提交后破坏响应。为更新、建目录、加引用、改节点、删除补真实提交后破坏回执和原库回读。分别验证具体未确认码、一次副作用、无 HTTP 回退。删除同时覆盖项目和节点。替身直接抛 WriteUnconfirmed 不能验证真实提交边界。
5. **素材保留。** `tests/integration/test_library_mcp.py:250–282` 验证了名称、登记与外部原件。补删除前后相同素材 ID 和受管副本可读、内容一致的检查，避免受管副本丢失时测试仍通过。

## 交接文档和测试基线

- **提交前须修复两处失效链接。** `evidence/implementation/step-06.md:10、67` 的 report-s06 链接从报告目录解析到了不存在的 `evidence/implementation/evidence/plan/`。两处目标改为 `../plan/report-s06-projects.md`。按 `tests/packaging/test_document_navigation.py:19–43` 当前路径会触发失败。JUnit 写入时间 16:45:57，报告为 16:47:08。此判断来自路径核对，未重跑门禁。
- **更正基线。** Pi 报告第 108–115 行使用 Step 05 初稿。对照 `.artifact/mcp-integration/05/codex/final/results.xml` 与 `.artifact/mcp-integration/06/pi/results.xml`，收集 1726 → 1738，通过 1667 → 1679，跳过均为 59，净增 12。Step 06 JUnit 中失败和错误均为 0。该结果仅对应 Pi 当次运行。
- **更正 PATCH 覆盖来源。** Pi 报告第 76、93 行称原项目 PATCH 只由 MCP 间接覆盖。`tests/integration/test_photography_library.py:887–896` 已直接并发 PATCH 并断言 200 与 409。保留新增改名、清空备注和错误阶段测试。Pi 的全量命令未启用 HTTP 观察器，修复后应单独核对本轮覆盖文件。
- **验证分工。** 报告第 117 行另记定向测试和 Ruff，超出单次全量交接约定。实际执行次数以可用日志为准。下一轮按用户指定范围执行。

## 修复后复核顺序

先用空更新与错目标反例验证写前拒绝，再核对六类写后结果及 HTTP 拦截，最后在报告落盘后检查文档导航、全量回归与 HTTP 覆盖。真实 8188 和 MCP 客户端按 [Step 06 验收要求](../../step-06.md) 核对十项工具 Schema、完整项目操作链及删除后素材可用性。本轮审查未代替这些验收。

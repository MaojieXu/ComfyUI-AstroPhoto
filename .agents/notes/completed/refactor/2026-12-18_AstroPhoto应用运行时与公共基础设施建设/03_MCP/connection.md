# 连接 AI · 本机 MCP 接入

[总览](../overview.md) · [状态与重试](../02_Contracts/status.md) · [弹窗](../04_Frontend/feedback.md) · [验收](../05_Acceptance/acceptance.md)

## 1. 产品目标

用户打开「连接 AI」即可复制当前实例的连接提示词。扩展负责提供有效地址、双语文案、复制反馈和可用的 MCP 服务。助手如何完成客户端配置由客户端决定。

## 2. 连接架构

```text
ComfyUI 侧栏 → 本宿主 HTTP GET /astrophoto/v1/mcp → 当前监听器快照
             ↓ 复制提示词，由用户交给助手
本机 Agent 客户端 → Streamable HTTP /mcp → 同一运行时的公开业务服务
```

侧栏不代理工具调用，不读取或修改第三方配置。不要把 ComfyUI 端口当作 MCP 端口。远程、容器或沙箱中的 localhost 可能指向其他环境，无法访问时说明限制，不自动开放公网监听。

## 3. D04 地址与配置

固定使用 http、127.0.0.1 和 /mcp，端口默认为 8765，允许通过 ASTROPHOTO_MCP_PORT 指定 1～65535 的十进制整数。沿用 McpSettings 的空值和校验规则。配置不合法时报告配置失败，不猜测替代端口。

Windows PowerShell 示例，在启动宿主的同一终端设置进程环境，然后按正常流程启动宿主。

```powershell
$env:ASTROPHOTO_MCP_PORT = "8766"
```

已运行的宿主需重启才能采用修改后的环境。清除覆盖后重启恢复默认。前端不提供端口编辑，不自动扫描空闲端口，也不替用户修改客户端配置。地址由实际成功监听的本实例提供。

## 4. D01 首次连接使用说明

以下为交接给助手的使用建议，不作为第三方客户端验收步骤。

1. 启动宿主，点击右上角「连接 AI」。服务运行时可复制提示词，也可单独复制地址。
2. 用户将提示词粘贴给目标助手。助手先检查客户端支持情况和现有配置。仅名称相同不能证明目标一致。
3. 能直接配置时依照客户端权限完成。需要人工步骤、重启或开启新会话时说明下一步，加载后再验证。不能配置时明确告诉用户限制。
4. 连接后首先调用 usage_guide，再调用 list_tool_categories。报告工具调用结果和实际分类。空分类也可证明发现链路可用，不能声称设备等业务已经接入。

## 5. GET /astrophoto/v1/mcp

通过宿主 HTTP 获取连接详情。沿用 AccessPolicy.LOCAL、Scope.RUNTIME，遵守本机权限及[实例校验](../02_Contracts/identity.md)。无请求体、无副作用、禁用缓存，不要求数据库就绪。返回当前运行时一致快照。禁止由请求中的 Host 或客户端输入拼接服务地址。

| 字段 | 规则 |
|---|---|
| status | 与 [status](../02_Contracts/status.md) 中 mcp.status 同源，取 stopped、starting、running、failed、stopping |
| transport | 固定 streamable_http |
| url | 仅 running 时返回本实例实际监听地址，其余为 null |
| connections | 始终为数组。仅 running 时可包含当前可识别的活动项 |
| error | failed 时包含安全的 code，可附合法 port；其他状态为 null。禁止返回内部异常或未经筛选的输入 |

运行中，有可识别活动的示例

```json
{"status":"running","transport":"streamable_http","url":"http://127.0.0.1:8765/mcp","connections":[{"name":"Codex","version":"example","status":"active"}],"error":null}
```

显式指定 8766，当前未识别到活动客户端

```json
{"status":"running","transport":"streamable_http","url":"http://127.0.0.1:8766/mcp","connections":[],"error":null}
```

端口占用

```json
{"status":"failed","transport":"streamable_http","url":null,"connections":[],"error":{"code":"PORT_IN_USE","port":8765}}
```

## 6. 提示词与国际化

前端用现有国际化资源保存两份完整模板，按当前界面语言生成纯文本。唯一动态字段为本次详情返回且验证通过的 {url}。切换语言、重试、重连后重新生成。保留换行，不插入客户端自报名、日志、路径或错误文本。没有可验证的地址时不生成可复制内容。

### 中文

```text
请为你当前使用的客户端配置 AstroPhoto MCP，以便协助我使用 ComfyUI 和 AstroPhoto。

服务名称：astrophoto
传输协议：Streamable HTTP
服务地址：{url}

请根据当前客户端支持的配置方式完成连接。
如果已经存在相同配置，请检查并复用，避免重复添加。
如果已有同名服务但地址不同，请先告知我并等待确认，不要直接覆盖。

如果需要重启客户端或开启新会话才能加载配置，请告诉我具体操作步骤，并在之后验证连接。

连接成功后：
1. 调用 usage_guide 获取使用指南。
2. 调用 list_tool_categories 获取可用模块。
3. 向我报告连接结果和当前可用能力。

本次仅完成连接与验证，不修改任何业务数据。
```

### English

```text
Please configure AstroPhoto MCP for your current client so that you can assist me with ComfyUI and AstroPhoto.

Server name: astrophoto
Transport: Streamable HTTP
URL: {url}

Use the configuration method supported by your current client.
If an identical configuration exists, verify and reuse it without adding a duplicate.
If the same server name points to a different URL, tell me and wait for confirmation before replacing it.

If a restart or a new session is required, explain the steps and verify the connection afterwards.

Once connected:
1. Call usage_guide to read the usage guide.
2. Call list_tool_categories to discover available modules.
3. Report the connection status and available capabilities.

Only configure and verify the connection. Do not modify any business data.
```

## 7. D02 客户端活动

每项含非空 name、可选 version 和固定 status=active。名称与版本来自协议提供的客户端信息，只作纯文本展示。按可靠会话区分，不按名称或 IP 合并，不返回会话标识。只在能证明协议会话仍有效或有可归属的在途操作时展示。无法确定会话存活时，仅使用能确认的在途活动。

普通 HTTP 响应结束本身不能证明会话退出。会话结束、失效或监听关闭时清理对应记录。仅有过去的请求、无名称或无法归属的活动不列入。空数组表示暂无可识别的活动客户端。内存维护，不新增心跳、指纹、历史库或注册中心。

## 8. 断线和恢复

监听失效立即撤回地址和活动项。释放端口后可[明确重试](lifecycle.md)。重试后重新读取详情。服务恢复后应能重新接受连接并提供工具。已复制出的文本无法撤回，变更端口后须重新复制并核实已有配置。

## 9. 多实例

新版开发宿主 HTTP 8188、MCP 8765。隔离实例可显式使用 18188 和 8766，数据根独立。旧预览 8189 与 18289 已退役。两个端口分别配置，不推算、不自动转发或切换。若测试请求开发实例已占用的 8765，必须换用明确指定的测试配置，不得连接到占用者。

## 10. D03 信任边界

仅面向单用户可信本机，暂不引入 Token 或 OAuth。回环地址不能区分同机进程。继续执行[部署和访问检查](server.md)，连接信息不代表授权。若需要支持不可信本机进程、跨机或多用户环境，须先重新评估认证边界。

## 11. 失败处理

- 成功读取状态返回 200，即使监听失败。概览 reason_code=port_in_use 与详情 error.code=PORT_IN_USE 表示同一故障。权限失败为 403，目标不符按身份契约处理，传输与解析错误单独报告。
- 详情读取失败只提供重新查询，不推断服务已停。监听失败才提供启动重试。启动中、停止中不重复触发。不能用缓存或默认地址兜底。
- 验收仅覆盖 AstroPhoto 的连接入口及服务行为，见[验收矩阵](../05_Acceptance/acceptance.md)。不要求助手配置测试或固定提示词措辞。

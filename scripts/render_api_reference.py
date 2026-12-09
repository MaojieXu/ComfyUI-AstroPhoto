"""Render the registered HTTP and MCP APIs from the checked-in inventory."""
import argparse
import json
import os
from pathlib import Path
import re
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'docs/api/inventory.json'
CONTRACTS = ROOT / 'docs/api/http/contracts.md'
MCP_CONTRACTS = ROOT / 'docs/api/mcp/contracts.md'
MCP_EXAMPLES = ROOT / 'docs/api/mcp/examples.md'
GROUPS = {
    'status': '状态', 'storage': '存储', 'equipment': '设备和设备组合', 'mcp': 'MCP',
    'diagnostics': '诊断',
    'catalog': '素材目录、校准与项目', 'direct-import': '浏览器直传', 'canvas': '在线画布',
    'library': '素材记录、导入与受管文件', 'assets': '宿主路径导入',
    'scientific': '科学接口', 'workflow': '工作流执行', 'workflow_preview': '工作流预览', 'siril': 'Siril Bundle',
}


SLOTS = {'path': '路径', 'query': '查询', 'body': 'JSON', 'response': '响应'}


def link(target, source):
    """Point at a repository file from a generated page in an arbitrary output directory."""
    return Path(os.path.relpath(target, source.parent)).as_posix()


def pointer_name(reference):
    return unquote(reference['$ref'].rsplit('/', 1)[1]).replace('~1', '/').replace('~0', '~')


def model_heading(name):
    mode, qualified = name.split('.', 1)
    parts = qualified.removeprefix('astrophoto.').replace('_', ' ').split('.')
    usage = '输入' if mode == 'validation' else '响应'
    return ' / '.join(parts) + ' · ' + usage


def heading_anchor(name):
    return re.sub(r'\s', '-', re.sub(r'[^\w\-\s]', '', name.lower()))


def field_summary(schema):
    variants = schema.get('oneOf') or schema.get('anyOf')
    if variants:
        members = [pointer_name(v) if '$ref' in v else v.get('type', 'JSON') for v in variants]
        summary = '适用结构 ' + '、'.join(f'`{member}`' for member in members)
        if discriminator := schema.get('discriminator'):
            summary += f"。按 `{discriminator['propertyName']}` 区分"
        return summary + '。'
    if schema.get('type') != 'object':
        return f"类型 `{schema.get('type', 'JSON')}`。"
    required = set(schema.get('required', ()))
    properties = schema.get('properties', {})
    groups = []
    for label, expected in (('必填', True), ('可选', False)):
        fields = [f'`{key}`' for key in properties if (key in required) == expected]
        if fields:
            groups.append(label + ' ' + '、'.join(fields))
    if groups:
        return '。'.join(groups) + '。'
    return '空对象 `{}`。' if schema.get('additionalProperties') is False else '键值对象。'


def render_http(data, out_dir):
    out = out_dir / 'http/routes.md'
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = ['# HTTP 注册路由清单', '',
            '本页从实际宿主路由表生成。素材和设备接口的字段来自运行时使用的 Pydantic 模型。'
            'JSON 响应的业务字段由相应响应模型描述，公共处理器另加 `request_id`。'
            '204 响应通过 `X-Request-ID` 提供请求标识。'
            '接口或模型变化时重新提取并渲染本页。'
            f'[HTTP 操作与副作用]({link(CONTRACTS, out)}) · [机器可读清单]({link(DATA, out)})', '']
    for group, items in data['http'].items():
        rows += [f'## {GROUPS[group]}', '', '| 方法 | 路径 | 成功码 | 处理器与源码 | 访问与正文 | 字段模型 |',
                 '| --- | --- | --- | --- | --- | --- |']
        for item in items:
            policy = []
            links = []
            if 'schemas' in item:
                policy.append(item['auth'])
                if 'caller' in item:
                    policy.append(item['caller'])
                if item['request_body'] == 'stream':
                    policy.append('原始文件流')
                elif item['request_body'] == 'json':
                    policy.append(f"JSON ≤ {item['json_limit']} B")
                if item['status'] == 204:
                    policy.append('空响应')
                for slot, label in SLOTS.items():
                    model = item['schemas'].get(slot)
                    if model:
                        links.append(f'[{label}](#{heading_anchor(model_heading(pointer_name(model)))})')
            rows.append(f"| `{item['method']}` | `/astrophoto/v1{item['path']}` | {item['status']} "
                        f"| [{item['handler']}]({link(ROOT / item['source'], out)}) "
                        f"| {' · '.join(policy)} | {' · '.join(links)} |")
        rows.append('')
    rows += ['## 字段模型', '',
             '每个模型按导入名与使用方向索引。属性、约束、联合类型及嵌套结构可在机器可读清单的 '
             f'`http_schemas` 中按 JSON Pointer 解析。[清单]({link(DATA, out)})', '']
    registry = data['http_schemas']
    for name, schema in sorted(registry['models'].items()):
        if '$ref' in schema:
            schema = registry['$defs'][pointer_name(schema)]
        rows += [f'### {model_heading(name)}', '', f'`{name}`。{field_summary(schema)}', '']
    out.write_text('\n'.join(rows), encoding='utf-8')


def render_mcp(data, out_dir):
    out = out_dir / 'mcp'
    out.mkdir(parents=True, exist_ok=True)
    for category, tools in data['mcp']['local'].items():
        page = out / f'{category}.md'
        lines = [f'# MCP：{category}', '', '本页由接口清单生成，记录本机服务导出的输入和已声明输出 Schema 快照；'
                 '注册或 Schema 变化时重新提取清单并生成本页。'
                 f'逐工具返回、调用链和错误见 [MCP 契约]({link(MCP_CONTRACTS, page)})。', '']
        for tool in tools:
            name = tool['name']
            annotations = tool.get('annotations') or {}
            flags = ', '.join(f'{k}={v}' for k, v in annotations.items()) or '未声明'
            lines += [f'## `{name}`', '', tool.get('description') or '无描述。', '',
                      f'注解：{flags}。', '']
            if tool.get('source'):
                source = link(ROOT / tool['source'], page)
                lines += [f"实现：[源码]({source})（第 {tool['source_line']} 行）。", '']
            lines += [f"[隔离调用与结果核对]({link(MCP_EXAMPLES, page)}#{name.replace('_', '-')})", '']
            lines += ['输入 Schema：', '', '```json',
                      json.dumps(tool['inputSchema'], ensure_ascii=False, indent=2, sort_keys=True), '```', '']
            if tool.get('outputSchema'):
                lines += ['输出 Schema（仅包含已声明部分）：', '', '```json',
                          json.dumps(tool['outputSchema'], ensure_ascii=False, indent=2, sort_keys=True), '```', '']
        page.write_text('\n'.join(lines), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='Render the API reference into an output directory.')
    parser.add_argument('--output', type=Path, default=ROOT / 'build/api-reference',
                        help='Directory for generated pages; defaults to build/api-reference.')
    output = parser.parse_args().output.resolve()
    data = json.loads(DATA.read_text(encoding='utf-8'))
    render_http(data, output)
    render_mcp(data, output)
    print(f'Rendered HTTP routes and MCP input/output schemas into {output}')


if __name__ == '__main__':
    main()

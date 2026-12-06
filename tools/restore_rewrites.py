import hashlib
import json
from pathlib import Path
import re
import urllib.parse

TIKTOK = re.compile(r'tiktok|tik-tokapi|musical\\?\.ly|muscdn|_region=|mcc_mnc', re.I)


def load_sources(root):
    archive = root/'来源与哈希.json'
    if archive.exists():
        rows = json.loads(archive.read_text())
    else:
        rows = []
        for name in ['roots.json', 'dependencies.json', 'nested.json']:
            rows += json.loads((root/name).read_text())
    return rows


def verified_body(row, root):
    path = Path(row['snapshot'])
    if not path.is_absolute():
        path = root/path
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('Snapshot escapes source directory')
    body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != row['sha256']:
        raise ValueError('Snapshot hash mismatch: ' + row['url'])
    return body


def new_context(repo, source_root):
    lock = json.loads((repo/'audit/feature-resource-lock.json').read_text())
    rows = load_sources(source_root)
    by_url = {row['url']: row for row in rows if row.get('ok')}
    for pin in lock['script_pins']:
        parsed = urllib.parse.urlsplit(pin['fixed_url'])
        path = parsed.path.strip('/').split('/')
        immutable = parsed.hostname == 'raw.githubusercontent.com' and len(path) > 3 and re.fullmatch(r'[0-9a-f]{40}', path[2])
        release = parsed.hostname == 'github.com' and '/releases/download/' in parsed.path and '/latest/' not in parsed.path
        if parsed.scheme != 'https' or not (immutable or release):
            raise ValueError('Script version is not pinned')
        if pin['original_url'] not in by_url or by_url[pin['original_url']]['sha256'] != pin['sha256']:
            raise ValueError('Script pin is not linked to reviewed snapshot')
    return {'source_root': source_root, 'repo': repo, 'rows': rows,
            'by_url': by_url,
            'pins': {row['original_url']: row for row in lock['script_pins']},
            'data_pins': {row['original_url']: row for row in lock['mock_data_pins']},
            'passive_data_pins': lock.get('passive_data_pins', []),
            'scripts': {}, 'changes': [], 'compatibility': [], 'module_records': [], 'script_usage': {}}


def local_script(context, name, code, reason):
    context['scripts'][name] = code
    if not any(row.get('local_script') == name for row in context['changes']):
        context['changes'].append({'local_script': name, 'reason': reason, 'sha256': hashlib.sha256(code.encode()).hexdigest()})
    return name


def rewrite_script(url, context, phase=None):
    original, fragment = urllib.parse.urldefrag(url)
    if original not in context['pins']:
        raise ValueError('Script reference lacks reviewed version pin: ' + original)
    pin = context['pins'][original]
    context['script_usage'][original] = pin
    if '/wf021325/qx/' in original and original.endswith('/jd_price.js') and phase == 'script-request-body':
        body = (context['repo']/'scripts/mmb-capture.js').read_text()
        if fragment:
            raise ValueError('Local JD patch needs review of fragment arguments')
        return local_script(context, 'tix-mmb-capture.js', body, '只替换指定HTTPS接口的本地捕获入口；剔除原读取逻辑不用的5项；不显示请求体，显式透传结束；价格页面仍用原作者固定脚本')
    return pin['fixed_url'] + ('#' + fragment if fragment else '')


def mock_response(url, context):
    row = context['data_pins'].get(url)
    if not row:
        raise ValueError('Unknown echo-response data source')
    snapshot = context['by_url'].get(url)
    if not snapshot:
        raise ValueError('Mock data missing from source archive')
    body = verified_body(snapshot, context['source_root']).decode()
    json.loads(body)
    if hashlib.sha256(body.encode()).hexdigest() != row['sha256']:
        raise ValueError('Unexpected mock data version')
    for asset in context['passive_data_pins']:
        body = body.replace(asset['original_url'], asset['fixed_url'])
    name = 'tix-mock-' + row['sha256'][:10] + '.js'
    code = '$done({status:"HTTP/1.1 200 OK",headers:{"Content-Type":"application/json; charset=utf-8"},body:' + json.dumps(body, ensure_ascii=False) + '});\n'
    return local_script(context, name, code, '把原广告空响应改为本机返回，避免外跳或依赖动态远程正文')


def header_bridge(pattern, replacement, context):
    name = 'tix-youtube-request-path.js'
    code = '''const original = $request.url;
const modified = original.replace(new RegExp(PATTERN), REPLACEMENT);
const host = value => (value.match(/^https?:\\/\\/([^/]+)/i) || [])[1];
if (modified !== original && host(modified) === host(original)) {
    const path = modified.replace(/^https?:\\/\\/[^/]+/i, '') || '/';
    $done({path});
} else {
    $done({});
}
'''.replace('PATTERN', json.dumps(pattern)).replace('REPLACEMENT', json.dumps(replacement))
    return local_script(context, name, code, '用QX支持的请求path返回方式兼容原Surge同主机透明URL修改；不跨主机转发')


def native_rewrite(line, context):
    match = re.search(r'\s+(url(?:-and-header)?)\s+', line)
    if not match:
        raise ValueError('Not a native rewrite')
    pattern, keyword, action = line[:match.start()], match.group(1), line[match.end():]
    if 'link\\.zhihu\\.com' in line and re.search(r'\b302\s+http://\$4', line):
        context['changes'].append({'removed_rule': line, 'reason': '移除把HTTPS目标降为HTTP的跳转，保留网站原跳转行为'})
        return None
    fields = action.split(None, 1)
    operation = fields[0].lower()
    rest = fields[1] if len(fields) > 1 else ''
    if operation.startswith('script-'):
        rest = rewrite_script(rest, context, operation)
    elif operation == 'echo-response':
        data = re.search(r'echo-response\s+(https?://\S+)\s*$', rest)
        if data:
            return pattern + ' url script-echo-response ' + mock_response(data.group(1), context)
    elif operation in ['302', '307'] and rest in context['data_pins']:
        return pattern + ' url script-echo-response ' + mock_response(rest, context)
    return pattern + ' ' + keyword + ' ' + operation + (' ' + rest if rest else '')


def surge_rewrite(line, context):
    parts = line.rsplit(None, 2)
    if len(parts) != 3:
        raise ValueError('Unexpected Surge URL rewrite')
    pattern, replacement, action = parts
    if action.lower().startswith('reject'):
        return pattern + ' url ' + action.lower()
    if action in ['302', '307']:
        return native_rewrite(pattern + ' url ' + action + ' ' + replacement, context)
    if action == 'header':
        return pattern + ' url script-request-header ' + header_bridge(pattern, replacement, context)
    raise ValueError('Unsupported Surge action')


def surge_script(line, context):
    pattern = re.search(r'(?:^|,)pattern=(.*?),(?:requires-body|binary-body-mode|max-size|script-path)=', line)
    path = re.search(r'script-path=(https?://\S+)', line)
    kind = re.search(r'type=(http-request|http-response)', line)
    if not (pattern and path and kind):
        raise ValueError('Unknown Surge script declaration')
    suffix = 'body' if 'requires-body=1' in line else 'header'
    phase = 'request' if kind.group(1) == 'http-request' else 'response'
    return pattern.group(1) + ' url script-' + phase + '-' + suffix + ' ' + rewrite_script(path.group(1), context)


def collect_module(row, context):
    text = verified_body(row, context['source_root']).decode()
    if row['tag'] == '京东比价':
        text = text.split('*/', 1)[0]
    rewrites, filters, hosts = [], [], []
    section = ''
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(('#', ';', '//', '/*', '*')):
            continue
        if line.startswith('['):
            section = line.lower()
            continue
        if re.match(r'(?i)^hostname\s*=', line):
            hosts += [value.strip() for value in re.sub(r'%APPEND%|%INSERT%', '', line.split('=', 1)[1], flags=re.I).split(',') if value.strip()]
            continue
        if TIKTOK.search(line):
            context['changes'].append({'module': row['tag'], 'line': number, 'reason': 'TikTok相关重写保持关闭'})
            continue
        result = None
        if re.search(r'\s+url(?:-and-header)?\s+', line):
            result = native_rewrite(line, context)
        elif section == '[url rewrite]' or re.search(r'\s-\sreject(?:-\w+)?$', line, re.I):
            result = surge_rewrite(line, context)
        elif section == '[script]':
            result = surge_script(line, context)
        elif section == '[rule]':
            context['compatibility'].append({'module': row['tag'], 'line': number, 'source': line, 'reason': '未确认该Surge条件规则的QX等价语法，不用全局禁UDP替代'})
        elif re.match(r'(?i)^(host|domain|ip|user-agent)[\w-]*\s*,', line):
            filters.append(line)
        elif not re.fullmatch(r'\d{4}-\d{2}-\d{2}', line):
            raise ValueError(row['tag'] + ':' + str(number) + ': unrecognized resource line')
        if result:
            rewrites.append(result)
    context['module_records'].append({'tag': row['tag'], 'source_url': row['url'], 'source_sha256': row['sha256'], 'rewrites': len(rewrites), 'embedded_filters': len(filters), 'declared_hostnames': len(hosts)})
    return rewrites, filters, hosts

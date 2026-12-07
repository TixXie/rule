"""Generate the optional Google US route, retaining AI and rejection exceptions."""
import json
from pathlib import Path

BASE = 'https://raw.githubusercontent.com/TixXie/rule/quantumultx/'
URL = BASE+'dist/GoogleNonAI.list'
LOCAL_ACCOUNT = 'host-suffix, accounts.youtube.com, 自动选择'


def rows(text):
    return [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith(('#', ';', '//'))]


def suffix_match(host, suffix):
    return host == suffix or host.endswith('.'+suffix)


def ai_rules(repo):
    data = json.loads((repo/'audit/google-routing-domains.json').read_text())
    hosts = data['ai_suffixes']+[region+'-aiplatform.googleapis.com' for region in data['vertex_regions']]
    return ['host-suffix, '+host+', OpenAI' for host in dict.fromkeys(hosts)]


def protect_core(repo):
    path = repo/'dist/ManagedCore.list'
    text = path.read_text()
    guards = ai_rules(repo)
    keys = {tuple(row.split(', ')[:2]) for row in guards}
    kept = [line for line in text.splitlines() if not line.startswith('# Google AI 核心域名') and (not rows(line) or tuple(line.split(', ')[:2]) not in keys)]
    path.write_text('# Google AI 核心域名固定走 OpenAI，不随 Google 非 AI 资源停用。\n'+'\n'.join(guards+kept)+'\n')


def build_resource(repo):
    data = json.loads((repo/'audit/google-routing-domains.json').read_text())
    suffixes = list(dict.fromkeys(data['search_domains']+data['service_suffixes']))
    guards = ai_rules(repo)
    result = list(guards)
    seen = {tuple(row.split(', ')[:2]) for row in result}
    safe = {'safebrowsing.googleapis.com', 'safebrowsing.googleapis-cn.com'}
    custom = repo/'dist/CustomRoutes.list'
    text = custom.read_text()
    if LOCAL_ACCOUNT not in rows(text):
        custom.write_text(text.rstrip()+'\n# 保留旧本地 YouTube 登录例外；GoogleNonAI 停用时恢复原策略。\n'+LOCAL_ACCOUNT+'\n')
    for path in [custom, repo/'dist/ManagedCore.list']:
        for row in rows(path.read_text()):
            kind, host, policy = [part.strip() for part in row.split(',')]
            if kind not in {'host', 'host-suffix'} or not any(suffix_match(host, suffix) for suffix in suffixes):
                continue
            key = (kind, host)
            if key in seen:
                continue
            seen.add(key)
            if policy not in {'reject', 'OpenAI'} and host not in safe:
                policy = '美国节点'
            result.append(', '.join([kind, host, policy]))
    for host in sorted(safe):
        key = ('host', host)
        if key not in seen:
            result.append('host, '+host+', direct')
            seen.add(key)
    for host in suffixes:
        if ('host-suffix', host) not in seen:
            result.append('host-suffix, '+host+', 美国节点')
    header = '# Google 非 AI 服务 → 美国节点；AI → OpenAI；保留原广告拦截和安全浏览例外。\n# 独立停用此资源可恢复常规分流；不要设置 force-policy（会覆盖 AI/拦截例外）。\n'
    (repo/'dist/GoogleNonAI.list').write_text(header+'\n'.join(result)+'\n')
    return len(result)


def attach_resource(lines):
    existing = [line for line in lines if line.split(',', 1)[0].strip() == URL]
    resource = existing[0] if existing else URL+', tag=Google非AI（美国）, update-interval=86400, opt-parser=false, enabled=true'
    if 'force-policy=' in resource:
        raise ValueError('Google AI and rejection exceptions require per-rule policies')
    remaining = [line for line in lines if line.split(',', 1)[0].strip() != URL]
    index = next((i for i, line in enumerate(remaining) if '/dist/CustomRoutes.list' in line or '/dist/ManagedCore.list' in line), None)
    if index is None:
        raise ValueError('Expected managed resources')
    return remaining[:index]+[resource]+remaining[index:]


def prioritize_a1(lines):
    result = []
    for line in lines:
        if line.strip() and not line.lstrip().startswith(('#', ';', '//')):
            kind, body = line.split('=', 1)
            parts = [part.strip() for part in body.split(',')]
            if parts[0] in {'自动选择', '美国节点'}:
                candidates = parts[1:]
                novix = [v for v in candidates if 'novixlink' in v.lower() or v == 'VPS-US-Reality']
                regular = [v for v in candidates if v not in novix]
                ordered = [v for v in regular if 'e2' not in v.lower()]+[v for v in regular if 'e2' in v.lower()]+novix
                line = kind+'='+', '.join([parts[0]]+ordered)
        result.append(line)
    return result


if __name__ == '__main__':
    repo = Path(__file__).resolve().parents[1]
    protect_core(repo)
    print(json.dumps({'google_rule_count': build_resource(repo)}))

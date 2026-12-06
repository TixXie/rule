import argparse
import hashlib
import ipaddress
import json
from pathlib import Path

POLICIES = {
    'WeChat.list': 'direct', 'iOSUpdate.list': 'reject', 'Direct.list': 'direct', 'Advertising.list': 'reject',
    'Tracking.list': 'reject', 'OpenAI.list': 'OpenAI', 'TikTok.list': 'TikTok',
    'Google.list': '自动选择', 'Media.list': '流媒体', 'CN.list': 'direct',
    'Apple.list': 'direct', 'Telegram.list': '社交媒体',
    'Proxy.list': '自动选择',
}
TYPES = {'DOMAIN': 'host', 'DOMAIN-SUFFIX': 'host-suffix', 'DOMAIN-KEYWORD': 'host-keyword',
         'HOST': 'host', 'HOST-SUFFIX': 'host-suffix', 'HOST-KEYWORD': 'host-keyword',
         'IP-CIDR': 'ip-cidr', 'IP-CIDR6': 'ip6-cidr', 'IP-ASN': 'ip-asn',
         'USER-AGENT': 'user-agent', 'GEOIP': 'geoip'}
SAFE_BROWSING = {'safebrowsing.googleapis.com', 'safebrowsing.googleapis-cn.com',
                 'token.safebrowsing.apple', 'safebrowsing.urlsec.qq.com'}
AI_HOSTS = ['claude.ai', 'anthropic.com', 'x.ai', 'grok.com', 'poe.com', 'poecdn.net',
            'githubcopilot.com', 'copilot.microsoft.com', 'aistudio.google.com',
            'ai.google.dev', 'generativelanguage.googleapis.com']


def compile_all(repo):
    bundles = {}
    report = {}
    for filename, policy in POLICIES.items():
        path = repo/filename
        source = path.read_text()
        seen = set()
        rules = []
        findings = []
        for number, line in enumerate(source.splitlines(), 1):
            value = line.split(' //', 1)[0].strip()
            if not value or value.startswith(('#', ';', '//')):
                continue
            fields = [part.strip() for part in value.split(',')]
            if len(fields) < 2 or fields[0] not in TYPES:
                raise ValueError(f'{filename}:{number}: unknown rule syntax')
            kind, target = TYPES[fields[0]], fields[1]
            reason = None
            if filename == 'Tracking.list' and target in SAFE_BROWSING:
                reason = '不把安全浏览服务当作普通跟踪器阻断'
            elif kind == 'geoip' and len(target) != 2:
                reason = '非国家代码 GEOIP 分类不作为 QX 原生规则启用，域名规则仍保留'
            elif filename == 'OpenAI.list' and kind == 'ip-asn' and target == '20473':
                reason = '整个云厂商 ASN 范围过宽，未验证其作为 AI 专属路由的必要性'
            if reason:
                findings.append({'line': number, 'rule': value, 'action': 'excluded_from_native_output', 'reason': reason})
                continue
            if kind in ['ip-cidr', 'ip6-cidr']:
                ipaddress.ip_network(target, strict=False)
            key = (kind, target.lower())
            if key in seen:
                findings.append({'line': number, 'rule': value, 'action': 'deduplicated'})
                continue
            seen.add(key)
            rules.append(', '.join([kind, target, policy]))
            legacy_flags = [part for part in fields[2:] if part in ['no-resolve', 'extended-matching']]
            if legacy_flags:
                findings.append({'line': number, 'action': 'native_three_field_output', 'legacy_flags': legacy_flags})
        if filename == 'OpenAI.list':
            for host in AI_HOSTS:
                if ('host-suffix', host) not in seen and ('host', host) not in seen:
                    rules.append('host-suffix, ' + host + ', OpenAI')
        header = ['# QX 原生三字段规则；由 tools/compile_rules.py 从仓库源列表生成。',
                  '# 源列表的作者和来源注释保留在仓库根目录；本文件不是第三方脚本。',
                  '# Source: ' + filename, '# Policy: ' + policy]
        bundles[filename] = '\n'.join(header + rules) + '\n'
        report[filename] = {'source_sha256': hashlib.sha256(source.encode()).hexdigest(),
                            'native_rule_count': len(rules), 'findings': findings}
    return bundles, report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    bundles, report = compile_all(args.repo)
    target = args.repo/'dist'
    target.mkdir(exist_ok=True)
    for name, content in bundles.items():
        (target/name).write_text(content)
    (target/'build-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print('Compiled', len(bundles), 'native QX rule lists; source lists unchanged.')

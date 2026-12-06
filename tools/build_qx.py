import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import urllib.parse
import zipfile
from compile_rules import compile_all, POLICIES
from profile_checks import prepare_profile


def parse_sections(text):
    sections = {}
    current = None
    for line in text.splitlines():
        if re.fullmatch(r'\[[a-z_]+\]', line.strip()):
            current = line.strip()[1:-1]
            sections[current] = []
        elif current:
            sections[current].append(line)
    return sections


def live(lines):
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith(('#', ';', '//'))]


def setting(line, key, value):
    pattern = re.compile(r'(?:^|,)\s*' + re.escape(key) + r'\s*=\s*[^,]*')
    match = pattern.search(line)
    if match:
        prefix = ', ' if line[match.start():].startswith(',') else ''
        return line[:match.start()] + prefix + key + '=' + value + line[match.end():]
    return line + ', ' + key + '=' + value


def configuration_template(repo, values):
    text = (repo/'main.conf.template').read_text()
    for key, value in values.items():
        text = text.replace('@@' + key + '@@', value)
    policies = live(parse_sections(text)['policy'])
    if any('@@' in line for line in policies):
        raise ValueError('Unresolved policy template variable')
    return parse_sections(text)


def audited_resources(repo, sections, mode, template):
    bundles, report = compile_all(repo)
    result = []
    for filename, policy in POLICIES.items():
        result.append('https://raw.githubusercontent.com/TixXie/rule/quantumultx/dist/' + filename + ', tag=' + filename[:-5] + ', update-interval=86400, opt-parser=false, enabled=' + ('true' if mode == 'remote' else 'false'))
    for line in live(sections.get('filter_remote', [])):
        if not line.startswith('https://raw.githubusercontent.com/TixXie/rule/quantumultx/'):
            result.append(setting(line, 'enabled', 'false'))
    resources = []
    for line in template['filter_remote']:
        resources.extend(result if line.strip() == '@@AUDITED_RULE_RESOURCES@@' else [line])
    sections['filter_remote'] = resources
    sections['rewrite_remote'] = [setting(line, 'enabled', 'false') for line in live(sections.get('rewrite_remote', []))]
    sections['rewrite_local'] = ['# 原地区重写保留在原始配置备份中，新版默认不启用。']
    certificate = [line for line in sections.get('mitm', []) if re.match(r'\s*(passphrase|p12)\s*=', line)]
    sections['mitm'] = [line for line in template['mitm'] if '@@PRIVATE_CERTIFICATE@@' not in line] + certificate
    dns = []
    for line in live(sections.get('dns', [])):
        if re.match(r'server\s*=\s*[\d.a-fA-F:]+$', line):
            continue
        if re.match(r'address\s*=\s*/raw\.githubusercontent\.com/', line):
            continue
        dns.append(line)
    sections['dns'] = dns + [line for line in live(template['dns']) if line not in dns]
    inline = []
    if mode == 'local':
        for filename, text in bundles.items():
            inline += ['# 仓库原生规则：' + filename] + live(text.splitlines())
    return inline, report


def build(source, output, rules_source='local'):
    repo = Path(__file__).resolve().parents[1]
    if output.resolve().is_relative_to(repo):
        raise ValueError('Private output must be outside the Git repository')
    original = source.read_text()
    sections = parse_sections(original)
    protected = {name: live(sections.get(name, [])) for name in ['server_local', 'server_remote']}
    original_certificate = [line for line in sections.get('mitm', []) if re.match(r'\s*(passphrase|p12)\s*=', line)]
    nodes = live(sections['server_local'])
    names = [re.search(r'(?:^|,)\s*tag\s*=\s*([^,]+)', line).group(1).strip() for line in nodes]
    if len(names) != len(set(names)):
        raise ValueError('Duplicate local node tags')
    us = [name for name in names if re.search(r'美国|圣何塞|SanJose|\bUS\b', name, re.I)]
    if not names or not us:
        raise ValueError('Need local self-hosted nodes and at least one US node')
    ix_nodes = [name for name in names if name.startswith('深圳IX')]
    direct_nodes = [name for name in names if name not in ix_nodes]
    if not ix_nodes or not direct_nodes:
        raise ValueError('Need separate IX and direct self-hosted tiers')
    ix_nodes.sort(key=lambda name: ('东京' not in name, names.index(name)))
    direct_nodes.sort(key=lambda name: ('Tokyo' not in name, names.index(name)))
    preferred = ix_nodes + direct_nodes
    us = sorted(us, key=lambda name: (not name.startswith('VPS-US'), names.index(name)))
    airports = []
    for line in live(sections['server_remote']):
        if re.search(r'enabled\s*=\s*false', line):
            continue
        fragment = urllib.parse.parse_qsl(urllib.parse.urlsplit(line.split(',', 1)[0]).fragment)
        if any(key.lower() in ['sfilter', 'srename'] for key, value in fragment):
            raise ValueError('Custom subscription JavaScript parameters require separate review')
        match = re.search(r'(?:^|,)\s*tag\s*=\s*([^,]+)', line)
        if match:
            airports.append(match.group(1).strip())
    if not airports:
        raise ValueError('No enabled backup subscriptions')
    resource_regex = '^(?:' + '|'.join(re.escape(name) for name in airports) + ')$'
    metadata_regex = '^((?!(剩余|流量|套餐|到期|重置|官网|公告|订阅|地址)).)*$'
    us_regex = r'(?i)(美国|美國|🇺🇸|United.?States|America|\bUS\b)'
    us_ix = [name for name in ix_nodes if name in us]
    us_direct = [name for name in direct_nodes if name in us]
    lock = json.loads((repo/'audit/resource-lock.json').read_text())
    block_updates = any('/iOSUpdate.list' in line and 'enabled=false' not in line and re.search(r'force-policy\s*=\s*reject(?:,|$)', line) for line in live(sections.get('filter_remote', [])))
    block_updates = block_updates or any(line.startswith('static=iOS更新, reject') for line in live(sections.get('policy', [])))
    template = configuration_template(repo, {'SELF_NODES': ', '.join(preferred), 'US_AUTO_NODES': ', '.join(us_ix + us_direct),
                                    'US_MANUAL_NODES': ', '.join(us), 'AIRPORT_REGEX': resource_regex,
                                    'METADATA_REGEX': metadata_regex, 'US_REGEX': us_regex,
                                    'PARSER_URL': lock['runtime_parser']['url'],
                                    'IOS_UPDATE_DEFAULT': 'reject, direct' if block_updates else 'direct, reject'})
    policies = live(template['policy'])
    sections['policy'] = policies
    managed_general = {line.split('=', 1)[0].strip() for line in live(template['general'])}
    general = [line for line in live(sections.get('general', [])) if line.split('=', 1)[0].strip() not in managed_general | {'geo_location_checker'}]
    general += live(template['general'])
    sections['general'] = general
    inline_rules, rule_review = audited_resources(repo, sections, rules_source, template)
    local = [
        '# 本地私网和安全浏览服务直连；个人例外规则优先于普通远程规则。',
        'ip-cidr, 10.0.0.0/8, direct', 'ip-cidr, 127.0.0.0/8, direct',
        'ip-cidr, 172.16.0.0/12, direct', 'ip-cidr, 192.168.0.0/16, direct',
        'ip-cidr, 169.254.0.0/16, direct', 'ip-cidr, 224.0.0.0/4, direct',
        'host, safebrowsing.googleapis.com, direct', 'host, safebrowsing.googleapis-cn.com, direct',
        'host, token.safebrowsing.apple, direct', 'host, safebrowsing.urlsec.qq.com, direct',
        '# AI 独立固定美国出口，健康检查不修改 OpenAI 组。',
    ]
    ai = ['openai.com', 'chatgpt.com', 'oaistatic.com', 'oaiusercontent.com', 'claude.ai', 'anthropic.com', 'x.ai', 'grok.com', 'poe.com', 'poecdn.net', 'githubcopilot.com', 'copilot.microsoft.com']
    local += ['host-suffix, ' + domain + ', OpenAI' for domain in ai]
    local += ['host, gemini.google.com, OpenAI', 'host, aistudio.google.com, OpenAI',
              'host, ai.google.dev, OpenAI', 'host, generativelanguage.googleapis.com, OpenAI',
              'host, copilot-proxy.githubusercontent.com, OpenAI',
              '# 显式保留 PayPal 走代理的原始意图，页面相关域名统一出口。']
    local += ['host-suffix, ' + domain + ', 自动选择' for domain in ['paypal.com', 'paypal.me', 'paypal-mktg.com', 'paypalobjects.com']]
    seen = {(line.split(',')[0].strip().lower(), line.split(',')[1].strip().lower()) for line in local if not line.startswith('#')}
    duplicates = 0
    for line in sections['filter_local']:
        stripped = line.strip()
        if stripped.startswith('# 仓库原生规则：'):
            break
        if not stripped or stripped.startswith(('#', ';', '//')):
            continue
        if stripped.startswith('-'):
            local.append('# 原配置停用项：' + stripped)
            continue
        fields = [part.strip() for part in stripped.split(',')]
        kind = fields[0].lower()
        if kind in ['geoip', 'final']:
            continue
        if len(fields) < 3:
            raise ValueError('Malformed local rule')
        domain = fields[1].lower()
        if kind == 'host-keyword' and domain == 'google':
            continue
        if kind == 'host-suffix' and re.fullmatch(r'\d+\.\d+\.\d+\.\d+', domain):
            kind = 'ip-cidr';domain += '/32'
        key = (kind, domain)
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        policy = '自动选择' if fields[2] == 'proxy' else fields[2]
        if domain.startswith('xai.'):
            policy = 'OpenAI'
        local.append(', '.join([kind, domain, policy] + fields[3:]))
    insertion = template['filter_local'].index('@@PRIVATE_EXCEPTIONS@@')
    local = template['filter_local'][:insertion] + local + inline_rules + template['filter_local'][insertion+1:]
    sections['filter_local'] = local
    tasks = [setting(line, 'enabled', 'false') for line in live(sections.get('task_local', [])) if 'prefer-self-hosted.js' not in line]
    sections['task_local'] = tasks + template['task_local']
    rendered = '# TixXie 私有 QX 配置：IX 优先，直连自动备用，机场与 AI 手动；第三方重写默认关闭。\n'
    for name, lines in sections.items():
        rendered += '\n[' + name + ']\n' + '\n'.join(lines).strip('\n') + '\n'
    rendered = prepare_profile(rendered)
    parsed = parse_sections(rendered)
    groups = {line.split('=', 1)[1].split(',')[0].strip() for line in policies}
    targets = groups | set(names) | {'direct', 'proxy', 'reject'}
    for line in live(parsed['filter_local']):
        fields = [part.strip() for part in line.split(',')]
        target = fields[1] if fields[0] == 'final' else fields[2]
        if target not in targets:
            raise ValueError('Undefined policy: ' + target)
    for name, lines in protected.items():
        assert live(parsed[name]) == lines, name
    assert [line for line in parsed['mitm'] if re.match(r'\s*(passphrase|p12)\s*=', line)] == original_certificate
    graph = {}
    for line in policies:
        kind, body = line.split('=', 1)
        parts = [part.strip() for part in body.split(',')]
        candidates = [part for part in parts[1:] if '=' not in part]
        for candidate in candidates:
            if candidate not in targets:
                raise ValueError('Undefined policy candidate: ' + candidate)
        graph[parts[0]] = [candidate for candidate in candidates if candidate in groups]
    def visit(name, trail):
        if name in trail:
            raise ValueError('Policy cycle: ' + name)
        for child in graph[name]:
            visit(child, trail + [name])
    for group in graph:
        visit(group, [])
    for name in ['自动选择', '美国节点']:
        line = next(line for line in policies if line.startswith('available=' + name + ','))
        candidates = [part.strip() for part in line.split(',')[1:]]
        assert all(candidate in names for candidate in candidates)
        assert not graph[name], 'Native available must contain leaf nodes only'
        direct_seen = False
        for candidate in candidates:
            if candidate not in ix_nodes:
                direct_seen = True
            elif direct_seen:
                raise ValueError('IX candidates must precede every direct candidate')
    def check_ai(name):
        if name in ['自动选择', '美国节点']:
            raise ValueError('AI must not depend on automatically managed policies')
        line = next(line for line in policies if line.split('=', 1)[1].split(',')[0].strip() == name)
        if not line.startswith('static='):
            raise ValueError('AI descendants must remain manual static policies')
        for child in graph[name]:
            check_ai(child)
    check_ai('OpenAI')
    evidence = {'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                'self_hosted_nodes': len(names), 'US_self_hosted_nodes': len(us), 'enabled_backup_subscriptions': len(airports),
                'local_duplicates_removed': duplicates, 'preserved_sections': ['server_local', 'server_remote'],
                'certificate_material_preserved': True, 'IX_tier_nodes': len(ix_nodes), 'direct_tier_nodes': len(direct_nodes),
                'airport_selection': 'manual_only', 'third_party_rewrites_enabled': False,
                'MITM_hostnames_enabled': False, 'rules_source': rules_source,
                'automatic_groups': ['自动选择', '美国节点'], 'native_available_only': True, 'new_runtime_tasks': 0, 'AI_group': 'OpenAI',
                'AI_no_automatic_descendants': True, 'QX_runtime_import_tested': False}
    save_export(output, source, rendered, evidence, rule_review)


def save_export(output, source, rendered, evidence, rule_review):
    output.mkdir(parents=True, exist_ok=False)
    output.chmod(0o700)
    (output/'.gitignore').write_text('*\n')
    (output/'优化配置.conf').write_text(rendered)
    shutil.copyfile(source, output/'原始配置备份.conf')
    (output/'静态验证.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+'\n')
    (output/'规则生成审查.json').write_text(json.dumps(rule_review, ensure_ascii=False, indent=2)+'\n')
    readme = '''# 私有 QX 优化包

1. 先保留当前 QX 配置，关闭旧“自建优先与机场备用”任务，再新增导入“优化配置.conf”，不要覆盖唯一备份；运行模式选择“分流/规则”模式。
2. 新版使用 QX 原生 available，不需要复制或运行任何健康检查脚本。若使用过上轮包，请关闭旧“自建优先与机场备用”或“IX优先与直连备用”任务。
3. “自动选择”“美国节点”的候选只包含自建节点：IX 在前、自建直连在后，原生策略选择第一条可用线路。两层都失败也不会自动启用机场。要用机场，先在“机场手选”选节点，再把 Final 或业务组手动切到它。原生策略按触发条件检查，不是定时秒级切换，也不保证 IX 恢复后立即主动回切；需要时手动测速刷新策略。
4. “OpenAI”始终手动选择美国节点，默认首项为现有美国直连 VPS；请导入后确认所选节点。要用机场作为 AI 备用，请先在“机场美国手选”选节点，再把“OpenAI”切到该组；它不依赖 available 或自动测速组。机场地区及 AI 服务可用性均需在实际 QX 中检查。
5. 国内影音默认 direct；需要港台区域内容时手动选择合适机场地区。按原配置保留了 iOS 更新阻断，但会影响系统安全补丁检查；若不需要，在“iOS更新”组选择 direct。DNS 简化为两个国内解析器，保留原腾讯域名定向 DNS，去掉固定 GitHub IP 和海外明文 DNS 混用。
6. 第三方重写、原 TikTok 地区改写和 MITM 主机名默认关闭，原订阅与证书材料仍在备份。定位修改、天气增强、京东比价、Sub-Store、BoxJS、去广告解密重写将不再自动运行；基础广告域名拦截仍有效。原明文 IP 位置查询也不再启用。启用任何可选模块前请阅读审计报告并锁定相应脚本版本。
7. 包内含机场订阅、节点认证和 MITM 证书，只保留在私有目录，不能上传公共 GitHub、群聊或公开网盘。源规则、主模板、编译工具、审查清单在 TixXie/rule。默认把原生规则内嵌到本地配置，因此即使 GitHub 新资源还没推送也可导入。
8. 查看任务日志确认接口正常；静态检查和模拟测试不等同于手机 QX 的导入、真实故障切换或 AI 服务验收。任何“未发现恶意证据”都不是对未来远程版本或全部隐藏行为的保证。

关闭 MITM 解密不会关闭节点本身的 VLESS/REALITY 加密；这两种功能是独立的。

导入后确认 Final 选的是“自动选择”，AI 的 OpenAI 组选择了你指定的美国节点。查看一次普通海外网站和一次 AI 请求的分流日志：前者应落到 IX 或自建直连，后者应落到 OpenAI 手选节点。两层自建同时不可用时，手动把 Final 切到“机场手选”。

临时绕过自动主备：在 Final 选“自建手选”或“机场手选”。回退：导入原始配置备份.conf。
'''
    (output/'使用说明.md').write_text(readme)
    audit = Path(__file__).resolve().parents[1]/'audit'
    report = (audit/'SECURITY_REVIEW.md').read_text().replace('../dist/build-report.json', './规则生成审查.json')
    (output/'资源审计报告.md').write_text(report)
    for name in ['resource-lock.json', 'local-rule-review.json', 'javascript-syntax-review.json']:
        shutil.copyfile(audit/name, output/name)
    for file in output.iterdir():
        file.chmod(0o600)
    archive = output/'QX优化私有包.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in ['优化配置.conf', '原始配置备份.conf', '使用说明.md', '静态验证.json', '规则生成审查.json', '资源审计报告.md', 'resource-lock.json', 'local-rule-review.json', 'javascript-syntax-review.json']:
            z.write(output/name, name)
    archive.chmod(0o600)
    print(json.dumps(evidence, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--rules-source', choices=['local', 'remote'], default='local')
    args = parser.parse_args()
    build(args.input, args.output, args.rules_source)

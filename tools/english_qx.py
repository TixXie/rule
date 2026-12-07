"""English display names with Chinese comments and unchanged rule selectors."""
from pathlib import Path
import re
from build_qx import parse_sections, live
from google_non_ai_resource import BASE
from qx_node_order import active, node_tag, check_order

NAMES = {
    '自动选择': 'Auto Select', '美国节点': 'US Nodes', '自建手选': 'Self Hosted',
    '机场自动': 'Airport Auto', '机场美国自动': 'Airport US Auto',
    '流媒体': 'Streaming', '社交媒体': 'Social Media', '机场专线': 'Airport Services',
    '深圳IX-东京A1-1': 'IX-Tokyo-A1-1', '深圳IX-东京A1-2': 'IX-Tokyo-A1-2',
    '深圳IX-东京E2-AMD': 'IX-Tokyo-E2-AMD', '深圳IX-东京E2-2-AMD': 'IX-Tokyo-E2-2-AMD',
    '深圳IX-圣何塞A1-1': 'IX-SanJose-A1-1', '深圳IX-圣何塞A1-2': 'IX-SanJose-A1-2',
    '深圳IX-圣何塞E2-AMD': 'IX-SanJose-E2-AMD', '深圳IX-圣何塞E2-2-AMD': 'IX-SanJose-E2-2-AMD',
    '深圳IX-美国NovixLink': 'IX-US-NovixLink', '赔钱': 'PQ-Legacy',
    'iOS更新拦截': 'iOS Update Blocking', 'Google非AI（美国）': 'Google Non-AI (US)',
    'TixXie补充分流': 'TixXie Custom Routes', 'TixXie统一分流': 'TixXie Core Routes',
    'TixXie功能保留': 'TixXie Enhancements',
}
RESOURCES = ['iOSUpdate.list', 'GoogleNonAI.list', 'CustomRoutes.list', 'ManagedCore.list']


def rename_tag(line):
    return re.sub(r'((?:^|,)\s*tag\s*=\s*)([^,]+)', lambda m: m[1]+NAMES.get(m[2].strip(), m[2].strip()), line)


def translate_rule(line):
    if not active(line):
        return line
    fields = [v.strip() for v in line.split(',')]
    index = 1 if fields[0].lower() == 'final' else 2
    if len(fields) > index and fields[index] in NAMES:
        fields[index] = NAMES[fields[index]]
        return ', '.join(fields)
    return line


def build_resources(repo):
    output = repo/'dist/en'
    output.mkdir(exist_ok=True)
    for name in RESOURCES:
        source = (repo/'dist'/name).read_text()
        translated = '\n'.join(translate_rule(line) for line in source.splitlines())+'\n'
        (output/name).write_text(translated)


def convert(text):
    section = None
    result = []
    for line in text.splitlines():
        if re.fullmatch(r'\[[a-z_]+\]', line.strip()):
            section = line.strip()[1:-1]
        elif active(line):
            if section == 'policy':
                kind, body = line.split('=', 1)
                parts = [v.strip() for v in body.split(',')]
                translated = [NAMES.get(v, v) for v in parts]
                if translated != parts:
                    line = kind+'='+', '.join(translated)
            elif section in {'server_local', 'server_remote', 'filter_remote', 'rewrite_remote'}:
                line = rename_tag(line)
                if section == 'filter_remote':
                    for name in RESOURCES:
                        line = line.replace(BASE+'dist/'+name, BASE+'dist/en/'+name)
            elif section == 'filter_local':
                line = translate_rule(line)
        result.append(line)
    return '\n'.join(result)+'\n'


def check_profile(chinese, english, repo):
    from desktop_route_additions import WEBSITES, AI_RULES
    from check_google_routes import route
    a, b = parse_sections(chinese), parse_sections(english)
    assert convert(english) == english
    assert len(live(a['policy'])) == len(live(b['policy']))
    groups = {line.split('=', 1)[1].split(',', 1)[0].strip() for line in live(b['policy'])}
    tags = {node_tag(line) for line in b['server_local'] if active(line)}
    allowed = groups | tags | {'direct', 'reject', 'proxy'}
    count = 0
    local = [row for row in live(b['filter_local']) if len(row.split(',')) == 3]
    remote = []
    for name in RESOURCES:
        source = live((repo/'dist'/name).read_text().splitlines())
        translated = live((repo/'dist/en'/name).read_text().splitlines())
        assert [line.split(',')[:2] for line in source] == [line.split(',')[:2] for line in translated]
        for row in translated:
            assert row.split(',')[-1].strip() in allowed
        remote += translated
    for row in live(b['filter_local']):
        assert row.split(',')[-1].strip() in allowed
    for line in live(b['policy']):
        parts = [v.strip() for v in line.split('=', 1)[1].split(',')]
        assert parts[0].isascii()
        for candidate in parts[1:]:
            if '=' not in candidate:
                assert candidate in allowed
    for section in ['server_local', 'server_remote', 'filter_remote', 'rewrite_remote']:
        for line in b[section]:
            match = re.search(r'(?:^|,)\s*tag\s*=\s*([^,]+)', line)
            if match:
                assert match[1].strip().isascii()
    for mode in ['ordered', 'type-priority', 'specificity']:
        for kind, target, expected in WEBSITES+AI_RULES:
            host = 'test-'+target+'.example.org' if kind == 'host-keyword' else target
            assert route(host, local+remote, mode) == NAMES.get(expected, expected)
            count += 1
    assert [line for line in chinese.splitlines() if line.lstrip().startswith(('#', ';', '//'))] == [line for line in english.splitlines() if line.lstrip().startswith(('#', ';', '//'))]
    order = check_order(b, b)
    return {'English_names_and_policy_references_valid': True, 'Chinese_comments_preserved': True,
            'English_resource_selectors_unchanged': True, 'routing_assertions': count, 'node_order': order}

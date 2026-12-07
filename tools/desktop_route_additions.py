"""Explicit additions selected from the user's desktop QX profile."""
from check_google_routes import route

WEBSITES = [
    ('host-suffix', 'claude.com', 'OpenAI'),
    ('host-suffix', 'ai.studio', 'OpenAI'),
    ('host-suffix', 'figma.com', '美国节点'),
    ('host-suffix', 'threads.com', '社交媒体'),
    ('host-suffix', 'mapbox.com', '美国节点'),
    *[('host-suffix', host, '自动选择') for host in [
        'docker.io', 'ghcr.io', 'appium.io', 'amazon.com', 'snap.com',
        'branch.io', 'ptgui.com', 'alfredapp.com', 'fenda.cloud',
        'ashcloud.io', '365vpn.org', 'wgetcloud.ltd']],
]
AI_RULES = [
    ('host', 'alkalimakersuite-pa.clients6.google.com', 'OpenAI'),
    *[('host-suffix', host, 'OpenAI') for host in [
        'deepmind.com', 'generativeai.google',
        'proactivebackend-pa.googleapis.com', 'apis.google.com',
        'colab.research.google.com', 'developerprofiles.google.com']],
    *[('host-keyword', word, 'OpenAI') for word in [
        'grok', 'antigravity', 'copilot', 'colab', 'developerprofiles',
        'generativelanguage']],
]
ADDITIONS = [', '.join(row) for row in WEBSITES+AI_RULES]
MARKER = '# 从电脑配置补充的网站与 AI 分流；原 Google 组映射为美国节点。'


def add_routes(lines):
    active = {line.strip() for line in lines}
    missing = [row for row in ADDITIONS if row not in active]
    if not missing:
        return list(lines)
    return [MARKER]+missing+['']+list(lines)


def check_routes(repo, local):
    from google_non_ai_resource import rows
    resources = [rows((repo/'dist'/name).read_text()) for name in [
        'iOSUpdate.list', 'GoogleNonAI.list', 'CustomRoutes.list', 'ManagedCore.list']]
    count = 0
    local_rows = [row for row in rows('\n'.join(local)) if len(row.split(',')) == 3]
    for enabled in [True, False]:
        remote = resources[0]+(resources[1] if enabled else [])+resources[2]+resources[3]
        for mode in ['ordered', 'type-priority', 'specificity']:
            for kind, target, expected in WEBSITES+AI_RULES:
                host = 'test-'+target+'.example.org' if kind == 'host-keyword' else target
                actual = route(host, local_rows+remote, mode)
                assert actual == expected, (enabled, mode, host, actual, expected)
                count += 1
    assert add_routes(add_routes(local)) == add_routes(local)
    return {'added_rules': len(ADDITIONS), 'website_rules': len(WEBSITES),
            'AI_rules': len(AI_RULES), 'routing_assertions': count,
            'google_resource_enabled_disabled_checked': True,
            'native_QX_tested': False}

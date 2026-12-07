"""Check enabled/disabled domain routing under common QX matching modes."""
import json
from pathlib import Path
from google_non_ai_resource import rows, suffix_match, attach_resource, prioritize_a1, URL


def route(host, rules, mode):
    candidates = []
    for index, row in enumerate(rules):
        kind, target, policy = [v.strip() for v in row.split(',')]
        matched = (kind == 'host' and host == target) or (kind == 'host-suffix' and suffix_match(host, target)) or (kind == 'host-keyword' and target in host)
        if matched:
            rank = {'host': 0, 'host-suffix': 1, 'host-keyword': 2}[kind]
            key = (index,) if mode == 'ordered' else (rank, -len(target) if mode == 'specificity' else 0, index)
            candidates.append((key, policy))
    return min(candidates)[1] if candidates else None


def check(repo):
    optional = rows((repo/'dist/GoogleNonAI.list').read_text())
    fallback = rows((repo/'dist/CustomRoutes.list').read_text())+rows((repo/'dist/ManagedCore.list').read_text())
    us = ['www.google.com', 'www.google.com.hk', 'www.google.co.jp', 'www.youtube.com', 'accounts.youtube.com', 'youtubei.googleapis.com', 'rr1.googlevideo.com', 'i.ytimg.com', 'mail.google.com', 'maps.google.com', 'drive.google.com', 'dl.google.com', 'clientservices.googleapis.com']
    ai = ['gemini.google.com', 'aistudio.google.com', 'ai.google.dev', 'generativelanguage.googleapis.com', 'notebooklm.google.com', 'notebooklm.google', 'us-central1-aiplatform.googleapis.com', 'aiplatform.googleapis.com', 'antigravity.google', 'cloudaicompanion.googleapis.com']
    blocked = ['ads.youtube.com', 'pagead.google.com', 'csi.gstatic.com']
    count = 0
    for mode in ['ordered', 'type-priority', 'specificity']:
        for enabled in [True, False]:
            local = ['host, safebrowsing.googleapis.com, direct', 'host, safebrowsing.googleapis-cn.com, direct']
            rules = local+(optional if enabled else [])+fallback
            expected = {host: 'OpenAI' for host in ai}
            expected.update({host: 'reject' for host in blocked})
            expected.update({host: 'direct' for host in ['safebrowsing.googleapis.com', 'safebrowsing.googleapis-cn.com']})
            if enabled:
                expected.update({host: '美国节点' for host in us})
            else:
                expected.update({'www.google.com': '自动选择', 'www.youtube.com': '流媒体', 'accounts.youtube.com': '自动选择'})
            for host, policy in expected.items():
                actual = route(host, rules, mode)
                assert actual == policy, (mode, enabled, host, actual, policy)
                count += 1
    for host in ['notgoogle.com', 'google.com.example.org', 'gemini.com']:
        assert route(host, optional, 'ordered') is None, host
    assert route('gemini.com', fallback, 'ordered') != 'OpenAI'
    original = ['available=自动选择, IX-E2, 深圳IX-美国NovixLink, IX-A1, VPS-US-Reality, direct-A1, direct-E2', 'static=OpenAI, US-E2, US-A1', 'available=美国节点, VPS-US-Reality, US-E2, 深圳IX-美国NovixLink, US-A1']
    assert prioritize_a1(original) == ['available=自动选择, IX-A1, direct-A1, IX-E2, direct-E2, 深圳IX-美国NovixLink, VPS-US-Reality', original[1], 'available=美国节点, US-A1, US-E2, VPS-US-Reality, 深圳IX-美国NovixLink']
    assert prioritize_a1(prioritize_a1(original)) == prioritize_a1(original)
    resources = [URL+', tag=Google, enabled=false', 'https://example.org/dist/CustomRoutes.list, enabled=true']
    assert attach_resource(attach_resource(resources)) == attach_resource(resources)
    assert 'enabled=false' in attach_resource(resources)[0]
    return {'routing_assertions': count, 'matching_models': ['ordered', 'type-priority', 'specificity'], 'enabled_disabled_checked': True, 'live_QX_engine_tested': False}


if __name__ == '__main__':
    print(json.dumps(check(Path(__file__).resolve().parents[1]), ensure_ascii=False))

"""Check failover and manual defaults, preserving latency-based selection."""
from qx_node_order import sort_policies, sort_servers, node_tag, remove_custom_geolocation


def check():
    tags = ['Oracle-E2-Tokyo', '深圳IX-美国NovixLink', 'Oracle-A1-Tokyo',
            '深圳IX-东京E2-AMD', 'VPS-US-Reality', '深圳IX-东京A1-1', '深圳IX-东京A1-2']
    expected = ['深圳IX-东京A1-1', '深圳IX-东京A1-2', '深圳IX-东京E2-AMD',
                '深圳IX-美国NovixLink', 'Oracle-A1-Tokyo', 'Oracle-E2-Tokyo', 'VPS-US-Reality']
    policies = [kind+'=样例, '+', '.join(tags)+', 机场美国自动, reject' for kind in ['available', 'static']]
    latency = 'url-latency-benchmark=测速, '+', '.join(tags)+', check-interval=600, tolerance=50'
    group_only = 'static=Final, 自动选择, 自建手选, 机场自动, reject'
    ordered = sort_policies(policies+[latency, group_only], set(tags))
    for i, kind in enumerate(['available', 'static']):
        assert ordered[i] == kind+'=样例, '+', '.join(expected)+', 机场美国自动, reject'
    assert ordered[2:] == [latency, group_only]
    assert sort_policies(ordered, set(tags)) == ordered
    servers = ['vless=192.0.2.1:443, tag='+tag for tag in tags]+['']
    ordered_servers = sort_servers(servers)
    assert [node_tag(line) for line in ordered_servers if line] == expected
    assert sort_servers(ordered_servers) == ordered_servers
    for lines in [[], ['server_check_timeout=5000', ''], ['geo_location_checker=disabled', ''], ['geo_location_checker=http://example.org/json, https://example.org/script.js', 'server_check_timeout=5000', '']]:
        removed = remove_custom_geolocation(lines)
        assert all(not row.startswith('geo_location_checker=') for row in removed)
        assert removed == [row for row in lines if not row.startswith('geo_location_checker=')]
        assert remove_custom_geolocation(removed) == removed
    return {'static_and_available_IX_A1_defaults': True,
            'IX_E2_and_IX_Novix_before_direct_A1': True,
            'latency_and_group_references_unchanged': True,
            'server_local_same_order_rule': True, 'idempotent': True}


if __name__ == '__main__':
    import json
    print(json.dumps(check(), ensure_ascii=False))

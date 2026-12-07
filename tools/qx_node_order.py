"""Apply IX-first node order without changing latency-based policies."""
import re

GEO_LOCATION = 'geo_location_checker=http://ip-api.com/json/?lang=en, https://raw.githubusercontent.com/TixXie/rule/quantumultx/scripts/geo-location-en-v2.js'


def active(line):
    return bool(line.strip()) and not line.lstrip().startswith(('#', ';', '//', '-'))


def node_tag(line):
    match = re.search(r'(?:^|,)\s*tag\s*=\s*([^,]+)', line)
    if match is None:
        raise ValueError('Node has no tag')
    return match.group(1).strip()


def node_key(tag):
    ix = tag.startswith('深圳IX') or bool(re.search(r'(?:^|[-_])IX(?:[-_]|$)', tag, re.I))
    family = 0 if 'a1' in tag.lower() else 1 if 'e2' in tag.lower() else 2
    return (0 if ix else 1, family)


def sort_servers(lines):
    ordered = iter(sorted([line for line in lines if active(line)], key=lambda line: node_key(node_tag(line))))
    return [next(ordered) if active(line) else line for line in lines]


def sort_policies(lines, node_tags):
    result = []
    for line in lines:
        if active(line):
            kind, body = line.split('=', 1)
            if kind.strip() != 'url-latency-benchmark':
                parts = [v.strip() for v in body.split(',')]
                candidates = parts[1:]
                ordered = iter(sorted([v for v in candidates if v in node_tags], key=node_key))
                candidates = [next(ordered) if v in node_tags else v for v in candidates]
                if candidates != parts[1:]:
                    line = kind+'='+', '.join([parts[0]]+candidates)
        result.append(line)
    return result


def restore_geolocation(lines):
    result = list(lines)
    indices = [i for i, line in enumerate(result) if active(line) and line.split('=', 1)[0].strip() == 'geo_location_checker']
    if indices:
        result[indices[0]] = GEO_LOCATION
        for i in reversed(indices[1:]):
            del result[i]
    else:
        index = next((i for i, line in enumerate(result) if not line.strip()), len(result))
        result.insert(index, GEO_LOCATION)
    return result


def check_order(before, after):
    old_servers = [line for line in before['server_local'] if active(line)]
    new_servers = [line for line in after['server_local'] if active(line)]
    assert sorted(old_servers) == sorted(new_servers)
    keys = [node_key(node_tag(line)) for line in new_servers]
    assert keys == sorted(keys)
    node_tags = {node_tag(line) for line in old_servers}
    changed = []
    latency = []
    for old, new in zip(before['policy'], after['policy'], strict=True):
        if not active(old):
            assert old == new
            continue
        kind, body = old.split('=', 1)
        parts = [v.strip() for v in body.split(',')]
        updated = [v.strip() for v in new.split('=', 1)[1].split(',')]
        assert kind == new.split('=', 1)[0]
        assert sorted(parts) == sorted(updated)
        if kind.strip() == 'url-latency-benchmark':
            assert old == new
            latency.append(parts[0])
            continue
        assert [(i, v) for i, v in enumerate(parts) if v not in node_tags] == [(i, v) for i, v in enumerate(updated) if v not in node_tags]
        keys = [node_key(v) for v in updated[1:] if v in node_tags]
        assert keys == sorted(keys)
        if old != new:
            changed.append(parts[0])
    return {'ordered_policy_groups': changed, 'latency_groups_byte_identical': latency,
            'server_local_entries_unchanged_except_order': True,
            'node_candidate_membership_unchanged': True,
            'order': 'IX A1 -> IX E2 -> IX other/NovixLink -> direct A1 -> direct E2 -> direct other/NovixLink'}

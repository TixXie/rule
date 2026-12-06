"""Keep source selection manual while allowing automatic airport leaf selection."""
FIXED_POLICIES = {'国内影音': 'direct', '苹果服务': 'direct', '广告拦截': 'reject', 'iOS更新': 'reject'}
RENAMED_POLICIES = {'机场手选': '机场自动', '机场美国手选': '机场美国自动', '其他国外流媒体': '流媒体'}


def mapped_policy(name):
    return FIXED_POLICIES.get(name, RENAMED_POLICIES.get(name, name))


def map_filter(line):
    if not line.strip() or line.lstrip().startswith(('#', ';', '//')):
        return line
    parts = [part.strip() for part in line.split(',')]
    target = 1 if parts[0].lower() == 'final' else 2
    if len(parts) <= target:
        raise ValueError('Malformed native filter')
    updated = mapped_policy(parts[target])
    if updated == parts[target]:
        return line
    parts[target] = updated
    return ', '.join(parts)


def compact_policies(lines, airport_mode='url-latency-benchmark'):
    if airport_mode not in {'available', 'url-latency-benchmark'}:
        raise ValueError('Unsupported airport selection mode')
    result = []
    for line in lines:
        if not line.strip() or line.lstrip().startswith(('#', ';', '//')):
            continue
        kind, body = line.split('=', 1)
        parts = [part.strip() for part in body.split(',')]
        old_name = parts[0]
        if old_name in FIXED_POLICIES or old_name == '其他国外流媒体':
            continue
        name = mapped_policy(old_name)
        candidates = []
        for part in parts[1:]:
            value = part if '=' in part else mapped_policy(part)
            if value not in candidates:
                candidates.append(value)
        if name in {'机场自动', '机场美国自动'}:
            kind = airport_mode
            candidates = [part for part in candidates if part.startswith(('resource-tag-regex=', 'server-tag-regex='))]
            if name == '机场美国自动':
                for i, part in enumerate(candidates):
                    if not part.startswith('server-tag-regex='):
                        continue
                    regex = part.split('=', 1)[1]
                    if '剩余' not in regex:
                        regex = regex.removeprefix('(?i)')
                        candidates[i] = 'server-tag-regex=(?i)^(?!.*(?:剩余|流量|套餐|到期|重置|官网|公告|订阅|地址))(?=.*(?:'+regex+')).*$'
            if airport_mode == 'url-latency-benchmark':
                candidates += ['check-interval=600', 'alive-checking=false', 'tolerance=50']
        result.append(kind+'='+', '.join([name]+candidates))
    return result

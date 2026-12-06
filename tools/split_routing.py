"""Separate public routing from private and conflicting local overrides."""
import ipaddress


def fields(line):
    return tuple(part.strip() for part in line.split(','))


def domain_match(rule, domain):
    kind, value = rule[:2]
    domain, value = domain.lower(), value.lower()
    if kind == 'host':
        return domain == value
    if kind == 'host-suffix':
        return domain == value or domain.endswith('.'+value)
    if kind == 'host-keyword':
        return value in domain
    return False


def first_policy(rules, domain):
    return next((rule[2] for rule in rules if domain_match(rule, domain)), None)


def domain_corpus(*groups):
    domains = set()
    for rules in groups:
        for rule in rules:
            if rule[0] in {'host', 'host-suffix'}:
                domains.update([rule[1].lower(), 'www.'+rule[1].lower()])
    return sorted(domains)


def private_selector(rule, private_domains):
    if rule[0] in {'geoip', 'final', 'ip-cidr', 'ip6-cidr'}:
        return True
    value = rule[1].lower()
    return any(value == name or value.endswith('.'+name) for name in private_domains)


def split_rules(local_lines, remote_lines, private_domains):
    local = [fields(line) for line in local_lines]
    remote = [fields(line) for line in remote_lines]
    domains = domain_corpus(local, remote)
    remote_results = {domain: first_policy(remote, domain) for domain in domains}
    kept, moved, removed = set(), set(), set()
    reasons = {}
    for index, rule in enumerate(local):
        if rule[0] in {'ip-cidr', 'ip6-cidr'}:
            network = ipaddress.ip_network(rule[1], strict=False)
            covered = any(other[0] == rule[0] and other[2] == rule[2] and network.subnet_of(ipaddress.ip_network(other[1], strict=False)) for other in local[:index])
            if covered:
                removed.add(index);reasons[index] = '更早的本地同策略IP网段已完全覆盖'
                continue
        if private_selector(rule, private_domains):
            kept.add(index);reasons[index] = '私网/个人域名/IP例外或末尾兜底'
            continue
        conflicts = [domain for domain in domains if domain_match(rule, domain) and remote_results[domain] not in {None, rule[2]}]
        if conflicts:
            kept.add(index);reasons[index] = '与现有远程规则命中的策略不同，本地优先保留'
        elif any(other == rule for other in remote):
            removed.add(index);reasons[index] = '远程已有同类型、同目标、同策略规则'
        else:
            moved.add(index);reasons[index] = '公共补充分流，放入首个远程资源保留优先顺序'
    while True:
        new_rules = [rule for index, rule in enumerate(local) if index in kept]+[rule for index, rule in enumerate(local) if index in moved]+remote
        mismatches = [domain for domain in domains if first_policy(local+remote, domain) != first_policy(new_rules, domain)]
        if not mismatches:
            break
        restored = set()
        for domain in mismatches:
            winner = next((index for index, rule in enumerate(local) if domain_match(rule, domain)), None)
            if winner in moved or winner in removed:
                moved.discard(winner);removed.discard(winner);kept.add(winner);restored.add(winner)
                reasons[winner] = '迁移会改变已知域名的原匹配结果，保留本地优先'
        if not restored:
            raise ValueError('Routing migration changes an existing domain decision')
    audit = [{'rule': ', '.join(rule), 'action': 'local' if i in kept else 'remote' if i in moved else 'deduplicated', 'reason': reasons[i]} for i, rule in enumerate(local)]
    return ([', '.join(rule) for i, rule in enumerate(local) if i in kept],
            [', '.join(rule) for i, rule in enumerate(local) if i in moved],
            {'original_local_rules': len(local), 'local_rules': len(kept), 'moved_to_remote': len(moved),
             'duplicates_removed': len(removed), 'domain_cases_checked': len(domains), 'domain_decisions_changed': 0,
             'coverage_note': '对现有规则中的域名及其www子域逐一比对，不是对所有未来域名或设备运行结果的证明。', 'rules': audit})

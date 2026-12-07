"""Keep optional iOS update blocking outside the daily aggregate resource."""
import re
from compile_rules import compile_all
from manage_resources import BASE
from google_non_ai_resource import protect_core, build_resource


def active(lines):
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith(('#', ';', '//'))]


def selector(line):
    fields = [part.strip().lower() for part in line.split(',')]
    if len(fields) < 3:
        raise ValueError('Expected a native three-field rule')
    return tuple(fields[:2])


def split_update_resource(repo):
    bundles, _ = compile_all(repo)
    update_text = bundles['iOSUpdate.list']
    update_rows = active(update_text.splitlines())
    if any(line.split(',')[-1].strip() != 'reject' for line in update_rows):
        raise ValueError('iOS blocking resource must use reject directly')
    keys = {selector(line) for line in update_rows}
    source = (repo/'dist/Managed.list').read_text()
    core = []
    removed = []
    for line in source.splitlines():
        if line.strip() == '# 仓库原生规则：iOSUpdate.list':
            continue
        if active([line]) and selector(line) in keys:
            removed.append(line)
            continue
        if line.startswith('# TixXie统一分流；13个原生列表'):
            line = line.replace('13个原生列表', '常规分类列表（iOS更新已拆出）',1)
        core.append(line)
    text = '# 日常统一分流；iOS更新拦截单独订阅iOSUpdate.list，可独立停用。\n'+'\n'.join(core)+'\n'
    (repo/'dist/ManagedCore.list').write_text(text)
    (repo/'dist/iOSUpdate.list').write_text(update_text)
    protect_core(repo)
    build_resource(repo)
    return {'core_rules':len(active(core)), 'separate_update_rules':len(update_rows), 'removed_from_new_core':len(removed),
            'legacy_Managed_list_preserved':True, 'homepage_policy_group_added':False}


def attach_update_resource(lines):
    update_url = BASE+'dist/iOSUpdate.list'
    old_url = BASE+'dist/Managed.list'
    core_url = BASE+'dist/ManagedCore.list'
    result = []
    update = None
    aggregate = None
    for line in lines:
        url = line.split(',',1)[0].strip()
        if url == update_url:
            update = line
            continue
        if url in {old_url,core_url}:
            aggregate = line
            line = line.replace(url,core_url,1)
        result.append(line)
    if aggregate is None:
        raise ValueError('Expected the managed aggregate resource in private configuration')
    if update is None:
        enabled = 'false' if re.search(r'(?:^|,)\s*enabled\s*=\s*false',aggregate) else 'true'
        update = update_url+', tag=iOS更新拦截, update-interval=86400, opt-parser=false, enabled='+enabled
    return [update]+result

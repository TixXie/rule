"""Apply Google routing and A1 ordering to a private profile outside Git."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import zipfile
from build_qx import parse_sections, live
from google_non_ai_resource import attach_resource, LOCAL_ACCOUNT, URL
from qx_node_order import sort_servers, sort_policies, node_tag, active, restore_geolocation, check_order, GEO_LOCATION
from english_qx import build_resources, convert, check_profile
from profile_checks import check_server_check_urls
from check_google_routes import check as check_routes
from desktop_route_additions import add_routes, check_routes as check_desktop_routes
from qx_delivery_settings import normalize_subscriptions, final_last


def replace_section(text, name, lines):
    pattern = r'(\['+re.escape(name)+r'\]\n)(.*?)(?=^\[|\Z)'
    result, count = re.subn(pattern, lambda m: m[1]+'\n'.join(lines)+'\n', text, flags=re.M | re.S)
    if count != 1:
        raise ValueError('Missing or duplicate section: '+name)
    return result


def build(source, output, original_backup):
    repo = Path(__file__).resolve().parents[1]
    if output.resolve().is_relative_to(repo) or source.resolve() == output.resolve():
        raise ValueError('Use a separate private directory outside Git')
    original = (source/'主配置.conf').read_text()
    original_bytes = original_backup.read_bytes()
    if original_bytes == (source/'主配置.conf').read_bytes():
        raise ValueError('The original backup must be the initial unorganized profile, not the preceding delivery')
    if not {'policy', 'server_local', 'server_remote', 'mitm'} <= parse_sections(original_bytes.decode()).keys():
        raise ValueError('The original backup is not a complete QX profile')
    before = parse_sections(original)
    tags = {node_tag(line) for line in before['server_local'] if active(line)}
    text = replace_section(original, 'policy', sort_policies(before['policy'], tags))
    text = replace_section(text, 'server_local', sort_servers(before['server_local']))
    text = replace_section(text, 'general', restore_geolocation(before['general']))
    text = replace_section(text, 'filter_remote', attach_resource(before['filter_remote']))
    local = add_routes([line for line in before['filter_local'] if line.strip() != LOCAL_ACCOUNT])
    text = replace_section(text, 'filter_local', local)
    after = parse_sections(text)
    untouched = [name for name in before if name not in {'policy', 'filter_remote', 'filter_local', 'server_local', 'general'}]
    assert all(before[name] == after[name] for name in untouched)
    order_checks = check_order(before, after)
    assert after['general'] == restore_geolocation(before['general'])
    old_policies = {line.split('=', 1)[1].split(',', 1)[0].strip(): line for line in live(before['policy'])}
    new_policies = {line.split('=', 1)[1].split(',', 1)[0].strip(): line for line in live(after['policy'])}
    assert old_policies.keys() == new_policies.keys()
    for name, old in old_policies.items():
        new = new_policies[name]
        old_members = [v.strip() for v in old.split('=', 1)[1].split(',')[1:]]
        new_members = [v.strip() for v in new.split('=', 1)[1].split(',')[1:]]
        assert sorted(old_members) == sorted(new_members)
    assert after['filter_local'] == local
    assert [line for line in live(after['filter_remote']) if not line.startswith(URL)] == live(before['filter_remote'])
    build_resources(repo)
    chinese_text = text
    text = convert(text)
    english_checks = check_profile(chinese_text, text, repo)
    converted = parse_sections(text)
    text = replace_section(text, 'server_remote', normalize_subscriptions(converted['server_remote']))
    text = replace_section(text, 'policy', final_last(converted['policy']))
    checks = {'source_sha256': hashlib.sha256(original.encode()).hexdigest(), 'profile_sha256': hashlib.sha256(text.encode()).hexdigest(), 'unchanged_sections': untouched, 'policy_groups': len(new_policies), 'local_node_entries': len(live(after['server_local'])), 'same_policy_members': True, 'node_order': order_checks, 'geo_location_checker': GEO_LOCATION, 'youtube_account_exception_moved_to_public_fallback': True, 'server_check_urls': check_server_check_urls(text), 'QX_import_and_device_tested': False}
    checks['domain_route_checks'] = check_routes(repo)
    checks['English_names'] = english_checks
    checks['geolocation_script_sha256'] = hashlib.sha256((repo/'scripts/geo-location-en-v2.js').read_bytes()).hexdigest()
    checks['subscriptions_UA1_and_parser_enabled'] = True
    checks['subscription_enabled_states_preserved'] = True
    checks['Final_last_after_TikTok'] = True
    checks['unchanged_sections'] = [name for name in checks['unchanged_sections'] if name != 'server_remote']
    checks['desktop_route_additions'] = check_desktop_routes(repo, after['filter_local'])
    checks['original_backup_path'] = str(original_backup.resolve())
    checks['original_backup_sha256'] = hashlib.sha256(original_bytes).hexdigest()
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    output.chmod(0o700)
    def write(name, body):
        fd = os.open(output/name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as handle:
            handle.write(body)
        (output/name).chmod(0o600)
    write('.gitignore', '*\n')
    write('主配置.conf', text)
    archive_root = output.parent/'Archive'
    backup_dir = archive_root/'BuildBackups'
    backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(backup_dir/'原配置备份.conf', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'wb') as handle:
        handle.write(original_bytes)
    (backup_dir/'原配置备份.conf').chmod(0o600)
    backup = backup_dir/('整理版来源-'+hashlib.sha256(original.encode()).hexdigest()[:12]+'.conf')
    fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as handle:
        handle.write(original)
    write('静态验证.json', json.dumps(checks, ensure_ascii=False, indent=2)+'\n')
    write('使用说明.md', f'''# QX：IX 优先、英文名称、中文注释

导入「主配置.conf」，保持分流模式。完整包含私人节点、机场订阅和原有 MITM 证书，请勿公开。

- Google 搜索、YouTube、Gmail、地图、Drive 等常用域名使用 US Nodes（美国节点）组；不增加首页分组。
- 全部非 URL 测速组内的具体节点，以及 server_local，统一按 IX A1 → IX E2 → IX NovixLink → 直连 A1 → 直连 E2 → 直连 NovixLink 排序。同类保留原顺序；策略组引用和机场测速参数不变。OpenAI 与自建手选同样按此规则排序，OpenAI 默认首个候选为美国 IX A1；QX 已保存的手选状态可能仍需手动切换。
- 恢复 IP 归属地显示：国旗、英文国家/城市、运营商、IP 和时区；使用原 ip-api.com HTTP 接口，英文格式化脚本在自己的规则仓库维护。实际显示依赖查询服务和客户端。
- 节点名、策略组名和资源标签使用英文；注释保留中文。分流中的策略引用同步更新为英文，使用独立的 dist/en 资源，不改变旧中文规则。
- 全部 7 项订阅统一为 #UA=1，并启用 opt-parser=true；原认证地址和订阅启停状态保留。导入后手动刷新启用的订阅。Final 组位于 TikTok 后，分流兜底 final, Final 保留。
- Google AI 核心域名继续使用 OpenAI（Gemini、AI Studio、NotebookLM、Vertex、Code Assist、Antigravity 等）；原广告拒绝和安全浏览例外保留。
- 已补入电脑新增的 17 条网站分流及 13 条 AI 分流：Claude/ai.studio、Figma、Threads、Mapbox、开发工具与机场网站等；Gemini 补充域名和 Grok/Antigravity/Copilot 等关键词走 OpenAI。Mapbox 的原 Google 组映射为美国节点；365vpn.org 按域名后缀覆盖其子域。
- 在分流资源列表单独启用/停用 Google Non-AI (US)，与 iOS Update Blocking 独立。不要设置资源强制策略，否则会覆盖 AI 与广告例外。
- 四个资源顺序：iOS 更新 → Google 非 AI → 补充分流 → 统一分流。若使用分流匹配优化，资源也包含原有 Google 精确域名例外的对应覆盖规则。
- 原 accounts.youtube.com 本地规则移入补充分流；停用 Google 资源后恢复原「自动选择」。搜索恢复常规自动选择，YouTube 恢复流媒体策略。其他规则保持原有行为。

独立规则链接：{URL.replace('/dist/', '/dist/en/')}

Latest 目录只有一份可导入的「主配置.conf」。最初未整理的原始备份及所有旧版本位于同级 Archive；可下载的完整包位于同级 Packages，不自动解压出另一份主配置。包内历史备份放在「历史备份」目录，避免与最新主配置混淆。

这是域名分流：Google AI 与普通产品共享的登录、静态文件域名随普通服务处理；同一个搜索域名内的 AI 内容无法按域名区分。未新增 MITM 或 URL 解密。

节点、订阅认证、DNS、证书及机场测速设置均保留。IP 接口和脚本下载已实测可达，v2 修正状态码类型兼容并显式显示失败原因；尚未确认这就是此前“运行中”的唯一原因。按用户选择不导入、不重连电脑 QX；实际 IP 卡片显示待用户导入验证。

圣何塞第二台 E2 仍沿用旧 E2 上原抢购脚本与 TG 通知；完成接入后会按此规则再次生成本目录配置包，未提前加入占位节点。
''')
    packages = output.parent/'Packages'
    packages.mkdir(exist_ok=True, mode=0o700)
    archive = packages/'QX_Latest_Private.zip'
    temporary = archive.with_suffix('.zip.new')
    with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED) as target:
        for name in ['主配置.conf', '使用说明.md', '静态验证.json']:
            target.write(output/name, name)
        target.write(backup_dir/'原配置备份.conf', '历史备份/原配置备份.conf')
        target.write(backup, '历史备份/整理版来源.conf')
        old_archive = source/'QX_E2扩容_私有配置包.zip'
        if old_archive.exists():
            with zipfile.ZipFile(old_archive) as old:
                for name in old.namelist():
                    if name.startswith('新增节点资料/') and '..' not in Path(name).parts:
                        target.writestr(name, old.read(name))
    temporary.chmod(0o600)
    temporary.replace(archive)
    with zipfile.ZipFile(archive) as check:
        assert check.testzip() is None
        assert check.read('主配置.conf') == text.encode()
        assert check.read('历史备份/原配置备份.conf') == original_bytes
    print(json.dumps({'output': str(output), 'policy_groups': len(new_policies), 'local_node_entries': checks['local_node_entries'], 'static_checks_passed': True}, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--original-backup', type=Path, required=True, help='Initial unorganized QX profile, never the preceding generated delivery')
    args = parser.parse_args()
    build(args.source, args.output, args.original_backup)

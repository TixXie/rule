import argparse
import contextlib
import hashlib
import io
import ipaddress
import json
from pathlib import Path
import re
import zipfile
from build_qx import build, parse_sections, live, setting
from restore_rewrites import new_context, collect_module, TIKTOK
from compile_rules import SAFE_BROWSING
from profile_checks import prepare_profile


def restore_filters(lines, sections):
    aliases = {'domain': 'host', 'domain-suffix': 'host-suffix', 'domain-keyword': 'host-keyword', 'ip-cidr6': 'ip6-cidr'}
    allowed = {'host', 'host-suffix', 'host-keyword', 'ip-cidr', 'ip6-cidr', 'user-agent'}
    existing = set()
    for line in live(sections['filter_local']):
        parts = [x.strip() for x in line.split(',')]
        if len(parts) >= 3:
            existing.add((parts[0].lower(), parts[1].lower()))
    endpoints = []
    for line in live(sections['server_local']):
        address = line.split('=', 1)[1].split(',', 1)[0].rsplit(':', 1)[0].strip()
        try:
            endpoints.append(ipaddress.ip_address(address.strip('[]')))
        except ValueError:
            pass
    result = []
    excluded = []
    for line in lines:
        parts = [x.strip() for x in line.split(',')]
        kind = aliases.get(parts[0].lower(), parts[0].lower())
        if kind not in allowed or len(parts) < 3 or parts[2].lower() != 'reject':
            raise ValueError('Unreviewed embedded routing rule')
        value = parts[1]
        if value.lower() in SAFE_BROWSING:
            excluded.append({'rule': line, 'reason': '安全浏览例外'})
            continue
        if kind in ['ip-cidr', 'ip6-cidr']:
            network = ipaddress.ip_network(value, strict=False)
            if any(endpoint.version == network.version and endpoint in network for endpoint in endpoints):
                excluded.append({'rule': line, 'reason': '避免广告IP网段覆盖当前自建入口'})
                continue
        key = (kind, value.lower())
        if key in existing:
            continue
        existing.add(key)
        result.append(', '.join([kind, value, '广告拦截']))
    return result, excluded


def restore_hosts(original, module_hosts):
    values = []
    for line in original:
        if re.match(r'\s*hostname\s*=', line):
            values += [x.strip() for x in line.split('=', 1)[1].split(',')]
    values += module_hosts
    result = []
    seen = set()
    for value in values:
        if not value or TIKTOK.search(value) or value.lower().lstrip('*.') == 'byteoversea.com':
            continue
        if value.lower() not in seen:
            seen.add(value.lower());result.append(value)
    return result


def render(sections):
    text = '# QX 功能保留版：IX优先、自建直连自动，机场与AI手动；固定已审脚本入口。\n' + ''.join('\n['+name+']\n'+'\n'.join(lines).strip('\n')+'\n' for name, lines in sections.items())
    return prepare_profile(text)


def feature_build(source, source_root, output):
    repo = Path(__file__).resolve().parents[1]
    original = parse_sections(source.read_text())
    active_urls = {line.split(',', 1)[0] for line in live(original.get('rewrite_remote', [])) if 'enabled=false' not in line and not TIKTOK.search(line)}
    if not active_urls:
        raise ValueError('请使用原始导出或原始备份；输入文件没有启用的非TikTok模块')
    context = new_context(repo, source_root)
    roots = [row for row in context['rows'] if row.get('section') == 'rewrite_remote' and row['url'] in active_urls]
    if len(roots) != len(active_urls):
        raise ValueError('Some enabled resources lack reviewed snapshots')
    with contextlib.redirect_stdout(io.StringIO()):
        build(source, output)
    sections = parse_sections((output/'优化配置.conf').read_text())
    rewrites, filters, hosts = [], [], []
    for row in roots:
        converted, more_filters, more_hosts = collect_module(row, context)
        rewrites += ['# 模块：' + row['tag']] + converted
        filters += more_filters;hosts += more_hosts
    unique = []
    seen = set()
    for line in rewrites:
        if not line.startswith('#') and line in seen:
            continue
        seen.add(line);unique.append(line)
    sections['rewrite_local'] = unique
    sections['rewrite_remote'] = ['# 原增强模块按已审快照迁入本地规则；不要再启用旧同类远程资源，以免重复加载。']
    extras, excluded = restore_filters(filters, sections)
    insertion = next(i for i, line in enumerate(sections['filter_local']) if line == '# 仓库原生规则：Advertising.list')
    sections['filter_local'][insertion:insertion] = ['# 原增强模块内的广告分流，统一受广告拦截组控制'] + extras
    hostnames = restore_hosts(original.get('mitm', []), hosts)
    certificate = [line for line in original.get('mitm', []) if re.match(r'\s*(passphrase|p12)\s*=', line)]
    sections['mitm'] = ['hostname=' + ', '.join(hostnames), 'skip_validating_cert=false'] + certificate
    sections['dns'] = original.get('dns', sections['dns'])
    serialized = render(sections)
    for key in ['server_local', 'server_remote', 'policy']:
        assert live(sections[key]) == live(parse_sections((output/'优化配置.conf').read_text())[key])
    assert all(not TIKTOK.search(line) for line in live(sections['rewrite_local']))
    (output/'优化配置.conf').write_text(serialized)
    scripts = output/'Scripts';scripts.mkdir(mode=0o700)
    for name, code in context['scripts'].items():
        (scripts/name).write_text(code);(scripts/name).chmod(0o600)
    summary = {'profile': 'feature_preserving', 'modules_restored': context['module_records'],
               'active_rewrite_rules': len(live(unique)), 'additional_filter_rules': len(extras), 'excluded_domain_filters': excluded,
               'MITM_hostname_count': len(hostnames), 'certificate_material_preserved': True,
               'original_DNS_preserved': True,
               'TikTok_region_rewrites_enabled': False, 'local_scripts': context['changes'],
               'compatibility_notes': context['compatibility'], 'remote_script_pins_used': list(context['script_usage'].values()),
               'QX_runtime_import_tested': False, 'all_apps_functionally_verified': False}
    (output/'功能保留与修补清单.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n')
    (output/'功能资源版本锁.json').write_bytes((repo/'audit/feature-resource-lock.json').read_bytes())
    evidence = json.loads((output/'静态验证.json').read_text())
    evidence.update({'profile': 'feature_preserving', 'third_party_rewrites_enabled': True, 'MITM_hostnames_enabled': True,
                     'restored_module_count': len(roots), 'local_script_count': len(context['scripts']), 'QX_runtime_import_tested': False})
    (output/'静态验证.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+'\n')
    (output/'资源审计报告.md').write_text('> 本文是基础审计结论，不是本包启用状态。本功能保留版已按用户要求恢复原9个非TikTok模块，实际加载和修补以“功能保留与修补清单.json”及使用说明为准。\n\n'+(output/'资源审计报告.md').read_text())
    (output/'使用说明.md').write_text(usage(len(roots), len(context['scripts'])))
    archive = output/'QX功能保留私有包.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in output.rglob('*'):
            if p.is_file() and p.suffix != '.zip' and p.name != '.gitignore':
                z.write(p, str(p.relative_to(output)))
    (output/'QX优化私有包.zip').unlink(missing_ok=True)
    for p in output.iterdir():
        if p.is_file():p.chmod(0o600)
    print(json.dumps({'modules': len(roots), 'rewrite_rules': summary['active_rewrite_rules'], 'local_scripts': len(context['scripts']), 'extra_filters': len(extras), 'MITM_hosts': len(hostnames), 'compatibility_items': len(context['compatibility'])}))


def usage(modules, scripts):
    return f'''# QX 功能保留版

本包在审计版主备和分流基础上，恢复原来启用的 {modules} 个非 TikTok 增强模块。不是“全部重写关闭”的精简版，也没有直接替换设备运行配置。

## 导入

1. 先保留当前配置和备份，关闭旧主备检查任务。主备仍为原生 available，IX 在前、自建直连在后；机场和 AI 手动，不需要 prefer-self-hosted.js。
2. 先将包内 Scripts 文件夹中的 {scripts} 个 `.js` 文件复制到“我的 iPhone/Quantumult X/Scripts”或“iCloud Drive/Quantumult X/Scripts”目录中，不能多嵌套一层 Scripts；再新增导入“优化配置.conf”，使用分流模式，Final 选“自动选择”。这些脚本用于增强功能修补/兼容，不是主备任务。
3. 确认 QX 的重写和 MITM 已启用、原有证书已受信任。证书材料未变；不要为了运行模块关闭目标证书校验。本包已恢复原业务调试域名及增强模块所需的解密范围，权限大于精简版。
   日期有效不等于来源独占；若证书是从公共模板复制的共享证书，应先在 QX 中生成并信任自己的证书，不要继续使用共享私钥。
   若 Sub-Store/BoxJS 保存了重要配置，请先在原工具中导出本机备份；“原始配置备份.conf”不包含它们的个人持久化数据，不要把这些备份公开或发给他人。
   请作为独立配置导入，不合并旧重写资源；导入后检查旧远程同类模块没有同时启用。若管理工具已有备份/同步设置，也先核对其目的地。
4. 京东比价使用前，到慢慢买“我的”页面重新获取一次参数，以覆盖旧的完整缓存。本版保存下游仍需的参数，但去掉原下游会删除的5项，通知不显示请求体，捕获分支正常透传结束。商品链接仍会发送给原慢慢买价格接口，这是该功能所需。

## 已恢复与有意保留的变化

- 定位修改、WeatherKit、奶思/神机去广告、YouTube/贴吧去广告、京东比价、Sub-Store、BoxJS 的规则已迁入本地分流/重写段。新配置不再列旧远程资源，避免重复加载；不是把这些功能关闭。本地配置按“模块”注释分块。
- 分支脚本使用已核验 SHA256 的提交链接，发布附件使用明确版本，QX 会按需下载缓存。发布附件仍可能被作者替换；Sub-Store/BoxJS 的远程界面、用户扩展及设备既有设置没有被穷尽冻结或审计。
- 已移除知乎跳转强制降为 HTTP 的规则，外链回到网站原跳转行为。两个原广告 JSON 响应改为本机返回，不再外跳或动态下载正文。
- 原资源中额外广告域名规则显式并入本地分流，统一受“广告拦截”组控制；避免覆盖已有精确规则和安全浏览例外。实际拦截可能更完整，若某App异常需看匹配日志排查。
- 为减少非必要回归，DNS 按原导出保留，包括原腾讯域名定向及 GitHub 固定地址；后者是可用性上的单点，日后资源打不开时需检查是否过期，不把它说成木马。
- TikTok 区域解锁与相关重写继续关闭，TestFlight 原本关闭也未启用。原明文 IP 位置查询不恢复，保留 QX 默认显示方式。
- 有一条原 Surge 专用 UDP 条件规则未确认等价 QX 表达，未强行加入全局禁 UDP/QUIC；详情见兼容清单。YouTube 广告效果仍需按实际 App 版本测试。
- iOS更新组保留原屏蔽偏好，需要正常检查补丁时手动选 direct。

## 验证与回退

配置语法、引用、版本及节点/证书材料可静态核验，不等于九项功能已在真实 QX 和各App上验收。建议逐项打开相关App确认，当前没有发起真实账号请求、读取设备已有Cookie或执行下载的业务脚本。

若出现问题，可切回原始配置备份；精简审计版也保留。远程业务脚本仍归原作者，版本清单保留了出处。不要把完整包公开上传：内含订阅、节点认证和MITM证书；它与可公开的自有小补丁脚本不是一回事。
'''


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--audit-sources', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    feature_build(args.input, args.audit_sources, args.output)

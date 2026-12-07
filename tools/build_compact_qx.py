"""Build the private compact homepage profile without interacting with Quantumult X."""
import argparse
import json
from pathlib import Path
import shutil
from build_qx import parse_sections, live
from build_feature_qx import render
from compact_policy import compact_policies, map_filter, FIXED_POLICIES
from ios_update_resource import split_update_resource, attach_update_resource
from google_non_ai_resource import attach_resource, LOCAL_ACCOUNT
from qx_node_order import sort_servers, sort_policies, node_tag, active, remove_custom_geolocation
from english_qx import build_resources, convert
from qx_delivery_settings import normalize_subscriptions, final_last


def rewrite_public_filters(repo):
    result = {}
    for path in sorted((repo/'dist').glob('*.list')):
        before = path.read_text()
        after = '\n'.join(map_filter(line) for line in before.splitlines())+'\n'
        after = after.replace('统一受广告拦截组控制', '固定使用reject，不新增首页开关')
        path.write_text(after)
        result[path.name] = {'rule_count': len(live(after.splitlines())), 'changed_policy_rows': sum(a != b for a, b in zip(before.splitlines(), after.splitlines()))}
    return result


def build_compact(source, output, repo, airport_mode):
    if output.exists() or output.resolve().is_relative_to(repo):
        raise ValueError('Use a new private output directory outside Git')
    original = parse_sections((source/'主配置.conf').read_text())
    for line in live(original['policy']):
        kind, body = line.split('=',1)
        values = [part.strip() for part in body.split(',')]
        if values[0] in FIXED_POLICIES and (kind != 'static' or values[1] != FIXED_POLICIES[values[0]]):
            raise ValueError('Source configuration default differs from fixed action; review before hiding the group')
    sections = {key: list(value) for key, value in original.items()}
    tags = {node_tag(line) for line in sections['server_local'] if active(line)}
    sections['policy'] = sort_policies(compact_policies(sections['policy'], airport_mode), tags)
    sections['server_local'] = sort_servers(sections['server_local'])
    sections['general'] = remove_custom_geolocation(sections['general'])
    sections['server_remote'] = normalize_subscriptions(sections['server_remote'])
    sections['policy'] = final_last(sections['policy'])
    sections['filter_local'] = [map_filter(line) for line in sections['filter_local']]
    public = rewrite_public_filters(repo)
    update_resource = split_update_resource(repo)
    sections['filter_remote'] = attach_resource(attach_update_resource(sections['filter_remote']))
    sections['filter_local'] = [line for line in sections['filter_local'] if line.strip() != LOCAL_ACCOUNT]
    output.mkdir(mode=0o700, parents=True)
    for name in ['原始配置备份.conf','证书检查.json','资源版本清单.json','个人域名保留.json']:
        if (source/name).exists():
            shutil.copy2(source/name, output/name)
    build_resources(repo)
    text = convert(render(sections))
    text = '# QX 机场自动与首页精简版：IX优先、层内A1优先于E2；机场手动启用、内部检测；AI默认美国IX A1，可手选。\n'+text.split('\n',1)[1]
    (output/'主配置.conf').write_text(text)
    evidence = {'profile':'compact_homepage', 'airport_mode':airport_mode,
                'manual_source_selection':True, 'self_hosted_automatic_pools_include_airports':False,
                'AI_default_remains_manual_self_hosted_US':True, 'AI_airport_fallback_automatic_after_manual_selection':True,
                'fixed_rule_actions':FIXED_POLICIES, 'foreign_media_merged_into':'流媒体',
                'fixed_actions_match_source_configuration_defaults':True,
                'independently_toggleable_iOS_update_resource':update_resource,
                'policy_groups':len(live(sections['policy'])), 'public_filters':public, 'QX_UI_tested':False}
    (output/'分组调整说明.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n')
    (output/'使用说明.md').write_text(usage(airport_mode))
    (output/'.gitignore').write_text('*\n')
    for path in output.iterdir():
        if path.is_file():path.chmod(0o600)
    print(json.dumps({'policy_groups':evidence['policy_groups'], 'airport_mode':airport_mode, 'fixed_groups_removed':list(FIXED_POLICIES)},ensure_ascii=False))


def usage(airport_mode):
    mode = '故障切换：按候选顺序选择第一个可用节点；不是定期挑最低延迟' if airport_mode == 'available' else '自动测速：使用时每600秒检查，50ms容差，空闲时不强制定时测速'
    return f'''# QX 机场自动与首页精简版

日常独立导入“主配置.conf”，使用分流模式。Final默认选“自动选择”：仍是IX优先、层内A1优先于E2，机场不会自动混进这两组。

## 手选的是来源，机场内部自动

- Final或业务组：手动选择“自动选择”“自建手选”或“机场自动”等来源。
- “机场自动”内部：{mode}。只匹配原3个启用机场订阅，过滤流量/到期等提示节点。
- “机场美国自动”同样自动检测，但只匹配美国机场节点；保留此组，避免把美国机场自动混入自建美国主备池。
- OpenAI默认首个候选为美国IX A1，可手选具体美国自建节点。需要机场时，手动把OpenAI切到“机场美国自动”；这时才使用其内部自动选择，出口可能随测速或可用性变化而切换。
- 流媒体和其他国外流媒体合并为“流媒体”。首页组数由16减为11。

## 不常修改的四项

保留所有规则，直接固定为：国内影音→direct、苹果服务→direct、广告拦截→reject、iOS更新→reject。移除对应四个自定义组及其规则引用，避免首页重新生成它们。不是加入未经确认的hidden参数，也没有删除这些域名规则。

前三项以后不在首页点选；需要修改动作时应编辑相应规则资源。iOS更新拦截改为独立远程资源，默认启用，不添加首页策略组：要更新系统时，在分流资源列表取消勾选“iOS更新拦截”，更新后再勾回；无需修改规则内容或停用QX。重写去广告仍按原启用状态工作，并非只由分流reject控制。

## 独立的iOS更新规则

新版四个远程分流顺序为：iOSUpdate.list（更新拦截，可停用）→GoogleNonAI.list（Google非AI，美国，可停用）→CustomRoutes.list→ManagedCore.list。ManagedCore不包含独立更新资源中的4条拦截；旧Managed.list保留原逻辑，避免旧配置被动改变。不能只往旧主配置加iOSUpdate链接，否则旧总规则仍会拦截，需要导入新版主配置或同步替换总规则地址。

取消勾选并保存后，稍等再重新检查系统更新；QX可能短暂保留此前的DNS拒绝结果。这里解除的是本配置的更新域名拦截，不处理设备上其他管理配置造成的限制。

## 导入后

独立导入新版主配置，确认四个远程分流与一个重写资源下载成功。以后仅需勾选/取消勾选“iOS更新拦截”。测速URL继续使用已可导入的HTTP格式，节点/订阅/证书/DNS不变，无新增任务脚本。

按用户要求仅做静态比对，没有启动或操作QX；首页显示与实际检测效果未作UI验收。旧版配置保留，但四项远程规则已固定为原默认动作，旧组的开关不再控制这些规则。

完整包包含私人节点认证、订阅和MITM证书，不要公开上传。
'''


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--airport-mode', choices=['available','url-latency-benchmark'], default='url-latency-benchmark')
    args = parser.parse_args()
    build_compact(args.source,args.output,Path(__file__).resolve().parents[1],args.airport_mode)

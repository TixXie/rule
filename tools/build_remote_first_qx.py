"""Build one clear remote-first private profile from the verified managed package."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import urllib.parse
from build_qx import parse_sections, live
from build_feature_qx import render
from manage_resources import BASE
from split_routing import split_rules


def replace_mock_urls(code, mapping):
    match = re.search(r'body:(".*")\}\);\s*$', code, re.S)
    if not match:
        raise ValueError('Unexpected generated mock script shape')
    data = json.loads(json.loads(match.group(1)))
    def replace(value):
        if isinstance(value, str):
            return mapping.get(value, value)
        if isinstance(value, list):
            return [replace(item) for item in value]
        if isinstance(value, dict):
            return {key: replace(item) for key, item in value.items()}
        return value
    updated = replace(data)
    if updated == data:
        return code
    literal = json.dumps(json.dumps(updated, ensure_ascii=False, separators=(',', ':')), ensure_ascii=False)
    return code[:match.start(1)]+literal+code[match.end(1):]


def resource_mapping(repo):
    manifest = json.loads((repo/'audit/managed-resources.json').read_text())
    mapping = {}
    for row in manifest['resources']:
        for key in ['original_url', 'fixed_url', 'managed_url']:
            mapping[row[key]] = row['managed_url']
    patches = json.loads((repo/'audit/managed-patches.json').read_text())
    replacements = []
    for row in patches:
        path = repo/row['path']
        body = path.read_text()
        for old, new in mapping.items():
            body = body.replace(old, new)
        if row['name'].startswith('tix-mock-'):
            body = replace_mock_urls(body, mapping)
        data = body.encode()
        if data != path.read_bytes():
            previous = row['managed_url']
            sha = hashlib.sha256(data).hexdigest()
            target = Path('scripts/patches')/sha[:16]/row['name']
            (repo/target).parent.mkdir(parents=True, exist_ok=True)
            (repo/target).write_bytes(data)
            row.update({'path': target.as_posix(), 'sha256': sha, 'bytes': len(data), 'managed_url': BASE+target.as_posix()})
            row['previous_urls'] = list(dict.fromkeys(row.get('previous_urls', [])+[previous]))
            replacements.append((previous, row['managed_url']))
        mapping[row['managed_url']] = row['managed_url']
        for previous in row.get('previous_urls', []):
            mapping[previous] = row['managed_url']
    mapping.update(replacements)
    (repo/'audit/managed-patches.json').write_text(json.dumps(patches, ensure_ascii=False, indent=2)+'\n')
    return manifest, patches, mapping


def rewrite_locations(lines, mapping):
    result = []
    for line in lines:
        match = re.search(r'\burl\s+script-\S+\s+(\S+)\s*$', line)
        if match:
            url, fragment = urllib.parse.urldefrag(match.group(1))
            if url not in mapping:
                raise ValueError('Unmanaged rewrite script URL')
            line = line[:match.start(1)]+mapping[url]+('#'+fragment if fragment else '')
        result.append(line)
    return result


def build_remote(source, output, repo, private_domains):
    if output.exists() or output.resolve().is_relative_to(repo):
        raise ValueError('Use a new private output directory outside Git')
    sections = parse_sections((source/'远程资源配置.conf').read_text())
    manifest, patches, mapping = resource_mapping(repo)
    new_local, extra, audit = split_rules(live(sections['filter_local']), live((repo/'dist/Managed.list').read_text().splitlines()), private_domains)
    public_extra = '# 公共补充分流；优先于Managed.list；个人域名/IP和冲突例外留在私有主配置。\n'+'\n'.join(extra)+'\n'
    (repo/'dist/CustomRoutes.list').write_text(public_extra)
    sections['filter_local'] = ['# 仅保留私网、个人例外、已确认冲突优先规则及geoip/final。']+new_local
    sections['filter_remote'] = [BASE+'dist/CustomRoutes.list, tag=TixXie补充分流, update-interval=86400, opt-parser=false, enabled=true',
                                 BASE+'dist/Managed.list, tag=TixXie统一分流, update-interval=86400, opt-parser=false, enabled=true']
    converted = rewrite_locations(sections['rewrite_local'], mapping)
    body = '# 9组功能保留重写；不包含私人MITM主机名或证书。\n'+'\n'.join(converted).strip()+'\n'
    (repo/'dist/rewrite/Managed.snippet').write_text(body)
    sections['rewrite_local'] = ['# 公共增强规则从本仓库远程加载，不重复内嵌。']
    sections['rewrite_remote'] = [BASE+'dist/rewrite/Managed.snippet, tag=TixXie功能保留, update-interval=86400, opt-parser=false, enabled=true']
    sections['general'] = [re.sub(r'^(\s*resource_parser_url\s*=).*', lambda match: match.group(1)+next(row['managed_url'] for row in manifest['resources'] if row['kind']=='subscription_parser'), line) for line in sections['general']]
    output.mkdir(mode=0o700, parents=True)
    (output/'主配置.conf').write_text(render(sections).replace('# QX 功能保留版', '# QX 远程优先版', 1))
    (output/'本地规则迁移审查.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2)+'\n')
    (output/'资源版本清单.json').write_text(json.dumps({**manifest, 'own_patches': patches}, ensure_ascii=False, indent=2)+'\n')
    (output/'个人域名保留.json').write_text(json.dumps(private_domains, ensure_ascii=False, indent=2)+'\n')
    for name in ['证书检查.json','原始配置备份.conf']:
        shutil.copy2(source/name,output/name)
    (output/'使用说明.md').write_text(usage(len(new_local),len(extra),audit['duplicates_removed']))
    (output/'.gitignore').write_text('*\n')
    for p in output.iterdir():
        if p.is_file():p.chmod(0o600)
    print(json.dumps({key:value for key,value in audit.items() if key not in ['rules','coverage_note']},ensure_ascii=False))


def usage(local, extra, duplicates):
    return f'''# QX 远程优先版

日常只导入本包的“主配置.conf”，作为独立配置使用，选择分流模式，Final选“自动选择”。不再把含4434条本地规则的回退配置命名为优化配置，避免误选。此前各版本仍保留在原目录。

## 实际加载

- 两个远程分流：CustomRoutes.list（补充分流，先匹配）→Managed.list（原分类规则和增强广告分流）。
- 本地保留{local}条：私网/个人域名/IP、需要压过远程规则的冲突项、geoip与final。{extra}条普通规则迁入首个远程资源，{duplicates}条同策略重复项删除。
- 9组增强重写统一从你仓库的Managed.snippet加载，rewrite_local无重复规则。MITM主机名和证书保留在私有主配置中；重写和MITM仍需启用。TikTok重写继续关闭。
- 所有脚本入口、解析器和占位图片都使用你仓库，唯一例外是明确禁止Fork的12306脚本；业务API、管理工具远程界面及用户扩展仍可能访问其他服务。

无需手动复制JS。不要再叠加旧分流或重写资源。导入后先在QX中确认两个分流和一个重写资源均下载成功，再用于日常连接。节点、订阅、证书及IX→直连自动、机场和AI手动策略不变。

## 核查与回退

原6项外部固定资源均与本次读取的上游默认分支内容相同，无需替换业务代码；本次调整的是5项资源的托管地址。保留原作者和声明，没有把“未找到许可证”写成作者已授权。作者明确拒绝的1项仍使用上游固定链接。

规则迁移逐条记录在本地规则迁移审查.json；对现有规则所列域名和www子域进行分流对照，不等于对所有未来域名或真实QX运行的证明。真实App效果仍需验证。异常可切回此前统一管理版的远程配置或内嵌回退版；原始备份也保留。

本包含节点认证、订阅和MITM证书，只用于私人导入，不要公开上传。
'''


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--private-domains-file', type=Path, required=True, help='Private JSON array of domains that must never move into public resources')
    args = parser.parse_args()
    private_domains = json.loads(args.private_domains_file.read_text())
    if not isinstance(private_domains, list) or not private_domains or any(not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9.-]+', value) for value in private_domains):
        raise ValueError('Expected a nonempty private domain list')
    build_remote(args.source, args.output, Path(__file__).resolve().parents[1], [value.lower() for value in private_domains])

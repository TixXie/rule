"""Import reviewed public resources without executing them or following upstream updates."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.parse
from restore_rewrites import load_sources, verified_body

BASE = 'https://raw.githubusercontent.com/TixXie/rule/quantumultx/'
EXTERNAL = {'kokoryh/Script'}
PERSONAL_SNAPSHOTS = {'Keywos/rule', 'ishowshu/qx', 'wf021325/qx', 'KOP-XIAO/QuantumultX'}


def identify(url):
    parsed = urllib.parse.urlsplit(url)
    parts = parsed.path.strip('/').split('/')
    if parsed.scheme != 'https' or parsed.hostname not in {'raw.githubusercontent.com', 'github.com'}:
        raise ValueError('Unexpected resource origin')
    if parts[2:4] == ['releases', 'download']:
        return '/'.join(parts[:2]), parts[4], '/'.join(parts[5:])
    return '/'.join(parts[:2]), parts[2], '/'.join(parts[3:])


def import_resources(repo, sources, licenses):
    feature = json.loads((repo/'audit/feature-resource-lock.json').read_text())
    source_rows = {row['url']: row for row in load_sources(sources) if row.get('ok')}
    license_rows = json.loads(licenses.read_text())
    parser = json.loads((repo/'audit/resource-lock.json').read_text())['runtime_parser']
    parser_original = next(row['url'] for row in source_rows.values() if row.get('tag') == 'resource_parser_url')
    items = [{**row, 'kind': 'rewrite_script'} for row in feature['script_pins']]
    items += [{**row, 'kind': 'passive_data'} for row in feature.get('passive_data_pins', [])]
    items += [{**parser, 'original_url': parser_original, 'fixed_url': parser['url'], 'kind': 'subscription_parser'}]
    records = []
    for item in items:
        origin, ref, filename = identify(item['fixed_url'])
        row = {**item, 'repository': origin, 'ref': ref}
        row.pop('url', None)
        if origin in EXTERNAL:
            row.update({'hosting': 'upstream_pinned', 'managed_url': item['fixed_url'], 'reason': '上游README明确禁止Fork；按用户条件继续保留原作者固定链接'})
        else:
            texts = license_rows.get(origin)
            if not texts and origin not in PERSONAL_SNAPSHOTS:
                raise ValueError('Missing preserved license: ' + origin)
            texts = texts or []
            data = verified_body(source_rows[item['original_url']], sources)
            if hashlib.sha256(data).hexdigest() != item['sha256']:
                raise ValueError('Resource pin mismatch')
            path = Path('vendor')/origin/ref/filename
            if '..' in path.parts:
                raise ValueError('Unsafe resource path')
            target = repo/path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            parent = repo/'vendor'/origin/ref
            for text in texts:
                (parent/text['path']).write_text(text['text'])
            notice = '\n'.join(['# 上游来源', '', '- Repository: https://github.com/'+origin,
                                '- Revision/tag: '+ref, '- Complete source: https://github.com/'+origin+'/archive/'+ref+'.tar.gz',
                                '- 文件保持审计快照原字节；未修改业务逻辑。',
                                '- 各文件及内嵌第三方组件的原声明继续适用；不把整个聚合仓库重新授权。',
                                '- 版本标签附件的源码与许可见上游对应版本；有明确许可证的保留许可证原文。',
                                '- '+('未找到完整文件的明确许可证，也未发现明确拒绝分发；按使用者要求保存个人用途快照，不推断或新增授权。' if not texts else '按上游原许可证保留快照。'), ''])
            (parent/'UPSTREAM.md').write_text(notice)
            row.update({'hosting': 'self_hosted_snapshot', 'path': path.as_posix(), 'managed_url': BASE+path.as_posix(),
                        'licenses': [text['path'] for text in texts], 'bytes': len(data)})
        records.append(row)
    manifest = {'profile': 'managed_resources', 'base_url': BASE, 'resources': records,
                'update_policy': '人工更新快照并重审；不从上游自动覆盖，不执行下载内容。',
                'limitations': ['业务接口、管理工具的远程界面和用户自行安装的扩展不属于静态镜像；不承诺所有网络访问都由本仓库提供。']}
    (repo/'audit/managed-resources.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-sources', type=Path, required=True)
    parser.add_argument('--licenses', type=Path, required=True)
    args = parser.parse_args()
    result = import_resources(Path(__file__).resolve().parents[1], args.audit_sources, args.licenses)
    print(json.dumps({'mirrored': sum(x['hosting'] == 'self_hosted_snapshot' for x in result['resources']),
                      'upstream_exceptions': sum(x['hosting'] == 'upstream_pinned' for x in result['resources'])}))

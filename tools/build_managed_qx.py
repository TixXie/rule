"""Migrate a private feature profile to reviewed centrally managed resources."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import urllib.parse
import zipfile
from build_qx import live, parse_sections
from build_feature_qx import render
from manage_resources import BASE
from compile_rules import compile_all


def replace_script(line, mapping):
    match = re.search(r'(\burl\s+script-\S+\s+)(\S+)\s*$', line)
    if not match:
        return line
    url, fragment = urllib.parse.urldefrag(match.group(2))
    if url not in mapping:
        raise ValueError('Unmanaged script reference')
    return line[:match.start(2)]+mapping[url]+('#'+fragment if fragment else '')


def build_managed(source, output, repo):
    if output.resolve().is_relative_to(repo) or output.exists():
        raise ValueError('Use a new private output directory outside the repository')
    original = parse_sections((source/'优化配置.conf').read_text())
    manifest = json.loads((repo/'audit/managed-resources.json').read_text())
    mapping = {row['fixed_url']: row['managed_url'] for row in manifest['resources']}
    own = []
    for script in sorted((source/'Scripts').glob('*.js')):
        data = script.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        path = Path('scripts/patches')/sha[:16]/script.name
        target = repo/path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        mapping[script.name] = BASE+path.as_posix()
        own.append({'name': script.name, 'path': path.as_posix(), 'sha256': sha, 'bytes': len(data), 'managed_url': mapping[script.name]})
    sections = {key: list(lines) for key, lines in original.items()}
    sections['filter_local'] = refresh_classified_rules(repo, sections['filter_local'])
    sections['rewrite_local'] = [replace_script(line, mapping) for line in sections['rewrite_local']]
    own_resources = [line for line in live(original['filter_remote']) if line.startswith(BASE)]
    assert len(own_resources) == 13 and all('enabled=false' in line for line in own_resources)
    sections['filter_remote'] = ['# 内嵌模式使用相同仓库规则；远程订阅变体见“远程资源配置.conf”。']+own_resources
    output.mkdir(mode=0o700, parents=True)
    for name in ['原始配置备份.conf', '证书检查.json', '功能资源版本锁.json', '功能保留与修补清单.json', '资源审计报告.md']:
        shutil.copy2(source/name, output/name)
    (output/'优化配置.conf').write_text(render(sections))
    public_rules, remote = routing_variant(repo, sections)
    (repo/'dist/Managed.list').write_text(public_rules)
    (output/'远程资源配置.conf').write_text(render(remote))
    publish_rewrites(repo, sections)
    (repo/'audit/managed-patches.json').write_text(json.dumps(own, ensure_ascii=False, indent=2)+'\n')
    (output/'资源版本清单.json').write_text(json.dumps({**manifest, 'own_patches': own}, ensure_ascii=False, indent=2)+'\n')
    evidence = json.loads((source/'静态验证.json').read_text())
    evidence.update({'profile': 'managed_resources', 'local_script_count': 0, 'manual_script_copy_required': False,
                     'mirrored_upstream_scripts': sum(row['hosting'] == 'self_hosted_snapshot' and row['kind'] == 'rewrite_script' for row in manifest['resources']),
                     'upstream_exceptions': sum(row['hosting'] == 'upstream_pinned' for row in manifest['resources']),
                     'managed_patch_count': len(own), 'published_resources_verified': False, 'QX_runtime_import_tested': False})
    (output/'静态验证.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+'\n')
    (output/'使用说明.md').write_text(usage())
    (output/'.gitignore').write_text('*\n')
    for path in output.rglob('*'):
        path.chmod(0o700 if path.is_dir() else 0o600)
    print(json.dumps({'mirrored_scripts': evidence['mirrored_upstream_scripts'], 'own_patches': len(own),
                      'upstream_exceptions': evidence['upstream_exceptions'], 'routing_rule_lines': len(live(public_rules.splitlines()))}))


def refresh_classified_rules(repo, lines):
    bundles, _ = compile_all(repo)
    result = []
    index = 0
    seen = set()
    prefix = '# 仓库原生规则：'
    while index < len(lines):
        line = lines[index]
        result.append(line)
        index += 1
        if line.startswith(prefix):
            filename = line[len(prefix):]
            if filename not in bundles or filename in seen:
                raise ValueError('Unexpected classified rule marker')
            seen.add(filename)
            result += live(bundles[filename].splitlines())
            while index < len(lines) and not lines[index].startswith('#') and not lines[index].startswith('geoip, cn, direct'):
                index += 1
    if seen != set(bundles):
        raise ValueError('Incomplete classified routing input')
    return result


def routing_variant(repo, sections):
    remote = {key: list(lines) for key, lines in sections.items()}
    lines = sections['filter_local']
    start = lines.index('# 仓库原生规则：WeChat.list')
    end = next(i for i in range(start, len(lines)) if lines[i] == 'geoip, cn, direct')
    if live(lines[end:]) != ['geoip, cn, direct', 'final, Final']:
        raise ValueError('Unexpected private filter tail')
    public = lines[start:end]
    for line in live(public):
        if len(line.split(',')) != 3 or not re.match(r'^(host|host-suffix|host-keyword|ip-cidr|ip6-cidr|ip-asn|user-agent),', line):
            raise ValueError('Unexpected public rule syntax')
    remote['filter_local'] = lines[:start]+lines[end:]
    remote['filter_remote'] = [BASE+'dist/Managed.list, tag=TixXie统一分流, update-interval=86400, opt-parser=false, enabled=true']
    assert live(lines) == live(remote['filter_local'][:start])+live(public)+live(lines[end:])
    return '# TixXie统一分流；13个原生列表及增强广告分流按功能版原顺序合并。\n'+'\n'.join(public)+'\n', remote


def publish_rewrites(repo, sections):
    directory = repo/'dist/rewrite'
    directory.mkdir(exist_ok=True)
    body = '# 功能保留版重写；来源见audit/feature-resource-lock.json及managed-resources.json。\n'
    body += '# 不附带个人调试域名或MITM证书；启用前应核对自己的解密范围。\n'
    body += '\n'.join(sections['rewrite_local']).strip()+'\n'
    (directory/'Managed.snippet').write_text(body)


def usage():
    return '''# QX 统一管理版

保留功能版的9组增强功能、IX→自建直连自动、机场和AI手动，TikTok重写继续关闭。

## 选一个配置导入

- `远程资源配置.conf`：日常使用，分流从你仓库的 `dist/Managed.list` 更新；13份分类原生列表仍在dist内维护，合并文件保持原先顺序。个人例外、策略、节点与证书保留在本机。
- `优化配置.conf`：相同分流内嵌的回退版本，避免规则文件加载失败时没有规则；重写所用脚本仍按下述链接加载。

作为独立配置导入，选择分流模式，Final选“自动选择”。不合并旧远程重写，不同时启用重复资源。新增修补脚本已使用你仓库链接，不再需要手动复制4个JS文件。重写规则本身仍内嵌，以保留原顺序、原证书与个人MITM范围；公开规则副本位于dist/rewrite/Managed.snippet，但本版不重复订阅它。

## 资源归属

86个上游脚本以审计原字节保存到你的仓库，连同原许可证、作者声明和对应源码入口；4个自有补丁也由你的仓库提供。6个许可不明的资源保留原作者固定版本：12306、网易、闲鱼、京东比价脚本，资源解析器，以及广告占位图片；详见资源版本清单。未使用转址包装来掩盖这些来源。

业务API、BoxJS/Sub-Store远程界面和你自行安装的扩展不属于镜像范围；集中管理不等于所有网络请求都发往你的仓库。订阅、节点认证和证书没有上传。资源版本人工更新并复核哈希，不自动追随上游最新版本。

## 注意与回退

保留原配置及工具数据备份，启用原有重写和受信任的MITM证书。若证书来自公共模板，应自行生成专属证书。京东比价使用前，到慢慢买“我的”重新获取一次参数。重要BoxJS/Sub-Store数据先在原工具内另行导出，本包配置备份不包含设备持久化数据。

静态和引用检查不等于真实QX导入与所有App验收；远程分流应在QX中确认下载成功后使用。异常时先切内嵌回退版，再按请求日志定位。旧功能保留版及原始备份均保留。

本包包含节点认证、机场订阅及MITM证书，只用于私人导入，不能上传公开仓库。
'''


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True, help='Previously verified private feature package directory')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build_managed(args.source, args.output, Path(__file__).resolve().parents[1])

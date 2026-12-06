"""Check central resource bytes without executing any downloaded script."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import urllib.request
from manage_resources import BASE


def public_files(repo):
    lock = json.loads((repo/'audit/managed-resources.json').read_text())
    own = json.loads((repo/'audit/managed-patches.json').read_text())
    files = [row for row in lock['resources'] if row['hosting'] == 'self_hosted_snapshot']+own
    for path in sorted((repo/'dist').rglob('*')):
        if path.is_file() and path.suffix in {'.list', '.snippet'}:
            files.append({'path': path.relative_to(repo).as_posix(), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'bytes': path.stat().st_size})
    return files


def check(row, repo, remote):
    path = repo/row['path']
    if not path.resolve().is_relative_to(repo):
        raise ValueError('Unsafe resource path')
    body = path.read_bytes()
    if remote:
        request = urllib.request.Request(BASE+row['path'], headers={'User-Agent': 'TixXie-resource-check/1.0', 'Cache-Control': 'no-cache'})
        with urllib.request.urlopen(request, timeout=25) as response:
            body = response.read(5*1024*1024+1)
    actual = hashlib.sha256(body).hexdigest()
    return {'path': row['path'], 'bytes': len(body), 'sha256': actual, 'ok': actual == row['sha256']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--remote', action='store_true')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    def run(row):
        try:
            return check(row, repo, args.remote)
        except Exception as error:
            return {'path': row['path'], 'ok': False, 'error': str(error)}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run, public_files(repo)))
    report = {'mode': 'remote' if args.remote else 'local', 'checked': len(results), 'passed': sum(row['ok'] for row in results), 'results': results}
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({key: value for key, value in report.items() if key != 'results'}))
    for row in results:
        if not row['ok']:
            print(json.dumps(row))
    raise SystemExit(0 if all(row['ok'] for row in results) else 1)

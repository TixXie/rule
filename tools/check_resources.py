import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import urllib.parse
import urllib.request


def check(item):
    url = item['url']
    result = {'url': url}
    parsed = urllib.parse.urlsplit(url)
    allowed = {'raw.githubusercontent.com', 'github.com', 'gist.githubusercontent.com'}
    if parsed.scheme != 'https' or parsed.hostname not in allowed or parsed.username or parsed.password:
        return {**result, 'status': 'refused_unexpected_source'}
    try:
        request = urllib.request.Request(url, headers={'User-Agent': 'TixXie-rule-review/1.0'})
        with urllib.request.urlopen(request, timeout=20) as response:
            body = response.read(5*1024*1024+1)
        if len(body) > 5*1024*1024:
            return {**result, 'status': 'too_large'}
        sha = hashlib.sha256(body).hexdigest()
        return {**result, 'sha256': sha, 'bytes': len(body), 'status': 'unchanged' if sha == item['sha256'] else 'changed_requires_review'}
    except Exception as error:
        return {**result, 'status': 'fetch_failed', 'error': str(error)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Only download and hash public sources; never execute them.')
    parser.add_argument('--all', action='store_true')
    parser.add_argument('--features', action='store_true', help='Also verify the preserved-feature script and data version pins.')
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    lock = json.loads((repo/'audit/resource-lock.json').read_text())
    sources = [lock['runtime_parser']]
    if args.features:
        features = json.loads((repo/'audit/feature-resource-lock.json').read_text())
        for row in features['script_pins'] + features['mock_data_pins'] + features.get('passive_data_pins', []):
            sources.append({'url': row['fixed_url'], 'sha256': row['sha256']})
    if args.all:
        sources += [row for row in lock['resources'] if row.get('ok') and '/blob/' not in row['url']]
    unique = {row['url']: row for row in sources}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(check, unique.values()))
    print(json.dumps(results, ensure_ascii=False, indent=2))
    raise SystemExit(0 if all(row['status'] == 'unchanged' for row in results) else 1)

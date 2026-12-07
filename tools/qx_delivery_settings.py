"""Normalize subscription parsing and put Final after TikTok."""
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from build_qx import setting


def normalize_subscriptions(lines):
    result = []
    for line in lines:
        if not line.strip() or line.lstrip().startswith(('#', ';', '//')):
            result.append(line)
            continue
        url, separator, options = line.partition(',')
        parts = urlsplit(url.strip())
        if parts.scheme not in {'http', 'https'}:
            raise ValueError('Expected an HTTP subscription')
        parameters = [(key, value) for key, value in parse_qsl(parts.fragment, keep_blank_values=True) if key.lower() != 'ua']
        parameters.append(('UA', '1'))
        fragment = urlencode(parameters, safe='|^$()[]{}:*/\\')
        updated = urlunsplit(parts._replace(fragment=fragment))
        result.append(setting(updated+separator+options, 'opt-parser', 'true'))
    return result


def final_last(lines):
    result = []
    final = []
    for line in lines:
        if re.match(r'^\s*[^#;/][^=]*=\s*Final\s*,', line):
            final.append(line)
        else:
            result.append(line)
    if len(final) != 1:
        raise ValueError('Expected exactly one Final group')
    index = max(i for i, line in enumerate(result) if line.strip())+1
    return result[:index]+final+result[index:]

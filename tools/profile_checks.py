"""Static compatibility checks; this is not Quantumult X's own config parser."""
import re
import urllib.parse

HTTP_CHECK_URL = 'http://www.gstatic.com/generate_204'


def check_server_check_urls(text):
    checked = 0
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith(('#', ';', '//')):
            continue
        match = re.search(r'(?:^|,)\s*server_check_url\s*=\s*([^,]*)', line)
        if not match:
            continue
        value = match.group(1).strip()
        parsed = urllib.parse.urlsplit(value)
        if re.search(r'\s|[\x00-\x1f\x7f]', value) or not value.isascii():
            raise ValueError(f'Line {number}: server_check_url contains whitespace or non-ASCII characters')
        if parsed.scheme != 'http' or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
            raise ValueError(f'Line {number}: use an HTTP server_check_url for the reported QX client; HTTPS was rejected on import')
        try:
            port = parsed.port
        except ValueError as error:
            raise ValueError(f'Line {number}: invalid server_check_url port') from error
        if port is not None and not 1 <= port <= 65535:
            raise ValueError(f'Line {number}: invalid server_check_url port')
        checked += 1
    return checked


def prepare_profile(text):
    pattern = r'^[ \t]*server_check_url[ \t]*=[ \t]*https://www\.gstatic\.com/generate_204[ \t]*$'
    text = re.sub(pattern, 'server_check_url='+HTTP_CHECK_URL, text, flags=re.M)
    check_server_check_urls(text)
    return text

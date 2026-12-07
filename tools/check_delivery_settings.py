"""Verify subscription credentials, fragment merge, flags and Final order."""
from urllib.parse import urlsplit, parse_qsl
from qx_delivery_settings import normalize_subscriptions, final_last


def check():
    original = ['https://example.org/sub?token=example#UA=0&udp=1, tag=Test, opt-parser=false, enabled=false',
                'https://example.org/sub2?token=second, tag=Other, enabled=true']
    updated = normalize_subscriptions(original)
    for old, new in zip(original, updated):
        a, b = [urlsplit(value.split(',')[0]) for value in [old, new]]
        assert a._replace(fragment='') == b._replace(fragment='')
        assert dict(parse_qsl(b.fragment))['UA'] == '1'
        assert 'opt-parser=true' in new
    assert 'enabled=false' in updated[0] and 'enabled=true' in updated[1]
    assert dict(parse_qsl(urlsplit(updated[0].split(',')[0]).fragment))['udp'] == '1'
    assert normalize_subscriptions(updated) == updated
    source = ['static=Final, Auto Select, reject', 'static=Streaming, Auto Select', 'static=TikTok, US Nodes', '']
    expected = [source[1], source[2], source[0], '']
    assert final_last(source) == expected and final_last(expected) == expected
    return {'credential_URLs_preserved': True, 'UA1_parser_and_enabled_flags_checked': True,
            'existing_fragment_options_preserved': True, 'Final_last_and_idempotent': True}


if __name__ == '__main__':
    import json
    print(json.dumps(check()))

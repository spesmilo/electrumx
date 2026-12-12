import pytest

from electrumx.server.peers import blacklist_matches, parse_blacklist


def test_parse_blacklist():
    blacklist = parse_blacklist('[" *.Bad.example ", "evil.example.org.", "192.0.2.1", ""]')
    assert blacklist == {'*.bad.example', 'evil.example.org', '192.0.2.1'}
    # internationalized entries also match their punycode (ASCII) form
    assert 'xn--alimentosnario-2nb.com' in parse_blacklist('["alimentosnari\\u00f1o.com"]')


@pytest.mark.parametrize('host, ip_addr, expected', [
    ('evil.example.org', None, True),
    ('EVIL.example.org.', None, True),
    ('www.evil.example.org', None, False),
    ('electrum.bad.example', None, True),
    ('a.b.bad.example.', None, True),
    ('bad.example', None, True),
    ('notbad.example', None, False),
    ('192.0.2.1', None, True),
    ('good.example.net', '192.0.2.1', True),
    ('good.example.net', '192.0.2.2', False),
])
def test_blacklist_matches(host, ip_addr, expected):
    blacklist = parse_blacklist('["*.bad.example", "evil.example.org", "192.0.2.1"]')
    assert blacklist_matches(blacklist, host, ip_addr) is expected

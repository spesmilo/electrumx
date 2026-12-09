import json
import time

import pytest

from electrumx.server.peers import Blacklist, blacklist_matches, parse_blacklist


def test_parse_blacklist():
    blacklist = parse_blacklist('[" *.Bad.example ", "evil.example.org.", "192.0.2.1", ""]')
    assert blacklist == Blacklist(frozenset({'*.bad.example', 'evil.example.org', '192.0.2.1'}))
    # internationalized entries also match their punycode (ASCII) form
    assert 'xn--alimentosnario-2nb.com' in parse_blacklist('["alimentosnari\\u00f1o.com"]').entries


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


def test_parse_blacklist_long_non_ascii_entry():
    # Python's IDNA codec is quadratic on long non-ASCII labels: such entries are kept as they
    # are, without the encoding (about 8 s for this one before the length cap)
    entry = ''.join(chr(0x4e00 + i) for i in range(8000))
    start = time.monotonic()
    assert parse_blacklist(json.dumps([entry])).entries == {entry}
    assert time.monotonic() - start < 1


@pytest.mark.parametrize('entry, expected', [
    ('alimentosnariño.com', {'alimentosnariño.com', 'xn--alimentosnario-2nb.com'}),
    # IDNA2003 maps these to other domains ('strasse.de', 'xn--4xaa.example'): no ASCII form
    ('straße.de', {'straße.de'}),
    ('ςς.example', {'ςς.example'}),
    ('*.straße.de', {'*.straße.de'}),
])
def test_parse_blacklist_ascii_form_round_trips(entry, expected):
    assert parse_blacklist(json.dumps([entry])).entries == expected


@pytest.mark.parametrize('host, expected', [
    ('ſpam.example', True),        # long s: resolves as spam.example
    ('SPAM.example', True),
    ('Kpam.example', False),       # Kelvin sign: kpam.example
    ('K.spam.example', False),
    ('x.ſpam.example', False),
    ('x.ſub.example', True),       # *.sub.example
    ('ınfo.example', False),       # dotless i is a different name (xn--nfo-iua.example)
    ('evil.example.', True),
])
def test_blacklist_matches_idna_mapped_host(host, expected):
    blacklist = parse_blacklist('["spam.example", "*.sub.example", "evil.example"]')
    assert blacklist_matches(blacklist, host, None) is expected


def test_parse_blacklist_ips_and_networks():
    blacklist = parse_blacklist('''[
        "2001:DB8:0:0::5", "::ffff:192.0.2.7", "192.0.2.0/24", "2001:db8:1:2::/64",
        "198.51.100.9/24", "203.0.113.0/8", "2001:db8::/16", "192.0.2.0/33", "nonsense/24",
        7, {"future": "use"}, null
    ]''')
    # IP addresses are kept in their canonical form; IPv4-mapped addresses become IPv4
    assert blacklist.entries == {'2001:db8::5', '192.0.2.7'}
    # host bits are ignored; networks wider than /16 (IPv4) or /32 (IPv6) are skipped
    assert [str(n) for n in blacklist.networks] == ['192.0.2.0/24', '2001:db8:1:2::/64', '198.51.100.0/24']
    assert len(blacklist) == 5
    with pytest.raises(ValueError):
        parse_blacklist('{"192.0.2.1": true}')


@pytest.mark.parametrize('host, ip_addr, expected', [
    ('good.example.net', '192.0.2.200', True),
    ('good.example.net', '192.0.3.1', False),
    ('192.0.2.55', None, True),
    ('good.example.net', '::ffff:192.0.2.55', True),
    ('good.example.net', '::ffff:c000:237', True),
    ('good.example.net', '2001:db8:1:2:abcd::1', True),
    ('2001:db8:1:2::77', None, True),
    ('good.example.net', '2001:db8:1:3::1', False),
    ('good.example.net', '2001:db8::5', True),
    ('2001:0DB8:0000::5', None, True),
    ('good.example.net', '198.51.100.9', True),
    ('good.example.net', '::ffff:198.51.100.9', True),
    ('good.example.net', '198.51.100.10', False),
    ('good.example.net', None, False),
    ('electrum.bad.example', None, True),
])
def test_blacklist_matches_ips_and_networks(host, ip_addr, expected):
    blacklist = parse_blacklist(
        '["*.bad.example", "192.0.2.0/24", "2001:db8:1:2::/64", "2001:db8::5", "198.51.100.9"]')
    assert blacklist_matches(blacklist, host, ip_addr) is expected

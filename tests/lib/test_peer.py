import pytest

from electrumx.lib.peer import Peer


@pytest.fixture(autouse=True)
def default_ports():
    saved = Peer.DEFAULT_PORTS
    # Bitcoin PEER_DEFAULT_PORTS values, as the app sets at runtime
    Peer.DEFAULT_PORTS = {'t': 50001, 's': 50002}
    yield
    Peer.DEFAULT_PORTS = saved


def peer(real_name, ip_addr=None):
    p = Peer.from_real_name(real_name, 'test')
    p.ip_addr = ip_addr
    return p


def test_from_real_name_default_ports():
    p = peer('erbium1.sytes.net v1.0 s t')
    assert p.host == 'erbium1.sytes.net'
    assert p.ssl_port == 50002
    assert p.tcp_port == 50001
    assert p.protocol_min == '1.0'
    assert p.protocol_max == '1.0'
    assert p.pruning is None


def test_from_real_name_custom_ports_and_pruning():
    p = peer('h.example.com v1.4 s50003 t51001 p1000')
    assert p.host == 'h.example.com'
    assert p.ssl_port == 50003
    assert p.tcp_port == 51001
    assert p.pruning == 1000
    assert p.protocol_min == '1.4'
    assert p.protocol_max == '1.4'


def test_real_name_roundtrip():
    # The on-the-wire peer exchange format: parse then re-render
    real_name = 'h.example.com v1.4 s50003 t51001 p1000'
    p = peer(real_name)
    assert p.real_name() == 'h.example.com v1.4 p1000 s50003 t51001'
    p2 = peer(p.real_name())
    assert p2.host == p.host
    assert p2.ssl_port == p.ssl_port
    assert p2.tcp_port == p.tcp_port
    assert p2.pruning == p.pruning
    assert p2.protocol_min == p.protocol_min
    assert p2.protocol_max == p.protocol_max


def test_real_name_default_ports_as_bare_letters():
    p = peer('erbium1.sytes.net v1.0 s t')
    # Default ports render as bare letters
    assert p.real_name() == 'erbium1.sytes.net v1.0 s t'
    p = peer('h.example.com v1.4 s50003 t51001 p1000')
    # Non-default ports render with their number
    assert p.real_name() == 'h.example.com v1.4 p1000 s50003 t51001'


def test_to_tuple_peers_subscribe_format():
    # (ip_addr or host, host, details) as returned by server.peers.subscribe
    p = peer('erbium1.sytes.net v1.0 s t', ip_addr='1.2.3.4')
    assert p.to_tuple() == ('1.2.3.4', 'erbium1.sytes.net', ['v1.0', 's', 't'])
    p = peer('h.example.com v1.4 s50003 t51001 p1000')
    assert p.to_tuple() == ('h.example.com', 'h.example.com',
                            ['v1.4', 'p1000', 's50003', 't51001'])


def test_matches():
    p = peer('Foo.Bar.com v1.0 s', ip_addr='9.9.9.9')
    same_host = peer('foo.bar.com v1.0 s t')
    same_ip = peer('other.com v1.0 s', ip_addr='Foo.Bar.com')
    unrelated = peer('unrelated.org v1.0 s', ip_addr='8.8.8.8')
    # Hostname matching is case-insensitive; a peer also matches if its
    # ip_addr equals our hostname or its host equals our ip_addr
    assert p.matches([same_host, same_ip, unrelated]) == [same_host, same_ip]


def test_bucket_for_internal_purposes():
    # Loose restrictions: IPv4 buckets by full address, IPv6 by /64
    assert peer('x.com v1.0 s', ip_addr='1.2.3.4').bucket_for_internal_purposes() == '1.2.3.4'
    assert (peer('x.com v1.0 s', ip_addr='2001:db8:abcd:12::1')
            .bucket_for_internal_purposes()) == '2001:db8:abcd:12::/64'
    assert peer('x.onion v1.0 s', ip_addr='1.2.3.4').bucket_for_internal_purposes() == 'onion'
    assert peer('x.com v1.0 s').bucket_for_internal_purposes() == ''


def test_bucket_for_external_interface():
    # Stricter restrictions: IPv4 buckets by /16, IPv6 by /56
    assert peer('x.com v1.0 s', ip_addr='1.2.3.4').bucket_for_external_interface() == '1.2.0.0/16'
    assert (peer('x.com v1.0 s', ip_addr='2001:db8:abcd:12::1')
            .bucket_for_external_interface()) == '2001:db8:abcd::/56'
    assert peer('x.onion v1.0 s', ip_addr='1.2.3.4').bucket_for_external_interface() == 'onion'
    assert peer('x.com v1.0 s').bucket_for_external_interface() == ''


def test_is_valid_and_is_public():
    global_ip = peer('1.2.3.4 v1.0 s')
    assert global_ip.is_valid
    assert global_ip.is_public
    private_ip = peer('10.0.0.5 v1.0 s')
    assert private_ip.is_valid
    assert not private_ip.is_public
    localhost = peer('localhost v1.0 s')
    assert localhost.is_valid
    assert not localhost.is_public
    onion = peer('x.onion v1.0 s')
    assert onion.is_tor
    assert onion.is_valid
    assert onion.is_public
    assert not peer('bad_host_!.com v1.0 s').is_valid


def test_peers_from_features_caps_host_count():
    def features(n):
        return {'hosts': {f'host{i}.com': {'ssl_port': 50002}
                          for i in range(n)}}
    # More than 5 hosts is refused outright
    assert Peer.peers_from_features(features(6), 'test') == []
    peers = Peer.peers_from_features(features(5), 'test')
    assert len(peers) == 5
    assert [p.host for p in peers] == [f'host{i}.com' for i in range(5)]
    assert all(p.ssl_port == 50002 for p in peers)

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from electrumx.lib.coins import Verge, VergeTestnet, VergeRegtest
from electrumx.server.daemon import DaemonError


def capabilities(coin):
    return {
        'schema_version': 1,
        'network': {'mainnet': 'main', 'testnet': 'test', 'regtest': 'regtest'}[coin.NET],
        'network_id': {'mainnet': 1, 'testnet': 2, 'regtest': 3}[coin.NET],
        'genesis_hash': coin.GENESIS_HASH,
        'atomic_units_per_coin': 1_000_000,
        'activation': {'bond_rules_height': 1, 'pq_spending_height': 1,
                       'pos_height': coin.POS_ACTIVATION_HEIGHT},
        'addresses': {'hrp': coin.PQ_HRPS[0]},
        'headers': {'pow_bytes': 80, 'pos_bytes': 112},
        'transactions': {'pos_version': 0x05475658},
        'signing': {'algorithm': 'ML-DSA-44', 'backend_available': True},
        'chain': {'height': 123, 'best_block_hash': '11' * 32},
        'limits': {'next_block_max_bytes': 8_000_000},
        'wallet_identifier': 'must-not-be-forwarded',
    }


def daemon(coin):
    instance = coin.DAEMON(coin, 'http://test:test@127.0.0.1:1/')
    instance._send_single = AsyncMock(return_value=capabilities(coin))
    return instance


@pytest.mark.asyncio
@pytest.mark.parametrize('coin', (Verge, VergeTestnet, VergeRegtest))
async def test_capabilities_are_shared_bounded_and_public(coin):
    instance = daemon(coin)
    instance._send_single.return_value['signing']['private_future_field'] = 'must-not-be-forwarded'
    results = await asyncio.gather(*(instance.pq_capabilities() for _ in range(5)))
    instance._send_single.assert_awaited_once_with('getpqinfo')
    for result in results:
        assert result['available'] is True
        assert result['genesis_hash'] == coin.GENESIS_HASH
        assert 'chain' not in result and 'limits' not in result
        assert 'wallet_identifier' not in result
        assert 'private_future_field' not in result['signing']
    results[0]['addresses']['hrp'] = 'bad'
    assert (await instance.pq_capabilities())['addresses']['hrp'] == coin.PQ_HRPS[0]
    instance._pq_info_cache = (None, 0)
    instance._send_single.side_effect = DaemonError({'code': -32601, 'message': 'Method not found'})
    assert await instance.pq_capabilities() == {'available': False, 'status': 'unsupported'}
    assert instance._send_single.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize('field,value', (
    ('schema_version', 2), ('schema_version', True), ('network_id', 99), ('network_id', True),
    ('genesis_hash', '00' * 32), ('network', 'test'),
    ('atomic_units_per_coin', 100_000_000), ('addresses', {'hrp': 'xvgtpq'}),
    ('activation', []), ('signing', None), ('headers', 'not-an-object'),
))
async def test_incompatible_capabilities_fail_closed(field, value):
    instance = daemon(Verge)
    instance._send_single.return_value[field] = value
    assert await instance.pq_capabilities() == {'available': False, 'status': 'incompatible'}


@pytest.mark.asyncio
async def test_capability_timeout_does_not_break_legacy_queries():
    instance = daemon(Verge)
    instance.PQ_INFO_TIMEOUT_SECONDS = 0.01

    async def waiting(*args):
        await asyncio.Event().wait()

    instance._send_single.side_effect = waiting
    assert await instance.pq_capabilities() == {'available': False, 'status': 'unavailable'}
    instance._send_single.side_effect = None
    instance._send_single.return_value = ['00' * 32]
    assert await instance.mempool_txids_hum() == ['00' * 32]
    instance._send_single.assert_awaited_with('getrawmempool')


@pytest.mark.asyncio
@pytest.mark.parametrize('protocol', ((1, 4), (1, 6), (1, 7)))
async def test_server_features_include_only_optional_verge_extension(protocol):
    session = object.__new__(Verge.SESSIONCLS)
    session.env = SimpleNamespace(coin=Verge, report_services=[])
    session.protocol_tuple = protocol
    session.bump_cost = Mock()
    session.session_mgr = SimpleNamespace(daemon=daemon(Verge), bp=SimpleNamespace(stealth_ready=False))
    result = await session.phandle_server_features_async()
    assert result['genesis_hash'] == Verge.GENESIS_HASH
    assert result['verge']['available'] is True
    assert ('hash_function' in result) == (protocol < (1, 7))
    assert 'wallet_identifier' not in result['verge']

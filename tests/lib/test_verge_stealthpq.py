# Copyright (c) 2026 Verge
# See the file "LICENCE" for copyright and warranty information.

from bisect import bisect_left
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from aiorpcx import RPCError

from electrumx.lib.coins import Coin, VergeRegtest, VergeTestnet
from electrumx.lib.hash import hash_to_hex_str
from electrumx.lib.script import is_unspendable_legacy
from electrumx.server.block_processor import BlockProcessor, ChainError
from electrumx.server.history import History
from electrumx.server.session import ElectrumX
from electrumx.server.verge import CHECKPOINT, LABELS, PAGE_SIZE, frame_kind, labels
from .test_verge import make_pos_header, make_transaction, PQ_SCRIPT, MULTISIG_SCRIPT


def frame(tag, size):
    data = bytes(size)
    result = b'\x6a\x04' + tag + b'\x01'
    while data:
        chunk, data = data[:520], data[520:]
        n = len(chunk)
        result += (bytes([n]) if n <= 75 else b'\x4d' + n.to_bytes(2, 'little')) + chunk
    return result


SPR = frame(b'SPR', 4156)
SPQ = frame(b'SPQ', 1088)


def block(outputs):
    raw = make_pos_header() + b'\x01' + make_transaction(outputs=outputs)
    return VergeTestnet.block(raw, 1)


@pytest.mark.parametrize('frame,kind', [(SPR, 'SPR'), (SPQ, 'SPQ')])
def test_frames(frame, kind):
    assert frame_kind(frame) == kind
    for offset in [0, 1, 2, 5, 6, 7, 8, 529, 1052]:
        bad = bytearray(frame)
        bad[offset] ^= 1
        assert frame_kind(bad) is None
    assert frame_kind(frame[:-1]) is None
    assert frame_kind(frame + b'\0') is None


@pytest.mark.parametrize('outputs,expected', [
    ([(0, SPR)], ['SPR']), ([(1, SPR)], []), ([(0, SPQ)], []),
    ([(0, SPQ), (0, PQ_SCRIPT)], []), ([(0, SPQ), (1, MULTISIG_SCRIPT)], []),
    ([(1, SPQ), (1, PQ_SCRIPT)], []), ([(0, SPQ), (1, PQ_SCRIPT)], ['SPQ']),
    ([(0, SPQ), (0, SPQ), (1, PQ_SCRIPT)], ['SPQ']),
])
def test_candidates(outputs, expected):
    assert list(labels(block(outputs).transactions[0])) == [LABELS[k] for k in expected]


class Entries:
    def __init__(self, keys):
        self.keys = keys
        self.idx = 0

    def seek(self, key):
        self.idx = bisect_left(self.keys, key)

    def __iter__(self):
        return ((k, b'') for k in self.keys[self.idx:])


class MemoryDB(dict):
    for_sync = False
    put = dict.__setitem__
    delete = dict.__delitem__

    def iterator(self, prefix, reverse=False):
        return Entries(sorted((k for k in self if k.startswith(prefix)), reverse=reverse))

    def write_batch(self):
        return nullcontext(self)


def processor():
    bp = object.__new__(VergeTestnet.BLOCK_PROCESSOR)
    bp.coin = VergeTestnet
    bp._gil_enabled = True
    bp.logger = Mock()
    bp.utxo_cache = {}
    bp.touched_hashxs = set()
    bp.touched_outpoints = set()
    bp.tx_count, bp.height = 2, 1
    bp.db = SimpleNamespace(history=History(), tx_counts=[1, 2], read_undo_info=lambda h: b'')
    bp.db.history.db = MemoryDB()
    return bp


@pytest.mark.parametrize('coin', (VergeTestnet, VergeRegtest))
def test_sync_estimate_with_genesis_baseline(coin):
    bp = object.__new__(coin.BLOCK_PROCESSOR)
    bp.coin = coin
    bp.daemon = SimpleNamespace(cached_height=lambda: 5)
    bp.height, bp.tx_count = -1, 0
    assert bp.estimate_txs_remaining() == 6.0
    bp.height, bp.tx_count = 2, 3
    assert bp.estimate_txs_remaining() == 3.0


def test_index_and_rollback():
    assert Coin.BLOCK_PROCESSOR is BlockProcessor
    bp = processor()
    txs = block([(0, SPQ), (1, PQ_SCRIPT)]).transactions
    bp.advance_txs_process_outputs(txs, height=1)
    assert len(bp.utxo_cache) == 1
    bp.db.history.flush()
    assert list(bp.db.history.get_txnums(LABELS['SPQ'])) == [1]
    bp.touched_hashxs.clear()
    bp.backup_txs(txs, is_unspendable_legacy)
    bp.db.history.backup(hashXs=bp.touched_hashxs, tx_count=1)
    assert not bp.utxo_cache
    assert not list(bp.db.history.get_txnums(LABELS['SPQ']))


@pytest.mark.asyncio
async def test_replay_and_resume(monkeypatch):
    bp = processor()
    blk = block([(0, SPR)])
    anchor = bp.coin.header_hash_rev(blk.header)
    bp.db.fs_txids_rev_at_blockheight = lambda h: [blk.transactions[0].txid_rev]
    bp.db.get_blockheight_from_blockhash = lambda h: 1 if h == hash_to_hex_str(anchor) else None
    bp.db.fs_block_hashes_rev = AsyncMock(return_value=[anchor])
    bp.daemon = SimpleNamespace(raw_blocks=AsyncMock(return_value=[blk.raw]))
    monkeypatch.setattr(BlockProcessor, '_first_open_dbs', AsyncMock())
    monkeypatch.setattr(BlockProcessor, '_first_caught_up', AsyncMock())
    await bp._first_open_dbs()
    assert not bp.stealth_ready
    with pytest.raises(ChainError):
        bp._backfill_batch(1, [bytes(32)], [blk.raw])
    assert CHECKPOINT not in bp.db.history.db
    await bp._first_caught_up()
    assert bp.stealth_ready
    await bp._first_open_dbs()
    assert bp.stealth_ready
    bp.db.history.db[CHECKPOINT] = bytes.fromhex('00000001') + bytes(32)
    await bp._first_open_dbs()
    assert not bp.stealth_ready
    await bp._first_caught_up()
    assert list(bp.db.history.get_txnums(LABELS['SPR'])) == [1]


@pytest.mark.asyncio
async def test_paged_lookup():
    bp = processor()
    bp.db.db_height = 2
    bp.db.tx_counts = [1, 2, 3 + PAGE_SIZE]
    bp.db.fs_txid_rev = lambda n: (n.to_bytes(32, 'little'), 1 if n == 1 else 2)
    bp.db.fs_block_hashes_rev = AsyncMock(return_value=[bytes(range(32))])
    bp.db.DBError = RuntimeError
    bp.db.history.add_unflushed([[LABELS['SPR']]] * (2 + PAGE_SIZE), 1)
    bp.db.history.flush()
    s = object.__new__(bp.coin.SESSIONCLS)
    s.bump_cost = Mock()
    s.coin, s.db = bp.coin, bp.db
    s.env = SimpleNamespace(coin=bp.coin, report_services=[])
    s.session_mgr = SimpleNamespace(bp=bp, _reorg_count=0, get_block_ref_for_chaintip=lambda: 2,
                                    daemon=SimpleNamespace(pq_capabilities=AsyncMock(return_value={'available': True})))
    method = 'blockchain.verge.stealthpq.get'
    for protocol in ((1, 4), (1, 7)):
        s.set_request_handlers(protocol)
        other = object.__new__(ElectrumX)
        other.set_request_handlers(protocol)
        assert method in s.request_handlers and method not in other.request_handlers
    get = s.request_handlers[method]
    with pytest.raises(RPCError):
        await get('SPR', 1, 2)
    bp.stealth_ready = True
    assert (await s.phandle_server_features_async())['verge']['stealthpq']['through_height'] == 2
    for args in [('bad', 1, 2), ('SPR', 0, 2), ('SPR', True, 2), ('SPQ', 2, 1),
                 ('SPQ', 1, 3), ('SPQ', 2, 2, 1), ('SPQ', 2, 2, 3 + PAGE_SIZE)]:
        with pytest.raises(RPCError):
            await get(*args)
    assert not (await get('SPQ', 1, 2))['transactions']
    assert len((await get('SPR', 1, 1))['transactions']) == 1
    first = await get('SPR', 2, 2)
    assert first['block_hash'] == hash_to_hex_str(bytes(range(32)))
    assert len(first['transactions']) == PAGE_SIZE
    last = await get('SPR', 2, 2, first['next'])
    assert last['next'] is None
    assert [int(r['tx_hash'], 16) for r in first['transactions'] + last['transactions']] == list(range(2, PAGE_SIZE + 3))

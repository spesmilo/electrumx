"""NU8 legacy-only indexing in the block processor and mempool."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock, Mock

import pytest

from electrumx.lib.coins import Zcash
from electrumx.lib.script import is_unspendable_legacy
from electrumx.server.block_processor import BlockProcessor
from electrumx.server.db_util import pack_satoshis_val, pack_txnum, pack_txoutidx
from electrumx.server.mempool import MemPoolAPI
from tests.zcash_v7 import LOCKTIME, PQ_AUTH, PQ_IN, PQ_OUT, mixed, wire


PREVOUT = (b'\x01' * 32, 0)
INPUT_HASHX = b'I' * 11
OUTPUT_HASHXS = [Zcash.hashX_from_script(script) for script in (b'\x52', b'\x53')]
PQ_ONLY = wire([(0, 500), (5, -500)],
               [(0, b'\x00\x00\x02' + PQ_IN + b'\x02' + PQ_OUT + LOCKTIME)],
               [(0, PQ_AUTH)])


@pytest.mark.asyncio
@pytest.mark.parametrize('fee', [0, 1000])
async def test_mempool_uses_explicit_fee_and_only_legacy_outpoints(fee):
    api = Mock(spec=MemPoolAPI)
    pool = Zcash.MEMPOOL(Zcash, api)
    raw = mixed(fee)
    txid = Zcash.DESERIALIZER(raw).read_tx().txid_rev
    pqid = Zcash.DESERIALIZER(PQ_ONLY).read_tx().txid_rev
    raw_txs = {txid[::-1].hex(): raw, pqid[::-1].hex(): PQ_ONLY}
    api.raw_transactions = AsyncMock(side_effect=lambda ids: [raw_txs[i] for i in ids])
    # The visible input minus visible outputs is 500, different from either fee.
    api.lookup_utxos = AsyncMock(return_value=[(INPUT_HASHX, 1000)])
    tx_map, utxos = await pool._fetch_raw_txs_and_utxos(
        new_txids_rev={txid, pqid}, all_txids_rev={txid, pqid})
    api.lookup_utxos.assert_awaited_once_with((PREVOUT,))
    touched, outpoints = set(), set()
    assert pool._accept_transactions(
        tx_map=tx_map, utxo_map=utxos, touched_hashxs=touched, touched_outpoints=outpoints,
        topologically_sort=True) == ({}, {})
    assert pool.txs[txid].fee == fee
    assert pool.txs[txid].size == len(raw)
    assert pool.txs[pqid].fee == 500
    assert pool.txo_to_spender == {PREVOUT: txid}
    assert outpoints == {PREVOUT, (txid, 0), (txid, 1)}
    assert touched == {INPUT_HASHX, *OUTPUT_HASHXS}
    assert all(pool.hashXs[h] == {txid} for h in touched)


def test_legacy_utxos_history_and_rollback():
    db = Mock(tx_counts=[1])
    bp = BlockProcessor(Mock(coin=Zcash, daemon_poll_interval_blocks_msec=1000),
                        db, Mock(), Mock())
    bp.height = 1
    bp.tx_count = 3
    previous = PREVOUT[0] + pack_txoutidx(PREVOUT[1])
    coin = INPUT_HASHX + pack_txnum(0) + pack_satoshis_val(1000)
    bp.utxo_cache[previous] = coin
    txs = [Zcash.DESERIALIZER(raw).read_tx() for raw in (PQ_ONLY, mixed())]
    txid = txs[1].txid_rev
    with ThreadPoolExecutor(max_workers=1) as bp.pool_executor2:
        bp.advance_txs_process_outputs(txs, height=1)
        bp.advance_txs_process_inputs(txs, height=1, add_undo_info=True)
    # The PQ-only transaction occupies a position without adding any history.
    assert bp.utxo_cache == {
        txid + pack_txoutidx(i): hashx + pack_txnum(2) + pack_satoshis_val(value)
        for i, (hashx, value) in enumerate(zip(OUTPUT_HASHXS, [300, 200]))
    }
    assert bp.touched_outpoints == {PREVOUT, (txid, 0), (txid, 1)}
    assert bp.touched_hashxs == {INPUT_HASHX, *OUTPUT_HASHXS}
    assert [call.args[0] for call in db.history.add_unflushed.call_args_list] == [
        [[], OUTPUT_HASHXS], [[], [INPUT_HASHX]]]
    assert bp.undo_infos[1] == [b'', coin]
    db.read_undo_info.return_value = b''.join(bp.undo_infos[1])
    bp.backup_txs(txs, is_unspendable_legacy)
    assert bp.utxo_cache == {previous: coin}
    assert bp.tx_count == 1

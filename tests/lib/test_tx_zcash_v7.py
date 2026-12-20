"""NU8 block boundaries, ZIP 248 txids, legacy projection and malformed encodings."""

import json
from pathlib import Path

import pytest

from electrumx.lib.coins import Zcash, ZcashTestnet
from electrumx.lib.tx import DeserializerZcash, TxInput, TxOutput, ZcashDeserializeError
from electrumx.lib.util import pack_le_int64, pack_le_uint32, pack_varbytes
from tests.zcash_v7 import (
    HEADER, LEGACY_AUTH, LEGACY_IN, LEGACY_OUT, LOCKTIME, MIXED_EFFECTS,
    PQ_AUTH, PQ_IN, PQ_OUT, mixed, wire,
)


def test_nu8_activation():
    # The common block fixture tests also verify each txid, Merkle root and final cursor.
    blocks = Path(__file__).parents[1] / 'blocks'

    def read(coin, height):
        fixture = json.loads((blocks / f'zcash_{coin.NET}_{height}.json').read_text())
        return coin.block(bytes.fromhex(fixture['block']), height)

    before = read(ZcashTestnet, 4_725_999)
    after = read(ZcashTestnet, 4_726_000)
    assert ZcashTestnet.header_prevhash_rev(after.header) == ZcashTestnet.header_hash_rev(before.header)
    assert before.transactions[0].version == 6
    assert before.transactions[0].inputs[0].is_generation()
    coinbase, = after.transactions
    assert coinbase.version == 7 and coinbase.expiry_height == 4_726_000
    assert coinbase.inputs == [] and len(coinbase.outputs) == 2
    assert coinbase.locktime == 0 and coinbase.explicit_fee is None
    txs = read(Zcash, 3_685_000).transactions
    assert [tx.version for tx in txs] == [7, 5, 7, 7, 7, 6]
    assert all(tx.consensus_branch_id == 0x42e13092 for tx in txs)
    assert [tx.explicit_fee for tx in txs] == [None, None, 4000, 4000, 4000, None]
    assert all(tx.inputs == tx.outputs == [] for tx in txs[2:5])  # PQ + Ironwood


# Raw digests from zcash-test-vectors dcd4c78e63ca0973f4028b5e38b11ddb82513876,
# zip_0248_pq.py. These are codec fixtures, including synthetic signatures.
@pytest.mark.parametrize('raw,digest,fee,n_in,n_out', [
    (wire([(0, 500), (5, -500)],
          [(0, b'\x01' + LEGACY_IN + b'\x02' + LEGACY_OUT + b'\x00\x00' + LOCKTIME)],
          [(0, LEGACY_AUTH)]),
     'ae82679326a1ce37612a76e988b844714605c02204bc70bdbdd645725bfb71f9', 500, 1, 2),
    (mixed(), 'bf2c40320aa50fbe578818378378c6a59cdc23f5051b77bb119f3d5b08b7227c', 1000, 1, 2),
    (wire([(0, 500), (5, -500)], [(0, b'\x00\x00\x02' + PQ_IN + b'\x02' + PQ_OUT + LOCKTIME)],
          [(0, PQ_AUTH)]),
     'd765acc70476c25586e2abb1a03674ad656112465515558bb320f6df3996093d', 500, 0, 0),
    (wire([(0, 100), (5, -100)],
          [(0, b'\x01' + LEGACY_IN + b'\x00\x00\x02' +
            pack_le_int64(400) + b'\x00\x01' + b'\x55' * 32 +
            pack_le_int64(500) + b'\x00\x01' + b'\x66' * 32 + LOCKTIME)],
          [(0, LEGACY_AUTH)]),
     '4feb6f42b6ce2018e3eea83103bdd1116a5e09f443074cee1f8d21292fc1449e', 100, 1, 0),
    (wire([(0, -137500000), (1, 137500000)],
          [(0, b'\x00\x00\x00\x01' + pack_le_int64(137500000) + b'\x00\x01' + b'\x77' * 32),
           (1, bytes.fromhex('c1c62d00902f5009000000000100301a1e01000000000000'))],
          header=HEADER[:12] + pack_le_uint32(3_000_001)),
     'c59326e8091f823136ca0e2032f0813a5cd8a492da134835c1e646b175476602', None, 0, 0),
], ids=['legacy', 'mixed', 'pq_only', 'pq_outputs', 'coinbase'])
def test_zip248_transparent(raw, digest, fee, n_in, n_out):
    reader = DeserializerZcash(b'prefix' + raw + b'next', start=6)
    tx, size = reader.read_tx_and_vsize()
    assert size == len(raw) and reader.cursor == 6 + len(raw)
    assert tx.txid_rev == tx.wtxid_rev == bytes.fromhex(digest)
    assert tx.version == 7 and tx.version_group_id == 0x8787a320
    assert tx.consensus_branch_id == 0x42e13092
    assert tx.explicit_fee == fee
    assert tx.locktime == (2_999_990 if fee is not None else 0)
    assert tx.inputs == [TxInput(prev_txid_rev=b'\x01' * 32, prev_idx=0, script=b'\x51',
                                 sequence=0xffffffff)][:n_in]
    assert tx.outputs == [TxOutput(value=300, pk_script=b'\x52'),
                          TxOutput(value=200, pk_script=b'\x53')][:n_out]


# zcash_primitives 0.32.0, transaction/bytes/tests.rs and tests/data/zip_0248.
@pytest.mark.parametrize('kind,digest', [
    (2, '6b7f653b75ea0d30b80bd7d69a1d8b9c45b1f53edb12cfabb7f5fbaa98cf1686'),
    (3, 'fd3ebd36decb737a45afa4c221234618d796a277982c83df5fcd051fafd54593'),
    (4, '2517e8ad866a116c99d15ae171babfb1ecb846cad266437709ad9df380c2b4e2'),
])
def test_zip248_shielded(kind, digest):
    spend = b'\x11' * 32 + b'\x22' * 32 + b'\x44' * 32
    ciphertext = b'\x88' * 580 + b'\x99' * 80
    anchor = b'\x33' * 32
    signature = b'\x01\x00' + b'\xbb' * 64
    binding = b'\x01\x00' + b'\xcc' * 64
    if kind == 2:
        output = b'\x55' * 32 + b'\x66' * 32 + b'\x77' * 32 + ciphertext
        effects = b'\x01' + spend + b'\x01' + output
        auth = anchor + b'\xaa' * 192 + signature + b'\xcc' * 192 + binding
    else:
        effects = b'\x01' + spend + b'\x55' * 32 + b'\x66' * 32 + ciphertext + b'\x03'
        auth = anchor + pack_varbytes(b'\xaa' * 4992) + signature + binding
    raw = wire([(kind, -1)], [(kind, effects)], [(kind, auth)])
    tx = DeserializerZcash(raw).read_tx()
    assert tx.txid_rev.hex() == digest
    assert tx.inputs == tx.outputs == [] and tx.explicit_fee == 0
    changed = wire([(kind, -1)], [(kind, effects)], [(kind, bytes(32) + auth[32:])])
    assert DeserializerZcash(changed).read_tx() == tx
    for bad_auth in [auth[:-1], auth + b'\x00', auth[:32] + auth[33:]]:
        with pytest.raises(ZcashDeserializeError):
            DeserializerZcash(wire([(kind, -1)], [(kind, effects)], [(kind, bad_auth)])).read_tx()


def test_v7_pq_auth_and_zip233():
    raw = mixed()
    # PQ scriptSig is authorizing data, even when it contains a full-sized signature.
    auth = LEGACY_AUTH + b'\x01\x00' + pack_varbytes(bytes(7858)) + PQ_AUTH[-5:]
    changed = wire([(0, 1000), (5, -1000)], [(0, MIXED_EFFECTS)], [(0, auth)])
    tx, size = DeserializerZcash(changed).read_tx_and_vsize()
    assert size == len(changed)
    assert tx == DeserializerZcash(raw).read_tx()
    for field in [PQ_IN, PQ_OUT]:
        mutated = raw.replace(field, field[:-1] + bytes([field[-1] ^ 1]))
        assert DeserializerZcash(mutated).read_tx().txid_rev != tx.txid_rev
    with_zip233 = wire([(0, 1250), (5, -1000), (6, -250)], [(0, MIXED_EFFECTS)], [(0, auth)])
    other = DeserializerZcash(with_zip233).read_tx()
    assert other.txid_rev != tx.txid_rev
    assert other.explicit_fee == tx.explicit_fee == 1000


def test_v7_pq_to_legacy_payment():
    effects = b'\x00\x02' + LEGACY_OUT + b'\x02' + PQ_IN + b'\x00' + LOCKTIME
    raw = wire([(0, 100), (5, -100)], [(0, effects)], [(0, PQ_AUTH)])
    tx = DeserializerZcash(raw).read_tx()
    assert tx.inputs == []
    assert tx.outputs == [TxOutput(value=300, pk_script=b'\x52'),
                          TxOutput(value=200, pk_script=b'\x53')]
    assert tx.explicit_fee == 100 and tx.locktime == 2_999_990


def test_v7_coinbase_signals():
    # ZIP 248 coinbase-signals.txid includes the conditional poll digest.
    effects = (pack_le_uint32(123_456) + pack_le_int64(312_500_000) +
               b'\x01\x00' + pack_le_int64(31_250_000) + pack_varbytes(b'miner') +
               bytes.fromhex('0202200990') + b'\x7e' * 16)
    tx = DeserializerZcash(wire([(1, 281_250_000)], [(1, effects)])).read_tx()
    assert tx.txid_rev.hex() == '7cda79b51ecf513016ca1680dada98afbe7fb151a65fd04a55d81260fa7734a9'
    assert tx.explicit_fee is None
    with pytest.raises(ZcashDeserializeError, match='truncated'):
        DeserializerZcash(wire(effects=[(1, effects[:-1])])).read_tx()


def test_v7_rejects_all_truncations():
    raw = mixed()
    for end in range(len(raw)):
        with pytest.raises(ZcashDeserializeError):
            DeserializerZcash(raw[:end]).read_tx()


@pytest.mark.parametrize('raw', [
    wire(header=HEADER[:8] + bytes(4) + HEADER[12:]),
    HEADER + b'\xfd\x00\x00\x00\x00',  # noncanonical CompactSize
    wire([(5, 0)]), wire([(5, 1)]), wire([(5, -1), (5, -1)]), wire([(6, -2), (5, -1)]),
    wire([(6, 1)]), wire([(5, -1), (0, 1)]),
    wire([(2, 1)]), wire(effects=[(5, b'')]), wire(auth=[(0, b'')]),
    HEADER + bytes.fromhex('000100010000'),  # unknown transparent variant
    HEADER + bytes.fromhex('00010000fe81841e00'),  # MAX_BLOCK_BYTES + 1
    wire(effects=[(1, bytes(15)), (1, bytes(15))]),
    wire(effects=[(0, MIXED_EFFECTS), (1, bytes(15))], auth=[(0, LEGACY_AUTH + PQ_AUTH)]),
    wire(effects=[(0, b'\x00\x00\x00\x01' + bytes(42))]),  # undefined PQ scheme
    wire(effects=[(0, bytes(4))]),
    wire(effects=[(0, MIXED_EFFECTS)]),
    wire(effects=[(0, MIXED_EFFECTS + b'!')], auth=[(0, LEGACY_AUTH + PQ_AUTH)]),
    wire(effects=[(0, MIXED_EFFECTS[:-1])], auth=[(0, LEGACY_AUTH + PQ_AUTH)]),
    wire(effects=[(0, MIXED_EFFECTS)], auth=[(0, LEGACY_AUTH)]),
    wire(effects=[(0, MIXED_EFFECTS)], auth=[(0, b'\x00' + LEGACY_AUTH + PQ_AUTH)]),
    wire(effects=[(0, MIXED_EFFECTS)], auth=[(0, LEGACY_AUTH + PQ_AUTH + b'!')]),
    wire(effects=[(0, b'\x00\x02' + LEGACY_OUT + bytes(2))], auth=[(0, b'')]),
    wire(effects=[(1, bytes(15))], auth=[(1, b'')]),
    wire(effects=[(2, bytes(2))], auth=[(2, b'')]),
    wire(effects=[(3, b'\x00')], auth=[(3, b'')]),
], ids=lambda raw: f'{len(raw)}-bytes')
def test_v7_invalid_wire(raw):
    with pytest.raises(ZcashDeserializeError):
        DeserializerZcash(raw).read_tx()

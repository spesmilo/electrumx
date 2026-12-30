# Copyright (c) 2026 The ElectrumX authors
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

import struct
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from electrumx.lib.coins import Coin, CoinError, Verge, VergeTestnet, VergeRegtest
from electrumx.lib.hash import Base58, double_sha256, HASHX_LEN, sha256
from electrumx.lib.script import is_unspendable_legacy
from electrumx.lib.tx_verge import DeserializerVerge
from electrumx.lib.util import pack_varbytes, pack_varint
from electrumx.server.block_processor import BlockProcessor
from electrumx.server.db import UTXO
from electrumx.server.db_util import pack_txoutidx
from electrumx.server.mempool import MemPool, MemPoolAPI
from electrumx.server.session import scripthash_to_hashX, spk_to_scripthash


POS_VERSION = Verge.POS_VERSION_BIT | 2
POS_TX_VERSION = DeserializerVerge.POS_REPLAY_PROTECTED_VERSION
POS_REPLAY_MARKER = DeserializerVerge.POS_REPLAY_MARKER
NETWORKS = (Verge, VergeTestnet, VergeRegtest)
KEY_ID = bytes.fromhex('11' * 32)
LEGACY_SCRIPT = b'\x76\xa9\x14' + bytes.fromhex('22' * 20) + b'\x88\xac'
PQ_SCRIPT = b'\x53\x20' + KEY_ID + b'\xb3'
MULTISIG_SCRIPT = b'\x54\x20' + KEY_ID + b'\xb3'

# Generated independently with Verge Core's src/bech32.cpp, not this decoder.
PQ_VECTORS = (
    (Verge, False, 'vergeqx1zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zygsm2pymu'),
    (Verge, True, 'vergeqx1qyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3z2ccgnh'),
    (VergeTestnet, False, 'vergeqxtest1zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zygs5a4haw'),
    (VergeTestnet, True, 'vergeqxtest1qyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zzpcj70'),
    (VergeRegtest, False, 'vergeqxreg1zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zygss3ex58'),
    (VergeRegtest, True, 'vergeqxreg1qyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zp8tac4'),
    (Verge, False, 'xvgpq1zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zygsuvncfe'),
    (Verge, True, 'xvgpq1qyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zdnn2hj'),
    (VergeTestnet, False, 'xvgtpq1zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zygs394vuk'),
    (VergeTestnet, True, 'xvgtpq1qyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zga4q58'),
    (VergeRegtest, False, 'xvgrpq1zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zygshuj2np'),
    (VergeRegtest, True, 'xvgrpq1qyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zd4s2ls'),
)


def make_pos_header():
    return b''.join((
        struct.pack('<I', POS_VERSION),
        bytes.fromhex('11' * 32),
        bytes.fromhex('22' * 32),
        struct.pack('<III', 1_800_000_000, 0, 0),
        bytes.fromhex('33' * 32),
    ))


def make_pow_header(version=4):
    return (struct.pack('<I', version) + bytes.fromhex('11' * 32)
            + bytes.fromhex('22' * 32)
            + struct.pack('<III', 1_800_000_000, 0x1e0fffff, 1))


def make_pos_transaction(marker=POS_REPLAY_MARKER):
    return make_transaction(marker=marker)


def make_transaction(*, version=POS_TX_VERSION, marker=POS_REPLAY_MARKER,
                     inputs=None, outputs=None, locktime=0):
    if inputs is None:
        inputs = [(bytes(32), 0xffffffff, b'', 0xffffffff)]
    if outputs is None:
        outputs = [(1_000_000, b'\x51')]
    return b''.join((
        struct.pack('<iI', version, 1_800_000_000),
        struct.pack('<I', marker) if version == POS_TX_VERSION else b'',
        pack_varint(len(inputs)),
        b''.join(txid + struct.pack('<I', index) + pack_varbytes(script)
                 + struct.pack('<I', sequence)
                 for txid, index, script, sequence in inputs),
        pack_varint(len(outputs)),
        b''.join(struct.pack('<q', value) + pack_varbytes(script)
                 for value, script in outputs),
        struct.pack('<I', locktime),
    ))


def test_pos_header_and_transaction_are_parsed():
    header = make_pos_header()
    raw_tx = make_pos_transaction()
    block = Verge.block(header + b'\x01' + raw_tx, 1)

    assert len(block.header) == Verge.POS_HEADER_SIZE
    assert Verge.header_hash_rev(block.header) == double_sha256(header)
    assert len(block.transactions) == 1
    assert block.transactions[0].version == POS_TX_VERSION
    assert block.transactions[0].time == 1_800_000_000
    assert block.transactions[0].txid_rev == double_sha256(raw_tx)


def test_pow_header_remains_80_bytes():
    header = struct.pack('<I', 4) + bytes(76)
    assert Verge.block_header(header + b'\x00', 1) == header


@pytest.mark.parametrize('coin', NETWORKS)
@pytest.mark.parametrize('algo_flag', (1, 2, 3, 4, 10))
@pytest.mark.parametrize('marker', (0, Verge.POS_VERSION_BIT))
def test_all_pow_algorithms_preserve_legacy_marker_bit(coin, algo_flag, marker):
    import scrypt
    header = make_pow_header(4 | (algo_flag << 11) | marker)
    raw_tx = make_transaction(version=4, outputs=[(1_000_000, PQ_SCRIPT)])
    height = (coin.POS_ACTIVATION_HEIGHT or 721) - 1
    block = coin.block(header + b'\x01' + raw_tx + b'\0', height)
    assert block.header == header
    assert coin.header_hash_rev(header) == scrypt.hash(header, header, 1024, 1, 1, 32)
    assert block.transactions[0].serialize() == raw_tx
    assert block.transactions[0].outputs[0].pk_script == PQ_SCRIPT


@pytest.mark.parametrize('coin', NETWORKS)
def test_pos_header_discriminator_does_not_use_height_or_nonce(coin):
    header = make_pos_header()
    assert coin.block_header(header, 0) == header
    assert coin.header_hash_rev(header) == double_sha256(header)
    nonzero_nonce = header[:76] + struct.pack('<I', 1) + header[80:]
    # Core, not this indexer, rejects a PoS header's invalid nonce.
    assert coin.block_header(nonzero_nonce, 0) == nonzero_nonce
    assert coin.header_hash_rev(nonzero_nonce) == double_sha256(nonzero_nonce)
    pow_header = make_pow_header(4 | coin.POS_VERSION_BIT)
    assert coin.block_header(pow_header + bytes(32), 20_000_000) == pow_header
    with pytest.raises(CoinError, match='PoW header length'):
        coin.header_hash_rev(pow_header + bytes(32))


def test_invalid_pos_replay_marker_is_rejected():
    with pytest.raises(ValueError, match='replay marker'):
        DeserializerVerge(make_pos_transaction(marker=0)).read_tx()


@pytest.mark.parametrize('coin,policy,address', PQ_VECTORS)
def test_pq_core_address_vectors_and_mobile_scripthashes(coin, policy, address):
    script = MULTISIG_SCRIPT if policy else PQ_SCRIPT
    assert coin.pay_to_address_script(address) == script
    assert coin.pay_to_address_script(address.upper()) == script
    assert coin.address_to_hashX(address) == sha256(script)[:HASHX_LEN]
    assert scripthash_to_hashX(spk_to_scripthash(script.hex())) == coin.address_to_hashX(address)
    for other in NETWORKS:
        if other is not coin:
            with pytest.raises(CoinError):
                other.pay_to_address_script(address)


@pytest.mark.parametrize('coin', NETWORKS)
@pytest.mark.parametrize('p2sh', (False, True))
def test_legacy_address_support_is_preserved(coin, p2sh):
    identifier = bytes.fromhex('33' * 20)
    prefix = coin.P2SH_VERBYTES[0] if p2sh else coin.P2PKH_VERBYTE
    address = Base58.encode_check(prefix + identifier)
    expected = (b'\xa9\x14' + identifier + b'\x87' if p2sh else
                b'\x76\xa9\x14' + identifier + b'\x88\xac')
    assert coin.pay_to_address_script(address) == expected
    assert scripthash_to_hashX(spk_to_scripthash(expected.hex())) == coin.address_to_hashX(address)
    for other in NETWORKS:
        if other is not coin:
            with pytest.raises(CoinError):
                other.pay_to_address_script(address)


def test_network_constants_match_core():
    assert Verge.P2PKH_VERBYTE == b'\x1e'
    assert Verge.P2SH_VERBYTES == (b'\x21',)
    assert VergeTestnet.P2PKH_VERBYTE == b'\x73'
    assert VergeTestnet.P2SH_VERBYTES == (b'\xc6',)
    assert VergeRegtest.P2PKH_VERBYTE == b'\x6f'
    assert VergeRegtest.P2SH_VERBYTES == (b'\xc4',)
    assert [coin.RPC_PORT for coin in NETWORKS] == [20102, 20104, 18334]
    assert Verge.POS_ACTIVATION_HEIGHT == 9_780_000
    assert VergeTestnet.POS_ACTIVATION_HEIGHT == 5000
    for coin in NETWORKS:
        assert Coin.lookup_coin_class('Verge', coin.NET) is coin
        assert coin.decimal_value(1_000_000) == Decimal('1')
        assert coin.decimal_value(1) == Decimal('0.000001')
    assert Coin.VALUE_PER_COIN == 100_000_000
    assert Coin.DEFAULT_MAX_SEND == 8_100_000
    assert 'testnet.electrum-verge.cloud s51002 t51001' in VergeTestnet.PEERS
    assert not VergeRegtest.PEERS


@pytest.mark.parametrize('coin,timestamp,nonce,merkle', (
    (Verge, 1412878964, 1473191, '1c83275d9151711eec3aec37d829837cc3c2730b2bdfd00ec5e8e5dce675fd00'),
    (VergeTestnet, 1792251000, 4607376, '2ebf7632df1eac8f32e205e6628a0508181f191c0a1ec0c57277c7bfee9e9765'),
    (VergeRegtest, 1462058066, 2, '768cc22f70bbcc4de26f83aca1b4ea2a7e25f0d100497ba47c7ff2d9b696414c'),
))
def test_network_genesis_headers_match_core(coin, timestamp, nonce, merkle):
    header = (struct.pack('<I', 1) + bytes(32) + bytes.fromhex(merkle)[::-1]
              + struct.pack('<III', timestamp, 0x1e0fffff, nonce))
    assert coin.header_hash_rev(header)[::-1].hex() == coin.GENESIS_HASH
    assert coin.genesis_block(header + b'\x01' + make_transaction(version=1)) == header + b'\0'


@pytest.mark.parametrize('coin', NETWORKS)
def test_block_response_and_fetch_limits(coin):
    assert coin.DEFAULT_MAX_SEND >= 2 * 8_000_000 + 1000
    assert coin.DEFAULT_MAX_RECV >= 2 * 100_000 + 1000
    assert coin.max_fetch_blocks(coin.POS_ACTIVATION_HEIGHT) == 8
    assert coin.max_fetch_blocks(coin.POS_ACTIVATION_HEIGHT + 1) == 8
    if coin.POS_ACTIVATION_HEIGHT:
        assert coin.max_fetch_blocks(coin.POS_ACTIVATION_HEIGHT - 1) == 1
        assert coin.max_fetch_blocks(coin.POS_ACTIVATION_HEIGHT - 100) == 100


def encode_pq_words(prefix, words, checksum_constant=0x2bc830a3):
    '''Create malformed-payload fixtures with otherwise valid checksums.'''
    charset = 'qpzry9x8gf2tvdw0s3jn54khce6mua7l'
    expanded = [ord(c) >> 5 for c in prefix] + [0] + [ord(c) & 31 for c in prefix]
    checksum = 1
    for word in expanded + words + [0] * 6:
        top = checksum >> 25
        checksum = ((checksum & 0x1ffffff) << 5) ^ word
        for bit, generator in enumerate((0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3)):
            if top & (1 << bit):
                checksum ^= generator
    checksum ^= checksum_constant
    suffix = [(checksum >> (5 * shift)) & 31 for shift in range(5, -1, -1)]
    return prefix + '1' + ''.join(charset[word] for word in words + suffix)


def payload_words(payload):
    bits = ''.join(f'{byte:08b}' for byte in payload)
    bits += '0' * (-len(bits) % 5)
    return [int(bits[offset:offset + 5], 2) for offset in range(0, len(bits), 5)]


@pytest.mark.parametrize('coin', NETWORKS)
@pytest.mark.parametrize('payload', (bytes(32), b'\x01' + bytes(32), b'\x11' * 31,
                                     b'\x11' * 34, b'\x00' + KEY_ID, b'\x02' + KEY_ID))
def test_invalid_pq_payloads(coin, payload):
    address = encode_pq_words(coin.PQ_HRPS[0], payload_words(payload))
    with pytest.raises(CoinError):
        coin.pay_to_address_script(address)


@pytest.mark.parametrize('coin', NETWORKS)
def test_pq_checksum_case_padding_and_length(coin):
    prefix = coin.PQ_HRPS[0]
    words = payload_words(KEY_ID)
    address = encode_pq_words(prefix, words)
    assert coin.pay_to_address_script(address) == PQ_SCRIPT
    invalid = (
        address[0].upper() + address[1:],
        address[:-1] + ('q' if address[-1] != 'q' else 'p'),
        address[:-1] + 'i',
        encode_pq_words(prefix, words, checksum_constant=1),
        encode_pq_words(prefix, words[:-1] + [words[-1] | 1]),
        encode_pq_words(prefix, words + [0]),
        encode_pq_words(prefix, payload_words(bytes(64))),
        prefix + '1qqqqq',
    )
    for malformed in invalid:
        with pytest.raises(CoinError):
            coin.pay_to_address_script(malformed)


def staking_scripts():
    legacy_payload = b'VPB\x01' + KEY_ID + b'\x02' + KEY_ID + bytes.fromhex('44' * 20)
    hybrid_payload = b'VPB\x02' + KEY_ID * 3
    legacy_bond = b'\x4c\x59' + legacy_payload + b'\x75' + LEGACY_SCRIPT
    hybrid_bond = b'\x4c\x64' + hybrid_payload + b'\x75' + PQ_SCRIPT
    legacy_unbond = b'\x08VPU\x01' + struct.pack('<I', 30_000) + b'\x75' + LEGACY_SCRIPT
    hybrid_unbond = b'\x08VPU\x02' + struct.pack('<I', 30_000) + b'\x75' + PQ_SCRIPT
    assert len(legacy_bond) == 117 and len(hybrid_bond) == 138
    assert len(legacy_unbond) == 35 and len(hybrid_unbond) == 45
    return (LEGACY_SCRIPT, PQ_SCRIPT, MULTISIG_SCRIPT,
            legacy_bond, hybrid_bond, legacy_unbond, hybrid_unbond)


@pytest.mark.parametrize('version', (1, 2, 4, POS_TX_VERSION))
def test_legacy_and_pq_transaction_roundtrip(version):
    outputs = [(1_000_000 + index, script) for index, script in enumerate(staking_scripts())]
    raw = make_transaction(version=version, outputs=outputs)
    tx, size = DeserializerVerge(raw).read_tx_and_vsize()
    assert tx.serialize() == raw
    assert size == len(raw)
    assert tx.txid_rev == tx.wtxid_rev == double_sha256(raw)
    assert [(output.value, output.pk_script) for output in tx.outputs] == outputs
    assert len({Verge.hashX_from_script(script) for script in staking_scripts()}) == len(outputs)


@pytest.mark.parametrize('version', (1, POS_TX_VERSION))
@pytest.mark.parametrize('proof_size', (3757, 7529, 11301, 18955, 20000))
def test_large_pq_scripts_are_not_treated_as_witness(version, proof_size):
    # Encoding fixtures: Core enforces the height-dependent spend limits.
    script_sig = b'\x11' * proof_size
    raw = make_transaction(version=version,
                           inputs=[(KEY_ID, 3, script_sig, 0xfffffffe)],
                           outputs=[(1_000_000, PQ_SCRIPT)])
    tx, size = DeserializerVerge(raw).read_tx_and_vsize()
    assert tx.inputs[0].script == script_sig
    assert tx.serialize() == raw
    assert size == len(raw)


@pytest.mark.parametrize('cut', (0, 1, 3, 4, 7, 8, 11, 12, 13, 44, 45, 47, 59, 61, 65))
def test_truncated_transactions_are_rejected(cut):
    raw = make_pos_transaction()
    assert cut < len(raw)
    with pytest.raises(ValueError, match='truncated'):
        DeserializerVerge(raw[:cut]).read_tx()


@pytest.mark.parametrize('encoded', (b'\xfd\x01\x00', b'\xfe\x01\x00\x00\x00',
                                     b'\xff\x01\x00\x00\x00\x00\x00\x00\x00'))
def test_noncanonical_compact_sizes_are_rejected(encoded):
    raw = make_pos_transaction()
    with pytest.raises(ValueError, match='non-canonical'):
        DeserializerVerge(raw[:12] + encoded + raw[13:]).read_tx()


@pytest.mark.parametrize('version', (4, POS_VERSION))
@pytest.mark.parametrize('cut', (0, 3, 4, 71, 72, 75, 76, 79))
def test_truncated_headers_are_rejected(version, cut):
    header = struct.pack('<I', version) + bytes(108)
    with pytest.raises(CoinError, match='truncated'):
        Verge.block_header(header[:cut], 1)
    with pytest.raises(CoinError, match='truncated'):
        Verge.header_hash_rev(header[:cut])


@pytest.mark.parametrize('cut', (80, 111))
def test_truncated_pos_commitment_is_rejected(cut):
    with pytest.raises(CoinError, match='truncated'):
        Verge.block_header(make_pos_header()[:cut], Verge.POS_ACTIVATION_HEIGHT)


def test_header_hashing_and_mixed_pow_pos_chain():
    import scrypt
    for version in (1, 4, 2052, 4100, 6148, 8196, 20484):
        header = struct.pack('<I', version) + bytes(76)
        assert Verge.header_hash_rev(header) == scrypt.hash(header, header, 1024, 1, 1, 32)
    pow_header = struct.pack('<I', 4) + bytes(76)
    parent = Verge.header_hash_rev(pow_header)
    pos_header = make_pos_header()
    pos_header = pos_header[:4] + parent + pos_header[36:]
    assert Verge.header_prevhash_rev(pos_header) == parent
    assert Verge.header_hash_rev(pos_header) == double_sha256(pos_header)
    for malformed in (pow_header + b'\0', pos_header[:-1], pos_header + b'\0'):
        with pytest.raises(CoinError):
            Verge.header_hash_rev(malformed)


@pytest.mark.asyncio
@pytest.mark.parametrize('coin', NETWORKS)
@pytest.mark.parametrize('protocol', ((1, 4), (1, 6), (1, 7)))
@pytest.mark.parametrize('delta,available,requested', (
    (-3, 3, 3), (-1, 3, 3), (0, 3, 3), (2, 3, 3),
    (0, 1, 3), (0, 0, 3), (0, 0, 0), (0, 3, 3000),
))
@pytest.mark.parametrize('with_checkpoint', (False, True))
async def test_mobile_header_batches_across_transition(coin, protocol, delta,
                                                      available, requested,
                                                      with_checkpoint):
    activation = coin.POS_ACTIVATION_HEIGHT or 721
    start = activation + delta
    headers = []
    for height in range(start, start + available):
        header = (make_pow_header(4 | coin.POS_VERSION_BIT) if height < activation
                  else make_pos_header())
        headers.append(header)

    def header_offset(height):
        return min(height, activation) * 80 + max(0, height - activation) * 112

    session = object.__new__(coin.SESSIONCLS)
    session.protocol_tuple = protocol
    session.db = SimpleNamespace(
        read_headers=AsyncMock(return_value=(b''.join(headers), available)),
        header_offset=header_offset,
    )
    session.bump_cost = Mock()
    proof = {'root': '44' * 32, 'branch': ['55' * 32]}
    session._merkle_proof = AsyncMock(return_value=proof)
    cp_height = start + max(available, requested) if with_checkpoint else 0
    session.set_request_handlers(protocol)
    result = await session.request_handlers['blockchain.block.headers'](start, requested, cp_height)
    assert result['count'] == available
    assert result['max'] == session.MAX_CHUNK_SIZE
    if protocol >= (1, 6):
        assert result['headers'] == [header.hex() for header in headers]
        assert 'hex' not in result
    else:
        assert result['hex'] == b''.join(headers).hex()
        assert 'headers' not in result
        remaining = bytes.fromhex(result['hex'])
        for height, expected in enumerate(headers, start):
            parsed = coin.block_header(remaining, height)
            assert parsed == expected
            remaining = remaining[len(parsed):]
        assert not remaining
    session.db.read_headers.assert_awaited_once_with(start, min(requested, session.MAX_CHUNK_SIZE))
    if with_checkpoint and available:
        session._merkle_proof.assert_awaited_once_with(cp_height, start + available - 1)
        assert result['root'] == proof['root'] and result['branch'] == proof['branch']
    else:
        session._merkle_proof.assert_not_awaited()
        assert 'root' not in result and 'branch' not in result


@pytest.mark.parametrize('coin', NETWORKS)
@pytest.mark.parametrize('marker', (0, Verge.POS_VERSION_BIT))
def test_pow_to_pqpos_pq_payment_indexing_and_reorg(coin, marker):
    # Core validates authorization; this checks indexing of daemon block encodings.
    activation = coin.POS_ACTIVATION_HEIGHT or 721
    pq_address = next(address for network, policy, address in PQ_VECTORS
                      if network is coin and not policy)
    policy_address = next(address for network, policy, address in PQ_VECTORS
                          if network is coin and policy)
    legacy_address = Base58.encode_check(coin.P2PKH_VERBYTE + bytes.fromhex('22' * 20))
    scripts = [coin.pay_to_address_script(address)
               for address in (legacy_address, pq_address, policy_address)]
    funding_raw = make_transaction(version=4, outputs=[(10_000_000, script) for script in scripts])
    pow_header = make_pow_header(4 | marker)
    pow_block = coin.block(pow_header + b'\x01' + funding_raw + b'\0', activation - 1)
    funding = pow_block.transactions[0]
    spending_raw = make_transaction(
        inputs=[(funding.txid_rev, index, b'\x11' * 3757, 0xfffffffe)
                for index in range(len(scripts))],
        outputs=[(29_900_000, PQ_SCRIPT)],
    )
    pos_header = make_pos_header()
    pos_header = pos_header[:4] + coin.header_hash_rev(pow_header) + pos_header[36:]
    pos_block = coin.block(pos_header + b'\x01' + spending_raw + b'\0', activation)
    assert len(pow_block.header) == 80 and len(pos_block.header) == 112
    assert coin.header_prevhash_rev(pos_block.header) == coin.header_hash_rev(pow_block.header)
    assert funding.serialize() == funding_raw
    assert pos_block.transactions[0].serialize() == spending_raw
    processor = object.__new__(BlockProcessor)
    processor.coin = coin
    processor._gil_enabled = True
    processor.db = SimpleNamespace(
        tx_counts={activation - 2: 0, activation - 1: 1, activation: 2},
        history=Mock(), read_undo_info=Mock(),
    )
    processor.utxo_cache = {}
    processor.touched_hashxs = set()
    processor.touched_outpoints = set()
    processor.undo_infos = {}
    processor.tx_count = 2
    processor.height = activation
    with ThreadPoolExecutor(max_workers=2) as processor.pool_executor2:
        processor.advance_txs_process_outputs(pow_block.transactions, height=activation - 1)
        processor.advance_txs_process_inputs(pow_block.transactions, height=activation - 1, add_undo_info=True)
        before = dict(processor.utxo_cache)
        assert len(before) == len(scripts)
        for index, address in enumerate((legacy_address, pq_address, policy_address)):
            entry = before[funding.txid_rev + pack_txoutidx(index)]
            assert entry[:HASHX_LEN] == coin.address_to_hashX(address)
        processor.advance_txs_process_outputs(pos_block.transactions, height=activation)
        processor.advance_txs_process_inputs(pos_block.transactions, height=activation, add_undo_info=True)
        assert len(processor.utxo_cache) == 1
        processor.db.read_undo_info.return_value = b''.join(processor.undo_infos[activation])
        processor.backup_txs(pos_block.transactions, is_unspendable_legacy)
    assert processor.utxo_cache == before
    assert processor.tx_count == 1


@pytest.mark.parametrize('votes,evidence', ((0, 0), (192, 0), (192, 16)))
def test_full_hybrid_block_attachments_are_not_transactions(votes, evidence):
    # Layout fixtures only: Core remains responsible for cryptographic validity.
    proof = b'\x02' + bytes(294)
    authorization = b'\x02' + bytes(4004)
    vote = b'\x02' + bytes(3960)
    block_evidence = b'\x02' + authorization * 2
    extension = (b'\x02' + proof + authorization + pack_varint(votes) + vote * votes
                 + pack_varint(evidence) + block_evidence * evidence + b'\0')
    transactions = [make_transaction(outputs=[(1_000_000, PQ_SCRIPT)], locktime=index)
                    for index in range(3)]
    raw = make_pos_header() + b'\x03' + b''.join(transactions) + b'\0' + extension
    block = Verge.block(raw, Verge.POS_ACTIVATION_HEIGHT)
    assert block.raw == raw
    assert len(block.transactions) == 3
    assert [tx.serialize() for tx in block.transactions] == transactions
    assert block.header == make_pos_header()


def test_bond_and_unbond_indexing_and_reorg_preserve_exact_scripts():
    scripts = staking_scripts()
    funding = DeserializerVerge(make_transaction(outputs=[(10_000_000, script) for script in scripts])).read_tx()
    spending = DeserializerVerge(make_transaction(
        inputs=[(funding.txid_rev, index, b'\x51', 0xffffffff) for index in range(len(scripts))],
        outputs=[(69_900_000, PQ_SCRIPT)],
    )).read_tx()
    processor = object.__new__(BlockProcessor)
    processor.coin = Verge
    processor._gil_enabled = True
    processor.db = SimpleNamespace(tx_counts=[1, 2], history=Mock(), read_undo_info=Mock())
    processor.utxo_cache = {}
    processor.touched_hashxs = set()
    processor.touched_outpoints = set()
    processor.undo_infos = {}
    processor.tx_count = 2
    processor.height = 1
    with ThreadPoolExecutor(max_workers=2) as processor.pool_executor2:
        processor.advance_txs_process_outputs([funding], height=0)
        processor.advance_txs_process_inputs([funding], height=0, add_undo_info=True)
        before = dict(processor.utxo_cache)
        for index, script in enumerate(scripts):
            entry = before[funding.txid_rev + pack_txoutidx(index)]
            assert entry[:HASHX_LEN] == sha256(script)[:HASHX_LEN]
        processor.advance_txs_process_outputs([spending], height=1)
        processor.advance_txs_process_inputs([spending], height=1, add_undo_info=True)
        assert len(processor.utxo_cache) == 1
        processor.db.read_undo_info.return_value = b''.join(processor.undo_infos[1])
        processor.backup_txs([spending], is_unspendable_legacy)
    assert processor.utxo_cache == before
    assert processor.tx_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('version', (1, POS_TX_VERSION))
@pytest.mark.parametrize('source_script', (LEGACY_SCRIPT, PQ_SCRIPT))
@pytest.mark.parametrize('target_script', (LEGACY_SCRIPT, PQ_SCRIPT, MULTISIG_SCRIPT))
async def test_legacy_pq_mempool_payments_and_mobile_balances(version, source_script, target_script):
    raw = make_transaction(version=version,
                           inputs=[(KEY_ID, 0, bytes(3757), 0xfffffffe)],
                           outputs=[(9_900_000, target_script)])
    txid = double_sha256(raw)
    source_hashX = Verge.hashX_from_script(source_script)
    target_hashX = Verge.hashX_from_script(target_script)
    api = Mock(spec=MemPoolAPI)
    api.raw_transactions = AsyncMock(return_value=[raw])
    api.lookup_utxos = AsyncMock(return_value=[(source_hashX, 10_000_000)])
    pool = MemPool(Verge, api)
    tx_map, utxo_map = await pool._fetch_raw_txs_and_utxos(new_txids_rev={txid}, all_txids_rev={txid})
    touched_hashxs, touched_outpoints = set(), set()
    deferred, unspent = pool._accept_transactions(
        tx_map=tx_map, utxo_map=utxo_map, touched_hashxs=touched_hashxs,
        touched_outpoints=touched_outpoints, topologically_sort=True)
    assert not deferred and not unspent
    assert pool.txs[txid].size == len(raw)
    assert pool.txs[txid].fee == 100_000
    expected = -100_000 if source_hashX == target_hashX else -10_000_000
    assert await pool.balance_delta(source_hashX) == expected
    if source_hashX != target_hashX:
        assert await pool.balance_delta(target_hashX) == 9_900_000
    assert {source_hashX, target_hashX} <= touched_hashxs
    assert (KEY_ID, 0) in touched_outpoints
    assert (txid, 0) in touched_outpoints


@pytest.mark.asyncio
@pytest.mark.parametrize('coin,policy,address', PQ_VECTORS[:6] + tuple(
    (coin, None, Base58.encode_check(prefix + bytes.fromhex('22' * 20)))
    for coin in NETWORKS for prefix in (coin.P2PKH_VERBYTE, coin.P2SH_VERBYTES[0])
))
async def test_mobile_balance_history_utxo_and_subscription_handlers(coin, policy, address):
    script = coin.pay_to_address_script(address)
    scripthash = spk_to_scripthash(script.hex())
    hashX = coin.address_to_hashX(address)
    utxo = UTXO(tx_num=1, tx_pos=0, txid_rev=KEY_ID, height=9000, value=5_000_000)
    session = object.__new__(coin.SESSIONCLS)
    session.db = SimpleNamespace(all_utxos=AsyncMock(return_value=[utxo]))
    session.mempool = SimpleNamespace(
        balance_delta=AsyncMock(return_value=-100_000),
        transaction_summaries=AsyncMock(return_value=[]),
        unordered_UTXOs=AsyncMock(return_value=[]),
        potential_spends=AsyncMock(return_value=set()),
    )
    session.session_mgr = SimpleNamespace(
        limited_history=AsyncMock(return_value=([(KEY_ID, 9000)], 0.1)),
        get_block_ref_for_chaintip=Mock(return_value=(9000, KEY_ID)),
        _reorg_count=0,
    )
    session.bump_cost = Mock()
    session.hashX_subs = {}
    session.mempool_hashX_statuses = {}
    assert await session.phandle_scripthash_get_balance(scripthash) == {
        'confirmed': 5_000_000, 'unconfirmed': -100_000}
    assert await session.phandle_scripthash_get_history(scripthash) == [
        {'tx_hash': KEY_ID.hex(), 'height': 9000}]
    assert await session.phandle_scripthash_listunspent(scripthash) == [
        {'tx_hash': KEY_ID.hex(), 'tx_pos': 0, 'height': 9000, 'value': 5_000_000}]
    expected_status = sha256(f'{KEY_ID.hex()}:9000:'.encode()).hex()
    assert await session.phandle_scripthash_subscribe(scripthash) == expected_status
    assert session.hashX_subs[hashX] == scripthash
    session.db.all_utxos.assert_awaited_with(hashX)

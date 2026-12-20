"""Small ZIP 248 wire fixtures shared by the decoder and indexing tests."""

from electrumx.lib.util import pack_le_int64, pack_le_uint32, pack_varbytes, pack_varint


HEADER = bytes.fromhex('0700008020a387879230e14264000000')
LOCKTIME = pack_le_uint32(2_999_990)
LEGACY_IN = b'\x01' * 32 + pack_le_uint32(0) + pack_le_uint32(0xffffffff)
LEGACY_OUT = pack_le_int64(300) + b'\x01\x52' + pack_le_int64(200) + b'\x01\x53'
PQ_IN = (b'\x02' * 32 + pack_le_uint32(5) + pack_le_uint32(0xfffffffe) +
         b'\x03' * 32 + pack_le_uint32(1) + pack_le_uint32(0))
PQ_OUT = (pack_le_int64(400) + b'\x00\x01' + b'\x11' * 32 +
          pack_le_int64(600) + b'\x00\x01' + b'\x22' * 32)
LEGACY_AUTH = bytes.fromhex('01000151')
PQ_AUTH = bytes.fromhex('01000502aabb01510100020151')
MIXED_EFFECTS = (b'\x01' + LEGACY_IN + b'\x02' + LEGACY_OUT +
                 b'\x02' + PQ_IN + b'\x02' + PQ_OUT + LOCKTIME)


def wire(deltas=(), effects=(), auth=(), header=HEADER):
    def bundles(rows):
        return pack_varint(len(rows)) + b''.join(
            bytes([kind, 0]) + pack_varbytes(payload) for kind, payload in rows)

    return (header + pack_varint(len(deltas)) +
            b''.join(bytes([kind, 0]) + pack_le_int64(value) for kind, value in deltas) +
            bundles(effects) + bundles(auth))


def mixed(fee=1000):
    deltas = [(0, fee), (5, -fee)] if fee else []
    return wire(deltas, [(0, MIXED_EFFECTS)], [(0, LEGACY_AUTH + PQ_AUTH)])

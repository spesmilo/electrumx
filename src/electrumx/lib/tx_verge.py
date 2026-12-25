# Copyright (c) 2016-2017, Neil Booth
# Copyright (c) 2017, the ElectrumX authors
# Copyright (c) 2026 Verge
# See the file "LICENCE" for copyright and warranty information.

'''Verge legacy and PoS transaction formats.'''

from dataclasses import dataclass
from struct import error as StructError

from electrumx.lib.tx import Deserializer, TxTime
from electrumx.lib.util import pack_le_int32, pack_le_uint32, pack_varint


VERGE_POS_REPLAY_PROTECTED_VERSION = 0x05475658
VERGE_POS_REPLAY_MARKER = 0x47565800


@dataclass(kw_only=True, slots=True)
class TxVerge(TxTime):
    '''Verge transaction with a timestamp and optional PoS replay marker.'''

    def serialize(self):
        marker = (pack_le_uint32(VERGE_POS_REPLAY_MARKER)
                  if self.version == VERGE_POS_REPLAY_PROTECTED_VERSION else b'')
        return b''.join((
            pack_le_int32(self.version),
            pack_le_uint32(self.time),
            marker,
            pack_varint(len(self.inputs)),
            b''.join(tx_in.serialize() for tx_in in self.inputs),
            pack_varint(len(self.outputs)),
            b''.join(tx_out.serialize() for tx_out in self.outputs),
            pack_le_uint32(self.locktime),
        ))


class DeserializerVerge(Deserializer):
    POS_REPLAY_PROTECTED_VERSION = VERGE_POS_REPLAY_PROTECTED_VERSION
    POS_REPLAY_MARKER = VERGE_POS_REPLAY_MARKER

    def _read_nbytes(self, n):
        if n < 0 or self.cursor + n > self._binary_length:
            raise ValueError('truncated Verge transaction')
        return super()._read_nbytes(n)

    def _read_varint(self):
        prefix = self.binary[self.cursor]
        value = super()._read_varint()
        if ((prefix == 253 and value < 253)
                or (prefix == 254 and value <= 0xffff)
                or (prefix == 255 and value <= 0xffffffff)):
            raise ValueError('non-canonical Verge CompactSize')
        return value

    def read_tx(self):
        start = self.cursor
        try:
            return self._read_verge_tx(start)
        except (IndexError, StructError) as e:
            raise ValueError('truncated Verge transaction') from e

    def _read_verge_tx(self, start):
        version = self._read_le_int32()
        time = self._read_le_uint32()
        if version == self.POS_REPLAY_PROTECTED_VERSION:
            marker = self._read_le_uint32()
            if marker != self.POS_REPLAY_MARKER:
                raise ValueError('invalid Verge PoS transaction replay marker')
        inputs = self._read_inputs()
        outputs = self._read_outputs()
        locktime = self._read_le_uint32()

        txid = self.TX_HASH_FN(self.binary[start:self.cursor])
        return TxVerge(
            version=version,
            time=time,
            inputs=inputs,
            outputs=outputs,
            locktime=locktime,
            txid_rev=txid,
            wtxid_rev=txid,
        )

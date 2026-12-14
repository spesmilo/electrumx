# Copyright (c) 2016-2018, Neil Booth
# Copyright (c) 2018, the ElectrumX authors
#
# All rights reserved.
#
# The MIT License (MIT)
#
# Permission is hereby granted, free of charge, to any person obtaining
# a copy of this software and associated documentation files (the
# "Software"), to deal in the Software without restriction, including
# without limitation the rights to use, copy, modify, merge, publish,
# distribute, sublicense, and/or sell copies of the Software, and to
# permit persons to whom the Software is furnished to do so, subject to
# the following conditions:
#
# The above copyright notice and this permission notice shall be
# included in all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
# EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
# MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
# NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
# LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
# OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
# WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

'''Deserializer for Dash DIP2 special transaction types'''

from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple

from electrumx.lib.tx import Deserializer, Tx
from electrumx.lib.util import (pack_le_uint16, pack_le_int32, pack_le_uint32,
                                pack_le_int64, pack_varint, pack_varbytes,
                                pack_be_uint16, pack_byte)


# First version of the ProTx payloads that carries extended addresses
# and payout lists (ProTxVersion::ExtAddr in Dash Core)
PRO_TX_VERSION_EXT_ADDR = 3
# Masternode type that carries platform fields (MnType::Evo in Dash Core)
MN_TYPE_EVO = 1


# https://github.com/dashpay/dips/blob/master/dip-0002.md
@dataclass(kw_only=True, slots=True)
class DashTx(Tx):
    '''Class representing a Dash transaction'''
    tx_type: int
    extra_payload: Any

    def serialize(self):
        nLocktime = pack_le_uint32(self.locktime)
        txins = (pack_varint(len(self.inputs)) +
                 b''.join(tx_in.serialize() for tx_in in self.inputs))
        txouts = (pack_varint(len(self.outputs)) +
                  b''.join(tx_out.serialize() for tx_out in self.outputs))

        if self.tx_type:
            uVersion = pack_le_uint16(self.version)
            uTxType = pack_le_uint16(self.tx_type)
            vExtra = self._serialize_extra_payload()
            return uVersion + uTxType + txins + txouts + nLocktime + vExtra
        else:
            nVersion = pack_le_int32(self.version)
            return nVersion + txins + txouts + nLocktime

    def _serialize_extra_payload(self):
        extra = self.extra_payload
        spec_tx_class = DeserializerDash.SPEC_TX_HANDLERS.get(self.tx_type)
        if not spec_tx_class:
            assert isinstance(extra, (bytes, bytearray))
            return pack_varbytes(extra)

        if not isinstance(extra, spec_tx_class):
            raise ValueError('Dash tx_type does not conform with extra'
                             ' payload class: %s, %s' % (self.tx_type, extra))
        return pack_varbytes(extra.serialize())


@dataclass(kw_only=True, slots=True)
class DashNetInfoEntry:
    '''Class representing an entry of the extended addresses list'''
    SERVICE = 0x01
    DOMAIN = 0x02

    type: int
    network: int = 0        # BIP155 network id, only for SERVICE entries
    address: bytes = b''    # address bytes (SERVICE) or domain name (DOMAIN)
    port: int = 0

    def serialize(self):
        if self.type == self.SERVICE:
            return (
                pack_byte(self.type) +                  # type
                pack_byte(self.network) +               # network
                pack_varbytes(self.address) +           # address
                pack_be_uint16(self.port)               # port
            )
        if self.type == self.DOMAIN:
            return (
                pack_byte(self.type) +                  # type
                pack_varbytes(self.address) +           # domain
                pack_be_uint16(self.port)               # port
            )
        # an invalid entry is only its type code
        return pack_byte(self.type)

    @classmethod
    def read_entry(cls, deser):
        ntype = deser._read_byte()                      # type
        if ntype == cls.SERVICE:
            return DashNetInfoEntry(
                type=ntype,
                network=deser._read_byte(),             # network
                address=deser._read_varbytes(),         # address
                port=deser._read_be_uint16(),           # port
            )
        if ntype == cls.DOMAIN:
            return DashNetInfoEntry(
                type=ntype,
                address=deser._read_varbytes(),         # domain
                port=deser._read_be_uint16(),           # port
            )
        return DashNetInfoEntry(type=ntype)


@dataclass(kw_only=True, slots=True)
class DashExtNetInfo:
    '''Class representing the extended addresses of version 3 ProTx payloads'''
    CURRENT_VERSION = 1

    version: int
    # list of (purpose, entries of that purpose)
    entries: List[Tuple[int, List[DashNetInfoEntry]]] = field(default_factory=list)

    def serialize(self):
        res = pack_byte(self.version)                   # version
        if self.version != self.CURRENT_VERSION:
            # nothing else is serialized for unknown versions
            return res
        res += pack_varint(len(self.entries))
        for purpose, entries in self.entries:
            res += (pack_byte(purpose) +                # purpose
                    pack_varint(len(entries)) +
                    b''.join(entry.serialize() for entry in entries))
        return res

    @classmethod
    def read_net_info(cls, deser):
        version = deser._read_byte()                    # version
        entries = []
        if version == cls.CURRENT_VERSION:
            for _ in range(deser._read_varint()):
                purpose = deser._read_byte()            # purpose
                entries.append((purpose, [
                    DashNetInfoEntry.read_entry(deser)
                    for _ in range(deser._read_varint())]))
        return DashExtNetInfo(version=version, entries=entries)


@dataclass(kw_only=True, slots=True)
class DashPayoutShare:
    '''Class representing an entry of the payout list of version 3
    ProRegTx and ProUpRegTx payloads'''
    scriptPayout: bytes
    reward: int

    def serialize(self):
        return (
            pack_varbytes(self.scriptPayout) +          # scriptPayout
            pack_le_uint16(self.reward)                 # reward
        )

    @classmethod
    def read_payout(cls, deser):
        return DashPayoutShare(
            scriptPayout=deser._read_varbytes(),        # scriptPayout
            reward=deser._read_le_uint16(),             # reward
        )

    @staticmethod
    def serialize_list(payouts):
        # the number of entries is a single byte, not a varint
        return (pack_byte(len(payouts)) +
                b''.join(payout.serialize() for payout in payouts))

    @classmethod
    def read_list(cls, deser):
        return [cls.read_payout(deser) for _ in range(deser._read_byte())]


@dataclass(kw_only=True, slots=True)
class DashCollateralShare:
    '''Class representing a share of a shared masternode collateral'''
    amount: int
    scriptRefund: bytes
    scriptReward: bytes
    KeyIdOwner: bytes

    def serialize(self):
        assert len(self.KeyIdOwner) == 20
        return (
            pack_le_int64(self.amount) +                # amount
            pack_varbytes(self.scriptRefund) +          # scriptRefund
            pack_varbytes(self.scriptReward) +          # scriptReward
            self.KeyIdOwner                             # KeyIdOwner
        )

    @classmethod
    def read_share(cls, deser):
        return DashCollateralShare(
            amount=deser._read_le_int64(),              # amount
            scriptRefund=deser._read_varbytes(),        # scriptRefund
            scriptReward=deser._read_varbytes(),        # scriptReward
            KeyIdOwner=deser._read_nbytes(20),          # KeyIdOwner
        )


# https://github.com/dashpay/dips/blob/master/dip-0002-special-transactions.md
@dataclass(kw_only=True, slots=True)
class DashProRegTx:
    '''Class representing DIP3 ProRegTx'''
    version: int
    type: int
    mode: int
    collateralOutpoint: 'TxOutPoint'
    ipAddress: bytes
    port: int
    KeyIdOwner: bytes
    PubKeyOperator: bytes
    KeyIdVoting: bytes
    operatorReward: int
    scriptPayout: bytes
    inputsHash: bytes
    platformNodeID: bytes
    platformP2PPort: int
    platformHTTPPort: int
    payloadSig: bytes
    # The fields below are only used by version 3 payloads, which replace
    # ipAddress and port by netInfo, and scriptPayout by payouts
    netInfo: Optional[DashExtNetInfo] = None
    payouts: List[DashPayoutShare] = field(default_factory=list)
    shares: List[DashCollateralShare] = field(default_factory=list)
    joinSigs: List[bytes] = field(default_factory=list)
    earlyPeriodBlocks: int = 0
    earlyPenalty: int = 0

    def serialize(self):
        assert (len(self.KeyIdOwner) == 20
                and len(self.PubKeyOperator) == 48
                and len(self.KeyIdVoting) == 20
                and len(self.inputsHash) == 32)
        ext_addr = self.version >= PRO_TX_VERSION_EXT_ADDR
        res = (
            pack_le_uint16(self.version) +                  # version
            pack_le_uint16(self.type) +                     # type
            pack_le_uint16(self.mode) +                     # mode
            self.collateralOutpoint.serialize())            # collateralOutpoint
        if ext_addr:
            res += self.netInfo.serialize()                 # netInfo
        else:
            assert len(self.ipAddress) == 16
            res += (self.ipAddress +                        # ipAddress
                    pack_be_uint16(self.port))              # port
        res += (
            self.KeyIdOwner +                               # KeyIdOwner
            self.PubKeyOperator +                           # PubKeyOperator
            self.KeyIdVoting +                              # KeyIdVoting
            pack_le_uint16(self.operatorReward))            # operatorReward
        if ext_addr:
            # there is one join signature per share
            assert (len(self.joinSigs) == len(self.shares)
                    and all(len(sig) == 65 for sig in self.joinSigs))
            res += (
                DashPayoutShare.serialize_list(self.payouts) +      # payouts
                pack_byte(len(self.shares)) +
                b''.join(share.serialize() for share in self.shares) +  # shares
                b''.join(self.joinSigs) +                   # joinSigs
                pack_le_uint32(self.earlyPeriodBlocks) +    # earlyPeriodBlocks
                pack_le_int64(self.earlyPenalty))           # earlyPenalty
        else:
            res += pack_varbytes(self.scriptPayout)         # scriptPayout
        res += self.inputsHash                              # inputsHash
        if self.version >= 2 and self.type == MN_TYPE_EVO:
            res += self.platformNodeID                      # platformNodeID
            if not ext_addr:
                res += (
                    pack_le_uint16(self.platformP2PPort) +  # platformP2PPort
                    pack_le_uint16(self.platformHTTPPort))  # platformHTTPPort
        res += pack_varbytes(self.payloadSig)               # payloadSig
        return res

    @classmethod
    def read_tx_extra(cls, deser):
        version = deser._read_le_uint16()               # version
        ntype = deser._read_le_uint16()                 # type
        mode = deser._read_le_uint16()                  # mode
        collateralOutpoint = deser._read_outpoint()     # collateralOutpoint
        ext_addr = version >= PRO_TX_VERSION_EXT_ADDR
        ipAddress = b''
        port = 0
        netInfo = None
        if ext_addr:
            netInfo = DashExtNetInfo.read_net_info(deser)   # netInfo
        else:
            ipAddress = deser._read_nbytes(16)          # ipAddress
            port = deser._read_be_uint16()              # port
        KeyIdOwner = deser._read_nbytes(20)             # KeyIdOwner
        PubKeyOperator = deser._read_nbytes(48)         # PubKeyOperator
        KeyIdVoting = deser._read_nbytes(20)            # KeyIdVoting
        operatorReward = deser._read_le_uint16()        # operatorReward
        scriptPayout = b''
        payouts = []
        shares = []
        joinSigs = []
        earlyPeriodBlocks = 0
        earlyPenalty = 0
        if ext_addr:
            payouts = DashPayoutShare.read_list(deser)  # payouts
            shares = [DashCollateralShare.read_share(deser)
                      for _ in range(deser._read_byte())]   # shares
            joinSigs = [deser._read_nbytes(65)
                        for _ in range(len(shares))]    # joinSigs
            earlyPeriodBlocks = deser._read_le_uint32()     # earlyPeriodBlocks
            earlyPenalty = deser._read_le_int64()       # earlyPenalty
        else:
            scriptPayout = deser._read_varbytes()       # scriptPayout
        inputsHash = deser._read_nbytes(32)             # inputsHash
        platformNodeID = b''
        platformP2PPort = 0
        platformHTTPPort = 0
        if version >= 2 and ntype == MN_TYPE_EVO:
            platformNodeID = deser._read_nbytes(20)     # platformNodeID
            if not ext_addr:
                platformP2PPort = deser._read_le_uint16()   # platformP2PPort
                platformHTTPPort = deser._read_le_uint16()  # platformHTTPPort
        payloadSig = deser._read_varbytes()             # payloadSig
        return DashProRegTx(
            version=version,
            type=ntype,
            mode=mode,
            collateralOutpoint=collateralOutpoint,
            ipAddress=ipAddress,
            port=port,
            KeyIdOwner=KeyIdOwner,
            PubKeyOperator=PubKeyOperator,
            KeyIdVoting=KeyIdVoting,
            operatorReward=operatorReward,
            scriptPayout=scriptPayout,
            inputsHash=inputsHash,
            platformNodeID=platformNodeID,
            platformP2PPort=platformP2PPort,
            platformHTTPPort=platformHTTPPort,
            payloadSig=payloadSig,
            netInfo=netInfo,
            payouts=payouts,
            shares=shares,
            joinSigs=joinSigs,
            earlyPeriodBlocks=earlyPeriodBlocks,
            earlyPenalty=earlyPenalty,
        )


@dataclass(kw_only=True, slots=True)
class DashProUpServTx:
    '''Class representing DIP3 ProUpServTx'''
    version: int
    type: int
    proTxHash: bytes
    ipAddress: bytes
    port: int
    scriptOperatorPayout: bytes
    inputsHash: bytes
    platformNodeID: bytes
    platformP2PPort: int
    platformHTTPPort: int
    payloadSig: bytes
    # Only used by version 3 payloads, which replace ipAddress and port
    netInfo: Optional[DashExtNetInfo] = None

    def serialize(self):
        assert (len(self.proTxHash) == 32
                and len(self.inputsHash) == 32
                and len(self.payloadSig) == 96)
        ext_addr = self.version >= PRO_TX_VERSION_EXT_ADDR
        res = pack_le_uint16(self.version)                  # version
        if self.version >= 2:
            res += pack_le_uint16(self.type)                # type
        res += self.proTxHash                               # proTxHash
        if ext_addr:
            res += self.netInfo.serialize()                 # netInfo
        else:
            assert len(self.ipAddress) == 16
            res += (self.ipAddress +                        # ipAddress
                    pack_be_uint16(self.port))              # port
        res += (
            pack_varbytes(self.scriptOperatorPayout) +      # scriptOperatorPayout
            self.inputsHash)                                # inputsHash
        if self.version >= 2 and self.type == MN_TYPE_EVO:
            res += self.platformNodeID                      # platformNodeID
            if not ext_addr:
                res += (
                    pack_le_uint16(self.platformP2PPort) +  # platformP2PPort
                    pack_le_uint16(self.platformHTTPPort))  # platformHTTPPort
        res += self.payloadSig                              # payloadSig
        return res

    @classmethod
    def read_tx_extra(cls, deser):
        version = deser._read_le_uint16()                   # version
        ntype = 0
        if version >= 2:
            ntype = deser._read_le_uint16()                 # type
        proTxHash = deser._read_nbytes(32)                  # proTxHash
        ext_addr = version >= PRO_TX_VERSION_EXT_ADDR
        ipAddress = b''
        port = 0
        netInfo = None
        if ext_addr:
            netInfo = DashExtNetInfo.read_net_info(deser)   # netInfo
        else:
            ipAddress = deser._read_nbytes(16)              # ipAddress
            port = deser._read_be_uint16()                  # port
        scriptOperatorPayout = deser._read_varbytes()       # scriptOperatorPayout
        inputsHash = deser._read_nbytes(32)                 # inputsHash
        platformNodeID = b''
        platformP2PPort = 0
        platformHTTPPort = 0
        if version >= 2 and ntype == MN_TYPE_EVO:
            platformNodeID = deser._read_nbytes(20)         # platformNodeID
            if not ext_addr:
                platformP2PPort = deser._read_le_uint16()   # platformP2PPort
                platformHTTPPort = deser._read_le_uint16()  # platformHTTPPort
        payloadSig = deser._read_nbytes(96)                 # payloadSig
        return DashProUpServTx(
            version=version,
            type=ntype,
            proTxHash=proTxHash,
            ipAddress=ipAddress,
            port=port,
            scriptOperatorPayout=scriptOperatorPayout,
            inputsHash=inputsHash,
            platformNodeID=platformNodeID,
            platformP2PPort=platformP2PPort,
            platformHTTPPort=platformHTTPPort,
            payloadSig=payloadSig,
            netInfo=netInfo,
        )


@dataclass(kw_only=True, slots=True)
class DashProUpRegTx:
    '''Class representing DIP3 ProUpRegTx'''
    version: int
    proTxHash: bytes
    mode: int
    PubKeyOperator: bytes
    KeyIdVoting: bytes
    scriptPayout: bytes
    inputsHash: bytes
    payloadSig: bytes
    # Only used by version 3 payloads, which replace scriptPayout
    payouts: List[DashPayoutShare] = field(default_factory=list)

    def serialize(self):
        assert (len(self.proTxHash) == 32
                and len(self.PubKeyOperator) == 48
                and len(self.KeyIdVoting) == 20
                and len(self.inputsHash) == 32)
        res = (
            pack_le_uint16(self.version) +              # version
            self.proTxHash +                            # proTxHash
            pack_le_uint16(self.mode) +                 # mode
            self.PubKeyOperator +                       # PubKeyOperator
            self.KeyIdVoting                            # KeyIdVoting
        )
        if self.version >= PRO_TX_VERSION_EXT_ADDR:
            res += DashPayoutShare.serialize_list(self.payouts)     # payouts
        else:
            res += pack_varbytes(self.scriptPayout)     # scriptPayout
        res += (
            self.inputsHash +                           # inputsHash
            pack_varbytes(self.payloadSig)              # payloadSig
        )
        return res

    @classmethod
    def read_tx_extra(cls, deser):
        version = deser._read_le_uint16()               # version
        proTxHash = deser._read_nbytes(32)              # proTxHash
        mode = deser._read_le_uint16()                  # mode
        PubKeyOperator = deser._read_nbytes(48)         # PubKeyOperator
        KeyIdVoting = deser._read_nbytes(20)            # KeyIdVoting
        scriptPayout = b''
        payouts = []
        if version >= PRO_TX_VERSION_EXT_ADDR:
            payouts = DashPayoutShare.read_list(deser)  # payouts
        else:
            scriptPayout = deser._read_varbytes()       # scriptPayout
        return DashProUpRegTx(
            version=version,
            proTxHash=proTxHash,
            mode=mode,
            PubKeyOperator=PubKeyOperator,
            KeyIdVoting=KeyIdVoting,
            scriptPayout=scriptPayout,
            inputsHash=deser._read_nbytes(32),          # inputsHash
            payloadSig=deser._read_varbytes(),          # payloadSig
            payouts=payouts,
        )


@dataclass(kw_only=True, slots=True)
class DashProUpRevTx:
    '''Class representing DIP3 ProUpRevTx'''
    version: int
    proTxHash: bytes
    reason: int
    inputsHash: bytes
    payloadSig: bytes

    def serialize(self):
        assert (len(self.proTxHash) == 32
                and len(self.inputsHash) == 32
                and len(self.payloadSig) == 96)
        return (
            pack_le_uint16(self.version) +              # version
            self.proTxHash +                            # proTxHash
            pack_le_uint16(self.reason) +               # reason
            self.inputsHash +                           # inputsHash
            self.payloadSig                             # payloadSig
        )

    @classmethod
    def read_tx_extra(cls, deser):
        return DashProUpRevTx(
            version=deser._read_le_uint16(),
            proTxHash=deser._read_nbytes(32),
            reason=deser._read_le_uint16(),
            inputsHash=deser._read_nbytes(32),
            payloadSig=deser._read_nbytes(96),
        )


@dataclass(kw_only=True, slots=True)
class DashCbTx:
    '''Class representing DIP4 coinbase special tx'''
    version: int
    height: int
    merkleRootMNList: bytes
    merkleRootQuorums: bytes
    bestCLHeightDiff: int
    bestCLSignature: bytes
    assetLockedAmount: int
    merkleRootAssetUnlocks: bytes = b''

    def serialize(self):
        assert len(self.merkleRootMNList) == 32
        res = (
            pack_le_uint16(self.version) +              # version
            pack_le_uint32(self.height) +               # height
            self.merkleRootMNList                       # merkleRootMNList
        )
        if self.version > 1:
            assert len(self.merkleRootQuorums) == 32
            res += self.merkleRootQuorums               # merkleRootQuorums
        if self.version > 2:
            res += pack_varint(self.bestCLHeightDiff)
            res += self.bestCLSignature
            res += pack_le_int64(self.assetLockedAmount)
        if self.version > 3:
            assert len(self.merkleRootAssetUnlocks) == 32
            res += self.merkleRootAssetUnlocks          # merkleRootAssetUnlocks
        return res

    @classmethod
    def read_tx_extra(cls, deser):
        version = deser._read_le_uint16()
        height = deser._read_le_uint32()
        merkleRootMNList = deser._read_nbytes(32)
        merkleRootQuorums = b''
        bestCLHeightDiff = 0
        bestCLSignature = b''
        assetLockedAmount = 0
        merkleRootAssetUnlocks = b''
        if version > 1:
            merkleRootQuorums = deser._read_nbytes(32)
        if version > 2:
            bestCLHeightDiff = deser._read_varint()
            bestCLSignature = deser._read_nbytes(96)
            assetLockedAmount = deser._read_le_uint64()
        if version > 3:
            merkleRootAssetUnlocks = deser._read_nbytes(32)
        return DashCbTx(
            version=version,
            height=height,
            merkleRootMNList=merkleRootMNList,
            merkleRootQuorums=merkleRootQuorums,
            bestCLHeightDiff=bestCLHeightDiff,
            bestCLSignature=bestCLSignature,
            assetLockedAmount=assetLockedAmount,
            merkleRootAssetUnlocks=merkleRootAssetUnlocks,
        )


# https://dash-docs.github.io/en/developer-reference#outpoint
@dataclass(kw_only=True, slots=True)
class TxOutPoint:
    '''Class representing tx output outpoint'''
    hash: bytes
    index: int

    def serialize(self):
        assert len(self.hash) == 32
        return (
            self.hash +                                 # hash
            pack_le_uint32(self.index)                  # index
        )

    @classmethod
    def read_outpoint(cls, deser):
        return TxOutPoint(
            hash=deser._read_nbytes(32),
            index=deser._read_le_uint32(),
        )


class DeserializerDash(Deserializer):
    '''Deserializer for Dash DIP2 special tx types'''
    # Supported Spec Tx types and corresponding classes mapping
    PRO_REG_TX = 1
    PRO_UP_SERV_TX = 2
    PRO_UP_REG_TX = 3
    PRO_UP_REV_TX = 4
    CB_TX = 5
    ASSET_UNLOCK_TX = 9

    # Size of an asset unlock payload: version (1), index (8), fee (4) and
    # the quorum signing info
    ASSET_UNLOCK_PAYLOAD_SIZE = 1 + 8 + 4 + 4 + 32 + 96
    # Size of the quorum signing info, which are the last fields of the
    # payload: requestedHeight (4), quorumHash (32) and quorumSig (96)
    ASSET_UNLOCK_QUORUM_INFO_SIZE = 4 + 32 + 96
    # First asset unlock payload version whose txid does not commit to the
    # quorum signing info
    ASSET_UNLOCK_STABLE_TXID_VERSION = 2

    SPEC_TX_HANDLERS = {
        PRO_REG_TX: DashProRegTx,
        PRO_UP_SERV_TX: DashProUpServTx,
        PRO_UP_REG_TX: DashProUpRegTx,
        PRO_UP_REV_TX: DashProUpRevTx,
        CB_TX: DashCbTx,
    }

    def _read_outpoint(self):
        return TxOutPoint.read_outpoint(self)

    def read_tx(self):
        start = self.cursor
        header = self._read_le_uint32()
        tx_type = header >> 16  # DIP2 tx type
        if tx_type:
            version = header & 0x0000ffff
        else:
            version = header

        if tx_type and version < 3:
            version = header
            tx_type = 0

        inputs = self._read_inputs()
        outputs = self._read_outputs()
        locktime = self._read_le_uint32()
        if tx_type:
            extra_payload_size = self._read_varint()
            end = self.cursor + extra_payload_size
            spec_tx_class = DeserializerDash.SPEC_TX_HANDLERS.get(tx_type)
            if spec_tx_class:
                read_method = getattr(spec_tx_class, 'read_tx_extra', None)
                extra_payload = read_method(self)
                assert isinstance(extra_payload, spec_tx_class)
            else:
                extra_payload = self._read_nbytes(extra_payload_size)
            assert self.cursor == end
        else:
            extra_payload = b''
        raw_tx = self.binary[start:self.cursor]
        if (tx_type == self.ASSET_UNLOCK_TX
                and extra_payload_size == self.ASSET_UNLOCK_PAYLOAD_SIZE
                and extra_payload[0] >= self.ASSET_UNLOCK_STABLE_TXID_VERSION):
            # The txid of these asset unlocks is the hash of the tx with
            # the quorum signing info zeroed. The payload is serialized
            # last, so these are the trailing bytes of the tx.
            n = self.ASSET_UNLOCK_QUORUM_INFO_SIZE
            raw_tx = bytes(raw_tx[:-n]) + bytes(n)
        txid = self.TX_HASH_FN(raw_tx)
        tx = DashTx(
            version=version,
            inputs=inputs,
            outputs=outputs,
            locktime=locktime,
            tx_type=tx_type,
            extra_payload=extra_payload,
            txid_rev=txid,
            wtxid_rev=txid,
        )
        return tx

# Copyright (c) 2026, the ElectrumX authors

"""Zcash mempool fee accounting for shielded balances and ZIP 248 fees."""

from dataclasses import dataclass

from electrumx.server.mempool import MemPool, MemPoolTx


@dataclass(slots=True)
class ZcashMemPoolTx(MemPoolTx):
    # Net public value balance of shielded bundles, in zatoshis.
    fee_adjustment: int = 0
    explicit_fee: int | None = None


class ZcashMemPool(MemPool):
    """Use the fee source appropriate to each Zcash transaction format."""

    def _make_mempool_tx(self, tx, tx_size) -> ZcashMemPoolTx:
        mempool_tx = super()._make_mempool_tx(tx, tx_size)
        return ZcashMemPoolTx(
            prevouts=mempool_tx.prevouts,
            in_pairs=mempool_tx.in_pairs,
            out_pairs=mempool_tx.out_pairs,
            fee=mempool_tx.fee,
            size=mempool_tx.size,
            fee_adjustment=getattr(tx, 'fee_adjustment', 0),
            explicit_fee=getattr(tx, 'explicit_fee', None),
        )

    def _calculate_fee(self, txid_rev, tx) -> int:
        # The legacy transparent projection omits PQ spends and payments.
        if tx.explicit_fee is not None:
            return tx.explicit_fee
        # Apply shielded balances before clamping the transparent balance.
        fee = (sum(v for _, v in tx.in_pairs) -
               sum(v for _, v in tx.out_pairs) + tx.fee_adjustment)
        if fee < 0 and tx.fee_adjustment:
            raise ValueError(
                f'negative shielded-aware mempool fee for {txid_rev.hex()}')
        return max(0, fee)

# Copyright (c) 2026 Verge
# See the file "LICENCE" for copyright and warranty information.

'''Verge server extensions for mixed headers, PQ capabilities and StealthPQ.'''

import asyncio
import copy
import time
from typing import Any

import aiohttp
from aiorpcx import JSONRPC, RPCError, run_in_thread

from electrumx.lib.hash import HASHX_LEN, hash_to_hex_str, sha256
from electrumx.server.block_processor import BlockProcessor, ChainError
from electrumx.server.daemon import Daemon, DaemonError
from electrumx.server.db_util import (
    TXNUM_LEN, pack_block_height, pack_txnum, unpack_block_height, unpack_txnum,
)
from electrumx.server.session import (
    BAD_REQUEST, ChainSyncError, ElectrumX, non_negative_integer, retry_on_chain_sync_error,
)


# History-only labels. Never add these as spendable outputs. A seek to the
# first transaction number of a block skips all earlier announcements.
LABELS = {kind: sha256(b'Verge/StealthPQ/index/v1/' + kind.encode())[:HASHX_LEN]
          for kind in ('SPR', 'SPQ')}
CHECKPOINT = b'verge-stealthpq-v1'
PAGE_SIZE = 64
MAX_BLOCKS = 4096


def frame_kind(script):
    # Match Core's script/stealthpq.h, including canonical 520-byte pushes.
    if len(script) == 4186 and script.startswith(b'\x6a\x04SPR\x01'):
        kind, chunks, tail = 'SPR', 7, b'\x4d\x04\x02'
    elif len(script) == 1101 and script.startswith(b'\x6a\x04SPQ\x01'):
        kind, chunks, tail = 'SPQ', 2, b'\x30'
    else:
        return None
    offset = 6
    for _ in range(chunks):
        if not script.startswith(b'\x4d\x08\x02', offset):
            return None
        offset += 523
    return kind if script.startswith(tail, offset) else None


def labels(tx):
    kinds = {frame_kind(out.pk_script) for out in tx.outputs if out.value == 0}
    if 'SPR' in kinds:
        yield LABELS['SPR']
    if 'SPQ' in kinds and any(
            out.value > 0 and len(out.pk_script) == 35
            and out.pk_script.startswith(b'\x53\x20') and out.pk_script[-1] == 0xb3
            and any(out.pk_script[2:34]) for out in tx.outputs):
        yield LABELS['SPQ']


def read_page(db, kind, first, stop):
    # StealthPQ labels use the existing history key layout. Seek directly to
    # the cursor so each page only visits history entries in the requested range.
    prefix = b'H' + LABELS[kind]
    entries = db.history.db.iterator(prefix=prefix)
    entries.seek(prefix + pack_txnum(first))
    rows = []
    for key, _ in entries:
        number = unpack_txnum(key[-TXNUM_LEN:])
        if number >= stop:
            break
        if len(rows) == PAGE_SIZE:
            return rows, number
        txid, height = db.fs_txid_rev(number)
        if not txid or len(txid) != 32:
            raise db.DBError('missing indexed transaction')
        rows.append({'tx_hash': hash_to_hex_str(txid), 'height': height})
    return rows, None


class VergeBlockProcessor(BlockProcessor):
    stealth_ready = False

    def estimate_txs_remaining(self) -> float:
        if self.coin.TX_COUNT_HEIGHT:
            return super().estimate_txs_remaining()

        # Verge testnet and regtest start with a genesis-only transaction baseline.
        tail_count = self.daemon.cached_height() - max(self.height, 0)
        return float(tail_count * self.coin.TX_PER_BLOCK + max(self.coin.TX_COUNT - self.tx_count, 0))

    def _index(self, txs, height):
        first = self.db.tx_counts[height - 1]
        by_tx = [list(labels(tx)) for tx in txs]
        self.db.history.add_unflushed(by_tx, first)

    def advance_txs_process_outputs(self, txs, *, height):
        super().advance_txs_process_outputs(txs, height=height)
        if height >= self.coin.STEALTHPQ_HEIGHT:
            self._index(txs, height)
            self.touched_hashxs.update(LABELS.values())

    def backup_txs(self, txs, is_unspendable):
        super().backup_txs(txs, is_unspendable)
        # History.backup removes all entries >= the rolled-back tx count.
        if self.height >= self.coin.STEALTHPQ_HEIGHT:
            self.touched_hashxs.update(LABELS.values())

    def _checkpoint(self, height, block_hash):
        self.db.history.db.put(CHECKPOINT, pack_block_height(height) + block_hash)

    async def flush(self, flush_utxos):
        await super().flush(flush_utxos)
        if self.stealth_ready and flush_utxos and self.db.db_height >= self.coin.STEALTHPQ_HEIGHT:
            await run_in_thread(self._checkpoint, self.db.db_height, self.db.db_tip)

    def _backfill_batch(self, first, hashes, blocks):
        if len(blocks) != len(hashes):
            raise ChainError('incomplete Verge StealthPQ backfill batch')
        for height, expected, raw in zip(range(first, first + len(hashes)), hashes, blocks):
            block = self.coin.block(raw, height)
            txs = block.transactions
            if (self.coin.header_hash_rev(block.header) != expected or
                    [tx.txid_rev for tx in txs] != list(self.db.fs_txids_rev_at_blockheight(height))):
                raise ChainError('Verge StealthPQ backfill does not match indexed block')
            self._index(txs, height)
        # Replaying a batch is idempotent: keys include the chain transaction
        # number. Persist progress only after all its history entries are durable.
        self.db.history.flush()
        self._checkpoint(first + len(hashes) - 1, hashes[-1])

    async def _first_open_dbs(self):
        await super()._first_open_dbs()
        first = self.coin.STEALTHPQ_HEIGHT
        mark = await run_in_thread(self.db.history.db.get, CHECKPOINT)
        if mark and len(mark) == 36:
            height = unpack_block_height(mark[:4])
            if first <= height <= self.height and self.db.get_blockheight_from_blockhash(
                    hash_to_hex_str(mark[4:])) == height:
                first = height + 1
        self.stealth_ready = first > self.height
        self._backfill_start = first
        self._old_tip = self.height

    async def _first_caught_up(self):
        await super()._first_caught_up()
        if self.stealth_ready:
            return
        first = self._backfill_start
        last = min(self.height, self._old_tip)
        self.logger.info(f'Backfilling Verge StealthPQ from {first} to {last}')
        while first <= last:
            count = min(8, last - first + 1)
            hashes = await self.db.fs_block_hashes_rev(first, count)
            blocks = await self.daemon.raw_blocks([hash_to_hex_str(h) for h in hashes])
            await run_in_thread(self._backfill_batch, first, hashes, blocks)
            first += count
        self.stealth_ready = True


class VergeDaemon(Daemon):
    PQ_INFO_CACHE_SECONDS = 30
    PQ_INFO_TIMEOUT_SECONDS = 5
    PQ_PUBLIC_OBJECT_FIELDS = {
        'activation': ('bond_rules_height', 'pq_spending_height', 'pos_height'),
        'addresses': ('encoding', 'hrp', 'accepted_hrps', 'has_witness_version', 'key_id_bytes',
                      'single_key_payload_bytes', 'single_key_script_type', 'multisig_payload_version',
                      'multisig_payload_bytes', 'multisig_script_type'),
        'headers': ('pow_bytes', 'pos_bytes', 'pos_version_bit', 'pos_discriminator_nbits',
                    'pos_required_nonce', 'pow_block_id_hash', 'pos_block_id_hash'),
        'transactions': ('timestamp', 'segwit', 'pos_version', 'pos_replay_marker', 'pos_sighash_flag'),
        'signing': ('algorithm', 'backend_available', 'key_seed_bytes', 'public_key_bytes',
                    'signature_bytes', 'key_id_hash', 'key_id_domain', 'transaction_context',
                    'pos_replay_domain', 'producer_authentication', 'eligibility_scheme'),
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._pq_info_lock = asyncio.Lock()
        self._pq_info_cache = (None, 0)

    async def pq_capabilities(self):
        '''Shared, bounded public capability lookup; never proxy wallet RPCs.'''
        async with self._pq_info_lock:
            cached, sampled = self._pq_info_cache
            if cached is not None and time.monotonic() - sampled < self.PQ_INFO_CACHE_SECONDS:
                return copy.deepcopy(cached)
            result = {'available': False, 'status': 'unavailable'}
            try:
                info = await asyncio.wait_for(self._send_single('getpqinfo'), self.PQ_INFO_TIMEOUT_SECONDS)
                network = {'mainnet': 'main', 'testnet': 'test', 'regtest': 'regtest'}[self.coin.NET]
                if (not isinstance(info, dict) or info.get('schema_version') != 1
                        or type(info.get('schema_version')) is not int
                        or info.get('network_id') != {'mainnet': 1, 'testnet': 2, 'regtest': 3}[self.coin.NET]
                        or type(info.get('network_id')) is not int
                        or info.get('genesis_hash') != self.coin.GENESIS_HASH
                        or info.get('network') != network
                        or info.get('atomic_units_per_coin') != self.coin.VALUE_PER_COIN
                        or info.get('addresses', {}).get('hrp') != self.coin.PQ_HRPS[0]):
                    raise ValueError('incompatible PQ capability identity')
                fields = ('schema_version', 'network', 'network_id', 'genesis_hash',
                          'atomic_units_per_coin', 'activation', 'addresses', 'headers',
                          'transactions', 'signing')
                result = {field: info[field] for field in fields}
                if not all(isinstance(result[field], dict)
                           for field in ('activation', 'addresses', 'headers', 'transactions', 'signing')):
                    raise ValueError('invalid PQ capability objects')
                for field, allowed in self.PQ_PUBLIC_OBJECT_FIELDS.items():
                    result[field] = {key: result[field][key] for key in allowed if key in result[field]}
                result.update(available=True, status='available')
            except DaemonError as error:
                if error.args and isinstance(error.args[0], dict) and error.args[0].get('code') == JSONRPC.METHOD_NOT_FOUND:
                    result = {'available': False, 'status': 'unsupported'}
            except (asyncio.TimeoutError, aiohttp.ClientError, OSError):
                pass
            except (KeyError, TypeError, ValueError, AttributeError):
                result = {'available': False, 'status': 'incompatible'}
            self._pq_info_cache = (result, time.monotonic())
            return copy.deepcopy(result)


class VergeElectrumX(ElectrumX):
    async def block_headers_array(self, start_height: int, count: int, cp_height: int = 0) -> dict[str, Any]:
        '''Return the stored Verge header bytes as one array element per block.'''
        start_height = non_negative_integer(start_height)
        count = non_negative_integer(count)
        cp_height = non_negative_integer(cp_height)
        cost = count / 50

        max_size = self.MAX_CHUNK_SIZE
        headers, count = await self.db.read_headers(start_height, min(count, max_size))
        result = {'count': count, 'max': max_size, 'headers': []}
        if count:
            if cp_height:
                cost += 1.0
                result.update(await self._merkle_proof(cp_height, start_height + count - 1))

            # Database offsets are absolute. The batch starts at start_height.
            batch_start = self.db.header_offset(start_height)
            cursor = 0
            for height in range(start_height, start_height + count):
                next_cursor = self.db.header_offset(height + 1) - batch_start
                result['headers'].append(headers[cursor:next_cursor].hex())
                cursor = next_cursor

        self.bump_cost(cost)
        return result

    def set_request_handlers(self, ptuple):
        super().set_request_handlers(ptuple)
        self.request_handlers['blockchain.verge.stealthpq.get'] = self.stealthpq_get

    async def phandle_server_features_async(self):
        features = await super().phandle_server_features_async()
        features['verge'] = await self.session_mgr.daemon.pq_capabilities()
        if features['verge']['available'] and self.session_mgr.bp.stealth_ready:
            features['verge']['stealthpq'] = {
                'version': 1, 'from_height': self.coin.STEALTHPQ_HEIGHT,
                'through_height': self.db.db_height, 'max_blocks': MAX_BLOCKS,
                'page_size': PAGE_SIZE,
            }
        return features

    @retry_on_chain_sync_error(check_chaintip=True)
    async def stealthpq_get(self, kind, start, end, cursor=0):
        self.bump_cost(0.5)
        if not self.session_mgr.bp.stealth_ready:
            raise RPCError(BAD_REQUEST, 'StealthPQ index unavailable')
        if (not isinstance(kind, str) or kind not in LABELS or
                any(type(v) is not int for v in (start, end, cursor)) or
                not self.coin.STEALTHPQ_HEIGHT <= start <= end <= self.db.db_height or
                end - start >= MAX_BLOCKS or cursor < 0):
            raise RPCError(BAD_REQUEST, 'invalid StealthPQ range')
        try:
            first, stop = self.db.tx_counts[start - 1], self.db.tx_counts[end]
            if cursor and not first <= cursor < stop:
                raise RPCError(BAD_REQUEST, 'invalid StealthPQ cursor')
            rows, more = await run_in_thread(
                read_page, self.db, kind, cursor or first, stop)
            anchor, = await self.db.fs_block_hashes_rev(end, 1)
        except (IndexError, self.db.DBError) as e:
            raise ChainSyncError() from e
        self.bump_cost(len(rows) * 0.01)
        return {'kind': kind, 'start': start, 'end': end,
                'block_hash': hash_to_hex_str(anchor), 'transactions': rows, 'next': more}

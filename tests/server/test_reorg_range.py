from types import SimpleNamespace

import pytest

from electrumx.lib.coins import Bitcoin
from electrumx.lib.hash import hash_to_hex_str
from electrumx.server.block_processor import BlockProcessor


@pytest.mark.asyncio
@pytest.mark.parametrize("depth", [1, 2, 5, 8])
async def test_reorg_hashes_returns_only_orphaned_blocks(depth):
    # The index and daemon share a prefix, then follow different branches.
    indexed = [height.to_bytes(32, "little") for height in range(17)]
    first_orphan = len(indexed) - depth
    replacement = [(100 + i).to_bytes(32, "little") for i in range(depth + 1)]
    active = indexed[:first_orphan] + replacement

    async def indexed_hashes(start, count):
        return indexed[start:start + count]

    async def daemon_hashes(start, count):
        return [hash_to_hex_str(h) for h in active[start:start + count]]

    db = SimpleNamespace(fs_block_hashes_rev=indexed_hashes)
    daemon = SimpleNamespace(block_hex_hashes=daemon_hashes)
    env = SimpleNamespace(coin=Bitcoin, daemon_poll_interval_blocks_msec=1000)
    processor = BlockProcessor(env, db, daemon, notifications=None)
    processor.height = len(indexed) - 1

    start, last, hashes = await processor.reorg_hashes(None)
    assert (start, last) == (first_orphan, processor.height)
    assert hashes == indexed[first_orphan:]

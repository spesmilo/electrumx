import os
from types import SimpleNamespace

import pytest

from electrumx.lib.coins import Bitcoin, BitcoinGold, Namecoin, Ravencoin
from electrumx.server.db import DB

# AuxPoW headers have different sizes: the 80-byte base header, then the AuxPoW data if there is any.
AUXPOW_HEADERS = [bytes([height]) * size for height, size in enumerate([80, 80, 500, 80, 728, 615, 80, 808])]
STATIC_HEADERS = [bytes([height]) * 80 for height in range(8)]
# Equihash headers vary in size too; this coin stores its header offsets but has no AuxPoW session.
EQUIHASH_HEADERS = [bytes([height]) * size for height, size in enumerate([80, 1487, 241, 1487, 1487, 241, 80, 1487])]
# The header of this coin grew from 80 to 120 bytes at a given height.
RVN_FIRST = Ravencoin.KAWPOW_ACTIVATION_HEIGHT - 4
RVN_HEADERS = [bytes([i]) * Ravencoin.static_header_len(RVN_FIRST + i) for i in range(8)]

# coin, height of the first stored header, headers
CHAINS = [(Bitcoin, 0, STATIC_HEADERS), (Namecoin, 0, AUXPOW_HEADERS), (BitcoinGold, 0, EQUIHASH_HEADERS),
          (Ravencoin, RVN_FIRST, RVN_HEADERS)]
CHAIN_IDS = ["static", "auxpow", "equihash", "size_change"]


@pytest.fixture(params=[(1, 6), (1, 7)], ids=["proto1.6", "proto1.7"])
def make_session(request, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # DB.__init__ changes the current directory
    os.mkdir("meta")

    def make(coin, first, headers):
        db = DB(SimpleNamespace(coin=coin, db_dir=str(tmp_path), db_engine="leveldb"))
        if not coin.STATIC_BLOCK_HEADERS:
            db.headers_offsets_file.write(0, bytes(8))
            db.fs_update_header_offsets(offset_start=0, height_start=0, headers=headers)
        db.headers_file.write(db.header_offset(first), b"".join(headers))
        db.db_height = first + len(headers) - 1

        async def merkle_proof(cp_height, height):
            return {"branch": [], "root": ""}

        session = object.__new__(coin.SESSIONCLS)  # without a network connection
        session.coin = coin
        session.db = db
        session.protocol_tuple = request.param
        session.bump_cost = lambda cost: None
        session._merkle_proof = merkle_proof
        return session

    return make


@pytest.mark.asyncio
@pytest.mark.parametrize("coin, first, headers", CHAINS, ids=CHAIN_IDS)
@pytest.mark.parametrize("start, count", [(0, 8), (0, 3), (1, 1), (2, 3), (4, 4), (7, 1), (6, 10)])
async def test_headers_are_split_at_their_own_boundaries(make_session, coin, first, headers, start, count):
    session = make_session(coin, first, headers)
    result = await session.phandle_block_headers(first + start, count)
    expected = headers[start:start + count]
    assert result["headers"] == [header.hex() for header in expected]
    assert result["count"] == len(expected)


@pytest.mark.asyncio
@pytest.mark.parametrize("start, count", [(0, 8), (2, 3), (4, 4)])
async def test_auxpow_is_truncated_below_checkpoint(make_session, start, count):
    session = make_session(Namecoin, 0, AUXPOW_HEADERS)
    result = await session.phandle_block_headers(start, count, cp_height=7)
    assert result["headers"] == [header[:80].hex() for header in AUXPOW_HEADERS[start:start + count]]


# Protocols before 1.6 return one hex string, but AuxPoW coins still split the headers to truncate them.
@pytest.mark.asyncio
@pytest.mark.parametrize("make_session", [(1, 4, 1), (1, 5)], ids=["proto1.4.1", "proto1.5"], indirect=True)
@pytest.mark.parametrize("start, count", [(0, 8), (2, 3), (4, 4)])
async def test_auxpow_is_truncated_below_checkpoint_as_hex(make_session, start, count):
    session = make_session(Namecoin, 0, AUXPOW_HEADERS)
    result = await session.phandle_block_headers(start, count, cp_height=7)
    assert result["hex"] == "".join(header[:80].hex() for header in AUXPOW_HEADERS[start:start + count])


# Without a cp_height, protocols before 1.6 get one hex string of the whole headers: nothing is split or truncated.
@pytest.mark.asyncio
@pytest.mark.parametrize("make_session", [(1, 4), (1, 4, 1), (1, 5)],
                         ids=["proto1.4", "proto1.4.1", "proto1.5"], indirect=True)
@pytest.mark.parametrize("coin, first, headers", CHAINS, ids=CHAIN_IDS)
@pytest.mark.parametrize("start, count", [(0, 8), (2, 3), (4, 4)])
async def test_one_hex_string_before_1_6(make_session, coin, first, headers, start, count):
    session = make_session(coin, first, headers)
    result = await session.phandle_block_headers(first + start, count)
    assert "headers" not in result
    assert result["hex"] == b"".join(headers[start:start + count]).hex()
    assert result["count"] == count


# Before protocol 1.4.1, AuxPoW data is not truncated, even below a checkpoint.
@pytest.mark.asyncio
@pytest.mark.parametrize("make_session", [(1, 4)], ids=["proto1.4"], indirect=True)
async def test_auxpow_is_not_truncated_before_1_4_1(make_session):
    session = make_session(Namecoin, 0, AUXPOW_HEADERS)
    result = await session.phandle_block_headers(2, 3, cp_height=7)
    assert result["hex"] == b"".join(AUXPOW_HEADERS[2:5]).hex()


@pytest.mark.asyncio
@pytest.mark.parametrize("coin, first, headers", CHAINS, ids=CHAIN_IDS)
@pytest.mark.parametrize("start, count", [(3, 0), (8, 1), (9, 5), (1000, 5)])
async def test_no_headers_to_return(make_session, coin, first, headers, start, count):
    session = make_session(coin, first, headers)
    result = await session.phandle_block_headers(first + start, count)
    assert result["headers"] == []
    assert result["count"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("coin, first, headers", CHAINS, ids=CHAIN_IDS)
@pytest.mark.parametrize("start, count", [(9, 5), (1000, 5)])
async def test_no_headers_to_return_below_checkpoint(make_session, coin, first, headers, start, count):
    session = make_session(coin, first, headers)
    result = await session.phandle_block_headers(first + start, count, cp_height=first + 7)
    assert result["headers"] == []
    assert result["count"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("make_session", [(1, 4, 1), (1, 5)], ids=["proto1.4.1", "proto1.5"], indirect=True)
@pytest.mark.parametrize("start, count", [(9, 5), (1000, 5)])
async def test_auxpow_no_headers_below_checkpoint_as_hex(make_session, start, count):
    session = make_session(Namecoin, 0, AUXPOW_HEADERS)
    result = await session.phandle_block_headers(start, count, cp_height=7)
    assert result["hex"] == ""
    assert result["count"] == 0

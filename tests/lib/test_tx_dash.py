import pytest

import electrumx.lib.tx_dash as lib_tx_dash
from electrumx.lib.util import pack_varbytes


bfh = bytes.fromhex


V2_TX = (
    '020000000192809f0b234cb850d71d020e678e93f074648ed0df5affd0c46d3bcb177f'
    '9ccf020000008b483045022100c5403bcf86c3ae7b8fd4ca0d1e4df6729cc1af05ff95'
    'd9726b43a64b41dd5d9902207fab615f41871885aa3062fc7d8f8d9d3dcbc2e4867c5d'
    '96dd7a176b99e927924141040baa4271a82c5f1a09a5ea63d763697ca0545b6049c4dd'
    '8e8d099dd91f2da10eb11e829000a82047ac56969fb582433067a21c3171e569d1832c'
    '34fdd793cfc8ffffffff030000000000000000226a20195ce612d20e5284eb78bb28c9'
    'c50d6139b10b77b2d5b2f94711b13162700472bfc53000000000001976a9144a519c63'
    'f985ba5ab8b71bb42f1ecb82a0a0d80788acf6984315000000001976a9148b80536aa3'
    'c460258cda834b86a46787c9a2b0bf88ac00000000')


CB_TX = (
    '0300050001000000000000000000000000000000000000000000000000000000000000'
    '0000ffffffff1303c407040e2f5032506f6f6c2d74444153482fffffffff0448d6a73d'
    '000000001976a914293859173a34194d445c2962b97383e2a93d7cb288ac22fc433e00'
    '0000001976a914bf09c602c6b8f1db246aba5c37ad1cfdcb16b15e88ace9259c000000'
    '00004341047559d13c3f81b1fadbd8dd03e4b5a1c73b05e2b980e00d467aa9440b29c7'
    'de23664dde6428d75cafed22ae4f0d302e26c5c5a5dd4d3e1b796d7281bdc9430f35ac'
    '00000000000000002a6a28be61411c3c79b7fd45923118ba74d340afb248ae2edafe78'
    'c15e2d1aa337c942000000000000000000000000260100c407040076629a6e42fb5191'
    '88f65889fd3ac0201be87aa227462b5643e8bb2ec1d7a82a')

CB_TX_V2 = (
    '0300050001000000000000000000000000000000000000000000000000000000000000'
    '0000ffffffff1303c407040e2f5032506f6f6c2d74444153482fffffffff0448d6a73d'
    '000000001976a914293859173a34194d445c2962b97383e2a93d7cb288ac22fc433e00'
    '0000001976a914bf09c602c6b8f1db246aba5c37ad1cfdcb16b15e88ace9259c000000'
    '00004341047559d13c3f81b1fadbd8dd03e4b5a1c73b05e2b980e00d467aa9440b29c7'
    'de23664dde6428d75cafed22ae4f0d302e26c5c5a5dd4d3e1b796d7281bdc9430f35ac'
    '00000000000000002a6a28be61411c3c79b7fd45923118ba74d340afb248ae2edafe78'
    'c15e2d1aa337c942000000000000000000000000460200c407040076629a6e42fb5191'
    '88f65889fd3ac0201be87aa227462b5643e8bb2ec1d7a82a76629a6e42fb519188f658'
    '89fd3ac0201be87aa227462b5643e8bb2ec1d7a82a')

CB_TX_V3 = (
    '0300050001000000000000000000000000000000000000000000000000000000000000'
    '0000ffffffff06035cbe0d0101ffffffff0397f4e127000000001976a914c69a0bda7d'
    'aaae481be8def95e5f347a1d00a4b488ac94196f1600000000016a4dd5632500000000'
    '1976a914c69a0bda7daaae481be8def95e5f347a1d00a4b488ac00000000af03005cbe'
    '0d003c7a25cd3258d4141c1aca784232f28b92f94221c1d6add1c7221ebecffd201297'
    '52cf4e10c95caefd2972782eb6ab4bc64170c148c9f32191be3f09d546a5e500b097da'
    'dbd9741dabd85bec96ed8421499ec37aeb0ec48ff25c2a994a47e030ef1c5758bf1918'
    'e4fd04c9f7b149df160800a9fdbf08311b93484e545a876e81e3408a4c8358f11ce2c9'
    'c01206c39122875f9dbfea67e8953da4e63a1cd8551dfc94196f1600000000')


PRO_REG_TX = (
    '030001000335f1c2ca44a1eb72e59f589df2852caacba39b7c0a5e61967f6b71d7a763'
    '3153000000006b483045022100b2d457bbe855abc365a7db9c8014ea106fdb6dae6327'
    '927fe81dfbdecf032b260220262e7e6c28899cd741db55c2e2ec35ed849cf99e78e36a'
    '70c2ec3dac3c2ef60a012102500859b69a4cad6cfe4cf6b606be25b367c562b3be9a24'
    'b06d60c7047ee18fa2feffffff473ac70b52b2260aa0e4bec818c5a8c71d37a1b17430'
    '75823c8e572ad71938b0000000006b483045022100fa4d57cdeb61f8ff1298fdc40256'
    'c68dfce320d44f584494c0a53233ddbe30a702206a50aaa245a6097d06c790fb1d7a37'
    'ced1622299c0aa93ebc018f1590d0eb15c012103f273126b24f755ab7e41311d03d545'
    '590c162ea179421c5e18271c57de1a1635feffffff4de1afa0a321bc88c34978d4eeba'
    '739256b86f8d8cdf47651b6f60e451f0a3de000000006a47304402202c4c5c48ac1d37'
    '9f6da8143664072d6545d64691ce4738e026adf80c9afab24f022053804b4166a342da'
    '38c538757680bebdc7785ce8c18a817fb3014fdaeec6d3bb0121028e99f6bc86489a43'
    'f953b2f0b046666efd7f7ad44da30f62ed5d32921556f8c5feffffff01c7430f000000'
    '00001976a914c1de5f0587dc39112a28644904b0f3ed3298a6ed88ac00000000fd1201'
    '0100000000004de1afa0a321bc88c34978d4eeba739256b86f8d8cdf47651b6f60e451'
    'f0a3de0100000000000000000000000000ffff12ca34aa752f2b3edeed6842db1f59cf'
    '35de1ab5721094f049d000ab986c589053b3f3bd720724e75e18581afdca54bce80d14'
    '750b1bcf9202158fe6c596ce8391815265747bd4a2009e2b3edeed6842db1f59cf35de'
    '1ab5721094f049d000001976a9149bf5948b901a1e3e54e42c6e10496a17cd4067e088'
    'ac54d046585434668b4ee664c597864248b8a6aac33a7b2f4fcd1cc1b5da474a8a411f'
    'c1617ae83406c92a9132f14f9fff1487f2890f401e776fdddd639bc5055c456268cf74'
    '97400d3196109c8cd31b94732caf6937d63de81d9a5be4db5beb83f9aa')


PRO_REG_TX_V2 = (
    '03000100013d7f654493ff3c9e7ea26c326f435e72cf1ba88d687dd7532d686760221e'
    '0b27010000006a473044022076fbc6187b0e966faa4ebc6b06414317e1c1af11ca0a57'
    '4dace4b03abec1bec00220466d7d2d1adf396b8df5a8cc6afd064bd984e3676bd93f55'
    '4d1c7bfeeb67591f0121026d1a91dea1a6d6fcd9d998212c0914a903197bc3f39d4065'
    'c01857b6d379a8dcfeffffff010adff505000000001976a914beedf8a3a2f385046e11'
    'ac4606f42bec505d4e6888ac00000000fd2a010200010000003d7f654493ff3c9e7ea2'
    '6c326f435e72cf1ba88d687dd7532d686760221e0b2702000000000000000000000000'
    '00ffff7f0000012afd6cfacb0f86aa7f86200512b346504952b2ecdca2b3c39049cc46'
    'a565e8f2e91c9ec68b58379b99c506f6701e7bd5c8864d8954480abaa2c4ea53af9f31'
    'd60155e3df936a69e6f2b2014e943402adfdc16d8785971bd4ef4bf4011976a914d4bd'
    '717bc0ff02c9aa34cd72fcd73989f68d941288acdcc55e86aaad9f59533a5cca568bad'
    'bc04aa68e81ac61d5e2fa5ac732714c4b70319c63d1bf01d6893b01d1bef62f08f79d9'
    '6816622b632b411f8f268e41905bab8ad36115f1fdff74ce05bc53688a529fd93b797f'
    '4850c8250d73315814b8973b35d8633326269564b2ffb1469c806c8110ac9e0810aa52'
    '2f14')


PRO_UP_SERV_TX = (
    '03000200010931c6b0ad7ce07f3c8aefeeb78e246a4fe6872bbf08ab6e4eb6a7b69acd'
    '64a6010000006b483045022100a2feb698c43c752738fabea281b7e9e5a3aa648a4c54'
    '1171e06d7c372db92c65022061c1ec3c92f2e76bb7fb1b548d854f19a41e6421267231'
    '74150412caf3e98e9601210293360bf2a2e810673412bc6e8e0e358f3fb7bdbe9a667b'
    '3d0103f761cc69a211feffffff0189fa433e000000001976a914551ab8ca96a9142217'
    '4d22769c3a4f90b2dcd0de88ac00000000ce01003c6dca244f49f19d3f09889753ffff'
    '1fec5bb8f9f5bd5bc09dabd999da21198f00000000000000000000ffff5fb735802711'
    '1976a91421851058431a7d722e8e8dd9509e7f2b8e7042ec88acefcfe3d578914bb48c'
    '6bd71b3459d384e4237446d521c9e2c6b6fcf019b5aafc99443fe14f644cfa47086e88'
    '97cf7b546a67723d4a8ec5353a82f962a96ec3cea328343b647aace2897d6eddd0b8c8'
    'ee0f2e56f6733aed2e9f0006caafa6fc21c18a013c619d6e37af8d2f0985e3b769abc3'
    '8ffa60e46c365a38d9fa0d44fd62')


PRO_UP_SERV_TX_V2 = (
    '0300020001e3afeff168a2977a303f87d9a42ec7fc6f1e8fa814b11ea1088eadaea500'
    '51fd010000006a4730440220349326adf8f022189798cbe4eddfcff06405c3fe9fe28d'
    '701e0e1ef6cba8d100022018e64ce0bf5cca3b61a69909f54159ef3e87ca3b5103e587'
    '289f1f6150e1c3ed01210321a9da59a58b786f41ad7e012f52d229f125afcc25636e62'
    '00cc7d848129fe56feffffff014edff505000000001976a914633bb62fc65f43091ae6'
    'c319b7e4a85f10586b4588ac00000000e802000100d299fbe08bae8863e482ed70c4c0'
    '78ff0cbf05204f934ecf0fc114c6bdbd03d200000000000000000000ffff7f0000012a'
    'fd1976a914b7f5148c7f8b29370255b655be5ae9c7404b18c188ac4d3c4a39662eff4c'
    'b7bb00531b9048a81a9500cee046693a893ac928a46fb210af1bf741032fdf87ac1153'
    'dea88c0039a390fdf21f622062a4b4d6df357b3331924cb20e290979d3586b7a2c26b7'
    '95f9bd347374bb9d1cdb392ef265fa9255d7b2b5cb66251ce2ed01ce6a80ddb1d63a10'
    '982212a3b3ff35e6b682bbb32c889e88369a489447177867b8a1de78efa75cf9cf93ea'
    'd3113650')


PRO_UP_REG_TX = (
    '0300030001f8f9a27ca1c727fb971d45983c9a08a0bbd76753f8eb7913130c72d94218'
    '8d32000000006a47304402205d530dc4e9e34b44fdf58f06fff0c225d80490be2861ad'
    '7fe5fed7e62b48053b022052a78b5beaccc468b7fdb80e47090cb54c351aa9aa82fa7e'
    '9b15b82d53b5f15a0121028106cde1660d2bfcc11231dfb1a05b60ded262d59e5e021a'
    'a3a814234013f4e9feffffff01c60c0000000000001976a91452a23d803da188cca952'
    'f9b7bc94c47c6fd1468a88ac00000000e40100aeb817f94b8e699b58130a53d2fbe98d'
    '5519c2abe3b15e6f36c9abeb32e4dcce00001061eb559a64427ad239830742ef59591c'
    'dbbdffda7d3f5e7a2d95b9607ad80e389191e44c59ea5987b85e6d0e3eb527b9e198fa'
    '7a745913c9278ec993d4472a95dac4251976a914eebbacffff3a55437803e0efb68a7d'
    '591e0409d188ac0eb0067e6ccdd2acb96e7279113702218f3f0ab6f2287e14c11c5be6'
    'f2051d5a4120cb00124d838b02207097048cb668244cd79df825eb2d4d211fd2c4604c'
    '18b30e1ae9bb654787144d16856676efff180889f05b5c9121a483b4ae3f0ea0ff3faf')


PRO_UP_REV_TX = (
    '030004000100366cd80169116da28e387413e8e3660a7aedd65002b320d0bd165eea8e'
    'ba52000000006a4730440220043a639f4554842f38253c75d066e70098ef02b141d5ff'
    'dea9fc408d307fce1202205d5d779f416fbc431847d19d83ae90c4036cf9925d3c4852'
    'cdd5df25d5843a48012102688d37c6d08a236d7952cdbc310dcb344ddae8b02e028720'
    '1e79fd774509e8abfeffffff01570b0000000000001976a91490c5ce9d8bfefe3526d8'
    '538cd0ed5e5d472c992a88ac00000000a40100b67ffbbd095de31ea38446754b6bf251'
    '287936d2881d58b7c4efae0b54c75e9f0000eb073521b60306717f1d4feb3e9022f886'
    'b97bf981137684716a7d3d7e45b7fe83f4bb5530f7c5954e8b1ad50a74a9e1d65dcdcb'
    'e4acb8cbe3671abc7911e8c3954856c4da7e5fd242f2e4f5546f08d90849245bc593d1'
    '605654e1a99cd0a79e9729799742c48d4920044666ad25a85fd093559c43e4900e634c'
    '371b9b8d89ba')


UNKNOWN_SPEC_TX = (
    '0300bb00010931c6b0ad7ce07f3c8aefeeb78e246a4fe6872bbf08ab6e4eb6a7b69acd'
    '64a6010000006b483045022100a2feb698c43c752738fabea281b7e9e5a3aa648a4c54'
    '1171e06d7c372db92c65022061c1ec3c92f2e76bb7fb1b548d854f19a41e6421267231'
    '74150412caf3e98e9601210293360bf2a2e810673412bc6e8e0e358f3fb7bdbe9a667b'
    '3d0103f761cc69a211feffffff0189fa433e000000001976a914551ab8ca96a9142217'
    '4d22769c3a4f90b2dcd0de88ac00000000aa0100d384e42374e8abfeffffff01570b00'
    '0000a40100b67ffbbd095de31ea3844675af3e98e9601210293360bf2a2e810673412b'
    'c6e8e0e358f3fb7bdbe9a12bc6e8e0e358f3fb7bdbe9a62bc6e8e0e358f3fb7bdbe9a6'
    '67b3d0103f761caf3e98e9601210293360bf2a2e810673412bc6e8e0e358f3fb7bdbe9'
    'a667b3d0103f761caf3e98e9601210293360bf2a2e810673412bc6e8e0e358f3fb7bdb'
    'e9a667b3d0103f761cabcdefab')


WRONG_SPEC_TX = (  # Tx version < 3
    '0200bb00010931c6b0ad7ce07f3c8aefeeb78e246a4fe6872bbf08ab6e4eb6a7b69acd'
    '64a6010000006b483045022100a2feb698c43c752738fabea281b7e9e5a3aa648a4c54'
    '1171e06d7c372db92c65022061c1ec3c92f2e76bb7fb1b548d854f19a41e6421267231'
    '74150412caf3e98e9601210293360bf2a2e810673412bc6e8e0e358f3fb7bdbe9a667b'
    '3d0103f761cc69a211feffffff0189fa433e000000001976a914551ab8ca96a9142217'
    '4d22769c3a4f90b2dcd0de88ac00000000')


def test_dash_v2_tx():
    test = bfh(V2_TX)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.version == 2
    assert tx.tx_type == 0
    assert tx.extra_payload == b''
    ser = tx.serialize()
    assert ser == test


def test_dash_tx_cb_tx():
    test = bfh(CB_TX)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.version == 3
    assert tx.tx_type == 5
    extra = tx.extra_payload
    assert extra.version == 1
    assert extra.height == 264132
    assert len(extra.merkleRootMNList) == 32
    assert extra.merkleRootMNList == bfh(
        '76629a6e42fb519188f65889fd3ac0201be87aa227462b5643e8bb2ec1d7a82a')
    ser = tx.serialize()
    assert ser == test


def test_dash_tx_cb_tx_v2():
    test = bfh(CB_TX_V2)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.version == 3
    assert tx.tx_type == 5
    extra = tx.extra_payload
    assert extra.version == 2
    assert extra.height == 264132
    assert len(extra.merkleRootMNList) == 32
    assert extra.merkleRootMNList == bfh(
        '76629a6e42fb519188f65889fd3ac0201be87aa227462b5643e8bb2ec1d7a82a')
    assert len(extra.merkleRootQuorums) == 32
    assert extra.merkleRootQuorums == bfh(
        '76629a6e42fb519188f65889fd3ac0201be87aa227462b5643e8bb2ec1d7a82a')
    ser = tx.serialize()
    assert ser == test


def test_dash_tx_cb_tx_v3():
    test = bfh(CB_TX_V3)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.version == 3
    assert tx.tx_type == 5
    extra = tx.extra_payload
    assert extra.version == 3
    assert extra.height == 900700
    assert len(extra.merkleRootMNList) == 32
    assert extra.merkleRootMNList == bfh(
        '3c7a25cd3258d4141c1aca784232f28b92f94221c1d6add1c7221ebecffd2012')
    assert len(extra.merkleRootQuorums) == 32
    assert extra.merkleRootQuorums == bfh(
        '9752cf4e10c95caefd2972782eb6ab4bc64170c148c9f32191be3f09d546a5e5')
    assert extra.bestCLHeightDiff == 0
    assert len(extra.bestCLSignature) == 96
    assert extra.bestCLSignature == bfh(
        'b097dadbd9741dabd85bec96ed8421499ec37aeb0ec48ff25c2a994a47e030ef'
        '1c5758bf1918e4fd04c9f7b149df160800a9fdbf08311b93484e545a876e81e3'
        '408a4c8358f11ce2c9c01206c39122875f9dbfea67e8953da4e63a1cd8551dfc')
    assert extra.assetLockedAmount == 376379796
    ser = tx.serialize()
    assert ser == test


def test_dash_tx_pro_reg_tx():
    test = bfh(PRO_REG_TX)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.version == 3
    assert tx.tx_type == 1
    extra = tx.extra_payload
    assert extra.version == 1
    assert extra.type == 0
    assert extra.mode == 0
    assert len(extra.collateralOutpoint.hash) == 32
    assert extra.collateralOutpoint.hash == bfh(
        '4de1afa0a321bc88c34978d4eeba739256b86f8d8cdf47651b6f60e451f0a3de')
    assert extra.collateralOutpoint.index == 1
    assert len(extra.ipAddress) == 16
    assert extra.ipAddress == bfh('00000000000000000000ffff12ca34aa')
    assert extra.port == 29999
    assert len(extra.KeyIdOwner) == 20
    assert extra.KeyIdOwner == bfh(
        '2b3edeed6842db1f59cf35de1ab5721094f049d0')
    assert len(extra.PubKeyOperator) == 48
    assert extra.PubKeyOperator == bfh(
        '00ab986c589053b3f3bd720724e75e18581afdca54bce80d14750b1bcf920215'
        '8fe6c596ce8391815265747bd4a2009e')
    assert len(extra.KeyIdVoting) == 20
    assert extra.KeyIdVoting == bfh(
        '2b3edeed6842db1f59cf35de1ab5721094f049d0')
    assert extra.operatorReward == 0
    assert extra.scriptPayout == bfh(
        '76a9149bf5948b901a1e3e54e42c6e10496a17cd4067e088ac')
    assert len(extra.inputsHash) == 32
    assert extra.inputsHash == bfh(
        '54d046585434668b4ee664c597864248b8a6aac33a7b2f4fcd1cc1b5da474a8a')
    assert extra.payloadSig == bfh(
        '1fc1617ae83406c92a9132f14f9fff1487f2890f401e776fdddd639bc505'
        '5c456268cf7497400d3196109c8cd31b94732caf6937d63de81d9a5be4db'
        '5beb83f9aa')
    ser = tx.serialize()
    assert ser == test

def test_dash_tx_pro_reg_tx_v2():
    test = bfh(PRO_REG_TX_V2)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.version == 3
    assert tx.tx_type == 1
    extra = tx.extra_payload
    assert extra.version == 2
    assert extra.type == 1
    assert extra.mode == 0
    assert len(extra.collateralOutpoint.hash) == 32
    assert extra.collateralOutpoint.hash == bfh(
        '3d7f654493ff3c9e7ea26c326f435e72cf1ba88d687dd7532d686760221e0b27')
    assert extra.collateralOutpoint.index == 2
    assert len(extra.ipAddress) == 16
    assert extra.ipAddress == bfh('00000000000000000000ffff7f000001')
    assert extra.port == 11005
    assert len(extra.KeyIdOwner) == 20
    assert extra.KeyIdOwner == bfh(
        '6cfacb0f86aa7f86200512b346504952b2ecdca2')
    assert len(extra.PubKeyOperator) == 48
    assert extra.PubKeyOperator == bfh(
        'b3c39049cc46a565e8f2e91c9ec68b58379b99c506f6701e7bd5c8864d895448'
        '0abaa2c4ea53af9f31d60155e3df936a')
    assert len(extra.KeyIdVoting) == 20
    assert extra.KeyIdVoting == bfh(
        '69e6f2b2014e943402adfdc16d8785971bd4ef4b')
    assert extra.operatorReward == 500
    assert extra.scriptPayout == bfh(
        '76a914d4bd717bc0ff02c9aa34cd72fcd73989f68d941288ac')
    assert len(extra.inputsHash) == 32
    assert extra.inputsHash == bfh(
        'dcc55e86aaad9f59533a5cca568badbc04aa68e81ac61d5e2fa5ac732714c4b7')
    assert len(extra.platformNodeID) == 20
    assert extra.platformNodeID == bfh(
        '0319c63d1bf01d6893b01d1bef62f08f79d96816')
    assert extra.platformP2PPort == 11106
    assert extra.platformHTTPPort == 11107
    assert extra.payloadSig == bfh(
        '1f8f268e41905bab8ad36115f1fdff74ce05bc53688a529fd93b797f4850'
        'c8250d73315814b8973b35d8633326269564b2ffb1469c806c8110ac9e08'
        '10aa522f14')
    ser = tx.serialize()
    assert ser == test


def test_dash_tx_pro_up_serv_tx():
    test = bfh(PRO_UP_SERV_TX)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.version == 3
    assert tx.tx_type == 2
    extra = tx.extra_payload
    assert extra.version == 1
    assert len(extra.proTxHash) == 32
    assert extra.proTxHash == bfh(
        '3c6dca244f49f19d3f09889753ffff1fec5bb8f9f5bd5bc09dabd999da21198f')
    assert len(extra.ipAddress) == 16
    assert extra.ipAddress == bfh('00000000000000000000ffff5fb73580')
    assert extra.port == 10001
    assert extra.scriptOperatorPayout == bfh(
        '76a91421851058431a7d722e8e8dd9509e7f2b8e7042ec88ac')
    assert len(extra.inputsHash) == 32
    assert extra.inputsHash == bfh(
        'efcfe3d578914bb48c6bd71b3459d384e4237446d521c9e2c6'
        'b6fcf019b5aafc')
    assert len(extra.payloadSig) == 96
    assert extra.payloadSig == bfh(
        '99443fe14f644cfa47086e8897cf7b546a67723d4a8ec5353a82f962a96e'
        'c3cea328343b647aace2897d6eddd0b8c8ee0f2e56f6733aed2e9f0006ca'
        'afa6fc21c18a013c619d6e37af8d2f0985e3b769abc38ffa60e46c365a38'
        'd9fa0d44fd62')
    ser = tx.serialize()
    assert ser == test


def test_dash_tx_pro_up_serv_tx_v2():
    test = bfh(PRO_UP_SERV_TX_V2)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.version == 3
    assert tx.tx_type == 2
    extra = tx.extra_payload
    assert extra.version == 2
    assert len(extra.proTxHash) == 32
    assert extra.proTxHash == bfh(
        'd299fbe08bae8863e482ed70c4c078ff0cbf05204f934ecf0fc114c6bdbd03d2')
    assert len(extra.ipAddress) == 16
    assert extra.ipAddress == bfh('00000000000000000000ffff7f000001')
    assert extra.port == 11005
    assert extra.scriptOperatorPayout == bfh(
        '76a914b7f5148c7f8b29370255b655be5ae9c7404b18c188ac')
    assert len(extra.inputsHash) == 32
    assert extra.inputsHash == bfh(
        '4d3c4a39662eff4cb7bb00531b9048a81a9500cee046693a89'
        '3ac928a46fb210')
    assert len(extra.platformNodeID) == 20
    assert extra.platformNodeID == bfh(
        'af1bf741032fdf87ac1153dea88c0039a390fdf2')
    assert extra.platformP2PPort == 25119
    assert extra.platformHTTPPort == 25120
    assert len(extra.payloadSig) == 96
    assert extra.payloadSig == bfh(
        'a4b4d6df357b3331924cb20e290979d3586b7a2c26b795f9bd347374bb9d'
        '1cdb392ef265fa9255d7b2b5cb66251ce2ed01ce6a80ddb1d63a10982212'
        'a3b3ff35e6b682bbb32c889e88369a489447177867b8a1de78efa75cf9cf'
        '93ead3113650')
    ser = tx.serialize()
    assert ser == test


def test_dash_tx_pro_up_reg_tx():
    test = bfh(PRO_UP_REG_TX)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.version == 3
    assert tx.tx_type == 3
    extra = tx.extra_payload
    assert extra.version == 1
    assert len(extra.proTxHash) == 32
    assert extra.proTxHash == bfh(
        'aeb817f94b8e699b58130a53d2fbe98d5519c2abe3b15e6f36c9abeb32e4dcce')
    assert extra.mode == 0
    assert len(extra.PubKeyOperator) == 48
    assert extra.PubKeyOperator == bfh(
        '1061eb559a64427ad239830742ef59591cdbbdffda7d3f5e7a2d95b9607a'
        'd80e389191e44c59ea5987b85e6d0e3eb527')
    assert len(extra.KeyIdVoting) == 20
    assert extra.KeyIdVoting == bfh(
        'b9e198fa7a745913c9278ec993d4472a95dac425')
    assert extra.scriptPayout == bfh(
        '76a914eebbacffff3a55437803e0efb68a7d591e0409d188ac')
    assert len(extra.inputsHash) == 32
    assert extra.inputsHash == bfh(
        '0eb0067e6ccdd2acb96e7279113702218f3f0ab6f2287e14c11c5be6f2051d5a')
    assert extra.payloadSig == bfh(
        '20cb00124d838b02207097048cb668244cd79df825eb2d4d211fd2c4604c1'
        '8b30e1ae9bb654787144d16856676efff180889f05b5c9121a483b4ae3f0e'
        'a0ff3faf')
    ser = tx.serialize()
    assert ser == test


def test_dash_tx_pro_up_rev_tx():
    test = bfh(PRO_UP_REV_TX)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.version == 3
    assert tx.tx_type == 4
    extra = tx.extra_payload
    assert extra.version == 1
    assert len(extra.proTxHash) == 32
    assert extra.proTxHash == bfh(
        'b67ffbbd095de31ea38446754b6bf251287936d2881d58b7c4efae0b54c75e9f')
    assert extra.reason == 0
    assert len(extra.inputsHash) == 32
    assert extra.inputsHash == bfh(
        'eb073521b60306717f1d4feb3e9022f886b97bf981137684716a7d3d7e45b7fe')
    assert len(extra.payloadSig) == 96
    assert extra.payloadSig == bfh(
        '83f4bb5530f7c5954e8b1ad50a74a9e1d65dcdcbe4acb8cbe3671abc7911'
        'e8c3954856c4da7e5fd242f2e4f5546f08d90849245bc593d1605654e1a9'
        '9cd0a79e9729799742c48d4920044666ad25a85fd093559c43e4900e634c'
        '371b9b8d89ba')
    ser = tx.serialize()
    assert ser == test


def test_dash_tx_unknown_spec_tx():
    test = bfh(UNKNOWN_SPEC_TX)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.version == 3
    assert tx.tx_type == 187
    extra = tx.extra_payload
    assert extra == bfh(
        '0100d384e42374e8abfeffffff01570b000000a40100b67ffbbd095de31e'
        'a3844675af3e98e9601210293360bf2a2e810673412bc6e8e0e358f3fb7b'
        'dbe9a12bc6e8e0e358f3fb7bdbe9a62bc6e8e0e358f3fb7bdbe9a667b3d0'
        '103f761caf3e98e9601210293360bf2a2e810673412bc6e8e0e358f3fb7b'
        'dbe9a667b3d0103f761caf3e98e9601210293360bf2a2e810673412bc6e8'
        'e0e358f3fb7bdbe9a667b3d0103f761cabcdefab')
    ser = tx.serialize()
    assert ser == test


def test_dash_tx_wrong_spec_tx():
    test = bfh(WRONG_SPEC_TX)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.version == 12255234
    assert tx.tx_type == 0
    extra = tx.extra_payload
    assert extra == b''
    ser = tx.serialize()
    assert ser == test


def test_dash_tx_serialize_wrong_tx_type():
    test = bfh(CB_TX)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert tx.tx_type == 5
    tx.tx_type = 4
    assert tx.tx_type == 4
    with pytest.raises(ValueError) as excinfo:
        ser = tx.serialize()
    assert ('Dash tx_type does not conform'
            ' with extra payload class' in str(excinfo.value))


# Coinbase of Dash mainnet block 2,588,544 (CbTx version 4)
CB_TX_V4 = (
    '0300050001000000000000000000000000000000000000000000000000000000000000'
    '0000ffffffff3103807f271b2f5669614254432f4d696e6564206279206e69636b6832'
    '3530302f107d9cc800c1144c01a5541247d5600500ffffffff0324987302000000001976'
    'a914bc89d6071dabc5b4494d303af761a052a5c70d5788ac1b6fc10200000000016a4f'
    '599904000000001976a914d39f6eac0a903c38ca5f3ac6d384f2c3a7fa2b5588ac0000'
    '0000cf0400807f27004cb8a456951d834a070bc0b44511c66d204dd26cac0ba7396e7a'
    '238b1d05f462e51c31f38d9311b821fccc3e04038a362ce8312c1cd9068449f2ab907d'
    '20a0d300aa03f7e606e07e94fc179954994e12b1c1036f76f764992ea4487ea6633404'
    '87da6a7aa926736e889e4b89f2c61f1a1c0436bd293f435fd5d4521ca1237a47ae1c55'
    '06ee1d1c3a78631a04ca558373a53462d5d5ece80add74889e0fe8a095d08ad1b083d4'
    '0800000000000000000000000000000000000000000000000000000000000000000000')

# Asset unlock tx of Dash mainnet block 2,588,554 (payload version 1)
ASSET_UNLOCK_TX = (
    '03000900000128d86427030000001976a91418f4c97d4afbed8e5e02d2850f64f5ffa6'
    '694ddd88ac0000000091011c41000000000000be000000897f2700746d8540ea36f4cf'
    'e04ce87fde921da5d01784b5d688b8d00500000000000000ab1be1579c5592e812e3ed'
    '7c0d078fbd58d65da67ec01508f55e2ea3b3211e0c3d718d3d99639867c9d2b66877d3'
    '4e800ca24157b0261179ee41e2fded59c39bbc64de971af4c1045866a9bc334e91d4f2'
    'aae6ce45675d24a00140e313690c22')


def test_dash_tx_cb_tx_v4():
    test = bfh(CB_TX_V4)
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert deser.cursor == len(test)
    assert tx.version == 3
    assert tx.tx_type == 5
    assert tx.txid_rev[::-1].hex() == (
        'd31a2790214c44313845ab5bdbbf4a36eba2266161631992adbf5486c69de307')
    extra = tx.extra_payload
    assert extra.version == 4
    assert extra.height == 2588544
    assert extra.merkleRootMNList == bfh(
        '4cb8a456951d834a070bc0b44511c66d204dd26cac0ba7396e7a238b1d05f462')
    assert extra.merkleRootQuorums == bfh(
        'e51c31f38d9311b821fccc3e04038a362ce8312c1cd9068449f2ab907d20a0d3')
    assert extra.bestCLHeightDiff == 0
    assert len(extra.bestCLSignature) == 96
    assert extra.assetLockedAmount == 9708835492234
    assert extra.merkleRootAssetUnlocks == bytes(32)
    ser = tx.serialize()
    assert ser == test


# There are no version 3 ProTx payloads and no version 2 asset unlocks in the
# test data above. The payloads of the tests below are put together field
# by field, following the serialization code of Dash Core v24.

def _spec_tx(tx_type, payload_hex):
    '''Return a special tx without inputs and outputs carrying the payload.'''
    payload = bfh(''.join(payload_hex))
    return (bfh('0300') + bytes([tx_type, 0]) + bfh('00' '00' '00000000')
            + pack_varbytes(payload))


def _read_spec_tx(test):
    deser = lib_tx_dash.DeserializerDash(test)
    tx = deser.read_tx()
    assert deser.cursor == len(test)
    assert tx.version == 3
    assert tx.serialize() == test
    return tx


# netInfo with an IPv4 address and a domain as CORE_P2P entries
NET_INFO = (
    '01'                            # version
    '01'                            # number of purposes
    '00'                            # purpose: CORE_P2P
    '02'                            # number of entries
    '01' '01' '04' '01020304' '270f'            # IPv4 1.2.3.4:9999
    '02' '0b' '6578616d706c652e6f7267' '270f'   # example.org:9999
)

# netInfo of an EvoNode: CORE_P2P, PLATFORM_P2P and PLATFORM_HTTPS entries
NET_INFO_EVO = (
    '01'                            # version
    '03'                            # number of purposes
    '00' '01' '01' '01' '04' '01020304' '270f'      # IPv4 1.2.3.4:9999
    '01' '01' '01' '02' '10' + '20010db8' + '00' * 11 + '01' + '6590'   # IPv6
    '02' '01' '02' '0b' '6578616d706c652e6f7267' '01bb'     # example.org:443
)

PAYOUT_1 = '1976a914' + '11' * 20 + '88ac'
PAYOUT_2 = '17a914' + '22' * 20 + '87'


def test_dash_tx_pro_reg_tx_v3():
    test = _spec_tx(1, (
        '0300',                     # version
        '0000',                     # type
        '0000',                     # mode
        'aa' * 32, '01000000',      # collateralOutpoint
        NET_INFO,                   # netInfo
        'bb' * 20,                  # KeyIdOwner
        'cc' * 48,                  # PubKeyOperator
        'dd' * 20,                  # KeyIdVoting
        'f401',                     # operatorReward
        '02',                       # number of payouts
        PAYOUT_1, '7017',           # scriptPayout, reward
        PAYOUT_2, 'a00f',           # scriptPayout, reward
        '00',                       # number of shares
        '00000000',                 # earlyPeriodBlocks
        '0000000000000000',         # earlyPenalty
        'ee' * 32,                  # inputsHash
        '00',                       # payloadSig
    ))
    tx = _read_spec_tx(test)
    assert tx.tx_type == 1
    extra = tx.extra_payload
    assert extra.version == 3
    assert extra.type == 0
    assert extra.mode == 0
    assert extra.collateralOutpoint.hash == bfh('aa' * 32)
    assert extra.collateralOutpoint.index == 1
    assert extra.ipAddress == b''
    assert extra.port == 0
    assert extra.netInfo.version == 1
    assert len(extra.netInfo.entries) == 1
    purpose, entries = extra.netInfo.entries[0]
    assert purpose == 0
    assert len(entries) == 2
    assert entries[0].type == 1
    assert entries[0].network == 1
    assert entries[0].address == bfh('01020304')
    assert entries[0].port == 9999
    assert entries[1].type == 2
    assert entries[1].address == b'example.org'
    assert entries[1].port == 9999
    assert extra.KeyIdOwner == bfh('bb' * 20)
    assert extra.PubKeyOperator == bfh('cc' * 48)
    assert extra.KeyIdVoting == bfh('dd' * 20)
    assert extra.operatorReward == 500
    assert extra.scriptPayout == b''
    assert len(extra.payouts) == 2
    assert extra.payouts[0].scriptPayout == bfh(PAYOUT_1)[1:]
    assert extra.payouts[0].reward == 6000
    assert extra.payouts[1].scriptPayout == bfh(PAYOUT_2)[1:]
    assert extra.payouts[1].reward == 4000
    assert extra.shares == []
    assert extra.joinSigs == []
    assert extra.earlyPeriodBlocks == 0
    assert extra.earlyPenalty == 0
    assert extra.inputsHash == bfh('ee' * 32)
    assert extra.platformNodeID == b''
    assert extra.payloadSig == b''


def test_dash_tx_pro_reg_tx_v3_shared_evo():
    test = _spec_tx(1, (
        '0300',                     # version
        '0100',                     # type
        '0000',                     # mode
        '00' * 32, '00000000',      # collateralOutpoint
        NET_INFO_EVO,               # netInfo
        'bb' * 20,                  # KeyIdOwner
        'cc' * 48,                  # PubKeyOperator
        'dd' * 20,                  # KeyIdVoting
        '0000',                     # operatorReward
        '01',                       # number of payouts
        PAYOUT_1, '1027',           # scriptPayout, reward
        '02',                       # number of shares
        '00e8764817000000', PAYOUT_1, '00', '31' * 20,
        '00b864d945000000', PAYOUT_2, PAYOUT_1, '32' * 20,
        '41' * 65,                  # joinSigs
        '42' * 65,
        '40e20100',                 # earlyPeriodBlocks
        '00e1f50500000000',         # earlyPenalty
        'ee' * 32,                  # inputsHash
        'ab' * 20,                  # platformNodeID
        '41' + '1f' * 65,           # payloadSig
    ))
    tx = _read_spec_tx(test)
    assert tx.tx_type == 1
    extra = tx.extra_payload
    assert extra.version == 3
    assert extra.type == 1
    assert [purpose for purpose, _ in extra.netInfo.entries] == [0, 1, 2]
    ipv6 = extra.netInfo.entries[1][1][0]
    assert ipv6.type == 1
    assert ipv6.network == 2
    assert ipv6.address == bfh('20010db8' + '00' * 11 + '01')
    assert ipv6.port == 26000
    assert extra.netInfo.entries[2][1][0].address == b'example.org'
    assert extra.netInfo.entries[2][1][0].port == 443
    assert len(extra.payouts) == 1
    assert extra.payouts[0].reward == 10000
    assert len(extra.shares) == 2
    assert extra.shares[0].amount == 1000 * 10 ** 8
    assert extra.shares[0].scriptRefund == bfh(PAYOUT_1)[1:]
    assert extra.shares[0].scriptReward == b''
    assert extra.shares[0].KeyIdOwner == bfh('31' * 20)
    assert extra.shares[1].amount == 3000 * 10 ** 8
    assert extra.shares[1].scriptRefund == bfh(PAYOUT_2)[1:]
    assert extra.shares[1].scriptReward == bfh(PAYOUT_1)[1:]
    assert extra.shares[1].KeyIdOwner == bfh('32' * 20)
    assert extra.joinSigs == [bfh('41' * 65), bfh('42' * 65)]
    assert extra.earlyPeriodBlocks == 123456
    assert extra.earlyPenalty == 10 ** 8
    assert extra.inputsHash == bfh('ee' * 32)
    assert extra.platformNodeID == bfh('ab' * 20)
    assert extra.platformP2PPort == 0
    assert extra.platformHTTPPort == 0
    assert extra.payloadSig == bfh('1f' * 65)


def test_dash_tx_pro_up_serv_tx_v3():
    test = _spec_tx(2, (
        '0300',                     # version
        '0000',                     # type
        'aa' * 32,                  # proTxHash
        NET_INFO,                   # netInfo
        '00',                       # scriptOperatorPayout
        'ee' * 32,                  # inputsHash
        '99' * 96,                  # payloadSig
    ))
    tx = _read_spec_tx(test)
    assert tx.tx_type == 2
    extra = tx.extra_payload
    assert extra.version == 3
    assert extra.type == 0
    assert extra.proTxHash == bfh('aa' * 32)
    assert extra.ipAddress == b''
    assert extra.port == 0
    assert len(extra.netInfo.entries[0][1]) == 2
    assert extra.scriptOperatorPayout == b''
    assert extra.inputsHash == bfh('ee' * 32)
    assert extra.platformNodeID == b''
    assert extra.payloadSig == bfh('99' * 96)


def test_dash_tx_pro_up_serv_tx_v3_evo():
    test = _spec_tx(2, (
        '0300',                     # version
        '0100',                     # type
        'aa' * 32,                  # proTxHash
        NET_INFO_EVO,               # netInfo
        PAYOUT_1,                   # scriptOperatorPayout
        'ee' * 32,                  # inputsHash
        'ab' * 20,                  # platformNodeID
        '99' * 96,                  # payloadSig
    ))
    tx = _read_spec_tx(test)
    assert tx.tx_type == 2
    extra = tx.extra_payload
    assert extra.version == 3
    assert extra.type == 1
    assert [purpose for purpose, _ in extra.netInfo.entries] == [0, 1, 2]
    assert extra.scriptOperatorPayout == bfh(PAYOUT_1)[1:]
    assert extra.platformNodeID == bfh('ab' * 20)
    assert extra.platformP2PPort == 0
    assert extra.platformHTTPPort == 0
    assert extra.payloadSig == bfh('99' * 96)


def test_dash_tx_net_info_invalid_entry():
    # an invalid entry is serialized as its type code only
    test = _spec_tx(2, (
        '0300',                     # version
        '0000',                     # type
        'aa' * 32,                  # proTxHash
        '01' '01' '00' '02' 'ff' '01' '01' '04' '01020304' '270f',  # netInfo
        '00',                       # scriptOperatorPayout
        'ee' * 32,                  # inputsHash
        '99' * 96,                  # payloadSig
    ))
    tx = _read_spec_tx(test)
    entries = tx.extra_payload.netInfo.entries[0][1]
    assert [entry.type for entry in entries] == [0xff, 1]
    assert entries[1].port == 9999


def test_dash_tx_pro_up_reg_tx_v3():
    test = _spec_tx(3, (
        '0300',                     # version
        'aa' * 32,                  # proTxHash
        '0000',                     # mode
        'cc' * 48,                  # PubKeyOperator
        'dd' * 20,                  # KeyIdVoting
        '02',                       # number of payouts
        PAYOUT_1, '8813',           # scriptPayout, reward
        PAYOUT_2, '8813',           # scriptPayout, reward
        'ee' * 32,                  # inputsHash
        '41' + '1f' * 65,           # payloadSig
    ))
    tx = _read_spec_tx(test)
    assert tx.tx_type == 3
    extra = tx.extra_payload
    assert extra.version == 3
    assert extra.proTxHash == bfh('aa' * 32)
    assert extra.mode == 0
    assert extra.PubKeyOperator == bfh('cc' * 48)
    assert extra.KeyIdVoting == bfh('dd' * 20)
    assert extra.scriptPayout == b''
    assert [payout.reward for payout in extra.payouts] == [5000, 5000]
    assert extra.payouts[1].scriptPayout == bfh(PAYOUT_2)[1:]
    assert extra.inputsHash == bfh('ee' * 32)
    assert extra.payloadSig == bfh('1f' * 65)


def test_dash_tx_pro_up_rev_tx_v3():
    # version 3 does not change the layout of this payload
    test = _spec_tx(4, (
        '0300',                     # version
        'aa' * 32,                  # proTxHash
        '0100',                     # reason
        'ee' * 32,                  # inputsHash
        '99' * 96,                  # payloadSig
    ))
    tx = _read_spec_tx(test)
    assert tx.tx_type == 4
    extra = tx.extra_payload
    assert extra.version == 3
    assert extra.reason == 1
    assert extra.payloadSig == bfh('99' * 96)


def test_dash_tx_asset_unlock_tx():
    # the txid of a version 1 asset unlock is the hash of the whole tx
    test = bfh(ASSET_UNLOCK_TX)
    tx = _read_spec_tx(test)
    assert tx.tx_type == 9
    assert len(tx.extra_payload) == 145
    assert tx.extra_payload[0] == 1
    assert tx.txid_rev[::-1].hex() == (
        '0fcfbd89a83d2cc75b26cc7cd060b01b4563bafe7ce72d768e1c936a92061a41')
    assert tx.wtxid_rev == tx.txid_rev


def test_dash_tx_asset_unlock_tx_v2():
    # the txid of a version 2 asset unlock does not commit to the quorum
    # signing info, the last 132 bytes of the payload
    test = bytearray(bfh(ASSET_UNLOCK_TX))
    test[-145] = 2
    tx = _read_spec_tx(bytes(test))
    assert tx.tx_type == 9
    assert tx.extra_payload[0] == 2
    assert tx.txid_rev[::-1].hex() == (
        'c91af1f2ccd8ee17125663b3fb89830e762d9b437493b427701a089cbcfc3687')
    assert tx.wtxid_rev == tx.txid_rev
    # a re-signed instance of the same withdrawal has the same txid
    resigned = test[:-132] + bytes(range(132))
    assert _read_spec_tx(bytes(resigned)).txid_rev == tx.txid_rev
    # the rest of the tx is committed to
    test[-140] ^= 1
    assert _read_spec_tx(bytes(test)).txid_rev != tx.txid_rev

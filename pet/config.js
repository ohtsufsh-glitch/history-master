// All lengths are fractions of the room/canvas; times are seconds.
export const CHARACTER = Object.freeze({
  id: 'shiba', base: '../assets/pet/shiba/', canvas: 512, feetRatio: 438 / 512,
  frames: Object.freeze([
    'idle', 'blink', 'walk_1', 'walk_2', 'walk_3', 'walk_4', 'pet_1', 'pet_2',
    'sit', 'sit_blink', 'sleep', 'eat_1', 'eat_2', 'happy',
    'walk_back_1', 'walk_back_2', 'walk_back_3', 'walk_back_4', 'jump_ready', 'jump_air', 'jump_land'
  ])
});
// Weights apply at the end of an idle period. Jump has its own interval.
export const AUTO_ACTIONS = Object.freeze([
  ['sleep', 15], ['sit', 20], ['walk', 40], ['depth', 25]
]);
export const PREVIEW_ACTIONS = Object.freeze(['sit', 'sleep', 'eat', 'happy', 'depth', 'jump']);
export const TIMING = Object.freeze({ wake: .1, sitBlink: .15, depthFps: 6, jumpReady: .1, jumpLand: .1 });
export const DEFAULTS = Object.freeze({
  size: .25, speed: .12, fps: 6, walkMin: 3, walkMax: 6, idleMin: 2, idleMax: 5,
  blinkMin: 3, blinkMax: 6, blinkDuration: .15, breathPeriod: 3, breathStrength: .008,
  bob: .015, pet1: .2, pet2: .8, afterglow: 1, returnViaPet1: false,
  sitMin: 5, sitMax: 10, sleepMin: 10, sleepMax: 20, sleepBreathPeriod: 4.5, sleepBreathStrength: .008,
  eatFps: 4, eatDuration: 3, happyDuration: .65,
  depthRange: .25, farScale: .75, depthSpeed: .28,
  jumpHeight: .15, jumpAir: .5, jumpMin: 15, jumpMax: 30,
  depthFps: 6, walkWeight: 40, depthWeight: 25, sitWeight: 20, sleepWeight: 15, jumpReady: .1, jumpLand: .1,
  mode: 'auto', frame: 'idle', flip: false
});
export const CONTROLS = Object.freeze([
  ['depthFps', '奥向き歩行（fps）', 1, 16, 1],
  ['walkWeight', '左右歩行の選択重み', 0, 100, .5],
  ['depthWeight', '奥行き移動の選択重み', 0, 100, .5],
  ['sitWeight', 'おすわりの選択重み', 0, 100, .5],
  ['sleepWeight', '睡眠の選択重み', 0, 100, .5],
  ['walkMin', '歩行時間・最小（秒）', 1, 20, .5], ['walkMax', '歩行時間・最大（秒）', 1, 30, .5],
  ['idleMin', '待機時間・最小（秒）', .5, 20, .5], ['idleMax', '待機時間・最大（秒）', .5, 30, .5],
  ['jumpReady', 'ジャンプ準備（秒）', .05, .5, .01],
  ['jumpLand', 'ジャンプ着地（秒）', .05, .5, .01],
  ['fps', '歩行フレームレート（fps）', 1, 16, 1],
  ['speed', '歩行速度（部屋幅/秒）', .001, .4, .001],
  ['size', '表示サイズ（部屋幅比）', .1, .7, .01],
  ['bob', '歩行上下動（表示サイズ比）', 0, .05, .001],
  ['breathPeriod', '呼吸周期（秒）', 1, 8, .1],
  ['breathStrength', '呼吸の強さ', 0, .03, .001],
  ['blinkMin', 'まばたき間隔・最小（秒）', .5, 10, .1],
  ['blinkMax', 'まばたき間隔・最大（秒）', .5, 12, .1],
  ['blinkDuration', '閉眼時間（秒）', .05, 1, .01],
  ['pet1', 'pet_1（秒）', .01, 1, .01], ['pet2', 'pet_2（秒）', .01, 2, .01],
  ['afterglow', '余韻（秒）', .1, 3, .1],
  ['sitMin', '座る時間・最小（秒）', 1, 20, .5], ['sitMax', '座る時間・最大（秒）', 1, 30, .5],
  ['sleepMin', '眠る時間・最小（秒）', 1, 120, .5], ['sleepMax', '眠る時間・最大（秒）', 1, 120, .5],
  ['sleepBreathPeriod', '睡眠時の呼吸周期（秒）', 2, 10, .1],
  ['sleepBreathStrength', '睡眠時の呼吸の強さ', 0, .03, .001],
  ['eatFps', '食事フレームレート（fps）', 1, 12, 1], ['eatDuration', '食事の時間（秒）', .5, 10, .1],
  ['happyDuration', '喜びの時間（秒）', .1, 3, .05],
  ['depthRange', '奥行き移動範囲（部屋高比）', .05, .35, .01],
  ['farScale', '最も奥での表示倍率', .5, 1, .01],
  ['depthSpeed', '奥行き速度（移動範囲/秒）', .001, 1, .001],
  ['jumpHeight', 'ジャンプ高さ（表示サイズ比）', 0, .3, .01],
  ['jumpAir', 'ジャンプ滞空時間（秒）', .15, 1.2, .05],
  ['jumpMin', '自動ジャンプ間隔・最小（秒）', 5, 60, 1],
  ['jumpMax', '自動ジャンプ間隔・最大（秒）', 5, 90, 1]
]);

// Approved personality settings (Issue #170); other values retain asset metadata defaults.
export const CHARACTERS = Object.freeze({
  shiba: { ...CHARACTER, name: 'しば犬', settings: {"walkWeight": 60, "depthWeight": 25, "sitWeight": 10, "sleepWeight": 5, "speed": 0.144, "fps": 7, "depthFps": 7, "depthSpeed": 0.336, "walkMin": 4, "walkMax": 7, "idleMin": 1, "idleMax": 3, "sleepMin": 5, "sleepMax": 10, "jumpMin": 6, "jumpMax": 12} },
  sloth: { ...CHARACTER, id: 'sloth', name: 'なまけもの', base: '../assets/pet/sloth/', settings: {"speed": 0.012, "fps": 1, "depthFps": 1, "pet1": 0.24, "pet2": 0.96, "eatFps": 3, "eatDuration": 3.0, "happyDuration": 0.8, "sitMin": 8.0, "sitMax": 15.0, "sleepMin": 7.5, "sleepMax": 20.5, "sleepWeight": 82.5, "jumpReady": 0.15, "jumpAir": 0.8, "jumpLand": 0.3, "jumpHeight": 0.1, "jumpMin": 60, "jumpMax": 90, "walkWeight": 16.5, "depthWeight": 10.5, "sitWeight": 8, "depthSpeed": 0.028, "walkMin": 3, "walkMax": 9, "idleMin": 2, "idleMax": 5}, mouth: {"eat_1": {"x": 403, "y": 294}, "eat_2": {"x": 403, "y": 294}} },
  bear: { ...CHARACTER, id: 'bear', name: 'くま', base: '../assets/pet/bear/', settings: {"speed": 0.102, "fps": 5, "depthFps": 5, "pet1": 0.18, "pet2": 0.72, "eatFps": 4, "eatDuration": 3.0, "happyDuration": 0.65, "sitMin": 5.0, "sitMax": 10.0, "sleepMin": 10, "sleepMax": 20, "sleepWeight": 15, "jumpReady": 0.1, "jumpAir": 0.5, "jumpLand": 0.1, "jumpHeight": 0.15, "jumpMin": 15, "jumpMax": 30, "walkWeight": 40, "depthWeight": 25, "sitWeight": 20, "depthSpeed": 0.28, "walkMin": 3, "walkMax": 6, "idleMin": 2, "idleMax": 5}, mouth: {"eat_1": {"x": 383, "y": 310}, "eat_2": {"x": 383, "y": 310}} },
});
// BEGIN GENERATED PET IMAGE HASHES
export const PET_IMAGE_HASHES = Object.freeze({
  "bear/blink.webp": "40967e300a7a83d77e21c52b3b4def116e8d08d2ed7a7c038fd147239f0bd09e",
  "bear/eat_1.webp": "522fd4e92c9921b8c2e478ec6c283c509321438d9be2d4bb2caf7056a0801cb9",
  "bear/eat_2.webp": "9edc90e6b97d8f24bec2e54a0ac744ed48bc9e60dc76690075f5f9fce2c41a92",
  "bear/happy.webp": "971ba856397bc73a80aaf70cde4eed62ae8d17b127c0ab375cc2764e2567c4e4",
  "bear/idle.webp": "87fa9987b6d0760b92d7f6ed2d06afc4344974ff8adaac7d68095d4ee1ec9037",
  "bear/jump_air.webp": "8d4bc75da37144c4958bee0792efeb197572af5f53b0500b3d36d054d8e9cd13",
  "bear/jump_land.webp": "474422cfe73212fb4124dfd85ec83e300b7e909369c29272cddff7477cfae5df",
  "bear/jump_ready.webp": "188825aa033824717f67140adfa799509a00d8245d017c1d555b9c1f9df8e8a3",
  "bear/pet_1.webp": "3a9d0521db4c89a0dc5a11f418086bb5c4de99a7d5fa2a648c47219d5970c578",
  "bear/pet_2.webp": "fc70a6eb5d0b90f045785957de91a0dc192b9593951246557d24c075f3c8ae9e",
  "bear/sit.webp": "48d57c9094f9e00783c7b82e10e8e83f5b8aabc533374fc155a7312f85b2ef75",
  "bear/sit_blink.webp": "76a2350da6a4e29387a4064b7f6c9827d84b0882f6106dc7616c807cef6715da",
  "bear/sleep.webp": "92e9a31c75f24d7fc6348249f05b2c64f3f31b0b112038d3d6ad9e9dc669492a",
  "bear/walk_1.webp": "31337cb1a7b281169da301a645f3a3cc07c00559b5aeb2970feb4b1f7ebf315d",
  "bear/walk_2.webp": "17faee9a3aa31f9c0cd64505a47d8936364f8ff26ca7ded52b06065ec7174334",
  "bear/walk_3.webp": "2ca2c5bd030202796debf5341128146008577fb8c9a42aae3de761fc27e1bafa",
  "bear/walk_4.webp": "87fa9987b6d0760b92d7f6ed2d06afc4344974ff8adaac7d68095d4ee1ec9037",
  "bear/walk_back_1.webp": "4bda969666dbb9f53c77a9b99d3f483313c4fd25cf1b81468d50e032018705c7",
  "bear/walk_back_2.webp": "a1f2da1db34b375612748fc29d660dd3c82c8d0b298290e6fbfc97f46b74527e",
  "bear/walk_back_3.webp": "640f3bf4b8f2375050bee9dfef45cac4b4ad927c95da348d7b9f05f252fea4bd",
  "bear/walk_back_4.webp": "0bfef1e28a9cf608ac5a712a58eb9791949e9afbad7812cc439ab97b78ece001",
  "shiba/blink.webp": "4d6ddcc8c164c1c0b8b41dd1de54488d33ed6cb3580f38bf3e4a22c4f8d3d275",
  "shiba/eat_1.webp": "bebf368319ac86991e527f4d176b7cd7dd8146a1a06a92c001f2e007a103e517",
  "shiba/eat_2.webp": "a9fc1b227969486ca3988c9f4ed9b086e49344d29d2bc39fd9388d5e96bfab7d",
  "shiba/happy.webp": "95ecf208a29d0711505c60c2f5ee99c2539d27b427a0f131f80f412b6d133cda",
  "shiba/idle.webp": "965fa25b8597cdbcbada6aeb7df6cd11adbb91d30c6c86a840f698079083e980",
  "shiba/jump_air.webp": "3fc69052f6da429bd276f870e32f858ba7c57c50163262de8e25dc3b66d00975",
  "shiba/jump_land.webp": "4b7f008fec4c4851c5131511779f711d11ec9ca798e78dfbf2e98a366a44e76c",
  "shiba/jump_ready.webp": "4dcd3b8ededb1f5438becef3f162457fff3365d2bc735135561a1312fb62d06d",
  "shiba/pet_1.webp": "754e96db2ef88129c84a50d029c261ed7e42783974e86035824aa6d36a98a272",
  "shiba/pet_2.webp": "352d3427d4892317e0cb31036b7735b9ebb6103ed34c404c0b07927d6d1c2d77",
  "shiba/sit.webp": "bb52efde7fd7c20a127dacf97c69430515e152b42b5616fb86a37a2eaae81b5e",
  "shiba/sit_blink.webp": "b88c45a599956412cb8308c9170ca25c2a4a1ebe22e55c520c12dad3d3b8fc2b",
  "shiba/sleep.webp": "9d93fee20a73cc260347d682b5f48d163008c91c7e6d4eb704b7cf522731ef6d",
  "shiba/walk_1.webp": "ea3854bf67ae32ad73869d00ff12ec66d731730340e0c71fd37a60675dcf0115",
  "shiba/walk_2.webp": "f607e3915c6f5fea622fdce5134630a259091e654a937b8521f3ac88f9470dee",
  "shiba/walk_3.webp": "700ae86a951c4cd69f26beecac971a1859e08c8b2932d3a286b42e9bae43a4d8",
  "shiba/walk_4.webp": "5ebcaef8dd39e887336aa50bc5b688800a27469439c4425dd78a2e61f4cda4fd",
  "shiba/walk_back_1.webp": "6c73522ce78bf22bfc41b8092f70d76b67ad70bf346fb56a26b513fdf5158c47",
  "shiba/walk_back_2.webp": "3af4ab85e01e6ab92a5aebed787ce0acccc64c69e65e07784646ee6b01a89136",
  "shiba/walk_back_3.webp": "180c44f9ccc9f0a5d8d03aafa31d28e6c2c99ab3ef7f2608ee3964c9cca30794",
  "shiba/walk_back_4.webp": "0bc06c16809e3ddb80611057c95b6cf9b251ac3b3f1aa3bff179a25f5f5bbd25",
  "sloth/blink.webp": "8c3ba705ac890b3b7797a2599676bf553f2b4914eacf014945a035a41d7e23ed",
  "sloth/eat_1.webp": "d30aed5717fea0a2b96cd7914c03d165232695d8f68268ea05005fcf8f287178",
  "sloth/eat_2.webp": "ef566d60d775e0f2d34485f7fe0ed84fa84df3908da782faec7d8917739206c1",
  "sloth/happy.webp": "d5b810b849f5107b78b754cc8d7766e39ddc803e54a663d73cf6e2c1d8c9b7e9",
  "sloth/idle.webp": "5768237ee9d3eb9011ab0e1442ff7a87e8338324c1253e47ef820746972c3393",
  "sloth/jump_air.webp": "5be4509b0533e56ace59f3e1b454e41a44b746b337007e758d6a57731e90f8ba",
  "sloth/jump_land.webp": "3e32e15dc4481a72c3c5b2c8c69f04e1830c9a5feab04b010c7bd58bdd578e76",
  "sloth/jump_ready.webp": "0084ad12a0ca9dcfb8cf9722cbf2062730dbbb978549a1b84d7844ed1cd2c533",
  "sloth/pet_1.webp": "7eb8e6636c13839f127f1eb97b81a47b46da8c04881e2abdc04f19db64bf81fc",
  "sloth/pet_2.webp": "c7a09a004ba1472baa6a60eb717e31de4abc78e33d1b13706df02f3283c00e0b",
  "sloth/sit.webp": "5c05d9dc4f3555a6c5944b8d23c98db08fd07063c46627c36ff68ed8d98d582c",
  "sloth/sit_blink.webp": "030674b1d69f63cd91cabb067f3785441353a572dc98e4f8d187fd20f2845757",
  "sloth/sleep.webp": "f462a2debb42035dade564dc72054f04fd2ac271c64e7830d1f2566039428a1b",
  "sloth/walk_1.webp": "cd3428c90d43de430dd23f23f84880ab27aa446a36661fb5debd9b8850aa48e4",
  "sloth/walk_2.webp": "596fa6ea5edae23bbfdb5f6316ecc3c49ecea0559d65e1f1fb4aade66c5fce77",
  "sloth/walk_3.webp": "19ad34329024e68659e67a9fa6136ebb2b0e0696de4d7383c8c6c6f8ac6b3167",
  "sloth/walk_4.webp": "8d6209239fd6b0cd465970e5967b25ad501eaf0bf2bb63eb6e18cf6f317c6280",
  "sloth/walk_back_1.webp": "fab7c129976f60a5c2270884c6a7b8abdd0b15fb851edf71f83b4fa0fe6a134e",
  "sloth/walk_back_2.webp": "26bf88ff7c3b8460c04c5a7bd260722b3d0b56ce2c549220b9ec84ade273fa96",
  "sloth/walk_back_3.webp": "9c058e5d08ebfc84879342370350e1cef604ec27872c0b3a100e08a98463f0d6",
  "sloth/walk_back_4.webp": "530d70781c44d38f27615ff2320d0ee13d211d3a719f65801f2ca85f9270cbc9"
});
// END GENERATED PET IMAGE HASHES

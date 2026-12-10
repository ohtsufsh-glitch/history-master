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
  "bear/blink.webp": "5bd36825379f4203f3d6623812f14daff3fb0115046a7069d8b0228caf8b3b4e",
  "bear/eat_1.webp": "05487ee504a9a5bcbf87cf9e53791372881daeee5b0d0c712a90258acab05e5b",
  "bear/eat_2.webp": "62b724e8144d29773e70e945cbd53725f5044e9615c8978b7f3c9510d574e5d6",
  "bear/happy.webp": "64c959f0bf766856c1b23efd7ea3dddd5f92be39a658cffc8095f17c0bafa59a",
  "bear/idle.webp": "aee06c9f401862d161be1b92be0afb954adf326b4bf285cc2c1a68fa7cd861bc",
  "bear/jump_air.webp": "1d7adc355e9974744901c3d3a646d5502bffd21b2ae0eb19360a42479f05d3fc",
  "bear/jump_land.webp": "b02100e7300ac00b5a6964a15a1ef363f41ee63e96f62c1b045d1e25f1889d3b",
  "bear/jump_ready.webp": "a83a4495c2d19c970b85d8c5c6c7d97b77be1b55dbfc7a78ddb896ad0b159f54",
  "bear/pet_1.webp": "44e06ce5e1dd0738a5a0e7cc4b6cda62d499e4be707ec1a0b6169f5312108bc0",
  "bear/pet_2.webp": "5fa7849f394a822c5b13491d8016d5fc1ff6977ebd6aac3e80be82fba3cfcc79",
  "bear/sit.webp": "cbe92f0152c6b5142d859f8a267837ca2ae466202ef754f23db39a1c002836a6",
  "bear/sit_blink.webp": "3496c2f867fdfb74b07527052043778ecad1450c1da741634e33fb99dcfb2379",
  "bear/sleep.webp": "f0b0ba53877e149471511b283ed5f0c25bcb2d575ae919cfbbc900eb5152cdc1",
  "bear/walk_1.webp": "73a7cec8998c9781ba55528c9bda643529369b3df6777f442a4cf19af6e2566d",
  "bear/walk_2.webp": "78a1b8f2258621847a460db9792002a1fdd1040094a80364b94d41a731bbaf6a",
  "bear/walk_3.webp": "dca9c9fadcbdadc366a40feaac42e9781266c49ac1a8e7bcc8cc72f2e09720b4",
  "bear/walk_4.webp": "aee06c9f401862d161be1b92be0afb954adf326b4bf285cc2c1a68fa7cd861bc",
  "bear/walk_back_1.webp": "6908a725ad911fe1b6cd1df68ee1b7f63616657e3c1f81712c5999b00bd3c3e0",
  "bear/walk_back_2.webp": "52054c20ffed9924fec49ed357912d941125eb570d048a369503917707734613",
  "bear/walk_back_3.webp": "0e658d5de67b96ed44adca275da7ce63cd14377b7b1ea0320dc58696c3d3d552",
  "bear/walk_back_4.webp": "5781051ac4fb912088c1067b716c049ae8510205f89d41950ea27e41871f4201",
  "shiba/blink.webp": "db3504f0def22f1e03dfd04e9b6e9af3a022c527774b2e36a1a5b20f8ef4ebd8",
  "shiba/eat_1.webp": "db2d512f0d9c384824b5bc53e9f7c3d18c15ba850199d6f01e53462801f5cb28",
  "shiba/eat_2.webp": "91b4c5e340ea5a3cd1f7a478c6352c4e1c52390dbd79003cf6faec467a5af57f",
  "shiba/happy.webp": "cc205b37ba785836ba357a92bef68f90b0d25c15a3793efec8b2b78d0653dfb2",
  "shiba/idle.webp": "f3be88177d53012f460b7efffcabe8743fe3e26706683626f3a3347d98db62b1",
  "shiba/jump_air.webp": "b58a03feaa133428e2cfa965086b93e0177ee3f48725ea1afecb2ef0dd83e7a9",
  "shiba/jump_land.webp": "bdaa3bb12bcfbd7e9cea5d9db7704ef6e271dac011952e0f56dadcaa1a5d5c8d",
  "shiba/jump_ready.webp": "f7f42eeb3c72908f9218a0392b7470f022c78f3055a3d2f4ebc42bfd1d023456",
  "shiba/pet_1.webp": "39a9b222ab24378e252d16e31e2450528b606faf8ca9930198e2b6cf118313b2",
  "shiba/pet_2.webp": "f565d20880d69f85fee7320c9010ce17ea2903543a161969d682a1aa0b666107",
  "shiba/sit.webp": "76211abf5c3a7d405afa57ff722aa35e93c494962d19e2ca66f940ea6d304f2b",
  "shiba/sit_blink.webp": "f0952da78f142bb71ab14ee64a55d3c67a3c5fe74795540023514272c6a0e6c7",
  "shiba/sleep.webp": "90cd7208f8a961e820d1e4c9cb53d069d913e1b4442f8bbc9833c6a62530041e",
  "shiba/walk_1.webp": "7debbc81ea4b3943c60cd80c82bea32fa9fbf126b6d814b6d70a928587f7f9cf",
  "shiba/walk_2.webp": "cc243f2379409fa052e638403d6a99f16ee6c78022c38b5c6d7c2be210b9a61d",
  "shiba/walk_3.webp": "32f4af3f4f3d34de40fe27cebb12972797706b7cd334de9a72c0d6b356138a66",
  "shiba/walk_4.webp": "511a7408b653eb6b69b1c8916f0be26934f7dd322a03857c8d659b3b71390f72",
  "shiba/walk_back_1.webp": "5ac154f93fbbe5093ddb6d99a46c372825da296937cba5b563969a2575f3dd39",
  "shiba/walk_back_2.webp": "029c8a4d462d6f672327a3174e9679ef9468ee7f65f0580d24b4157cd9e66cc5",
  "shiba/walk_back_3.webp": "41d7660321244a697559a9c89f0478e51da4944a74eab76f0ed73bade25077c7",
  "shiba/walk_back_4.webp": "8c1dfe352345a8a6aa32ad088d954234f2481b4a50d0e93750a86e4cbcbf0010",
  "sloth/blink.webp": "8fb6ffb80e21437db9a050d71c9c00f22d0da6b844523212988b8d7506b6eb14",
  "sloth/eat_1.webp": "dacdbad53011dcbfc9cf7577997a0fdcadf9485e3e170624d0c816fbf72c1205",
  "sloth/eat_2.webp": "54531ee5ece326de5c3be592bbf6cfafbd8c1777911ee207c5927cf37758e603",
  "sloth/happy.webp": "b8b0c882a74e4eb996f368bb3d5a7a8740d51eb6299e41db91a27ea82b2e8f05",
  "sloth/idle.webp": "adf86ad997097581a96306f9f84ac7cb8121cf466ce2fd673ea51a7b658c870e",
  "sloth/jump_air.webp": "6feccd5cda0b2e04e79574c91fb5b50de4a0db2037ab70d6de9a2f07ef435fbf",
  "sloth/jump_land.webp": "bf70260c0035ef5f34065c906fd5f85c5ff6a4bb6edf946383365b1055d17a18",
  "sloth/jump_ready.webp": "ca7b928982543a93c6fef07a70e0f9d952c25c9f2f8114cbdf4b130053b6a4f4",
  "sloth/pet_1.webp": "833aa13e20d30671c370f6624ce080b8f9a27158117a1084862edfb40108405f",
  "sloth/pet_2.webp": "a737a3178b86306c62bca8faf972aa9cf6969e18e71146593e02549278d9bf47",
  "sloth/sit.webp": "8b93c65e0b8a2ef2551bd3b4bf47923374049bfcf8fd8bd59417cf3ec2ca36b6",
  "sloth/sit_blink.webp": "980d591d32508a35d814b0f010842aac9cb5d74ab6a89ebbf9efe41b2b572129",
  "sloth/sleep.webp": "0bf3b408f82503212c9f03e65c1f242c2a660b702194d2bd1f7b2706de769e32",
  "sloth/walk_1.webp": "47ea3b29193ac44a7797ae45aac9d9f9d9b881d060e1ebef9df35a9d59fc35e0",
  "sloth/walk_2.webp": "db0bd75539a7aed0773af07467a0d49d301ac0c4ec4a74dadaf16ef3da5ae410",
  "sloth/walk_3.webp": "d389cab1e392e8ba5950790c518912c1bdbefb2e331b5659857147d3b212821c",
  "sloth/walk_4.webp": "b071bfff557450f77eaf8ecb6292d5c034f9f778da91c3ff3d43340d1b528f18",
  "sloth/walk_back_1.webp": "05bc8f9540eb33f45d7deb7ab562b008e5fc8d3f5ad72a77f2a79336fff41787",
  "sloth/walk_back_2.webp": "72143bfb1de67d40e885ea55f23295312de488c30f041f0ad98114113292af1b",
  "sloth/walk_back_3.webp": "ffc0345b7ac1b8c7b3b47441cf73a2d8b469f3302d5db485c99670af13144b9f",
  "sloth/walk_back_4.webp": "c51256190752517be4349412c1cb120a1d6808d4cb0e5c99e815304e1047e8b1"
});
// END GENERATED PET IMAGE HASHES

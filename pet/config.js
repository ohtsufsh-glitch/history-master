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
  mode: 'auto', frame: 'idle', flip: false
});
export const CONTROLS = Object.freeze([
  ['fps', '歩行フレームレート（fps）', 1, 16, 1],
  ['speed', '歩行速度（部屋幅/秒）', .01, .4, .01],
  ['size', '表示サイズ（部屋幅比）', .1, .7, .01],
  ['bob', '歩行上下動（表示サイズ比）', 0, .05, .001],
  ['breathPeriod', '呼吸周期（秒）', 1, 8, .1],
  ['breathStrength', '呼吸の強さ', 0, .03, .001],
  ['blinkMin', 'まばたき間隔・最小（秒）', .5, 10, .1],
  ['blinkMax', 'まばたき間隔・最大（秒）', .5, 12, .1],
  ['blinkDuration', '閉眼時間（秒）', .05, 1, .01],
  ['pet1', 'pet_1（秒）', .05, 1, .05], ['pet2', 'pet_2（秒）', .1, 2, .1],
  ['afterglow', '余韻（秒）', .1, 3, .1],
  ['sitMin', '座る時間・最小（秒）', 1, 20, .5], ['sitMax', '座る時間・最大（秒）', 1, 30, .5],
  ['sleepMin', '眠る時間・最小（秒）', 1, 30, .5], ['sleepMax', '眠る時間・最大（秒）', 1, 60, .5],
  ['sleepBreathPeriod', '睡眠時の呼吸周期（秒）', 2, 10, .1],
  ['sleepBreathStrength', '睡眠時の呼吸の強さ', 0, .03, .001],
  ['eatFps', '食事フレームレート（fps）', 1, 12, 1], ['eatDuration', '食事の時間（秒）', .5, 10, .1],
  ['happyDuration', '喜びの時間（秒）', .1, 3, .05],
  ['depthRange', '奥行き移動範囲（部屋高比）', .05, .35, .01],
  ['farScale', '最も奥での表示倍率', .5, 1, .01],
  ['depthSpeed', '奥行き速度（移動範囲/秒）', .05, 1, .01],
  ['jumpHeight', 'ジャンプ高さ（表示サイズ比）', 0, .3, .01],
  ['jumpAir', 'ジャンプ滞空時間（秒）', .15, 1.2, .05],
  ['jumpMin', '自動ジャンプ間隔・最小（秒）', 5, 60, 1],
  ['jumpMax', '自動ジャンプ間隔・最大（秒）', 5, 90, 1]
]);

// Only approved artwork is publicly available. Test routes may inject fixtures.
export const CHARACTERS = Object.freeze({ shiba: { ...CHARACTER, name: 'しば犬' } });

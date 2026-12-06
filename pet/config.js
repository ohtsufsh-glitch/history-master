// All lengths are fractions of the room/canvas; times are seconds.
export const CHARACTER = Object.freeze({
  id: 'shiba', base: '../assets/pet/shiba/', canvas: 512, feetRatio: 438 / 512,
  frames: Object.freeze(['idle', 'blink', 'walk_1', 'walk_2', 'walk_3', 'walk_4', 'pet_1', 'pet_2'])
});
export const DEFAULTS = Object.freeze({
  size: .25, speed: .12, fps: 6, walkMin: 3, walkMax: 6, idleMin: 2, idleMax: 5,
  blinkMin: 3, blinkMax: 6, blinkDuration: .15, breathPeriod: 3, breathStrength: .008,
  bob: .015, pet1: .2, pet2: .8, afterglow: 1, returnViaPet1: false,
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
  ['afterglow', '余韻（秒）', .1, 3, .1]
]);

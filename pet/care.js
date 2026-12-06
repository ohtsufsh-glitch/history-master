// Memory-only rules. All times are supplied by the caller (milliseconds).
export const LEVELS = Object.freeze([0, 40, 95, 165, 250, 350, 465, 595, 740, 900]);
export const ITEMS = Object.freeze([
  { id: 'meal', name: '🍚 いつものごはん', kind: 'food', cost: 5, fullness: 30, mood: 0, points: 3 },
  { id: 'snack', name: '🍪 おやつ', kind: 'food', cost: 8, fullness: 20, mood: 15, points: 5 },
  { id: 'feast', name: '🍱 ごちそう', kind: 'food', cost: 15, fullness: 60, mood: 10, points: 8 },
  { id: 'ball', name: '⚽ ボール', kind: 'toy', cost: 5, fullness: 0, mood: 25, points: 5 },
  { id: 'plush', name: '🧸 ぬいぐるみ', kind: 'toy', cost: 15, fullness: 0, mood: 50, points: 8 }
].map(Object.freeze));
export const dayJST = now => Math.floor((now + 9 * 3600000) / 86400000);
export function initialCare(now) {
  return { points: 0, fullness: 70, mood: 70, coins: 120, updatedAt: now,
    strokeDay: dayJST(now), strokes: 0, lastStrokeAt: null };
}
export function progress(points) {
  const level = LEVELS.filter(value => points >= value).length;
  const start = LEVELS[level - 1], next = LEVELS[level];
  return { level, value: next === undefined ? 1 : (points - start) / (next - start), next };
}
// Keep the high-water timestamp when the clock moves backwards. Inactive pets
// advance their timestamp without decay, so selection can pause their clock.
export function elapse(state, now, selected = true) {
  const updatedAt = Math.max(state.updatedAt, now), hours = (updatedAt - state.updatedAt) / 3600000;
  return { ...state, updatedAt,
    fullness: Math.max(0, state.fullness - (selected ? hours : 0)),
    mood: Math.max(0, state.mood - (selected ? hours * .5 : 0)) };
}
export function strokeCare(state, now) {
  const next = elapse(state, now), day = dayJST(next.updatedAt);
  if (day > next.strokeDay) { next.strokeDay = day; next.strokes = 0; }
  if (next.strokes >= 6 || (next.lastStrokeAt !== null && now - next.lastStrokeAt < 10000)) return next;
  next.strokes++; next.lastStrokeAt = now;
  next.points = Math.min(900, next.points + 5); next.mood = Math.min(100, next.mood + 5);
  return next;
}
export function purchase(state, id, now) {
  const next = elapse(state, now), item = ITEMS.find(item => item.id === id);
  if (!item) return { state: next, error: 'アイテムを選んでね。' };
  if (next.coins < item.cost) return { state: next, error: '試用コインが足りません。' };
  if (!(item.fullness && next.fullness < 100) && !(item.mood && next.mood < 100) && next.points >= 900)
    return { state: next, error: '今はこのアイテムの効果がすべてMAXです。' };
  return { state: { ...next, coins: next.coins - item.cost,
    fullness: Math.min(100, next.fullness + item.fullness), mood: Math.min(100, next.mood + item.mood),
    points: Math.min(900, next.points + item.points) }, item };
}

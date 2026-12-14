import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const { initialCare, progress, elapse, strokeCare, purchase, LEVELS, ITEMS } = await import(
  `data:text/javascript;base64,${readFileSync(new URL('../pet/care.js', import.meta.url)).toString('base64')}`);
const t = Date.parse('2026-12-07T12:00:00Z');
let s = initialCare(t);
assert.deepEqual([s.points, s.fullness, s.mood, s.coins], [0,70,70,120]);
for (let i = 1; i < LEVELS.length; i++) {
  assert.equal(progress(LEVELS[i] - 1).level, i);
  assert.equal(progress(LEVELS[i]).level, i + 1);
  assert.equal(progress(LEVELS[i]).value, i === 9 ? 1 : 0);
}
assert.equal(progress(900).next, undefined);
s = strokeCare(s, t); assert.equal(s.points, 5);
assert.equal(strokeCare(s, t + 9999).points, 5);
for (let i=1;i<10;i++) s = strokeCare(s,t+i*10000);
assert.equal(s.points,30); assert.equal(s.strokes,6);
assert.equal(strokeCare(s,t+1000000).points,30);
const midnight = Date.parse('2026-12-07T15:00:00Z');
s = strokeCare(initialCare(midnight-5000),midnight-5000);
s = strokeCare(s,midnight); assert.equal(s.points,5); assert.equal(s.strokes,0);
s = strokeCare(s,midnight+5000); assert.equal(s.points,10); assert.equal(s.strokes,1);
assert.equal(strokeCare(s, midnight-86400000).points,10);
s = strokeCare({...initialCare(t), points:900, mood:20},t);
assert.equal(s.points,900); assert.equal(s.mood,25); assert.equal(s.strokes,1);
s=elapse(initialCare(t), t+1800000); assert.equal(s.fullness,69.5); assert.equal(s.mood,69.75);
assert.deepEqual(elapse(s,t),s); assert.deepEqual(elapse(s,t+1800000),s);
s=elapse(s,t+3600000); assert.equal(s.fullness,69); assert.equal(s.mood,69.5);
s=elapse(s,t+7200000,false); assert.equal(s.fullness,68);
s=elapse(s,t+10800000); assert.equal(s.fullness,67);
s=elapse(s,t+1e12); assert.equal(s.fullness,0); assert.equal(s.mood,0);
assert.deepEqual(
  Object.fromEntries(ITEMS.map(({ id, cost, fullness, mood, points }) => [id, [cost, fullness, mood, points]])),
  {meal:[30,30,0,3], snack:[40,20,15,5], feast:[60,60,10,8], ball:[40,0,25,5], plush:[60,0,50,8]}
);
for (const item of ITEMS) {
  s={...initialCare(t),coins:1000}; const result=purchase(s,item.id,t);
  assert.equal(result.state.coins,1000-item.cost); assert.equal(s.coins,1000);
  assert.equal(result.state.fullness,Math.min(100,70+item.fullness));
  assert.equal(result.state.mood,Math.min(100,70+item.mood));
  assert.equal(result.state.points,item.points); assert.equal(result.state.strokes,0);
  const exact = purchase({...s,coins:item.cost},item.id,t);
  assert.equal(exact.state.coins,0);
  assert.equal(exact.state.points,item.points);
  const short = {...s,coins:item.cost-1};
  assert.ok(purchase(short,item.id,t).error);
  assert.deepEqual(purchase(short,item.id,t).state,short);
  const full={...s,points:900,fullness:100,mood:100};
  assert.deepEqual(purchase(full,item.id,t).state,full);
  assert.ok(purchase(full,item.id,t).error);
  assert.equal(purchase({...s,points:899},item.id,t).state.points,900);
}
console.log('Care rules: initial values, all level boundaries, caps, cooldown, JST, decay, inactive pet, clock reversal, all purchases passed.');

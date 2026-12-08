import assert from 'node:assert/strict';
import {absencePoints,absenceDay,dailySuccessProbability} from '../scripts/gift_review_scenarios.mjs';
import {GIFTS} from '../pet/gift-config.js';
import {giftDistribution,discovererDistribution,virtualDay} from '../pet/gifts.js';
assert.equal(absencePoints(8),210); assert.equal(absencePoints(15),210); assert.equal(absencePoints(16),240);
for(let day=8;day<=14;day++) {
 const result=absenceDay(day,['gift_macaron'],()=>{throw Error('Absent day consumed RNG');});
 assert.equal(result.points,210); assert.deepEqual(result.discovered,['gift_macaron']); assert.equal(result.finds.length,0);
}
const returned=absenceDay(15,[],()=>0);
assert.deepEqual(returned.counts,{active:5,inactive:2}); assert.equal(returned.points,210);
for(const target of GIFTS.filter(g=>g.exclusive)) {
 let previous=0;
 for(const lv of [null,1,5,10]) {
  const pets=['shiba','sloth','bear'].filter(id=>lv!==null||id!==target.exclusive).map(id=>({id,level:id===target.exclusive?lv:10}));
  const seen=GIFTS.filter(g=>g.id!==target.id).map(g=>g.id);
  const finder=discovererDistribution(pets).find(p=>p.id===target.exclusive)?.probability??0;
  const conditional=lv===null?0:giftDistribution(target.exclusive,lv,seen).find(g=>g.id===target.id).probability;
  const prob=dailySuccessProbability(pets,finder*conditional);
  if(lv===null) {assert.equal(prob,0); assert.ok(pets.every(p=>!giftDistribution(p.id,p.level,seen).some(g=>g.id===target.id)));}
  else {assert.ok(prob>previous);previous=prob;}
  // Independently sample actual virtual days to check the exact capped-Poisson composition.
  let seed=178,hits=0;
  const rng=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
  const samples=20000;
  for(let i=0;i<samples;i++) if(virtualDay({pets,discovered:seen},rng).discovered.includes(target.id)) hits++;
  assert.ok(Math.abs(hits/samples-prob)<.012,`${target.id}/${lv}: ${hits/samples} vs ${prob}`);
 }
}
console.log('Review: seven absent days have no growth/RNG/discovery; return 24h/2 cap; all three exclusive targets ownership/Lv and exact daily probability verified with 240000 actual-model samples.');
for(let trial=1;trial<=100;trial++) {
 const seeded=()=>{let s=trial;return ()=>((s=(Math.imul(s,1664525)+1013904223)>>>0)/4294967296);};
 const a=seeded(),b=seeded(),pets=['shiba','sloth','bear'].map(id=>({id,level:4}));
 const actual=absenceDay(15,[],a);
 const inactive=virtualDay({pets,discovered:[],activeMinutes:0,inactiveMinutes:1440},b);
 const active=virtualDay({pets,discovered:inactive.discovered,activeMinutes:5,inactiveMinutes:0},b);
 assert.deepEqual(actual.discovered,active.discovered);
 assert.deepEqual(actual.finds,[...inactive.finds,...active.finds]);
}
console.log('Return after seven days exactly matches a single 24h inactive evaluation across 100 RNG traces.');

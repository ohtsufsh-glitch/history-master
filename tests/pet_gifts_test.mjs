import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { GIFTS, CATEGORIES, AFFINITIES } from '../pet/gift-config.js';
import * as M from '../pet/gifts.js';
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-12,`${a} != ${b}`);
assert.equal(GIFTS.length,25); assert.equal(new Set(GIFTS.map(g=>g.id)).size,25);
assert.deepEqual([1,2,3,4].map(r=>GIFTS.filter(g=>g.rarity===r).length),[10,5,5,5]);
assert.deepEqual(CATEGORIES.map(c=>GIFTS.filter(g=>g.category===c).length),[5,5,5,5,5]);
const metadata=JSON.parse(readFileSync(new URL('../assets/pet/gifts/metadata.json',import.meta.url)));
for(const g of GIFTS) {
 const a=metadata.assets.find(a=>a.id===g.id);
 assert.deepEqual([g.name,g.category,g.rarity,g.exclusive],[a.display_name,a.category,a.rarity,a.exclusive_character]);
}
const ids=GIFTS.map(g=>g.id), pets=[{id:'shiba',level:1},{id:'sloth',level:10},{id:'bear',level:5}];
for(const id of ['shiba','sloth','bear']) for(let lv=1;lv<=10;lv++) {
 const rates=M.rarityRates(lv); near(rates.reduce((a,b)=>a+b),1);
 const all=M.giftDistribution(id,lv,ids), none=M.giftDistribution(id,lv,[]);
 assert.equal(all.length,23); near(all.reduce((s,g)=>s+g.probability,0),1);
 assert.ok(all.every(r=>{const g=GIFTS.find(g=>g.id===r.id); return g.exclusive===null||g.exclusive===id;}));
 for(let r=1;r<=4;r++) near(all.filter(g=>GIFTS.find(a=>a.id===g.id).rarity===r).reduce((s,g)=>s+g.probability,0),rates[r-1]);
 if(lv<=5) assert.deepEqual(all,none);
 const left='gift_magic_book', almost=M.giftDistribution(id,lv,ids.filter(x=>x!==left));
 const p=all.find(g=>g.id===left).probability, boost=M.unseenMultiplier(lv);
 near(almost.find(g=>g.id===left).probability,p*boost/(1+p*(boost-1)));
 const ratio=all.find(g=>g.id==='gift_macaron').probability/all.find(g=>g.id==='gift_duck').probability;
 near(ratio,AFFINITIES[id][0]/AFFINITIES[id][1]);
 for(const g of all) {
  // Select each candidate's interval midpoint, with a single-pet discoverer draw first.
  const lower=all.slice(0,all.indexOf(g)).reduce((s,x)=>s+x.probability,0); let k=0;
  assert.equal(M.drawGift([{id,level:lv}],ids,()=>k++===0?0:lower+g.probability/2).giftId,g.id);
 }
}
assert.deepEqual(M.rarityRates(1),[.8,.16,.035,.005]);
assert.deepEqual(M.rarityRates(10),[.47,.25,.16,.12]);
for(const [points,lv] of [[0,1],[39,1],[40,2],[899,9],[900,10]]) assert.equal(M.levelFromPoints(points),lv);
assert.equal(M.highestLevel(pets),10); assert.equal(M.discoveryTiming(pets,'active',5).meanMinutes,6);
assert.equal(M.discoveryTiming([...pets].reverse(),'active',5).meanMinutes,6);
assert.equal(M.discoveryTiming(pets,'inactive',1e9).lambda,2);
near(M.discoveryTiming([{id:'shiba',level:1}],'active',5).probability,1-Math.exp(-5/12));
assert.equal(M.drawGift([],[],()=>{throw Error('unexpected RNG');}),null);
assert.equal(M.discoveryCount([],'active',5,0,()=>0),0);
assert.equal(M.discoveryCount(pets,'active',100,5,()=>0),0);
assert.equal(M.discoveryCount(pets,'inactive',100,2,()=>0),0);
assert.equal(M.discoveryCount(pets,'active',100,3,()=>0),2);
assert.equal(M.poissonCapped(0,5,()=>0),0); assert.equal(M.poissonCapped(3,5,()=>0),5);
assert.equal(M.poissonCapped(1,5,()=>1-Math.exp(-1)),0);
assert.equal(M.poissonCapped(3,5,()=>1-Math.exp(-1)),2);
const dist=M.discovererDistribution(pets); near(dist[1].probability/dist[0].probability,2);
const before=JSON.stringify(pets), seen=new Set(['gift_crown']);
const result=M.virtualDay({pets,discovered:seen,activeMinutes:100},()=>0);
assert.equal(JSON.stringify(pets),before); assert.deepEqual([...seen],['gift_crown']);
assert.equal(result.counts.active,5); assert.equal(result.counts.inactive,2);
// An unopened draw must be in discovered immediately; next distribution removes its boost.
const first=M.drawGift([{id:'bear',level:10}],[],()=>0);
const unopened=new Set([first.giftId]);
assert.ok(M.giftDistribution('bear',10,unopened)[0].probability<M.giftDistribution('bear',10,[])[0].probability);
for(const bad of [NaN,Infinity,-1,0,1.5,11]) assert.throws(()=>M.rarityRates(bad));
for(const bad of [NaN,Infinity,-1,1]) assert.throws(()=>M.drawGift([{id:'bear',level:1}],[],()=>bad));
assert.throws(()=>M.giftDistribution('unknown',1)); assert.throws(()=>M.giftDistribution('shiba',1,['unknown']));
assert.throws(()=>M.discoveryCount(pets,'bad',1,0,()=>0)); assert.throws(()=>M.discoveryCount(pets,'active',-1,0,()=>0));
assert.throws(()=>M.highestLevel([{id:'shiba',level:1},{id:'shiba',level:2}]));
console.log('P1 deterministic model: all 30 pet/level combinations, candidate intervals, rarity, boosts, ownership, timing, caps, unopened and validation passed.');
// Distributional check of capped Poisson, independent analytic probabilities at lambda=1.
let seed=178, samples=100000, hist=[0,0,0,0,0,0];
const rng=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0; return seed/4294967296;};
for(let i=0;i<samples;i++) hist[M.poissonCapped(1,5,rng)]++;
let p=Math.exp(-1), cumulative=0;
for(let k=0;k<5;k++) {if(k) p/=k; cumulative+=p; assert.ok(Math.abs(hist[k]/samples-p)<.006);}
assert.ok(Math.abs(hist[5]/samples-(1-cumulative))<.002);
// Ensure no production entry point imports the P1 model; only version identifiers changed.
for(const file of ['index.html','pet/pet.js','pet/formal.js','pet/storage.js','pet/formal.html','pet/index.html']) {
 const source=readFileSync(new URL('../'+file,import.meta.url),'utf8');
 assert.ok(!source.includes('gifts.js')&&!source.includes('gift-config.js'),file);
}
console.log('Poisson analytic frequencies and production isolation passed.');
assert.throws(()=>M.virtualDay({pets:[],discovered:['invalid']},()=>0));
assert.throws(()=>M.drawGift([],['invalid'],()=>0));
for(const used of [-1,1.5,NaN,Infinity]) assert.throws(()=>M.discoveryCount(pets,'active',5,used,()=>0));
for(const n of [-1,NaN,Infinity]) assert.throws(()=>M.poissonCapped(n,5,()=>0));
for(const n of [-1,1.5,NaN,Infinity]) assert.throws(()=>M.poissonCapped(1,n,()=>0));
const short=M.discoveryTiming(pets,'inactive',1440), long=M.discoveryTiming(pets,'inactive',10080);
assert.deepEqual(short,long);
console.log('Empty ownership invalid discovery, count validation and 24h clamp passed.');
assert.deepEqual(GIFTS.map(g=>g.baseWeight),[100,90,100,100,100,100,80,100,90,100,90,80,90,90,100,100,80,90,80,80,100,90,80,80,100]);
assert.deepEqual(GIFTS.filter(g=>g.exclusive).map(g=>[g.id,g.exclusive]),[['gift_carousel','shiba'],['gift_cottage','sloth'],['gift_crown','bear']]);

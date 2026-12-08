import assert from 'node:assert/strict';
import { advance, observe, settle, timeMode, DAY, LEASE } from '../pet/gift-clock.js';
const T=Date.UTC(2026,11,8,3);
function state(n=3,level=0){return {high:T,care:{pets:Object.fromEntries(['shiba','sloth','bear'].slice(0,n).map(id=>[id,{points:level}]))},days:{},seen:[],lease:null};}
const zero=()=>0;
let n=0;function test(name,fn){fn();n++;console.log('ok',name);}
test('active cap shared across 1/2/3 pets; no pets still advances high',()=>{for(const count of [0,1,2,3]){const m=state(count);assert.equal(advance(m,T+3600000,'active',zero).length,count?5:0);assert.equal(m.high,T+3600000);assert.equal(advance(m,T+7200000,'active',zero).length,0);}});
test('24h cap applied once before JST split, maximum four across dates',()=>{for(const days of [1,7,30]){const m=state();const f=advance(m,T+days*DAY,'inactive',zero);assert.equal(f.length,4);assert(f.every(f=>f.at>=T+days*DAY-DAY));assert.equal(advance(m,m.high,'inactive',zero).length,0);}});
test('backward clock and high water',()=>{const m=state();advance(m,T+DAY,'inactive',zero);const prior=structuredClone(m);assert.deepEqual(advance(m,T,'active',zero),[]);assert.deepEqual(m,prior);});
test('lease races, hidden competitor, takeover, crash and sleep conservative',()=>{const m=state();observe(m,T,'a',true,zero);assert.equal(m.lease.owner,'a');observe(m,T+1000,'b',false,zero);assert.equal(m.high,T);assert.equal(m.lease.owner,'a');assert.equal(observe(m,T+5000,'a',true,zero).length,5);assert.equal(observe(m,T+LEASE*3,'b',true,zero)[0].mode,'inactive');assert.equal(m.lease.owner,'b');observe(m,T+LEASE*3+1000,'b',false,zero);assert.equal(m.lease,null);});
test('old ownership and level fixed until change; no historical new pet discovery',()=>{const m=state(0);advance(m,T+DAY,'inactive',zero);m.care.pets.shiba={points:0};assert.equal(advance(m,T+DAY,'active',zero).length,0);const f=advance(m,T+DAY+60000,'active',zero);assert(f.every(f=>f.petId==='shiba'&&f.level===1));m.care.pets.bear={points:900};assert.equal(advance(m,m.high,'active',zero).length,0);});
test('invalid RNG/time rejected',()=>{assert.throws(()=>advance(state(),T+10,'active',()=>1));assert.throws(()=>advance(state(),NaN,'active'));});
// Statistical agreement with P1 Poisson, independent of heartbeat size.
let seed=20261208;const rng=()=>{seed|=0;seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return ((t^t>>>14)>>>0)/4294967296;};
test('20000 real-clock intervals agree with analytical capped Poisson',()=>{for(const parts of [1,12]){let total=0;for(let i=0;i<20000;i++){const m=state(1);for(let j=1;j<=parts;j++)total+=advance(m,T+j*5*60000/parts,'active',rng).length;}assert(Math.abs(total/20000-5/12)<.025);}});
test('shared classification settles nonowner mutations without renewing observation',()=>{
  const m=state(1);observe(m,T,'owner',true,zero);const lease=structuredClone(m.lease);
  assert.equal(timeMode(m,T+1000),'active');assert.equal(settle(m,T+1000,zero)[0].mode,'active');
  assert.deepEqual(m.lease,lease);assert.equal(m.high,T+1000);
  assert.equal(timeMode(m,T+LEASE+1),'inactive');assert.equal(settle(m,T+LEASE+1,zero)[0].mode,'inactive');
  assert.deepEqual(m.lease,lease);assert.deepEqual(settle(m,T,zero),[]);
});
test('invalid future observation is conservative and legacy leases remain readable',()=>{
  const m=state();m.lease={owner:'a',observedAt:T+1,until:T+LEASE};assert.equal(timeMode(m,T+1000),'inactive');
  m.lease={owner:'a',until:T+LEASE};assert.equal(timeMode(m,T+1000),'active');
});
console.log(`${n} clock tests passed`);

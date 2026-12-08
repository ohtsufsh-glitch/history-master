// Compare against the accepted P1 commit, including exact probabilities and RNG traces.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import * as current from '../pet/gifts.js';
import {GIFTS} from '../pet/gift-config.js';
const accepted='4e82a702193ad768d9a3da7df178f713ecbbfc0c';
const uri=s=>'data:text/javascript;base64,'+Buffer.from(s).toString('base64');
const source=p=>execFileSync('git',['show',`${accepted}:${p}`],{encoding:'utf8'});
const config=uri(source('pet/gift-config.js')), care=uri(source('pet/care.js'));
const old=await import(uri(source('pet/gifts.js').replace('./gift-config.js?v=1.7.82',config).replace('./care.js?v=1.7.82',care)));
const ids=GIFTS.map(g=>g.id), petIds=['shiba','sloth','bear'];
for(let lv=1;lv<=10;lv++) {
 assert.deepEqual(current.rarityRates(lv),old.rarityRates(lv));
 assert.equal(current.unseenMultiplier(lv),old.unseenMultiplier(lv));
 for(const id of petIds) for(const seen of [[],ids,ids.slice(0,12),ids.filter(g=>g!=='gift_crown')])
  assert.deepEqual(current.giftDistribution(id,lv,seen),old.giftDistribution(id,lv,seen));
 for(const pets of [[],[{id:'shiba',level:lv}],petIds.map((id,i)=>({id,level:i?10:lv}))]) {
  assert.deepEqual(current.discovererDistribution(pets),old.discovererDistribution(pets));
  for(const mode of ['active','inactive']) for(const time of [0,2,5,10,1435,1440,10080,1e9])
   assert.deepEqual(current.discoveryTiming(pets,mode,time),old.discoveryTiming(pets,mode,time));
 }
}
function seeded() {let seed=178;return ()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);}
let oldSeen=[],newSeen=[],a=seeded(),b=seeded();
for(let day=1;day<=180;day++) {
 const pets=petIds.map(id=>({id,level:current.levelFromPoints(Math.min(900,(day-1)*30))}));
 const prev=old.virtualDay({pets,discovered:oldSeen},a),next=current.virtualDay({pets,discovered:newSeen},b);
 assert.deepEqual(next,prev); oldSeen=prev.discovered; newSeen=next.discovered;
}
console.log('Accepted P1 equivalence: exact all-level probabilities, timing, discovery weights and 180-day RNG trace unchanged.');

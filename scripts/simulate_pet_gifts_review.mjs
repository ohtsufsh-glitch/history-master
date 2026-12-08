import assert from 'node:assert/strict';
import {writeFileSync} from 'node:fs';
import {GIFTS} from '../pet/gift-config.js';
import {giftDistribution,discovererDistribution} from '../pet/gifts.js';
import {absenceDay, dailySuccessProbability} from './gift_review_scenarios.mjs';
const trials=Number(process.env.GIFT_TRIALS||20000);
assert.ok(Number.isInteger(trials)&&trials>=20000);
function seeded(seed) {let a=seed>>>0;return ()=>{a=(a+0x6D2B79F5)>>>0;let t=a;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return ((t^(t>>>14))>>>0)/4294967296;};}
function summary(days) {
 days.sort((a,b)=>a-b);
 const q=p=>days.length>=Math.ceil(trials*p)?days[Math.ceil(trials*p)-1]:null;
 return {completed:days.length,censored:trials-days.length,meanCompletedDays:days.length?days.reduce((a,b)=>a+b,0)/days.length:null,median:q(.5),p90:q(.9)};
}
const report={seed:20261208,rng:'Mulberry32',trials,maxCalendarDays:180,absence:{},lastExclusive:[]};
{
 const rng=seeded(20261208),days=[]; let skippedFinds=0,returnMaxInactive=0;
 for(let i=0;i<trials;i++) {
  let discovered=[];
  for(let day=1;day<=180;day++) {
   const result=absenceDay(day,discovered,rng); discovered=result.discovered;
   if(!result.visited) skippedFinds+=result.finds.length;
   if(day===15) {assert.equal(result.points,210);returnMaxInactive=Math.max(returnMaxInactive,result.counts.inactive);}
   if(discovered.length===25) {days.push(day);break;}
  }
 }
 assert.equal(skippedFinds,0); assert.ok(returnMaxInactive<=2);
 report.absence={...summary(days),skippedFinds,returnMaxInactive,pointsAtReturn:210,assumption:'Visits days 1..7; no calls/RNG/growth days 8..14; day15 return evaluates 7d inactive clamped to24h once then active5m; resumes30Pt per visited day; completion is calendar day'};
 console.error('actual-seven-day-absence',JSON.stringify(report.absence));
}
for(const gift of GIFTS.filter(g=>g.exclusive)) for(const lv of [null,1,5,10]) {
 const rng=seeded(20261208),seen=GIFTS.filter(g=>g.id!==gift.id).map(g=>g.id);
 // Other pets fixed at Lv10: hold frequency constant while varying target discoverer.
 const pets=['shiba','sloth','bear'].filter(id=>lv!==null||id!==gift.exclusive).map(id=>({id,level:id===gift.exclusive?lv:10}));
 const finder=discovererDistribution(pets).find(p=>p.id===gift.exclusive)?.probability??0;
 const conditional=lv===null?0:giftDistribution(gift.exclusive,lv,seen).find(g=>g.id===gift.id).probability;
 const perDraw=finder*conditional,days=[];
 const perDay=dailySuccessProbability(pets,perDraw);
 for(let i=0;i<trials;i++) {
  // Exact geometric waiting time: failed days leave levels/discovered/caps unchanged.
  // Daily success integrates capped Poisson counts from the P1 model's timing.
  if(perDay===0) continue;
  const day=Math.floor(Math.log1p(-rng())/Math.log1p(-perDay))+1;
  if(day<=180) days.push(day);
 }
 if(perDraw===0) assert.equal(days.length,0);
 report.lastExclusive.push({giftId:gift.id,targetPet:gift.exclusive,targetLevel:lv,otherLevels:10,reachable:perDraw>0,discovererProbability:finder,conditionalItemProbability:conditional,perDiscoveryProbability:perDraw,perDaySuccessProbability:perDay,exactUncensoredMeanDays:perDay?1/perDay:null,exactUncensoredMedian:perDay?Math.ceil(Math.log(.5)/Math.log1p(-perDay)):null,exactUncensoredP90:perDay?Math.ceil(Math.log(.1)/Math.log1p(-perDay)):null,...summary(days)});
 console.error('last-exclusive',JSON.stringify(report.lastExclusive.at(-1)));
}
writeFileSync(process.argv[2]||'/tmp/pet-gifts-review.json',JSON.stringify(report,null,2)+'\n');

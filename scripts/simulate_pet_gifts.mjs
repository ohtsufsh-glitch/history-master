// Reproducible virtual-day experiment; uses the shipped P1 functions directly.
import {writeFileSync} from 'node:fs';
import {virtualDay,levelFromPoints,giftDistribution} from '../pet/gifts.js';
const trials=Number(process.env.GIFT_TRIALS||20000);
if(!Number.isInteger(trials)||trials<20000) throw Error('At least 20,000 trials required');
function rngSeed(seed) { let a=seed>>>0; return ()=>{a=(a+0x6D2B79F5)>>>0;let t=a;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return ((t^(t>>>14))>>>0)/4294967296;}; }
const scenarios=[
 {name:'baseline'}, {name:'single-shiba',adopt:[1]}, {name:'sequential',adopt:[1,8,15]},
 {name:'active-2m',minutes:2}, {name:'active-10m',minutes:10},
 {name:'growth-10pt',points:10}, {name:'initial-max',max:true},
 {name:'long-absence',minutes:0,inactive:10080},
 {name:'one-left',initial:'one'}, {name:'exclusive-last',initial:'exclusive'}
];
const output={seed:20261208,rng:'Mulberry32 (uint32)',trials,maxDays:180,dayOrder:'prior-day points -> owned pets -> active Poisson/draws -> inactive Poisson/draws; discovered updated after each draw; immediate opening; growth starts next day',scenarios:[]};
for(const scenario of scenarios) {
 const rng=rngSeed(20261208), totals={7:0,14:0,21:0,30:0}, days=[]; let maxDiscovered=0;
 // Full ID set from union of all discoverer distributions (boxes never included).
 const all=[...new Set(['shiba','sloth','bear'].flatMap(id=>giftDistribution(id,1).map(g=>g.id)))];
 for(let run=0;run<trials;run++) {
  let discovered=scenario.initial?all.filter(id=>scenario.initial==='one'?id!=='gift_magic_book':!['gift_carousel','gift_cottage','gift_crown'].includes(id)):[];
  let completed=null;
  for(let day=1;day<=180;day++) {
   const adopt=scenario.adopt||[1,1,1];
   const pets=['shiba','sloth','bear'].flatMap((id,i)=>day>=adopt[i]?[{id,level:levelFromPoints(scenario.max?900:Math.min(900,(day-adopt[i])*(scenario.points??30)))}]:[]);
   discovered=virtualDay({pets,discovered,activeMinutes:scenario.minutes??5,inactiveMinutes:scenario.inactive??(1440-(scenario.minutes??5))},rng).discovered;
   if(totals[day]!==undefined) totals[day]+=discovered.length;
   maxDiscovered=Math.max(maxDiscovered,discovered.length);
   if(discovered.length===25 && completed===null) completed=day;
   if(completed!==null&&day>=30) break;
   if(scenario.name==='single-shiba'&&discovered.length===23&&day>=30) break;
  }
  if(completed!==null) days.push(completed);
 }
 days.sort((a,b)=>a-b);
 const quantile=q=>days.length>=Math.ceil(trials*q)?days[Math.ceil(trials*q)-1]:null;
 output.scenarios.push({name:scenario.name,assumptions:scenario,completed:days.length,censored:trials-days.length,maxDiscovered,meanCompletionDays:days.length?days.reduce((a,b)=>a+b,0)/days.length:null,median:quantile(.5),p90:quantile(.9),completion30:days.filter(d=>d<=30).length/trials,completion45:days.filter(d=>d<=45).length/trials,meanDiscovered:Object.fromEntries(Object.entries(totals).map(([d,n])=>[d,n/trials]))});
 console.error(scenario.name,JSON.stringify(output.scenarios.at(-1)));
}
const base=output.scenarios[0];
output.baselineWithinGuideline=base.meanCompletionDays>=27&&base.meanCompletionDays<=33;
// Report deviations; never retune model parameters to make this pass.
writeFileSync(process.argv[2]||'/tmp/pet-gifts-simulation.json',JSON.stringify(output,null,2)+'\n');
if(output.scenarios[1].maxDiscovered!==23||output.scenarios[1].completed!==0) throw Error('Single-pet reachability failed');

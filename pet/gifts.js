// Pure P1 model. Caller supplies time, ownership, discovered IDs (including unopened), and RNG.
import { GIFTS, CATEGORIES, AFFINITIES, DAILY_CAPS, DISCOVERY, RARITY_RATE_COEFFICIENTS, RARITY_RATE_SCALE, UNSEEN_MULTIPLIERS, SEEN_MULTIPLIER } from './gift-config.js?v=1.7.101';
import { LEVELS, progress } from './care.js?v=1.7.101';
function number(value, min, max = Infinity) {
  if (!Number.isFinite(value) || value < min || value > max) throw new RangeError('Invalid number');
  return value;
}
function level(value) {
  number(value,DISCOVERY.minLevel,DISCOVERY.maxLevel); if (!Number.isInteger(value)) throw new RangeError('Invalid level');
  return (value-DISCOVERY.minLevel)/(DISCOVERY.maxLevel-DISCOVERY.minLevel);
}
function petsValid(pets) {
  if (!Array.isArray(pets) || new Set(pets.map(p=>p.id)).size !== pets.length) throw new TypeError('Invalid pets');
  for (const p of pets) { if (!Object.hasOwn(AFFINITIES,p.id)) throw new TypeError('Invalid pet'); level(p.level); }
}
function random(rng) { if (typeof rng !== 'function') throw new TypeError('RNG required'); const u=rng(); number(u,0,1); if(u===1) throw new RangeError('RNG must be <1'); return u; }
function validateDiscovered(discovered) {
  if(!(Array.isArray(discovered)||discovered instanceof Set)) throw new TypeError('Invalid discoveries');
  const seen=new Set(discovered);
  if([...seen].some(id=>!GIFTS.some(g=>g.id===id))) throw new TypeError('Invalid gift');
  return seen;
}
export function rarityRates(lv) { const t=level(lv); return RARITY_RATE_COEFFICIENTS.map(([base,slope])=>(base+slope*t)/RARITY_RATE_SCALE); }
export function unseenMultiplier(lv) { level(lv); return UNSEEN_MULTIPLIERS[lv-DISCOVERY.minLevel]; }
export function levelFromPoints(points) { number(points,0,LEVELS.at(-1)); if(!Number.isInteger(points)) throw new RangeError('Invalid points'); return progress(points).level; }
export function highestLevel(pets) { petsValid(pets); return pets.length ? Math.max(...pets.map(p=>p.level)) : null; }
export function discoveryTiming(pets, mode, elapsedMinutes) {
  petsValid(pets); number(elapsedMinutes,0);
  if (!Object.hasOwn(DAILY_CAPS,mode)) throw new TypeError('Invalid mode');
  const highest=highestLevel(pets), factor=highest===null?0:DISCOVERY.factorBase+DISCOVERY.factorSlope*level(highest);
  const meanMinutes=factor ? (mode==='active'?DISCOVERY.activeMeanMinutes:DISCOVERY.inactiveMeanMinutes)/factor : Infinity;
  const minutes=mode==='inactive'?Math.min(DISCOVERY.maxInactiveMinutes,elapsedMinutes):elapsedMinutes;
  const lambda=minutes/meanMinutes;
  return { highest, factor, meanMinutes, lambda, probability:-Math.expm1(-lambda) };
}
// Truncated Poisson via exponential inter-arrival times: exactly min(Poisson(lambda), cap).
// Bounded work even for long elapsed times and RNG returning zero.
export function poissonCapped(lambda, cap, rng) {
  number(lambda,0); number(cap,0); if(!Number.isInteger(cap)) throw new RangeError('Invalid cap');
  if(!lambda || !cap) return 0;
  let arrival=0, count=0;
  while(count<cap) { arrival+=-Math.log1p(-random(rng)); if(arrival>=lambda) break; count++; }
  return count;
}
export function discoveryCount(pets, mode, elapsedMinutes, usedToday, rng) {
  number(usedToday,0); if(!Number.isInteger(usedToday)) throw new RangeError('Invalid daily count');
  const {lambda}=discoveryTiming(pets,mode,elapsedMinutes);
  return poissonCapped(lambda,Math.max(0,DAILY_CAPS[mode]-usedToday),rng);
}
export function giftDistribution(petId, lv, discovered = []) {
  level(lv); if(!Object.hasOwn(AFFINITIES,petId)) throw new TypeError('Invalid pet');
  const seen=validateDiscovered(discovered);
  const candidates=GIFTS.filter(g=>g.exclusive===null||g.exclusive===petId);
  const base=candidates.map(g=>g.baseWeight*AFFINITIES[petId][CATEGORIES.indexOf(g.category)]);
  const sums=[1,2,3,4].map(r=>candidates.reduce((s,g,i)=>s+(g.rarity===r?base[i]:0),0));
  const rates=rarityRates(lv), boost=unseenMultiplier(lv);
  const weights=candidates.map((g,i)=>base[i]/sums[g.rarity-1]*rates[g.rarity-1]*(seen.has(g.id)?SEEN_MULTIPLIER:boost));
  const total=weights.reduce((a,b)=>a+b,0);
  return candidates.map((g,i)=>({id:g.id, probability:weights[i]/total}));
}
function pick(rows, rng) {
  const u=random(rng); let sum=0;
  for(const row of rows) {sum+=row.probability; if(u<sum) return row.id;}
  return rows.at(-1).id; // floating point summation only
}
export function discovererDistribution(pets) {
  petsValid(pets); const total=pets.reduce((s,p)=>s+DISCOVERY.discovererWeightBase+DISCOVERY.discovererWeightSlope*level(p.level),0);
  return pets.map(p=>({id:p.id,probability:(DISCOVERY.discovererWeightBase+DISCOVERY.discovererWeightSlope*level(p.level))/total}));
}
export function drawGift(pets, discovered, rng) {
  const rows=discovererDistribution(pets); validateDiscovered(discovered); if(!rows.length) return null;
  const petId=pick(rows,rng), pet=pets.find(p=>p.id===petId);
  return {petId,giftId:pick(giftDistribution(petId,pet.level,discovered),rng)};
}
// Virtual JST day only: no Date, storage, DOM or production event handlers.
// The caller owns day boundaries and persists daily counts in a later phase.
export function virtualDay({pets, discovered=[], activeMinutes=DISCOVERY.virtualActiveMinutes, inactiveMinutes=DISCOVERY.virtualInactiveMinutes, activeUsed=0, inactiveUsed=0},rng) {
  petsValid(pets); const seen=validateDiscovered(discovered), finds=[];
  const counts={};
  for(const [mode,minutes,used] of [['active',activeMinutes,activeUsed],['inactive',inactiveMinutes,inactiveUsed]]) {
    counts[mode]=discoveryCount(pets,mode,minutes,used,rng);
    for(let i=0;i<counts[mode];i++) {const found=drawGift(pets,seen,rng); seen.add(found.giftId); finds.push(found);}
  }
  return {discovered:[...seen], finds, counts};
}

import {DAILY_CAPS} from '../pet/gift-config.js';
// Review-only calendar assumptions, not product rules or a persistence design.
import {virtualDay, levelFromPoints, discoveryTiming} from '../pet/gifts.js';
export const ABSENT_DAYS = Object.freeze({first:8,last:14,returnDay:15});
export function absencePoints(day) {
  // Care earned on prior visited days only; no points during days 8..14.
  return Math.min(900,30*(day-1-Math.max(0,Math.min(day-1,14)-7)));
}
export function absenceDay(day,discovered,rng) {
  const points=absencePoints(day);
  const pets=['shiba','sloth','bear'].map(id=>({id,level:levelFromPoints(points)}));
  if(day>=8&&day<=14) return {discovered:[...discovered],finds:[],counts:{active:0,inactive:0},points,visited:false};
  if(day===15) {
    // Return: first evaluate elapsed absence once (model clamps to 24h), then 5m active.
    const inactive=virtualDay({pets,discovered,activeMinutes:0,inactiveMinutes:7*1440},rng);
    const active=virtualDay({pets,discovered:inactive.discovered,activeMinutes:5,inactiveMinutes:0},rng);
    return {...active,finds:[...inactive.finds,...active.finds],counts:{active:active.counts.active,inactive:inactive.counts.inactive},points,visited:true};
  }
  return {...virtualDay({pets,discovered},rng),points,visited:true};
}

// Exact daily success with fixed discoverer levels and a single unseen target.
// E[(1-p)^min(Poisson(lambda),cap)] for each mode; no fitted approximation.
export function dailySuccessProbability(pets,perDraw) {
  let miss=1;
  for(const [mode,minutes] of [['active',5],['inactive',1435]]) {
    const {lambda}=discoveryTiming(pets,mode,minutes), cap=DAILY_CAPS[mode];
    let mass=Math.exp(-lambda), cumulative=0, noSuccess=0;
    for(let k=0;k<cap;k++) {
      if(k) mass*=lambda/k;
      cumulative+=mass; noSuccess+=mass*(1-perDraw)**k;
    }
    noSuccess+=(1-cumulative)*(1-perDraw)**cap;
    miss*=noSuccess;
  }
  return perDraw===0?0:1-miss;
}

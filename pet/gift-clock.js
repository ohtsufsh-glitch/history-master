// Pure time reducer. Caller commits this state and all emitted finds in one transaction.
import { discoveryTiming, drawGift, levelFromPoints } from './gifts.js?v=1.7.102';
import { DAILY_CAPS, DISCOVERY } from './gift-config.js?v=1.7.102';
import { dayJST } from './care.js?v=1.7.102';
export const DAY=86400000, LEASE=15000;
export function advance(m, now, mode, rng=Math.random) {
  if(!Number.isSafeInteger(now)||now<0||!Object.hasOwn(DAILY_CAPS,mode))throw new Error('Invalid time');
  if(now<=m.high)return [];
  const pets=Object.entries(m.care.pets).map(([id,p])=>({id,level:levelFromPoints(p.points)}));
  const added=[];let start=mode==='inactive'?Math.max(m.high,now-DISCOVERY.maxInactiveMinutes*60000):m.high;
  const seen=new Set(m.seen);
  while(start<now){
    const day=dayJST(start),end=Math.min(now,(day+1)*DAY-9*3600000);
    const used=m.days[day]??={active:0,inactive:0};
    const mean=discoveryTiming(pets,mode,0).meanMinutes*60000;
    let at=start;
    while(pets.length&&used[mode]<DAILY_CAPS[mode]){
      const u=rng();if(!Number.isFinite(u)||u<0||u>=1)throw new Error('Invalid RNG');
      at+=-Math.log1p(-u)*mean;
      if(at>=end)break;
      const f=drawGift(pets,seen,rng);seen.add(f.giftId);used[mode]++;
      added.push({...f,level:pets.find(p=>p.id===f.petId).level,at:Math.floor(at),mode});
    }
    start=end;
  }
  m.seen=[...seen];m.high=now;
  for(const day of Object.keys(m.days))if(+day<dayJST(now)-1)delete m.days[day];
  return added;
}
// Every caller classifies against the same owner observation, without renewing it.
// Old trial records derive observedAt from the original fixed lease duration.
export function timeMode(m, now) {
  const lease=m.lease, observed=lease?.observedAt ?? (lease?.until-LEASE);
  return lease && Number.isFinite(observed) && observed<=m.high && m.high<=now &&
    observed<=now && now<=lease.until ? 'active' : 'inactive';
}
export const settle = (m,now,rng=Math.random) => advance(m,now,timeMode(m,now),rng);
// Only a visible observer may renew its own authority. Expired gaps stay inactive.
export function observe(m, now, owner, visible, rng=Math.random) {
  if(now<m.high)return [];
  const lease=m.lease;
  if(lease&&lease.owner!==owner&&lease.until>now)return [];
  const added=settle(m,now,rng);
  m.lease=visible?{owner,observedAt:now,until:now+LEASE}:null;
  return added;
}

// Shared reveal reducer: trial and formal use exactly the same collection rules.
export function reveal(m,found,at,id,profile=null){
  const groups={};found.sort((a,b)=>a.at-b.at||a.id.localeCompare(b.id));
  for(const f of found){
    const old=m.counts[f.giftId],s=old||{count:0,firstAt:f.at,firstPet:f.petId,firstId:f.id,pets:{}};
    if(f.at<s.firstAt||(f.at===s.firstAt&&f.id<s.firstId)){s.firstAt=f.at;s.firstPet=f.petId;s.firstId=f.id;}
    const g=groups[f.giftId]??={giftId:f.giftId,count:0,isNew:!old};g.count++;
    s.count++;s.pets[f.petId]=(s.pets[f.petId]||0)+1;m.counts[f.giftId]=s;
    f.opened=1;f.openedAt=at;if(profile!==null)f.resultId=id;m.unopened--;
  }
  const complete=!m.complete&&Object.keys(m.counts).length===25;if(complete)m.complete=true;
  return found.length?{id,at,complete,groups:Object.values(groups).map(g=>({...g,total:m.counts[g.giftId].count})),...(profile!==null?{profile,ids:found.map(f=>f.id)}:{})}:null;
}

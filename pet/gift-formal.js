import { reveal } from './gift-opening.js?v=1.7.100';
// Parent-only persistence contract. No trial database or development authority.
import { observe, settle } from './gift-clock.js?v=1.7.100';
import { levelFromPoints } from './gifts.js?v=1.7.100';
import { GIFTS } from './gift-config.js?v=1.7.100';
export const STORES=['petGiftStates','petGiftDiscoveries','petGiftResults'];
// Formal care and committed gift time share a monotonic floor. Never draw the
// skipped interval when importing a future care clock or returning from rollback.
export function timeFloor(care,now,high=0,transactions=[]) {
  let floor=Math.max(now,high);
  for(const p of Object.values(care?.pets||{}))floor=Math.max(floor,p.updatedAt);
  for(const t of transactions)if(t.profile===care?.profile)floor=Math.max(floor,Date.parse(t.at));
  return floor;
}
export function align(m,care,transactions=[]) {
  const high=timeFloor(care,m.high,m.high,transactions);
  if(high>m.high){m.high=high;m.lease=null;}
  const day=Math.floor((m.high+32400000)/86400000);
  for(const d of Object.keys(m.days))if(+d<day-1)delete m.days[d];
  return m;
}
export const initial=(profile,epoch,now,care=null,transactions=[])=>({profile,epoch,schema:1,high:timeFloor(care,now,0,transactions),lastOpen:0,days:{},seen:[],counts:{},unopened:0,complete:false,celebrated:false,offlineNotice:0,lease:null});
export function upgrade(db,tx,now=Date.now()) {
  db.createObjectStore(STORES[0],{keyPath:'profile'});
  const f=db.createObjectStore(STORES[1],{keyPath:'id'});f.createIndex('profile','profile');f.createIndex('queue',['profile','opened','at','id']);
  db.createObjectStore(STORES[2],{keyPath:'id'}).createIndex('profile','profile');
  const q=tx.objectStore('petStates').getAll(),t=tx.objectStore('petTransactions').getAll();
  t.onsuccess=()=>{for(const p of q.result)tx.objectStore(STORES[0]).put(initial(p.profile,p.epoch,now,p,t.result));};
}
export function advance(tx,m,care,now,owner,visible,heartbeat=false) {
  align(m,care);
  const model={...m,care};
  const added=(heartbeat?observe(model,now,owner,visible):settle(model,Math.max(now,m.high))).map(f=>({...f,id:crypto.randomUUID(),profile:m.profile,opened:0}));
  delete model.care;Object.assign(m,model);
  for(const f of added){tx.objectStore(STORES[1]).add(f);m.unopened++;if(f.mode==='inactive')m.offlineNotice++;}
  const bound=tx.objectStore(STORES[1]).count();bound.onsuccess=()=>{if(bound.result>100000)tx.abort();};
  tx.objectStore(STORES[0]).put(m);return added.map(({id,petId,mode})=>({id,petId,mode}));
}
const publicMeta=(m,p)=>{const {seen,days,lease,...rest}=m;return {...rest,care:p};};
export async function operate(db,session,current,action,arg,visible) {
  const allowed=['load','heartbeat','inbox','snapshot','pending','open','ack','celebrate','notice','release'];
  if(!allowed.includes(action))throw new Error('正式画面では利用できません。');
  const observedAt=Date.now();
  return new Promise((resolve,reject)=>{
    const tx=db.transaction(['petStates',...STORES],'readwrite');let result,error;
    const abort=e=>{error=e;tx.abort();};
    tx.onabort=()=>reject(error||tx.error||new Error('プレゼントを保存できませんでした。'));tx.onerror=()=>{};
    tx.oncomplete=()=>{if(!current())reject(new Error('画面が切り替わりました。'));else resolve(result);};
    const pq=tx.objectStore('petStates').get(session.profile);pq.onsuccess=()=>{const p=pq.result;
      try{if(!current()||!p||session.epoch!==p.epoch)throw new Error('保存データが変更されました。ホームから入り直してください。');
        const sq=tx.objectStore(STORES[0]).get(session.profile);sq.onsuccess=()=>{try{
          if(!current())throw new Error('画面が切り替わりました。');
          const m=sq.result||initial(p.profile,p.epoch,Date.now(),p);if(m.epoch!==p.epoch)throw new Error('世代が異なります。');
          const finds=tx.objectStore(STORES[1]),results=tx.objectStore(STORES[2]);
          const save=extra=>{tx.objectStore(STORES[0]).put(m);result={...extra,meta:publicMeta(m,p)};};
          if(['heartbeat','release'].includes(action)){save({added:advance(tx,m,p,observedAt,session.owner,visible&&action!=='release',true)});}
          else if(action==='inbox'||action==='snapshot'){
            const q=finds.index('queue').getAll(IDBKeyRange.bound([p.profile,0,0,''],[p.profile,0,Number.MAX_SAFE_INTEGER,'\uffff']),action==='inbox'?50:undefined);
            q.onsuccess=()=>save(action==='snapshot'?{ids:q.result.map(f=>f.id)}:{rows:q.result.map(({id,petId,at})=>({id,petId,at}))});
          }else if(action==='pending'){const q=results.index('profile').getAll(p.profile);q.onsuccess=()=>save({rows:q.result});}
          else if(action==='ack'){const q=results.get(arg);q.onsuccess=()=>{if(q.result?.profile===p.profile)results.delete(arg);save();};}
          else if(action==='notice'){m.offlineNotice=0;save();}
          else if(action==='celebrate'){const animate=m.complete&&!m.celebrated;if(animate)m.celebrated=true;save({animate});}
          else if(action==='open'){
            if(!Array.isArray(arg)||arg.length>100000||arg.some(id=>typeof id!=='string'))throw new Error('開封対象が不正です。');
            const ids=[...new Set(arg)],found=[];let left=ids.length;
            const finish=()=>{try{
              const at=found.reduce((a,f)=>Math.max(a,f.at),Math.max(Date.now(),m.lastOpen+1));
              if(!time(at))throw new Error('開封日時が保存できる範囲を超えています。端末の日時とバックアップを確認してください。');
              const receipt=reveal(m,found,at,crypto.randomUUID(),p.profile);
              for(const f of found)finds.put(f);
              if(receipt){m.lastOpen=at;results.add(receipt);const q=results.count();q.onsuccess=()=>{if(q.result>100000)abort(new Error('未確認結果が多すぎます。結果を確認してから、もう一度試してください。'));};}save({result:receipt});
            }catch(e){abort(e);}};
            if(!left)finish();for(const id of ids){const q=finds.get(id);q.onsuccess=()=>{if(q.result?.profile===p.profile&&q.result.opened===0)found.push(q.result);if(!--left)finish();};}
          }else save();
        }catch(e){abort(e);}};
      }catch(e){abort(e);}
    };
  });
}
const bad=()=>{throw new Error('正式プレゼントのバックアップが不正です。');};
const fields=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join()===keys.slice().sort().join();
const time=n=>Number.isSafeInteger(n)&&n>=0&&n<=8640000000000000;
const uuid=s=>typeof s==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(s);
const canonical=v=>JSON.stringify(v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,JSON.parse(canonical(v[k]))])):Array.isArray(v)?v.map(x=>JSON.parse(canonical(x))):v);
export function validate(d){
  const states=new Map(),finds=new Map(),batches=new Map(),receipts=new Set();
  if(d.petGiftStates.length>2||d.petGiftDiscoveries.length>100000||d.petGiftResults.length>100000)bad();
  for(const m of d.petGiftStates){
    if(!fields(m,['profile','epoch','schema','high','lastOpen','days','seen','counts','unopened','complete','celebrated','offlineNotice','lease'])||!['student','test'].includes(m.profile)||states.has(m.profile)||m.schema!==1||!uuid(m.epoch)||!time(m.high)||!time(m.lastOpen)||m.lease!==null||!Array.isArray(m.seen)||new Set(m.seen).size!==m.seen.length||m.seen.some(id=>!GIFTS.some(g=>g.id===id))||!Number.isSafeInteger(m.unopened)||m.unopened<0||typeof m.complete!=='boolean'||typeof m.celebrated!=='boolean'||m.celebrated&&!m.complete||!Number.isSafeInteger(m.offlineNotice)||m.offlineNotice<0)bad();
    const p=d.petStates.find(p=>p.profile===m.profile);if(!p||p.epoch!==m.epoch)bad();
    states.set(m.profile,{m,p,seen:new Set(),counts:{},days:{},unopened:0,offline:0});
  }
  for(const f of d.petGiftDiscoveries){
    if(!fields(f,['id','profile','giftId','petId','level','at','mode','opened',...(f.opened===1?['openedAt','resultId']:[])])||!uuid(f.id)||finds.has(f.id)||!states.has(f.profile)||!['active','inactive'].includes(f.mode)||![0,1].includes(f.opened)||!time(f.at)||!Number.isInteger(f.level)||f.level<1||f.level>10)bad();
    const s=states.get(f.profile),g=GIFTS.find(g=>g.id===f.giftId),adopt=d.petTransactions.find(t=>t.profile===f.profile&&t.petId===f.petId&&t.action!=='buy');
    if(!g||g.exclusive&&g.exclusive!==f.petId||!s.p.pets[f.petId]||f.level>levelFromPoints(s.p.pets[f.petId].points)||!adopt||f.at<Date.parse(adopt.at)||f.at>s.m.high)bad();
    const day=Math.floor((f.at+32400000)/86400000),used=s.days[day]??={active:0,inactive:0};if(++used[f.mode]>(f.mode==='active'?5:2))bad();
    if(f.mode==='inactive')s.offline++;
    s.seen.add(f.giftId);if(f.opened===0)s.unopened++;
    else{if(!time(f.openedAt)||f.openedAt<f.at||!uuid(f.resultId))bad();let batch=batches.get(f.resultId);if(!batch)batches.set(f.resultId,batch=[]);if(batch.length&&(batch[0].profile!==f.profile||batch[0].openedAt!==f.openedAt))bad();batch.push(f);}
    finds.set(f.id,f);
  }
  const expected=new Map();
  for(const [id,rows] of [...batches].sort((a,b)=>a[1][0].openedAt-b[1][0].openedAt||a[0].localeCompare(b[0]))){
    const s=states.get(rows[0].profile),groups={};rows.sort((a,b)=>a.at-b.at||a.id.localeCompare(b.id));const was=Object.keys(s.counts).length===25;
    for(const f of rows){const old=s.counts[f.giftId],v=old||{count:0,firstAt:f.at,firstPet:f.petId,firstId:f.id,pets:{}};
      if(f.at<v.firstAt||f.at===v.firstAt&&f.id<v.firstId){v.firstAt=f.at;v.firstPet=f.petId;v.firstId=f.id;}
      const g=groups[f.giftId]??={giftId:f.giftId,count:0,isNew:!old};g.count++;v.count++;v.pets[f.petId]=(v.pets[f.petId]||0)+1;s.counts[f.giftId]=v;
    }
    expected.set(id,{id,profile:rows[0].profile,at:rows[0].openedAt,ids:rows.map(f=>f.id),groups:Object.values(groups).map(g=>({...g,total:s.counts[g.giftId].count})),complete:!was&&Object.keys(s.counts).length===25});
  }
  for(const {m,seen,counts,days,unopened,offline} of states.values()){
    if(m.lastOpen!==[...batches.values()].reduce((a,rows)=>rows[0].profile===m.profile?Math.max(a,rows[0].openedAt):a,0))bad();
    if(canonical([...seen].sort())!==canonical(m.seen.slice().sort())||canonical(counts)!==canonical(m.counts)||unopened!==m.unopened||m.complete!==(Object.keys(counts).length===25)||m.offlineNotice>offline||!m.days||typeof m.days!=='object'||Array.isArray(m.days))bad();
    const recent=Math.floor((m.high+32400000)/86400000)-1;
    for(const [day,used] of Object.entries(m.days)){if(!/^-?\d+$/.test(day)||+day<recent||+day>recent+1||!fields(used,['active','inactive'])||canonical(used)!==canonical(days[day]||{active:0,inactive:0}))bad();}
    for(const day of Object.keys(days))if(+day>=recent&&canonical(days[day])!==canonical(m.days[day]))bad();
  }
  for(const r of d.petGiftResults){if(receipts.has(r.id)||!expected.has(r.id)||canonical(r)!==canonical(expected.get(r.id)))bad();receipts.add(r.id);}
}
